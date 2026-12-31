"""The YY1's own touchscreen pages: what they look like, and where every live value and touch area is.

Night poster: black pages and large thin figures, after the 1976 NASA Graphics Standards Manual (its layout and type, not its logo). The
job's own board, drawn in lines, is the picture. White is the next step, red is for Stop and for what needs a person, and every state also has
its own shape or word. The three menus, Arm/Disarm and Stop are in the same place on every page. Every touch area is at least 72 px, about
11 mm. Fixed words, buttons and states are pictures. Names and measurements are set letter by letter from pictures of each letter (font.py).
"""
import struct
from html import escape

import font

W, H = 1024, 600
BLACK, RAISED, LINE = "#000000", "#24221f", "#3a3833"
WHITE, SOFT, WAITING = "#ffffff", "#b5afa2", "#77726a"
RED, ALERT = "#d3222d", "#ff5a50"         # a button, and words or marks on black, which need a lighter red
SMALLEST, HEAD = 72, 84
JOB, LOAD, MOVE, MACHINE, EMPTY, PROBLEM, STOPPED, START, SHAKE = range(40, 49)
SETUP, QUEUE, PCB, READY = 49, 50, 51, 52
PAGES = {"pcb": PCB, "setup": SETUP, "queue": QUEUE, "job": JOB, "load": LOAD, "move": MOVE, "machine": MACHINE, "empty": EMPTY, "problem": PROBLEM, "stopped": STOPPED, "start": START, "shake": SHAKE, "ready": READY}
PRESSED = 20                    # the pressed look of page 40 is picture 60, and so on
ICON_FILE = 61
BIG_FILE = 18                   # large figures
MAP_AREA, MAP_LINES = (508, 100, 488, 484), 800       # the board, in the same place on every page that shows it
FONT_FILES = (19, 20, 21)       # letters for live text, two styles in each
TEXT = 0x3000                   # live text is a list of letters and places, so it needs more room
KEYS = 0x2F00                   # every tap reports its key number here
TABS = ((JOB, "Job", "tab_job"), (LOAD, "Parts", "tab_load"), (MACHINE, "Machine", "tab_machine"))
KEY_NAMES = ["", "stop", "arm", "main", "skip", "previous", "loaded", "discard", "x-", "x+", "y-", "y+", "home", "step0", "step1", "step2",
             "vacuum1", "vacuum2", "pump", "up1", "down1", "left1", "right1", "up2", "down2", "left2", "right2", "retry", "stop_job", "agent",
             "tab_job", "tab_load", "tab_move", "tab_machine", "all_off", "tab_shake", "shake", "shake_end"]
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


def art(name, cx, cy, size, colour=WHITE):
    return ('<g transform="translate(%g %g) scale(%g)" fill="none" stroke="%s" stroke-width="1.8" stroke-linecap="square">%s</g>'
            % (cx - size / 2, cy - size / 2, size / 24, colour, ART[name].replace('"C"', '"%s"' % colour)))


def face(w, h, text, symbol=None, fill=RAISED, ink=None, size=26):
    """A button face at 0, 0. Words start at the left, as on a sign, unless the button is small."""
    ink = ink or (BLACK if fill == WHITE else WHITE)
    weight = 500 if ink == WHITE else 700     # on the real display white bleeds into black letters, which left thin ones hard to read
    out = rect(0, 0, w, h, fill)
    if not text:
        return out + art(symbol, w / 2, h / 2, 40, ink)
    if w < 200:
        return out + label(w / 2, h / 2 + size * .36, text, size, ink, weight, "middle")
    return out + label(24, h / 2 + size * .36, text, size, ink, weight) + (art(symbol, w - 24 - size * .6, h / 2, size * 1.2, ink) if symbol else "")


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
            first = TEXT if kind in ("text", "lines") else 0x2000
            at = max([first] + [v["address"] + v["words"] for v in self.live.values() if (v["address"] >= TEXT) == (first == TEXT)])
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
        for i, (page, name, key) in enumerate(TABS if own else ()):
            on, x, w = page == (tab or number), (0, 116, 246)[i], (116, 130, 154)[i]
            look = lambda ink, bar: label(x + 32 if not i else x + 16, 52, name, 28, ink, 500) + (rect(x + 32 if not i else x + 16, 72, w - (48 if not i else 32), 5, WHITE) if bar else "")
            self.tap(key, x, 0, w, HEAD, page, look(WHITE if on else SOFT, on), rect(x, 0, w, HEAD, RAISED) + look(WHITE, on))
        stop = rect(824, 0, 200, HEAD, RED) + label(924, 53, "Stop", 32, WHITE, 700, "middle")
        self.tap("stop", 824, 0, 200, HEAD, None, stop, stop + rect(824, 0, 200, HEAD, "#ffffff", 'fill-opacity="0.25"'))
        self.line(0, HEAD, W, 2)
        if not own:
            return
        square = lambda c, full=True: rect(2, 10, 18, 18, c) if full else rect(3, 11, 16, 16, "none", 'stroke="%s" stroke-width="2"' % c)
        marks = {"play": '<path d="M2 9l19 10-19 10z" fill="%s"/>' % WHITE, "pause": rect(3, 9, 6, 20, WHITE) + rect(14, 9, 6, 20, WHITE)}
        self.states("state", 416, 22, 190, 40, [m + label(32, 28, s, 24, c, 500) for m, s, c in (
            (square(SOFT, False), "Not armed", SOFT), (square(WHITE), "Ready", WHITE), (marks["play"], "Working", WHITE), (marks["pause"], "Paused", WHITE),
            (square(ALERT), "Needs you", ALERT), (square(ALERT), "Stopped", ALERT))])
        self.switch("arm", 624, 0, 200, HEAD, [face(200, HEAD, "Arm", None, LINE, size=28), face(200, HEAD, "Disarm", None, WHITE, size=28)])

    def banner(self, w=448):
        self.text("banner", 32, 96, w, 24, WHITE)

    def board(self, key, page=None):
        """The job's board in lines. A flash would wipe them, so this area has none."""
        x, y, w, h = MAP_AREA
        self.tap(key, x - 12, y - 8, w + 24, h + 16, page, "", "", flash=False)
        self.lines("map_lines", x - 12, y - 8, w + 24, h + 16, MAP_LINES)
        self.lines("map_pick", x - 12, y - 8, w + 24, h + 16, 12)

    def line(self, x, y, w, h):
        self.back.append(rect(x, y, w, h, LINE))

    def words(self, x, y, s, size=24, colour=SOFT, weight=400, anchor="start"):
        self.back.append(label(x, y, s, size, colour, weight, anchor))

    def tap(self, key, x, y, w, h, page, normal, pressed, flash=True):
        if min(w, h) < SMALLEST:
            raise ValueError("%s is too small to touch" % key)
        self.up.append(normal)
        self.down.append(pressed)
        self.areas.append((x, y, w, h, key))
        self.touch.append(struct.pack(">8H", self.number, x, y, x + w, y + h, page if page else 0xFF00, self.number + PRESSED if flash else 0xFF00, 0xFE05)
                          + b"\xfe" + struct.pack(">HBH", KEYS, 0, KEY[key]) + bytes(10))

    def button(self, key, x, y, w, h, text, symbol=None, fill=RAISED, size=26, page=None):
        body = place(x, y, face(w, h, text, symbol, fill, None, size))
        self.tap(key, x, y, w, h, page, body, body + rect(x, y, w, h, BLACK if fill == WHITE else WHITE, 'fill-opacity="0.25"'))

    def switch(self, key, x, y, w, h, faces):
        """A button whose face depends on a live number. The picture is drawn over the pressed look, so only its edge would flash."""
        self.tap(key, x, y, w, h, None, rect(x, y, w, h, BLACK), rect(x, y, w, h, SOFT))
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
        """Filled rectangles."""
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
    main = [face(w, 92, t, None, WHITE, size=28) for w in (248,) for t in ("Start", "Pause", "Continue", "Arm the YY1", "Home it")]

    p = Page(d, JOB)
    p.banner()
    p.text("time_left", 26, 124, 454, 132)
    p.states("time_unit", 32, 262, 300, 36, [label(0, 28, t, 30, WHITE, 300) for t in ("minutes left", "hours left")])
    p.text("count", 32, 302, 270)
    p.text("rejects", 302, 302, 178, 24, ALERT, 1)
    p.text("done_at", 32, 332, 448, 24, SOFT)
    p.line(32, 370, 448, 1)
    p.text("part", 32, 376, 448, 36)
    p.text("where", 32, 418, 448, 24, SOFT)
    p.text("step", 32, 450, 448, 24)
    p.board("tab_pcb", PCB)
    p.switch("main", 32, 496, 248, 92, main)
    p.button("skip", 288, 496, 92, 92, "Skip", size=24)
    p.button("tab_queue", 388, 496, 92, 92, "Jobs", size=24, page=QUEUE)

    p = Page(d, READY, JOB)
    p.banner()
    p.text("job_title", 32, 136, 448, 36)
    p.text("job_about", 32, 182, 448, 24, SOFT)
    square = rect(1.5, 1.5, 21, 21, "none", 'stroke="%s" stroke-width="3"' % WAITING)
    marks = [square, rect(0, 0, 24, 24, ALERT), '<path d="M2 12l7 8L23 4" fill="none" stroke="%s" stroke-width="4"/>' % WHITE]
    for i, (name, words) in enumerate((("load", "Load"), ("arm", "Arm"), ("home", "Home"), ("check", "Check"))):
        y = 220 + i * 66
        p.line(32, y, 448, 1)
        p.states("mark_" + name, 34, y + 21, 24, 24, marks)
        p.words(76, y + 42, words, 28, WHITE, 500)
        p.text("ready_" + name, 176, y + 18, 304, 24, SOFT)
    p.board("tab_pcb", PCB)
    p.switch("main", 32, 496, 248, 92, main)
    p.button("tab_queue", 288, 496, 192, 92, "Other job", size=24, page=QUEUE)

    p = Page(d, LOAD)
    p.text("slot", 20, 92, 296, 260)
    p.text("load_count", 330, 100, 330, 24, SOFT)
    p.text("load_part", 330, 136, 330, 36)
    p.text("load_value", 330, 186, 330, 24)
    p.text("load_kind", 330, 220, 330, 24, SOFT)
    p.text("load_turn", 330, 254, 330, 24, SOFT)
    p.states("tape", 676, 104, 316, 137, [tape(k) for k in range(4)])
    for x, c, t in ((676, WHITE, "Loaded"), (840, ALERT, "This slot"), (676, WAITING, "To load"), (840, LINE, "Not used")):
        y = 278 if t in ("Loaded", "This slot") else 312
        p.back.append(rect(x, y, 16, 16, c) + label(x + 26, y + 15, t, 20, SOFT))
    p.words(32, 384, "Left, 1 to 26", 20)
    p.words(32, 424, "Right, 27 to 52", 20)
    p.drawing("slots", 200, 364, 792, 72, 52)
    p.states("load_tip", 32, 444, 960, 40, [label(0, 28, t, 23, c) for t, c in (
        ("Parts up, holes to the back. Film up at the second window, over the spool, click the arm.", WHITE), ("Everything is loaded.", WHITE),
        ("Tray: put the parts in rows, pin 1 as set in the job.", WHITE),
        ("Parts up, holes to the front. Film up at the second window, over the spool, click the arm.", WHITE))])
    p.button("previous", 32, 496, 220, 92, "Slot before", size=28)
    p.button("loaded", 264, 496, 728, 92, "It's in the slot", "next", WHITE, 32)

    p = Page(d, MACHINE)
    p.banner(960)
    for i, (key, words, page) in enumerate((("home", "Home", None), ("tab_move", "Move by hand", MOVE), ("tab_pcb", "See the board", PCB), ("tab_queue", "Jobs", QUEUE),
                                            ("tab_setup", "Setup", SETUP), ("tab_shake", "Calibrate", SHAKE))):
        p.button(key, 32 + i % 2 * 236, 140 + i // 2 * 152, 228, 144, words, None, WHITE if key == "home" else RAISED, 26, page)
    for i, (t, n) in enumerate((("Web page", "address"), ("Wi-Fi", "wifi"), ("Main board", "mainboard"))):
        y = 140 + i * 72
        p.words(520, y + 24, t, 20)
        p.text(n, 520, y + 30, 472)
        p.line(520, y + 66, 472, 1)
    p.words(520, 404, "An AI agent can work only while the YY1", 23)
    p.words(520, 434, "is armed. It can never arm it.", 23)
    p.switch("agent", 520, 468, 472, 120, onoff(472, 120, "AI agent"))

    p = Page(d, MOVE, MACHINE)
    p.banner(340)
    p.text("position", 400, 96, 592, 24, SOFT, 1)
    for key, x, y, s in (("y+", 144, 140, "up"), ("x-", 32, 252, "back"), ("x+", 256, 252, "next"), ("y-", 144, 364, "down")):
        p.button(key, x, y, 104, 104, "", s)
    p.button("home", 144, 252, 104, 104, "", "home", WHITE)
    for i in range(3):
        p.tap("step%d" % i, 32 + i * 112, 496, 104, 92, None, rect(32 + i * 112, 496, 104, 92, BLACK), rect(32 + i * 112, 496, 104, 92, SOFT))
    p.states("step_size", 32, 496, 328, 92, ["".join(place(k * 112, 0, face(104, 92, t, None, WHITE if k == i else RAISED, None, 24))
                                                    for k, t in enumerate(("0.1 mm", "1 mm", "10 mm"))) for i in range(3)])
    for i, x in ((1, 400), (2, 704)):
        p.words(x, 166, "Nozzle %d" % i, 26, WHITE, 500)
        for k, (key, s) in enumerate((("up", "up"), ("down", "down"), ("left", "ccw"), ("right", "cw"))):
            p.button("%s%d" % (key, i), x + k % 2 * 148, 184 + k // 2 * 102, 140, 94, "", s)
        p.switch("vacuum%d" % i, x, 388, 288, 92, onoff(288, 92, "Vacuum"))
    p.switch("pump", 400, 496, 592, 92, onoff(592, 92, "Air pump"))

    p = Page(d, EMPTY, JOB)
    p.banner(960)
    p.words(30, 226, "Choose a board", 84, WHITE, 300)
    p.words(32, 296, "Pick a saved job, or send a new file from your phone or computer:", 26)
    p.text("address", 32, 318, 960, 36)
    p.button("tab_queue", 32, 496, 640, 92, "Saved jobs", "next", WHITE, 32, page=QUEUE)
    p.button("home", 684, 496, 308, 92, "Home the YY1", size=28)

    p = Page(d, PROBLEM, JOB)
    p.banner(960)
    p.states("problem", 32, 130, 960, 64, [label(0, 48, t, 48, ALERT, 500) for t in (
        "The part wasn't picked up", "The camera isn't sure", "A slot is empty", "Check the nozzle", "The job is paused", "A board mark is missing", "Check the last part")])
    p.text("part", 32, 200, 960, 36)
    p.text("detail1", 32, 246, 960)
    p.text("detail2", 32, 278, 960, 24, SOFT)
    p.line(32, 312, 960, 1)
    for x, words, name in ((32, "Expected", "expected"), (356, "Measured", "measured"), (680, "Nozzle", "holding")):
        p.words(x, 338, words, 20)
        p.text(name, x, 341, 312, 36)
    p.switch("retry", 32, 396, 960, 92, [face(960, 92, t, None, WHITE, size=32) for t in ("Try again", "Look again", "Continue", "Arm the YY1", "Home it", "Try saving again")])
    p.switch("discard", 32, 496, 312, 92, [label(24, 55, "Nothing on the nozzle", 26, SOFT), face(312, 92, "Throw it away"), face(312, 92, "Put it back in the tray")])
    p.button("skip", 356, 496, 312, 92, "Skip this part")
    p.button("stop_job", 680, 496, 312, 92, "End the job")

    p = Page(d, STOPPED, JOB)
    p.banner(960)
    p.words(30, 212, "Stopped", 84, ALERT, 500)
    p.text("reason", 32, 232, 960)
    p.line(32, 276, 960, 1)
    for i, t in enumerate(("Clear the bed.", "Tap Arm at the top.", "Home the YY1.")):
        p.words(32, 322 + i * 46, str(i + 1), 32, SOFT, 300)
        p.words(76, 322 + i * 46, t, 32, WHITE)
    p.words(32, 468, "The motors may still have power, and a part may still be on the nozzle.", 24)
    p.button("home", 32, 496, 960, 92, "Home the YY1", None, WHITE, 32)

    p = Page(d, START, own=False)
    p.words(32, 53, "NeoDen YY1", 28, WHITE, 500)
    p.text("boot_time", 664, 28, 140, 24, SOFT, 1)
    lamp = [square_lamp, '<path d="M1 9l6 6L17 3" fill="none" stroke="%s" stroke-width="3"/>' % WHITE, rect(1, 1, 16, 16, ALERT)]
    p.states("lamp_headline", 32, 120, 18, 18, lamp)
    p.text("boot_headline", 68, 106, 924, 36)
    p.text("boot_advice", 32, 158, 960, 24, SOFT)
    p.line(32, 208, 960, 1)
    for i, (words, name) in enumerate((("Main board", "board"), ("Feeder needle", "needle"), ("Part on a nozzle", "part"),
                                       ("Up-camera", "camera"), ("Controller", "controller"))):
        y = 209 + i * 46
        p.words(32, y + 32, words)
        p.states("lamp_" + name, 356, y + 14, 18, 18, lamp)
        p.text("boot_" + name, 392, y + 9, 600)
        p.line(32, y + 46, 960, 1)
    p.text("boot_version", 32, 452, 960, 24, SOFT)
    p.button("all_off", 32, 496, 960, 92, "Switch motors, pump and vacuum off", size=28)

    p = Page(d, SHAKE, MACHINE)
    p.banner(960)
    p.words(31, 188, "Movement calibration", 56, WHITE, 300)
    p.words(32, 230, "Hard strokes in 8 directions to film in one go, about 2 minutes.")
    p.line(32, 252, 960, 1)
    for i, t in enumerate(("Film a sharp mark on the head in slow motion, close up.", "Keep the phone off the YY1 and its table.", "Clear the bed, close the lid and tap Arm.")):
        p.words(32, 298 + i * 46, str(i + 1), 30, SOFT, 300)
        p.words(76, 298 + i * 46, t, 30, WHITE)
    p.line(32, 414, 960, 1)
    p.text("shake_text", 32, 430, 960, 36)
    p.button("shake", 32, 496, 640, 92, "Start calibration", "next", WHITE, 32)
    p.button("shake_end", 684, 496, 308, 92, "End", size=28)

    p = Page(d, SETUP, MACHINE)
    p.banner(960)
    p.words(32, 160, "Measured values, in mm unless marked", 24)
    p.text("setup_name", 32, 180, 960, 36)
    p.text("setup_value", 32, 230, 960, 36)
    p.text("setup_help", 32, 284, 960, 24, SOFT)
    for i, key in enumerate(ADJUST):
        p.button("set_" + key, 32 + i * 121, 340, 113, 120, key, size=26)
    p.button("set_prev", 32, 496, 200, 92, "Back", size=28)
    p.button("set_next", 244, 496, 260, 92, "Next value", size=28)
    p.button("set_save", 516, 496, 476, 92, "Save and go on", "next", WHITE, 32)

    p = Page(d, QUEUE, JOB)
    p.banner(960)
    for i in range(LIST_ROWS):
        y = 130 + i * 72
        p.tap("pick%d" % i, 0, y, W, 72, None, "", rect(0, y, W, 72, RAISED))
        p.line(32, y, 960, 1)
        p.states("chosen%d" % i, 32, y + 24, 24, 24, [rect(0, 0, 24, 24, BLACK), marks[2]])
        p.text("pick%d_name" % i, 76, y + 15, 600, 36)
        p.text("pick%d_info" % i, 692, y + 23, 300, 24, SOFT, 1)
    p.button("queue_prev", 32, 496, 200, 92, "Before", "back", size=28)
    p.button("queue_next", 244, 496, 200, 92, "More", "next", size=28)
    p.words(476, 534, "Tap a job to choose it. Nothing moves.", 24)
    p.text("queue_page", 476, 550, 516, 24, SOFT)

    p = Page(d, PCB, JOB)
    p.banner()
    p.text("map_part", 32, 132, 448, 36)
    p.text("map_value", 32, 178, 448, 24, SOFT)
    p.text("map_where", 32, 210, 448, 24, SOFT)
    p.button("map_prev", 32, 248, 144, 76, "", "back")
    p.switch("map_marks", 184, 248, 144, 76, [face(144, 76, "Marks", None, WHITE if on else RAISED, None, 24) for on in (0, 1)])
    p.button("map_next", 336, 248, 144, 76, "", "next")
    for key, x, y, s in (("map_y+", 184, 340, "up"), ("map_x-", 32, 424, "back"), ("map_x+", 336, 424, "next"), ("map_y-", 184, 508, "down")):
        p.button(key, x, y, 144, 76, "", s)
    p.switch("map_step", 184, 424, 144, 76, [face(144, 76, t, None, WHITE, None, 24) for t in ("0.1 mm", "1 mm")])
    p.board("map")
    return d


square_lamp = rect(2, 2, 14, 14, "none", 'stroke="%s" stroke-width="2"' % WAITING)


def onoff(w, h, text):
    """The words on and off are shown, so colour isn't the only sign."""
    return [face(w, h, "%s %s" % (text, "on" if on else "off"), None, WHITE if on else RAISED, size=28) for on in (0, 1)]


def tape(turn):
    """A strip of tape with its holes at the top, and a part turned by quarter turns."""
    paper = "#d8ccb6"
    out = rect(0, 0, 240, 104, paper) + "".join('<circle cx="%d" cy="20" r="8" fill="%s"/>' % (20 + i * 40, BLACK) for i in range(6))
    for x in (20, 100, 180):
        out += rect(x - 4, 42, 48, 48, "#8d8371") + '<g transform="rotate(%d %d 66)">' % (turn * 90, x + 20) + rect(x + 6, 48, 28, 36, "#e6e6e6") + rect(x + 6, 55, 28, 22, "#262626") + '<circle cx="%d" cy="59" r="3" fill="%s"/></g>' % (x + 11, WHITE)
    return '<g transform="scale(1.317)">%s</g>' % out
