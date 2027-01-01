"""Runs a pretend robot and a fake Claude, to try the page with no hardware.

`python tests/demo.py` shows the stepper body, `python tests/demo.py lego` the Build HAT one.
The hardware is simulated, the camera always shows the same made-up room, and the replies are
scripted. Everything else is the real code, including Claude Code itself.
"""

import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fake_claude_api  # noqa: E402
from robot import agent, camera_mount, config, daemon, ultrasonic, web  # noqa: E402
from robot.client import Robot  # noqa: E402

tmp = tempfile.mkdtemp()
agent.STATE, agent.TOKEN_FILE = tmp, os.path.join(tmp, "token")
web.PASSWORD_FILE, config.CONFIG_PATH = os.path.join(tmp, "pw"), os.path.join(tmp, "config.json")
daemon.PROGRAM_DIR = os.path.join(tmp, "programs")
os.environ["CLAUDEBOT_TEST_API"] = fake_claude_api.start()

LOOP = "from robot import Robot\nr = Robot()\nfor _ in range(2):\n    {}\n    {}\nprint('Happy wiggle done')"
if "lego" in sys.argv:
    fake_claude_api.SCRIPT = [
        ("I'll take a look first.", "mcp__robot__look", {}),
        ("There's a red ball on a blue rug. Rolling closer.", "mcp__robot__drive",
         {"left": 40, "right": 40, "seconds": 1}),
        ("Found it! That deserves a little dance.", "mcp__robot__run_program",
         {"code": LOOP.format("r.drive(40, -40, seconds=0.4)", "r.drive(-40, 40, seconds=0.4)")}),
        ("It's a red ball on the blue rug, just left of the middle.", None, None),
    ]
    from fake_hat import FakeHat
    from test_robot import FIRMWARE, LEGO, MEDIUM, FakePins
    cfg, _ = config.validate({**LEGO, "ULTRASONIC": "on"})
    service = daemon.Service(cfg, FakeHat(FIRMWARE, {p: MEDIUM for p in range(4)}).path)
    service.sonar = ultrasonic.Ultrasonic(FakePins(), 20)
else:
    fake_claude_api.SCRIPT = [
        ("I'll take a look first.", "mcp__robot__look", {"pan": 0, "tilt": 0}),
        ("There's a red ball on a blue rug. Rug edges can stop my wheels, so I'll park just in "
         "front of it.", "mcp__robot__go", {"forward_cm": 12}),
        ("Found it! That deserves a little dance.", "mcp__robot__run_program",
         {"code": LOOP.format("r.turn(15)", "r.turn(-15)")}),
        ("And a smile for my screen.", "mcp__robot__show_screen",
         {"face": "happy", "text": "I found the red ball!"}),
        ("It's a red ball on the blue rug, a bit to the left of me.", None, None),
    ]
    from fake_body import FakeLink, FakeServos
    from fake_panel import FakePanel
    from robot import screen
    from robot.mesh import Mesh
    from robot.stepper import StepperBank
    from test_steppers import Body
    cfg, _ = config.validate({"GYRO": "on", "SERVOS": "on", "MESH_OWNER": "!0000beef"})
    body = Body()
    StepperBank.connect = lambda self: None
    service = daemon.Service({**cfg, "GYRO": "off", "SERVOS": "off", "SCREEN": "off", "MESH": "off"})
    service.bank = service.programs._bank = body.bank
    service.gyro, service.mount = body.gyro, camera_mount.CameraMount(cfg, FakeServos())
    service.screen = screen.Screen(panel=FakePanel())
    link = FakeLink()
    service.mesh = Mesh(cfg["MESH_OWNER"], connect=lambda: link)
service.problems = []
config.save(cfg)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo-view.jpg"), "rb") as f:
    view = f.read()
service.camera.photo = lambda: view
daemon.Handler.service = service
threading.Thread(target=daemon.ThreadingHTTPServer(
    ("127.0.0.1", daemon.PORT), daemon.Handler).serve_forever, daemon=True).start()

web.Handler.auth, web.Handler.robot = web.Auth(), Robot()
web.Handler.agent = agent.Agent(web.Handler.robot)
threading.Thread(target=web.Handler.agent.watch_mesh, daemon=True).start()
print("Open http://localhost:8088")
web.ThreadingHTTPServer(("", 8088), web.Handler).serve_forever()
