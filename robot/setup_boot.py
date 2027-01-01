"""Runs as root at every start: applies claudebot.txt from the SD card's boot drive.

`python -m robot.setup_boot` applies it. `--report` later writes claudebot-status.txt next to it,
so a robot that never shows up on Wi-Fi can still be diagnosed by reading the card on a computer.
"""

import json
import os
import pwd
import subprocess
import sys
import time

from . import __version__, config
from .client import Robot, RobotError
from .web import hash_password

BOOT = os.environ.get("CLAUDEBOT_BOOT", "/boot/firmware")
ETC = os.environ.get("CLAUDEBOT_ETC", "/etc/claudebot")
SETTINGS = os.path.join(BOOT, "claudebot.txt")
REPORT = os.path.join(BOOT, "claudebot-status.txt")
APPLIED = os.path.join(ETC, "applied")
PROBLEMS = os.path.join(ETC, "problems.json")
SAVED = "(saved)"
SECRETS = ("WIFI_PASSWORD", "CLAUDE_TOKEN", "WEB_PASSWORD", "SSH_PASSWORD")


def run(*cmd, text=None):
    done = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {(done.stderr or done.stdout).strip()[:300]}")
    return done.stdout


def write_private(name, value, owner="claudebot"):
    path = os.path.join(ETC, name)
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(value + "\n")
    user = pwd.getpwnam(owner)
    os.chown(path + ".tmp", user.pw_uid, user.pw_gid)
    os.replace(path + ".tmp", path)


def scrub(text):
    """Swap saved secrets for (saved), keeping everything else as typed."""
    lines = []
    for line in text.splitlines():
        key = line.split("=", 1)[0].strip().upper()
        if "=" in line and key in SECRETS and line.split("=", 1)[1].strip():
            line = f"{key}={SAVED}"
        lines.append(line)
    return "\n".join(lines) + "\n"


def apply_wifi(values):
    name, password = values.get("WIFI_NAME", ""), values.get("WIFI_PASSWORD", "")
    country = values.get("WIFI_COUNTRY", "").upper()
    # raspi-config rewrites cmdline.txt, which the Pi needs to boot. Only do that when the country
    # changed, so an ordinary start can't be ruined by losing power at the wrong moment.
    with open(os.path.join(BOOT, "cmdline.txt"), encoding="utf-8") as f:
        current = f.read()
    if country and f"cfg80211.ieee80211_regdom={country}" not in current.split():
        try:
            run("raspi-config", "nonint", "do_wifi_country", country)
        except RuntimeError:
            raise RuntimeError(f"{country} isn't a two-letter country code") from None
    if not name:
        return
    if password == SAVED:
        done = subprocess.run(["nmcli", "-g", "802-11-wireless.ssid", "connection", "show",
                               "claudebot-wifi"], capture_output=True, text=True, timeout=30,
                              check=False)
        if done.stdout.strip().replace("\\", "") != name.replace("\\", ""):
            raise RuntimeError("WIFI_NAME changed, so type WIFI_PASSWORD again too")
        return
    if password and not 8 <= len(password) <= 63:
        raise RuntimeError("the Wi-Fi password must be 8 to 63 characters")
    run("nmcli", "radio", "wifi", "on")
    subprocess.run(["nmcli", "connection", "delete", "claudebot-wifi"],
                   capture_output=True, timeout=30, check=False)
    cmd = ["nmcli", "connection", "add", "type", "wifi", "con-name", "claudebot-wifi",
           "ifname", "wlan0", "ssid", name, "connection.autoconnect", "yes",
           "802-11-wireless.powersave", "2"]
    if password:
        cmd += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password]
    run(*cmd)


def apply_ssh(values):
    password = values.get("SSH_PASSWORD", "")
    if password == SAVED:
        return
    if not password:
        run("systemctl", "disable", "--now", "ssh")
        run("passwd", "--lock", "pi")
        return
    if len(password) < 8:
        raise RuntimeError("SSH_PASSWORD needs at least 8 characters, so SSH stays off")
    run("chpasswd", text=f"pi:{password}\n")
    run("systemctl", "enable", "ssh")
    run("systemctl", "start", "--no-block", "ssh")


def apply_claude(values):
    token = "".join(values.get("CLAUDE_TOKEN", "").split())
    if not token or token == SAVED:
        return
    if not token.startswith("sk-ant-"):
        raise RuntimeError("CLAUDE_TOKEN should start with sk-ant-")
    write_private("claude-token", token)


def apply_web(values):
    password = values.get("WEB_PASSWORD", "")
    if password and password != SAVED:
        write_private("web-password", hash_password(password))


def changed_settings(values):
    """Settings that differ from the last time the file was applied.

    Only these are used, so editing the Wi-Fi name doesn't undo changes made on the web page.
    """
    try:
        with open(APPLIED, encoding="utf-8") as f:
            before = json.load(f)
    except (OSError, ValueError):
        before = {}
    now = {k: v for k, v in values.items() if k in config.DEFAULTS}
    return {k: v for k, v in now.items() if before.get(k) != v}, now


def apply():
    try:
        with open(SETTINGS, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return
    values = config.parse_text(text)
    path = os.path.join(ETC, "config.json")
    changes, now = changed_settings(values)
    cfg, problems = config.validate({**config.load(path), **changes})
    config.save(cfg, path)
    owner = pwd.getpwnam("claudebot")
    os.chown(path, owner.pw_uid, owner.pw_gid)
    with open(APPLIED, "w", encoding="utf-8") as f:
        json.dump(now, f)

    failed = False
    for name, step in (("Wi-Fi", apply_wifi), ("SSH", apply_ssh),
                       ("Claude", apply_claude), ("Web page", apply_web)):
        try:
            step(values)
        except (RuntimeError, OSError, KeyError, subprocess.SubprocessError) as exc:
            failed = True
            problems.append(f"{name}: {exc}")
    with open(PROBLEMS, "w", encoding="utf-8") as f:
        json.dump(problems, f)

    # If a step failed, keep what was typed so it's retried, and can be corrected on the card.
    if not failed and any(values.get(k) not in (None, "", SAVED) for k in SECRETS):
        with open(SETTINGS, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(scrub(text))
            f.flush()
            os.fsync(f.fileno())


def report():
    """Wait for things to settle, then leave a readable summary on the boot drive."""
    robot, status, addresses = Robot(), None, ""
    for _ in range(24):
        time.sleep(5)
        try:
            status = robot.status()
        except RobotError:
            status = None
        addresses = subprocess.run(["hostname", "-I"], capture_output=True, text=True,
                                   timeout=10, check=False).stdout.strip()
        if status and status["ready"] and addresses:
            break
    lines = [f"ClaudeBot status, written {time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"Software version: {__version__}", ""]
    if addresses:
        lines += ["Network: connected", "Open http://claudebot.local or, if that fails:"]
        lines += [f"  http://{a}" for a in addresses.split() if ":" not in a]
    else:
        lines += ["Network: NOT connected. Check WIFI_NAME, WIFI_PASSWORD and WIFI_COUNTRY"]
    token = os.path.exists(os.path.join(ETC, "claude-token"))
    lines += [f"Claude token: {'saved' if token else 'MISSING'}"]
    if status:
        plugged = [f"{p} ({m['type']})" for p, m in status["motors"].items() if m["connected"]]
        lines += [f"Motors: {', '.join(plugged) or 'none found'}"]
        if status["volts"] is not None:
            lines += [f"Motor power: {status['volts']} V"]
        if status["body"] == "steppers":
            gyro = "working" if status["heading_degrees"] is not None else "not working or off"
            lines += [f"Gyro: {gyro}"]
        lines += [f"SDR: {status['sdr']}", f"Meshtastic radio: {status['meshtastic']}"]
        lines += [f"Problem: {p}" for p in status["problems"]]
    else:
        lines += ["Problem: the hardware service isn't answering"]
    try:
        robot.photo()
        lines += ["Camera: working"]
    except RobotError as exc:
        lines += [f"Camera: {exc}"]
    try:
        with open(PROBLEMS, encoding="utf-8") as f:
            lines += [f"Problem in claudebot.txt: {p}" for p in json.load(f)]
    except (OSError, ValueError):
        pass
    with open(REPORT, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
        f.flush()
        os.fsync(f.fileno())


if __name__ == "__main__":
    report() if "--report" in sys.argv else apply()
