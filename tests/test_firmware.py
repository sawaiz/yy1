"""The real firmware core, compiled for this computer, driven over its serial protocol."""
import math
import subprocess
import threading
import time

import pytest
from fw import FIRMWARE, H1, H2, X, YL, YR, Z, Firmware

from yy1.link import HEARTBEAT, STOP, LinkError


@pytest.fixture(scope="session", autouse=True)
def build():
    subprocess.run(["make", "-s", "host"], cwd=FIRMWARE, check=True)


@pytest.fixture
def fw(tmp_path):
    made = []

    def make(**kw):
        made.append(Firmware(tmp_path, **kw))
        return made[-1]
    yield make
    for f in made:
        assert f.process.poll() is None, "the firmware crashed"
        f.close()


def fails(f, line, text):
    with pytest.raises(LinkError, match=text):
        f(line)


@pytest.mark.parametrize("start", ["8000,8000,0", "58000,58800,-2500", "100,100,3000", "30000,50,-200", "0,0,40"])
def test_homing_finds_the_same_zero_from_anywhere(fw, start):
    f = fw(speed=1000, start=start)
    f("G28", 120)
    assert f.values("M114") == {"X": 0, "Y": 0, "Z": 0, "I": 0, "J": 0}
    steps, _ = f.replay()
    at = steps[-1][1]
    assert at[X] == 0 and at[Z] == 0 and at[YL] == at[YR] == 368 * 160
    for _, p in steps:
        assert p[YL] == p[YR]                    # the gantry never racks
        assert p[X] >= -5 and p[YL] >= -5        # never past the end stop


def test_homing_can_end_at_the_back(fw):
    f = fw(speed=1000, start="8000,8000,0")
    fails(f, "G28 C1", "bad gcode")
    f("G28 B1", 120)
    assert f.values("M114") == {"X": 0, "Y": 368, "Z": 0, "I": 0, "J": 0}
    assert max(p[YL] for _, p in f.replay()[0]) <= 8000 + 10 * 160           # never sent to the front
    f("G0 X10 Y360 F3000")
    assert f.values("M114")["Y"] == 360


def test_nothing_moves_before_homing(fw):
    f = fw()
    for line in ("G0 X1", "G0 Z1", "G1 Y5"):
        fails(f, line, "machine not homed")
    assert f.replay()[0] == []


@pytest.mark.parametrize("fault,text", [
    ("x-dead", "X home switch not reached"), ("y-none", "Y home switch not reached"),
    ("y-dead", "Y sides disagree"),
    ("z-dead", "Z home switch not found"), ("x-stuck", "X home switch stuck")])
def test_homing_faults_are_reported(fw, fault, text):
    f = fw(speed=1000, fault=fault)
    with pytest.raises(LinkError, match=text):
        f("G28", 120)
    fails(f, "G0 X1", "not homed")


def test_moves_are_straight_and_exact(fw):
    f = fw(speed=500)
    f("G28", 120)
    f("G0 X10 Y10")
    mark = len(f.replay()[0])
    f("G0 X210 Y85 I90 J-45 F9000")
    assert f.values("M114") == {"X": 210, "Y": 85, "Z": 0, "I": 90, "J": -45}
    steps = f.replay()[0][mark:]
    for _, p in steps:
        x, y = p[X] / 160, 368 - p[YL] / 160
        assert abs((x - 10) * 75 - (y - 10) * 200) / math.hypot(75, 200) < 0.02
    assert steps[-1][1][H1] == -3200 and steps[-1][1][H2] == 1600


def profile(times):
    """Step rates, and the change of rate per second, smoothed over ten steps."""
    rate = [10 / (times[i + 10] - times[i]) for i in range(len(times) - 10)]
    # divided by the time between the middles of the two windows
    accel = [(rate[i + 10] - rate[i]) / ((times[i + 20] - times[i]) / 2) for i in range(len(rate) - 10)]
    return rate, accel


@pytest.mark.parametrize("line,axis,top,limit", [
    ("G0 X200 F99999", X, 10000 / 60 * 160, 1500 * 160),
    ("G0 X200 F3000", X, 3000 / 60 * 160, 1500 * 160),
    ("G0 Y200 F99999", YL, 4000 / 60 * 160, 800 * 160),
    ("G0 I180", H1, 12500, 40000)])
def test_speed_and_acceleration_stay_in_limits(fw, line, axis, top, limit):
    f = fw(speed=500)
    f("G28", 120)
    mark = len(f.replay()[0])
    f(line)
    steps = f.replay()[0][mark:]
    rate, accel = profile([t for t, _ in steps])
    assert max(rate) == pytest.approx(top, rel=0.01)
    assert max(accel) < limit * 1.1 and min(accel) > -limit * 1.1
    assert max(accel) > limit * 0.8              # and it does use them
    assert rate[0] < 2500 and rate[-1] < 2500


def test_feed_is_along_the_line(fw):
    f = fw(speed=500)
    f("G28", 120)
    mark = len(f.replay()[0])
    f("G0 X150 Y150 F3000")
    steps = f.replay()[0][mark:]
    middle = steps[len(steps) // 2 - 1000:len(steps) // 2 + 1000]
    (t0, a), (t1, b) = middle[0], middle[-1]
    speed = math.hypot(a[X] - b[X], a[YL] - b[YL]) / 160 / (t1 - t0)
    assert speed == pytest.approx(50, rel=0.01)


def test_z_cam(fw):
    f = fw(speed=500)
    f("G28", 120)
    for z in (12, -12, 0.5, 20.3, -20.3, 0):
        f("G0 Z%g" % z)
        assert f.values("M114")["Z"] == pytest.approx(z, abs=0.01)
        steps = f.replay()[0][-1][1][Z]
        assert math.copysign(15.3 * (1 - math.cos(steps * 2 * math.pi / 12800)), steps) == \
            pytest.approx(z, abs=0.01)
    fails(f, "G0 Z21", "Z out of range")


def test_bad_lines_are_refused_and_do_nothing(fw):
    f = fw(speed=500)
    f("G28", 120)
    before = len(f.replay()[0])
    for line, text in [
            ("G0 X365", "X out of range"), ("G0 X5 Y-1", "Y out of range"), ("G0 X5 I181", "I out of range"),
            ("G0 X", "bad gcode"), ("G0 X1 X2", "bad gcode"), ("G0 Q1", "bad gcode"), ("g0 x1", "bad gcode"),
            ("G0 X1.2.3", "bad gcode"), ("G0 X99999999999", "bad gcode"), ("G0 X1234567890123", "bad gcode"),
            ("G0 Xnan", "bad gcode"), ("G0.5 X1", "bad gcode"), ("G2 X1", "unknown command"),
            ("M800 P2", "0 or 1"), ("M800 T1", "bad gcode"), ("M800 S1 Q99999", "Q must be"),
            ("M105 N3", "unknown sensor"), ("M203 X999999", "limit"), ("M810 A9 S1", "motor"),
            ("M810 A0 S9999", "160")]:
        fails(f, line, text)
    assert len(f.replay()[0]) == before
    assert f("; just a comment") == []
    f("G0 X1")                                   # still homed and fine


def test_long_line_is_dropped_whole(fw):
    f = fw(speed=500)
    f("G28", 120)
    f.link._serial.write(b"G0 X50 " + b" " * 300 + b"\n")
    time.sleep(0.2)
    assert b"error: line lost" in f.link._serial.read(200)
    assert f.values("M114")["X"] == 0


def test_sideways_with_nozzle_or_needle_down(fw):
    f = fw(speed=500)
    f("G28", 120)
    f("G0 X100 Y100")
    f("G0 Z12")
    fails(f, "G0 X110", "nozzle is down")
    f("G1 X110")
    f("G0 Z0")
    f("M800 D1")
    fails(f, "G0 X150", "needle is down")
    f("G0 X114")                                 # a tape pitch is fine
    fails(f, "M800 D1", "already set")
    f("M800 D0")
    f("G0 X150")


def test_needle_faults(fw):
    fails(fw(speed=50, fault="needle-dead"), "M800 D1", "did not go down")


def in_background(f, line):
    result = []

    def go():
        try:
            f(line)
            result.append("COMPLETE")
        except LinkError as error:
            result.append(str(error))
    thread = threading.Thread(target=go)
    thread.start()
    return thread, result


def test_stop_cuts_a_move_at_once(fw):
    f = fw(speed=1)
    thread, result = in_background(f, "G28")     # real time: homing takes several seconds
    time.sleep(1.0)
    f.link.realtime(STOP)
    thread.join(2)
    assert result == ["stopped"]
    count = len(f.replay()[0])
    assert count > 0
    time.sleep(0.5)
    f("M114")
    steps, _ = f.replay()
    assert len(steps) == count                   # not one pulse more
    fails(f, "G0 X1", "not homed")


def test_stop_drops_peelers_and_vibrator_but_keeps_vacuum(fw):
    f = fw(speed=20)
    f("G28", 120)
    f("M800 P1 V1 L1 R1 S1")
    f.link.realtime(STOP)
    time.sleep(0.1)
    f("M114")
    state = {}
    for _, output, on in f.replay()[1]:
        state[output] = on
    pump, vac1, _, _, peel_l, peel_r, vibrator = (state.get(i, 0) for i in range(7))
    assert (pump, vac1) == (1, 1) and (peel_l, peel_r, vibrator) == (0, 0, 0)
    fails(f, "G0 X1", "not homed")
    f("G28", 120)
    f("G0 X1")


def test_stop_inside_a_half_sent_line_kills_that_line(fw):
    f = fw(speed=500)
    f.link._serial.write(b"G2")
    time.sleep(0.05)
    f.link.realtime(STOP)
    f.link._serial.write(b"8\n")
    time.sleep(0.2)
    assert f.link._serial.read(100).strip() == b"error: stopped"
    assert f.replay()[0] == []
    f("G28", 120)                                # and only that line


def test_host_watchdog(fw):
    f = fw(speed=1)
    f.link.realtime(HEARTBEAT)
    began = time.monotonic()
    fails(f, "G28", "host timeout")
    assert 0.8 < time.monotonic() - began < 1.6


def test_lost_host_finishes_the_move_and_keeps_position(fw):
    f = fw(speed=1)
    f("G28", 120)
    f("M203 X600")
    f("G0 Z5")
    f("M800 V1")
    f.link.realtime(HEARTBEAT)
    f("G1 X20 F600")                             # two seconds, no more heartbeats
    f.link._serial.timeout = 1
    time.sleep(1.5)
    at = f.values("M114")
    assert at["X"] == 20 and at["Z"] == 0        # arrived, then lifted off
    vacuum = [on for _, output, on in f.replay()[1] if output == 1]
    assert vacuum[-1] == 1                       # the part is still held
    f("G0 X21")                                  # and no homing needed


def test_stop_still_works_after_the_host_was_lost(fw):
    f = fw(speed=1)
    f("G28", 120)
    f("M203 X600")
    f.link.realtime(HEARTBEAT)
    thread, result = in_background(f, "G0 X40")
    time.sleep(1.6)                              # past the time-out, still moving
    f.link.realtime(STOP)
    thread.join(2)
    assert result == ["stopped"]
    fails(f, "G0 X1", "not homed")


@pytest.mark.parametrize("right", [8000 - 300, 8000 + 300])
def test_homing_squares_the_gantry(fw, right):
    f = fw(speed=1000, start="8000,8000,0,%d" % right)
    f("G28", 120)
    at = f.replay()[0][-1][1]
    assert at[YL] == at[YR] == 368 * 160


def test_homing_refuses_a_badly_twisted_gantry(fw):
    f = fw(speed=1000, start="8000,8000,0,7000")
    with pytest.raises(LinkError, match="Y sides disagree"):
        f("G28", 120)
    assert all(abs(p[YL] - p[YR]) <= 1000 for _, p in f.replay()[0])
    fails(f, "G0 X1", "not homed")


def leftover(times, places, hz, damping):
    """Vibration left after a move: a spring and mass dragged along by the steps."""
    w = 2 * math.pi * hz
    wd = w * math.sqrt(1 - damping ** 2)
    end = times[-1]
    # each step is a small jump of the anchor; add up what each still does at the end
    c = s = 0.0
    for t, a, b in zip(times[1:], places, places[1:]):
        fade = math.exp(-damping * w * (end - t))
        c += (b - a) * fade * math.cos(wd * (end - t))
        s += (b - a) * fade * math.sin(wd * (end - t))
    return math.hypot(c, s) / 160 * 1000         # micrometres


@pytest.mark.parametrize("line,hz", [("X", 35), ("Y", 28), ("XY", 0)])
@pytest.mark.parametrize("distance", [0.5, 4, 37, 150])
def test_input_shaping_cancels_vibration(fw, line, hz, distance):
    move = "G0 " + " ".join("%s%g" % (a, 10 + distance * k) for a, k in zip(line, (1, 0.6))) + " F9000"
    left = {}
    for on in (0, 1):
        f = fw(speed=500)
        f("G28", 120)
        f("G0 X10 Y10")
        f("M593 X%d Y%d D0.05" % (35 * on, 28 * on))
        mark = len(f.replay()[0])
        f(move)
        steps = f.replay()[0][mark - 1:]
        for axis, motor, freq in (("X", X, 35), ("Y", YL, 28)):
            if axis in line:
                left[axis, on] = leftover([t for t, _ in steps], [p[motor] for _, p in steps], freq, 0.05)
        want = {a: 10 + distance * k for a, k in zip(line, (1, 0.6))}
        got = f.values("M114")
        assert all(got[a] == pytest.approx(v, abs=0.004) for a, v in want.items())
        if line == "XY":                         # still a straight line
            for _, p in steps:
                assert abs((p[X] / 160 - 10) * 0.6 - (368 - p[YL] / 160 - 10)) < 0.02
        rate, accel = profile([t for t, _ in steps[1:]])
        if distance > 4:
            assert max(rate) < 9000 / 60 * 160 * 1.02
    for axis in line:
        print(line, distance, axis, "left over: %.1f um plain, %.1f um shaped" % (left[axis, 0], left[axis, 1]))
        assert left[axis, 1] < 12 or left[axis, 1] < left[axis, 0] * 0.15


def test_shaper_settings(fw):
    f = fw()
    assert f.values("M593") == {"X": 0, "Y": 0, "D": 0}      # off until it has been measured
    assert f.values("M593 X42 D0.1") == {"X": 42, "Y": 0, "D": pytest.approx(0.1)}
    fails(f, "M593 X3", "frequency")
    fails(f, "M593 D0.9", "D must be")


def test_no_watchdog_without_a_heartbeat(fw):
    f = fw(speed=20)
    f("G28", 120)
    time.sleep(1.3)
    f("G0 X5")


def test_rotation_power(fw):
    """Off when idle, on for a held part, parked at zero before letting go."""
    f = fw(speed=500)
    f("G28", 120)
    f("G0 I33 J10")
    f("M800 V1")
    f("M800 E0")                                 # a part is held: no parking
    assert f.values("M114")["I"] == pytest.approx(33, abs=0.03)
    f("M800 V0")
    f("G0 I12")
    f("M800 E0")
    assert f.values("M114")["I"] == 0 and f.values("M114")["J"] == 0


def rotation_powered(f):
    f("M114")
    f.replay()
    return bool(f.power.get(3))


def test_rotation_power_goes_off_when_a_stop_lands_on_the_valve(fw):
    f = fw(speed=1)
    f("M800 V1")
    assert rotation_powered(f)
    thread, result = in_background(f, "M800 V0")
    time.sleep(0.1)
    f.link.realtime(STOP)
    thread.join(2)
    assert result == ["stopped"] and not rotation_powered(f)


def test_valve_wait_is_given_in_the_command(fw):
    f = fw(speed=1)
    for words, least, most in (("V1", .25, .6), ("V0 Q20", .02, .2), ("W1 Q0", 0, .2), ("W0", .25, .6)):
        begin = time.monotonic()
        f("M800 " + words)
        assert least <= time.monotonic() - begin < most, words
    f("M114")
    assert [(o, on) for _, o, on in f.replay()[1]] == [(1, True), (1, False), (2, True), (2, False)]
    fails(f, "M800 V1 Q10001", "Q must be")


def lapse(f):
    """Firmware seconds from the last actuator or step event until rotation power drops."""
    end = time.monotonic() + 20
    while time.monotonic() < end:
        steps, outputs = f.replay()
        when, _, on = [e for e in f.power_log if e[1] == 3][-1]
        if not on:
            return when - max(steps[-1][0], outputs[-1][0] if outputs else 0)
        time.sleep(0.05)
    raise AssertionError("rotation drivers stayed on")


def test_rotation_power_lapses(fw):
    f = fw(speed=1000)
    f("G28", 120)
    f("G0 I10")
    assert lapse(f) == pytest.approx(60, abs=2)
    f("M800 V1")                                 # a held part gets five minutes
    assert lapse(f) == pytest.approx(300, abs=2)


def test_jog_moves_one_motor_and_forgets_home(fw):
    f = fw(speed=500)
    f("G28", 120)
    before = f.replay()[0][-1][1]
    f("M810 A1 S80")
    after = f.replay()[0][-1][1]
    assert after[YL] - before[YL] == 80 and after[YR] == before[YR]
    fails(f, "G0 X1", "not homed")


def test_reports(fw):
    f = fw()
    assert f.link.capabilities() == {"stop", "watchdog", "shaper", "upcam", "downcam", "shapes", "view", "holder", "checksum", "health", "screen", "back", "guard", "valve", "ask", "peel"}
    assert f.values("M203")["Y"] == 4000
    f("M203 Y5000")
    assert f.values("M203")["Y"] == pytest.approx(5000, abs=0.1)
    assert set(f.values("M119")) == {"X", "YL", "YR", "Z", "NEEDLE", "S1", "S2"}


@pytest.mark.parametrize("depth", [-10, 10])
def test_homing_after_a_stop_lifts_the_nozzle_first(fw, depth):
    """Not knowing which side it was on, it used to push a lowered nozzle further down."""
    f = fw(speed=50)
    f("G28", 120)
    f("G0 Z%d F6000" % depth)
    before = f.replay()[0]
    low = before[-1][1][Z]
    f.link.realtime(STOP)
    f("G28", 120)
    after = [p[Z] for _, p in f.replay()[0][len(before):]]
    assert max(abs(z) for z in after if z * low > 0) <= abs(low) + 1
    assert after[-1] == before[0][1][Z] or abs(after[-1]) < 200


def test_homing_ignores_a_blip_on_a_switch(fw):
    clean, noisy = [], []
    for fault, zero in ((None, clean), ("noise", noisy)):
        f = fw(speed=1000, fault=fault, start="20000,20000,-700")
        f("G28", 120)
        zero.extend(f.replay()[0][-1][1][:4])
    assert all(abs(a - b) <= 6 for a, b in zip(clean, noisy)), (clean, noisy)


def test_asking_for_health_does_not_keep_the_nozzle_motors_on(fw):
    f = fw(speed=1000)
    f("G28", 120)
    f("M800 V1")
    began, polls = f.values_of_health(), 0
    while f.values_of_health()["TURN"] == "1":
        polls += 1
        assert int(f.values_of_health()["UP"]) - int(began["UP"]) < 400, "still on"
        time.sleep(.02)
    assert polls > 3


def test_health_says_what_is_switched_on(fw):
    f = fw(speed=100)
    f("G28", 120)
    f("M800 P1 V1")
    on = f.values_of_health()
    assert (on["PUMP"], on["VAC1"], on["VAC2"]) == ("1", "1", "0")


def test_a_jogged_motor_is_switched_off_too(fw):
    f = fw(speed=50, abandon=100000)
    f("M810 A0 S10")
    end = time.monotonic() + 10
    while time.monotonic() < end and (f.replay() and f.power.get(0)):
        time.sleep(.1)
    assert not f.power.get(0)


def test_the_shake_pattern_is_accepted_and_stays_inside(fw):
    from yy1.shake import lines
    f = fw(speed=1000)
    for line in ["M593 X0 Y0", "G28", *lines()]:
        f(line, 120)
        if line.startswith("G0"):                # all in view of one camera
            at = f.values("M114")
            assert 160 <= at["X"] <= 204 and 162 <= at["Y"] <= 206 and at["Z"] == 0


def test_motor_current(fw):
    f = fw()
    assert f.values("M906") == {"X": 85, "Y": 90, "Z": 85, "E": 55}        # NeoDen's fastest setting
    fails(f, "M906 X60 E101", "current must be")
    fails(f, "M906 Y29", "current must be")
    assert f.values("M906")["X"] == 85                                     # a refused line changes nothing
    assert f.values("M906 X60 E40") == {"X": 60, "Y": 90, "Z": 85, "E": 40}
    assert f.values("M906 E100")["E"] == 100                               # for tests, further than NeoDen


def test_full_speed_moves_arrive_and_homing_keeps_its_own_speed(fw):
    """What the service does around homing: raised limits must not reach the seek towards the switches."""
    f = fw()
    f("G28", 120)
    f("M203 X15000 Y15000")
    for x, y in ((364, 368), (0, 0), (300, 40), (150, 368)):
        f("G0 X%d Y%d F21213" % (x, y))
        at = f.values("M114")
        assert at["X"] == pytest.approx(x, abs=.01) and at["Y"] == pytest.approx(y, abs=.01)
    f("M203 X10000 Y4000")
    f("G28", 120)
    assert f.values("M203")["Y"] == pytest.approx(4000, abs=.1)


@pytest.mark.parametrize("stall,out,back", [
    ("0,1,60000", "G0 X330", "G0 X15 F3000"),            # X slips on the way out; its switch only works at the back
    ("1,1,60000", "G0 Y38", "G0 Y353 F3000"),            # one side of the gantry slips on the way out
])
def test_lost_steps_on_the_way_out_stop_the_way_back(fw, stall, out, back):
    """The home switch closes while the counts say there is far to go."""
    f = fw(speed=500, stall=stall)
    f("G28 B1", 120)
    f("G0 X15 Y%d" % (368 if stall[0] == "0" else 353))
    f("M203 X30000 Y30000")
    f("M204 X6000 Y6000")
    f(out + " F30000")
    fails(f, back, "steps were lost")
    fails(f, "G0 X50 Y300", "not homed")
    f("M203 X10000 Y4000")
    if stall.startswith("1"):
        fails(f, "G28 B1", "disagree")                   # the gantry is twisted, so a person has to look
        return
    f("G28 B1", 120)
    f("G0 X330 Y38 F3000")
    f("G0 X0 Y368 F3000")                                # and right up to the switches is still allowed


def test_high_speeds_arrive_exactly(fw):
    f = fw(speed=500)
    f("G28 B1", 120)
    f("M203 X36000 Y36000 I160000 J160000")
    f("M204 X20000 Y20000 I50000 J50000")
    for hz in (0, 40):
        f("M593 X%d Y%d" % (hz, hz))
        for x, y, j in ((350, 10, 170), (10, 350, -170), (200, 200, 0)):
            f("G0 X%d Y%d J%d F60000" % (x, y, j))
            at = f.values("M114")
            assert at["X"] == pytest.approx(x, abs=.01) and at["Y"] == pytest.approx(y, abs=.01) and at["J"] == pytest.approx(j, abs=.03)
    assert f.values("M836")["NS"] > 0
