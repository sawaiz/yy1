# Nozzle gauge

A small flat plate for measuring a YY1 nozzle without calipers. Its readings set the sizes of the [bigger printed holder](../../docs/NOZZLE_CHANGE.md#idea-a-printed-holder-with-more-places). It has been designed and checked on the computer, not printed yet.

![Nozzle gauge](../../docs/images/nozzle-gauge.png)

## Print it
- File: `nozzle-gauge.stl`, 124 x 51 x 4 mm
- PLA or PETG, 0.4 mm nozzle, **0.2 mm layers**, no supports, labels facing up
- Use the same material, printer and settings you plan to use for the holder. Printed slots come out slightly tight, and this way the readings already allow for that.
- Remove any flared edge from the first layer, or the slots will read too small.

## Use it
Use a loose nozzle, by hand, with the YY1 switched off. Don't fit the gauge to the machine.

| Part of the gauge | Try it on | Write down |
|---|---|---|
| **Slots** (4.2 to 6.0 mm) | The narrow neck that the stock holder grips | The smallest slot that slides on without force |
| **Tabs** (1.6 to 4.0 mm thick) | The gap that the holder's lip fits into | The thickest tab that goes in |
| **Holes** (6 to 13 mm) | The widest ring next to that gap | The smallest hole it passes through |

The plate itself is 1.6 mm thick. If the slots won't go into the gap at all, note that too. If a reading is off the end of a scale, say which end.

Try at least two different nozzles, including the CN400, in case they differ.

## Change it
The sizes are at the top of `make_steps.py`, which writes `gauge-steps.json` for [SolidCraft](https://pypi.org/project/solidcraft/). `nozzle-gauge.step` opens in other CAD programs.
