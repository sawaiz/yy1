"""Draws docs/images/pi-debug-wiring.svg: the YY1's debug holes to the Pi's 40-pin header."""
from pathlib import Path
D, C, G = "#e3b505", "#e8710a", "#222"
o = []
def text(x, y, s, size=17, color="#1a1a1a", anchor="start", weight=400):
    o.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')
def wire(points, color, width=7):
    p = " ".join(f"{x},{y}" for x, y in points)
    o.append(f'<polyline points="{p}" fill="none" stroke="#fff" stroke-width="{width + 8}"/><polyline points="{p}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"/>')
X = lambda pin: 100 + 40 * ((pin - 1) // 2)
Y = lambda pin: 380 if pin % 2 == 0 else 420
text(40, 42, "YY1 debug holes to the Raspberry Pi Zero", 25, weight=700)
o.append('<rect x="300" y="70" width="380" height="90" rx="8" fill="#1d5c3a"/>')
text(316, 96, "YY1 main board", 16, "#fff")
o.append('<rect x="40" y="345" width="920" height="235" rx="22" fill="#1d5c3a"/><rect x="78" y="358" width="804" height="84" rx="6" fill="#111"/>')
wire([(420, 130), (420, 380)], D); wire([(500, 130), (500, 380)], C); wire([(580, 130), (580, 310), (460, 310), (460, 380)], G)
for x, n in ((420, "D"), (500, "C"), (580, "G")):
    o.append(f'<circle cx="{x}" cy="130" r="13" fill="#d9b44a" stroke="#fff" stroke-width="2"/>'); text(x + 20, 137, n, 21, "#fff", weight=700)
for x in (420, 500):
    o.append(f'<rect x="{x - 13}" y="200" width="26" height="62" rx="6" fill="#f3e3c3" stroke="#555" stroke-width="2"/>')
text(395, 226, "100 Ω", 17, anchor="end"); text(395, 247, "in each", 14, "#555", "end"); text(525, 236, "100 Ω", 17)
used = {18: (D, "#111"), 22: (C, "#111"), 20: (G, "#fff")}
for pin in range(1, 41):
    fill, ink = used.get(pin, ("#a33" if pin in (1, 2, 4, 17) else "#555", "#fff"))
    o.append(f'<circle cx="{X(pin)}" cy="{Y(pin)}" r="{18 if pin in used else 15}" fill="{fill}" stroke="#fff" stroke-width="{4 if pin in used else 1}"/>')
    text(X(pin), Y(pin) + 5, pin, 15, ink, "middle", 700 if pin in used else 400)
o.append('<rect x="28" y="470" width="58" height="80" rx="5" fill="#bbb"/>'); text(57, 516, "SD card", 13, anchor="middle")
text(110, 480, "Pins 1 and 2 are at the SD card end.", 17, "#fff")
text(110, 508, "18, 20 and 22 are next to each other, in the row along the board's edge.", 17, "#fff")
text(110, 536, "Red pins (1, 2, 4, 17) carry power. Leave them empty. Pin 17 is right beside 18.", 17, "#fff")
for y, color, a, b in ((100, D, "D  to  pin 18", "GPIO24"), (150, C, "C  to  pin 22", "GPIO25"), (200, G, "G  to  pin 20", "Ground, no resistor")):
    o.append(f'<rect x="725" y="{y - 14}" width="34" height="9" fill="{color}"/>'); text(772, y, a, 19, weight=700); text(772, y + 20, b, 15, "#555")
text(605, 290, "C and G swap sides on the way:", 15, "#333"); text(605, 310, "the holes run D C G, the pins D G C.", 15, "#333")
text(40, 612, "Both switched off while wiring. Keep the wires under 15 cm. Power the Pi from its own USB supply.", 17)
text(40, 638, "Colours match the Debug Probe's wires. Unplug the probe first: never connect both. Not yet tried on a real board.", 15, "#555")
Path(__file__).parents[2].joinpath("docs/images/pi-debug-wiring.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 660" font-family="Helvetica, Arial, sans-serif" role="img" aria-label="D to Pi pin 18, C to pin 22, G to pin 20"><rect width="1000" height="660" fill="#fff"/>' + "".join(o) + "</svg>\n")
