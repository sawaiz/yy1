# Raspberry Pi setup

For the Pi Zero W that goes inside the YY1. Not run on the Pi yet.

## What it uses

| Need | Choice | Why |
|---|---|---|
| System | Raspberry Pi OS Lite (32-bit), Trixie | Current, and the Zero W can't run the 64-bit version |
| Remote access and updates | Raspberry Pi Connect Lite | Remote shell and update scripts from a browser, no router changes. Works on every Pi |
| Local access | SSH with a key, at `yy1.local` | Works without the internet |
| Security fixes | `unattended-upgrades` | Installs them without anyone asking |
| Our own software | Versioned folders with a switch-back | A bad release returns to the last good one |

Connect can also swap the whole system and undo it if the new one fails, but
[only on a Pi 4 or later](https://www.raspberrypi.com/documentation/services/connect.html).
On the Zero W a failed **system** update can mean writing the card again, so keep a spare card ready.

## 1. Write the card

**This erases the whole card.** Use Raspberry Pi Imager, so that you type the Wi-Fi password yourself.

    brew install --cask raspberry-pi-imager

| Imager asks | Choose |
|---|---|
| Device | Raspberry Pi Zero |
| System | Raspberry Pi OS (other) > **Raspberry Pi OS Lite (32-bit)** |
| Storage | The 63.9 GB card. **Never the 251 GB disk** |
| Hostname | `yy1` |
| User | `pnp`, with a password of your own |
| Wi-Fi | Your network name, its password, and your country |
| SSH | On, public key only, using `~/.ssh/id_rsa.pub` |
| Raspberry Pi Connect | On, then sign in |

The Zero W only has 2.4 GHz Wi-Fi, so your network must be available on 2.4 GHz.

## 2. First start

Do this on the desk, not in the machine. Put the card in and power the socket marked `PWR IN`. The first start
can take several minutes. Then:

    ssh pnp@yy1.local

## 3. Updates and recovery

    sudo apt update && sudo apt full-upgrade -y
    sudo apt install -y unattended-upgrades rpi-connect-lite rpi-connect-ota openocd
    loginctl enable-linger
    rpi-connect ota on
    rpi-connect status

`rpi-connect status` should say you are signed in and `Remote update: allowed`. `enable-linger` keeps
Connect running when nobody is logged in.

## 4. Install the control service

From a copy of this repository on the Pi. It writes nothing to the YY1. Not tried on a Pi yet.

    git clone -b smooth-text https://github.com/sawaiz/yy1 && cd yy1
    sudo tools/pi/install.sh

It installs OpenOCD and two services: `yy1-link` talks to the main board, `yy1` runs the web page, the jobs and the touchscreen.
Positions go in `/etc/yy1.toml`. Until that file says `calibrated = true`, the service waits and moves nothing.

    journalctl -fu yy1 -u yy1-link

## 5. Start our firmware from memory

The YY1 still starts NeoDen's firmware. Build ours on the computer and copy it over:

    make -C firmware build/yy1ram.bin
    scp firmware/build/yy1ram.bin pnp@yy1.local:

Then on the Pi, with the bed clear and a hand near the power switch:

    sudo python3 yy1/tools/pi/run_from_ram.py yy1ram.bin

It asks before doing anything, and refuses if NeoDen's firmware is busy. Flash is not written. **Switching the YY1 off and on brings
NeoDen's firmware back, and the machine then homes itself.**

## Rules for our own updates

- Never update or restart while the machine is armed or running a job.
- Keep the last two releases. Start the new one, check that it answers, and switch back if it doesn't.
- Updating the main board's firmware is separate, and needs someone at the machine.
