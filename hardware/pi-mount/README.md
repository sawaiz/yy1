# Pi mount

Holds a Raspberry Pi Zero W on the YY1's main board (`TY309 v1.4`), wired to the debug holes `D C G`. Everything is done from the front, with the board left in the machine. Designed and checked on the computer. **Not printed or fitted yet.**

![Assembled](../../docs/images/pi-mount-fit.jpg)

| Part | What it does |
|---|---|
| `riser.stl` (green) | Taped to the board. Its slot slides over the two resistors, which puts it in the right place |
| `tray.stl` (white) | Holds the Pi and its wires. Two screws let it come off the riser |

![Parts](../../docs/images/pi-mount-exploded.jpg)

## You need
- Both parts in PLA, 0.2 mm layers, 3 walls, no supports. Print them as they open: the riser is upside down on purpose
- 2 resistors, 100 Ω, 1/4 W, up to 2.5 mm thick
- 2 screws, **M2.5 x 16 mm**. They cut their own thread, so stop when snug. Don't use longer ones
- Hook-up wire, 22 to 26 AWG, up to 1.6 mm across the insulation, plus thin heat-shrink
- VHB tape about 1.1 mm thick, and a small cable tie, 2.5 mm wide

## Wiring
![Wiring](../../docs/images/pi-debug-wiring.svg)

| YY1 hole | Pi pin | Through |
|---|---|---|
| `D` | 18 (GPIO24) | 100 Ω, standing in the hole |
| `C` | 16 (GPIO23) | 100 Ω, standing in the hole |
| `G` | 14 (ground) | Plain wire |

These pins were chosen so the wires run side by side without crossing.

## On the bench
1. Set the Pi on the tray's two pegs to check the fit, then lift it off.
2. Cut three wires about 90 mm long. Press them into the slots `D18`, `C16` and `G14`, and up through the small comb.
3. Lower the Pi so the wires come up through pins 18, 16 and 14. Solder on top and trim.
4. Pull the cable tie snug around the wires, at the notch.

## In the machine
**Switch off, unplug the 24 V supply and the Debug Probe, and wait for `L-VCC` to go out.** The four large solder joints near the left end are the 24 V input.

1. If a header is already soldered into `D C G`, stop: these steps need empty holes.
2. Stand a resistor in `D` and another in `C`, with the bodies about 3 mm above the board. Put an insulated wire about 20 mm long in `G`. Solder from the front.
3. Check with a meter: about 100 Ω from the top of each resistor to its own joint, and no short between any two of `D`, `C` and `G`.
4. Lower the riser over the resistors **without tape**. The green areas below must sit flat and touch no part. If they don't, stop and send a photo.
5. Clean the board there with isopropyl alcohol and let it dry. Put tape on the feet, lower the riser again, and press for 30 seconds. Two strips on the large foot are enough, and easier to remove than covering it all.
6. Screw the Pi and tray on.
7. Slide heat-shrink onto the wires, join `D`, `C` and `G` to the tops in the slot, and cover each joint. The bare ends are only 2.54 mm apart.
8. Repeat the check in step 3 from the Pi's pins.

![Where it sits](../../docs/images/pi-mount-board-fit.jpg)

Green: taped feet. Orange: screw posts, which stay 3.5 mm above the board, and the collar around the resistors. Blue: the Pi. The photo is of another YY1 with the same board version ([mdepx](https://github.com/mdepx/neodenyy1)).

## Power
**For now, use the Pi's own `POWER` USB socket.**

The tray also has slots for 5 V (pin 4) and ground (pin 6), for later. The best place to take it from is the red and black wires of the `Display` cable (`P10`), joined into the cable so nothing is soldered to the board. It is labelled 5 V but hasn't been measured, and the screen uses about 0.5 A of it. First do the [load test](../../docs/BRINGUP.md).

**Never connect USB power and the internal 5 V at the same time.** One supply would feed the other.

## Good to know
- The top of the Pi's connectors ends up about 25 mm above the board. Our 3D model puts the rear cover about 59 mm above it, so it should close. Check before fitting the screws of the cover.
- PLA softens at about 60 °C. The mount stays off the motor driver chips, but feel it after the first long run. Use PETG if it gets warm.
- Positions come from a photo, scaled from known part sizes, so allow for about 0.5 mm of error. The dry fit in step 4 is what proves them.
- To take the riser off, cut the tape with fishing line. Don't lever against the board.

## Change it
The sizes are at the top of `make_steps.py`, which writes the build steps for [SolidCraft](https://pypi.org/project/solidcraft/). The `.step` files open in other CAD programs.
