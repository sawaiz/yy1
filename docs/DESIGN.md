# Improved design

Built on the [stock firmware study](STOCK_FIRMWARE.md) and the owner's choices.
See [real machine results](REAL_TESTS.md) for what has run on hardware and
[the latest decisions](#decisions-26-december-2026) for the 0.9 operator controls.

| Question | Choice |
|---|---|
| Emergency power cut | The machine's own power switch |
| Network drops out | The job carries on from the Pi |
| Pi drops out | Finish the move, lift the nozzle, hold the part, wait |
| AI agent | A person arms the machine once per session |
| Lid switch | None |
| Vibration measurement | Accelerometer on the head |
| Controls | Browser, phone, touchscreen and agent |
| Smallest part | 0402 |
| Board files | KiCad |
| Camera firmware | Develop on the machine's own up-camera board |

## Who does what

- **Main board:** steps, limits, homing, stop, watchdog. Must be safe with no Pi.
- **Pi:** holds the whole job and runs it. Browsers, phones and agents only send requests and watch, so losing the
  network changes nothing. *This moves the job runner from the Mac to the Pi. The Zero W is slow for the Python
  service; try it first, and use a Zero 2 W or the C++ version if it is.*

The service and the main board's firmware are installed together. The service refuses any other pair instead of adapting to it.

### Where the machine code is

`Machine` in [`machine.py`](../yy1/machine.py) keeps the safety rules: arming, stopping, the link, homing and plain moves. Each subject has a file of its own:

| File | What it does |
|---|---|
| [`core.py`](../yy1/core.py) | The errors, and the rule that one armed operation runs at a time |
| [`parts.py`](../yy1/parts.py) | Picking, checking with the up-camera, placing, putting back, throwing away |
| [`feeding.py`](../yy1/feeding.py) | Tape: needle and film peeler |
| [`board.py`](../yy1/board.py) | Board marks and everything else the down-camera looks at |
| [`holder.py`](../yy1/holder.py) | Changing nozzles |
| [`limits.py`](../yy1/limits.py) | Trying speeds, accelerations and currents, and finding lost steps |
| [`calibration.py`](../yy1/calibration.py) | The strokes for filming vibration |

### What reaches the card, and when

The Pi keeps everything in memory. Saving a file takes its card about 16 to 26 ms, so a job waits for it only where it matters:

| What | When |
|---|---|
| "This part is about to be placed" | **Before the nozzle goes down.** Without it a power cut could end in two parts on one place |
| "It is placed" | In the background, during the next pick. If the power goes first, a person is asked about that part |
| Counts of parts left | In the background. A power cut can lose the last ones |
| `log.jsonl`: everything the machine reports | In the background, a second's worth at a time. At 5 MB it becomes `log.old` |

All of it is in `/home/yy1/.config/yy1` on the Pi's own card. The YY1's card slot stays unused: our firmware has no driver for it, every line would have to
go through the same link as the moves, and the card may still hold NeoDen's job files. The Pi's card has room to spare.

## Safety

| Layer | State |
|---|---|
| Stop byte cuts pulses at once | Built, simulated |
| Watchdog for hung firmware | Built, emulator only |
| Pi silent for 1 s: finish the move, lift, keep vacuum and position. During homing it stops instead | Built, simulated |
| Per-switch homing errors, 3 mm gantry skew limit | Built, simulated; normal homing works on the machine |
| Range limits, no sliding with nozzle or needle down | Built, simulated |
| Arming by one tap on the screen or a confirmed web warning, until someone disarms; agents have their own token and cannot arm | Built, simulated |
| Camera answers checked for size, agreement and vacuum before placing | Built, simulated; camera link tested on the machine |
| A rejected big part stays on the nozzle; it can go back to its tray | Built, simulated |
| Settings stored twice with a checksum | Planned |
| Detect a camera restart from its start-up text | Built, simulated |

**Known gap:** with no lid switch and no emergency stop, nothing stops the machine if someone reaches in, and the
power switch is the only cut that does not depend on software. Keep it within reach and keep hands out while armed.

## Motion

- **Input shaping (built, off by default).** `M593 X<Hz> Y<Hz> D<damping>`. Each move is split into delayed copies
  whose vibrations cancel. In simulation, vibration left after a move fell from 17 to 98 um down to 1 um or less, when the
  frequencies were exactly right. Real gains will be smaller. It adds about half a vibration period per axis,
  roughly 15 ms each at 35 Hz.
- **Measuring:** ADXL345 on the head, wired to the Pi's SPI pins. Run short moves in X and Y, at the left, middle
  and right, and take the frequency from the ringing. Remove it afterwards.
- **Tuning order:** switches and directions, home repeatability, rough speed, acceleration and current limits, shaper, then the final acceleration ([steps](IDEAS.md#6-find-the-current-speed-and-acceleration-limits))
  and set 60 % of that. Slow down only for the last approach and for heavy parts. Pick and place gently.
- **0402:** check with the camera at 0 and 180 degrees to cancel nozzle run-out, and use [two or three board marks](DOWN_CAMERA.md#what-ours-does) on every board.
- **More ideas,** with turning looks, camera calibration and a phone film: [IDEAS.md](IDEAS.md).
- **Planned:** backlash measurement, a camera-measured X/Y correction map, warm-up before calibration.

## Extra sensors

| Sensor | Connect to | Use |
|---|---|---|
| Microphone | Pi USB | Notice skipped steps, a labouring pump or a crash by sound. Advisory only |
| Overview camera | Pi USB | Remote view, photo of each finished board |
| Accelerometer | Pi SPI | Input shaping; detect knocks if left fitted |
| Vacuum pressure sensor | Pi or a spare input | The stock signal is only yes or no. Pressure shows a bad seal or worn nozzle |

The Zero W has one USB port and little speed, so two USB devices need a hub and probably a Zero 2 W.

## Interface

The same pages on every device, with the touchscreen getting a simpler version:

1. **Home:** state, Arm, a large Stop, current job.
2. **Load:** compares the job with what is loaded, then walks through only the changes: slot, part, value, width.
3. **Job:** board picture with each part coloured waiting, placed, retried or failed. Pause, skip, redo.
4. **Camera:** the last measurement, expected and measured size, and why it passed or failed.
5. **Set up:** home, jog, nozzle and feeder positions, shaper.

Failures say what happened and what to do next, for example "U1 measured 6.1 x 4.0 mm, expected 12.1 x 11.1. Try
again, change threshold, or skip."

**KiCad import:** [built](JOBS.md#kicad-files) from the position file alone. Still wanted: bottom-side mirroring, rotation offsets per
footprint, and a picture of the result over the board before anything moves.

## Order of work

1. ~~Up-camera measurements in our firmware~~ Built. Next: a real nRF9151 ([REAL_TESTS.md](REAL_TESTS.md))
2. ~~Commands over the `D C G` pads, with the job runner on the Pi~~ [Built](STARTUP.md). Next: try it on the real Pi
3. ~~KiCad import and the Load page~~ [Built](JOBS.md)
4. First power-up from [BRINGUP.md](BRINGUP.md)
5. Shaper measurement and tuning
6. Camera images ([CAMERA_IMAGES.md](CAMERA_IMAGES.md)), then touchscreen pages

## Decisions, 25 December 2026

| Question | Decision |
|---|---|
| What runs the web page and jobs | The Pi Zero W already on hand. An ESP32-S3 stays the fallback if it is too slow |
| 5 V at the display | Only the voltage can be measured for now, not the spare current. So first run the Pi from its own USB supply |
| Feeders to support | 8 mm tape, wider tape, trays or loose parts, and the stick feeder. None is tested on the machine |
| Automatic nozzle change | [Built](NOZZLE_CHANGE.md) with safety checks, in simulation only. Slow tests on the machine come next |
| Writing our main-board firmware for good | Only after a whole board has been placed with it running from memory |
| nRF9151 test with a real chip | Later |

## Decisions, 26 December 2026

Implemented in 0.9 and exercised in simulation. Hardware verification remains open. See [Pi setup](PI_SETUP.md#4-install-the-control-service) and [operating a job](JOBS.md#running-a-job).

### Setup and operation

| # | Decision | Acceptance check |
|---|---|---|
| 1 | Check the main-board firmware, Pi service and installed touchscreen pages together before enabling jobs. | Try an old RAM image, old pages and an unreadable version separately. Identify the problem and block Start and Continue on every interface. |
| 2 | Guide the operator through measurements on the touchscreen. Show the saved values and missing measurements on the web. | A file containing only `calibrated = true` must leave jobs disabled. The operator can still enter setup. Restart and verify both screens agree. |
| 3 | When the Pi disconnects, show each nozzle's vacuum sensor reading and a countdown to automatic vacuum shutoff. | Keep one sensor active past the five-minute rotation timeout. Its reading must stay visible. Check both nozzles, the fifteen-minute shutoff and reconnection. |
| 4 | Block conflicting feeder assignments. Ask for confirmation only for new, changed or unknown slots. | Reject two values assigned to slot 1 and a fractional slot such as 1.9. On a repeat board, changing one reel should prompt for that slot alone. |
| 5 | Require Pause and completion of the current part before accepting manual controls. Keep Stop available throughout. | During and between job steps, reject manual movement, feeding and output changes from the screen, web and agents. No rejected command may run later. |
| 6 | If progress cannot be saved, pause before another placement and offer **Retry save**. | Simulate a full card both before placement and after release. Retry must save the pending state without moving. After restart, flag any uncertain placement before allowing another attempt. |

### Job and camera screens

| # | Decision | Acceptance check |
|---|---|---|
| 7 | Pin the running or pausing job on both screens. List waiting and saved jobs, with an explicit choice of the next one. | Run A with newer B paused. Both screens and the feeder list must follow A. Selecting B must never start motion by itself. |
| 8 | Provide a searchable board map showing rotation, pin 1 and skipped parts without moving the machine. | Find U1 and skipped R2 in the example. Show pin 1 only when footprint data or a verified orientation supplies it. Label unknown orientation explicitly. Preview must send no machine commands. |
| 9 | Store the feeder surface height, PCB surface height and part thickness separately. | Import the same part from a tray and a tape at different heights. The pick depths should differ and the placement depth should agree. Preserve explicit heights in native YY1 files. |
| 10 | Compare the expected and measured outlines at each camera threshold. Associate each reading with its job, placement and attempt. | C2 must never inherit C1's result. On a rejected U1, compare boxes at the same scale and distinguish missing or invalid readings. Keep separate attempts visible. |

The [stock up-camera](STOCK_PROTOCOL.md) reports a box and angle. The comparison can draw those boxes without a camera image.
The [KiCad position file](JOBS.md#kicad-files) gives placement coordinates and rotation. An exact PCB outline and pin 1 location may require additional board and footprint data.
