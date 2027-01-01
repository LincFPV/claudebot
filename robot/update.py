"""Over-the-air updates: fetches new robot software from GitHub, and goes back if it fails.

Runs as root from claudebot-update.service, which a timer starts every half hour and the page's
buttons start at once. It only replaces this folder. The steps:

1. Read update.json from the newest GitHub release.
2. Download that version, compare its checksum, unpack it, and check that it loads.
3. Wait until nobody is using the robot, unless someone pressed Install.
4. Swap it in, restart the robot's services, and check that they answer and stay up.
5. If they don't, or the power goes out first, recover.py swaps the old version back.
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request

import recover      # next to this package on the robot, in image/files in the repo

from . import __version__, config

# Whoever can publish releases here can change what runs on the robot, so this is fixed in the
# code, where neither the page nor Claude can change it. Using your own copy? Put its name here.
REPO = "LincFPV/claudebot"
SOURCE = os.environ.get("CLAUDEBOT_UPDATE_URL", f"https://github.com/{REPO}/releases")
REQUEST = os.environ.get("CLAUDEBOT_UPDATE_REQUEST", "/var/lib/claudebot/update-request")
HARDWARE = "http://127.0.0.1:8090/version"
PAGE = "http://127.0.0.1/api/local"
TESTER = "robot"            # the limited user that first loads a new version
MAX_BYTES = 20_000_000
IDLE_SECONDS = 180          # an automatic update waits for this much quiet
START_SECONDS = 180         # how long a new version gets to start
STEADY_SECONDS = 20         # and how long it then has to stay up
NEW_CARD = "Version {} needs a new SD card image, so it can't be installed from here"


class Problem(Exception):
    """Something to show on the page. Nothing was changed."""


class TrialFailed(Exception):
    """The new version was running and didn't work."""


def number(version):
    return tuple(int(part) for part in version.split("."))


def earlier_version():
    """The older version kept on the card, if there is one. A newer one there has failed."""
    spare, current = recover.version_in(recover.OTHER), recover.version_in(recover.LIVE)
    return spare if spare and number(spare) < number(current) else None


def say(**changes):
    """Update the status that the page shows."""
    status = recover.read(recover.STATUS)
    status.update(changes, previous=earlier_version())
    recover.write(recover.STATUS, status)
    return status


def take_order():
    """What the page asked for: check, install or back. Empty when the timer started this."""
    order = ""
    try:
        # The page's user owns this folder, so don't follow links or wait on odd files
        fd = os.open(REQUEST, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            order = f.read(20).decode("ascii", "replace").strip()
    except OSError:
        pass
    try:
        os.unlink(REQUEST)
    except OSError:
        pass
    return order if order in ("check", "install", "back") else ""


# ---- finding and fetching ------------------------------------------------------------------------

def fetch(path, limit):
    request = urllib.request.Request(f"{SOURCE}/{path}", headers={"User-Agent": "claudebot"})
    try:
        with urllib.request.urlopen(request, timeout=30) as res:
            if SOURCE.startswith("https:") and not res.url.startswith("https:"):
                raise Problem("GitHub sent the robot to an unsafe address, so it stopped")
            data = res.read(limit + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise Problem("No update has been published yet") from None
        raise Problem(f"GitHub answered with error {exc.code}. Try again later") from None
    except OSError:
        raise Problem("The robot couldn't reach GitHub. Check its internet connection") from None
    if len(data) > limit:
        raise Problem("The update is too big to be right, so it wasn't used")
    return data


def newest():
    """The newest release's details."""
    try:
        found = json.loads(fetch("latest/download/update.json", 100_000))
        update = {"version": str(found["version"]), "needs": int(found["needs"]),
                  "sha256": str(found["sha256"]), "notes": str(found.get("notes", ""))[:2000]}
    except (ValueError, KeyError, TypeError):
        raise Problem("The update's details don't make sense, so it wasn't used") from None
    if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", update["version"]):
        raise Problem("The update's version number doesn't make sense, so it wasn't used")
    return update


def unpack(data, folder):
    """Unpack plain files under robot/ and refuse anything else."""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        total = 0
        for item in tar:
            parts = item.name.split("/")
            total += item.size
            if not item.isfile() or parts[0] != "robot" or len(parts) < 2 or total > MAX_BYTES \
                    or any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", p) for p in parts):
                raise Problem("The update holds something it shouldn't, so it wasn't used")
            path = os.path.join(folder, *parts)
            os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
            with open(path, "xb") as f:
                f.write(tar.extractfile(item).read())
            os.chmod(path, 0o644)


def prepare(update):
    """Download a version into OTHER, ready to swap in."""
    version = update["version"]
    data = fetch(f"download/v{version}/claudebot-{version}.tar.gz", MAX_BYTES)
    if hashlib.sha256(data).hexdigest() != update["sha256"]:
        raise Problem("The download was damaged, so it wasn't used. Try again later")
    staging = os.path.join(recover.ROOT, "staging")
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging, mode=0o755)
    try:
        try:
            unpack(data, staging)
        except (tarfile.TarError, EOFError, OSError) as exc:
            raise Problem(f"The update couldn't be unpacked ({exc})") from None
        fresh = os.path.join(staging, "robot")
        if recover.version_in(fresh) != version:
            raise Problem("The update isn't the version it says it is, so it wasn't used")
        check_it_loads(staging)
        shutil.rmtree(recover.OTHER, ignore_errors=True)
        os.rename(fresh, recover.OTHER)
        os.sync()
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def check_it_loads(staging):
    """Compile the new version, then load every part of it as a user that can't change anything."""
    compiled = subprocess.run([sys.executable, "-m", "compileall", "-q", "-s", staging,
                               "-p", recover.ROOT, os.path.join(staging, "robot")],
                              capture_output=True, timeout=300, check=False)
    parts = ("daemon", "web", "mcp_server", "setup_boot", "update", "stepper", "hardware",
             "camera_mount", "gyro", "ultrasonic")
    limited = {"user": TESTER, "group": TESTER, "extra_groups": []} if TESTER else {}
    loaded = subprocess.run(
        [sys.executable, "-c", "import " + ", ".join(f"robot.{p}" for p in parts)], cwd="/",
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": f"{staging}:{os.path.dirname(recover.__file__)}"},
        capture_output=True, text=True, timeout=120, check=False, **limited)
    if compiled.returncode or loaded.returncode:
        print(loaded.stderr, file=sys.stderr)
        raise Problem("The new version has a mistake in it, so it wasn't installed")


# ---- swapping it in ------------------------------------------------------------------------------

def ask(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as res:
            return json.loads(res.read(10_000))
    except (OSError, ValueError):
        return {}


def wait_until_steady(version, need_motors):
    """Wait for both services to run this version and keep running it."""
    deadline = time.monotonic() + START_SECONDS
    steady, since = None, 0
    while time.monotonic() < deadline + STEADY_SECONDS:
        hardware, page = ask(HARDWARE), ask(PAGE)
        now = None
        if hardware.get("version") == page.get("version") == version \
                and (hardware.get("ready") or not need_motors):
            now = (hardware["pid"], page["pid"])
        if now != steady:
            steady, since = now, time.monotonic()
        if steady and time.monotonic() - since >= STEADY_SECONDS:
            return
        if not steady and time.monotonic() > deadline:
            break
        time.sleep(1)
    raise TrialFailed


def switch(version, why):
    """Run the version that's in OTHER, and keep it only if it works."""
    motors_worked = bool(ask(HARDWARE).get("ready"))
    status = recover.read(recover.STATUS)
    tries = {**status.get("tries", {}), version: status.get("tries", {}).get(version, 0) + 1}
    say(state="installing", message=f"{why} {version}. The robot restarts itself", tries=tries)
    recover.write(recover.TRIAL, {"version": version})
    recover.swap()
    recover.restart()
    try:
        wait_until_steady(version, motors_worked)
    except TrialFailed:
        skip(version, "It didn't start properly when this robot tried it.")
        recover.write(recover.TRIAL, {"version": version, "why": "didn't start properly"})
        raise
    os.unlink(recover.TRIAL)
    recover.sync_folder(recover.ROOT)
    held = recover.read(recover.STATUS).get("skip", {})
    say(state="", message=f"Version {version} is installed",
        tries={v: n for v, n in tries.items() if v != version},
        skip={v: why for v, why in held.items() if v != version})


def skip(version, reason):
    """Remember not to install this version again unless someone presses Install."""
    say(skip={**recover.read(recover.STATUS).get("skip", {}), version: reason})


def go_back():
    spare, current = earlier_version(), recover.version_in(recover.LIVE)
    if not spare:
        raise Problem("There's no earlier version on this card to go back to")
    switch(spare, "Going back to version")
    skip(current, "You went back from it.")


def update(order):
    say(state="checking", message="Checking for updates")
    found = newest()
    version, status = found["version"], say(latest=found["version"], notes=found["notes"],
                                            checked=int(time.time()))
    if number(version) <= number(__version__):
        return say(state="", message="Up to date")
    if found["needs"] > recover.LEVEL:
        raise Problem(NEW_CARD.format(version))
    held = status.get("skip", {}).get(version)
    if not held and status.get("tries", {}).get(version, 0) >= 2:
        held = "It was interrupted twice."
    if order != "install":
        if held:
            return say(state="", message=f"Version {version} is out, but won't install by itself. "
                                         f"{held}")
        if order == "check" or config.load()["AUTO_UPDATE"] != "on":
            return say(state="", message=f"Version {version} is ready to install")
        if ask(PAGE).get("idle_seconds", IDLE_SECONDS) < IDLE_SECONDS:
            return say(state="", message=f"Version {version} will install when nobody is using "
                                         "the robot")
    say(state="downloading", message=f"Downloading version {version}")
    prepare(found)
    if order != "install" and ask(PAGE).get("idle_seconds", IDLE_SECONDS) < IDLE_SECONDS:
        return say(state="", message=f"Version {version} will install when nobody is using the "
                                     "robot")
    return switch(version, "Installing version")


def main():
    order = take_order()
    try:
        go_back() if order == "back" else update(order)
    except Problem as exc:
        say(state="", message=str(exc))
    except TrialFailed:
        sys.exit(1)     # claudebot-update.service runs recover.py next, which goes back
    except Exception as exc:
        say(state="", message=f"The update stopped with an error ({type(exc).__name__}: {exc})")
        raise


if __name__ == "__main__":
    main()
