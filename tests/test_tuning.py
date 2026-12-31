"""Finding the speed limits: each direction on its own, home switches measured after each."""
import pytest
from fw import Firmware
from fastapi.testclient import TestClient

from yy1.api import create_app
from yy1.config import Config
from yy1.machine import Machine, MachineError

CAPS = ("stop", "upcam", "shaper", "guard")


@pytest.fixture
def rig(make_rig):
    return make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()


@pytest.fixture
def real(tmp_path):
    made = []

    def make(stall=None):
        fw = Firmware(tmp_path, speed=200, stall=stall)
        codes = []
        m = Machine(Config(calibrated=True, settle_s=0), fw.link, None, codes.append)
        made.append(m)
        m.arm(codes[-1])
        m.home()
        return m
    yield make
    for m in made:
        m.close()


@pytest.mark.parametrize("axis", ["X", "Y"])
def test_a_good_setting_holds_on_the_real_firmware(real, axis):
    m = real()
    m.set_motion(axis, 450, 6000)
    done = m.try_axis(axis, 300, 1)
    assert set(done["off"]) == ({"X"} if axis == "X" else {"YL", "YR"}) and all(abs(v) <= .02 for v in done["off"].values())
    assert m.homed and m.motion[axis] == [450, 6000] and len(done["seconds"]) == 4
    m.home()                                      # homes at its own speed, then puts the new one back
    assert m.motion[axis] == [450, 6000]


@pytest.mark.parametrize("axis,stall", [("X", "0,1,60000"), ("X", "0,0,60000"), ("Y", "1,1,60000"), ("Y", "1,0,60000"), ("Y", "2,1,60000"), ("Y", "2,0,60000")])
def test_a_stall_is_caught_in_either_direction(real, axis, stall):
    m = real(stall)
    m.set_motion(axis, 300, 4000)
    m.try_axis(axis, 200, 1)                      # 48000 steps a second: still follows
    m.set_motion(axis, 420, 6000)
    with pytest.raises(MachineError, match="lost"):
        m.try_axis(axis, 200, 1)
    assert not m.homed and m.motion[axis] == {"X": [350, 5000], "Y": [300, 4000]}[axis]
    if axis == "Y":                               # only one side stalled, so the gantry is twisted: a person has to look
        with pytest.raises(MachineError, match="disagree"):
            m.home()
        return
    m.home()
    assert all(abs(v) <= .02 for v in m.try_axis(axis, 100, 0)["off"].values())


@pytest.mark.parametrize("name,axis", [("X", "X"), ("YL", "Y"), ("YR", "Y")])
@pytest.mark.parametrize("lost", [.1, -.1, 1.5, -3])
def test_small_losses_count_too(rig, name, axis, lost):
    m = rig.machine
    m.check_edges(axis)
    rig.world.lost = {name: lost}
    with pytest.raises(MachineError, match="lost steps"):
        m.check_edges(axis)
    assert not m.homed


def test_what_may_be_set(rig):
    m = rig.machine
    m.set_motion("X", 750, 30000)
    m.set_motion("J", 2800, 60000)
    m.set_lowering(700, 16000)
    for bad in (("X", 751, 1000), ("Y", 100, 30001), ("Z", 10, 1000), ("X", float("nan"), 1000), ("I", 2801, 1000)):
        with pytest.raises(MachineError):
            m.set_motion(*bad)
    for bad in (("X", 101), ("E", 29), ("Q", 50)):
        with pytest.raises(MachineError):
            m.set_current(*bad)
    for bad in (("X", 326, 1), ("X", 300, 11), ("I", 100, 1)):
        with pytest.raises(MachineError):
            m.try_axis(*bad)
    m.caps.discard("guard")
    with pytest.raises(MachineError, match="newer main-board"):
        m.try_axis("X", 100, 0)
    with pytest.raises(MachineError):
        m.set_lowering(200, 1200)


def test_turning_ends_where_it_began(rig):
    rig.machine.try_turning(2, 2)
    assert rig.machine.position["J"] == 0


def test_over_the_web(rig):
    with TestClient(create_app(rig.machine, "a" * 16), headers={"Authorization": "Bearer " + "a" * 16}) as c:
        assert c.post("/api/tune", json={"axis": "X", "speed": 300, "accel": 2000}).json()["X"] == [300, 2000]
        assert c.post("/api/tune/try", json={"axis": "X", "stroke": 50, "repeats": 0}).json()["off"] == {"X": 0}
        assert c.post("/api/tune/current", json={"axis": "X", "percent": 90}).status_code == 200
        assert c.post("/api/tune/shaper", json={"x": 40, "y": 30}).status_code == 200
        assert c.post("/api/tune/turning", json={"nozzle": 2, "repeats": 1}).status_code == 200
