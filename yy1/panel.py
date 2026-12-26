"""Connects the YY1's touchscreen pages to the machine, the jobs and the slots.

A Panel needs the machine, the job runner, the loading list and a Touchscreen. Call handle() for each message from the display and
refresh() a few times a second. Slow actions run on their own thread, so Stop is never stuck behind a move.
"""
import math
import queue
import threading
import time

from . import boardmap
from . import touchscreen as t
from .machine import MachineError
from .saved import title

STEPS = (0.1, 1, 10)
PROBLEMS = ("pick", "vision", "empty", "nozzle", "other", "mark", "unsure")
JOB_FAMILY = ("job", "ready", "empty", "problem", "stopped")
BOARD_PAGES = ("pcb", "job", "ready")
NOTE_SECONDS = 5
LIST_ROWS = 5                   # as on the Jobs page


def sentence(text):
    """The machine's own words, starting with a capital letter."""
    return text[:1].upper() + text[1:] if text else ""


def duration(seconds):
    """Rounded up to whole minutes."""
    if seconds is None:
        return "-"
    minutes = max(1, math.ceil(seconds / 60))
    return "%d min" % minutes if minutes < 100 else "%dh %02d" % divmod(minutes, 60)


def figure(seconds):
    """The same for the large figures, and whether they count minutes (0) or hours (1)."""
    if seconds is None:
        return "-", 0
    minutes = math.ceil(seconds / 60)
    return ("%d" % minutes, 0) if minutes < 100 else ("%d:%02d" % divmod(minutes, 60), 1)


def size(mm):
    return "%.1f x %.1f mm" % tuple(mm) if mm else "-"


def named(part):
    return "%s  %s" % (part["designator"], part["comment"])


def checked(look):
    """The latest camera check, in a few words."""
    if look["verdict"] == "looking":
        return ""
    return "Size %s, %s" % (size(look.get("size")), {"good": "good", "unsure": "not sure", "bad": "rejected"}[look["verdict"]]) if look.get("size") else \
        {"good": "Camera check is good", "unsure": "Camera isn't sure", "bad": "Camera rejected it"}[look["verdict"]]


class Panel:
    def __init__(self, machine, jobs, loading, screen, address="", wifi="", board=""):
        self.machine, self.jobs, self.loading, self.screen = machine, jobs, loading, screen
        self.fixed = {"address": address, "wifi": wifi, "mainboard": board}
        self.step, self.slot, self.note, self.situation = 1, None, (0, ""), None
        self.list_page, self.list_rows = 0, []
        self.map_at, self.map_marks, self.map_step, self._map = None, False, 0, (None, None)
        self.tasks = queue.Queue(maxsize=1)
        threading.Thread(target=self._work, daemon=True).start()

    def begin(self):
        self.screen.begin()
        self.situation = None
        self.refresh()

    # -- buttons
    def handle(self, address, data):
        try:
            return self._handle(address, data)
        except MachineError as error:         # for example arming while the main board is away
            self._say(str(error))

    def _handle(self, address, data):
        key = self.screen.event(address, data)
        if key == "stop":
            threading.Thread(target=self.machine.stop, args=("stopped from the touchscreen",), daemon=True).start()
        elif key == "arm":                    # do what the button said, even if the machine changed a moment ago
            if self.screen.showing("arm") == 0:
                self.machine.arm_by_person("from the touchscreen")
            else:
                self.machine.disarm("disarmed from the touchscreen")
        elif key == "main" and self.screen.showing("main") == t.MAIN.index("arm") or key == "retry" and self.screen.showing("retry") == 3:
            self.machine.arm_by_person("from the touchscreen")
        elif key == "main" and self.screen.showing("main") == t.MAIN.index("pause"):
            job = self.jobs.current()
            if job and job.state == "running":
                self.jobs.pause(job.id)
        elif key == "agent":
            self.machine.allow_agent(not self.machine.agent_allowed)
        elif key in ("step0", "step1", "step2"):
            self.step = int(key[-1])
        elif key and key.startswith("set_"):
            m = self.machine
            with m._lock:
                if not m.setup or m.armed or m.job_owner or any(m.held.values()):
                    return self._say("Disarm and empty the nozzles before setup")
                try:
                    m.setup.edit(key[4:])
                    if key == "set_save":
                        m.homed = False
                except (OSError, ValueError) as error:
                    self._say(str(error))
        elif key in ("queue_prev", "queue_next"):
            self.list_page += 1 if key == "queue_next" else -1
        elif key and key.startswith("pick"):  # the row the person saw, even if the list changed a moment ago
            at = int(key[4:])
            if at < len(self.list_rows):
                job = self.jobs.choose(self.list_rows[at]["key"])
                self._say("That job is running" if job.state in ("running", "pausing") else "Selected: " + title(job.name))
                self.slot = self.situation = None
                self.screen.page = "job"      # so that the next refresh shows the right Job page
        elif key == "map_marks":
            self.map_marks = not self.map_marks
        elif key == "map_step":
            self.map_step = 1 - self.map_step
        elif key in ("map", "map_prev", "map_next"):
            self._map_key(key)
        elif key in ("previous", "loaded"):
            with self.jobs._lock:
                self.machine.manual_allowed()
                self._loading(key)
        elif key == "tab_job":
            self.situation = None             # the display opened the plain Job page; show the right one
        elif key and not key.startswith("tab_"):
            if key != "main":
                self.machine.manual_allowed()
            try:
                self.tasks.put_nowait(key)
            except queue.Full:
                self._say("Still busy with the last button")
        return key

    def _say(self, text):
        self.note = (self.screen.clock() + NOTE_SECONDS, text)

    def _work(self):
        while True:
            key = self.tasks.get()
            try:
                self._act(key)
            except MachineError as error:
                self._say(str(error))
            except Exception as error:        # a bug here must not end the thread that runs the buttons
                self.machine.log("error", "touchscreen button %s: %r" % (key, error))
                self._say("That didn't work: %r" % error)

    # -- the PCB map
    def _spots(self, job):
        """The job's parts, its board's edge and the way to pixels. Worked out again only when something changed."""
        key = (job.id, len(job.placed), len(job.skipped), job.file.offset, tuple(job.file.marks), id(job.file), self.map_marks)
        if self._map[0] != key:
            items = boardmap.spots(job, self.machine.cfg.footprints)
            edge = boardmap.outline(items)
            self._map = key, (items, edge, boardmap.view(items, edge, t.MAP_AREA, self.map_marks))
        return self._map[1]

    def _map_key(self, key):
        """A finger on the map, or Previous or Next: choose a part and bring the camera there at once."""
        job = self.jobs.current()
        if not job:
            return self._say("Send a job first")
        items, _, at = self._spots(job)
        if key == "map":
            name = boardmap.nearest(items, at, *self.screen.touched(), self.map_marks)
        else:
            names = [s.name for s in items if self.map_marks or s.state != "mark"]
            step = 1 if key == "map_next" else -1
            name = names[(names.index(self.map_at) + step) % len(names)] if self.map_at in names else names[0 if step > 0 else -1] if names else None
        if not name:
            return self._say("No part there")
        try:
            self.machine.manual_allowed()
        except MachineError:
            self.map_at = name                # while a job runs it only shows what the part is
            raise
        try:
            self.tasks.put_nowait(("look", job.id, name))
        except queue.Full:
            return self._say("Still moving to the last part")
        self.map_at = name

    def _map_values(self, job):
        if self.screen.page not in BOARD_PAGES:
            return {}                         # hundreds of lines: only sent while they can be seen
        if self.screen.page != "pcb":
            return self._board_values(job)
        out = {"map_lines": [], "map_pick": [], "map_part": "", "map_value": "", "map_where": "", "map_marks": self.map_marks, "map_step": self.map_step}
        if not job:
            return {**out, "map_part": "No job yet", "map_value": "Send a placement file."}
        items, edge, at = self._spots(job)
        out["map_lines"] = boardmap.lines(items, edge, at, t.MAP_COLOURS, t.LIVE["map_lines"]["most"], self.map_marks)
        spot = next((s for s in items if s.name == self.map_at and (self.map_marks or s.state != "mark")), None)
        if not spot:
            return {**out, "map_part": "Tap a part", "map_value": "The camera goes there.", "map_where": "Nothing is lowered."}
        return {**out, "map_pick": boardmap.picked(at, spot, t.ALERT, t.MAP_AREA), "map_part": spot.name, "map_value": spot.value, "map_where": spot.where}

    def _board_values(self, job):
        """The board as the picture on the Job page, with the part that comes next in red."""
        if not job:
            return {"map_lines": [], "map_pick": []}
        self.map_marks = False
        items, edge, at = self._spots(job)
        now = next(iter(job.coming()), None)
        spot = next((s for s in items if now and s.name == now.designator), None)
        return {"map_lines": boardmap.lines(items, edge, at, t.MAP_COLOURS, t.LIVE["map_lines"]["most"], False),
                "map_pick": boardmap.picked(at, spot, t.ALERT, t.MAP_AREA) if spot and job.state != "ready" else []}

    def _ready_values(self, job, left):
        """The checklist before a start. The first thing still to do is marked."""
        m, needs = self.machine, self.loading.needs(job)
        loaded, seen = sum(bool(n["loaded"]) for n in needs), sum(not m.slot_problem(n["slot"]) for n in needs)
        rows = (("load", loaded == len(needs), "%d of %d slots" % (loaded, len(needs))),
                ("arm", m.armed, "Armed" if m.armed else "Hands clear, lid closed"),
                ("home", m.armed and m.homed, "Homed" if m.armed and m.homed else "Lid closed" if m.armed else "After arming"),
                ("check", seen == len(needs), "%d of %d slots seen" % (seen, len(needs)) if seen == len(needs) else "%d of %d, on web page" % (seen, len(needs))))
        first = next((name for name, ok, _ in rows if not ok), None)
        parts = sum(not p.skip for p in job.file.placements)
        return {"job_title": title(job.name), "job_about": "%d part%s" % (parts, "" if parts == 1 else "s") + (", about %s" % duration(left) if left is not None else ""),
                **{"mark_" + n: 2 if ok else 1 if n == first else 0 for n, ok, _ in rows}, **{"ready_" + n: words for n, _, words in rows}}

    def _act(self, key):
        if isinstance(key, tuple):
            self.jobs.look_at(*key[1:])
            return
        m, job, step = self.machine, self.jobs.current(), STEPS[self.step]
        if key == "home":
            m.home()
        elif key in ("x-", "x+", "y-", "y+"):
            m.jog(key[0], step if key[1] == "+" else -step)
        elif key.startswith("map_"):
            m.jog(key[4], float(key[5] + str((0.1, 1)[self.map_step])))
        elif key[:-1] in ("up", "down"):
            m.jog("down" + key[-1], min(step, 5) if key.startswith("down") else -min(step, 5))
        elif key[:-1] in ("left", "right"):
            m.jog("turn" + key[-1], step if key.startswith("left") else -step)
        elif key in ("vacuum1", "vacuum2", "pump"):
            m.actuate(key, not m.actuators[key])
        elif key == "shake":
            self.jobs.shake()
        elif key == "shake_end":
            m.end_shake()
        elif key == "discard":
            n = self._holding()
            if not n:
                raise MachineError("No part is held")
            (m.put_back if m.held[n]["tray"] else m.discard)(n)
        elif job is None:
            raise MachineError("No job is loaded")
        elif key == "main" and job.state == "running":
            self.jobs.pause(job.id)
        elif key == "retry" and job.unsaved:
            self.jobs.retry_save(job.id)
        elif key in ("main", "retry") and not m.homed:
            m.home()
        elif key in ("main", "retry"):
            if key == "retry" and job.problem == "nozzle" and m.rack and m.rack.check == job.reason:
                m.nozzle_checked()            # a person read "Check that head 1 now has ..." and pressed Continue
            self.jobs.start(job.id)
        elif key == "skip":
            self.jobs.skip(job.id)
        elif key == "stop_job":
            self.jobs.cancel(job.id)

    def _holding(self):
        """The nozzle that holds a part, the job's own part first."""
        held = [n for n in (1, 2) if self.machine.held[n]]
        return min(held, key=lambda n: not self.machine.held[n].get("for")) if held else None

    def _loading(self, key):
        needs = self.loading.needs(self.jobs.current())
        if not needs:
            return
        at = self._slot_index(needs)
        if key == "previous":
            self.slot = needs[(at - 1) % len(needs)]["slot"]
            return
        n = needs[at]
        if n["conflict"]:
            return self._say("Two parts share this slot")
        self.loading.set(n["slot"], n["part"], n["footprint"])
        waiting = [i for i in range(len(needs)) if i != at and not needs[i]["loaded"]]
        self.slot = needs[min(waiting, key=lambda i: (i - at) % len(needs))]["slot"] if waiting else n["slot"]

    def _slot_index(self, needs):
        slots = [n["slot"] for n in needs]
        if self.slot in slots:
            return slots.index(self.slot)
        return next((i for i, n in enumerate(needs) if not n["loaded"]), 0)

    # -- what to show
    def refresh(self):
        values = self.values()
        self.screen.update(values)
        situation = self._situation()
        if situation != self.situation:
            urgent = situation in ("problem", "stopped")
            self.situation = situation
            if self.screen.page in JOB_FAMILY + (None,) or urgent:
                self.screen.show(situation)

    def _situation(self):
        job = self.jobs.current()
        if self.machine.stopped:
            return "stopped"
        if job is None:
            return "empty"
        return "problem" if job.state == "paused" and job.problem else "ready" if job.state == "ready" and not job.unsaved else "job"

    def _state(self, job):
        m = self.machine
        if m.stopped:
            return 5
        if m.shaking:
            return 2
        if job and job.state == "paused":
            return 4 if job.problem else 3
        if m._depth or job and job.state in ("running", "pausing"):
            return 2
        return 1 if m.armed else 0

    def _main(self, job):
        if not job or job.state in ("pausing", "done"):
            return None
        if job.state == "running":
            return 1
        if not self.machine.armed:
            return 3
        if not self.machine.homed:
            return 4
        return 2 if job.state == "paused" else 0

    def values(self):
        m, job = self.machine, self.jobs.current()
        p = m.position
        note = self.note[1] if self.screen.clock() < self.note[0] else ""
        held = self._holding()
        out = {**self.fixed, **({} if m.connected else {"mainboard": "Not answering"}), "state": self._state(job), "arm": m.armed, "step_size": self.step, "shake_text": m.shake_text, "agent": m.agent_allowed,
               "banner": sentence(note) or next(iter(self.loading.warnings(job)), None) or (title(job.name) if job and self.screen.page != "ready" else ""), "reason": sentence(m.stopped),
               "position": "X %.2f  Y %.2f  Z %.2f" % (p["X"], p["Y"], p["Z"]),
               "discard": 0 if not held else 2 if m.held[held]["tray"] else 1, "holding": "%d, has a part" % held if held else "Empty",
               **{n: m.actuators[n] for n in ("vacuum1", "vacuum2", "pump")}}
        out.update(self._list_values())
        if m.setup:
            out.update(m.setup.lines())
        out.update(self._job_values(job))
        out.update(self._load_values(job))
        out.update(self._map_values(job))
        return out

    def _list_values(self):
        rows = self.jobs.choices()
        pages = max(1, -(-len(rows) // LIST_ROWS))
        self.list_page %= pages
        self.list_rows = rows[self.list_page * LIST_ROWS:][:LIST_ROWS]
        out = {"queue_page": "Page %d of %d" % (self.list_page + 1, pages)}
        for i in range(LIST_ROWS):
            r = self.list_rows[i] if i < len(self.list_rows) else {"name": "", "info": "", "chosen": False}
            out.update({"pick%d_name" % i: r["name"], "pick%d_info" % i: r["info"], "chosen%d" % i: int(r["chosen"])})
        if not rows:
            out.update(pick0_name="No saved jobs yet", pick0_info="Add one on the web page")
        return out

    def _job_values(self, job):
        if not job:
            return {"main": None}
        d, look = job.as_dict(), self.machine.last_look
        left = d["seconds_left"]
        now = next(iter(d["coming"]), None)
        if not (look and now and look.get("job") == job.id and look.get("attempt") == job.attempt
                and look.get("designator") == now["designator"]):
            look = None
        total = d["total"] - sum(p.skip for p in job.file.placements)
        done = job.state == "done"
        running = job.state in ("running", "pausing")
        big, unit = figure(0 if done else left)
        doing = "Pausing after this part" if job.state == "pausing" else self.machine.doing
        out = {"time_left": big, "time_unit": unit, "count": "%d of %d placed" % (d["placed"], total),
               "done_at": "Done at " + time.strftime("%H:%M", time.localtime(time.time() + left)) if running and left is not None else "",
               "main": self._main(job), **self._ready_values(job, left),
               "rejects": "%d thrown away" % d["rejects"] if d["rejects"] else "",
               "part": named(now) if now else "Finished" if done else "",
               "where": "Slot %d, nozzle %d" % (now["feeder"], now["nozzle"]) if now else "",
               "step": look and checked(look) or doing}
        if job.problem:
            vision = look if job.problem == "vision" else None
            out["problem"] = PROBLEMS.index("other" if job.unsaved else job.problem)
            out["retry"] = 5 if job.unsaved else 3 if not self.machine.armed else 4 if not self.machine.homed else 2 if job.problem == "nozzle" else \
                1 if job.problem == "vision" and self._holding() else 0
            out["detail1"] = sentence(job.reason)
            out["detail2"] = "%d of %d placed" % (d["placed"], total) + (", about %s left" % duration(left) if left is not None else "")
            if job.problem == "unsure":           # the full sentence is too long for this display
                out["detail1"] = "The Pi restarted while %s was going down." % job.file.placements[job.index].designator
                out["detail2"] = "If it is on the board, tap Skip part. If not, Try again."
            out["expected"] = size(vision and vision["expected"])
            out["measured"] = size(vision and vision.get("size"))
        return out

    def _load_values(self, job):
        needs = self.loading.needs(job)
        if not needs:
            return {"slot": "", "load_count": "Nothing to load. Send a job first.", "tape": None, "load_part": "", "load_value": "", "load_kind": "",
                    "load_turn": "", "load_tip": None, "slots": t.slots((), ())}
        n = needs[self._slot_index(needs)]
        done = {x["slot"] for x in needs if x["loaded"]}
        tape = n["kind"] == "tape"
        tip = 1 if len(done) == len(needs) else 2 if not tape else 0 if n["slot"] <= 26 else 3
        return {"slot": n["slot"], "load_count": "%d of %d loaded" % (len(done), len(needs)),
                "tape": round(n["angle"] / 90) % 4 if tape else None, "load_part": n["part"], "load_value": "%s, %d needed" % (n["footprint"], n["count"]) + (", %d left" % n["left"] if n["left"] is not None else ""),
                "load_kind": "Tape, %g mm for each part" % (n["tape"]["pitch"] or 4) if tape else "Tray", "load_turn": "Turned %g degrees" % n["angle"], "load_tip": tip,
                "slots": t.slots(done, {x["slot"] for x in needs}, None if n["loaded"] else n["slot"])}
