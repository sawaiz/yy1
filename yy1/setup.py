"""Offline geometry entry. The touchscreen edits numbers, never jogs the machine."""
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
        BASE.append((key + "." + axis, label + " " + axis, lo, limit))


class Setup:
    def __init__(self, cfg, folder=None):
        self.cfg = cfg
        self.path = Path(folder) / "geometry.json" if folder else None
        self.steps = BASE.copy()
        for slot, f in sorted(cfg.feeders.items()):
            for name, label, low, high in [
                ("x", "First pick X", 0, 364), ("y", "First pick Y", 0, 368),
                ("surface", "Support above bed", 0, 12), ("angle", "Part rotation (degrees)", -180, 180),
            ] + ([("drag", "Signed tape advance", -13, 13)] if f.kind == "tape" else
                 [("pitch_" + a, "Pocket spacing " + a.upper(), -368, 368)
                  for a, count in (("x", f.columns), ("y", f.rows)) if count > 1]):
                self.steps.append((f"{slot}.{name}", f"Slot {slot}  {label}", low, high))
        self.at = 0
        self.saved = {}
        self.draft = None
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
        self.at = next((i for i, s in enumerate(self.steps) if s[0] not in self.saved), 0)
        if self.ready:
            self.apply()

    def layout(self):
        return [[n, f.kind, f.rows, f.columns, f.peel] for n, f in sorted(self.cfg.feeders.items())]

    def valid(self, key, value):
        return value != 0 or not key.endswith((".drag", ".pitch_x", ".pitch_y"))

    @property
    def ready(self):
        return len(self.saved) == len(self.steps) and not self.error()

    def error(self):
        if len(self.saved) != len(self.steps):
            return "Finish measurements on Machine / Setup"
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
        return {"ready": self.ready, "error": self.error(), "fields": [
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
            if self.path:
                write_json(self.path, {**updated, "layout": self.layout()})
            self.saved = updated
            if self.ready:
                self.apply()
            self.at = (self.at + 1) % len(self.steps)
        else:
            old = self.saved.get(key, 0) if self.draft is None else self.draft
            self.draft = round(max(low, min(high, old + float(action))), 3)
            return
        self.draft = None
