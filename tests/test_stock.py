"""Counting parts, and what measurements say about nozzles and feeders."""
import random

import pytest
from conftest import EXAMPLE, wait_for
from fastapi.testclient import TestClient

from yy1.api import create_app
from yy1.config import Config
from yy1.jobs import JobRunner
from yy1.loading import Loading
from yy1.records import Records, as_picked, trends

IDLE = ("done", "paused", "stopped")
CFG = Config()


def setup(rig, folder=None):
    loading, records = Loading(rig.cfg, folder and folder / "loaded.json"), Records(folder and folder / "m.jsonl")
    loading.attach(rig.machine)
    return loading, records, JobRunner(rig.machine, records=records, loading=loading)


def test_counts_go_down_and_a_short_reel_is_noticed(make_rig, tmp_path):
    rig = make_rig(speed=5000).ready()
    loading, _, runner = setup(rig, tmp_path)
    job = runner.load("board", EXAMPLE)
    assert loading.warnings(job) == []                       # nobody has counted
    loading.set(1, "100nF", "0603", 1)
    loading.set(27, "10k", "0603", 4)
    assert loading.warnings(job) == ["Slot 1 runs out 1 part early", "Slot 27 has only 3 spare"]
    loading.set(1, "100nF", "0603", 100)
    loading.set(53, "nRF9151", "LGA-NRF9151")
    assert loading.left(53) == 6
    from conftest import confirm_example
    confirm_example(loading)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done"
    assert (loading.left(1), loading.left(27), loading.left(53)) == (98, 3, 5)
    back = Loading(rig.cfg, tmp_path / "loaded.json")
    assert (back.left(1), back.left(27), back.left(53)) == (98, 3, 5)
    rig.machine.reload_feeder(53)
    assert loading.left(53) == 6
    loading.set(1, "100nF", "0603")                          # the same reel, confirmed again
    assert loading.left(1) == 98
    loading.set(1, "1uF", "0603")
    assert loading.left(1) is None


def test_missed_picks_count_too_and_the_warning_comes_during_the_job(make_rig):
    rig = make_rig(speed=5000).ready()
    loading, records, runner = setup(rig)
    rig.world.empty.add(1)
    loading.set(1, "100nF", "0603", 4)
    job = runner.load("board", EXAMPLE)
    from conftest import confirm_example
    confirm_example(loading)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.problem == "pick"
    assert loading.left(1) == 1 and loading.warnings(job) == ["Slot 1 runs out 1 part early"]
    assert [(r["designator"], r["result"], r["misses"]) for r in records.latest()] == [("C1", "not picked", 3)]


def test_putting_a_part_back_gives_it_back(make_rig):
    rig = make_rig(speed=5000).ready()
    loading, _, _ = setup(rig)
    rig.machine.pick(53, 2, 1.0)
    assert loading.left(53) == 5
    rig.machine.put_back(2)
    assert loading.left(53) == 6


def test_old_list_without_counts_still_loads(tmp_path):
    (tmp_path / "l.json").write_text('{"5": {"part": "10k", "footprint": "0402"}}')
    assert Loading(CFG, tmp_path / "l.json").loaded == {5: {"part": "10k", "footprint": "0402", "left": None, "note": "", "tape": None}}


def test_every_part_is_measured_and_kept(make_rig, tmp_path):
    rig = make_rig(speed=5000).ready()
    loading, records, runner = setup(rig, tmp_path)
    job = runner.load("board", EXAMPLE)
    from conftest import confirm_example
    confirm_example(loading)
    runner.start(job.id)
    assert wait_for(lambda: job.state in IDLE) and job.state == "done"
    with open(tmp_path / "m.jsonl", "a") as f:
        f.write('{"slot": 1, "resu')                        # the power went
    back = Records(tmp_path / "m.jsonl")
    assert [r["designator"] for r in back.latest()] == ["C1", "C2", "R1", "U1"] and back.latest() == records.latest()
    assert all(r["result"] == "placed" and r["x"] is not None and abs(r["turn"]) < 20 for r in back.latest())
    back.add(slot=2, result="placed", nozzle="Head 1", misses=0)
    assert len(Records(tmp_path / "m.jsonl").latest()) == 5


def test_offsets_are_turned_back_to_the_pick(make_rig):
    m = {"x": 0.0, "y": 0.3, "nozzle_angle": 90.0, "confidence": 1.0}
    assert (as_picked(m)["x"], as_picked(m)["y"]) == pytest.approx((.3, 0))


def rows(slot, n=40, nozzle="CN040", x=0.0, y=0.0, miss=0.0, reject=0.0, rng=random.Random(4)):
    return [{"slot": slot, "nozzle": nozzle, "misses": int(rng.random() < miss), "result": "rejected" if rng.random() < reject else "placed",
             "x": x + rng.gauss(0, .05), "y": y + rng.gauss(0, .05)} for _ in range(n)]


def told(data):
    return [(t["what"], t["nozzle"], t["slots"]) for t in trends(data, CFG)]


def test_trends():
    healthy = rows(1) + rows(2) + rows(3, miss=.02)
    assert told(healthy) == []
    assert told(rows(1, n=10, miss=1)) == []                 # too few to say
    assert told(healthy + rows(5, miss=.4)) == [("slot", "CN040", [5])]
    assert told(rows(1, miss=.4) + rows(2, miss=.4) + rows(3)) == [("nozzle", "CN040", [1, 2])]
    assert told(rows(1, miss=.4) + rows(2, miss=.4) + rows(3) + rows(4) + rows(6)) == [("slot", "CN040", [1]), ("slot", "CN040", [2])]
    assert told(healthy + rows(7, reject=.5)) == [("slot", "CN040", [7])]
    assert told(healthy + rows(8, x=.4)) == [("slot", "CN040", [8])]
    assert told(rows(1, x=.4) + rows(2, x=.4)) == [("nozzle", "CN040", [1, 2])]
    assert told(rows(1, x=.4) + rows(2, x=-.4)) == [("slot", "CN040", [1]), ("slot", "CN040", [2])]     # opposite ways: not the nozzle
    assert told(rows(1, x=.4)[:20] + rows(1, n=50)) == []    # put right since


def test_over_the_network(make_rig, tmp_path):
    rig = make_rig(speed=5000).ready()
    with TestClient(create_app(rig.machine, "t" * 16, folder=tmp_path), headers={"Authorization": "Bearer " + "t" * 16}) as c:
        job = c.post("/api/jobs", json={"name": "a", "csv": EXAMPLE}).json()["id"]
        needs = c.post("/api/loading/1", json={"part": "100nF", "footprint": "0603", "left": 1}).json()["needs"]
        assert needs[0]["left"] == 1 and needs[0]["to_go"] == 2 and c.get("/api/status").json()["stock"] == ["Slot 1 runs out 1 part early"]
        assert c.post("/api/loading/1", json={"part": "x", "left": -1}).status_code == 422
        for entry in needs:
            c.post("/api/loading/%d" % entry["slot"], json={"part": entry["part"], "footprint": entry["footprint"]})
        c.post("/api/jobs/%d/start" % job)
        assert wait_for(lambda: c.get("/api/jobs/%d" % job).json()["state"] in IDLE)
        assert len(c.get("/api/measurements").json()["rows"]) == 4
        assert c.get("/api/measurements.csv").text.startswith("time,job,designator")
        assert c.get("/api/measurements.csv", headers={"Authorization": "x"}).status_code == 401
