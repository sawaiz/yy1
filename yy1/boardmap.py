"""The board as thin lines, for the touchscreen, and what a finger on it means.

Everything comes from the loaded job, so any board works. If yy1/boards has the outline of a board with the same parts in the same places
(tools/setup/board_outline.py makes one from a KiCad file), that is drawn too, wherever the job puts the board.
"""
import json
import math
import re
from collections import namedtuple
from pathlib import Path

from .marks import fit_board, on_board

BOARDS = [json.loads(p.read_text()) for p in sorted(Path(__file__).with_name("boards").glob("*.json"))]
SAME_PLACE = .1                 # mm; parts of a known board have to fit this well
MARK_SIZE = (1.0, 1.0)
UNKNOWN_SIZE = (1.0, 1.0)
FINGER = 40                     # px; a tap further from every part than this means none
# state: "todo", "placed", "skipped" or "mark"
Spot = namedtuple("Spot", "name value where x y turn size state")


def natural(name):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", name) if p]


def spots(job, footprints):
    """Every part of a job in the order Previous and Next follow, then its board marks. In board mm."""
    ox, oy = job.file.offset
    placed, skipped = set(job.placed), set(job.skipped)
    out = []
    for p in sorted(job.file.placements, key=lambda p: [(isinstance(v, str), v) for v in natural(p.designator)]):
        state = "skipped" if p.skip or p.designator in skipped else "placed" if p.designator in placed else "todo"
        where = "Slot %d, nozzle %d" % (p.feeder, p.head or 1) if state == "todo" else state.capitalize()
        out.append(Spot(p.designator, p.comment, where, p.x + ox, p.y + oy, p.rotation, footprints.get(p.footprint.upper(), UNKNOWN_SIZE), state))
    return out + [Spot("Mark %d" % (i + 1), "", "Board mark", x, y, 0, MARK_SIZE, "mark") for i, (x, y) in enumerate(job.file.marks)]


def outline(items):
    """The board's edge as lists of points in board mm, or nothing if no stored board fits these parts."""
    here = {s.name: (s.x, s.y) for s in items if s.state != "mark"}
    for board in BOARDS:
        pairs = [(tuple(at), here[name]) for name, at in board["parts"].items() if name in here]
        if len(pairs) < 3 or len(pairs) < len(here):
            continue
        lies = fit_board(pairs)
        if lies["error"] <= SAME_PLACE:
            return [[on_board(lies, *p) for p in line] for line in board["lines"]]
    return []


class View:
    """Board mm to pixels: as large as fits, Y away from the person."""

    def __init__(self, points, box):
        x, y, w, h = box
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        wide, high = max(max(xs) - min(xs), 1), max(max(ys) - min(ys), 1)
        self.scale = min(w / wide, h / high, 60)
        self.mid, self.centre = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), (x + w / 2, y + h / 2)

    def __call__(self, x, y):
        return (round(self.centre[0] + (x - self.mid[0]) * self.scale), round(self.centre[1] - (y - self.mid[1]) * self.scale))


def corners(spot, grow=0):
    a, b, t = spot.size[0] / 2 + grow, spot.size[1] / 2 + grow, math.radians(spot.turn)
    return [(spot.x + x * math.cos(t) - y * math.sin(t), spot.y + x * math.sin(t) + y * math.cos(t)) for x, y in ((-a, -b), (a, -b), (a, b), (-a, b))]


def view(items, edge, box, whole):
    """The parts and the edge fill the box, or with whole=True the marks fit in too."""
    points = [p for s in items if whole or s.state != "mark" for p in corners(s)] + [p for line in edge for p in line]
    return View(points or [(0, 0), (1, 1)], box)


def nearest(items, at, x, y, whole):
    """The part under a finger at pixel x, y, or None."""
    near = [(math.dist(at(s.x, s.y), (x, y)), i) for i, s in enumerate(items) if whole or s.state != "mark"]
    far, i = min(near, default=(FINGER + 1, None))
    return items[i].name if far <= FINGER else None


def lines(items, edge, at, colours, most, whole):
    """[(colour, x0, y0, x1, y1)] in pixels. A job with more parts than the display can outline gets one stroke for each."""
    out = [(colours["edge"], *at(*a), *at(*b)) for line in edge for a, b in zip(line, line[1:])]
    shown = [s for s in items if whole or s.state != "mark"]
    boxes = len(out) + 4 * len(shown) <= most
    for s in shown:
        if s.state == "mark":
            out += cross(at, s, colours["mark"])
        elif boxes:
            out += frame(at, corners(s), colours[s.state])
        else:
            a, b, c, d = corners(s)
            ends = ((a, d), (b, c)) if s.size[0] >= s.size[1] else ((a, b), (d, c))
            out.append((colours[s.state], *(v for p, q in ends for v in at((p[0] + q[0]) / 2, (p[1] + q[1]) / 2))))
    return out[:most]


def frame(at, points, colour):
    p = [at(*c) for c in points]
    return [(colour, *a, *b) for a, b in zip(p, p[1:] + p[:1])]


def cross(at, s, colour, arm=9):
    x, y = at(s.x, s.y)
    return [(colour, x - arm, y, x + arm, y), (colour, x, y - arm, x, y + arm)]


def picked(at, s, colour, box):
    """The chosen part: a heavier frame around it, and four short lines that point at it."""
    x, y = at(s.x, s.y)
    out = [] if s.state == "mark" else [line for px in (0, 1) for line in frame(at, corners(s, px / at.scale), colour)]
    out += cross(at, s, colour) if s.state == "mark" else []
    clear = max(math.hypot(*s.size) / 2 * at.scale + 5, 14)
    left, top, w, h = box
    keep = lambda px, py: (min(max(round(px), left), left + w), min(max(round(py), top), top + h))
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        out.append((colour, *keep(x + dx * clear, y + dy * clear), *keep(x + dx * (clear + 14), y + dy * (clear + 14))))
    return out
