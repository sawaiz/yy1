#!/bin/sh
# Lets your account on the Pi run yy1-update without a password, and nothing else:  sudo tools/pi/allow_updates.sh
# Undo it with:  sudo rm /etc/sudoers.d/yy1-update
# Whoever gets into your account can then update, stop and start the control service. Whoever can push to the repository's master decides
# what an update installs, and the installer runs as root.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
user=${SUDO_USER:-}
case "$user" in ""|root|*[!a-z0-9_-]*) echo "run it with sudo from your own account"; exit 1 ;; esac
here=$(cd "$(dirname "$0")" && pwd)
install -o root -g root -m 755 "$here/yy1-update" /usr/local/sbin/yy1-update
rule=$(mktemp)
trap 'rm -f "$rule"' EXIT
c=/usr/local/sbin/yy1-update
echo "$user ALL=(root) NOPASSWD: $c \"\", $c check, $c pause, $c resume" > "$rule"
visudo -cqf "$rule"
install -o root -g root -m 440 "$rule" /etc/sudoers.d/yy1-update
visudo -cq || { rm -f /etc/sudoers.d/yy1-update; echo "the rule was refused and removed"; exit 1; }
echo "$user can now run: sudo yy1-update"
