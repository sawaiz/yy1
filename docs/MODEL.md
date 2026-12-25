# 3D model of the YY1

Files in `model/`: `viewer.html` (offline viewer), `yy1.glb` and `yy1.blend` (model), `yy1_model.py` (source, with
every dimension), `cameras.json` (solved photo positions).

Axes, in mm: x right seen from the front, y towards the back, z up. Zero is the centre of the machine, 8 mm behind
the front panel, on top of the bed. This is **not** the firmware's coordinate system.

## Method

1. **By hand:** automatic matching (COLMAP) couldn't join the outside photos on their own, so matching points were
   marked in six of them, and camera positions and dimensions were solved together.
2. **From video:** a 35-second walk-round gave 208 sharp frames. COLMAP joined 87 into one scene covering the bed,
   feeders, head and right rail. All 11 machine photos tried then joined it, including five not used in step 1. That scene was
   used to check the model and correct its weak parts.

**No Gaussian splat was made.** The frames of the side bays, underside and front are too blurred, dark or plain to join the
scene, so a splat would only cover the bed from one side.

| Left side: open reel bay | Rear |
|---|---|
| ![Side of the model](images/render-side.jpg) | ![Rear of the model](images/render-rear.jpg) |

**Scale rests on one assumption:** the Y rail bolts are 40 mm apart, as on a standard MGN15 rail. Measure this to confirm.

## Checks

**Against the video scene:** 4,182 well-measured points on the machine, compared with the nearest model surface.

| Area | Before | After corrections |
|---|---|---|
| All points, median | 3.3 mm | **3.0 mm** |
| Points within 10 mm | 89 % | **93 %** |
| Reel racks | 7.8 mm | 3.5 mm |
| Rails, motors, belts | 6.6 mm | 3.6 mm |
| Feeders | 3.7 mm | 3.7 mm |
| Head | 2.4 mm | 2.4 mm |
| Trays and board | 2.0 mm | 2.0 mm |
| Frame (only about 30 to 50 points) | 13.2 mm | 10.7 mm |

The scene was lined up with the model using its marked points, so this checks shape, not scale. The corrected parts were
fitted to these same points, so their "after" figures aren't independent. The scene itself bends slightly: the right side
reads about 7 mm high compared with the left.

Corrected from the video: the sides are open bays with a reel rod each, not closed panels; the rear right motor sits on top
of the bed, about 37 mm further forward; the tape guides, hose and X belt moved to where they were seen.

**Against known sizes and a held-back photo** (from step 1):

| Check | Model | Expected |
|---|---|---|
| X rail bolt spacing | 59.9 mm | 60 mm is a standard pitch |
| Width across the reel plates | 640 mm | 643 mm published |
| Front of the screen to the back of the bed | about 555 mm | 554 mm published |
| Bed top to top of frame | about 362 mm | 601 mm published in total. Fits if the feet sit about 239 mm below the bed |
| Main screen glass | 165 x 100 mm | Plausible for a 7 inch panel |

Photo 16 (`right-rear`) was not used in the solve. Placed by its rail bolts alone, five other points landed
1.5 to 3.2 mm from their predicted positions. A sixth, the rear right motor, was 12 mm off; the video has since corrected it.

Good enough for layout, covers, mounts and the loading page. **Not good enough for pick positions**, which need
measuring on the machine.

## Weak or missing

- Estimates: feet, reel bay walls and rails, back panel, open lid, rear left motor (mirrored from the right), inside of the head, electronics position. The one reel shown is an example
- Head photos `head-front` and `head-top` are only loosely placed
- Not modelled: pump, power supply, wiring, underside, inside of the feeders, rounded edges

## Photos still needed

Use the 1x lens, not 0.5x or 2x, in even light with the lid open. Don't move the head or trays during a set.

1. **Second walk-round:** move slowly, about a minute per loop, with room lights on. Cover what the first video missed: both
   side bays, the back, the front panel and the lid. Keep part of the bed or a rail in view when moving to a new side,
   so the sides join up. Photos every hand's width work even better.
2. **Straight on:** front, back, left, right and top, from 2 m or more.
3. **Back panel:** cover off, with the whole panel in frame.
4. **Head:** from the front, both sides and below, with a ruler beside the nozzles.
5. **Up-camera:** straight down with a ruler, then both sides of its circuit board.
6. **Main board:** both sides with a ruler, once it's out.
7. **Display:** the back, with its label and any SD slot.

Put a sheet of printed A4 (297 x 210 mm) flat on the bed in the walk-round for an independent scale.

## Measure with calipers

Y rail bolt spacing, bed width, height from the table to the bed, and nozzle to nozzle distance.
