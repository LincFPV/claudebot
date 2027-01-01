#!/bin/bash
# Makes the copy of an image that can be shared. Run through Docker, see docs/build-the-image.md.
#   share.sh IN.img.xz OUT.img.xz
# It takes Claude Code out, because that belongs to Anthropic, and adds a service that downloads
# it from Anthropic the first time the robot starts.
set -euo pipefail
IN=$1 OUT=$2
cd /w
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends xz-utils fdisk e2fsprogs >/dev/null
LOOP=
cleanup() { mountpoint -q /m && umount -R /m || true; [ -z "$LOOP" ] || losetup -d "$LOOP" 2>/dev/null || true; }
trap cleanup EXIT

xz -dcT0 "$IN" > share.img
set -- $(sfdisk -d share.img | sed -n 's/.*start= *\([0-9]*\), size= *\([0-9]*\).*/\1 \2/p')
LOOP=$(losetup -f --show -o $(($3 * 512)) --sizelimit $(($4 * 512)) share.img)
mkdir -p /m && mount "$LOOP" /m
mount --bind /dev /m/dev; mount -t proc proc /m/proc
chroot /m dpkg --purge claude-code
[ ! -e /m/usr/bin/claude ]
install -m 0755 /src/image/files/install-claude.sh /m/opt/claudebot/install-claude.sh
install -m 0644 /src/image/files/claudebot-claude.service /m/etc/systemd/system/claudebot-claude.service
ln -sf /etc/systemd/system/claudebot-claude.service /m/etc/systemd/system/multi-user.target.wants/claudebot-claude.service
sed -i 's/"The Claude Code program is missing from this robot"/("Claude Code is still downloading. That happens once, on the "\n                       "first start, and takes a few minutes. Try again shortly")/' /m/opt/claudebot/robot/agent.py
chroot /m /opt/claudebot/venv/bin/python -m compileall -q /opt/claudebot/robot
grep -c 'still downloading' /m/opt/claudebot/robot/agent.py
sed -i '/^claude-code/d' /m/opt/claudebot/versions.txt
rm -rf /m/var/lib/apt/lists/* /m/var/cache/apt/*.bin /m/var/log/dpkg.log /m/var/log/apt
umount /m/proc /m/dev
fstrim /m || true
umount /m

# Shrink it, with some room so the first start can work before it grows to fill the card
e2fsck -fp "$LOOP" || [ $? -le 1 ]
resize2fs -M "$LOOP" 2>/dev/null
blocks=$(dumpe2fs -h "$LOOP" 2>/dev/null | sed -n 's/^Block count: *//p')
resize2fs "$LOOP" $((blocks + 64000)) 2>/dev/null
e2fsck -fn "$LOOP"
mount "$LOOP" /m && { fstrim /m || true; } && umount /m
losetup -d "$LOOP"; LOOP=
sectors=$(((blocks + 64000) * 8))
echo ", $sectors" | sfdisk --no-reread -q -N 2 share.img
truncate -s $((($3 + sectors) * 512)) share.img
xz -T0 -6 -c share.img > "$OUT.part" && mv "$OUT.part" "$OUT"
(cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256")
rm share.img; ls -la "$(dirname "$OUT")"
