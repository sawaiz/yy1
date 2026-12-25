# Pi mount

Holds a Raspberry Pi Zero W on the YY1's main board (`TY309 v1.4`), wired to the debug holes `D C G`. It is **one printed block, two screws and tape**, fitted from the front with the board left in the machine. **Not printed or fitted yet.**

![Assembled](../../docs/images/pi-mount-fit.jpg)
![Parts](../../docs/images/pi-mount-parts.jpg)

## You need
- `pi-mount.stl` in PLA: 0.2 mm layers, 3 walls, no supports, flat side down as it opens
- 2 resistors, 100 Ω, 1/4 W
- 2 screws, **M2.5 x 8 mm**. They cut their own thread, so stop when snug
- Hook-up wire, 22 to 26 AWG, and thin heat-shrink
- VHB tape about 1.1 mm thick

## Wiring
![Wiring](../../docs/images/pi-debug-wiring.svg)

| YY1 hole | Pi pin | Through |
|---|---|---|
| `D` | 18 (GPIO24) | 100 Ω, standing in the hole |
| `C` | 16 (GPIO23) | 100 Ω, standing in the hole |
| `G` | 14 (ground) | Plain wire |

## Fit it
**Switch off, unplug the 24 V supply and the Debug Probe, and wait for `L-VCC` to go out.** The large solder joints beside the left end are the 24 V input.

1. On the bench, solder three wires about 90 mm long to Pi pins 18, 16 and 14, coming out underneath.
2. If a header is already soldered into `D C G`, stop: these steps need empty holes.
3. Stand a resistor in `D` and another in `C`, with the bodies about 3 mm above the board, and a short insulated wire in `G`. Solder from the front.
4. Lay the block on the board **without tape**, where the green areas are below. It must sit flat and touch no part. If it doesn't, stop and send a photo.
5. Clean those areas with isopropyl alcohol and let them dry. Tape the feet, place the block and press for 30 seconds. Two strips on the large foot are enough.
6. Join the three wires to the resistor tops and the `G` wire. Cover every joint with heat-shrink: the holes are only 2.54 mm apart.
7. Check with a meter from the Pi's pins: about 100 Ω from 18 to `D` and from 16 to `C`, near zero from 14 to `G`, and no short between any two.
8. Screw the Pi on, with the wires lying under it.

![Where it sits](../../docs/images/pi-mount-board-fit.jpg)

Green: taped feet. Blue: the Pi. The photo is of another YY1 with the same board version ([mdepx](https://github.com/mdepx/neodenyy1)).

## Wi-Fi
The Zero W's antenna is the small shape on the lower edge, between the HDMI and USB sockets.
- Nothing is printed within 8 mm below it. PLA and tape hardly affect Wi-Fi anyway.
- Route the USB power cable away from it, and keep all other wires off it.
- **Metal is what matters.** The YY1's board is about 13 mm behind the antenna, and the rear cover goes in front. If the cover is metal, it may block much of the signal.

**Test before fixing anything:** put the running Pi in place, close the cover, and compare `iw dev wlan0 link` with the cover off and on. Better than about -65 dBm with the cover on is comfortable. If it is worse than about -75 dBm, use a USB Wi-Fi adapter on a short extension outside the metal. That also avoids modifying the Pi.

## Power
**For now, use the Pi's own power USB socket.** For later, the best 5 V point looks like the red and black wires of the `Display` cable (`P10`), to Pi pins 4 and 6. It is labelled 5 V but hasn't been measured, so do the [load test](../../docs/BRINGUP.md) first. **Never connect USB power and the internal 5 V at the same time.**

## What was checked
- In CAD, the mount, a [Zero W model](../reference/README.md) and KiCad's resistor model don't collide. The mount also stays clear of 1.2 mm of solder under the HDMI and USB sockets. See `pi-mount-assembly.step`.
- Two 2.5 mm resistor bodies side by side have only 0.04 mm between them. Touching bodies are fine, touching leads are not.
- The position on the board comes from a photo, so allow about 0.5 mm. Step 4 is what proves it.
- The top of the Pi ends up about 18 mm above the board. Our 3D model puts the rear cover about 59 mm above it.

PLA softens at about 60 °C. Feel the mount after the first long run, and print it in PETG if it gets warm. To remove it, cut the tape with fishing line. Don't lever against the board.

Sizes are at the top of `make_steps.py`, which writes the build steps for [SolidCraft](https://pypi.org/project/solidcraft/).
