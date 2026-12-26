"""The YY1's own touchscreen pages: what they look like, and where every live value and touch area is.

A control console: black, dark green for the main action and progress, amber when a person is needed, red only for Stop. The side menu, Stop
and Arm/Disarm are in the same place on every page. Every touch area is at least 72 px, about 11 mm. Fixed words, buttons and states are
pictures. Names and measurements are set letter by letter from pictures of each letter (font.py), so they match. Drawn with Helvetica Neue.
"""
import struct
from html import escape

import font

W, H = 1024, 600
BLACK, RAISED, LINE = "#000000", "#1a201d", "#2c3530"
WHITE, SOFT, GREEN, BRIGHT = "#f4f7f5", "#a3aea8", "#17653a", "#58c486"
RED, AMBER, WAITING = "#9c1f1f", "#f0a630", "#5a655f"
SMALLEST = 72
JOB, LOAD, MOVE, MACHINE, EMPTY, PROBLEM, STOPPED, START, SHAKE = range(40, 49)
SETUP, QUEUE, PCB = 49, 50, 51
PAGES = {"pcb": PCB, "setup": SETUP, "queue": QUEUE, "job": JOB, "load": LOAD, "move": MOVE, "machine": MACHINE, "empty": EMPTY, "problem": PROBLEM, "stopped": STOPPED, "start": START, "shake": SHAKE}
PRESSED = 20                    # the pressed look of page 40 is picture 60, and so on
ICON_FILE = 61
BIG_FILE = 18                   # large figures
MAP_AREA, MAP_LINES = (138, 90, 540, 494), 600
FONT_FILES = (19, 20, 21)       # letters for live text, two styles in each
TEXT = 0x3000                   # live text is a list of letters and places, so it needs more room
KEYS = 0x2F00                   # every tap reports its key number here
TABS = ((JOB, "Job", "job"), (LOAD, "Load", "reel"), (MOVE, "Move", "move"), (MACHINE, "Machine", "gear"))
KEY_NAMES = ["", "stop", "arm", "main", "skip", "previous", "loaded", "discard", "x-", "x+", "y-", "y+", "home", "step0", "step1", "step2",
             "vacuum1", "vacuum2", "pump", "up1", "down1", "left1", "right1", "up2", "down2", "left2", "right2", "retry", "stop_job", "agent"] \
    + ["tab_%s" % t[1].lower() for t in TABS] + ["all_off", "tab_shake", "shake", "shake_end"]
ADJUST = ("-10", "-1", "-0.1", "-0.01", "+0.01", "+0.1", "+1", "+10")
KEY_NAMES += ["tab_setup", "tab_queue", "queue_prev", "queue_next", "pick0"]
KEY_NAMES += ["set_" + k for k in (*ADJUST, "prev", "next", "save")]
KEY_NAMES += ["tab_pcb", "map", "map_prev", "map_marks", "map_next", "map_step", "map_x-", "map_x+", "map_y-", "map_y+"]
LIST_ROWS = 5
KEY_NAMES += ["pick%d" % i for i in range(1, LIST_ROWS)]
KEY = {n: i for i, n in enumerate(KEY_NAMES) if n}
ART = {
    "play": '<path d="M7 4l13 8-13 8z" fill="C" stroke="none"/>', "pause": '<path d="M8 5v14M16 5v14" stroke-width="4"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" fill="C" stroke="none"/>', "skip": '<path d="M5 5l9 7-9 7zM18 5v14"/>',
    "job": '<path d="M6 3h9l4 4v14H6zM9 11h7M9 15h7"/>', "reel": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4"/>',
    "move": '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>', "gear": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "home": '<path d="M4 11l8-7 8 7v9H4z"/>', "check": '<path d="M4 12l6 6L20 6" stroke-width="2.6"/>', "back": '<path d="M15 5l-7 7 7 7" stroke-width="2.6"/>',
    "next": '<path d="M9 5l7 7-7 7" stroke-width="2.6"/>', "retry": '<path d="M19 12a7 7 0 1 1-2-5M19 3v5h-5"/>', "bin": '<path d="M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13"/>',
    "alert": '<path d="M12 4l9 16H3zM12 10v5M12 17.6v.4"/>',
    "up": '<path d="M5 15l7-7 7 7" stroke-width="2.6"/>', "down": '<path d="M5 9l7 7 7-7" stroke-width="2.6"/>', "power": '<path d="M12 3v8M7 6a8 8 0 1 0 10 0" stroke-width="2.4"/>',
    "ccw": '<path d="M5 5v5h5M5.5 10a7.5 7.5 0 1 1-.5 5"/>', "cw": '<path d="M19 5v5h-5M18.5 10a7.5 7.5 0 1 0 .5 5"/>',
}


def rgb(colour):
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return r >> 3 << 11 | g >> 2 << 5 | b >> 3


def rect(x, y, w, h, fill, extra=""):
    return '<rect x="%g" y="%g" width="%g" height="%g" fill="%s" %s/>' % (x, y, w, h, fill, extra)


def label(x, y, s, size=24, fill=WHITE, weight=400, anchor="start", track=0):
    return '<text x="%g" y="%g" font-size="%g" fill="%s" font-weight="%d" text-anchor="%s" letter-spacing="%g">%s</text>' % (x, y, size, fill, weight, anchor, track, escape(s))


def caption(x, y, s, fill=SOFT, anchor="start"):
    return label(x, y, s.upper(), 18, fill, 500, anchor, 1.5)


def art(name, cx, cy, size, colour=WHITE):
    return ('<g transform="translate(%g %g) scale(%g)" fill="none" stroke="%s" stroke-width="1.8" stroke-linecap="square">%s</g>'
            % (cx - size / 2, cy - size / 2, size / 24, colour, ART[name].replace('"C"', '"%s"' % colour)))


def face(w, h, text, symbol=None, fill=RAISED, ink=WHITE, size=26, outline=None):
    """A button face at 0, 0."""
    out = rect(0, 0, w, h, fill) + (rect(1.5, 1.5, w - 3, h - 3, "none", 'stroke="%s" stroke-width="3"' % outline) if outline else "")
    if not symbol:
        return out + label(w / 2, h / 2 + size * .36, text, size, ink, 500, "middle")
    if not text:
        return out + art(symbol, w / 2, h / 2, 40, ink)
    wide = len(text) * size * .52
    left = (w - wide - size * 1.7) / 2
    return out + art(symbol, left + size * .6, h / 2, size * 1.25, ink) + label(left + size * 1.7, h / 2 + size * .36, text, size, ink, 500)


def place(x, y, body):
    return '<g transform="translate(%g %g)">%s</g>' % (x, y, body)


def svg(body, w=W, h=H):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="Helvetica Neue, Helvetica, Arial, sans-serif">%s</svg>'
            % (w, h, w, h, body)).encode()


class Design:
    """Shared addresses, icon pictures and letter styles."""

    def __init__(self):
        self.live, self.icons, self.pages, self.styles = {}, [], [], {}

    def address(self, name, kind, words, **more):
        if name not in self.live:
            first = TEXT if kind == "text" else 0x2000
            at = max([first] + [v["address"] + v["words"] for v in self.live.values() if (v["kind"] == "text") == (kind == "text")])
            self.live[name] = dict(kind=kind, address=at + at % 2, words=words, **more)
        return self.live[name]["address"]

    def style(self, size, colour):
        """Which file holds these letters, and the number of its first one."""
        if (size, colour) not in self.styles:
            files = (BIG_FILE,) if size in font.BIG else FONT_FILES
            for file in files:
                mates = [k for k, v in self.styles.items() if v[0] == file]
                if len(mates) < 2:
                    self.styles[size, colour] = file, sum(len(font.CHARS[k[0]]) for k in mates)
                    break
            else:
                raise ValueError("too many text styles")
        return self.styles[size, colour]


class Page:
    def __init__(self, design, number, tab=None, own=True):
        """own=False: a page the main board draws without the Pi, so it has Stop but no menu and no Arm."""
        self.d, self.number, self.title = design, number, next(k for k, v in PAGES.items() if v == number)
        self.back, self.up, self.down, self.fields, self.touch, self.areas, self.previews = [], [], [], [], [], [], []
        design.pages.append(self)
        self.back.append(rect(0, 0, W, H, BLACK))
        for i, (page, name, symbol) in enumerate(TABS if own else ()):
            on, y = page == (tab or number), i * 116
            look = lambda back, ink: place(0, y, rect(0, 0, 112, 116, back) + art(symbol, 56, 44, 38, ink) + label(56, 94, name, 20, ink, 500, "middle"))
            self.tap("tab_" + name.lower(), 0, y, 112, 116, page, look(GREEN if on else BLACK, WHITE if on else SOFT), look(LINE, WHITE))
        stop = rect(0, 464, 112, 136, RED) + art("stop", 56, 516, 46) + label(56, 576, "Stop", 24, WHITE, 700, "middle")
        self.tap("stop", 0, 464, 112, 136, None, stop, stop + rect(0, 464, 112, 136, "#ffffff", 'fill-opacity="0.25"'))
        self.line(112, 0, 2, H)
        if not own:
            return
        self.line(114, 72, 910, 2)
        self.states("state", 138, 16, 190, 40, [rect(0, 13, 14, 14, c) + caption(26, 27, s, c) for s, c in (
            ("Not armed", SOFT), ("Ready", BRIGHT), ("Working", BRIGHT), ("Paused", AMBER), ("Needs you", AMBER), ("Stopped", "#ff8a80"))])
        self.text("banner", 336, 21, 456, 24, WHITE, 1)
        self.switch("arm", 808, 0, 216, 72, [face(216, 72, "Arm", "power", size=28), face(216, 72, "Disarm", "power", BLACK, BRIGHT, 28, BRIGHT)])

    def line(self, x, y, w, h):
        self.back.append(rect(x, y, w, h, LINE))

    def caption(self, x, y, s):
        self.back.append(caption(x, y, s))

    def tap(self, key, x, y, w, h, page, normal, pressed, flash=True):
        if min(w, h) < SMALLEST:
            raise ValueError("%s is too small to touch" % key)
        self.up.append(normal)
        self.down.append(pressed)
        self.areas.append((x, y, w, h, key))
        self.touch.append(struct.pack(">8H", self.number, x, y, x + w, y + h, page if page else 0xFF00, self.number + PRESSED if flash else 0xFF00, 0xFE05)
                          + b"\xfe" + struct.pack(">HBH", KEYS, 0, KEY[key]) + bytes(10))

    def button(self, key, x, y, w, h, text, symbol=None, fill=RAISED, size=26, page=None):
        body = place(x, y, face(w, h, text, symbol, fill, WHITE, size))
        self.tap(key, x, y, w, h, page, body, body + rect(x, y, w, h, "#ffffff", 'fill-opacity="0.25"'))

    def switch(self, key, x, y, w, h, faces):
        """A button whose face depends on a live number. The picture is drawn over the pressed look, so only its edge would flash."""
        self.tap(key, x, y, w, h, None, rect(x, y, w, h, RAISED), rect(x, y, w, h, SOFT))
        self.states(key, x, y, w, h, faces)

    def text(self, name, x, y, w, size=24, colour=WHITE, align=0):
        file, first = self.d.style(size, colour)
        spot = dict(x=x, y=y, width=w, size=size, align=align, file=file, first=first)
        place, more, old = name, {}, self.d.live.get(name)
        if old and any(old[k] != v for k, v in spot.items()):      # the same text at another place needs its own list
            place, more = "%s@%d" % (name, self.number), {"same_as": name}
        n = min(60, int(w / (size * .36)))
        at = self.d.address(place, "text", 3 + 3 * n, length=n, **spot, **more)
        self.fields.append(struct.pack(">4H", 0x5A21, 0xFFFF, 8, at) + struct.pack(">4H", x, y, x + w, y + font.cell_height(size)) + bytes(16))
        self.previews.append(("text", name, x, y, w, size, colour, align))

    def states(self, name, x, y, w, h, faces):
        """One picture out of several, chosen by a number. A number past the end shows nothing."""
        if name not in self.d.live:
            self.d.address(name, "state", 1, first=len(self.d.icons), count=len(faces))
            self.d.icons += [(w, h, rect(0, 0, w, h, BLACK) + f) for f in faces]
        v = self.d.live[name]
        self.fields.append(struct.pack(">4H", 0x5A00, 0xFFFF, 10, v["address"]) + struct.pack(">6H", x, y, 0, v["count"] - 1, v["first"], v["first"] + v["count"] - 1)
                           + bytes([ICON_FILE, 1, 0, 0, 0, 0]) + bytes(6))
        self.previews.append(("state", name, x, y))

    def drawing(self, name, x, y, w, h, most):
        at = self.d.address(name, "blocks", 4 + 5 * most, most=most)
        self.fields.append(struct.pack(">4H", 0x5A21, 0xFFFF, 8, at) + struct.pack(">4H", x, y, x + w, y + h) + bytes(16))
        self.previews.append(("drawing", name))

    def lines(self, name, x, y, w, h, most):
        at = self.d.address(name, "lines", 4 + 5 * most, most=most)
        self.fields.append(struct.pack(">4H", 0x5A21, 0xFFFF, 8, at) + struct.pack(">4H", x, y, x + w, y + h) + bytes(16))
        self.previews.append(("lines", name))

    def picture(self, pressed=False):
        return svg("".join(self.back + (self.down if pressed else self.up)))


def design():
    d = Design()

    p = Page(d, JOB)
    for x, words, name in ((138, "Time left", "time_left"), (460, "Placed", "count"), (782, "Done at", "done_at")):
        p.caption(x, 104, words)
        p.text(name, x, 108, 290 if x < 700 else 242, 64)
    p.line(436, 74, 2, 108)
    p.line(758, 74, 2, 108)
    p.back.append(rect(138, 190, 862, 36, RAISED))
    p.drawing("progress", 138, 190, 862, 36, 50)
    p.line(114, 244, 910, 2)
    p.caption(138, 278, "Now")
    p.text("rejects", 330, 256, 290, 24, AMBER, 1)
    p.text("part", 138, 288, 482, 36)
    p.text("where", 138, 336, 482, 24, SOFT)
    p.text("step", 138, 370, 482, 24, BRIGHT)
    p.text("check", 138, 404, 482, 24, SOFT)
    p.line(640, 244, 2, 212)
    p.caption(664, 278, "Next")
    p.back.append(caption(1000, 278, "Slot", SOFT, "end"))
    for i in range(3):
        p.text("next%d" % (i + 1), 664, 294 + i * 44, 262)
        p.text("next%d_slot" % (i + 1), 936, 294 + i * 44, 64, 24, SOFT, 1)
    p.switch("main", 138, 480, 420, 100, [face(420, 100, t, s, GREEN, WHITE, 32) for t, s in (
        ("Start", "play"), ("Pause", "pause"), ("Continue", "play"), ("Arm to start", "power"), ("Home machine", "home"))])
    p.button("skip", 574, 480, 230, 100, "Skip part", "skip")
    p.button("tab_queue", 820, 480, 180, 100, "Jobs", "job", page=QUEUE)

    p = Page(d, LOAD)
    p.text("load_count", 138, 82, 480, 24, SOFT)
    p.text("slot", 132, 112, 170, 132)
    p.text("load_part", 320, 116, 420, 36)
    p.text("load_value", 320, 164, 420, 24, SOFT)
    p.text("load_kind", 320, 196, 420, 24, SOFT)
    p.text("load_turn", 320, 228, 420, 24, SOFT)
    p.states("tape", 760, 124, 240, 104, [tape(k) for k in range(4)])
    p.line(114, 270, 910, 2)
    p.caption(138, 314, "Left 1-26")
    p.caption(138, 374, "Right 27-52")
    p.drawing("slots", 290, 286, 710, 104, 52)
    for x, c, t in ((290, GREEN, "Loaded"), (440, WHITE, "This slot"), (600, WAITING, "Still to load"), (790, RAISED, "Not used")):
        p.back.append(rect(x, 406, 16, 16, c) + label(x + 26, 421, t, 20, SOFT))
    p.states("load_tip", 138, 434, 862, 36, [label(0, 26, t, 24, c) for t, c in (
        ("Match the tape picture, then close the tape clip.", WHITE), ("Everything is loaded.", BRIGHT), ("Tray: put the parts in rows, pin 1 as set in the job.", WHITE))])
    p.button("previous", 138, 480, 200, 100, "Back", "back")
    p.button("loaded", 354, 480, 646, 100, "Loaded, next slot", "check", GREEN, 32)

    p = Page(d, MOVE)
    p.text("position", 138, 84, 380, 24, SOFT, 2)
    for key, x, y, s in (("y+", 270, 124, "up"), ("x-", 146, 248, "back"), ("x+", 394, 248, "next"), ("y-", 270, 372, "down")):
        p.button(key, x, y, 116, 116, "", s)
    p.button("home", 270, 248, 116, 116, "", "home", GREEN)
    for i in range(3):
        p.tap("step%d" % i, 146 + i * 124, 508, 116, 76, None, rect(146 + i * 124, 508, 116, 76, RAISED), rect(146 + i * 124, 508, 116, 76, SOFT))
    p.states("step_size", 146, 508, 364, 76, ["".join(place(k * 124, 0, face(116, 76, t, None, GREEN if k == i else RAISED, WHITE, 24))
                                                     for k, t in enumerate(("0.1 mm", "1 mm", "10 mm"))) for i in range(3)])
    p.line(530, 72, 2, 528)
    for i, y in ((1, 72), (2, 288)):
        p.caption(552, y + 33, "Nozzle %d" % i)
        for k, (key, s) in enumerate((("up", "up"), ("down", "down"), ("left", "ccw"), ("right", "cw"))):
            p.button("%s%d" % (key, i), 552 + k * 114, y + 46, 106, 80, "", s)
        p.switch("vacuum%d" % i, 552, y + 134, 448, 72, onoff(448, 72, "Vacuum"))
    p.line(530, 286, 494, 2)
    p.line(530, 502, 494, 2)
    p.switch("pump", 552, 512, 448, 76, onoff(448, 76, "Air pump"))

    p = Page(d, MACHINE)
    for i, (t, n) in enumerate((("Web page", "address"), ("Wi-Fi", "wifi"), ("Main board", "mainboard"))):
        y = 74 + i * 72
        p.back.append(label(138, y + 45, t, 24, SOFT))
        p.text(n, 400, y + 22, 600, 24, WHITE, 1)
        p.line(114, y + 72, 910, 2)
    p.back.append(label(138, 344, "AI agent control", 28, WHITE, 500))
    p.back.append(label(138, 380, "An agent can work only while the YY1 is armed.", 22, SOFT) + label(138, 410, "It can never arm it.", 22, SOFT))
    p.switch("agent", 714, 314, 286, 100, onoff(286, 100, "Agent"))
    p.line(114, 440, 910, 2)
    p.button("home", 138, 480, 158, 100, "Home", "home", GREEN)
    p.button("tab_setup", 308, 480, 140, 100, "Setup", page=SETUP)
    p.button("tab_queue", 460, 480, 138, 100, "Jobs", page=QUEUE)
    p.button("tab_pcb", 610, 480, 172, 100, "PCB map", page=PCB)
    p.button("tab_shake", 794, 480, 206, 100, "Calibrate", "next", page=SHAKE)

    p = Page(d, EMPTY, JOB)
    p.back.append(label(138, 168, "No job selected", 52, WHITE, 500) + label(138, 222, "Choose a saved one, or send a new file from your phone or computer:", 26, SOFT))
    p.text("address", 138, 246, 862, 36)
    p.button("tab_queue", 138, 352, 862, 112, "Choose a saved job", "job", GREEN, 32, page=QUEUE)
    p.button("home", 138, 480, 862, 100, "Home machine", "home", RAISED, 28)

    p = Page(d, PROBLEM, JOB)
    p.states("problem", 138, 84, 862, 60, [label(0, 44, t, 42, AMBER, 500) for t in (
        "The part wasn't picked up", "The camera isn't sure", "A slot is empty", "Check the nozzle", "The job is paused", "A board mark is missing", "Check the last part")])
    p.text("part", 138, 150, 862, 36)
    p.text("detail1", 138, 198, 862, 24, SOFT)
    p.text("detail2", 138, 230, 862, 24, SOFT)
    p.line(114, 270, 910, 2)
    for x, words, name, colour in ((138, "Expected", "expected", WHITE), (438, "Measured", "measured", AMBER), (738, "Nozzle", "holding", WHITE)):
        p.caption(x, 304, words)
        p.text(name, x, 312, 284 if x < 700 else 262, 36, colour)
    p.switch("retry", 138, 372, 862, 100, [face(862, 100, t, s, GREEN, WHITE, 32) for t, s in (
        ("Try again", "retry"), ("Look again", "retry"), ("Continue", "play"), ("Arm first", "power"), ("Home first", "home"), ("Retry save", "retry"))])
    p.switch("discard", 138, 484, 278, 96, [label(139, 57, "Nothing held", 26, SOFT, 400, "middle"), face(278, 96, "Throw away", "bin"), face(278, 96, "Put in tray", "back")])
    p.button("skip", 430, 484, 278, 96, "Skip part", "skip")
    p.button("stop_job", 722, 484, 278, 96, "End job")

    p = Page(d, STOPPED, JOB)
    p.back.append(label(138, 160, "The YY1 has stopped", 52, WHITE, 500))
    p.text("reason", 138, 182, 862, 24, SOFT)
    p.line(114, 232, 910, 2)
    for i, t in enumerate(("1.  Clear the bed.", "2.  Tap Arm, top right.", "3.  Home the machine.")):
        p.back.append(label(138, 284 + i * 44, t, 30))
    p.back.append(label(138, 440, "The motors may still be powered, and a part may still be on the nozzle.", 24, AMBER))
    p.button("home", 138, 480, 862, 100, "Home machine", "home", GREEN, 32)

    p = Page(d, START, own=False)
    p.back.append(art("gear", 56, 60, 44, SOFT) + label(138, 48, "NeoDen YY1", 28, SOFT, 500))
    p.text("boot_time", 860, 22, 140, 24, WHITE, 1)
    p.line(114, 72, 910, 2)
    lamp = [rect(0, 0, 14, 14, c) for c in (SOFT, BRIGHT, AMBER)]
    p.states("lamp_headline", 138, 116, 14, 14, lamp)
    p.text("boot_headline", 168, 98, 832, 36)
    p.text("boot_advice", 138, 154, 862, 24, SOFT)
    p.line(114, 204, 910, 2)
    for i, (words, name) in enumerate((("Main board", "board"), ("Feeder needle", "needle"), ("Part on a nozzle", "part"),
                                       ("Up-camera", "camera"), ("Controller", "controller"))):
        y = 206 + i * 46
        p.back.append(label(138, y + 32, words, 24, SOFT))
        p.states("lamp_" + name, 460, y + 16, 14, 14, lamp)
        p.text("boot_" + name, 488, y + 9, 512)
        p.line(114, y + 46, 910, 1)
    p.text("boot_version", 138, 444, 862, 24, SOFT)
    p.button("all_off", 138, 484, 862, 96, "Switch motors, pump and vacuum off", "power", RAISED, 28)

    p = Page(d, SHAKE, MACHINE)             # last, so that everything above keeps its address
    p.back.append(label(138, 138, "Movement calibration", 44, WHITE, 500))
    p.back.append(label(138, 184, "Hard strokes in 8 directions to film in one go, about 2 minutes.", 24, SOFT))
    p.line(114, 214, 910, 2)
    for i, t in enumerate(("1.  Film a sharp mark on the head in slow motion, close up.", "2.  Keep the phone off the YY1 and its table.",
                           "3.  Clear the bed, close the lid and tap Arm.")):
        p.back.append(label(138, 262 + i * 44, t, 28))
    p.line(114, 380, 910, 2)
    p.text("shake_text", 138, 402, 862, 36)
    p.button("shake", 138, 484, 570, 96, "Start calibration", "play", GREEN, 32)
    p.button("shake_end", 722, 484, 278, 96, "End")
    p = Page(d, SETUP, MACHINE)
    p.caption(138, 115, "Setup  /  Enter measured values in mm unless marked")
    p.text("setup_name", 138, 142, 862, 36)
    p.text("setup_value", 138, 193, 862, 36)
    p.text("setup_help", 138, 242, 862, 24, SOFT)
    for i, key in enumerate(ADJUST):
        p.button("set_" + key, 138 + i * 108, 304, 100, 104, key, size=23)
    p.button("set_prev", 138, 480, 190, 96, "Back")
    p.button("set_next", 342, 480, 210, 96, "Next field")
    p.button("set_save", 566, 480, 434, 96, "Save and advance", "check", GREEN)
    p = Page(d, QUEUE, JOB)
    for i in range(LIST_ROWS):
        y = 74 + i * 78
        p.tap("pick%d" % i, 114, y, 910, 78, None, "", rect(114, y, 910, 78, RAISED))
        p.states("chosen%d" % i, 114, y, 10, 76, [rect(0, 0, 10, 76, c) for c in (BLACK, BRIGHT)])
        p.text("pick%d_name" % i, 146, y + 16, 540, 36)
        p.text("pick%d_info" % i, 700, y + 25, 300, 24, SOFT, 1)
        p.line(114, y + 76, 910, 2)
    p.button("queue_prev", 138, 484, 190, 96, "Previous", "back")
    p.button("queue_next", 342, 484, 190, 96, "Next", "next")
    p.back.append(label(560, 524, "Tap a job to choose it. Nothing moves.", 24, SOFT))
    p.text("queue_page", 560, 540, 440, 24, SOFT)
    p = Page(d, PCB, MACHINE)
    x, y, w, h = MAP_AREA
    p.tap("map", x - 12, y - 8, w + 24, h + 16, None, "", "", flash=False)      # a flash would wipe the live lines
    p.lines("map_lines", x - 12, y - 8, w + 24, h + 16, MAP_LINES)
    p.lines("map_pick", x - 12, y - 8, w + 24, h + 16, 12)
    p.line(690, 74, 2, 526)
    p.text("map_part", 708, 84, 292, 36)
    p.text("map_value", 708, 128, 292, 24, SOFT)
    p.text("map_where", 708, 158, 292, 24, SOFT)
    p.button("map_prev", 708, 196, 92, 84, "", "back")
    p.switch("map_marks", 808, 196, 92, 84, [face(92, 84, "Marks", None, GREEN if on else RAISED, WHITE, 24) for on in (0, 1)])
    p.button("map_next", 908, 196, 92, 84, "", "next")
    p.line(692, 292, 332, 2)
    for key, x, y, s in (("map_y+", 808, 304, "up"), ("map_x-", 708, 400, "back"), ("map_x+", 908, 400, "next"), ("map_y-", 808, 496, "down")):
        p.button(key, x, y, 92, 88, "", s)
    p.switch("map_step", 808, 400, 92, 88, [face(92, 88, t, None, GREEN, WHITE, 22) for t in ("0.1 mm", "1 mm")])
    return d


def onoff(w, h, text):
    """The words on and off are shown, so colour isn't the only sign."""
    return [face(w, h, "%s %s" % (text, "on" if on else "off"), None, GREEN if on else RAISED) for on in (0, 1)]


def tape(turn):
    """A strip of tape with holes on the left, and a part turned by quarter turns."""
    out = rect(0, 8, 240, 88, LINE) + "".join('<circle cx="%d" cy="24" r="6" fill="%s"/>' % (20 + i * 40, BLACK) for i in range(6))
    for x in (60, 140):
        out += rect(x - 4, 40, 48, 48, BLACK) + '<g transform="rotate(%d %d 64)">' % (turn * 90, x + 20) + rect(x + 6, 48, 28, 32, SOFT) + '<circle cx="%d" cy="54" r="3.5" fill="%s"/></g>' % (x + 12, BLACK)
    return out + art("next", 218, 64, 24, WHITE)
