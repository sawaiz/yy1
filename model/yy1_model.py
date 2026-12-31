"""Dimensioned 3D model of the NeoDen YY1, built from photos. Units: mm.

x: right seen from the front, 0 = machine centre. y: towards the back.
z: up, 0 = top of the bed. Sizes were solved from photos and a walk-round video of SN 1645, scaled
by the 40 mm bolt pitch of the Y rails (assumed MGN15).

  blender -b --factory-startup -P yy1_model.py -- OUTDIR [render]

Slots, board, up-camera, tray and head spacing come from the machine itself (measured.json).

Confidence of each part: "machine" = read on the real machine, "measured" = located in two or more photos,
"single" = one photo plus a known plane, "estimate" = guessed shape or size.
"""
import bpy, json, math, os, sys
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from fit_machine import M, OFF       # what the machine measured, and how its coordinates lie in this model
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [HERE]
OUT = argv[0]
PITCH = 40.0
C = dict(cream=(.80, .76, .66, 1), black=(.025, .025, .028, 1), dark=(.07, .07, .08, 1), steel=(.45, .45, .47, 1),
         alu=(.62, .60, .57, 1), white=(.88, .87, .84, 1), blue=(.25, .62, .78, 1), pink=(.70, .02, .30, 1),
         pcb=(.02, .28, .14, 1), glass=(.10, .10, .12, 1), smoke=(.12, .13, .17, .28), grey=(.27, .27, .28, 1),
         belt=(.23, .07, .03, 1), ivory=(.85, .72, .50, 1), led=(1, .85, .30, 1), hose=(.72, .72, .68, 1), brass=(.6, .42, .12, 1), teal=(.02, .33, .30, 1))
PARTS = []


def mat(c):
    m = bpy.data.materials.get(c)
    if not m:
        m = bpy.data.materials.new(c); m.diffuse_color = C[c]; m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = C[c]; b.inputs["Roughness"].default_value = .5
        b.inputs["Alpha"].default_value = C[c][3]
    return m


def mesh(name, v, f, c, group, conf):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(p) for p in v], [], f); me.update()
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); me.materials.append(mat(c))
    col = bpy.data.collections.get(group)
    if not col:
        col = bpy.data.collections.new(group); bpy.context.scene.collection.children.link(col)
    col.objects.link(o); o["confidence"] = conf; PARTS.append((o, c, group, conf)); return o


def prism(name, poly, axis, a, b, c, group, conf="measured"):
    """Extrude a polygon along an axis. poly is (x,z) for y, (y,z) for x, (x,y) for z."""
    put = {"x": lambda p, t: (t, p[0], p[1]), "y": lambda p, t: (p[0], t, p[1]), "z": lambda p, t: (p[0], p[1], t)}[axis]
    n = len(poly); v = [put(p, a) for p in poly] + [put(p, b) for p in poly]
    f = [list(range(n)), list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    return mesh(name, v, f, c, group, conf)


def box(name, x0, x1, y0, y1, z0, z1, c, group, conf="measured"):
    return prism(name, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "z", z0, z1, c, group, conf)


def cyl(name, axis, p, r, a, b, c, group, conf="measured", n=28):
    return prism(name, [(p[0] + r * math.cos(2 * math.pi * i / n), p[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)],
                 axis, a, b, c, group, conf)


def tilted(name, x0, x1, top, bot, thick, c, group, conf="measured"):
    """Panel spanning x, between two (y,z) edges, `thick` deep behind its face."""
    d = Vector((bot[0] - top[0], bot[1] - top[1])).normalized(); n = Vector((-d.y, d.x))
    if n.x < 0: n = -n
    q = [top, bot, (bot[0] + n.x * thick, bot[1] + n.y * thick), (top[0] + n.x * thick, top[1] + n.y * thick)]
    return prism(name, q, "x", x0, x1, c, group, conf)


def tube(name, pts, r, c, group, conf):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 3; cu.resolution_u = 8
    s = cu.splines.new("BEZIER"); s.bezier_points.add(len(pts) - 1)
    for b, p in zip(s.bezier_points, pts):
        b.co = p; b.handle_left_type = b.handle_right_type = "AUTO"
    t = bpy.data.objects.new("tmp", cu); bpy.context.scene.collection.objects.link(t)
    me = bpy.data.meshes.new_from_object(t.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    v = [p.co[:] for p in me.vertices]; f = [list(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(t); return mesh(name, v, f, c, group, conf)


for o in list(bpy.data.objects): bpy.data.objects.remove(o)

# ---- body
g = "Body"
front = [(-249, 0), (249, 0), (249, -220), (199, -220), (155, -198), (-155, -198), (-199, -220), (-249, -220)]
prism("front panel", front, "y", -8, -6, "cream", g)
box("bed", -249, 249, -8, 480, -2, 0, "cream", g)
for s in (-1, 1):
    # the sides are open bays: a black inner wall, a reel rod from front to back, a slotted rail along the floor
    X = lambda a, b: sorted((s * a, s * b))
    box(f"bay inner wall {s}", *X(60, 62), -6, 395, -198, -2, "dark", g, "estimate")
    box(f"bay lower rail {s}", *X(243, 249), -6, 480, -220, -208, "black", g, "estimate")
    cyl(f"reel rod {s}", "y", (s * 155, -129), 5, -10, 478 if s < 0 else 400, "steel", g, "single")
    box(f"slotted rail {s}", *X(66, 72), 10, 300, -198, -186, "black", g, "estimate")
    for y in (25, 440): box(f"foot {s} {y}", *sorted((s * 205, s * 240)), y - 15, y + 15, -235, -218, "black", g, "estimate")
    for z in (-61.5, -179): cyl(f"panel screw {s} {z}", "y", (s * 238.5, z), 4.5, -11, -8, "steel", g)
box("floor", -243, 243, -6, 480, -200, -198, "dark", g, "estimate")
# back panel around the electronics opening
ox0, ox1, oz0, oz1 = -108, 209, -158, -65  # measured from the rear video
box("back panel left", -249, ox0, 478, 480, -199, 0, "cream", g, "measured")
box("back panel right", ox1, 249, 478, 480, -199, 0, "cream", g, "measured")
box("back panel top", ox0, ox1, 478, 480, oz1, 0, "cream", g, "measured")
box("back panel low", ox0, ox1, 478, 480, -199, oz0, "cream", g, "measured")
for k in (-1, 1): prism(f"back panel foot {k}", [(k * 155, -199), (k * 249, -199), (k * 249, -219), (k * 182, -219)], "y", 478, 480, "cream", g, "measured")
for x, z in ((205, -61), (60, -60), (-104, -59), (204, -167), (59, -166), (-104, -163)): cyl(f"cover screw hole {x} {z}", "y", (x, z), 1.7, 479.5, 480.3, "dark", g)
for x, z in ((237, -63), (236, -180), (-239, -59), (-238, -180)): cyl(f"panel screw {x} {z}", "y", (x, z), 4.5, 480, 482.5, "steel", g, "measured" if (x, z) != (-238, -180) else "estimate")
box("nameplate", -222, -143, 480, 480.6, -145, -97, "steel", g, "measured")
for n, x, y in (("front", 0, 10), ("back", -2, 459.6)): cyl("bed screw " + n, "z", (x, y), 5, 0, 1.5, "steel", g)
prism("logo stripe", [(-249, -166), (-197, -166), (-153, -190), (249, -190), (249, -193), (-154, -193), (-198, -169), (-249, -169)], "y", -8.3, -8, "black", g, "single")
cyl("reel rod knob left", "y", (-155, -129), 21, -23, -8, "white", g)
cyl("reel rod knob right", "y", (155, -129), 21, -23, -8, "white", g, "single")
# one 7 inch (178 mm) reel, hanging in the left bay as filmed; its place along the rod is a guess
for a in (150, 160): cyl(f"example reel flange {a}", "y", (-155, -129), 89, a, a + 1.5, "white", g, "estimate", 48)
cyl("example reel hub", "y", (-155, -129), 30, 151.5, 160, "grey", g, "estimate")

# ---- displays
g = "Displays"
tilted("main bezel", 6, 208, (-27, -14), (-76, -120), 9, "white", g)
tilted("main glass", 24.2, 189.2, (-31.5, -22), (-73.7, -113.2), 2, "glass", g)
tilted("camera bezel", -196, -37, (-18, -14.5), (-51.5, -65), 9, "white", g)
tilted("camera display 1", -186.4, -128.8, (-22.8, -21.6), (-48.1, -59.4), 2, "glass", g)
tilted("camera display 2", -111.8, -53.4, (-22.8, -21.6), (-48.1, -59.4), 2, "glass", g)

# ---- frame and covers
g = "Frame"
for s in (-1, 1):
    x = sorted((s * 250, s * 262))
    prism(f"front frame {s}", [(-4, -70), (-7, 221), (127, 358), (137, 350), (13, 215), (16, -70)], "x", *x, "black", g)
    box(f"back post {s}", *x, 456, 472, -70, 350, "black", g, "single")
    cyl(f"wing nut {s}", "x", (463, -35), 8, *sorted((s * 262, s * 270)), "steel", g, "single")
    prism(f"side cover {s}", [(8, 78), (8, 218), (132, 348), (466, 348), (466, 78)], "x", s * 255, s * 257, "smoke", g, "single")
    box(f"top side beam {s}", *x, 129, 480, 345, 360, "black", g, "single")
box("front beam", -250, 250, 129, 149, 345, 362, "alu", g)
box("back beam", -250, 250, 460, 478, 284, 303, "alu", g, "single")
box("back cover", -250, 250, 474, 476, 96, 345, "smoke", g, "single")
box("lid, open", -252, 252, 150, 156, 366, 560, "smoke", g, "estimate")
for x in (-204, 184): box(f"hinge {x}", x - 14, x + 14, 138, 162, 350, 376, "black", g)

# ---- Y axis
g = "Motion"
for s in (-1, 1):
    X = lambda a, b: sorted((s * a, s * b))
    box(f"Y beam {s}", *X(228, 248), -6, 470, 39, 57, "alu", g)
    box(f"front post {s}", *X(224, 246), -5, 32, 0, 39, "alu", g)
    box(f"Y rail {s}", *X(230.6, 245.6), 14, 430, 58, 69.1, "steel", g)
    for i in range(10): cyl(f"Y rail bolt {s} {i}", "z", (s * 238.1, 38.1 + PITCH * i), 4, 68.6, 69.4, "black", g)
    cyl(f"front pulley {s}", "x", (9.5, 49.2), 13, *X(214, 227), "steel", g)
    for z in (56, 40): box(f"Y belt {s} {z}", *X(216, 225), 9, 450, z, z + 1.6, "belt" if z == 40 else "black", g)
    cf = "measured" if s > 0 else "estimate"  # the left one is mirrored from the right
    box(f"Y motor {s}", *X(168, 207), 403, 445, 0, 42, "black", g, cf)
    box(f"Y motor bracket {s}", *X(207, 210), 398, 462, 0, 62, "alu", g, "single" if s > 0 else "estimate")
    box(f"gantry block {s}", *X(224, 256), 393, 434, 78, 101, "alu", g)
    box(f"Y carriage {s}", *X(226, 252), 385, 440, 62, 78, "black", g, "single")
box("X beam", -224, 224, 423, 434, 78, 103, "alu", g)
box("X belt", -224, 224, 442, 451, 101, 102.6, "black", g, "single")
box("X rail", -222, 222, 421, 424, 79.5, 94, "steel", g)
for i in range(7): cyl(f"X rail bolt {i}", "y", (177.9 - 59.9 * i, 86.1), 3.5, 420.5, 421.2, "black", g)

# ---- head, parked back left
g = "Head"
plate = [(-196, 128), (-190, 120), (-190, 109), (-168, 109), (-168, 120), (-163, 128), (-163.6, 176)]
plate += [(-179.6 + 16 * math.cos(a), 175 + 16 * math.sin(a)) for a in [math.pi * i / 12 for i in range(1, 12)]] + [(-195.6, 176)]
prism("name plate", plate, "y", 359, 361, "black", g)
box("head body", -201, -152, 361, 420, 100, 172, "black", g, "single")
# nozzle, needle and camera spacing are NeoDen's own calibration; disc and cup sizes come from a photo scaled by it
for n, x, disc, cup in (("1", -154 + M["head1"][0], 9.5, 0), ("2", -154 + M["head2"][0], 6.25, 3.95)):
    box("nozzle motor " + n, x - 9.5, x + 9.5, 364, 392, 74, 105, "black", g, "single")
    cyl("nozzle " + n, "z", (x, 377), 4, 56, 74, "steel", g, "single")
    cyl("nozzle tip " + n, "z", (x, 377), 2.4 if cup else 1.2, 40, 56, "dark", g, "estimate")
    if cup: cyl("nozzle cup " + n, "z", (x, 377), cup, 40, 44, "dark", g, "single")
    cyl("backlight disc " + n, "z", (x, 377), disc, 49, 50.5, "black", g, "single")
for x in (-202.3, -156.4): box(f"vacuum readout {x}", x - 8, x + 8, 357, 365, 161, 173, "white", g)
box("down camera board", -158, -132, 360, 386, 98, 102, "dark", g, "single")
cyl("down camera lens", "z", (-154, 376.3), 6, 66, 98, "black", g, "estimate")
box("down camera light", -164, -144, 366, 387, 62, 68, "white", g, "single")
for x, y in ((-156, 364), (-142, 364)): cyl(f"camera spacer {x}", "z", (x, y), 1.8, 68, 98, "brass", g, "single")
box("cable bracket", -148, -122, 378, 382, 127, 184, "black", g, "single")
box("peel needle", -155.2 + M["needle"][0], -152.8 + M["needle"][0], 375, 379, 48, 100, "dark", g, "estimate")
box("box behind head", -205, -160, 398, 440, 0, 32, "black", g, "single")
tube("hose", [(-124, 385, 184), (-105, 420, 262), (-33, 450, 283), (90, 455, 272), (147, 455, 190), (149, 455, 110), (154, 482, 30), (155, 492, -30), (150, 488, -62)], 9, "hose", g, "single")
for i, (x0, x1) in enumerate(((-200, -172), (-192, -160), (-183, -150))):
    tube(f"vacuum tube {i}", [(x0, 372, 172), (x0 + 4, 380, 206), ((x0 + x1) / 2, 392, 214), (x1, 400, 200), (x1 + 6, 408, 172)], 2, "hose", g, "estimate")

# ---- feeders. Slot pitch is about 11.9 mm
g = "Feeders"
TOP = 21.0
# Recesses sit at the pick positions in measured.json, so wide slots are wide. Never set up: 24-29, 51, 52.
OX, OY = OFF["x"], OFF["y"]
pick = lambda a, b: [M["slots"][str(n)][1] for n in range(a, b + 1) if str(n) in M["slots"]]
def bank(name, s, y0, y1, picks):
    X = lambda a, b: sorted((s * a, s * b))
    prism(name + " base", [(s * a, z) for a, z in ((113, 0), (113, 2), (122, TOP - 7), (246, TOP - 7), (246, 0))], "y", y0, y1, "dark", g)
    prism(name + " slope", [(s * a, z) for a, z in ((122, TOP - 7), (127, TOP), (127, TOP - 7))], "y", y0, y1, "dark", g)
    for a, b, n in ((127, 133.5, "label edge"), (157.5, 195.5, "centre")): box(f"{name} {n}", *X(a, b), y0, y1, TOP - 7, TOP, "dark", g)
    box(name + " outer edge", *X(236, 246), y0, y1, TOP - 7, TOP, "dark", g)
    ys = [p + OY for p in picks]
    edges = [y0] + [(a + b) / 2 for a, b in zip(ys, ys[1:])] + [min(y1, ys[-1] + 6)]
    for i, y in enumerate(edges):
        lo, hi = max(y0, y - 2.4), min(y1, y + 2.4)
        box(f"{name} rib {i} outer", *X(195.5, 236), max(y0, y - 1.6), min(y1, y + 1.6), TOP - 7, TOP, "dark", g)
        # towards the numbers each rib ends in a narrow neck, and its front carries a lower ledge
        prism(f"{name} rib {i}", [(s * u, v) for u, v in ((157.5, lo), (138.5, lo), (136, max(lo, y - 1.5)), (133.5, max(lo, y - 1.5)), (133.5, min(hi, y + 1.5)), (136, min(hi, y + 1.5)), (138.5, hi), (157.5, hi))], "z", TOP - 7, TOP, "dark", g)
        if lo - y0 > 2: box(f"{name} ledge {i}", *X(141, 157.5), lo - 1.3, lo, TOP - 7, TOP - 2.5, "dark", g)
    if y1 - edges[-1] > 3: box(name + " end", *X(111, 246), edges[-1], y1, TOP - 7, TOP, "dark", g)
bank("slots 1-13", -1, 32, 201, pick(1, 13))      # ends moved with the slots, 0.6 to 2.7 mm
bank("slots 14-26", -1, 226, 401, pick(14, 26))
bank("slots 30-39", 1, 71.2, 193.6, pick(30, 39))
bank("slots 40-50", 1, 229.3, 388.6, pick(40, 50))
box("left strip holder", -111, -98.5, 105, 412, 0, 21, "black", g)
box("left strip holder step", -98.5, -91.5, 105, 412, 0, 13, "black", g, "estimate")
box("right strip holder back", 104.5, 114, 287, 382, 0, 20, "black", g)
box("stick feeder base", 111.5, 226, 21, 62, 0, 14, "grey", g)
box("stick feeder tray", 131, 184, 24, 70, 13, 17, "grey", g, "single")
box("stick feeder plate", 184, 228, 24, 66, 11, 13, "alu", g, "single")
cyl("stick feeder knob", "z", (120.7, 45.8), 7, 14, 27, "alu", g)
box("waste box floor", 127, 187, 198, 230, 2, 5, "grey", g)
for n, a in (("left", (127, 129.5, 198, 230)), ("right", (184.5, 187, 198, 230)), ("front", (129.5, 184.5, 198, 200.5)), ("back", (129.5, 184.5, 227.5, 230))): box("waste box wall " + n, *a, 5, 21, "grey", g)
for n, a, b in (("left", 124.5, 127), ("right", 187, 189)): box("waste box handle " + n, a, b, 205, 223, 17, 21, "grey", g)

g = "Trays and board"
box("blue strip tray base", -80.5, 86, 16, 50, 0, 6, "blue", g)
for y in (16, 26.4, 36.8, 47.2): box(f"blue wall {y}", -80.5, 86, y, y + 2.8, 6, 22.5, "blue", g)
def cells(name, x0, x1, y0, y1, lip, walls, along, end, c="black", top_z=20.5, deep=6):     # an open tray; walls: where its dividers stand
    box(name + " floor", x0, x1, y0, y1, 0, top_z - deep, c, g)
    for n, a in (("front", (x0, x1, y0, y0 + lip)), ("back", (x0, x1, y1 - lip, y1)), ("left", (x0, x0 + lip, y0 + lip, y1 - lip)), ("right", (x1 - lip, x1, y0 + lip, y1 - lip))):
        box(f"{name} {n}", *a, top_z - deep, top_z, c, g)
    for i, w in enumerate(walls):
        box(f"{name} divider {i}", *((w - .6, w + .6, y0 + lip, y1 - lip) if along == "x" else (x0 + lip, x1 - lip, w - .6, w + .6)), top_z - deep, top_z, "dark", g)
    if end: box(name + " solid end", *end, top_z - deep, top_z, c, g)
for n, y0, y1 in (("front", 52.5, 70.8), ("back", 71.2, 86.6)): cells(f"front black tray, {n} row", -89, 92.5, y0, y1, 1.4, [80.3 - 16.1 * i for i in range(11)], "x", (80.3, 91.1, y0 + 1.4, y1 - 1.4))
# the 70 x 70 x 0.8 mm carrier lies in the corner of the rail; its top is what Z 20 touches
bx0, by0 = M["board_centre"][0] - 34.7 + OX, M["board_centre"][1] - 32.75 + OY
box("board rail", -92, 90, by0 - 3.7, by0, 0, 20.8, "alu", g)
# These stand elsewhere than in the photos of 25 December; places from the video of 31 December
box("blue side tray base", 60.5, 96.4, 93, 277, 0, 5, "blue", g)
for n, a, b in (("A", 60.5, 63.7), ("B", 78.5, 82), ("C", 93.5, 96.4)):
    box(f"blue side wall {n}", a, b, 116, 273, 5, 22, "blue", g); box(f"blue side wall {n} front", a, b, 98, 116, 5, 20, "blue", g)
for n, x in (("B", 77.1), ("C", 91.8)):
    box(f"blue side post {n}", x - 2.5, x + 2.5, 101.5, 107.5, 5, 20, "blue", g); cyl(f"blue side screw {n}", "z", (x, 104.7), 1.2, 20, 21, "steel", g)
cells("black side tray", 96.5, 111.6, 94, 270, 1.4, [103.6 + 15.9 * i for i in range(11)], "y", (97.9, 110.2, 95.4, 103.6))
box("black cell block", 84, 98, 277.5, 373, 0, 16, "black", g)
for i in range(7): y = 279 + 15.4 * i; box(f"cell block wall {i}", 84, 98, y - 1, y + 1, 16, 18, "dark", g)
TIP = 40.0                              # a raised nozzle's tip, so Z 20 is 20 mm above the bed
top = TIP - M["touch"]["board and tape"]
box("board clamp", -92, 3, by0 + 70, by0 + 74, 0, 22.5, "black", g)
box("board clamp ledge", -92, 5.5, by0 + 60.5, by0 + 73, 0, top - 1, "black", g)
box("circuit board", bx0, bx0 + 70, by0, by0 + 70, top - .8, top, "pcb", g, "machine")
for i, (x, y) in enumerate(M["board_marks"]): cyl(f"board mark {i + 1}", "z", (x + OX, y + OY), .5, top, top + .05, "led", g, "machine")
# The nRF9151 tray: pocket centres and chip height from the machine, outside from photos. What it stands on was not measured.
tx, ty, chip = M["tray"][0] + OX, M["tray"][1] + OY, TIP - M["touch"]["nRF9151 in its tray"]
box("board clamp foot", -91, -7, by0 + 74, ty + 8, 0, chip - 6.5, "black", g, "estimate")
for i, (x, y) in enumerate(((-75, 191.6), (-20.3, 190.6))): cyl(f"clamp pin {i + 1}", "z", (x, y), 1.8, 0, 19, "black", g); cyl(f"clamp pin tip {i + 1}", "z", (x, y), .8, 19, 22.5, "steel", g)
box("pink tray 1x6", tx - 7.9, tx + 5 * M["tray_pitch"] + 7.9, ty - 7, ty + 7, chip - 6.5, chip - 1.04, "pink", g, "machine")
for i in range(7): x = tx + (i - .5) * M["tray_pitch"]; box(f"pink tray wall {i}", x - .6, x + .6, ty - 7, ty + 7, chip - 1.04, chip - .1, "pink", g)
for i, y in enumerate((ty - 7, ty + 5.8)): box(f"pink tray side {i}", tx - 7.9, tx + 5 * M["tray_pitch"] + 7.9, y, y + 1.2, chip - 1.04, chip - .1, "pink", g)
box("nRF9151 in pocket 1", tx - 6.05, tx + 6.05, ty - 5.55, ty + 5.55, chip - 1.04, chip, "steel", g, "machine")
box("pink tray 2x3", 52, 85, 307, 354, 0, 4, "pink", g)       # the right edge is hidden: taken as even about its middle wall
for i, x in enumerate((52, 67.4, 82.8)): box(f"pink tray 2x3 wall {i}", x, x + 2.2, 307, 354, 4, 6, "pink", g)
for i, y in enumerate((307, 321.9, 336.9, 351.8)): box(f"pink tray 2x3 rib {i}", 52, 85, y, y + 2.2, 4, 6, "pink", g)
# Nozzle station, solved from three close photos and scaled by the 30 and 17.5 mm between places in NeoDen's firmware.
# hx, hy: nozzle centre of place 1. Good to about 1 mm; heights about 1.5 mm.
hx, hy = -173.2, 19.7
hy0, hy1, base, top, r = hy - 6.8, hy + 8.8, 8.8, 25.7, 3.0
prism("nozzle station base", [(hx - 15.3, hy0 + 3), (hx - 12, hy0), (hx + 58, hy0), (hx + 61, hy0 + 3), (hx + 61, hy0 + 9), (hx + 56, hy1), (hx - 11, hy1), (hx - 15.3, hy0 + 11)], "z", 0, base, "ivory", g, "measured")
def lips(n, x0, x1, slots, z0, z1):     # a plate with a slot open to one side for each nozzle
    pts = [(x0, hy0), (x1, hy0)]
    for c, side in slots:
        arc = [(hx + c + side * r * math.cos(a) * -1, hy + side * r * math.sin(a)) for a in [math.pi * (k / 10 - .5) for k in range(11)]]
        pts += [(x1 if side > 0 else x0, arc[0][1])] + arc + [(x1 if side > 0 else x0, arc[-1][1])] if side > 0 else []
        left = arc if side < 0 else None
    pts += [(x1, hy1), (x0, hy1)]
    if slots and slots[-1][1] < 0: pts += [(x0, left[0][1])] + left + [(x0, left[-1][1])]
    prism(n, pts, "z", z0, z1, "ivory", g, "measured")
for n, a, b, slots in (("1", -8.2, 7.1, [(0, 1)]), ("2 and 3", 22.4, 56.4, [(47.5, 1), (30, -1)])):
    lips(f"nozzle station top plate {n}", hx + a, hx + b, slots, top - 2.5, top)
    lips(f"nozzle station lower lip {n}", hx + a, hx + b, slots, top - 8, top - 5.5)
    for y0, y1 in ((hy0, hy0 + 1.8), (hy1 - 1.8, hy1)): box(f"nozzle station wall {n} {y0:.0f}", hx + a, hx + b, y0, y1, base, top - 8, "ivory", g, "measured")
box("nozzle station back wall 1", hx - 8.2, hx - 3.6, hy0, hy1, base, top - 2.5, "ivory", g, "measured")
box("nozzle station middle wall", hx + 34, hx + 43.9, hy0, hy1, base, top - 2.5, "ivory", g, "measured")
for x, y, z in ((-12.7, hy - 1.9, base), (14.8, hy + .9, base - 1.5), (59.1, hy - 3, base)): cyl(f"nozzle station screw {x}", "z", (hx + x, y), 2.6, z, z + 1.6, "steel", g, "measured")

g = "Up camera"
ux, uy = M["up_camera"][0] + OX + 160.5, M["up_camera"][1] + OY - 209.7     # photos to machine: under 2.1 mm
box("up camera housing", -180 + ux, -141 + ux, 200 + uy, 230 + uy, 0, 19, "black", g)
for a in ((-177, -144, 216, 223.5), (-177, -144, 196, 203), (-177, -168.5, 203, 216), (-152.5, -144, 203, 216)): box(f"LED ring {a}", a[0] + ux, a[1] + ux, a[2] + uy, a[3] + uy, 20.5, 22, "white", g)
box("up camera housing, towards the board", -141 + ux, -112, 200 + uy, 226 + uy, 0, 19, "black", g, "single")
for k in range(3):                      # three LEDs along each side
    for n, x, y in (("back", -170.5 + 10 * k, 220.2), ("front", -170.5 + 10 * k, 199.4), ("left", -173.6, 204.6 + 5.2 * k), ("right", -147.4, 204.6 + 5.2 * k)):
        box(f"LED {n} {k}", x + ux - 1.5, x + ux + 1.5, y + uy - 1.5, y + uy + 1.5, 22, 22.8, "led", g, "single")
cyl("up camera lens", "z", (-160.5 + ux, 209.7 + uy), 7, 6, 12, "glass", g, "machine")

# ---- how far the down-camera's crosshair reaches, at board height
g = "Reach"
(rx, ry), e = M["reach"], .4
for n, a in (("front", (0, rx, 0, 0)), ("back", (0, rx, ry, ry)), ("left", (0, 0, 0, ry)), ("right", (rx, rx, 0, ry))):
    box("reach " + n, a[0] + OX - e, a[1] + OX + e, a[2] + OY - e, a[3] + OY + e, 23, 23.4, "led", g, "machine")
# the X home switch closes only while the head is in this corner
box("X home switch works here", OX, OX + 1, ry + OY - 4, ry + OY, 23.4, 24, "pink", g, "machine")

# ---- reel racks
g = "Reel racks"
ear = [(256, 86), (288, 90), (308, 85), (319, 72), (320, 24), (313, 8), (262, -45), (256, -45)]
for s in (-1, 1):
    e = [(s * x, z) for x, z in ear]
    for n, y, cf in (("front", 21, "measured"), ("middle", 205, "estimate")): prism(f"reel plate {n} {s}", e, "y", y, y + 2.5, "cream", g, cf)
    rear = [(264, 86), (288, 90), (308, 85), (319, 72), (320, 24), (312, 8), (246, -76), (240, -76), (240, 50), (246, 56), (264, 77)]
    prism(f"reel plate back {s}", [(s * x, z) for x, z in rear], "y", 388, 390.5, "cream", g, "single")
    cyl(f"axle clamp back {s}", "y", (s * 291, 17), 13, 390.5, 401, "steel", g, "single")
    for x, z in ((298, 35), (285, -1), (308, 68.5), (309, 53.5)): cyl(f"rear rack screw {s} {z}", "y", (s * x, z), 4, 390.5, 402 if x < 300 else 393, "steel", g, "single")
    cyl(f"reel axle {s}", "y", (s * 293.2, 15.8), 4, 6, 404, "steel", g)
    cyl(f"axle clamp {s}", "y", (s * 293.2, 15.8), 13, 3, 11, "steel", g)
    for x, z in ((310.2, 66.3), (310, 52), (298.6, 32.8), (285.3, -.2)): cyl(f"rack screw {s} {z}", "y", (s * x, z), 4, 16 if z > 40 else 8, 21, "steel", g)
    for y0, y1 in ((26, 200), (212, 390)):
        for i in range(12):
            a = y0 + (y1 - y0) * i / 12
            cyl(f"tape wheel {s} {a:.0f}", "y", (s * 284, 29), 7, a, a + (y1 - y0) / 12 - 1.2, "white", g, "measured", 16)
            cyl(f"reel support {s} {a:.0f}", "y", (s * 301, 69), 9, a, a + (y1 - y0) / 12 - 1.2, "white", g, "measured", 16)

# ---- electronics behind the back opening
g = "Electronics"
bx, bz, bw, bh = 110, -158, 134.7, 85  # screws 79.5 mm apart in the rear video
box("main board TY309", bx, bx + bw, 417, 418.6, bz, bz + bh, "black", g, "single")
def comp(n, u, v, w, h, d, c):  # u,v from the board's top left, seen from behind
    x1 = bx + bw - u; box(n, x1 - w, x1, 418.6, 418.6 + d, bz + bh - v - h, bz + bh - v, c, g, "estimate")
comp("STM32F407", 54, 45, 14, 14, 1.4, "grey"); comp("SD card socket", 1, 2, 26, 28, 3, "steel")
for i, n in enumerate(("YMotorR", "XMotor", "ZMotor", "Head1", "Head2", "YMotorL")): comp("plug " + n, 49 + 12.8 * i, 1, 10, 7, 8, "white")
for i, n in enumerate(("SensorL", "Down camera", "Up camera", "Display")): comp("plug " + n, 126, 13 + 15 * i, 8, 13, 8, "white")
comp("pump terminal", 120, 72, 10, 13, 10, "blue"); comp("head plug", 62, 32, 21, 7, 9, "white"); comp("24V jack", 0, 68, 12, 10, 11, "dark")
comp("SWD pads D C G", 81.5, 46, 8, 3, .6, "brass")
for x, z in ((195, -153), (115, -156), (195, -78), (115, -80)): cyl(f"board screw {x} {z}", "y", (x, z), 3, 418.6, 421, "steel", g, "measured" if z < -100 else "estimate")
# vacuum pump: one motor, one head per nozzle
box("pump bracket", 58, 68, 407, 411, -160, -100, "alu", g, "single")
for x, z in ((64, -114), (62, -146)): cyl(f"pump bracket screw {z}", "y", (x, z), 4, 411, 414, "steel", g)
cyl("pump motor", "x", (443, -121.5), 23.5, -59, 17, "white", g, "single")
for n, a, b in (("1", 3, 52), ("2", -95, -46)): box("pump head " + n, a, b, 422, 467, -96, -71, "teal", g, "single")
box("pump body 1", 17, 52, 422, 465, -152, -96, "dark", g, "single"); box("pump body 2", -94, -58, 422, 455, -151, -96, "dark", g, "single")
for x in (21, -78): cyl(f"pump port {x}", "y", (x, -78), 3, 467, 476, "teal", g, "measured")
for x in (21, -78): tube(f"pump tube {x}", [(150, 488, -62), (95, 484, -84), (x + 25, 484, -80), (x, 474, -78)], 3, "hose", g, "estimate")
box("step-down converter", -90, -66, 463, 464.6, -152, -102, "blue", g, "single")
cyl("converter coil", "y", (-78, -128), 6.5, 464.6, 472, "brass", g, "estimate")
# the side plate with the SD slot, switch and 24 V jack
box("control plate", 247, 249, 410, 478, -213, -56, "black", g, "single")
box("SD slot", 249, 249.4, 417, 424, -112, -86, "steel", g, "estimate"); box("power switch", 249, 252, 421, 435, -133, -113, "dark", g, "estimate")
cyl("24 V jack hole", "x", (427, -146), 5, 249, 250, "steel", g, "estimate")
box("hose bracket", 131, 180, 480, 482, -53, -12, "alu", g, "measured")
for x, z in ((174, -18), (137, -17), (174, -47), (137, -47)): cyl(f"hose bracket screw {x} {z}", "y", (x, z), 4, 482, 485, "steel", g)

import collections
cams = json.load(open(os.path.join(HERE, "cameras.json")))
sc = bpy.context.scene; sc.unit_settings.system = "METRIC"; sc.unit_settings.length_unit = "MILLIMETERS"; sc.unit_settings.scale_length = .001
import numpy as np
for p, c in cams["cams"].items():
    r = Vector(c[:3]); R = Matrix.Rotation(r.length, 3, r.normalized()) if r.length else Matrix.Identity(3)
    M = R.transposed(); loc = -(M @ Vector(c[3:6])); flip = Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))
    cd = bpy.data.cameras.new("photo " + p); o = bpy.data.objects.new("photo " + p, cd); sc.collection.objects.link(o)
    o.matrix_world = Matrix.Translation(loc) @ (M @ flip).to_4x4(); cd.sensor_width = 36; cd.lens = math.exp(c[6]) / 2000 * 36
    cd.clip_start = 5; cd.clip_end = 5000; cd.display_size = 40
xs = [o.matrix_world @ v.co for o, *_ in PARTS for v in o.data.vertices]
print("SIZE", [round(max(v[i] for v in xs) - min(v[i] for v in xs), 1) for i in range(3)], "parts", len(PARTS), collections.Counter(p[3] for p in PARTS))
data = [dict(n=o.name, c=C[c], g=g, f=conf, v=[round(k, 2) for v in o.data.vertices for k in v.co],
             i=[k for t in (o.data.calc_loop_triangles() or o.data.loop_triangles) for k in t.vertices]) for o, c, g, conf in PARTS]
json.dump(data, open(os.path.join(OUT, "mesh.json"), "w"), separators=(",", ":"))
if "render" in argv:
    sc.render.engine = "BLENDER_WORKBENCH"; sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "MATERIAL"; sh.show_cavity = True; sh.show_shadows = True
    sc.render.resolution_x, sc.render.resolution_y = 1000, 750; sc.view_settings.view_transform = "Standard"; sc.render.film_transparent = True
    for p in cams["cams"]:
        sc.camera = bpy.data.objects["photo " + p]; sc.render.filepath = os.path.join(OUT, f"r{p}.png"); bpy.ops.render.render(write_still=True)
else:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "yy1.blend"))
    for o in sc.objects: o.select_set(o.type == "MESH")
    root = bpy.data.objects.new("YY1", None); sc.collection.objects.link(root)
    for o, *_ in PARTS: o.parent = root
    root.scale = (.001,) * 3; bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "yy1.glb"), export_format="GLB")
