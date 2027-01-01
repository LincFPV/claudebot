# How it works

## One message, start to finish

```mermaid
sequenceDiagram
    participant You
    participant Page as web.py
    participant Agent as agent.py
    participant CC as Claude Code
    participant MCP as mcp_server.py
    participant D as daemon.py
    You->>Page: "Find something red"
    Page->>Agent: send
    Agent->>CC: run with the robot's prompt and tools
    CC->>MCP: look
    MCP->>D: GET /photo
    D-->>CC: a photo
    CC->>MCP: go, forward 12 cm
    MCP->>D: POST /travel
    D-->>CC: finished, or why it stopped
    CC-->>You: each step shows on the page as it happens
```

Claude Code runs without its usual tools, so it can't edit files or use a shell on the Pi. It only gets the robot's tools.

## Claude's tools

Claude is only told about parts that are fitted.

| Tool | What it does | Bodies |
| --- | --- | --- |
| `look` | Takes a photo. On v2 it can turn and tilt the camera first | Both |
| `go` | Drives a distance in cm, or turns by an angle | v2 |
| `drive` | Sets left and right wheel speeds for a time | Both |
| `move_motors` | Runs any motor by port, for arms and grippers | v1 |
| `stop` | Stops every motor and any running program | Both |
| `status` | Parts, positions, distance, limits and problems | Both |
| `run_program` | Runs a Python program that Claude wrote | Both |
| `remember` | Saves a note for future conversations | Both |
| `show_screen` | Shows a face and a few words on the e-paper screen | v2 |
| `radio_scan`, `radio_decode` | Listens with the software radio. It can't transmit | v2 |
| `mesh_read`, `mesh_send` | Reads Meshtastic messages, and texts the owner only | v2 |

Programs use a small library, and so can you:

```python
from robot import Robot

r = Robot()
for _ in range(4):
    r.forward(20)       # cm
    r.turn(90)          # degrees, positive is right
r.aim(pan=40, tilt=10)
print(r.distance_cm())
```

## Limits that don't depend on Claude

- **Only one program touches the hardware.** `daemon.py` checks every request, whoever sent it, so its limits hold for Claude, for Claude's programs and for the page.
- **Every move ends by itself.** Moves longer than 20 seconds are refused. You can change that in Settings.
- **Programs are fenced in.** They run as a separate user with no internet and no access to your token. They stop after a minute by default and five at most, and the motors stop when they end.
- **The distance sensor wins.** Forward moves stop short of an obstacle it can see. If the sensor stops answering, forward moves are refused.
- **One owner by radio.** Only an encrypted direct message from the owner's own Meshtastic node counts as an order.
- **Words in photos are scenery.** Claude is told that signs and screens it sees aren't instructions.

None of this senses a table edge, a stair or a pet. Someone still has to watch.

## Code tour

| File | Job |
| --- | --- |
| [`daemon.py`](../robot/daemon.py) | The hardware service. Runs Claude's programs too |
| [`stepper.py`](../robot/stepper.py) | v2 wheels: speeds up and slows down smoothly, counts steps and steers by the gyro |
| [`gyro.py`](../robot/gyro.py) | MPU-6050 heading. Works out which way up it's mounted |
| [`camera_mount.py`](../robot/camera_mount.py) | v2 camera servos |
| [`hardware.py`](../robot/hardware.py) | v1 Build HAT motors, with jam detection |
| [`camera.py`](../robot/camera.py), [`ultrasonic.py`](../robot/ultrasonic.py) | Photos and distance |
| [`screen.py`](../robot/screen.py) | Draws the e-paper face, at most every three minutes so the panel lasts |
| [`radio.py`](../robot/radio.py) | Software radio scans, planes and weather gadgets |
| [`mesh.py`](../robot/mesh.py) | Meshtastic texts |
| [`mcp_server.py`](../robot/mcp_server.py) | Offers the tools to Claude Code over MCP |
| [`client.py`](../robot/client.py) | The `Robot` library |
| [`agent.py`](../robot/agent.py), [`prompt.md`](../robot/prompt.md), [`prompt_steppers.md`](../robot/prompt_steppers.md) | Runs Claude Code and tells it what it is |
| [`web.py`](../robot/web.py), [`static/index.html`](../robot/static/index.html) | The phone page, with no frameworks |
| [`setup_boot.py`](../robot/setup_boot.py) | Applies `claudebot.txt` at start-up, then wipes the secrets from it |
| [`update.py`](../robot/update.py), [`recover.py`](../image/files/recover.py) | [Updates over Wi-Fi](updates.md), and going back if one fails |
| [`config.py`](../robot/config.py) | Checks settings, including pins that would clash |

The exact code inside the v1 release image is at the [`v1.0.0` tag](https://github.com/LincFPV/claudebot/tree/v1.0.0).

## Try it without a robot

You need Docker. In this project's folder, build the test container once:

```powershell
docker build -t claudebot-test tests
```

Then start the demo and open http://localhost:8088:

```powershell
docker run --rm -p 127.0.0.1:8088:8088 -v "${PWD}:/app:ro" claudebot-test /venv/bin/python tests/demo.py
```

Add `lego` to the end for v1. In **Settings**, save any made-up text as the token. The demo never contacts Anthropic: the replies are scripted, and the camera always shows the same made-up room.

## Run the tests

They use the real Claude Code program and the real Build HAT and Meshtastic libraries, with simulated hardware and a stand-in for Claude. No robot or account is needed.

```powershell
docker run --rm -v "${PWD}:/app:ro" claudebot-test sh tests/run.sh
```
