"""Writes pi-mount-steps.json, the SolidCraft steps for the one-piece Pi mount.

    python3 make_steps.py
    solidcraft-cli run pi-mount-steps.json --out pi-mount.stl --out pi-mount.step

It is modelled as it prints and as it sits: the taped face is z = 0. x runs along the Pi from its
SD card end, y from its header edge towards its USB edge, in mm. In the model Y = 30 - y.
"""
import json
from pathlib import Path

H = 12.0                                    # height, from the tape to the underside of the Pi
T = H - 1.5                                 # the rest stays this low, clear of solder under the Pi's sockets
SCREWS, PILOT, DEPTH = ((3.5, 3.5), (3.5, 26.5)), 2.1, 6.8
HOLE_C, PITCH = (73.5, 3.44), 2.54          # the board's D C G holes, from the published photo at 6.13 px/mm
WIRES = {"D": (18, 8.3), "C": (16, 11.9), "G": (14, 15.5), "GND": (6, 18.3), "5V": (4, 21.2)}  # pin, row in the drawing
pin = lambda n: 32.5 + ((n + 1) // 2 - 10.5) * 2.54
SIDE = [(6.5, 0), (21.5, 0), (21.5, T), (0, T), (0, 7), (6.5, .5)]     # main block, x and z
LOW, HIGH = [(27, 0), (31, 20 / 3), (31, 0)], [(1, 0), (-1, 2), (-1, 0)]  # cut away under its two ends, y and z
BOXES = [("Wire gap", 8.5, -1, 22, 6, 7, H + 1, "cut"), ("Low foot", 21.5, 19.5, 40, 27.5, 0, 4, "join"),
         ("Bridge", 40, 21, 47, 27, 2, 4, "join"), ("Rest", 47, 21, 54.5, 27, 0, T, "join"),
         ("Rest pad", 47, 21, 54.5, 24, T, H, "join")]
FEET = ((6.5, 1, 21.5, 27), (21.5, 19.5, 40, 27.5), (47, 21, 54.5, 27))


def steps():
    out = []
    add = lambda command, **params: out.append({"command": command, "params": params})
    add("sketch.create", plane="XZ", name="Block side")
    add("sketch.line", points=[[x, -z] for x, z in SIDE], closed=True)
    add("sketch.finish")
    add("solid.extrude", distance=30, name="Block")
    for name, tri in (("USB end", LOW), ("Header end", HIGH)):
        add("sketch.create", plane="YZ", name=name + " sketch")
        add("sketch.line", points=[[30 - y, round(z, 4)] for y, z in tri], closed=True)
        add("sketch.finish")
        add("solid.extrude", distance=22, operation="cut", name=name)
    for n, x0, y0, x1, y1, z0, z1, op in BOXES:
        add("solid.box", corner=[x0, 30 - y1, z0], length=x1 - x0, width=y1 - y0, height=z1 - z0, operation=op, name=n)
    for x, y in SCREWS:
        add("solid.cylinder", base=[x, 30 - y, T], diameter=6, height=H - T, operation="join", name="Pad %g" % y)
    for x, y in SCREWS:
        add("solid.cylinder", base=[x, 30 - y, H - DEPTH], diameter=PILOT, height=DEPTH + 1, operation="cut", name="Screw hole %g" % y)
    return out


if __name__ == "__main__":
    Path(__file__).with_name("pi-mount-steps.json").write_text(json.dumps({"commands": steps()}, indent=1) + "\n")
