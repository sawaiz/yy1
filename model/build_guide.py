"""Pack the 3D model, NeoDen's stored positions and the HALO-90 board into one page: yy1/guide.html.

    python3 model/build_guide.py        needs only the files in this repository
"""
import csv, json, math, pathlib, sys
H = pathlib.Path(__file__).resolve().parent; ROOT = H.parent
sys.path.insert(0, str(H))
from fit_machine import M, OFF
data = json.loads((H / "guide_data.json").read_text())        # pads and outline of the board
cx, cy = M["board_centre"]
data |= dict(off=[OFF["x"], OFF["y"]], head1=M["head1"], head2=M["head2"], needle=M["needle"], up=M["up_camera"], tray=M["tray"], slots=M["slots"],
             board=[round(cx - data["centre"][0], 3), round(cy - data["centre"][1], 3)], fid=[[round(x - cx, 3), round(y - cy, 3)] for x, y in (M["board_marks"][i] for i in (0, 2, 1))])
HEIGHT = {"R": .35, "C": .5, "D": .45, "U1": .55, "U2": .83}
rows = list(csv.DictReader(open(ROOT / "examples/halo-90-0v6/design.csv")))
order = lambda r: ("RCDU".index(r["Ref"][0]), -int(r["Ref"][1:]) if r["Ref"][0] == "U" else int(r["Ref"][1:]))
data["parts"] = [dict(r=r["Ref"], x=float(r["PosX"]), y=float(r["PosY"]), a=float(r["Rot"]), h=HEIGHT.get(r["Ref"], HEIGHT.get(r["Ref"][0])))
                 for r in sorted((r for r in rows if r["Ref"][0] in "RCDU"), key=order)]
SKIP = ("circuit board", "board mark", "pink tray", "nRF9151", "hose")
mesh = []
for o in json.loads((H / "mesh.json").read_text()):
    if o["g"] in ("Electronics", "Frame", "Reach") or o["n"].startswith(SKIP): continue
    m = ""
    if o["g"] == "Head" and o["n"] != "box behind head": m = "h"
    elif o["n"].startswith(("gantry block", "Y carriage", "X beam", "X belt", "X rail")): m = "y"
    mesh.append(dict(n=o["n"], c=o["c"], m=m, v=[round(x, 2) for x in o["v"]], i=o["i"]))
html = (H / "guide_template.html").read_text()
dump = lambda v: json.dumps(v, separators=(",", ":"))
for k, v in (("/*THREE*/", (H / "three.min.js").read_text()), ("/*MESH*/[]", dump(mesh)), ("/*DATA*/{}", dump(data))):
    assert html.count(k) == 1, k; html = html.replace(k, v)
(ROOT / "yy1/guide.html").write_text(html); print("yy1/guide.html", len(html) // 1024, "KB,", len(data["parts"]), "parts")
