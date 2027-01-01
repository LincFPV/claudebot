# Parts

The idea was to spend as little as possible, so almost everything comes from a Raspberry Pi kit, an Arduino kit or a drawer.

## Electronics

| Part | Count | Notes |
| --- | --- | --- |
| Raspberry Pi 4, 4 GB or more | 1 | 4 GB is Claude Code's stated minimum |
| microSD card, 16 GB or more | 1 | |
| 28BYJ-48 stepper motor, **5 V** | 2 | Comes in most Arduino kits |
| ULN2003 driver board | 2 | Usually comes with the motors |
| SG90-size micro servo | 2 | With their horns and little screws |
| MPU-6050 gyro board (GY-521) | 1 | |
| HC-SR04 distance sensor | 1 | |
| Logitech Brio 100 webcam | 1 | The head is shaped around this one |
| Waveshare 2.13 inch e-Paper HAT, **V4** | 1 | With the cable that comes in the box |
| Raspberry Pi Pico with a Waveshare SX1262 LoRa board | 1 | Optional. Runs Meshtastic |
| Antenna for your LoRa band, and a U.FL to SMA lead of about 15 cm | 1 | Needed with the LoRa board |
| Nooelec NESDR SMArt v5 software radio | 1 | Optional |
| USB power bank, 98 × 52 × 26 mm | 1 | An Anker 533. It needs a USB-C and a USB-A port that work at the same time |
| Mini breadboard | 1 | |

Leave out any optional part and untick it in Settings. The robot then stops mentioning it to Claude.

## Screws

Every M3 and M2 screw cuts its own thread in the plastic, so you need no nuts.

| Screw | Count | Where |
| --- | --- | --- |
| M3 × 12 mm | 10 | Deck (8), cradle pivot, door latch |
| M3 × 10 mm | 8 | Motors (4), skid (2), nose pad (2) |
| M3 × 8 mm | 8 | Lid (4), neck ring (4) |
| M3 × 6 mm | 2 | Screen clips |
| M2 × 6 mm | 6 | Raspberry Pi (4), gyro (2). Never longer than 8 mm under the Pi, because two of them point at the power bank |

## Wire and bits

| Part | Count | Notes |
| --- | --- | --- |
| Jumper wires, female to female, 20 cm | 16 | Motor boards, gyro and distance sensor |
| Jumper wires, male to female, 20 cm | 20 | Nine of them lengthen the screen's cable |
| Jumper wires, male to male, 10 to 20 cm | 10 | |
| 1 kΩ resistor | 1 | Brown, black, red |
| 2 kΩ resistor | 1 | Red, black, red. Two 1 kΩ end to end also work |
| Capacitor, 470 to 1000 µF, 10 V or more | 1 | Optional. It steadies the motors' power |
| Zip ties, 2.5 mm wide, 150 mm long | 10 | |
| Rubber bands, 3 mm wide | 2 | Tyres |
| Flat rubber bands, 6 mm wide | 2 | Padding round the power bank |
| USB-C to USB-C cable, about 30 cm, 3 A | 1 | Power bank to Pi |
| Spare USB-A cable to cut up | 1 | One rated for charging |
| Micro-USB to USB-A data cable, 15 to 30 cm | 1 | For the Pico |
| USB-A extension cable, 15 to 30 cm | 1 | For the software radio |
| Electrical tape | | |

## Tools

- Screwdriver or hex key for M3
- Small Phillips screwdriver for M2 and servo screws, with a shaft at least 61 mm long and under 5 mm wide
- Small pliers, side cutters and wire strippers
- **Multimeter**, to check the cut USB cable before anything is connected to it
- Ruler or calipers
- Soldering iron, only if the gyro's or Pico's pins came loose

**Next:** [print the body](printing.md).
