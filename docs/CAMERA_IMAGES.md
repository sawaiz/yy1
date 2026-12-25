# Getting whole images from the up-camera

**Possible, but only with new firmware on the camera board.** The main board never receives a picture, only
positions, and none of the commands it sends asks for one. A hidden command in the camera cannot be ruled out until
its firmware has been read.

## The board

From photos of SN 1645: marked `NeoDen TY305 1.2`. The processor is under a black `CAMERA` cover. `P1` (red, white,
green, black) appears to go to the main board; `P2` (red, white, green, grey, brown, black) probably goes to the camera's
own display. `G` is ground on both. **No programming pads are visible**, so they are under the cover or on the far side.
The community reports an STM32H7. Both cameras send `camera start successfull` when powered.

## Time to send one picture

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

Try the size check and several thresholds first (see [STOCK_PROTOCOL.md](STOCK_PROTOCOL.md)). They need no camera
changes and may be enough for the nRF9151.
