# Troubleshooting

Leave the robot on for five minutes, then put its card in your computer and read `claudebot-status.txt` on the `bootfs` drive. It says whether Wi-Fi, the motors, the camera and the token are working.

| What you see | What to try |
| --- | --- |
| http://claudebot.local won't open | Check that your phone is on the same Wi-Fi. To fix the robot's Wi-Fi, edit `claudebot.txt` on the card and type the Wi-Fi password again |
| "Claude Code is still downloading" | That's normal on the first start. Give it a few minutes with internet |
| "Add your Claude token in Settings first" | Paste the token from `claude setup-token` into **Settings** |
| A wheel turns backward | Change its **Reverse** box in **Settings**, save, and test again |
| It won't drive forward | The distance sensor may not be answering. Check its wires, or untick it in **Settings** |
| Photos are black | The webcam's privacy cover is shut |
| v2 keeps reporting a problem with a part you haven't fitted | Untick that part in **Settings** |
| An update didn't install | **Settings** says why. The robot stays on the version that worked |
| LEGO motors don't turn | The Build HAT needs its 8 V supply. USB-C power isn't enough |

## Look deeper

Put a password after `SSH_PASSWORD=` in `claudebot.txt`, restart, and connect with `ssh pi@claudebot.local`. Useful there:

```bash
journalctl -u claudebot-hardware -u claudebot-web -f     # live logs
journalctl -u claudebot-update -u claudebot-recover      # updates
journalctl -u claudebot-claude                           # the first-start download (v1 release image)
sudo apt update && sudo apt upgrade claude-code          # newer Claude Code
```
