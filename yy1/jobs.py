"""Run placement files in the background, one at a time."""
import csv
import io
import itertools
import re
import threading
import time
from pathlib import Path

from . import boardmap
from .jobfile import parse
from .core import FeederEmpty, MachineError, MarkError, NozzleError, PickFailed, VisionRejected
from .rack import NozzleProblem
from .records import Records, as_picked
from .saved import SavedJobs, title
from .sim import wrap
from .store import LateFile, read_json

FINISHED = ("done", "stopped", "cancelled")


def problem_kind(error):
    return {PickFailed: "pick", VisionRejected: "vision", FeederEmpty: "empty", NozzleError: "nozzle", MarkError: "mark"}.get(type(error), "other")


class SaveFailed(MachineError):
    pass


class Job:
    def __init__(self, job_id, name, parsed, text):
        self.id, self.name, self.file, self.text = job_id, name, parsed, text
        self.state, self.reason = "ready", None
        self.index = 0
        self.placed, self.skipped, self.rejects = [], [], 0
        self.pause = False
        self.unsaved = None
        self.looks = []
        self.surfaces = None
        self.attempt = 0
        self.changes_done = set()
        self.nozzles = None            # planned at the first start: (from this part on, head, nozzle, place for the old one)
        self.board = None              # how the board lay when its marks were last found
        self.problem = None            # what a person has to sort out: pick, vision, empty, nozzle, mark, unsure or other
        self.placing = False           # the current part is on its way down, or a person has not said where it is
        self.began = None              # (time, index) of the last start, while it runs
        self.worked, self.through = 0.0, 0     # seconds and parts in earlier runs, so a pause doesn't lose the pace
        self.picked = False            # chosen from the saved ones; choosing another takes its place until it is started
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
        return {**{k: getattr(self, k) for k in self.KEPT}, "surfaces": self.surfaces, "marks": self.file.marks, "changes_done": sorted(self.changes_done)}

    @classmethod
    def restore(cls, job_id, saved):
        job = cls(job_id, saved["name"], parse(saved["text"]), saved["text"])
        for k in cls.KEPT:
            setattr(job, k, saved[k])
        if not 0 <= job.index <= len(job.file.placements) or job.state in FINISHED:
            raise ValueError("not a job in progress")
        job.surfaces = saved.get("surfaces")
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
        out["attempt"] = self.attempt
        out["look_count"] = self.looks[-1]["attempt"] if self.looks else 0
        out["save_pending"] = self.unsaved is not None
        if detail:
            out["looks"] = list(self.looks)
            out["offset"] = self.file.offset
            out["skipped_designators"] = list(self.skipped)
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
        self.next_id = None
        self.twins = False             # a person said both heads carry the same nozzle; not needed with a measured holder
        self.saved = SavedJobs(self.folder and self.folder.parent / "saved")
        self.rebuild = None            # turns a saved KiCad file into a placement file, with today's heights
        self._lock = threading.Lock()
        self._save_lock = threading.Lock()
        self._warned = set()
        self._files = {}                      # job id: its LateFile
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
            if self.saved.named(job.name) is None:       # from before jobs were saved
                self._keep(job)
            machine.log("job", "job %d is back: %s, %d of %d parts done" % (last, job.name, job.index, len(job.file.placements)))
        self._ids = itertools.count(last + 1)

    def _save_later(self, job):
        """After a part is placed: the next one is already being picked while this reaches the card.

        Until it has, the card still says that this part is being placed, so after a power cut a person is asked about it.
        """
        if self.folder:
            self._file(job).save_later(job.save())

    def _file(self, job):
        late = lambda error: self.machine.log("error", "job %d: progress could not be saved: %s" % (job.id, error))
        if job.id not in self._files:
            self._files[job.id] = LateFile(self.folder / ("%d.json" % job.id), late)
        return self._files[job.id]

    def _save(self, job):
        """Keep the job's place on the card. Has to succeed before a nozzle goes down, so that no part is ever placed twice."""
        if not self.folder:
            return
        with self._save_lock:
            try:
                if job.state in FINISHED:
                    self._file(job).remove()
                else:
                    self._file(job).save(job.save())
            except OSError as error:
                message = "Progress could not be saved. Check storage and retry save. " + str(error)
                self.machine.log("error", message)
                if job.unsaved is None:
                    job.unsaved = (job.state, job.problem, job.reason)
                job.state, job.problem, job.reason = "paused", "save", message
                if self.machine.job_owner is threading.current_thread():
                    raise SaveFailed(message) from error

    def retry_save(self, job_id):
        job = self.get(job_id)
        with self._lock:
            if not job.unsaved or self.machine.job_owner:
                raise MachineError("No pending save or machine busy")
            state, problem, reason = job.unsaved
            if state in ("running", "pausing"):
                state, problem, reason = "paused", None, "Saved. Continue when ready."
            job.state, job.problem, job.reason = state, problem, reason
            job.unsaved = None
            self._save(job)
        return job

    def select(self, job_id):
        with self._lock:
            job = self.get(job_id)
            if job.state not in ("ready", "paused"):
                raise MachineError("Select a waiting job")
            self.next_id = job.id
            return job

    def waiting(self):
        return [j for j in list(self.jobs.values()) if j.state in ("ready", "paused")]


    def _surfaces(self, parsed):
        cfg = self.machine.cfg
        return [cfg.board_height, cfg.touch_depth,
                [[n, cfg.feeders[n].surface] for n in sorted({p.feeder for p in parsed.placements if not p.skip})]]

    def _keep(self, job, kicad=None):
        try:
            self.saved.keep(job, kicad)
        except (OSError, ValueError) as error:       # the job itself still works
            self.machine.log("error", "%s was not saved for later: %s" % (job.name, error))

    def _follow(self, job, old=None, new=None):
        try:
            self.saved.follow(job, old, new)
        except OSError as error:
            self.machine.log("error", "the change to %s was not saved for later: %s" % (job.name, error))

    def choices(self):
        """What a person can choose from: jobs in progress, then every saved one, newest first."""
        current, rows, fresh = self.current(), [], {}
        for j in list(self.jobs.values()):
            if j.state == "ready" and self.saved.named(j.name) is not None:
                fresh[j.name] = j                    # shown once, as the saved one
            elif j.state not in FINISHED:
                total = sum(not p.skip for p in j.file.placements)
                rows.append({"key": "job-%d" % j.id, "name": title(j.name), "chosen": j is current,
                             "info": "%s, %d of %d placed" % ({"ready": "Waiting", "pausing": "Pausing"}.get(j.state, j.state.capitalize()), len(j.placed), total)})
        for number, s in self.saved.newest_first():
            rows.append({"key": "saved-%d" % number, "name": title(s["name"]), "chosen": current is not None and fresh.get(s["name"]) is current,
                         "info": "%d part%s" % (s["parts"], "" if s["parts"] == 1 else "s")})
        return rows

    def choose(self, key):
        """Make this the next job. Nothing moves, and a running job carries on."""
        kind, _, number = str(key).partition("-")
        number = int(number) if re.fullmatch(r"[0-9]{1,9}", number) else None
        if kind == "job":
            job = self.get(number)
            return job if job.state in ("running", "pausing") else self.select(number)
        saved = self.saved.jobs.get(number) if kind == "saved" else None
        if not saved:
            raise MachineError("that job is no longer saved")
        job = next((j for j in list(self.jobs.values()) if j.state == "ready" and j.name == saved["name"]), None)
        if job is None:
            job = self._again(saved)
        self.select(job.id)
        with self._lock:
            others = [j for j in self.jobs.values() if j.picked and j is not job and j.state == "ready"]
            for j in others:
                j.state = "cancelled"
        for j in others:
            self._save(j)
        return job

    def _again(self, saved):
        """A fresh job from a saved one."""
        text, marks, kicad = saved["text"], saved["marks"], False
        try:
            if saved["surfaces"] is not None:
                kicad = True
                if saved["surfaces"] != self._surfaces(parse(text)):       # heights were measured again since
                    if not (saved["kicad"] and self.rebuild):
                        raise MachineError("Heights changed. Add this KiCad file again")
                    text = self.rebuild(saved["kicad"])
            job = self._add(saved["name"], text, kicad, marks)
        except KeyError as error:
            raise MachineError("a slot of this job is no longer set up: %s" % error) from error
        except ValueError as error:
            raise MachineError(str(error)) from error
        job.picked = True
        return job

    def delete_saved(self, number):
        if number not in self.saved.jobs:
            raise MachineError("that job is no longer saved")
        name = self.saved.jobs[number]["name"]
        self.saved.delete(number)
        self.machine.log("job", "deleted the saved job " + name)

    def load(self, name, text, *, kicad=False):
        """Add a new job and save it for later. kicad: what it was made from, so that it can be made again."""
        job = self._add(name, text, bool(kicad))
        self._keep(job, kicad if isinstance(kicad, dict) else None)
        return job

    def _add(self, name, text, kicad, marks=None):
        parsed = parse(text)
        if marks is not None:
            parsed.marks = tuple(tuple(m) for m in marks)
        self._check(parsed)
        with self._lock:
            if len(self.jobs) >= self.max_jobs:
                old = next((i for i, j in self.jobs.items() if j.state in FINISHED), None)
                if old is None:
                    raise MachineError("too many jobs loaded")
                del self.jobs[old]
            job = Job(next(self._ids), name, parsed, text)
            if kicad:
                job.surfaces = self._surfaces(parsed)
            job.pace = self.pace
            self.jobs[job.id] = job
        self._save(job)
        self.machine.log("job", "loaded job %d: %s" % (job.id, name))
        return job

    def _check(self, parsed):
        cfg = self.machine.cfg
        slots = {}
        for p in parsed.placements:
            if p.skip:
                continue
            if p.feeder not in cfg.feeders:
                raise MachineError("%s uses feeder %d, which is not configured"
                                   % (p.designator, p.feeder))
            first = slots.setdefault(p.feeder, p)
            if (first.comment, first.footprint) != (p.comment, p.footprint):
                raise MachineError(f"Slot {p.feeder} has conflicting parts {first.designator} and {p.designator}")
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
            if any(j.unsaved for j in self.jobs.values()):
                raise MachineError("Retry save before starting a job")
            errors = self.machine.readiness()["errors"]
            if errors:
                raise MachineError(", ".join(errors))
            self._check(job.file)
            for slot in sorted({p.feeder for p in job.file.placements if not p.skip}):
                self.machine.slot_measured(slot)
            if job.surfaces is not None and job.surfaces != self._surfaces(job.file):
                raise MachineError("Heights changed. Reimport KiCad positions and check completed parts.")
            if self.loading:
                missing = [str(n["slot"]) for n in self.loading.needs(job) if n["to_go"] and not n["loaded"]]
                if missing:
                    raise MachineError("Confirm loaded slots " + ", ".join(missing))
            if self.machine.rack and job.nozzles is None:
                job.nozzles = self._plan_nozzles(job)
            worker = threading.Thread(target=self._run, args=(job, self.machine._stops), daemon=True)
            with self.machine._lock:
                self.machine.manual_allowed()
                self.machine.refuse_while_shaking()
                if not self.machine.armed or not self.machine.homed:
                    raise MachineError("Arm and home first")
                self.machine.job_owner = worker
            if self.next_id == job.id:
                self.next_id = None
            job.state, job.reason, job.pause, job.problem = "running", None, False, None
            job.began = (time.monotonic(), job.index)
            job.placing = False
            self._save(job)
            if job.unsaved:
                self.machine.job_owner = job.began = None
                return job
            worker.start()
        return job

    def shake(self):
        """Start the movement calibration, unless a job is running."""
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
            if job.unsaved:
                raise MachineError("Retry save first")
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
            if job.unsaved:
                raise MachineError("Retry save first")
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

    def look_at(self, job_id, name):
        """Bring the down-camera over one part or board mark of a job. Nothing is lowered."""
        job = self.get(job_id)
        spot = next((s for s in boardmap.spots(job, self.machine.cfg.footprints) if s.name == name), None)
        if not spot:
            raise MachineError("job %d has no part %s" % (job.id, name))
        return self.machine.look_at_board(job.file.marks, spot.x, spot.y)

    def set_marks(self, job_id, marks):
        """Replace the board marks of a job that is not running."""
        job = self.get(job_id)
        marks = self.machine.check_marks(marks)
        with self._lock:
            if job.unsaved:
                raise MachineError("Retry save first")
            if job.state not in ("ready", "paused"):
                raise MachineError("job %d is %s" % (job.id, job.state))
            job.file.marks, job.board = marks, None
        self._save(job)
        self._follow(job)
        self.machine.log("job", "job %d has %d board marks" % (job.id, len(marks)))
        return job

    def move_slot(self, job_id, old, new):
        """Take a part from another tape slot. Only for a job that is not running."""
        job, cfg = self.get(job_id), self.machine.cfg
        with self._lock:
            if job.unsaved:
                raise MachineError("Retry save first")
            if job.state not in ("ready", "paused"):
                raise MachineError("job %d is %s" % (job.id, job.state))
            used = {p.feeder for p in job.file.placements if not p.skip}
            if old not in used:
                raise MachineError("the job doesn't use slot %s" % old)
            if new in used:
                raise MachineError("the job already uses slot %s" % new)
            a, b = cfg.feeders[old], cfg.feeders.get(new)
            if not b or a.kind != "tape" or b.kind != "tape":
                raise MachineError("both have to be tape slots")
            self.machine.slot_measured(new)
            if a.surface != b.surface:
                raise MachineError("slot %d has another height: import the job again with that slot" % new)
            rows = list(csv.reader(io.StringIO(job.text.lstrip("\ufeff"))))
            start = next(i for i, r in enumerate(rows) if r and r[0].strip() == "Designator")
            for r in rows[start + 1:]:
                if len(r) >= 13 and float(r[7]) == old:
                    r[7] = str(new)
            out = io.StringIO()
            csv.writer(out, lineterminator="\n").writerows(rows)
            parsed = parse(out.getvalue())
            parsed.marks = job.file.marks           # they may have been changed since
            self._check(parsed)
            same = job.surfaces is not None and job.surfaces == self._surfaces(job.file)
            job.text, job.file = out.getvalue(), parsed
            if same:
                job.surfaces = self._surfaces(parsed)
        self._save(job)
        self._follow(job, old, new)
        self.machine.log("job", "job %d now takes slot %d instead of %d" % (job.id, new, old))
        return job

    def current(self):
        """The job the screens should show: the active one, else the newest."""
        jobs = list(self.jobs.values())
        active = [j for j in jobs if j.state in ("running", "pausing")]
        if active:
            return active[0]
        if pending := next((j for j in jobs if j.unsaved), None):
            return pending
        chosen = self.jobs.get(self.next_id)
        if chosen and chosen.state in ("ready", "paused"):
            return chosen
        active = [j for j in jobs if j.state == "paused"]
        waiting = [j for j in jobs if j.state == "ready"]
        done = [j for j in jobs if j.state == "done"]
        return (active or waiting[-1:] or done[-1:] or [None])[-1]

    def _run(self, job, stops):
        machine = self.machine
        try:
            # At every start and resume: the board may have been moved, or another job run, in between.
            machine.clear_nozzles([p.head or 1 for p in job.file.placements[job.index:job.index + 1] if machine.needs_vacuum(p.footprint)])
            machine.forget_board()
            machine.keep_up_light(True)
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
                if not part.skip and self._fit_nozzle(job, self._head(job, job.index)):
                    raise NozzleError(machine.rack.check)
                if part.skip:
                    job.skipped.append(part.designator)
                else:
                    self._place(job, part, self._head(job, job.index))
                    job.placed.append(part.designator)
                job.index += 1
                job.placing = False
                self._save_later(job)
                self._watch_stock(job)
            machine.actuate("pump", False)
            self._finish(job, "done", None)
        except SaveFailed:
            job.began = None
        except MachineError as error:
            if machine._stops != stops:
                self._finish(job, "stopped", "stopped")
            else:
                self._finish(job, "paused", str(error), problem_kind(error))
        except Exception as error:            # a bug must not leave it "running"
            machine.stop("internal error in job %d" % job.id)
            self._finish(job, "stopped", "internal error: %r" % error)

        finally:
            if machine.job_owner is threading.current_thread():
                machine.job_owner = None

    def _finish(self, job, state, reason, problem=None):
        self.machine.keep_up_light(False)     # while the job still owns the machine
        with self._lock:
            if job.began:
                job.worked += time.monotonic() - job.began[0]
                job.through += job.index - job.began[1]
                job.began = None
                if job.through >= 3:
                    self.pace = job.worked / job.through
            job.state, job.reason, job.problem = state, reason, problem
            self.machine.job_owner = None
            self._save(job)
        self.machine.log("job", "job %d %s%s" % (job.id, state, ": " + reason if reason else ""))

    def _watch_stock(self, job):
        """Say once when a slot turns out to be running low."""
        for text in self.loading.warnings(job) if self.loading else ():
            key = (job.id, text.split(" ")[1], "early" in text)
            if key not in self._warned:
                self._warned.add(key)
                self.machine.log("stock", text)

    def _record(self, job, part, result, misses, measured=None, size=None, head=None, doubt=None):
        machine, head = self.machine, head or part.head or 1
        row = {"job": job.name, "designator": part.designator, "part": part.comment, "footprint": part.footprint, "slot": part.feeder,
               "head": head, "nozzle": (machine.rack and machine.rack.fitted[head]) or "Head %d" % head, "result": result, "misses": misses, "doubt": doubt,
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
                self.twins = False
                return ("change the nozzle on head %d by hand (leave it in place %d, take the one from place %d), then resume"
                        % (head, drop, pick))

    # -- two parts per trip
    def set_twins(self, same):
        if any(j.state in ("running", "pausing") for j in self.jobs.values()):
            raise MachineError("a job is running")
        self.twins = bool(same)
        self.machine.log("nozzle", "both heads carry the same nozzle" if same else "the heads carry different nozzles")

    def same_nozzles(self):
        rack = self.machine.rack
        if rack:
            return bool(rack.confirmed and rack.fitted[1] and rack.fitted[1] == rack.fitted[2])
        return self.twins

    def _head(self, job, index, besides=None):
        """Which head takes a part. With the same nozzle on both, small parts go on whichever is free."""
        part, machine = job.file.placements[index], self.machine
        for n, held in machine.held.items():
            if held and held.get("for") == (job.id, index):
                return n
        own = part.head or 1                  # head 0 means unassigned
        if not self.same_nozzles() or machine.needs_vacuum(part.footprint):
            return own
        want = job.nozzle_for(index, own)
        if want and machine.rack and want[0] != machine.rack.fitted[own]:
            return own                        # this one needs a nozzle change
        if besides:
            return 3 - besides
        return next((n for n in (own, 3 - own) if not machine.held[n]), own)

    def _pick_next_too(self, job, nozzle):
        """While one part is held, also pick the one after it if the other head can. It is never a reason to stop:
        if this fails, that part gets its own turn."""
        machine, parts = self.machine, job.file.placements
        index = next((i for i in range(job.index + 1, len(parts)) if not parts[i].skip), None)
        if index is None or job.pause or machine.needs_vacuum(parts[job.index].footprint):
            return
        part, other = parts[index], 3 - nozzle
        if machine.held[other] or machine.needs_vacuum(part.footprint) or self._head(job, index, besides=nozzle) != other:
            return
        if machine.rack:
            want = job.nozzle_for(index, other if not self.same_nozzles() else part.head or 1)
            if machine.rack.check or want and want[0] != machine.rack.fitted[other]:
                return
        elif any(job.index + 1 < before <= index + 1 and n not in job.changes_done
                 for n, (before, *_) in enumerate(job.file.nozzle_changes)):
            return
        try:
            got = machine.pick(part.feeder, other, part.pick_height, part.speed, check_vacuum=part.uses_vacuum_check, footprint=part.footprint)
        except (PickFailed, FeederEmpty) as error:
            machine.log("retry", "%s has to wait for its own turn: %s" % (part.designator, error))
            return
        machine.held[other].update({"for": (job.id, index), "misses": got["attempts"] - 1})

    def _place(self, job, part, nozzle):
        machine = self.machine
        big, misses = machine.needs_vacuum(part.footprint), 0
        for attempt in range(1, machine.cfg.pick_attempts + 1):
            job.attempt += 1
            doubt, held = None, machine.held[nozzle]      # doubt: one photo was taken, and it was not enough
            mine = held and held.get("for") == (job.id, job.index)
            if mine and held.get("angle_lost") and not big and not part.uses_camera:
                machine.discard(nozzle)       # it may have turned during a long pause
            elif mine:
                misses = held.get("misses", misses)      # picked with the part before it, or kept from before a pause
            elif held and held["big"]:
                raise MachineError("nozzle %d still holds a big part: put it back or throw it away first" % nozzle)
            elif held:
                machine.discard(nozzle)
            if not machine.held[nozzle]:
                try:
                    misses = machine.pick(part.feeder, nozzle, part.pick_height, part.speed,
                                          check_vacuum=part.uses_vacuum_check or big, footprint=part.footprint)["attempts"] - 1
                except PickFailed:
                    self._record(job, part, "not picked", machine.cfg.pick_attempts, head=nozzle)
                    raise
                machine.held[nozzle].update({"big": big, "for": (job.id, job.index)})
                if attempt == 1:              # still at the feeders: a part already held means this trip was two for one
                    self._pick_next_too(job, nozzle)
            try:
                if part.uses_camera:
                    try:
                        who, good = {"job": job.id, "designator": part.designator, "attempt": job.attempt}, None
                        if not self.records.many_looks(part.comment, part.footprint, machine.cfg):
                            good = machine.photo(nozzle, part.footprint, part.rotation, part.x + job.file.offset[0], part.y + job.file.offset[1],
                                                 part.speed, identity=who)
                            doubt = None if good is None else not good
                        if not good:
                            machine.inspect(nozzle, part.footprint, part.rotation, identity=who)
                    finally:
                        if (machine.last_look and machine.last_look.get("job") == job.id
                                and machine.last_look.get("attempt") == job.attempt):
                            job.looks = (job.looks + [machine.last_look])[-100:]
            except VisionRejected as error:
                machine.log("reject", str(error))
                self._record(job, part, "rejected", misses, size=(machine.last_look or {}).get("size"), head=nozzle, doubt=doubt)
                if big:                       # costly: keep it, and let a person decide
                    raise
                job.rejects += 1
                machine.discard(nozzle)
                if attempt == machine.cfg.pick_attempts:
                    raise
                continue
            measured = machine.held[nozzle]["measured"]
            job.placing = True
            try:
                self._save(job)
            except SaveFailed:
                job.placing = False  # no descent was sent
                raise
            machine.place(nozzle, part.x + job.file.offset[0], part.y + job.file.offset[1],
                          part.rotation, part.place_height, part.speed)
            self._record(job, part, "placed", misses, measured, head=nozzle, doubt=doubt)
            return
