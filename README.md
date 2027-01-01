# Open firmware for the NeoDen YY1

**In plain words:** a pick-and-place machine is a robot that builds circuit boards. It picks up electronic parts, some smaller than a grain of rice, with a
tiny suction nozzle, checks with a camera how each one sits, and puts it in exactly the right spot on the board. The NeoDen YY1 is a desktop version of
such a robot. Ours kept refusing one particular chip, and its maker had no software update to fix that. So this project replaces the machine's software with our own, and adds a
small computer inside so you can run it from a phone or a web browser. It now recognises that chip reliably, moves faster than before, and everything we learned along the way is
written down here for other owners. It hasn't built a complete board yet: that is the next big step.

| The real machine, SN 1645 | Our 3D model of it |
|---|---|
| ![The YY1 with its lid closed](docs/images/yy1-1645-front-left-low.jpg) | ![Studio render of the model with its lid open](docs/images/render-studio.jpg) |

> [!WARNING]
> **Work in progress, tried on one machine only.** The YY1 has no emergency stop and no lid switch. Read [Safety](#safety) before you run any of this on a real one.
> NeoDen has nothing to do with this project and does not support it.

| | |
|---|---|
| **Find your way** | [What works](#what-works-today) · [The chip that started it](#the-chip-that-started-it) · [How it works](#how-it-works) · [Speed and accuracy](#speed-and-accuracy) |
| **Use it** | [Web page and touchscreen](#using-it) · [Loading tape](#loading-tape) · [Try it without a machine](#try-it-without-a-machine) · [Put it on a YY1](#put-it-on-a-real-yy1) · [Safety](#safety) |
| **Look inside** | [Firmware](#the-firmware) · [Cameras](#the-cameras) · [NeoDen's bugs](#bugs-in-neodens-firmware) · [Hardware](#the-hardware) · [3D models and prints](#3d-models-and-printed-parts) · [All documents](#all-documents) |

**In numbers**

| | |
|---|---|
| Parts placed on a board so far | **0** |
| Times the chip was picked from its tray | over 70, by the vacuum sensor or the camera |
| Top speed in normal use, X and Y | 350 and 300 mm/s (NeoDen's highest setting: 297 and 198) |
| Camera reading of a real board | 191 of 193 shapes match the design, 0.04 mm off on average |
| Added hardware | one Raspberry Pi Zero W, three wires, two resistors |
| Bugs found in NeoDen's firmware | 26 |
| Automated tests | 632 |

## What works today

1 January 2027. "Real" means tried on SN 1645; every result is in the [test notes](docs/REAL_TESTS.md). "Simulated" means the real firmware and service
ran against a pretend machine.

| | Real machine | Simulated |
|---|---|---|
| Our firmware in the main board's flash, and the service on the Pi | ✅ | ✅ |
| Homing, jogging, moving at full speed | ✅ | ✅ |
| Finding board marks and pads with the down-camera | ✅ | ✅ |
| Picking the nRF9151 from its tray, checking it, putting it back | ✅ | ✅ |
| Pulling tape with the needle | ✅ one slot | ✅ |
| Picking a small part from tape | 🟡 one 0603 LED, which then stuck to the nozzle | ✅ |
| Our touchscreen pages | 🟡 they load and draw the board; not every button is confirmed | ✅ |
| Checking a part while already driving to the board | 🟡 12 of 12 photos accepted, one of them 0.16 mm out | ✅ |
| Film peeler without a wait | ❌ | ✅ |
| **Placing a part, whole jobs** | ❌ | ✅ |
| Automatic nozzle change | ❌ | ✅ |
| Input shaping against vibration | ❌ | ✅ |
| Pausing safely when the Pi goes quiet | ❌ | ✅ |

**Next:** find out how long the head has to stand still for a photo, then place the first part on sticky tape, then three resistors on a real board ([the steps](docs/FIRST_BOARD.md)).

## The chip that started it

The Nordic nRF9151 is a 12.1 x 11.1 mm radio chip with shiny pads underneath. NeoDen's firmware kept throwing it into the waste box.

![What the up-camera reports for the chip at each threshold](docs/images/chart-threshold.svg)

- **The cause:** the camera turns its picture into black and white at a *threshold*. NeoDen looks once, at one fixed value, which was 140 on this machine. There the
  outline of the chip jumps about or is missing. With no answer the part is rejected; with a wrong one it is placed wrongly.
- **What ours does:** it looks at thresholds from 190 to 240, where the outline is steady, and wants three looks that agree with each other and with the size of the chip.
- **The result:** the camera check accepts the chip again and again, and none of the camera's own hardware was changed. [All measurements](docs/REAL_TESTS.md#a-big-chip-on-nozzle-2-the-original-problem-seen-and-avoided)
- **On NeoDen's own firmware** a higher threshold for that slot may help too. [How to work it out](docs/STOCK_PROTOCOL.md#why-neodens-mode-4-rejects-the-nrf9151); we haven't tried it.

| The chip's place: nozzles over the up-camera and its ring of lights | What the up-camera (left) and down-camera (right) show |
|---|---|
| ![Head over the up-camera](docs/images/yy1-1645-head-over-up-camera.jpg) | ![The two camera screens](docs/images/yy1-1645-camera-screens.jpg) |

### How we got here

```mermaid
timeline
    title From a rejected chip to a working check
    25 December 2026 : NeoDen's firmware copied and studied : Our firmware homes the machine, from memory only : First text and pages of our own on the touchscreen
    26 December : Pi wired to the debug pads : Our firmware written for good : Down-camera finds the board's marks : First tape pulled
    31 December : First LED picked from tape : The chip picked, checked and put back : Speed limits found, 30 minutes without a lost step
    1 January 2027 : Faster service installed : First placement is next
```

## How it works

Motors, cameras and cables stay as NeoDen built them. The Pi decides **what** to do; the main board decides **how** to move, and can stop or pause without the Pi.

```mermaid
flowchart TB
    B["Browser or phone"] -->|HTTP| S
    A["AI agent"] -->|MCP| S
    subgraph pi ["Raspberry Pi Zero W, added"]
        S["Service: jobs, rules, web page"] <--> O["OpenOCD"]
    end
    O <-->|"D C G debug pads"| F
    subgraph yy1 ["YY1 main board, STM32F407"]
        F["Our firmware"]
    end
    F --> M["6 motors, pump, valves, peelers"]
    I["Home and vacuum sensors"] --> F
    F <-->|serial| U["Up-camera"]
    F <-->|serial| D["Down-camera"]
    F <-->|serial| T["Touchscreen"]
    T ~~~ X["&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"]
    style X fill:none,stroke:none
```

### One part, from tape to board

```mermaid
sequenceDiagram
    participant Pi
    participant H as Main board and head
    participant C as Up-camera
    Pi->>H: pull the tape, pick the part
    H-->>Pi: vacuum sensor: part is held
    Pi->>H: drive over the up-camera
    H->>C: take one photo
    Pi->>H: drive to the board straight away
    C-->>H: position, size, angle
    H-->>Pi: the camera's answer
    alt size and position look right
        Pi->>H: correct the offset and place
    else in doubt
        Pi->>H: back to the camera, several looks that must agree
        Note over Pi,H: still wrong: small parts are thrown away,<br/>big ones are held and a person is asked
    end
```

Driving on after one photo is how NeoDen does it too, but NeoDen never checks the size. Kinds of parts that need a second look more than about 20 % of the time get several looks from the start.
*Tried on the real machine with one chip and nothing placed: all 12 quick photos were accepted, but one was 0.16 mm out. The head probably leaves slightly too early, which the [next test](docs/REAL_TESTS.md#photos-taken-just-before-driving-on) checks.*

### The added wiring

![Wiring between the Pi and the debug pads](docs/images/pi-debug-wiring.svg)

| Main board `TY309 v1.4`, behind the rear cover | Render: the Pi on its printed mount, held by one of the board's own screws |
|---|---|
| ![Main board in the machine](docs/images/yy1-1645-main-board.jpg) | ![Pi mount on the main board](docs/images/pi-mount-fit.jpg) |

Never connect the Pi and another debug probe together, and never power the Pi from USB and the YY1 at once. Read the [bring-up guide](docs/BRINGUP.md) before you solder.

## Speed and accuracy

Measured on SN 1645 on 31 December 2026, at NeoDen's motor current.

![Speed tests for X and Y, with the runs that lost steps](docs/images/chart-limits.svg)

Normal use stays at about 70 % of the highest speed that held. At those speeds the machine made **1,488 moves in 30 minutes without losing a step**, and afterwards the motors were barely warm to the hand.

![What the tuning saved](docs/images/chart-faster.svg)

![Largest shift seen in each test](docs/images/chart-accuracy.svg)

- **This is how exactly the machine moves and measures, not how exactly it places.** That can only be measured once parts are on a board.
- The carried part was one nRF9151 on one nozzle. Small parts may hold less well.
- **Not measured yet:** small parts at these speeds, shaking right after a stop, and motor temperature.

<details>
<summary><b>The numbers behind the charts</b></summary>

| | Ours, normal | Highest that held | Lost steps at | NeoDen's highest setting¹ |
|---|---|---|---|---|
| X speed, acceleration | 350 mm/s, 5000 mm/s² | 500, 8000 | 550, 10000 | 297, 2908 on average |
| Y speed, acceleration | 300 mm/s, 4000 mm/s² | 450, 6000 | 450, 7000 | 198, 1292 on average |
| Up and down | 180 mm/s, 2500 mm/s² | 250, 5000 | not found | |
| Turning a held chip | | 1500 °/s, 16000 °/s² | not found | |

¹ Calculated from its code and tables, not measured.

| Wait for the vacuum | Pick | Put back | Result |
|---|---|---|---|
| 0.30 s | 1.15 to 1.17 s | 1.44 to 1.45 s | Held |
| 0.10 s | 0.93 to 0.96 s | 1.22 to 1.27 s | Held |
| **0.05 s, used for the nRF9151** | **0.91 to 0.93 s** | **1.20 s** | **Held** |
| 0.02 s | 0.83 to 0.89 s | 1.12 to 1.16 s | Held |

| Where one pick or put-back spends its time | |
|---|---|
| Down or up, 16.6 mm | 0.21 to 0.22 s each |
| The last 2 mm, kept slow | 0.09 to 0.10 s each |
| From the camera to the tray | 0.29 s |
| One question to the main board through the Pi | 0.01 s |

More tables, and how each test was made: [REAL_TESTS.md](docs/REAL_TESTS.md#speed-and-acceleration-limits). The charts are drawn by [`tools/docs/charts.py`](tools/docs/charts.py).

</details>

## Using it

Your own board, drawn in lines, is the main picture on both screens. Stop is always red, in the top right corner.

### On a phone or computer

Six numbered steps: **Choose, Load, Arm, Home, Check, Place.** The page opens at the next one and has a large button for it.

![Placing a part: time left, the board, and what comes next](docs/images/web-job.jpg)

| Loading parts | Checking a slot with the camera |
|---|---|
| ![Load step](docs/images/web-load.jpg) | ![Check step](docs/images/web-check.jpg) |
| **On a phone** | **The first board, step by step in 3D** |
| <img src="docs/images/web-phone.jpg" width="260" alt="The same page on a phone"> | ![3D guide](docs/images/guide-3d.jpg) |

*Pictures of the web page running with a simulated machine.*

| You can | How |
|---|---|
| **Add a job** | A KiCad position file or a YY1 file. Add the `.kicad_pcb` too and the real board edge is drawn. [Jobs](docs/JOBS.md) |
| **Load parts** | The page names a free slot that fits the tape, draws the part in it and counts what is left. [Loading](docs/LOADING.md) |
| **Jump to a part** | Tap it in the drawing and the camera goes there, if the machine is armed, homed and not running a job |
| **Carry on after a power cut** | The job's place is saved before every placement. A part it can't be sure about, it asks about |
| **Learn the steps** | 14 steps in 3D at `/guide`. Nothing on the machine moves |

### On the touchscreen

Three menus: **Job, Parts, Machine**.

| Before a job | While placing |
|---|---|
| ![Checklist before a job](docs/images/own-ready.svg) | ![Job page](docs/images/own-job.svg) |
| **Parts** | **When it needs you** |
| ![Parts page](docs/images/own-load.svg) | ![Page asking for help](docs/images/own-problem.svg) |
| **Moving to a part** | **Before the Pi is ready** |
| ![Board page](docs/images/own-pcb.svg) | ![Start page](docs/images/own-start.svg) |

*Drawn from the files that go onto the display, with example values.* The pages load over the display's normal cable, so its case stays shut. [How, and how to go back](docs/DISPLAY.md).

The type, grid and stripe follow NASA's 1976 [graphics manual](https://www.nasa.gov/wp-content/uploads/2015/01/nasa_graphics_manual_nhb_1430-2_jan_1976.pdf); NASA has nothing to do with this project.
See also [the four designs we chose from](docs/DISPLAY.md#the-design) and [NeoDen's 37 original pages](docs/SCREENS.md).

### With an AI agent

    claude mcp add --transport http yy1 http://ADDRESS/mcp --header "Authorization: Bearer <agent token>"

An agent can read the state, prepare jobs, and move the machine **only while a person has armed it**. Its own token can't arm the machine, change the setup or switch agent access back on.

## Loading tape

Parts come on paper or plastic tape under a clear cover film. A needle pulls the tape along by its holes, and a peeler winds the film away.

![The path of the tape and its film](docs/images/tape-path.svg)

| The peeler's arm open, with the film on its spool | Cut open: where the film leaves the tape |
|---|---|
| ![Peeler arm open](docs/images/tape-3d-open.jpg) | ![Cutaway of slot, tape and film](docs/images/tape-3d-cutaway.jpg) |

How to lock the film, and how to use a film extender so no parts are lost: [LOADING.md](docs/LOADING.md#putting-a-tape-in). The pictures come from a [3D model of the feeder](hardware/reference/tape-feeder/README.md).

## The firmware

Plain C without an operating system, about 22 KB, in [`firmware/`](firmware/README.md). The same motion code also runs on a desktop computer, where tests count every step.

- X, Y and nozzle rotation move together in a straight line.
- Each side of the gantry homes on its own switch, and homing refuses if they differ by more than 3 mm.
- Nothing moves at power-up, out of range, or sideways with a nozzle down.
- A move that meets a home switch too early stops: steps were lost.
- If the firmware hangs, a watchdog resets the board after about two seconds with everything off. The last 16 events survive.
- The service refuses to work with a main board whose firmware doesn't match it.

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

## The cameras

Neither camera sends a picture to the main board, only positions, sizes and angles. The pictures go straight to the two small screens on the front.

| | Down-camera, on the head | Up-camera, in the bed |
|---|---|---|
| **Answers** | Where is the board? | How does the part sit on the nozzle? |
| **What ours adds** | Reads two or three marks and corrects every part for shift and turn. NeoDen uses one mark, so it can't correct a turned board | Checks the size, and asks again when in doubt |
| **Measured** | Two readings of a mark agree within 0.023 mm | A held chip reads the same within 0.006 mm |
| **Found out** | Two zoom levels and a list of every bright shape, both usable from our firmware | Ask again straight after an answer and it stays silent, as if it saw nothing. Waiting 0.1 s cures it |

[Down-camera](docs/DOWN_CAMERA.md) · [Every camera message](docs/STOCK_PROTOCOL.md) · [Can we get whole pictures out?](docs/CAMERA_IMAGES.md)

## Bugs in NeoDen's firmware

Found by reading the firmware from SN 1645 and running pieces of it in an emulator. Parts of it were only skimmed, so there may be more. The evidence for each is in [STOCK_FIRMWARE.md](docs/STOCK_FIRMWARE.md).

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

> [!TIP]
> **Staying with NeoDen's firmware?** Keep every coordinate positive, make the first 10 characters of each comment or footprint unique, use no commas inside
> values, and stay under 1800 rows and 255 different parts.

## The hardware

Every position the machine uses. The up-camera, board, chip tray and slots 13 and 34 were checked on the real machine; the other slots are NeoDen's stored places with the same small correction.

![Slots, cameras, board and tray over the model](docs/images/machine-map.svg)

| The head, with two nozzles | Nozzle holder |
|---|---|
| ![Front of the head](docs/images/yy1-1645-head-front.jpg) | ![Nozzle holder from above](docs/images/yy1-1645-nozzle-station-top.jpg) |
| **Feeder slots, chip tray and a board** | **The first board: [HALO-90](docs/FIRST_BOARD.md), 98 parts** |
| ![Feeders and bed](docs/images/yy1-1645-left-feeders-board.jpg) | ![HALO-90 board in its carrier](docs/images/halo-90-0v6-carrier-front.jpg) |

| | |
|---|---|
| **Main processor** | STM32F407. Its flash was readable on this machine. Yours may be locked, and unlocking it erases it for good |
| **Motors** | Six: X, two for Y, one shared by both nozzles for up and down, one to turn each nozzle |
| **Touchscreen** | DWIN, 7 inch, 1024 x 600 |
| **Details** | [Every connector](docs/CONNECTORS.md) · [every part on the board](docs/ELECTRONICS.md) · [which real products they are](docs/PARTS.md) |

## 3D models and printed parts

| The bed, rendered with a HALO-90 and the chip tray | The back, with its cover off |
|---|---|
| ![Bed of the model](docs/images/render-studio-close.jpg) | ![Back of the model](docs/images/render-back-panel.jpg) |
| **Photo and model side by side** | **Chip tray cut open: magnets sealed inside** |
| ![Photo and render compared](docs/images/compare-photo-render.jpg) | ![Chip tray cut open](docs/images/chip-tray-cut.jpg) |

| Part | Files | State |
|---|---|---|
| **Pi mount** | [Guide](hardware/pi-mount/README.md) · [3D view](hardware/pi-mount/pi-mount.stl) · [STEP](hardware/pi-mount/pi-mount.step) · [Core One file](hardware/pi-mount/pi-mount_0.4n_0.2mm_PETG_COREONE_27m.bgcode) | Printed |
| **Tray for loose 4 x 4 mm chips** | [Guide](hardware/chip-tray/README.md) · [3D view](hardware/chip-tray/chip-tray.stl) · [STEP](hardware/chip-tray/chip-tray.step) · [Core One file](hardware/chip-tray/chip-tray_0.4n_0.2mm_PETG_COREONE_55m.bgcode) | Ready to print |
| **Nozzle gauge** | [Guide](hardware/nozzle-gauge/README.md) · [3D view](hardware/nozzle-gauge/nozzle-gauge.stl) · [STEP](hardware/nozzle-gauge/nozzle-gauge.step) | Not printed yet |
| **Tape feeder and peeler**, for reference | [Model and checks](hardware/reference/tape-feeder/README.md) | From photos with a ruler |
| **Main board and Pi**, for reference | [Board](hardware/reference/yy1-main-board.step) · [Pi Zero W](hardware/reference/pi-zero-w.step) · [Mount assembly](hardware/pi-mount/pi-mount-assembly.step) | Board from a photo, about ±0.5 mm |
| **Whole YY1** | [Blender](model/yy1.blend) · [GLB](model/yy1.glb) · [How exact it is](docs/MODEL.md) | From photos, video and measured positions; some hidden parts are estimates |

## Try it without a machine

The simulator needs Python 3.11 or later:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
    .venv/bin/python -m yy1 --sim --sim-speed 5

1. Open http://127.0.0.1:8010 and enter the token from `~/.config/yy1/token`.
2. Under **Choose**, add `examples/nrf9151.csv` or your own [KiCad file](docs/JOBS.md#kicad-files).
3. Under **Load**, confirm the slots it needs. Then arm, home and start.

| Option | Does |
|---|---|
| `--data FOLDER` | Keeps jobs, counts and measurements after a restart |
| `--sim-camera stock` | Imitates the real cameras |
| `--host 0.0.0.0` | Opens it to the network. Traffic is not encrypted, so only use a network you trust |

**Tests:** `.venv/bin/python -m pytest` runs all 632. The firmware tests need `make` and a C compiler. Two more run the ARM build if `arm-none-eabi-gcc` and `qemu-system-arm` are installed.

## Put it on a real YY1

1. **[Bring-up guide](docs/BRINGUP.md):** check the board and **save your own backup first**. It holds your machine's own calibration, which the copy in this repository doesn't.
2. **Run ours from memory** before writing anything. Switching off brings NeoDen's back.
3. **[Set up the Pi](docs/PI_SETUP.md)**, fit it on its [mount](hardware/pi-mount/README.md), and install the service. Later updates are one command: `sudo yy1-update`.
4. **Measure.** Much can be [read from NeoDen's stored calibration](docs/STOCK_SETTINGS.md); the rest is checked with the camera.
5. **[First board](docs/FIRST_BOARD.md):** one step at a time, without solder paste first.

## Safety

- **Nothing here replaces cutting the power by hand.** Stay by the power switch, and keep your hands out while the machine is armed.
- Nothing moves until a person arms it, on the touchscreen or after a warning on the web page. It stays armed until someone disarms it, Stop is used or the link is lost.
- Stop cuts into a move. After it, a person has to arm and home again.
- Until the setup is complete, only homing, moves and camera looks are allowed: no jobs, feeding, picking or pump.
- A person can switch agents off at any time. Never give an agent your own token.
- Tools in `tools/bench` and `tools/pi` can move the machine or write its flash. Each says so at the top.

## Not there yet

- Boards placed on their bottom side, panels, bulk feeders (81 to 99), and flexible feeders other than slot 53
- Finding loose parts with the down-camera
- Moving sideways while the nozzle is still rising or falling. It waits until a whole board has been placed
- `Head` 0 in a job file is treated as head 1; its real meaning is unconfirmed

More plans, with what each would gain: [IDEAS.md](docs/IDEAS.md).

## All documents

| | |
|---|---|
| **Set up** | [Bring-up and backup](docs/BRINGUP.md) · [Raspberry Pi](docs/PI_SETUP.md) · [Start-up behaviour](docs/STARTUP.md) · [First board](docs/FIRST_BOARD.md) |
| **Use** | [Jobs and KiCad](docs/JOBS.md) · [Loading](docs/LOADING.md) · [Nozzle change](docs/NOZZLE_CHANGE.md) · [Touchscreen](docs/DISPLAY.md) |
| **Results and plans** | [Tests on the real machine](docs/REAL_TESTS.md) · [Design and code map](docs/DESIGN.md) · [Ideas](docs/IDEAS.md) |
| **NeoDen's firmware** | [Design and bugs](docs/STOCK_FIRMWARE.md) · [Messages](docs/STOCK_PROTOCOL.md) · [Stored calibration](docs/STOCK_SETTINGS.md) · [Down-camera](docs/DOWN_CAMERA.md) · [Screen pages](docs/SCREENS.md) · [Buttons](docs/BUTTONS.md) |
| **Hardware** | [Overview](docs/HARDWARE.md) · [Connectors](docs/CONNECTORS.md) · [Electronics](docs/ELECTRONICS.md) · [Real parts](docs/PARTS.md) · [Whole camera pictures](docs/CAMERA_IMAGES.md) · [3D model](docs/MODEL.md) |

| Folder | Holds |
|---|---|
| [`firmware/`](firmware) | Main-board firmware and its desktop simulator |
| [`yy1/`](yy1) | Service, web page, job runner, simulated machine |
| [`tools/`](tools) | Pi install, touchscreen pages, setup, bench tests, charts, stock firmware study |
| [`hardware/`](hardware), [`model/`](model) | Printed parts, reference models, the 3D machine and guide |
| [`backup/`](backup) | Stock firmware and screen files from SN 1645. NeoDen's work, not covered by any licence here |

## Thanks

The pin map and first G-code dialect come from the community firmware by [mdepx](https://github.com/mdepx/neodenyy1) and [Quis03](https://github.com/Quis03/neodenyy1).
