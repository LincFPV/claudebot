#!/bin/bash
# Builds the flashable image. Run through Docker, see docs/build-the-image.md.
#   build.sh make     download Raspberry Pi OS and install ClaudeBot into it
#   build.sh update   copy just the robot code into an image made earlier
#   build.sh pack     shrink and compress the result into /out
set -euo pipefail
BASE=https://downloads.raspberrypi.com/raspios_oldstable_lite_arm64/images/raspios_oldstable_lite_arm64-2026-12-28/2026-12-28-raspios-bookworm-arm64-lite.img.xz
cd /w
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends xz-utils fdisk parted e2fsprogs dosfstools curl ca-certificates >/dev/null

offsets() { sfdisk -d "$1" | sed -n 's/.*start= *\([0-9]*\), size= *\([0-9]*\).*/\1 \2/p'; }
loop() { losetup -f --show -o $(($2 * 512)) --sizelimit $(($3 * 512)) "$1"; }
cleanup() {
  mountpoint -q /m && umount -R /m || true
  for l in ${LOOPS:-}; do losetup -d "$l" 2>/dev/null || true; done
}
trap cleanup EXIT

make_image() {
  if [ ! -f base.img ]; then
    [ -f base.img.xz ] || curl -fL -o base.img.xz "$BASE"
    echo "$(curl -fsSL "$BASE.sha256" | cut -d' ' -f1)  base.img.xz" | sha256sum -c
    xz -dkT0 base.img.xz
  fi
  cp --sparse=always base.img robot.img
  truncate -s +2500M robot.img
  parted -s robot.img resizepart 2 100%
  set -- $(offsets robot.img)
  B=$(loop robot.img "$1" "$2"); R=$(loop robot.img "$3" "$4"); LOOPS="$B $R"
  e2fsck -fp "$R" || [ $? -le 1 ]
  resize2fs "$R"
  mkdir -p /m && mount "$R" /m && mount "$B" /m/boot/firmware
  mount -t proc proc /m/proc; mount --bind /sys /m/sys; mount --bind /dev /m/dev; mount --bind /dev/pts /m/dev/pts
  mv /m/etc/resolv.conf /m/etc/resolv.conf.keep 2>/dev/null || true
  cp /etc/resolv.conf /m/etc/resolv.conf
  mkdir -p /m/tmp/claudebot-src && cp -r /src/robot /src/image /m/tmp/claudebot-src/
  find /m/tmp/claudebot-src -name __pycache__ -prune -exec rm -rf {} +
  chroot /m /bin/bash /tmp/claudebot-src/image/customize.sh
  rm -rf /m/tmp/claudebot-src /m/etc/resolv.conf
  mv /m/etc/resolv.conf.keep /m/etc/resolv.conf 2>/dev/null || true
  df -h /m | tail -1
  sync
}

update_image() {
  set -- $(offsets robot.img)
  R=$(loop robot.img "$3" "$4"); LOOPS="$R"
  mkdir -p /m && mount "$R" /m
  rm -rf /m/opt/claudebot/robot && cp -r /src/robot /m/opt/claudebot/robot
  find /m/opt/claudebot/robot -name __pycache__ -prune -exec rm -rf {} +
  rm -rf /m/opt/claudebot/other /m/opt/claudebot/staging /m/opt/claudebot/trial.json
  install -m 0644 /src/image/files/recover.py /m/opt/claudebot/recover.py
  install -m 0644 /src/image/files/*.service /src/image/files/*.timer /src/image/files/*.path /m/etc/systemd/system/
  install -d -m 0755 /m/var/lib/claudebot-update
  mount --bind /dev /m/dev; mount -t proc proc /m/proc
  chroot /m systemctl enable claudebot-recover claudebot-update.timer claudebot-update.path
  chroot /m /opt/claudebot/venv/bin/python -m compileall -q /opt/claudebot/robot
  B=$(loop robot.img "$1" "$2"); LOOPS="$R $B"
  mkdir -p /b && mount "$B" /b
  sed 's/$/\r/' /src/image/files/claudebot.txt > /b/claudebot.txt
  sync; umount /b
}

pack_image() {
  cp --sparse=always robot.img pack.img
  set -- $(offsets pack.img)
  R=$(loop pack.img "$3" "$4"); LOOPS="$R"
  e2fsck -fp "$R" || [ $? -le 1 ]
  resize2fs -M "$R" 2>/dev/null
  # Leave some room so the first start can work before it grows to fill the card.
  blocks=$(dumpe2fs -h "$R" 2>/dev/null | sed -n 's/^Block count: *//p')
  resize2fs "$R" $((blocks + 64000)) 2>/dev/null
  e2fsck -fn "$R"
  mkdir -p /m && mount "$R" /m && { fstrim /m || true; } && umount /m
  losetup -d "$R"; LOOPS=
  sectors=$(((blocks + 64000) * 8))
  echo ", $sectors" | sfdisk --no-reread -q -N 2 pack.img
  truncate -s $((($3 + sectors) * 512)) pack.img
  xz -T0 -3 -c pack.img > /out/claudebot-v2-pi4.img.xz.part
  mv /out/claudebot-v2-pi4.img.xz.part /out/claudebot-v2-pi4.img.xz
  (cd /out && sha256sum claudebot-v2-pi4.img.xz > claudebot-v2-pi4.img.xz.sha256)
  ls -la /out
}

case "${1:-}" in
  make) make_image ;;
  update) update_image ;;
  pack) pack_image ;;
  *) echo "usage: build.sh make|update|pack"; exit 2 ;;
esac
