#!/bin/bash
# Runs inside the Raspberry Pi OS image (chroot). Installs ClaudeBot.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
SRC=/tmp/claudebot-src

printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d && chmod +x /usr/sbin/policy-rc.d

# Claude Code's own signed package source. Stop if the key isn't Anthropic's published one.
install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://downloads.claude.ai/keys/claude-code.asc -o /etc/apt/keyrings/claude-code.asc
gpg --show-keys --with-colons /etc/apt/keyrings/claude-code.asc |
  grep -q '^fpr:*31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE:' || { echo "Unexpected signing key"; exit 1; }
echo "deb [signed-by=/etc/apt/keyrings/claude-code.asc] https://downloads.claude.ai/claude-code/apt/stable stable main" \
  > /etc/apt/sources.list.d/claude-code.list

apt-get update -q
apt-get install -y -q --no-install-recommends \
  python3-venv python3-picamera2 python3-pil python3-lgpio python3-gpiozero python3-serial \
  fswebcam claude-code rtl-sdr rtl-433 dump1090-mutability fonts-dejavu-core

# ClaudeBot itself
install -d /opt/claudebot
cp -r "$SRC/robot" /opt/claudebot/
install -m 0644 "$SRC/image/files/recover.py" /opt/claudebot/recover.py
python3 -m venv --system-site-packages /opt/claudebot/venv
/opt/claudebot/venv/bin/pip install --no-cache-dir -q buildhat==0.9.0 meshtastic==2.7.11
/opt/claudebot/venv/bin/python -m compileall -q /opt/claudebot/robot
useradd --system --home-dir /var/lib/claudebot-programs --shell /usr/sbin/nologin robot
useradd --system --home-dir /var/lib/claudebot --shell /usr/sbin/nologin claudebot
install -d -o claudebot -g claudebot -m 0755 /etc/claudebot
install -m 0644 "$SRC"/image/files/*.service "$SRC"/image/files/*.timer "$SRC"/image/files/*.path /etc/systemd/system/
install -d -m 0755 /var/lib/claudebot-update
systemctl enable claudebot-recover claudebot-setup claudebot-hardware claudebot-web claudebot-report \
  claudebot-update.timer claudebot-update.path

# Settings file on the drive that Windows and Mac can open
sed 's/$/\r/' "$SRC/image/files/claudebot.txt" > /boot/firmware/claudebot.txt

# Build HAT: serial port on, login console off it
sed -i -E 's/console=(serial0|ttyAMA0|ttyS0),[0-9]+ ?//' /boot/firmware/cmdline.txt
printf '\n# Build HAT\nenable_uart=1\n' >> /boot/firmware/config.txt

# Stepper body: I2C for the gyro, SPI for the screen, and keep the two motor pins that normally idle high switched off
# until the robot software takes over
printf 'dtparam=i2c_arm=on\ndtparam=spi=on\ngpio=5,6=ip,pd\n' >> /boot/firmware/config.txt
echo i2c-dev > /etc/modules-load.d/claudebot-i2c.conf

# The plane decoder would grab the SDR at every start. ClaudeBot runs it only when Claude asks
systemctl disable dump1090-mutability 2>/dev/null || true
systemctl mask dump1090-mutability

# On the first start, Raspberry Pi OS erases all free space on the card before anything else runs.
# Some cards take so long over it that the robot never finishes starting, so leave that step out
# of the start-up files. The weekly version goes too, since it could freeze such a card later.
rm /usr/share/initramfs-tools/scripts/local-bottom/firstboot_fstrim
update-initramfs -u -k all
systemctl disable fstrim.timer

# Name on the network, no first-boot questions, more swap for small Pis
echo claudebot > /etc/hostname
sed -i 's/^127\.0\.1\.1.*/127.0.1.1\tclaudebot/' /etc/hosts
systemctl disable userconfig
systemctl enable getty@tty1
systemctl disable ssh 2>/dev/null || true
sed -i 's/^CONF_SWAPSIZE=.*/CONF_SWAPSIZE=1024/' /etc/dphys-swapfile

# Leave nothing behind that should be unique per robot
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin /var/log/*.log /var/log/apt /root/.cache /root/.gnupg
rm -f /usr/sbin/policy-rc.d
: > /etc/machine-id
dpkg-query -W claude-code python3-picamera2 python3-lgpio rtl-sdr rtl-433 dump1090-mutability > /opt/claudebot/versions.txt
cat /opt/claudebot/versions.txt
