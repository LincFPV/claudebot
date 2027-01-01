# ClaudeBot v2

A 3D-printed robot built mostly from parts that come in starter kits. No LEGO this time.

<p align="center"><img src="../images/v2/hero.jpg" alt="Render of v2 from the front"></p>

> [!IMPORTANT]
> **This body is being printed now and hasn't driven yet.** The software passes its tests on simulated hardware, but v2's motors, gyro, servos, screen and radios haven't been tried for real. Have someone qualified check the design before you use it. This page will change as the build goes on.

## Build it

1. **[Gather the parts](parts.md)**
2. **[Print the body](printing.md)**
3. **[Put it together](assembly.md)**, in 34 steps with pictures
4. **[Set it up and drive](setup.md)**

The [wiring guide](../../WIRING.md) has every pin in one place.

## Look around it

| | |
| --- | --- |
| ![Exploded render](../images/v2/exploded.jpg) | ![Front view](../images/v2/front.jpg) ![Side view](../images/v2/side.jpg) |
| **Everything inside.** The wheels, motors and power bank sit low. The Pi, radio and breadboard are on a deck above, and the camera and screen hang on the lid. | **Front and side.** The two blue eyes are the distance sensor. A rubber band round each wheel is the tyre. |
| ![Render with the lid off](../images/v2/inside.jpg) | ![Render of the back with the door off](../images/v2/back.jpg) |
| **Lid off.** The Pi 4 sits in the middle, with the LoRa radio beside it. | **Round the back.** The power bank slides out to charge. A swinging latch holds the door shut. |

## The numbers

| | |
| --- | --- |
| Size | About 13 cm wide, 18 cm long and 18 cm tall |
| Weight | Just over 1 kg with the power bank |
| Speed | About 5 cm a second |
| Wheels | 72 mm across, 118 mm apart |
| Plastic | About 510 g of PLA with the suggested settings |
| Printing | About 51 hours over five prints, estimated |
| Head | Turns 80° each way, tilts 30° down and 60° up |

## Why it's built this way

- **Steppers as wheels.** 28BYJ-48 motors come in most Arduino kits. They're slow and weak, but they move in exact steps, so the robot knows how far it has gone without extra sensors.
- **A gyro for turns.** Wheels slip when a robot turns on the spot. The gyro measures the turn and the robot corrects it.
- **A power bank for power.** It has its own charger and protection, so there's no bare battery to look after. The Pi and the motors each get their own port.
- **The heavy part is low.** The power bank is the heaviest thing on board, and it sits between the wheels at the bottom.
- **E-paper for a face.** It keeps its picture with no power, and it shows the robot's last words and its address.

## What could go wrong

- **It can't sense an edge.** It will drive off a table or down stairs. Use it on the floor.
- **A fall will probably break the neck or the tilt servo.** It may be worth printing a spare neck.
- **A rug edge or door strip can stop it.** It wants a hard, flat floor.
- **After any hard fall, check the power bank** for dents or swelling before you charge it.

## Build photos

These get swapped for real ones as the build goes on.

| | |
| --- | --- |
| ![The finished robot](../photos/v2-finished.jpg) | ![The printed parts](../photos/v2-printed-parts.jpg) |
| ![The wiring inside](../photos/v2-inside.jpg) | ![v2 out driving](../photos/v2-driving.jpg) |
