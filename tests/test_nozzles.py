"""Automatic nozzle changes: what is refused, what is remembered, and what a job makes of them."""
import json
import threading

import pytest
from conftest import EXAMPLE, Rig, wait_for

from yy1.config import Config, load
from yy1.jobfile import JobFileError, parse
from yy1.jobs import JobRunner
from yy1.link import LinkError
from yy1.machine import MachineError, NozzleError
from yy1.rack import Rack

CAPS = ("stop", "watchdog", "holder")
FITTED, PLACES = {1: "CN065", 2: "CN400"}, {1: "", 2: "CN100", 3: ""}
IDLE = ("done", "paused", "stopped")


@pytest.fixture
def rigs():
    made = []

    def make(speed=2000, confirm=True, check="trust", home=True, **more):
        rig = Rig(speed=speed, caps=CAPS, cfg=Config(holder=(20.0, 6.0), nozzle_check=check, **more))
        made.append(rig)
        if confirm:
            rig.machine.confirm_nozzles(FITTED, PLACES)
        return rig.ready() if home else rig
    yield make
    for rig in made:
        rig.machine.close()


def changes(*rows):
    """The example job with these changes: (before, head, drop, pick up)."""
    lines = [r for r in EXAMPLE.splitlines() if not r.startswith("NozzleChange")]
    at = next(i for i, r in enumerate(lines) if r.startswith("Designator"))
    return "\n".join(lines[:at] + ["NozzleChange,ON,BeforeComponent,%d,Head%d,Drop,Station%d,PickUp,Station%d," % r
                                   for r in rows] + lines[at:])


def run(rig, text):
    runner = JobRunner(rig.machine)
    job = runner.load("test", text)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE)
    return runner, job


def agrees(rig):
    """The service's list matches what is really on the machine."""
    return rig.machine.rack.fitted == rig.world.fitted and rig.machine.rack.places == rig.world.places


@pytest.mark.parametrize("head", [1, 2])
@pytest.mark.parametrize("leave,fetch", [(1, 2), (1, 3), (2, 1), (2, 3), (3, 1), (3, 2)])
def test_every_change(rigs, head, leave, fetch):
    rig = rigs(confirm=False)
    places = {n: "CN100" if n == fetch else "" for n in (1, 2, 3)}
    rig.world.places = dict(places)
    rig.machine.confirm_nozzles(FITTED, places)
    rig.machine.change_nozzle(head, "CN100", leave)
    assert rig.world.fitted[head] == "CN100" and rig.world.places[leave] == FITTED[head] and rig.world.places[fetch] == ""
    assert agrees(rig) and not rig.world.crashes and rig.machine.position["Z"] == 0
    assert rig.machine.position["X"] == pytest.approx(rig.board.pos["X"])


def test_refusals_come_before_any_move(rigs):
    rig = rigs()
    m, where = rig.machine, dict(rig.board.pos)
    for arguments, text in (((1, "CN100", 2), "already holds CN100"), ((1, "CN030"), "not in the holder"),
                            ((1, "CN100", 4), "places 1 to 3"), ((3, "CN100"), "nozzle must be 1 or 2")):
        with pytest.raises(MachineError, match=text):
            m.change_nozzle(*arguments)
    m.actuate("vacuum1", True)
    with pytest.raises(NozzleError, match="vacuum"):
        m.change_nozzle(1, "CN100")
    m.actuate("vacuum1", False)
    rig.cfg.holder = (1000.0, 6.0)
    with pytest.raises(NozzleError, match="cannot reach"):
        m.change_nozzle(1, "CN100")
    assert rig.board.pos == where and agrees(rig) and not m.rack.moving


def test_never_with_a_part_held_or_unconfirmed_or_disarmed(rigs):
    rig = rigs(confirm=False)
    with pytest.raises(NozzleError, match="Confirm"):
        rig.machine.change_nozzle(1, "CN100")
    rig.machine.confirm_nozzles(FITTED, PLACES)
    rig.machine.pick(53, 2)
    with pytest.raises(NozzleError, match="still held"):
        rig.machine.change_nozzle(1, "CN100")
    with pytest.raises(MachineError, match="still held"):
        rig.machine.confirm_nozzles(FITTED, PLACES)
    rig.machine.discard(2)
    rig.machine.disarm()
    with pytest.raises(MachineError, match="not armed"):
        rig.machine.change_nozzle(1, "CN100")


def test_a_wrong_list_is_refused(rigs):
    m = rigs().machine
    for fitted, places in (({1: "CN065"}, PLACES), (FITTED, {**PLACES, 1: "CN999"}), (FITTED, {**PLACES, 1: None})):
        with pytest.raises(NozzleError):
            m.confirm_nozzles(fitted, places)
    assert m.rack.fitted == FITTED and m.rack.places == PLACES


def test_an_empty_head_cannot_pick(rigs):
    rig = rigs()
    rig.machine.change_nozzle(1, "", 1)
    assert agrees(rig) and rig.machine.rack.fitted[1] == ""
    with pytest.raises(NozzleError, match="no nozzle"):
        rig.machine.pick(1, 1)


def stopped_in_holder(rig):
    errors = []

    def go():
        try:
            rig.machine.change_nozzle(1, "CN100")
        except MachineError as error:
            errors.append(str(error))
    thread = threading.Thread(target=go)
    thread.start()
    assert wait_for(lambda: rig.board.pos["Z"] < -20)
    rig.machine.stop()
    thread.join(5)
    return errors


def test_stopped_in_the_holder_waits_for_a_person(rigs):
    rig = rigs(speed=5)
    errors = stopped_in_holder(rig)
    assert "stopped" in errors[0] and rig.board.pos["Z"] < -20       # still down: nothing lifted it
    m = rig.machine
    m.arm(rig.codes[-1])
    with pytest.raises(NozzleError, match="Free the nozzle"):
        m.home()
    with pytest.raises(LinkError):
        rig.board.command("G28")                                     # the main board refuses as well
    with pytest.raises(MachineError, match="only after"):
        m.free_head()                                                # armed
    m.disarm()
    m.free_head()
    rig.board.pos["Z"] = 0.0                                         # freed by hand
    m.confirm_nozzles(rig.world.fitted, rig.world.places)
    m.arm(rig.codes[-1])
    m.home()
    m.change_nozzle(1, "CN100")
    assert agrees(rig) and not rig.world.crashes


def test_a_power_cut_is_remembered(rigs, tmp_path):
    path = tmp_path / "nozzles.json"
    rack = Rack(Config().nozzle_types, path)
    rack.confirm(FITTED, PLACES)
    again = Rack(Config().nozzle_types, path)
    assert again.fitted == FITTED and again.places == PLACES and not again.confirmed
    rack.begin("Stopped while testing")
    assert Rack(Config().nozzle_types, path).moving == "Stopped while testing"
    path.write_text("{")
    assert "could not be read" in Rack(Config().nozzle_types, path).moving
    path.write_text(json.dumps([1]))
    broken = Rack(Config().nozzle_types, path)
    assert broken.moving and broken.fitted == {1: None, 2: None}


def test_job_changes_nozzles_by_itself(rigs):
    rig = rigs()
    _, job = run(rig, changes((3, 1, 1, 2)))
    assert job.state == "done", job.reason
    assert rig.world.fitted[1] == "CN100" and rig.world.places == {1: "CN065", 2: "", 3: ""}
    assert agrees(rig) and len(rig.world.placed) == 4 and not rig.world.crashes


def test_job_waits_for_a_look_after_each_change(rigs):
    rig = rigs(check="ask")
    runner, job = run(rig, changes((3, 1, 1, 2)))
    assert job.state == "paused" and job.problem == "nozzle" and "head 1 now has CN100" in job.reason
    runner.start(job.id)                                             # resuming, as an agent could, is not looking
    assert wait_for(lambda: job.state in IDLE) and job.state == "paused"
    with pytest.raises(NozzleError, match="Check that"):
        rig.machine.pick(53, 2)
    rig.machine.nozzle_checked()
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done", job.reason


def test_skipping_the_part_does_not_lose_the_change(rigs):
    """Stock bug 20."""
    rig = rigs()
    parts = parse(EXAMPLE).placements
    first = next(i for i, p in enumerate(parts) if (p.head or 1) == 1 and not p.skip)
    text = changes((first + 1, 1, 1, 2))
    lines = text.splitlines()
    row = next(i for i, r in enumerate(lines) if r.startswith(parts[first].designator + ","))
    lines[row] = ",".join(lines[row].split(",")[:12] + ["1"] + lines[row].split(",")[13:])
    assert parse("\n".join(lines)).placements[first].skip
    _, job = run(rig, "\n".join(lines))
    assert job.state == "done" and rig.world.fitted[1] == "CN100"


def test_two_changes_before_one_part(rigs):
    """Stock bug 21: both heads change."""
    rig = rigs(confirm=False)
    rig.world.places = {1: "", 2: "CN100", 3: "CN220"}
    rig.machine.confirm_nozzles(FITTED, rig.world.places)
    _, job = run(rig, changes((1, 1, 1, 2), (1, 2, 2, 3)))
    assert job.state == "done", job.reason
    assert rig.world.fitted == {1: "CN100", 2: "CN220"} and agrees(rig) and not rig.world.crashes


def test_there_and_back(rigs):
    rig = rigs()
    _, job = run(rig, changes((1, 1, 1, 2), (3, 1, 2, 1)))
    assert job.state == "done" and rig.world.fitted[1] in ("CN065", "CN100") and agrees(rig) and not rig.world.crashes


@pytest.mark.parametrize("rows,text", [
    (((1, 1, 2, 1),), "place 2 already holds CN100"), (((1, 1, 1, 3),), "place 3 has nothing"),
    (((1, 1, 1, 1),), "place 1 has nothing"), (((1, 1, 1, 2), (3, 1, 1, 2)), "place 1 already holds CN065")])
def test_a_list_that_cannot_work_is_refused_at_the_start(rigs, rows, text):
    rig = rigs()
    runner = JobRunner(rig.machine)
    job = runner.load("test", changes(*rows))
    with pytest.raises(NozzleError, match=text):
        runner.start(job.id)
    assert job.state == "ready" and not rig.world.placed


def test_unknown_places_and_heads_are_refused_in_the_file(rigs):
    """Stock bug 19."""
    good = changes((1, 1, 1, 2))
    assert parse(good).nozzle_changes == ((1, 1, 1, 2),)
    for old, new in (("Station2", "Station4"), ("Station1", "Station0"), ("Station1", ""), ("Head1", "Head3")):
        with pytest.raises(JobFileError):
            parse(good.replace(old, new))
    with pytest.raises(MachineError, match="before part 99"):
        JobRunner(rigs().machine).load("test", changes((99, 1, 1, 2)))


def test_nozzles_by_footprint(rigs):
    parts = {p.footprint.upper(): "CN400" if (p.head or 1) == 2 else "CN100" for p in parse(EXAMPLE).placements}
    rig = rigs(part_nozzles=parts)
    _, job = run(rig, EXAMPLE)
    assert job.state == "done", job.reason
    assert rig.world.fitted == {1: "CN100", 2: "CN400"} and agrees(rig)


def test_rehearsal_wants_no_nozzles(rigs):
    rig = rigs()
    with pytest.raises(NozzleError, match="no nozzle"):
        rig.machine.rehearse_change(1, 2, 10)
    rig.world.fitted, rig.world.places = {1: "", 2: ""}, {1: "", 2: "", 3: ""}
    rig.machine.confirm_nozzles(rig.world.fitted, rig.world.places)
    for depth in (0, 14, 28):
        rig.machine.rehearse_change(2, 3, depth)
    assert agrees(rig) and not rig.machine.rack.moving


def test_without_a_holder_nothing_changes(make_rig):
    rig = make_rig(caps=CAPS).ready()
    assert rig.machine.rack is None and rig.machine.status()["rack"] is None
    with pytest.raises(MachineError, match="not measured"):
        rig.machine.change_nozzle(1, "CN100")


def test_settings_are_checked(tmp_path):
    path = tmp_path / "c.toml"
    path.write_text('holder = [20, 6]\nnozzle_check = "trust"\n[part_nozzles]\nnrf9151 = "CN400"\n')
    cfg = load(path)
    assert cfg.holder == (20, 6) and cfg.part_nozzles == {"NRF9151": "CN400"}
    for bad in ('holder = [1]', 'nozzle_check = "maybe"', 'holder_feed = 9000', '[part_nozzles]\nx = "CN1"'):
        path.write_text(bad)
        with pytest.raises(ValueError):
            load(path)
