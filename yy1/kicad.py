"""KiCad position files (File, Fabrication Outputs, Component Placement), as CSV or .pos text.

They say where parts are, not which slot, nozzle or check to use. So a file first becomes a list of
groups, one per value and package; a person fills in the gaps; then it becomes an ordinary YY1 job.
Checked against files exported by KiCad 10.
"""
import collections
import csv
import io
import itertools
import math
import re

from .jobfile import HEADER, MODES, JobFileError, number
from .store import read_json, write_json

CHIPS = {"0201": (0.6, 0.3), "0402": (1.0, 0.5), "0603": (1.6, 0.8), "0805": (2.0, 1.25), "1206": (3.2, 1.6), "1210": (3.2, 2.5)}
NOT_PARTS = ("TESTPOINT", "MOUNTINGHOLE", "SOLDERJUMPER", "NETTIE")
NO_LEADS = re.compile(r"(?:^|[-_])(?:[A-Z]*(?:QFN|DFN|SON|LGA|BGA|CSP))(?:[-_]|$).*?_([\d.]+)x([\d.]+)mm", re.I)
ORIGIN = ("In KiCad's PCB editor, put the drill/place origin on the board's lower left corner "
          "(Place, Drill/Place File Origin), then export again with 'Use drill/place file origin' ticked")


def short(package):
    """KiCad's R_0603_1608Metric is 0603 here. Other names stay as they are."""
    match = re.match(r"(?:[A-Z]+_)+(\d{4})_\d{4}Metric", package, re.I)
    return match.group(1) if match and match.group(1) in CHIPS else package


def size_of(package):
    """The size the up-camera should see, if the name tells. Not for packages with leads, whose names give the body only."""
    if short(package) in CHIPS:
        return CHIPS[short(package)]
    match = NO_LEADS.search(package)
    return tuple(float(v) for v in match.groups()) if match else None


def read(text, inches=False):
    """Rows of (designator, value, package, x, y, rotation, side), in mm."""
    text = text.lstrip("\ufeff")
    rows, unit = [], 25.4 if inches else 1.0
    if text.startswith("#"):
        for line, words in enumerate((l.split() for l in text.splitlines()), 1):
            if words[:2] == ["##", "Unit"]:
                unit = 25.4 if words[3].startswith("in") else 1.0
            elif words and not words[0].startswith("#"):
                if len(words) < 7:
                    raise JobFileError("line %d: expected 7 columns" % line)
                rows.append((line, [words[0], " ".join(words[1:-5]).replace("_", " ")] + words[-5:]))
    else:
        table = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text))]
        if not table or [c.lower() for c in table[0][:7]] != ["ref", "val", "package", "posx", "posy", "rot", "side"]:
            raise JobFileError("not a YY1 file and not a KiCad position file")
        for line, row in enumerate(table[1:], 2):
            if any(row):
                if len(row) < 7:
                    raise JobFileError("line %d: expected 7 columns" % line)
                rows.append((line, row[:7]))
    out = []
    for line, (ref, value, package, *place, side) in rows:
        x, y, turn = (number(v, line, n) for v, n in zip(place, ("PosX", "PosY", "Rot")))
        out.append((ref, value, package, round(x * unit, 4), round(y * unit, 4), turn, side.lower()))
    if not out:
        raise JobFileError("the file has no parts")
    return out


def pick_marks(spots, apart):
    """Up to three marks that show a turn best: nearest the origin, furthest from that, then the widest triangle."""
    if not spots:
        return []
    first = min(spots, key=lambda s: math.hypot(s[1], s[2]))
    chosen = [first]
    far = [s for s in spots if math.dist(s[1:], first[1:]) >= apart]
    if far:
        # The widest triangle beats the longest line if there is one.
        def area(a, b):
            return abs((a[1] - first[1]) * (b[2] - first[2]) - (a[2] - first[2]) * (b[1] - first[1]))
        two = [p for p in itertools.combinations(far, 2) if math.dist(p[0][1:], p[1][1:]) >= apart]
        best = max(two, key=lambda p: area(*p), default=None)
        if best and area(*best) >= apart * apart:
            chosen += sorted(best, key=lambda s: math.dist(s[1:], first[1:]))
        else:
            chosen.append(max(far, key=lambda s: math.dist(s[1:], first[1:])))
    return chosen


def is_mark(row):
    return "FIDUCIAL" in row[2].upper() or re.fullmatch(r"FID\d*", row[0].upper()) is not None


class Library:
    """What a person chose for each part last time, and the sizes they gave."""

    def __init__(self, cfg, path=None):
        self.cfg, self.path = cfg, path
        self.fixed = set(cfg.footprints)      # measured sizes from the settings file win
        self.parts = read_json(path, {}) if path else {}
        if not isinstance(self.parts, dict):
            self.parts = {}
        for name, chosen in self.parts.items():
            self._size(name.split("|")[-1], chosen.get("size"))

    def _size(self, package, size):
        name = short(package).upper()
        if size and name not in self.fixed:
            self.cfg.footprints[name] = tuple(size)

    def draft(self, text, loading, inches=False):
        """What the file holds and what still has to be decided. Changes nothing."""
        cfg, rows, notes = self.cfg, read(text, inches), []
        top = [r for r in rows if r[6] == "top"]
        below = len(rows) - len(top)
        if not top:
            raise JobFileError("every part is on the bottom side; only the top side can be read so far")
        if below:
            notes.append("%d part%s on the bottom side left out" % (below, "s" * (below != 1)))
        spots = [(r[0], r[3], r[4]) for r in top if is_mark(r)]
        parts = [r for r in top if not is_mark(r) and not r[2].upper().startswith(NOT_PARTS)]
        if not parts:
            raise JobFileError("the file has no parts to place")
        if min(r[3] for r in top) < 0 or min(r[4] for r in top) < 0:
            raise JobFileError("some positions are negative, so the file's origin isn't the board's corner. " + ORIGIN)
        width, depth = (max(r[i] for r in top) - min(r[i] for r in top) for i in (3, 4))
        if not text.lstrip("\ufeff").startswith("#") and not inches and len(top) > 3 and max(width, depth) < 8:
            notes.append("The whole board is only %.1f mm across. Was the file exported in inches?" % max(width, depth))
        marks = pick_marks(spots, cfg.mark_apart_mm)
        if not marks:
            notes.append("No fiducials were found, so the board's position won't be checked. Add marks to the job by hand if the board has any")
        elif len(marks) == 1:
            notes.append("Only one usable fiducial, which can't show a turned board")
        groups = collections.OrderedDict()
        for ref, value, package, *_ in parts:
            groups.setdefault((value, package), []).append(ref)
        return {"groups": [self._suggest(v, p, refs, loading) for (v, p), refs in groups.items()],
                "marks": [{"name": n, "x": x, "y": y} for n, x, y in marks], "notes": notes,
                "slots": sorted(cfg.feeders)}

    def _suggest(self, value, package, refs, loading):
        name, cfg = short(package), self.cfg
        before = self.parts.get(value + "|" + package, {})
        slot = next((s for s in sorted(loading.loaded) if loading.holds(s, value, name)), None)
        if slot is None and before.get("slot") in cfg.feeders and before["slot"] not in loading.loaded:
            slot = before["slot"]
        if slot is None:                      # the slot the Load page suggests. A job still waits until the reel is confirmed
            slot = next((w["slot"] for w in loading.to_load([]) if (w["part"], w["footprint"]) == (value, name)), None)
        size = cfg.footprints.get(name.upper()) or size_of(package)
        big = bool(size) and max(size) > cfg.big_part_mm
        return {"value": value, "package": package, "footprint": name, "designators": refs, "slot": slot,
                "nozzle": before.get("nozzle", 1), "mode": before.get("mode", 4 if big else 3), "height": before.get("height", 0.0),
                "size": list(size) if size else None, "size_known": name.upper() in cfg.footprints}

    def build(self, text, groups, marks=None, inches=False, loading=None):
        """The YY1 placement file, with what a person decided for each group."""
        draft = self.draft(text, loading, inches)
        marks = [(m["x"], m["y"]) for m in draft["marks"]] if marks is None else marks
        chosen = {(g["value"], g["package"]): g for g in groups}
        for g in draft["groups"]:
            name = "%s %s" % (g["value"], g["footprint"])
            c = chosen.get((g["value"], g["package"]))
            if c is None:
                raise JobFileError("nothing was decided for " + name)
            if c["slot"] is None:
                continue
            if c["slot"] not in self.cfg.feeders:
                raise JobFileError("%s: no slot %s" % (name, c["slot"]))
            if c["nozzle"] not in (1, 2) or c["mode"] not in MODES or not 0 <= c["height"] <= 12:
                raise JobFileError("%s: nozzle, check or height is out of range" % name)
            size = c.get("size") or g["size"]
            if c["mode"] in (1, 3, 4) and not size:
                raise JobFileError("%s: the camera needs its size, or choose a check without the camera" % name)
            if size and not all(0 < v <= 50 for v in size):
                raise JobFileError("%s: the size is out of range" % name)
            c["size"] = size
        used = collections.defaultdict(set)
        for c in chosen.values():
            if c["slot"] is not None:
                used[c["slot"]].add((c["value"], short(c["package"])))
        for slot, what in used.items():
            if len(what) > 1:
                raise JobFileError("slot %d has two different parts: %s" % (slot, " and ".join(sorted(w[0] for w in what))))
        if not used:
            raise JobFileError("choose a slot for at least one part")
        out = io.StringIO()
        rows = csv.writer(out, lineterminator="\n")
        rows.writerows([["NEODEN", "YY1", "P&P FILE"], ["PanelizedPCB", "UnitLength", 0, "UnitWidth", 0, "Rows", 1, "Columns", 1],
                        ["Fiducial"] + [v for n in range(1, 4) for a, axis in enumerate("XY")
                                        for v in ("%d-%s" % (n, axis), marks[n - 1][a] if n <= len(marks) else 0)] +
                        ["OverallOffsetX", 0, "OverallOffsetY", 0], HEADER])
        todo = []
        for ref, value, package, x, y, turn, side in read(text, inches):
            c = chosen.get((value, package))
            if side != "top" or not c or is_mark((ref, value, package)) or package.upper().startswith(NOT_PARTS):
                continue
            size, off = c.get("size"), c["slot"] is None
            big = bool(size) and max(size) > self.cfg.big_part_mm
            pick = place = c["height"]
            if not off:
                pick += self.cfg.feeders[c["slot"]].surface
                place += self.cfg.board_height
                if not all(0 <= z <= 12 and z < self.cfg.touch_depth for z in (pick, place)):
                    raise JobFileError("%s: surface plus thickness exceeds travel" % ref)
            todo.append(((off, big, c["nozzle"], c["slot"] or 0),
                         [ref, value, short(package), x, y, turn, c["nozzle"], c["slot"] or 0, 50 if big else 100,
                          round(pick, 4), round(place, 4), c["mode"], int(off)]))
        rows.writerows(row for _, row in sorted(todo, key=lambda t: t[0]))      # big parts last, so nothing passes over them
        return out.getvalue()

    def remember(self, groups):
        for c in groups:
            if c["slot"] is not None:
                self.parts[c["value"] + "|" + c["package"]] = {k: c[k] for k in ("slot", "nozzle", "mode", "height", "size")}
                self._size(c["package"], c["size"])
        if self.path:
            write_json(self.path, self.parts)
