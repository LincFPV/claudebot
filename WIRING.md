# Wiring v2

Do all of this with **everything unplugged**. Work through one section at a time and tick it off.

If you're putting the wiring inside the printed body, follow the [assembly guide](docs/v2/assembly.md) instead. They use these same pins, in the order that lets you reach everything.

![Pin map](wiring-pins.svg)

Hold the Pi with the SD card end at the top, so the pins run down the right edge. Pin 1 is at the top, on the inside row.

## 1. Power

The power bank feeds two separate things. They share ground, and **nothing else**.

| From the power bank | To |
| --- | --- |
| USB-C port | The Pi's USB-C socket, with a C-to-C cable |
| USB-A port | An old USB cable with the end cut off, going to the breadboard |

In the cut cable, use only the **red** (5 V) and **black** (ground) wires. Tape off the other two so they can't touch anything. Cheap cables sometimes use odd colours, so check with a multimeter: it should read about 5 V, with red as positive.

A mini breadboard has no long power rails. Each short row of five holes is joined inside, so make your own:

- [ ] Join two rows with a red jumper. These are **+**. The cable's red wire goes here
- [ ] Join three **different** rows with black jumpers. These are **−**. The cable's black wire goes here

**Never put red and black in the same row.** That shorts the power bank. Twist the bare strands tight, tug each wire gently to check it holds, and tie or tape the cable down so it can't be pulled out.

- [ ] A − row to the Pi's **pin 39** (ground). Nothing works without this one
- [ ] If you have a big capacitor (470 to 1000 µF), put it between + and −. The side with the stripe goes to −

> **Never connect + to any Pi pin.** The Pi gets its power from its own cable.

## 2. Wheel motors

Left and right are the robot's own: stand behind it and look the way it faces.

Each motor plugs into its own driver board. On each board, + goes to a + row and − goes to a − row. Leave the little power jumper on.

| Driver board | Left motor | Right motor |
| --- | --- | --- |
| IN1 | pin 29 (GPIO5) | pin 32 (GPIO12) |
| IN2 | pin 31 (GPIO6) | pin 36 (GPIO16) |
| IN3 | pin 33 (GPIO13) | pin 38 (GPIO20) |
| IN4 | pin 35 (GPIO19) | pin 40 (GPIO21) |

Watch out for pin 34. It sits between the right motor's wires, and it's ground.

## 3. Camera servos

| Servo wire | Turn (left and right) | Tilt (up and down) |
| --- | --- | --- |
| Orange | pin 11 (GPIO17) | pin 13 (GPIO27) |
| Red | + | + |
| Brown | − | − |

Turn the robot on once **before** you screw the arms onto the servos. It centres them, so the camera ends up facing straight ahead.

## 4. Gyro

This is for an MPU-6050 style board (often marked GY-521).

| Gyro | Pi |
| --- | --- |
| VCC | pin 1 (3.3 V) |
| SDA | pin 3 (GPIO2) |
| SCL | pin 5 (GPIO3) |
| GND | pin 9 |

Fix it down firmly. Any way up is fine, because the robot works that out by itself. Keep the robot still for the first few seconds after it starts.

## 5. Ultrasonic sensor

| Sensor | Pi |
| --- | --- |
| VCC | pin 2 (5 V) |
| Trig | pin 16 (GPIO23) |
| Echo | **through two resistors**, see below |
| GND | pin 20 |

Echo sends 5 V and the Pi can only take 3.3 V, so a direct wire can damage the Pi:

- [ ] A 1 kΩ resistor from Echo to pin 18 (GPIO24)
- [ ] A 2 kΩ resistor from pin 18 (GPIO24) to ground

A sensor marked HC-SR04**P** can skip the resistors if you power it from 3.3 V. Both 3.3 V pins are taken, so share one through a spare breadboard row.

## 6. E-paper screen

This is for the Waveshare 2.13 inch HAT, V4. **Don't push it onto the Pi's pins.** It would cover all 40, and two of its usual pins are already taken by the camera servo and the ultrasonic sensor. Use the cable that came with it, and follow the labels printed on the board, since wire colours can vary.

| Screen | Pi |
| --- | --- |
| VCC | pin 17 (3.3 V) |
| GND | pin 25 |
| DIN | pin 19 (GPIO10) |
| CLK | pin 23 (GPIO11) |
| CS | pin 24 (GPIO8) |
| DC | pin 22 (GPIO25) |
| RST | pin 15 (GPIO22) |
| BUSY | pin 7 (GPIO4) |
| PWR, only if yours has it | pin 12 (GPIO18) |

RST and BUSY are **different from Waveshare's instructions** on purpose. If the board has a small switch for the interface, set it to **4-line SPI** (often marked 0).

It shows a face, the robot's last reply and its address. It changes at most once every 3 minutes, because refreshing e-paper too often wears it out.

## 7. USB

Webcam, SDR and the Pico all plug into the Pi's USB ports, any order. The SDR is wide enough to block the ports beside it, so use a short USB extension lead. **Screw the LoRa antenna on before the Pico gets power**, or its radio can be damaged. Keep that antenna away from the USB cables.

## First start

1. Prop the robot up so the wheels are off the ground.
2. Plug the motor cable into the power bank **first**, then the Pi's. Some banks cut the power for a moment when something new is plugged in. The robot may come on straight away.
3. Open **http://claudebot.local** and go to **Settings**.
4. Press **Test** next to each wheel. If one goes backward, change its **Reverse** box and save.
5. In **Drive**, try the camera buttons. If left and right are swapped, tick that box.
6. Untick anything you haven't fitted yet, like the gyro or the screen, or the robot will keep reporting it as a problem. Tick **Sensor is connected** once the ultrasonic sensor is wired.
7. Put it on the floor and press **Forward**. It should go 10 cm. The wheel sizes are already set for the printed body. If it goes too far or not far enough, change them in Settings.

**Keep it off tables, and block off any stairs.** Nothing on it can sense an edge. Keep it out of walkways, hot cars and strong sun too. After any hard fall, take the power bank out and check it for dents or swelling before you charge it. Always charge it out of the robot, on a hard surface, while you're around. If it's swollen or won't slide out, don't pry it: take the robot outside, away from anything that burns.

Pull both plugs when you've finished driving. **STOP** needs Wi-Fi, so if the robot ever ignores it, pick it up and pull the plugs.

If something gets hot, smells or buzzes, **pull both plugs out of the power bank first** and look second. Its button isn't meant as an off switch. Stepper motors do get warm while they move.

## Texting it

1. Flash the Pico with Meshtastic's `firmware-pico` file and set its region to **ANZ** (Australia and New Zealand).
2. Find the node ID of the Meshtastic device **you** carry. It looks like `!a1b2c3d4`.
3. Put it in **Settings**, under **Radios**.
4. Send the robot a direct message. It only obeys direct messages from your node that are encrypted with your key, so both radios need firmware 2.5 or newer.

Text **stop** to stop it. It can only think while it has internet, so away from home it needs your phone's hotspot.
