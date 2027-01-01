# Raspberry Pi setup

For the Pi Zero W that goes inside the YY1. It takes over from the Debug Probe: once it is wired to `D C G`, everything the probe did is
done through the Pi, from anywhere you can reach it. On the real Pi since 25 December 2026: the card, Wi-Fi,
SSH, `setup.sh` (11 minutes) and both services starting. Not yet: anything over `D C G`, because it isn't wired.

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
| User | `sawaiz`, or your own name in every command below, with a password of your own |
| Wi-Fi | Your network name, its password, and your country |
| SSH | On, public key only, using `~/.ssh/id_rsa.pub` |
| Raspberry Pi Connect | On, then sign in |

The Zero W only has 2.4 GHz Wi-Fi, so your network must be available on 2.4 GHz.

## 2. First start

Do this on the desk, not in the machine. Put the card in and power the socket marked `PWR IN`. The first start
can take several minutes. Then:

    ssh sawaiz@yy1.local

## 3. Install everything

One script does the system updates, automatic updates, this repository in `~/yy1`, and the control service. It writes nothing to the YY1.
On a Zero W it takes a while. It runs on its own, so closing the window doesn't stop it. From the computer:

    scp tools/pi/setup.sh sawaiz@yy1.local:yy1-setup.sh
    ssh -t sawaiz@yy1.local 'sudo systemd-run --unit=yy1-setup --collect /bin/bash ~/yy1-setup.sh "$USER"'
    ssh sawaiz@yy1.local journalctl -fu yy1-setup

It ends with `SETUP FINISHED`. Then sign in to Raspberry Pi Connect, which needs your own account:

    ssh -t sawaiz@yy1.local 'rpi-connect on && rpi-connect signin && rpi-connect ota on; rpi-connect status'

Automatic updates cover Raspbian's packages and never restart the Pi. Raspberry Pi's own packages, such as the kernel, wait for a
`sudo apt full-upgrade`. To update only the control service later: `sudo yy1-update`. It installs GitHub's `master`, and refuses while the YY1 is armed or working.

**Updates without a password (optional):** run `sudo tools/pi/allow_updates.sh` once in `~/yy1`. Your account may then run `yy1-update` and its
`check`, `pause` and `resume` without a password; everything else still asks. Anyone who gets into your account on the Pi can do the same, and
anyone who can push to `master` decides what gets installed, as root. Undo it with `sudo rm /etc/sudoers.d/yy1-update`.

## 4. Install the control service

`setup.sh` has already run this part, [`install.sh`](../tools/pi/install.sh). It installs OpenOCD and two services: `yy1-link` talks to the main board, `yy1` runs the web page, the jobs and the touchscreen.
The service checks the firmware response to `M115` and the [screen page version](DISPLAY.md#how-it-works) before arming or starting a job. Open **Machine** on the web to check all three versions. The Pi uses `--probe` to access the display. A serial-only connection cannot verify the pages, so jobs stay disabled.

Use `/etc/yy1.toml` for the feeder layout and machine options. Defining feeder tables replaces the default 53-slot layout. Include only the slots you use, with the correct tape bank or tray dimensions. Each table needs `kind`, `x` and `y`. The touchscreen asks for the measured coordinates even if the table has values. The old `calibrated = true` flag is ignored.

**Before setup is finished** you can arm the machine to home, move, jog, look with the down-camera and run the movement calibration. Sideways moves run at full speed, up to 250 mm/s on each axis, so keep hands clear and stay by the power switch. A nozzle is lowered slowly and by 1 mm at most per press. Homing always uses its own slow speeds. Jobs, picking, feeding, the pump and the vacuum stay locked. Jog to a point, read X and Y on the Move page, disarm, then enter them.

**You don't have to measure the slots.** Most values come from [NeoDen's stored calibration](STOCK_SETTINGS.md). After the import:

1. Enter the board size on the touchscreen under **Machine → Setup**, disarmed.
2. Arm and home. In step 5 of the web page, **Check**, choose a loaded slot, for example 13, and press **Go to slot 13**.
   The camera goes to its best guess at full speed, with everything raised.
3. Compare the crosshair on the down-camera's own screen with the middle of the part. Jog with the small arrows until the crosshair is on the middle of the part, then press **Save**.
4. Do the same on the other side, for example slot 34. Its best guess already includes what you corrected at the first. If both are off by the same amount, all positions are corrected and jobs unlock.

### Checking one slot

The same card works later for any slot, and after every new tape:

| Button | Compare | If it is off |
|---|---|---|
| Go to slot | Crosshair and the middle of the part | Jog and save: only this slot's pickup point changes |
| Camera on hole | Crosshair and the middle of the sprocket hole | Jog and save: only this slot's hole changes |
| Needle over hole | From the side, the raised needle and the hole | If the camera check was good, the needle offset is wrong: correct it under Setup |
| Nozzle 1 or 2 over pickup | From the side, the raised nozzle and the part | The same for that nozzle's offset |

The last three are under **Other checks**. **Camera view** switches the camera's own screen between close and wide. There is nothing in between. **Lamp** turns its light off, which helps when the tape or board
reflects it. Use wide to find the part and close to line it up;
each camera button goes back to close with the lamp on. Measurements always use the lamp.

A correction of more than 1.5 mm is refused, because the next hole or part could be meant. The two raised checks are rough, as you judge by eye
from above the tape. Only a person can save; an agent can only bring the head there. **[simulated only]**

A slot without measurements only blocks jobs that use it.

With both nozzles empty and the machine disarmed, open **Machine → Setup** on the touchscreen. Enter measurements taken independently. The buttons adjust numbers without moving the head. Enter X and Y in machine coordinates, offsets relative to the down camera, and surface heights above the bare bed. For tape, enter signed travel per pocket. For a tray, enter signed pocket spacing. **Save and advance** stores each field in `geometry.json` in the service data folder. **Next field** skips without saving. Review missing fields and saved values on the web under **Machine → Setup**. A change to the feeder layout requires fresh measurements.

The service checks completeness, ranges and board fit. It cannot verify that the entered numbers match the physical machine. The optional nozzle holder still needs its own [configuration](NOZZLE_CHANGE.md).

    journalctl -fu yy1 -u yy1-link

`yy1-link` drives the pads only while the YY1 is on. It first drains `D` and looks if something pulls it up again, 40 times over about a
second: the main board's chip does when it has power, and a loose wire, which picks up mains hum, did not in 474 tries. It
lets go again within a few seconds of the YY1 going off. So the Pi can stay on all the time.

**The access token** opens the web page. Show it in your own terminal with `sudo cat /home/yy1/.config/yy1/token`. Each browser remembers it, so you
enter it once per device. *Machine, This browser, Forget token* removes it, which you should do on a device others use.

## 5. Start our firmware from memory

The YY1 still starts NeoDen's firmware. Build ours on the computer and copy it over:

    make -C firmware build/yy1ram.bin
    scp firmware/build/yy1ram.bin sawaiz@yy1.local:

Then on the Pi, with the bed clear and a hand near the power switch:

    sudo python3 yy1/tools/pi/run_from_ram.py yy1ram.bin

It asks before doing anything, and refuses if NeoDen's firmware is busy. Flash is not written. **Switching the YY1 off and on brings
NeoDen's firmware back, and the machine then homes itself.**

## 6. The Pi as the debug probe

Stop the control service while you use a bench tool, and start it again afterwards. `yy1-link` keeps running.

    sudo systemctl stop yy1
    sudo systemctl start yy1

| Way | When | How |
|---|---|---|
| On the Pi | Long jobs, such as loading the screen. A lost Wi-Fi connection can't cut them off | `ssh -t sawaiz@yy1.local tmux new -A -s yy1`, then run the tool there |
| From your computer | Quick looks and tools that need the compiler | `ssh -L 6666:127.0.0.1:6666 sawaiz@yy1.local`, and `YY1_PROBE=127.0.0.1` in front of the command |
| From outside your home | Anything on the Pi | The shell in Raspberry Pi Connect |

OpenOCD listens only inside the Pi, so every way goes through your SSH key or your Raspberry Pi login. **Don't forward its ports on your
router:** whoever reaches them controls the machine.

**Load the touchscreen pages.** Build them on the computer and copy them over:

    python tools/screens/build.py backup/display-20261225 firmware/build/pages
    scp -r firmware/build/pages sawaiz@yy1.local:

**Everything in one go**, with `yy1ram.bin` copied over as well: `sudo tools/pi/bring_up.sh ~/pages ~/yy1ram.bin` installs the service,
loads the pages, starts our firmware from memory and starts the web page. Or by hand, in `tmux`, with the service stopped and the bed clear:

    cd yy1 && python3 tools/bench/screen_install.py backup/display-20261225 ~/pages

This writes the display's flash, so **don't switch the YY1 off while it runs**. It frees the motors first, and checks every file afterwards.
If it breaks off, run it again. `--restore` in place of `~/pages` puts NeoDen's pages back.

**Step through the code with GDB.** Not while anything is moving: a halted chip stops the motors dead, but leaves them, the pump and the
valves switched on.

    sudo systemctl stop yy1 yy1-link
    sudo openocd -c "set DEBUG 1" -f /opt/yy1/tools/pi/openocd.cfg
    ssh -L 3333:127.0.0.1:3333 sawaiz@yy1.local          # on the computer
    arm-none-eabi-gdb firmware/build/yy1ram.elf -ex "target extended-remote :3333"

Writing flash from GDB is switched off. Start `yy1-link` and `yy1` again afterwards.

**What still needs you at the machine:** switching it on and off, and the emergency cut. Run nothing that moves it from afar unless someone
is there.

## Rules for our own updates

- Never update or restart while the machine is armed or running a job.
- Keep the last two releases. Start the new one, check that it answers, and switch back if it doesn't.
- Updating the main board's firmware is separate, and needs someone at the machine.
