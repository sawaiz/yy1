# 3D model of the YY1

Files in `model/`: `viewer.html` (offline viewer), `yy1.glb` and `yy1.blend` (model), `yy1_model.py` (source, with
every dimension), `cameras.json` (solved photo positions).

Axes, in mm: x right seen from the front, y towards the back, z up. Zero is the centre of the machine, 8 mm behind
the front panel, on top of the bed. The firmware's coordinates are
shifted: **model x = machine X - 155.1, model y = machine Y + 12.3, model z = 40 - nozzle depth.**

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

![Back panel with the cover off](images/render-back-panel.jpg)

**Scale:** set by assuming the Y rail bolts are 40 mm apart (standard MGN15). The rear video, scaled separately from the
back panel's width in this model, gives 59.2 to 59.9 mm between X rail bolts, where 60 mm is standard. A caliper check is still worth doing.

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

**Against the rear video:** all 108 frames joined into a second scene, placed using hand-marked corners of the back panel.
4,551 points at the rear, compared with the nearest model surface:

| Area | Before | After corrections |
|---|---|---|
| All rear points, median | 21.1 mm | **1.8 mm** |
| Within 10 mm | 29 % | **85 %** |
| Inside the back opening, median | 25.0 mm | 1.6 mm |
| Outside it, median | 9.3 mm | 4.1 mm |

Again, the parts were fitted to these points, so this shows the model now matches the video, not independent accuracy.
Corrected: size of the back opening, position of the main board, rear reel plates and clamps, panel outline, frame posts.
Added: pump, step-down converter, vacuum tubes, hose bracket, nameplate, side plate with SD slot, switch and 24 V jack.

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

Good enough for layout, covers, mounts and the loading page. Pick positions come from the machine instead, see next.

## Lined up with the real machine

31 December 2026. The cameras and the homed axes measure to about 0.1 mm, so the model now takes its positions from them. They are in
[`measured.json`](../model/measured.json); the step-through guide reads the same file. First, a check of the photo model, with one shift for everything:

| Place | Photos | Machine | Difference |
|---|---|---|---|
| Up-camera, x | -160.5 | -161.2 | 0.7 mm |
| Middle between the slot banks, x | 0.0 | 0.7 | 0.7 mm |
| Up-camera, y | 209.7 | 207.7 | 2.0 mm |
| Front edge of the board, y | 91.7 | 90.5 | 1.2 mm |
| Slots 1 to 13, y | 107.5 | 110.1 | 2.7 mm |
| Slots 30 to 39, y | 130.5 | 131.1 | 0.6 mm |

So the photo model was right to 2.7 mm at these places. `python3 model/fit_machine.py` repeats this. Then these parts were moved to where the machine says they are:

- **Slots, up-camera and board carrier.** The carrier is now the 70 x 70 mm one with its four marks.
- **The nRF9151 tray:** six pockets 15 mm apart, with a chip in the first. The chip's top is 1.4 mm above the board. What the tray stands on was not measured.
- **Nozzles and needle:** spacing from the machine's setup.
- **Heights:** a raised nozzle ends 40 mm above the bed, and the board's top is 20 mm above it, which is where the nozzle touches at depth 20.0.
- **Reach:** the yellow frame is where the down-camera's crosshair can go, 364 x 368 mm. The head homes in the back left corner, **the only place where the X switch closes**.

| ![Bed](images/render-bed.jpg) | ![From above, with the reach](images/render-top.jpg) |
|---|---|

Only slots 13 and 34 were checked with the crosshair; the others are NeoDen's stored places moved by the same correction. The waste box and nozzle station were
not measured. The up-camera's LEDs and housing were also corrected from photos.

## From the close-up photos of 26 December

- **Nozzle station** rebuilt: three forked places with two lips each. Scaled by the 30 and 17.5 mm place spacing in NeoDen's firmware; about 1 mm, heights 1.5 mm.

| ![Nozzle station](images/yy1-1645-nozzle-station-right.jpg) | ![Nozzles](images/yy1-1645-nozzles.jpg) |
|---|---|

## Tape feeder and film peeler

One slot, its tape and the peeler are modelled in detail, with moving joints, in [hardware/reference/tape-feeder](../hardware/reference/tape-feeder/README.md).

## Weak or missing

- Estimates: feet, reel bay walls and rails, open lid, rear left motor (mirrored from the right), inside of the head, exact places of the SD slot, switch and jack. The one reel shown is an example
- Head photos `head-front` and `head-top` are only loosely placed
- Not modelled: wiring, underside, inside of the feeders, rounded edges

## Photos still needed

The detailed list, with what each photo settles, is in [PARTS.md](PARTS.md#photos-needed).
