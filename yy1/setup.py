"""Offline geometry entry. The touchscreen edits numbers, never jogs the machine."""
import math
from pathlib import Path

from .store import read_json, write_json

RELEASE = "0.9"
# Values are measured from the machine origin, or from the bed for heights.
BASE = [
    ("touch_depth", "Depth from level to bare bed", .01, 20.3),
    ("board_height", "PCB surface above bed", 0, 12),
]
for key, label, lo in (("board_origin", "Board lower left", 0), ("board_size", "Board size", .01),
                       ("up_camera", "Up-camera centre", 0), ("waste", "Waste box centre", 0),
                       ("needle_offset", "Needle offset from camera", -364),
                       ("head1", "Nozzle 1 offset from camera", -364), ("head2", "Nozzle 2 offset from camera", -364)):
    for axis, limit in zip("XY", (364, 368)):
        low = -60 if key == "up_camera" else lo           # the camera sits left of the down-camera's zero
        BASE.append((key + "." + axis, label + " " + axis, low, limit))


class Setup:
    def __init__(self, cfg, folder=None):
        self.cfg = cfg
        self.path = Path(folder) / "geometry.json" if folder else None
        self.steps = BASE.copy()
        for slot, f in sorted(cfg.feeders.items()):
            for name, label, low, high in [
                ("x", "First pick X", -60, 364), ("y", "First pick Y", 0, 372),
                ("surface", "Support above bed", 0, 12), ("angle", "Part rotation (degrees)", -180, 180),
            ] + ([("drag", "Usual tape advance, signed", -12, 12), ("hole_x", "Sprocket hole X", -60, 364),
                    ("hole_y", "Sprocket hole Y", 0, 372)] if f.kind == "tape" else
                 [("pitch_" + a, "Pocket spacing " + a.upper(), -368, 368)
                  for a, count in (("x", f.columns), ("y", f.rows)) if count > 1]):
                self.steps.append((f"{slot}.{name}", f"Slot {slot}  {label}", low, high))
        self.at = 0
        self.saved = {}
        self.draft = None
        self.unchecked = False             # filled in from NeoDen's calibration, but not looked at yet
        self.seen = {}                     # slot: how far the real one is from the stored one
        self.restore()

    def restore(self):
        data = read_json(self.path, {}) if self.path else {}
        if not isinstance(data, dict):
            return
        if data.get("layout") != self.layout():
            return
        for key, _, lo, hi in self.steps:
            value = data.get(key)
            if type(value) in (float, int) and lo <= value <= hi and self.valid(key, value):
                self.saved[key] = value
        self.unchecked = bool(data.get("unchecked"))
        seen = data.get("seen")
        for n, v in seen.items() if self.unchecked and isinstance(seen, dict) else ():      # the first slot, checked before a restart
            if n.isdigit() and isinstance(v, list) and len(v) == 4 and all(type(x) in (float, int) for x in v):
                self.seen[int(n)] = tuple(v)
        self.at = next((i for i, s in enumerate(self.steps) if s[0] not in self.saved), 0)
        if self.ready:
            self.apply()

    def _write(self, saved, unchecked):
        if self.path:
            write_json(self.path, {**saved, "unchecked": unchecked, "layout": self.layout(),
                                   "seen": {str(n): v for n, v in self.seen.items()} if unchecked else {}})
        self.saved, self.unchecked = saved, unchecked
        if self.ready:
            self.apply()

    def fill(self, values):
        """Take over a whole set of values that nobody has checked on this machine yet."""
        wrong = [k for k, _, lo, hi in self.steps if k in values and not (lo <= values[k] <= hi and self.valid(k, values[k]))]
        if wrong:
            raise ValueError("out of range: " + ", ".join(wrong))
        self.seen, self.draft = {}, None
        self._write(dict(values), True)
        self.at = next((i for i, s in enumerate(self.steps) if s[0] not in self.saved), 0)

    def check(self, slot, x, y):
        """The down-camera is at x, y with its crosshair on this slot's pick point.

        Two slots far apart have to be off by the same amount. That amount then corrects every position on the bed.
        """
        if not self.unchecked:
            raise ValueError("the positions are already checked")
        if not self.slot_ready(slot):
            raise ValueError("slot %d has no position to check" % slot)
        px, py = self.saved["%d.x" % slot], self.saved["%d.y" % slot]
        dx, dy = x - px, y - py
        # Small parts sit only 2 mm apart on a tape, so a large difference may be the wrong part. A far slot that is off by the same rules that out.
        far = [s for n, s in self.seen.items() if n != slot and math.dist(s[2:], (px, py)) >= 200]
        if max(abs(dx), abs(dy)) > (2.5 if any(math.dist(s[:2], (dx, dy)) <= .4 for s in far) else 1.5):
            raise ValueError("slot %d should be near X %.1f, Y %.1f. This is %.1f mm away: is it the right slot and pocket?" % (slot, px, py, max(abs(dx), abs(dy))))
        self.seen[slot] = (dx, dy, px, py)
        a = self.seen[slot]
        for other, b in self.seen.items():
            if math.dist(a[2:], b[2:]) < 200:
                continue
            if math.dist(a[:2], b[:2]) > .4:
                raise ValueError("slots %d and %d don't agree: %.2f mm apart. Look at both again" % (other, slot, math.dist(a[:2], b[:2])))
            by = [(p + q) / 2 for p, q in zip(a[:2], b[:2])]
            self._write(self._moved(*by), False)
            return "positions checked with slots %d and %d, and moved by X %.2f, Y %.2f" % (other, slot, *by)
        self._write(self.saved, True)              # so a restart does not forget it
        return "slot %d is off by X %.2f, Y %.2f. Now one at least 200 mm away" % (slot, dx, dy)

    def point(self, slot, what):
        """Where the camera looks at a slot's pick point ("pickup") or sprocket hole ("hole"), or None if not known."""
        x, y = ("x", "y") if what == "pickup" else ("hole_x", "hole_y")
        x, y = self.saved.get("%d.%s" % (slot, x)), self.saved.get("%d.%s" % (slot, y))
        return None if x is None or y is None else (x, y)

    def correct(self, slot, what, x, y):
        """The crosshair is on this one slot's pick point or sprocket hole: move only that."""
        if self.unchecked:
            raise ValueError("check the pickup points of two slots first. That corrects every slot at once")
        there = self.point(slot, what)
        if not there or not self.slot_ready(slot):
            raise ValueError("slot %d has no position to correct" % slot)
        dx, dy = x - there[0], y - there[1]
        if max(abs(dx), abs(dy)) > 1.5:           # holes are 4 mm apart and parts as little as 2
            raise ValueError("slot %d: that is %.1f mm from the stored place. Is it the right slot and %s?" % (slot, max(abs(dx), abs(dy)), what if what == "hole" else "part"))
        keys = ("x", "y") if what == "pickup" else ("hole_x", "hole_y")
        self._write({**self.saved, **{"%d.%s" % (slot, k): round(v, 3) for k, v in zip(keys, (x, y))}}, False)
        return "slot %d: %s moved by X %.2f, Y %.2f" % (slot, "pickup point" if what == "pickup" else "sprocket hole", dx, dy)

    def _moved(self, dx, dy):
        out = dict(self.saved)
        for key in out:
            name, _, axis = key.partition(".")
            if name.isdigit() and axis in ("x", "hole_x") or key in ("up_camera.X", "board_origin.X", "waste.X"):
                out[key] = round(out[key] + dx, 3)
            elif name.isdigit() and axis in ("y", "hole_y") or key in ("up_camera.Y", "board_origin.Y", "waste.Y"):
                out[key] = round(out[key] + dy, 3)
        return out

    def slot_ready(self, slot):
        keys = [key for key, *_ in self.steps if key.partition(".")[0] == str(slot)]
        return bool(keys) and all(k in self.saved for k in keys)

    def missing(self):
        """What has to be entered before any job: the base values. Slots only matter to jobs that use them."""
        return [label for key, label, *_ in BASE if key not in self.saved]

    def layout(self):
        return [[n, f.kind, f.rows, f.columns, f.peel] for n, f in sorted(self.cfg.feeders.items())]

    def valid(self, key, value):
        return value != 0 or not key.endswith((".drag", ".pitch_x", ".pitch_y"))

    @property
    def ready(self):
        return not self.error()

    def error(self):
        if self.missing() or not any(self.slot_ready(n) for n in self.cfg.feeders):
            return "Finish measurements on Machine / Setup"
        if self.unchecked:
            return "Check two slots on the web page: Move / Check a slot"
        for axis, limit in zip("XY", (self.cfg.x_max, self.cfg.y_max)):
            if self.saved["board_origin."+axis] + self.saved["board_size."+axis] > limit:
                return "Board exceeds travel on " + axis
        if any(v >= self.saved["touch_depth"] for k, v in self.saved.items() if k.endswith(".surface") or k == "board_height"):
            return "Surface above nozzle travel"
        return ""

    def apply(self):
        for key, value in self.saved.items():
            name, _, axis = key.partition(".")
            if name.isdigit():
                if self.slot_ready(int(name)):
                    setattr(self.cfg.feeders[int(name)], axis, value)
            elif not axis:
                setattr(self.cfg, name, value)
            elif axis == "X":
                xy = (value, self.saved[name + ".Y"])
                if name.startswith("head"):
                    self.cfg.nozzle_offsets[int(name[-1])] = xy
                else:
                    setattr(self.cfg, name, xy)
        self.cfg.calibrated = True

    def summary(self):
        slots = sorted(self.cfg.feeders)
        return {"ready": self.ready, "error": self.error(), "missing": self.missing(), "unchecked": self.unchecked,
                "slots_ready": [n for n in slots if self.slot_ready(n)], "slots_visible": [n for n in slots if self.slot_ready(n) and .5 <= self.saved["%d.x" % n] <= 363 and .5 <= self.saved["%d.y" % n] <= 367],
                "slots_missing": [n for n in slots if not self.slot_ready(n)],
                "seen": {str(n): [round(v, 2) for v in d[:2]] for n, d in self.seen.items()}, "fields": [
            {"label": label, "value": self.saved.get(key)} for key, label, *_ in self.steps]}

    def lines(self):
        key, label, low, high = self.steps[self.at]
        value = self.draft if self.draft is not None else self.saved.get(key)
        return {"setup_name": f"{self.at+1}/{len(self.steps)}   {label}",
                "setup_value": "Enter measurement" if value is None else "%g" % value,
                "setup_help": f"Range {low:g} to {high:g}   /   " + (self.error() or "Setup complete")}

    def edit(self, action):
        key, _, low, high = self.steps[self.at]
        if action in ("prev", "next"):
            self.at = (self.at + (1 if action == "next" else -1)) % len(self.steps)
        elif action == "save":
            value = self.draft if self.draft is not None else self.saved.get(key)
            if value is None or not low <= value <= high or not self.valid(key, value):
                raise ValueError("Enter a valid measurement")
            updated = {**self.saved, key: value}
            self._write(updated, self.unchecked)
            self.at = (self.at + 1) % len(self.steps)
        else:
            old = self.saved.get(key, 0) if self.draft is None else self.draft
            self.draft = round(max(low, min(high, old + float(action))), 3)
            return
        self.draft = None
