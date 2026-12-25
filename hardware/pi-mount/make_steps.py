"""Writes pi-mount-steps.json, the SolidCraft steps for the one-piece Pi mount: a small printed bracket.

    python3 make_steps.py
    solidcraft-cli run pi-mount-steps.json --out pi-mount.stl --out pi-mount.step

It is modelled as it prints and as it sits: the face on the board is z = 0. x runs along the Pi from its
SD card end, y from its header edge towards its USB edge, in mm. In the model Y = 30 - y.
"""
import json
from math import cos, radians, sin
from pathlib import Path

H = 15.0                                    # height, from the board to the underside of the Pi
T = H - 1.5                                 # everything but the pads stays this low, clear of solder under the Pi's sockets
SCREWS = ((3.5, 3.5), (3.5, 26.5))          # M2.5 x 8 or x 10, into nuts dropped in at a pause
NUT, NUT_Z, PAUSE = 5.25, 9.0, 11.2         # pocket across flats, its floor, and its top: pause before printing above this
CLEAR, FLOOR = 2.9, 5.8                     # screw hole, closed below so a 10 mm screw can't reach the 24 V joints
HOLE_C, PITCH = (73.5, 3.44), 2.54          # the board's D C G holes, from the published photo at 6.13 px/mm
WIRES = {"D": (18, 8.3), "C": (16, 11.9), "G": (14, 15.5), "GND": (6, 18.3), "5V": (4, 21.2)}  # pin, row in the drawing
pin = lambda n: 32.5 + ((n + 1) // 2 - 10.5) * 2.54
E = 1.2                                     # the block reaches this far past the Pi, for a wall round the nuts
SIDE = [(6.5, 0), (21.5, 0), (21.5, T), (-E, T), (-E, 8.2), (6.5, .5)]      # main block, x and z: 45 degrees over the 24 V joints
LOW, HIGH = [(24.8, 0), (30 + E, 6.4), (32, 6.4), (32, 0)], [(1, 0), (-E, 1 + E), (-2, 1 + E), (-2, 0)]  # 45 degrees under its ends
TAB, BOLT = (25.9, 27.0, 37.9, 41.5), (31.9, 37.0)          # held by the board's own screw; the end is flush with the board's edge
BOXES = [("Wire gap", 8.5, -2, 22, 6, 8.5, H + 1, "cut"), ("HDMI notch", 6.8, 30, 22, 32, 0, H, "cut"),
         ("Low foot", 21.5, 19.5, 40, 27.5, 0, 4, "join"), ("Link", 37, 25.8, 50, 28.6, 0, 4, "join"),
         ("Rest", 47, 21, 54.5, 27, 0, T, "join"), ("Rest pad", 47, 21, 54.5, 24, T, H, "join"),
         ("Screw tab", *TAB, 0, 3, "join")]
FEET = (TAB, (6.5, 1, 21.5, 24.8), (21.5, 19.5, 40, 27.5), (37, 25.8, 50, 28.6), (47, 21, 54.5, 27))


def steps():
    out = []
    add = lambda command, **params: out.append({"command": command, "params": params})
    add("sketch.create", plane="XZ", name="Block side")
    add("sketch.line", points=[[x, -z] for x, z in SIDE], closed=True)
    add("sketch.finish")
    add("solid.extrude", distance=30 + 2 * E, start_offset=-E, name="Block")
    for name, shape in (("USB end", LOW), ("Header end", HIGH)):
        add("sketch.create", plane="YZ", name=name + " sketch")
        add("sketch.line", points=[[round(30 - y, 4), z] for y, z in shape], closed=True)
        add("sketch.finish")
        add("solid.extrude", distance=24, start_offset=-2, operation="cut", name=name)
    for n, x0, y0, x1, y1, z0, z1, op in BOXES:
        add("solid.box", corner=[x0, 30 - y1, z0], length=round(x1 - x0, 4), width=round(y1 - y0, 4), height=z1 - z0, operation=op, name=n)
    x, y = BOLT
    add("solid.box", corner=[x - 1.7, 30 - y - .6, -1], length=3.4, width=1.2, height=5, operation="cut", name="Tab slot")
    for s in (-.6, .6):
        add("solid.cylinder", base=[x, round(30 - y + s, 3), -1], diameter=3.4, height=5, operation="cut", name="Tab slot end %g" % s)
    for x, y in SCREWS:
        add("solid.cylinder", base=[x, 30 - y, T], diameter=6, height=H - T, operation="join", name="Pad %g" % y)
    r = NUT / 3 ** .5
    for x, y in SCREWS:
        add("solid.cylinder", base=[x, 30 - y, FLOOR], diameter=CLEAR, height=H - FLOOR + 1, operation="cut", name="Screw hole %g" % y)
        add("sketch.create", plane="XY", name="Nut sketch %g" % y)
        add("sketch.line", points=[[round(x + r * sin(radians(a)), 4), round(30 - y + r * cos(radians(a)), 4)] for a in range(0, 360, 60)], closed=True)
        add("sketch.finish")
        add("solid.extrude", distance=round(PAUSE - NUT_Z, 4), start_offset=NUT_Z, operation="cut", name="Nut pocket %g" % y)
    return out


if __name__ == "__main__":
    Path(__file__).with_name("pi-mount-steps.json").write_text(json.dumps({"commands": steps()}, indent=1) + "\n")
