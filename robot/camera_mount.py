"""Turns and tilts the camera with two small hobby servos."""

import threading
import time

PAN_PIN, TILT_PIN = 17, 27
PAN_LIMIT = 80              # degrees each way. The last few degrees make cheap servos buzz
TILT_LIMITS = (-30, 60)
STEP, PAUSE = 3, 0.02       # moves smoothly, so the camera doesn't shake loose


class LgpioServos:
    """Sends servo pulses. An angle of None lets the servo rest."""

    def __init__(self):
        import lgpio
        self._lg = lgpio
        self._chip = lgpio.gpiochip_open(0)
        self._pins = {"pan": PAN_PIN, "tilt": TILT_PIN}
        for pin in self._pins.values():
            lgpio.gpio_claim_output(self._chip, pin, 0)

    def write(self, name, angle):
        width = 0 if angle is None else int(1500 + angle * 1000 / 90)
        self._lg.tx_servo(self._chip, self._pins[name], width)


class CameraMount:
    """Where the camera points, relative to the robot. Right and up are positive."""

    def __init__(self, cfg, servos=None):
        self._servos = servos or LgpioServos()
        self._centre = {"pan": cfg["PAN_CENTRE"], "tilt": cfg["TILT_CENTRE"]}
        reverse = cfg["REVERSE_SERVOS"].split(",")
        self._sign = {name: -1 if name in reverse else 1 for name in ("pan", "tilt")}
        self._lock = threading.Lock()
        self.angles = {"pan": 0, "tilt": 0}
        self._send("pan", 0)
        self._send("tilt", 0)
        threading.Timer(0.8, self._rest).start()

    def _send(self, name, angle):
        real = self._centre[name] + angle * self._sign[name]
        self._servos.write(name, max(-90, min(90, real)))

    def _rest(self):
        with self._lock:
            for name in self.angles:
                self._servos.write(name, None)

    def aim(self, pan=None, tilt=None):
        """Point the camera. Leave one out to keep it where it is."""
        want = dict(self.angles)
        if pan is not None:
            want["pan"] = max(-PAN_LIMIT, min(PAN_LIMIT, round(float(pan))))
        if tilt is not None:
            want["tilt"] = max(TILT_LIMITS[0], min(TILT_LIMITS[1], round(float(tilt))))
        with self._lock:
            while self.angles != want:
                for name, target in want.items():
                    gap = target - self.angles[name]
                    if gap:
                        self.angles[name] += max(-STEP, min(STEP, gap))
                        self._send(name, self.angles[name])
                time.sleep(PAUSE)
            time.sleep(0.3)     # let it arrive and stop wobbling
            for name in want:
                self._servos.write(name, None)
        return dict(want)
