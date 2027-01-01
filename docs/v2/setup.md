# Set up v2

## 1. Make the image

There's no ready-made v2 image yet, because the robot it's for hasn't been tested. [Build one with Docker](../build-the-image.md). It takes one command.

## 2. Flash it and fill in the settings

Follow steps 2 to 4 of the [v1 guide](../v1-lego.md#2-get-a-claude-token), with your v2 image in place of the v1 one. In `claudebot.txt`, leave `BODY=steppers` as it is.

> [!CAUTION]
> Don't start a v2 card on a Pi that has the Build HAT attached unless you set `BODY=lego` first. The two bodies use some of the same pins.

## 3. First start

1. Prop the robot up so that the wheels are off the ground. It may come on as soon as it has power.
2. Plug the motors' lead into the power bank **first**, then the Pi's cable. Some power banks cut out for a moment when something new is plugged in.
3. Wait a few minutes. The first start restarts once. Then the screen shows the robot's address.
4. On the same Wi-Fi, open **http://claudebot.local** and choose a password.

<p align="center">
<img src="../images/app/v2-password.jpg" width="220" alt="First visit: choose a password">
<img src="../images/app/v2-start.jpg" width="220" alt="Chat page with three suggestions">
<img src="../images/app/v2-settings.jpg" width="220" alt="Settings page">
</p>

## 4. Check everything

1. In **Settings**, untick any part you haven't fitted. Tick **Sensor is connected** once the distance sensor is wired.
2. Press **Test** next to each wheel. If one goes backward, change its **Reverse** box and save.
3. In **Drive**, try the camera buttons. If left and right are swapped, tick that box.
4. Put the robot on the floor and press **Forward**. It should go 10 cm. If it goes too far, raise the wheel size in Settings.
5. Go to **Chat** and press **Learn your body**.

## 5. Drive

Type what you want. Some good first messages:

- "Look around and tell me what you see. Don't move yet."
- "Find something red."
- "Drive in a square and tell me how close you got to where you started."
- "Show a surprised face on your screen."
- "What planes can you hear?" (needs the software radio)

## Look after it

- **Keep it off tables, and block off any stairs.** It can't sense an edge.
- Keep it out of walkways, hot cars and strong sun.
- Pull both plugs out of the power bank when you've finished. Its button isn't meant as an off switch.
- Charge the power bank out of the robot, on a hard surface, while you're around.
- After a hard fall, check the power bank for dents or swelling before you charge it. If it's swollen or won't slide out, don't pry it. Take the robot outside, away from anything that burns.
- If something smells, smokes or gets too hot to touch, **pull both plugs out of the power bank first** and look second. Steppers do get warm.

## Text it

The robot can take orders over Meshtastic. [How to set that up](../../WIRING.md#texting-it).

## Updates

New robot software installs itself over Wi-Fi when nobody is using the robot. [How that works, and how to turn it off](../updates.md).

Something not working? See [Troubleshooting](../troubleshooting.md).
