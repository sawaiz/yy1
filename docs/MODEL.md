# 3D model of the YY1

Files in `model/`: `viewer.html` (offline viewer), `yy1.glb` and `yy1.blend` (model), `yy1_model.py` (source, with
every dimension), `cameras.json` (solved photo positions).

Axes, in mm: x right seen from the front, y towards the back, z up. Zero is the centre of the machine, 8 mm behind
the front panel, on top of the bed. This is **not** the firmware's coordinate system.

## Method

Automatic matching (COLMAP) aligned the five board photos but not the outside ones, which share too few
features. A Gaussian splat needs that alignment first, so none was made. Instead, matching points were marked by
hand in six photos, and camera positions and dimensions were solved together.

**Scale rests on one assumption:** the Y rail bolts are 40 mm apart, as on a standard MGN15 rail. Measure this to confirm.

## Checks

| Check | Model | Expected |
|---|---|---|
| X rail bolt spacing | 59.9 mm | 60 mm is a standard pitch |
| Width across the reel plates | 640 mm | 643 mm published |
| Front of the screen to the back of the bed | about 555 mm | 554 mm published |
| Bed top to top of frame | about 362 mm | 601 mm published in total. Fits if the feet sit about 239 mm below the bed |
| Main screen glass | 165 x 100 mm | Plausible for a 7 inch panel |

Photo 16 (`right-rear`) was not used in the solve. Placed by its rail bolts alone, five other points landed
1.5 to 3.2 mm from their predicted positions. A sixth, the rear right motor, was 12 mm off; it is marked as an estimate.

Good enough for layout, covers, mounts and the loading page. **Not good enough for pick positions**, which need
measuring on the machine.

## Weak or missing

- Estimates: feet, side and back panels, open lid, reel wheels, rear motors, inside of the head, electronics position
- Head photos `head-front` and `head-top` are only loosely placed
- Not modelled: pump, power supply, wiring, underside, inside of the feeders, rounded edges

## Photos still needed

Use the 1x lens, not 0.5x or 2x, in even light with the lid open. Don't move the head or trays during a set.

1. **Walk-round:** 40 to 60 photos in two loops, one at bed height and one looking down at about 45 degrees. Move
   a hand's width between shots so each overlaps the last by about 70 %. This is what a splat needs.
2. **Straight on:** front, back, left, right and top, from 2 m or more.
3. **Back panel:** cover off, with the whole panel in frame.
4. **Head:** from the front, both sides and below, with a ruler beside the nozzles.
5. **Up-camera:** straight down with a ruler, then both sides of its circuit board.
6. **Main board:** both sides with a ruler, once it's out.
7. **Display:** the back, with its label and any SD slot.

Put a sheet of printed A4 (297 x 210 mm) flat on the bed in the walk-round for an independent scale.

## Measure with calipers

Y rail bolt spacing, bed width, height from the table to the bed, and nozzle to nozzle distance.
