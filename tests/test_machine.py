import math
import threading
import time

import pytest

from yy1.config import Config
from yy1.link import FEATURES, LinkError
from yy1.core import MachineError, NotArmed, PickFailed, VisionRejected
from yy1.machine import Machine
from yy1.sim import wrap


def test_nothing_moves_unarmed(make_rig):
    rig = make_rig()
    m = rig.machine
    for action in (m.home, lambda: m.move(1, 1), lambda: m.actuate("pump", True),
                   lambda: m.pick(1, 1), lambda: m.feed(1)):
        with pytest.raises(NotArmed):
            action()
    assert not rig.board.homed and not rig.board.on["P"]


def test_arming_code_is_single_use_and_locks_out(make_rig):
    rig = make_rig()
    first = rig.codes[-1]
    rig.machine.arm(first)
    rig.machine.disarm()
    if rig.codes[-1] != first:
        with pytest.raises(MachineError):
            rig.machine.arm(first)
    for _ in range(5):
        with pytest.raises(MachineError):
            rig.machine.arm("x")
    with pytest.raises(MachineError, match="wait"):
        rig.machine.arm(rig.codes[-1])
    assert not rig.machine.armed


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("slot,nozzle,rotation", [(1, 1, 90), (30, 2, 270), (53, 2, 180), (53, 1, -45)])
def test_part_really_lands_on_target(make_rig, seed, slot, nozzle, rotation):
    rig = make_rig(speed=2000, seed=seed).ready()
    m = rig.machine
    m.locate_board([(3, 3)])
    m.pick(slot, nozzle)
    m.inspect(nozzle, "NRF9151", rotation)
    m.place(nozzle, 42.5, 61.25, rotation)
    (part,) = rig.world.placed
    assert math.hypot(part["x"] - 42.5, part["y"] - 61.25) < 0.05
    assert abs(wrap(part["angle"] - rotation)) < 0.3
    assert not rig.world.crashes and not rig.world.dropped


def test_without_inspection_the_error_stays(make_rig):
    """Shows the accuracy test above can fail."""
    worst = 0
    for seed in range(4):
        rig = make_rig(speed=2000, seed=seed).ready()
        rig.machine.pick(1, 1)
        rig.machine.place(1, 20, 20, 0)
        part = rig.world.placed[0]
        worst = max(worst, math.hypot(part["x"] - 20, part["y"] - 20))
    assert worst > 0.1


def test_pick_retries_then_gives_up(make_rig):
    rig = make_rig().ready()
    rig.world.fail_picks = 1
    assert rig.machine.pick(1, 1)["attempts"] == 2
    rig.world.empty.add(2)
    with pytest.raises(PickFailed):
        rig.machine.pick(2, 2)
    assert rig.machine.held[2] is None and not rig.board.on["W"]


def test_vision_reject_and_discard(make_rig):
    rig = make_rig().ready()
    rig.machine.pick(53, 2)
    rig.world.fail_vision = 2
    with pytest.raises(VisionRejected):
        rig.machine.inspect(2, "NRF9151")
    rig.machine.discard(2)
    assert len(rig.world.wasted) == 1 and not rig.world.dropped


@pytest.mark.parametrize("nozzle", [1, 2])
def test_a_clinging_part_is_shaken_off(make_rig, nozzle):
    """The first real LED stayed on the nozzle with the valve closed, and the service said it was gone."""
    rig = make_rig().ready()
    rig.machine.pick(1, nozzle)
    rig.world.cling = 2
    rig.machine.discard(nozzle)
    assert len(rig.world.wasted) == 1 and not rig.world.dropped and rig.world.held[nozzle] is None
    assert rig.machine.held[nozzle] is None and rig.board.pos["Z"] == 0 and not rig.board.on["VW"[nozzle - 1]]


def test_a_part_that_stays_on_is_not_called_gone(make_rig):
    rig = make_rig().ready()
    rig.machine.pick(1, 1)
    rig.world.cling = 99
    with pytest.raises(MachineError, match="by hand"):
        rig.machine.discard(1)
    assert rig.machine.held[1] and not rig.world.wasted and rig.board.pos["Z"] == 0
    with pytest.raises(MachineError, match="already holds"):
        rig.machine.pick(1, 1)


def test_discard_finds_a_part_nobody_knew_of(make_rig):
    """After a restart, or a drop that failed: nothing recorded, pump off."""
    rig = make_rig().ready()
    rig.machine.pick(1, 1)
    rig.world.cling = 1
    rig.machine.held[1] = None
    rig.machine._switch("pump", False)
    rig.machine.discard(1)
    assert len(rig.world.wasted) == 1 and not rig.board.on["P"]


def test_tray_runs_out_and_reloads(make_rig):
    rig = make_rig(speed=2000).ready()
    rig.machine.used[53] = 18
    with pytest.raises(MachineError, match="empty"):
        rig.machine.pick(53, 1)
    rig.machine.reload_feeder(53)
    rig.machine.pick(53, 1)


@pytest.mark.parametrize("call", [
    lambda m: m.move(-1, 0), lambda m: m.move(0, 999), lambda m: m.move(math.nan, 0),
    lambda m: m.move(math.inf, 0), lambda m: m.move(1, 1, 0), lambda m: m.move(1, 1, math.nan),
    lambda m: m.pick(1, 3), lambda m: m.pick(999, 1), lambda m: m.pick(1, 1, -5),
    lambda m: m.place(1, 1, 1), lambda m: m.actuate("needle", True)])
def test_bad_requests_do_not_move(make_rig, call):
    rig = make_rig().ready()
    before = dict(rig.board.pos)
    with pytest.raises(MachineError):
        call(rig.machine)
    assert rig.board.pos == before
    assert rig.machine.homed


def test_stop_interrupts_a_move(make_rig):
    rig = make_rig(speed=1).ready()          # real time: this move takes about 1.5 s
    errors = []

    def go():
        try:
            rig.machine.move(364, 0, 100)
        except MachineError as error:
            errors.append(str(error))
    thread = threading.Thread(target=go)
    thread.start()
    time.sleep(0.5)
    began = time.monotonic()
    result = rig.machine.stop()
    thread.join(2)
    assert result == {"stopped": True}
    assert time.monotonic() - began < 0.5
    assert 0 < rig.board.pos["X"] < 200 and errors
    assert not rig.machine.armed
    with pytest.raises(NotArmed):
        rig.machine.home()
    rig.machine.arm(rig.codes[-1])
    with pytest.raises(MachineError, match="not homed"):
        rig.machine.move(1, 1)


def test_watchdog_stops_when_the_host_goes_quiet(make_rig):
    rig = make_rig(speed=1).ready()
    rig.machine._closing.set()               # kills the heartbeat only
    began = time.monotonic()
    with pytest.raises(MachineError, match="host timeout"):
        while True:                           # at full speed one move is over before the second is up
            rig.machine.move(364, 0)
            rig.machine.move(0, 368)
    assert time.monotonic() - began < 3


def test_stays_armed_by_default(make_rig):
    rig = make_rig().ready()
    rig.machine._last_used -= 1e6
    time.sleep(.6)
    assert rig.machine.armed


def test_idle_disarm(make_rig):
    cfg = Config(arm_idle_s=0.3)
    rig = make_rig(cfg=cfg).ready()
    time.sleep(0.9)
    assert not rig.machine.armed


def test_real_link_needs_calibration(make_rig):
    rig = make_rig()
    rig.board.simulated = False
    with pytest.raises(MachineError, match="calibrated"):
        Machine(Config(), rig.board)


@pytest.mark.parametrize("missing", ["stop", "valve", "ask"])
def test_firmware_that_does_not_match_is_refused(make_rig, missing):
    """The service and the main board's firmware are installed together; nothing adapts to an older one."""
    rig = make_rig()
    rig.board.capabilities = lambda: FEATURES - {missing}
    with pytest.raises(MachineError, match="doesn't match this service .missing: %s." % missing):
        Machine(Config(), rig.board)



def test_sim_flags_a_sideways_crash(make_rig):
    rig = make_rig().ready()
    rig.board.command("G0 Z12 F1500")
    rig.board.command("G0 X50 F3000")
    assert rig.world.crashes


def test_sim_rejects_like_the_firmware(make_rig):
    rig = make_rig()
    with pytest.raises(LinkError, match="not homed"):
        rig.board.command("G0 X1")
    rig.board.command("G28")
    with pytest.raises(LinkError, match="X out of range"):
        rig.board.command("G0 X400 Y5")
    assert rig.board.pos["Y"] == 0
