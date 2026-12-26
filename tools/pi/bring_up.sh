#!/bin/sh
# On the Pi: install the service, load the touchscreen pages, start our firmware from memory, start the web page.
#   sudo tools/pi/bring_up.sh PAGES_FOLDER [YY1RAM.BIN]      leave the last one out if our firmware is in the flash
# Run it inside tmux, so a lost connection can't cut it off. It writes the display's flash but never the main board's.
# Nothing is moved, but the motors let go. DON'T SWITCH THE YY1 OFF until it says it is done.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
here=$(cd "$(dirname "$0")/../.." && pwd)
pages=$(cd "$1" && pwd); image=${2:+$(realpath "$2")}
for f in library icons touch fields font18 font19 font20 font21; do [ -s "$pages/$f.bin" ] || { echo "missing $f.bin"; exit 1; }; done
[ -z "$image" ] || [ -s "$image" ]
echo "== 1 of 4: installing the service"
"$here/tools/pi/install.sh"
trap 'systemctl start yy1' EXIT
systemctl stop yy1
echo "== waiting for the debug link"
n=0
until python3 -c "import socket; socket.create_connection(('127.0.0.1', 6666), 2)" 2>/dev/null; do
    n=$((n + 1)); [ $n -lt 30 ] || { echo "the main board isn't answering. Is the YY1 on?"; exit 1; }; sleep 2
done
echo "== 2 of 4: loading the touchscreen pages. Don't switch the YY1 off"
python3 "$here/tools/bench/screen_install.py" "$here/backup/display-20261225" "$pages"
echo "== 3 of 4: starting our firmware"
if [ -n "$image" ]; then python3 "$here/tools/pi/run_from_ram.py" "$image"; else
    python3 -c "import socket; s = socket.create_connection(('127.0.0.1', 6666)); s.sendall(b'reset run\x1a'); s.recv(99)"
fi
echo "== 4 of 4: starting the web page"
systemctl start yy1
echo "DONE"
