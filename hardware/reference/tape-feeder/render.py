"""Renders the tape feeder assembly: SolidCraft builds and poses it, Blender lights it, Pillow adds the labels.

    python3 render.py OUT_FOLDER PYTHON_WITH_PILLOW      it runs itself again inside Blender and for the labels
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
# name: flags, arm angle, camera from, looking at, lens, bodies left out, labels {text: (point, label place in the picture)}
SHOTS = {
    "assembly": ([], 0, (-150, 330, 300), (-240, 0, 25), 50, ["Rack plate", "Reel", "Wound tape", "Reel bar"], {
        "Curved end": ((-318, 0, 82), (.84, .08)), "Two rods": ((-310.6, 26, 68.5), (.86, .36)), "Peeler arms,\none per slot": ((-300, 17, 43), (.85, .52)),
        "Y rail: film goes under it": ((-238, 42, 69), (.30, .07)), "Cover film": ((-185, -1, 21.2), (.27, .36)), "Needle": ((-131, 2, 50), (.05, .32)), "Nozzle": ((-137, 0, 54), (.13, .22)),
        "Tape from the reel": ((-276, 3, -20), (.34, .90)), "Spools, on one\ndriven axle": ((-292, 17.6, 9), (.76, .74))}),
    "open": ([], -100, (-190, -250, 190), (-285, 0, 42), 55, ["Rack plate", "Y rail", "Belt", "Reel", "Wound tape", "Reel bar", "Needle", "Nozzle"], {
        "Turns on the lower rod": ((-310.6, -20.9, 53), (.10, .66)), "Clip off the upper rod": ((-329.5, -5.7, 52), (.03, .22)), "Toothed wheel": ((-290, -4, 74), (.62, .10)),
        "Spool, turned by the motor": ((-292, -17.6, 20), (.42, .93)), "Film lies on the spool": ((-270, -1, 21.4), (.66, .62))}),
    "cutaway": (["--cutaway"], 0, (-215, -420, 60), (-215, 0, 30), 50, ["Rack plate", "Reel", "Wound tape", "Reel bar", "Spring strip 1", "Damping pad 1", "Strip screw 1", "Peeler arm, slot 1", "Toothed wheel, slot 1", "Spool 1", "Spool 1 screw 1", "Spool 1 screw 2", "Spool 1 screw 3", "Peeler arm, slot 3", "Toothed wheel, slot 3"], {
        "Clicks onto the upper rod": ((-315, -4, 69), (.03, .07)), "Lower rod: the hinge": ((-311, -21, 53), (.24, .32)), "Toothed wheel presses\\nthe film on the spool": ((-292.5, -4, 21.7), (.02, .88)),
        "Y rail": ((-238, -45, 63), (.40, .17)), "Film turns back here": ((-149, -4, 18), (.56, .27)), "Spring strip": ((-180, -2.6, 9), (.50, .88)), "Parts, now bare": ((-137, -4, 13.5), (.78, .80)), "Tape": ((-262, -4, 9), (.31, .88)), "Needle": ((-131, 2, 45), (.88, .16)), "Nozzle": ((-139, -5, 45), (.72, .16))}),
    "extender": (["--cutaway", "--extender"], 0, (-172, -190, 75), (-168, 0, 17), 60, ["Rack plate", "Y rail", "Belt", "Reel", "Wound tape", "Reel bar", "Spring strip 1", "Damping pad 1", "Strip screw 1"], {
        "Film extender, on to the peeler": ((-195, -3.9, 21.2), (.12, .16)), "Cover film ends here": ((-166, -3.9, 21.3), (.42, .12)), "Glued on top of the film": ((-149.5, -3.9, 19.5), (.60, .88)), "Bare parts": ((-133, -2, 13.7), (.80, .84)), "Tape, film still on": ((-215, -4, 13.6), (.14, .88))}),
}
SHOTS["parts"] = ([], 0, (-303, -900, 49), (-303, 0, 49), 190, None, {})      # beside the photo of the real one
KEEP = ("Peeler arm", "Toothed wheel", "Spool", "Spool screw 1", "Spool screw 2", "Spool screw 3")
SIZE = (1600, 900)


def build(out):
    sys.path.insert(0, str(HERE)); import test
    def one(name):
        flags, angle, *_ = SHOTS[name]; d = test.build(out, name, *flags)
        pose = out / (name + "-pose.json"); pose.write_text(json.dumps({"commands": [{"command": "joint.drive", "params": {"joint": "Arm hinge", "value": angle}}]}))
        subprocess.run(["solidcraft-cli", "run", pose, "--in", d, "--out", out / (name + ".obj"), "--quality", "fine", "--quiet"], check=True)
    with ThreadPoolExecutor(4) as pool: list(pool.map(one, SHOTS))
    steps = json.loads((out / "assembly.json").read_text())["commands"] + json.loads((out / "extender.json").read_text())["commands"]
    (out / "colors.json").write_text(json.dumps({s["params"]["bodies"][0]: s["params"]["color"] for s in steps if s["command"] == "appearance.assign"}))


def blender(out, only):
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    colors = json.loads((out / "colors.json").read_text()); marks = {}
    for name, (_, _, cam, look, lens, hide, labels) in [(n, SHOTS[n]) for n in only]:
        bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
        bpy.ops.wm.obj_import(filepath=str(out / (name + ".obj")), up_axis="Z", forward_axis="Y")
        print("OBJECTS", name, sorted(o.name for o in bpy.data.objects)[:60])
        for o in list(bpy.data.objects):
            key = max((c for c in colors if o.name.replace("_", " ").startswith(c) or c == o.name), key=len, default=None)
            if (key not in KEEP) if hide is None else key in hide: bpy.data.objects.remove(o); continue
            m = bpy.data.materials.new(o.name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
            h = "#d5ecd9" if key == "Peeler arm" and name != "parts" else {"#f6f3ea": "#dcdad3", "#f2efe6": "#d0cdc4", "#ffffff": "#e4e4e0"}.get(colors[key], colors[key]); rgb = [(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)]
            b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = .45
            if key and ("rod" in key or "rail" in key or "axle" in key or "Spring" in key or "Needle" in key): b.inputs["Metallic"].default_value = .8; b.inputs["Roughness"].default_value = .3
            o.data.materials.clear(); o.data.materials.append(m)
            for p in o.data.polygons: p.use_smooth = False
        w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.86, .90, .94, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .55
        for at, e, s in (((-100, -300, 400), 1.7e6, 200), ((-450, 200, 350), .7e6, 250)):
            l = bpy.data.lights.new("l", "AREA"); l.energy = e; l.size = s; o = bpy.data.objects.new("l", l); o.location = at
            o.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(o)
        c = bpy.data.cameras.new("c"); c.lens = lens; c.clip_end = 5000; o = bpy.data.objects.new("c", c); o.location = cam
        o.rotation_euler = (Vector(look) - Vector(cam)).to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(o); sc.camera = o
        sc.render.resolution_x, sc.render.resolution_y = SIZE; sc.render.engine = "CYCLES"; sc.cycles.samples = 32; sc.cycles.use_denoising = True
        sc.view_settings.view_transform = "Standard"; sc.render.film_transparent = False
        try:
            bpy.context.preferences.addons["cycles"].preferences.compute_device_type = "METAL"; bpy.context.preferences.addons["cycles"].preferences.get_devices(); sc.cycles.device = "GPU"
        except Exception as e: print("CPU", e)
        sc.render.filepath = str(out / (name + "-plain.png")); bpy.ops.render.render(write_still=True)
        bpy.context.view_layer.update()
        marks[name] = [(t, *(lambda v: (v.x, 1 - v.y))(world_to_camera_view(sc, o, Vector(p))), *place) for t, (p, place) in labels.items()]
        (out / (name + "-marks.json")).write_text(json.dumps(marks[name]))


def label(out):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 27); W, H = SIZE
    for name in SHOTS:
        marks = json.loads((out / (name + "-marks.json")).read_text())
        im = Image.open(out / (name + "-plain.png")).convert("RGB"); d = ImageDraw.Draw(im)
        for t, x, y, *_ in marks:
            lx, ly = SHOTS[name][6][t][1]
            t = t.replace("\\n", "\n"); b = d.multiline_textbbox((lx * W, ly * H), t, font=font); b = (b[0] - 10, b[1] - 8, b[2] + 10, b[3] + 8)
            x, y = x * W, y * H; sx, sy = min(max(x, b[0]), b[2]), min(max(y, b[1]), b[3])
            d.line((sx, sy, x, y), fill="white", width=6); d.line((sx, sy, x, y), fill="#1f7a45", width=3); d.ellipse((x - 6, y - 6, x + 6, y + 6), fill="#1f7a45", outline="white", width=2)
            d.rounded_rectangle(b, 8, fill="white", outline="#1f7a45", width=2); d.multiline_text((lx * W, ly * H), t, font=font, fill="#1a1a1a")
        im.save(out / f"tape-3d-{name}.jpg", quality=88)


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    out = Path(a[0]).resolve()
    if a[1:2] == ["blender"]: blender(out, a[2:])
    elif a[1:] == ["label"]: label(out)
    else:
        out.mkdir(exist_ok=True); build(out)
        with ThreadPoolExecutor(2) as pool:                                       # two at a time
            list(pool.map(lambda n: subprocess.run(["blender", "-b", "--python", __file__, "--", out, "blender", n], check=True), SHOTS))
        subprocess.run([a[1], __file__, out, "label"], check=True)
