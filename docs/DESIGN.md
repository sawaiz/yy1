# Improved design

Built on what the stock firmware shows ([STOCK_FIRMWARE.md](STOCK_FIRMWARE.md)) and the owner's choices of
25 December 2026. **Nothing here has run on the real machine.**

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
- **Tuning order:** switches and directions, home repeatability, shaper, then raise acceleration until steps are lost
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
