"""Draw touchscreen mock-ups at the display's 1024 x 600 size, with a legend of what can change live.

    python tools/screens/mockups.py docs/images
"""
import sys
from html import escape

LIVE, TOUCH = "#22c55e", "#38bdf8"
INK, DIM, BG, CARD = "#f1f5f9", "#94a3b8", "#0f172a", "#1e293b"


class Page:
    def __init__(self, title, active):
        self.o = ['<rect width="1024" height="600" fill="%s"/>' % BG]
        self.rect(0, 0, 1024, 56, CARD, 0)
        self.text(20, 37, title, 24, bold=True)
        self.live(560, 12, 250, 32, "192.168.1.50   Wi-Fi OK", 17)
        self.button(840, 8, 170, 40, "STOP", "#dc2626")
        for i, name in enumerate(("Home", "Job", "Load", "Camera", "Manual")):
            self.button(12 + i * 202, 548, 192, 44, name, "#2563eb" if name == active else "#334155")

    def rect(self, x, y, w, h, fill, r=8, extra=""):
        self.o.append('<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="%s" %s/>' % (x, y, w, h, r, fill, extra))

    def text(self, x, y, s, size=18, fill=INK, bold=False, anchor="start"):
        self.o.append('<text x="%g" y="%g" font-size="%g" fill="%s" font-weight="%d" text-anchor="%s">%s</text>'
                      % (x, y, size, fill, 700 if bold else 400, anchor, escape(s)))

    def frame(self, x, y, w, h, colour):
        self.rect(x, y, w, h, "none", 5, 'stroke="%s" stroke-width="2" stroke-dasharray="6 4"' % colour)

    def live(self, x, y, w, h, s, size=20, fill=INK):
        self.text(x + 8, y + h / 2 + size * .35, s, size, fill)
        self.frame(x, y, w, h, LIVE)

    def button(self, x, y, w, h, s, fill="#334155"):
        self.rect(x, y, w, h, fill)
        self.text(x + w / 2, y + h / 2 + 7, s, 19, bold=True, anchor="middle")
        self.frame(x, y, w, h, TOUCH)

    def save(self, path):
        legend = ('<rect y="600" width="1024" height="44" fill="#ffffff"/>'
                  '<rect x="20" y="613" width="34" height="18" rx="4" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="6 4"/>'
                  '<text x="64" y="628" font-size="17" fill="#111827">Can change live</text>'
                  '<rect x="230" y="613" width="34" height="18" rx="4" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="6 4"/>'
                  '<text x="274" y="628" font-size="17" fill="#111827">Touch area</text>'
                  '<text x="400" y="628" font-size="17" fill="#111827">Everything else is a fixed background. Mock-up, not on the screen yet.</text>') % (LIVE, TOUCH)
        with open(path, "w") as handle:
            handle.write('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="644" viewBox="0 0 1024 644" font-family="Helvetica, Arial, sans-serif">'
                         + "".join(self.o) + legend + "</svg>\n")


def job():
    p = Page("Job", "Job")
    p.live(20, 72, 480, 40, "nrf9151-board.csv", 24)
    p.rect(20, 126, 640, 30, "#334155", 6)
    p.rect(20, 126, 410, 30, "#22c55e", 6)
    p.frame(20, 126, 640, 30, LIVE)
    p.live(20, 168, 640, 34, "32 of 50 placed     1 reject     about 6 min left", 20)
    for i, (k, v) in enumerate((("Part", "U1  nRF9151"), ("Feeder", "53"), ("Nozzle", "2  CN400"), ("Step", "Checking on up-camera"))):
        y = 224 + i * 50
        p.text(20, y + 26, k, 19, DIM)
        p.live(130, y, 530, 38, v, 21)
    p.live(20, 436, 640, 40, "Agent: running. Next: place U1 at 40.0, 40.0", 19, "#fde68a")
    p.button(20, 488, 205, 48, "Pause", "#b45309")
    p.button(237, 488, 205, 48, "Resume", "#15803d")
    p.button(454, 488, 206, 48, "Skip part")
    p.rect(684, 72, 320, 464, CARD)
    p.text(700, 102, "Board", 19, DIM)
    p.rect(714, 120, 260, 390, "#166534", 4)
    for i in range(50):
        x, y = 734 + (i % 5) * 52, 140 + (i // 5) * 37
        p.rect(x, y, 16, 12, "#4ade80" if i < 32 else "#facc15" if i == 32 else "#64748b", 2)
    p.frame(714, 120, 260, 390, LIVE)
    return p


def load():
    p = Page("Load parts", "Load")
    p.live(20, 72, 640, 38, "Change 3 of 7", 24)
    p.rect(20, 122, 640, 350, CARD)
    p.live(40, 136, 280, 60, "Slot 14", 42)
    for i, (k, v) in enumerate((("Part", "GRM155R71C104KA88D"), ("Value", "100 nF 16 V 0402"), ("Tape", "8 mm wide, 2 mm pitch"), ("Face", "Sprocket holes to the left"))):
        y = 212 + i * 62
        p.text(40, y + 28, k, 20, DIM)
        p.live(140, y, 500, 42, v, 23)
    p.button(20, 484, 310, 52, "Back")
    p.button(350, 484, 310, 52, "Loaded", "#15803d")
    p.rect(684, 72, 320, 464, CARD)
    p.text(700, 102, "Where", 19, DIM)
    for side in (0, 1):
        for i in range(26):
            n = i + 1 + side * 26
            fill = "#facc15" if n == 14 else "#22c55e" if n % 3 else "#475569"
            p.rect(712 + side * 176, 118 + i * 15.6, 86, 12, fill, 2)
    p.text(843, 326, "bed", 18, DIM, anchor="middle")
    p.frame(704, 110, 280, 418, LIVE)
    return p


def camera():
    p = Page("Camera check", "Camera")
    p.rect(20, 72, 520, 400, "#020617")
    sx, sy, k = 280, 272, 24
    p.o.append('<g transform="rotate(4 %g %g)">' % (sx + 6, sy - 4))
    p.rect(sx - 12.1 * k / 2 + 6, sy - 11.1 * k / 2 - 4, 12.1 * k, 11.1 * k, "none", 0, 'stroke="#facc15" stroke-width="3"')
    p.o.append("</g>")
    p.rect(sx - 12.1 * k / 2, sy - 11.1 * k / 2, 12.1 * k, 11.1 * k, "none", 0, 'stroke="#64748b" stroke-width="2"')
    p.rect(sx - 1, 82, 2, 380, "#ef4444", 0)
    p.rect(30, sy - 1, 500, 2, "#ef4444", 0)
    p.frame(20, 72, 520, 400, LIVE)
    p.text(34, 462, "Outline drawn from the measurement, not a photo", 16, DIM)
    p.live(564, 72, 440, 50, "PASS   3 of 4 looks agree", 26, "#4ade80")
    for i, (a, b) in enumerate((("Expected", "12.1 x 11.1 mm"), ("Measured", "12.1 x 11.0 mm"), ("Offset", "X +0.25  Y +0.17 mm"), ("Turned", "+4.0 degrees"), ("Vacuum", "Holding"))):
        y = 140 + i * 54
        p.text(564, y + 27, a, 20, DIM)
        p.live(684, y, 320, 40, b, 22)
    p.live(564, 420, 440, 52, "140 ok  120 ok  160 7.4 x 7.4  130 ok", 20)
    p.button(20, 484, 320, 52, "Look again")
    p.button(352, 484, 320, 52, "Place it", "#15803d")
    p.button(684, 484, 320, 52, "Throw away", "#b91c1c")
    return p


if __name__ == "__main__":
    for make in (job, load, camera):
        make().save("%s/screen-%s.svg" % (sys.argv[1], make.__name__))
