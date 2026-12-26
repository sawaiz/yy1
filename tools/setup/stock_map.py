"""Draws NeoDen's stored positions over the top view of the 3D model: docs/images/stock-positions.svg

    python tools/setup/stock_map.py

The model was measured from photos and the positions come from the flash backup, so they check each other.
"""
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from yy1.import_stock import read  # noqa: E402

shapes = []                       # (name, polygon, colour) seen from above
src = (ROOT / "model/yy1_model.py").read_text()
a, b = src.index("# ---- feeders."), src.index("# ---- reel racks")
def prism(name, poly, axis, z0, z1, c, group, conf=""):
    if axis == "z": shapes.append((name, poly, c))
def box(name, x0, x1, y0, y1, z0, z1, c, group, conf=""): prism(name, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "z", z0, z1, c, group)
def cyl(name, axis, p, r, z0, z1, c, group, conf="", n=20):
    if axis == "z": shapes.append((name, [(p[0] + r * math.cos(2 * math.pi * i / n), p[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)], c))
exec(src[a:b], dict(box=box, cyl=cyl, prism=prism, range=range, sorted=sorted, max=max, min=min))

v, left_out = read(next((ROOT / "backup").glob("stock-*/yy1-stock-a.bin")).read_bytes())
at = lambda name: (v[name + ".X"], v[name + ".Y"]) if name + ".X" in v else (v[name + ".x"], v[name + ".y"])
mid = lambda name: [statistics.mean(c) for c in zip(*next(p for n, p, _ in shapes if n == name))]
tray = at("53")
pairs = [("up-camera", at("up_camera"), mid("up camera lens")), ("waste box", at("waste"), mid("waste box")),
         ("tray, slot 53", (tray[0] + 2.5 * v["53.pitch_x"], tray[1]), mid("pink tray 1x6"))]
for slots, y0, y1, n in (((1, 13), 33.5, 199, 13), ((30, 39), 68, 193, 10)):
    ys = [v["%d.y" % s] for s in range(slots[0], slots[1] + 1)]
    pairs.append(("slots %d-%d" % slots, (None, statistics.mean(ys)), (None, (y0 + y1) / 2)))
dx = statistics.median(p[0] - m[0] for _, p, m in pairs if p[0] is not None)
dy = statistics.median(p[1] - m[1] for _, p, m in pairs)
print("model to machine: X %+.1f, Y %+.1f. What is left over:" % (dx, dy))
for name, p, m in pairs:
    print("  %-14s %s Y %+.1f" % (name, "X %+5.1f " % (p[0] - m[0] - dx) if p[0] is not None else " " * 8, p[1] - m[1] - dy))

W, H, S, X0, Y0 = 1000, 830, 1.9, 178, 740
px = lambda x, y: (X0 + x * S, Y0 - y * S)
fill = dict(dark="#2b2f33", black="#1d2023", blue="#2c5a70", pink="#7d2a55", grey="#3a3f44", alu="#6d7276", ivory="#8a7a58", pcb="#1f5a3a", white="#c9ccc9", led="#d8b45a", glass="#55606a", teal="#1c4a48", steel="#777")
out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" font-family="Helvetica,Arial,sans-serif" font-size="13"><rect width="%d" height="%d" fill="#0c0f0e"/>' % (W, H, W, H)]
for name, poly, c in shapes:
    out.append('<polygon points="%s" fill="%s"/>' % (" ".join("%.1f,%.1f" % px(x + dx, y + dy) for x, y in poly), fill.get(c, "#444")))
x0, y1 = px(0, 368); out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="#4a8a63" stroke-dasharray="6 5"/>' % (x0, y1, 364 * S, 368 * S))
def dot(x, y, r, c, more=""): X, Y = px(x, y); out.append('<circle cx="%.1f" cy="%.1f" r="%g" fill="%s" %s/>' % (X, Y, r, c, more))
def text(x, y, t, c="#e8ece9", anchor="start", dx_=0, dy_=0): X, Y = px(x, y); out.append('<text x="%.1f" y="%.1f" fill="%s" text-anchor="%s">%s</text>' % (X + dx_, Y + dy_, c, anchor, t))
for s in range(1, 53):
    if s in left_out: continue
    dot(v["%d.hole_x" % s], v["%d.hole_y" % s], 2.6, "none", 'stroke="#7fc8ff" stroke-width="1.3"')
    dot(v["%d.x" % s], v["%d.y" % s], 3, "#5ee08d")
    left = s < 27; text(v["%d.x" % s], v["%d.y" % s], s, anchor="end" if left else "start", dx_=-16 if left else 18, dy_=4)
for i in range(6): dot(tray[0] + i * v["53.pitch_x"], tray[1], 3, "#5ee08d")
text(*tray, "53: tray", dx_=-4, dy_=-24)
for name, label in (("up_camera", "Up-camera"), ("waste", "Waste box"), ("board_origin", "Board corner")):
    X, Y = px(*at(name)); out.append('<path d="M%.1f %.1fh18m-9 -9v18" stroke="#ffb454" stroke-width="2"/>' % (X - 9, Y))
    text(*at(name), label, "#ffb454", dx_=14, dy_=-8)
dot(0, 0, 5, "#ff6b6b"); text(0, 0, "Camera after homing: X 0, Y 0", "#ff6b6b", dx_=12, dy_=5)
text(0, 0, "Front", "#8a948e", dx_=340, dy_=24)
for i, (c, t) in enumerate((("#5ee08d", "Pick point"), ("#7fc8ff", "Sprocket hole for the needle"), ("#4a8a63", "Reach of the down-camera"))):
    out.append('<circle cx="%d" cy="800" r="5" fill="%s"/><text x="%d" y="805" fill="#c5ccc8">%s</text>' % (180 + 240 * i, c, 192 + 240 * i, t))
out.append("</svg>")
(ROOT / "docs/images/stock-positions.svg").write_text("\n".join(out))
