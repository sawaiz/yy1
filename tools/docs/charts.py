"""Draws the README's charts, docs/images/chart-*.svg, from numbers measured on SN 1645:  python3 tools/docs/charts.py

Every number is copied from docs/REAL_TESTS.md, and NeoDen's speeds from docs/STOCK_FIRMWARE.md. Change it there first, then here.
"""
import pathlib

OUT = pathlib.Path(__file__).resolve().parents[2] / "docs" / "images"
INK, SOFT, GRID, BLUE, ORANGE, AQUA = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230", "#00b894"
GOOD, WARN, BAD, NONE = "#0aac23", "#fbb315", "#dc3c3d", "#c9c9c9"
FONT = "-apple-system,Segoe UI,Helvetica,Arial,sans-serif"


class Chart:
    def __init__(self, width, height, title, sub):
        self.w, self.h, self.parts, self.title = width, height, [], title
        self.text(24, 34, title, 18, weight=600)
        self.text(24, 56, sub, 13, SOFT)

    def add(self, line):
        self.parts.append(line)

    def text(self, x, y, words, size=13, fill=INK, anchor="start", weight=400):
        words = str(words).replace("&", "&amp;").replace("<", "&lt;")
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{words}</text>')

    def line(self, x1, y1, x2, y2, colour=GRID, width=1, dash=""):
        self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{colour}" stroke-width="{width}"'
                 + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

    def rect(self, x, y, w, h, fill):
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"/>')

    def bar(self, x, y, w, h, fill):
        """Square at the baseline, rounded at the end that carries the value."""
        r = min(4, w / 2)
        self.add(f'<path d="M{x:.1f},{y:.1f}h{w - r:.1f}q{r},0 {r},{r}v{h - 2 * r:.1f}q0,{r} -{r},{r}h-{w - r:.1f}z" fill="{fill}"/>')

    def save(self, name):
        (OUT / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" '
            f'font-family="{FONT}" role="img"><title>{self.title}</title>'
            f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="8" fill="#fff" stroke="{GRID}"/>'
            + "\n".join(self.parts) + "</svg>\n")
        print(name)


def limits():
    """Each test run as one point: how fast, how hard, and whether the home switch still closed in the same place."""
    c = Chart(880, 440, "How fast before the motors lose steps?",
              "Each dot is one test: 300 mm strokes, nozzles raised, then the home switches checked to 0.01 mm")
    held = {"X": [(250, 1500), (250, 3000), (300, 3000), (350, 4000), (400, 5000), (450, 6000), (500, 8000)],
            "Y": [(250, 800), (250, 1200), (250, 1800), (300, 2400), (300, 3200), (350, 4000), (400, 5000), (400, 6000), (450, 6000)]}
    lost = {"X": (550, 10000), "Y": (450, 7000)}
    now = {"X": (350, 5000), "Y": (300, 4000)}
    stock = {"X": (297, 2908), "Y": (198, 1292)}
    for i, axis in enumerate("XY"):
        left, top, wide, high = 78 + i * 420, 118, 350, 250
        X = lambda v: left + (v - 150) / 450 * wide
        Y = lambda a: top + high - a / 11000 * high
        c.text(left, 102, {"X": "X, side to side", "Y": "Y, front to back"}[axis], 14, weight=600)
        for a in range(0, 11000, 2000):
            c.line(left, Y(a), left + wide, Y(a))
            c.text(left - 8, Y(a) + 4, f"{a:,}", 12, SOFT, "end")
        for v in range(200, 601, 100):
            c.text(X(v), top + high + 18, v, 12, SOFT, "middle")
        for v, a in held[axis]:
            c.add(f'<circle cx="{X(v):.1f}" cy="{Y(a):.1f}" r="5" fill="{BLUE}" stroke="#fff" stroke-width="2"/>')
        v, a = lost[axis]
        for d in (-5, 5):
            c.line(X(v) - 5, Y(a) - d, X(v) + 5, Y(a) + d, BAD, 2.5)
        c.text(X(v) - 12, Y(a) + 4, "lost steps", 12, anchor="end")
        v, a = now[axis]
        c.add(f'<circle cx="{X(v):.1f}" cy="{Y(a):.1f}" r="8" fill="none" stroke="{INK}" stroke-width="2"/>')
        c.text(X(v) - 14, Y(a) - 6, "ours now", 12, anchor="end", weight=600)
        v, a = stock[axis]
        x, y = X(v), Y(a)
        c.add(f'<path d="M{x:.1f},{y - 7:.1f}l7,7l-7,7l-7,-7z" fill="{ORANGE}" stroke="#fff" stroke-width="1.5"/>')
        c.text(x, y + 22 if axis == "X" else y - 13, "NeoDen", 12, anchor="middle")
    c.text(24, 84, "mm/s² of acceleration", 12, SOFT)
    c.text(78 + 175, 402, "mm/s", 12, SOFT, "middle")
    c.text(498 + 175, 402, "mm/s", 12, SOFT, "middle")
    x = 24
    for kind, words, step in (("dot", "Held", 62), ("cross", "Lost more than 1 mm", 160), ("ring", "Our normal speed", 138),
                              ("diamond", "NeoDen's highest setting, read from its code, average acceleration", 0)):
        if kind == "dot":
            c.add(f'<circle cx="{x + 6}" cy="421" r="5" fill="{BLUE}"/>')
        elif kind == "cross":
            c.line(x + 2, 417, x + 10, 425, BAD, 2.5); c.line(x + 2, 425, x + 10, 417, BAD, 2.5)
        elif kind == "ring":
            c.add(f'<circle cx="{x + 6}" cy="421" r="5" fill="none" stroke="{INK}" stroke-width="2"/>')
        else:
            c.add(f'<path d="M{x + 6},415l6,6l-6,6l-6,-6z" fill="{ORANGE}"/>')
        c.text(x + 18, 425, words, 12)
        x += step
    c.save("chart-limits.svg")


def threshold():
    """Which brightness thresholds give a usable answer for the big chip."""
    c = Chart(880, 268, "The big chip needs a higher threshold than NeoDen's setting",
              "What the up-camera reported for a 12.1 x 11.1 mm chip at each brightness threshold")
    left, wide, y = 40, 800, 128
    X = lambda t: left + (t - 50) / 210 * wide
    for a, b, colour, head, say in ((55, 67, BAD, "Wrong", "not the chip"), (74, 148, WARN, "Jumps about", "sides of 10.8 to 15.9 mm, or nothing"),
                                    (164, 176, NONE, "Nothing", ""), (183, 242, GOOD, "Steady", "11.1–11.5 x 10.2–10.5 mm"),
                                    (248, 257, NONE, "Nothing", "")):
        c.rect(X(a), y, X(b) - X(a), 24, colour)
        mid = (X(a) + X(b)) / 2
        c.text(mid, y + 44, head, 13, anchor="middle", weight=600)
        c.text(mid, y + 62, say, 12, SOFT, "middle")
    for t, who in ((140, "NeoDen's stored setting: 140"), (220, "Ours starts at 220")):
        c.line(X(t), 100, X(t), y + 24, INK, 2)
        c.text(X(t), 92, who, 13, anchor="middle", weight=600)
    c.line(left, 216, left + wide, 216, SOFT)
    for t in (60, 80, 105, 140, 170, 185, 210, 240, 255):
        c.line(X(t), 216, X(t), 221, SOFT)
        c.text(X(t), 236, t, 12, SOFT, "middle")
    c.text(left + wide, 256, "brightness threshold, 1 to 255. Gaps were not tried", 12, SOFT, "end")
    c.save("chart-threshold.svg")


def faster():
    c = Chart(880, 316, "What the tuning saved", "Time now, as a share of the time before. Measured on the machine on 31 December 2026")
    rows = [("Nozzle down and up again", 2.09, .60, "without a part, to 4 mm above the bed"), ("Camera check of the big chip", 6.6, 4.0, "light left on, as in a job"),
            ("12 trips across the bed", 14.6, 9.6, "carrying the chip"), ("Picking the chip", 1.16, .92, "shorter wait for the vacuum")]
    left, wide = 300, 500
    for share in (0, 25, 50, 75, 100):
        x = left + share / 100 * wide
        c.line(x, 84, x, 276, SOFT if share == 0 else GRID)
        c.text(x, 296, f"{share} %", 12, SOFT, "middle")
    for i, (name, before, now, note) in enumerate(rows):
        y = 92 + i * 47
        c.text(left - 14, y + 12, name, 13, anchor="end", weight=600)
        c.text(left - 14, y + 29, note, 12, SOFT, "end")
        w = now / before * wide
        c.bar(left, y + 4, w, 22, BLUE)
        c.text(left + w + 10, y + 20, f"{before:g} s → {now:.2g} s", 13)
    c.save("chart-faster.svg")


def accuracy():
    c = Chart(880, 388, "How exact is it?", "Largest shift seen in each test, in mm. Smaller is better")
    rows = [("Turning the chip at up to 1500 °/s", .009, "25 turns"), ("Four board marks, each read twice", .023, "same homing"),
            ("48 fast trips to a board mark", .029, "X, Y, diagonal and zigzag"), ("30 minutes without a break", .03, "1,488 moves"),
            ("Carrying the chip at up to 450 mm/s", .041, "60 moves"), ("Reading pads on a real board", .08, "191 pads; 0.04 mm on average"),
            ("Same mark after homing again", .08, "why marks are read for every board")]
    left, wide = 320, 480
    for i in range(6):
        x = left + i / 5 * wide
        c.line(x, 80, x, 352, SOFT if i == 0 else GRID)
        c.text(x, 372, f"{i * .02:.2f}", 12, SOFT, "middle")
    for i, (name, size, note) in enumerate(rows):
        y = 84 + i * 38
        c.text(left - 14, y + 13, name, 13, anchor="end", weight=600)
        c.text(left - 14, y + 29, note, 12, SOFT, "end")
        c.bar(left, y + 7, size / .1 * wide, 18, BLUE)
        c.text(left + size / .1 * wide + 10, y + 21, f"{size:.3f}".rstrip("0"), 13)
    c.save("chart-accuracy.svg")


if __name__ == "__main__":
    limits(), threshold(), faster(), accuracy()
