"""The screen builder must write DWIN's formats exactly. Needs no hardware and none of NeoDen's files."""
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools" / "screens"))
import build  # noqa: E402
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
    screens = build.pages()
    before, _ = build.touch_records(touch)
    after, _ = build.touch_records(build.add_touch(touch, screens))
    assert [r for r in after if r[1] not in (40, 41, 42)] == before
    assert len(after) == len(before) + sum(len(s.buttons) for s in screens)
    new = build.add_fields(fields, screens)
    assert new[:16 + 4 * 40] == fields[:16 + 4 * 40]
    for s in screens:
        n, at = new[16 + 4 * s.number], struct.unpack_from(">I", new, 16 + 4 * s.number)[0] & 0xFFFFFF
        assert [new[at + 32 * i:at + 32 * i + 32] for i in range(n)] == s.fields


def test_used_page_is_refused():
    touch, fields = stock()
    screens = build.pages()
    with pytest.raises(ValueError):
        build.add_touch(build.add_touch(touch, screens), screens)
    with pytest.raises(ValueError):
        build.add_fields(build.add_fields(fields, screens), screens)


def test_everything_fits_on_the_screen():
    for s in build.pages():
        for r in s.fields + s.buttons:
            x0, y0, x1, y1 = struct.unpack_from(">HHHH", r, 14 if r[1] == 0x11 and r[0] == 0x5A else 8 if r[0] == 0x5A else 2)
            assert 0 <= x0 < x1 <= 1024 and 0 <= y0 < y1 <= 600
