"""The touchscreen buttons, driving the simulated machine through the same code as the real screen."""
import pytest
from conftest import EXAMPLE, wait_for
from test_touchscreen import Display, text_on

from yy1 import touchscreen as t
from yy1.jobs import JobRunner
from yy1.loading import Loading
from yy1.panel import Panel, duration, figure


@pytest.fixture
def ui(make_rig):
    rig = make_rig(speed=50)
    now = [0.0]
    rig.jobs, rig.loading = JobRunner(rig.machine), Loading(rig.cfg)
    rig.panel = Panel(rig.machine, rig.jobs, rig.loading, t.Touchscreen(Display(), clock=lambda: now[0]), "http://yy1.local")
    rig.panel.begin()
    keys = {v: int(k) for k, v in t.MAP["keys"].items()}
    rig.press = lambda name: rig.panel.handle(t.MAP["key_address"], keys[name].to_bytes(2, "big"))
    rig.page = lambda: next(k for k, v in t.MAP["pages"].items() if v == int.from_bytes(rig.panel.screen.link.read(0x85, 1), "big"))

    def shown(name):
        rig.panel.refresh()
        item = t.LIVE[name]
        if item["kind"] == "text":
            return text_on(rig.panel.screen.link, name)
        return int.from_bytes(rig.panel.screen.link.read(item["address"], 1), "big")
    rig.shown = shown
    return rig


def test_job_from_the_screen(ui):
    assert ui.page() == "empty" and ui.shown("address") == "http://yy1.local"
    job = ui.jobs.load("demo.csv", EXAMPLE)
    assert ui.shown("main") == 3 and ui.page() == "ready"
    assert ui.shown("job_title") == "demo" and ui.shown("job_about").startswith("4 parts")
    assert [ui.shown("mark_" + n) for n in ("load", "arm", "home", "check")] == [1, 0, 0, 2]
    for n in ui.loading.needs(job):
        ui.loading.set(n["slot"], n["part"], n["footprint"])
    assert [ui.shown("mark_" + n) for n in ("load", "arm", "home", "check")] == [2, 1, 0, 2]
    ui.press("main")
    assert ui.machine.armed and ui.shown("main") == 4 and ui.shown("arm") == 1
    ui.press("main")
    assert wait_for(lambda: ui.machine.homed)
    assert ui.shown("main") == 0
    ui.press("main")
    assert wait_for(lambda: job.state == "done")
    assert ui.shown("count") == "4 of 4 placed" and ui.shown("part") == "Finished" and ui.shown("time_left") == "0"
    assert ui.page() == "job" and all(line[0] == t.WHITE for line in ui.panel.values()["map_lines"][-4:])


def test_stop_shows_why_and_needs_arming(ui):
    ui.machine.arm_by_person("test")
    ui.press("stop")
    assert wait_for(lambda: ui.machine.stopped)
    assert ui.shown("reason") == "Stopped from the touchscreen" and ui.page() == "stopped" and ui.shown("state") == 5
    ui.press("home")
    assert wait_for(lambda: "Not armed" in ui.shown("banner"))
    ui.press("arm")
    assert ui.machine.armed
    ui.press("tab_job")
    ui.panel.refresh()
    assert ui.page() == "empty"


def test_stop_works_while_a_button_action_is_running(ui):
    ui.machine.arm_by_person("test")
    ui.world.speed = 1
    ui.press("home")
    assert wait_for(lambda: ui.machine._depth)
    ui.press("stop")
    assert wait_for(lambda: ui.machine.stopped and not ui.machine._depth, 5)


def test_loading_walks_through_every_slot(ui):
    ui.jobs.load("demo.csv", EXAMPLE)
    seen = []
    for _ in range(3):
        seen.append(ui.shown("slot"))
        ui.press("loaded")
    assert seen == ["1", "27", "53"] and ui.shown("load_count") == "3 of 3 loaded" and ui.shown("load_tip") == 1
    ui.press("previous")
    assert ui.shown("slot") == "27"


def test_missing_mark(ui):
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.machine.arm_by_person("test")
    ui.machine.home()
    job.state, job.problem, job.reason = "paused", "mark", "can't see the mark at 3, 3"
    assert ui.shown("problem") == 5 and ui.page() == "problem" and ui.shown("retry") == 0
    ui.press("skip")
    assert wait_for(lambda: "found first" in ui.shown("banner")) and job.index == 0


def test_short_reel_and_unsure_part(ui):
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.loading.set(1, "100nF", "0603", 1)
    assert ui.shown("banner") == "Slot 1 runs out 1 part early"
    ui.panel.slot = 1
    assert ui.shown("load_value") == "0603, 2 needed, 1 left"
    job.state, job.problem, job.reason = "paused", "unsure", "the controller restarted while C1 was being placed"
    assert ui.shown("problem") == 6 and ui.page() == "problem"
    assert "C1" in ui.shown("detail1") and "Skip part" in ui.shown("detail2")
    ui.press("skip")
    assert wait_for(lambda: job.placed == ["C1"])


def test_problem_page_and_skip(ui):
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.machine.arm_by_person("test")
    ui.machine.home()
    job.state, job.problem, job.reason = "paused", "vision", "looks of the right size disagree"
    assert ui.shown("problem") == 1 and ui.page() == "problem" and ui.shown("detail1").startswith("Looks of")
    ui.press("skip")
    assert wait_for(lambda: job.index == 1)
    ui.panel.refresh()
    assert ui.page() == "job" and ui.shown("main") == 2


def test_jog_and_switches(ui):
    ui.press("x+")
    assert wait_for(lambda: "Not armed" in ui.shown("banner"))
    ui.machine.arm_by_person("test")
    ui.machine.home()
    ui.press("x+")
    assert wait_for(lambda: ui.machine.position["X"] == 1)
    ui.press("down1")
    assert wait_for(lambda: ui.machine.position["Z"] == -1)
    ui.press("up1")
    assert wait_for(lambda: ui.machine.position["Z"] == 0)
    ui.press("vacuum2")
    assert wait_for(lambda: ui.shown("vacuum2") == 1)
    ui.press("agent")
    assert not ui.machine.agent_allowed and ui.shown("agent") == 0


def test_one_tap_arms_and_one_tap_disarms(ui):
    ui.panel.refresh()
    ui.press("arm")
    assert ui.machine.armed and ui.shown("arm") == 1
    ui.press("arm")
    assert not ui.machine.armed and ui.shown("arm") == 0


def test_a_tap_on_disarm_never_arms(ui):
    ui.press("arm")
    ui.panel.refresh()
    ui.machine.disarm()                       # it changed after the screen was drawn
    ui.press("arm")
    assert not ui.machine.armed


def test_held_big_part_goes_back_to_its_tray(ui):
    job = ui.jobs.load("demo.csv", "\n".join(l for l in EXAMPLE.splitlines() if not l.startswith(("C1", "C2", "R1", "R2"))))
    ui.machine.arm_by_person("test")
    ui.machine.home()
    ui.world.fail_vision = 99
    ui.jobs.start(job.id)
    assert wait_for(lambda: job.state == "paused")
    assert ui.shown("problem") == 1 and ui.shown("retry") == 1 and ui.shown("discard") == 2 and ui.shown("holding") == "2, has a part"
    assert ui.shown("expected") == "12.1 x 11.1 mm"
    ui.press("skip")
    assert wait_for(lambda: "still held" in ui.shown("banner")) and job.index == 0
    ui.press("discard")
    assert wait_for(lambda: ui.world.returned and not ui.machine._depth)
    assert ui.shown("discard") == 0 and not ui.world.wasted and not ui.world.dropped


def test_durations():
    assert [duration(s) for s in (None, 1, 61, 5940, 6060, 7500)] == ["-", "1 min", "2 min", "99 min", "1h 41", "2h 05"]
    assert [figure(s) for s in (None, 0, 61, 5940, 6060, 7500)] == [("-", 0), ("0", 0), ("2", 0), ("99", 0), ("1:41", 1), ("2:05", 1)]


def test_continue_after_a_nozzle_change_counts_as_looking(ui, make_rig):
    from yy1.config import Config
    rig = make_rig(speed=2000, caps=("stop", "watchdog", "holder"), cfg=Config(holder=(20.0, 6.0)))
    ui.machine.close()
    ui.machine, ui.jobs = rig.machine, JobRunner(rig.machine)
    ui.panel.machine, ui.panel.jobs = ui.machine, ui.jobs
    ui.machine.confirm_nozzles(rig.world.fitted, rig.world.places)
    rig.ready()
    text = EXAMPLE.replace("NozzleChange,OFF,BeforeComponent,1,Head1,Drop,Station1,PickUp,Station1,",
                           "NozzleChange,ON,BeforeComponent,1,Head1,Drop,Station1,PickUp,Station2,", 1)
    job = ui.jobs.load("demo.csv", text)
    ui.press("main")
    assert wait_for(lambda: job.state == "paused")
    assert ui.shown("detail1") == "Check that head 1 now has CN100" and ui.shown("retry") == 2 and ui.page() == "problem"
    ui.press("retry")
    assert wait_for(lambda: job.state == "done"), job.reason


def test_setup_and_queue_controls(ui, tmp_path):
    from yy1.setup import Setup
    ui.machine.setup = Setup(ui.cfg, tmp_path)
    ui.press("tab_setup")
    ui.press("set_+10")
    ui.press("set_+1")
    assert ui.shown("setup_value") == "11"
    ui.press("set_save")
    assert ui.machine.setup.saved["touch_depth"] == 11
    assert "PCB" in ui.shown("setup_name")
    a = ui.jobs.load("first", EXAMPLE)
    ui.jobs.load("second", EXAMPLE)
    ui.press("tab_queue")
    assert ui.shown("pick0_name") == "second" and ui.shown("pick1_name") == "first"
    ui.press("pick1")
    assert ui.jobs.current() is a and not ui.machine.armed
    ui.machine.last_look = {"job": a.id, "designator": "C1", "attempt": a.attempt, "footprint": "0603", "verdict": "good"}
    assert ui.shown("step") == "Camera check is good"
    a.attempt += 1
    assert "good" not in ui.shown("step")
    ui.machine.last_look["attempt"] = a.attempt
    a.index = 1
    assert "good" not in ui.shown("step")


def test_retry_save_while_disarmed(ui, tmp_path, monkeypatch):
    ui.jobs.folder = tmp_path

    def full(*args):
        raise OSError("storage full")

    with monkeypatch.context() as patch:
        patch.setattr("yy1.jobs.write_json", full)
        job = ui.jobs.load("demo.csv", EXAMPLE)
        assert ui.shown("retry") == 5 and ui.page() == "problem"
        assert "saved" in ui.shown("detail1")
    ui.press("retry")
    assert wait_for(lambda: (tmp_path / "1.json").exists())
    assert job.state == "ready" and not ui.machine.armed
    assert not any(ui.board.pos.values())
