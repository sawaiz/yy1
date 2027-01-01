"""Two parts per trip, touchdown by part, and shorter camera checks for small parts."""
import pytest
from conftest import EXAMPLE, wait_for

from yy1.jobs import JobRunner
from yy1.core import MachineError

IDLE = ("done", "paused", "stopped")


def watch(rig):
    """The order of picks and places."""
    seen, m = [], rig.machine
    pick, place = m.pick, m.place
    m.pick = lambda slot, nozzle, *a, **k: (seen.append(("pick", slot, nozzle)), pick(slot, nozzle, *a, **k))[1]
    m.place = lambda nozzle, *a, **k: (seen.append(("place", nozzle)), place(nozzle, *a, **k))[1]
    return seen


def run(rig, same, text=EXAMPLE):
    runner = JobRunner(rig.machine)
    runner.set_twins(same)
    job = runner.load("test", text)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE), job.as_dict()
    return runner, job


def test_same_nozzles_take_two_small_parts_per_trip(make_rig):
    rig = make_rig(speed=1000).ready()
    seen = watch(rig)
    _, job = run(rig, True)
    assert job.state == "done" and job.placed == ["C1", "C2", "R1", "U1"], job.reason
    assert [s[0] for s in seen[:4]] == ["pick", "pick", "place", "place"] and {seen[0][2], seen[1][2]} == {1, 2}
    wanted = [p for p in job.file.placements if not p.skip]
    for want, got in zip(wanted, rig.world.placed, strict=True):
        assert abs(got["x"] - want.x) < .05 and abs(got["y"] - want.y) < .05 and got["slot"] == want.feeder
    assert not rig.world.crashes and not rig.world.dropped and not any(rig.machine.held.values())


def test_a_failed_early_pick_does_not_stop_the_first_part(make_rig):
    rig = make_rig(speed=1000).ready()
    rig.world.empty.add(27)                     # R1's slot
    _, job = run(rig, True)
    assert job.state == "paused" and job.problem == "pick" and job.placed == ["C1", "C2"]


def test_a_rejected_first_part_keeps_the_second(make_rig):
    rig = make_rig(speed=1000).ready()
    rig.world.fail_vision = 2
    _, job = run(rig, True)
    assert job.state == "done" and job.rejects == 1 and len(rig.world.placed) == 4 and len(rig.world.wasted) == 1


def test_only_a_person_can_say_the_nozzles_match_and_not_during_a_job(make_rig):
    rig = make_rig(speed=20).ready()
    runner = JobRunner(rig.machine)
    job = runner.load("test", EXAMPLE)
    runner.start(job.id)
    with pytest.raises(MachineError, match="running"):
        runner.set_twins(True)
    rig.machine.stop("test")
    assert wait_for(lambda: job.state in IDLE)


def test_touchdown_belongs_to_one_part(make_rig):
    rig = make_rig(speed=1000).ready()
    m, sent = rig.machine, []
    send = m._send
    m._send = lambda line, *a, **k: (sent.append(line), send(line, *a, **k))[1]
    with pytest.raises(MachineError, match="unknown"):
        m.set_touchdown("NOPE", 1, 50, .02)
    with pytest.raises(MachineError, match="takes"):
        m.set_touchdown("NRF9151", 0, 50, .02)
    m.set_touchdown("NRF9151", 1, 50, .02)
    m.pick(53, 2, 1.0, footprint="NRF9151")
    assert [s for s in sent if s.startswith("G0 Z")] == ["G0 Z10.0000 F10800", "G0 Z11.0000 F3000", "G0 Z10.0000 F3000", "G0 Z0.0000 F10800"]
    sent.clear()
    m.put_back(2)
    assert "G0 Z11.0000 F3000" in sent
    m.pick(1, 1, footprint="0402")
    assert m.held[1]["footprint"] == "0402" and [s for s in sent if s.startswith("G0 Z-1")][-1].endswith("F1500") and m.touch is None


def test_small_parts_need_two_matching_looks_and_big_ones_three(make_rig):
    from yy1.config import Config
    from yy1.upcam import StockUpCamera
    cam = StockUpCamera(None, Config())
    cam.rest = lambda: None
    size = [(1.0, .5)]
    asked = []
    cam.look = lambda t, wide: asked.append(t) or {"x": .01, "y": 0, "turn": 0, "size": size[0]}
    cam.inspect(1, size[0], 0)
    assert len(asked) == 2 and asked[0] != asked[1]
    asked.clear()
    size[0] = (7.0, 7.0)
    cam.inspect(1, size[0], 0)
    assert len(asked) == 3
    looks = iter([0, .5, .5, 0])
    asked.clear()
    size[0] = (1.0, .5)
    cam.look = lambda t, wide: asked.append(t) or {"x": next(looks), "y": 0, "turn": 0, "size": size[0]}
    assert cam.inspect(1, size[0], 0)["x"] == .5 and len(asked) == 3


def test_over_the_web_agents_cannot_vouch_for_the_nozzles(make_rig):
    from fastapi.testclient import TestClient
    from yy1.api import create_app
    rig = make_rig()
    with TestClient(create_app(rig.machine, "person-0123456789", "agent-0123456789")) as web:
        ask = lambda who, same=True: web.post("/api/nozzles/same", json={"same": same}, headers={"Authorization": "Bearer " + who})
        assert ask("agent-0123456789").status_code == 403
        assert ask("person-0123456789").json() == {"same": True}
        status = web.get("/api/status", headers={"Authorization": "Bearer agent-0123456789"}).json()
        assert status["same_nozzles"] is True


def test_the_camera_light_stays_on_through_a_job_and_goes_off_after(make_rig):
    from yy1.upcam import StockUpCamera
    sent = []
    camera = StockUpCamera(lambda line: sent.append(line) or ["ok"], None)
    rig = make_rig(speed=1000).ready()
    rig.machine.camera, real = camera, rig.machine.camera
    rig.machine.keep_up_light(True)
    camera.rest()
    assert not sent
    rig.machine.keep_up_light(False)
    assert sent == ["M821"] and not camera.stay_lit
    rig.machine.camera = real


def test_valve_wait_follows_the_part(make_rig):
    rig = make_rig(speed=1000).ready()
    rig.machine.cfg.touchdown = {}
    m, sent = rig.machine, []
    send = m._send
    m._send = lambda line, *a, **k: (sent.append(line), send(line, *a, **k))[1]
    for wait in (300, 20):
        m.pick(53, 2, 1.0, footprint="NRF9151")
        assert "M800 W1 Q%d" % wait in sent and m.actuators["vacuum2"]
        m.put_back(2)
        assert "M800 W0 Q%d" % wait in sent and not m.actuators["vacuum2"]
        m.set_touchdown("NRF9151", 2, 25, .02)
        sent.clear()


def test_the_film_peeler_starts_with_the_pull(make_rig):
    rig = make_rig(speed=1000).ready()
    m, sent = rig.machine, []
    send = m._send
    m._send = lambda line, *a, **k: (sent.append(line), send(line, *a, **k))[1]
    m.feed(1)
    on = next(i for i, line in enumerate(sent) if line in ("M800 L1 Q0", "M800 R1 Q0"))
    assert sent[on - 1] == "M800 D1" and sent[on + 1].startswith("G0 X")
    assert any(line in ("M800 L0", "M800 R0") for line in sent[on + 2:]) and not m.actuators["peel_left"] and not m.actuators["peel_right"]


def test_a_pick_can_report_the_sensor_without_acting_on_it(make_rig):
    rig = make_rig(speed=1000).ready()
    m = rig.machine
    assert m.pick(53, 2, 1.4, check_vacuum=False, pocket=1)["vacuum"] is None
    m.put_back(2)
    assert m.pick(53, 2, 1.4, check_vacuum=False, pocket=1, sense=True)["vacuum"] is True
    m.put_back(2)
    m._has_part = lambda nozzle: False
    assert m.pick(53, 2, 1.4, check_vacuum=False, pocket=1, sense=True)["vacuum"] is False
    assert m.held[2] and m.actuators["vacuum2"]          # a wrong reading must not drop the part
