"""Writes the SolidCraft steps for the chip tray, and the volume they should give.

    python3 make_steps.py > tray-steps.json
    solidcraft-cli run tray-steps.json --out chip-tray.stl --out chip-tray.step
"""
import json, math, sys

CHIP, SLACK, DEPTH = 4.0, .4, .4     # chip side; pocket is this much bigger in all; pocket depth (two 0.2 mm layers)
COUNT, PITCH = 6, 15.0               # NeoDen's stored tray in slot 53: six places, 15 mm apart
L, W, H = 96.0, 15.0, 20.4           # H: bed to top. The chip then stands about 0.5 mm above the board's surface
MAG_D, MAG_H, MAG_X = 5.3, 3.2, (6, 34, 62, 90)     # for 5 x 3 mm round magnets, dropped in while the print pauses
FLOOR = .4                           # two layers under the magnets. The pause comes at FLOOR + MAG_H = 3.6 mm
X0, Y0, P = (L - PITCH * (COUNT - 1)) / 2, W / 2, CHIP + SLACK
R, RELIEF, DOT = 1.5, .5, .7
steps, volume = [], L * W * H - (4 - math.pi) * R * R * H


def step(command, **params):
    steps.append({"command": command, "params": params})


def cut(command, **params):
    step(command, operation="cut", **params)


step("solid.box", corner=[0, 0, 0], length=L, width=W, height=H, name="Block", body_name="Chip tray")
step("solid.fillet", edges=[[x, y, H / 2] for x in (0, L) for y in (0, W)], radius=R, name="Corners")
for i in range(COUNT):
    x = X0 + PITCH * i
    cut("solid.box", corner=[x - P / 2, Y0 - P / 2, H - DEPTH], length=P, width=P, height=DEPTH + 1, name="Pocket %d" % (i + 1))
    cut("solid.box", corner=[x - 1, Y0 - 4.5, H - DEPTH], length=2, width=9, height=DEPTH + 1, name="Tweezer groove %d" % (i + 1))
    for sx in (-1, 1):               # round printed corners must not lift the chip
        for sy in (-1, 1):
            cut("solid.cylinder", base=[x + sx * P / 2, Y0 + sy * P / 2, H - DEPTH], diameter=2 * RELIEF, height=DEPTH + 1, name="Corner relief")
    cut("solid.cylinder", base=[x - 4, Y0 + 4, H - DEPTH], diameter=2 * DOT, height=DEPTH + 1, name="Pin 1 dot %d" % (i + 1))
    volume -= DEPTH * (P * P + 2 * (9 - P) + 3 * math.pi * RELIEF ** 2 + math.pi * DOT ** 2)
for x in MAG_X:
    cut("solid.cylinder", base=[x, Y0, FLOOR], diameter=MAG_D, height=MAG_H, name="Magnet pocket")
    volume -= math.pi * MAG_D ** 2 / 4 * MAG_H
print(json.dumps({"commands": steps}, indent=1))
print("expected: %.1f mm3" % volume, file=sys.stderr)
