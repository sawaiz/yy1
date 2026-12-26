"""Drives the YY1's own touchscreen pages (tools/screens/design.py) over any link that can write the display's memory.

The link needs write(address, data) and read(address, words). It can be the main board, an ESP32 or a bench tool. Nothing here can arm the
machine: it only reports which button was tapped, and the caller decides.
"""
import json
import math
import struct
import time
import unicodedata
from pathlib import Path

MAP = json.loads(Path(__file__).with_name("touchscreen.json").read_text())
LIVE = MAP["live"]
FONT = json.loads(Path(__file__).with_name("font.json").read_text())
LETTER = {int(size): {c: i for i, c in enumerate(chars)} for size, chars in FONT["chars"].items()}
SAME = {n: [m for m, v in LIVE.items() if v.get("same_as") == n] for n in LIVE}      # one text shown at several places
ALIKE = {"\u03bc": "\u00b5", "\u2126": "\u03a9", "\u2014": "\u2013", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\t": " ", "\u00a0": " "}
STATES = ("not_armed", "ready", "working", "paused", "needs_you", "stopped")
MAIN = ("start", "pause", "continue", "arm", "home")
WHITE, SOFT, WAITING, UNUSED, ALERT = 0xFFFF, 0xB574, 0x738D, 0x39C6, 0xFACA
TOUCH = 0x16                    # the display keeps the last finger position here
MAP_AREA, MAP_COLOURS = (508, 100, 488, 484), dict(edge=SOFT, todo=WAITING, placed=WHITE, skipped=UNUSED, mark=SOFT)
ROWS = (200, 364, 792)


def readable(text, widths):
    """Text using only letters the display has. Accents are dropped and anything else becomes a question mark."""
    out = ""
    for c in "".join(ALIKE.get(c, c) for c in str(text)):
        out += c if c in widths else "".join(x for x in unicodedata.normalize("NFKD", c) if x in widths) or ("?" if "?" in widths else "")
    return out


def typeset(item, text):
    """[(letter, x)] for one line, in its place. Text that is too wide ends in an ellipsis."""
    widths = FONT["widths"][str(item["size"])]
    text = readable(text, widths)
    size = lambda s: sum(widths[c] for c in s)
    fits = lambda s: size(s) <= item["width"] and len(s) - s.count(" ") <= item["length"]
    if not fits(text):
        end = "\u2026" if "\u2026" in widths else ""
        while text and not fits(text.rstrip() + end):
            text = text[:-1]
        text = text.rstrip() + end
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
            struct.pack(">3H", x, item["y"], item["first"] + LETTER[item["size"]][c]) for c, x in letters) + b"\xff\0"
    if kind == "state":
        return struct.pack(">H", int(value) if value is not None else 0xFFFF)
    if len(value) > item["most"]:
        raise ValueError("%s takes at most %d shapes" % (name, item["most"]))
    if kind == "lines":
        return struct.pack(">HH", 10, len(value)) + b"".join(struct.pack(">5H", *v) for v in value) + b"\xff\0"
    body = struct.pack(">HH", 4, len(value)) + b"".join(struct.pack(">5H", *v) for v in value)
    return body + b"\xff\0"


class Touchscreen:
    def __init__(self, link, clock=time.monotonic):
        self.link, self.clock, self.shown, self.page = link, clock, {}, None

    def begin(self):
        """Select our picture library and clear what an earlier run left behind."""
        self.link.write(0xDE, bytes([0x5A, 0]) + MAP["library"].to_bytes(2, "big"))
        self.shown.clear()
        self.update({n: None if v["kind"] == "state" else [] if v["kind"] in ("blocks", "lines") else "" for n, v in LIVE.items()
                     if "same_as" not in v and not n.startswith(("boot_", "lamp_"))})      # the main board draws those

    def update(self, values):
        """Send only what changed. Returns how many items were sent."""
        sent = 0
        for name, value in values.items():
            for place in [name] + SAME[name]:
                data = encode(place, value)
                old = self.shown.get(place)
                if old != data:
                    if LIVE[place]["kind"] == "lines" and old and len(old) == len(data):
                        for i in range(0, len(data), 240):          # a long drawing: only the pieces that changed
                            if old[i:i + 240] != data[i:i + 240]:
                                self.link.write(LIVE[place]["address"] + i // 2, data[i:i + 240])
                    else:
                        self.link.write(LIVE[place]["address"], data)
                    self.shown[place] = data
                    sent += 1
        return sent

    def show(self, name):
        number = MAP["pages"][name]
        self.link.write(0x84, b"\x5A\x01" + number.to_bytes(2, "big"))
        self.page = name

    def event(self, address, data):
        """A message from the display. Returns the tapped button's name, or None."""
        if address != MAP["key_address"]:
            return None
        name = MAP["keys"].get(str(int.from_bytes(data[:2], "big")))
        if name and name.startswith("tab_"):
            self.page = name[4:]
        return name

    def touched(self):
        """Where the finger last was, in pixels."""
        return struct.unpack(">HH", self.link.read(TOUCH, 3)[2:6])

    def showing(self, name):
        """The number behind a state picture, as last sent. A button that switches acts on what the person saw."""
        data = self.shown.get(name)
        return int.from_bytes(data, "big") if data else None


# ---- turning machine data into shapes

def slots(loaded, needed, current=None):
    """Tape slots 1 to 26 in the upper row and 27 to 52 in the lower one."""
    left, top, w = ROWS
    out = []
    for n in range(1, 53):
        x, y = left + round((n - 1) % 26 * w / 26), top + 40 * (n > 26)
        out.append((x, y, x + 26, y + 32, ALERT if n == current else WHITE if n in loaded else WAITING if n in needed else UNUSED))
    return out


def example():
    """Made-up values that fill every page."""
    from types import SimpleNamespace as Some
    from . import boardmap
    ring = [Some(designator="D%d" % (i + 1), comment="LED", footprint="0402", feeder=4, head=1, skip=False, rotation=i * 4 - 90,
                 x=34.7 + 11 * math.sin(math.radians(i * 4)), y=32.75 - 11 * math.cos(math.radians(i * 4))) for i in range(90)]
    rest = [Some(designator=n, comment=v, footprint="0402", feeder=1, head=1, skip=False, rotation=0, x=x, y=y)
            for n, v, x, y in (("R1", "10k", 33.4, 29.65), ("R2", "10k", 36, 29.65), ("R3", "10k", 39.8, 32.75))]
    job = Some(placed=["D%d" % i for i in range(1, 31)], skipped=[], file=Some(offset=(0, 0), placements=ring + rest, marks=[]))
    spots = boardmap.spots(job, {"0402": (1.0, .5)})
    edge = boardmap.outline(spots)
    at = boardmap.view(spots, edge, MAP_AREA, False)
    now = next(s for s in spots if s.name == "D31")
    board = dict(map_lines=boardmap.lines(spots, edge, at, MAP_COLOURS, LIVE["map_lines"]["most"], False), map_pick=boardmap.picked(at, now, ALERT, MAP_AREA),
                 map_part="D31", map_value="LED", map_where="Slot 4, nozzle 1", map_marks=0, map_step=0)
    return dict(**board, setup_name="1/16   Depth from level to bare bed", setup_value="12.5", setup_help="Range 0.01 to 20.3",
                **{"pick%d_%s" % (i, k): v for i, row in enumerate((("halo-90, three resistors", "3 parts"), ("halo-90, all parts", "93 parts"), ("nrf9151-board", "49 parts"), ("", ""), ("", "")))
                   for k, v in zip(("name", "info"), row)}, chosen0=0, chosen1=1, chosen2=0, chosen3=0, chosen4=0, queue_page="Page 1 of 1",
                state=2, arm=1, banner="halo-90, all parts", time_left="11", time_unit=0, count="30 of 93 placed", done_at="Done at 14:38",
                rejects="1 thrown away", part="D31  LED", where="Slot 4, nozzle 1", step="Checking with the camera", main=1,
                job_title="halo-90, all parts", job_about="93 parts, about 17 min", mark_load=2, ready_load="4 of 4 slots", mark_check=2, ready_check="4 of 4 slots seen",
                mark_arm=1, ready_arm="Hands clear, lid closed", mark_home=0, ready_home="After arming",
                load_count="1 of 4 loaded", slot="3", load_part="100 nF", load_value="0402, 5 needed", load_kind="Tape, 2 mm for each part", load_turn="Turned 90 degrees",
                tape=1, load_tip=0, slots=slots({1}, {1, 2, 3, 4}, 3),
                position="X 120.00  Y 210.00  Z 0.00", step_size=1, vacuum1=0, vacuum2=1, pump=1,
                address="http://yy1.local", wifi="Connected", shake_text="Homes first, then counts down 10 seconds.", mainboard="Our firmware 0.10", agent=1,
                problem=1, detail1="Right size not seen often enough. The part is still held.", detail2="32 of 49 placed, about 6 min left",
                expected="12.1 x 11.1 mm", measured="8.4 x 3.0 mm", holding="2, has a part", discard=2, retry=1, reason="Stopped from the touchscreen",
                boot_time="0:42", boot_version="Firmware 0.10, last start: power", lamp_headline=0, boot_headline="Starting the controller",
                boot_advice="This usually takes a minute or two. Nothing moves until it's ready.", lamp_board=1, boot_board="Ready", lamp_needle=1, boot_needle="Up",
                lamp_part=0, boot_part="None held", lamp_camera=1, boot_camera="Heard", lamp_controller=0, boot_controller="Pi is on, starting its software")
