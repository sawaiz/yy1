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
    assert set(t.example()) == set(t.LIVE)
    assert screen.update(t.example()) > 30
    a = t.LIVE["job"]["address"]
    assert screen.link.read(a, 9) == b"nrf9151-board.csv\0"


def test_only_changes_are_sent(screen):
    screen.update(t.example())
    assert screen.update(t.example()) == 0
    assert screen.update({**t.example(), "placed": 33}) == 1


def test_long_text_stays_inside_its_field(screen):
    screen.update({"part": "X" * 500})
    a = t.LIVE["part"]
    data = screen.link.read(a["address"], a["words"])
    assert len(data.rstrip(b"\0")) == a["length"] < 2 * a["words"]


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
