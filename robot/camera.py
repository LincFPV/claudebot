"""Photos from a Raspberry Pi ribbon camera or, failing that, a USB webcam."""

import glob
import io
import logging
import os
import subprocess
import tempfile
import threading
import time

log = logging.getLogger("claudebot.camera")

WIDTH, HEIGHT = 1024, 768


class CameraError(Exception):
    """No usable photo."""


class Camera:
    """Takes one JPEG at a time."""

    def __init__(self, rotate=0):
        self.rotate = rotate
        self.kind = None
        self._cam = None
        self._lock = threading.Lock()

    def _open(self):
        if self.kind:
            return
        try:
            from picamera2 import Picamera2
            ribbon = [c for c in Picamera2.global_camera_info() if "/usb" not in c.get("Id", "")]
            if ribbon:
                cam = Picamera2(ribbon[0]["Num"])
                cam.configure(cam.create_still_configuration(
                    main={"size": (WIDTH, HEIGHT)}, buffer_count=2))
                cam.start()
                time.sleep(1.5)  # let exposure and white balance settle
                self._cam, self.kind = cam, "ribbon"
                return
        except Exception as exc:
            log.warning("Ribbon camera not usable: %s", exc)
        if self._usb_device():
            self.kind = "usb"
            return
        raise CameraError("No camera found. Check the ribbon cable or USB plug, then restart the robot")

    @staticmethod
    def _usb_device():
        for path in sorted(glob.glob("/sys/class/video4linux/video*")):
            if "/usb" not in os.path.realpath(path):
                continue
            try:
                with open(os.path.join(path, "index"), encoding="ascii") as f:
                    if f.read().strip() != "0":  # index 1 and up carry metadata, not pictures
                        continue
            except OSError:
                continue
            return "/dev/" + os.path.basename(path)
        return None

    def photo(self):
        """Return the current view as JPEG bytes."""
        from PIL import Image
        with self._lock:
            self._open()
            if self.kind == "ribbon":
                image = self._cam.capture_image("main", wait=10)
            else:
                image = self._usb_photo()
        if self.rotate:
            image = image.rotate(-self.rotate, expand=True)
        image.thumbnail((WIDTH, WIDTH))
        out = io.BytesIO()
        image.convert("RGB").save(out, "JPEG", quality=80)
        return out.getvalue()

    def _usb_photo(self):
        from PIL import Image
        device = self._usb_device()
        if not device:
            self.kind = None
            raise CameraError("The USB camera was unplugged")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "photo.jpg")
            try:
                run = subprocess.run(
                    ["fswebcam", "-q", "-d", device, "-r", "1280x720", "-S", "8",
                     "--no-banner", "--jpeg", "90", path],
                    capture_output=True, text=True, timeout=20)
            except subprocess.TimeoutExpired:
                raise CameraError("The USB camera did not answer") from None
            if not os.path.exists(path):
                raise CameraError(f"The USB camera gave no picture. {run.stderr.strip()[:200]}")
            image = Image.open(path)
            image.load()
            return image
