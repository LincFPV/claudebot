"""Optional HC-SR04 style distance sensor that stops the robot before it hits something.

This talks to the pins directly instead of using gpiozero's DistanceSensor, because that class
keeps returning its last reading after the sensor is unplugged.
"""

import logging
import statistics
import threading
import time
from collections import deque

log = logging.getLogger("claudebot.ultrasonic")

CM_PER_NS = 34326 / 2 / 1e9     # speed of sound, there and back
ECHO_TIMEOUT = 0.25             # some sensors hold echo high for 200 ms when nothing is in range
STALE_AFTER = 1.0
MAX_CM = 400


class LgpioPins:
    """Sends pings and reports how long each echo lasted, in nanoseconds."""

    def __init__(self, trig, echo):
        import lgpio
        self._lg = lgpio
        self._trig, self._echo = trig, echo
        self._chip = lgpio.gpiochip_open(0)
        lgpio.gpio_claim_output(self._chip, trig, 0)
        lgpio.gpio_claim_alert(self._chip, echo, lgpio.BOTH_EDGES, lgpio.SET_PULL_DOWN)
        self._rise = None
        self._width = None
        self._done = threading.Event()
        self._callback = lgpio.callback(self._chip, echo, lgpio.BOTH_EDGES, self._edge)

    def _edge(self, _chip, _gpio, level, tick):
        if level == 1:
            self._rise = tick
        elif level == 0 and self._rise is not None:
            self._width = tick - self._rise
            self._done.set()

    def ping(self):
        """Return the echo length in ns, or None if the sensor didn't answer."""
        if self._lg.gpio_read(self._chip, self._echo):
            return None  # echo stuck high
        self._rise = self._width = None
        self._done.clear()
        self._lg.gpio_write(self._chip, self._trig, 1)
        time.sleep(0.00001)
        self._lg.gpio_write(self._chip, self._trig, 0)
        return self._width if self._done.wait(ECHO_TIMEOUT) else None


class Ultrasonic:
    """Keeps an up-to-date distance in the background."""

    def __init__(self, pins, stop_cm):
        self._pins = pins
        self.stop_cm = stop_cm
        self._recent = deque(maxlen=3)
        self._last_good = None
        self._lock = threading.Lock()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                width = self._pins.ping()
            except Exception:
                log.exception("Ultrasonic read failed")
                width = None
            if width is not None:
                with self._lock:
                    self._recent.append(min(MAX_CM, width * CM_PER_NS))
                    self._last_good = time.monotonic()
            time.sleep(0.06)  # let the previous ping die away

    def distance(self):
        """Centimetres to the nearest thing ahead, or None if the sensor isn't answering."""
        with self._lock:
            if self._last_good is None or time.monotonic() - self._last_good > STALE_AFTER:
                self._recent.clear()
                return None
            return round(statistics.median(self._recent), 1)

    def blocked(self):
        """Why the robot must not go forward, or None if the way is clear."""
        cm = self.distance()
        if cm is None:
            return ("the ultrasonic sensor isn't answering. Check its wiring, "
                    "or turn it off in Settings")
        if cm <= self.stop_cm:
            return f"something is {cm:g} cm ahead"
        return None
