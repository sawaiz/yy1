"""Writes tape-feeder-steps.json: the YY1's tape slot and film peeler as a SolidCraft assembly, three slots wide.

    python3 make_steps.py [--extender] [--cutaway] [--loose-clips]
    solidcraft-cli run tape-feeder-steps.json --save tape-feeder.sc --out tape-feeder.step

test.py checks the fit and the movements, render.py makes the pictures.

Left side of the machine, in the machine model's millimetres: x from the centre (negative is left), y to the back, z up from the
bed. M = placed as measured in model/yy1_model.py, P = shape read from photos, U = measured on the real part, G = guessed so that the parts work together.
"""
import json
import sys
from math import atan2, cos, degrees, hypot, pi, radians, sin
from pathlib import Path

PITCH, SLOTS = 12.0, (-1, 0, 1)             # M: slots 11 to 13 are 12 mm apart. The middle one, y = 0, has the tape
# U = traced from the user's photo of a loose arm beside a ruler, on the plane of its upper face: good to about 0.3 mm
CLIPS, ROD_R, WHEEL, DRUM, FLANGE = 15.6, 4.0, 7.8, 8.1, 10.6    # U: between the two clips; radii of rod, toothed wheel and spool
ARM_IDLE = (-17.11, -23.35)                 # U: the toothed wheel, from the lower rod
BODY = [(10.15, -19.16), (10.41, -18.42), (8.04, -11.84), (7.9, -9.28), (7.73, -1.53), (7.55, 6.22), (7.51, 11.4), (7.75, 17.98), (7.7, 19.91), (8.72,
    22.87), (9.62, 25.79), (9.66, 29.31), (8.98, 30.1), (7.31, 30.41), (6.12, 29.73), (5.21, 27.2), (4.2, 25.28), (2.53, 23.78), (0.31, 22.73),
    (-1.47, 22.22), (-3.6, 21.98), (-4.45, 21.81), (-4.93, 20.99), (-4.76, 20.14), (-2.51, 11.33), (-3.64, 10.14), (-4.23, 8.5), (-4.15, 6.84),
    (-3.33, 4.92), (-2.75, -3.98), (-4.25, -4.52), (-4.69, -5.85), (-3.74, -6.68), (-0.86, -6.69), (2.4, -6.69), (3.16, -7.33), (2.87, -8.35), (1.21,
    -8.81), (-3.38, -8.77), (-13.1, -8.99), (-17.35, -8.82), (-18.82, -9.09), (-19.96, -10.28), (-20.09, -11.76), (-12.44, -10.84), (-6.56, -10.82),
    (-1.97, -10.87), (0.52, -11.27), (2.88, -12.38), (4.55, -14.13), (5.7, -16.59), (6.82, -19.71), (7.61, -20.08)]
CHEEK = [(-12.44, -10.84), (-13.87, -11.22), (-14.31, -12.55), (-14.15, -21.76), (-14.48, -24.49), (-16.2, -25.89), (-18.47, -25.79), (-19.87, -24.07),
    (-20.25, -22.64), (-20.09, -11.76), (-19.96, -10.28), (-18.82, -9.09), (-17.35, -8.82), (-13.1, -8.99)]
# M: the rack's end plate, but its photo made the rods 14.3 mm apart. Stretched about its middle to the clips' 15.6 mm, the driven
# axle comes out within 1 mm of where the two wheels touch. It is placed where they do.
ROD_B = (310.6, 52.9)
ROD_A = (ROD_B[0], ROD_B[1] + CLIPS)
IDLE = (ROD_B[0] + ARM_IDLE[0], ROD_B[1] + ARM_IDLE[1])
FILM, TAPE = .1, .9                         # film drawn thicker than its real 0.05 to 0.06
_d = hypot(1.4, 17)
AXLE = (IDLE[0] - 1.4 / _d * (WHEEL + DRUM + FILM), IDLE[1] - 17 / _d * (WHEEL + DRUM + FILM))
GRIP = ROD_R + (.05 if "--loose-clips" in sys.argv else -.15)                          # G: the clips' mouths, a little narrower than the rods. Too small to read from photos
ROOF, CEIL = 21.0, 14.0                     # M: top of the slot block, and the underside of its roof
WIN1, WIN2, END = (195.5, 236), (121, 153), 246      # M: the two windows and the block's outer end
PICK, HOLE_Y, PART_Y = 137.0, 2.25, -1.25   # hole and part from the tape's middle: EIA-481, 3.5 mm apart, holes to the back
ARM, SIDE = 11.4, 1.5                       # G: arm width in a 12 mm pitch, and its fork's cheeks

out = []
add = lambda command, **p: out.append({"command": command, "params": p})
P = lambda pts: [[round(-x, 4), round(-z, 4)] for x, z in pts]             # side view to sketch on XZ
arc = lambda c, r, a, b, n=16: [(c[0] + r * cos(radians(a + (b - a) * i / n)), c[1] + r * sin(radians(a + (b - a) * i / n))) for i in range(n + 1)]
components = {}
EXTENDER = "--extender" in sys.argv             # the cover film lengthened with a film extender
CUT = "--cutaway" in sys.argv                   # everything in front of the film cut off, to look inside


def body(name, comp, color):
    components.setdefault(comp, []).append((name, color))
    return name


def prism(name, pts, y0, y1, op="new", targets=None):
    """A side view outline, pushed from y0 to y1."""
    add("sketch.create", plane="XZ", name=f"{name} outline {len(out)}")
    add("sketch.line", points=P(pts), closed=True)
    add("sketch.finish")
    p = {"distance": round(y1 - y0, 4), "start_offset": round(y0, 4), "operation": op, "name": f"{name} {len(out)}"}
    if op == "new": p["body_name"] = name
    else: p["targets"] = [targets or name]
    add("solid.extrude", **p)


def box(name, x0, x1, y0, y1, z0, z1, op="new", targets=None):
    p = dict(corner=[-x1, y0, z0], length=round(x1 - x0, 4), width=round(y1 - y0, 4), height=round(z1 - z0, 4), operation=op, name=f"{name} {len(out)}")
    if op == "new": p["body_name"] = name
    else: p["targets"] = [targets or name]
    add("solid.box", **p)


def rod(name, at, r, y0, y1, op="new", targets=None):
    p = dict(base=[-at[0], y0, at[1]], axis=[0, 1, 0], diameter=2 * r, height=round(y1 - y0, 4), operation=op, name=f"{name} {len(out)}")
    if op == "new": p["body_name"] = name
    else: p["targets"] = [targets or name]
    add("solid.cylinder", **p)


def ribbon(pts, t):
    """A strip of thickness t on the left of a line through pts."""
    n = []
    for i in range(len(pts)):
        a, b = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
        d = hypot(b[0] - a[0], b[1] - a[1]); n.append(((a[1] - b[1]) / d * t, (b[0] - a[0]) / d * t))
    return pts + [(p[0] + q[0], p[1] + q[1]) for p, q in zip(pts, n)][::-1]


def length(pts):
    return sum(hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def bezier(a, b, c, d, n=24):
    return [tuple(a[k] * (1 - t) ** 3 + 3 * b[k] * t * (1 - t) ** 2 + 3 * c[k] * t * t * (1 - t) + d[k] * t ** 3 for k in (0, 1)) for t in (i / n for i in range(n + 1))]


# ---- the slot block: three slots of it
half = PITCH * 1.5
b = body("Slot block", "Slot block", "#26282b")
box(b, 111, END, -half, half, 0, ROOF)
prism(b, [(110, 14), (110, 22), (119, 22)], -half, half, "cut")                 # the sloping edge with the numbers
for s in SLOTS:
    y = s * PITCH
    box(b, 109, END + 1, y - 4.2, y + 4.2, 12.6, CEIL, "cut")                    # channel the tape slides in; open inside, or used tape would jam
    box(b, 124, 236, y - 3, y + 3, 4.5, 12.7, "cut")                             # room for the spring strip
    for a in (WIN1, WIN2): box(b, *a, y - 4.2, y + 4.2, CEIL - .1, ROOF + 1, "cut")
for s in SLOTS:                                                                  # P: strip held by a screw, seen in the outer window
    y, n = s * PITCH, f"Spring strip {s + 2}"
    body(n, "Slot block", "#c9ced3")
    prism(n, ribbon([(128, 9.2), (135, 11.4), (160, 11.4), (196, 6.6), (208, 4.6), (232, 4.6)], .5), y - 2.6, y + 2.6)
    body(f"Damping pad {s + 2}", "Slot block", "#3b3f44")
    box(f"Damping pad {s + 2}", 136, 159, y - 2.6, y + 2.6, 11.95, CEIL - FILM - TAPE)
    body(f"Strip screw {s + 2}", "Slot block", "#17181a")
    add("solid.cylinder", base=[-220, y, 5.15], axis=[0, 0, 1], diameter=4.4, height=1.6, operation="new", name=f"Strip screw {s + 2}", body_name=f"Strip screw {s + 2}")

# ---- the tape: a flat length that moves, and the bend down to the reel
z1 = CEIL - FILM; z0 = z1 - TAPE
t = body("Carrier tape", "Tape", "#d9c49a")
add("sketch.create", plane="XY", offset=z0 + .1, name="Tape outline")
add("sketch.line", points=[[-END, -4], [-119, -4], [-119, 4], [-END, 4]], closed=True)
k = [PICK + 4 * i for i in range(-4, 27)]                                        # 4 mm between parts and between holes
for x in k:
    if 120.5 < x - 2 < END - 1: add("sketch.circle.center", center=[-(x - 2), HOLE_Y], radius=.75)
for x in k:
    if 120.5 < x < END - 1: add("sketch.line", points=[[-x - .55, PART_Y - .95], [-x + .55, PART_Y - .95], [-x + .55, PART_Y + .95], [-x - .55, PART_Y + .95]], closed=True)
add("sketch.finish")
add("solid.extrude", distance=TAPE - .1, operation="new", name="Tape strip", body_name=t)
box(t, 119, END, -4, 1.3, z0, z0 + .15, "join")                                  # the pockets' floor, clear of the holes
leds = [x for x in k if 120.5 < x < END - 1 and x >= PICK]
for i, x in enumerate(leds):
    n = body(f"LED {i + 1}", "Tape", "#c5281c")
    box(n, x - .4, x + .4, PART_Y - .8, PART_Y + .8, z0 + .16, z0 + .76)
bend = bezier((END + 4.2, z0), (268, z0), (281, -4), (278, -52)) + bezier((278, -52), (273, -130), (230, -189), (155, -189))[1:]
body("Tape from the reel", "Reel", "#d9c49a")
prism("Tape from the reel", ribbon(bend, TAPE), -4, 4)
body("Reel", "Reel", "#e8edf1"); body("Wound tape", "Reel", "#cbb58a"); body("Reel bar", "Reel", "#b9bec3")
rod("Reel", (155, -129), 89, -5.7, -4.5); rod("Reel", (155, -129), 89, 4.5, 5.7, "join"); rod("Reel", (155, -129), 30, -4.6, 4.6, "join")
rod("Wound tape", (155, -129), 59.9, -4, 4); rod("Wound tape", (155, -129), 30.1, -5, 5, "cut")
rod("Reel", (155, -129), 6.6, -6, 6, "cut"); rod("Reel bar", (155, -129), 5, -60, 60)

# ---- the cover film: on the tape, up at the second window, back over the roof, through the wheels
# The line is the film's underside while it lies on the tape. After the fold that side faces up.
FY, EDGE, TOP = (-3.9, 1.35), WIN2[1] - 1, ROOF + .02 + FILM                      # 5.3 mm wide, off the holes
NIP = degrees(atan2(AXLE[1] - IDLE[1], AXLE[0] - IDLE[0]))                       # from the idle wheel to the driven one
over = [(END, TOP)]                                                              # then straight to where the wheels pinch it
tail = arc(AXLE, DRUM + FILM, NIP + 180, 62, 12)
tail.append((tail[-1][0] + 25 * cos(radians(-28)), tail[-1][1] + 25 * sin(radians(-28))))
top = TOP + (FILM if EXTENDER else 0)
fold = arc((EDGE, (z1 + top) / 2), (top - z1) / 2, 270, 90, 20)                  # around the window's edge
free = fold[10:] + over + tail[:1]                                                          # from the fold to the wheels
body("Cover film", "Cover film", "#3f9ad6")
if EXTENDER:
    prism("Cover film", ribbon([(END, z1)] + fold + [(EDGE + 14, top)], -FILM), *FY)
    body("Film extender", "Cover film", "#e8a800")                               # stuck on the film's top, so inside the fold
    prism("Film extender", ribbon(arc((EDGE, (z1 + top) / 2), (top - z1) / 2 - FILM, 180, 90, 10) + over + tail, -FILM), *FY)
else:
    prism("Cover film", ribbon([(END, z1)] + fold + over + tail, -FILM), *FY)

# ---- rail, and the rack with its rods
body("Y rail", "Y rail", "#aeb4b9"); box("Y rail", 230.6, 245.6, -45, 45, 58, 69.1)
body("Belt", "Y rail", "#8a4527"); box("Belt", 226.2, 228, -45, 45, 50, 60)
rack = "Rack"
body("Rack plate", rack, "#efe8d6")
prism("Rack plate", [(256, 86), (288, 90), (308, 85), (319, 72), (320, 24), (313, 8), (262, -45), (256, -45)], -23.5, -21)
rod("Rack plate", AXLE, 5, -24, -20, "cut")
for n, at, r in (("Lower rod", ROD_B, ROD_R),):
    body(n, rack, "#b9bec3"); rod(n, at, r, -21, 26)
body("Upper rod", "Upper rod", "#b9bec3"); rod("Upper rod", ROD_A, ROD_R, -21, 26)


# ---- toothed wheels
def toothed(name, at, r, y0, y1, n=42):
    prism(name, [(at[0] + q * cos(pi * i / n), at[1] + q * sin(pi * i / n)) for i in range(2 * n) for q in [r if i % 2 else r - .8]], y0, y1)


def spool(name, comp, y):                                                      # U: a drum with flanges, driven through a slip ring inside
    body(name, comp, "#f2efe6"); toothed(name, AXLE, DRUM, y - 4.6, y + 4.6, 36)
    for a in (y - 5.6, y + 4.6): rod(name, AXLE, FLANGE, a, a + 1, "join")
    rod(name, AXLE, 3.6, y - 6, y + 6, "cut")
    for i in range(3):
        t = radians(90 + 120 * i); x, z = AXLE[0] + 6 * cos(t), AXLE[1] + 6 * sin(t)
        n = body(f"{name} screw {i + 1}", comp, "#8d9297"); rod(n, (x, z), 1, y - 5.75, y - 5.6)


spool("Spool", "Driven wheel", 0)
for s in (-1, 1): spool(f"Spool {s + 2}", "Driven wheel", s * PITCH)
body("Driven axle", "Driven wheel", "#b9bec3"); rod("Driven axle", AXLE, 3.6, -28, 26)


# ---- the peeler arm: two clips on two rods, a fork with the toothed wheel, a curved end to press
def arm(name, comp, y):
    h = ARM / 2
    body(name, comp, "#f6f3ea")
    put = lambda pts: [(ROD_B[0] + x, ROD_B[1] + z) for x, z in pts]
    prism(name, put(BODY), y - h, y + h)
    for a, c in ((y - h, y - h + SIDE), (y + h - SIDE, y + h)): prism(name, put(CHEEK), a, c, "join")
    for c in (ROD_A, ROD_B):
        rod(name, c, ROD_R + .05, y - h - 1, y + h + 1, "cut")
        prism(name, [(c[0], c[1] - GRIP), (c[0] - 9, c[1] - GRIP), (c[0] - 9, c[1] + GRIP), (c[0], c[1] + GRIP)], y - h - 1, y + h + 1, "cut")
    rod(name, IDLE, 1.6, y - h - 1, y + h + 1, "cut")
    n = f"Toothed wheel{name[10:]}"
    body(n, "Toothed wheel" if y == 0 else comp, "#ffffff")
    toothed(n, IDLE, WHEEL, y - 4, y + 4); rod(n, IDLE, 1.5, y - h, y + h, "join")


arm("Peeler arm", "Peeler arm", 0)
arm("Peeler arm, slot 1", "Neighbour arms", -PITCH); arm("Peeler arm, slot 3", "Neighbour arms", PITCH)

# ---- needle and nozzle, raised
hx = PICK - 6                               # one hole further on, so both can be shown; in use they take turns
body("Needle", "Needle", "#777d83")
add("solid.cylinder", base=[-hx, HOLE_Y, 24], axis=[0, 0, 1], diameter=1.1, height=30, operation="new", name="Needle", body_name="Needle")
body("Nozzle", "Nozzle", "#2f3336")
add("solid.cone", base=[-PICK, PART_Y, 26], axis=[0, 0, 1], radius=.7, top_radius=2.5, height=9, operation="new", name="Nozzle tip", body_name="Nozzle")
add("solid.cylinder", base=[-PICK, PART_Y, 34.9], axis=[0, 0, 1], diameter=8, height=20, operation="join", name="Nozzle holder", targets=["Nozzle"])

if CUT:
    for n in ("Slot block", "Peeler arm", "Spool"): box("Cutaway", 100, 330, -20, -3.95, -5, 110, "cut", n)
    box("Cutaway below", 100, 330, -5, -2.7, -5, 12.6, "cut", "Slot block")

# ---- put together
for i, (c, bodies) in enumerate(components.items()):
    add("component.create", name=c, parent="root", activate=False)
    add("component.move_bodies", bodies=[n for n, _ in bodies], component=c)
    for n, col in bodies: add("appearance.assign", bodies=[n], color=col)
fixed = ["Slot block", "Reel", "Cover film", "Y rail", "Rack", "Upper rod", "Neighbour arms", "Nozzle"]
for c in components: add("occurrence.ground", occurrence=c + ":1", grounded=c in fixed)
at = lambda occ, p, z: {"occurrence": occ + ":1", "point": p, "z": z}
def joint(kind, name, a, b, p, z, limits): add("joint.as_built", type=kind, a=a + ":1", b=b + ":1", at=at(b, p, z), name=name, limits=[limits])
joint("revolute", "Arm hinge", "Rack", "Peeler arm", [-ROD_B[0], 0, ROD_B[1]], [0, 1, 0], [-105, 0])
joint("revolute", "Idle spin", "Peeler arm", "Toothed wheel", [-IDLE[0], 0, IDLE[1]], [0, 1, 0], None)
joint("revolute", "Motor", "Rack", "Driven wheel", [-AXLE[0], 0, AXLE[1]], [0, 1, 0], None)
joint("slider", "Tape feed", "Slot block", "Tape", [-PICK, 0, z0], [1, 0, 0], [-8, 8])
joint("slider", "Needle down", "Slot block", "Needle", [-hx, HOLE_Y, 24], [0, 0, -1], [0, 12])

if __name__ == "__main__":
    out_file = next((a for a in sys.argv[1:] if a.endswith(".json")), Path(__file__).parent / "tape-feeder-steps.json")
    Path(out_file).write_text(json.dumps({"commands": out}, indent=0) + "\n")
    print("wheel radius %.2f mm; film from the second window to the wheels %.0f mm, 25 mm past them %.0f mm" % (WHEEL, length(free), length(free + tail[1:])))
