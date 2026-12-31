# Stock camera and display protocols

Later checks on the real cameras and screen are in [REAL_TESTS.md](REAL_TESTS.md).

Worked out from the stock main-board firmware of SN 1645 (STM32F407, image SHA-256 starting `ac36c5affccc0580`).
The machine's memory confirms the `32`, `34`, `35`, `36` and `37` commands sent at start-up, and that both cameras send
`camera start successfull` when powered. The rest has not been captured on a real machine yet. Each statement is marked:

- **[run]** the original code was executed in an emulator with made-up input and gave this result
- **[code]** read from the disassembly
- **[live]** seen on the real machine
- **[guess]** fits the code, but isn't proven

## Ports [code]

All three run at **115200 baud, 8N1, no flow control**. The voltage level at the connectors is not known.

| Port | Pins (TX, RX) | Connected to |
|---|---|---|
| USART1 | PA9, PA10 | Touchscreen |
| USART2 | PD5, PD6 | Down-looking camera |
| USART3 | PC10, PC11 | Up-looking camera |

## Camera commands

Main board to camera: `55`, number of bytes that follow, command, data. No checksum.

| Bytes | Sent to | Meaning |
|---|---|---|
| `55 02 02 tt` | Up | Measure the part. `tt` is the threshold **[code]** |
| `55 06 01 00 ss tt kk 00` | Down | Find one mark. `tt` is the threshold. `ss` is `08`, `09`, `0A`, `11` or `17` and `kk` is `45` or `70`: unknown, perhaps shape or size limits |
| `55 02 03 tt` | Down | Find loose parts. `tt` is the threshold **[code]** |
| `55 02 32 vv` | Both | View: `00` wide, `01` close **[guess, see below]** |
| `55 03 37 nn 00` | Both | `C8` (200) with the wide view, `64` (100) with the close one. **Picture brightness**, by exposure or gain: at one threshold the up-camera saw nothing at 50 and 100, a 1.4 mm spot at 200 and a 2 mm one at 255 **[live]** |
| `55 02 35 vv` | Both | Light on (`01`) or off (`00`) **[guess]**. Toggled by the `UP-LOOKING` (`1247`) and `DOWN-LOOKING` (`1248`) buttons on page 5 **[screen files]** |
| `55 02 34 vv` | Up | `00` on going to the home page, `01` on entering manual test (page 5) or settings and calibration (page 11) **[code]**. Perhaps a live view or crosshair for lining up by eye **[guess]** |
| `55 02 36 00` | Down | Sent once at start-up, at the point where the up-camera gets `34 00`. Perhaps the same setting **[guess]** |

**Why `32` looks like a view size:** results taken after `32 00` are scaled by exactly twice as much as results
taken after `32 01`, on both cameras. The real up-camera agrees: one spot was 1850 counts off centre close, 900 wide **[live]**.

**What real `03` answers show [live]:**

- At threshold 60 the camera listed 10 parts, twice. Ten is probably the most it sends **[guess]**.
- The largest part wasn't first in either list, but NeoDen's firmware uses only the first.
- The sixth number was 60 to 69 at threshold 60 and 127 at threshold 120: always just at or above the threshold, so probably the part's
  brightness **[guess]**.

**Never tried:** `03` on the up-camera and `02` on the down-camera. Both cameras print the same start text, so they may share firmware
and know each other's commands **[guess]**. Command numbers the main board never sends are not tried either: one could erase a camera.

The down-camera has [its own page](DOWN_CAMERA.md), with every routine that uses it.

## Camera replies [run]

Replies have **no header, length or checksum**. The main board only counts bytes. Values are 16-bit, low byte first.
Positions are centred on 12000.

| Command | Reply | Main board gives up after |
|---|---|---|
| `02` | 10 bytes: X, Y, width, height, angle | 1.5 s |
| `01` | 8 bytes: X, Y, then 4 bytes it ignores | 0.5 s, then tries other settings |
| `03` | Count, then 12 bytes per part: X, Y, width, height, angle, brightness **[guess]**. The main board uses only the first part | 1.5 s |

| Reading | One count is |
|---|---|
| `02` in modes 1 and 3 (close) | 0.357 um (1/28 of 0.01 mm) |
| `02` in mode 4 (wide) | 0.714 um |
| `01` (close) | 0.4 um |
| `03` (wide) | 0.8 um |

Angle is in thousandths of a radian, 0 to 1571 (0 to 90 degrees). Below 785 the correction is `-angle`, otherwise
`90 degrees - angle`.

For `02`, the correction in 0.01 mm is `(12000 - count) / 28`, doubled in mode 4.

## How NeoDen shows the camera picture

**The touchscreen never shows it.** The picture goes from each camera board straight to its own small screen.

- The main board receives only measurements, and no code was found that sends a picture anywhere **[code]**.
- **A sweep of the whole image found no path for a picture [code]:**
  - The chip's own camera port (DCMI) and its parallel memory bus are never used. DMA serves only the SD card.
  - Each camera's bytes go into a receive buffer whose counter is a single byte, so 255 at most. The replies it waits for are about 10 bytes.
  - The longest message found going to the touchscreen carries 32 bytes. None of the 64 places that read camera bytes leads straight into a display send.
  - About 174 KB of the image is the standard Chinese character table (21,791 characters) for file names on the SD card. No picture files were found.
- **NeoDen has no camera page.** Page 5 has two camera light buttons, and pages 17 to 19 and 32 to 36 are calibration steps.
- The up-camera calibration pages (33 to 36) hold a **fixed drawing** of a crosshair with the words "View in camera screen" **[screen files]**.
  The person looks at the small screen and moves the head with the arrows until they line up.
- Page 5 switches the camera lights, and some pages switch the down-camera between its wide and close views. Page 11 sets both thresholds.
- What the small screens draw, such as the yellow box round a part, is decided in the camera boards' own firmware, which we don't have.

Our touchscreen had a Camera page for a while, which was our addition and not a copy of a NeoDen page. It is gone: the measured size now shows on the job and problem pages, and the picture stays on the small screen.
new camera firmware or a copy of the small screen's signal: [CAMERA_IMAGES.md](CAMERA_IMAGES.md).

## Mode 4 and the nRF9151

The up-camera sequence for mode 4 **[code]**: light on, move to the big-IC position, `32 00`, `37 C8 00`, `02 tt`,
wait, `32 01`, `37 64 00`. Modes 1 and 3 send `02 tt` in the close view.

- **Threshold [run]:** `tt = 2 x global setting + 5 x feeder setting`, capped at 255 (`FF`). One step of the feeder
  setting therefore moves it by 5, and one step of the global setting by 2. Use the global one for fine tuning.
- **The main board never judges the picture [run].** In modes 1 and 4 a part counts as good if 10 bytes arrive within
  1.5 s. Ten bytes of `FF` are accepted. Mode 4 doesn't check vacuum at this point either.
- **So a mode 4 reject means the camera board didn't answer in time**, not that the main board disliked the size.
  Why it stays silent is decided in the camera's own firmware, which we don't have.
- **Width and height are stored, but no code was found that reads them.** A wrong lock, such as on a pad or on glare,
  would be placed with a wrong offset.

What our own firmware can do with the stock camera unchanged:

1. Send `02` with several thresholds and keep the answers whose size is close to 12.1 x 11.1 mm.
2. Require two or three answers that agree on X, Y and angle.
3. Reject the part otherwise, instead of placing it.

It does: between 185 and 240 the real camera gives a steady outline of the nRF9151, and our checks accept it ([tests](REAL_TESTS.md)).

### Why NeoDen's mode 4 rejects the nRF9151

NeoDen looks **once**, at one fixed threshold **[code]**. With the settings stored on this machine (global 45, slot 53 at 10) that is **140**.
At 105 to 140 the real camera gave our chip sizes from 10.8 to 15.9 mm, jumping centres, or no answer. It was steady from 185 to 240 **[live]**.

- No answer within 1.5 s: rejected, with no second look.
- An answer from the wrong outline: accepted, and the part is placed with that error.

To try with NeoDen's own firmware: raise slot 53's threshold until the sum is about 220, which is 26 with the global setting at 45.
Not tried, and whether its screen accepts 26 wasn't checked.

### How long NeoDen's head waits at the up-camera

Read from the code, with the 60 ms delay stored on this machine. Timers count milliseconds.

| Step | Small part, modes 1 and 3 | Big part, mode 4 |
|---|---|---|
| Standing still before asking | 60 ms | 160 ms, change view, 150 ms, change brightness: 310 ms in all |
| Standing still after asking | **30 ms, then it drives off** | 810 ms, then back to the close view: 300 ms more |
| At the camera in all | **about 0.09 s** | about 1.4 s |
| Looks | 1 | 1 |

The camera needs about 0.2 s to answer, the same for both firmwares. NeoDen spends that time driving to the board and reads the answer on the way.
Ours stands still until the answer is in, then looks again for a second opinion: about 1 s for a small part (calculated).
NeoDen never asks twice in a row, so it doesn't meet the [lost second look](REAL_TESTS.md#every-second-look-was-lost).

The 30 ms suggest that the picture is taken almost at once. Ours can now leave early too: it stands still for 50 ms, drives to the board, and judges
the size and offset there before anything is lowered. In doubt it goes back for the full check. **In simulation only so far.**

## Touchscreen [code]

Standard DWIN DGUS II frames, no checksum:

- **Write:** `5A A5`, length, `82`, address (2 bytes, high first), data
- **Touch event:** `5A A5`, length, `83`, address, word count, value. Example **[run]**: `5A A5 06 83 12 55 01 00 01`
- Write acknowledgements (`5A A5 03 82 4F 4B`) are ignored **[run]**.

System addresses used: `0084` with `5A 01 00 nn` changes to page `nn`; `00A0` and `00D4` are also written (in DGUS II,
sound and simulated touch). `00A0` data looks like `nn 01 40 00`.

The job list is page 2: eight file names at `1050`, `1060` ... `10C0`, cut to 20 characters **[live]**.

Text fields take 32 bytes: `1010`, `11C0`, `11F0`, `1340`. `1340` is the status line ("Mounting", "Ready", "Stop"...).

| Touch address | Action |
|---|---|
| `1247`, `1248` | `UP-LOOKING` and `DOWN-LOOKING` on the manual test page **[screen files]** |
| `12BE` | Down camera view, `32 00` or `32 01` |

The firmware reacts to about 200 touch addresses, between `1140` and `16D4`, and writes about 130. Each one the screen can send is
matched to its page and position in [BUTTONS.md](BUTTONS.md), decoded from the display's own files.

NeoDen's page layout lives in the display, not in this image. [SCREENS.md](SCREENS.md) matches page numbers to the pictures in the manual.

## Still unknown

- Voltage levels on the camera and display connectors
- What `34` changes on the camera, and what `36`, `ss` and `kk` do. `ss` is 8, 9, 10, 17 and 23, which would fit mark sizes of 0.8 to 2.3 mm **[guess]**
- When the camera board chooses not to answer
- Whether the camera sends anything else. A listen-only capture on `UpLook` would settle most of this

## Repeat the analysis

From the top folder of this repository:

```bash
cp backup/stock-20261225-114907/yy1-stock-a.bin tools/stock/fw.bin && cd tools/stock && pip install capstone unicorn && python mkdis.py && python frames.py && python checks.py
```

`mkdis.py` disassembles, `frames.py` lists every camera command sent, `rng.py START-END` prints a range with names, and
`bugs.py` and `pins.py` back up [STOCK_FIRMWARE.md](STOCK_FIRMWARE.md); `live.py` reads a running board through a Debug
Probe without pausing it (needs `pip install pyocd`). `checks.py` runs the original reply handlers with made-up replies. The addresses in `checks.py` fit this image only.
