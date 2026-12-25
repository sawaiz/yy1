"""Pack mesh.json, cameras.json and the photos into one offline page: viewer.html"""
import base64, json, pathlib, subprocess, tempfile
H = pathlib.Path(__file__).parent; IMG = H.parent / "docs/images"
PH = {"13": ("Front, high", "front-left-high"), "14": ("Front, low", "front-left-low"), "23": ("Left feeders", "left-feeders-nozzles"),
      "15": ("Right feeders", "right-feeders"), "16": ("Right rear (test photo)", "right-rear"), "21": ("Head", "head-front")}
cams = json.loads((H / "cameras.json").read_text())["cams"]; photos = []
for k, (t, f) in PH.items():
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["sips", "-Z", "1400", "-s", "formatOptions", "70", str(IMG / f"yy1-1645-{f}.jpg"), "--out", d + "/a.jpg"], check=True, capture_output=True)
        b = base64.b64encode(open(d + "/a.jpg", "rb").read()).decode()
    photos.append(dict(t=t, c=cams[k], src="data:image/jpeg;base64," + b))
html = (H / "viewer_template.html").read_text()
for k, v in (("/*THREE*/", (H / "three.min.js").read_text()), ("/*MESH*/[]", (H / "mesh.json").read_text()), ("/*PHOTOS*/[]", json.dumps(photos))):
    assert html.count(k) == 1, k; html = html.replace(k, v)
(H / "viewer.html").write_text(html); print("viewer.html", len(html) // 1024, "KB")
