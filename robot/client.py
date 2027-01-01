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

    def forward(self, cm, speed=100, wait=True):
        """Go straight for a distance. Negative goes backward."""
        return self._call("/travel", {"forward_cm": cm, "speed": speed, "wait": wait})

    def turn(self, degrees, speed=100, wait=True):
        """Turn on the spot. Positive is right, negative is left."""
        return self._call("/travel", {"turn_degrees": degrees, "speed": speed, "wait": wait})

    def aim(self, pan=None, tilt=None):
        """Point the camera without moving the wheels. Right and up are positive."""
        return self._call("/aim", {"pan": pan, "tilt": tilt})

    def screen(self, face, text=""):
        """Show a face and a few words. Faces: happy, thinking, curious, surprised, sad, sleepy."""
        return self._call("/screen", {"face": face, "text": text})

    def radio_scan(self, start_mhz, stop_mhz, seconds=10):
        """Strongest signals in a range, plus a chart as base64 JPEG."""
        return self._call("/radio/scan", {"start_mhz": start_mhz, "stop_mhz": stop_mhz,
                                          "seconds": seconds}, timeout=120)

    def radio_sensors(self, seconds=45, mhz=433.92):
        """Weather stations and similar gadgets heard nearby."""
        return self._call("/radio/sensors", {"seconds": seconds, "mhz": mhz},
                          timeout=180)["sensors"]

    def radio_planes(self, seconds=20):
        """Aircraft heard nearby."""
        return self._call("/radio/planes", {"seconds": seconds}, timeout=120)["planes"]

    def mesh_messages(self):
        """Recent Meshtastic messages, oldest first."""
        return self._call("/mesh")["messages"]

    def mesh_send(self, text):
        """Send a Meshtastic message to the robot's owner."""
        return self._call("/mesh/send", {"text": text})

    def mesh_order(self):
        """Take the owner's next Meshtastic request, or None. Used by the web service."""
        return self._call("/mesh/order", {})["text"]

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
        motors = {k.lower(): v for k, v in self.status()["motors"].items()}
        return motors[port.lower()]["position_degrees"]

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
