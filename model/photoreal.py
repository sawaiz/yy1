"""Photorealistic pictures of the 3D model, rendered with Cycles. Units: mm.

  blender -b -P model/photoreal.py -- OUTDIR VIEW[,VIEW...] [SAMPLES] [SCALE]

Views: "video high" and "video low" (two frames of the owner's video), "photo" (the photo of 25 December, front left);
in a clean studio "machine", "bed" and "close".
Lit by the pictures that come with Blender, so nothing is downloaded.
"""
import json, math, os, sys
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from fit_machine import M, OFF
argv = sys.argv[sys.argv.index("--") + 1:]
OUT, VIEWS = argv[0], argv[1].split(",")
SAMPLES, SCALE = int(argv[2]) if len(argv) > 2 else 128, int(argv[3]) if len(argv) > 3 else 100
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "yy1.blend"))
sc = bpy.context.scene

# ---- materials
def material(name, colour, rough=.5, metal=0, coat=0, bump=0, grain=2.0, layers=0, through=0, edge=.5, spots=0, glow=None):
    """grain and layers: size in mm of the surface noise and of the 3D printed layers."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True
    t = m.node_tree; t.nodes.clear(); n, l = t.nodes.new, t.links.new
    out, b = n("ShaderNodeOutputMaterial"), n("ShaderNodeBsdfPrincipled"); l(b.outputs[0], out.inputs[0])
    b.inputs["Base Color"].default_value = (*colour, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = .15; b.inputs["Transmission Weight"].default_value = through
    if glow: b.inputs["Emission Color"].default_value = (*glow[0], 1); b.inputs["Emission Strength"].default_value = glow[1]
    where = n("ShaderNodeTexCoord").outputs["Object"]; normal = None
    if edge:                            # rounded edges, so they catch the light
        r = n("ShaderNodeBevel"); r.samples = 6; r.inputs["Radius"].default_value = edge; normal = r.outputs[0]
    def add(height, depth):
        nonlocal normal
        k = n("ShaderNodeBump"); k.inputs["Distance"].default_value = depth; k.inputs["Strength"].default_value = 1; l(height, k.inputs["Height"])
        if normal: l(normal, k.inputs["Normal"])
        normal = k.outputs[0]
    if bump:
        z = n("ShaderNodeTexNoise"); z.inputs["Scale"].default_value = 1 / grain; z.inputs["Detail"].default_value = 3; l(where, z.inputs["Vector"]); add(z.outputs[0], bump)
    if layers:
        w = n("ShaderNodeTexWave"); w.bands_direction = "Z"; w.inputs["Scale"].default_value = .314 / layers; w.inputs["Distortion"].default_value = .3; l(where, w.inputs["Vector"]); add(w.outputs[1], .02)
    if spots:                           # uneven gloss: fingerprints, dust, wear
        z = n("ShaderNodeTexNoise"); z.inputs["Scale"].default_value = .03; z.inputs["Detail"].default_value = 6; l(where, z.inputs["Vector"])
        r = n("ShaderNodeMapRange"); r.inputs["To Min"].default_value = max(.03, rough - spots); r.inputs["To Max"].default_value = min(1, rough + spots); l(z.outputs[0], r.inputs["Value"]); l(r.outputs[0], b.inputs["Roughness"])
    if normal: l(normal, b.inputs["Normal"])
    return m

material("cream", (.68, .62, .50), .32, coat=.25, bump=.012, grain=.7, spots=.08, edge=.8)        # powder-coated sheet
material("black", (.022, .021, .021), .42, bump=.01, grain=.8, layers=.4, spots=.1)                # printed plastic
material("dark", (.030, .031, .035), .40, bump=.01, grain=.8, layers=.4, spots=.12, edge=.35)
material("grey", (.19, .175, .155), .5, bump=.01, layers=.4, spots=.08, edge=.8)
material("blue", (.22, .52, .68), .40, layers=.4, spots=.08, edge=.5)
material("pink", (.50, .012, .27), .36, layers=.4, spots=.08, edge=.3)
material("ivory", (.80, .72, .56), .5, layers=.4, spots=.06, edge=.6)
material("white", (.83, .82, .79), .38, edge=1)
material("steel", (.56, .56, .57), .24, metal=1, spots=.08)
material("alu", (.70, .69, .67), .36, metal=1, bump=.006, grain=.5, spots=.08)
material("brass", (.80, .58, .25), .25, metal=1)
material("belt", (.17, .045, .018), .7)
material("teal", (.02, .33, .30), .4)
material("glass", (.004, .004, .005), .06, coat=1, edge=.8)
material("hose", (.80, .80, .76), .3, through=.55, bump=.4, grain=7, edge=0)
material("led", (.85, .70, .16), .35, edge=.2)
material("pcb", (.004, .055, .022), .3, coat=.7, bump=.004, grain=1.2, edge=.15, spots=.05)
# tinted acrylic: thin sheets, so light goes straight through
m = bpy.data.materials["smoke"]; t = m.node_tree; t.nodes.clear(); n = t.nodes.new
clear, shine, mix, fres, out = n("ShaderNodeBsdfTransparent"), n("ShaderNodeBsdfGlossy"), n("ShaderNodeMixShader"), n("ShaderNodeLayerWeight"), n("ShaderNodeOutputMaterial")     # reflects on the way in only, or light is trapped between the two faces
clear.inputs[0].default_value = (.60, .625, .685, 1); shine.inputs["Roughness"].default_value = .03; fres.inputs[0].default_value = .33
geo, less = n("ShaderNodeNewGeometry"), n("ShaderNodeMath"); less.operation = "SUBTRACT"; less.use_clamp = True; t.links.new(geo.outputs["Backfacing"], less.inputs[1])
for a, b in ((fres.outputs[0], less.inputs[0]), (less.outputs[0], mix.inputs[0]), (clear.outputs[0], mix.inputs[1]), (shine.outputs[0], mix.inputs[2]), (mix.outputs[0], out.inputs[0])): t.links.new(a, b)

# ---- the board: opening, HALO-90 disc, pads and break lines, from the design files
board = bpy.data.objects["circuit board"]; col = board.users_collection[0]
zs = [v.co.z for v in board.data.vertices]; top = max(zs); xs = [v.co.x for v in board.data.vertices]; ys = [v.co.y for v in board.data.vertices]
def sheet(name, polys, z, mat):
    me = bpy.data.meshes.new(name); v, f = [], []
    for p in polys: f.append(list(range(len(v), len(v) + len(p)))); v += [(x, y, z) for x, y in p]
    me.from_pydata(v, [], f); me.materials.append(mat); o = bpy.data.objects.new(name, me); col.objects.link(o)
def slab(name, p, z0, z1, mat):
    n = len(p); me = bpy.data.meshes.new(name)
    me.from_pydata([(x, y, z) for z in (z0, z1) for x, y in p], [], [list(range(n))[::-1], list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)])
    me.materials.append(mat); o = bpy.data.objects.new(name, me); col.objects.link(o)
data = json.load(open(os.path.join(HERE, "guide_data.json")))
cx, cy = M["board_centre"][0] + OFF["x"], M["board_centre"][1] + OFF["y"]
x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys); px = [x0, x0 + 70 / 3 - .2, x1 - 70 / 3 + .2, x1]; py = [y0, y0 + 70 / 3 - .2, y1 - 70 / 3 + .2, y1]
board.hide_render = True; mask = bpy.data.materials["pcb"]
for i in range(3):                      # nine tiles; the middle one is the opening with the badge in it
    for j in range(3):
        if (i, j) != (1, 1): slab(f"board tile {i}{j}", [(px[i] + .1, py[j] + .1), (px[i + 1] - .1, py[j] + .1), (px[i + 1] - .1, py[j + 1] - .1), (px[i] + .1, py[j + 1] - .1)], top - .8, top, mask)
gold = material("pads", (.75, .73, .68), .28, metal=1, edge=0)
ring = [(cx + 12 * math.cos(a), cy + 12 * math.sin(a)) for a in [math.pi * k / 48 for k in range(96)]]
slab("badge", ring, top - .8, top, mask)
sheet("badge pads", [[(cx + p[k], cy + p[k + 1]) for k in range(0, len(p), 2)] for p in data["pads"]], top + .02, gold)
def torus(x, y, r, s, mat): bpy.ops.mesh.primitive_torus_add(location=(x, y, top - .4), major_radius=r, minor_radius=s); bpy.context.object.data.materials.append(mat)
torus(cx, cy + 14.2, 1.7, .55, gold)
for i, (x, y) in enumerate(M["board_marks"]): sheet(f"mark {i}", [[(x + OFF["x"] + .5 * math.cos(a), y + OFF["y"] + .5 * math.sin(a)) for a in [math.pi * k / 12 for k in range(24)]]], top + .06, gold)

# ---- raised slot numbers, seams between the feeder blocks, and the tape in slot 34 seen in the video
feeders = bpy.data.collections["Feeders"]
relief = material("raised numbers", (.11, .11, .12), .4, edge=0)
for n, (px_, py_, *_) in M["slots"].items():
    n = int(n); left = n < 27
    if n > 50: continue
    c = bpy.data.curves.new(f"number {n}", "FONT"); c.body = "%02d" % n; c.size = 6.2; c.extrude = .3; c.align_x = c.align_y = "CENTER"; c.materials.append(relief)
    o = bpy.data.objects.new(f"number {n}", c); feeders.objects.link(o); o.location = ((-1 if left else 1) * 130.2, py_ + OFF["y"], 21.1); o.rotation_euler[2] = math.radians(-90 if left else 90)
def blockbox(name, x0, x1, y0, y1, z0, z1, mat): slab(name, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, mat)
seam = material("seam", (.002, .002, .002), .9, edge=0)
for side, a, b in ((-1, 4, 5), (1, 43, 44)):
    y = (M["slots"][str(a)][1] + M["slots"][str(b)][1]) / 2 + OFF["y"]; blockbox(f"seam {a}", *sorted((side * 127.2, side * 236)), y - .15, y + .15, 20.9, 21.04, seam)
paper = material("paper tape", (.80, .74, .58), .8, edge=.1); y = M["slots"]["34"][1] + OFF["y"]
blockbox("tape", 149, 157.4, y - 2.8, y + 4, 19.4, 20.4, paper)
for i in range(3): sheet(f"tape hole {i}", [[(150.8 + 2.4 * i + .5 * math.cos(a), y + 2.6 + .5 * math.sin(a)) for a in [math.pi * k / 8 for k in range(16)]]], 20.42, seam)

# ---- what the displays show
def screen(name, x0, x1, top_edge, low_edge, picture, m, glow):       # edges as (y, z), as in yy1_model.py
    lo = Vector((0, *low_edge)); up = Vector((0, *top_edge)) - lo; u = up.normalized(); out = Vector((0, -u.z, u.y)) * .15
    if out.y > 0: out = -out
    pts = [Vector((x, 0, 0)) + lo + u * h + out for x, h in ((x0 + m, m), (x1 - m, m), (x1 - m, up.length - m), (x0 + m, up.length - m))]
    me = bpy.data.meshes.new(name); me.from_pydata(pts, [], [[0, 1, 2, 3]]); uv = me.uv_layers.new()
    for k, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))): uv.data[k].uv = c
    mt = bpy.data.materials.new(name); mt.use_nodes = True; t = mt.node_tree; b = t.nodes["Principled BSDF"]; i = t.nodes.new("ShaderNodeTexImage")
    i.image = bpy.data.images.load(os.path.join(HERE, "screens", picture)); t.links.new(i.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = glow
    b.inputs["Base Color"].default_value = (.004, .004, .005, 1); b.inputs["Roughness"].default_value = .12
    me.materials.append(mt); bpy.data.collections["Displays"].objects.link(bpy.data.objects.new(name, me))
screen("main page", 24.2, 189.2, (-31.5, -22), (-73.7, -113.2), "main.png", 3, 1.1)
for n, a, b in (("up", -186.4, -128.8), ("down", -111.8, -53.4)): screen(n + " page", a, b, (-22.8, -21.6), (-48.1, -59.4), n + ".png", 1.5, 1.1)

# ---- surroundings
if "Reach" in bpy.data.collections: bpy.data.collections["Reach"].hide_render = True
low = min((o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == "MESH" for v in o.data.vertices)
me = bpy.data.meshes.new("table"); me.from_pydata([(x, y, low) for x, y in ((((-4000, -3000), (4000, -3000), (4000, 6000), (-4000, 6000))) if set(VIEWS) & {"machine", "bed", "close"} else ((-900, -350), (900, -350), (900, 750), (-900, 750)))], [], [[0, 1, 2, 3]])
me.materials.append(material("table", (.025, .027, .03), .38, bump=.05, grain=3, edge=0, spots=.1)); sc.collection.objects.link(bpy.data.objects.new("table", me))
def light(hdr, strength, turn, backdrop):
    w = bpy.data.worlds.new("room"); sc.world = w; w.use_nodes = True; t = w.node_tree; t.nodes.clear(); n, l = t.nodes.new, t.links.new
    img = n("ShaderNodeTexEnvironment"); img.image = bpy.data.images.load(os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles/studiolights/world", hdr + ".exr"))
    mp, tc = n("ShaderNodeMapping"), n("ShaderNodeTexCoord"); mp.inputs["Rotation"].default_value[2] = math.radians(turn); l(tc.outputs["Generated"], mp.inputs[0]); l(mp.outputs[0], img.inputs[0])
    a, b, mix, path, out = n("ShaderNodeBackground"), n("ShaderNodeBackground"), n("ShaderNodeMixShader"), n("ShaderNodeLightPath"), n("ShaderNodeOutputWorld")
    a.inputs[1].default_value = strength; l(img.outputs[0], a.inputs[0]); b.inputs[0].default_value = (*backdrop, 1)
    l(path.outputs["Is Camera Ray"], mix.inputs[0]); l(a.outputs[0], mix.inputs[1]); l(b.outputs[0], mix.inputs[2]); l(mix.outputs[0], out.inputs[0])
def area(name, at, to, size, watts, colour):
    d = bpy.data.lights.new(name, "AREA"); d.size = size; d.energy = watts; d.color = colour; o = bpy.data.objects.new(name, d); sc.collection.objects.link(o)
    o.location = at; o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler(); return o

# ---- cameras
cams = json.load(open(os.path.join(HERE, "cameras.json")))
cd = bpy.data.cameras.new("view"); cam = bpy.data.objects.new("view", cd); sc.collection.objects.link(cam); sc.camera = cam; cd.clip_start, cd.clip_end, cd.sensor_width = 5, 9000, 36
def solved(name):
    c = cams["video"][name]; v = Vector(c[3:6]); r = Matrix.Rotation(v.length, 3, v.normalized()).transposed() @ Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))
    cam.matrix_world = Matrix.Translation(Vector(c[:3])) @ r.to_4x4(); cd.lens = c[6] / 1920 * 36; sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
def aim(at, to, lens, w=1920, h=1280):
    cam.location = at; cam.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler(); cd.lens = lens; sc.render.resolution_x, sc.render.resolution_y = w, h

sc.render.engine = "CYCLES"; cy_ = sc.cycles; cy_.samples = SAMPLES; cy_.use_denoising = True; cy_.use_adaptive_sampling = True; cy_.max_bounces = 10; cy_.transparent_max_bounces = 16
pref = bpy.context.preferences.addons["cycles"].preferences
try: pref.compute_device_type = "METAL"; pref.get_devices(); [setattr(d, "use", True) for d in pref.devices]; cy_.device = "GPU"
except TypeError: pass                  # not a Mac: the processor does it
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.render.resolution_percentage = SCALE; sc.render.film_transparent = False
sc.render.image_settings.file_format = "PNG"
for v in VIEWS:
    for o in ("main page", "up page", "down page"): bpy.data.objects[o].hide_render = v == "photo"     # they were off in that photo
    lamps = []
    show = lambda group, on: setattr(bpy.data.collections[group], "hide_render", not on)
    for g in ("Frame", "Head", "Motion"): show(g, True)
    if v.startswith("video"):           # evening, one lamp behind the camera, the head's light on
        solved("front " + v.split()[1]); light("interior", .35, 120, (.42, .36, .29)); sc.view_settings.exposure = 0
        lamps = [area("room lamp", (-500, -900, 900), (0, 200, 0), 500, 2.6e7, (1, .80, .56)), area("head light", (-154, 376, 60), (-120, 330, 0), 30, 3.5e6, (.93, .97, 1))]
    elif v == "photo":
        src = [o for o in bpy.data.objects if o.type == "CAMERA" and "13" in o.name][0]
        cam.matrix_world = src.matrix_world.copy(); cd.lens = src.data.lens; sc.render.resolution_x, sc.render.resolution_y = 2000, 1500
        light("interior", .8, 60, (.55, .44, .36)); sc.view_settings.exposure = -.15; lamps = [area("window", (1500, 300, 900), (0, 200, 0), 900, 1.2e8, (.92, .96, 1))]
    else:                               # clean studio
        light("studio", .75, 30, (.72, .72, .71)); sc.view_settings.exposure = -.5
        bpy.data.materials["table"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.62, .62, .61, 1)
        t = bpy.data.materials["table"].node_tree
        if "fade" not in t.nodes:       # the floor fades into the background, so there is no horizon
            n, l = t.nodes.new, t.links.new; mix, far, pos, dist, step = n("ShaderNodeMixShader"), n("ShaderNodeEmission"), n("ShaderNodeNewGeometry"), n("ShaderNodeVectorMath"), n("ShaderNodeMapRange")
            mix.name = "fade"; far.inputs[0].default_value = (.72, .72, .71, 1); dist.operation = "DISTANCE"; dist.inputs[1].default_value = (0, 200, low); step.interpolation_type = "SMOOTHERSTEP"
            step.inputs["From Min"].default_value = 450; step.inputs["From Max"].default_value = 1500; l(pos.outputs["Position"], dist.inputs[0]); l(dist.outputs["Value"], step.inputs["Value"])
            for x, y in ((step.outputs[0], mix.inputs[0]), (t.nodes["Principled BSDF"].outputs[0], mix.inputs[1]), (far.outputs[0], mix.inputs[2]), (mix.outputs[0], t.nodes["Material Output"].inputs[0])): l(x, y)
        lamps = [area("key", (-900, -700, 1100), (0, 200, 0), 600, 9e7, (1, .97, .93)), area("rim", (900, 900, 700), (0, 200, 0), 400, 4e7, (.92, .96, 1))]
        if v == "bed": aim((25, -400, 400), (0, 178, 0), 43); show("Frame", False)
        elif v == "close": aim((60, -95, 175), (-55, 135, 12), 38); show("Frame", False)
        else: aim((-800, -1250, 680), (0, 190, 95), 42)
    sc.render.filepath = os.path.join(OUT, v.replace(" ", "-") + ".png"); bpy.ops.render.render(write_still=True)
    for o in lamps: bpy.data.objects.remove(o)
