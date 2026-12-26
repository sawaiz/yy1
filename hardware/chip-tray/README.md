# Tray for the STM8

A plain block with six shallow pockets that holds 4 x 4 mm chips for picking, as slot 53. **Not printed yet.**

![Render of the tray](../../docs/images/chip-tray.jpg)

| | |
|---|---|
| Size | 96 x 15 x 20.4 mm |
| Pockets | Six, 4.4 mm square, 0.4 mm deep, 15 mm apart |
| Pin 1 | Next to the small round dimple, back left |
| Magnets | Four 5 x 3 mm discs, dropped in while the print pauses and printed over. 0.4 mm of plastic is left under them |
| Print file | [`chip-tray_0.4n_0.2mm_PETG_COREONE_55m.bgcode`](chip-tray_0.4n_0.2mm_PETG_COREONE_55m.bgcode): Core One, 0.4 mm HF nozzle, black PETG, ironed top surfaces, 55 min plus the pause, 14 g, no supports |
| Models | [STL](chip-tray.stl) · [STEP](chip-tray.step) |

![The tray cut open](../../docs/images/chip-tray-cut.jpg)

Cut lengthwise, close up, and across a magnet. Green is cut plastic, blue-grey is a cut magnet.

## Before you print

- **Hold a magnet to the bed of the YY1.** Photos can't show whether it is steel. If it doesn't stick, leave the magnets out and use thin double-sided tape.
- **Try a magnet in a caliper.** The pockets are 5.3 mm wide and 3.2 mm deep. A magnet thicker than 3.1 mm would be hit by the nozzle.

## The pause

The printer stops once the pockets are finished, at 3.6 mm.

1. Push each magnet right down with something that isn't steel. **None may stand above the plastic.**
2. Put a small drop of superglue under each and let it set, so the magnet can't jump up to the nozzle.
3. Keep neighbouring magnets the same way up, then resume. The bed is hot (85 °C); it goes down to 70 °C for the rest of the print. Ordinary N-grade magnets are rated to 80 °C.

Ironing covers the pocket floors and the top face. The print settings add it once more over the two layers under the magnets.

## Fitting

1. Stand the tray behind the board clamp, dimples at the back left. It must not slide.
2. Check the first and last pocket with the camera's crosshair.
3. Check the depth with a strip of paper. The chips sit about 0.5 mm above the board by calculation, but the bed height is only known to about 1 mm.
