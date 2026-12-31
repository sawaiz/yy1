"""A job keeps its place when the service dies, and never puts a part down twice without asking."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
from conftest import EXAMPLE, wait_for

from yy1.config import Config
from yy1.jobs import Job, JobRunner
from yy1.loading import Loading
from yy1.core import MachineError
from yy1.machine import Machine
from yy1.sim import SimCamera

IDLE = ("done", "paused", "stopped")


class Died(BaseException):
    """Ends the job's thread where it is, without any tidying up, as a crash would."""


def again(rig, folder):
    """The service starts again; the main board and the parts stay as they were."""
    machine = Machine(rig.cfg, rig.board, SimCamera(rig.board), rig.codes.append)
    loading = Loading(rig.cfg, folder / "loaded.json")
    from conftest import confirm_example
    confirm_example(loading)
    loading.attach(machine)
    return machine, JobRunner(machine, folder / "jobs", loading=loading)


def ready(machine):
    machine.arm_by_person("test")
    machine.home()


def crash(rig, runner, job, where, count):
    """Run the job until the count-th call of a machine method, and die there."""
    real, calls, dead = getattr(rig.machine, where), [], []

    def deadly(*a, **k):
        calls.append(1)
        if len(calls) == count:
            dead.append(1)
            raise Died
        return real(*a, **k)
    setattr(rig.machine, where, deadly)
    finish, runner._finish = runner._finish, lambda *a, **k: None if dead else finish(*a, **k)
    runner.start(job.id)
    assert wait_for(lambda: dead)
    time.sleep(.05)


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
@pytest.mark.parametrize("where,count,placing", [("pick", 2, False), ("inspect", 2, False), ("place", 1, True), ("place", 3, True)])
def test_restart_at_every_stage(make_rig, tmp_path, where, count, placing):
    rig = make_rig(speed=5000).ready()
    machine, runner = again(rig, tmp_path)
    ready(machine)
    rig.machine = machine
    job = runner.load("board", EXAMPLE)
    crash(rig, runner, job, where, count)
    machine.close = lambda: None
    done = len(rig.world.placed)

    machine, runner = again(rig, tmp_path)
    (job,) = runner.jobs.values()
    assert job.state == "paused" and len(job.placed) == done and (job.problem == "unsure") == placing
    assert not machine.armed and not machine.homed
    with pytest.raises(MachineError):
        runner.start(job.id)                    # a person arms it first
    ready(machine)
    runner.start(job.id)                        # "it is not on the board"
    assert wait_for(lambda: job.state in IDLE)
    assert job.state == "done", job.reason
    names = [round(p["x"]) for p in rig.world.placed]
    assert len(names) == len(set(names)) == 4 and not rig.world.crashes
    machine._closing.set()
    assert not list((tmp_path / "jobs").glob("*.json"))


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_part_that_is_already_there_is_not_placed_again(make_rig, tmp_path):
    rig = make_rig(speed=5000).ready()
    rig.machine, runner = again(rig, tmp_path)
    ready(rig.machine)
    job = runner.load("board", EXAMPLE)
    real = rig.machine.place

    def place_then_die(*a, **k):
        real(*a, **k)
        raise Died
    rig.machine.place = place_then_die
    runner._finish = lambda *a, **k: None
    runner.start(job.id)
    assert wait_for(lambda: len(rig.world.placed) == 1)
    time.sleep(.1)
    machine, runner = again(rig, tmp_path)
    job = runner.get(job.id)
    assert job.problem == "unsure" and "C1" in job.reason
    runner.skip(job.id)
    assert job.placed == ["C1"] and not job.skipped and job.problem is None
    ready(machine)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done"
    assert len(rig.world.placed) == 4
    machine._closing.set()


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_costly_part_is_never_thrown_away_by_a_restart(make_rig, tmp_path):
    rig = make_rig(speed=5000).ready()
    rig.machine, runner = again(rig, tmp_path)
    ready(rig.machine)
    job = runner.load("board", EXAMPLE)
    crash(rig, runner, job, "place", 4)             # U1, the nRF9151
    machine, runner = again(rig, tmp_path)
    assert machine.used[53] == 1                    # and its tray pocket stays empty
    job = runner.get(job.id)
    ready(machine)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and "take it off by hand" in job.reason
    machine._closing.set()


def test_marks_pace_and_order_come_back(make_rig, tmp_path):
    rig = make_rig()
    machine, runner = again(rig, tmp_path)
    a, b = runner.load("a", EXAMPLE), runner.load("b", EXAMPLE)
    runner.set_marks(b.id, [(3, 3), (100, 3)])
    machine._closing.set()
    machine, runner = again(rig, tmp_path)
    assert [(j.id, j.name, j.state) for j in runner.jobs.values()] == [(a.id, "a", "ready"), (b.id, "b", "ready")]
    assert runner.get(b.id).file.marks == ((3, 3), (100, 3)) and runner.load("c", EXAMPLE).id == b.id + 1
    runner.cancel(a.id)
    assert sorted(p.name for p in (tmp_path / "jobs").iterdir()) == ["2.json", "3.json"]
    machine._closing.set()


@pytest.mark.parametrize("damage", ["", "{", "[]", '{"name": "x"}', None])
def test_a_damaged_file_does_not_stop_the_service(make_rig, tmp_path, damage):
    rig = make_rig()
    machine, runner = again(rig, tmp_path)
    good = runner.load("good", EXAMPLE)
    saved = good.save()
    (tmp_path / "jobs" / "7.json").write_text(json.dumps({**saved, "index": 99}) if damage is None else damage)
    machine._closing.set()
    machine, runner = again(rig, tmp_path)
    assert list(runner.jobs) == [good.id] and any("could not be brought back" in e["message"] for e in machine.events)
    assert runner.load("next", EXAMPLE).id == 8 and (tmp_path / "jobs" / "7.json").exists()
    machine._closing.set()


def test_nozzle_plan_is_not_made_twice(make_rig):
    job = Job(1, "x", None, "")
    job.nozzles = [(0, 1, "CN040", None), (2, 1, "CN065", 2)]
    from yy1.jobfile import parse
    job.file, job.text, job.state = parse(EXAMPLE), EXAMPLE, "paused"
    back = Job.restore(1, json.loads(json.dumps(job.save())))
    assert back.nozzles == job.nozzles and back.nozzle_for(3, 1) == ("CN065", 2)


def test_full_card_pauses_a_job(make_rig, tmp_path, monkeypatch):
    rig = make_rig(speed=5000).ready()
    machine, runner = again(rig, tmp_path)
    ready(machine)

    def full(*a):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr("yy1.store.write_json", full)
    job = runner.load("board", EXAMPLE)
    assert job.problem == "save" and not rig.world.placed
    monkeypatch.undo()
    runner.retry_save(job.id)
    assert job.state == "ready" and not rig.world.placed
    runner.start(job.id)
    assert wait_for(lambda: job.state == "done")
    machine._closing.set()


def test_killing_the_real_service(tmp_path):
    """SIGKILL in the middle of a job, then a new process with the same folder."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    def start():
        return subprocess.Popen([sys.executable, "-m", "yy1", "--sim", "--sim-speed", "6", "--sim-armed", "--port", str(port), "--data", str(tmp_path)],
                                env={**os.environ, "YY1_TOKEN": "t" * 20}, stdout=subprocess.DEVNULL)

    def ask(path, body=None):
        r = urllib.request.Request("http://127.0.0.1:%d/api/%s" % (port, path), None if body is None else json.dumps(body).encode(),
                                   {"Authorization": "Bearer " + "t" * 20, "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=10) as reply:
            return json.load(reply)

    def up():
        try:
            return ask("status")
        except OSError:
            return None
    p = start()
    try:
        assert wait_for(up, 30)
        ask("home", {})
        job = ask("jobs", {"name": "board", "csv": EXAMPLE})["id"]
        for entry in ask("loading")["needs"]:
            ask("loading/%d" % entry["slot"], {"part":entry["part"], "footprint":entry["footprint"]})
        ask("jobs/%d/start" % job, {})
        assert wait_for(lambda: ask("jobs/%d" % job)["placed"] >= 1, 30)
        p.send_signal(signal.SIGKILL)
        p.wait(10)
        p = start()
        assert wait_for(up, 30)
        j = ask("status")["jobs"][0]
        assert j["id"] == job and j["state"] == "paused" and j["placed"] >= 1 and "restarted" in j["reason"]
    finally:
        p.kill()
        p.wait(10)


def test_a_finished_part_is_saved_late_and_until_then_in_doubt(make_rig, tmp_path, monkeypatch):
    """A power cut after a part is down, but before that reached the card, has to end in a question, not a second part."""
    import json
    from yy1.jobs import JobRunner
    rig = make_rig(speed=5000).ready()
    runner = JobRunner(rig.machine, tmp_path / "jobs")
    job = runner.load("board", EXAMPLE)
    seen, real = [], rig.machine.place
    monkeypatch.setattr(runner, "_save_later", lambda j: None)      # as if the power went before any of them was written

    def place(*a, **k):
        on_card = json.loads((tmp_path / "jobs" / ("%d.json" % job.id)).read_text())
        seen.append((on_card["placing"], on_card["index"], job.index))
        return real(*a, **k)
    monkeypatch.setattr(rig.machine, "place", place)
    runner.start(job.id)
    assert wait_for(lambda: job.state not in ("running", "pausing")) and seen
    assert all(placing and card == now for placing, card, now in seen)
