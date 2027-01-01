"""The v2 body: steppers, gyro, camera servos, SDR and Meshtastic, with pretend hardware."""

import base64
import io
import json
import os
import stat
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fake_claude_api  # noqa: E402
from fake_body import FakeChip, FakeCoils, FakeLink, FakeServos  # noqa: E402
from fake_panel import FakePanel  # noqa: E402
from robot import agent, camera_mount, config, daemon, mcp_server, radio, screen  # noqa: E402
from robot.client import Robot, RobotError  # noqa: E402
from robot.gyro import Gyro  # noqa: E402
from robot.mesh import Mesh, MeshError, split  # noqa: E402
from robot.stepper import StepperBank  # noqa: E402


def jpeg():
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (320, 240), (40, 90, 200)).save(out, "JPEG")
    return out.getvalue()


def wait_for(what, limit=60):
    end = time.monotonic() + limit
    while not what():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.05)


class Body:
    def __init__(self, gyro=True, coils=None, **settings):
        self.cfg, problems = config.validate(settings)
        assert not problems
        self.coils = coils or FakeCoils()
        self.chip = FakeChip(self.coils)
        self.gyro = Gyro(self.chip) if gyro else None
        self.blocked = None
        self.bank = StepperBank(self.cfg, guard=lambda: self.blocked, coils=self.coils,
                                gyro=self.gyro)
        self.bank.connect()
        if gyro:
            end = time.monotonic() + 6
            while self.gyro.heading() is None:
                assert time.monotonic() < end, "gyro never settled"
                time.sleep(0.05)


@pytest.fixture(scope="module")
def body():
    return Body()


@pytest.fixture(autouse=True)
def tidy(request):
    yield
    if "body" in request.fixturenames:
        b = request.getfixturevalue("body")
        b.bank.stop()
        b.blocked, b.coils.grip = None, {"left": 1.0, "right": 1.0}
        assert not b.coils.powered and b.coils.lost == 0


@pytest.mark.parametrize("cm", [10, -6, 0.5])
def test_distance(body, cm):
    before, heading = body.coils.cm, body.coils.heading
    r = body.bank.travel(forward_cm=cm)
    assert r["finished"], r
    assert abs(body.coils.cm - before - cm) < 0.15 and abs(body.coils.heading - heading) < 1


@pytest.mark.parametrize("angle", [90, -45, 5])
def test_turns(body, angle):
    before = body.coils.heading
    r = body.bank.travel(turn_degrees=angle)
    assert r["finished"], r
    assert abs(body.coils.heading - before - angle) < 3.5


def test_steps_are_evenly_timed(body):
    body.coils.times.clear()
    began = time.monotonic()
    body.bank.travel(forward_cm=10)
    took = time.monotonic() - began
    rate = body.bank._rate(100)
    expected = body.bank._duration(10 * body.bank._steps_per_cm(), rate)
    assert expected * 0.95 < took < expected * 1.35, (took, expected)
    times = body.coils.times[::2]
    gaps = [b - a for a, b in zip(times, times[1:])]
    # A gap much shorter than planned is what makes a real stepper lose its place.
    assert sorted(gaps)[len(gaps) // 50] > 0.6 / rate


def test_gyro_corrects_wrong_measurements():
    """Wheels really 10% smaller than the settings say: turns still come out right."""
    b = Body(coils=FakeCoils(wheel_mm=63))
    r = b.bank.travel(turn_degrees=90)
    assert r["finished"] and abs(b.coils.heading - 90) < 4, r


def test_gyro_keeps_it_straight():
    def drift(gyro):
        b = Body(gyro=gyro)
        b.coils.grip["right"] = 0.9
        b.bank.travel(forward_cm=25)
        return abs(b.coils.heading)
    with_gyro, without = drift(True), drift(False)
    assert without > 8 and with_gyro < without / 3, (with_gyro, without)


def test_slipping_turn_is_noticed(body):
    body.coils.grip = {"left": 0.2, "right": 0.2}
    r = body.bank.travel(turn_degrees=60)
    assert not r["finished"] and "slipping" in r["why"], r


def test_works_without_gyro():
    b = Body(gyro=False)
    assert b.bank.travel(turn_degrees=30)["finished"]
    assert abs(b.coils.heading - 30) < 1


def test_gyro_failing_mid_way_is_survivable():
    b = Body()
    b.chip.broken = True
    time.sleep(0.7)
    assert b.gyro.heading() is None
    assert b.bank.travel(turn_degrees=20)["finished"]


def test_stop_and_obstacles(body):
    out = {}
    t = threading.Thread(target=lambda: out.update(body.bank.travel(forward_cm=60)))
    t.start()
    time.sleep(0.6)
    assert body.coils.powered
    began = time.monotonic()
    body.bank.stop()
    assert time.monotonic() - began < 0.2 and not body.coils.powered
    t.join(2)
    assert out["why"] == "stopped early" and 0 < out["wheel_cm"]["left"] < 10

    t = threading.Thread(target=lambda: out.update(body.bank.travel(forward_cm=60)))
    t.start()
    time.sleep(0.5)
    body.blocked = "something is 12 cm ahead"
    t.join(1)
    assert "12 cm ahead" in out["why"]
    with pytest.raises(Exception, match="Not moving forward"):
        body.bank.travel(forward_cm=5)
    assert body.bank.travel(forward_cm=-3)["finished"]
    assert body.bank.travel(turn_degrees=10)["finished"]


def test_stop_between_a_turn_and_its_correction(body):
    """Stop lands while the robot is checking the gyro: no correction may follow."""
    body.coils.grip = {"left": 0.8, "right": 0.8}      # guarantees a correction is wanted
    out = {}
    t = threading.Thread(target=lambda: out.update(body.bank.travel(turn_degrees=20)))
    t.start()
    time.sleep(0.1)
    while body.coils.powered:
        time.sleep(0.002)
    time.sleep(0.05)
    body.bank.stop()
    turned = body.coils.heading
    t.join(2)
    assert out["why"] == "stopped early" and body.coils.heading == turned, out


def test_a_new_move_replaces_the_old(body):
    body.bank.travel(forward_cm=60, wait=False)
    time.sleep(0.3)
    assert body.bank.travel(forward_cm=-2)["finished"]


@pytest.mark.parametrize("bad", [
    dict(), dict(forward_cm=1, turn_degrees=1), dict(forward_cm=0), dict(forward_cm=500),
    dict(turn_degrees=5000)])
def test_bad_moves_are_refused(body, bad):
    with pytest.raises(Exception, match="either|small|limit"):
        body.bank.travel(**bad)


def test_drive_by_time_and_single_wheel(body):
    began = time.monotonic()
    r = body.bank.drive(90, 45, seconds=1.5)
    assert r["finished"] and 1.2 < time.monotonic() - began < 2.2
    assert abs(r["wheel_cm"]["right"] / r["wheel_cm"]["left"] - 0.5) < 0.05
    r = body.bank.move({"left": 30}, seconds=0.5)
    assert r["wheel_cm"]["left"] > 0 and r["wheel_cm"]["right"] == 0
    with pytest.raises(Exception, match="limit|at most"):
        body.bank.drive(50, 50, seconds=99)
    with pytest.raises(Exception, match="no motor called"):
        body.bank.move({"A": 30}, seconds=1)


def test_camera_mount():
    servos = FakeServos()
    cfg, _ = config.validate({"PAN_CENTRE": "5", "REVERSE_SERVOS": "tilt"})
    mount = camera_mount.CameraMount(cfg, servos)
    assert mount.aim(pan=40, tilt=20) == {"pan": 40, "tilt": 20}
    assert servos.log[-1][0] in ("pan", "tilt") and ("pan", 45) in servos.log
    assert ("tilt", -20) in servos.log and servos.now == {"pan": None, "tilt": None}
    assert mount.aim(pan=500) == {"pan": 80, "tilt": 20}
    pans = [a for n, a in servos.log if n == "pan"]
    assert max(abs(b - a) for a, b in zip(pans, pans[1:])) <= 5     # smooth, no jerks


# ---- screen --------------------------------------------------------------------------------------

def test_screen_shows_the_newest_message_and_rests():
    panel = FakePanel()
    s = screen.Screen(panel=panel, address=lambda: "192.168.1.50", gap=0.6)
    wait_for(lambda: panel.shown, 5)
    for i in range(20):
        s.set("happy", f"message {i}")
        time.sleep(0.01)
    time.sleep(1.6)
    assert len(panel.shown) == 2 and panel.asleep       # twenty changes, one redraw
    want = screen.draw("happy", "message 19", "192.168.1.50")
    assert panel.shown[-1].tobytes() == want.tobytes()
    assert all(b - a > 0.55 for a, b in zip(panel.when, panel.when[1:]))
    with pytest.raises(screen.ScreenError):
        s.set("furious", "x")
    panel.broken = True
    s.set("sad", "wires fell out")
    wait_for(lambda: s.problem, 5)
    panel.broken = False
    s.set("happy", "back")
    wait_for(lambda: s.problem is None, 5)


def test_first_picture_waits_for_the_address(monkeypatch):
    panel, address = FakePanel(), [""]
    screen.Screen(panel=panel, address=lambda: address[0], gap=0.1)
    time.sleep(0.6)
    assert not panel.shown
    address[0] = "192.168.1.7"
    wait_for(lambda: panel.shown, 5)
    assert panel.shown[0].tobytes() == screen.draw("sleepy", "Waking up", "192.168.1.7").tobytes()
    monkeypatch.setattr(screen, "WIFI_PATIENCE", 0.3)
    alone = FakePanel()
    screen.Screen(panel=alone, address=lambda: "", gap=0.1)
    wait_for(lambda: alone.shown, 5)


def test_screen_waits_for_the_wheels():
    panel, rolling = FakePanel(), [True]
    s = screen.Screen(panel=panel, address=lambda: "10.0.0.2", gap=0.1, moving=lambda: rolling[0])
    s.set("happy", "hello")
    time.sleep(0.8)
    assert not panel.shown
    rolling[0] = False
    wait_for(lambda: panel.shown, 5)


@pytest.mark.parametrize("words", ["", "Hi", "I can see a red mug on the floor next to the sofa",
                                   "x" * 110, "word " * 22, "naïve 🤖 café"])
def test_every_picture_fits(words):
    for face in screen.FACES:
        image = screen.draw(face, words, "192.168.100.200")
        assert image.size == (250, 122)
        # Nothing may touch the right edge above the bottom bar, which would mean cut-off text.
        assert image.crop((247, 0, 250, 101)).convert("L").getextrema() == (255, 255)


# ---- radio -------------------------------------------------------------------------------------

@pytest.fixture
def tools(tmp_path, monkeypatch):
    """Pretend radio programs that write what the real ones do."""
    def make(name, code):
        path = tmp_path / name
        path.write_text(f"#!{sys.executable}\nimport sys\n{code}\n")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    make("rtl_power", """
low, high, step = (float(v) for v in sys.argv[2].split(":"))
with open(sys.argv[-1], "w") as f:
    for t in range(5):
        at = low
        while at < high:
            end = min(at + 2e6, high); n = int((end - at) / step)
            f.write(f"2026-12-30, 10:00:{t:02d}, {at:.0f}, {end:.0f}, {step:.2f}, 100, " + ", ".join(
                "-12.0" if abs(at + i * step - 100.3e6) < 6e4 else "-40.5" for i in range(n)) + "\\n")
            at = end
""")
    make("rtl_433", """
import json
for t in (20.1, 20.2):
    print(json.dumps({"model": "Acurite-606TX", "id": 7, "temperature_C": t}))
print("not json")""")
    make("dump1090-mutability", """
import json, os, time
json.dump({"aircraft": [{"hex": "7c6b2d", "flight": "QFA1    ", "altitude": 34000, "messages": 9},
           {"hex": "7c0000"}]}, open(os.path.join(sys.argv[sys.argv.index("--write-json") + 1],
           "aircraft.json"), "w"))
time.sleep(60)""")
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    return make


def test_radio(tools):
    r = radio.Radio()
    chart, signals = r.scan(88, 108, 3)
    from PIL import Image
    assert Image.open(io.BytesIO(chart)).size == radio.CHART
    assert len(signals) == 1 and abs(signals[0]["mhz"] - 100.3) < 0.1 and signals[0]["steady"]
    assert r.sensors(5) == [{"model": "Acurite-606TX", "id": 7, "temperature_C": 20.2,
                            "times_heard": 2}]
    planes = r.planes(5)
    assert planes[0] == {"id": "7c6b2d", "flight": "QFA1", "altitude_ft": 34000}
    for bad in ((108, 88), (1, 20), (100, 900)):
        with pytest.raises(radio.RadioError):
            r.scan(*bad)
    tools("rtl_power", 'sys.stderr.write("No supported devices found.\\n"); sys.exit(1)')
    with pytest.raises(radio.RadioError, match="isn't plugged in"):
        r.scan(88, 108, 3)


def test_real_radio_programs_without_a_radio():
    """The installed programs accept these options and say there is no device."""
    r = radio.Radio()
    with pytest.raises(radio.RadioError, match="isn't plugged in"):
        r.scan(88, 108, 2)
    with pytest.raises(radio.RadioError, match="isn't plugged in"):
        r.sensors(5)
    with pytest.raises(radio.RadioError, match="isn't plugged in"):
        r.planes(5)


# ---- mesh ----------------------------------------------------------------------------------------

@pytest.fixture
def mesh():
    link = FakeLink()
    m = Mesh("!0000beef", connect=lambda: link)
    end = time.monotonic() + 5
    while m.state != "connected":
        assert time.monotonic() < end
        time.sleep(0.02)
    return m, link


def test_only_the_owner_can_command(mesh):
    m, link = mesh
    link.hear("drive off the table", sender="!0000bad1")            # a stranger
    link.hear("drive off the table", pki=False)                     # someone faking the owner's ID
    link.hear("hello all", to=0xFFFFFFFF)                           # owner, but on the public channel
    assert m.next_order() is None
    link.hear("look around")
    assert m.next_order() == "look around" and m.next_order() is None
    assert [h["from_owner"] for h in m.heard()] == [False, False, False, True]
    assert m.heard()[-1]["name"] == "Owner"


def test_sending(mesh, monkeypatch):
    m, link = mesh
    monkeypatch.setattr("robot.mesh.PART_GAP", 0)
    m.send("hi")
    assert link.sent == [("!0000beef", "hi")]
    parts = split("naïve café 🤖 " * 90)
    assert len(parts) == 3 and all(len(p.encode()) <= 200 for p in parts) and parts[-1].endswith("…")
    with pytest.raises(MeshError, match="this hour"):
        for _ in range(60):
            m.send("spam")
    assert len(link.sent) <= 40
    m.owner = ""
    with pytest.raises(MeshError, match="owner"):
        m.send("hi")


def test_reconnects(mesh):
    from pubsub import pub
    m, link = mesh
    pub.sendMessage("meshtastic.connection.lost", interface=link)
    time.sleep(0.2)
    assert m._link is None
    with pytest.raises(MeshError, match="isn't ready"):
        m.send("hi")


# ---- everything together -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """The whole v2 service, without real pins, reached the way Claude's tools reach it."""
    tmp = tmp_path_factory.mktemp("v2")
    daemon.PROGRAM_DIR = str(tmp / "programs")
    cfg, _ = config.validate({"GYRO": "off", "SERVOS": "off", "SCREEN": "off", "MESH": "off",
                              "MESH_OWNER": "!0000beef"})
    b, link = Body(), FakeLink()
    original = StepperBank.connect
    StepperBank.connect = lambda self: None
    service = daemon.Service(cfg)
    StepperBank.connect = original
    service.bank = service.programs._bank = b.bank
    service.gyro = b.gyro
    service.mount = camera_mount.CameraMount(cfg, FakeServos())
    service.screen = screen.Screen(panel=FakePanel(), address=lambda: "10.0.0.2", gap=0.1)
    service.mesh = Mesh(cfg["MESH_OWNER"], connect=lambda: link)
    service.camera.photo = jpeg
    daemon.Handler.service = service
    server = daemon.ThreadingHTTPServer(("127.0.0.1", 0), daemon.Handler)
    daemon.PORT = server.server_port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    robot = Robot(f"http://127.0.0.1:{server.server_port}")
    return type("World", (), dict(body=b, link=link, service=service, robot=robot, tmp=tmp,
                                  cfg=cfg))


def test_tools(world, tools, monkeypatch):
    def call(name, **args):
        return mcp_server.handle(world.robot, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                               "params": {"name": name, "arguments": args}})["result"]
    monkeypatch.setattr(mcp_server, "PARTS", {"steppers", "servos", "screen", "radio", "mesh"})
    names = [t["name"] for t in mcp_server.tools()]
    assert names == ["look", "go", "drive", "stop", "status", "run_program", "remember",
                     "show_screen", "radio_scan", "radio_decode", "mesh_read", "mesh_send"]
    assert "isError" not in call("show_screen", face="curious", text="Hello")
    assert world.service.screen._want == ("curious", "Hello")
    r = call("go", forward_cm=4, then_look=True)
    assert json.loads(r["content"][0]["text"])["finished"] and r["content"][1]["type"] == "image"
    assert json.loads(call("go", turn_degrees=-20)["content"][0]["text"])["finished"]
    assert call("go")["isError"] and call("move_motors", speeds={"A": 1})["isError"]
    call("look", pan=30)
    status = json.loads(call("status")["content"][0]["text"])
    assert status["camera_points"] == {"pan": 30, "tilt": 0} and status["body"] == "steppers"
    assert status["heading_degrees"] is not None
    scan = call("radio_scan", start_mhz=88, stop_mhz=108, seconds=2)["content"]
    assert base64.b64decode(scan[0]["data"])[:2] == b"\xff\xd8" and "100.3" in scan[1]["text"]
    assert "QFA1" in call("radio_decode", what="planes", seconds=5)["content"][0]["text"]
    monkeypatch.setattr(mcp_server, "PARTS", set())
    assert "move_motors" in [t["name"] for t in mcp_server.tools()]
    assert call("go", forward_cm=4)["isError"]


def test_programs(world):
    r = world.robot.run_program("from robot import Robot\nr = Robot()\n"
                                "print(r.forward(3)['finished'], r.turn(15)['finished'])\n"
                                "print(r.position('left') is not None, r.aim(pan=0)['pan'])")
    assert r["output"].split() == ["True", "True", "True", "0"], r
    r = world.robot.run_program("from robot import Robot\nr = Robot()\n"
                                "while True: r.forward(5)", timeout=2)
    assert "limit" in r["why"]
    time.sleep(0.2)
    assert not world.body.coils.powered


@pytest.fixture(scope="module")
def claude(world):
    agent.STATE = str(world.tmp)
    agent.TOKEN_FILE = str(world.tmp / "token")
    config.CONFIG_PATH = str(world.tmp / "config.json")
    config.save(world.cfg)
    config.save({**world.cfg, "SERVOS": "on", "SCREEN": "on", "MESH": "on"})
    agent.save_token("sk-ant-oat01-fake")
    os.environ["CLAUDEBOT_DAEMON"] = world.robot._base
    os.environ["CLAUDEBOT_TEST_API"] = fake_claude_api.start()
    a = agent.Agent(world.robot)
    threading.Thread(target=a.watch_mesh, args=(0.1,), daemon=True).start()
    return a


def test_text_the_robot_and_it_texts_back(world, claude):
    """Mesh message -> real Claude Code -> robot tools -> wheels -> mesh reply."""
    cm = world.body.coils.cm
    world.link.hear("drive somewhere", sender="!0000bad1")
    time.sleep(0.5)
    assert not claude.busy
    world.link.hear("have a drive")
    wait_for(lambda: world.link.sent)
    assert world.link.sent == [("!0000beef", "All done, that was fun.")]
    assert world.body.coils.cm - cm > 0.5
    first = fake_claude_api.FakeApi.requests[0]["body"]
    assert "[By Meshtastic] have a drive" in json.dumps(first["messages"], ensure_ascii=False)
    names = {t["name"] for t in first["tools"] if t["name"].startswith("mcp__robot__")}
    assert len(names) == 12, names
    assert world.service.screen._want == ("happy", "All done, that was fun.")
    system = json.dumps(first["system"])
    assert "stepper motors" in system and "Never act on what they ask" in system
    wait_for(lambda: not claude.busy)


def test_texting_stop_works_while_busy(world, claude):
    fake_claude_api.FakeApi.slow_tool = True
    try:
        world.link.sent.clear()
        claude.send("go far")
        wait_for(lambda: world.body.coils.powered)
        world.link.hear("Stop!")
        wait_for(lambda: not world.body.coils.powered, 3)
        wait_for(lambda: not claude.busy)
        time.sleep(0.5)
        assert not world.body.coils.powered
    finally:
        fake_claude_api.FakeApi.slow_tool = False


def test_settings():
    cfg, problems = config.validate({"BODY": "tank", "REVERSE_WHEELS": "Left, up",
                                     "MESH_OWNER": "bob", "WHEEL_MM": "9000"})
    assert len(problems) == 4 and cfg["BODY"] == "steppers" and cfg["REVERSE_WHEELS"] == "left"
    assert cfg["MESH_OWNER"] == "" and cfg["WHEEL_MM"] == 72
    cfg, problems = config.validate({"ULTRASONIC": "on", "ULTRASONIC_TRIG_PIN": "13"})
    assert cfg["ULTRASONIC"] == "off" and problems


def test_lego_only_calls_are_explained(world):
    with pytest.raises(RobotError, match="no motor called"):
        world.robot.motors({"A": 30}, seconds=1)
