"""Saved jobs: chosen again on the touchscreen or the web page, and still there after a restart."""
import json

import pytest
from conftest import EXAMPLE, wait_for
from test_panel import ui  # noqa: F401

from yy1.jobs import JobRunner
from yy1.kicad import Library
from yy1.loading import Loading
from yy1.machine import MachineError
from yy1.saved import title

POSITIONS = "Ref,Val,Package,PosX,PosY,Rot,Side\nR1,10k,0402,10,10,0,top\nR2,10k,0402,20,10,0,top\n"
GROUP = {"value": "10k", "package": "0402", "slot": 1, "nozzle": 1, "mode": 2, "height": .4}


def runner(rig, folder):
    return JobRunner(rig.machine, folder / "jobs")


def chosen(jobs):
    return [r["name"] for r in jobs.choices() if r["chosen"]]


def test_a_finished_job_can_be_chosen_again(ui):  # noqa: F811
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.machine.arm_by_person("test")
    ui.machine.home()
    ui.jobs.start(job.id)
    assert wait_for(lambda: job.state == "done")
    ui.press("tab_queue")
    assert ui.shown("pick0_name") == "demo" and ui.shown("pick0_info") == "4 parts" and ui.shown("chosen0") == 0
    before = dict(ui.machine.position)
    ui.press("pick0")
    again = ui.jobs.current()
    assert again is not job and again.state == "ready" and again.index == 0
    assert ui.shown("chosen0") == 1 and ui.shown("count") == "0 of 4 placed" and ui.page() == "ready"
    assert ui.machine.position == before


def test_the_list_has_pages_and_an_empty_row_does_nothing(ui):  # noqa: F811
    for n in range(7):
        ui.jobs.load("board %d.csv" % n, EXAMPLE)
    ui.press("tab_queue")
    assert ui.shown("pick0_name") == "board 6" and ui.shown("queue_page") == "Page 1 of 2"
    ui.press("queue_next")
    assert ui.shown("pick1_name") == "board 0" and ui.shown("pick2_name") == ""
    was = ui.jobs.current()
    ui.press("pick4")
    assert ui.jobs.current() is was
    ui.press("pick1")
    assert ui.jobs.current().name == "board 0.csv"
    ui.press("queue_next")
    assert ui.shown("queue_page") == "Page 1 of 2"


def test_saved_jobs_survive_a_restart(make_rig, tmp_path):
    rig = make_rig()
    jobs = runner(rig, tmp_path)
    jobs.cancel(jobs.load("a.csv", EXAMPLE).id)
    jobs.load("b.csv", EXAMPLE)
    again = runner(rig, tmp_path)
    assert [r["name"] for r in again.choices()] == ["b", "a"] and chosen(again) == ["b"]
    again.choose(again.choices()[1]["key"])
    assert chosen(again) == ["a"]


def test_trying_several_leaves_no_pile_of_waiting_jobs(make_rig, tmp_path):
    jobs = runner(make_rig(), tmp_path)
    for n in "abc":
        jobs.cancel(jobs.load(n, EXAMPLE).id)
    for key in [r["key"] for r in jobs.choices()] * 3:
        jobs.choose(key)
        assert len(jobs.waiting()) == 1
    assert len(list((tmp_path / "jobs").glob("*.json"))) == 1


def test_a_job_in_progress_keeps_its_own_row(make_rig, tmp_path):
    rig = make_rig(speed=1000).ready()
    rig.world.empty.add(27)
    jobs = runner(rig, tmp_path)
    job = jobs.load("a.csv", EXAMPLE)
    jobs.start(job.id)
    assert wait_for(lambda: job.state == "paused")
    rows = jobs.choices()
    assert rows[0] == {"key": "job-%d" % job.id, "name": "a", "chosen": True, "info": "Paused, 2 of 4 placed"} and not rows[1]["chosen"]
    jobs.choose(rows[1]["key"])
    assert jobs.current() is not job and job.state == "paused"
    jobs.choose(rows[0]["key"])
    assert jobs.current() is job


def test_same_name_is_a_new_version(make_rig, tmp_path):
    jobs = runner(make_rig(), tmp_path)
    jobs.cancel(jobs.load("a", EXAMPLE).id)
    jobs.cancel(jobs.load("a", EXAMPLE.replace(",27,", ",28,")).id)
    assert len(jobs.choices()) == 1
    assert 28 in {p.feeder for p in jobs.choose("saved-1").file.placements}


def test_changed_marks_and_slots_are_kept(make_rig, tmp_path):
    jobs = runner(make_rig(), tmp_path)
    job = jobs.load("a", EXAMPLE)
    jobs.set_marks(job.id, [(5, 5), (40, 40)])
    jobs.move_slot(job.id, 27, 29)
    jobs.cancel(job.id)
    again = jobs.choose("saved-1")
    assert [tuple(m) for m in again.file.marks] == [(5, 5), (40, 40)] and 29 in {p.feeder for p in again.file.placements}


def kicad(rig, folder):
    library, jobs, loading = Library(rig.cfg, folder / "parts.json"), runner(rig, folder), Loading(rig.cfg)
    jobs.rebuild = lambda k: library.build(k["text"], [dict(g) for g in k["groups"]], k["marks"], k["inches"], loading)
    source = {"text": POSITIONS, "groups": [dict(GROUP)], "marks": [], "inches": False}
    return jobs, jobs.load("k", jobs.rebuild(source), kicad=source)


def test_a_kicad_job_is_made_again_when_heights_change(make_rig, tmp_path):
    rig = make_rig()
    jobs, job = kicad(rig, tmp_path)
    jobs.move_slot(job.id, 1, 2)
    jobs.set_marks(job.id, [(3, 3)])
    jobs.cancel(job.id)
    old = job.file.placements[0]
    rig.cfg.board_height += 1
    fresh = jobs.choose("saved-1")
    new = fresh.file.placements[0]
    assert new.place_height != old.place_height and new.feeder == 2 and len(fresh.file.marks) == 1
    assert fresh.surfaces == jobs._surfaces(fresh.file)


def test_a_kicad_job_without_its_source_is_refused_after_a_height_change(make_rig, tmp_path):
    rig = make_rig()
    jobs, job = kicad(rig, tmp_path)
    jobs.cancel(job.id)
    jobs.saved.jobs[1]["kicad"] = None
    rig.cfg.board_height += 1
    with pytest.raises(MachineError, match="Add this KiCad file again"):
        jobs.choose("saved-1")


def test_a_slot_that_is_gone_is_said_plainly(make_rig, tmp_path):
    rig = make_rig()
    jobs, job = kicad(rig, tmp_path)
    jobs.cancel(job.id)
    del rig.cfg.feeders[1]
    with pytest.raises(MachineError):
        jobs.choose("saved-1")


@pytest.mark.parametrize("key", ["", "saved-", "saved-9", "job-9", "saved-../1", "saved-²", "x-1"])
def test_wrong_keys(make_rig, tmp_path, key):
    with pytest.raises(MachineError):
        runner(make_rig(), tmp_path).choose(key)


def test_a_damaged_file_is_left_out(make_rig, tmp_path):
    jobs = runner(make_rig(), tmp_path)
    jobs.load("a", EXAMPLE)
    (tmp_path / "saved" / "2.json").write_text("{")
    (tmp_path / "saved" / "3.json").write_text(json.dumps({"name": "x"}))
    assert list(JobRunner(jobs.machine, tmp_path / "jobs").saved.jobs) == [1]


def test_jobs_from_before_are_saved(make_rig, tmp_path):
    rig = make_rig()
    jobs = runner(rig, tmp_path)
    jobs.load("a", EXAMPLE)
    (tmp_path / "saved" / "1.json").unlink()
    assert [r["name"] for r in runner(rig, tmp_path).choices()] == ["a"]


def test_a_full_card_does_not_stop_the_job(make_rig, tmp_path, monkeypatch):
    jobs = runner(make_rig(), tmp_path)
    monkeypatch.setattr("yy1.saved.write_json", lambda *a: (_ for _ in ()).throw(OSError("no space")))
    assert jobs.load("a", EXAMPLE).state == "ready" and not jobs.saved.jobs
    assert len(jobs.choices()) == 1


def test_only_people_delete(make_rig):
    from starlette.testclient import TestClient

    from yy1.api import create_app
    rig = make_rig()
    person, agent = "p" * 16, "a" * 16
    with TestClient(create_app(rig.machine, person, agent)) as c:
        c.headers["Authorization"] = "Bearer " + person
        c.post("/api/jobs", json={"name": "a.csv", "csv": EXAMPLE})
        key = c.get("/api/status").json()["choices"][0]["key"]
        c.headers["Authorization"] = "Bearer " + agent
        assert c.post("/api/choose", json={"key": key}).status_code == 200
        assert c.post("/api/saved/1/delete", json={}).status_code == 403
        c.headers["Authorization"] = "Bearer " + person
        assert c.post("/api/saved/1/delete", json={}).status_code == 200
        assert c.post("/api/saved/1/delete", json={}).status_code == 409


def test_titles():
    assert title("a.b.CSV") == "a.b" and title("x.pos") == "x" and title(".csv") == ".csv"
