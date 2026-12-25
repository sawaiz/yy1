# Tests on the real machine

SN 1645, 25 December 2026. Our firmware ran **from RAM** through the Debug Probe; nothing was flashed on any board.
A reset brings the stock firmware back, which then homes the machine by itself. Tools: [tools/bench](../tools/bench/).

## Main-board firmware 0.3

- Starts, finds the 16 MHz crystal, runs at 168 MHz. One board second is one real second.
- Each motor moves the right way, checked against its own switch in 0.5 mm steps. Moving one side of the gantry
  drags the other, so a single motor can also trip the far switch.
- `G28` homed the machine in 14 s, twice, without a fault. Straight moves up to 368 mm at 3000 mm/min worked.
- **Not tried:** the serial line to the Pi (commands went through memory), stop during a real move, vacuum, needle,
  peelers, repeatability, shaping, or a real pick and place.

## Up-camera

| Finding | Detail |
|---|---|
| Answer time | 185 to 235 ms. Silence when nothing is bright enough |
| Lost command | Exposure sent 20 ms after a view change was ignored. With 200 ms it worked. Nothing is acknowledged |
| Field of view, wide | About 17 mm in X and 13.7 mm in Y |
| Position steps | 50 counts when square on, 0.036 mm wide or 0.018 mm close |
| Empty view | A small reflection at thresholds up to 95. Nothing at 100 or above, over many looks |
| Direction | Moving the head +X or +Y moves the picture +X or +Y, as the stock code implies |
| Exact scale | Not proven: that needs a held part of known size |

### The glare beside nozzle 2

With **nozzle 2** over the camera, and nothing held, a bright strip starts 6.6 mm to its right and runs out of view.
It shows at 105, 140 and 200. It follows the head but not the nozzle's rotation, so it is a reflection on the head, not
in the camera well. It moves about 0.8 mm per mm of head travel, so it probably sits higher than the part.

With **nozzle 1** there was nothing at 60 or above.

An nRF9151 on nozzle 2 reaches 5.5 to 6 mm to the right, almost touching the strip. An outline that joins both is too
large and off centre, which fits the Mode 4 trouble, but it has **not been seen with a part held**. At threshold 60 the
empty nozzle 2 even gave 12.5 x 11.4 mm, close to the real part. That is why vacuum is checked as well as size.

To try, easiest first:
1. Pick the nRF9151 with **nozzle 1** (CN400 on head 1, `Head` 1 in the job file).
2. Matte black tape on whatever is shiny 7 mm or more to the right of nozzle 2, clear of moving parts.

## Can the boards be updated through the main board?

**Touchscreen: probably, not proven.** It answered DGUS II commands: versions `65 22`, page 2, scratch memory written,
read back and restored. Its flash interface also works for reading 4 words of its user storage (command at `0x0008`).
Screen files use another command, `0x00AA`, known from memory only. It was not tried: it overwrites NeoDen's screens
and there is no copy. Needed first: the original `DWIN_SET` files or a spare display.

**Cameras: no known way.** The stock main board never sends an update command. Unknown commands were not tried,
because one could erase a camera that has no backup. The way in is the camera board's programming pads.

## Stock positions in our coordinates

Stock X minus 3.0 and stock Y plus 2.0 should give ours, from where both zero on the switches. Check before relying on it.

| | Stock | Ours |
|---|---|---|
| Nozzle 1 over up-camera | 32.375, 194.700 | 29.375, 196.700 |
| Nozzle 2 over up-camera | 11.400, 194.663 | 8.400, 196.663 |
