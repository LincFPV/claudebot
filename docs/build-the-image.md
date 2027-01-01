# Build the SD card image

You need Docker Desktop and about 10 GB of free space. This works for both robots: the image holds the same software, and `BODY=` in `claudebot.txt` picks the body. It's set to v2 (`steppers`) to begin with.

In this project's folder, in PowerShell:

```powershell
docker run --rm --privileged -v claudebot-build:/w -v "${PWD}:/src:ro" -v "${PWD}/dist:/out" debian:bookworm-slim bash -c "bash /src/image/build.sh make && bash /src/image/build.sh pack"
```

The result lands in `dist/`, as `claudebot-v2-pi4.img.xz` with a checksum beside it. Flash it with Raspberry Pi Imager and carry on with [Set up v2](v2/setup.md).

If you only changed the robot's code, swap `make` for `update`. It's much quicker. Robots that are already running don't need a new image for that: [send them an update](updates.md#send-out-an-update) instead.

It starts from Raspberry Pi OS **Bookworm**, because Raspberry Pi says that the Build HAT isn't supported on the newer Trixie yet.

## Sharing an image

The image you just built contains Claude Code, which belongs to Anthropic and isn't open source. Keep that one for yourself. To make a copy without it, run:

```powershell
docker run --rm --privileged -v claudebot-build:/w -v "${PWD}:/src:ro" -v "${PWD}/dist:/out" debian:bookworm-slim bash /src/image/share.sh /out/claudebot-v2-pi4.img.xz /out/claudebot-share.img.xz
```

Robots that start from that copy download Claude Code from Anthropic on their first start. The v1 release was made this way.

Never share an image read back from a card that has been in a robot. It holds your Wi-Fi password and Claude token.

## What's inside

Apart from ClaudeBot's own code, the image is Raspberry Pi OS with packages from Debian, Raspberry Pi and PyPI, each under its own licence. The licence texts are in `/usr/share/doc` on the card. Source code comes from the same package sources: uncomment the `deb-src` lines in `/etc/apt/sources.list` and the files in `/etc/apt/sources.list.d`, then run `apt update` and `apt source <package>`.
