# Getting whole images from the up-camera

**Two ways: copy the picture on its way to the small screen, or write new camera firmware.** The main board never receives a picture, only
positions, and none of the commands it sends asks for one. A hidden command in the camera cannot be ruled out until
its firmware has been read.

## The board

From photos of SN 1645: marked `NeoDen TY305 1.2`. The processor is under a black `CAMERA` cover. `P1` (red, white,
green, black) appears to go to the main board; `P2` (red, white, green, grey, brown, black) goes to the camera's
own screen (see below). `G` is ground on both. **No programming pads are visible**, so they are under the cover or on the far side.
The community reports an STM32H7. Both cameras send `camera start successfull` when powered.

## Copying the picture from the screen cable (try this first)

The back of the camera screens is labelled `3.3V SDA DC SCL RES GND` for each screen: a write-only SPI bus. The live
picture, the black and white view and the result text all go over it. A small board could listen to `SDA`, `DC` and `SCL`
and rebuild what the screen shows, **without changing the camera's firmware**.

- An RP2040 or RP2350 suits this: its PIO can follow a fast clock, and it can hold a 320 x 240 picture. A Pi Zero W cannot
  listen that fast by itself; it would take finished pictures from the RP2040 over USB.
- **Not known yet:** the clock speed, the screen's size and controller. Measure `SCL` first. Above roughly 30 MHz an
  RP2040 gets difficult.
- The picture is what the screen shows: smaller than the sensor's, with lines drawn over it.
- Listen only, with short wires and a shared ground, and never drive these lines.

## Time to send one picture with new firmware

| Picture | 115200 baud (now) | 921600 | 2.6 Mbaud |
|---|---|---|---|
| 640 x 480 grey | 27 s | 3.3 s | 1.2 s |
| 320 x 240 grey | 6.7 s | 0.8 s | 0.3 s |
| 640 x 480 black and white | 3.3 s | 0.4 s | 0.15 s |

The sensor's real size is unknown. The faster speeds are what the main board's chip can do; the cable is untested.
Raw pictures need no compression, so that is the simplest start.

## Design

- Keep every stock command and answer the same, so the stock main board would still work.
- Add new commands: get status, take a picture, send part of it. Each answer has a length, a number and a checksum, and
  a lost piece is asked for again.
- **Never send a picture unasked:** the stock main board would take the first 10 bytes as a measurement.
- Fetch pictures only when a part fails or looks doubtful. The part stays on the nozzle, over the camera.
- The main board passes pieces to the Pi over the debug pads; it does not need to hold a whole picture.
- The Pi can then find the nRF9151 from its pads, and store the picture with the reason for the decision.

## Steps

1. Photograph the whole board, then under the cover, without disturbing the lens or its green sealing.
2. Find the programming pads. Read the lock state with the Debug Probe. **Change nothing.**
3. **Unlocked:** save two matching copies, then study them. New firmware can be developed with a way back.
4. **Locked:** stop. Unlocking erases NeoDen's firmware for good, and all of its measuring would have to be rewritten
   before the camera is useful again. A spare board is the better route then.

Try the new camera checks first (see [REAL_TESTS.md](REAL_TESTS.md)). They need no camera
changes and may be enough for the nRF9151.
