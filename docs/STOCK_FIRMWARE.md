# Stock main-board firmware: design and bugs

NeoDen's firmware for the YY1 main board, from SN 1645 (STM32F407VET6, image SHA-256 starting `ac36c5affccc0580`).
Camera and touchscreen messages are in [STOCK_PROTOCOL.md](STOCK_PROTOCOL.md). Where this and the community firmware
disagree, this wins: it ran this machine.

- **[live]** read from the running machine over the debug header, without pausing it
- **[run]** the original code was run in an emulator with chosen input
- **[code]** read from the disassembly, not exercised

This covers start-up, interrupts, motion, homing, job files, settings and the camera path. Most touchscreen pages,
the feeder routines and the calibration screens were only skimmed, so there may be more bugs there.

## Structure

- 16 MHz crystal, 168 MHz core **[live]**. No operating system. **No watchdog is ever started** (its address does not
  occur in the image) **[code]**.
- The main loop only handles SD card files, and saves settings when asked **[code]**.
- Everything else runs inside interrupts:

| Interrupt | Every | Does |
|---|---|---|
| TIM6 `0x800c324` | 1 ms | Machine state machine: homing, pick, look, place, calibration. Starts serial sending |
| TIM7 `0x8013334` | 10 ms | Touch events, jogging, camera time-outs |
| TIM10, 11, 14, 13, 12 | each step | X, Y, Z, nozzle 1, nozzle 2 |
| USART1, 2, 3 | each byte | Touchscreen, down camera, up camera |

X and Y steps have the highest priority, then Z and nozzles, then everything else **[run]**. The state is
`0x20000088`, its step `0x2000008a`; `0xfff0` means idle **[live]**.

## Motion

| Axis | Step pin | Direction | Position / target | One step |
|---|---|---|---|---|
| X | PB8 (TIM10) | PE5 | `0x20000138` / `34` | 6.25 um |
| Y, both motors | PB9 (TIM11) | PC13, and PC9 always opposite | `0x2000012c` / `28` | 6.25 um |
| Z | PA7 (TIM14) | PE3 | `0x20000144` / `40` | cam table at `0x80239f2` |
| Nozzle 1 | PA6 (TIM13) | PD1 | `0x20000150` / `4c` | 0.028125 deg |
| Nozzle 2 | PB14 (TIM12) | PD0 | `0x2000015c` / `58` | 0.028125 deg |

- Each axis runs on its own timer, so X and Y do not arrive together and paths are not straight **[code]**.
- Speed follows a fixed table: 2000 steps to full speed, the same to stop **[code]**.
- PB6 and PB7 are normally inputs. The code pulls one low to hold the left or right Y motor still **[run]**. PB9 must
  therefore reach both drivers; the resistors between them are inferred, not seen.
- Motor current is set by PWM on PD12 to PD15 and follows the speed setting ([table](ELECTRONICS.md#motor-current)) **[run]**.

### Speed and acceleration

Read from the code and its tables, not measured. The speed setting picks a timer divider for one fixed ramp of 2000 steps, 12.5 mm long, which
X, Y and Z share. So acceleration rises with the square of the speed. The figures assume a 168 MHz timer clock, which the start-up code sets.

| Setting | X, mm/s | X, mm/s2 mean / peak | Y, mm/s | Y, mm/s2 mean / peak |
|---|---|---|---|---|
| 10 | 47 | 73 / 188 | 31 | 33 / 84 |
| 30 | 93 | 286 / 736 | 67 | 148 / 380 |
| 50 | 153 | 775 / 1991 | 116 | 443 / 1138 |
| 70 | 226 | 1688 / 4338 | 153 | 775 / 1991 |
| 80 | 250 | 2062 / 5299 | 170 | 950 / 2440 |
| 90 | 279 | 2576 / 6620 | 183 | 1101 / 2830 |
| **100** | **297** | **2908 / 7473** | **198** | **1292 / 3321** |

At 100 a move starts at 44 mm/s (X) or 29 mm/s (Y) without a ramp. Ours travels at up to 250 mm/s on X
and Y, with a gentler constant 1500 and 800 mm/s2.

## Homing

1. Z rocks until its switch (PB4) closes.
2. Y runs towards its switches. Each side stops on its own switch (left PC7, right PC1), backs off and repeats slowly.
   That squares the gantry. This spot is Y = 367.0 mm.
3. X runs to its switch (PC6), backs off and repeats. This spot is X = 2.0 mm.

Live readings straight after homing: X 2.0, Y 367.0, all switches reading 1, needle 0, both vacuum inputs 1 with
nothing held **[live]**.

## Data

- **Settings:** 2200 bytes in flash at `0x8004000`, copied to `0x200001c0` at start **[live]**. 52 tape feeders,
  28 flexible, 20 bulk, then global values.
- **Job:** 1800 rows of 56 bytes at `0x20000d44`. X and Y in 0.01 mm, angle in 0.01 deg, comment and footprint 10
  characters each **[run]**.

## Bugs

Addresses and test output come from `tools/stock/bugs.py`.

### Can move the machine wrongly or leave it running

| # | Bug | Evidence |
|---|---|---|
| 1 | **A crash can leave motors running.** The crash handlers are empty loops and there is no watchdog. Step pulses come from free-running timers that only stop when the step interrupt tells them to, so a crash during a move keeps stepping into the end stop. Pump and valves stay as they were | Timer mode [run], handlers [code] |
| 2 | **Homing never gives up.** With a dead switch the motor drives through its full search distance against the end stop, then the machine waits forever with no message | Drive [code], waiting [run] |
| 3 | **Any 10 bytes count as an up-camera measurement.** One stray byte gave a 16.2 mm offset. A late answer gave 3.3 mm. If a camera restarts while the board is waiting, its start-up text was accepted as a 4.6 mm offset | [run]; the text is [live] |
| 4 | **The measured size is never checked,** so locking onto a pad or glare is accepted | [code] |
| 5 | **A move can reverse at full speed.** Direction flips in one step with no slowing down. It loses steps if the target changes during a move; I did not find out which screens can cause that | [run] |
| 6 | **Modes 1 and 4 do not check vacuum** when accepting a camera answer | [code] |
| 7 | **"No loose parts found" still moves.** The board reads leftover data and works out a 9.6 mm move | [run] |
| 19 | A nozzle change with a wrong place number (`Station4`) is accepted, and lowers the nozzle 27 mm wherever the head is | [run] |

### Can place the wrong part, or in the wrong place

The down-camera ones (22 to 25) are explained in [DOWN_CAMERA.md](DOWN_CAMERA.md).

| # | Bug | Evidence |
|---|---|---|
| 8 | **Minus signs on X and Y are ignored.** `-1.50` becomes `1.50`, in NeoDen files and CAD files. The manual (page 8) says coordinates cannot be negative, but the machine gives no warning | [run] |
| 9 | **Long names are cut to 10 characters before parts are grouped.** `GRM155R71C104KA88D` and `GRM155R71C105KA12D` became the same part. Feeder, speed and height edits are copied to the whole group, so one could get the other's feeder | Grouping [run], copying [code] |
| 10 | **Group numbers run out at 255.** With 300 different parts, the 257th shares a group with the 1st | [run] |
| 11 | **Feeder numbers wrap at 256,** so 300 becomes 44 | [run] |
| 12 | **Quoted commas split a field.** `"1,5k"` shifts every later column | [run] |
| 13 | **Coordinates are cut, not rounded,** to 0.01 mm: `1.999` becomes `1.99` | [run] |
| 20 | A nozzle change is lost without a message if the part it is attached to is skipped | [run] |
| 21 | Of two nozzle changes before the same part, only the first is done | [run] |
| 22 | **Any 8 bytes count as a board mark,** even with size zero. Eight zeros shift the whole board by 4.8 mm | [run] |
| 23 | **Only one mark is used,** so a board lying slightly turned is never corrected | [code] |
| 24 | A loose part's angle is only used to choose 0 or 90 degrees | [run] |
| 25 | Setting up a mark ignores how far off-centre the camera saw it | [code] |

### Less serious

| # | Bug | Evidence |
|---|---|---|
| 14 | Jobs over 1800 rows are cut short without a message, and the extra rows overwrite the nozzle-change table | [run] |
| 15 | Files are recognised by single letters, so any file starting with `N`, or with `E` second, is read as a NeoDen job | [run] |
| 16 | Unexpected camera data can run past its buffer into the other camera's. An answer with 11 or more loose parts also overruns | [run] |
| 17 | More than 1024 queued display bytes silently overwrite the queue | [run] |
| 18 | Settings have no checksum or second copy. Losing power while saving loses all calibration | [code] |
| 22 | More than four nozzle-change lines in a file overwrite the job's file name | [run] |

Bugs 19 to 22 are explained in [NOZZLE_CHANGE.md](NOZZLE_CHANGE.md). **19 can crash the nozzle into the board.**

**Avoid 8 to 14 today:** keep every coordinate positive (move the origin to the lower left), make the first 10 letters
of each comment or footprint unique, use no commas inside values, and stay under 1800 rows and 255 different parts.

**Checked and fine:** angle wrapping works for normal values, and the interrupts are short enough not to lose serial
data in the cases tried.

## How our firmware compares

Pin map, step size, X and Y directions, switch polarity and homing direction match the stock code. Our coordinates
differ from the stock ones at the home position (stock X 2.0, Y 367.0; ours are zeroed 1 mm inside the switch), so
**stock feeder positions need that offset checked first.** They are explained in [STOCK_SETTINGS.md](STOCK_SETTINGS.md).

| Stock bug | Ours |
|---|---|
| 1 | Watchdog resets a hung board. Steps are made one at a time by the CPU, so a crash stops them |
| 2 | Homing reports which switch failed |
| 5 | Moves always finish or are stopped; the target cannot change |
| Gantry squaring | Same method, but refuses if the sides differ by over 3 mm |
| 8 to 14 | The Python importer reads signs, quotes and full names |
| 3, 4, 6, 7 | Up-camera answers must be exactly 10 bytes, the right size, and agree across thresholds. Big parts need vacuum. Board marks have to stay put when the head moves, and fit each other |
