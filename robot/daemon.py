"""Hardware service: the only process that touches the motors, camera and sensor.

Listens on localhost only. Claude's programs run from here too, as a user that can't read the
Claude token, and under systemd limits that block them from the network.
"""

import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config
from .camera import Camera, CameraError
from .hardware import HardwareError, MotorBank

log = logging.getLogger("claudebot.daemon")

PORT = int(os.environ.get("CLAUDEBOT_PORT", "8090"))
PROGRAM_DIR = os.environ.get("CLAUDEBOT_PROGRAMS", "/var/lib/claudebot-programs")
PACKAGE_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_OUTPUT = 8000
MAX_PROGRAM_SECONDS = 300


class ProgramRunner:
    """Runs one Python program at a time."""

    def __init__(self, bank):
        self._bank = bank
        self._busy = threading.Lock()
        self._proc = None
        self._stopped = False

    def run(self, code, timeout):
        timeout = max(1, min(MAX_PROGRAM_SECONDS, float(timeout)))
        if not self._busy.acquire(blocking=False):
            raise HardwareError("Another program is still running. Stop it first")
        try:
            self._stopped = False
            os.makedirs(PROGRAM_DIR, exist_ok=True)
            path = os.path.join(PROGRAM_DIR, "last_program.py")
            output = os.path.join(PROGRAM_DIR, "last_output.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)
            env = {"PATH": "/usr/bin:/bin", "HOME": PROGRAM_DIR, "PYTHONUNBUFFERED": "1",
                   "PYTHONPATH": PACKAGE_PARENT, "LANG": "C.UTF-8",
                   "CLAUDEBOT_DAEMON": f"http://127.0.0.1:{PORT}"}
            why = "finished"
            with open(output, "wb") as out:
                self._proc = subprocess.Popen(
                    [sys.executable, path], cwd=PROGRAM_DIR, env=env, stdin=subprocess.DEVNULL,
                    stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    self._proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    why = f"stopped after its {timeout:g} second limit"
                self._kill()
                code_out = self._proc.wait()
            if self._stopped:
                why = "stopped early"
            with open(output, "rb") as f:
                size = f.seek(0, os.SEEK_END)
                f.seek(max(0, size - MAX_OUTPUT))
                text = f.read().decode("utf-8", "replace")
            if size > MAX_OUTPUT:
                text = "[earlier output cut]\n" + text
            return {"why": why, "exit_code": code_out, "output": text}
        finally:
            self._bank.stop()
            self._busy.release()

    def _kill(self):
        try:
            os.killpg(self._proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def stop(self):
        if self._proc and self._proc.poll() is None:
            self._stopped = True
            self._kill()


class Service:
    """Everything the HTTP handler needs."""

    def __init__(self, cfg, device="/dev/serial0"):
        self.cfg = cfg
        self.problems = []
        self.sonar = None
        if cfg["ULTRASONIC"] == "on":
            self._start_sonar()
        self.bank = MotorBank(cfg, device, guard=self._guard)
        self.camera = Camera(cfg["CAMERA_ROTATE"])
        self.programs = ProgramRunner(self.bank)
        threading.Thread(target=self._keep_connected, daemon=True).start()

    def _start_sonar(self):
        from .ultrasonic import LgpioPins, Ultrasonic
        try:
            pins = LgpioPins(self.cfg["ULTRASONIC_TRIG_PIN"], self.cfg["ULTRASONIC_ECHO_PIN"])
            self.sonar = Ultrasonic(pins, self.cfg["STOP_DISTANCE_CM"])
        except Exception as exc:
            log.exception("Ultrasonic sensor failed to start")
            self.problems.append(f"The ultrasonic sensor couldn't start: {exc}")

    def _guard(self):
        if self.cfg["ULTRASONIC"] != "on":
            return None
        if self.sonar is None:
            return "the ultrasonic sensor couldn't start. Check it, or turn it off in Settings"
        return self.sonar.blocked()

    def _keep_connected(self):
        """Connect to the Build HAT, notice new motors, and restart if the link dies."""
        while self.bank.hat is None:
            attempt = threading.Thread(target=self._connect_once, daemon=True)
            attempt.start()
            attempt.join(timeout=90)
            if attempt.is_alive():
                log.error("Build HAT stopped answering during start-up; restarting")
                os._exit(1)
            if self.bank.hat is None:
                time.sleep(15)
        while True:
            time.sleep(3)
            if not self.bank.alive:
                log.error("Lost the Build HAT connection; restarting")
                os._exit(1)
            try:
                self.bank.scan()
            except Exception:
                log.exception("Motor scan failed")

    def _connect_once(self):
        try:
            self.bank.connect()
        except Exception as exc:
            log.warning("Build HAT: %s", exc)
            self.bank.error = (f"The Build HAT isn't answering ({exc}). "
                               "Check that it is pushed fully onto the Pi's pins")

    def status(self):
        volts = self.bank.voltage()
        problems = list(self.problems)
        if self.bank.error:
            problems.append(self.bank.error)
        elif volts is not None and volts < 6:
            problems.append(f"The Build HAT's barrel jack reads {volts} V. Motors need the 8 V supply")
        distance = self.sonar.distance() if self.sonar else None
        if self.sonar and distance is None:
            problems.append("The ultrasonic sensor isn't answering")
        return {"ready": self.bank.error is None, "problems": problems, "volts": volts,
                "motors": self.bank.describe(), "distance_cm": distance,
                "ultrasonic": self.cfg["ULTRASONIC"],
                "stop_distance_cm": self.cfg["STOP_DISTANCE_CM"],
                "max_speed": self.cfg["MAX_SPEED"],
                "max_move_seconds": self.cfg["MAX_MOVE_SECONDS"]}

    def stop(self):
        self.programs.stop()
        self.bank.stop()
        return {"stopped": True}


class Handler(BaseHTTPRequestHandler):
    """Tiny JSON API."""

    service = None
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        log.debug(fmt, *args)

    def _send(self, status, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _guarded(self, func):
        try:
            func()
        except (HardwareError, CameraError) as exc:
            self._send(409, {"error": str(exc)})
        except (KeyError, TypeError, ValueError) as exc:
            self._send(400, {"error": f"Bad request: {exc!r}"})
        except BrokenPipeError:
            pass
        except Exception as exc:
            log.exception("Request failed")
            self._send(500, {"error": f"{type(exc).__name__}: {exc}"})

    def do_GET(self):
        def go():
            if self.path == "/status":
                self._send(200, self.service.status())
            elif self.path == "/photo":
                self._send(200, self.service.camera.photo(), "image/jpeg")
            else:
                self._send(404, {"error": "Not found"})
        self._guarded(go)

    def do_POST(self):
        def go():
            size = int(self.headers.get("Content-Length") or 0)
            if size > 200_000:
                raise ValueError("too large")
            body = json.loads(self.rfile.read(size) or b"{}")
            bank = self.service.bank
            if self.path == "/drive":
                self._send(200, bank.drive(float(body["left"]), float(body["right"]),
                                           body.get("seconds"), body.get("degrees"),
                                           body.get("wait", True)))
            elif self.path == "/motors":
                self._send(200, bank.move(dict(body["speeds"]), body.get("seconds"),
                                          body.get("degrees"), body.get("wait", True)))
            elif self.path == "/stop":
                self._send(200, self.service.stop())
            elif self.path == "/program":
                self._send(200, self.service.programs.run(str(body["code"]),
                                                          body.get("timeout", 60)))
            elif self.path == "/restart":
                self.service.stop()
                self._send(200, {"restarting": True})
                threading.Timer(0.3, os._exit, args=(0,)).start()
            else:
                self._send(404, {"error": "Not found"})
        self._guarded(go)


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    cfg = config.load()
    service = Service(cfg, os.environ.get("CLAUDEBOT_SERIAL", "/dev/serial0"))
    Handler.service = service

    def shut_down(*_):
        try:
            service.stop()
        finally:
            os._exit(0)

    signal.signal(signal.SIGTERM, shut_down)
    signal.signal(signal.SIGINT, shut_down)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    server.daemon_threads = True
    log.info("Hardware service ready on port %s", PORT)
    server.serve_forever()


if __name__ == "__main__":
    main()
