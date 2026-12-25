"""The YY1's own touchscreen pages: what they look like, and where every live value and touch area is.

Layout follows Apple's Human Interface Guidelines: one purpose and one prominent button per page, large titles, grouped white cards, targets
of at least 56 px, and never colour alone. Fixed words, buttons and states are pictures. Names and measurements are set letter by letter from
pictures of each letter (font.py), so they match. Drawn with Helvetica; Apple's own San Francisco font may only be used on Apple platforms.
"""
import struct
from html import escape

from font import CHARS

W, H = 1024, 600
BG, CARD, FILL, LINE = "#f2f2f7", "#ffffff", "#e5e5ea", "#d1d1d6"
INK, DIM = "#1c1c1e", "#636366"
BLUE, GREEN, ORANGE, RED = "#0066d6", "#207a37", "#b34700", "#d70015"
TINT = {BLUE: "#dcebfb", GREEN: "#dff3e4", ORANGE: "#fdebd9", RED: "#fde3e5", DIM: "#e5e5ea"}
JOB, LOAD, CAMERA, MANUAL, MACHINE, ARM, EMPTY, PROBLEM, STOPPED = range(40, 49)
PRESSED = 20                    # the pressed look of page 40 is picture 60, and so on
ICON_FILE = 61
FONT_FILES = (19, 20, 21)        # letters for live text, two styles in each
TEXT = 0x3000                   # live text is a list of letters and places, so it needs more room
KEYS = 0x2F00                   # every tap reports its key number here
HOLD, RELEASE = 0x2F10, 0x2F12  # sent while the arm button is held, and when it is let go
TABS = ((JOB, "Job", "job"), (LOAD, "Load", "reel"), (CAMERA, "Camera", "camera"), (MANUAL, "Manual", "jog"), (MACHINE, "Machine", "sliders"))
KEY_NAMES = ["", "stop", "main", "skip", "previous", "loaded", "look", "discard", "x-", "x+", "y-", "y+", "home", "step", "vacuum1", "vacuum2",
             "up1", "down1", "up2", "down2", "left1", "right1", "left2", "right2", "pump", "arm_page", "disarm", "cancel", "retry",
             "stop_job", "agent"] + ["tab_%s" % t[1].lower() for t in TABS]
KEY = {n: i for i, n in enumerate(KEY_NAMES) if n}
ART = {"job": "M6 3h12v18H6z M9 8h6 M9 12h6 M9 16h3", "reel": "M12 3a9 9 0 1 0 .01 0 M12 9.500a2.500 2.500 0 1 0 .01 0 M12 21h9",
       "camera": "M3 7h4l2-3h6l2 3h4v13H3z M12 9.500a4 4 0 1 0 .01 0", "jog": "M12 3v18 M3 12h18 M9 6l3-3 3 3 M9 18l3 3 3-3 M6 9l-3 3 3 3 M18 9l3 3-3 3",
       "sliders": "M3 7h9 M18 7h3 M15 4.500a2.500 2.500 0 1 0 .01 0 M3 17h3 M12 17h9 M9 14.500a2.500 2.500 0 1 0 .01 0", "check": "M5 13l5 5 9-11", "cross": "M6 6l12 12 M18 6L6 18",
       "alert": "M12 5v9 M12 18.500v.5", "hand": "M8 13V5 M12 12V3 M16 13V5 M8 11l-3 2 4 8h9l2-8V8", "pause": "M9 5v14 M15 5v14", "play": "M8 5l11 7-11 7z",
       "home": "M4 11l8-7 8 7v9H4z", "up": "M6 15l6-6 6 6", "down": "M6 9l6 6 6-6", "left": "M15 6l-6 6 6 6", "right": "M9 6l6 6-6 6",
       "power": "M12 3v8 M7 6a8 8 0 1 0 10 0", "lid": "M3 19h18 M5 19v-5h14v5 M5 14L18 5", "stop": "M6 6h12v12H6z",
       "ccw": "M5 5v5h5 M5.500 10a7.500 7.500 0 1 1-.5 5", "cw": "M19 5v5h-5 M18.500 10a7.500 7.500 0 1 0 .5 5"}


def rgb(colour):
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return r >> 3 << 11 | g >> 2 << 5 | b >> 3


def rect(x, y, w, h, fill, r=16, extra=""):
    return '<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="%s" %s/>' % (x, y, w, h, r, fill, extra)


def label(x, y, s, size=22, fill=INK, bold=False, anchor="start"):
    return '<text x="%g" y="%g" font-size="%g" fill="%s" font-weight="%d" text-anchor="%s">%s</text>' % (x, y, size, fill, 700 if bold else 400, anchor, escape(s))


def art(name, x, y, size, colour, width=2):
    return ('<g transform="translate(%g %g) scale(%g)"><path d="%s" fill="none" stroke="%s" stroke-width="%g" stroke-linecap="round" stroke-linejoin="round"/></g>'
            % (x, y, size / 24, ART[name], colour, width))


def face(w, h, text, symbol=None, style="plain", colour=BLUE, size=24):
    """A button face at 0, 0: filled (the one main action), tinted, or plain grey."""
    back, ink = {"filled": (colour, "#ffffff"), "tinted": (TINT[colour], colour), "plain": (FILL, INK)}[style]
    out = rect(0, 0, w, h, back, min(16, h / 2))
    if not symbol:
        return out + label(w / 2, h / 2 + size * .36, text, size, ink, True, "middle")
    if not text:
        return out + art(symbol, (w - 32) / 2, (h - 32) / 2, 32, ink, 2.4)
    if h >= 100:
        return out + art(symbol, (w - 36) / 2, h / 2 - 40, 36, ink, 2.2) + label(w / 2, h / 2 + 30, text, size, ink, True, "middle")
    wide = len(text) * size * .56 + 38
    return out + art(symbol, (w - wide) / 2, (h - 26) / 2, 26, ink, 2.4) + label((w - wide) / 2 + 38, h / 2 + size * .36, text, size, ink, True)


def pill(w, h, text, symbol, colour):
    return rect(0, 0, w, h, TINT[colour], h / 2) + art(symbol, 14, (h - 24) / 2, 24, colour, 2.6) + label(46, h / 2 + 7.5, text, 21, colour, True)


def place(x, y, body):
    return '<g transform="translate(%g %g)">%s</g>' % (x, y, body)


def svg(body, w=W, h=H):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="Helvetica Neue, Helvetica, Arial, sans-serif">%s</svg>'
            % (w, h, w, h, body)).encode()


class Design:
    """Shared addresses and icon pictures."""

    def __init__(self):
        self.live, self.icons, self.pages, self.styles = {}, [], [], []

    def address(self, name, kind, words, **more):
        if name not in self.live:
            first = TEXT if kind == "text" else 0x2000
            at = max([first] + [v["address"] + v["words"] for v in self.live.values() if (v["kind"] == "text") == (kind == "text")])
            self.live[name] = dict(kind=kind, address=at + at % 2, words=words, **more)
        return self.live[name]["address"]


class Page:
    def __init__(self, design, number, title, tab=None, modal=False):
        self.d, self.number, self.title, self.modal = design, number, title, modal
        self.back, self.up, self.down, self.fields, self.touch, self.areas, self.previews = [], [], [], [], [], [], []
        design.pages.append(self)
        self.back.append(rect(0, 0, W, H, BG, 0))
        if modal:
            return
        self.back.append(rect(0, 0, 116, H, CARD, 0) + rect(116, 0, 1, H, LINE, 0))
        for i, (page, name, symbol) in enumerate(TABS):
            y, on = 12 + i * 116, page == (tab or number)
            look = lambda back, ink: rect(10, y, 96, 104, back, 18) + art(symbol, 40, y + 20, 36, ink, 1.9) + label(58, y + 84, name, 19, ink, on, "middle")
            self.tap("tab_" + name.lower(), 10, y, 96, 104, None, page, look(TINT[BLUE] if on else CARD, BLUE if on else DIM), look(FILL, INK))
        self.back.append(label(140, 60, title, 38, INK, True))
        self.states("state", 560, 24, 244, 48, [pill(244, 48, *s) for s in (
            ("Not armed", "power", DIM), ("Ready", "check", GREEN), ("Working", "play", BLUE), ("Paused", "pause", ORANGE), ("Needs you", "alert", ORANGE), ("Stopped", "stop", RED))], BG)
        self.button("stop", 828, 16, 172, 64, "Stop", "stop", "filled", RED)

    def card(self, x, y, w, h):
        self.back.append(rect(x, y, w, h, CARD))

    def say(self, x, y, text, size=22, colour=INK, bold=False, anchor="start"):
        self.back.append(label(x, y, text, size, colour, bold, anchor))

    def tap(self, key, x, y, w, h, _, page, normal, pressed):
        if min(w, h) < 56:
            raise ValueError("%s is too small to touch" % key)
        self.up.append(normal)
        self.down.append(pressed)
        self.areas.append((x, y, w, h, key))
        self.touch.append(struct.pack(">8H", self.number, x, y, x + w, y + h, page if page else 0xFF00, self.number + PRESSED, 0xFE05)
                          + b"\xfe" + struct.pack(">HBH", KEYS, 0, KEY[key]) + bytes(10))

    def button(self, key, x, y, w, h, text, symbol=None, style="plain", colour=BLUE, page=None, size=24):
        body = place(x, y, face(w, h, text, symbol, style, colour, size))
        shade = rect(x, y, w, h, "#000000", min(16, h / 2), 'fill-opacity="0.22"')
        self.tap(key, x, y, w, h, None, page, body, body + shade)

    def hold(self, x, y, w, h, body):
        self.up.append(body)
        self.down.append(body + rect(x, y, w, h, "#000000", 16, 'fill-opacity="0.22"'))
        self.areas.append((x, y, w, h, "hold"))
        self.touch.append(struct.pack(">8H", self.number, x, y, x + w, y + h, 0xFF00, self.number + PRESSED, 0xFE08)
                          + b"\xfe\0\0\0\0\0\0\2" + b"\xfe\1" + struct.pack(">HHH", HOLD, HOLD, 2) + b"\xfe\1" + struct.pack(">HHH", RELEASE, RELEASE, 2) + bytes(8))

    def text(self, name, x, y, w, size=24, colour=INK, align=0):
        style = (size, colour)
        if style not in self.d.styles:
            self.d.styles.append(style)
        k = self.d.styles.index(style)
        place, more = name, {}
        if name in self.d.live:               # the same text at a second place
            place, more = "%s@%d" % (name, self.number), {"same_as": name}
        n = min(60, int(w / (size * .36)))
        at = self.d.address(place, "text", 3 + 3 * n, length=n, x=x, y=y, width=w, size=size, align=align, file=FONT_FILES[k // 2],
                            first=k % 2 * len(CHARS), **more)
        self.fields.append(struct.pack(">4H", 0x5A21, 0xFFFF, 8, at) + struct.pack(">4H", x, y, x + w, y + size + 6) + bytes(16))
        self.previews.append(("text", name, x, y, w, size, colour, align))

    def states(self, name, x, y, w, h, faces, behind=CARD):
        """One picture out of several, chosen by a number. A number past the end shows nothing."""
        if name not in self.d.live:
            self.d.address(name, "state", 1, first=len(self.d.icons), count=len(faces))
            self.d.icons += [(w, h, rect(0, 0, w, h, behind, 0) + f) for f in faces]
        v = self.d.live[name]
        self.fields.append(struct.pack(">4H", 0x5A00, 0xFFFF, 10, v["address"]) + struct.pack(">6H", x, y, 0, v["count"] - 1, v["first"], v["first"] + v["count"] - 1)
                           + bytes([ICON_FILE, 1, 0, 0, 0, 0]) + bytes(6))
        self.previews.append(("state", name, x, y))

    def number_(self, name, x, y, digits, size, colour=INK, right=False):
        """A large smooth number. The display wants ten digits, minus and point in a row."""
        font, w = "digits%d%s" % (size, colour), round(size * .6)
        if font not in self.d.live:
            self.d.live[font] = dict(kind="font", address=0x1FFE, words=0, first=len(self.d.icons), width=w, height=size)
            self.d.icons += [(w, size, rect(0, 0, w, size, CARD, 0) + label(w / 2, size * .86, c, size, colour, True, "middle")) for c in "0123456789-."]
        at = self.d.address(name, "number", 1)
        self.fields.append(struct.pack(">4H", 0x5A03, 0xFFFF, 9, at) + struct.pack(">3H", x, y, self.d.live[font]["first"])
                           + bytes([ICON_FILE, 1, digits, 0, 0, int(right), 0, 0, 0, 0]) + bytes(8))
        self.previews.append(("number", name, x, y, font, right))

    def drawing(self, name, x, y, w, h, most, frame=False):
        at = self.d.address(name, "frames" if frame else "blocks", 4 + 5 * most, most=most)
        self.fields.append(struct.pack(">4H", 0x5A21, 0xFFFF, 8, at) + struct.pack(">4H", x, y, x + w, y + h) + bytes(16))
        self.previews.append(("drawing", name))

    def picture(self, pressed=False):
        return svg("".join(self.back + (self.down if pressed else self.up)))


def design():
    d = Design()

    p = Page(d, JOB, "Job")
    p.card(140, 96, 860, 204)
    p.text("job", 164, 112, 812, 24, DIM)
    p.number_("placed", 330, 142, 3, 92, right=True)
    p.say(350, 218, "of", 34, DIM)
    p.number_("total", 396, 174, 3, 56, DIM)
    p.say(516, 218, "placed", 34, DIM)
    p.text("left", 676, 160, 300, 24, INK, 1)
    p.text("rejects", 676, 196, 300, 24, ORANGE, 1)
    p.back.append(rect(164, 256, 812, 16, FILL, 0))
    p.drawing("progress", 164, 256, 812, 16, 1)
    p.card(140, 316, 500, 180)
    p.say(164, 350, "Now", 20, DIM, True)
    p.text("part", 164, 362, 452, 32)
    p.text("where", 164, 408, 452, 24, DIM)
    p.text("step", 164, 446, 452, 24, BLUE)
    p.card(656, 316, 344, 180)
    p.say(680, 350, "Up next", 20, DIM, True)
    for i in range(3):
        p.text("next%d" % (i + 1), 680, 364 + i * 42, 296, 24)
    p.tap("main", 140, 512, 500, 72, None, None, rect(140, 512, 500, 72, FILL), rect(140, 512, 500, 72, "#b9b9be"))
    p.states("main", 140, 512, 500, 72, [face(500, 72, t, s, "filled", c, 26) for t, s, c in (
        ("Start", "play", BLUE), ("Pause", "pause", BLUE), ("Continue", "play", BLUE), ("Arm to start", "power", BLUE), ("Home first", "home", BLUE))], BG)
    p.button("skip", 656, 512, 344, 72, "Skip part")

    p = Page(d, LOAD, "Load parts")
    p.card(140, 96, 544, 400)
    p.say(164, 134, "Slot", 22, DIM, True)
    p.number_("slot", 164, 146, 2, 92)
    p.text("load_count", 300, 112, 360, 24, DIM, 1)
    p.states("tape", 420, 152, 240, 104, [tape(k) for k in range(4)])
    p.text("load_part", 164, 262, 496, 32)
    p.text("load_value", 164, 302, 496, 24, DIM)
    p.back.append(rect(164, 344, 496, 1, LINE, 0))
    for i, t in enumerate(("Feeder", "Turn")):
        p.say(164, 382 + i * 46, t, 22, DIM)
    p.text("load_kind", 264, 360, 396, 24)
    p.text("load_turn", 264, 406, 396, 24)
    p.states("load_tip", 164, 444, 496, 40, [label(0, 28, t, 21, c) for t, c in (
        ("Match the picture, then close the tape clip.", DIM), ("Everything is loaded.", GREEN), ("Tray: put the parts in rows, pin 1 as shown.", DIM))])
    p.button("previous", 140, 512, 168, 72, "Previous")
    p.button("loaded", 324, 512, 360, 72, "Loaded, next", "check", "filled", BLUE, size=26)
    p.card(700, 96, 300, 488)
    p.say(724, 130, "Where", 20, DIM, True)
    p.back.append(rect(806, 146, 88, 372, BG, 8) + label(850, 340, "Bed", 18, DIM, False, "middle"))
    p.drawing("slots", 724, 146, 252, 372, 60)
    for x, c, t in ((724, GREEN, "Loaded"), (824, ORANGE, "Next"), (904, "#8e8e93", "Empty")):
        p.back.append(rect(x, 540, 16, 16, c, 3) + label(x + 22, 555, t, 17, DIM))

    p = Page(d, CAMERA, "Camera")
    p.back.append(rect(140, 96, 460, 400, "#1c1c1e") + rect(369, 116, 1, 360, "#636366", 0) + rect(160, 295, 420, 1, "#636366", 0))
    p.drawing("outline", 150, 106, 440, 380, 2, frame=True)
    p.card(616, 96, 384, 400)
    p.states("verdict", 636, 112, 344, 64, [pill(344, 64, *s) for s in (
        ("Looking", "camera", DIM), ("Good to place", "check", GREEN), ("Not sure", "alert", ORANGE), ("Don't place", "cross", RED))])
    for i, (t, n) in enumerate((("Part", "seen_part"), ("Expected", "expected"), ("Measured", "measured"), ("Offset", "offset"), ("Turned", "turned"), ("Vacuum", "vacuum"))):
        y = 184 + i * 40
        p.back.append(rect(636, y, 344, 1, LINE, 0))
        p.say(636, y + 28, t, 21, DIM)
        p.text(n, 744, y + 7, 236, 24, INK, 1)
    p.text("look_note1", 636, 432, 348, 20, DIM)
    p.text("look_note2", 636, 460, 348, 20, DIM)
    p.button("discard", 140, 512, 460, 72, "Throw away", None, "tinted", RED)
    p.button("look", 616, 512, 384, 72, "Look again", "camera", "filled", BLUE, size=26)

    p = Page(d, MANUAL, "Manual")
    p.card(140, 96, 420, 488)
    p.text("position", 164, 108, 372, 24, DIM, 2)
    for key, x, y, s in (("y+", 294, 146, "up"), ("x-", 172, 252, "left"), ("x+", 416, 252, "right"), ("y-", 294, 358, "down")):
        p.button(key, x, y, 112, 96, "", s, "tinted", BLUE)
    p.button("home", 294, 252, 112, 96, "", "home")
    p.tap("step", 164, 484, 372, 76, None, None, rect(164, 484, 372, 76, FILL), rect(164, 484, 372, 76, "#b9b9be"))
    p.states("step_size", 164, 484, 372, 76, [rect(0, 0, 372, 76, FILL) + rect(6 + i * 120, 6, 120, 64, CARD, 12)
                                         + "".join(label(66 + k * 120, 47, t, 23, INK if k == i else DIM, k == i, "middle") for k, t in enumerate(("0.1 mm", "1 mm", "10 mm"))) for i in range(3)])
    for i in (1, 2):
        y = 96 + (i - 1) * 176
        p.card(576, y, 424, 164)
        p.say(600, y + 42, "Nozzle %d" % i, 24, INK, True)
        toggle(p, "vacuum%d" % i, 772, y + 10, 212, 60, "Vacuum")
        for k, (key, s) in enumerate((("up", "up"), ("down", "down"), ("left", "ccw"), ("right", "cw"))):
            p.button("%s%d" % (key, i), 592 + k * 100, y + 80, 92, 72, "", s)
    p.card(576, 448, 424, 136)
    p.say(600, 524, "Air pump", 24, INK, True)
    toggle(p, "pump", 772, 484, 212, 64, "Pump")

    p = Page(d, MACHINE, "Machine")
    p.card(140, 96, 860, 264)
    for i, (t, n) in enumerate((("Web page", "address"), ("Wi-Fi", "wifi"), ("Main board", "mainboard"), ("Agent", "agent"))):
        y = 96 + i * 66
        if i:
            p.back.append(rect(164, y, 836, 1, LINE, 0))
        p.say(164, y + 42, t, 24)
        p.text(n, 400, y + 19, 392 if n == "agent" else 576, 24, DIM, 1)
    toggle(p, "agent_on", 804, 298, 180, 58, "Allow", key="agent")
    p.say(164, 396, "An agent can work only while the machine is armed. It can never arm it.", 20, DIM)
    p.button("home", 140, 512, 260, 72, "Home machine", "home")
    p.button("disarm", 416, 512, 200, 72, "Disarm")
    p.button("arm_page", 632, 512, 368, 72, "Arm machine", "power", "filled", BLUE, ARM, 26)

    p = Page(d, ARM, "Arm", modal=True)
    p.card(212, 40, 600, 520)
    p.say(512, 106, "Ready to move?", 38, INK, True, "middle")
    p.say(512, 142, "The YY1 can start at any time once armed.", 22, DIM, False, "middle")
    for i, (s, t) in enumerate((("hand", "Hands and tools are off the bed"), ("lid", "The lid is closed"), ("power", "You can reach the power switch"))):
        y = 176 + i * 68
        p.back.append(rect(260, y, 52, 52, TINT[BLUE], 26) + art(s, 272, y + 12, 28, BLUE, 2) + label(332, y + 34, t, 24))
    p.hold(260, 396, 504, 76, place(260, 396, face(504, 76, "Hold to arm", "power", "filled", BLUE, 28)))
    p.drawing("hold", 260, 476, 504, 8, 1)
    p.button("cancel", 260, 488, 504, 60, "Cancel", None, "plain", BLUE, MACHINE)

    p = Page(d, EMPTY, "Job", JOB)
    p.card(140, 96, 860, 488)
    p.back.append(rect(522, 150, 96, 96, TINT[BLUE], 48) + art("job", 546, 174, 48, BLUE, 1.8))
    p.say(570, 300, "No job yet", 34, INK, True, "middle")
    p.say(570, 342, "Send a placement file from your phone or computer:", 23, DIM, False, "middle")
    p.text("address", 260, 366, 620, 32, INK, 2)
    p.button("tab_load", 410, 456, 320, 72, "Load parts", "reel", "plain", BLUE, LOAD)

    p = Page(d, PROBLEM, "Needs you", JOB)
    p.card(140, 96, 860, 400)
    p.back.append(rect(164, 124, 72, 72, TINT[ORANGE], 36) + art("alert", 182, 142, 36, ORANGE, 2.6))
    p.states("problem", 256, 124, 720, 72, [label(0, 48, t, 34, INK, True) for t in (
        "The part wasn't picked up", "The camera isn't sure", "A slot is empty", "Change the nozzle", "The job is paused")])
    p.text("detail1", 164, 226, 812, 32)
    p.text("detail2", 164, 276, 812, 24, DIM)
    p.text("detail3", 164, 312, 812, 24, DIM)
    p.back.append(rect(164, 366, 812, 1, LINE, 0) + label(164, 408, "Keep your hands off the bed until you have disarmed the machine.", 22, DIM))
    p.button("stop_job", 140, 512, 230, 72, "End job", None, "tinted", RED)
    p.button("skip", 386, 512, 230, 72, "Skip part")
    p.button("retry", 632, 512, 368, 72, "Try again", "cw", "filled", BLUE, size=26)

    p = Page(d, STOPPED, "Stopped", JOB)
    p.card(140, 96, 860, 400)
    p.back.append(rect(522, 130, 96, 96, TINT[RED], 48) + art("stop", 548, 156, 44, RED, 2.6))
    p.say(570, 282, "The YY1 has stopped", 34, INK, True, "middle")
    p.text("reason", 164, 300, 812, 24, DIM, 2)
    p.say(570, 384, "Clear the bed, arm the machine, then home it.", 23, DIM, False, "middle")
    p.say(570, 418, "The motors may still be powered. A held part may still be on the nozzle.", 21, DIM, False, "middle")
    p.button("home", 140, 512, 300, 72, "Home machine", "home")
    p.button("arm_page", 632, 512, 368, 72, "Arm machine", "power", "filled", BLUE, ARM, 26)
    return d


def toggle(p, name, x, y, w, h, text, key=None):
    """A labelled switch. The words On and Off are shown, so colour isn't the only sign."""
    p.tap(key or name, x, y, w, h, None, None, rect(x, y, w, h, FILL), rect(x, y, w, h, "#b9b9be"))
    p.states(name, x, y, w, h, [rect(0, 0, w, h, TINT[GREEN] if on else FILL) + label(18, h / 2 + 8, text, 22, INK)
                                + label(w - 18, h / 2 + 8, "On" if on else "Off", 22, GREEN if on else DIM, True, "end") for on in (0, 1)])


def tape(turn):
    """A strip of tape with holes on the left, and a part turned by quarter turns."""
    out = rect(0, 8, 240, 88, "#e5e5ea", 8) + "".join('<circle cx="%d" cy="24" r="6" fill="%s"/>' % (20 + i * 40, CARD) for i in range(6))
    for x in (60, 140):
        out += rect(x - 4, 40, 48, 48, CARD, 4) + '<g transform="rotate(%d %d 64)">' % (turn * 90, x + 20) + rect(x + 6, 48, 28, 32, "#48484a", 3) + '<circle cx="%d" cy="54" r="3" fill="#ffffff"/></g>' % (x + 12)
    return out + art("right", 204, 50, 28, DIM, 2.4)
