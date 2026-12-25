"""Three black and dark green designs to choose from, drawn at the display's real size (1024 x 600).

    python tools/screens/options.py OUTPUT_FOLDER

These are drawings only: nothing here is built into the display files. Every touch area is recorded, so sizes, overlaps and contrast are checked.
"""
import pathlib
import sys
from html import escape

BLACK, PANEL, RAISED, LINE = "#000000", "#0d110f", "#1a201d", "#2c3530"
WHITE, SOFT, GREEN, BRIGHT = "#f4f7f5", "#a3aea8", "#17653a", "#58c486"
RED, AMBER, AMBER_BG, RED_TEXT = "#9c1f1f", "#f0a630", "#2a1e08", "#ff8a80"
SMALLEST = 72                      # px, about 11 mm on this 7-inch screen

ICONS = {
    "play": '<path d="M7 4l13 8-13 8z" fill="C" stroke="none"/>', "pause": '<path d="M8 5v14M16 5v14" stroke-width="4"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" fill="C" stroke="none"/>', "skip": '<path d="M5 5l9 7-9 7zM18 5v14"/>',
    "job": '<path d="M6 3h9l4 4v14H6zM9 11h7M9 15h7"/>', "reel": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4"/>',
    "move": '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>', "gear": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "home": '<path d="M4 11l8-7 8 7v9H4z"/>', "check": '<path d="M4 12l6 6L20 6" stroke-width="2.6"/>', "back": '<path d="M15 5l-7 7 7 7" stroke-width="2.6"/>',
    "next": '<path d="M9 5l7 7-7 7" stroke-width="2.6"/>', "retry": '<path d="M19 12a7 7 0 1 1-2-5M19 3v5h-5"/>', "bin": '<path d="M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13"/>',
    "alert": '<path d="M12 4l9 16H3zM12 10v5M12 17.6v.4"/>', "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>', "file": '<path d="M4 6h6l2 2h8v11H4z"/>', "tune": '<path d="M6 4v16M12 4v16M18 4v16M4 9h4M10 15h4M16 8h4"/>',
}


class Page:
    def __init__(self, name):
        self.name, self.out, self.areas, self.words = name, [], [], []
        self.rect(0, 0, 1024, 600, BLACK)

    def rect(self, x, y, w, h, fill, r=0, stroke=None, width=2):
        inset = width / 2 if stroke else 0
        self.out.append('<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="%s"%s/>' % (
            x + inset, y + inset, w - 2 * inset, h - 2 * inset, r, fill, ' stroke="%s" stroke-width="%g"' % (stroke, width) if stroke else ""))

    def text(self, x, y, s, size, fill=WHITE, weight=400, at="start", on=BLACK, track=0):
        self.out.append('<text x="%g" y="%g" font-size="%g" font-weight="%d" fill="%s" text-anchor="%s"%s>%s</text>' % (
            x, y, size, weight, fill, at, ' letter-spacing="%g"' % track if track else "", escape(s)))
        self.words.append((s, size, weight, fill, on))

    def label(self, x, y, s, at="start", on=BLACK, fill=SOFT):
        self.text(x, y, s.upper(), 18, fill, 500, at, on, 1.5)

    def icon(self, name, cx, cy, size, colour=WHITE):
        self.out.append('<g transform="translate(%g %g) scale(%g)" fill="none" stroke="%s" stroke-width="1.8" stroke-linecap="square">%s</g>' % (
            cx - size / 2, cy - size / 2, size / 24, colour, ICONS[name].replace('"C"', '"%s"' % colour)))

    def touch(self, x, y, w, h, name):
        self.areas.append((x, y, w, h, name))

    def button(self, x, y, w, h, words, icon=None, fill=RAISED, colour=WHITE, r=0, size=26, stacked=False, stroke=None):
        self.rect(x, y, w, h, fill, r, stroke)
        self.touch(x, y, w, h, words or icon)
        cx, cy = x + w / 2, y + h / 2
        if stacked:
            self.icon(icon, cx, cy - 16, 46, colour)
            self.text(cx, cy + 40, words, size, colour, 500, "middle", fill)
        elif icon and words:
            half = len(words) * size * .27
            self.icon(icon, cx - half - 8, cy, size * 1.25, colour)
            self.text(cx + 20, cy + size * .35, words, size, colour, 500, "middle", fill)
        elif icon:
            self.icon(icon, cx, cy, 40, colour)
        else:
            self.text(cx, cy + size * .35, words, size, colour, 500, "middle", fill)

    def progress(self, x, y, w, h, part, ticks=0):
        self.rect(x, y, w, h, RAISED)
        self.rect(x, y, round(w * part), h, GREEN)
        self.rect(x + round(w * part) - 4, y, 4, h, BRIGHT)
        for i in range(1, ticks):
            self.rect(x + round(w * i / ticks) - 1, y, 2, h, BLACK)

    def svg(self):
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="600" viewBox="0 0 1024 600" '
                'font-family="Helvetica Neue, Helvetica, Arial, sans-serif">%s</svg>' % "".join(self.out))


DONE, TOTAL = 32, 49
SLOTS = [(12, "C1  1 uF", 1), (13, "R7  10 k", 1), (14, "C14  100 nF", 2), (21, "L2  2.2 uH", 0), (53, "U1  nRF9151", 0)]


# ---- A: familiar from a Prusa printer. One thing at a time, big square buttons, a status strip along the bottom.

def a_head(p, title, icon, back=True):
    if back:
        p.button(0, 0, 88, 76, "", "back", BLACK)
    else:
        p.icon(icon, 44, 38, 34, BRIGHT)
    p.text(100, 48, title, 28, WHITE, 500)
    p.text(1000, 48, "14:32", 26, SOFT, 400, "end")
    p.rect(0, 76, 1024, 2, LINE)


def a_foot(p, items):
    p.rect(0, 540, 1024, 60, PANEL)
    for i, (name, value) in enumerate(items):
        x = 24 + i * 252
        p.text(x, 578, name, 20, SOFT, 400, on=PANEL)
        p.text(x + 96, 578, value, 20, WHITE, 500, on=PANEL)


FOOT = [("State", "Armed"), ("Vacuum", "On"), ("Nozzle", "CN400"), ("Wi-Fi", "Good")]


def a_job():
    p = Page("a-job")
    a_head(p, "nrf9151-board", "job", False)
    p.text(24, 190, "65%", 104, WHITE, 700)
    p.text(24, 238, "32 of 49 parts", 26, SOFT)
    for x, k, v in ((420, "Time left", "6 min"), (720, "Finishes", "14:38")):
        p.text(x, 128, k, 24, SOFT)
        p.text(x, 190, v, 56, WHITE, 500)
    p.text(420, 238, "1 rejected", 26, AMBER)
    p.progress(24, 262, 976, 28, DONE / TOTAL)
    p.text(24, 336, "Placing", 22, SOFT)
    p.text(130, 336, "U1  nRF9151", 26, WHITE, 500)
    p.text(520, 336, "Next", 22, SOFT)
    p.text(590, 336, "C14  100 nF", 26)
    p.button(24, 366, 314, 158, "Pause", "pause", GREEN, stacked=True)
    p.button(355, 366, 314, 158, "Menu", "menu", stacked=True)
    p.button(686, 366, 314, 158, "Stop", "stop", RED, stacked=True)
    a_foot(p, FOOT)
    return p


def a_menu():
    p = Page("a-menu")
    a_head(p, "YY1", "home", False)
    tiles = [("Place", "play", GREEN), ("Load parts", "reel", RAISED), ("Move", "move", RAISED), ("Home", "home", RAISED), ("Machine", "gear", RAISED), ("Files", "file", RAISED)]
    for i, (words, icon, fill) in enumerate(tiles):
        p.button(24 + i % 3 * 331, 98 + i // 3 * 218, 314, 202, words, icon, fill, stacked=True, size=28)
    a_foot(p, [("State", "Ready"), ("Vacuum", "Off"), ("Nozzle", "CN400"), ("Wi-Fi", "Good")])
    return p


def a_load():
    p = Page("a-load")
    a_head(p, "Load parts", "reel")
    p.text(700, 48, "3 of 7", 26, SOFT)
    for i, (slot, part, state) in enumerate(SLOTS):
        y = 90 + i * 88
        on = state == 2
        p.rect(24, y, 976, 80, GREEN if on else PANEL)
        p.touch(24, y, 976, 80, "slot %d" % slot)
        back = GREEN if on else PANEL
        p.text(48, y + 52, str(slot), 36, WHITE, 700, on=back)
        p.text(140, y + 50, part, 28, WHITE, 500, on=back)
        p.text(560, y + 50, "Flexible feeder" if slot == 53 else "8 mm tape", 24, WHITE if on else SOFT, on=back)
        if on:
            p.text(976, y + 50, "Tap when loaded", 24, WHITE, 500, "end", back)
        else:
            p.text(976, y + 50, "Loaded" if state else "Empty", 24, BRIGHT if state else SOFT, 400, "end", back)
    a_foot(p, [("Loaded", "2 of 7"), ("Next", "Slot 14"), ("Turn", "90 deg"), ("Pitch", "2 mm")])
    return p


def a_problem():
    p = Page("a-problem")
    a_head(p, "Check this part", "alert", False)
    p.rect(24, 94, 976, 256, AMBER_BG)
    p.rect(24, 94, 8, 256, AMBER)
    p.text(56, 144, "U1  nRF9151 looks the wrong size", 34, WHITE, 500, on=AMBER_BG)
    p.text(56, 182, "Slot 53, nozzle 2. The nozzle is still holding it.", 24, SOFT, on=AMBER_BG)
    for i, (k, v) in enumerate((("Expected", "12.1 x 11.1 mm"), ("Measured", "8.4 x 3.0 mm"), ("Vacuum", "Part held"))):
        x = 56 + i * 316
        p.text(x, 248, k, 22, SOFT, on=AMBER_BG)
        p.text(x, 292, v, 32, AMBER if i == 1 else WHITE, 500, on=AMBER_BG)
    for i, (words, icon, fill) in enumerate((("Look again", "retry", GREEN), ("Throw away", "bin", RAISED), ("Skip part", "skip", RAISED), ("Stop", "stop", RED))):
        p.button(24 + i * 248, 366, 232, 158, words, icon, fill, stacked=True, size=26)
    a_foot(p, [("State", "Paused"), ("Vacuum", "On"), ("Placed", "32 of 49"), ("Left", "6 min")])
    return p


# ---- B: a control console. The job never leaves the screen; the right side changes. Thin lines, small capitals, sharp corners.

def b_frame(p, chosen, state="Placing", colour=BRIGHT):
    for i, (name, icon) in enumerate((("Job", "job"), ("Load", "reel"), ("Move", "move"), ("Machine", "gear"))):
        y = i * 116
        on = name == chosen
        if on:
            p.rect(0, y, 112, 116, GREEN)
        p.touch(0, y, 112, 116, name)
        p.icon(icon, 56, y + 44, 38, WHITE if on else SOFT)
        p.text(56, y + 94, name, 20, WHITE if on else SOFT, 500, "middle", GREEN if on else BLACK)
    p.rect(112, 0, 2, 600, LINE)
    p.rect(0, 464, 112, 136, RED)
    p.touch(0, 464, 112, 136, "Stop")
    p.icon("stop", 56, 516, 46)
    p.text(56, 576, "Stop", 24, WHITE, 700, "middle", RED)
    p.rect(138, 25, 14, 14, colour)
    p.label(164, 39, state, fill=colour)
    p.label(1000, 39, "nrf9151-board   14:32", "end")
    p.rect(114, 62, 910, 2, LINE)


def b_strip(p):
    p.text(138, 112, "65%", 40, WHITE, 700)
    p.progress(240, 84, 420, 28, DONE / TOTAL)
    p.text(684, 110, "32 / 49", 26)
    p.text(1000, 110, "6 min left", 28, WHITE, 500, "end")
    p.rect(114, 134, 910, 2, LINE)


def b_job():
    p = Page("b-job")
    b_frame(p, "Job")
    for x, k, v in ((138, "Time left", "6:12"), (460, "Placed", "32/49"), (782, "Done at", "14:38")):
        p.label(x, 98, k)
        p.text(x - 3, 174, v, 76, WHITE, 500)
    p.rect(436, 64, 2, 136, LINE)
    p.rect(758, 64, 2, 136, LINE)
    p.progress(138, 208, 862, 36, DONE / TOTAL, TOTAL)
    p.rect(114, 264, 910, 2, LINE)
    p.label(138, 302, "Now")
    p.text(138, 350, "U1  nRF9151", 40, WHITE, 500)
    p.text(138, 392, "Slot 53, nozzle 2", 24, SOFT)
    p.text(138, 432, "Checking size: 12.1 x 11.0 mm, good", 24, BRIGHT)
    p.rect(640, 264, 2, 192, LINE)
    p.label(664, 302, "Next")
    for i, (a, b) in enumerate((("C14  100 nF", "14"), ("C15  100 nF", "14"), ("R7  10 k", "13"))):
        p.text(664, 344 + i * 42, a, 26)
        p.text(1000, 344 + i * 42, b, 24, SOFT, 400, "end")
    p.button(138, 480, 560, 100, "Pause", "pause", GREEN, size=32)
    p.button(714, 480, 286, 100, "Skip part", "skip", size=26)
    return p


def b_menu():
    p = Page("b-move")
    b_frame(p, "Move", "Ready")
    p.label(138, 102, "X 120.00   Y 210.00   Z 0.00", fill=WHITE)
    for x, y, icon in ((262, 124, "up"), (138, 248, "left"), (386, 248, "right"), (262, 372, "down")):
        ICONS.setdefault("up", '<path d="M5 15l7-7 7 7" stroke-width="2.6"/>')
        ICONS.setdefault("down", '<path d="M5 9l7 7 7-7" stroke-width="2.6"/>')
        p.button(x, y, 116, 116, "", {"left": "back", "right": "next"}.get(icon, icon), RAISED)
    p.button(262, 248, 116, 116, "", "home", GREEN)
    for i, s in enumerate(("0.1", "1", "10")):
        p.button(138 + i * 124, 504, 116, 80, s + " mm", None, GREEN if i == 1 else RAISED, size=24)
    p.rect(526, 64, 2, 536, LINE)
    for n, y in ((1, 64), (2, 332)):
        p.label(552, y + 38, "Nozzle %d" % n)
        for i, icon in enumerate(("up", "down", "retry")):
            p.button(552 + i * 152, y + 56, 144, 92, "", icon, RAISED)
        on = n == 2
        p.button(552, y + 156, 448, 84, "Vacuum on" if on else "Vacuum off", None, GREEN if on else RAISED, size=26)
    p.rect(528, 318, 496, 2, LINE)
    return p


def b_load():
    p = Page("b-load")
    b_frame(p, "Load", "Ready")
    p.label(138, 102, "Slot 3 of 7")
    p.text(132, 232, "14", 140, WHITE, 700)
    p.text(320, 164, "C14  100 nF", 38, WHITE, 500)
    p.text(320, 204, "GRM155R71C104KA88D", 24, SOFT)
    p.text(320, 240, "8 mm tape, 2 mm pitch, turn 90 deg", 24, SOFT)
    p.rect(114, 268, 910, 2, LINE)
    for side, y in (("Left", 306), ("Right", 394)):
        p.label(138, y + 28, side)
        for i in range(26):
            n = i + 1 + (26 if side == "Right" else 0)
            colour = GREEN if n in (12, 13) else WHITE if n == 14 else LINE if n in (21, 40, 52) else RAISED
            p.rect(230 + i * 29.6, y - 8, 25, 56, colour)
    p.button(138, 480, 200, 100, "Back", "back", size=26)
    p.button(354, 480, 646, 100, "Loaded, next slot", "check", GREEN, size=32)
    return p


def b_problem():
    p = Page("b-problem")
    b_frame(p, "Job", "Needs you", AMBER)
    b_strip(p)
    p.text(138, 194, "U1  nRF9151 looks the wrong size", 36, WHITE, 500)
    p.text(138, 230, "Slot 53, nozzle 2. The nozzle is still holding it.", 24, SOFT)
    for i, (k, v) in enumerate((("Expected", "12.1 x 11.1"), ("Measured", "8.4 x 3.0"), ("Looks that agree", "1 of 3"))):
        x = 138 + i * 300
        p.label(x, 290, k)
        p.text(x, 338, v, 40, AMBER if i else WHITE, 500)
    p.button(138, 372, 862, 100, "Look again", "retry", GREEN, size=32)
    for i, (words, icon) in enumerate((("Throw away", "bin"), ("Skip part", "skip"), ("End job", "stop"))):
        p.button(138 + i * 292.67, 484, 278, 96, words, icon, size=26)
    return p


# ---- C: readable from across the room. One huge time, one full-width bar, four very large buttons in the same place on every page.

def c_bar(p, items):
    for i, (words, icon, fill) in enumerate(items):
        p.button(i * 256 + (0 if i == 0 else 4), 440, 256 - (0 if i == 0 else 4), 160, words, icon, fill, stacked=True, size=28)


def c_job():
    p = Page("c-job")
    p.rect(0, 0, 1024, 24, RAISED)
    p.rect(0, 0, 669, 24, GREEN)
    p.rect(665, 0, 4, 24, BRIGHT)
    p.text(32, 74, "nrf9151-board", 28, SOFT)
    p.text(992, 74, "Placing", 28, BRIGHT, 500, "end")
    p.text(22, 254, "6 min", 190, WHITE, 700)
    p.text(32, 312, "left, done about 14:38", 32, SOFT)
    p.text(992, 200, "65%", 88, WHITE, 500, "end")
    p.text(992, 254, "32 of 49 parts", 30, SOFT, 400, "end")
    p.text(992, 312, "1 rejected", 30, AMBER, 400, "end")
    p.rect(0, 344, 1024, 2, LINE)
    p.text(32, 402, "U1  nRF9151", 34, WHITE, 500)
    p.text(270, 402, "size is good", 28, BRIGHT)
    p.text(992, 402, "Next: C14  100 nF", 28, SOFT, 400, "end")
    c_bar(p, (("Pause", "pause", GREEN), ("Skip part", "skip", RAISED), ("Menu", "menu", RAISED), ("Stop", "stop", RED)))
    return p


def c_menu():
    p = Page("c-menu")
    p.text(32, 74, "YY1", 28, SOFT)
    p.text(992, 74, "Ready", 28, BRIGHT, 500, "end")
    p.text(28, 210, "nrf9151-board", 76, WHITE, 700)
    p.text(32, 268, "49 parts, about 18 min", 34, SOFT)
    p.text(32, 330, "5 slots still to load", 34, AMBER)
    p.rect(0, 360, 1024, 2, LINE)
    p.text(32, 410, "Last job: 49 placed, 1 rejected", 28, SOFT)
    c_bar(p, (("Start", "play", GREEN), ("Load parts", "reel", RAISED), ("Move", "move", RAISED), ("Machine", "gear", RAISED)))
    return p


def c_load():
    p = Page("c-load")
    p.rect(0, 0, 1024, 24, RAISED)
    p.rect(0, 0, 293, 24, GREEN)
    p.text(32, 74, "Load slot 3 of 7", 28, SOFT)
    p.text(16, 306, "14", 270, WHITE, 700)
    p.text(400, 164, "100 nF  0402", 56, WHITE, 500)
    p.text(400, 214, "GRM155R71C104KA88D", 28, SOFT)
    p.text(400, 274, "8 mm tape, 2 mm pitch", 32)
    p.text(400, 320, "Turn 90 degrees", 32)
    p.rect(0, 360, 1024, 2, LINE)
    p.text(32, 410, "Left side, then slot 21: L2  2.2 uH", 28, SOFT)
    c_bar(p, (("Loaded", "check", GREEN), ("Back", "back", RAISED), ("Menu", "menu", RAISED), ("Stop", "stop", RED)))
    return p


def c_problem():
    p = Page("c-problem")
    p.rect(0, 0, 1024, 24, AMBER)
    p.text(32, 74, "Paused at 32 of 49", 28, SOFT)
    p.text(992, 74, "Needs you", 28, AMBER, 500, "end")
    p.text(28, 164, "Wrong size", 84, WHITE, 700)
    p.text(32, 214, "U1  nRF9151, slot 53, still on nozzle 2", 30, SOFT)
    p.text(32, 284, "Expected", 26, SOFT)
    p.text(32, 334, "12.1 x 11.1 mm", 44, WHITE, 500)
    p.text(520, 284, "Measured", 26, SOFT)
    p.text(520, 334, "8.4 x 3.0 mm", 44, AMBER, 500)
    p.rect(0, 360, 1024, 2, LINE)
    p.text(32, 410, "Only 1 of 3 looks agreed. It may be glare.", 28, SOFT)
    c_bar(p, (("Look again", "retry", GREEN), ("Throw away", "bin", RAISED), ("Skip part", "skip", RAISED), ("Stop", "stop", RED)))
    return p


PAGES = (a_job, a_menu, a_load, a_problem, b_job, b_menu, b_load, b_problem, c_job, c_menu, c_load, c_problem)


def luminance(c):
    v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def contrast(a, b):
    x, y = sorted((luminance(a), luminance(b)), reverse=True)
    return (x + .05) / (y + .05)


def faults(p):
    out = []
    for i, (x, y, w, h, name) in enumerate(p.areas):
        if min(w, h) < SMALLEST:
            out.append("%s: %s is %d x %d" % (p.name, name, w, h))
        if x < 0 or y < 0 or x + w > 1024.5 or y + h > 600.5:
            out.append("%s: %s leaves the screen" % (p.name, name))
        for x2, y2, w2, h2, other in p.areas[i + 1:]:
            if x + w > x2 + .5 and x2 + w2 > x + .5 and y + h > y2 + .5 and y2 + h2 > y + .5:
                out.append("%s: %s overlaps %s" % (p.name, name, other))
    for s, size, weight, fill, on in p.words:
        if contrast(fill, on) < 4.5:
            out.append("%s: %r has contrast %.1f" % (p.name, s, contrast(fill, on)))
    return out


if __name__ == "__main__":
    folder = pathlib.Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    pages = [make() for make in PAGES]
    for p in pages:
        (folder / (p.name + ".svg")).write_text(p.svg() + "\n")
    wrong = [f for p in pages for f in faults(p)]
    print("\n".join(wrong) or "all touch areas and contrasts pass")
    for k in "abc":
        s = [min(a[2], a[3]) for p in pages if p.name[0] == k for a in p.areas]
        print("option", k.upper(), "smallest touch side", min(s), "px, about %.0f mm" % (min(s) / 6.65))
    sys.exit(bool(wrong))
