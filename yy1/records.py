"""What happened to every part a job tried to place, and what that says about nozzles and feeders."""
import collections
import json
import math
import os
import threading
import time
from pathlib import Path

from .sim import rotate

COLUMNS = ("time", "job", "designator", "part", "footprint", "slot", "head", "nozzle", "result", "misses",
           "x", "y", "turn", "width", "height", "confidence", "doubt")   # doubt: one photo wasn't enough
KEEP = 5000                      # rows in memory
MAX_FILE = 5_000_000             # bytes; then the file becomes the .old one
RECENT, ENOUGH = 50, 20          # picks looked at per slot, and how many it takes to say anything


class Records:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self.rows = collections.deque(maxlen=KEEP)
        self._trends = (None, [])
        self.count = 0
        if self.path and self.path.exists():
            with open(self.path) as handle:
                for line in handle:
                    try:
                        row = json.loads(line)
                        self.rows.append({k: row.get(k) for k in COLUMNS})
                    except (ValueError, AttributeError):
                        continue              # half a line from a power cut

    def add(self, **row):
        row = {"time": round(time.time(), 1), **row}
        with self._lock:
            self.rows.append({k: row.get(k) for k in COLUMNS})
            self.count += 1
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if self.path.exists() and self.path.stat().st_size > MAX_FILE:
                    os.replace(self.path, self.path.with_suffix(".old"))
                torn = self.path.exists() and self.path.stat().st_size and not self._ends_well()
                with open(self.path, "a") as handle:
                    handle.write("\n" * bool(torn) + json.dumps(self.rows[-1]) + "\n")

    def _ends_well(self):
        with open(self.path, "rb") as handle:
            handle.seek(-1, os.SEEK_END)
            return handle.read(1) == b"\n"

    def many_looks(self, part, footprint, cfg):
        """Does this part need the full check too often for one photo to be worth trying?"""
        with self._lock:
            return doubts(self.rows, cfg).get((part, footprint), (0, 0, False))[2]

    def trust_again(self, part, footprint):
        """Start counting afresh, for example after the camera was cleaned."""
        self.add(part=part, footprint=footprint, result="looks reset")

    def latest(self, count=200):
        with self._lock:
            return list(self.rows)[-count:]

    def trends(self, cfg):
        with self._lock:
            if self._trends[0] == self.count:
                return self._trends[1]
            rows, count = list(self.rows), self.count
        found = trends(rows, cfg)
        self._trends = (count, found)
        return found


def doubts(rows, cfg):
    """{(part, footprint): (photos in doubt, photos, full check by default)} of the latest photos.

    A part on full checks takes no more photos, so it stays there until a person starts its count again.
    """
    seen = collections.defaultdict(lambda: collections.deque(maxlen=RECENT))
    for r in rows:
        key = r.get("part"), r.get("footprint")
        if r["result"] == "looks reset":
            seen[key].clear()
        elif r.get("doubt") is not None:
            seen[key].append(r["doubt"])
    return {k: (sum(v), len(v), len(v) >= cfg.doubt_least and sum(v) > cfg.doubt_share * len(v)) for k, v in seen.items()}


def trends(rows, cfg):
    """Warnings, each saying whether the nozzle or the feeder is the likelier cause.

    A nozzle that does badly in several slots is suspected itself; otherwise the slot is.
    """
    pairs = collections.defaultdict(list)
    for r in rows:
        if r["slot"] is not None:
            pairs[r["nozzle"], r["slot"]].append(r)
    pairs = {k: v[-RECENT:] for k, v in pairs.items() if len(v) >= ENOUGH}
    out = [{"what": "looks", "part": part, "footprint": footprint, "slots": [],
            "text": "%s (%s) is now always checked with several looks: one photo wasn't enough for %d of the last %d" % (part, footprint, bad, n)}
           for (part, footprint), (bad, n, many) in doubts(rows, cfg).items() if many]

    def judge(values, too_much, of_slot, of_nozzle):
        for nozzle in sorted({n for n, _ in values}):
            mine = {slot: v for (n, slot), v in values.items() if n == nozzle}
            bad = {slot: v for slot, v in mine.items() if too_much(v)}
            whole = of_nozzle(list(bad.values())) if len(bad) >= 2 and 2 * len(bad) >= len(mine) else None
            if whole:
                out.append({"what": "nozzle", "nozzle": nozzle, "slots": sorted(bad),
                            "text": "%s %s in slots %s. Probably the nozzle: %s" % (nozzle, whole[0], ", ".join(map(str, sorted(bad))), whole[1])})
            else:
                for slot in sorted(bad):
                    out.append({"what": "slot", "nozzle": nozzle, "slots": [slot], "text": "Slot %d: %s" % (slot, of_slot(bad[slot]))})

    judge({k: (sum(r["misses"] or 0 for r in v), sum(r["misses"] or 0 for r in v) + sum(r["result"] != "not picked" for r in v)) for k, v in pairs.items()},
          lambda v: v[0] >= 3 and v[0] >= cfg.warn_miss_rate * v[1],
          lambda v: "%d of the last %d picks missed. Probably the feeder: check the tape, its cover and the pick position" % v,
          lambda _: ("misses picks", "clean it and look at its tip"))
    judge({k: (sum(r["result"] == "rejected" for r in v), len(v)) for k, v in pairs.items()},
          lambda v: v[0] >= 3 and v[0] >= cfg.warn_miss_rate * v[1],
          lambda v: "the camera rejected %d of the last %d parts. Check that the right part is loaded and its size is right" % v,
          lambda _: ("has parts rejected by the camera", "clean it and look at its tip"))

    def middle(v):
        # Turned back to the angle the part was picked at, so that a feeder's error always points the same way.
        seen = [r for r in v if r["x"] is not None]
        return tuple(sum(r[a] for r in seen) / len(seen) for a in "xy") if len(seen) >= ENOUGH else (0.0, 0.0)

    def shared(v):
        x, y = (sum(p[i] for p in v) / len(v) for i in (0, 1))
        return ("holds parts %.2f mm off centre" % math.hypot(x, y), "it may be bent, or its position needs measuring again") \
            if math.hypot(x, y) > cfg.warn_offset_mm else None      # different directions: not the nozzle
    judge({k: middle(v) for k, v in pairs.items()}, lambda v: math.hypot(*v) > cfg.warn_offset_mm,
          lambda v: "parts are picked %.2f mm off centre on average (x %.2f, y %.2f). Correct its pick position" % (math.hypot(*v), *v), shared)
    return out


def as_picked(measured):
    """A measurement as a row: position from the nozzle's centre, seen with the nozzle at the angle it picked at."""
    if not measured:
        return {}
    x, y = rotate(measured["x"], measured["y"], -measured["nozzle_angle"])
    width, height = measured.get("size") or (None, None)
    return {"x": round(x, 4), "y": round(y, 4), "width": width and round(width, 3), "height": height and round(height, 3),
            "confidence": round(measured["confidence"], 3)}
