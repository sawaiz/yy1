"""Draws the positions measured on the real machine over the top view of the 3D model: docs/images/machine-map.svg

    python3 tools/setup/machine_map.py
"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "model"))
from fit_machine import M, OFF  # noqa: E402

shapes = []                       # (name, polygon, colour) seen from above
src = (ROOT / "model/yy1_model.py").read_text()
a, b = src.index("# ---- feeders."), src.index("# ---- reel racks")
def prism(name, poly, axis, z0, z1, c, group, conf=""):
    if axis == "z": shapes.append((name, poly, c))
def box(name, x0, x1, y0, y1, z0, z1, c, group, conf=""): prism(name, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "z", z0, z1, c, group)
def cyl(name, axis, p, r, z0, z1, c, group, conf="", n=20):
    if axis == "z": shapes.append((name, [(p[0] + r * math.cos(2 * math.pi * i / n), p[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)], c))
exec(src[a:b], dict(box=box, cyl=cyl, prism=prism, M=M, OFF=OFF, math=math))

sl = M["slots"]
dx, dy = -OFF["x"], -OFF["y"]

W, H, S, X0, Y0 = 1000, 830, 1.9, 178, 740
px = lambda x, y: (X0 + x * S, Y0 - y * S)
fill = dict(dark="#2b2f33", black="#1d2023", blue="#2c5a70", pink="#7d2a55", grey="#3a3f44", alu="#6d7276", ivory="#8a7a58", pcb="#1f5a3a", white="#c9ccc9", led="#d8b45a", glass="#55606a", teal="#1c4a48", steel="#777")
out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" font-family="Helvetica,Arial,sans-serif" font-size="13"><rect width="%d" height="%d" fill="#0c0f0e"/>' % (W, H, W, H)]
for name, poly, c in shapes:
    out.append('<polygon points="%s" fill="%s"/>' % (" ".join("%.1f,%.1f" % px(x + dx, y + dy) for x, y in poly), fill.get(c, "#444")))
x0, y1 = px(0, 368); out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="#4a8a63" stroke-dasharray="6 5"/>' % (x0, y1, 364 * S, 368 * S))
def dot(x, y, r, c, more=""): X, Y = px(x, y); out.append('<circle cx="%.1f" cy="%.1f" r="%g" fill="%s" %s/>' % (X, Y, r, c, more))
def text(x, y, t, c="#e8ece9", anchor="start", dx_=0, dy_=0): X, Y = px(x, y); out.append('<text x="%.1f" y="%.1f" fill="%s" text-anchor="%s">%s</text>' % (X + dx_, Y + dy_, c, anchor, t))
for s, (x, y, hole_x, hole_y) in ((int(k), p) for k, p in sl.items()):
    dot(hole_x, hole_y, 2.6, "none", 'stroke="#7fc8ff" stroke-width="1.3"')
    dot(x, y, 3, "#5ee08d")
    left = s < 27; text(x, y, s, anchor="end" if left else "start", dx_=-16 if left else 18, dy_=4)
tray = M["tray"]
for i in range(6): dot(tray[0] + i * M["tray_pitch"], tray[1], 3, "#5ee08d")
text(*tray, "53: tray", dx_=-4, dy_=-24)
for at, label in ((M["up_camera"], "Up-camera"), (M["waste"], "Waste box"), (M["board_centre"], "Board, ring centre")):
    X, Y = px(*at); out.append('<path d="M%.1f %.1fh18m-9 -9v18" stroke="#ffb454" stroke-width="2"/>' % (X - 9, Y))
    text(*at, label, "#ffb454", dx_=38 if label == "Up-camera" else 14, dy_=4 if label == "Up-camera" else -8)
for x, y in M["board_marks"]: dot(x, y, 2.4, "#ffb454")
dot(0, 368, 5, "#ff6b6b"); text(0, 368, "Homes here: X 0, Y 368. The X switch only works in this corner", "#ff6b6b", dx_=4, dy_=-9)
text(0, 0, "Front", "#8a948e", dx_=340, dy_=24)
for i, (c, t) in enumerate((("#5ee08d", "Pick point"), ("#7fc8ff", "Sprocket hole for the needle"), ("#4a8a63", "Reach of the down-camera"))):
    out.append('<circle cx="%d" cy="800" r="5" fill="%s"/><text x="%d" y="805" fill="#c5ccc8">%s</text>' % (180 + 240 * i, c, 192 + 240 * i, t))
out.append("</svg>")
(ROOT / "docs/images/machine-map.svg").write_text("\n".join(out))
