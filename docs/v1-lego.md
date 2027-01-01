# ClaudeBot v1: LEGO

The first ClaudeBot: a Raspberry Pi 4 with a Build HAT, LEGO Technic motors and a camera. It's built, and it works.

![Photo of v1](photos/v1-robot.jpg)

## What you need

- Raspberry Pi 4 with 4 GB of memory or more, which is Claude Code's stated minimum
- Raspberry Pi Build HAT, with up to four LEGO Technic motors
- An **8 V supply for the Build HAT's barrel jack**, such as the official 48 W one. It powers the Pi too. The motors don't run from the Pi's USB-C power
- Raspberry Pi ribbon camera or a USB webcam
- microSD card, 16 GB or larger
- A paid Claude plan, or an Anthropic API key
- LEGO. Any shape works, as long as you can describe it in a sentence

## 1. Download the image

Get `claudebot-v1-pi4.img.xz` from the [v1.0.0 release](https://github.com/LincFPV/claudebot/releases/tag/v1.0.0). To check the download in PowerShell:

```powershell
Get-FileHash claudebot-v1-pi4.img.xz
```

Compare the result with the `.sha256` file next to it in the release.

> [!NOTE]
> Claude Code belongs to Anthropic, so it isn't in the image. The robot downloads it straight from Anthropic the first time it starts, which needs internet and takes a few minutes. Until that's done, the page says that it's still downloading.

## 2. Get a Claude token

Each robot uses its owner's own Claude account. On your computer, install Claude Code if you don't have it:

```powershell
irm https://claude.ai/install.ps1 | iex
```

Then open a new window and run:

```powershell
claude setup-token
```

Approve it in the browser and copy the code that starts with `sk-ant-`. It lasts a year. Treat it like a password. An [Anthropic API key](https://platform.claude.com/) works too.

## 3. Flash the card

1. Open Raspberry Pi Imager and choose your Raspberry Pi 4.
2. For the operating system, pick **Use custom** and choose `claudebot-v1-pi4.img.xz`.
3. Choose your SD card. Everything on it is erased.
4. If Imager offers to customise settings, **skip that**. ClaudeBot has its own settings file.

## 4. Fill in the settings

Take the card out and put it back in. Open the small drive called `bootfs`, open `claudebot.txt` in Notepad, and fill in:

- `WIFI_NAME`, `WIFI_PASSWORD` and `WIFI_COUNTRY`
- `CLAUDE_TOKEN`
- `ROBOT_DESCRIPTION`, one line about what you built. This helps Claude a lot

Save, eject, and put the card in the Pi. The robot moves your passwords and token off that drive the first time it starts.

## 5. Turn it on

Switch on the 8 V supply. The first start takes a few minutes and restarts once. Then, on the same Wi-Fi, open **http://claudebot.local** and choose a password.

## 6. Check the wheels

Lift the robot so that the wheels are off the ground. In **Settings**, press **Test** next to each motor. Every wheel should turn the way it would to drive forward. If one goes backward, change its **Reverse** box, save, and test again. By default A and C are the left wheels, and B and D the right.

Then go to **Chat** and press **Learn your body**.

<p align="center">
<img src="images/app/v1-chat.jpg" width="260" alt="Chat page on v1, with a photo, the distance reading and a program">
<img src="images/app/v1-settings.jpg" width="260" alt="Settings page on v1, with a role for each motor port">
</p>

<p align="center"><sub>Shown with simulated hardware. This is today's page, and the one in the v1 image looks a little different.</sub></p>

## Distance sensor (optional)

It stops the robot before it hits something. Use an HC-SR04P, which runs on 3.3 V. You need a tall header to reach the pins past the Build HAT.

| Sensor pin | Raspberry Pi pin |
| --- | --- |
| VCC | 3.3 V (pin 1) |
| Trig | GPIO23 (pin 16) |
| Echo | GPIO24 (pin 18) |
| GND | Ground (pin 20) |

> [!WARNING]
> A plain HC-SR04 needs 5 V, and its Echo pin can damage the Pi. Connect its VCC to 5 V (pin 2), then put a 1 kΩ resistor between Echo and GPIO24, and a 2 kΩ resistor between GPIO24 and ground.

Wire it with the power off. Then tick **Sensor is connected** in Settings. If the sensor stops answering, the robot refuses to drive forward until you fix it or untick the box.

## What's been tested

An image with this same robot code drives the real LEGO robot. The copy in the release differs in one way: Claude Code was taken out and the first-start download added. That copy has been started in an emulator, not on a real Pi.

## Updates

This image is from before the robot could [update itself](updates.md). It keeps working as it is. To get updates, [build a new image](build-the-image.md), flash it once, and set `BODY=lego` in `claudebot.txt`.

## If something's wrong

See [Troubleshooting](troubleshooting.md).
