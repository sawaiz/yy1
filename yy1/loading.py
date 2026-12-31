"""What a job needs in each slot, and what a person says is loaded.

Nothing here is measured: the YY1 cannot tell what is in a feeder.
"""
import threading
from pathlib import Path

from . import tapes
from .core import MachineError
from .stock import Stock, suits
from .store import LateFile, read_json


class Loading:
    def __init__(self, cfg, path=None):
        self.cfg, self.path = cfg, Path(path) if path else None
        self._lock = threading.Lock()
        self.loaded = {}                      # slot: {"part", "footprint", "left", "note", "tape"}; left is None if nobody counted
        self.shifted = set()                  # slots whose next sprocket hole is 2 mm further on, see Machine.feed
        self.used = {}                        # tray slot: pockets emptied
        self.wanted = []                      # {"part", "footprint", "count", "note"}: to load, whether or not a job needs it yet
        self.tapes = {}                       # "part|footprint": tape details a person gave, for the next reel
        self.ready = lambda slot: True        # whether a slot's position is known
        self.log = lambda kind, message: None
        self._file = LateFile(self.path, self._late) if self.path else None
        self.stock = Stock(self.path and self.path.with_name("stock.json"))
        if self.path:
            saved = read_json(self.path, {})
            self.loaded = {int(k): v for k, v in saved.get("slots", {}).items()}
            self.used = {int(k): v for k, v in saved.get("used", {}).items()}
            self.shifted = {int(s) for s in saved.get("shifted", ())}
            self.wanted, self.tapes = saved.get("wanted", []), saved.get("tapes", {})

    def attach(self, machine):
        """Count what the machine takes, and tell it which tray pockets were already empty."""
        machine.used.update({slot: n for slot, n in self.used.items() if slot in self.cfg.feeders})
        self.log = self.stock.log = machine.log
        machine.on_stock, machine.pitch = self.taken, self.pitch
        machine.shifted, machine.on_shift = self.shifted, self.save
        if machine.setup:
            machine.setup.tape = self.tape
        if machine.setup and not machine.link.simulated:
            self.ready = machine.setup.slot_ready

    def _late(self, error):
        self.log("error", "the parts count could not be saved: %s" % error)      # a full card must not stop a job

    def flush(self):
        """Wait until every count is on the card."""
        for file in (self._file, self.stock.file):
            if file:
                file.flush()

    def taken(self, slot, count, used):
        """The machine took parts. Saved a moment later, so that the head doesn't wait for the card."""
        with self._lock:
            entry = self.loaded.get(slot)
            if entry:
                self.stock.take(entry.get("stock"), count)
            if self.cfg.feeders[slot].kind != "tape":
                self.used[slot] = used
            elif entry and entry["left"] is not None:
                entry["left"] = max(0, entry["left"] - count)
            else:
                return
            if self._file:
                self._file.save_later(self._data())

    def left(self, slot):
        """Parts still in a slot, or None if unknown."""
        f = self.cfg.feeders[slot]
        if f.kind != "tape":
            return f.rows * f.columns - self.used.get(slot, 0)
        return (self.loaded.get(slot) or {}).get("left")

    def tape(self, slot):
        """What the tape in a slot is like, or None if nobody said what it holds."""
        v = self.loaded.get(slot)
        return v and tapes.describe(v["part"], v["footprint"], v["note"], v["tape"])

    def pitch(self, slot):
        """How far apart the parts are on the tape in a slot, or None if nobody said what it holds."""
        v = self.tape(slot)
        return v and v["pitch"]

    def set_needle(self, slot, shifted):
        """Where the next sprocket hole is: at the needle's stored place, or 2 mm further on."""
        if slot not in self.loaded or self.pitch(slot) != 2:
            raise MachineError("slot %d has no tape with parts 2 mm apart" % slot)
        with self._lock:
            (self.shifted.add if shifted else self.shifted.discard)(slot)
            self._save()

    def save(self):
        with self._lock:
            self._save()

    def _save(self):
        if self._file:
            self._file.save(self._data())

    def _data(self):
        return {"slots": self.loaded, "used": self.used, "shifted": sorted(self.shifted), "wanted": self.wanted, "tapes": self.tapes}

    def set(self, slot, part, footprint="", left=None, note=None, tape=None, stock=None):
        """Say what is in a slot. Without a count or note, the old ones stay if the part is the same."""
        if slot not in self.cfg.feeders:
            raise MachineError("no feeder %s in the config" % slot)
        if stock and stock not in self.stock.items:
            raise MachineError("no part %s in the library" % stock)
        with self._lock:
            old = self.loaded.get(slot, {})
            same = (old.get("part"), old.get("footprint")) == (part, footprint)
            if left is None and same:
                left = old["left"]
            if note is None:
                note = old.get("note", "") if same else ""
            if not same or tape:
                self.shifted.discard(slot)        # a new tape goes in with a hole at the needle's place
            stock = stock or (old.get("stock") if same else None)
            key = "%s|%s" % (part, footprint)
            known = (old.get("tape") if same and stock == old.get("stock") else None) or self.known_tape(part, footprint, stock)
            if tape:
                known = self.tapes[key] = {**(known or {}), **tape}
            self.loaded[slot] = {"part": part, "footprint": footprint, "left": left, "note": note, "tape": known}
            if stock:
                self.loaded[slot]["stock"] = stock
            self._save()

    def count(self, slot, left):
        """A person counted what is left in a slot. The library follows, so a part has one number and not two."""
        with self._lock:
            entry = self.loaded.get(slot)
            if not entry or self.cfg.feeders[slot].kind != "tape":
                raise MachineError("slot %d has no tape to count" % slot)
            old, entry["left"] = entry["left"], left
            item = self.stock.items.get(entry.get("stock"))
            if item and left is not None:
                if old is None:                   # never counted: take it that everything owned was on this reel
                    elsewhere = sum(v["left"] or 0 for s, v in self.loaded.items() if s != slot and v.get("stock") == item["id"])
                else:
                    elsewhere = max(0, item["qty"] - old)
                self.stock.set_count(item["id"], left + elsewhere)
            self._save()

    def known_tape(self, part, footprint, stock=None):
        """What is known about the reel. With a library part, that part's own tape, whatever a job calls it."""
        item = self.stock.items.get(stock)
        if item:
            return self.tapes.get("%s|%s" % (item["mpn"], item["footprint"])) or tapes.from_datasheet(item["mpn"])
        return self.tapes.get("%s|%s" % (part, footprint)) or tapes.from_datasheet(part)

    def holds(self, slot, part, footprint):
        """Is this what a person said is in the slot? A library reel also counts under the name a job gives it."""
        there = self.loaded.get(slot)
        if not there:
            return False
        item = self.stock.items.get(there.get("stock"))
        return (there["part"], there["footprint"]) == (part, footprint) or bool(item) and suits(item, part, footprint) == "same"

    def reels(self, part, footprint, stock=None):
        """Library parts that could be loaded for this, each with its own tape."""
        there = {v.get("stock") for v in self.loaded.values()}
        found = self.stock.options(part, footprint)
        return [{**o, "loaded": o["id"] in there, "tape": tapes.describe(o["description"], o["footprint"], "", self.known_tape(part, footprint, o["id"]))}
                for o in found if not stock or o["id"] == stock]

    def want(self, items):
        """Replace the list of parts to load."""
        with self._lock:
            self.wanted = [dict(i) for i in items]
            self._save()

    def fits(self, slot, tape):
        """Why a tape can't go into a slot, or None."""
        f = self.cfg.feeders.get(slot)
        if not f or f.kind != "tape":
            return "not a tape slot"
        if (tape.get("width") or 8) > f.width:
            return "too narrow for %g mm tape" % tape["width"]
        return None if self.ready(slot) else "its position isn't known yet"

    def free(self, tape, taken=()):
        """Empty slots that hold this tape: the narrowest that fit first, then from the front."""
        out = [s for s in self.cfg.feeders if s not in self.loaded and s not in taken and not self.fits(s, tape)]
        return sorted(out, key=lambda s: (self.cfg.feeders[s].width, self.cfg.feeders[s].y, s))

    def side(self, slot):
        """Where a slot is and which way its tape lies, from its stored positions."""
        f = self.cfg.feeders[slot]
        if f.kind != "tape":
            return {"side": None, "holes": None}
        side = "left" if f.drag > 0 else "right"
        behind = f.hole_y > f.y if f.hole_y is not None else side == "left"
        return {"side": side, "holes": "back" if behind else "front"}

    def to_load(self, needs):
        """What still has to go in: the job's parts first, then the list a person made."""
        taken, out = {n["slot"] for n in needs}, []
        there = {(v["part"], v["footprint"]) for v in self.loaded.values()}
        for n in needs:
            if n["loaded"] or not n["to_go"]:
                continue
            tape = tapes.describe(n["part"], n["footprint"], "", self.known_tape(n["part"], n["footprint"]))
            problem = None if n["kind"] != "tape" else self.fits(n["slot"], tape)
            if n["holds"]:
                problem = "it holds " + n["holds"]["part"]
            out.append({**{k: n[k] for k in ("part", "footprint", "count", "kind", "slot", "conflict")}, "note": "", "tape": tape, "problem": problem, "reels": self.reels(n["part"], n["footprint"]) if n["kind"] == "tape" else [],
                        "free": self.free(tape, taken) if n["kind"] == "tape" else [], "job": True})
        listed, given = {(n["part"], n["footprint"]) for n in needs} | there, set()
        for w in self.wanted:
            if (w["part"], w["footprint"]) in listed:
                continue
            tape = tapes.describe(w["part"], w["footprint"], w["note"], self.known_tape(w["part"], w["footprint"], w.get("stock")))
            free = self.free(tape, taken)
            slot = next((s for s in free if s not in given), free[0] if free else None)     # each part its own slot
            given.add(slot)
            out.append({**w, "kind": "tape", "conflict": False, "slot": slot, "tape": tape, "reels": self.reels(w["part"], w["footprint"], w.get("stock")),
                        "problem": None if free else "No free slot takes %g mm tape" % (tape.get("width") or 8), "free": free, "job": False})
        return out

    def clear(self, slot):
        with self._lock:
            self.loaded.pop(slot, None)
            self.shifted.discard(slot)
            self._save()

    def needs(self, job):
        """One entry per slot the job uses, in slot order."""
        entries = self._counts(job)
        for entry in entries:
            there = self.loaded.get(entry["slot"], {})
            entry["note"] = there.get("note", "") if entry["loaded"] else ""
            entry["tape"] = tapes.describe(entry["part"], entry["footprint"], entry["note"],
                                           there.get("tape") if entry["loaded"] else self.known_tape(entry["part"], entry["footprint"]))
            entry["holds"] = None if entry["loaded"] or not there else {"part": there["part"], "footprint": there["footprint"]}
        return entries

    def _counts(self, job):
        """The quick half of `needs`: how many parts each slot still has to give, and has. Asked for after every part."""
        slots = {}
        for i, p in enumerate(job.file.placements if job else ()):
            if p.skip:
                continue
            f = self.cfg.feeders[p.feeder]
            entry = slots.setdefault(p.feeder, {
                "slot": p.feeder, "part": p.comment, "footprint": p.footprint, "count": 0, "to_go": 0, "nozzle": p.head or 1,
                "kind": f.kind, "angle": f.angle, "conflict": False})
            entry["count"] += 1
            entry["to_go"] += i >= job.index
            entry["conflict"] |= (p.comment, p.footprint) != (entry["part"], entry["footprint"])
        for entry in slots.values():
            entry["loaded"] = self.holds(entry["slot"], entry["part"], entry["footprint"])
            entry["left"] = self.left(entry["slot"]) if entry["loaded"] else None
        return [slots[k] for k in sorted(slots)]

    def warnings(self, job):
        """Slots that will run out, or nearly, before the job ends. Missed picks use up more than this knows."""
        out = []
        for n in self._counts(job) if job and job.state not in ("done", "stopped", "cancelled") else ():
            if n["left"] is None or not n["to_go"]:
                continue
            spare = n["left"] - n["to_go"]
            if spare < 0:
                out.append("Slot %d runs out %d part%s early" % (n["slot"], -spare, "s" * (spare != -1)))
            elif spare < self.cfg.reel_spare and n["kind"] == "tape":
                out.append("Slot %d has only %d spare" % (n["slot"], spare))
        return out

    def as_dict(self, job):
        needs = self.needs(job)
        others = []
        for slot in sorted(set(self.loaded) - {n["slot"] for n in needs}):
            f = self.cfg.feeders.get(slot)
            if f:
                v = self.loaded[slot]
                others.append({"slot": slot, **v, "tape": tapes.describe(v["part"], v["footprint"], v["note"], v["tape"]), "left": self.left(slot), "kind": f.kind, "angle": f.angle})
        return {"job": job.id if job else None, "needs": needs, "others": others, "slots": sorted(self.cfg.feeders),
                "to_load": self.to_load(needs), "wanted": self.wanted, "shifted": sorted(self.shifted),
                "sides": {str(s): {**self.side(s), "width": f.width} for s, f in sorted(self.cfg.feeders.items())},
                "loaded": {str(k): v for k, v in sorted(self.loaded.items())}}
