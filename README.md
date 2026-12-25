# YY1 network control

A small service for a Raspberry Pi that puts a NeoDen YY1 pick-and-place machine on the network,
with an HTTP API, tools for AI agents (MCP) and a status page. It currently runs against a simulated YY1.

**Not ready for production.** The [main-board firmware](firmware/README.md) has homed a real YY1 and read its
up-camera ([test results](docs/REAL_TESTS.md)), but has not picked a part. Measured positions are still missing. See [docs/HARDWARE.md](docs/HARDWARE.md) for what is and isn't known.
The [bring-up guide](docs/BRINGUP.md) covers wiring, backup and first power-up.
The Raspberry Pi is covered in [Pi setup](docs/PI_SETUP.md).

## Run the simulator

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
    .venv/bin/python -m yy1 --sim --sim-speed 5

Open http://127.0.0.1:8010. The access token is in `~/.config/yy1/token` (or set `YY1_TOKEN`).
The six-digit arming code is printed in the terminal; later it will show on the machine's touchscreen.
Then press Home and load `examples/nrf9151.csv`.

`--host 0.0.0.0` opens it to the network. Traffic is not encrypted, so use a network you trust.

## Connect an agent

    claude mcp add --transport http yy1 http://127.0.0.1:8010/mcp --header "Authorization: Bearer <token>"

An agent can do everything except arm the machine. `--sim-armed` skips arming, in the simulator only.

## Safety rules

- Nothing moves until a person enters the arming code. It works once, and lapses after 10 idle minutes.
- Stop always works and cuts into a move. After it, someone has to arm and home again.
- If the service goes quiet for a second, the board finishes its move, lifts the nozzle and waits (needs our firmware).
- A real serial port is refused without a measured config, or if the firmware can't stop mid-move.
- None of this replaces a physical power cutoff.

## Layout

| File | What it does |
|---|---|
| `yy1/link.py` | Serial protocol to the main board |
| `yy1/sim.py` | Simulated board, cameras and parts, with its own record of where parts land |
| `yy1/machine.py` | Operations and safety rules |
| `yy1/jobfile.py`, `yy1/jobs.py` | YY1 placement files and the job runner |
| `yy1/api.py`, `yy1/page.html` | HTTP API, agent tools, status page |
| `firmware/` | Main-board firmware |
| `yy1/config.py` | Geometry and limits; **positions are placeholders** |

Run the tests with `.venv/bin/python -m pytest`. The firmware tests need `make` and a C compiler; two
more run the ARM build if `arm-none-eabi-gcc` and `qemu-system-arm` are installed.

## Design and stock firmware

- [docs/DESIGN.md](docs/DESIGN.md): the improved design: safety, motion, sensors, interface
- [docs/STOCK_FIRMWARE.md](docs/STOCK_FIRMWARE.md): how NeoDen's firmware works, and 18 bugs found in it
- [docs/CAMERA_IMAGES.md](docs/CAMERA_IMAGES.md): getting whole pictures from the up-camera

[docs/STOCK_PROTOCOL.md](docs/STOCK_PROTOCOL.md) covers how NeoDen's firmware talks to the cameras and touchscreen.

## 3D model

[model/yy1.glb](model/yy1.glb) opens in most 3D viewers. `model/viewer.html` compares the model with the photos; it
stays on the owner's computer because the photos show a private room. See
[docs/MODEL.md](docs/MODEL.md) for accuracy and the photos still needed.

## Planned: loading page

The web interface will walk a person through setting up a job:

- **Compare** what the job needs with what is loaded, and list only the changes
- **Guide** one slot at a time: slot number, part, value, tape width and pitch, and which way the tape faces
- **Cover** tape slots 1-52, flexible feeders 53-80, bulk feeders 81-99, and the nozzle in each holder
- **Confirm** each slot by hand, later with a photo from the head camera
- **Remember** what is loaded, and roughly how many parts are left, between jobs

## Not done yet

- Panels, and automatic nozzle changes (the job pauses and asks a person)
- Bulk feeders (81-99) and flexible feeders other than slot 53
- `Head` 0 in a job file is treated as head 1; its real meaning is unconfirmed
- The stock down-camera (board marks), the touchscreen, and firmware updates
- The up-camera checks work in simulation; `--sim-camera stock` tries them. No real part has been measured yet
