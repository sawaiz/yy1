import struct

import pytest

from yy1 import touchscreen as t


class Display:
    """The display's memory, in bytes."""

    def __init__(self):
        self.memory, self.writes = bytearray(0x20000), 0

    def write(self, address, data):
        assert len(data) % 2 == 0
        self.memory[2 * address:2 * address + len(data)] = data
        self.writes += 1

    def read(self, address, words):
        return bytes(self.memory[2 * address:2 * (address + words)])


def letters(display, name):
    """[(letter, x, width)] as the display would draw them, from its memory alone."""
    item = t.LIVE[name]
    data = display.read(item["address"], item["words"])
    command, count = struct.unpack(">HH", data[:4])
    if not count:
        return []
    assert command == item["file"] << 8 | 7 and data[4 + 6 * count:6 + 6 * count] == b"\xff\0"
    out = []
    for i in range(count):
        x, y, icon = struct.unpack_from(">3H", data, 4 + 6 * i)
        c = t.FONT["chars"][icon - item["first"]]
        assert y == item["y"]
        out.append((c, x, t.FONT["widths"][str(item["size"])][c]))
    return out


def text_on(display, name):
    out, end, space = "", None, t.FONT["widths"][str(t.LIVE[name]["size"])][" "]
    for c, x, width in letters(display, name):
        if end is not None:
            assert x >= end and (x - end) % space == 0
            out += " " * ((x - end) // space)
        out, end = out + c, x + width
    return out


@pytest.fixture
def screen():
    now = [0.0]
    s = t.Touchscreen(Display(), clock=lambda: now[0])
    s.now = now
    s.begin()
    return s


def hold(s, seconds, every=.1):
    got = []
    for _ in range(round(seconds / every) + 1):
        got.append(s.event(t.MAP["hold_address"], b"\0\1"))
        s.now[0] += every
    return [g for g in got if g]


def test_example_fills_every_live_item(screen):
    assert set(t.example()) == {n for n, v in t.LIVE.items() if "same_as" not in v}
    assert screen.update(t.example()) > 30
    assert text_on(screen.link, "job") == "nrf9151-board.csv"
    for name, item in t.LIVE.items():
        if item["kind"] == "text":
            assert text_on(screen.link, name) == t.example()[item.get("same_as", name)]


def test_only_changes_are_sent(screen):
    screen.update(t.example())
    assert screen.update(t.example()) == 0
    assert screen.update({**t.example(), "placed": 33}) == 1


def test_long_text_stays_inside_its_field(screen):
    for name, a in t.LIVE.items():
        if a["kind"] != "text" or "same_as" in a:
            continue
        for text in ("W" * 500, "i" * 500, "i W" * 200):
            screen.update({name: text})
            got = letters(screen.link, name)
            assert got[-1][0] == "\u2026" and got[0][1] >= a["x"] and got[-1][1] + got[-1][2] <= a["x"] + a["width"]
            assert len(got) <= a["length"] and len(t.encode(name, text)) <= 2 * a["words"]


def test_text_lines_up(screen):
    for name, a in t.LIVE.items():
        if a["kind"] == "text" and "same_as" not in a:
            screen.update({name: "R1"})
            got = letters(screen.link, name)
            left, right = got[0][1] - a["x"], a["x"] + a["width"] - got[-1][1] - got[-1][2]
            assert (left, right, abs(left - right) // 2)[a["align"]] == 0


def test_letters_the_display_lacks():
    widths = t.FONT["widths"]["24"]
    assert t.readable("10 \u00b5F \u00b15% 4.7 k\u2126 \u03bcA", widths) == "10 \u00b5F \u00b15% 4.7 k\u03a9 \u00b5A"
    assert t.readable("Zo\u00eb\u2019s \u4e2d\n", widths) == "Zoe's ??"


def test_too_many_shapes_are_refused():
    with pytest.raises(ValueError):
        t.encode("slots", [(0, 0, 1, 1, 0)] * 61)


def test_buttons_are_named(screen):
    key = next(int(k) for k, v in t.MAP["keys"].items() if v == "stop")
    assert screen.event(t.MAP["key_address"], key.to_bytes(2, "big")) == "stop"
    assert screen.event(t.MAP["key_address"], b"\xff\xff") is None


def test_a_tap_does_not_arm(screen):
    assert hold(screen, .3) == []
    screen.event(t.MAP["release_address"], b"\0\1")
    screen.now[0] += 5
    assert hold(screen, .3) == []


def test_a_lost_release_does_not_arm(screen):
    hold(screen, .3)
    screen.now[0] += 10
    assert screen.event(t.MAP["hold_address"], b"\0\1") is None


def test_a_full_hold_arms_once(screen):
    assert hold(screen, 5) == ["arm"]
    screen.event(t.MAP["release_address"], b"\0\1")
    assert hold(screen, 1.5) == []


def test_another_button_cancels_the_hold(screen):
    hold(screen, 1.5)
    screen.event(t.MAP["key_address"], b"\0\1")
    assert hold(screen, 1) == []
