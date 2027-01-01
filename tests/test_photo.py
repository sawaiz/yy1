"""One photo, then on to the board: the answer is judged on the way."""
import time

import pytest
from conftest import EXAMPLE, wait_for
from fw import Firmware

from yy1.config import Config
from yy1.core import MachineError
from yy1.jobs import JobRunner
from yy1.link import LinkError
from yy1.records import Records

IDLE = ("done", "paused", "stopped")


@pytest.fixture
def look(tmp_path):
    running = []

    def start(camera="good", speed=50):
        running.append(Firmware(tmp_path, speed=speed, camera=camera))
        return running[-1]
    yield start
    for f in running:
        f.close()


def test_firmware_asks_first_and_answers_later(look):
    f = look()
    assert f("M820 S140 W1 Q30") == []
    f("G28")                                    # drives while the camera works
    assert f("M825") == ["ok X:11720 Y:11860 W:16940 H:15540 A:35"]
    with pytest.raises(LinkError, match="nothing was asked"):
        f("M825")                               # an answer counts once


@pytest.mark.parametrize("between", ["M820 S140 W0", "M820 S140 W0 Q30", "M821"])
def test_an_answer_nobody_collected_never_passes_for_the_next(look, between):
    f = look()
    f("M820 S140 W1 Q30")
    got = f(between)
    if between == "M821":
        with pytest.raises(LinkError, match="nothing was asked"):
            f("M825")
    else:
        assert (got or f("M825")) == ["ok X:11440 Y:11720 W:33880 H:31080 A:35"]


@pytest.mark.parametrize("camera,reply", [("silent", "ok NONE"), ("short", "ok GARBLED"), ("restart", "ok RESTARTED")])
def test_firmware_reports_a_bad_answer(look, camera, reply):
    f = look(camera)
    f("M820 S140 W1 Q30")
    assert f("M825") == [reply]


def test_the_head_only_waits_for_the_picture(look):
    f = look(speed=1)
    f("M820 S140 W1")                           # light and view are set now
    began = time.monotonic()
    f("M820 S140 W1 Q50")
    asked = time.monotonic() - began
    f("M825")
    assert asked < .15 < time.monotonic() - began
    for bad in ("M820 S140 W1 Q501", "M825 X1"):
        with pytest.raises(LinkError):
            f(bad)


def run(make_rig, records=None, view=None):
    rig = make_rig(speed=1000, stock_camera=True).ready()
    rig.world.up_view = view
    sent, send = [], rig.board.command
    rig.board.command = lambda line, *a, **k: (sent.append(line), send(line, *a, **k))[1]
    runner = JobRunner(rig.machine, records=records or Records())
    job = runner.load("test", EXAMPLE)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE), job.as_dict()
    return rig, runner, job, sent


def right_places(rig, job):
    wanted = [p for p in job.file.placements if not p.skip]
    for want, got in zip(wanted, rig.world.placed, strict=True):
        assert abs(got["x"] - want.x) < .05 and abs(got["y"] - want.y) < .05, want.designator
    assert not rig.world.crashes and not rig.world.dropped


def test_a_job_drives_on_after_one_photo(make_rig):
    rig, runner, job, sent = run(make_rig)
    assert job.state == "done", job.reason
    right_places(rig, job)
    doubts = [r["doubt"] for r in runner.records.latest() if r["x"] is not None]
    assert doubts[0] is None and doubts[1:] and not any(doubts[1:])      # the first look after the light comes on isn't risked
    at = next(i for i, line in enumerate(sent) if line.startswith("M820") and "Q120" in line)
    assert sent[at + 1].startswith("G0 X") and "M825" in sent[at + 2:at + 5]
    assert not any(line.startswith("G0 Z") for line in sent[at:sent.index("M825", at)])


def test_in_doubt_the_head_goes_back_before_lowering(make_rig):
    asked = []

    def view(threshold, seen):
        asked.append(threshold)
        return "NONE" if len(asked) in (4, 5, 6) else seen
    rig, runner, job, sent = run(make_rig, view=view)
    assert job.state == "done", job.reason
    right_places(rig, job)
    assert any(r["doubt"] for r in runner.records.latest())
    at = next(i for i, line in enumerate(sent) if line == "M825" and "M820" in "".join(sent[i:i + 4]))
    again = next(i for i in range(at, len(sent)) if sent[i].startswith("M820"))
    assert not any(line.startswith("G0 Z") for line in sent[at:again])


def test_a_wrong_part_is_never_placed_on_one_photo(make_rig):
    looks = []

    def view(threshold, seen):
        looks.append(seen)
        return seen if len(looks) <= 3 else [seen[0], seen[1], seen[2] + 2, seen[3] + 2, seen[4]]
    rig, runner, job, sent = run(make_rig, view=view)
    assert job.state == "paused" and job.problem == "vision" and len(rig.world.placed) < 4


def test_doubtful_parts_get_several_looks_by_default():
    cfg, records = Config(), Records()

    def photos(good, bad):
        for doubt in [False] * good + [True] * bad:
            records.add(part="nRF9151", footprint="LGA-NRF9151", result="placed", doubt=doubt, slot=53, misses=0)
    photos(4, 5)
    assert not records.many_looks("nRF9151", "LGA-NRF9151", cfg)         # too few to say
    records.trust_again("nRF9151", "LGA-NRF9151")
    photos(8, 2)
    assert not records.many_looks("nRF9151", "LGA-NRF9151", cfg)         # 20 % is still fine
    photos(0, 1)
    assert records.many_looks("nRF9151", "LGA-NRF9151", cfg)
    assert not records.many_looks("10k", "0402", cfg)
    assert [t["what"] for t in records.trends(cfg)] == ["looks"]
    records.trust_again("nRF9151", "LGA-NRF9151")
    assert not records.many_looks("nRF9151", "LGA-NRF9151", cfg) and records.trends(cfg) == []


def test_a_job_obeys_that(make_rig):
    records = Records()
    for part, footprint in {(p.comment, p.footprint) for p in __import__("yy1.jobfile", fromlist=["parse"]).parse(EXAMPLE).placements}:
        for _ in range(10):
            records.add(part=part, footprint=footprint, result="placed", doubt=True, misses=0)
    rig, _, job, sent = run(make_rig, records)
    assert job.state == "done" and "M825" not in sent


def test_one_photo_can_stand_still_longer(make_rig):
    rig, _, job, sent = run(make_rig)
    m, chip = rig.machine, "LGA-NRF9151"
    m.keep_up_light(True)
    m.pick(53, 2, pocket=2, footprint=chip)
    m.inspect(2, chip, 0)
    sent.clear()
    assert m.photo(2, chip, 0, 10, 10) and m.photo(2, chip, 0, 10, 10, stand_s=.2)
    assert [line.split("Q")[1] for line in sent if line.startswith("M820") and "Q" in line] == ["120", "200"]
    with pytest.raises(MachineError, match="0.5 s"):
        m.photo(2, chip, 0, 10, 10, stand_s=2)
    assert m.held[2]
