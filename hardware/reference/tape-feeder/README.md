# Tape feeder and film peeler

A SolidCraft assembly of slot 13 with its neighbours: slot block, spring strip, tape with LEDs, cover film, peeler arms, spools, rods, Y rail, needle and nozzle.
It is for understanding and checking the mechanism, **not for making spare parts**.

![The real arm beside the model](../../../docs/images/tape-3d-arm-compared.jpg)

| File | What it does |
|---|---|
| `tape-feeder.step` | The assembly, for any CAD program |
| `make_steps.py` | Writes `tape-feeder-steps.json`, which SolidCraft builds |
| `test.py` | Checks fit and movement |
| `render.py` | Makes the pictures in [Loading](../../../docs/LOADING.md#in-3d) |

## What the checks show

- **Closed:** no parts overlap, with or without a film extender.
- **Opening:** the arm turns on the lower rod. Only its upper clip is in the way, from about 2 to 18 degrees: that is the click. From 25 to 105 degrees it
  is free, then it rests against the upper rod. It clears the Y rail, the belt and the arms beside it.
- **On the real machine:** an arm does open by pulling its curved top outwards (confirmed 26 December 2026). The angles above are from the model only.
- **The other way doesn't work:** turned the opposite way, the wheel is pushed into the spool and the arm into the upper rod.
- **Feeding:** the needle goes into a sprocket hole without touching anything else, and the tape moves one part (4 mm) each way. The used tape needs an
  open way out at the inner end of the slot, which the first version of the model lacked.
- **Film length:** 147 mm from the second window to the wheels, about 175 mm with a tail. That is what an extender saves.

These checks use rigid parts. They don't show how hard the arm clicks, how the film slips, or how strongly the spring strip presses.

## How sure the sizes are

- **Measured from [photos of spare parts beside a ruler](../../../docs/images/yy1-1645-peeler-parts-ruler.jpg), to about 0.3 to 0.5 mm:** the arm's outline, 15.6 mm between
  its clips, 15.6 mm toothed wheel, spool with 21.2 mm flanges.
- **From photos of the machine, less exact:** where the rods, rail and spool axle sit. A photo of the rack gave 14.3 mm between the rods; the ruler photos gave 15.5 to 16.1 mm, so 15.6 mm is used.
- **Guessed:** the arm's width, how tightly the clips grip, the spring strip's shape, and the inside of the spool. The size of the click therefore isn't a measurement.
