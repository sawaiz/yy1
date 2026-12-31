"""The stock up-camera: its protocol in the firmware, and the checks on its answers."""
import math
import time

import pytest
from fw import Firmware

from yy1.machine import MachineError, PartLost, VisionRejected
from yy1.jobs import JobRunner
from yy1.link import LinkError
from yy1.sim import wrap
from yy1.upcam import decode
from conftest import EXAMPLE, wait_for

CAPS = ("stop", "watchdog", "upcam")
JOB = "\n".join(l for l in EXAMPLE.splitlines() if not l.startswith(("Fiducial", "C1", "C2", "R1", "R2")))


@pytest.fixture
def look(tmp_path):
    running = []

    def start(camera, speed=50):
        running.append(Firmware(tmp_path, speed=speed, camera=camera))
        return running[-1]
    yield start
    for f in running:
        f.close()


def test_firmware_sets_the_view_and_reads_the_answer(look):
    f = look("good")
    # The stand-in stays silent if the light, view or exposure is wrong.
    assert f("M820 S140 W1") == ["ok X:11720 Y:11860 W:16940 H:15540 A:35"]
    assert f("M820 S140 W0") == ["ok X:11440 Y:11720 W:33880 H:31080 A:35"]
    assert f("M821") == []
    assert f("M820 S140 W1") == ["ok X:11720 Y:11860 W:16940 H:15540 A:35"]


@pytest.mark.parametrize("camera,reply", [("silent", "ok NONE"), ("short", "ok GARBLED"),
                                          ("extra", "ok GARBLED"), ("restart", "ok RESTARTED")])
def test_firmware_refuses_bad_answers(look, camera, reply):
    f = look(camera)
    assert f("M820 S140 W1") == [reply]
    if camera == "restart":                    # and it sets the camera up again
        assert f("M820 S140 W1")[0].startswith("ok X:")


def test_a_missed_change_of_view_is_caught(look):
    """The real camera sometimes misses the command: the close view then passes for the wide one, twice too large."""
    f = look("deaf")
    for wide, answer in ((1, "ok X:11720 Y:11860 W:16940 H:15540 A:35"), (0, "ok X:11440 Y:11720 W:33880 H:31080 A:35")) * 2:
        assert f("M820 S140 W%d" % wide) == [answer]


@pytest.mark.parametrize("line", ["M820", "M820 S0 W1", "M820 S256 W1", "M820 S9", "M820 S9 W1 X2"])
def test_firmware_checks_the_command(look, line):
    with pytest.raises(LinkError):
        look("good")(line)


def test_stop_ends_a_wait_for_the_camera(look):
    import threading
    f, errors = look("silent", speed=1), []

    def go():
        try:
            f("M820 S140 W1")
        except LinkError as error:
            errors.append(str(error))
    thread = threading.Thread(target=go)
    thread.start()
    time.sleep(0.8)
    began = time.monotonic()
    f.link.realtime(b"\x18")
    thread.join(2)
    assert errors and "stop" in errors[0] and time.monotonic() - began < 0.3


def test_decode_matches_the_stock_firmware():
    """Stock: 0.01 mm = (12000 - n) / 28, doubled in the wide view; it turns the nozzle by -angle."""
    seen = decode(9200, 14800, 16940, 15540, 100, True)
    assert seen["x"] == pytest.approx(2.0) and seen["y"] == pytest.approx(-2.0)
    assert seen["size"] == pytest.approx((12.1, 11.1)) and seen["turn"] == pytest.approx(5.73, abs=.01)
    assert decode(12000, 12000, 100, 100, 1471, False)["turn"] == pytest.approx(-5.72, abs=.01)
    assert decode(0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, True) is None
    assert decode(24931, 25965, 24946, 29472, 24948, True) is None      # "camera sta..."


def holding(make_rig, seed=1):
    rig = make_rig(speed=5000, seed=seed, caps=CAPS, stock_camera=True).ready()
    rig.machine.pick(53, 2, check_vacuum=False)       # as mode 4 did
    return rig


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("rotation", [0, 90, 180, -45, 30])
def test_nrf9151_lands_on_target(make_rig, seed, rotation):
    rig = holding(make_rig, seed)
    seen = rig.machine.inspect(2, "NRF9151", rotation)
    assert len(seen["looks"]) == 3
    rig.machine.place(2, 42.5, 61.25, rotation)
    (part,) = rig.world.placed
    ex, ey = rig.world.board_error                    # board marks are not used here
    assert math.hypot(part["x"] + ex - 42.5, part["y"] + ey - 61.25) < 0.05
    assert abs(wrap(part["angle"] - rotation)) < 0.3


def pads_only(threshold, seen):
    return seen[:2] + [7.4, 7.4] + seen[4:]


def merged_with_glare(threshold, seen):
    return [seen[0] + 1.2, seen[1] + 1.2, 14.5, 13.5, seen[4]]


def drifting(threshold, seen):
    return [seen[0] + threshold / 100, *seen[1:]]


@pytest.mark.parametrize("view,text", [
    (pads_only, "7.4 x 7.4 mm"), (merged_with_glare, "13.5 x 14.5 mm|14.5 x 13.5 mm"), (drifting, "disagree"),
    (lambda t, s: "NONE", "nothing seen"),
    (lambda t, s: s if t == 220 else "NONE", "disagree|often enough")])
def test_wrong_views_are_rejected(make_rig, view, text):
    rig = holding(make_rig)
    rig.world.up_view = view
    with pytest.raises(VisionRejected, match=text):
        rig.machine.inspect(2, "NRF9151")
    assert rig.machine.held[2]["measured"] is None and rig.machine.homed


def test_a_few_bad_thresholds_are_outvoted(make_rig):
    rig = holding(make_rig)
    rig.world.up_view = lambda t, s: s if t in (210, 200, 240) else pads_only(t, s) if t < 225 else "NONE"
    seen = rig.machine.inspect(2, "NRF9151", 90)
    assert seen["size"] == pytest.approx([11.35, 10.35], abs=.1) or seen["size"] == pytest.approx([10.35, 11.35], abs=.1)
    assert seen["confidence"] < 1


def test_the_thresholds_measured_for_the_nrf9151_matter(make_rig):
    """What the real camera did: with the usual thresholds and the package's size, a good chip is rejected."""
    rig = holding(make_rig)
    taught, rig.cfg.up_looks = rig.cfg.up_looks, {}
    with pytest.raises(VisionRejected):
        rig.machine.inspect(2, "NRF9151")
    rig.cfg.up_looks = taught
    assert rig.machine.inspect(2, "NRF9151")["confidence"] == 1
    assert rig.machine.last_look["expected"] == (11.35, 10.35)


def test_a_wrong_size_near_the_taught_one_is_refused(make_rig):
    rig = holding(make_rig)
    rig.world.up_view = lambda t, s: s[:2] + [s[2] + .5, s[3], s[4]]
    with pytest.raises(VisionRejected):
        rig.machine.inspect(2, "NRF9151")


@pytest.mark.parametrize("look", ['{size=[11.0], thresholds=[200,210,220]}', '{size=[11.0,10.0], thresholds=[200]}', '{size=[11.0,10.0], thresholds=[200,210,300]}'])
def test_taught_looks_are_checked(tmp_path, look):
    from yy1.config import load
    path = tmp_path / "yy1.toml"
    path.write_text("[up_looks]\nX = {size=[5.0,4.0], thresholds=[200,210,220]}\n")
    assert load(path).up_looks["X"]["size"] == (5.0, 4.0) and "NRF9151" in load(path).up_looks
    path.write_text("[up_looks]\nX = %s\n" % look)
    with pytest.raises(ValueError):
        load(path)


@pytest.mark.parametrize("answer", ["GARBLED", "RESTARTED"])
def test_a_broken_camera_pauses_instead_of_wasting_parts(make_rig, answer):
    rig = holding(make_rig)
    rig.world.up_view = lambda t, s: answer
    with pytest.raises(MachineError, match="up-camera") as caught:
        rig.machine.inspect(2, "NRF9151")
    assert not isinstance(caught.value, VisionRejected)


def test_unknown_size_is_refused(make_rig):
    rig = holding(make_rig)
    with pytest.raises(MachineError, match="footprints"):
        rig.machine.inspect(2, "MYSTERY")


@pytest.mark.parametrize("where", ["camera", "board"])
def test_a_lost_part_pauses_the_job(make_rig, where):
    rig = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()
    rig.world.lose_part = where
    runner = JobRunner(rig.machine)
    job = runner.load("board", JOB)
    runner.start(job.id)
    assert wait_for(lambda: job.state in ("done", "paused", "stopped"))
    assert job.state == "paused" and "lost its part" in job.reason
    assert not rig.world.placed and not rig.board.on["W"]
    rig.world.lose_part, rig.world.dropped = None, []
    runner.start(job.id)
    assert wait_for(lambda: job.state in ("done", "paused", "stopped"))
    assert job.state == "done", job.reason
    assert len(rig.world.placed) == 1


def test_a_big_rejected_part_is_kept_and_looked_at_again(make_rig):
    rig = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()
    rig.world.up_view = pads_only
    runner = JobRunner(rig.machine)
    job = runner.load("board", JOB)
    runner.start(job.id)
    assert wait_for(lambda: job.state in ("done", "paused", "stopped"))
    assert job.state == "paused" and job.problem == "vision" and rig.machine.held[2]["big"]
    assert rig.machine.last_look["size"] == pytest.approx([7.4, 7.4], abs=.1)
    rig.world.up_view = None
    runner.start(job.id)
    assert wait_for(lambda: job.state in ("done", "paused", "stopped"))
    assert job.state == "done", job.reason
    assert job.rejects == 0 and not rig.world.wasted and len(rig.world.placed) == 1 and len(rig.world.taken) == 1


def test_a_part_put_back_is_the_next_one_picked(make_rig):
    rig = holding(make_rig)
    rig.machine.put_back(2)
    assert rig.world.returned and not rig.world.taken and rig.machine.held[2] is None and rig.machine.used[53] == 0
    rig.machine.pick(53, 2)
    assert rig.world.taken == {(53, 0)}


def test_a_part_travels_through_every_pocket(make_rig):
    rig = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()
    m, w = rig.machine, rig.world
    w.taken = {(53, i) for i in range(1, 6)}               # only pocket 1 is filled
    route = [1, 2, 3, 4, 5, 6, 1]
    for here, there in zip(route, route[1:]):
        m.pick(53, 2, pocket=here)
        m.inspect(2, "NRF9151")
        assert m.put_back(2, there)["pocket"] == there
        assert {i for i in range(6) if (53, i) not in w.taken} == {there - 1} and m.held[2] is None
    assert m.used[53] == 0 and not w.dropped               # a job still starts at pocket 1
    m.pick(53, 2)
    assert m.used[53] == 1


def test_wrong_pockets_are_refused_before_anything_moves(make_rig):
    rig = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()
    m = rig.machine
    for pocket in (0, 7, -1, True):
        before = dict(m.position)
        with pytest.raises(MachineError, match="pockets 1 to 6"):
            m.pick(53, 2, pocket=pocket)
        assert m.position == before
    with pytest.raises(MachineError, match="no pockets"):
        m.pick(1, 1, pocket=1)
    m.pick(53, 2)
    before = dict(m.position)
    with pytest.raises(MachineError, match="pockets 1 to 6"):
        m.put_back(2, 7)
    assert m.held[2] and m.position == before


def test_an_empty_pocket_is_tried_once(make_rig):
    rig = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()
    rig.world.taken = {(53, 3)}
    with pytest.raises(MachineError, match="after 1 attempts"):
        rig.machine.pick(53, 2, pocket=4)
    assert rig.machine.used[53] == 0 and rig.machine.held[2] is None


def test_the_camera_can_look_at_a_numbered_pocket(make_rig):
    rig = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()
    f = rig.cfg.feeders[53]
    rig.machine.look_at_slot(53, "pickup", 6)
    assert rig.machine.position["X"] == pytest.approx(f.x + 5 * f.pitch_x) and rig.machine.position["Z"] == 0


def test_a_tape_part_cannot_go_back(make_rig):
    rig = make_rig(speed=5000).ready()
    rig.machine.pick(1, 1)
    with pytest.raises(MachineError, match="tape"):
        rig.machine.put_back(1)
    assert rig.machine.held[1]


def test_another_jobs_big_part_is_never_thrown_away(make_rig):
    rig = holding(make_rig)
    rig.machine.held[2]["big"] = True
    runner = JobRunner(rig.machine)
    job = runner.load("board", JOB)
    runner.start(job.id)
    assert wait_for(lambda: job.state == "paused") and "still holds a big part" in job.reason
    assert not rig.world.wasted
