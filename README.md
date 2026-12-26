# Open firmware and network control for the NeoDen YY1

New main-board firmware, a network service with an API for people and AI agents, and a study of NeoDen's own firmware.
It began with one problem: the YY1's up-camera kept rejecting a Nordic nRF9151 (12.1 x 11.1 mm LGA).

| | |
|---|---|
| ![Front of the YY1 model](docs/images/render-front.jpg) | ![Top of the YY1 model](docs/images/render-top.jpg) |

![Back of the YY1 model with the cover off](docs/images/render-back-panel.jpg)

*Renders of the [3D model](docs/MODEL.md), measured from photos and video. Some hidden parts are estimates.*

> **Not ready for production.** The firmware has homed a real YY1 and used its up-camera, running from memory without
> being flashed. It has not picked or placed a part yet. NeoDen does not support this project.

**Contents:** [Status](#status) · [How it fits together](#how-it-fits-together) · [Our firmware](#our-firmware) ·
[Camera checks](#camera-checks) · [Bugs in the stock firmware](#bugs-in-the-stock-firmware) · [Hardware](#hardware) ·
[3D models and printed parts](#3d-models-and-printed-parts) · [Touchscreen](#touchscreen) · [Try it](#try-it) · [Documents](#documents)

## Status

| Part | State |
|---|---|
| Homing, straight moves, up-camera link | Works on a real YY1, from memory |
| Network service and web page | [Run on the Pi with the real board](docs/REAL_TESTS.md#firmware-09-on-the-main-board). Jobs and agent tools only in simulation |
| Size, agreement and vacuum checks on the up-camera | Works in simulation, no real part measured yet |
| Input shaping, pause when the Pi goes quiet | Works in simulation |
| Link from the Pi through the `D C G` debug pads | [Works on the real board](docs/REAL_TESTS.md#firmware-09-on-the-main-board) |
| Firmware 0.9 in the main board's flash | [Written and verified](docs/REAL_TESTS.md#firmware-09-on-the-main-board); nothing moved with it yet |
| Start page before the Pi is on, and when it is lost | [Built](docs/STARTUP.md), same |
| Live text on NeoDen's job list page | Works on the real screen, from a test tool |
| Our own touchscreen pages | [Loaded and working on the real display](docs/DISPLAY.md#new-screen-pages-without-opening-the-display), driving a simulated machine. The 0.9 pages are loaded and linked to the real one, not yet checked by touch |
| Automatic nozzle changes | [Built](docs/NOZZLE_CHANGE.md), tried only in simulation |
| Loading page: which part goes in which slot | [Suggests a free slot, draws the part in its tape, shows how to fit it](docs/LOADING.md). Works in simulation. No feeder tried on the machine yet |
| First board in 3D | [Step-through in the browser](docs/FIRST_BOARD.md), at `/guide` on the YY1 |
| Pi mount | [Designed](#3d-models-and-printed-parts) and printed |
| Down-camera (board marks) | [Three real marks measured](docs/REAL_TESTS.md#board-marks-with-the-down-camera). Placing by them not tried yet |
| Wi-Fi inside the display | Not built |

The [0.9 operator controls](docs/DESIGN.md#decisions-26-december-2026) have been tested in simulation. [Real machine results](docs/REAL_TESTS.md) are kept separately.

## How it fits together

```mermaid
flowchart TB
    A["AI agent"] -->|MCP| S
    B["Browser or phone"] -->|HTTP| S
    subgraph pi ["Raspberry Pi"]
        S["Service: rules, jobs, API"] <--> O["OpenOCD"]
    end
    O <-->|"D C G debug pads: commands and screen"| F
    subgraph yy1 ["YY1 main board, STM32F407"]
        F["Our firmware"]
    end
    F --> M["6 motors, pump, valves, peelers"]
    I["Home and vacuum sensors"] --> F
    F <-->|serial| U["Up-camera"]
    F -->|"light only, so far"| D["Down-camera"]
    F <-->|"serial: own start page, then the Pi's pages"| T["Touchscreen"]
```

The Pi decides **what** to do. The main board decides **how** to move, and can stop or pause without the Pi. The cameras,
motors and display cable stay as NeoDen built them. The only additions are a Pi Zero W, two resistors and a few short wires.

![Wiring from the Pi to the debug pads](docs/images/pi-debug-wiring.svg)

The Pi replaces the Debug Probe: loading the screen, running our firmware and debugging all [work through it over the network](docs/PI_SETUP.md#6-the-pi-as-the-debug-probe). It drives these wires only while the YY1 is on. [Why, and the full wiring steps](docs/BRINGUP.md#chosen-setup-pi-on-the-debug-pads-powered-by-usb).

## Our firmware

Bare-metal C in [firmware/](firmware/README.md), about 20 KB. The same motion code also runs on a desktop computer, where
the tests count every step pulse.

- X, Y and nozzle rotation move together in a straight line with smooth acceleration.
- Each side of the gantry homes on its own switch. Homing refuses if they differ by over 3 mm.
- Input shaping can cancel vibration after a move. It is off until measured, with an accelerometer or by [filming the shake test](docs/IDEAS.md#3-measure-shaking-with-a-phone).
- It shows its own [start page](docs/STARTUP.md) until the Pi is ready. Stop on the touchscreen works even if the Pi has frozen.
- The last 16 events survive a crash, so there is something to look at afterwards.
- Nothing moves at power-up, out of range, or sideways with a nozzle down.

What happens when something goes wrong:

```mermaid
stateDiagram-v2
    [*] --> Idle: power on, nothing moves
    Idle --> Ready: home
    Ready --> Moving: move
    Moving --> Ready: done
    Moving --> Stopped: stop byte, pulses cut at once
    Ready --> Stopped: stop byte
    Moving --> Waiting: Pi silent for 1 s
    Ready --> Waiting: Pi silent for 1 s
    Waiting --> Ready: Pi is back, a person arms and homes
    Waiting --> Idle: 15 minutes, everything switched off
    Stopped --> Ready: home again
    note right of Waiting
        Finishes the move, lifts the nozzle,
        keeps the part and its position
    end note
```

If the firmware itself hangs, a watchdog resets the chip after about two seconds.

**None of this replaces a way to cut the power by hand.**

## Camera checks

The stock camera reports the outline of whatever is bright, with no sign of how sure it is. So one answer is never trusted:

```mermaid
flowchart TD
    P["Part held over the up-camera"] --> V{"Vacuum still holding?"}
    V -->|no| L["Pause: find the lost part"]
    V -->|yes| K["Look at one threshold"]
    K --> Z{"Right size?"}
    Z -->|yes| G{"3 looks agree on position and angle?"}
    Z -->|no| N{"More looks left?"}
    G -->|no| N
    N -->|yes| K
    N -->|no| R["Reject and try the next part"]
    G -->|yes| W{"Vacuum still holding?"}
    W -->|no| L
    W -->|yes| O["Correct the position and place"]
```

| Head over the up-camera | What the cameras show |
|---|---|
| ![Head over the up-camera](docs/images/photo-head-over-up-camera.jpg) | ![Camera screens](docs/images/photo-camera-screens.jpg) |

In the right photo the up-camera's yellow box runs from the bright corners of the view to the nozzle ring: it seems to join
everything bright into one part. That fits the nRF9151 trouble, but it has not been seen with that part held yet.

## Bugs in the stock firmware

Found by reading and emulating the firmware from SN 1645. The touchscreen, feeder and calibration code was only skimmed,
so there may be more. Evidence for each is in [STOCK_FIRMWARE.md](docs/STOCK_FIRMWARE.md).
The positions NeoDen stored for this machine, and how we reuse them: [STOCK_SETTINGS.md](docs/STOCK_SETTINGS.md).
Placing a first real board, step by step: [FIRST_BOARD.md](docs/FIRST_BOARD.md).

**Can move the machine wrongly or leave it running**

| # | Bug | Shown by |
|---|---|---|
| 1 | A crash can leave motors running: no watchdog, and the step timers keep going | Test and code |
| 2 | Homing never gives up if a switch is dead | Test and code |
| 3 | Any 10 bytes count as an up-camera measurement, even the camera's start-up text | Test |
| 4 | The size the camera measures is never checked | Code |
| 5 | A move can reverse at full speed if its target changes | Test |
| 6 | Camera modes 1 and 4 do not check the vacuum | Code |
| 7 | "No loose parts found" can still cause a 9.6 mm move | Test |
| 19 | A nozzle change with a wrong place number lowers the nozzle wherever the head is | Test |

**Can place the wrong part, or in the wrong place**

| # | Bug | Shown by |
|---|---|---|
| 8 | Minus signs on X and Y are ignored without warning: `-1.50` becomes `1.50` | Test |
| 9 | Names are cut to 10 characters, so different parts can share feeder settings | Test and code |
| 10 | With over 255 different parts, some share a group | Test |
| 11 | Feeder numbers wrap at 256: 300 becomes 44 | Test |
| 12 | A comma inside quotes shifts every later column | Test |
| 13 | Coordinates are cut, not rounded, to 0.01 mm | Test |
| 20 | A nozzle change is lost if its part is skipped | Test |
| 21 | Of two nozzle changes before the same part, only the first is done | Test |
| 22 | Any 8 bytes from the down-camera count as a board mark, even with size zero | Test |
| 23 | Only one board mark is used, so a board lying slightly turned is never corrected | Code |
| 24 | A loose part's angle is only used to choose 0 or 90 degrees | Test |
| 25 | Setting up a mark ignores how far off-centre the camera saw it | Code |

**Less serious**

| # | Bug | Shown by |
|---|---|---|
| 14 | Jobs over 1800 rows are cut short without a message | Test |
| 15 | Job files are recognised by single letters | Test |
| 16 | Unexpected camera data can overrun its buffer | Test |
| 17 | Too much queued display data overwrites the queue | Test |
| 18 | Losing power while saving settings loses all calibration | Code |
| 22 | More than four nozzle-change lines overwrite the job's file name | Test |

**On a stock YY1 today:** keep every coordinate positive, make the first 10 characters of each comment or footprint
unique, use no commas inside values, and stay under 1800 rows and 255 different parts.

## Hardware

| Main board `TY309 v1.4` | Debug Probe on `D C G`, to be replaced by the Pi |
|---|---|
| ![Main board](docs/images/yy1-1645-main-board.jpg) | ![Debug probe](docs/images/photo-debug-probe.jpg) |

| Touchscreen plug | Camera screen plugs |
|---|---|
| ![Touchscreen plug](docs/images/photo-main-display-back.jpg) | ![Camera screen plugs](docs/images/photo-camera-screens-back.jpg) |

- **Main board:** STM32F407 with readable flash on this machine. Yours may be locked; unlocking erases it for good.
- **Touchscreen:** `+5V TX2 RX2 GND`, one serial line. The voltage is from the label, not measured.
- **Camera screens:** `3.3V SDA DC SCL RES GND`. The picture passes through this cable, so a small board could
  [copy it](docs/CAMERA_IMAGES.md) without changing the camera's firmware. Not tried yet.

| Up-camera and its light ring | Feeder slots and a board on the bed |
|---|---|
| ![Up-camera](docs/images/yy1-1645-up-camera.jpg) | ![Feeder slots](docs/images/yy1-1645-left-feeders-board.jpg) |

Pinouts are in [CONNECTORS.md](docs/CONNECTORS.md) and [HARDWARE.md](docs/HARDWARE.md).

## 3D models and printed parts

**Pi mount.** One PETG part holds a Pi Zero W beside the `D C G` pads, using one of the main board's own screws. Two M2.5 nuts go in
during a pause in the print.

| On the main board | As printed: finished, and at the pause with both nuts in |
|---|---|
| ![Pi mount on the main board](docs/images/pi-mount-fit.jpg) | ![Pi mount print](docs/images/pi-mount-print.jpg) |

*Renders. The mount's place comes from a photo of the board, so do a dry fit before soldering anything.*

| Model | Files | State |
|---|---|---|
| **Pi mount** | [View in 3D](hardware/pi-mount/pi-mount.stl) · [STEP](hardware/pi-mount/pi-mount.step) · [Core One print file](hardware/pi-mount/pi-mount_0.4n_0.2mm_PETG_COREONE_27m.bgcode) · [Guide](hardware/pi-mount/README.md) | Not fitted yet |
| **Mount, Pi and board together** | [STEP](hardware/pi-mount/pi-mount-assembly.step) | No collisions in CAD |
| **STM8 tray** | [View in 3D](hardware/chip-tray/chip-tray.stl) · [STEP](hardware/chip-tray/chip-tray.step) · [Core One print file](hardware/chip-tray/chip-tray_0.4n_0.2mm_PETG_COREONE_38m.bgcode) · [Guide](hardware/chip-tray/README.md) | Not printed yet |
| **Nozzle gauge**, to size a larger nozzle holder | [View in 3D](hardware/nozzle-gauge/nozzle-gauge.stl) · [STEP](hardware/nozzle-gauge/nozzle-gauge.step) · [Guide](hardware/nozzle-gauge/README.md) | Not printed yet |
| **Main board `TY309`** | [STEP](hardware/reference/yy1-main-board.step) | From a photo, about ±0.5 mm; heights are typical values |
| **Pi Zero W** | [STEP](hardware/reference/pi-zero-w.step) | From Raspberry Pi's drawing |
| **Whole YY1** | [Blender](model/yy1.blend) · [GLB](model/yy1.glb) · [Accuracy](docs/MODEL.md) | From photos and video |

| Side | Rear |
|---|---|
| ![Side of the YY1 model](docs/images/render-side.jpg) | ![Rear of the YY1 model](docs/images/render-rear.jpg) |

## Touchscreen

![Our text on the real job list](docs/images/photo-live-text.jpg)

*Our text on NeoDen's own job list page, on the real machine. [All 37 of NeoDen's pages](docs/SCREENS.md) are pictured and numbered.*

| Running a job (page 14) | Manual test (page 5) |
|---|---|
| ![Mount page](docs/images/screens/page-14.jpg) | ![Manual test page](docs/images/screens/page-05.jpg) |

The display stores its own pages. The board only fills in values, changes page and hears touches. These are **our own
pages**, drawn with example values. An earlier set [ran on the real display](docs/DISPLAY.md#new-screen-pages-without-opening-the-display); this one is waiting to be loaded.

![Our job page](docs/images/own-job.svg)

**Before the Pi is ready**, and whenever it goes quiet, the main board shows this page by itself:

![Our start page](docs/images/own-start.svg)

| Loading parts | When it needs you |
|---|---|
| ![Our loading page](docs/images/own-load.svg) | ![Our page when it needs you](docs/images/own-problem.svg) |
| **Moving by hand** | **Machine** |
| ![Our move page](docs/images/own-move.svg) | ![Our machine page](docs/images/own-machine.svg) |

The [web page](yy1/page.html) has the same sections and works on a computer or phone.

| What | Needs new screen files? | How sure |
|---|---|---|
| Text, numbers, icons and page changes on NeoDen's pages | No, but only where a page has a field | Text [tested on the real screen](docs/REAL_TESTS.md#live-text-on-the-touchscreen); the rest from the stock code |
| Our own layout, buttons and colours | Yes | An earlier set was loaded on the real display, and its buttons worked under a finger |
| Progress bars, slot map, part outline | Yes | The earlier set showed up on the real display; this set is not loaded yet |
| Live camera video | Not realistic at 115200 baud | A 320 x 240 picture would take over 10 s |

All of NeoDen's screen files are [backed up](docs/DISPLAY.md#backup-of-the-stock-screens) and our pages sit in space NeoDen left empty.
The pages come from [tools/screens](tools/screens/build.py). The 1024 x 600 size is from the display's datasheet.

**Screens load over the existing cable, without opening the display.** [DISPLAY.md](docs/DISPLAY.md) has the method, the risks,
and how an ESP or a Pi could fit inside the display case.

## Try it

The simulator needs Python 3.11 or later and no hardware:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
    .venv/bin/python -m yy1 --sim --sim-speed 5

Open http://127.0.0.1:8010. Your access token is in `~/.config/yy1/token` (or set `YY1_TOKEN`). Add `examples/nrf9151.csv` or a [KiCad position file](docs/JOBS.md#kicad-files), then [review the board](docs/JOBS.md#running-a-job) and confirm the required slots on **Load**. Arm, home and start.

- `--data FOLDER` keeps jobs, counts and measurements after a restart. Without it the simulator forgets them.
- `--sim-camera stock` imitates the real cameras.
- `--host 0.0.0.0` opens it to the network. Traffic is not encrypted, so use a network you trust.

**On the real machine**, the service runs on the Pi. [PI_SETUP.md](docs/PI_SETUP.md) covers the card, the install script and starting our
firmware from memory. Both work on the real board; since 26 December 2026 the firmware is in its flash.

**Connect an agent:**

    claude mcp add --transport http yy1 http://127.0.0.1:8010/mcp --header "Authorization: Bearer <agent token>"

Agents have **their own token**, in `~/.config/yy1/agent-token` (or `YY1_AGENT_TOKEN`). It can't arm the machine or lift the agent switch.
Never give an agent your own token. An agent that runs under your account on the same computer could still read the file. `--sim-armed` skips arming, in the simulator only.

**Run the tests:** `.venv/bin/python -m pytest`. The firmware tests need `make` and a C compiler. Two more run the ARM
build if `arm-none-eabi-gcc` and `qemu-system-arm` are installed.

For the optional browser checks, run `.venv/bin/python tests/browser_check.py --capture firmware/build/browser`.
Copy the resulting folder to Chimera and run `python browser_check.py` from it with Playwright and Edge available.
The test uses simulated API responses at mobile and desktop widths and checks that previewing the board sends no commands.

### Safety rules

- Nothing moves until a person arms the machine: one tap on Arm on the touchscreen, or a confirmed warning on the web page. It stays armed until someone taps Disarm, Stop is used or the link is lost. Set `arm_idle_s` to make it lapse after a time.
- A person can switch agents off at any time.
- Stop always works and cuts into a move. After it, someone has to arm and home again.
- A real machine is refused without a measured config, or if the firmware can't stop mid-move.

## Documents

| Read this | For |
|---|---|
| [BRINGUP.md](docs/BRINGUP.md) | Wiring, backup and first power-up |
| [STARTUP.md](docs/STARTUP.md) | What happens before the Pi is ready, and when it is lost |
| [REAL_TESTS.md](docs/REAL_TESTS.md) | What has been tried on a real machine |
| [DESIGN.md](docs/DESIGN.md) | The design and the order of work |
| [STOCK_FIRMWARE.md](docs/STOCK_FIRMWARE.md) | How NeoDen's firmware works, and evidence for the bugs |
| [IDEAS.md](docs/IDEAS.md) | What could come next: turning looks, calibration, work for the Pi |
| [NOZZLE_CHANGE.md](docs/NOZZLE_CHANGE.md) | NeoDen's automatic nozzle change step by step, and ours |
| [STOCK_PROTOCOL.md](docs/STOCK_PROTOCOL.md) | Camera and touchscreen messages |
| [DOWN_CAMERA.md](docs/DOWN_CAMERA.md) | How NeoDen finds board marks and loose parts |
| [SCREENS.md](docs/SCREENS.md) | NeoDen's touchscreen pages and their fields |
| [CAMERA_IMAGES.md](docs/CAMERA_IMAGES.md) | Getting whole pictures from the up-camera |
| [ELECTRONICS.md](docs/ELECTRONICS.md) | Every part on the main board, compared with both firmwares |
| [JOBS.md](docs/JOBS.md) | KiCad files, restarts, part counts and measurements |
| [PI_SETUP.md](docs/PI_SETUP.md) | Setting up the Raspberry Pi |
| [LOADING.md](docs/LOADING.md) | Loading tapes: slots, tape details, steps, how far the needle pulls, the list of parts you have |
| [MODEL.md](docs/MODEL.md) | The 3D model and its accuracy |
| [PARTS.md](docs/PARTS.md) | Parts matched to real products, and photos still needed |
| [DISPLAY.md](docs/DISPLAY.md) | Our own touchscreen pages, the backup, and Wi-Fi in the display case |
| [BUTTONS.md](docs/BUTTONS.md) | Every button on NeoDen's screens and the address it sends |

| Folder | Holds |
|---|---|
| `firmware/` | Main-board firmware, its desktop simulator and a build that runs from memory |
| `yy1/` | The network service, job runner and simulated machine |
| `hardware/` | Printed parts and reference models |
| `tools/pi/` | Install script and services for the Pi |
| `tools/screens/` | Source of our touchscreen pages |
| `tools/bench/` | Tests on a real board. **These can move the machine** |
| `tools/stock/` | Scripts that study the stock firmware |
| `backup/` | Stock firmware from SN 1645. It is NeoDen's work, not covered by any licence here |
| `model/` | 3D model source, `yy1.blend` and `yy1.glb` |

## Not done yet

- Trying all of this together on the real machine: Pi, start page, feeders, nozzle change and a first placed part
- Placing parts by the board marks. [Measuring them works](docs/REAL_TESTS.md#board-marks-with-the-down-camera)
- Finding loose parts with the down-camera
- KiCad boards placed on their bottom side, panels, bulk feeders (81-99) and flexible feeders other than slot 53
- `Head` 0 in a job file is treated as head 1; its real meaning is unconfirmed
- Measured positions: those in `yy1/config.py` are placeholders

## Thanks

The pin map and first G-code dialect come from the community firmware by [mdepx](https://github.com/mdepx/neodenyy1) and
[Quis03](https://github.com/Quis03/neodenyy1).
