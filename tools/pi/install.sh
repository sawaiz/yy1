#!/bin/sh
# Sets the control service up on the Pi. Run it on the Pi, from a copy of this repository:  sudo tools/pi/install.sh
# It writes nothing to the YY1. Safe to run again after an update.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
here=$(cd "$(dirname "$0")/../.." && pwd)
apt-get install -y openocd python3-venv rsync tmux iw wireless-tools
command -v pinctrl >/dev/null || apt-get install -y raspi-utils      # yy1-link needs it to see if the YY1 is on
id yy1 >/dev/null 2>&1 || useradd --system --create-home yy1
mkdir -p /opt/yy1
rsync -a --delete --exclude .git --exclude .venv --exclude backup --exclude model --exclude docs "$here/" /opt/yy1/
[ -d /opt/yy1/.venv ] || python3 -m venv /opt/yy1/.venv
/opt/yy1/.venv/bin/pip install --prefer-binary -r /opt/yy1/requirements.txt
[ -f /etc/yy1.toml ] || echo '# Configure feeders here and enter measurements on Machine / Setup.' > /etc/yy1.toml
cp /opt/yy1/tools/pi/*.service /etc/systemd/system/
install -m 755 /opt/yy1/tools/pi/yy1-update /usr/local/sbin/yy1-update
systemctl daemon-reload
systemctl enable yy1-link yy1
systemctl restart yy1-link yy1
echo "Installed. See how it is doing with:  journalctl -fu yy1 -u yy1-link"
