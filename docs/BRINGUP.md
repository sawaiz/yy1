# YY1 bring-up guide

Wiring, backup and first power-up for the main board in your NeoDen YY1 (SN 1645).

**This guide does not flash anything.** Parts 1 to 4 leave NeoDen's firmware in place. Part 5 is for
the day the new firmware is on the board, and flashing is a separate decision you make at the end of part 4.

Nothing here has been tried on a real YY1. Board details come from published photos and community
firmware ([HARDWARE.md](HARDWARE.md)). Bench commands in part 5 were rehearsed against the desktop
build of the firmware. The backup commands were not run, because they need the board.

**Write down as you go:** [the record sheet](#record-sheet) is at the end.

## What you need

- Raspberry Pi Debug Probe and its cables. It reads the chip, and is also the 3.3 V serial adapter for first tests
- Multimeter, and a way to press onto small pads (or a soldering iron and a 3-pin header)
- Pi Zero W or Zero 2 W with its own USB power supply for the first tests, a 100 Ω resistor for `C` and 100 Ω or 1 kΩ for `D`
- A plug that fits the board's Display socket. Measure the socket before ordering
- A switch that cuts the 24 V supply and that you can reach without leaning over the machine

## Part 1: Look, with the power unplugged

1. Unplug the 24 V supply and wait until the `L-VCC` light is out.
2. Photograph the board, every connector, and the cables. You will refit them from these photos and the
   [connector map](CONNECTORS.md).
3. Find the marking on the edge. The published board says **`TY309 v1.4`**.
   **Different marking? Stop.** The pin map may not apply, and driving a wrong pin can cause damage.
4. Check that the large chip says `STM32F407VET6`.
5. Find these parts:

| Part | Where, in the published photo (SD slot at top left) |
|---|---|
| `D C G` pads, labelled `SWD` | Right of the large chip, above the `L-WORK` light. Holes, no header fitted |
| `Display` socket (`P10`) | Right edge, lowest white socket, just above the green pump terminal |
| `L-VCC` light | Left of the large chip |
| Power switch and 24 V jack | Left edge |

[Published photo](https://raw.githubusercontent.com/mdepx/neodenyy1/master/images/stepper_board.jpg)

## Part 2: Check the lock and back up

### Connect the probe

Use the probe socket marked `D`. Board power off while you connect.

| Board pad | Meaning | Probe wire |
|---|---|---|
| `D` | Data (SWDIO) | Yellow |
| `C` | Clock (SWCLK) | Orange |
| `G` | Ground | Black |

With the power still off, check for continuity from `D` to chip pin 72 and from `C` to pin 76.
The probe does not power the board, so the machine's own 24 V supply has to be on to read the chip.

### Before switching on

Clear the bed and keep hands out. The commands below restart the stock firmware, which may home the machine.

Install the tool on the Mac:

```bash
brew install open-ocd
```

> **Done for SN 1645 on 25 Dec 2026.** The chip is an STM32F407 with 512 KB of flash and is **open** (`0x0fffaaed`).
> Two matching reads are in `backup/stock-20261225-114907/`. They were taken without resetting or pausing the chip,
> using pyOCD instead of the commands below. A copy is in this repository.

### Read the lock state

This reads three registers and writes nothing to flash:

```bash
openocd -f interface/cmsis-dap.cfg -f target/stm32f4x.cfg -c "adapter speed 1000" -c init -c "reset halt" -c "mdw 0xE0042000" -c "mdh 0x1FFF7A22" -c "mdw 0x40023C14" -c "reset run" -c shutdown
```

| Address | What to look for |
|---|---|
| `0xe0042000` | Ends in `413`: it is an STM32F407 |
| `0x1fff7a22` | `0200`: 512 KB of flash |
| `0x40023c14` | The lock. Take the 8 digits and read the **5th and 6th** |

| 5th and 6th digits | Meaning | Do |
|---|---|---|
| `aa` | Open | Carry on with the backup |
| `cc` | Locked for good | Stop. This chip can't be reprogrammed |
| Anything else | Locked | **Stop.** Unlocking erases NeoDen's firmware for good |

For example, `0fffaaed` is open.

If the probe can't connect at all, recheck the three wires, then try `adapter speed 100`. A chip that
still doesn't answer may be locked for good, or its firmware may switch the debug pins off.

**Never run a command containing `unlock`, `mass_erase`, `erase`, `program` or `write` in this part.**

If the board is locked, don't go further with this one. A spare main board lets you develop without
losing the stock firmware.

### Save it twice

Run these from a folder you back up. Each reads the firmware and a few chip-specific values, such as the serial number:

```bash
openocd -f interface/cmsis-dap.cfg -f target/stm32f4x.cfg -c "adapter speed 1000" -c init -c "reset halt" -c "dump_image yy1-stock-a.bin 0x08000000 0x80000" -c "dump_image yy1-otp.bin 0x1FFF7800 0x210" -c "dump_image yy1-uid.bin 0x1FFF7A10 12" -c "dump_image yy1-options.bin 0x1FFFC000 16" -c "reset run" -c shutdown
```

Switch the machine off and on, then read the firmware again:

```bash
openocd -f interface/cmsis-dap.cfg -f target/stm32f4x.cfg -c "adapter speed 1000" -c init -c "reset halt" -c "dump_image yy1-stock-b.bin 0x08000000 0x80000" -c "reset run" -c shutdown
```

### Check the backup

```bash
ls -l yy1-stock-a.bin yy1-stock-b.bin && cmp yy1-stock-a.bin yy1-stock-b.bin && shasum -a 256 yy1-stock-a.bin && xxd -l 16 yy1-stock-a.bin
```

It is good only if **all** of these are true:

- Both files are exactly 524288 bytes.
- `cmp` prints nothing.
- In the `xxd` line, the 4th byte is `20` or `10` and the 8th byte is `08`. All `ff` or all `00` is not a backup.

Keep copies in two places, one of them not on this Mac. The firmware is NeoDen's work, not covered by any licence here.

Switch off, remove the probe, and check that the stock machine still homes and places normally.

### Chosen setup: Pi on the debug pads, powered by USB

The Pi will use `D C G` for flashing, debugging and commands, with its own USB power adapter. The display
stays plugged into the main board. The command link over these pads is [built](STARTUP.md) but **not tried on a real Pi yet**. Until it is,
parts 3 and 4 are the way to send commands, and only for bench tests.

![Pi wiring](images/pi-debug-wiring.svg)

| Board pad | Pi header pin |
|---|---|
| `D` | 18 (GPIO24), through a 100 Ω or 1 kΩ resistor |
| `C` | 16 (GPIO23), through a 100 Ω resistor |
| `G` | 14 (ground) |

The [printed Pi mount](../hardware/pi-mount/README.md) holds all of this and can be fitted from the front.

- Keep the wires under about 15 cm and away from the motor cables.
- Connect nothing else between the Pi and the board while the Pi runs on USB, above all **no 5 V or 3.3 V wire**.
- Connect and disconnect with both the Pi and the machine off.
- **The Pi may stay on while the YY1 is off**, once `yy1-link` from this repository is installed: it drives the pads only while the main
  board has power. For a few seconds after switching off, it can still push up to about 25 mA through 100 Ω into the unpowered chip, more
  than the pins are meant to take. Not measured on the real pads yet.
- **`C` needs 100 Ω.** The first wiring gave garbled replies at every speed until the resistor on `C` was replaced with 100 Ω ([test](REAL_TESTS.md#pi-on-the-debug-pads-26-december-2026)).
  So shut the Pi down before switching the YY1 off when you can.

## Part 3: Find the Display wiring

Only needed for bench tests over serial.


The socket's pinout isn't published, so it has to be measured.
It has 5 positions and 4 wires. Counting from the pump terminal: black, white, grey, empty, red
([photo](images/yy1-1645-main-board.jpg)). Black is probably ground and red supply. Confirm both.

### Power off: find the pins

Unplug the display cable. Number the socket pins from the end nearest the pump terminal, then find:

| Signal | How |
|---|---|
| Ground | Continuity to `G` on the SWD pads |
| Board sends (TX) | Continuity to chip pin **68** (PA9) |
| Board receives (RX) | Continuity to chip pin **69** (PA10) |
| Supply | Whatever is left; measured next |

The chip's pin 1 is at the dot, and pins count anticlockwise. A resistor in the line reads as tens or hundreds
of ohms, which is still a match. If neither data pin reaches the chip, there is a converter chip in between.

### Power on: measure the voltages

Display still unplugged, bed clear, black probe on ground. Don't let the probe tip bridge two pins.

| Reading on the board's TX pin | Meaning | Wiring |
|---|---|---|
| About 3.3 V | Direct from the chip | As shown below |
| About 5 V | 5 V signal | Add a 5 V to 3.3 V level shifter |
| Negative, about -3 to -12 V | RS-232 | Add a MAX3232 board. **Direct wiring would destroy the Pi** |

Note the supply pin's voltage too, but **don't connect it**. Then switch off.

## Part 4: Make and test the cable

### First tests: the Debug Probe

Use the probe socket marked `U`.

| Probe wire | Board's Display pin |
|---|---|
| Orange (probe sends) | RX, through a 1 kΩ resistor |
| Yellow (probe receives) | TX, through a 1 kΩ resistor |
| Black | Ground |

### Later: the Pi

| Pi header pin | Board's Display pin |
|---|---|
| 8 (GPIO14, sends) | RX, through a 1 kΩ resistor |
| 10 (GPIO15, receives) | TX, through a 1 kΩ resistor |
| 6 | Ground |

Power the Pi from its own USB supply until the checks below pass.

### Alternative: powering the Pi from the machine

Not the chosen setup. Kept in case the USB adapter becomes a nuisance.

The best place is the **red and black wires of the Display socket**, through a splitter cable, so
nothing on the board is cut or soldered. The Pi goes in parallel with the display.

1. With the display connected and lit, measure red to black. Go on only between **4.75 and 5.25 V**.
2. Switch off, add a 10 Ω, 5 W resistor from red to black, and switch on for one minute. It draws about 0.5 A,
   like a Pi at its busiest, and **gets hot**. The voltage must stay above 4.75 V and the display must not flicker.
3. Switch off and remove the resistor. `U8`, `L2` and `D1` must not be too hot to touch.
4. Wire red to Pi pin 4 through a 1 A fuse, and black to pin 6.

- **Never connect the Pi's USB power at the same time.** Pin 4 joins straight onto it.
- **Don't use** the pump, peeler or vibrator terminals. They are probably 24 V, and their minus side is switched.
- If any check fails, use a separate 24 V to 5 V converter rated for 2 A or more, fed from the 24 V input through a fuse.
- With the debug pads in use, also run a ground wire from `G` to the Pi beside the two signals.

On the Pi, run `sudo raspi-config`, open **Interface Options > Serial Port**, and answer **No** to the login
shell and **Yes** to the serial hardware. The login shell would send text to the machine. Then add
`dtoverlay=disable-bt` as a last line in `/boot/firmware/config.txt` and restart. That gives the
port a steadier clock. The port is `/dev/serial0`.

### Test the cable away from the machine

Unplug the cable from the board and join its TX and RX ends. Find the port, then open it:

```bash
ls /dev/cu.usbmodem*
```

```bash
cd /Users/sawaiz/neodenyy1 && .venv/bin/python -m serial.tools.miniterm --eol LF /dev/cu.usbmodemXXXX 115200
```

Replace `XXXX` with yours. What you type should appear, and stop appearing when you separate the ends.
`Ctrl+]` exits.

### Rehearse part 5 without the machine

This starts a pretend board and prints a port. Open that port with the command above in a second terminal:

```bash
make -s -C /Users/sawaiz/neodenyy1/firmware host && /Users/sawaiz/neodenyy1/firmware/build/yy1host
```

### Decision point

Everything up to here can be undone by plugging the display back in. Go on to flashing only if:

- [ ] The board says `TY309 v1.4`
- [ ] The chip is open (`aa`)
- [ ] Two matching backups exist, in two places
- [ ] The Display TX voltage is known and the cable suits it
- [ ] The 24 V switch works
- [ ] No urgent boards are waiting. The stock screen, cameras and jobs stop working with the new firmware

On the Pi, with the service stopped (`sudo systemctl stop yy1`) and the bed clear:

    python3 tools/pi/flash_board.py backup/stock-20261225-114907/yy1-stock-a.bin yy1fw.bin
    python3 tools/pi/flash_board.py backup/stock-20261225-114907/yy1-stock-a.bin --restore

The second line puts NeoDen's firmware back, which then homes the machine by itself. It has only been tested in simulation. Use the backup
of your own board: the tool refuses if the rest of the flash doesn't match it.

## Part 5: First power-up with the new firmware

Only after a separate, deliberate flash.

### Rules

- One hand on the 24 V switch whenever a motor is plugged in.
- **`Ctrl+X` stops the machine at once.** It needs a working cable, so the switch comes first.
- Plug and unplug motors **only with the power off**. Doing it live can destroy the drivers.
- Use the serial terminal from part 4, not the Pi service. The service needs measured positions first.
- Every command answers `COMPLETE` or `error: ...`. Anything unexpected: switch off and find out why.
- The terminal doesn't show what you type unless you add `-e` to its command.

### 5.1 Electronics only

Power off. Unplug the six motors (`Y MotorR`, `X Motor`, `Z Motor`, `Head1`, `Head2`, `Y MotorL`), both
peelers and the pump. Leave the vibrator and the sensors in. Connect the serial cable and switch on.

| Type | Expect |
|---|---|
| `M115` | `ok FIRMWARE:yy1fw-0.3 CAPS:stop,watchdog,shaper,upcam RESET:power` |
| `G0 X5` | `error: machine not homed` |
| `M800 S1 Q3000` | The vibrator runs for 3 seconds |
| `M800 S1 Q3000`, then `Ctrl+X` | It stops at once, `error: stopped` |
| `Ctrl+E`, then paste `M800 S1 Q3000` and Enter | It stops after one second, `error: host timeout` |

`RESET:` may say `pin` instead of `power`. No answer or garbage means a wiring or clock problem.
**Don't go on until stop and timeout both work.** `Ctrl+E` starts the one-second watchdog, which
switches itself off once it trips. Paste the command straight after `Ctrl+E`: if you wait longer than a second,
the watchdog has already tripped with nothing to report, so press `Ctrl+E` and paste again.

### 5.2 Switches

Send `M119` with nothing pressed, then while pressing each switch by hand.

| Name | Switch | Pressed |
|---|---|---|
| `X` | X home | `1` |
| `YL` | Left Y | `1` |
| `YR` | Right Y. Homing needs both Y switches | `1` |
| `Z` | Nozzle cam, near level | `1` |
| `NEEDLE` | Needle down | `1` |

`X`, `YL` and `YR` must read `0` away from the switch. **If one is stuck or reversed, don't home.**

### 5.3 Needle, vacuum and peelers

Power off, plug in the pump and peelers, power on. Keep fingers away from the needle.

| Type | Expect |
|---|---|
| `M800 D1`, then `M800 D0` | Needle down, then up |
| `M800 P1 V1` | Pump runs, nozzle 1 sucks |
| `M105 N1` | `ok V:1` with a part covering nozzle 1, `ok V:0` without |
| `M800 V0 W1`, `M105 N2` | The same for nozzle 2, which answers `ok W:` |
| `M800 P0 W0` | Off |
| `M800 L1`, `M800 L0`, then `R1`, `R0` | Left peeler, then right |

### 5.4 One motor at a time

Power off and plug in all six motors, matching your photos. Push the head by hand to the middle of the bed. Power on.

Each command moves about half a millimetre. The second one moves it back.

| Type | Expect |
|---|---|
| `M810 A0 S80`, `M810 A0 S-80` | Head moves **away** from the X switch, then back |
| `M810 A1 S80`, `M810 A1 S-80` | **Left** end of the gantry moves away from the Y switch, then back |
| `M810 A2 S80`, `M810 A2 S-80` | **Right** end does the same, in the **same direction** |
| `M810 A3 S80`, `M810 A3 S-80` | Nozzle 2 goes down slightly, then back |
| `M810 A4 S160`, `M810 A5 S160` | Nozzle 1 turns, then nozzle 2 |
| `M18` | Motors relax |

**If the two Y ends disagree, or either one moves towards the switch, stop.** Homing would twist the
gantry or drive it into the end. Don't swap motor wires: the direction is corrected in the firmware.

The movements are small. A strip of tape with a pencil mark beside each axis makes them easy to see.

### 5.5 First homing, slowly

Clear the bed and take off both nozzle tips. Push the head to the middle, with both ends of the
gantry level. These speeds reset at every power-up:

| Type | Expect |
|---|---|
| `M203 X600 Y600` | X and Y limited to 10 mm/s |
| `G28` | Nozzles rock and level out. The gantry goes to the Y switch, the head goes to the X switch, then the gantry travels to the **far end**. About a minute |
| `M114` | All zeros |

Press `Ctrl+X` or cut the power if anything heads the wrong way, grinds, or passes its switch.

Send `G28` twice more. Every run must end in `COMPLETE`, with the head stopping at the same tape mark.

### 5.6 First moves

Still at the slow limits:

| Type | Expect |
|---|---|
| `G0 X50 F600` | Head moves 50 mm. Check it with a ruler |
| `G0 Y50 F600` | Gantry moves 50 mm |
| `G0 Z2 F300`, `G0 Z0 F300` | Nozzle 2 down 2 mm, then level |
| `G0 I90 F600`, `G0 I0 F600` | Nozzle 1 turns a quarter turn and back |
| `G0 X400` | `error: X out of range`, no movement |
| `G0 X300 F600`, then `Ctrl+X` halfway | Stops at once. `G0 X1` then answers `error: machine not homed` |

Then home, and raise the speed in steps, for example `M203 X1200 Y1200`, then 2000, then 3000. After each step, make
a few long moves and send `G28`. The head must return to the same mark. Stay at or below 3000 until this
is reliable: another owner saw Y lose steps above about 4000.

Touch the motors and the driver chips after ten minutes, with the power off. Too hot to hold means stop and check.

### Done when

- [ ] Stop and timeout work with the motors running
- [ ] Homing lands on the same mark ten times in a row
- [ ] 50 mm on the ruler is 50 mm on both axes
- [ ] Both ends of the gantry stay level

Next come measuring the camera, nozzle and feeder positions, and switching from the terminal to the Pi
service. The up-camera works through `M820`; the down-camera through `M822`, which has only run in simulation.
Homing and the up-camera have been tried from RAM: see [REAL_TESTS.md](REAL_TESTS.md).

## If something goes wrong

| You see | Likely cause |
|---|---|
| No answer to `M115` | TX and RX swapped, or no shared ground |
| Garbage characters | Wrong speed setting, or the board's clock was measured wrongly |
| `error: Z home switch not found` | Z switch unplugged, or the Z motor isn't moving |
| `error: Y home switch not reached` | Wrong Y direction, or the left sensor is unplugged |
| `error: ... home switch stuck` | The switch reads `1` after backing off. Check it with `M119` |
| `error: machine not homed` after a stop | Normal. Position is forgotten after every stop, so send `G28` |
| `error: line lost` | Commands were sent too fast. Wait for each answer |
| `RESET:watchdog` in `M115` | The firmware hung and restarted. Note what you did just before |

## Record sheet

| Item | Yours |
|---|---|
| Board marking | |
| Main chip marking | |
| Lock register (`0x40023c14`) | |
| Backup SHA-256 | |
| Backup kept at | |
| Display socket: number of pins and spacing | |
| Ground / TX / RX / supply pin | |
| TX voltage, supply voltage | |
| Left Y and right Y direction correct? | |
| Highest speed that stays accurate, X / Y | |

## Sources

Backup approach, pad labels and pins: [mdepx/neodenyy1](https://github.com/mdepx/neodenyy1). Speeds and first-move
checks: [Quis03's setup notes](https://github.com/Quis03/neodenyy1/blob/master/SETUP.md). Probe wire colours:
[Raspberry Pi's Debug Probe documentation](https://www.raspberrypi.com/documentation/microcontrollers/debug-probe.html).
The Pi serial settings are the usual ones for this Pi, from memory; check them when you set it up.
