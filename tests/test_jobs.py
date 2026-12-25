import math

import pytest
from conftest import EXAMPLE, wait_for

from yy1.jobfile import JobFileError, parse
from yy1.jobs import JobRunner
from yy1.machine import MachineError
from yy1.sim import wrap

IDLE = ("done", "paused", "stopped")


def run(rig, text=EXAMPLE):
    runner = JobRunner(rig.machine)
    job = runner.load("test", text)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE), job.as_dict()
    return runner, job


def test_whole_board_lands_on_target(make_rig):
    rig = make_rig(speed=1000).ready()
    _, job = run(rig)
    assert job.state == "done", job.reason
    assert job.placed == ["C1", "C2", "R1", "U1"] and job.skipped == ["R2"]
    wanted = [p for p in job.file.placements if not p.skip]
    for want, got in zip(wanted, rig.world.placed, strict=True):
        assert math.hypot(got["x"] - want.x, got["y"] - want.y) < 0.05
        assert abs(wrap(got["angle"] - want.rotation)) < 0.3
        assert got["slot"] == want.feeder
    assert not rig.world.crashes and not rig.world.dropped
    assert not rig.board.on["P"]


def test_time_left_survives_a_pause_and_carries_to_the_next_job(make_rig):
    rig = make_rig(speed=200).ready()
    runner, job = run(rig)
    assert job.seconds_left() is None and runner.pace > 0
    after = runner.load("again", EXAMPLE)
    assert after.seconds_left() == pytest.approx(4 * runner.pace)
    after.index = 3
    assert after.seconds_left() == pytest.approx(runner.pace)


def test_rejected_part_goes_to_waste_and_is_retried(make_rig):
    rig = make_rig(speed=1000).ready()
    rig.world.fail_vision = 2
    _, job = run(rig)
    assert job.state == "done" and job.rejects == 1 and len(rig.world.wasted) == 1


def test_empty_feeder_pauses_and_resumes(make_rig):
    rig = make_rig(speed=1000).ready()
    rig.world.empty.add(27)
    runner, job = run(rig)
    assert job.state == "paused" and "feeder 27" in job.reason and job.placed == ["C1", "C2"]
    rig.world.empty.clear()
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done"
    assert len(rig.world.placed) == 4


def test_nozzle_change_asks_a_person_once(make_rig):
    rig = make_rig(speed=1000).ready()
    text = EXAMPLE.replace("NozzleChange,OFF,BeforeComponent,1,", "NozzleChange,ON,BeforeComponent,3,", 1)
    runner, job = run(rig, text)
    assert job.state == "paused" and "nozzle" in job.reason and len(job.placed) == 2
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done"


def test_stop_ends_the_job(make_rig):
    rig = make_rig(speed=5).ready()
    runner = JobRunner(rig.machine)
    job = runner.load("test", EXAMPLE)
    runner.start(job.id)
    with pytest.raises(MachineError):
        runner.start(job.id)
    assert wait_for(lambda: job.placed)
    rig.machine.stop()
    assert wait_for(lambda: job.state == "stopped", 3)
    placed = len(rig.world.placed)
    rig.machine.arm(rig.codes[-1])
    rig.machine.home()
    assert len(rig.world.placed) == placed
    with pytest.raises(MachineError):
        runner.start(job.id)


def test_needs_arming_and_homing(make_rig):
    rig = make_rig()
    runner = JobRunner(rig.machine)
    job = runner.load("test", EXAMPLE)
    with pytest.raises(MachineError, match="armed"):
        runner.start(job.id)
    rig.machine.arm(rig.codes[-1])
    with pytest.raises(MachineError, match="home"):
        runner.start(job.id)


def test_parse_reads_the_native_format():
    job = parse(EXAMPLE.replace("\n", "\r\n"))
    assert job.marks == ((3.0, 3.0),) and job.nozzle_changes == ()
    assert job.placements[4].mode == 4 and job.placements[4].footprint == "LGA-NRF9151"


@pytest.mark.parametrize("old,new", [
    ("NEODEN,YY1", "HELLO,YY1"), ("Rows,1", "Rows,2"), ("10.00,12.00", "nan,12.00"),
    ("10.00,12.00", "abc,12.00"), ("C2,100nF", "C1,100nF"), ("3,0\nC2", "9,0\nC2"),
    ("Designator,Comment,Footprint", "Designator,Footprint,Comment")])
def test_parse_refuses_bad_files(old, new):
    assert old in EXAMPLE
    with pytest.raises(JobFileError):
        parse(EXAMPLE.replace(old, new, 1))


def test_load_refuses_off_board_and_unknown_feeder(make_rig):
    runner = JobRunner(make_rig().machine)
    for old, new in (("10.00,12.00", "900.00,12.00"), ("90.00,1,1,", "90.00,1,99,")):
        with pytest.raises(MachineError):
            runner.load("bad", EXAMPLE.replace(old, new, 1))
