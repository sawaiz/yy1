"""The 3D step-through is one offline page, up to date with its sources."""
import json, pathlib, re, subprocess, sys

from test_api import server  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_page_is_current_and_offline():
    page = ROOT / "yy1/guide.html"
    before = page.read_text()
    subprocess.run([sys.executable, str(ROOT / "model/build_guide.py")], check=True, capture_output=True)
    assert page.read_text() == before, "run python3 model/build_guide.py"
    own = (ROOT / "model/guide_template.html").read_text()
    assert not re.search(r"https?://", own)
    # it reads the machine's state and nothing else
    assert re.findall(r"fetch\('([^']+)'", own) == ["/api/status"] and "method:" not in own


def test_positions_match_the_job_and_carrier():
    data = json.loads((ROOT / "model/guide_data.json").read_text())
    sys.path.insert(0, str(ROOT / "tools/setup"))
    import carrier
    assert data["centre"] == list(carrier.CENTRE)
    assert all(tuple(data["test"][k]) == carrier.PADS[k] for k in data["test"])


def test_page_loads_without_a_token_but_nothing_near_it_does(server):  # noqa: F811
    import httpx
    rig, _ = server
    assert "Simulation. Nothing on the machine moves." in httpx.get(rig.url + "/guide").text
    for path in ("/guide/", "/guide/x", "//guide", "/guide/../api/status", "/api/status", "/mcp"):
        assert httpx.get(rig.url + path).status_code == 401, path


def test_other_slots_and_notes_are_kept(server, tmp_path):  # noqa: F811
    _, http = server
    led = {"part": "KT-0603R red LED", "footprint": "LED 0603", "note": "LCSC C2286"}
    r = http.post("/api/loading/13", json=led).json()
    assert [(o["slot"], o["part"], o["note"], o["left"], o["kind"]) for o in r["others"]] == [(13, led["part"], "LCSC C2286", None, "tape")]
    # a new count alone keeps the note; another part drops it
    r = http.post("/api/loading/13", json={"part": led["part"], "footprint": led["footprint"], "left": 5}).json()
    assert r["others"][0]["note"] == "LCSC C2286" and r["others"][0]["left"] == 5
    r = http.post("/api/loading/13", json={"part": "10k", "footprint": "0402"}).json()
    assert r["others"][0]["note"] == "" and r["others"][0]["left"] is None
    assert http.request("DELETE", "/api/loading/13").json()["others"] == []


def test_a_slot_holding_the_wrong_part_says_so():
    from types import SimpleNamespace as N
    from yy1.config import Config
    from yy1.loading import Loading
    cfg = Config()
    slot = min(k for k, f in cfg.feeders.items() if f.kind == "tape")
    loading = Loading(cfg)
    loading.set(slot, "KT-0603R red LED", "0603")
    p = N(skip=False, feeder=slot, comment="LED", footprint="0402", head=1)
    job = N(id=1, state="ready", index=0, file=N(placements=[p]))
    need = loading.as_dict(job)["needs"][0]
    assert not need["loaded"] and need["holds"] == {"part": "KT-0603R red LED", "footprint": "0603"}
    assert loading.as_dict(job)["others"] == []


LED = {"part": "KT-0603R red LED", "footprint": "LED 0603", "note": "LCSC C2286"}


def test_datasheet_tape_is_stored_with_the_slot(server):  # noqa: F811
    _, http = server
    tape = http.post("/api/loading/13", json=LED).json()["others"][0]["tape"]
    assert (tape["width"], tape["pitch"], tape["pocket"], tape["cathode"], tape["colour"]) == (8, 4, [1.75, .9, .7], "holes", "black")
    assert "KENTO" in tape["source"] and not tape["guessed"]
    # another reel can differ, and that is remembered for the part
    http.post("/api/loading/13", json={**LED, "tape": {"colour": "clear"}})
    http.request("DELETE", "/api/loading/13")
    tape = http.post("/api/loading/14", json=LED).json()["others"][0]["tape"]
    assert tape["colour"] == "clear" and tape["pitch"] == 4
    assert http.post("/api/loading/14", json={**LED, "tape": {"width": -1}}).status_code == 422


def test_unknown_tape_is_marked_as_a_guess(server):  # noqa: F811
    _, http = server
    tape = http.post("/api/loading/2", json={"part": "10k", "footprint": "0402"}).json()["others"][0]["tape"]
    assert tape["pitch"] == 2 and {"colour", "material", "pitch"} <= set(tape["guessed"]) and tape["source"] is None


def test_list_to_load_suggests_free_slots_that_fit(server):  # noqa: F811
    _, http = server
    parts = [{"part": "10k", "footprint": "0402", "count": 3}, {"part": "MCU", "footprint": "QFN 7x7"}]
    http.post("/api/loading/1", json=LED)
    small, wide = http.post("/api/loading/wanted", json={"parts": parts}).json()["to_load"]
    both = http.post("/api/loading/wanted", json={"parts": parts + [{"part": "100n", "footprint": "0402"}]}).json()["to_load"]
    assert both[0]["slot"] != both[2]["slot"]
    http.post("/api/loading/wanted", json={"parts": parts})
    assert small["slot"] == small["free"][0] and 1 not in small["free"] and small["count"] == 3
    assert set(wide["free"]) == {19, 20, 21, 22, 44, 45, 46, 47}
    assert set(small["free"][-8:]) == set(wide["free"])                    # wide slots are kept for wide tape
    http.post("/api/loading/%d" % small["slot"], json=parts[0])
    assert [n["part"] for n in http.get("/api/loading").json()["to_load"]] == ["MCU"]


def test_a_job_can_take_another_slot(make_rig, tmp_path):
    from conftest import EXAMPLE
    from yy1.jobs import JobRunner
    from yy1.loading import Loading
    import pytest
    from yy1.machine import MachineError
    rig = make_rig()
    loading = Loading(rig.cfg)
    jobs = JobRunner(rig.machine, tmp_path, None, loading)
    job = jobs.load("b", EXAMPLE)
    slot = next(n for n in loading.needs(job) if n["kind"] == "tape")["slot"]
    loading.set(slot, "something else")
    todo = next(n for n in loading.to_load(loading.needs(job)) if n["slot"] == slot)
    assert todo["problem"] == "it holds something else"
    new = todo["free"][0]
    jobs.move_slot(job.id, slot, new)
    assert slot not in {p.feeder for p in job.file.placements} and new in {p.feeder for p in job.file.placements}
    for bad in (53, 999):
        with pytest.raises(MachineError):
            jobs.move_slot(job.id, new, bad)
    again = JobRunner(rig.machine, tmp_path, None, loading)                 # and it survives a restart
    assert [p.feeder for p in again.jobs[job.id].file.placements] == [p.feeder for p in job.file.placements]


def test_head_parks_at_the_back(make_rig):
    rig = make_rig().ready()
    assert rig.machine.position["Y"] == rig.cfg.park[1] and rig.machine.position["Y"] > rig.cfg.y_max - 10
