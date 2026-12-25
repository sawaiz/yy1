"""The nozzle holder moves of the real firmware core, judged by the pulses it makes."""
import math
import threading
import time

import pytest
from fw import X, YL, Z
from test_firmware import build, fails, fw, in_background  # noqa: F401

from yy1.link import HEARTBEAT, STOP

GAP = {1: (65.0, 6.0), 2: (44.0, 6.0)}
SETUP = "M830 X65 Y6 U44 V6"
OPEN, HELD = {1: 0, 2: 0, 3: 47.5}, {1: -15, 2: 15, 3: 32.5}


def ready(fw, **kw):
    f = fw(**{"speed": 500, **kw})
    f("G28", 120)
    f(SETUP)
    return f


def height(steps):
    return math.copysign(15.3 * (1 - math.cos(steps * 2 * math.pi / 12800)), steps)


@pytest.mark.parametrize("head", [1, 2])
@pytest.mark.parametrize("place", [1, 2, 3])
@pytest.mark.parametrize("drop", [1, 0])
def test_path_matches_the_stock_one(fw, head, place, drop):
    f = ready(fw)
    mark = len(f.replay()[0])
    f("M831 H%d S%d D%d" % (head, place, drop))
    path = [(t, p[X] / 160, 368 - p[YL] / 160, height(p[Z]) * (1 if head == 2 else -1)) for t, p in f.replay()[0][mark:]]
    x, y = GAP[head]
    begin, end = (OPEN, HELD) if drop else (HELD, OPEN)
    down = [p for p in path if p[3] > 0.01]
    deepest = max(p[3] for p in path)
    assert deepest == pytest.approx(27 if drop else 28, abs=0.01)
    assert all(abs(p[2] - y) < 0.01 for p in down)
    for _, at, _, z in down:                     # sideways only at full depth
        assert z > deepest - 0.02 or min(abs(at - x - begin[place]), abs(at - x - end[place])) < 0.01
    assert down[0][1] == pytest.approx(x + begin[place], abs=0.01)
    assert down[-1][1] == pytest.approx(x + end[place], abs=0.01) and abs(path[-1][3]) < 0.01
    slide = [p for p in down if p[3] > deepest - 0.001 and min(abs(p[1] - x - begin[place]), abs(p[1] - x - end[place])) > 3]
    speed = abs(slide[-1][1] - slide[0][1]) / (slide[-1][0] - slide[0][0])
    assert speed <= 16.1                         # a quarter of the stock speed unless F says otherwise
    assert f.values("M114")["Z"] == 0
    f("G0 X10")


def test_refusals_do_not_move(fw):
    f = fw(speed=500)
    fails(f, "M831 H1 S1 D1", "not homed")
    f("G28", 120)
    fails(f, "M831 H1 S1 D1", "not set")
    fails(f, "M830 X400 Y6 U44 V6", "out of range")
    fails(f, "M830 X65 Y6", "bad gcode")
    f(SETUP)
    before = len(f.replay()[0])
    for line, text in (("H3 S1 D1", "head"), ("H1 S0 D1", "place"), ("H1 S4 D1", "place"), ("H1 S1 D2", "bad gcode"),
                       ("H1.5 S1 D1", "bad gcode"), ("H1 S1", "bad gcode"), ("H1 S1 D1 F9000", "F must"), ("H1 S1 D1 Z29", "Z must")):
        fails(f, "M831 " + line, text)
    f("M830 X65 Y6 U5 V6")
    fails(f, "M831 H2 S1 D1", "out of reach")
    f("M800 V1")
    fails(f, "M831 H1 S1 D1", "vacuum")
    f("M800 V0")
    assert len(f.replay()[0]) == before
    f("G0 Z5")
    fails(f, "M831 H1 S1 D1", "raise")
    f("G0 Z0")
    fails(f, "G0 Z21", "Z out of range")         # the extra depth is for the holder only


@pytest.mark.parametrize("depth", [0, 10])
def test_rehearsal_depth(fw, depth):
    f = ready(fw)
    mark = len(f.replay()[0])
    f("M831 H1 S2 D1 Z%d" % depth)
    assert max(abs(height(p[Z])) for _, p in f.replay()[0][mark:]) == pytest.approx(depth, abs=0.01)


def test_stopped_in_the_holder_stays_there(fw):
    f = ready(fw, speed=1, start="400,400,20")
    thread, result = in_background(f, "M831 H1 S2 D1")
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and abs(height(f.replay()[0][-1][1][Z])) < 26.9:
        time.sleep(0.05)
    f.link.realtime(STOP)
    thread.join(2)
    assert result == ["stopped"]
    f.link.realtime(HEARTBEAT)                   # and then the Pi goes away as well
    time.sleep(1.5)
    f("M114")
    steps = f.replay()[0]
    assert abs(height(steps[-1][1][Z])) > 26     # nothing lifted it
    for line in ("G28", "M831 H1 S2 D1"):
        fails(f, line, "holder|not homed")
    assert len(f.replay()[0]) == len(steps)
    for _ in range(31):                          # a person brings the nozzles level
        f("M810 A3 S160")
    f("M832")
    f("G28", 120)
    f("G0 X10")


def test_lost_host_finishes_the_whole_change_step(fw):
    f = ready(fw, speed=1, start="400,400,20")
    f("G0 X65 Y6")
    f.link.realtime(HEARTBEAT)
    f("M831 H1 S2 D1 F3000")
    at = f.values("M114")
    assert at["Z"] == 0 and at["X"] == pytest.approx(80, abs=0.01)
    f("G0 X10")
