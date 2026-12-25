"""Connects the YY1's touchscreen pages to the machine, the jobs and the slots.

A Panel needs the machine, the job runner, the loading list and a Touchscreen. Call handle() for each message from the display and
refresh() a few times a second. Slow actions run on their own thread, so Stop is never stuck behind a move.
"""
import queue
import threading

from . import touchscreen as t
from .machine import MachineError

STEPS = (0.1, 1, 10)
PROBLEMS = ("pick", "vision", "empty", "nozzle", "other")
VERDICT = {"looking": 0, "good": 1, "unsure": 2, "bad": 3}
JOB_FAMILY = ("job", "empty", "problem", "stopped")
NOTE_SECONDS = 5


def wrapped(text, width, lines):
    """Break text into exactly `lines` lines. What doesn't fit is cut."""
    out = [""]
    for word in str(text or "").split():
        if out[-1] and len(out[-1]) + 1 + len(word) > width:
            out.append(word)
        else:
            out[-1] = (out[-1] + " " + word).strip()
    return (out + [""] * lines)[:lines]


class Panel:
    def __init__(self, machine, jobs, loading, screen, address="", wifi="", board=""):
        self.machine, self.jobs, self.loading, self.screen = machine, jobs, loading, screen
        self.fixed = {"address": address, "wifi": wifi, "mainboard": board}
        self.step, self.slot, self.note, self.situation = 1, None, (0, ""), None
        self.tasks = queue.Queue(maxsize=1)
        threading.Thread(target=self._work, daemon=True).start()

    def begin(self):
        self.screen.begin()
        self.situation = None
        self.refresh()

    # -- buttons
    def handle(self, address, data):
        key = self.screen.event(address, data)
        if key == "stop":
            threading.Thread(target=self.machine.stop, args=("stopped from the touchscreen",), daemon=True).start()
        elif key == "arm":
            self.machine.arm_by_person("from the touchscreen")
            self.screen.show("machine")
        elif key == "arm_page":
            self.screen.page = "arm"
        elif key == "cancel":
            self.screen.page = "machine"
        elif key == "disarm":
            self.machine.disarm("disarmed from the touchscreen")
        elif key == "agent":
            self.machine.allow_agent(not self.machine.agent_allowed)
        elif key == "step":
            self.step = (self.step + 1) % 3
        elif key in ("previous", "loaded"):
            self._loading(key)
        elif key == "tab_job":
            self.situation = None             # the display opened the plain Job page; show the right one
        elif key and not key.startswith("tab_"):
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

    def _act(self, key):
        m, job, step = self.machine, self.jobs.current(), STEPS[self.step]
        if key == "home":
            m.home()
        elif key in ("x-", "x+", "y-", "y+"):
            m.jog(key[0], step if key[1] == "+" else -step)
        elif key[:-1] in ("up", "down"):
            m.jog("down" + key[-1], min(step, 5) if key.startswith("down") else -min(step, 5))
        elif key[:-1] in ("left", "right"):
            m.jog("turn" + key[-1], step if key.startswith("left") else -step)
        elif key in ("vacuum1", "vacuum2", "pump"):
            m.actuate(key, not m.actuators[key])
        elif key == "discard":
            held = [n for n in (1, 2) if m.held[n]]
            if not held:
                raise MachineError("No part is held")
            m.discard(held[0])
        elif key == "look":
            look = m.last_look
            if not look or not m.held[look["nozzle"]]:
                raise MachineError("No part is held")
            m.inspect(look["nozzle"], look["footprint"], look["angle"])
        elif job is None:
            raise MachineError("No job is loaded")
        elif key == "main" and not m.armed:
            self.screen.show("arm")
        elif key == "main" and job.state == "running":
            self.jobs.pause(job.id)
        elif key == "main" and not m.homed:
            m.home()
        elif key in ("main", "retry"):
            self.jobs.start(job.id)
        elif key == "skip":
            self.jobs.skip(job.id)
        elif key == "stop_job":
            self.jobs.cancel(job.id)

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
        self.screen.hold_bar()
        situation = self._situation()
        if situation != self.situation:
            urgent = situation in ("problem", "stopped") and self.screen.page != "arm"
            self.situation = situation
            if self.screen.page in JOB_FAMILY + (None,) or urgent:
                self.screen.show(situation)

    def _situation(self):
        job = self.jobs.current()
        if self.machine.stopped:
            return "stopped"
        if job is None:
            return "empty"
        return "problem" if job.state == "paused" and job.problem else "job"

    def _state(self, job):
        m = self.machine
        if m.stopped:
            return 5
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
        out = {**self.fixed, "state": self._state(job), "step_size": self.step, "reason": m.stopped or "",
               "position": note[:31] or "X %.2f  Y %.2f  Z %.2f" % (p["X"], p["Y"], p["Z"]),
               "agent": "Allowed" if m.agent_allowed else "Off", "agent_on": m.agent_allowed,
               **{n: m.actuators[n] for n in ("vacuum1", "vacuum2", "pump")}}
        out.update(self._job_values(job, note))
        out.update(self._load_values(job, note))
        out.update(self._look_values(note))
        return out

    def _job_values(self, job, note):
        if not job:
            return {"job": "", "placed": 0, "total": 0, "main": None, "progress": []}
        d = job.as_dict()
        left = d["seconds_left"]
        now = d["coming"][:1]
        out = {"job": d["name"], "placed": d["placed"], "total": d["total"] - sum(x.skip for x in job.file.placements),
               "main": self._main(job), "progress": t.progress(job.index, d["total"]),
               "left": "Finished" if job.state == "done" else "" if left is None else "About %d min left" % (left / 60) if left >= 90 else "About a minute left",
               "rejects": "%d thrown away" % d["rejects"] if d["rejects"] else "",
               "part": "%s  %s" % (now[0]["designator"], now[0]["comment"]) if now else "",
               "where": "Slot %d, nozzle %d" % (now[0]["feeder"], now[0]["nozzle"]) if now else "",
               "step": note or ("Pausing after this part" if job.state == "pausing" else self.machine.doing)}
        for i in range(3):
            row = d["coming"][i + 1:i + 2]
            out["next%d" % (i + 1)] = "%s  %s" % (row[0]["designator"], row[0]["comment"]) if row else ""
        if job.problem:
            out["problem"] = PROBLEMS.index(job.problem)
            out["detail1"] = out["part"]
            out["detail2"], out["detail3"] = wrapped(note or job.reason, 60, 2)
        return out

    def _load_values(self, job, note):
        needs = self.loading.needs(job)
        if not needs:
            return {"slot": 0, "load_count": "", "tape": None, "load_part": "Nothing to load", "load_value": "", "load_kind": "", "load_turn": "",
                    "load_tip": None, "slots": []}
        n = needs[self._slot_index(needs)]
        done = {x["slot"] for x in needs if x["loaded"]}
        tape = n["kind"] == "tape"
        tip = 1 if len(done) == len(needs) else 0 if tape else 2
        return {"slot": n["slot"], "load_count": note or "%d of %d loaded" % (len(done), len(needs)),
                "tape": round(n["angle"] / 90) % 4 if tape else None, "load_part": n["part"], "load_value": "%s, %d needed" % (n["footprint"], n["count"]),
                "load_kind": "Tape, %g mm for each part" % n["advance"] if tape else "Tray", "load_turn": "%g degrees" % n["angle"], "load_tip": tip,
                "slots": t.slots(done, {x["slot"] for x in needs}, None if n["loaded"] else n["slot"])}

    def _look_values(self, note):
        look = self.machine.last_look
        if not look:
            return {"verdict": None, "outline": [], "look_note1": note[:34] or "The live picture is on the small", "look_note2": "" if note else "camera screen, not here.",
                    **dict.fromkeys(("seen_part", "expected", "measured", "offset", "turned", "vacuum"), "")}
        size = lambda s: "%.1f x %.1f mm" % tuple(s) if s else "-"
        part = self.machine.held[look["nozzle"]]
        good = look["verdict"] == "good"
        notes = wrapped(note or look.get("note"), 34, 2)
        return {"verdict": VERDICT[look["verdict"]], "seen_part": look["footprint"] or "-", "expected": size(look["expected"]),
                "measured": size(look.get("size")), "offset": "%+.2f, %+.2f" % (look["x"], look["y"]) if good else "-",
                "turned": "%+.1f deg" % look["turned"] if good else "-", "vacuum": "Part held" if part else "No part",
                "look_note1": notes[0], "look_note2": notes[1],
                "outline": t.outline(look["expected"], look.get("size") or look["expected"], (look["x"], look["y"])) if good and look["expected"]
                else t.outline(look["expected"]) if look["expected"] else []}
