"""The touchscreen buttons, driving the simulated machine through the same code as the real screen."""
import pytest
from conftest import EXAMPLE, wait_for
from test_touchscreen import Display, text_on

from yy1 import touchscreen as t
from yy1.jobs import JobRunner
from yy1.loading import Loading
from yy1.panel import Panel, wrapped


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
    assert ui.shown("main") == 3 and ui.page() == "job"
    ui.press("main")
    assert wait_for(lambda: ui.page() == "arm") and not ui.machine.armed
    ui.machine.arm_by_person("test")
    assert ui.shown("main") == 4
    ui.press("main")
    assert wait_for(lambda: ui.machine.homed)
    assert ui.shown("main") == 0
    ui.press("main")
    assert wait_for(lambda: job.state == "done")
    assert ui.shown("placed") == ui.shown("total") == 4 and ui.shown("left") == "Finished"


def test_stop_shows_why_and_needs_arming(ui):
    ui.machine.arm_by_person("test")
    ui.press("stop")
    assert wait_for(lambda: ui.machine.stopped)
    assert ui.shown("reason") == "stopped from the touchscreen" and ui.page() == "stopped" and ui.shown("state") == 5
    ui.press("home")
    assert wait_for(lambda: "not armed" in ui.shown("position"))
    ui.machine.arm_by_person("test")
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
    assert seen == [1, 27, 53] and ui.shown("load_count") == "3 of 3 loaded" and ui.shown("load_tip") == 1
    ui.press("previous")
    assert ui.shown("slot") == 27


def test_problem_page_and_skip(ui):
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.machine.arm_by_person("test")
    ui.machine.home()
    job.state, job.problem, job.reason = "paused", "vision", "looks of the right size disagree"
    assert ui.shown("problem") == 1 and ui.page() == "problem" and ui.shown("detail2").startswith("looks of")
    ui.press("skip")
    assert wait_for(lambda: job.index == 1)
    ui.panel.refresh()
    assert ui.page() == "job" and ui.shown("main") == 2


def test_jog_and_switches(ui):
    ui.press("x+")
    assert wait_for(lambda: "not armed" in ui.shown("position"))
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
    assert not ui.machine.agent_allowed and ui.shown("agent") == "Off"


def test_wrapped_text():
    assert wrapped("one two three", 7, 2) == ["one two", "three"]
    assert wrapped(None, 7, 2) == ["", ""]
