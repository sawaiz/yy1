"""Cross-layer checks for the ten operator decisions, using simulated parts only."""
import json
import threading

import pytest
from fastapi.testclient import TestClient

from conftest import EXAMPLE, confirm_example, wait_for
from yy1.api import create_app
from yy1.config import Config, load
from yy1.display import installed_version
from yy1.jobfile import parse, JobFileError
from yy1.jobs import JobRunner
from yy1.kicad import Library
from yy1.loading import Loading
from yy1.core import MachineError
from yy1.setup import Setup, RELEASE
from yy1.store import write_text


def test_setup_and_version_gate(make_rig, tmp_path):
    path = tmp_path / "machine.toml"
    path.write_text("calibrated = true\n[feeders.1]\nkind='tape'\nx=10\ny=10")
    cfg = load(path)
    assert not cfg.calibrated
    rig = make_rig(cfg=cfg)
    m = rig.machine
    m.setup = setup = Setup(cfg, tmp_path)
    rig.board.simulated = False
    rig.board.firmware = RELEASE
    assert m.readiness()["errors"] == ["Finish measurements on Machine / Setup"] and not m.readiness()["arming"]
    for key, *_ in setup.steps:
        setup.draft = {"touch_depth": 14, "board_height": 1.6, "1.drag": 4}.get(key, 10)
        setup.edit("save")
    back = Setup(load(path), tmp_path)
    assert back.ready and back.cfg.board_height == 1.6 and back.cfg.feeders[1].drag == 4
    m.arm_by_person("test")
    for fw, screen in [("0.5", RELEASE), (RELEASE, "0.8"), (RELEASE, None)]:
        rig.board.firmware, m.screen_version = fw, screen
        assert m.readiness()["errors"]


def test_page_marker_read_only():
    class Fake:
        def write(self, at, data):
            if at == 0xAA:
                assert data[:3] == b"\x5a\x01\x3b"
            else:
                assert at == 0xC000 and data == bytes(8)

        def read(self, at, n):
            return bytes(2) if at == 0xAA else b"YY1:0.10"
    assert installed_version(Fake()) == RELEASE


def test_load_gate_and_job_ownership(make_rig, monkeypatch):
    rig = make_rig(speed=5000).ready()
    m = rig.machine
    loading = Loading(rig.cfg)
    runner = JobRunner(m, loading=loading)
    with pytest.raises(MachineError, match="conflicting"):
        runner.load("conflict", EXAMPLE.replace("C2,100nF", "C2,22uF"))
    with pytest.raises(JobFileError, match="whole number"):
        parse(EXAMPLE.replace("90.00,1,1,100", "90.00,1,1.9,100"))
    a, b = runner.load("A", EXAMPLE), runner.load("B", EXAMPLE)
    with pytest.raises(MachineError, match="1, 27, 53"):
        runner.start(a.id)
    confirm_example(loading)
    loading.set(1, "22uF", "0603")
    with pytest.raises(MachineError, match="slots 1$"):
        runner.start(a.id)
    loading.set(1, "100nF", "0603")
    b.state = "paused"
    entered, leave = threading.Event(), threading.Event()
    real = m.pick

    def pick(*args, **kw):
        result = real(*args, **kw)
        entered.set()
        leave.wait(5)
        return result

    monkeypatch.setattr(m, "pick", pick)
    runner.start(a.id)
    try:
        assert entered.wait(3)
        runner.select(b.id)
        assert runner.current() is a
        runner.pause(a.id)
        for action in (lambda: m.jog("x", 1), lambda: m.feed(1), lambda: m.actuate("pump", False), m.home):
            with pytest.raises(MachineError, match="Pause"):
                action()
    finally:
        leave.set()
    assert wait_for(lambda: a.state == "paused")
    assert a.placed == ["C1"] and runner.current() is b
    m.jog("x", 1)


@pytest.mark.parametrize("after", [False, True])
def test_save_failure_at_release(make_rig, tmp_path, monkeypatch, after):
    rig = make_rig(speed=5000).ready()
    runner = JobRunner(rig.machine, tmp_path)
    job = runner.load("demo", EXAMPLE)

    def fail(path, text):                     # every save ends here, also the late ones
        data = json.loads(text)
        if data["placing"] or data["index"]:
            if bool(data["index"]) == after:
                raise OSError("full")
        write_text(path, text)

    monkeypatch.setattr("yy1.store.write_text", fail)
    runner.start(job.id)
    assert wait_for(lambda: job.unsaved and not rig.machine.job_owner)
    assert job.problem == "save" and len(rig.world.placed) == int(after)
    restored = JobRunner(rig.machine, tmp_path).get(job.id)
    assert (restored.problem == "unsure") == after
    with pytest.raises(MachineError, match="Retry save"):
        runner.start(job.id)
    monkeypatch.undo()
    runner.retry_save(job.id)
    assert job.state == "paused" and len(rig.world.placed) == int(after)
    runner.start(job.id)
    assert wait_for(lambda: job.state == "done")
    assert len(rig.world.placed) == 4


def test_surfaces_and_native_heights():
    cfg = Config(board_height=1.6)
    cfg.feeders[1].surface, cfg.feeders[53].surface = .5, 2
    lib = Library(cfg)
    text = "Ref,Val,Package,PosX,PosY,Rot,Side\nC1,10n,0603,1,1,90,top"
    loading = Loading(cfg)
    group = lib.draft(text, loading)["groups"][0]
    for slot, pick in [(1, 1.3), (53, 2.8)]:
        p = parse(lib.build(text, [{**group, "slot": slot, "height": .8}], loading=loading)).placements[0]
        assert p.pick_height == pick and p.place_height == 2.4
    assert parse(EXAMPLE).placements[-1].pick_height == 1


def test_preview_and_rejection_history(make_rig):
    rig = make_rig(speed=5000, stock_camera=True).ready()
    rig.cfg.pin1["LGA-NRF9151"] = (-5, 4)
    app = create_app(rig.machine, "a"*16)
    with TestClient(app, headers={"Authorization":"Bearer "+"a"*16}) as c:
        job = app.state.jobs.load("A", EXAMPLE)
        d = c.get("/api/jobs/1").json()
        assert d["placements"][3]["skip"] and d["placements"][4]["pin1"] == [-5,4]
        assert d["placements"][0]["pin1"] is None and not any(v for k, v in rig.board.pos.items() if k != "Y") and rig.board.pos["Y"] == rig.cfg.park[1]
        confirm_example(app.state.loading)
        rig.world.up_view = lambda t,s: s if s[2]<5 else ("NONE" if t == 200 else s[:2]+[7,7]+s[4:])
        for _ in range(2):
            app.state.jobs.start(job.id)
            assert wait_for(lambda: job.state=="paused")
        looks = c.get("/api/jobs/1").json()["looks"]
        assert [l["designator"] for l in looks] == ["C1","C2","R1","U1","U1"]
        assert looks[-1]["attempt"] != looks[-2]["attempt"]
        assert any(sample.get("error") == "nothing seen" for sample in looks[-1]["samples"])
        assert [s["threshold"] for s in looks[-1]["samples"]][:2] == [220, 230]


def test_recalibration_after_import(make_rig, tmp_path):
    rig = make_rig().ready()
    runner = JobRunner(rig.machine, tmp_path)
    job = runner.load("positions", EXAMPLE, kicad=True)
    rig.cfg.feeders[1].surface += 1
    with pytest.raises(MachineError, match="Heights changed"):
        JobRunner(rig.machine, tmp_path).start(job.id)


def test_mixed_versions_block_start_and_resume(make_rig):
    rig = make_rig().ready()
    runner = JobRunner(rig.machine)
    job = runner.load("version", EXAMPLE)
    rig.board.simulated = False
    for job.state in ("ready", "paused"):
        for firmware, screen in [("0.5", RELEASE), (RELEASE, "0.8"), (RELEASE, None)]:
            rig.board.firmware, rig.machine.screen_version = firmware, screen
            with pytest.raises(MachineError, match="need 0.10"):
                runner.start(job.id)
    assert not rig.world.placed
