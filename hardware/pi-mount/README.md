# Pi mount

Holds a Raspberry Pi Zero W on the YY1's main board (`TY309 v1.4`), wired to the debug holes `D C G`. It is **one printed block, held and lined up by one of the board's own screws**. It fits from the front with the board left in the machine. **Printed, not fitted yet.**

![Assembled](../../docs/images/pi-mount-fit.jpg)
![Parts](../../docs/images/pi-mount-parts.jpg)

## You need
- `pi-mount.stl`, printed in PETG as below
- 2 resistors, 1/4 W: **100 Ω for `C`**, 100 Ω or 1 kΩ for `D` ([why](../../docs/REAL_TESTS.md#pi-on-the-debug-pads-26-december-2026))
- 2 screws, **M2.5 x 8 or 10 mm**, and 2 plain M2.5 nuts (5 mm across flats, 2 mm thick; not lock nuts)
- Hook-up wire, 22 to 26 AWG, and thin heat-shrink
- 1 screw for the board: the same thread as the one you take out (probably M3), but 3 mm longer, or 3.5 mm with a washer
- A small piece of **thin** double-sided tape, 0.2 mm or less. Not VHB foam, which would tilt the block

## Print it
![The finished print, and the pause with both nuts in](../../docs/images/pi-mount-print.jpg)

Left: the finished print. Right: how it should look at the pause.

**Ready to print:** upload `pi-mount_0.4n_0.2mm_PETG_COREONE_27m.bgcode` with PrusaLink or a USB stick. It is for a Prusa Core One with the high-flow (HF) 0.4 mm nozzle, no MMU, and generic PETG. It takes about 27 minutes plus the pause, uses 8.3 g, and already has the pause, 4 perimeters and 40% infill. PETG can bond too hard to a smooth sheet, so use a satin or textured one.

1. The printer stops by itself with 11.2 mm printed. Press a nut flat into each six-sided pocket.
2. Each nut must sit **below** the plastic around it, or the nozzle will hit it. If one doesn't, take it out and stop the print.
3. Resume. The next layers seal the nuts in.

**Slicing it yourself:** open the STL as it is, flat side down. Use `0.20mm STRUCTURAL`, 4 perimeters, 40% infill, no supports. After slicing, drag the layer slider to **11.4 mm**, right-click its `+` and choose **Add pause print**. For other layer heights, pause at the first layer above 11.2 mm.

Try a nut in the pocket before you commit: they are 5.25 mm across, set by `NUT` in `make_steps.py`.

## Wiring
![Wiring](../../docs/images/pi-debug-wiring.svg)

| YY1 hole | Pi pin | Through |
|---|---|---|
| `D` | 18 (GPIO24) | 100 Ω or 1 kΩ, standing in the hole |
| `C` | 16 (GPIO23) | 100 Ω, standing in the hole |
| `G` | 14 (ground) | Plain wire |

## Fit it
**Switch off, unplug the 24 V supply and the Debug Probe, and wait for `L-VCC` to go out.** The large solder joints beside the left end are the 24 V input.

1. On the bench, solder three wires about 90 mm long to Pi pins 18, 16 and 14, coming out underneath.
2. If a header is already soldered into `D C G`, stop: these steps need empty holes.
3. Stand a resistor in `D` and another in `C`, with the bodies about 3 mm above the board, and a short insulated wire in `G`. Solder from the front.
4. Take out the board screw just below the `ESD` sign, between the `Vibrator` and `PeelR` plugs. Keep it. The other three still hold the board.
5. Lay the block in place, with its tab over that hole and the tab's end level with the board's bottom edge. It must sit flat and touch no part. If it doesn't, stop and send a photo.
6. Put thin tape under the large foot, so the block can't turn, and fit the longer screw. Stop when snug: check that it clamps the block and doesn't bottom out.
7. Join the three wires to the resistor tops and the `G` wire. Cover every joint with heat-shrink: the holes are only 2.54 mm apart.
8. Check with a meter from the Pi's pins: your resistors' value from 18 to `D` and from 16 to `C`, near zero from 14 to `G`, and no short between any two.
9. Screw the Pi on, with the wires lying under it. Stop when snug.

![Where it sits](../../docs/images/pi-mount-board-fit.jpg)

Green: where the block touches the board. White: the board's screw. Blue: the Pi. The photo is of another YY1 with the same board version ([mdepx](https://github.com/mdepx/neodenyy1)).

## Wi-Fi
**If the rear cover is plastic, the Pi's own antenna should work inside the case.** If it is metal, expect a weak signal with it closed. To tell them apart, use a multimeter on bare spots, such as inside a screw hole: metal beeps. A magnet only finds steel, not aluminium.

Either way, run the Pi in place and compare `iw dev wlan0 link` with the cover off and on. Better than about -65 dBm with it on is comfortable. If it is worse than about -75 dBm, use a USB Wi-Fi adapter on a short cable, run out where the air tubes leave.

Nothing is printed within 10 mm below the antenna, which is on the lower edge between the HDMI and USB sockets. Keep cables off it.

## Power
**For now, use the Pi's own power USB socket.** For later, the best 5 V point looks like the red and black wires of the `Display` cable (`P10`), to Pi pins 4 and 6. It is labelled 5 V but hasn't been measured, so do the [load test](../../docs/BRINGUP.md) first. **Never connect USB power and the internal 5 V at the same time.**

## What was checked
- In CAD, nothing collides: the mount, a [Zero W](../reference/README.md), the [YY1 board](../reference/README.md), a USB power plug, the screw head with a washer, two 10 mm Pi screws, space for the resistors, and 1.2 mm of solder under the HDMI and power sockets. See `pi-mount-assembly.step`.
- PrusaSlicer 3.0 beta, Core One 0.4 HF, Generic PETG: no supports, and the only open span is the one over the nuts. The finished `.bgcode` was decoded again: one pause, between the 11.2 and 11.4 mm layers. `../add_previews.py` added its pictures without changing the G-code.
- The screw holes are closed at the bottom, so a 10 mm screw can't reach the 24 V joints under that end.
- Two 2.5 mm resistor bodies side by side have only 0.04 mm between them. Touching bodies are fine, touching leads are not.
- The position on the board comes from a photo, so allow about 0.5 mm. The slot in the tab takes up some of that, and step 5 is what proves it.
- The top of the Pi ends up about 20 mm above the board. Our 3D model puts the rear cover about 59 mm above it.

Sizes are at the top of `make_steps.py`, which writes the build steps for [SolidCraft](https://pypi.org/project/solidcraft/).
