"""HALO-90 0v6: marks of a carrier that isn't in the design, and the whole board on the simulated machine."""
import importlib.util
import io
import math
from pathlib import Path

import pytest
from conftest import wait_for
from fastapi.testclient import TestClient

from yy1.api import create_app
from yy1.marks import on_board

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("carrier", ROOT / "tools/setup/carrier.py")
carrier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(carrier)

REAL = {"FID1": (-31.0, -20.6), "FID2": (31.2, 25.2), "FID3": (31.5, -21.2)}


def readings(turn=1.3, wrong=0.0):
    lies = {"x": 105.5, "y": 112.75, "turn": turn}
    pads = {n: on_board(lies, *carrier.PADS[n]) for n in ("TX", "SWIM", "GND")}
    pads["TX"] = (pads["TX"][0] + wrong, pads["TX"][1])
    return pads, {n: on_board(lies, *at) for n, at in REAL.items()}


def test_marks_come_out_right_on_a_turned_board():
    marks, lies = carrier.locate(*readings())
    assert lies["turn"] == pytest.approx(1.3) and all(math.dist(marks[n], REAL[n]) < 1e-6 for n in REAL)


def test_wrong_readings_are_refused():
    with pytest.raises(carrier.Trouble, match="don't fit"):
        carrier.locate(*readings(wrong=2.0))
    pads, marks = readings()
    with pytest.raises(carrier.Trouble, match="from where the photos"):
        carrier.locate(pads, {**marks, "FID2": marks["FID3"]})
    with pytest.raises(carrier.Trouble, match="three test pads"):
        carrier.locate({"TX": (1, 1)}, marks)


@pytest.mark.parametrize("only,total", [({"R1", "R2", "R3"}, 3), (None, 95)])
def test_board_runs_in_the_simulator(make_rig, tmp_path, only, total):
    rig = make_rig(speed=5000).ready()
    rig.world.board_turn = 0.8
    out = io.StringIO()
    carrier.write(carrier.locate(*readings())[0], out, only)
    slots = {"10k": 1, "100n": 2, "1u": 3, "LED": 4}
    with TestClient(create_app(rig.machine, "t" * 16, folder=tmp_path), headers={"Authorization": "Bearer " + "t" * 16}) as c:
        d = c.post("/api/kicad", json={"text": out.getvalue()}).json()
        assert len(d["marks"]) == 3 and d["marks"][0]["name"] == "FID1"
        groups = [{**{k: g[k] for k in ("value", "package", "nozzle", "mode", "height")}, "size": None,
                   "slot": slots.get(g["value"])} for g in d["groups"]]
        r = c.post("/api/kicad/job", json={"name": "halo.csv", "text": out.getvalue(), "groups": groups})
        assert r.status_code == 200, r.text
        job = r.json()
        for entry in c.get("/api/loading").json()["needs"]:
            c.post("/api/loading/%d" % entry["slot"], json={"part": entry["part"], "footprint": entry["footprint"]})
        assert c.post("/api/jobs/%s/start" % job["id"]).status_code == 200
        assert wait_for(lambda: c.get("/api/jobs/%s" % job["id"]).json()["state"] in ("done", "paused", "stopped"), 60)
        job = c.get("/api/jobs/%s" % job["id"]).json()
        assert job["state"] == "done", job["reason"]
        assert len(rig.world.placed) == total
        if not only:        # the 90 LEDs land on the ring, 4 degrees apart
            ring = [p for p in rig.world.placed if math.hypot(p["x"] - carrier.CENTRE[0], p["y"] - carrier.CENTRE[1]) > 9]
            assert len(ring) == 90
            assert all(math.hypot(p["x"] - carrier.CENTRE[0], p["y"] - carrier.CENTRE[1]) == pytest.approx(11, abs=.1) for p in ring)


def test_provisional_file_matches_the_readings_and_places(make_rig, tmp_path):
    """The file in examples/ comes from one pad and three marks read on the real board."""
    marks = {"FID1": (76.519, 90.018), "FID2": (138.821, 136.317), "FID3": (138.832, 90.024)}
    got = carrier.provisional({"TX": (101.493, 112.022)}, marks)
    out = io.StringIO()
    carrier.write(got, out)
    text = (ROOT / "examples/halo-90-0v6/kicad-positions.csv").read_text()
    assert out.getvalue() == text
    for a, b in (("FID1", "FID2"), ("FID1", "FID3")):
        assert math.dist(got[a], got[b]) == pytest.approx(math.dist(marks[a], marks[b]))
    with pytest.raises(carrier.Trouble):
        carrier.provisional({"TX": (103.0, 112.0)}, marks)
    rig = make_rig(speed=5000).ready()
    with TestClient(create_app(rig.machine, "t" * 16, folder=tmp_path), headers={"Authorization": "Bearer " + "t" * 16}) as c:
        d = c.post("/api/kicad", json={"text": text}).json()
        assert len(d["marks"]) == 3 and sum(len(g["designators"]) for g in d["groups"]) == 98
