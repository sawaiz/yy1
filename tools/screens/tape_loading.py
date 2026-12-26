"""Draws docs/images/tape-path.svg, tape-lock.svg and tape-extender.svg: how a tape goes into the YY1.

Slot, rail and peeler sit where model/yy1_model.py has them. The peeler arm's shape is simplified from photos.
"""
import math
from pathlib import Path

OUT = Path(__file__).parents[2] / "docs/images"
INK, DIM, GREEN, RED = "#1a1a1a", "#555", "#1f7a45", "#b3261e"
CARRIER, FILM, EXT, WHITE, BLACK, STEEL = "#d9c49a", "#2f8fd0", "#e8a800", "#f3efe4", "#2b2d2f", "#b9bec3"


class Page:
    def __init__(self, name, w, h, label):
        self.name, self.w, self.h, self.label, self.o = name, w, h, label, []

    def add(self, s):
        self.o.append(s)

    def text(self, x, y, s, size=17, color=INK, anchor="start", weight=400):
        for i, line in enumerate(s.split("\n")):
            self.add(f'<text x="{x:.1f}" y="{y + i * size * 1.3:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{line}</text>')

    def rect(self, x0, y0, x1, y1, fill, stroke="none", w=0, r=0):
        self.add(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>')

    def circle(self, x, y, r, fill, stroke="none", w=0):
        self.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>')

    def path(self, d, stroke, w, fill="none", extra=""):
        self.add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" {extra}/>')

    def arrow(self, d, color=GREEN, w=5):
        self.path(d, color, w, extra=f'marker-end="url(#a{color[1:]})"')

    def note(self, x, y, s, to, anchor="start", size=16, frm=None):
        """A label with a thin line to the thing it names."""
        lines = s.count("\n")
        x1 = x - 6 if anchor == "start" else x + 6 if anchor == "end" else x
        y1 = y - 5 if anchor != "middle" else (y + lines * size * 1.3 + 7 if to[1] > y else y - size)
        x1, y1 = frm or (x1, y1)
        self.path(f"M{x1:.1f},{y1:.1f} L{to[0]:.1f},{to[1]:.1f}", "#777", 1.5)
        self.circle(*to, 3.5, "#777")
        self.text(x, y, s, size, anchor=anchor)

    def step(self, x, y, n, s, size=20):
        self.circle(x, y - 7, 16, GREEN)
        self.text(x, y, str(n), 19, "#fff", "middle", 700)
        self.text(x + 26, y, s, size, weight=700)

    def wheel(self, x, y, r, fill, teeth=22):
        p = []
        for i in range(teeth * 2):
            a, q = math.pi * i / teeth, r if i % 2 else r * .88
            p.append(f"{x + q * math.cos(a):.1f},{y + q * math.sin(a):.1f}")
        self.add(f'<polygon points="{" ".join(p)}" fill="{fill}" stroke="{INK}" stroke-width="1.5"/>')
        self.circle(x, y, r * .2, STEEL, INK, 1.5)

    def save(self):
        heads = "".join(f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c in (GREEN, RED, INK))
        (OUT / self.name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" font-family="Helvetica, Arial, sans-serif" role="img" aria-label="{self.label}"><defs>{heads}</defs><rect width="{self.w}" height="{self.h}" fill="#fff"/>' + "\n".join(self.o) + "</svg>\n")


def arm(p, x, y, deg=0, s=1.0):
    """The white arm on its rod at x, y: curved end outside (left), toothed wheel towards the slots (right)."""
    p.add(f'<g transform="translate({x},{y}) rotate({deg}) scale({s})">')
    p.path("M-70,-40 Q-62,-6 -24,-8 L44,-20 Q58,-20 58,-6 L58,4 L10,12 Q-60,20 -84,-34 Z", INK, 2, WHITE)
    p.wheel(56, 8, 24, "#fff")
    p.circle(0, 0, 9, STEEL, INK, 2)
    p.add("</g>")


# ---------------------------------------------------------------- 1: the path of tape and film
p = Page("tape-path.svg", 1100, 1010, "Side and top view of a left slot: the tape goes in from outside, the film turns back over the slot to the peeler")
K, X, Z = 4.1, lambda x: 50 + (330 - x) * 4.1, lambda z: 395 - z * 4.1
p.text(40, 44, "The path of a tape: left side, slots 1 to 26", 26, weight=700)
p.text(40, 74, "Cut open and seen from the front of the YY1. The right side is the mirror image.", 17, DIM)
# reel, cut off below
p.add(f'<clipPath id="c"><rect x="0" y="90" width="1100" height="525"/></clipPath><g clip-path="url(#c)">')
rx, rz = 155, -129
p.circle(X(rx), Z(rz), 89 * K, "#eef3f7", "#9aa7b2", 3); p.circle(X(rx), Z(rz), 80 * K, "#e3d3ae", "#b59f6d", 2)
p.add("</g>")
# the slot block
p.path(f"M{X(246)},{Z(0)} V{Z(21)} H{X(236)} V{Z(14)} H{X(195.5)} V{Z(21)} H{X(153)} V{Z(14)} H{X(121)} V{Z(21)} H{X(113)} L{X(106)},{Z(14)} V{Z(0)} Z", INK, 2, BLACK)
p.rect(X(246) - 1, Z(15.5), X(112), Z(9.5), "#fff")                       # the channel the tape lies in
p.path(f"M{X(232)},{Z(5)} L{X(205)},{Z(6)} L{X(180)},{Z(10)} L{X(128)},{Z(10.3)}", "#8d99a3", 5)
p.circle(X(232), Z(5), 5, STEEL, INK, 1.5)
# tape: up from the reel and in
tx = 270
p.path(f"M{X(tx - 3)},{Z(-54)} C{X(tx + 4)},{Z(-20)} {X(276)},{Z(12.5)} {X(246)},{Z(12.5)} H{X(116)}", "#8a7240", 12)
p.path(f"M{X(tx - 3)},{Z(-54)} C{X(tx + 4)},{Z(-20)} {X(276)},{Z(12.5)} {X(246)},{Z(12.5)} H{X(116)}", CARRIER, 9)
for i in range(6):
    p.rect(X(149 - i * 6), Z(15.4), X(146.5 - i * 6), Z(13.6), INK)
# Y rail above
p.rect(X(245.6), Z(69), X(230.6), Z(58), STEEL, INK, 2); p.rect(X(229), Z(66), X(226), Z(50), "#a4552a")
# peeler: driven wheel on its rod, arm above it
wx, wz = 283, 36
p.wheel(X(wx), Z(wz) + 24, 22, "#8f979e"); p.circle(X(wx), Z(wz) + 24, 7, STEEL, INK, 1.5)
# film: up at the edge of the second window, back over the middle, under the rail, through the wheels
film = f"M{X(150)},{Z(14.6)} C{X(141)},{Z(16)} {X(142)},{Z(25)} {X(156)},{Z(24)} C{X(190)},{Z(23)} {X(215)},{Z(30)} {X(240)},{Z(34)} S{X(270)},{Z(36)} {X(wx)},{Z(wz) } S{X(307)},{Z(33)} {X(311)},{Z(12)}"
p.path(film, "#fff", 9); p.path(film, FILM, 5)
arm(p, X(wx) - 56, Z(wz) - 33)
# needle and nozzle
nx = X(136)
p.path(f"M{nx},{Z(70)} V{Z(25)} l-4,0 l4,22 l4,-22 l-4,0", INK, 5, INK); p.path(f"M{X(127)},{Z(70)} V{Z(32)}", "#666", 11); p.path(f"M{X(127)},{Z(32)} V{Z(24)}", "#666", 5)
p.arrow(f"M{X(tx - 14)},{Z(-46)} C{X(tx - 13)},{Z(-30)} {X(tx - 12)},{Z(-18)} {X(tx - 17)},{Z(-6)}"); p.arrow(f"M{X(178)},{Z(33)} C{X(190)},{Z(33)} {X(205)},{Z(37)} {X(220)},{Z(41)}", GREEN, 4)
p.note(X(222), 135, "Y rail: the film\ngoes under it", (X(233), Z(66)))
p.note(40, 125, "Film peeler,\none arm for each slot", (X(300), Z(47)), frm=(120, 153))
p.note(X(139), 172, "Needle pulls\nthe tape", (nx - 2, Z(45)), "end"); p.note(X(121), 172, "Nozzle\npicks", (X(127) + 5, Z(50)))
p.note(X(184), 478, "Spring strip in the slot. It presses on the tape\nand holds it by friction: the tape has no latch", (X(168), Z(10)), "start")
p.text(X(236), Z(23), "1st window", 15, DIM); p.text(X(192), Z(17) , "solid middle", 15, "#fff"); p.text(X(116), Z(-6), "slot number", 15, DIM, "middle")
p.note(40, 440, "Film side out,\nno twist", (X(tx) + 1, Z(-30)), frm=(145, 445))
p.text(X(rx), 590, "Reel, on the bar under this side", 17, "#5b4c22", "middle", 700)
# top view, same x
T = 700
p.text(40, T - 45, "The same slot from above", 22, weight=700)
p.rect(X(246), T, X(106), T + 150, BLACK, INK, 2)
for a, b in ((236, 195.5), (153, 121)):
    p.rect(X(a), T + 45, X(b), T + 105, "#fff")
def strip(x0, x1, y=T + 53, holes=True):
    p.rect(x0, y, x1, y + 44, CARRIER, "#8a7240", 1.5)
strip(20, X(246)); strip(X(236), X(195.5)); strip(X(153), X(121) - 3)
def holes_parts(a, b, bare):
    k = a
    while k > b:
        p.circle(X(k), T + 62, 3.6, "#fff", "#8a7240", 1)
        p.rect(X(k - 2) - 5, T + 72, X(k - 2) + 5, T + 91, INK if bare else "#8f8260", r=1); k -= 5.2
holes_parts(329, 247, False); holes_parts(234, 198, False); holes_parts(147, 124, True)
p.rect(20, T + 69, X(246), T + 94, FILM); p.o[-1] = p.o[-1].replace("/>", ' opacity=".3"/>')
p.rect(X(236), T + 69, X(195.5), T + 94, FILM); p.o[-1] = p.o[-1].replace("/>", ' opacity=".3"/>')
p.path(f"M{X(151)},{T + 82} C{X(143)},{T + 82} {X(143)},{T + 34} {X(155)},{T + 32} L{X(246)},{T + 24} L20,{T + 14}", "#fff", 20); p.path(f"M{X(151)},{T + 82} C{X(143)},{T + 82} {X(143)},{T + 34} {X(155)},{T + 32} L{X(246)},{T + 24} L20,{T + 14}", FILM, 14, extra='opacity=".75"')
p.text(X(113.5), T + 83, "13", 22, "#fff", "middle", 700)
p.arrow(f"M{X(228)},{T + 128} H{X(165)}", "#1f7a45", 6); p.text(X(160), T + 134, "tape moves", 16, "#fff"); p.text(24, T + 45, "film, back to the peeler", 15, "#1b5f8f")
p.text(30, T + 130, "from the reel", 15, DIM)
p.path(f"M{X(102)},{T + 95} V{T + 30}", INK, 3, extra='marker-end="url(#a1a1a1a)"'); p.text(X(98), T + 24, "back of", 15); p.text(X(98), T + 42, "the YY1", 15)
y = T + 195
p.text(40, y, "Sprocket holes: towards the back on the left side, towards the front on the right side. Parts face up.", 18, weight=700)
p.text(40, y + 30, "The film leaves the tape at the edge of the second window and turns back over the solid middle, so the parts there are bare.", 16)
p.text(40, y + 56, "Slot, rail and reel are placed as in our 3D model. The peeler's shape is simplified, and the lower wheel is drawn from the manual's parts picture.", 14, DIM)
p.text(40, y + 78, "Sources: NeoDen's manual, 4.2 and 5.2; NeoDen USA's loading guide; photos of this machine.", 14, DIM)
p.save()

# ---------------------------------------------------------------- 2: the arm that clicks
p = Page("tape-lock.svg", 1100, 640, "Three steps: release the peeler arm, pass the film between the wheels, push the arm down until it clicks")
p.text(40, 44, "Locking the film: the peeler arm", 26, weight=700)
p.text(40, 74, "Seen from the front, left side. Outside of the machine is on the left, the slots are on the right. Switch off first.", 17, DIM)
for i, (t, deg) in enumerate((("Release the arm", 0), ("Open it, film through", -62), ("Push down: click", 0))):
    x = 40 + i * 350
    p.rect(x, 100, x + 330, 470, "#f7f8f8", "#cfd4d8", 1.5, 10); p.step(x + 34, 140, i + 1, t)
    px, py = x + 150, 290
    wx, wy = px + 56 * 1.25, py + 8 * 1.25
    p.wheel(wx, wy + 60, 28, "#8f979e")
    if i == 1:
        d = f"M{x + 322},{wy + 14} C{wx + 60},{wy + 20} {wx + 30},{wy + 30} {wx},{wy + 30} S{x + 125},{wy + 62} {x + 90},{wy + 122}"
        p.path(d, FILM, 6); p.arrow(f"M{x + 318},{wy + 34} L{wx + 48},{wy + 46}", GREEN, 5)
    if i == 2:
        d = f"M{x + 322},{wy + 14} C{wx + 60},{wy + 18} {wx + 30},{wy + 31} {wx},{wy + 31} S{x + 110},{wy + 50} {x + 70},{wy + 112}"
        p.path(d, FILM, 6)
    arm(p, px, py, deg, 1.25)
    if i == 0:
        p.arrow(f"M{px + 26},{py - 105} V{py - 38}", RED, 8); p.text(px + 42, py - 98, "press here", 17, RED, weight=700)
        p.note(x + 20, 190, "curved end", (px - 88, py - 48), frm=(x + 52, 197)); p.note(x + 250, 408, "driven\nwheel", (wx + 16, wy + 74), frm=(x + 262, 393)); p.note(x + 256, 226, "toothed\nwheel", (wx + 16, wy - 18), frm=(x + 270, 252))
    if i == 1:
        p.arrow(f"M{px + 98},{py - 20} Q{px + 104},{py - 74} {px + 74},{py - 104}", RED, 6)
        p.text(x + 176, 418, "film lies between\nthe two wheels", 16)
    if i == 2:
        p.arrow(f"M{px + 40},{py - 105} V{py - 38}", RED, 8); p.text(px + 58, py - 84, "until it clicks", 17, RED, weight=700)
        p.text(x + 176, 418, "a tail of 2 to 3 cm\nhangs out below", 16)
y = 510
p.text(40, y, "Good:", 17, GREEN, weight=700); p.text(100, y, "film flat and in line with its slot, no slack over the slot, arm level with its neighbours.", 17)
p.text(40, y + 28, "Bad:", 17, RED, weight=700); p.text(100, y + 28, "film twisted, folded, or caught beside the wheel; arm standing higher than the row.", 17)
p.text(40, y + 62, "Not confirmed: where to press is from NeoDen's manual, page 26; the open position is from NeoDen USA's photos. How the catch works inside is", 14, DIM)
p.text(40, y + 82, "not shown anywhere, so the shape is simplified. If your arm moves differently, trust the machine and don't force it.", 14, DIM)
p.save()

# ---------------------------------------------------------------- 3: with a film extender
p = Page("tape-extender.svg", 1100, 1150, "Five steps to load a tape with a cover film extender, so no parts are lost")
p.text(40, 44, "Loading with a film extender, so no parts are lost", 26, weight=700)
p.text(40, 74, "The extender is a strip of plain film with one sticky end. It makes the cover film longer, not the tape.", 17, DIM)

def carrier(x0, x1, y, bare=0, film=True, h=46):
    """A tape from above, its open end on the right."""
    p.rect(x0, y, x1, y + h, CARRIER, "#8a7240", 1.5)
    x = x0 + 12
    while x <= x1:
        p.circle(x, y + 9, 4, "#fff" if x < x1 else "#f7f8f8", "#8a7240", 1)
        if x + 10 < x1 - 7: p.rect(x + 5, y + 20, x + 15, y + 38, INK, r=1)
        x += 21
    if film:
        p.rect(x0, y + 16, x1 - bare, y + 42, FILM); p.o[-1] = p.o[-1].replace("/>", ' opacity=".35"/>')

def panel(y, h, n, s):
    p.rect(40, y, 1060, y + h, "#f7f8f8", "#cfd4d8", 1.5, 10); p.step(74, y + 38, n, s)

panel(95, 150, 1, "Cut the tape straight through a sprocket hole")
carrier(80, 512, 160); p.path("M512,146 V222", RED, 3, extra='stroke-dasharray="9 6"'); p.text(530, 176, "The cut leaves half a hole at the end.\nKeep the cover film stuck on.", 16)
panel(260, 150, 2, "Stick the extender on top of the cover film")
carrier(80, 512, 325); p.rect(430, 341, 512, 367, EXT, "#9a7000", 1.5); p.rect(512, 343, 1000, 365, "#cfe6f5", FILM, 1.5)
p.text(800, 326, "plain film, trim it later", 16, anchor="middle"); p.note(530, 394, "sticky end: level with the end of the tape, off the holes, pressed down firmly", (471, 356), size=15)
panel(425, 170, 3, "Lift the extender: the cover film starts to peel")
# side view
p.rect(80, 540, 507, 556, CARRIER, "#8a7240", 1.5)
for i in range(20): p.rect(92 + i * 21, 541, 102 + i * 21, 549, INK)
p.path("M80,536 H468", FILM, 5); p.path("M468,536 C500,534 506,512 486,502", FILM, 5); p.path("M486,502 C470,494 440,492 300,492", "#8cc3e6", 5); p.path("M488,503 C478,496 462,494 444,493", EXT, 6)
p.arrow("M330,514 H250"); p.text(530, 498, "Side view. Turn it back flat over the tape and pull gently,\nonly a few mm: just past the glue. Don't let it spring,\nor parts jump out.", 16)
panel(610, 190, 4, "Slide the tape in and bring the extender up through the second window")
yy = 730
p.rect(250, yy - 22, 900, yy + 40, BLACK, INK, 2); p.rect(250, yy, 900, yy + 18, "#fff"); p.rect(300, yy - 23, 480, yy, "#fff"); p.rect(700, yy - 23, 850, yy, "#fff")
p.rect(80, yy + 3, 735, yy + 15, CARRIER, "#8a7240", 1.5)
p.path(f"M80,{yy + 1} H714", FILM, 4); p.path(f"M714,{yy + 1} C735,{yy - 2} 738,{yy - 28} 712,{yy - 33}", EXT, 6); p.path(f"M712,{yy - 33} C660,{yy - 38} 400,{yy - 40} 250,{yy - 44} L90,{yy - 50}", "#8cc3e6", 5)
p.arrow(f"M230,{yy - 24} H150", GREEN, 4); p.text(62, yy + 40, "extender: to the peeler,\nunder the Y rail", 15, "#1b5f8f"); p.text(590, yy - 6, "solid middle", 15, "#fff", "middle"); p.text(390, yy + 62, "1st window", 15, DIM, "middle"); p.text(775, yy + 62, "2nd window", 15, DIM, "middle")
p.text(915, yy - 6, "Only the end\nof the tape\nreaches here", 15)
panel(815, 145, 5, "Thread it, click the arm down, trim it, test it")
p.text(74, 886, "Pass the extender through the peeler as if it were film. Push the arm down until it clicks. Cut it 2 to 3 cm past the wheels.\nPull out the slack. Then on the web page: Go to slot, save; Check hole, save; Forward one part, twice.\nWatch the sticky joint as it goes through the wheels.", 16)
y = 995
p.text(40, y, "What it saves", 19, weight=700)
p.text(40, y + 27, "Without one, 15 to 20 cm of cover film has to be peeled by hand first. That loses 40 to 50 parts on a 4 mm tape, or 75 to 100 on a 2 mm one.", 16)
p.text(40, y + 62, "Not a splice", 19, weight=700)
p.text(40, y + 89, "Splice tape joins two carrier tapes end to end, with the sprocket holes exactly 4 mm apart across the joint. The YY1 doesn't need that to load.", 16)
p.text(40, y + 124, "Not tried on this YY1. Steps 1 to 3 follow Opulo's guide for its own feeder; the 15 to 20 cm come from our 3D model.", 14, DIM)
p.save()
