# First board: HALO-90 0v6

**Status:** the whole board ran on the simulated machine. On the real one the marks and pads were found, one LED was picked from tape, and a
big chip was picked, checked and put back many times ([tests](REAL_TESTS.md)). Nothing has been placed on a board yet, so each step below proves one
thing before the next depends on it.
Keep a hand near the power switch whenever the machine is armed.

**In 3D, step by step:** open the YY1's web page and press *First board: step by step in 3D*, or open `yy1/guide.html` from this repository.

| ![Carrier](images/halo-90-0v6-carrier-front.jpg) | ![Stencil and board](images/halo-90-0v6-stencil.jpg) | ![Board close up](images/halo-90-0v6-front-close.jpg) |
|---|---|---|

## Which version it is

openKolibri/halo-90, commit `a6b5b95` ("New mic and switch 0v6"). Its back says "sawaiz 2026-01 / HALO-90 0v6". Laid over photos, the design's
pads fit the board within about 0.06 mm (median), and 238 of 242 paste pads were matched to openings in the stencil.
**The git tag `v0.6` is a different board** (0v7). The commit is two weeks younger than the order, so the match rests on the photos.

The square carrier, its V-cuts and marks are not in the design. About 70 x 70 mm; the board is 0.8 mm thick.

## A. Finish the setup

1. Disarmed, enter the board size on the touchscreen under Machine, Setup. Measure the carrier; expect about 70 x 70.
2. Arm and home. Check two slots with the camera (13 and 34) in step 5 of the web page, Check, as in [PI_SETUP.md](PI_SETUP.md#4-install-the-control-service).

## B. Prove the basics, no paste

3. **Depth.** Fix the carrier in the holder, ring tab away from you. Fit a CN040 on nozzle 1. Over bare carrier, with a strip of paper under it, lower
   nozzle 1 by 1 mm steps, then 0.1 mm from about Z -18. Stop when the paper just grips. The setup expects about Z -20. More than 0.3 mm away: stop and correct
   the depth first. Raise the nozzle before moving sideways.
4. **Vacuum.** Pump on, then vacuum 1. A part held to the nozzle should stay, and drop when vacuum is off.
5. **Marks.** Raise both nozzles. Jog the crosshair onto the test pads TX, SWIM and GND, and the marks lower left (FID1), upper right (FID2) and
   lower right (FID3). Write down X and Y from the Move page each time. Don't touch the board in between. Then, with your own numbers:

       python tools/setup/carrier.py --pad TX X Y --pad SWIM X Y --pad GND X Y \
           --mark FID1 X Y --mark FID2 X Y --mark FID3 X Y --only R1,R2,R3 -o test.csv

   It refuses readings that don't fit. The marks sit in the same place on every carrier of this order, so once is enough.

| Test pad | Where, seen from the front with the tab away from you |
|---|---|
| TX | Left edge of the inner circle, the upper of the two round pads |
| SWIM | Right edge, the lower of the two |
| GND | Bottom right, below U2's right side |

## Loading the tapes

Step 2, Load, lists what still has to go in, suggests a free slot that takes the tape, and shows how to fit it.

- **Slot 13 holds KT-0603R red 0603 LEDs. This board needs 0402 LEDs**, so slot 13 is for practice only.
- **The needle pulls each tape by its own spacing**, so no parts are skipped. The three 0402 LED reels have parts 4 mm apart; the 10k, 100 nF and 1 µF tapes have them 2 mm apart. Load 90 LEDs plus spares.
- The STM8 comes on a tray: use the [printed one](../hardware/chip-tray/README.md) as slot 53.

## C. Three resistors on sticky tape

6. Cover the pads of a spare board with thin double-sided tape, but not the marks. Load 10k 0402 in one slot. Add `test.csv` in step 1, Choose: nozzle 1, camera and vacuum.
7. Start. It finds the marks, then feeds, picks, looks and places R1 to R3. Watch the needle: it must go into the sprocket hole, not onto a part.
8. All three straight and on their pads within about 0.1 mm? If they are all off the same way, correct that before going on.

## D. One of each, still on tape

9. Make the file again without `--only`, leave out everything but the capacitors and LEDs, and stop after a few LEDs.
10. **LED direction: the cathode faces the centre**, as the printed arrows show. The names in this version's schematic say the opposite; 1v0 corrected them.
    How the reel holds the LED is unknown, so check the first one under magnification. If it is reversed, change the slot's angle by 180.

## E. The real board

11. Stencil 0.12 mm. In the photo it lies face down (the pattern is mirrored). Turn it so that it matches the board, and check it against the pads before pasting.
12. Order: small parts first (R, C, 90 LEDs), then U2 and U1.
13. **U1:** pin 1 points right, towards R3, with the tab away from you. An earlier HALO-90 order had this chip a quarter turn off. Run it on tape first.
14. By hand: MK1, S1, H1 and later BT1 on the back. **Never pick MK1 by its middle:** the 0.5 mm sound hole is on top, and vacuum can destroy it.
15. Look over the whole board before reflow. Keep the battery holder off until after.

## Files

- `examples/halo-90-0v6/design.csv`: part positions from the ring's centre.
- `examples/halo-90-0v6/first-three.csv`: R1, R2 and R3 only, for the first try **on sticky tape**. Add it in step 1, Choose, check that
  10k is set to slot 1, then press **Make job**: until then the file isn't added.
- `examples/halo-90-0v6/kicad-positions.csv`: all 98 parts. Both files use the carrier's four outer marks, tied to the board through [191 pads](REAL_TESTS.md#the-boards-own-pads)
  seen on the real board. A job uses three of the marks and finds them again at every start. No part has been placed with them yet, so try the first three on tape.
- `examples/halo-90-0v6/practice.csv`: with marks **estimated from photos** to about 0.4 mm. For the simulator only. The real marks are now [measured](REAL_TESTS.md#board-marks-with-the-down-camera), but where the board sits between them is not.
- `tools/setup/carrier.py`: turns camera readings into the real file.
