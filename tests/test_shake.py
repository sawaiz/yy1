"""The movement calibration: started by a person from either screen, never in anyone's way, always stoppable."""
import pytest
from conftest import EXAMPLE, wait_for
from fastapi.testclient import TestClient
from test_panel import ui  # noqa: F401

from yy1 import shake
from yy1.api import create_app
from yy1.machine import MachineError


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(shake, "PAUSE", .01)
    monkeypatch.setattr(shake, "COUNTDOWN", 1)


def test_from_the_touchscreen(ui):  # noqa: F811
    m, went = ui.machine, []
    send = m._send
    m._send = lambda line, **k: (went.append(line), send(line, **k))[1]
    ui.press("tab_shake")
    assert ui.panel.screen.page == "shake"
    ui.press("shake")
    assert wait_for(lambda: "Not armed" in ui.shown("banner")) and not went
    ui.press("arm")
    ui.press("shake")
    assert wait_for(lambda: m.shaking) and ui.shown("state") == 2
    assert wait_for(lambda: "Start filming" in ui.shown("shake_text"))
    assert wait_for(lambda: not m.shaking, 30)
    assert ui.shown("shake_text").startswith("Finished") and m.armed and not m.homed
    assert "G28 B1" in went and not any(l.startswith("G0") for l in went[:went.index("G28 B1")]) and sum(l.startswith("M800 S1") for l in went) == 8
    assert sum(l.startswith("G0") for l in went) == 1 + 8 * 7      # parking after homing, then the strokes
    assert not ui.world.crashes


def test_nothing_else_moves_meanwhile_and_it_can_be_ended(ui, monkeypatch):  # noqa: F811
    monkeypatch.setattr(shake, "COUNTDOWN", 100)
    m = ui.machine
    m.arm_by_person("test")
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.press("shake")
    assert wait_for(lambda: "Start filming" in m.shake_text)
    for act in (lambda: m.jog("x", 1), m.home, lambda: ui.jobs.start(job.id), lambda: ui.jobs.shake()):
        with pytest.raises(MachineError, match="calibration is running"):
            act()
    ui.press("shake_end")
    assert wait_for(lambda: not m.shaking, 3) and m.armed and "Ended early" in m.shake_text
    m.home()


@pytest.mark.parametrize("how", ["stop", "arm"])
def test_stop_and_disarm_end_it(ui, how, monkeypatch):  # noqa: F811
    monkeypatch.setattr(shake, "PAUSE", 5)
    m = ui.machine
    m.arm_by_person("test")
    ui.press("shake")
    assert wait_for(lambda: "Direction 1" in ui.shown("shake_text"), 10)
    ui.press(how)
    assert wait_for(lambda: not m.shaking, 3) and not m.armed and not m.homed
    assert wait_for(lambda: any(e["kind"] == how for e in list(m.events)[-2:]))      # stop() repeats itself until all is still
    m.arm_by_person("test")
    m.home()


def test_refused_with_a_part_or_a_running_job(ui):  # noqa: F811
    m = ui.machine
    m.arm_by_person("test")
    m.held[1] = {"feeder": 1}
    with pytest.raises(MachineError, match="held"):
        ui.jobs.shake()
    m.held[1] = None
    job = ui.jobs.load("demo.csv", EXAMPLE)
    job.state = "running"
    with pytest.raises(MachineError, match="job is running"):
        ui.jobs.shake()


def test_agents_cannot_start_it(make_rig):
    m, person, agent = make_rig(speed=50).machine, "p" * 20, "a" * 20
    http = TestClient(create_app(m, person, agent_token=agent))
    post = lambda who: http.post("/api/shake", headers={"Authorization": "Bearer " + who})
    m.arm_by_person("test")
    assert post(agent).status_code == 403 and not m.shaking
    assert post(person).json()["running"]
    assert wait_for(lambda: not m.shaking, 30)


def test_every_direction_stays_near_the_middle_and_within_speed():
    at, seen = None, set()
    for what, target, feed, n in shake.strokes():
        if what == "go":
            if at and feed != 3000:
                dx, dy = target["X"] - at["X"], target["Y"] - at["Y"]
                length = (dx * dx + dy * dy) ** .5
                assert length == pytest.approx(40, abs=.01)
                assert abs(dx) / length * feed <= 9001 and abs(dy) / length * feed <= 4001
                seen.add((n, round(dx, 1), round(dy, 1)))
            at = target
            assert abs(at["X"] - 182) <= 20 and abs(at["Y"] - 184) <= 20
    assert len(seen) == 16                       # each direction both ways
