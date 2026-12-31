# Open firmware and network control for the NeoDen YY1

New main-board firmware, a web page and an API for a desktop pick-and-place machine, plus a study of how NeoDen's own firmware works.
People run it from a browser or its touchscreen. AI agents can use it too, once a person has armed the machine.

| The machine, SN 1645 | Our model of it |
|---|---|
| ![The YY1 with its lid closed](docs/images/yy1-1645-front-left-low.jpg) | ![Studio render of the 3D model](docs/images/render-studio.jpg) |

> **Work in progress.** Our firmware is installed on a real YY1. It homes, moves and measures a board with the down-camera.
> It has picked an nRF9151 from its tray, checked it with the up-camera and put it back, many times. **It has not placed a part on a board yet.** NeoDen does not support this project.

**Contents:** [Where it stands](#where-it-stands) · [The story so far](#the-story-so-far) · [How it fits together](#how-it-fits-together) ·
[Using it](#using-it) · [Firmware](#firmware) · [Cameras](#cameras) · [Stock firmware bugs](#bugs-in-the-stock-firmware) ·
[Hardware](#hardware) · [Printed parts and models](#printed-parts-and-3d-models) · [Try it](#try-it) · [Safety](#safety) · [Documents](#documents)

## Where it stands

26 December 2026. "Real" means tried on SN 1645; details are in the [test notes](docs/REAL_TESTS.md).

| | Real machine | Simulation |
|---|---|---|
| Firmware 0.10 in the main board's flash, reached from the Pi | ✅ | ✅ |
| Homing, jogging, sideways moves | ✅ | ✅ |
| Down-camera: board marks and pads, close and wide view | ✅ | ✅ |
| Web page and access rules | ✅ | ✅ |
| Our own touchscreen pages | An earlier set works by touch. The night poster pages (0.10) are loaded and draw the board; their buttons are not confirmed yet | ✅ |
| Flight plan web page | Installed, not used for a job yet | ✅ |
| Tap a part on the PCB map to send the camera there | Installed, not tried yet | ✅ |
| Up-camera: answers our firmware; size, agreement and vacuum checks | Answers only | ✅ |
| Tape feeding with the needle | Slot 13 only | ✅ |
| Picking, placing, whole jobs | ❌ | ✅ |
| Automatic nozzle change | ❌ | ✅ |
| Input shaping and the movement calibration | ❌ | ✅ |
| Pausing safely when the Pi goes quiet | ❌ | ✅ |

**Next:** check two feeder slots with the camera, test depth and vacuum, then place three resistors on sticky tape.
The steps are in [FIRST_BOARD.md](docs/FIRST_BOARD.md).

## The story so far

**1. One chip that wouldn't place.** The YY1's up-camera kept rejecting a Nordic nRF9151 (12.1 x 11.1 mm). NeoDen's dealer had no
firmware update, and the source isn't available. So we set out to replace it, with as little change to the hardware as possible.

**2. Reading the original.** The main board's flash could be read through three debug holes. We [saved a copy](backup/README.txt), then took the
firmware apart and ran pieces of it in an emulator. That gave the [camera and screen messages](docs/STOCK_PROTOCOL.md), the
[calibration stored for this machine](docs/STOCK_SETTINGS.md) and [26 bugs](#bugs-in-the-stock-firmware).

**3. First moves.** Our firmware first ran from memory only, so switching off always brought NeoDen's back. It homed the machine three times and
talked to the up-camera and the screen.

| Reading the main board with a Debug Probe | First text of our own on the touchscreen |
|---|---|
| ![Debug Probe wired to the main board](docs/images/photo-debug-probe.jpg) | ![Our text on NeoDen's job list](docs/images/photo-live-text.jpg) |

**4. Our own screens.** The display accepts new pages over its normal cable, so its case can stay shut. All of NeoDen's pages were backed up first.

**5. A Pi inside.** A Raspberry Pi Zero W took over from the Debug Probe. At first the chip's replies came back garbled; a 100 Ω resistor instead of
1 kΩ on the clock wire cured it. With the link reliable, the firmware was written to flash for good.

**6. Seeing a board.** The down-camera found all four marks on a real panel, then the pads: 191 of the 193 shapes it saw match the
design, 0.04 mm off on average.

| The first board: [HALO-90](docs/FIRST_BOARD.md), 98 parts in its 70 mm carrier | Its 90 LED positions go all the way round |
|---|---|
| ![HALO-90 board in its carrier](docs/images/halo-90-0v6-carrier-front.jpg) | ![HALO-90 close up](docs/images/halo-90-0v6-front-close.jpg) |

**Still open:** why the nRF9151 is rejected. That needs a look with the real chip held over the camera.

## How it fits together

```mermaid
flowchart TB
    B["Browser or phone"] -->|HTTP| S
    A["AI agent"] -->|MCP| S
    subgraph pi ["Raspberry Pi Zero W"]
        S["Service: jobs, rules, web page"] <--> O["OpenOCD"]
    end
    O <-->|"D C G debug holes"| F
    subgraph yy1 ["YY1 main board, STM32F407"]
        F["Our firmware"]
    end
    F --> M["6 motors, pump, valves, peelers"]
    I["Home and vacuum sensors"] --> F
    F <-->|serial| U["Up-camera"]
    F <-->|serial| D["Down-camera"]
    F <-->|serial| T["Touchscreen"]
    D ~~~ X["&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"]
    style X fill:none,stroke:none
```

The Pi decides **what** to do; the main board decides **how** to move, and can stop or pause without the Pi. Motors, cameras and cables stay as NeoDen
built them. The only additions are the Pi, two resistors and three wires:

![Wiring between the Pi and the debug holes](docs/images/pi-debug-wiring.svg)

Never connect the Pi and a Debug Probe together. Read the [bring-up guide](docs/BRINGUP.md) before you solder, and [PI_SETUP.md](docs/PI_SETUP.md) for the software.

## Using it

Your board, drawn in lines, is the main picture on both screens. White or black means done, red means "look here", and Stop is always red in the top right corner.

### On a phone or computer: a numbered path

**Choose, Load, Arm, Home, Check, Place.** The page opens at the next step and has one large button for it. A finished step turns black.

![Placing a part: time left, the board, and what comes next](docs/images/web-job.jpg)

| Loading | Checking a slot with the camera |
|---|---|
| ![Load step](docs/images/web-load.jpg) | ![Check step](docs/images/web-check.jpg) |
| **On a phone** | **First board, step by step in 3D** |
| <img src="docs/images/web-phone.jpg" width="260" alt="The same page on a phone"> | ![3D guide](docs/images/guide-3d.jpg) |

*Screenshots of the web page with a simulated machine.*

- **[Jobs](docs/JOBS.md):** add a KiCad position file or a YY1 file. Every job is saved, so you can pick it again on the touchscreen or the web page.
- **Board drawing:** add the `.kicad_pcb` file too, and both screens show the board's real edge. Without it, four corners mark the area.
- **Tap a part** in the drawing and the camera goes there, if the YY1 is armed and homed and no job is running.
- **[Loading](docs/LOADING.md):** it names a free slot that fits the tape, draws the part in it, and counts what is left. The needle pulls each tape by its own spacing. [How to put a tape in, with pictures](docs/LOADING.md#putting-a-tape-in), and a [3D model of the feeder](hardware/reference/tape-feeder/README.md).
- **3D guide:** 14 steps for the first board, at `/guide`. Nothing on the machine moves.

### On the touchscreen: a night poster

Three menus: **Job, Parts, Machine**.

| Before a job | While placing |
|---|---|
| ![Checklist before a job](docs/images/own-ready.svg) | ![Job page on the touchscreen](docs/images/own-job.svg) |
| **Parts** | **When it needs you** |
| ![Parts page on the touchscreen](docs/images/own-load.svg) | ![Page asking for help](docs/images/own-problem.svg) |
| **Moving to a part** | **Before the Pi is ready** |
| ![Board page on the touchscreen](docs/images/own-pcb.svg) | ![Start page](docs/images/own-start.svg) |

*Drawn from the files that go onto the display, with example values.* The start page comes from the main board itself, so it works
[without the Pi](docs/STARTUP.md). How the pages are built and loaded, and how to go back: [DISPLAY.md](docs/DISPLAY.md).
The type, grid and stripe follow NASA's 1976 [graphics manual](https://www.nasa.gov/wp-content/uploads/2015/01/nasa_graphics_manual_nhb_1430-2_jan_1976.pdf). This project has nothing to do with NASA. [The four designs these came from](docs/DISPLAY.md#the-design).
NeoDen's own 37 pages are pictured in [SCREENS.md](docs/SCREENS.md).

### With an AI agent

    claude mcp add --transport http yy1 http://ADDRESS/mcp --header "Authorization: Bearer <agent token>"

An agent can read the state, prepare jobs, and move the machine **only while a person has armed it**. It has its own token, which can't arm, change the
setup or switch agent access back on.

## Firmware

Bare-metal C in [firmware/](firmware/README.md), about 21 KB. The same motion code runs on a desktop computer, where the tests count every step.

- X, Y and nozzle rotation move together in a straight line, with smooth acceleration.
- Sideways moves reach 250 mm/s. NeoDen's go up to [297 in X and 198 in Y](docs/STOCK_FIRMWARE.md#speed-and-acceleration). A [test for lost steps](docs/IDEAS.md) has not been made yet.
- Each side of the gantry homes on its own switch, and homing refuses if they differ by more than 3 mm.
- Nothing moves at power-up, out of range, or sideways with a nozzle down.
- A watchdog resets a hung board after about two seconds. The last 16 events survive a crash.

```mermaid
stateDiagram-v2
    [*] --> Idle: power on, nothing moves
    Idle --> Ready: home
    Ready --> Moving: move
    Moving --> Ready: done
    Moving --> Stopped: Stop, pulses cut at once
    Ready --> Stopped: Stop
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

## Cameras

Neither camera sends pictures to the main board, only positions and sizes. The pictures go straight to the two small screens on the front.

| Nozzles over the up-camera's light ring | Up-camera (left) and down-camera (right) |
|---|---|
| ![Head over the up-camera](docs/images/photo-head-over-up-camera.jpg) | ![The two camera screens](docs/images/photo-camera-screens.jpg) |

**Down-camera: where is the board?** The job is corrected for shift and turn from two or three marks. Four real marks, read twice each, agreed within 0.023 mm.
[How it works](docs/DOWN_CAMERA.md).

**Up-camera: how does the part sit?** It reports the outline of whatever is bright and gives no sign of doubt. In the photo its yellow box
runs from the bright corners to the nozzle, which fits the nRF9151 trouble. So one answer is never trusted:

```mermaid
flowchart TD
    P["Part held over the up-camera"] --> V{"Vacuum still holding?"}
    V -->|no| L["Pause: find the lost part"]
    V -->|yes| K["Look at one threshold"]
    K --> Z{"Right size?"}
    Z -->|yes| G{"3 looks agree?"}
    Z -->|no| N{"More looks left?"}
    G -->|no| N
    N -->|yes| K
    N -->|no| R["Small part: throw away, try the next<br/>Big part: hold it and ask"]
    G -->|yes| W{"Vacuum still holding?"}
    W -->|no| L
    W -->|yes| O["Correct the position and place"]
```

## Bugs in the stock firmware

Found by reading and emulating the firmware from SN 1645. Parts of it were only skimmed, so there may be more. The evidence for each is in
[STOCK_FIRMWARE.md](docs/STOCK_FIRMWARE.md). The ones that matter most:

| # | Bug | What it can do |
|---|---|---|
| 1 | No watchdog, and step timers keep running after a crash | Motors keep going |
| 2 | Homing never gives up | A dead switch drives the motor into its end stop |
| 3, 4 | Any 10 bytes count as an up-camera answer, and the size is never checked | Places a part far off |
| 8 | Minus signs on X and Y are ignored | `-1.50` becomes `1.50` |
| 9 | Names are cut to 10 characters | Different parts share feeder settings |
| 19 | A wrong nozzle place number is accepted | Lowers the nozzle wherever the head is |
| 23 | Only one board mark is used | A turned board is never corrected |

<details>
<summary><b>The other 18</b></summary>

| # | Bug |
|---|---|
| 5 | A move can reverse at full speed if its target changes |
| 6 | Camera modes 1 and 4 do not check the vacuum |
| 7 | "No loose parts found" can still cause a 9.6 mm move |
| 10 | With over 255 different parts, some share a group |
| 11 | Feeder numbers wrap at 256: 300 becomes 44 |
| 12 | A comma inside quotes shifts every later column |
| 13 | Coordinates are cut, not rounded, to 0.01 mm |
| 14 | Jobs over 1800 rows are cut short without a message |
| 15 | Job files are recognised by single letters |
| 16 | Unexpected camera data can overrun its buffer |
| 17 | Too much queued display data overwrites the queue |
| 18 | Losing power while saving settings loses all calibration |
| 20 | A nozzle change is lost if its part is skipped |
| 21 | Of two nozzle changes before the same part, only the first is done |
| 22 | Any 8 bytes from the down-camera count as a board mark, even with size zero |
| 24 | A loose part's angle is only used to choose 0 or 90 degrees |
| 25 | Setting up a mark ignores how far off-centre the camera saw it |
| 26 | More than four nozzle-change lines overwrite the job's file name |

</details>

**On a stock YY1 today:** keep every coordinate positive, make the first 10 characters of each comment or footprint unique, use no commas
inside values, and stay under 1800 rows and 255 different parts.

## Hardware

| Main board `TY309 v1.4`, behind the rear cover | Feeder slots, chip tray and a board on the bed |
|---|---|
| ![Main board](docs/images/yy1-1645-main-board.jpg) | ![Feeders and bed](docs/images/yy1-1645-left-feeders-board.jpg) |

- **Main board:** STM32F407. Its flash was readable on this machine. Yours may be locked, and unlocking erases it for good.
- **Feeders:** numbered tape slots up both sides, plus trays on the bed.
- **Also found:** [every connector](docs/CONNECTORS.md), [every part on the board](docs/ELECTRONICS.md), and [which real products they are](docs/PARTS.md).

Every position the machine uses, over our 3D model. The up-camera, board, chip tray and slots 13 and 34 were checked on the real machine; the other
slots are NeoDen's stored places with the same small correction.

![Slots, cameras, board and tray over the model](docs/images/machine-map.svg)

## Printed parts and 3D models

| Pi mount, held by one of the board's own screws | Tray for loose 4 x 4 mm chips, with magnets sealed inside |
|---|---|
| ![Pi mount on the main board](docs/images/pi-mount-fit.jpg) | ![Chip tray cut open](docs/images/chip-tray-cut.jpg) |

*Renders. In the right one, green is cut plastic and blue-grey is a cut magnet.*

| Part | Files | State |
|---|---|---|
| **Pi mount** | [Guide](hardware/pi-mount/README.md) · [3D view](hardware/pi-mount/pi-mount.stl) · [STEP](hardware/pi-mount/pi-mount.step) · [Core One file](hardware/pi-mount/pi-mount_0.4n_0.2mm_PETG_COREONE_27m.bgcode) | Printed |
| **Chip tray** | [Guide](hardware/chip-tray/README.md) · [3D view](hardware/chip-tray/chip-tray.stl) · [STEP](hardware/chip-tray/chip-tray.step) · [Core One file](hardware/chip-tray/chip-tray_0.4n_0.2mm_PETG_COREONE_55m.bgcode) | Ready to print |
| **Nozzle gauge** | [Guide](hardware/nozzle-gauge/README.md) · [3D view](hardware/nozzle-gauge/nozzle-gauge.stl) · [STEP](hardware/nozzle-gauge/nozzle-gauge.step) | Not printed yet |
| **Main board and Pi**, for reference | [Board](hardware/reference/yy1-main-board.step) · [Pi Zero W](hardware/reference/pi-zero-w.step) · [Mount assembly](hardware/pi-mount/pi-mount-assembly.step) | Board from a photo, about ±0.5 mm |
| **Whole YY1** | [Blender](model/yy1.blend) · [GLB](model/yy1.glb) · [Accuracy](docs/MODEL.md) | From photos and video; some hidden parts are estimates |

| Bed with the HALO-90 carrier and the nRF9151 tray | Back, with the cover off |
|---|---|
| ![Bed of the model](docs/images/render-studio-close.jpg) | ![Back of the model](docs/images/render-back-panel.jpg) |

## Try it

The simulator needs Python 3.11 or later and no hardware:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
    .venv/bin/python -m yy1 --sim --sim-speed 5

1. Open http://127.0.0.1:8010 and enter the token from `~/.config/yy1/token`.
2. On **Job**, add `examples/nrf9151.csv`, or your own [KiCad file](docs/JOBS.md#kicad-files).
3. On **Load**, confirm the slots it needs. Then arm, home and start.

| Option | Does |
|---|---|
| `--data FOLDER` | Keeps jobs, counts and measurements after a restart |
| `--sim-camera stock` | Imitates the real cameras |
| `--host 0.0.0.0` | Opens it to the network. Traffic is not encrypted, so only use a network you trust |

**On a real YY1,** start with [BRINGUP.md](docs/BRINGUP.md): make your own backup first. This has only been tried on one machine.

**Tests:** `.venv/bin/python -m pytest` (630 tests). The firmware tests need `make` and a C compiler. Two more run the ARM build if
`arm-none-eabi-gcc` and `qemu-system-arm` are installed.

## Safety

- **None of this replaces a way to cut the power by hand.** The YY1 has no emergency stop or lid switch. Stay by the power switch.
- Nothing moves until a person arms the machine, on the touchscreen or after a warning on the web page. It stays armed until someone
  disarms it, Stop is used or the link is lost.
- Stop cuts into a move. After it, a person has to arm and home again.
- Until the setup is finished, homing, moves and looks are allowed, but no jobs, feeding, picking or pump.
- A person can switch agents off at any time. Never give an agent your own token.
- Tools in `tools/bench` and `tools/pi` can move the machine or write its flash. Each says so at the top.

## Documents

| | |
|---|---|
| **Set up** | [Bring-up and backup](docs/BRINGUP.md) · [Raspberry Pi](docs/PI_SETUP.md) · [Start-up behaviour](docs/STARTUP.md) · [First board](docs/FIRST_BOARD.md) |
| **Use** | [Jobs and KiCad](docs/JOBS.md) · [Loading](docs/LOADING.md) · [Nozzle change](docs/NOZZLE_CHANGE.md) · [Touchscreen](docs/DISPLAY.md) |
| **Results and plans** | [Tests on the real machine](docs/REAL_TESTS.md) · [Design](docs/DESIGN.md) · [Ideas](docs/IDEAS.md) |
| **NeoDen's firmware** | [Design and bugs](docs/STOCK_FIRMWARE.md) · [Messages](docs/STOCK_PROTOCOL.md) · [Stored calibration](docs/STOCK_SETTINGS.md) · [Down-camera](docs/DOWN_CAMERA.md) · [Screen pages](docs/SCREENS.md) · [Buttons](docs/BUTTONS.md) |
| **Hardware** | [Overview](docs/HARDWARE.md) · [Connectors](docs/CONNECTORS.md) · [Electronics](docs/ELECTRONICS.md) · [Real parts](docs/PARTS.md) · [Whole camera pictures](docs/CAMERA_IMAGES.md) · [3D model](docs/MODEL.md) |

| Folder | Holds |
|---|---|
| [`firmware/`](firmware) | Main-board firmware and its desktop simulator |
| [`yy1/`](yy1) | Service, web page, job runner, simulated machine |
| [`tools/`](tools) | Pi install, touchscreen pages, setup, bench tests, stock firmware study |
| [`hardware/`](hardware), [`model/`](model) | Printed parts, reference models, the 3D machine and guide |
| [`backup/`](backup) | Stock firmware and screen files from SN 1645. NeoDen's work, not covered by any licence here |

## Not supported yet

- Boards placed on their bottom side, panels, bulk feeders (81 to 99), and flexible feeders other than slot 53
- Finding loose parts with the down-camera
- `Head` 0 in a job file is treated as head 1; its real meaning is unconfirmed

## Thanks

The pin map and first G-code dialect come from the community firmware by [mdepx](https://github.com/mdepx/neodenyy1) and
[Quis03](https://github.com/Quis03/neodenyy1).
