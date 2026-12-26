"""Read the YY1's own placement file.

Format reference: github.com/koupypavel/neoden_yy1_converter docs/TECHNICAL.md
"""
import csv
import io
import math
from dataclasses import asdict, dataclass

HEADER = ["Designator", "Comment", "Footprint", "Mid X(mm)", "Mid Y(mm)", "Rotation", "Head",
          "FeederNo", "Mount Speed(%)", "Pick Height(mm)", "Place Height(mm)", "Mode", "Skip"]
MODES = {0: "none", 1: "camera", 2: "vacuum", 3: "camera and vacuum", 4: "big IC camera"}


class JobFileError(ValueError):
    pass


@dataclass
class Placement:
    designator: str
    comment: str
    footprint: str
    x: float
    y: float
    rotation: float
    head: int
    feeder: int
    speed: float
    pick_height: float
    place_height: float
    mode: int
    skip: bool

    def as_dict(self):
        return asdict(self)

    @property
    def uses_camera(self):
        return self.mode in (1, 3, 4)

    @property
    def uses_vacuum_check(self):
        return self.mode in (2, 3)


@dataclass
class JobFile:
    placements: list
    marks: tuple = ()               # (x, y) of up to three board marks
    offset: tuple = (0.0, 0.0)
    nozzle_changes: tuple = ()      # (before component number, head, drop, pick up)


def number(text, line, name):
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise JobFileError("line %d: %s is not a number: %r" % (line, name, text))
    return value


def parse(text):
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text.lstrip("\ufeff")))]
    if not rows or rows[0][:2] != ["NEODEN", "YY1"]:
        raise JobFileError("not a YY1 file: it must start with NEODEN,YY1")
    placements, changes, marks, offset, started, seen = [], [], (), (0.0, 0.0), False, set()
    for line, row in enumerate(rows[1:], 2):
        if not any(row):
            continue
        if started:
            if len(row) < 13:
                raise JobFileError("line %d: expected 13 columns, got %d" % (line, len(row)))
            values = [number(v, line, n) for v, n in zip(row[3:13], HEADER[3:])]
            x, y, rotation, head, feeder, speed, pick, place, mode, skip = values
            if not feeder.is_integer():
                raise JobFileError("line %d: feeder must be a whole number" % line)
            if head not in (0, 1, 2):
                raise JobFileError("line %d: head must be 0, 1 or 2" % line)
            if mode not in MODES:
                raise JobFileError("line %d: mode must be 0 to 4" % line)
            if not 1 <= speed <= 100 or not 0 <= pick <= 12 or not 0 <= place <= 12:
                raise JobFileError("line %d: speed or height out of range" % line)
            if row[0] in seen:
                raise JobFileError("line %d: %s appears twice" % (line, row[0]))
            seen.add(row[0])
            placements.append(Placement(row[0], row[1], row[2], x, y, rotation, int(head),
                                        int(feeder), speed, pick, place, int(mode), bool(skip)))
        elif row[0] == "PanelizedPCB":
            named = dict(zip(row[1::2], row[2::2]))
            if named.get("Rows", "1") != "1" or named.get("Columns", "1") != "1":
                raise JobFileError("panels are not supported yet; use one board per file")
        elif row[0] == "Fiducial":
            named = dict(zip(row[1::2], row[2::2]))
            # NeoDen has one mark, and 0, 0 means none. 2-X to 3-Y are ours.
            spots = [tuple(number(named.get("%d-%s" % (n, axis)) or "0", line, "%d-%s" % (n, axis)) for axis in "XY") for n in (1, 2, 3)]
            marks = tuple(s for s in spots if any(s))
            offset = tuple(number(named.get(k, "0"), line, k)
                           for k in ("OverallOffsetX", "OverallOffsetY"))
        elif row[0] == "NozzleChange":
            if len(row) < 9:
                raise JobFileError("line %d: short NozzleChange row" % line)
            if row[1] == "ON":
                change = [int(number(row[3], line, "component"))]
                for cell, word, most in ((row[4], "Head", 2), (row[6], "Station", 3), (row[8], "Station", 3)):
                    n = cell.strip()[len(word):]
                    if not cell.strip().startswith(word) or n not in [str(i + 1) for i in range(most)]:
                        raise JobFileError("line %d: %r should be %s1 to %s%d" % (line, cell, word, word, most))
                    change.append(int(n))
                changes.append(tuple(change))
        elif row[0] == "Designator":
            if row[:13] != HEADER:
                raise JobFileError("line %d: unexpected columns" % line)
            started = True
        else:
            raise JobFileError("line %d: unknown row %r" % (line, row[0]))
    if not placements:
        raise JobFileError("the file has no placements")
    return JobFile(placements, marks, offset, tuple(changes))
