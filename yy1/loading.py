"""What a job needs in each slot, and what a person says is loaded.

Nothing here is measured: the YY1 cannot tell what is in a feeder.
"""
import threading
from pathlib import Path

from .machine import MachineError
from .store import read_json, write_json


class Loading:
    def __init__(self, cfg, path=None):
        self.cfg, self.path = cfg, Path(path) if path else None
        self._lock = threading.Lock()
        self.loaded = {}                      # slot: {"part", "footprint", "left"}; left is None if nobody counted
        self.used = {}                        # tray slot: pockets emptied
        if self.path:
            saved = read_json(self.path, {})
            slots = saved.get("slots", {k: v for k, v in saved.items() if k.isdigit()})     # older files had only the slots
            self.loaded = {int(k): {"left": None, **v} for k, v in slots.items()}
            self.used = {int(k): v for k, v in saved.get("used", {}).items()}

    def attach(self, machine):
        """Count what the machine takes, and tell it which tray pockets were already empty."""
        machine.used.update({slot: n for slot, n in self.used.items() if slot in self.cfg.feeders})
        machine.on_stock = self.taken

    def taken(self, slot, count, used):
        with self._lock:
            entry = self.loaded.get(slot)
            if self.cfg.feeders[slot].kind != "tape":
                self.used[slot] = used
            elif entry and entry["left"] is not None:
                entry["left"] = max(0, entry["left"] - count)
            else:
                return
            self._save()

    def left(self, slot):
        """Parts still in a slot, or None if unknown."""
        f = self.cfg.feeders[slot]
        if f.kind != "tape":
            return f.rows * f.columns - self.used.get(slot, 0)
        return (self.loaded.get(slot) or {}).get("left")

    def _save(self):
        if self.path:
            write_json(self.path, {"slots": self.loaded, "used": self.used})

    def set(self, slot, part, footprint="", left=None):
        """Say what is in a slot. Without a count, the old one stays if the part is the same."""
        if slot not in self.cfg.feeders:
            raise MachineError("no feeder %s in the config" % slot)
        with self._lock:
            old = self.loaded.get(slot, {})
            if left is None and (old.get("part"), old.get("footprint")) == (part, footprint):
                left = old["left"]
            self.loaded[slot] = {"part": part, "footprint": footprint, "left": left}
            self._save()

    def clear(self, slot):
        with self._lock:
            self.loaded.pop(slot, None)
            self._save()

    def needs(self, job):
        """One entry per slot the job uses, in slot order."""
        slots = {}
        for i, p in enumerate(job.file.placements if job else ()):
            if p.skip:
                continue
            f = self.cfg.feeders[p.feeder]
            entry = slots.setdefault(p.feeder, {
                "slot": p.feeder, "part": p.comment, "footprint": p.footprint, "count": 0, "to_go": 0, "nozzle": p.head or 1,
                "kind": f.kind, "angle": f.angle, "advance": abs(f.drag), "conflict": False})
            entry["count"] += 1
            entry["to_go"] += i >= job.index
            entry["conflict"] |= (p.comment, p.footprint) != (entry["part"], entry["footprint"])
        for entry in slots.values():
            there = self.loaded.get(entry["slot"], {})
            entry["loaded"] = (there.get("part"), there.get("footprint")) == (entry["part"], entry["footprint"])
            entry["left"] = self.left(entry["slot"]) if entry["loaded"] else None
        return [slots[k] for k in sorted(slots)]

    def warnings(self, job):
        """Slots that will run out, or nearly, before the job ends. Missed picks use up more than this knows."""
        out = []
        for n in self.needs(job) if job and job.state not in ("done", "stopped", "cancelled") else ():
            if n["left"] is None or not n["to_go"]:
                continue
            spare = n["left"] - n["to_go"]
            if spare < 0:
                out.append("Slot %d runs out %d part%s early" % (n["slot"], -spare, "s" * (spare != -1)))
            elif spare < self.cfg.reel_spare and n["kind"] == "tape":
                out.append("Slot %d has only %d spare" % (n["slot"], spare))
        return out

    def as_dict(self, job):
        return {"job": job.id if job else None, "needs": self.needs(job),
                "loaded": {str(k): v for k, v in sorted(self.loaded.items())}}
