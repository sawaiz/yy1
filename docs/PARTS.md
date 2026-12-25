# Parts matched to real products

Identified from photos and the rear video of SN 1645. Sizes are from the [3D model](MODEL.md), good to a few mm.
**Sure** = read from a label or marking. **Likely** = shape and size fit. **Guess** = looks similar only. Check the size or marking
before ordering anything.

## Electronics and air

| Part | What we see | Best match | How sure |
|---|---|---|---|
| Main display | Label `DMG10600C070_03WTCWM01` | DWIN DMG10600C070_03WTC, 7 inch, 1024 x 600. [Datasheet](https://evelta.com/content/datasheets/353-DMG10600C070_03WTC.pdf) | Sure (the `WM01` ending isn't explained) |
| Main board | `TY309 v1.4`, 134 x 85 mm from a measured 79.5 mm screw spacing | NeoDen's own | Sure |
| Step-down converter | Blue board, about 24 mm wide, blue trimmer, toroid, two `100 50V` capacitors, `IN- IN+ OUT- OUT+`. Feeds the pump motor | Common [XL4015-type 5 A module](https://protosupplies.com/product/xl4015-adjustable-dc-dc-step-down-module/), 54 x 23 mm | Likely |
| Vacuum pump | One white motor about 47 mm across, a teal head at each end 99 mm apart, two ports each, one left open | Double-headed diaphragm pump, one head per nozzle. Layout like [Kamoer's KVP15](https://www.directindustry.com/prod/kamoer-fluid-tech-shanghai-co-ltd/product-242598-2511619.html), but that one is black | Type likely, model a guess |
| Vacuum tube | Clear and soft, white elbow and barb fittings, cable tie | Silicone or PVC tube; size not measurable from the video | Type likely |
| Head hose | Clear sleeve holding tubes and head wires | Clear PVC hose, roughly 18 mm outside in the model | Guess |

The pump's voltage is unknown: it is set by the converter's trimmer. **Measure the output before replacing either, and don't turn the trimmer.**

## Motion

| Part | What we see | Best match | How sure |
|---|---|---|---|
| Y rails | Bolts taken as 40 mm apart | MGN15 | Likely |
| X rail | Bolts 59 to 60 mm apart | Several rail types use a 60 mm pitch; needs the rail width | Pitch likely, type open |
| Y motors | 42 mm square bodies | NEMA 17. Length, current and shaft unknown | Likely |
| Belts | Black, toothed, on a separate idler pulley at each end | GT2 or similar; pitch not readable | Guess |

## Mechanical

| Part | What we see | Best match | How sure |
|---|---|---|---|
| Reel axle clamps | Flanged round clamp with a split screw, bolts about 36 mm apart (left), 31 (right) | [SHF12 shaft support](https://cdn.shopify.com/s/files/1/0509/9690/4105/files/SHF_supports_technical_specification.pdf) has 36 mm | Guess |
| Panel screws | Button head, hex socket | Likely M4 or M5 button head | Type likely, size open |
| Clamp and bracket screws | Cap head, hex socket. Hose bracket holes 36.5 x 29.5 mm | Socket head cap screws | Type likely, size open |
| Back cover | Six small holes, cover off in the video. Rows at 145 to 164 mm spacing | Probably M3 | Guess |
| Lid frame | Square black tube, about 12 mm, with a wing nut each side at the back | Quick-release fixing for the frame | Likely |
| Reel shown | 178 mm across | Standard 7 inch reel | Likely |

## Photos needed

Hold a steel ruler or calipers against the part, in the same plane, with the camera straight on. Use the 1x lens. Switch the
machine off and unplug it before reaching inside.

**First, because they decide the wiring**

| Photo | What it settles |
|---|---|
| Display: close-up of the `ON=TTL OFF=232` pads | Whether a Pi may connect directly. Also measure the voltage |
| Display: the case from the side, plus depth from the case rim down to the green board | Whether the Pi and its plugs fit under the cover |
| Display: inside of the white cover, both faces | Whether its copper blocks Wi-Fi, and where the wires run |
| Main board: the small parts beside the pump terminal (`L2`, `U8`), sharp enough to read | How much 5 V current it can supply |
| Main board: the back | `BOOT0`, hidden parts and traces |

**To identify parts**

| Photo | What it settles |
|---|---|
| Pump: the motor's label or stamp all the way round, and the top of each head | Exact model, voltage and spares |
| Converter: chip markings, both sides if loose, output voltage on a meter | Real type and pump voltage |
| Tube ends: cut face against a ruler, or calipers on the outside | Inside and outside diameter |
| One of each screw, taken out, with calipers on thread and length | Size. One at a time, then refit |
| Reel clamps: front face, straight on, with bolt spacing and rod diameter | SHF size |
| X and Y rails: end-on with a ruler, and the text on the carriage blocks | Rail and block type |
| Belts: teeth side beside a ruler over 10 teeth, and the width | Pitch and width |
| Every motor's label (X, Y, Z, nozzle) and plug | Current limits and spares |

**To finish the 3D model**

| Photo | What it settles |
|---|---|
| Inside each side bay, with a torch: front, middle and back | Walls, rods and supports, now guesses |
| Front panel straight on from 2 m, and from both front corners | Front details and feet |
| Lid: closed and open, from the side; its hinges close up | Lid shape and swing, now a guess |
| Head: front, both sides, below and back, cover off if it lifts easily | Inside of the head |
| Underside, propped safely or with the phone slid under | Feet and base |
| Side plate straight on: SD slot, switch, 24 V jack | Exact positions |
| Up-camera well, straight down with a ruler | Lens position and depth |

For video: about a minute per side, lights on, moving sideways slowly instead of turning on the spot, and never leaving a part for more
than two seconds. The rear video was good: every sharp frame could be used.
