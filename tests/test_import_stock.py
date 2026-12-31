"""NeoDen's stored calibration as our setup, using the real backup."""
import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from yy1.api import create_app
from yy1.config import Config
from yy1.import_stock import fill, read
from yy1.jobs import JobRunner
from yy1.machine import MachineError
from yy1.setup import RELEASE, Setup

FLASH = (Path(__file__).parent.parent / "backup/stock-20261225-114907/yy1-stock-a.bin").read_bytes()
BOARD = ("board_size.X", "board_size.Y")


@pytest.fixture
def setup(tmp_path):
    s = Setup(Config(), tmp_path)
    s.left_out = fill(s, FLASH)
    return s


def enter_board(s):
    s._write({**s.saved, **dict.fromkeys(BOARD, 100)}, s.unchecked)


def test_values_against_neodens_own_numbers(setup):
    v = setup.saved
    assert setup.missing() == ["Board size X", "Board size Y"] and setup.unchecked and not setup.ready
    assert sorted(setup.left_out) == [24, 25, 26, 27, 28, 29, 51, 52]
    assert (v["1.x"], v["1.y"]) == (0.9, 27.331) and (v["1.hole_x"], v["1.hole_y"]) == (3.1, 30.856)
    assert (v["1.drag"], v["30.drag"], v["1.angle"], v["30.angle"]) == (4, -4, 90, -90)
    # Both heads end up over the up-camera and at the waste box where NeoDen sends them, moved by the shift.
    for n, stock in ((1, (32.375, 194.7)), (2, (11.4, 194.6625))):
        head = [v["up_camera." + a] - v["head%d.%s" % (n, a)] for a in "XY"]
        assert math.dist(head, (stock[0] - 3, stock[1] + 2)) < .05
    assert abs((v["waste.X"] - v["head1.X"] + v["waste.X"] - v["head2.X"]) / 2 - 335) < .01
    assert v["touch_depth"] == 20 and v["53.pitch_x"] == 15


def test_a_wrong_file_changes_nothing(tmp_path):
    s = Setup(Config(), tmp_path)
    for bad in (b"", bytes(0x10000), b"\xff" * 0x10000):
        with pytest.raises(ValueError):
            fill(s, bad)
    assert not s.saved and not (tmp_path / "geometry.json").exists()


def test_two_slots_that_agree_unlock_and_correct_everything(setup, tmp_path):
    enter_board(setup)
    old = dict(setup.saved)
    see = lambda n, dx, dy: setup.check(n, old["%d.x" % n] + dx, old["%d.y" % n] + dy)
    with pytest.raises(ValueError, match="right slot"):
        see(4, 0, 12)
    with pytest.raises(ValueError, match="pocket"):
        see(4, 2, 0)
    assert "200 mm away" in see(4, .3, -.2)
    see(5, .3, -.2)
    assert setup.unchecked                    # the neighbour proves nothing
    with pytest.raises(ValueError, match="don't agree"):
        see(40, 1.5, -.2)
    assert setup.unchecked
    see(40, .32, -.22)
    assert setup.ready and setup.saved["1.x"] == pytest.approx(old["1.x"] + .31, abs=.002)
    assert setup.saved["1.hole_y"] == pytest.approx(old["1.hole_y"] - .21, abs=.002)
    assert setup.saved["head1.X"] == old["head1.X"] and setup.saved["1.angle"] == 90
    again = Setup(Config(), tmp_path)
    assert again.ready and again.cfg.nozzle_offsets[1][0] == pytest.approx(-37.462, abs=.001)


def test_unchecked_survives_a_restart_and_an_edit(setup, tmp_path):
    enter_board(setup)
    assert json.loads((tmp_path / "geometry.json").read_text())["unchecked"]
    again = Setup(Config(), tmp_path)
    assert again.unchecked and not again.ready
    again.draft = 5
    again.edit("save")
    assert again.unchecked and not again.ready


def test_a_bed_that_is_further_off_needs_two_slots_that_agree(setup):
    enter_board(setup)
    old = dict(setup.saved)
    see = lambda n, dx, dy: setup.check(n, old["%d.x" % n] + dx, old["%d.y" % n] + dy)
    see(34, 1.3, -1.4)
    for wrong in ((1.3, .6), (1.9, -1.6), (3.3, -1.4)):
        with pytest.raises(ValueError):
            see(13, *wrong)
        setup.seen.pop(13, None)
        assert setup.unchecked
    see(13, 1.4, -1.7)
    assert setup.ready


def ready(setup):
    enter_board(setup)
    setup._write(setup.saved, False)
    return setup.saved


@pytest.mark.parametrize("slot", [1, 3, 4, 13, 14, 22, 30, 34, 44, 46])
def test_the_hole_comes_from_the_pickup_point_and_the_tape_standard(setup, slot):
    old = ready(setup)
    x, y = (old["%d.%s" % (slot, k)] for k in "xy")
    hx, hy = setup.point(slot, "hole")
    wide = slot in (*range(19, 23), *range(44, 48))
    assert (hx - x) % 4 == pytest.approx(2) and abs(hy - y) == pytest.approx(5.5 if wide else 3.5)
    assert (hy > y) == (old["%d.hole_y" % slot] > y) and abs(hx - old["%d.hole_x" % slot]) <= 2.2
    assert 0 <= hx - old["needle_offset.X"] <= setup.cfg.x_max
    setup.correct(slot, "pickup", x + .4, y - .3)                           # and follows it
    assert setup.point(slot, "hole") == pytest.approx((hx + .4, hy - .3))


def test_a_hole_counts_once_it_was_seen(setup, tmp_path):
    old = ready(setup)
    hx, hy = setup.point(13, "hole")
    with pytest.raises(ValueError, match="pickup point first"):
        setup.correct(13, "hole", hx + .9, hy)
    assert not setup.hole_seen(13)
    setup.correct(13, "hole", hx - .1, hy + .1)
    assert setup.hole_seen(13) and setup.point(13, "hole") == pytest.approx((hx - .1, hy + .1))
    assert setup.cfg.feeders[13].hole == pytest.approx((hx - .1, hy + .1))   # where the needle goes
    assert Setup(Config(), tmp_path).hole_seen(13) and not Setup(Config(), tmp_path).hole_seen(14)
    setup.tape = lambda slot: {"width": 12, "hole_to_part": 5.5}             # another tape: its parts sit elsewhere
    assert not setup.hole_seen(13)
    setup.tape = lambda slot: None
    setup.correct(13, "pickup", old["13.x"] + .2, old["13.y"])
    assert setup.hole_seen(13)
    setup.correct(13, "pickup", old["13.x"] + 1.5, old["13.y"])
    assert not setup.hole_seen(13)


def test_the_needle_waits_for_a_hole_that_was_seen(setup, make_rig):
    ready(setup)
    rig = make_rig(cfg=setup.cfg)
    m = rig.machine
    m.setup, rig.board.simulated = setup, False
    rig.board.firmware = m.screen_version = RELEASE
    m.arm_by_person("test")
    m.home()
    for action in (lambda: m.feed(1), lambda: m.try_tape(1, True), lambda: m.pick(1, 1), lambda: m.slot_measured(1)):
        with pytest.raises(MachineError, match="hole of slot 1 first"):
            action()
    assert not rig.world.crashes and not rig.world.pulled[1]
    m.look_at_slot(1, "hole")
    m.correct_slot(1, "hole")
    m.slot_measured(1)
    m.try_tape(1)
    assert rig.world.pulled[1] == 4 and not rig.world.crashes


def test_the_first_checked_slot_survives_a_restart(setup, tmp_path):
    enter_board(setup)
    old = dict(setup.saved)
    setup.check(34, old["34.x"] + 1.3, old["34.y"] - 1.4)
    again = Setup(Config(), tmp_path)
    assert again.unchecked and again.summary()["seen"] == {"34": [1.3, -1.4]}
    again.check(13, old["13.x"] + 1.3, old["13.y"] - 1.4)       # nothing had to be moved: it still has to be saved
    assert again.ready and again.saved["1.x"] == pytest.approx(old["1.x"] + 1.3, abs=.002)
    assert not Setup(Config(), tmp_path).seen


def test_real_machine_feeds_and_picks_like_neoden(make_rig, setup, monkeypatch):
    """The commands for one tape part, against the positions in NeoDen's code."""
    enter_board(setup)
    rig = make_rig(cfg=setup.cfg, speed=5000)
    m = rig.machine
    m.setup, rig.board.simulated = setup, False
    rig.board.firmware = m.screen_version = RELEASE
    sent, real = [], rig.board.command
    monkeypatch.setattr(rig.board, "command", lambda line, *a, **k: (sent.append(line), real(line, *a, **k))[1])
    m.arm_by_person("test")
    m.home()
    for slot in (4, 40):
        m.position.update(X=setup.saved["%d.x" % slot], Y=setup.saved["%d.y" % slot])
        with pytest.raises(MachineError, match="Setup first"):
            m.pick(slot, 1)
        m.check_setup(slot)
    assert not m.unmeasured
    m.home()
    sent.clear()
    setup.holes[30] = setup.across(30)                                       # as if seen at NeoDen's place
    m.feed(30)
    moves = [dict((w[0], float(w[1:])) for w in s.split()[1:]) for s in sent if s.startswith("G0")]
    over = next(i for i, w in enumerate(moves) if "Y" in w)
    assert moves[over]["X"] == pytest.approx(309 - 3 + 52.969, abs=.01) and moves[over]["Y"] == pytest.approx(61.775 + 2 - .775, abs=.01)
    assert moves[over + 1]["X"] == pytest.approx(moves[over]["X"] - 4.2)
    assert rig.world.tape_ready[30]
    m.pick(30, 1)
    down = [s for s in sent if " Z-" in s]
    assert m.held[1] and down and any("Z-20.0000" in s for s in down)
    with pytest.raises(MachineError, match="slot 25 isn't measured"):
        m.pick(25, 2)


def test_only_a_person_can_vouch(make_rig, setup):
    rig = make_rig()
    rig.machine.setup = setup
    app = create_app(rig.machine, "person-0123456789", "agent-0123456789")
    with TestClient(app) as web:
        ask = lambda who: web.post("/api/setup/check", json={"slot": 4}, headers={"Authorization": "Bearer " + who})
        assert ask("agent-0123456789").status_code == 403
        assert "home the machine" in ask("person-0123456789").json()["error"]


def test_looking_at_a_slot_and_correcting_only_that(make_rig, setup, monkeypatch):
    enter_board(setup)
    rig = make_rig(cfg=setup.cfg, speed=5000)
    m = rig.machine
    m.setup, rig.board.simulated = setup, False
    rig.board.firmware = m.screen_version = RELEASE
    m.arm_by_person("test")
    m.home()
    old = dict(setup.saved)
    at = lambda: (m.position["X"], m.position["Y"])
    sent, real = [], rig.board.command
    monkeypatch.setattr(rig.board, "command", lambda line, *a, **k: (sent.append(line), real(line, *a, **k))[1])
    m.look_at_slot(4)                                                        # works before setup is finished, from the stored numbers
    assert at() == pytest.approx((old["4.x"], old["4.y"]))
    m.look_at_slot(4, "hole")
    assert at() == pytest.approx((old["4.x"] + 2, old["4.y"] + 3.5))
    with pytest.raises(MachineError, match="two slots first"):
        m.correct_slot(4, "hole")
    m.look_at_slot(4)
    m.jog("x", .2)
    m.check_setup(4)
    m.look_at_slot(40)                                                       # its best guess is off by as much as slot 4 was
    assert at() == pytest.approx((old["40.x"] + .2, old["40.y"]))
    m.jog("x", -.2)
    m.look_at_slot(4)
    m.jog("x", -.2)
    m.check_setup(4)
    m.look_at_slot(40)
    m.check_setup(40)
    m.look_at_slot(30, "needle")
    hx, hy = setup.point(30, "hole")
    assert at() == pytest.approx((hx - old["needle_offset.X"], hy - old["needle_offset.Y"]))
    m.look_at_slot(30, "nozzle1")
    assert at() == pytest.approx((old["30.x"] - old["head1.X"], old["30.y"] - old["head1.Y"]))
    m.look_at_slot(30, "hole")
    m.jog("x", .3)
    m.correct_slot(30, "hole")
    changed = {k for k in old if abs(setup.saved[k] - old[k]) > 1e-6}
    assert changed == {"30.hole_x", "30.hole_y"} and setup.cfg.feeders[30].hole == pytest.approx((hx + .3, hy))
    m.shifted.add(30)                                                        # a 2 mm tape that is halfway
    m.look_at_slot(30, "hole")
    m.correct_slot(30, "hole")
    assert setup.saved["30.hole_x"] == pytest.approx(hx + .3)
    m.look_at_slot(30)
    m.jog("y", 2)
    with pytest.raises(MachineError, match="2.0 mm from the stored place"):
        m.correct_slot(30, "pickup")
    assert not [s for s in sent if "Z" in s and s.startswith("G0") and " Z0.0000" not in s] and "M800 D1" not in sent    # nothing went down
    for bad in ((99, "pickup"), (30, "elsewhere")):
        with pytest.raises(MachineError):
            m.look_at_slot(*bad)


def test_only_a_person_can_correct_a_slot(make_rig, setup):
    rig = make_rig()
    rig.machine.setup = setup
    with TestClient(create_app(rig.machine, "person-0123456789", "agent-0123456789")) as web:
        ask = lambda who: web.post("/api/setup/correct", json={"slot": 4, "what": "hole"}, headers={"Authorization": "Bearer " + who})
        assert ask("agent-0123456789").status_code == 403 and "home the machine" in ask("person-0123456789").json()["error"]
