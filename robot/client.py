"""The library Claude's programs use: `from robot import Robot`."""

import json
import os
import urllib.error
import urllib.request

BASE = os.environ.get("CLAUDEBOT_DAEMON", "http://127.0.0.1:8090")


class RobotError(Exception):
    """The robot refused or could not do something."""


class Robot:
    """Controls the robot. All calls go through the hardware service, so its limits apply."""

    def __init__(self, base=BASE):
        self._base = base

    def _call(self, path, body=None, timeout=90, raw=False):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self._base + path, data=data,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                payload = res.read()
        except urllib.error.HTTPError as exc:
            try:
                message = json.loads(exc.read())["error"]
            except (ValueError, KeyError):
                message = str(exc)
            raise RobotError(message) from None
        except OSError as exc:
            raise RobotError(f"The robot's hardware service isn't answering ({exc})") from None
        return payload if raw else json.loads(payload)

    def drive(self, left, right, seconds=None, degrees=None, wait=True):
        """Drive the wheels. Speeds are -100 to 100, positive is forward."""
        return self._call("/drive", {"left": left, "right": right, "seconds": seconds,
                                     "degrees": degrees, "wait": wait})

    def motors(self, speeds, seconds=None, degrees=None, wait=True):
        """Run motors by port, for example motors({"A": 40, "C": -20}, seconds=1)."""
        return self._call("/motors", {"speeds": speeds, "seconds": seconds,
                                      "degrees": degrees, "wait": wait})

    def stop(self):
        """Stop every motor."""
        return self._call("/stop", {})

    def distance_cm(self):
        """Distance ahead in cm, or None without a working ultrasonic sensor."""
        return self._call("/status")["distance_cm"]

    def status(self):
        """Motors, positions, voltage, distance and any problems."""
        return self._call("/status")

    def position(self, port):
        """Degrees a motor has turned."""
        return self.status()["motors"][port.upper()]["position_degrees"]

    def photo(self, path=None):
        """Take a photo. Returns JPEG bytes, and saves them if you give a path."""
        data = self._call("/photo", raw=True)
        if path:
            with open(path, "wb") as f:
                f.write(data)
        return data

    def run_program(self, code, timeout=60):
        """Run Python code on the robot and return what it printed."""
        return self._call("/program", {"code": code, "timeout": timeout}, timeout=timeout + 30)

    def restart(self):
        """Restart the hardware service so it picks up new settings."""
        return self._call("/restart", {})
