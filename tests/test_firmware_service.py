"""The Pi service driving the real firmware core through a serial port."""
import math
import re
import subprocess
import threading
import time

import pytest
from conftest import EXAMPLE, wait_for
from fw import FIRMWARE, H1, H2, OUT, X, YL, Z, Firmware

from yy1.config import Config
from yy1.jobs import JobRunner
from yy1.link import Link
from yy1.machine import Machine, MachineError
from yy1.setup import RELEASE
from yy1.sim import SimBoard, SimCamera, SimWorld


@pytest.fixture(scope="session", autouse=True)
def build():
    subprocess.run(["make", "-s", "host"], cwd=FIRMWARE, check=True)


class Twin(Link):
    """Sends every command to the firmware and to the simulator.

    The simulator supplies the parts and cameras; both have to agree on every
    reply and on where the machine is.
    """

    def __init__(self, link, board):
        self.link, self.board, self.lines, self.marks_seen = link, board, [], 0

    def command(self, line, timeout=60.0):
        real = self.link.command(line, timeout)
        self.lines.append(line)
        if line in ("M115", "M122") or line.startswith(("M203", "M204")):
            return real
        simulated = self.board.command(line)
        if line.startswith(("M105", "M820", "M825")):
            return simulated                     # only the simulator has parts
        if line.startswith("M822"):              # both have the marks, and the firmware counts its own steps
            got, meant = ([int(n) for n in re.findall(r":(\d+)", r[0])] for r in (real, simulated))
            assert len(got) == len(meant) and all(abs(a - b) < 60 for a, b in zip(got, meant))
            self.marks_seen += bool(got)
        assert len(real) == len(simulated)
        return real

    def realtime(self, byte):
        self.link.realtime(byte)
        self.board.realtime(byte)

    def show_marks(self, marks):
        self.board.show_marks(marks)

    def close(self):
        self.link.close()


@pytest.mark.parametrize("stock_camera", [False, True])
def test_whole_job_through_the_firmware(tmp_path, stock_camera):
    cfg = Config(calibrated=True, settle_s=0)
    world = SimWorld(cfg, speed=5000)
    world.board_turn = 0.8
    spots = [(3.0, 3.0), (150.0, 3.0), (3.0, 180.0)]
    fw = Firmware(tmp_path, speed=100, marks=[world.on_bed(*m) for m in spots])
    board = SimBoard(world, ("stop", "watchdog", "upcam", "downcam", "holder", "ask"))
    codes = []
    machine = Machine(cfg, Twin(fw.link, board), None if stock_camera else SimCamera(board),
                      codes.append)
    try:
        assert machine.caps == {"stop", "watchdog", "shaper", "upcam", "downcam", "shapes", "view", "holder", "checksum", "health", "screen", "back", "guard", "valve", "ask"}
        machine.arm(codes[-1])
        machine.home()
        machine.screen_version = RELEASE  # simulated display, real M115
        runner = JobRunner(machine)
        job = runner.load("board", EXAMPLE.replace("OverallOffsetY,0,", "OverallOffsetY,0,2-X,150,2-Y,3,3-X,3,3-Y,180", 1))
        assert job.file.marks == tuple(spots)
        runner.start(job.id)
        assert wait_for(lambda: job.state in ("done", "paused", "stopped"), 60)
        assert job.state == "done", job.reason
        assert len(world.placed) == 4 and not world.crashes and not world.dropped
        assert job.board["turn"] == pytest.approx(0.8, abs=.02) and machine.link.marks_seen == (9 if stock_camera else 0)

        # Where the firmware's pulses really put the nozzle when each part let go.
        steps, outputs = fw.replay()
        wanted = [p for p in job.file.placements if not p.skip]
        sucking, let_go = set(), []              # switching off a vacuum that is off already lets go of nothing
        for t, o, on in outputs:
            if on:
                sucking.add(o)
            elif o in (1, 2) and o in sucking:
                sucking.remove(o)
                let_go.append((t, o))
        assert len(let_go) == len(wanted)
        for (when, output), want, placed in zip(let_go, wanted, world.placed):
            at = [p for t, p in steps if t <= when][-1]
            nozzle = output                      # vacuum outputs 1 and 2
            ox, oy = cfg.nozzle_offsets[nozzle]
            x = at[X] / 160 + ox - cfg.board_origin[0]
            y = 368 - at[YL] / 160 + oy - cfg.board_origin[1]
            assert math.hypot(x - want.x, y - want.y) < 1.9      # part offset + board shift and turn
            assert (at[Z] > 0) == (nozzle == 2) and abs(at[Z]) > 1319
        final = steps[-1][1]
        assert final[H1] == final[H2] == 0       # parked, so the drivers could switch off
    finally:
        machine.close()
        fw.process.kill()
        fw.process.wait()


def test_job_with_a_nozzle_change_through_the_firmware(tmp_path):
    fw = Firmware(tmp_path, speed=100)
    cfg = Config(calibrated=True, settle_s=0, holder=(20.0, 6.0), nozzle_check="trust")
    world = SimWorld(cfg, speed=5000)
    board = SimBoard(world, ("stop", "watchdog", "upcam", "holder", "ask"))
    codes = []
    machine = Machine(cfg, Twin(fw.link, board), SimCamera(board), codes.append)
    try:
        machine.confirm_nozzles(world.fitted, world.places)
        machine.arm(codes[-1])
        machine.home()
        machine.screen_version = RELEASE  # simulated display, real M115
        runner = JobRunner(machine)
        text = EXAMPLE.replace("NozzleChange,OFF,BeforeComponent,1,Head1,Drop,Station1,PickUp,Station1,",
                               "NozzleChange,ON,BeforeComponent,3,Head1,Drop,Station1,PickUp,Station2,", 1)
        job = runner.load("board", text)
        runner.start(job.id)
        assert wait_for(lambda: job.state in ("done", "paused", "stopped"), 60)
        assert job.state == "done", job.reason
        assert world.fitted[1] == "CN100" and world.places == {1: "CN065", 2: "", 3: ""} and not world.crashes
        # 27 mm down for nozzle 1 is 4974 steps; nothing else goes past 3946.
        assert min(p[Z] for _, p in fw.replay()[0]) == pytest.approx(-5195, abs=2)
    finally:
        machine.close()
        fw.process.kill()
        fw.process.wait()


def test_service_stop_reaches_the_firmware(tmp_path):
    fw = Firmware(tmp_path, speed=1, start="400,400,20")
    codes = []
    machine = Machine(Config(calibrated=True), fw.link, None, codes.append)
    try:
        machine.arm(codes[-1])
        errors = []

        def go():
            try:
                machine.home()
            except MachineError as error:
                errors.append(str(error))
        thread = threading.Thread(target=go)
        thread.start()
        time.sleep(1)
        began = time.monotonic()
        assert machine.stop() == {"stopped": True, "can_interrupt_moves": True}
        assert time.monotonic() - began < 0.5
        thread.join(2)
        assert "stopped" in errors[0]
        count = len(fw.replay()[0])
        time.sleep(0.5)
        fw.link.command("M114")
        assert len(fw.replay()[0]) == count > 0
    finally:
        machine.close()
        fw.process.kill()
        fw.process.wait()


def test_faster_lowering_through_the_firmware(tmp_path):
    """The real firmware takes the new limits, keeps its place, and shows the height switch's edge where we expect it."""
    cfg = Config(calibrated=True, settle_s=0)
    world = SimWorld(cfg, speed=5000)
    fw = Firmware(tmp_path, speed=100)
    codes = []
    machine = Machine(cfg, Twin(fw.link, SimBoard(world, ("stop", "watchdog", "upcam", "holder", "ask"))), None, codes.append)
    try:
        machine.arm(codes[-1])
        machine.home()
        for speed, accel in ((25, 300), (90, 300), (150, 1200)):
            machine.set_lowering(speed, accel)
            assert 40 <= machine.try_lowering(53, 2, 2)["edge"] <= 60
        machine.pick(53, 2, check_vacuum=False)
        machine.put_back(2)
        assert 40 <= machine.check_height()["edge"] <= 60
    finally:
        machine.close()
