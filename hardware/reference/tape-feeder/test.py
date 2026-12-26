"""Checks the tape feeder assembly in SolidCraft: overlaps, the arm's swing and click, the feed, the needle and the film.

    python3 test.py        needs solidcraft-cli
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent


def build(folder, name, *flags):
    j, d = folder / (name + ".json"), folder / (name + ".sc")
    subprocess.run([sys.executable, HERE / "make_steps.py", j, *flags], check=True, capture_output=True)
    subprocess.run(["solidcraft-cli", "run", j, "--save", d, "--quiet"], check=True)
    return d


def run(design, steps, extra=()):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); (t / "in.json").write_text(json.dumps({"commands": [{"command": c, "params": p} for c, p in steps]}))
        r = subprocess.run(["solidcraft-cli", "run", t / "in.json", "--in", design, "--results", "--json-out", t / "out.json", *extra], capture_output=True, text=True)
        if r.returncode: sys.exit(r.stderr[-1500:])
        return json.loads((t / "out.json").read_text())


drive = lambda joint, v: ("joint.drive", {"joint": joint, "value": v})
ALL = ("inspect.interference", {})
hits = lambda r: {(i["a"], i["b"]): round(i["volume_mm3"], 2) for i in r["interferences"] if i["volume_mm3"] > .02}
ARM = ("inspect.interference", {"bodies": ["Peeler arm", "Toothed wheel"], "against": ["Upper rod", "Lower rod", "Y rail", "Belt", "Spool", "Cover film",
       "Slot block", "Rack plate", "Peeler arm, slot 1", "Peeler arm, slot 3", "Driven axle"]})
ANGLES = [0, 2, 4, 6, 8, 10, 12, 15, 18, 21, 25, 30, 40, 50, 60, 70, 80, 90, 100, 105, 110]
bad = []


def check(ok, text):
    print("ok  " if ok else "FAIL", text)
    if not ok: bad.append(text)


def swing(design):
    r = run(design, [("joint.limits", {"joint": "Arm hinge", "min": -120, "max": 10})] + [s for a in ANGLES for s in (drive("Arm hinge", -a), ARM)])
    return {a: hits(x) for a, x in zip(ANGLES, r[2::2])}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        d = Path(d); normal, ext, loose = build(d, "normal"), build(d, "extender", "--extender"), build(d, "loose", "--loose-clips")
        for n, f in (("without", normal), ("with", ext)):
            h = hits(run(f, [ALL])[0]); check(not h, f"closed, {n} extender: no parts overlap {h or ''}")
        s, o = swing(normal), swing(loose)
        only = {k for a in ANGLES if a <= 105 for k in s[a]}
        check(only == {("Upper rod", "Peeler arm")}, f"opening: the arm meets nothing but the upper rod {only}")
        grip = [a for a in ANGLES if s[a] and a < 60]
        check(grip and max(grip) <= 21, f"it leaves the upper rod between {min(grip)} and {max(grip)} degrees; most overlap {max(s[a][('Upper rod', 'Peeler arm')] for a in grip)} mm3")
        check(not any(s[a] for a in ANGLES if 21 < a <= 105) and s[110], "free from 25 to 105 degrees, then the upper rod stops it")
        g = [a for a in ANGLES if o[a] and a < 60]
        print("     with clip mouths as wide as the rods it overlaps at", g or "no angle", [o[a] for a in g])
        r = run(normal, [drive("Needle down", 11.5), ALL, drive("Needle down", 0), drive("Tape feed", 4), ALL, drive("Tape feed", -4), ALL])
        check(not hits(r[1]), f"needle down in a hole: touches nothing {hits(r[1]) or ''}")
        check(not hits(r[4]), f"tape one part on: no overlap {hits(r[4]) or ''}"); print("     tape one part back:", hits(r[6]) or "no overlap")
    sys.exit(bool(bad))
