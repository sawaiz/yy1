"""KiCad import, on files KiCad 10 exported from a small board (tests/data)."""
import csv
import io
from pathlib import Path

import pytest
from conftest import wait_for
from fastapi.testclient import TestClient

from yy1.api import create_app
from yy1.config import Config
from yy1.jobfile import JobFileError, parse
from yy1.kicad import Library, pick_marks, read, short, size_of
from yy1.loading import Loading

DATA = Path(__file__).parent / "data"
CSV, POS = (DATA / "kicad10.csv").read_text(), (DATA / "kicad10.pos").read_text()


@pytest.fixture
def lib(tmp_path):
    cfg = Config()
    library = Library(cfg, tmp_path / "parts.json")
    library.loading = Loading(cfg)
    return library


def decide(draft, **slots):
    """Slots by value, commas and spaces left out."""
    out = []
    for g in draft["groups"]:
        slot = slots.get("".join(c for c in g["value"] if c.isalnum()))
        out.append({**{k: g[k] for k in ("value", "package", "nozzle", "mode", "height")}, "size": None, "slot": slot})
    return out


def test_both_formats_say_the_same():
    a, b = read(CSV), read(POS)
    assert [r[0] for r in a] == [r[0] for r in b] and all(x[2:] == y[2:] for x, y in zip(a, b))
    assert ("C1", "100nF, 50V", "C_0603_1608Metric", 10.0, 12.0, 90.0, "top") in a and a[1] == b[1]


def test_draft(lib):
    d = lib.draft(CSV, lib.loading)
    assert [(g["footprint"], g["designators"], g["mode"], g["slot"]) for g in d["groups"]] == [
        ("0603", ["C1", "C2"], 3, None), ("PinHeader_1x04", ["J1"], 3, None), ("0402", ["R1"], 3, None), ("LGA-NRF9151", ["U1"], 4, None)]
    assert [m["name"] for m in d["marks"]] == ["FID1", "FID3", "FID2"] and d["notes"] == ["1 part on the bottom side left out"]


def test_whole_way_to_a_job_that_runs(make_rig, tmp_path):
    rig = make_rig(speed=5000).ready()
    rig.world.board_turn = 1.0
    with TestClient(create_app(rig.machine, "t" * 16, folder=tmp_path), headers={"Authorization": "Bearer " + "t" * 16}) as c:
        d = c.post("/api/kicad", json={"text": CSV}).json()
        groups = decide(d, **{"100nF50V": 1, "10k1": 27, "nRF9151": 53})
        next(g for g in groups if g["value"] == "nRF9151").update(nozzle=2, height=1.0)
        r = c.post("/api/kicad/job", json={"name": "board.csv", "text": CSV, "groups": groups})
        job = r.json()
        assert r.status_code == 200 and job["total"] == 5 and job["left_out"] == 1 and len(job["marks"]) == 3
        for entry in c.get("/api/loading").json()["needs"]:
            c.post("/api/loading/%d" % entry["slot"], json={"part":entry["part"], "footprint":entry["footprint"]})
        c.post("/api/jobs/%d/start" % job["id"])
        assert wait_for(lambda: c.get("/api/jobs/%d" % job["id"]).json()["state"] in ("done", "paused", "stopped"))
        job = c.get("/api/jobs/%d" % job["id"]).json()
        assert job["state"] == "done", job["reason"]
        assert job["placed_designators"] == ["C1", "C2", "R1", "U1"]
        for want, got in zip([(10, 12), (14.5, 12), (20, 30), (40, 40)], rig.world.placed, strict=True):
            assert (got["x"], got["y"]) == pytest.approx(want, abs=.06)
        again = c.post("/api/kicad", json={"text": CSV}).json()["groups"]
        assert [(g["slot"], g["nozzle"], g["height"]) for g in again] == [(1, 1, 0), (None, 1, 0), (27, 1, 0), (53, 2, 1.0)]


def test_loaded_slots_come_before_remembered_ones(lib):
    groups = decide(lib.draft(CSV, lib.loading), **{"100nF50V": 1})
    lib.build(CSV, groups, loading=lib.loading)
    lib.remember(groups)
    lib.loading.set(9, "100nF, 50V", "0603")
    assert lib.draft(CSV, lib.loading)["groups"][0]["slot"] == 9
    lib.loading.clear(9)
    assert lib.draft(CSV, lib.loading)["groups"][0]["slot"] == 1
    lib.loading.set(1, "something else")
    assert lib.draft(CSV, lib.loading)["groups"][0]["slot"] is None


def test_built_file_is_an_ordinary_yy1_file(lib):
    text = lib.build(CSV, decide(lib.draft(CSV, lib.loading), **{"100nF50V": 1}), loading=lib.loading)
    job = parse(text)
    assert job.marks == ((3, 3), (3, 57), (77, 3)) and job.placements[0].comment == "100nF, 50V" and [p.skip for p in job.placements] == [False, False, True, True, True]
    assert next(csv.reader(io.StringIO(text)))[:2] == ["NEODEN", "YY1"]
    assert parse(lib.build(CSV, decide(lib.draft(CSV, lib.loading), **{"100nF50V": 1}), marks=[], loading=lib.loading)).marks == ()


def test_sizes(lib):
    assert [short(p) for p in ("R_0402_1005Metric", "LED_0603_1608Metric", "C_0603_1608Metric_Pad1.08x0.95mm_HandSolder", "SOT-23")] == ["0402", "0603", "0603", "SOT-23"]
    assert size_of("QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm") == (5, 5) and size_of("Bosch_LGA-8_2x2.5mm_P0.65mm") == (2, 2.5)
    assert size_of("SOIC-8_3.9x4.9mm_P1.27mm") is None        # the camera sees its legs as well
    groups = decide(lib.draft(CSV, lib.loading), Conn=3)
    with pytest.raises(JobFileError, match="needs its size"):
        lib.build(CSV, groups, loading=lib.loading)
    groups[1]["size"] = (10.2, 2.5)
    lib.build(CSV, groups, loading=lib.loading)
    lib.remember(groups)
    fresh = Config()
    Library(fresh, lib.path)                                 # a restart
    assert fresh.footprints["PINHEADER_1X04"] == (10.2, 2.5) and fresh.footprints["0603"] == (1.6, 0.8)


def test_marks_show_the_most_turn():
    assert pick_marks([], 20) == [] and pick_marks([("A", 5, 5)], 20) == [("A", 5, 5)]
    assert pick_marks([("A", 5, 5), ("B", 9, 5)], 20) == [("A", 5, 5)]
    assert [m[0] for m in pick_marks([("L", 50, 5), ("B", 100, 5), ("A", 5, 5)], 20)] == ["A", "B"]      # in line: two are enough
    assert [m[0] for m in pick_marks([("D", 100, 80), ("C", 5, 80), ("B", 100, 5), ("A", 5, 5), ("X", 60, 40)], 20)][0] == "A"


@pytest.mark.parametrize("change,text", [
    (lambda t: t.replace("10.000000,12.000000", "10.000000,-138.000000"), "lower left corner"),
    (lambda t: t.replace(",top", ",bottom"), "bottom side"),
    (lambda t: t.replace("Ref,Val", "Name,Val"), "not a KiCad"),
    (lambda t: t.replace("20.000000,30.000000,180", "abc,30.000000,180"), "line 10: PosX"),
    (lambda t: "\n".join(t.splitlines()[:1]), "no parts")])
def test_wrong_files_are_explained(lib, change, text):
    with pytest.raises(JobFileError, match=text):
        lib.draft(change(CSV), lib.loading)


def test_inches(lib):
    small = "Ref,Val,Package,PosX,PosY,Rot,Side\n" + "".join('"R%d","1k","R_0402_1005Metric",%f,%f,0,top\n' % (i, i * .5, i * .4) for i in range(1, 6))
    assert "inches" in lib.draft(small, lib.loading)["notes"][0]
    assert read(small, inches=True)[1][3:5] == (25.4, 20.32) and not any("inches" in n for n in lib.draft(small, lib.loading, True)["notes"])
    assert read(POS.replace("Unit = mm", "Unit = inches"))[1][3] == 254


def test_bad_choices_are_refused(lib):
    d = lib.draft(CSV, lib.loading)
    for slots, text in (({}, "at least one"), ({"100nF50V": 1, "10k1": 1}, "two different parts"), ({"100nF50V": 99}, "no slot 99")):
        with pytest.raises(JobFileError, match=text):
            lib.build(CSV, decide(d, **slots), loading=lib.loading)
    with pytest.raises(JobFileError, match="nothing was decided"):
        lib.build(CSV, decide(d, **{"100nF50V": 1})[1:], loading=lib.loading)


def test_a_part_on_the_list_to_load_gets_its_suggested_slot(make_rig, tmp_path):
    rig = make_rig(speed=5000).ready()
    text = "Ref,Val,Package,PosX,PosY,Rot,Side\nR1,10k,0402,30,30,0,top\nC1,100n,0402,33,30,0,top\n"
    with TestClient(create_app(rig.machine, "t" * 16, folder=tmp_path), headers={"Authorization": "Bearer " + "t" * 16}) as c:
        slots = lambda: [g["slot"] for g in c.post("/api/kicad", json={"text": text}).json()["groups"]]
        assert slots() == [None, None]
        assert c.post("/api/loading/wanted", json={"parts": [{"part": "10k", "footprint": "0402", "count": 3}]}).status_code == 200
        listed = c.get("/api/loading").json()["to_load"]
        assert slots() == [listed[0]["slot"], None] and listed[0]["slot"]
