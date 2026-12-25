"""Drives the YY1's own touchscreen pages (tools/screens/design.py) over any link that can write the display's memory.

The link needs write(address, data) and read(address, words). It can be the main board, an ESP32 or a bench tool. Nothing here can arm the
machine: the arm button only reports that it was held long enough, and the caller decides.
"""
import json
import struct
import time
import unicodedata
from pathlib import Path

MAP = json.loads(Path(__file__).with_name("touchscreen.json").read_text())
LIVE = MAP["live"]
FONT = json.loads(Path(__file__).with_name("font.json").read_text())
LETTER = {c: i for i, c in enumerate(FONT["chars"])}
SAME = {n: [m for m, v in LIVE.items() if v.get("same_as") == n] for n in LIVE}      # one text shown at several places
ALIKE = {"\u03bc": "\u00b5", "\u2126": "\u03a9", "\u2014": "\u2013", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\t": " ", "\u00a0": " "}
STATES = ("not_armed", "ready", "working", "paused", "needs_you", "stopped")
MAIN = ("start", "pause", "continue", "arm", "home")
VERDICTS = ("looking", "good", "unsure", "bad")
GREEN, ORANGE, GREY, BLUE = 0x23C6, 0xB220, 0x8C72, 0x033A
HOLD_SECONDS, HOLD_GAP = 2.0, 0.5
SLOTS, BAR, VIEW = (724, 146, 252, 372), (164, 256, 812, 16), (370, 296)


def readable(text, widths):
    """Text using only letters the display has. Accents are dropped and anything else becomes a question mark."""
    out = ""
    for c in "".join(ALIKE.get(c, c) for c in str(text)):
        out += c if c in widths else "".join(x for x in unicodedata.normalize("NFKD", c) if x in widths) or "?"
    return out


def typeset(item, text):
    """[(letter, x)] for one line, in its place. Text that is too wide ends in an ellipsis."""
    widths = FONT["widths"][str(item["size"])]
    text = readable(text, widths)
    size = lambda s: sum(widths[c] for c in s)
    fits = lambda s: size(s) <= item["width"] and len(s) - s.count(" ") <= item["length"]
    if not fits(text):
        while text and not fits(text.rstrip() + "\u2026"):
            text = text[:-1]
        text = text.rstrip() + "\u2026"
    x = item["x"] + (0, item["width"] - size(text), (item["width"] - size(text)) // 2)[item["align"]]
    out = []
    for c in text:
        if c != " ":
            out.append((c, x))
        x += widths[c]
    return out


def encode(name, value):
    """The bytes for one live item, or an error if the display has no such item or it doesn't fit."""
    item = LIVE[name]
    kind = item["kind"]
    if kind == "text":
        letters = typeset(item, value)
        return struct.pack(">HH", item["file"] << 8 | 7, len(letters)) + b"".join(
            struct.pack(">3H", x, item["y"], item["first"] + LETTER[c]) for c, x in letters) + b"\xff\0"
    if kind == "state":
        return struct.pack(">H", int(value) if value is not None else 0xFFFF)
    if kind == "number":
        return struct.pack(">h", max(0, min(999, int(value))))
    if len(value) > item["most"]:
        raise ValueError("%s takes at most %d shapes" % (name, item["most"]))
    body = struct.pack(">HH", 3 if kind == "frames" else 4, len(value)) + b"".join(struct.pack(">5H", *v) for v in value)
    return body + b"\xff\0"


class Touchscreen:
    def __init__(self, link, clock=time.monotonic):
        self.link, self.clock, self.shown, self.page = link, clock, {}, None
        self.held = self.last = None

    def begin(self):
        """Select our picture library and clear what an earlier run left behind."""
        self.link.write(0xDE, bytes([0x5A, 0]) + MAP["library"].to_bytes(2, "big"))
        self.link.write(MAP["hold_address"], b"\0\1\0\0")
        self.link.write(MAP["release_address"], b"\0\1\0\0")
        self.shown.clear()
        self.update({n: None if v["kind"] == "state" else [] if v["kind"] in ("blocks", "frames") else 0 if v["kind"] == "number" else "" for n, v in LIVE.items() if "same_as" not in v})

    def update(self, values):
        """Send only what changed. Returns how many items were sent."""
        sent = 0
        for name, value in values.items():
            for place in [name] + SAME[name]:
                data = encode(place, value)
                if self.shown.get(place) != data:
                    self.link.write(LIVE[place]["address"], data)
                    self.shown[place] = data
                    sent += 1
        return sent

    def show(self, name):
        number = MAP["pages"][name]
        self.link.write(0x84, b"\x5A\x01" + number.to_bytes(2, "big"))
        self.page = name

    def event(self, address, data):
        """A message from the display. Returns the button's name, "arm" once the hold is long enough, or None."""
        if address == MAP["key_address"]:
            self.held = None
            name = MAP["keys"].get(str(int.from_bytes(data[:2], "big")))
            if name and name.startswith("tab_"):
                self.page = name[4:]
            return name
        now = self.clock()
        if address == MAP["hold_address"]:
            if self.held is None or now - self.last > HOLD_GAP:
                self.held = now
            self.last = now
            if self.held is not False and now - self.held >= HOLD_SECONDS:
                self.held = False          # once for each hold
                return "arm"
        elif address == MAP["release_address"]:
            self.held = None
        return None

    def hold_bar(self):
        """How much of the hold is done, for the bar under the button."""
        done = 1 if self.held is False else 0 if self.held is None else min(1, (self.last - self.held) / HOLD_SECONDS)
        self.update({"hold": [(260, 476, 260 + round(504 * done), 484, BLUE)] if done else []})


# ---- turning machine data into shapes

def progress(done, total):
    x, y, w, h = BAR
    return [(x, y, x + round(w * done / total), y + h, GREEN)] if total and done else []


def slots(loaded, needed, current=None):
    """Tape slots 1 to 26 up the left side and 27 to 52 up the right."""
    left, top, w, h = SLOTS
    out = []
    for n in range(1, 53):
        x, row = left if n <= 26 else left + w - 72, (n - 1) % 26
        y = round(top + h - (row + 1) * h / 26)
        colour = ORANGE if n == current else GREEN if n in loaded else GREY if n in needed else 0xE73C
        out.append((x, y + 1, x + 72, y + 12, colour))
    return out


def outline(expected, measured=None, offset=(0, 0)):
    """The expected size as a grey frame and the measured part over it. Turning isn't drawn, it's shown as a number."""
    k = min(360 / max(expected[0], .1), 300 / max(expected[1], .1), 60) * .7
    box = lambda size, at, c: (round(VIEW[0] + at[0] * k - size[0] * k / 2), round(VIEW[1] - at[1] * k - size[1] * k / 2),
                               round(VIEW[0] + at[0] * k + size[0] * k / 2), round(VIEW[1] - at[1] * k + size[1] * k / 2), c)
    clip = lambda b: (max(151, b[0]), max(107, b[1]), min(589, b[2]), min(485, b[3]), b[4])
    return [clip(box(expected, (0, 0), GREY))] + ([clip(box(measured, offset, 0xFEA0))] if measured else [])


def example():
    """Made-up values that fill every page."""
    return dict(state=2, job="nrf9151-board.csv", placed=32, total=49, left="About 6 min left", rejects="1 rejected", part="U1  nRF9151", where="Slot 53, nozzle 2",
                step="Checking with the camera", main=1, progress=progress(32, 49), next1="C14  100 nF", next2="C15  100 nF", next3="R7  10 k",
                slot=14, load_count="3 of 7", tape=1, load_part="100 nF  0402", load_value="GRM155R71C104KA88D", load_kind="Tape, 2 mm for each part", load_turn="90 degrees",
                load_tip=0, slots=slots({1, 2, 3, 5, 9, 27, 28, 30}, {14, 15, 31, 40}, 14),
                verdict=1, seen_part="U1", expected="12.1 x 11.1 mm", measured="12.1 x 11.0 mm", offset="+0.25, +0.17", turned="+4.0 deg", vacuum="Part held",
                look_note1="Three looks agree.", look_note2="",
                outline=outline((12.1, 11.1), (12.1, 11.0), (.25, .17)),
                position="X 120.00  Y 210.00  Z 0.00", step_size=1, vacuum1=0, vacuum2=1, pump=1,
                address="http://yy1.local", wifi="Connected", mainboard="Our firmware 0.3", agent="Watching", agent_on=1, hold=[(260, 476, 510, 484, BLUE)],
                problem=1, detail1="U1  nRF9151", detail2="Three looks disagreed by 0.4 mm.", detail3="Slot 53, nozzle 2", reason="Stopped from the touchscreen")
