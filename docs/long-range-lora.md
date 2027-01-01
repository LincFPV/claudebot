# Can Claude drive it over LoRa from far away?

**The idea:** leave the internet out of the robot. Claude runs on a computer at a base with good internet, and the two talk over LoRa radio.

**Short answer: yes for driving, slowly. Pictures are the hard part, and v2's body is the real limit outdoors.** Nothing here is built yet. The times and ranges below are calculated, not measured.

| Question | Answer |
| --- | --- |
| Can it carry commands like "forward 30 cm" and readings back? | Yes, easily. They fit in one packet |
| Can it carry photos? | Tiny ones, in a few seconds to a minute depending on the radio setting |
| Can it carry video? | No |
| How far? | At a setting fast enough for pictures, perhaps 160 to 400 m between houses and 0.7 to 1.7 km over open ground |
| What's missing? | A second LoRa radio at the base, and new software at both ends |
| Could v2 use that range? | Mostly no. It does about 180 m an hour, and a rug edge can stop it |

## How it would fit together

```mermaid
flowchart LR
    subgraph Base
      phone([Phone page]) --> agent[agent.py and<br>Claude Code]
      agent --> link[New: radio version<br>of client.py]
      link --> r1[LoRa radio 1]
    end
    agent <-->|internet| api([Claude])
    r1 <-. LoRa .-> r2
    subgraph Robot
      r2[LoRa radio 2] --> bridge[New: bridge]
      bridge --> daemon[daemon.py, unchanged]
      daemon --> hw[Wheels, camera, sensors]
    end
```

The code is already split in a helpful place. Everything Claude does goes through [`client.py`](../robot/client.py), which talks to [`daemon.py`](../robot/daemon.py) over HTTP on the same Pi. Swap that one hop for a radio link and the rest stays as it is, including the robot's own limits.

The robot's radio, a Pico with a Waveshare SX1262 running Meshtastic, can already carry this. Meshtastic's Python library can send raw data as well as text, up to 233 bytes at a time.

## Pictures are the hard part

Claude drives by looking, so the time to send one photo decides how well this works.

A normal photo from the robot is far too big, so it would have to shrink. These sizes come from a [made-up room](../tests/demo-view.jpg), and real photos will vary:

| Picture | JPEG | WebP |
| --- | --- | --- |
| 160 × 90 | 1.4 to 2.6 kB | 0.9 to 1.6 kB |
| 320 × 180 | 3.4 to 6.6 kB | 2.1 to 3.5 kB |

Time on air, at best, with a quarter added for repeats:

| Meshtastic setting | One command | 2 kB picture | 6 kB picture | 40 kB picture |
| --- | --- | --- | --- | --- |
| LongFast (the default) | 0.7 s | 24 s | 73 s | 8 min |
| MediumFast | 0.2 s | 7 s | 22 s | 2.4 min |
| ShortFast | 0.06 s | 2 s | 7 s | 46 s |
| ShortTurbo | 0.03 s | 1 s | 3 s | 23 s |

Real links will be slower. Meshtastic waits for replies, shares the channel with other people and holds back when the air is busy.

So on LongFast, each look takes half a minute and hogs a channel that your neighbours share. On ShortFast it takes a few seconds, which is usable. Both radios must use the same setting, and changing it takes yours off the local public mesh.

Custom radio firmware could go faster still. In one [published test](https://stuartsprojects.github.io/2021/03/03/Large-Data-Transfers-with-LoRa-Part2.html), the same kind of chip sent a 63 kB image in about 16 seconds. It would mean giving up Meshtastic, along with its encryption and repeaters.

## Range

LoRa range depends mostly on height and what's in the way. The robot's aerial is only about 20 cm off the ground, which hurts a lot. These estimates put the base's aerial at 1.5 m, 5 m and 10 m up:

| Setting | Open, flat ground | Between houses |
| --- | --- | --- |
| LongFast | 1.2 / 2.1 / 3.0 km | 280 / 500 / 710 m |
| MediumFast | 0.9 / 1.6 / 2.3 km | 210 / 380 / 530 m |
| ShortFast | 0.7 / 1.2 / 1.7 km | 160 / 280 / 400 m |
| ShortTurbo | 0.5 / 1.0 / 1.4 km | 130 / 240 / 340 m |

Hills, metal and thick walls cut that down. A Meshtastic repeater somewhere high could add range, but each hop sends everything again, so pictures take at least twice as long.

<details>
<summary>How these were worked out</summary>

- Airtime uses Semtech's LoRa formula, with Meshtastic's published settings and 200 bytes of picture per packet.
- Range uses Meshtastic's published link budgets at 22 dBm, which is the SX1262's maximum, and a standard ground-reflection model. Open ground keeps 20 dB in hand. Houses take off 45 dB.
- Both are easy to get wrong by a factor of two, so measure before you rely on them.

</details>

## The body is the bigger limit

- About 5 cm a second is about 180 m an hour, flat out.
- It needs a hard, flat floor. Grass, gravel and door strips can stop it.
- It can't sense an edge, and it isn't weatherproof.

Where it could help: another building, a shed or a big warehouse floor with no Wi-Fi. For driving around outdoors, the software link would carry over to a tougher robot with bigger wheels.

## Rules it would need

1. **Every command ends by itself.** The daemon already does this. No "keep going until I say stop".
2. **Silence means stop.** If the robot hears nothing for a few seconds, it finishes or cuts the move and waits.
3. **Every command has a number.** Radios repeat packets, and a repeat mustn't move the robot twice.
4. **Only the owner's key counts**, as texting works now.
5. **STOP may arrive late, or never.** Someone still has to be near enough to pick the robot up.
6. **Programs stay short.** Claude could send a small program, but not one that drives for minutes unwatched.

Check the radio rules where you live too. Meshtastic's ANZ region uses 915 to 928 MHz and allows up to 30 dBm, but the current class licence from the [ACMA](https://www.acma.gov.au/) is what counts in Australia.

## Cheaper ways to get there

- **Use a phone hotspot on the robot.** This needs no new software. Claude gets full photos anywhere with mobile coverage. It's the best choice for most trips.
- **Text it.** Already written: the robot takes orders over Meshtastic and replies. Claude still runs on the robot, so the robot needs internet. It hasn't been tried on real radios yet. See [Texting it](../WIRING.md#texting-it).

## A way to build it

1. **Measure first.** Two radios, a walk, and a note of where messages stop arriving. No code needed.
2. **Commands and readings.** A bridge on the robot and a radio version of `client.py`, tested indoors with Wi-Fi still on as a backup.
3. **Tiny pictures.** Send 160 × 90 first, and a bigger one only when Claude asks.
4. **Move Claude to the base.** Run `agent.py` and the phone page on a PC.

Step 1 decides the rest. If ShortFast doesn't reach where you want to go, the pictures won't either.

## Sources

Meshtastic: [radio settings](https://meshtastic.org/docs/overview/radio-settings/), [LoRa configuration](https://meshtastic.org/docs/configuration/radio/lora/), [how the mesh works](https://meshtastic.org/docs/overview/mesh-algo/), [Raspberry Pi Pico](https://meshtastic.org/docs/hardware/devices/raspberrypi/pico/).
