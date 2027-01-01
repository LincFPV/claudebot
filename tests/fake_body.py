"""A pretend stepper body: motors that lose steps if driven badly, a gyro, servos and a radio."""

import math
import random
import threading
import time

from robot import stepper

ORDER = {bits: i for i, bits in enumerate(stepper.PHASES)}


class FakeCoils:
    """Works out what real rotors would do from the coil patterns they are sent."""

    def __init__(self, wheel_mm=72, gap_mm=118):
        self.wheel_mm, self.gap_mm = wheel_mm, gap_mm
        self.bits = {"left": 0, "right": 0}
        self.rotor = {"left": 0, "right": 0}
        self.turned = {"left": 0, "right": 0}      # forward positive; the right motor is mirrored
        self.grip = {"left": 1.0, "right": 1.0}
        self.lost = 0
        self.times = []
        self.heading = 0.0                         # degrees, right positive
        self.cm = 0.0
        self._lock = threading.Lock()

    def write(self, side, bits):
        self.bits[side] = bits
        if not bits:
            return
        with self._lock:
            jump = (ORDER[bits] - self.rotor[side]) % 4
            self.rotor[side] = ORDER[bits]
            if jump == 0:
                return
            if jump == 2:
                self.lost += 1      # a real rotor could go either way
                return
            way = (1 if jump == 1 else -1) * (1 if side == "left" else -1)
            self.turned[side] += way
            self.times.append(time.monotonic())
            cm = way * math.pi * self.wheel_mm / 10 / stepper.STEPS_PER_TURN * self.grip[side]
            self.cm += cm / 2
            turn = math.degrees(cm / (self.gap_mm / 10))
            self.heading += turn if side == "left" else -turn

    @property
    def powered(self):
        return any(self.bits.values())


class FakeChip:
    """A gyro bolted on at an odd angle, with drift and noise."""

    def __init__(self, coils, up=(0.0, 0.6, -0.8), bias=(1.4, -2.2, 0.7)):
        self.coils, self.up, self.bias = coils, up, bias
        self.broken = False
        self._last = (time.monotonic(), coils.heading)

    def read(self):
        if self.broken:
            raise OSError("no answer")
        now, heading = time.monotonic(), self.coils.heading
        then, before = self._last
        self._last = (now, heading)
        rate = -(heading - before) / max(1e-4, now - then)     # anticlockwise is positive
        return (tuple(u * 16384 + random.uniform(-90, 90) for u in self.up),
                tuple(rate * u + b + random.uniform(-0.1, 0.1) for u, b in zip(self.up, self.bias)))


class FakeServos:
    def __init__(self):
        self.now, self.log = {}, []

    def write(self, name, angle):
        self.now[name] = angle
        if angle is not None:
            self.log.append((name, angle))


class FakeLink:
    """Stands in for the Meshtastic library's connection."""

    def __init__(self):
        self.sent = []
        self.nodes = {"!0000beef": {"user": {"longName": "Owner"}}}
        self.myInfo = type("Info", (), {"my_node_num": 0x1234})()

    def sendText(self, text, destinationId=None, wantAck=False):
        self.sent.append((destinationId, text))

    def close(self):
        pass

    def hear(self, text, sender="!0000beef", to=0x1234, pki=True):
        from pubsub import pub
        packet = {"fromId": sender, "from": int(sender[1:], 16), "to": to,
                  "decoded": {"portnum": "TEXT_MESSAGE_APP", "text": text}}
        if pki:
            packet["pkiEncrypted"] = True
        pub.sendMessage("meshtastic.receive.text", packet=packet, interface=self)
