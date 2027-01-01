<div align="center">

# ClaudeBot

**A small robot that Claude drives.**

Claude Code runs on a Raspberry Pi inside the robot. It takes a photo whenever it wants one, moves the wheels, and writes and runs its own Python programs. You talk to it from a web page on your phone.

[![Tests](https://github.com/LincFPV/claudebot/actions/workflows/tests.yml/badge.svg)](https://github.com/LincFPV/claudebot/actions/workflows/tests.yml)

<img src="docs/images/v2/looking-around.gif" width="640" alt="Render of ClaudeBot v2 turning its camera head from side to side">

**[Visit the website: claudebot.polarisnet.xyz](https://claudebot.polarisnet.xyz)**

[Build v2](docs/v2/README.md) · [Build v1](docs/v1-lego.md) · [How it works](docs/how-it-works.md) · [Updates](docs/updates.md) · [Long range over LoRa](docs/long-range-lora.md)

</div>

## Two robots, one brain

| | [v1, LEGO](docs/v1-lego.md) | [v2, 3D printed](docs/v2/README.md) |
| --- | --- | --- |
| **Status** | Built and driving | Being printed now |
| **Body** | Whatever you build from LEGO Technic | 14 kinds of printed part, about 13 × 18 × 18 cm |
| **Wheels** | Up to four LEGO motors on a Raspberry Pi Build HAT | Two 28BYJ-48 steppers, about 5 cm a second |
| **Camera** | Ribbon camera or USB webcam | USB webcam on a head that turns and tilts |
| **Senses** | Optional distance sensor | Distance sensor and gyro |
| **Extras** | | E-paper face, software radio, Meshtastic LoRa radio |
| **Power** | 8 V supply | USB power bank |
| **Ready-made image** | [Download from Releases](https://github.com/LincFPV/claudebot/releases/tag/v1.0.0) | [Build it with Docker](docs/build-the-image.md) |

Both bodies run the same software. One line in a settings file says which body it's in.

<p align="center">
<img src="docs/images/v2/exploded.jpg" width="290" alt="Exploded render of v2, with the camera at the top and the wheels and power bank at the bottom">
<img src="docs/images/v2/inside.jpg" width="520" alt="Render of v2 with the lid off, showing the Raspberry Pi and radio on the deck">
</p>

## What it does

You type something like "find something red". Claude looks, decides, moves and looks again until it's done.

<p align="center">
<img src="docs/images/app/v2-chat.jpg" width="250" alt="Chat page: Claude takes a photo, drives forward and runs a program it wrote">
<img src="docs/images/app/v2-drive.jpg" width="250" alt="Drive page with the camera picture and direction buttons">
<img src="docs/images/app/v2-settings.jpg" width="250" alt="Settings page for the wheels">
</p>

<p align="center"><sub>The real control page, running on simulated hardware with a made-up room and scripted replies. You can <a href="docs/how-it-works.md#try-it-without-a-robot">run this demo yourself</a>.</sub></p>

- **It sees when it chooses to.** Claude has a `look` tool, so it takes a photo when it needs one.
- **It writes its own code.** For a dance or a smooth curve, it writes a Python program and runs it on the robot, cut off from the internet and your token.
- **It remembers its body.** It can save notes such as "I pull a little to the left" and reads them in every new conversation.
- **It has a STOP button.** STOP ends Claude's turn, kills any program it wrote and stops the motors.
- **It can text you.** v2 can take orders over Meshtastic, from one owner only.

## Inside

```mermaid
flowchart TB
    you([You, on your phone]) -->|Wi-Fi| web[Control page<br>web.py and agent.py]
    web --> cc[Claude Code]
    cc <-->|internet| api([Claude])
    cc -->|robot tools| mcp[mcp_server.py]
    mcp --> daemon[daemon.py<br>the only part that touches hardware]
    daemon --> hw[Wheels, camera, sensors, screen and radios]
```

| Where | What's there |
| --- | --- |
| [`robot/`](robot) | The software that runs on the robot |
| [`tests/`](tests) | Tests and the demo. They use simulated hardware, so you need no robot or account |
| [`image/`](image) | Builds the SD card image |
| [`print/`](print) | The five print files for v2 |
| [`hardware/`](hardware) | The v2 design as a STEP file, plus its source |
| [`website/`](website) | The website, [claudebot.polarisnet.xyz](https://claudebot.polarisnet.xyz) |
| [`docs/`](docs) | Everything else |

The [code tour](docs/how-it-works.md#code-tour) says what each file does.

## Get started

- **Got LEGO and a Build HAT?** Start with the [v1 guide](docs/v1-lego.md). Flash the image, fill in one text file, and drive.
- **Got a 3D printer and a drawer of parts?** Start with the [v2 guide](docs/v2/README.md).
- **Just curious?** [Run the demo](docs/how-it-works.md#try-it-without-a-robot) on your computer.

You need your own paid Claude plan or Anthropic API key. Your token stays on your robot.

## Before you drive it

- **Nothing on either robot senses a table edge or stairs.** Drive on the floor, with any stairs blocked off, and stay nearby.
- STOP needs Wi-Fi. If the robot ever ignores it, pick it up and unplug it.
- Photos go to Anthropic whenever Claude looks, so mind what the camera can see.
- The control page uses plain HTTP. Only use it on Wi-Fi you trust, and don't open it to the internet.
- v2's body, wiring and motors haven't been tested on a real robot yet. Have someone qualified check the design before you use it.

## Licence

[MIT](LICENSE). Use it, change it or sell it, as long as you keep the notice. It covers the code, docs, renders and the v2 design, and the code in the v1.0.0 release too.

The SD card image also holds other people's software, [under its own licences](docs/build-the-image.md#whats-inside). One file here [follows a Waveshare driver](THIRD_PARTY.md).

---

<sub>A hobby project. It isn't made, supported or endorsed by Anthropic, Raspberry Pi, the LEGO Group or Meshtastic. Claude is a trademark of Anthropic, and LEGO is a trademark of the LEGO Group.</sub>
