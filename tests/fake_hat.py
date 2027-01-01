"""A pretend Build HAT on a pseudo-terminal, speaking the real board's serial protocol."""

import os
import re
import threading
import time
import tty


class FakeMotor:
    def __init__(self, typeid):
        self.typeid = typeid
        self.target = 0.0
        self.speed = 0.0
        self.pos = 0.0
        self.jammed = False
        self.streaming = False


class FakeHat:
    """`motors` maps port index to LEGO type id, for example {0: 0x30}."""

    def __init__(self, version, motors, volts=8.1):
        self.version, self.volts = version, volts
        self.motors = {p: FakeMotor(t) for p, t in motors.items()}
        self.commands = []
        self.master, slave = os.openpty()
        tty.setraw(slave)
        tty.setraw(self.master)
        self.path = os.ttyname(slave)
        self._slave = slave
        self._lock = threading.Lock()
        threading.Thread(target=self._listen, daemon=True).start()
        threading.Thread(target=self._physics, daemon=True).start()

    def say(self, line):
        with self._lock:
            os.write(self.master, (line + "\r\n").encode())

    def unplug(self, port):
        del self.motors[port]
        self.say(f"P{port}: disconnected")

    def plug(self, port, typeid):
        self.motors[port] = FakeMotor(typeid)
        self.say(f"P{port}: connected to active ID {typeid:X}")

    def _listen(self):
        buffer = b""
        while True:
            buffer += os.read(self.master, 4096)
            while b"\r" in buffer:
                line, buffer = buffer.split(b"\r", 1)
                self._command(line.decode().strip())

    def _command(self, line):
        self.commands.append((time.monotonic(), line))
        if line == "version":
            return self.say(f"Firmware version: {self.version} 2026-01-01T00:00:00+00:00")
        if line == "vin":
            return self.say(f"{self.volts} V")
        if line == "list":
            time.sleep(0.05)    # as slow as the real board. The library misses an instant answer
            for p in range(4):
                m = self.motors.get(p)
                self.say(f"P{p}: connected to active ID {m.typeid:X}" if m
                         else f"P{p}: no device detected")
            return None
        motor = None
        for part in (x.strip() for x in line.split(";")):
            if match := re.fullmatch(r"port (\d)", part):
                motor = self.motors.get(int(match[1]))
            elif motor is None:
                continue
            elif part in ("coast", "off"):
                motor.target = 0
            elif part == "select":
                motor.streaming = False
            elif re.fullmatch(r"select \d", part):
                motor.streaming = True
            elif match := re.fullmatch(r"set (-?[\d.]+)", part):
                motor.target = float(match[1])
        return None

    def _physics(self):
        step = 0.01
        while True:
            time.sleep(step)
            for port, m in list(self.motors.items()):
                m.speed += (m.target - m.speed) * step / 0.06
                if m.jammed:
                    m.speed = 0
                m.pos += m.speed * 10 * step     # speed 100 is about 1000 degrees a second
                if m.streaming:
                    self.say(f"P{port}C0: {m.speed:+.0f} {m.pos:+.0f} {(m.pos + 180) % 360 - 180:+.0f}")
