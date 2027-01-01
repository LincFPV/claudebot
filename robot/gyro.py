"""Heading from an MPU-6050 style gyro, so turns are measured instead of guessed.

The chip can be mounted any way up. While the robot is still, its accelerometer shows which way
is up, and the gyro's drift is measured and removed.
"""

import logging
import math
import struct
import threading
import time
from collections import deque

log = logging.getLogger("claudebot.gyro")

GYRO_SCALE = 65.5       # counts per degree/second at the +-500 range
RATE = 0.01             # seconds between readings
STILL = 100             # readings that must be steady before trusting them (about 1 s)
STILL_SPREAD = 1.5      # degrees/second of wobble that still counts as standing still
STALE_AFTER = 0.5


class LgpioMpu:
    """An MPU-6050, 6500 or 9250 on the Pi's I2C pins."""

    def __init__(self, bus=1):
        import lgpio
        self._lg = lgpio
        for address in (0x68, 0x69):
            handle = lgpio.i2c_open(bus, address)
            try:
                lgpio.i2c_write_byte_data(handle, 0x6B, 0x01)  # wake up
                lgpio.i2c_write_byte_data(handle, 0x1A, 0x03)  # smooth out vibration
                lgpio.i2c_write_byte_data(handle, 0x1B, 0x08)  # +-500 degrees/second
                lgpio.i2c_write_byte_data(handle, 0x1C, 0x00)  # +-2 g
            except lgpio.error:
                lgpio.i2c_close(handle)
                continue
            self._handle = handle
            return
        raise OSError("nothing answered at address 0x68 or 0x69")

    def read(self):
        """Return (acceleration, turn rate in degrees/second), each as x, y, z."""
        count, data = self._lg.i2c_read_i2c_block_data(self._handle, 0x3B, 14)
        if count != 14:
            raise OSError("short reading")
        v = struct.unpack(">7h", bytes(data))
        return v[0:3], tuple(x / GYRO_SCALE for x in v[4:7])


class Gyro:
    """Keeps a running heading in degrees. Turning right (clockwise from above) is positive."""

    def __init__(self, chip):
        self._chip = chip
        self._recent = deque(maxlen=STILL)
        self._lock = threading.Lock()
        self._heading = 0.0
        self._bias = None
        self._up = None
        self._last = None
        self.moving = lambda: False    # the motor code replaces this
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                accel, rate = self._chip.read()
                self._update(accel, rate, time.monotonic())
            except Exception as exc:
                log.debug("Gyro read failed: %s", exc)
                time.sleep(0.1)
            time.sleep(RATE)

    def _update(self, accel, rate, now):
        with self._lock:
            gap = now - self._last if self._last is not None else 0
            self._last = now
            if self._bias is not None and gap < STALE_AFTER:
                turn = sum((r - b) * u for r, b, u in zip(rate, self._bias, self._up))
                self._heading -= turn * gap     # the chip counts anticlockwise as positive
            if self.moving():
                self._recent.clear()
                return
            self._recent.append((accel, rate))
            if len(self._recent) == STILL:
                self._settle()

    def _settle(self):
        rates = list(zip(*(r for _, r in self._recent)))
        accels = list(zip(*(a for a, _ in self._recent)))
        self._recent.clear()
        if any(max(axis) - min(axis) > STILL_SPREAD * 2 for axis in rates):
            return      # being carried or bumped
        up = [sum(axis) / len(axis) for axis in accels]
        size = math.sqrt(sum(v * v for v in up))
        if size < 1000:
            return      # no gravity means a broken reading
        self._up = [v / size for v in up]
        self._bias = [sum(axis) / len(axis) for axis in rates]

    def heading(self):
        """Degrees turned since start-up, or None if the gyro isn't usable right now."""
        with self._lock:
            if self._bias is None or time.monotonic() - self._last > STALE_AFTER:
                return None
            return self._heading
