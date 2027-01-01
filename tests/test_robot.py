"""Runs the real buildhat library and all of ClaudeBot's services against the fake HAT."""

import http.cookiejar
import io
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import buildhat  # noqa: E402
from fake_hat import FakeHat  # noqa: E402
from robot import config, daemon, mcp_server, ultrasonic  # noqa: E402
from robot.client import Robot, RobotError  # noqa: E402

MEDIUM = 0x30
LEGO = {"BODY": "lego", "MAX_SPEED": 60, "MAX_MOVE_SECONDS": 10, "RADIO": "off", "MESH": "off"}
with open(os.path.join(os.path.dirname(buildhat.__file__), "data", "version")) as f:
    FIRMWARE = int(f.read())


class FakePins:
    """An ultrasonic sensor whose distance the test chooses. None means unplugged."""

    def __init__(self):
        self.cm = 150

    def ping(self):
        return None if self.cm is None else self.cm / ultrasonic.CM_PER_NS


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    hat = FakeHat(FIRMWARE, {0: MEDIUM, 1: MEDIUM, 2: MEDIUM, 3: MEDIUM})
    daemon.PROGRAM_DIR = str(tmp_path_factory.mktemp("programs"))
    cfg, _ = config.validate(LEGO)
    service = daemon.Service(cfg, hat.path)
    pins = FakePins()
    service.sonar = ultrasonic.Ultrasonic(pins, cfg["STOP_DISTANCE_CM"])
    service.camera.photo = lambda: jpeg()
    daemon.Handler.service = service
    server = daemon.ThreadingHTTPServer(("127.0.0.1", 0), daemon.Handler)
    daemon.PORT = server.server_port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    robot = Robot(f"http://127.0.0.1:{server.server_port}")
    for _ in range(600):    # a few seconds as a rule, but much longer on a busy computer
        if service.bank.error is None and len(service.bank._motors) == 4:
            break
        time.sleep(0.1)
    else:
        pytest.fail(f"The simulated Build HAT didn't start: {service.bank.error}")
    return type("World", (), dict(hat=hat, service=service, pins=pins, robot=robot, cfg=cfg))


@pytest.fixture(autouse=True)
def reset(world):
    world.cfg["ULTRASONIC"] = "off"
    world.pins.cm = 150
    for m in world.hat.motors.values():
        m.jammed = False
    yield
    world.robot.stop()
    time.sleep(0.4)


def jpeg():
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (320, 240), (200, 40, 40)).save(out, "JPEG")
    return out.getvalue()


def moving(world):
    return [p for p, m in world.hat.motors.items() if abs(m.target) > 0]


def test_status(world):
    s = world.robot.status()
    assert s["ready"] and s["volts"] == 8.1 and not s["problems"]
    assert all(m["connected"] for m in s["motors"].values())


def test_timed_drive_goes_forward_and_stops(world):
    before = {p: m.pos for p, m in world.hat.motors.items()}
    r = world.robot.drive(40, 40, seconds=1)
    assert r["finished"]
    assert all(250 < v < 480 for v in r["turned_degrees"].values()), r
    moved = {p: m.pos - before[p] for p, m in world.hat.motors.items()}
    assert moved[0] < 0 and moved[2] < 0 and moved[1] > 0 and moved[3] > 0  # A and C reversed
    assert not moving(world)


@pytest.mark.parametrize("speed", [20, 60, -40])
def test_degrees_are_accurate(world, speed):
    r = world.robot.drive(speed, speed, degrees=360)
    assert r["finished"]
    time.sleep(0.3)
    for turned in r["turned_degrees"].values():
        assert abs(abs(turned) - 360) <= 15 and (turned > 0) == (speed > 0), r


def test_stop_interrupts_a_move(world):
    out = {}
    t = threading.Thread(target=lambda: out.update(world.robot.drive(50, 50, seconds=8)))
    t.start()
    time.sleep(0.6)
    assert moving(world)
    began = time.monotonic()
    world.robot.stop()
    assert not moving(world)
    assert time.monotonic() - began < 0.7
    t.join(3)
    assert out["why"] == "stopped early"


def test_new_move_replaces_old_one(world):
    world.robot.drive(30, 30, seconds=8, wait=False)
    time.sleep(0.3)
    r = world.robot.motors({"B": -30}, seconds=0.5)
    assert r["finished"] and r["turned_degrees"]["B"] < 0
    assert not moving(world)


def test_jammed_motor_is_cut_off(world):
    world.hat.motors[1].jammed = True
    r = world.robot.motors({"B": 40}, degrees=720)
    assert not r["finished"] and "jammed" in r["notes"][0]
    assert not moving(world)


def test_unplugged_mid_move_then_replugged(world):
    world.robot.motors({"D": 40}, seconds=5, wait=False)
    time.sleep(0.4)
    world.hat.unplug(3)
    time.sleep(3.5)
    with pytest.raises(RobotError, match="No motor is plugged into port D"):
        world.robot.motors({"D": 40}, seconds=1)
    world.hat.plug(3, MEDIUM)
    time.sleep(3.5)
    assert world.robot.motors({"D": 40}, seconds=0.5)["finished"]


def test_speed_is_capped(world):
    world.robot.motors({"B": 100}, seconds=5, wait=False)
    time.sleep(0.2)
    assert world.hat.motors[1].target == 60


@pytest.mark.parametrize("args", [
    dict(seconds=99), dict(seconds=0), dict(), dict(seconds=1, degrees=90), dict(seconds=-1)])
def test_bad_moves_are_refused(world, args):
    with pytest.raises(RobotError):
        world.robot.drive(30, 30, **args)
    assert not moving(world)


def test_ultrasonic_stops_forward_motion(world):
    world.cfg["ULTRASONIC"] = "on"
    out = {}
    t = threading.Thread(target=lambda: out.update(world.robot.drive(40, 40, seconds=8)))
    t.start()
    time.sleep(0.6)
    world.pins.cm = 12
    began = time.monotonic()
    t.join(3)
    assert "12 cm ahead" in out["why"] and time.monotonic() - began < 0.6
    with pytest.raises(RobotError, match="Not moving forward"):
        world.robot.drive(40, 40, seconds=1)
    assert world.robot.drive(-30, -30, seconds=0.4)["finished"]   # may back away
    assert world.robot.drive(30, -30, seconds=0.4)["finished"]    # may turn


def test_dead_ultrasonic_blocks_forward(world):
    world.cfg["ULTRASONIC"] = "on"
    world.pins.cm = None
    time.sleep(1.3)
    with pytest.raises(RobotError, match="isn't answering"):
        world.robot.drive(40, 40, seconds=1)


def test_program_runs_and_is_limited(world):
    r = world.robot.run_program(
        "from robot import Robot\nr = Robot()\nprint(r.drive(30, 30, seconds=0.5)['finished'])\n"
        "import os; print('token' in str(os.environ).lower())")
    assert r["output"].split() == ["True", "False"] and r["exit_code"] == 0
    r = world.robot.run_program(
        "from robot import Robot\nr = Robot()\nwhile True: r.drive(30, 30, seconds=1)", timeout=2)
    assert "limit" in r["why"]
    assert not moving(world)
    assert "ZeroDivisionError" in world.robot.run_program("1/0")["output"]


def test_stop_kills_program(world):
    out = {}
    t = threading.Thread(target=lambda: out.update(world.robot.run_program(
        "from robot import Robot\nr = Robot()\nwhile True: r.drive(30, 30, seconds=1)")))
    t.start()
    time.sleep(1.5)
    world.robot.stop()
    t.join(4)
    assert out["why"] == "stopped early" and not moving(world)


def test_mcp_tools(world, tmp_path):
    mcp_server.NOTES = str(tmp_path / "notes.md")

    def call(name, **args):
        return mcp_server.handle(world.robot, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                               "params": {"name": name, "arguments": args}})["result"]
    assert call("look")["content"][0]["type"] == "image"
    r = call("drive", left=30, right=30, seconds=0.3, then_look=True)
    assert [c["type"] for c in r["content"]] == ["text", "image"]
    assert call("drive", left=30)["isError"]
    assert call("nope")["isError"]
    for i in range(400):
        call("remember", note=f"note {i} " + "x" * 60)
    notes = open(mcp_server.NOTES).read()
    assert "note 399" in notes and "note 0 " not in notes and len(notes) < 8100


def test_settings_file_parsing():
    v = config.parse_text('\ufeff# hi\r\nWIFI_NAME=My Net\r\nWIFI_PASSWORD=a#b=c "d\r\n'
                          'MOTOR_A = arm\r\nMAX_SPEED=900\r\nREVERSE_MOTORS=\r\n')
    assert v["WIFI_NAME"] == "My Net" and v["WIFI_PASSWORD"] == 'a#b=c "d'
    cfg, problems = config.validate(v)
    assert cfg["MOTOR_A"] == "other" and cfg["MAX_SPEED"] == 90 and cfg["REVERSE_MOTORS"] == ""
    assert len(problems) == 2
    cfg, problems = config.validate({"BODY": "lego", "ULTRASONIC": "on",
                                     "ULTRASONIC_TRIG_PIN": "4"})
    assert cfg["ULTRASONIC"] == "off" and problems


def test_shipped_settings_file_is_valid():
    path = os.path.join(os.path.dirname(__file__), "..", "image", "files", "claudebot.txt")
    with open(path, encoding="utf-8") as f:
        cfg, problems = config.validate(config.parse_text(f.read()))
    assert not problems and cfg == config.DEFAULTS
