"""Wheels driven by two 28BYJ-48 stepper motors on ULN2003 boards.

It offers the same calls as MotorBank, so the rest of the robot doesn't care which body it has.
Steppers turn an exact amount per step, so distance comes from counting steps. They can't feel
a jam, but the gyro notices when the robot didn't turn the way its wheels did.
"""

import logging
import math
import os
import threading
import time

from .hardware import HardwareError

log = logging.getLogger("claudebot.stepper")

# GPIO numbers for IN1 to IN4 on each driver board.
LEFT_PINS = (5, 6, 13, 19)
RIGHT_PINS = (12, 16, 20, 21)
SIDES = ("left", "right")

STEPS_PER_TURN = 2037.9     # full steps for one turn of the output shaft
TOP_RATE = 500              # steps per second at speed 100. Beyond this they lose steps
START_RATE = 150            # slow enough to start from rest
RAMP = 40                   # steps spent speeding up, and again slowing down
PHASES = (0b0011, 0b0110, 0b1100, 0b1001)   # two coils at a time, for the most strength

GUARD_EVERY = 0.05          # seconds between obstacle checks
STEER = 0.04                # how hard to steer back per degree off course
STEER_MAX = 0.3
TURN_TOLERANCE = 2.5        # degrees
STUCK_SHARE = 0.5           # turning less than this share of what was asked means slipping


class LgpioCoils:
    """Switches the eight coil wires."""

    def __init__(self):
        import lgpio
        self._lg = lgpio
        self._chip = lgpio.gpiochip_open(0)
        self._lead = {}
        for side, pins in zip(SIDES, (LEFT_PINS, RIGHT_PINS)):
            lgpio.group_claim_output(self._chip, list(pins), [0, 0, 0, 0])
            self._lead[side] = pins[0]

    def write(self, side, bits):
        self._lg.group_write(self._chip, self._lead[side], bits)


class Wheel:
    """One motor: which coils are on, and how far it has turned."""

    def __init__(self, coils, side, reverse):
        self._coils, self._side = coils, side
        self._sign = -1 if reverse else 1
        self._phase = 0
        self.steps = 0      # forward is positive

    def step(self, direction):
        self._phase = (self._phase + direction * self._sign) % 4
        self._coils.write(self._side, PHASES[self._phase])
        self.steps += direction

    def off(self):
        self._coils.write(self._side, 0)


class Job:
    """One movement, in steps per wheel."""

    def __init__(self, steps, rate, guarded, straight):
        self.steps = steps
        self.rate = rate
        self.guarded = guarded
        self.straight = straight
        self.cancel = threading.Event()
        self.thread = None
        self.result = None


class StepperBank:
    """The robot's two wheels."""

    def __init__(self, cfg, guard=None, coils=None, gyro=None):
        self.cfg = cfg
        self.guard = guard
        self.gyro = gyro
        self.error = "Still starting up"
        self.hat = None                 # set once connected, like MotorBank
        self._coils = coils
        self._wheels = {}
        self._job = None
        self._stops = 0
        self._admin = threading.Lock()
        if gyro:
            gyro.moving = self.moving

    # ---- the parts of MotorBank that other code relies on ------------------------------------

    alive = True

    def connect(self):
        coils = self._coils or LgpioCoils()
        reverse = self.cfg["REVERSE_WHEELS"].split(",")
        self._wheels = {side: Wheel(coils, side, side in reverse) for side in SIDES}
        for wheel in self._wheels.values():
            wheel.off()
        self.hat = coils
        self.error = None
        log.info("Stepper motors ready")

    def moving(self):
        return self._job is not None and self._job.thread.is_alive()

    def scan(self):
        """Steppers can't be detected, so there is nothing to look for."""

    @staticmethod
    def voltage():
        return None

    def position(self, port):
        wheel = self._wheels.get(str(port).lower())
        return None if wheel is None else round(wheel.steps * 360 / STEPS_PER_TURN)

    def describe(self):
        return {side: {"connected": self.hat is not None, "role": side,
                       "type": "stepper (can't be detected, so test it)",
                       "position_degrees": self.position(side)} for side in SIDES}

    # ---- working out steps -----------------------------------------------------------------

    def _steps_per_cm(self):
        return STEPS_PER_TURN / (math.pi * self.cfg["WHEEL_MM"] / 10)

    def _steps_per_degree(self):
        """Steps each wheel takes to turn the robot by one degree on the spot."""
        return math.pi * self.cfg["WHEEL_GAP_MM"] / 10 / 360 * self._steps_per_cm()

    def _rate(self, speed):
        speed = min(abs(float(speed)), self.cfg["MAX_SPEED"])
        return max(1.0, speed) / 100 * TOP_RATE

    @staticmethod
    def _duration(steps, rate):
        """Seconds a move takes, including speeding up and slowing down."""
        slow = min(rate, START_RATE)
        ramp = min(RAMP, steps / 2)
        return (steps - 2 * ramp) / rate + 4 * ramp / (rate + slow)

    # ---- moves -----------------------------------------------------------------------------

    def travel(self, forward_cm=None, turn_degrees=None, speed=100, wait=True):
        """Go a distance (negative is backward) or turn on the spot (positive is right)."""
        if (forward_cm is None) == (turn_degrees is None):
            raise HardwareError("Give either forward_cm or turn_degrees")
        rate = self._rate(speed)
        if forward_cm is not None:
            count = float(forward_cm) * self._steps_per_cm()
            return self._start({"left": count, "right": count}, rate, wait)
        turn = float(turn_degrees)
        count = turn * self._steps_per_degree()
        before = self.gyro.heading() if self.gyro else None
        stops = self._stops
        result = self._start({"left": count, "right": -count}, rate, wait)
        if not wait or before is None or not result["finished"]:
            return result
        return self._finish_turn(turn, before, rate, result, stops)

    def _finish_turn(self, wanted, before, rate, result, stops):
        """Use the gyro to check a turn and nudge it closer, unless someone pressed stop."""
        for attempt in range(3):
            time.sleep(0.15)    # let the body settle
            now = self.gyro.heading()
            if now is None:
                return result
            turned = now - before
            result["gyro_turned_degrees"] = round(turned)
            left = wanted - turned
            if abs(left) <= TURN_TOLERANCE:
                return result
            if attempt == 0 and abs(turned) < abs(wanted) * STUCK_SHARE and abs(wanted) >= 10:
                break
            if attempt == 2 or abs(left) > 60:
                break
            count = left * self._steps_per_degree()
            nudge = self._start({"left": count, "right": -count}, min(rate, 250), True, stops)
            if not nudge["finished"]:
                return {**nudge, "gyro_turned_degrees": round(turned)}
        result.update(finished=False, why=(
            f"the gyro says it turned {turned:.0f} of {wanted:.0f} degrees, "
            "so the wheels are slipping or something is in the way"))
        return result

    def drive(self, left, right, seconds=None, degrees=None, wait=True):
        """Run the wheels at separate speeds for a time, or until the faster one turns so far."""
        if self.error:
            raise HardwareError(self.error)
        if (seconds is None) == (degrees is None):
            raise HardwareError("Give either seconds or degrees")
        speeds = {"left": float(left), "right": float(right)}
        fastest = max(abs(s) for s in speeds.values())
        if fastest < 1:
            raise HardwareError("Every speed was zero, so there is nothing to move")
        rate = self._rate(fastest)
        if seconds is not None:
            if not 0 < float(seconds) <= self.cfg["MAX_MOVE_SECONDS"]:
                raise HardwareError(
                    f"seconds must be above 0 and at most {self.cfg['MAX_MOVE_SECONDS']}")
            count = rate * float(seconds)
            count -= max(0, self._duration(count, rate) - float(seconds)) * rate
        else:
            count = abs(float(degrees)) / 360 * STEPS_PER_TURN
        return self._start({s: count * v / fastest for s, v in speeds.items()}, rate, wait)

    def move(self, speeds, seconds=None, degrees=None, wait=True):
        """Run wheels by name, for example {"left": 40}."""
        clean = {str(k).lower(): v for k, v in speeds.items()}
        for side in clean:
            if side not in SIDES:
                raise HardwareError(f"There is no motor called {side}. Use left and right")
        return self.drive(clean.get("left", 0), clean.get("right", 0), seconds, degrees, wait)

    def _start(self, steps, rate, wait, stops=None):
        """Begin a move. With `stops`, only if nobody has pressed stop since that count."""
        if self.error:
            raise HardwareError(self.error)
        steps = {side: int(round(n)) for side, n in steps.items()}
        most = max(abs(n) for n in steps.values())
        if most == 0:
            raise HardwareError("That move is too small to do anything")
        limit = self.cfg["MAX_MOVE_SECONDS"]
        needs = self._duration(most, rate)
        if needs > limit * 1.05 + 0.2:
            raise HardwareError(f"That would take {needs:.0f} seconds and the limit is {limit}. "
                                "Do it in smaller moves")
        guarded = steps["left"] + steps["right"] > most * 0.1
        if guarded and self.guard:
            reason = self.guard()
            if reason:
                raise HardwareError(f"Not moving forward: {reason}")
        job = Job(steps, rate, guarded, steps["left"] == steps["right"])
        with self._admin:
            if stops is not None and stops != self._stops:
                return {"finished": False, "why": "stopped early"}
            self._cancel()
            job.thread = threading.Thread(target=self._run, args=(job,), daemon=True)
            self._job = job
            job.thread.start()
        if not wait:
            return {"finished": False, "why": "started, still moving"}
        job.thread.join()
        return job.result

    def _cancel(self):
        if self._job:
            self._job.cancel.set()
            self._job.thread.join(timeout=3)

    def stop(self):
        """Stop now. The running job switches the coils off as it ends."""
        self._stops += 1
        job = self._job
        if job:
            job.cancel.set()
        with self._admin:
            self._cancel()

    def _run(self, job):
        why = "done"
        begin = {side: wheel.steps for side, wheel in self._wheels.items()}
        course = self.gyro.heading() if self.gyro and job.straight else None
        try:
            # Steady timing matters more here than anywhere else. Fine without it, just rougher.
            os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(5))
        except (OSError, AttributeError):
            pass
        try:
            why = self._pulse(job, course) or why
        except Exception as exc:
            log.exception("Move failed")
            why = str(exc)
        finally:
            for wheel in self._wheels.values():
                wheel.off()     # they run hot and drain the battery if left on
        gone = {side: wheel.steps - begin[side] for side, wheel in self._wheels.items()}
        job.result = {"finished": why == "done", "why": why,
                      "wheel_cm": {s: round(n / self._steps_per_cm(), 1) for s, n in gone.items()}}

    def _pulse(self, job, course):
        """Send the steps. Returns why it ended early, or None."""
        most = max(abs(n) for n in job.steps.values())
        share = {s: abs(n) / most for s, n in job.steps.items()}
        way = {s: 1 if n > 0 else -1 for s, n in job.steps.items()}
        owed = {s: 0.0 for s in SIDES}
        slowest = min(job.rate, START_RATE)
        steer = {s: 1.0 for s in SIDES}
        due = check = time.monotonic()
        for i in range(most):
            if job.cancel.is_set():
                return "stopped early"
            now = time.monotonic()
            if now >= check:
                check = now + GUARD_EVERY
                if job.guarded and self.guard:
                    reason = self.guard()
                    if reason:
                        return f"stopped for safety: {reason}"
                if course is not None:
                    steer = self._steer(course, way["left"])
            for side in SIDES:
                owed[side] += share[side] * steer[side]
                if owed[side] >= 0.9999:
                    owed[side] -= 1
                    self._wheels[side].step(way[side])
            edge = min(i, most - 1 - i, RAMP) / RAMP
            due += 1 / (slowest + (job.rate - slowest) * edge)
            wait = due - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            else:
                due -= wait     # late: carry on from here, since rushing would lose steps
        return None

    def _steer(self, course, way):
        """Slow one wheel a little to hold a straight line."""
        heading = self.gyro.heading()
        if heading is None:
            return {"left": 1.0, "right": 1.0}
        off = (heading - course) * way      # positive: drifted right, so ease off the left wheel
        ease = min(STEER_MAX, abs(off) * STEER)
        return {"left": 1 - ease if off > 0 else 1.0, "right": 1 - ease if off < 0 else 1.0}
