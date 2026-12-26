"""The PCB map: what it draws, what a tap means, and where the camera goes."""
import math
import struct
from pathlib import Path

import pytest
from conftest import EXAMPLE, wait_for
from test_panel import ui  # noqa: F401

from yy1 import boardmap, touchscreen as t
from yy1.jobfile import parse
from yy1.jobs import JobRunner
from yy1.kicad import Library
from yy1.loading import Loading
from yy1.machine import MachineError
from yy1.marks import on_board

HALO = Path(__file__).parents[1] / "examples" / "halo-90-0v6"


def halo(cfg, name="kicad-positions.csv"):
    text = (HALO / name).read_text()
    library, loading = Library(cfg), Loading(cfg)
    groups = [{**g, "slot": 4 + i, "mode": 0, "height": .5} for i, g in enumerate(library.draft(text, loading)["groups"])]
    return library.build(text, groups, loading=loading)


@pytest.mark.parametrize("name,parts", [("kicad-positions.csv", 98), ("first-three.csv", 3)])
def test_a_known_board_gets_its_edge_and_others_do_not(make_rig, name, parts):
    rig = make_rig()
    job = JobRunner(rig.machine).load("halo", halo(rig.cfg, name))
    items = boardmap.spots(job, rig.cfg.footprints)
    assert sum(s.state != "mark" for s in items) == parts and items[-1].state == "mark"
    edge = boardmap.outline(items)
    from_centre = lambda line: [math.dist(p, (34.7, 32.75)) for p in line]
    assert sum(11.98 < min(from_centre(line)) and max(from_centre(line)) < 12.02 for line in edge) == 2          # the ring, in two arcs
    assert boardmap.outline([s._replace(x=s.x * 1.1) for s in items]) == []
    other = JobRunner(rig.machine).load("demo", EXAMPLE)
    assert boardmap.outline(boardmap.spots(other, rig.cfg.footprints)) == []


def test_lines_stay_on_the_page_and_within_the_displays_limit():
    x, y, w, h = t.MAP_AREA
    values = t.example()
    most = t.LIVE["map_lines"]["most"]
    assert 400 < len(values["map_lines"]) <= most and len(values["map_pick"]) <= t.LIVE["map_pick"]["most"]
    for _, *ends in values["map_lines"] + values["map_pick"]:
        assert all(x - 2 <= v <= x + w + 2 for v in ends[::2]) and all(y - 2 <= v <= y + h + 2 for v in ends[1::2])
    spot = boardmap.Spot("R", "", "", 0, 0, 0, (1, .5), "todo")
    many = [spot._replace(name="R%d" % i, x=i % 30, y=i // 30) for i in range(400)]
    at = boardmap.view(many, [], t.MAP_AREA, False)
    assert len(boardmap.lines(many, [], at, t.MAP_COLOURS, most, False)) == 408       # one stroke each, and the corners
    assert boardmap.nearest(many, at, *at(7, 3), False) == "R97"
    assert boardmap.nearest(many, at, 0, 0, False) is None


def tap(ui, x, y):
    ui.panel.screen.link.write(t.TOUCH, struct.pack(">HHHH", 0x5A02, x, y, 0))
    ui.press("map")


def test_a_tap_brings_the_camera_and_next_moves_along(ui):
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.ready()
    ui.press("tab_pcb")
    assert ui.shown("map_part") == "Tap a part"
    items, _, at = ui.panel._spots(job)
    second = items[1]
    tap(ui, *at(second.x, second.y))
    there = lambda s: math.dist((ui.machine.position["X"], ui.machine.position["Y"]),
                                [o + v for o, v in zip(ui.cfg.board_origin, on_board(ui.machine.board_fit, s.x, s.y))]) < .01
    assert wait_for(lambda: there(second) and not ui.machine._depth)
    assert ui.machine.position["Z"] == 0 and ui.shown("map_part") == second.name
    ui.press("map_next")
    assert wait_for(lambda: there(items[2]) and not ui.machine._depth)
    x = ui.machine.position["X"]
    ui.panel.step = 2                             # 10 mm chosen on the Move page must not matter here
    ui.press("map_x+")
    assert wait_for(lambda: abs(ui.machine.position["X"] - x - .1) < 1e-6)
    ui.press("map_step")
    ui.press("map_x-")
    assert wait_for(lambda: abs(ui.machine.position["X"] - x + .9) < 1e-6)
    assert boardmap.nearest(items, at, 990, 100, False) is None
    before = dict(ui.machine.position)
    tap(ui, 990, 100)
    assert "No part there" in ui.shown("banner") and ui.machine.position == before


def test_nothing_moves_unarmed_or_during_a_job(ui):
    job = ui.jobs.load("demo.csv", EXAMPLE)
    ui.press("tab_pcb")
    items, _, at = ui.panel._spots(job)
    before = dict(ui.machine.position)
    tap(ui, *at(items[0].x, items[0].y))
    assert wait_for(lambda: "rmed" in ui.shown("banner")) and ui.machine.position == before
    ui.ready()
    ui.machine.job_owner = object()
    tap(ui, *at(items[1].x, items[1].y))
    assert ui.shown("map_part") == items[1].name and "Pause" in ui.shown("banner") and ui.panel.tasks.empty()
    ui.machine.job_owner = None


def test_the_map_is_only_sent_while_it_is_seen(ui):
    ui.jobs.load("demo.csv", EXAMPLE)
    ui.press("tab_load")
    assert "map_lines" not in ui.panel.values()
    ui.press("tab_pcb")
    assert ui.panel.values()["map_lines"]


def test_only_changed_pieces_of_a_long_drawing_are_sent():
    from test_touchscreen import Display
    s = t.Touchscreen(Display())
    rows = [(1, 138, 90, 200, 100 + i) for i in range(300)]
    s.update({"map_lines": rows})
    before = s.link.writes
    s.update({"map_lines": [(2, *rows[0][1:])] + rows[1:]})
    assert s.link.writes == before + 1
    at = t.LIVE["map_lines"]["address"]
    assert s.link.read(at, 7) == struct.pack(">7H", 10, 300, 2, 138, 90, 200, 100)


def test_marks_are_found_once_and_again_after_homing(make_rig):
    rig = make_rig(speed=2000, caps=("stop", "watchdog", "downcam"), stock_camera=True).ready()
    m, looks = rig.machine, []
    find = m._find_mark
    m._find_mark = lambda *a: looks.append(a) or find(*a)
    rig.world.board_error, marks = (.6, -.4), [(10, 10), (60, 10), (60, 50)]
    rig.world.marks = marks
    m.look_at_board(marks, 30, 30)
    assert len(looks) == 3
    ox, oy = rig.cfg.board_origin
    assert math.dist((m.position["X"], m.position["Y"]), (ox + 30.6, oy + 29.6)) < .05
    m.look_at_board(marks, 20, 20)
    assert len(looks) == 3
    m.home()
    m.look_at_board(marks, 20, 20)
    assert len(looks) == 6
    m.disarm()                                    # someone may have moved the board
    assert m.board_marks is None


def test_placed_parts_are_filled_and_only_they_change():
    todo = boardmap.Spot("R1", "", "", 0, 0, 30, (2, 1), "todo")
    draw = lambda items: boardmap.lines(items, [], boardmap.view(items, [], t.MAP_AREA, False), t.MAP_COLOURS, 100, False)
    before, after = draw([todo, todo._replace(name="R2", x=5)]), draw([todo, todo._replace(name="R2", x=5, state="placed")])
    assert len(before) == len(after) and sum(a != b for a, b in zip(before, after)) == len({*after} - {*before}) == 4 + 12
    assert before[:8] == after[:8] and all(line[0] == t.MAP_COLOURS["edge"] for line in before[:8])       # open corners: the edge isn't known


KICAD = """(kicad_pcb (version 20240108) (general (thickness 1.6))
 (footprint "R" (layer "F.Cu") (at 105 95) (property "Reference" "R1" (at 0 0)))
 (footprint "R" (layer "F.Cu") (at 115 95) (property "Reference" "C1" (at 0 0)))
 (footprint "R" (layer "F.Cu") (at 105 80) (property "Reference" "U1" (at 0 0)))
 (footprint "R" (layer "B.Cu") (at 1 1) (property "Reference" "J9" (at 0 0)))
 (gr_rect (start 100 100) (end 120 70) (layer "Edge.Cuts")) (gr_line (start 0 0) (end 9 9) (layer "F.SilkS")))"""


def test_a_sent_board_file_draws_the_edge_and_is_kept(tmp_path, monkeypatch):
    from yy1.outline import read
    monkeypatch.setattr(boardmap, "BOARDS", [])
    board = read(KICAD)
    assert set(board["parts"]) == {"R1", "C1", "U1"} and len(board["lines"]) == 1
    boardmap.add(board, tmp_path)
    boardmap.add(board, tmp_path)
    assert len(boardmap.BOARDS) == 1
    boardmap.BOARDS.clear()
    (tmp_path / "bad.json").write_text("{")
    boardmap.remember(tmp_path)
    items = [boardmap.Spot(n, "", "", x + 3, y + 4, 0, (1, 1), "todo") for n, x, y in (("R1", 5, 5), ("C1", 15, 5), ("U1", 5, 20))]
    (edge,) = boardmap.outline(items)
    assert edge[0] == pytest.approx((3, 4), abs=.01) and edge[2] == pytest.approx((23, 34), abs=.01)
    for text in ("", "hello", "(kicad_pcb)", "(kicad_pcb (gr_curve (layer Edge.Cuts)))"):
        with pytest.raises(ValueError):
            read(text)


def test_unknown_part(make_rig):
    rig = make_rig().ready()
    jobs = JobRunner(rig.machine)
    job = jobs.load("demo", EXAMPLE)
    with pytest.raises(MachineError, match="no part X9"):
        jobs.look_at(job.id, "X9")
