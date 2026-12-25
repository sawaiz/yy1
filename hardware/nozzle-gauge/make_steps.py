"""Writes the SolidCraft steps for the nozzle gauge, and the volume they should give.

    python3 make_steps.py > gauge-steps.json
    solidcraft-cli run gauge-steps.json --out nozzle-gauge.stl --out nozzle-gauge.step
"""
import json
import math
import sys

T = 1.6                                     # plate: thin enough to enter a nozzle's groove
W, H = 124, 44
SLOTS = [round(4.2 + .2 * i, 1) for i in range(10)]     # neck width
HOLES = list(range(6, 14))                  # flange diameter
STEPS = [round(1.6 + .4 * i, 1) for i in range(7)]      # groove height
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
steps, volume = [], W * H * T - (4 - math.pi) * 9 * T


def step(command, **params):
    steps.append({"command": command, "params": params})


step("solid.box", corner=[0, 0, 0], length=W, width=H, height=T, name="Plate", body_name="Gauge")
step("solid.fillet", edges=[[x, y, T / 2] for x in (0, W) for y in (0, H)], radius=3, name="Corners")
step("sketch.create", plane="XY", name="Slots")
for i, w in enumerate(SLOTS):
    x = 8 + 12 * i
    step("sketch.slot.center_to_center", p0=[x, H - 9 + w / 2], p1=[x, H + 6], width=w)
    volume -= T * (w * (9 - w / 2) + math.pi * w * w / 8)
step("sketch.finish")
step("solid.extrude", distance=T, operation="cut", name="Neck slots")
step("sketch.create", plane="XY", name="Holes")
for i, d in enumerate(HOLES):
    step("sketch.circle.center", center=[9.5 + 15 * i, 17], radius=d / 2)
    volume -= T * math.pi * d * d / 4
step("sketch.finish")
step("solid.extrude", distance=T, operation="cut", name="Flange holes")
for i, t in enumerate(STEPS):
    step("solid.box", corner=[6 + 17.6 * i, -7, 0], length=6, width=8, height=t, operation="join", name="Groove step %g" % t)
    volume += 6 * (7 * t + t - T)
bare = len(steps)
step("sketch.create", plane="XY", offset=T, name="Labels")
for row, y, xs in ((SLOTS, 29.8, [8 + 12 * i for i in range(10)]), (HOLES, 24.8, [9.5 + 15 * i for i in range(8)]),
                   (STEPS, 3, [9 + 17.6 * i for i in range(7)])):
    for v, x in zip(row, xs):
        step("sketch.text", text="%g" % v if row is HOLES else "%.1f" % v, at=[x, y], height=3.2, align="center", font=FONT)
step("sketch.finish")
step("solid.extrude", distance=.6, operation="join", name="Raised labels")
if "--bare" in sys.argv:
    steps = steps[:bare]
print(json.dumps({"commands": steps}, indent=1))
print("without labels: %.1f mm3" % volume, file=sys.stderr)
