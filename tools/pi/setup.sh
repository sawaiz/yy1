#!/bin/bash
# Prepares a fresh Raspberry Pi OS card for the YY1: updates, remote access tools, this repository, and the control service.
# It writes nothing to the YY1. Safe to run again. Start it like this, so that a lost connection can't cut it off:
#
#   sudo systemd-run --unit=yy1-setup --collect /bin/bash ~/yy1-setup.sh "$USER"
#   journalctl -fu yy1-setup
set -eu
user=${1:?the name of the user who will own the copy of the repository}
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
home=$(getent passwd "$user" | cut -d: -f6)
[ -d "$home" ] || { echo "no such user: $user"; exit 1; }
trap 'code=$?; [ $code = 0 ] && echo "SETUP FINISHED" || echo "SETUP FAILED ($code). Nothing on the YY1 was touched. It is safe to run again."' EXIT
export DEBIAN_FRONTEND=noninteractive
step() { echo "=== $*"; }

step "system updates"
apt-get update
apt-get -y -o Dpkg::Options::=--force-confold full-upgrade
step "tools"
apt-get install -y git tmux unattended-upgrades rpi-connect-lite rpi-connect-ota
# As installed, automatic updates only know Debian's own source. The 32-bit system comes from Raspbian.
cat > /etc/apt/apt.conf.d/52yy1-updates <<'X'
Unattended-Upgrade::Origins-Pattern { "origin=Raspbian,codename=${distro_codename}"; };
Unattended-Upgrade::Automatic-Reboot "false";
X
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'X'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
X
loginctl enable-linger "$user"               # keeps Raspberry Pi Connect running when nobody is signed in

step "this repository"
if [ -d "$home/yy1/.git" ]; then
    runuser -u "$user" -- git -C "$home/yy1" pull --ff-only
else
    runuser -u "$user" -- git clone --depth 1 https://github.com/sawaiz/yy1 "$home/yy1"
fi
step "control service"
sh "$home/yy1/tools/pi/install.sh"
