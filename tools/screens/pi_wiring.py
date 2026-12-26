"""Draws docs/images/pi-debug-wiring.svg: the Pi beside the YY1's debug holes, to scale, seen from the front."""
import sys
from pathlib import Path
ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "hardware/pi-mount"))
from make_steps import HOLE_C, PITCH, WIRES, pin

S, X0, Y0 = 11, 40, 120
X, Y = lambda x: round(X0 + x * S, 1), lambda y: round(Y0 + y * S, 1)
COLOR = {"D": "#e3b505", "C": "#e8710a", "G": "#111", "GND": "#777", "5V": "#c33"}
o = []
def text(x, y, s, size=17, color="#1a1a1a", anchor="start", weight=400):
    o.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')
def wire(points, color, width=8, dash=""):
    p = " ".join(f"{X(x)},{Y(y)}" for x, y in points)
    o.append(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" {dash}/>')
text(40, 42, "Raspberry Pi Zero beside the YY1's debug holes", 25, weight=700)
text(40, 72, "Seen from the front, to scale. The wires run under the Pi and don't cross.", 17, "#555")
o.append(f'<rect x="{X(0)}" y="{Y(0)}" width="{65 * S}" height="{30 * S}" rx="33" fill="#cfe5d6" stroke="#1d5c3a" stroke-width="3"/>')
o.append(f'<rect x="{X(66.6)}" y="{Y(-2.5)}" width="{14 * S}" height="{12.4 * S}" rx="8" fill="#1b1b1b"/>')
for x, y in ((3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)):
    o.append(f'<circle cx="{X(x)}" cy="{Y(y)}" r="15" fill="#fff" stroke="#b8963a" stroke-width="7"/>')
for x0, y0, w, h, s in ((-1, 8, 13, 12, "SD card"), (7, 23.5, 11, 7.5, "HDMI"), (37.6, 25, 7.6, 6, "USB"), (50.2, 25, 7.6, 6, "POWER")):
    o.append(f'<rect x="{X(x0)}" y="{Y(y0)}" width="{w * S}" height="{h * S}" rx="4" fill="#bbb"/>'); text(X(x0 + w / 2), Y(y0 + h / 2) + 5, s, 14, anchor="middle")
o.append(f'<path d="M{X(25.3)},{Y(27)} H{X(33.9)} L{X(31.5)},{Y(29.6)} H{X(27.7)} Z" fill="#7fb08f" stroke="#1d5c3a" stroke-width="2"/>'); text(X(29.6), Y(26.2), "Wi-Fi antenna", 14, anchor="middle")
hole = {"D": HOLE_C[0] - PITCH, "C": HOLE_C[0], "G": HOLE_C[0] + PITCH}
for n, (number, row) in WIRES.items():
    x = pin(number)
    if n in hole:
        wire([(hole[n], HOLE_C[1]), (hole[n], row), (x, row), (x, 2.23)], COLOR[n])
    else:
        wire([(66, row), (x, row), (x, 2.23)], COLOR[n], 4, 'stroke-dasharray="10 7"')
used = {WIRES[n][0]: COLOR[n] for n in WIRES}
for i in range(1, 41):
    x, y = X(pin(i)), Y(2.23 if i % 2 == 0 else 4.77)
    big = i in (14, 16, 18)
    o.append(f'<circle cx="{x}" cy="{y}" r="{12 if big else 9}" fill="{used.get(i, "#8a7a45")}" stroke="#fff" stroke-width="2"/>')
for i, n in ((4, "4"), (6, "6"), (14, "14"), (16, "16"), (18, "18")):
    text(X(pin(i)), Y(-.7), n, 18 if i > 10 else 14, anchor="middle", weight=700 if i > 10 else 400)
for n, x in hole.items():
    o.append(f'<circle cx="{X(x)}" cy="{Y(HOLE_C[1])}" r="11" fill="{COLOR[n]}" stroke="#fff" stroke-width="3"/>'); text(X(x), Y(HOLE_C[1]) - 22, n, 21, "#fff", "middle", 700)
text(X(73.6), Y(-3.4), "YY1 board", 16, anchor="middle", weight=700)
text(X(68), Y(19.5), "5 V and ground:", 15, "#555"); text(X(68), Y(21.3), "later, not now", 15, "#555")
y = Y(30) + 62
for n, a, b in (("D", "D to pin 18", "GPIO24, through its resistor: 1 kΩ or 100 Ω"), ("C", "C to pin 16", "GPIO23, through 100 Ω. If 1 kΩ is fitted, solder 100 Ω across it"), ("G", "G to pin 14", "Ground, plain wire. Must read close to 0 Ω from end to end")):
    o.append(f'<rect x="40" y="{y - 11}" width="34" height="9" fill="{COLOR[n]}"/>'); text(88, y, a, 19, weight=700); text(225, y, b, 17, "#333"); y += 30
text(40, y + 12, "Both switched off while wiring. Unplug the Debug Probe first: never connect both. For now, power the Pi through its POWER USB socket.", 15)
text(40, y + 36, "Tried on a real board: garbled before C was changed to 100 Ω, right after.", 15, "#555")
(ROOT / "docs/images/pi-debug-wiring.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 660" font-family="Helvetica, Arial, sans-serif" role="img" aria-label="D to Pi pin 18, C to pin 16, G to pin 14"><rect width="1000" height="660" fill="#fff"/>' + "".join(o) + "</svg>\n")
