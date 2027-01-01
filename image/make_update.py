"""Packs the robot software as an update: `python image/make_update.py OUTPUT_FOLDER`.

GitHub runs this when a new number in robot/VERSION is pushed. See docs/updates.md.
"""

import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Raise this, and LEVEL in image/files/recover.py, when robots need a new card image first.
NEEDS = 1


def notes_for(version):
    with open(os.path.join(HERE, "CHANGELOG.md"), encoding="utf-8") as f:
        found = re.search(rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)", f.read(), re.M | re.S)
    if not found:
        sys.exit(f"CHANGELOG.md has no “## {version}” part. Say what's new there first")
    return found[1].strip()


def main(folder):
    with open(os.path.join(HERE, "robot", "VERSION"), encoding="utf-8") as f:
        version = f.read().strip()
    if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", version):
        sys.exit("robot/VERSION must look like 1.2.3")
    notes = notes_for(version)
    files = []
    for where, folders, names in os.walk(os.path.join(HERE, "robot")):
        folders[:] = [f for f in folders if f != "__pycache__"]
        files += [os.path.relpath(os.path.join(where, n), HERE).replace(os.sep, "/") for n in names]
    packed = io.BytesIO()
    with gzip.GzipFile(fileobj=packed, mode="wb", mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(files):
            with open(os.path.join(HERE, name), "rb") as f:
                data = f.read()
            item = tarfile.TarInfo(name)
            item.size, item.mode = len(data), 0o644
            tar.addfile(item, io.BytesIO(data))
    os.makedirs(folder, exist_ok=True)
    data = packed.getvalue()
    with open(os.path.join(folder, f"claudebot-{version}.tar.gz"), "wb") as f:
        f.write(data)
    with open(os.path.join(folder, "update.json"), "w", encoding="utf-8") as f:
        json.dump({"version": version, "needs": NEEDS, "notes": notes,
                   "sha256": hashlib.sha256(data).hexdigest()}, f, indent=2)
    print(f"Packed {version}: {len(data)} bytes")


if __name__ == "__main__":
    main(sys.argv[1])
