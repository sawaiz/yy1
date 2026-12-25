"""Writes the SolidCraft steps for the Pi mount: tray-steps.json and riser-steps.json.

    python3 make_steps.py
    solidcraft-cli run tray-steps.json --out tray.stl --out tray.step
    solidcraft-cli run riser-steps.json --out riser.stl --out riser.step

x runs along the Pi from its SD card end, y from its header edge towards its USB edge, in mm.
The tray is modelled as it sits (Y = 30 - y). The riser is modelled upside down, as it prints (Y = y).
"""
import json
from pathlib import Path

W, H = 65, 30                               # Pi Zero outline
HOLES = {"TL": (3.5, 3.5), "TR": (61.5, 3.5), "BL": (3.5, 26.5), "BR": (61.5, 26.5)}
PEGS, SCREWS = ("TL", "BR"), ("TR", "BL")
PLATE, POST = 2.4, 5.0                      # tray plate, then the gap under the Pi
WALL = 3.2                                  # height of the wire guides above the plate
RISER, BOSS, PILOT = 12.0, 9.6, 8.4         # riser height, screw boss and its blind hole
COLLAR = 8.6                                # the collar around the resistors stops 4.5 mm above the board
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
pin = lambda n: 32.5 + ((n + 1) // 2 - 10.5) * 2.54
# wire: Pi pin, row in the guide block, slot width
WIRES = {"D": (18, 8.3, 1.7), "C": (16, 11.9, 1.7), "G": (14, 15.5, 1.7), "GND": (6, 18.3, 1.9), "5V": (4, 21.2, 1.9)}
# the board's D C G holes, from the published photo at 6.13 pixels per mm
HOLE_C, PITCH, BODY = (73.5, 3.44), 2.54, 3.0   # BODY: slot width for a 1/4 W resistor standing upright
FEET = {"Tape pad": (6.5, 2, 24, 27), "Tape pad 2": (24, 19.5, 40, 27.5), "Small foot": (47, 21, 54.5, 27)}


class Part:
    def __init__(self, name, flip):
        self.steps, self.shapes, self.name, self.flip = [], [], name, flip

    def step(self, command, **params):
        self.steps.append({"command": command, "params": params})

    def box(self, name, x0, y0, x1, y1, z0, z1, op="join"):
        y = H - y1 if self.flip else y0
        first = {"body_name": self.name} if not self.steps else {"operation": op}
        self.step("solid.box", corner=[round(x0, 3), round(y, 3), z0], length=round(x1 - x0, 3), width=round(y1 - y0, 3),
                  height=round(z1 - z0, 3), name=name, **first)
        self.shapes.append((op, "box", x0, y0, x1, y1, z0, z1))

    def cyl(self, name, x, y, d, z0, z1, op="join"):
        self.step("solid.cylinder", base=[x, H - y if self.flip else y, z0], diameter=d, height=round(z1 - z0, 3), operation=op, name=name)
        self.shapes.append((op, "cyl", x, y, d, z0, z1))

    def plate(self):
        self.box("Plate", 0, 0, W, H, 0, PLATE)
        self.step("solid.fillet", edges=[[x, y, PLATE / 2] for x in (0, W) for y in (0, H)], radius=3, name="Corners")


def tray():
    p, top, up = Part("Tray", True), PLATE + WALL, PLATE + POST
    p.plate()
    p.box("Guide block", 33, 5.9, W, 23.2, PLATE, top)
    p.box("Power clip", 17, 16.7, 23, 23.2, PLATE, top)
    p.box("Signal comb", pin(14) - 1.9, .4, pin(18) + 1.9, 4.4, PLATE, top)
    p.box("Power comb", pin(4) - 1.9, .4, pin(6) + 1.9, 4.4, PLATE, top)
    for n, (number, row, w) in WIRES.items():
        p.box(n + " slot", 32, row - w / 2, W + 1, row + w / 2, PLATE, top + 1, "cut")
        if n in ("GND", "5V"):
            p.box(n + " clip slot", 16, row - w / 2, 24, row + w / 2, PLATE, top + 1, "cut")
        p.box(n + " comb slot", pin(number) - .85, 1.4, pin(number) + .85, 5, PLATE, top + 1, "cut")
    p.box("Tie step", 55.2, 5, 58.2, 24, PLATE + 1, top + 1, "cut")
    p.box("Tie hole 1", 55.2, 4.3, 58.2, 5.7, -1, top + 1, "cut")
    p.box("Tie hole 2", 55.2, 23.5, 58.2, 24.9, -1, top + 1, "cut")
    p.box("Tie groove", 55.2, 4.3, 58.2, 24.9, -1, 1.3, "cut")
    for k, (x, y) in HOLES.items():
        p.cyl("Post " + k, x, y, 6, PLATE, up)
    for k in PEGS:
        p.cyl("Peg " + k, *HOLES[k], 2.5, up, up + 2.4)
    for k in SCREWS:
        p.cyl("Screw hole " + k, *HOLES[k], 2.8, -1, up + 1, "cut")
    bare = len(p.steps)
    p.step("sketch.create", plane="XY", offset=PLATE, name="Labels")
    for s, x, y, h in (("D18", 14.8, 7.2, 2.6), ("C16", 14.8, 10.8, 2.6), ("G14", 14.8, 14.4, 2.6), ("5V", 5.2, 14.4, 2.6)):
        p.step("sketch.text", text=s, at=[x, round(H - y - h / 2, 2)], height=h, font=FONT)
    p.step("sketch.finish")
    p.step("solid.extrude", distance=.6, operation="join", name="Raised labels")
    return p, bare


def riser():
    p = Part("Riser", False)
    p.plate()
    for n, (x0, y0, x1, y1) in FEET.items():
        p.box(n, x0, y0, x1, y1, PLATE, RISER)
    for k in SCREWS:
        p.cyl("Boss " + k, *HOLES[k], 7, PLATE, BOSS)
    (cx, cy), half = HOLE_C, PITCH + BODY / 2
    p.box("Arm", 60, .4, cx + half + 1.2, 9.4, 0, PLATE)
    p.box("Collar", cx - half - 1.4, .4, cx + half + 1.2, cy + BODY / 2 + 1.5, PLATE, COLLAR)
    p.box("Resistor slot", cx - half, cy - BODY / 2, cx + half, cy + BODY / 2, -1, COLLAR + 1, "cut")
    for k in SCREWS:
        p.cyl("Pilot " + k, *HOLES[k], 2.1, -1, PILOT, "cut")
    return p, len(p.steps)


if __name__ == "__main__":
    for part, _ in (tray(), riser()):
        Path(__file__).with_name(part.name.lower() + "-steps.json").write_text(json.dumps({"commands": part.steps}, indent=1) + "\n")
