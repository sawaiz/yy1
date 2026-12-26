"""Generate one uploadable YY1 display package per front-side KiCad board.

python tools/screens/pcb_page.py BOARD.kicad_pcb BACKUP BASE_PAGES OUTPUT [--fixture screen.json]
BASE_PAGES is the console package built for this display and Pi font map.
"""
import argparse
import csv
import json
import math
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import build
from design import BRIGHT, LINE, PCB, SOFT, WHITE, caption, label, rect
from preview import draw

CYAN = "#6be5fa"
GOLD = "#ffcc70"


def export(board, cli):
    """Use KiCad itself for the contour, solder mask openings and ink, in one coordinate system."""
    layers = []
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "layer.svg"
        for layer, ink in [("F.Mask", GOLD), ("F.Silkscreen", "#bbdacc"), ("Edge.Cuts", WHITE)]:
            subprocess.run([cli, "pcb", "export", "svg", "--mode-single", "--black-and-white",
                            "--page-size-mode", "2", "--exclude-drawing-sheet", "-l", layer,
                            "-o", str(target), str(board)], check=True)
            data = target.read_text(encoding="utf-8")
            box = list(map(float, ET.fromstring(data).attrib["viewBox"].split()))
            if box[:2] != [0, 0] or min(box[2:]) <= 0 or (layers and box != bounds):
                raise ValueError("inconsistent KiCad layer bounds")
            bounds = box
            start = data.find("<g ")
            if start >= 0:
                body = data[start:data.rindex("</svg>")]
                layers.append(re.sub(r"#[a-fA-F0-9]{6}\b", ink, body))
    if not layers:
        raise ValueError("no board artwork")
    return bounds[2:], "".join(layers)


def fixture(path, size):
    cfg = json.loads(path.read_text()) if path else {}
    if "view_mm" in cfg and math.dist(size, cfg["view_mm"]) > .05:
        raise ValueError("board size differs from fixture profile")
    if "positions" in cfg:
        with (path.parent / cfg["positions"]).open(encoding="utf-8-sig") as src:
            marks = [(row["Ref"], float(row["PosX"]), float(row["PosY"]))
                     for row in csv.DictReader(src) if row["Ref"].startswith("FID")]
        if not marks or len({m[0] for m in marks}) != len(marks):
            raise ValueError("missing or duplicate fiducials")
        cfg["marks"] = marks
    return cfg


def circle(x, y, r, fill, stroke="none", width=1):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def artwork(name, size, layers, cfg):
    w, h = size
    title = cfg.get("title", name)
    if len(title) > 27:
        raise ValueError("use a shorter title in the fixture profile")
    out = [label(144, 126, title, 36, WHITE, 700), caption(997, 121, "Front   /   PCB map", BRIGHT, "end")]
    # KiCad can plot footprint references well outside the routed board.
    outline = cfg.get("outline_mm")
    if outline and not re.fullmatch(r"[MAZ0-9., +.-]+", outline):
        raise ValueError("invalid outline")
    shape = f'<path d="{outline}"/>' if outline else rect(0, 0, w, h, "white")
    out.append(f'<defs><clipPath id="board">{shape}</clipPath></defs>')
    layers = f'<g clip-path="url(#board)">{rect(0, 0, w, h, "#092e24")}{layers}</g>'
    if outline:
        layers += f'<path d="{outline}" fill="none" stroke="#88c8a9" stroke-width=".15"/>'
    carrier = cfg.get("carrier_mm")
    if carrier:
        cw, ch = carrier
        bx, by = cfg["pcb_center_mm"]
        if not (w/2 <= bx <= cw-w/2 and h/2 <= by <= ch-h/2):
            raise ValueError("PCB outside carrier")
        scale = min(366/cw, 344/ch)
        x0, y0 = 355-cw*scale/2, 346+ch*scale/2
        def xy(x, y):
            if not (0 <= x <= cw and 0 <= y <= ch):
                raise ValueError("point outside carrier")
            return x0+x*scale, y0-y*scale
        left, top = xy(0, ch)
        right, bottom = xy(cw, 0)
        # Symbolic YY1 back clamp, left stop and lower metal rail.
        out += [rect(left-17, top-17, right-left+34, 17, "#56635f"),
                rect(left-15, top, 15, bottom-top, "#899b92"),
                rect(left-30, bottom, right-left+60, 17, "#a3b2ac"),
                rect(left, top, right-left, bottom-top, "#134633", 'stroke="#549278" stroke-width="2"')]
        for x in (left+22, right-22):
            for y in (top-8.5, bottom+8.5):
                out += [circle(x, y, 5, "#202b26"), rect(x-3, y-1, 6, 2, SOFT)]
        for x, y in cfg.get("holes_mm", []):
            out.append(circle(*xy(x, y), scale, "#081410", GOLD, 2.4))
        for ref, x, y in cfg.get("marks", []):
            px, py = xy(x, y)
            out.extend([circle(px, py, 10, "none", CYAN, 2), circle(px, py, 3.2, WHITE),
                        label(px+(18 if x < cw/2 else -18), py+6, ref, 17, CYAN, 700,
                              "start" if x < cw/2 else "end")])
        out += [label(355, 580, f"{cw:g} × {ch:g} mm carrier   /   Front rail", 21, SOFT, 500, "middle"),
                rect(575, 155, 2, 418, LINE)]
        if "orientation" in cfg:
            out += [label(355, 218, cfg["orientation"], 20, WHITE, 500, "middle"),
                    '<path d="M355 191v-11m-5 5 5-5 5 5" stroke="white" fill="none" stroke-width="2"/>']
        holes = list(cfg.get("tooling_mm", []))
        if "tab_hole_mm" in cfg:
            holes.append(cfg["tab_hole_mm"])
        for dx, dy, diameter in holes:
            rx, ry = cfg["ring_center_mm"]
            layers += circle(w/2+rx-bx+dx, h/2+by-ry-dy, diameter/2, "#04100c", WHITE, .12)
        cx, cy = xy(bx, by)
        out.append(project(layers, size, cx, cy, scale))
        out += [project(layers, size, 796, 301, min(369/w, 286/h)),
                circle(627, 476, 10, "none", CYAN, 2), circle(627, 476, 3, WHITE),
                label(652, 483, "Fiducials", 21, CYAN),
                circle(817, 476, 6, "#04100c", WHITE, 1.5),
                label(835, 483, "PCB holes", 21),
                circle(627, 517, 6, "#081410", GOLD, 2),
                label(652, 524, "Mounting holes · estimated", 21, GOLD),
                label(615, 575, "Holder shown schematically", 19, SOFT)]
    else:
        out += [project(layers, size, 570, 341, min(802/w, 380/h)),
                label(570, 578, f"{w:.2f} × {h:.2f} mm   /   Front view", 22, SOFT, 500, "middle")]
    return "".join(out)


def project(body, size, cx, cy, scale):
    x, y = (v / 2 for v in size)
    return (f'<g xmlns:xlink="http://www.w3.org/1999/xlink" transform="translate({cx} {cy}) '
            f'scale({scale}) translate({-x} {-y})">{body}</g>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("board", "backup", "base", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--cli", default="kicad-cli")
    args = parser.parse_args()
    size, layers = export(args.board, args.cli)
    cfg = fixture(args.fixture, size)
    digest = hashlib.sha256(args.board.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if cfg.get("pcb_sha256", digest) != digest:
        parser.error("PCB revision differs from the fixture profile")
    cfg["pcb_sha256"] = digest
    art = artwork(args.board.stem, size, layers, cfg)
    if args.out.resolve() in (args.base.resolve(), args.backup.resolve()):
        parser.error("choose a separate output directory")
    made, design = build.build(args.backup, art, args.base)
    page = next(p for p in design.pages if p.number == PCB)
    args.out.mkdir(exist_ok=True, parents=True)
    for name, blob in made.items():
        (args.out / (name + ".bin")).write_bytes(blob)
    preview = draw(design, page, {"arm": 0, "state": 0, "banner": "PCB map"})
    (args.out / "preview.jpg").write_bytes(build.jpeg(preview, quality=94))
    (args.out / "board.json").write_text(json.dumps(dict(cfg, board=args.board.name, size=size), indent=2))
    print("Page", PCB, "library bytes", 8+int.from_bytes(made["library"][8:12], "big"))


if __name__ == "__main__":
    main()
