#!/usr/bin/python3
"""Puts the previous robot software back if an update didn't finish properly.

This file lives on the card next to the software, not inside it, and updates never replace it. So
it still works when a new version is broken. It runs at every start before anything else, and
again after each update (see claudebot-recover.service and claudebot-update.service).

An update swaps two folders in one step: LIVE, which runs, and OTHER, the spare. It writes TRIAL
first and deletes it once the new version is known to work. If TRIAL is still there when this runs,
the update didn't get that far.
"""

import ctypes
import json
import os
import subprocess
import sys

LEVEL = 1       # raised when updates start to need something that only a new card image has
ROOT = os.environ.get("CLAUDEBOT_ROOT", "/opt/claudebot")
STATE = os.environ.get("CLAUDEBOT_UPDATE_STATE", "/var/lib/claudebot-update")
LIVE, OTHER = os.path.join(ROOT, "robot"), os.path.join(ROOT, "other")
TRIAL = os.path.join(ROOT, "trial.json")
STATUS = os.path.join(STATE, "status.json")
SERVICES = ("claudebot-hardware", "claudebot-web")


def sync_folder(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write(path, data):
    """Write JSON in one step, so a power cut leaves the old file or the new one."""
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)
    sync_folder(os.path.dirname(path))


def version_in(folder):
    try:
        with open(os.path.join(folder, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def swap():
    """Exchange the two folders. The kernel does it in one step, so LIVE always exists."""
    libc = ctypes.CDLL(None, use_errno=True)
    here, exchange = -100, 2    # AT_FDCWD, RENAME_EXCHANGE
    if libc.renameat2(here, os.fsencode(LIVE), here, os.fsencode(OTHER), exchange):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), LIVE)
    sync_folder(ROOT)


def restart():
    subprocess.run(["systemctl", "restart", *SERVICES], timeout=120, check=False)


def undo():
    """Go back if an update was left unfinished. True if the software was swapped."""
    if not os.path.exists(TRIAL):
        return False
    trial = read(TRIAL)
    tried = trial.get("version")
    swapped = tried is not None and version_in(LIVE) == tried
    if swapped:
        swap()
    os.unlink(TRIAL)
    sync_folder(ROOT)
    status = read(STATUS)
    status.update(state="", previous=None, message=f"Version {tried} {trial.get('why', 'was interrupted')}, "
                                                   f"so the robot is on {version_in(LIVE)}")
    write(STATUS, status)
    return swapped


if __name__ == "__main__":
    if undo() and "--restart" in sys.argv:
        restart()
