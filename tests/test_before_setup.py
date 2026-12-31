"""Before the machine is measured: homing, moving and the movement calibration at full speed, lowering slowly, and nothing else."""
import re

import pytest

from conftest import EXAMPLE, wait_for
from yy1 import shake
from yy1.jobs import JobRunner
from yy1.machine import MachineError, NotArmed
from yy1.setup import RELEASE, Setup


@pytest.fixture
def rig(make_rig, monkeypatch):
    rig = make_rig(speed=5000)
    m = rig.machine
    m.setup = Setup(rig.cfg)
    rig.board.simulated, rig.board.firmware, m.screen_version = False, RELEASE, RELEASE
    rig.sent, real = [], rig.board.command
    monkeypatch.setattr(rig.board, "command", lambda line, *a, **k: (rig.sent.append(line), real(line, *a, **k))[1])
    return rig


def feeds(rig, axis):
    return [float(re.search(r"F(\d+)", s)[1]) for s in rig.sent if s.startswith("G0") and axis in s]


def test_basic_moves_work(rig):
    m = rig.machine
    with pytest.raises(NotArmed):
        m.home()
    m.arm_by_person("test")
    m.home()
    m.jog("x", 10)
    m.jog("y", -10)
    assert m.position["X"] == 10 and m.position["Y"] == 350 and max(feeds(rig, "X")) == 21000
    m.jog("down1", 1)
    with pytest.raises(MachineError, match="1 mm at most"):
        m.jog("down1", 1.5)
    m.jog("down1", -1)
    assert m.position["Z"] == 0 and max(feeds(rig, "Z")) <= 375
    m.jog("turn1", 90)
    m.move(50, 50)


def test_everything_else_stays_locked(rig):
    m = rig.machine
    runner = JobRunner(m)
    job = runner.load("board", EXAMPLE)
    m.arm_by_person("test")
    m.home()
    rig.sent.clear()
    for action in (lambda: m.pick(1, 1), lambda: m.feed(1), lambda: m.discard(1), lambda: m.actuate("pump", True),
                   lambda: m.actuate(name="vacuum1", on=True), lambda: m.clear_nozzles()):
        with pytest.raises(MachineError, match="Setup first"):
            action()
    with pytest.raises(MachineError, match="Finish measurements"):
        runner.start(job.id)
    assert not [s for s in rig.sent if s != "M122"] and m.armed
    m.actuate("pump", False)


def test_wrong_versions_still_block_arming(rig):
    rig.machine.screen_version = "0.8"
    with pytest.raises(MachineError, match="need 0.10"):
        rig.machine.arm_by_person("test")
    assert not rig.machine.armed


def test_shake_strokes_at_full_speed(rig, monkeypatch):
    monkeypatch.setattr(shake, "COUNTDOWN", 0)
    monkeypatch.setattr(shake, "PAUSE", 0)
    m = rig.machine
    m.arm_by_person("test")
    JobRunner(m).shake()
    assert wait_for(lambda: not m.shaking, 20) and m.shake_text.startswith("Finished")
    fastest = max(f for what, _, f, _ in shake.strokes() if what == "go")
    assert max(feeds(rig, "X")) == pytest.approx(18000, abs=1) and fastest <= 15000   # the way to the first stroke is the fastest


def test_homing_never_runs_at_the_raised_limits(rig):
    """The firmware's seek speed for Y is held down only by its limit, so that has to be back before every homing."""
    m = rig.machine
    m.arm_by_person("test")
    m.home()
    m.move(100, 100)
    m.lowering = {"speed": 150, "accel": 1200}
    rig.sent.clear()
    m.home()
    order = [s for s in rig.sent if s.startswith(("G28", "M203", "M204"))]
    turning = "M203 I60000 J60000"
    assert order == ["M203 X10000 Y4000", "M204 X1500 Y800 I1125 J1125", "M203 I21090 J21090", "M203 Z21129", "M204 Z1124", "G28 B1",
                     "M203 X21000 Y18000", "M204 X5000 Y4000 I10000 J10000", turning, "M203 Z33716", "M204 Z4495"]


def test_each_axis_keeps_to_its_own_top_speed(rig):
    m = rig.machine
    m.arm_by_person("test")
    m.home()
    for x, y in ((364, 360), (364, 0), (0, 368), (300, 350), (10, 20)):
        a = dict(m.position)
        rig.sent.clear()
        m.move(x, y)
        feed, way = max(feeds(rig, "X")), (abs(x - a["X"]), abs(y - a["Y"]))
        speeds = [feed * w / (way[0] ** 2 + way[1] ** 2) ** .5 for w in way]
        assert speeds[0] <= 21001 and speeds[1] <= 18001 and (speeds[0] > 20990 or speeds[1] > 17990)
