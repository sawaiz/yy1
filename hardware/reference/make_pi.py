"""Writes pi-zero-w-steps.json: a simplified Raspberry Pi Zero W for checking fits in SolidCraft.

Outline, holes and socket centres are from Raspberry Pi's mechanical drawing. Part heights and the smaller
parts' positions were measured from a community mesh that matched the drawing. The HDMI size is typical.
It sits on z = 0, header edge at the back (Y = 30), SD card end at x = 0.
"""
import json
from pathlib import Path

T = 1.4
PARTS = {  # x0, y0, x1, y1, height; y from the header edge
    "SD socket": (1.45, 7.15, 12.9, 19.2, 1.45), "Processor": (19.8, 11, 31.85, 23.05, 1.35), "Radio": (41.5, 15, 46.55, 18.2, .6),
    "HDMI": (6.8, 23, 18, 30.5, 3.3), "USB": (37.8, 25.5, 45.4, 31.25, 2.7), "Power USB": (50.3, 25.5, 57.9, 31.25, 2.7),
    "Camera connector": (61.8, 6.5, 65.9, 23.55, 1.3)}
out = []
add = lambda command, **p: out.append({"command": command, "params": p})
box = lambda name, x0, y0, x1, y1, z, h, op="new": add("solid.box", corner=[x0, 30 - y1, z], length=round(x1 - x0, 3), width=round(y1 - y0, 3), height=h, operation=op, name=name)
hole = lambda name, x, y, d: add("solid.cylinder", base=[x, 30 - y, -1], diameter=d, height=T + 2, operation="cut", name=name)
box("Board", 0, 0, 65, 30, 0, T)
add("solid.fillet", edges=[[x, y, T / 2] for x in (0, 65) for y in (0, 30)], radius=3, name="Corners")
for x in (3.5, 61.5):
    for y in (3.5, 26.5):
        hole("Hole %g %g" % (x, y), x, y, 2.75)
for n in range(1, 41):
    hole("Pin %d" % n, round(32.5 + ((n + 1) // 2 - 10.5) * 2.54, 3), 2.23 if n % 2 == 0 else 4.77, 1)
for n, (x0, y0, x1, y1, h) in PARTS.items():
    box(n, x0, y0, x1, y1, T, h)
if __name__ == "__main__":
    Path(__file__).with_name("pi-zero-w-steps.json").write_text(json.dumps({"commands": out}, indent=1) + "\n")
