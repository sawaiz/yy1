"""Faster up and down, slow near contact, and noticing lost motor steps."""
import re

import pytest
from fastapi.testclient import TestClient

from yy1.api import create_app
from yy1.machine import MachineError

CAPS = ("stop", "upcam", "shaper")


def heights(rig, action):
    lines, send = [], rig.machine.link.command
    rig.machine.link.command = lambda line, *a, **k: (lines.append(line), send(line, *a, **k))[1]
    try:
        action()
    finally:
        rig.machine.link.command = send
    return [(float(m[1]), float(m[2])) for m in (re.match(r"G0 Z(\S+) F(\d+)", l) for l in lines) if m]


@pytest.fixture
def rig(make_rig):
    return make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()


def test_usual_speed_depends_on_the_board(rig, make_rig):
    """What older firmware takes, and as slow as ever on a board that isn't ours."""
    assert heights(rig, lambda: rig.machine.pick(53, 2, 1.0)) == [(9, 6600), (11, 1500), (9, 1500), (0, 6600)]
    new = make_rig(speed=5000, caps=(*CAPS, "guard"), stock_camera=True).ready()
    assert heights(new, lambda: new.machine.pick(53, 2, 1.0))[0] == (9, 10800)
    other = make_rig(speed=5000).ready()
    assert heights(other, lambda: other.machine.pick(53, 2, 1.0)) == [(11, 1500), (0, 1500)]


@pytest.mark.parametrize("nozzle,sign", [(1, -1), (2, 1)])
def test_fast_above_and_slow_near_contact(rig, nozzle, sign):
    m = rig.machine
    m.set_lowering(80, 300)
    want = [(9 * sign, 4800), (11 * sign, 1500), (9 * sign, 1500), (0, 4800)]
    assert heights(rig, lambda: m.pick(53, nozzle, 1.0)) == want
    assert heights(rig, lambda: m.put_back(nozzle)) == want
    assert rig.world.returned and not rig.world.dropped


def test_the_trial_stays_above_the_bed(rig):
    m = rig.machine
    m.set_lowering(80)
    done = {}
    moves = heights(rig, lambda: done.update(m.try_lowering(53, 2, 2)))
    assert max(z for z, _ in moves) == pytest.approx(rig.cfg.touch_depth - 4)
    assert len(done["seconds"]) == 2 and done["edge"] == 50 and m.position["Z"] == 0 and m.homed
    for wrong in ({"clearance": 3.9}, {"strokes": 0}, {"strokes": 11}, {"clearance": float("nan")}):
        with pytest.raises(MachineError):
            m.try_lowering(53, 2, **wrong)


@pytest.mark.parametrize("lost", [30, -30, 200, -400])
def test_lost_steps_stop_everything(rig, lost):
    m = rig.machine
    m.set_lowering(120, 900)
    m.check_height()
    rig.world.z_lost = lost
    with pytest.raises(MachineError, match="lost steps"):
        m.check_height()
    assert not m.homed and m.lowering == {"speed": 25.0, "accel": 300.0}
    with pytest.raises(MachineError, match="not homed"):
        m.pick(53, 2)
    rig.world.z_lost = 0
    m.home()
    assert m.check_height()["edge"] == 50


@pytest.mark.parametrize("speed,accel", [(24, 300), (151, 300), (50, 299), (50, 1201), (float("nan"), 300)])
def test_limits(rig, speed, accel):
    with pytest.raises(MachineError):
        rig.machine.set_lowering(speed, accel)
    assert rig.machine.lowering == {"speed": 110.0, "accel": 800.0}


def test_over_the_web(rig):
    with TestClient(create_app(rig.machine, "a" * 16), headers={"Authorization": "Bearer " + "a" * 16}) as c:
        assert c.post("/api/lowering", json={"speed": 60}).json() == {"speed": 60, "accel": 300}
        assert c.post("/api/lowering/try", json={"slot": 53, "nozzle": 2, "strokes": 1}).json()["edge"] == 50
        assert c.post("/api/lowering/check").json() == {"edge": 50}
