"""Board marks: the down-camera's protocol, the checks on its answers, and parts landing on a crooked board."""
import math

import pytest
from conftest import EXAMPLE, wait_for
from fastapi.testclient import TestClient
from fw import Firmware

from yy1.api import create_app
from yy1.jobfile import parse
from yy1.jobs import JobRunner
from yy1.link import LinkError
from yy1.machine import MachineError, MarkError
from yy1.marks import fit_board, on_board
from yy1.sim import wrap

CAPS = ("stop", "watchdog", "upcam", "downcam")
CORNERS = [(3.0, 3.0), (150.0, 3.0), (3.0, 190.0)]
IDLE = ("done", "paused", "stopped")


def crooked(make_rig, turn=1.2, seed=1, stock=True, marks=None):
    rig = make_rig(speed=5000, seed=seed, caps=CAPS, stock_camera=stock).ready()
    rig.world.board_turn, rig.world.marks = turn, marks
    return rig


# -- the firmware
@pytest.fixture
def camera(tmp_path):
    running = []

    def start(mode="good", at="8000,8000,0"):           # 50 mm in from the left, 318 from the front
        running.append(Firmware(tmp_path, speed=50, camera=mode, start=at, marks=[(50.4, 317.9)]))
        return running[-1]
    yield start
    for f in running:
        f.close()


def test_firmware_asks_and_reads_the_answer(camera):
    f = camera()
    assert "downcam" in f("M115")[0] and f.values_of_health()["DOWNCAM"] == "0"
    # The stand-in stays silent if the lights, view or exposure is wrong.
    assert f("M822 S150 K10 L69") == ["ok X:13000 Y:12250 P:700 Q:700"]
    assert f("M822 S150 K8 L69") == ["ok NONE"]
    assert f.values_of_health()["DOWNCAM"] == "1"


def test_the_two_cameras_take_turns(camera):
    f = camera()
    for _ in range(2):
        assert f("M822 S150 K10 L69")[0].startswith("ok X:")
        assert f("M820 S140 W1")[0].startswith("ok X:")     # and this only answers with the head's light off
    f("M821")
    assert f("M822 S150 K10 L69")[0].startswith("ok X:")


@pytest.mark.parametrize("mode,reply", [("silent", "ok NONE"), ("short", "ok GARBLED"), ("extra", "ok GARBLED"), ("restart", "ok RESTARTED")])
def test_firmware_refuses_bad_answers(camera, mode, reply):
    f = camera(mode)
    assert f("M822 S150 K10 L69") == [reply]
    if mode == "restart":
        assert f("M822 S150 K10 L69")[0].startswith("ok X:")


@pytest.mark.parametrize("line", ["M822", "M822 S150 K10", "M822 S0 K10 L69", "M822 S150 K256 L69", "M822 S150 K10 L69 X1"])
def test_firmware_checks_the_command(camera, line):
    with pytest.raises(LinkError):
        camera()(line)


def test_shapes_in_both_views(camera):
    f = camera()
    assert f("M823 S120 W1") == ["SHAPE X:12500 Y:12125 W:1250 H:1250 A:0 B:127", "ok N:1"]
    assert f("M823 S120 W0") == ["SHAPE X:13000 Y:12250 W:2500 H:2500 A:0 B:127", "ok N:1"]
    assert f("M822 S150 K10 L69") == ["ok X:13000 Y:12250 P:700 Q:700"]
    assert camera(at="0,0,0")("M823 S120 W1") == ["ok N:0"]
    for bad in ("M823", "M823 S120", "M823 S0 W1", "M823 S120 W1 K1"):
        with pytest.raises(LinkError):
            f(bad)


@pytest.mark.parametrize("mode,reply", [("silent", "ok NONE"), ("short", "ok GARBLED"), ("extra", "ok GARBLED")])
def test_a_wrong_count_of_shapes_is_refused(camera, mode, reply):
    assert camera(mode)("M823 S120 W1") == [reply]


def test_the_lamp_goes_off_and_searches_turn_it_on_again(camera):
    f = camera()                                         # the simulated camera sees nothing in the dark
    assert f("M823 S120 W0 L0") == ["ok NONE"] and f("M823 S120 W0")[-1] == "ok N:1"
    assert f("M824 W1 L0") == [] and f("M823 S120 W1")[-1] == "ok N:1"
    assert f("M824 W0 L1") == [] and f("M822 S150 K10 L69")[0].startswith("ok X:")
    for bad in ("M824", "M824 W1", "M824 W1 L1 S1"):
        with pytest.raises(LinkError):
            f(bad)


def test_shapes_come_back_as_places_on_the_machine(make_rig):
    rig = make_rig(speed=5000, caps=CAPS + ("shapes",), stock_camera=True).ready()
    rig.world.marks = [(20, 30)]
    x, y = rig.world.on_bed(20, 30)
    for wide in (True, False):
        seen, = rig.machine.look_for_shapes(x - 2, y + 1, wide)["shapes"]
        assert (seen["x"], seen["y"], seen["width"]) == (pytest.approx(x, abs=.01), pytest.approx(y, abs=.01), 1)
    assert rig.machine.look_for_shapes(300, 300)["shapes"] == []
    with pytest.raises(MachineError, match="cannot look for shapes"):
        make_rig(speed=5000, caps=CAPS, stock_camera=True).ready().machine.look_for_shapes(1, 1)


# -- the sums
def test_fit_finds_shift_and_turn():
    lies = {"x": .3, "y": -.2, "turn": 1.5}
    for marks in (CORNERS, CORNERS[:2], CORNERS[1:]):
        got = fit_board([(m, on_board(lies, *m)) for m in marks])
        assert got["error"] < 1e-9 and all(got[k] == pytest.approx(v) for k, v in lies.items())
    one = fit_board([((3, 3), (3.5, 2.9))])
    assert (one["x"], one["y"], one["turn"]) == pytest.approx((.5, -.1, 0))


# -- parts really land where they should
@pytest.mark.parametrize("stock", [True, False])
@pytest.mark.parametrize("turn,marks", [(1.2, CORNERS), (-2.8, CORNERS[:2]), (2.0, [(20, 30), (150, 180), (10, 180)]), (0.4, CORNERS[:2])])
def test_parts_land_on_a_crooked_board(make_rig, stock, turn, marks):
    rig = crooked(make_rig, turn, stock=stock)
    runner = JobRunner(rig.machine)
    job = runner.load("test", EXAMPLE)
    runner.set_marks(job.id, marks)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done", job.reason
    assert job.board["turn"] == pytest.approx(turn, abs=.03) and job.as_dict()["board"]["marks"] == len(marks)
    wanted = [p for p in job.file.placements if not p.skip]
    for want, got in zip(wanted, rig.world.placed, strict=True):
        assert math.hypot(got["x"] - want.x, got["y"] - want.y) < .06
        assert abs(wrap(got["angle"] - want.rotation)) < .4
    assert not rig.world.crashes and not rig.world.dropped


def test_one_mark_leaves_the_turn(make_rig):
    """What NeoDen's firmware does, and shows that the test above can fail."""
    rig = crooked(make_rig)
    rig.machine.locate_board([(3, 3)])
    rig.machine.pick(1, 1)
    rig.machine.place(1, 140, 100, 0)
    (got,) = rig.world.placed
    assert math.hypot(got["x"] - 140, got["y"] - 100) > 2


# -- what must not be believed
def refuse(rig, marks, text):
    before = dict(rig.machine.board_fit)
    with pytest.raises(MarkError, match=text):
        rig.machine.locate_board(marks)
    assert rig.machine.board_fit == {**before, "x": 0, "y": 0, "turn": 0, "marks": 0, "error": 0}


def test_missing_mark(make_rig):
    refuse(crooked(make_rig, marks=CORNERS[:1]), CORNERS, "can't see the mark at 150, 3")


def test_first_mark_too_far_away(make_rig):
    refuse(crooked(make_rig, turn=2.0), [(150, 3), (3, 3)], "150, 3")      # over 5 mm from its place


def test_answer_that_never_changes(make_rig):
    rig = crooked(make_rig)
    rig.world.mark_view = lambda seen: (0.0, 0.0)       # NeoDen's firmware would take this for a perfect board
    refuse(rig, CORNERS, "moved with the camera")


@pytest.mark.parametrize("wrong", [lambda s: (-s[0], -s[1]), lambda s: (s[0], -s[1]), lambda s: (2 * s[0], 2 * s[1])])
def test_wrong_direction_or_scale(make_rig, wrong):
    rig = crooked(make_rig)
    rig.world.mark_view = lambda seen: seen and wrong(seen)
    refuse(rig, CORNERS, "moved with the camera|away from where|changing its mind|can't see")


def test_wrong_board(make_rig):
    rig = crooked(make_rig, turn=0, marks=[(3, 3), (151.5, 3), (3, 190)])
    refuse(rig, CORNERS, "don't fit the board")


def test_board_turned_too_far(make_rig):
    rig = crooked(make_rig, turn=3.6)
    refuse(rig, [(3, 3), (40, 3)], "straighten it")


def test_marks_are_checked_first(make_rig):
    rig = crooked(make_rig)
    for marks, text in (([(3, 3), (10, 3)], "20 mm apart"), ([(3, 3), (900, 3)], "outside"), (CORNERS + [(80, 80)], "one, two or three"), ([(3, math.nan)], "finite")):
        with pytest.raises(MachineError, match=text):
            rig.machine.locate_board(marks)


def test_old_firmware_says_so(make_rig):
    rig = make_rig(speed=5000, caps=CAPS[:3], stock_camera=True).ready()
    with pytest.raises(MachineError, match="cannot read the down-camera"):
        rig.machine.locate_board([(3, 3)])


# -- jobs
def test_missing_mark_pauses_the_job_and_can_be_tried_again(make_rig):
    rig = crooked(make_rig, marks=[])
    runner = JobRunner(rig.machine)
    job = runner.load("test", EXAMPLE)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE)
    assert (job.state, job.problem, job.board, job.placed) == ("paused", "mark", None, []) and not rig.world.taken
    with pytest.raises(MachineError, match="found first"):
        runner.skip(job.id)
    assert job.index == 0
    rig.world.marks = [(3, 3)]
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done"


def test_marks_are_found_again_after_a_pause(make_rig):
    rig = crooked(make_rig, turn=.5)
    rig.world.empty.add(27)
    runner = JobRunner(rig.machine)
    job = runner.load("test", EXAMPLE)
    runner.set_marks(job.id, CORNERS)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.problem in ("empty", "pick"), job.reason
    rig.world.empty.clear()
    rig.world.board_turn = -.5                            # somebody knocked it
    done = len(rig.world.placed)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done"
    r1 = rig.world.placed[done]
    assert math.hypot(r1["x"] - 20, r1["y"] - 30) < .06


def test_a_job_without_marks_forgets_the_last_board(make_rig):
    rig = crooked(make_rig)
    runner = JobRunner(rig.machine)
    for text in (EXAMPLE, EXAMPLE.replace("1-X,3.00,1-Y,3.00", "1-X,0,1-Y,0")):
        job = runner.load("test", text)
        runner.start(job.id)
        assert wait_for(lambda: job.state in IDLE) and job.state == "done"
    assert rig.machine.board_fit["marks"] == 0 and (rig.machine.board_fit["x"], rig.machine.board_fit["turn"]) == (0, 0)


def test_marks_in_the_file_and_over_the_network(make_rig):
    assert parse(EXAMPLE.replace("OverallOffsetY,0,", "OverallOffsetY,0,2-X,150,2-Y,3", 1)).marks == ((3, 3), (150, 3))
    assert parse(EXAMPLE.replace("1-X,3.00,1-Y,3.00", "1-X,0,1-Y,0")).marks == ()
    rig = crooked(make_rig)
    with TestClient(create_app(rig.machine, "t" * 16), headers={"Authorization": "Bearer " + "t" * 16}) as client:
        job = client.post("/api/jobs", json={"name": "a", "csv": EXAMPLE}).json()
        assert job["marks"] == [[3, 3]] and job["board"] is None
        url = "/api/jobs/%d/marks" % job["id"]
        assert client.post(url, json={"marks": CORNERS}).json()["marks"] == [list(m) for m in CORNERS]
        assert client.post(url, json={"marks": [[3, 3], [4, 4]]}).status_code == 409
        assert client.post(url, json={"marks": CORNERS + CORNERS}).status_code == 422


@pytest.mark.parametrize("measured", (True, False))
def test_one_mark_can_be_measured_alone(make_rig, monkeypatch, measured):
    rig = crooked(make_rig, turn=0, marks=[(20, 30)])
    m, (ox, oy) = rig.machine, rig.cfg.board_origin
    monkeypatch.setattr(type(m), "unmeasured", property(lambda self: not measured))
    sent, real = [], m.link.command
    monkeypatch.setattr(m.link, "command", lambda line, *a, **k: (sent.append(line), real(line, *a, **k))[1])
    for off in ((0, 0), (2.5, -3), (6, 0)):                        # the last one starts out of view
        found = m.look_for_mark(ox + 20 + off[0], oy + 30 + off[1])
        assert math.dist((found["x"], found["y"]), rig.world.on_bed(20, 30)) < .02
    speeds = {float(s.split("F")[1].split()[0]) for s in sent if s.startswith("G0")}
    assert max(speeds) <= math.hypot(*m.cfg.fastest) and not [s for s in sent if "Z" in s and s.startswith("G0")]
    with pytest.raises(MarkError, match="can't see"):
        m.look_for_mark(ox + 60, oy + 60)


def test_zoom_switches_the_cameras_view(make_rig):
    rig = make_rig(speed=5000).ready()
    m, seen = rig.machine, []
    if "shapes" not in m.caps:
        m.caps = set(m.caps) | {"shapes"}
    m.mark_camera = type("Cam", (), {"shapes": lambda self, t, wide: seen.append(wide) or []})()
    before = dict(m.position)
    assert m.zoom(True)["view"] == "wide" and m.zoom(False) == {"view": "close", "lamp": True}
    assert seen == [True, False] and m.position == before
    with pytest.raises(MachineError, match="lamp"):
        m.zoom(True, lamp=False)
    m.caps, sent, m._send = set(m.caps) | {"view"}, [], lambda line, *a: sent.append(line)
    m.zoom(True, lamp=False)
    assert sent == ["M824 W1 L0"]
