# Reference models

Used to check that printed parts fit.

| File | Where it comes from |
|---|---|
| `pi-zero-w.step` | Made here by `make_pi.py`. The outline, holes and socket centres follow Raspberry Pi's [mechanical drawing](https://datasheets.raspberrypi.com/rpizero/raspberry-pi-zero-w-mechanical-drawing.pdf). Part heights were measured from a community mesh whose holes matched that drawing within 0.02 mm. The HDMI socket's size is typical, not measured |
| `yy1-main-board.step` | Made here by `make_board.py`: the board, its screw slots and 59 larger parts as simple blocks. Positions come from the published photo, scaled by assuming 80 x 75 mm between screws. All four holes fit that within 0.3%. Allow 0.5 mm. **Heights are typical values, not measured** |
| `R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical.step` | [KiCad's 3D library](https://gitlab.com/kicad/libraries/kicad-packages3D), a standard 1/4 W resistor standing up. Licensed CC BY-SA 4.0 with KiCad's exception for electronic designs |

I found no official STEP file for the Zero W. This one leaves out the small parts, and the solder under the board isn't in any model found.
