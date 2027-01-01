"""Motor control on top of the official buildhat library.

The library's own "run for N degrees" call waits forever if a motor jams or is unplugged,
which would also block an emergency stop. So every move here is a job with a time limit that
can be cancelled at any moment: start the motor, watch it, stop it.
"""

import logging
import threading
import time
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout

from .config import PORTS

log = logging.getLogger("claudebot.hardware")

TICK = 0.02            # seconds between checks while moving
READ_TIMEOUT = 0.5     # longest wait for one position reading
STALL_SECONDS = 1.2    # no movement for this long counts as jammed
STALL_DEGREES = 3
SLOW_ZONE = 60         # degrees before the target where the motor eases off
SLOW_SPEED = 12


class HardwareError(Exception):
    """Something is wrong that the person or Claude can act on."""


class Job:
    """One movement of one or more motors."""

    def __init__(self, speeds, seconds, degrees, guarded):
        self.speeds = speeds
        self.seconds = seconds
        self.degrees = degrees
        self.guarded = guarded
        self.cancel = threading.Event()
        self.thread = None
        self.result = None


class MotorBank:
    """The four Build HAT ports."""

    def __init__(self, cfg, device="/dev/serial0", guard=None):
        self.cfg = cfg
        self.device = device
        self.guard = guard            # callable: returns a reason to not go forward, or None
        self.error = "Still starting up"
        self.hat = None
        self._motors = {}
        self._jobs = []
        self._admin = threading.Lock()   # starting and cancelling jobs
        self._serial = threading.Lock()  # writing motor commands
        self._reverse = set(filter(None, cfg["REVERSE_MOTORS"].split(",")))

    # ---- connection -------------------------------------------------------------------

    def connect(self):
        """Open the HAT. The first time ever, this also loads its firmware (about 20 s)."""
        from buildhat import Hat
        self.hat = Hat(device=self.device)
        self.error = None
        self.scan()

    @property
    def alive(self):
        """False once the library's serial thread has died, which only a restart fixes."""
        core = self._core()
        return core is None or core.th.is_alive()

    @staticmethod
    def _core():
        from buildhat.devices import Device
        return Device._instance

    def scan(self):
        """Pick up motors that were plugged in or removed."""
        if self.hat is None:
            return
        from buildhat import Motor, PassiveMotor
        for port, info in self.hat.get().items():
            motor = self._motors.get(port)
            if motor is not None:
                if motor.connected and motor.typeid == motor.typeidcur:
                    continue
                log.info("Port %s: motor removed", port)
                self._release(port)
            if info["name"] not in ("Motor", "PassiveMotor"):
                continue
            try:
                kind = Motor if info["name"] == "Motor" else PassiveMotor
                self._motors[port] = kind(port)
                log.info("Port %s: %s", port, info["description"])
            except Exception as exc:  # a loose plug shouldn't take down the other ports
                log.warning("Port %s: %s", port, exc)

    def _release(self, port):
        """Free a port in the library now, rather than whenever Python collects the object.

        Without its `port`, the old object's destructor does nothing, so it can't switch off
        the motor that gets plugged in next.
        """
        from buildhat.devices import Device
        motor = self._motors.pop(port)
        number = motor.port
        del motor.port
        Device._used[number] = False

    def voltage(self):
        """Voltage at the HAT's barrel jack, or None if it doesn't answer."""
        core = self._core()
        if core is None:
            return None
        ftr = Future()
        core.vinftr.append(ftr)
        core.write(b"vin\r")
        try:
            return round(ftr.result(timeout=1), 1)
        except FutureTimeout:
            return None

    def describe(self):
        """What is on each port."""
        out = {}
        found = self.hat.get() if self.hat else {}
        for port in PORTS:
            info = found.get(port, {})
            motor = self._motors.get(port)
            out[port] = {
                "connected": motor is not None,
                "type": info.get("description") or info.get("name") or "Disconnected",
                "role": self.cfg[f"MOTOR_{port}"],
                "position_degrees": self.position(port) if motor is not None else None,
            }
        return out

    # ---- single motor helpers ------------------------------------------------------------

    def _sign(self, port):
        return -1 if port in self._reverse else 1

    @staticmethod
    def _has_encoder(motor):
        return hasattr(motor, "get_position")

    def position(self, port):
        """Degrees turned, positive meaning forward. None if it can't be read."""
        motor = self._motors.get(port)
        core = self._core()
        if motor is None or core is None or not self._has_encoder(motor) or not motor.connected:
            return None
        ftr = Future()
        core.portftr[PORTS.index(port)].append(ftr)
        try:
            return ftr.result(timeout=READ_TIMEOUT)[1] * self._sign(port)
        except (FutureTimeout, IndexError):
            return None

    def _set(self, port, speed):
        motor = self._motors.get(port)
        if motor is None:
            raise HardwareError(f"The motor on port {port} was unplugged")
        with self._serial:
            motor.start(int(round(speed)) * self._sign(port))

    def _halt(self, port):
        motor = self._motors.get(port)
        if motor is None:
            return
        try:
            with self._serial:
                motor.stop()
        except Exception as exc:  # unplugged motors can't be told to stop
            log.warning("Port %s would not stop: %s", port, exc)

    # ---- moves ---------------------------------------------------------------------------

    def forward_component(self, speeds):
        """How much this move pushes the robot forward. A spin on the spot scores zero."""
        sides = []
        for role in ("left", "right"):
            values = [s for p, s in speeds.items() if self.cfg[f"MOTOR_{p}"] == role]
            sides.append(sum(values) / len(values) if values else 0)
        return sum(sides) / 2

    def drive(self, left, right, seconds=None, degrees=None, wait=True):
        """Drive the wheels by side."""
        speeds = {}
        for port in PORTS:
            role = self.cfg[f"MOTOR_{port}"]
            if role in ("left", "right") and port in self._motors:
                speeds[port] = left if role == "left" else right
        if not speeds and self.error is None:
            raise HardwareError("No connected motor is set as a left or right wheel. "
                                "Move motors by port, or change the motor roles in Settings")
        return self.move(speeds, seconds, degrees, wait)

    def move(self, speeds, seconds=None, degrees=None, wait=True):
        """Run motors at the given speeds for a time or an angle."""
        if self.error:
            raise HardwareError(self.error)
        limit = self.cfg["MAX_MOVE_SECONDS"]
        if (seconds is None) == (degrees is None):
            raise HardwareError("Give either seconds or degrees")
        clean = {}
        for port, speed in speeds.items():
            port = str(port).upper()
            if port not in PORTS:
                raise HardwareError(f"There is no port {port}. Ports are A, B, C and D")
            if port not in self._motors:
                raise HardwareError(f"No motor is plugged into port {port}")
            top = self.cfg["MAX_SPEED"]
            speed = max(-top, min(top, float(speed)))
            if speed:
                clean[port] = speed
        if not clean:
            raise HardwareError("Every speed was zero, so there is nothing to move")
        if seconds is not None:
            seconds = float(seconds)
            if not 0 < seconds <= limit:
                raise HardwareError(f"seconds must be above 0 and at most {limit}")
        else:
            degrees = abs(float(degrees))
            if not 0 < degrees <= 36000:
                raise HardwareError("degrees must be above 0. Use a negative speed to reverse")
            for port in clean:
                if not self._has_encoder(self._motors[port]):
                    raise HardwareError(f"The motor on port {port} can't measure angles. Use seconds")

        guarded = self.forward_component(clean) > 5
        if guarded and self.guard:
            reason = self.guard()
            if reason:
                raise HardwareError(f"Not moving forward: {reason}")

        job = Job(clean, seconds, degrees, guarded)
        with self._admin:
            overlapping = [j for j in self._jobs if set(j.speeds) & set(clean)]
            self._cancel(overlapping)
            self._jobs = [j for j in self._jobs if j.thread.is_alive()]
            job.thread = threading.Thread(target=self._run, args=(job, limit), daemon=True)
            self._jobs.append(job)
            job.thread.start()
        if not wait:
            return {"finished": False, "why": "started, still moving"}
        job.thread.join()
        return job.result

    @staticmethod
    def _cancel(jobs):
        for job in jobs:
            job.cancel.set()
        for job in jobs:
            job.thread.join(timeout=3)

    def stop(self):
        """Stop everything now."""
        for job in list(self._jobs):
            job.cancel.set()
        for port in list(self._motors):
            self._halt(port)
        with self._admin:
            self._cancel(self._jobs)
            self._jobs = []
        # A job may have sent one last speed command between the first stop and its exit.
        for port in list(self._motors):
            self._halt(port)

    def _run(self, job, limit):
        why, notes = "done", []
        active = set(job.speeds)
        begin = {}
        try:
            begin = {p: self.position(p) for p in active}
            if job.degrees is not None and any(v is None for v in begin.values()):
                raise HardwareError("Couldn't read a motor's position, so I didn't move")
            started = time.monotonic()
            last = {p: (begin[p], started) for p in active}
            current = {}
            for port in list(active):
                self._set(port, job.speeds[port])
                current[port] = job.speeds[port]

            while active:
                if job.cancel.is_set():
                    why = "stopped early"
                    break
                now = time.monotonic()
                if job.seconds is not None and now - started >= job.seconds:
                    break
                if now - started >= limit:
                    why = f"hit the {limit} second limit"
                    break
                if job.guarded and self.guard:
                    reason = self.guard()
                    if reason:
                        why = f"stopped for safety: {reason}"
                        break
                for port in list(active):
                    if begin[port] is None:   # simple motor with no encoder
                        continue
                    pos = self.position(port)
                    seen, when = last[port]
                    if pos is not None and (seen is None or abs(pos - seen) >= STALL_DEGREES):
                        last[port] = (pos, now)
                    elif now - when > STALL_SECONDS:
                        self._halt(port)
                        active.discard(port)
                        notes.append(f"motor {port} is jammed or unplugged")
                        why = "a motor stopped turning"
                        continue
                    if job.degrees is None or pos is None:
                        continue
                    left = job.degrees - abs(pos - begin[port])
                    if left <= 2:
                        self._halt(port)
                        active.discard(port)
                    elif left < SLOW_ZONE and abs(current[port]) > SLOW_SPEED:
                        slow = SLOW_SPEED if job.speeds[port] > 0 else -SLOW_SPEED
                        self._set(port, slow)
                        current[port] = slow
                time.sleep(TICK)
        except Exception as exc:
            log.exception("Move failed")
            why = str(exc)
        finally:
            for port in job.speeds:
                self._halt(port)
        turned = {}
        for port, start in begin.items():
            end = self.position(port) if start is not None else None
            turned[port] = None if end is None else round(end - start)
        job.result = {"finished": why == "done", "why": why, "turned_degrees": turned}
        if notes:
            job.result["notes"] = notes
