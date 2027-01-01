# Updates

The robot keeps its own software up to date over Wi-Fi. It looks for a new version a few minutes after it starts, then every half hour. When it finds one, it waits until nobody has used the robot for three minutes, installs it, and restarts its software. That takes a minute or two, and you sign in to the page again afterwards.

<img src="images/app/updates.jpg" width="260" align="right" alt="The Updates part of the Settings page, with buttons to install, check and go back">

In **Settings**, under **Updates**, you can:

- see which version is running, and what's new
- press **Check now** or **Install** instead of waiting
- press **Go back** to return to the version before
- turn off automatic updates. `AUTO_UPDATE=off` in `claudebot.txt` does the same

Your settings, password, Claude token and Claude's notes are kept.

## If an update goes wrong

- **It doesn't download properly, or has a mistake in it:** the robot checks both before it changes anything, and stays on the version it has.
- **The new version doesn't start:** after about three minutes, the robot goes back to the old one. It won't try that version again unless you press **Install**.
- **The power goes out halfway:** the next start puts the old version back first. The robot tries again later, twice at most.

The checks are that the robot's two services start, keep running, and can still use the motors if they could before. They can't tell whether it drives well, so try a new version on the floor and stay close.

## Which robots get them

Cards made from version 1.1.0 onwards. The ready-made v1.0.0 image is older, so it can't update itself. To get updates on that robot, [build a new image](build-the-image.md), flash it once, and set `BODY=lego`.

Updates replace the robot's own software, the [`robot/`](../robot) folder. They don't touch Raspberry Pi OS, other packages or Claude Code. If a version ever needs more than that, the page says that it needs a new card image.

## Send out an update

1. Change the code in `robot/`.
2. Add a part to [`CHANGELOG.md`](../CHANGELOG.md) for the new number. The robot's page shows it.
3. Put the new number in [`robot/VERSION`](../robot/VERSION). It has to be higher, such as 1.1.1 after 1.1.0.
4. Push to `main`.

GitHub runs the tests. If they pass, it publishes a release, and the robots find it within about half an hour. If the number hasn't changed, nothing goes out, so you can push work in progress.

## Who controls your robot

Updates run on the robot with full rights, and they come from this repo's releases. So **anyone who can push to the repo can change what its robots do.** If that's you, turn on two-factor sign-in for GitHub and be careful who you add. If you built someone else's robot design and don't want to rely on them, turn automatic updates off.

Claude can't start, change or block an update, and neither can the programs it writes.

Made your own copy of the repo? Put its name in `REPO` in [`robot/update.py`](../robot/update.py) before you build your image, or your robot will follow this one.
