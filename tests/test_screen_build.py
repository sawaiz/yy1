"""The screen builder must write DWIN's formats exactly. Needs no hardware and none of NeoDen's files."""
import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools" / "screens"))
import build  # noqa: E402
import design  # noqa: E402
import icl  # noqa: E402


def picture():
    seg = lambda m, body: b"\xff" + bytes([m]) + struct.pack(">H", len(body) + 2) + body
    return (b"\xff\xd8" + seg(0xE0, bytes(14)) + seg(0xDB, bytes(65)) * 2 + seg(0xC0, bytes(15)) + seg(0xC4, bytes(29)) * 4
            + seg(0xDA, bytes([3, 1, 0, 2, 0x11, 3, 0x11, 0, 63, 0])) + b"picture data!" + b"\xff\xd9")


def stock():
    touch = b"".join(struct.pack(">HHHHHHHH", p, 1, 2, 3, 4, 0xFF00, 0xFF00, 0xFE05) + b"\xfe\x11\x40" + bytes(13) for p in (2, 14, 101)) + b"\xff\xff"
    fields = bytearray(b"\x14DGUS_2".ljust(16, b"\0") + b"\0\0\x40\0" * 4092)
    return touch.ljust(0x40000, b"\0"), bytes(fields).ljust(0x4000, b"\0") + bytes(0x3C000)


def test_library_can_be_unpacked_again():
    lib = build.library({40: picture(), 42: picture()})
    assert struct.unpack_from(">I", lib, 8)[0] == len(lib) - 8
    assert struct.unpack_from("<H", lib, 6)[0] == build.crc16(lib[8:])
    got = list(icl.pictures(lib, 0))
    assert [g[:3] for g in got] == [(40, 1024, 600), (42, 1024, 600)]
    assert all(g[3] == picture() for g in got)


def test_picture_data_is_aligned():
    e = build.entry(picture())
    head, body = struct.unpack_from(">HI", e, 4)
    assert (10 + head) % 4 == 0 and body % 4 == 0 and len(e) == 10 + head + body


def test_nothing_of_neodens_changes():
    touch, fields = stock()
    screens = design.design().pages
    before, _ = build.touch_records(touch)
    after, _ = build.touch_records(build.add_touch(touch, screens))
    assert [r for r in after if r[1] not in range(40, 52)] == before
    assert len(after) == len(before) + sum(len(s.touch) for s in screens)
    new = build.add_fields(fields, screens)
    assert new[:16 + 4 * 40] == fields[:16 + 4 * 40]
    for s in screens:
        n, at = new[16 + 4 * s.number], struct.unpack_from(">I", new, 16 + 4 * s.number)[0] & 0xFFFFFF
        assert [new[at + 32 * i:at + 32 * i + 32] for i in range(n)] == s.fields


def test_used_page_is_refused():
    touch, fields = stock()
    screens = design.design().pages
    with pytest.raises(ValueError):
        build.add_touch(build.add_touch(touch, screens), screens)
    with pytest.raises(ValueError):
        build.add_fields(build.add_fields(fields, screens), screens)


def test_everything_fits_and_nothing_overlaps():
    for p in design.design().pages:
        for x, y, w, h, key in p.areas:
            assert 0 <= x and 0 <= y and x + w <= 1024 and y + h <= 600 and min(w, h) >= 72, (p.title, key)
        for i, (x, y, w, h, a) in enumerate(p.areas):
            for x2, y2, w2, h2, b in p.areas[i + 1:]:
                assert x + w <= x2 or x2 + w2 <= x or y + h <= y2 or y2 + h2 <= y, (p.title, a, b)


def test_the_main_board_has_the_same_page_map():
    assert build.header(design.design(), json.loads(build.FONT.read_text())["widths"]) == build.HEADER.read_text()


def test_every_page_has_stop_arm_and_the_menu_in_the_same_place():
    pages = [{a[4]: a[:4] for a in p.areas} for p in design.design().pages]
    assert len({p["stop"] for p in pages}) == 1
    start = [p for p in pages if "arm" not in p]             # the main board's own page: Stop and one button, nothing that needs the Pi
    assert [set(p) for p in start] == [{"stop", "all_off"}]
    pages = [p for p in pages if p not in start]
    for key in ("arm", "tab_job", "tab_load", "tab_move", "tab_machine"):
        assert len({p[key] for p in pages}) == 1, key


def test_live_addresses_do_not_overlap_and_match_the_driver():
    d = design.design()
    assert build.addresses(d) == json.loads(build.MAP.read_text())
    spans = sorted((v["address"], v["address"] + v["words"]) for v in d.live.values())
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
    assert spans[0][0] >= 0x2000 and spans[-1][1] <= 0x8000      # install and touch buffers start at 8000
    assert not any(a < design.KEYS + 0x20 and b > design.KEYS for a, b in spans)


def test_records_have_the_size_the_display_expects():
    for p in design.design().pages:
        assert all(len(f) == 32 for f in p.fields)
        assert all(len(t) == 32 for t in p.touch)


def test_pcb_navigation():
    from yy1.touchscreen import Touchscreen
    display = Touchscreen(None)
    pages = {p.number: p for p in design.design().pages}
    for source, key, destination in [(design.MACHINE, "tab_pcb", design.PCB), (design.PCB, "tab_job", design.JOB)]:
        page = pages[source]
        i = next(i for i, area in enumerate(page.areas) if area[-1] == key)
        touch = page.touch[i]
        assert struct.unpack_from(">H", touch, 10)[0] == destination
        address, data = struct.unpack_from(">H2x", touch, 17)[0], touch[20:22]
        assert display.event(address, data) == key and design.PAGES[display.page] == destination
    assert {a[-1] for a in pages[design.PCB].areas} == {
        "stop", "arm", "tab_job", "tab_load", "tab_move", "tab_machine"}


def test_pcb_artwork():
    from pcb_page import artwork, fixture
    path = Path(__file__).parents[1] / "examples/halo-90-0v6/screen.json"
    size = (23.9776, 28.2194)
    cfg = fixture(path, size)
    assert len(cfg["tooling_mm"]) == len(cfg["holes_mm"]) == 4
    assert cfg["marks"][0] == ("FID1", 3.5239, 11.7928)
    svg = artwork("fixture", size, "", cfg)
    assert all(svg.count(f">FID{i}<") == 1 for i in range(1, 5))
    assert "estimated" in svg and "Tab toward rear" in svg
    assert "A &amp; B" in artwork("A & B", size, "", {})
    with pytest.raises(ValueError, match="board size"):
        fixture(path, (25, 30))
    with pytest.raises(ValueError, match="outside carrier"):
        artwork("fixture", size, "", dict(cfg, holes_mm=[(-1, 1)]))
