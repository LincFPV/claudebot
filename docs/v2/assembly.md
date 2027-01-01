# Put it together

34 steps, in the order that lets you reach everything. Parts that are new in a step are in colour, and everything already fitted is pale.

> [!WARNING]
> Keep both power cables unplugged until a step tells you to plug them in. Never join a + row of the breadboard to the Pi.

Left and right are always the robot's own: stand behind it and look the way it faces.

**Jump to:** [On the table](#on-the-table) · [Lower body](#lower-body) · [Lid and head](#lid-and-head) · [Close it up](#close-it-up) · [Every pin in one place](../../WIRING.md)

## On the table

### 1. Make the motors' power lead

- The cable must be unplugged from everything.
- Cut the end off a spare USB-A cable, keeping the big plug and about 30 cm.
- Strip 6 mm of the red and black wires. Tape off any others.
- Plug it in and check it with a multimeter: about 5 V, with red as +. Cheap cables can swap colours, and the wrong way round can burn out the boards.
- Unplug it again.

### 2. Set up the breadboard's power rows

- This small board has no power rails. Each row of five holes is joined inside.
- Join two rows with a red jumper. These are your + rows.
- Join three rows with black jumpers. These are your − rows.
- Twist the lead's bare strands tight. Push red into + and black into −, then tug each one gently to check that it holds.
- Never put red and black in the same row, since that shorts the power bank.
- If you have a 470 to 1000 µF capacitor, put it between + and −, striped side to −.

### 3. Centre the two servos

- Do this on the table, before either arm goes on.
- Use jumpers to connect each servo: red to +, brown to −, and orange to pin 11 (turn servo) or pin 13 (tilt servo). Join a − row to pin 39.
- Plug in both power cables and wait two minutes. The servos move to their middle and stop.
- Unplug everything. From now on, don't turn a servo's shaft by hand.

## Lower body

### 4. Screw on the skid and nose pad

<img src="../images/v2/steps/step-04.jpg" width="560" alt="Render of step 4: screw on the skid and nose pad">

- Turn the tub upside down.
- The tall skid goes at the back, by the hatch, with its dome nearer the wheels. The low nose pad goes at the front. It doesn't touch the floor, so it can pass over a rug's edge.
- Use two M3 × 10 mm screws in each. Every screw here cuts its own thread, so stop as soon as it feels snug.

### 5. Drop in the two motors

<img src="../images/v2/steps/step-05.jpg" width="560" alt="Render of step 5: drop in the two motors">

- Lower each motor into its side, shaft outward and wires down.
- The shaft drops down the open slot to the round end.

### 6. Screw the motors to the walls

<img src="../images/v2/steps/step-06.jpg" width="560" alt="Render of step 6: screw the motors to the walls">

- Stand a printed motor post behind each of the motors' ears, with its hole facing the ear.
- Put two M3 × 10 mm screws through each wheel arch and the motor's ears, into the posts.
- Tighten until the ears are held flat, then stop.

### 7. Fit the distance sensor and keeper

<img src="../images/v2/steps/step-07.jpg" width="560" alt="Render of step 7: fit the distance sensor and keeper">

- Push four female jumper wires onto the sensor's pins and label them VCC, Trig, Echo and GND.
- Hold the sensor with its pins at the top. Lower it behind the front wall, then push both eyes out through their holes.
- Slide the keeper down behind it, with the bridge at the bottom and toward the back.

### 8. Screw down the gyro

<img src="../images/v2/steps/step-08.jpg" width="560" alt="Render of step 8: screw down the gyro">

- If its pins came loose, solder them on first.
- It sits on two posts in the front corner. Use two M2 × 6 mm screws, just snug, so that it can't wobble.

### 9. Strap in the motor driver boards

<img src="../images/v2/steps/step-09.jpg" width="560" alt="Render of step 9: strap in the motor driver boards">

- Sit each board on its four pads, with its pins facing up.
- Hold it with a zip tie through the two slots in the floor.
- Leave the small jumper cap on each board's power pins.

### 10. Plug in the motors

- In these steps, left and right are the robot's own: stand behind it and look the way that it faces.
- Each motor's white plug fits its own side's board one way round.
- Push jumper wires onto both boards now, since the deck will cover them: one each on IN1, IN2, IN3 and IN4, a red on + and a black on −.
- Tape each set together and label it LEFT or RIGHT.

### 11. Screw the deck on

<img src="../images/v2/steps/step-11.jpg" width="560" alt="Render of step 11: screw the deck on">

- First bring the wires marked RIGHT up through the long opening on that side, and the wires marked LEFT up through the notch in the deck's left edge.
- Check that no wire is pinched, then use eight M3 × 12 mm screws: four at the corners and four beside the power bank's bay.
- One goes down a deep hole, so that its head can't touch the Pi. These hold the power bank in if the robot lands on its head, so don't leave any out.

### 12. Screw down the Raspberry Pi

<img src="../images/v2/steps/step-12.jpg" width="560" alt="Render of step 12: screw down the raspberry pi">

- Put the flashed SD card in first, since you can't reach it with the lid on.
- Its USB ports face the back. Use four M2 × 6 mm screws, never longer than 8 mm, since two of them point down at the power bank.

### 13. Fit the LoRa radio and breadboard

<img src="../images/v2/steps/step-13.jpg" width="560" alt="Render of step 13: fit the lora radio and breadboard">

- Powering the LoRa radio with no antenna can damage it, so clip its antenna lead on now.
- Put the radio in its corners with the USB socket toward the back, and zip tie it down.
- Peel the breadboard's backing and stick it in its corners.

### 14. Wire the motor boards to the Pi

- Pin 1 is the corner pin nearest the SD card, on the row nearest the middle of the Pi. Odd numbers run along that row, even numbers along the outer one.
- LEFT board: IN1 to pin 29, IN2 to 31, IN3 to 33, IN4 to 35.
- RIGHT board: IN1 to pin 32, IN2 to 36, IN3 to 38, IN4 to 40.
- Skip pin 34. It is ground.

<details>
<summary>Pin map</summary>

![Pin map](../../wiring-pins.svg)

</details>

### 15. Wire the motor power and ground

- The + rows get their 5 V from the lead that you made, once its USB plug is in the power bank.
- Each driver board's + goes to a + row, and its − to a − row.
- Join a − row to pin 39 on the Pi. Nothing works without this wire.
- Never join a + row to the Pi. It gets its power from its own cable.

### 16. Wire the gyro

- VCC to pin 1
- SDA to pin 3
- SCL to pin 5
- GND to pin 9
- Leave its other pins empty.

### 17. Wire the distance sensor

- VCC to pin 2, Trig to pin 16 and GND to pin 20.
- Echo gives 5 V, which can damage the Pi, so never join it straight to a pin.
- Run Echo to an empty breadboard row. Put a 1 kΩ resistor from that row to a second empty row, and a 2 kΩ resistor from the second row to −.
- Then join the second row to pin 18.

## Lid and head

### 18. Clip the screen into the lid

<img src="../images/v2/steps/step-18.jpg" width="560" alt="Render of step 18: clip the screen into the lid">

- Lay the lid on its roof. Plug the screen's cable into its back.
- If the board has a small interface switch, set it to 4-line SPI, often marked 0.
- Lower the screen face down into its ledges and check through the window that it sits straight.
- Hold each end with a screen clip and an M3 × 6 mm screw. A longer one would come through the front. Don't press on the glass.

### 19. Set the neck on the lid

<img src="../images/v2/steps/step-19.jpg" width="560" alt="Render of step 19: set the neck on the lid">

- Press the servo's straight two-armed horn into the slot under the neck, with its toothed side facing out.
- Stand the neck over the lid's opening and drop the neck ring over it.
- From inside the lid, use four M3 × 8 mm screws into the ring.
- The neck should turn freely. If it drags, sand its rim lightly.

### 20. Hang the turn servo

<img src="../images/v2/steps/step-20.jpg" width="560" alt="Render of step 20: hang the turn servo">

- Turn the neck so that its flat sides face left and right.
- Push the centred servo up from inside, so that its shaft goes into the horn.
- Hold it with its two own screws into the posts.
- Then drop the tiny horn screw down the hole in the top of the neck, and tighten it with a long thin screwdriver.

### 21. Fit the tilt servo

<img src="../images/v2/steps/step-21.jpg" width="560" alt="Render of step 21: fit the tilt servo">

- Feed its lead in first, and out through the hole in the back of the neck.
- The servo goes in from the robot's own left, with its shaft at the top.
- Hold it with its two own screws.
- Pass the lead down through the opening in the lid behind the neck, and leave a loop so that the head can turn.

### 22. Fit the camera cradle

<img src="../images/v2/steps/step-22.jpg" width="560" alt="Render of step 22: fit the camera cradle">

- Press a one-armed horn into the slot inside the cradle's left arm, toothed side facing the neck.
- With the cup level and its flat face forward, fit the cradle over the neck so that the servo's shaft goes into the horn.
- Put the tiny horn screw in through the left arm's hole.
- Put an M3 × 12 mm screw through the right arm. Leave it just loose enough for the cradle to tilt.

### 23. Strap the webcam into its cradle

<img src="../images/v2/steps/step-23.jpg" width="560" alt="Render of step 23: strap the webcam into its cradle">

- Fold the webcam's clip into a V behind it, as in the picture, and sit its round ends in the cup, lens forward. Its face sticks out 9 mm, so the logi cover stays free.
- Push a zip tie in through one slot, over the top of the webcam and out through the other.
- Push a second zip tie's head onto the end to lock it. Pull it just snug, then trim both.
- Slide the cover across and back. If it rubs, move the webcam forward a little.
- Pass its plug and cable down through the opening in the lid. Leave a loop of about 10 cm above, so that the head can move.

### 24. Slide in the radio stick

<img src="../images/v2/steps/step-24.jpg" width="560" alt="Render of step 24: slide in the radio stick">

- Plug the short USB extension onto the stick.
- Feed the cable in through the slot in the back of the lid, then slide the stick in after it, onto its rails.
- Hold it with a zip tie through the two slots in the rails.

### 25. Fit the LoRa antenna

<img src="../images/v2/steps/step-25.jpg" width="560" alt="Render of step 25: fit the lora antenna">

- Push the antenna lead's gold socket up through the hole in the lid and tighten its nut.
- Screw the antenna on by hand.

### 26. Wire the screen

- Rest the lid beside the tub. The screen's own cable is too short to reach, so add a male to female jumper to each of its wires.
- Go by the labels on the screen's board.
- VCC to pin 17, GND to pin 25
- DIN to pin 19, CLK to pin 23
- CS to pin 24, DC to pin 22
- RST to pin 15, BUSY to pin 7
- PWR to pin 12, only if yours has it
- RST and BUSY differ from the maker's own guide on purpose.

### 27. Wire the two servos

- Use the same connections as when you centred them.
- Turn servo: orange to pin 11, red to +, brown to −.
- Tilt servo: orange to pin 13, red to +, brown to −.

### 28. Plug in the USB parts

- The webcam, the radio stick's extension and the LoRa radio's cable go in the Pi's USB ports, in any order.
- Coil the spare cable over the driver boards, away from the wheels.
- Keep the LoRa antenna's lead away from the USB cables.

## Close it up

### 29. Lead the power cables to the hatch

- Plug a short USB-C cable into the Pi, but not the power bank yet.
- Pass its other end, and the plug of the lead that you made, down through the opening in the middle of the deck and out of the hatch.
- Zip tie the motors' lead to the deck, looping the tie through that opening and the small spare slot between it and the Pi. Leave it slack on the breadboard's side, so that a tug can't pull its wires out.

### 30. Screw the lid on

<img src="../images/v2/steps/step-30.jpg" width="560" alt="Render of step 30: screw the lid on">

- Lower the lid straight down, tucking the wires in. Its four tabs go inside the tub.
- Check that no wire is caught in the join or near the motors.
- Use four M3 × 8 mm screws, two in each side.

### 31. Put the tyres and wheels on

<img src="../images/v2/steps/step-31.jpg" width="560" alt="Render of step 31: put the tyres and wheels on">

- Stretch a rubber band, about 3 mm wide, into the groove round each wheel. Narrow bands let it turn on the spot more easily.
- Put a small zip tie loosely round the hub at the back, with its tail out through a window.
- Line up the flats and push the wheel onto the motor's shaft. Support the other side of the tub as you push.
- Pull the zip tie tight through the window and snip it. Spin the wheel to check that nothing rubs.

### 32. Slide in the power bank

<img src="../images/v2/steps/step-32.jpg" width="560" alt="Render of step 32: slide in the power bank">

- A dented or pierced power bank can catch fire. Never force it in, and take it out to check it after any hard fall.
- Stretch a flat rubber band, about 6 mm wide, round it near each end. They fill the gap and soften knocks, so it should slide in snugly and not rattle. If it's tight, use thinner bands.
- Prop the robot up so that both wheels are off the table, since it may come on as soon as you plug it in.
- Slide the power bank in through the hatch with its ports facing you. Plug the motors' lead into the USB-A port, then the Pi's cable into a USB-C port.
- Always charge it out of the robot, on a hard surface, while you're around.

### 33. Test it with the wheels up

- Keep both wheels off the table, and leave the rear door off for now.
- If anything smells, smokes or gets too hot to touch, pull both plugs out of the power bank first and look second. Its button isn't meant as an off switch.
- If the power bank's lights are off, press its button once.
- Open http://claudebot.local and go to Settings. Untick any part that you haven't fitted, and tick the ultrasonic sensor.
- Enter 72 mm for the wheel size and 118 mm for the gap between the wheels.
- Press Test for each wheel. Left must turn the robot's own left wheel. If a wheel turns backward, change its Reverse box. Then try the camera buttons, with your fingers clear of the neck.

### 34. Close the rear door

<img src="../images/v2/steps/step-34.jpg" width="560" alt="Render of step 34: close the rear door">

- Pull both plugs out of the power bank whenever you've finished driving. When you're ready to drive, plug them in and tuck the cables between the door's two arms.
- Hold the door about 2 mm high, slide it in, then let it drop so that its tooth hooks into the slot in the floor.
- Screw the turn latch onto the lid with an M3 × 12 mm screw, loose enough to turn. Hanging down, the block on its springy end clicks into the slot in the door, which is meant to keep it shut even in a fall.
- To open it, lift the latch's end with a fingertip and swing it out to the side. Then lift the door 2 mm and pull.
- If the latch ever cracks or stops clicking in, print a new one before you drive.
- If the power bank ever swells, or won't slide out with a gentle pull, don't pry it. Take the robot outside, away from anything that burns.
- Drive only on a flat floor with any stairs blocked off, away from where people walk, and never leave it in a hot car or strong sun.

**Next:** [set it up and drive](setup.md).
