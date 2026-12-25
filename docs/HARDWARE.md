# NeoDen YY1 hardware notes

Collected from public sources on 2026-12-25, plus photos of our own machine (SN 1645), marked **[ours]**.
Nothing has been measured yet.
Each line is marked **[source]** (someone published it), **[seen]** (visible in a published photo)
or **[inferred]** (our reading, needs checking).

## Main board

- Marked `NeoDen Tech YY1`, `TY309 v1.4`, the same as in the published photo. **[ours]** The large chip's
  part number can't be read in our photo.
- STM32F407VET6, six LV8729 stepper drivers. [mdepx][mdepx]
- 3-pin SWD header marked `D C G` next to the MCU. **[seen]**
- Connectors: SensorL/R, Y Motor L/R, X, Z, Head1, Head2, Placement head, Down Looking Camera,
  Up Looking Camera, Display, Pump, Peel L/R, Vibrator, SD card, 24 V in. **[seen]**
- Display is on USART1 (PA9/PA10); the community firmware uses it at 115200 8N1. [mdepx][mdepx]
- No USB or Ethernet anywhere. [mdepx][mdepx]
- PD5 and PC10 can be USART2_TX and USART3_TX/UART4_TX. The Quis03 fork reuses them for the top and
  bottom camera lights, so they are probably the stock camera serial lines. **[inferred]**

Every part compared with both firmwares: [ELECTRONICS.md](ELECTRONICS.md). Full pin map: [`src/gpio.c` in the Quis03 fork][quis-gpio].

Every connector on our board, with wire colours: [CONNECTORS.md](CONNECTORS.md).

## 5 V supply

Read from the photos, **not measured**.

- `U8`, `L2`, `D1` look like a step-down converter from 24 V. `U9` is an AMS1117 in the published photo and
  probably makes 3.3 V from that converter's output. That makes about 5 V likely. **[inferred]**
- Sensor, camera and display sockets each have 5 positions and 4 wires: red at the top, position 2 empty,
  two signals, black at the bottom. The display's signals are grey, then white. **[ours]**
- Red is probably supply and black ground. **[inferred]**

## Our photos

- [Main board in the machine](images/yy1-1645-main-board.jpg)
- [Pi held against the opening](images/yy1-1645-pi-zero-fit.jpg)
- [Rear cover with the Pi](images/yy1-1645-cover-and-pi.jpg). This is an original **Pi Zero W**, not a Zero 2 W
- [Published main board photo](https://raw.githubusercontent.com/mdepx/neodenyy1/master/images/stepper_board.jpg), from [mdepx/neodenyy1][mdepx]

## Motion (from the community firmware)

| Axis | Range | Resolution |
|---|---|---|
| X | 0 to 364 mm | 160 steps/mm |
| Y | 0 to 368 mm, two motors on one timer | 160 steps/mm |
| Z | about +/-20.8 mm (28 mm at the nozzle holder), one cam shared by both nozzles | 12800 steps/rev |
| I, J (nozzles 1, 2) | +/-180 degrees, no home switch | 12800 steps/rev |

- Positive Z lowers nozzle 2, negative Z lowers nozzle 1. [setup]
- Left powered, the nozzle rotation drivers overheat the head. [setup]
- The fork's author saw Y lose steps above about 4000 mm/min. [setup]
- The two Y motors face each other and turn in opposite directions. In mdepx's step driver, setting up
  the second Y channel overwrites the first, so it may only ever have stepped the right motor.
  [haghighi2's fork](https://github.com/haghighi2/neodenyy1) found and fixed this. Check the left
  motor's direction before homing. The stock firmware steps both from PB9 and only uses PB6/PB7 to hold one side; see
  [STOCK_FIRMWARE.md](STOCK_FIRMWARE.md). Quis03 still has the old driver, which may explain its low Y limit. **[inferred]**
- The fork has no emergency stop: a move in progress cannot be interrupted. [setup]

## Cameras

- Each camera board has its own STM32H7, reads the sensor over DCMI, and sends results over low-speed
  serial. Both run the same firmware, and each drives its own small display. [mdepx][mdepx]
- The exposed camera pins cannot be remapped to USB. [mdepx][mdepx]
- Serial ports and protocol, worked out from the stock firmware: [STOCK_PROTOCOL.md](STOCK_PROTOCOL.md).
- The up-camera board is marked `TY305 1.2` (photo of SN 1645). Its processor is under a cover.
- **Not published anywhere we found:** exact H7 part, sensor, SWD pads, read-protection state, small-display model.

## Main display

- Identified as DWIN `DMG10600C070_03WTC` by a [forum user][forum]: 7 inch, 1024x600, T5L2 controller,
  DGUS II, capacitive touch (search-result summary; the datasheet itself was blocked).
- DGUS II frames start `5A A5`; `82` writes and `83` reads a variable; touch events arrive in the same
  form as a read reply (search-result summary). The stock firmware confirms this; see
  [STOCK_PROTOCOL.md](STOCK_PROTOCOL.md).
- **Unknown:** serial voltage level, supply voltage, whether NeoDen's screens can be copied off.

## Job file

The YY1 reads a CSV with a fixed preamble. Column list, order and quirks are documented by
[koupypavel/neoden_yy1_converter][conv], which matched a file that ran on a machine. Used in `yy1/jobfile.py`.

- Feeders 1-52 tape, 53-80 flexible, 81-99 bulk. [conv]
- Modes: 0 none, 1 camera, 2 vacuum, 3 camera + vacuum, 4 big-IC camera. [conv], citing the manual
- "Camera threshold" binarises the image, which fits the nRF9151 pad/glare failure. [manual][manual] p.18

## Photos worth looking at

- [Main board][p1], [up-camera mounting and stock cable][p2], [whole machine, opened up][p3]
- [Up-camera vision on an LQFP128][p4] (USB camera conversion, not the stock camera)

No photo of a stock camera board turned up.

## Sources that refused automated access

- NeoDen's own manual PDF (403). [ManualsLib][manual] has a readable copy.
- The DWIN datasheet mirror (bot check) and DWIN's protocol PDF (expired certificate).

Open these in a normal browser if you need them.

[mdepx]: https://github.com/mdepx/neodenyy1
[setup]: https://github.com/Quis03/neodenyy1/blob/master/SETUP.md
[quis-gpio]: https://github.com/Quis03/neodenyy1/blob/master/src/gpio.c
[forum]: https://groups.google.com/g/openpnp/c/LWsNKYySsMw
[conv]: https://github.com/koupypavel/neoden_yy1_converter/blob/main/docs/TECHNICAL.md
[manual]: https://www.manualslib.com/manual/2966670/Neoden-Yy1.html
[p1]: https://raw.githubusercontent.com/mdepx/neodenyy1/master/images/stepper_board.jpg
[p2]: https://raw.githubusercontent.com/mdepx/neodenyy1/master/images/bottom_camera_assembly.jpg
[p3]: https://raw.githubusercontent.com/mdepx/neodenyy1/master/images/neodenyy1.jpg
[p4]: https://raw.githubusercontent.com/mdepx/neodenyy1/master/images/lqfp_vision.gif
