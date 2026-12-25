"""Run placement files in the background, one at a time."""
import itertools
import re
import threading
import time
from pathlib import Path

from .jobfile import parse
from .machine import FeederEmpty, MachineError, MarkError, NozzleError, PickFailed, VisionRejected
from .rack import NozzleProblem
from .records import Records, as_picked
from .sim import wrap
from .store import read_json, write_json

FINISHED = ("done", "stopped", "cancelled")


def problem_kind(error):
    return {PickFailed: "pick", VisionRejected: "vision", FeederEmpty: "empty", NozzleError: "nozzle", MarkError: "mark"}.get(type(error), "other")


class Job:
    def __init__(self, job_id, name, parsed, text):
        self.id, self.name, self.file, self.text = job_id, name, parsed, text
        self.state, self.reason = "ready", None
        self.index = 0
        self.placed, self.skipped, self.rejects = [], [], 0
        self.pause = False
        self.changes_done = set()
        self.nozzles = None            # planned at the first start: (from this part on, head, nozzle, place for the old one)
        self.board = None              # how the board lay when its marks were last found
        self.problem = None            # what a person has to sort out: pick, vision, empty, nozzle, mark, unsure or other
        self.placing = False           # the current part is on its way down, or a person has not said where it is
        self.began = None              # (time, index) of the last start, while it runs
        self.worked, self.through = 0.0, 0     # seconds and parts in earlier runs, so a pause doesn't lose the pace
        self.pace = None               # seconds for each part, from an earlier job, until this one has its own

    def seconds_left(self):
        """A guess from this job's pace, or the last job's until three parts are done. Rough after the first part."""
        if self.state in FINISHED:
            return None
        worked, through = self.worked, self.through
        began = self.began
        if began:
            worked, through = worked + time.monotonic() - began[0], through + self.index - began[1]
        pace = worked / through if through >= 3 or through and not self.pace else self.pace
        return pace and pace * sum(not p.skip for p in self.file.placements[self.index:])

    KEPT = ("name", "text", "state", "reason", "problem", "index", "placed", "skipped", "rejects", "nozzles", "worked", "through", "placing")

    def save(self):
        """Enough to carry on after a restart."""
        return {**{k: getattr(self, k) for k in self.KEPT}, "marks": self.file.marks, "changes_done": sorted(self.changes_done)}

    @classmethod
    def restore(cls, job_id, saved):
        job = cls(job_id, saved["name"], parse(saved["text"]), saved["text"])
        for k in cls.KEPT:
            setattr(job, k, saved[k])
        if not 0 <= job.index <= len(job.file.placements) or job.state in FINISHED:
            raise ValueError("not a job in progress")
        job.file.marks = tuple(tuple(m) for m in saved["marks"])
        job.nozzles = job.nozzles and [tuple(n) for n in job.nozzles]
        job.changes_done = set(saved["changes_done"])
        busy = job.state in ("running", "pausing")
        if job.placing:
            job.problem = "unsure"
            job.reason = ("the controller restarted while %s was being placed. If it is on the board, skip it; if not, try again"
                          % job.file.placements[job.index].designator)
        elif busy:
            job.problem, job.reason = None, "the controller restarted; nothing was lost"
        job.state = "paused" if busy or job.placing else job.state
        return job

    def nozzle_for(self, index, head):
        """(nozzle, place for the old one) that a head needs for a part, or None if any will do."""
        due = [n for n in self.nozzles or () if n[0] <= index and n[1] == head]
        return due[-1][2:] if due else None

    def coming(self, count=4):
        """The current part and those after it."""
        return [p for p in self.file.placements[self.index:] if not p.skip][:count]

    def as_dict(self, detail=False):
        parts = self.file.placements
        out = {"id": self.id, "name": self.name, "state": self.state, "reason": self.reason,
               "total": len(parts), "placed": len(self.placed), "skipped": len(self.skipped),
               "rejects": self.rejects, "through": self.index, "left_out": sum(p.skip for p in parts),
               "problem": self.problem, "marks": [list(m) for m in self.file.marks], "board": self.board, "seconds_left": self.seconds_left(),
               "coming": [{"designator": p.designator, "comment": p.comment, "footprint": p.footprint, "feeder": p.feeder,
                           "nozzle": p.head or 1} for p in self.coming()],
               "current": parts[self.index].designator if self.index < len(parts) else None}
        if detail:
            out["placements"] = [p.as_dict() for p in parts]
            out["placed_designators"] = list(self.placed)
        return out


class JobRunner:
    max_jobs = 50

    def __init__(self, machine, folder=None, records=None, loading=None):
        self.machine, self.jobs = machine, {}
        self.folder = Path(folder) if folder else None
        self.records, self.loading = records or Records(), loading
        self.pace = None
        self._lock = threading.Lock()
        self._save_lock = threading.Lock()
        self._warned = set()
        last = 0
        for path in sorted(self.folder.glob("*.json") if self.folder else (), key=lambda p: (len(p.stem), p.stem)):
            if not re.fullmatch(r"\d+", path.stem):
                continue
            last = int(path.stem)
            try:
                job = Job.restore(last, read_json(path, {}))
                self._check(job.file)
            except (KeyError, TypeError, ValueError, AttributeError, MachineError) as error:
                machine.log("error", "job %d could not be brought back: %s" % (last, error))
                continue                      # the file stays, for a person to look at
            self.jobs[last] = job
            machine.log("job", "job %d is back: %s, %d of %d parts done" % (last, job.name, job.index, len(job.file.placements)))
        self._ids = itertools.count(last + 1)

    def _save(self, job):
        """Keep the job's place on the card. Called before and after every part, so a crash leaves one part in doubt at most."""
        if not self.folder:
            return
        path = self.folder / ("%d.json" % job.id)
        with self._save_lock:
            try:
                if job.state in FINISHED:
                    path.unlink(missing_ok=True)
                else:
                    write_json(path, job.save())
            except OSError as error:
                self.machine.log("error", "the job's place could not be saved: %s" % error)

    def load(self, name, text):
        parsed = parse(text)
        self._check(parsed)
        with self._lock:
            if len(self.jobs) >= self.max_jobs:
                old = next((i for i, j in self.jobs.items() if j.state in FINISHED), None)
                if old is None:
                    raise MachineError("too many jobs loaded")
                del self.jobs[old]
            job = Job(next(self._ids), name, parsed, text)
            job.pace = self.pace
            self.jobs[job.id] = job
        self._save(job)
        self.machine.log("job", "loaded job %d: %s" % (job.id, name))
        return job

    def _check(self, parsed):
        cfg = self.machine.cfg
        for p in parsed.placements:
            if p.skip:
                continue
            if p.feeder not in cfg.feeders:
                raise MachineError("%s uses feeder %d, which is not configured"
                                   % (p.designator, p.feeder))
            x, y = p.x + parsed.offset[0], p.y + parsed.offset[1]
            if not (0 <= x <= cfg.board_size[0] and 0 <= y <= cfg.board_size[1]):
                raise MachineError("%s is outside the board area" % p.designator)
        self.machine.check_marks(parsed.marks)
        for before, *_ in parsed.nozzle_changes:
            if not 1 <= before <= len(parsed.placements):
                raise MachineError("a nozzle change comes before part %d, but the file has %d" % (before, len(parsed.placements)))

    def get(self, job_id):
        if job_id not in self.jobs:
            raise MachineError("no job %s" % job_id)
        return self.jobs[job_id]

    def start(self, job_id):
        """Start a loaded job or resume a paused one."""
        job = self.get(job_id)
        self.machine.refuse_while_shaking()
        with self._lock:
            if job.state not in ("ready", "paused"):
                raise MachineError("job %d is %s" % (job.id, job.state))
            if any(j.state in ("running", "pausing") for j in self.jobs.values()):
                raise MachineError("another job is running")
            if not self.machine.armed:
                raise MachineError("not armed: a person must arm it")
            if not self.machine.homed:
                raise MachineError("home the machine first")
            if self.machine.rack and job.nozzles is None:
                job.nozzles = self._plan_nozzles(job)
            job.state, job.reason, job.pause, job.problem = "running", None, False, None
            job.began = (time.monotonic(), job.index)
            job.placing = False
        self._save(job)
        threading.Thread(target=self._run, args=(job, self.machine._stops), daemon=True).start()
        return job

    def shake(self):
        """Start the shake test, unless a job is running."""
        with self._lock:
            if any(j.state in ("running", "pausing") for j in self.jobs.values()):
                raise MachineError("a job is running")
            self.machine.start_shake()

    def pause(self, job_id):
        """Pause once the current part is down."""
        job = self.get(job_id)
        with self._lock:
            if job.state != "running":
                raise MachineError("job %d is %s" % (job.id, job.state))
            job.pause, job.state = True, "pausing"
        return job

    def cancel(self, job_id):
        job = self.get(job_id)
        with self._lock:
            if job.state in ("running", "pausing"):
                raise MachineError("pause or stop the job first")
            if job.state not in FINISHED:
                job.state = "cancelled"
        self._save(job)
        return job

    def skip(self, job_id):
        """Leave out the current part of a paused job. The job stays paused."""
        job = self.get(job_id)
        with self._lock:
            if job.state != "paused":
                raise MachineError("pause the job first")
            if job.problem == "mark":
                raise MachineError("the board has to be found first; skipping a part won't help")
            if any(p and p["big"] for p in self.machine.held.values()):
                raise MachineError("a big part is still held: put it back or throw it away first")
            if job.index < len(job.file.placements):
                there = job.problem == "unsure"      # a person says it is on the board already
                (job.placed if there else job.skipped).append(job.file.placements[job.index].designator)
                job.index += 1
            job.problem, job.reason, job.placing = None, "part skipped", False
        self._save(job)
        self.machine.log("job", "skipped %s" % job.skipped[-1] if job.skipped else "nothing to skip")
        return job

    def set_marks(self, job_id, marks):
        """Replace the board marks of a job that is not running."""
        job = self.get(job_id)
        marks = self.machine.check_marks(marks)
        with self._lock:
            if job.state not in ("ready", "paused"):
                raise MachineError("job %d is %s" % (job.id, job.state))
            job.file.marks, job.board = marks, None
        self._save(job)
        self.machine.log("job", "job %d has %d board marks" % (job.id, len(marks)))
        return job

    def current(self):
        """The job the screens should show: the active one, else the newest."""
        jobs = list(self.jobs.values())
        active = [j for j in jobs if j.state in ("running", "pausing", "paused")]
        waiting = [j for j in jobs if j.state == "ready"]
        done = [j for j in jobs if j.state == "done"]
        return (active or waiting[-1:] or done[-1:] or [None])[-1]

    def _run(self, job, stops):
        machine = self.machine
        try:
            # At every start and resume: the board may have been moved, or another job run, in between.
            machine.clear_nozzles([p.head or 1 for p in job.file.placements[job.index:job.index + 1] if machine.needs_vacuum(p.footprint)])
            machine.forget_board()
            if job.file.marks:
                job.board = None
                job.board = machine.locate_board(job.file.marks)
            while job.index < len(job.file.placements):
                if machine._stops != stops:
                    raise MachineError("stopped")
                if job.pause:
                    return self._finish(job, "paused", "paused on request")
                change = self._nozzle_change(job)
                if change:
                    return self._finish(job, "paused", change, "nozzle")
                part = job.file.placements[job.index]
                if not part.skip and self._fit_nozzle(job, part.head or 1):
                    raise NozzleError(machine.rack.check)
                if part.skip:
                    job.skipped.append(part.designator)
                else:
                    self._place(job, part)
                    job.placed.append(part.designator)
                job.index += 1
                job.placing = False
                self._save(job)
                self._watch_stock(job)
            machine.actuate("pump", False)
            self._finish(job, "done", None)
        except MachineError as error:
            if machine._stops != stops:
                self._finish(job, "stopped", "stopped")
            else:
                self._finish(job, "paused", str(error), problem_kind(error))
        except Exception as error:            # a bug must not leave it "running"
            machine.stop("internal error in job %d" % job.id)
            self._finish(job, "stopped", "internal error: %r" % error)

    def _finish(self, job, state, reason, problem=None):
        with self._lock:
            if job.began:
                job.worked += time.monotonic() - job.began[0]
                job.through += job.index - job.began[1]
                job.began = None
                if job.through >= 3:
                    self.pace = job.worked / job.through
            job.state, job.reason, job.problem = state, reason, problem
        self._save(job)
        self.machine.log("job", "job %d %s%s" % (job.id, state, ": " + reason if reason else ""))

    def _watch_stock(self, job):
        """Say once when a slot turns out to be running low."""
        for text in self.loading.warnings(job) if self.loading else ():
            key = (job.id, text.split(" ")[1], "early" in text)
            if key not in self._warned:
                self._warned.add(key)
                self.machine.log("stock", text)

    def _record(self, job, part, result, misses, measured=None, size=None):
        machine, head = self.machine, part.head or 1
        row = {"job": job.name, "designator": part.designator, "part": part.comment, "footprint": part.footprint, "slot": part.feeder,
               "head": head, "nozzle": (machine.rack and machine.rack.fitted[head]) or "Head %d" % head, "result": result, "misses": misses,
               **as_picked(measured)}
        if measured:
            row["turn"] = round(wrap(measured["angle"] - part.rotation), 2)
        elif size:
            row["width"], row["height"] = (round(v, 3) for v in size)
        try:
            self.records.add(**row)
        except OSError as error:
            machine.log("error", "the measurement could not be saved: %s" % error)

    def _plan_nozzles(self, job):
        """Work out which nozzle each part needs, from what is where now.

        NeoDen's list says "before part N, swap places". Followed literally it goes wrong when a part is
        skipped, so it is turned into "from part N on, this nozzle". A list that cannot work is refused here.
        """
        rack, cfg, parts = self.machine.rack, self.machine.cfg, job.file.placements
        by_part = [(i, p.head or 1, cfg.part_nozzles.get((p.footprint or "").upper())) for i, p in enumerate(parts) if not p.skip]
        if not job.file.nozzle_changes and not any(name for *_, name in by_part):
            return []
        try:
            rack.require_known()
        except NozzleProblem as error:
            raise NozzleError(str(error)) from error
        if any(name for *_, name in by_part):
            there = {*rack.fitted.values(), *rack.places.values()}
            for i, head, name in by_part:
                if not name:
                    raise NozzleError("%s has no nozzle in part_nozzles, but other parts do" % parts[i].designator)
                if name not in there:
                    raise NozzleError("%s needs %s, which is not on the machine" % (parts[i].designator, name))
            return [(i, head, name, None) for i, head, name in by_part]
        fitted, places = dict(rack.fitted), dict(rack.places)
        plan = [(0, head, fitted[head], None) for head in {c[1] for c in job.file.nozzle_changes}]
        for before, head, leave, fetch in sorted(job.file.nozzle_changes, key=lambda c: c[0]):
            where = "nozzle change before part %d: " % before
            if fitted[head]:
                if places[leave]:
                    raise NozzleError(where + "place %d already holds %s" % (leave, places[leave]))
                places[leave], fitted[head] = fitted[head], ""
            if not places[fetch] or fetch == leave:
                raise NozzleError(where + "place %d has nothing to fetch" % fetch)
            fitted[head], places[fetch] = places[fetch], ""
            plan.append((before - 1, head, fitted[head], leave))
        return plan

    def _fit_nozzle(self, job, head):
        """Change the nozzle if the next part needs another one. True if a person has to look first."""
        machine, rack = self.machine, self.machine.rack
        if not rack:
            return False
        if rack.check:
            return True
        want = job.nozzle_for(job.index, head)
        if not want or want[0] == rack.fitted[head]:
            return False
        name, leave = want
        if name in rack.fitted.values():
            raise NozzleError("%s is on the other head" % name)
        for n, held in machine.held.items():
            if held and held["big"]:
                raise MachineError("nozzle %d still holds a big part: put it back or throw it away first" % n)
            if held:
                machine.discard(n)
        for n in (1, 2):                      # switched on by hand, with nothing held
            if machine.actuators["vacuum%d" % n]:
                machine.actuate("vacuum%d" % n, False)
        if leave and rack.places[leave] != "":
            leave = None                      # any free place will do
        machine.change_nozzle(head, name, leave)
        return bool(rack.check)

    def _nozzle_change(self, job):
        """Without a measured holder, ask a person."""
        if self.machine.rack:
            return None
        for n, (before, head, drop, pick) in enumerate(job.file.nozzle_changes):
            if before == job.index + 1 and n not in job.changes_done:
                job.changes_done.add(n)
                return ("change the nozzle on head %d by hand (leave it in place %d, take the one from place %d), then resume"
                        % (head, drop, pick))

    def _place(self, job, part):
        machine = self.machine
        nozzle = part.head or 1               # head 0 means unassigned
        big, misses = machine.needs_vacuum(part.footprint), 0
        for attempt in range(1, machine.cfg.pick_attempts + 1):
            held = machine.held[nozzle]
            mine = held and held.get("for") == (job.id, job.index)
            if mine and held.get("angle_lost") and not big and not part.uses_camera:
                machine.discard(nozzle)       # it may have turned during a long pause
            elif mine:
                pass                          # kept from before the pause: look at it again
            elif held and held["big"]:
                raise MachineError("nozzle %d still holds a big part: put it back or throw it away first" % nozzle)
            elif held:
                machine.discard(nozzle)
            if not machine.held[nozzle]:
                try:
                    misses = machine.pick(part.feeder, nozzle, part.pick_height, part.speed,
                                          check_vacuum=part.uses_vacuum_check or big)["attempts"] - 1
                except PickFailed:
                    self._record(job, part, "not picked", machine.cfg.pick_attempts)
                    raise
                machine.held[nozzle].update({"big": big, "for": (job.id, job.index)})
            try:
                if part.uses_camera:
                    machine.inspect(nozzle, part.footprint, part.rotation)
            except VisionRejected as error:
                machine.log("reject", str(error))
                self._record(job, part, "rejected", misses, size=(machine.last_look or {}).get("size"))
                if big:                       # costly: keep it, and let a person decide
                    raise
                job.rejects += 1
                machine.discard(nozzle)
                if attempt == machine.cfg.pick_attempts:
                    raise
                continue
            measured = machine.held[nozzle]["measured"]
            job.placing = True
            self._save(job)
            machine.place(nozzle, part.x + job.file.offset[0], part.y + job.file.offset[1],
                          part.rotation, part.place_height, part.speed)
            self._record(job, part, "placed", misses, measured)
            return
