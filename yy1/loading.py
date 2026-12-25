"""What a job needs in each slot, and what a person says is loaded.

Nothing here is measured: the YY1 cannot tell what is in a feeder.
"""
import json
import os
import threading
from pathlib import Path

from .machine import MachineError


class Loading:
    def __init__(self, cfg, path=None):
        self.cfg, self.path = cfg, Path(path) if path else None
        self._lock = threading.Lock()
        self.loaded = {}                      # slot: {"part", "footprint"}
        if self.path and self.path.exists():
            self.loaded = {int(k): v for k, v in json.loads(self.path.read_text()).items()}

    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fresh = self.path.with_suffix(".new")
            fresh.write_text(json.dumps(self.loaded, indent=1))
            os.replace(fresh, self.path)

    def set(self, slot, part, footprint=""):
        if slot not in self.cfg.feeders:
            raise MachineError("no feeder %s in the config" % slot)
        with self._lock:
            self.loaded[slot] = {"part": part, "footprint": footprint}
            self._save()

    def clear(self, slot):
        with self._lock:
            self.loaded.pop(slot, None)
            self._save()

    def needs(self, job):
        """One entry per slot the job uses, in slot order."""
        slots = {}
        for p in job.file.placements if job else ():
            if p.skip:
                continue
            f = self.cfg.feeders[p.feeder]
            entry = slots.setdefault(p.feeder, {
                "slot": p.feeder, "part": p.comment, "footprint": p.footprint, "count": 0, "nozzle": p.head or 1,
                "kind": f.kind, "angle": f.angle, "advance": abs(f.drag), "conflict": False})
            entry["count"] += 1
            entry["conflict"] |= (p.comment, p.footprint) != (entry["part"], entry["footprint"])
        for entry in slots.values():
            entry["loaded"] = self.loaded.get(entry["slot"]) == {"part": entry["part"], "footprint": entry["footprint"]}
        return [slots[k] for k in sorted(slots)]

    def as_dict(self, job):
        return {"job": job.id if job else None, "needs": self.needs(job),
                "loaded": {str(k): v for k, v in sorted(self.loaded.items())}}
