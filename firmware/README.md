# YY1 main-board firmware

New firmware for the STM32F407VET6 on the NeoDen YY1 main board (`TY309 v1.4`). It answers the serial
protocol the Pi service uses.

**It is written to the flash of one real YY1** and runs there every day ([results](../docs/REAL_TESTS.md)). `make` has no flash target on purpose: go through the [bring-up guide](../docs/BRINGUP.md) and make your own backup first.

    make          # build/yy1fw.bin for the board, build/yy1host for this computer
    make host     # only the desktop build, which the tests use

## What is different from the community firmware

- X, Y and nozzle rotation move together in a straight line, at constant acceleration.
- A stop byte cuts the step pulses at once, even in the middle of a move or homing.
- If the Pi goes quiet for a second, the machine finishes its move, lifts the nozzle and waits, still homed and still
  holding the part. During homing it stops instead.
- Each side of the gantry homes on its own switch, and homing refuses if they differ by over 3 mm.
- Input shaping can cancel vibration after X/Y moves. Off until the machine has been measured.
- It shows its own [start page](../docs/STARTUP.md) until the Pi is there, and takes the screen back when the Pi goes quiet.
- Stop on the touchscreen is handled here, so it works even if the Pi has frozen.
- After 15 minutes without the Pi, everything is switched off.
- If the firmware itself hangs for about two seconds, the chip resets with everything off.
- Homing after a stop goes straight back to level, so it never pushes a lowered nozzle further down. After power-on it still has to search.
- A home switch counts only after three equal readings in a row.
- The last events survive a crash, and `M122` lists them.
- Both Y motors get every pulse.
- A move towards a home switch stops if that switch closes more than 3 mm too early: steps were lost, and the frame is near. X has this only with the gantry at the very back, where its switch is.
- Nothing moves at power-up. The first `G28` has to be asked for.

After a stop the motors stay powered so the head does not drop, vacuum stays on so a part is not lost,
and the peelers and vibrator switch off. Position is forgotten, so it has to home again.

## Commands

Through the mailbox on the `D C G` pads; the serial port belongs to the touchscreen. Each line gets `COMPLETE` or `error: ...`.
A line may end in `*HH`, the exclusive-or of all characters before it. A wrong one is refused and nothing is done.

| Command | Does |
|---|---|
| byte `0x18` | Stop now |
| byte `0x05` | Heartbeat. The first one turns the one-second watch for a silent Pi on |
| `G28 B` | Home all axes. Ends at the front, Y 0; with `B1` at the back, Y 368, where the switch is |
| `G0 X Y Z I J F` | Move. mm, degrees, mm/min. Z goes last. Refuses to slide with a nozzle down |
| `G1 ...` | Same, but sliding with a nozzle down is allowed |
| `M800 P V W D L R S` | Pump, vacuum 1/2, needle, peel left/right, vibrator: 0 or 1. `Q` = how long to vibrate, or the wait after a valve or peeler switches (250 if left out), in ms |
| `M800 E` | 1 holds the nozzle angle, 0 parks at zero and powers down |
| `M105 N1` / `N2` | Is a part on the nozzle? |
| `M114`, `M115`, `M119` | Position, version, raw switch inputs |
| `M122` | Health: time since start, last reset, screen, pump, valves, nozzle motors, and the last 16 events |
| `M203`, `M204` | Show or set top speed (mm/min, up to 45000 on X and Y) and acceleration (mm/s², up to 30000). Z, I and J are in motor degrees. Lost at reset |
| `M836` | Longest step interrupt since start, in ns. At 120,000 steps a second there are 8300 |
| `M593 X Y D` | Input shaping: frequency per axis in Hz (5 to 200, 0 = off) and damping (0 to 0.5). Lost at reset |
| `M906 X Y Z E` | Show or set motor current in percent, E for both nozzle motors. 30 to 100. Above NeoDen's highest (X85 Y90 Z85 E70) for short tests only: nothing measures how hot a motor or its driver gets. Starts at 85, 90, 85, 55. Lost at reset |
| `M810 A S` | Turn one motor by up to 160 steps. A: 0 X, 1 Y left, 2 Y right, 3 Z, 4 and 5 nozzles |
| `M820 S W` | One look by the stock up-camera. S: threshold 1 to 255. W: 1 wide, 0 close. Replies `X Y W H A` in camera counts, or `NONE`, `GARBLED`, `RESTARTED` |
| `M820 S W Q`, `M825` | The same in two halves: ask and stand still for Q ms (0 to 500), then collect the answer later, after driving on. An answer nobody collects is thrown away before the next request |
| `M821` | Up-camera light off, the head's back on |
| `M822 S K L` | Look for one board mark with the stock down-camera. S: threshold. K: NeoDen's search kind, 8, 10, 17 or 23. L: 69. Replies `X Y P Q` in camera counts, or `NONE`, `GARBLED`, `RESTARTED` |
| `M823 S W [L]` | Every bright shape the down-camera sees. S: threshold. W: 1 wide, 0 close (its zoom). L0: with its lamp off. One `SHAPE X Y W H A B` line each, at most 8, then `N` for how many it saw |
| `M824 W L` | The view (W: 1 wide, 0 close) and lamp (L: 1 on, 0 off) of the down-camera's own screen, without a search. The next search sets its own lamp |
| `M830 X Y U V` | Head position with nozzle 1 (X, Y) and nozzle 2 (U, V) over the holder's gap. Forgotten at reset |
| `M831 H S D F Z` | Half a nozzle change. H: head 1 or 2. S: place 1 to 3. D: 1 leave, 0 fetch. F: speed while down, 960 if left out. Z: greatest depth, for rehearsals |
| `M832` | A person has freed the nozzle and brought both level. Needed after a stop inside the holder |
| `M850 S` | 1 lends the touchscreen to the Pi, 0 takes it back |
| `M851 S` | How far the Pi is, for the start page: 1 starting its software, 2 needs its settings file |
| `M18` | Motors off |

Starting limits are cautious guesses: X 10000 mm/min at 1500 mm/s², Y 4000 at 800.

Camera light commands (`M800 T`, `B`) are refused: those pins are the stock cameras' serial lines.

## What has been tested

- The motion, homing and protocol code, compiled for this computer, by counting every step pulse
- A whole job from the Pi service through that code
- The ARM image in QEMU: start-up, interrupts, the mailbox read and written as a debugger does, one step through the real step timer, and a forced crash being recorded
- Start-up, a lost Pi and a restarted display, with the real Pi service and a simulated touchscreen

**Only the real board can show:** pin wiring and directions, continuous stepping from the timer
(QEMU's model of it is broken), the crystal measurement at start-up, and speeds the motors can follow.

## Backup, wiring and first power-up

Follow the [bring-up guide](../docs/BRINGUP.md). It checks the board, saves NeoDen's firmware, works out the
display wiring, and brings the machine up one motor at a time. **Don't send `G28` before its Y motor check:
if the two sides disagree, the gantry would twist.**

## Credits

Pin map, travel, step sizes, cam geometry and homing order come from Ruslan Bukin's
[mdepx/neodenyy1](https://github.com/mdepx/neodenyy1) (BSD-2-Clause) and
[Quis03's fork](https://github.com/Quis03/neodenyy1). The code here is newly written.
