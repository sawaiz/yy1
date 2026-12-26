"""Stores a board's outline for the PCB map, from its KiCad file.

    python tools/setup/board_outline.py BOARD.kicad_pcb yy1/boards/NAME.json

Keeps the edge and where each front part sits. The map uses the parts to recognise the board in a job and to lay the edge around them.
Without this the map still shows and finds every part, only without the edge.
"""
import json
import math
import re
import sys
from pathlib import Path


def tree(text):
    """KiCad's nested lists."""
    stack = [[]]
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+', text):
        if token == "(":
            stack.append([])
        elif token == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(token.strip('"'))
    return stack[0][0]


def get(node, key):
    return next((n[1:] for n in node if isinstance(n, list) and n and n[0] == key), None)


def point(node, key):
    x, y = map(float, get(node, key)[:2])
    return x, -y                              # KiCad's Y points down the page


def arc(a, m, b, step=8):
    """Points along the arc from a through m to b, about every 8 degrees."""
    d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]))
    if abs(d) < 1e-9:
        return [a, b]
    sq = [p[0] ** 2 + p[1] ** 2 for p in (a, m, b)]
    cx = (sq[0] * (m[1] - b[1]) + sq[1] * (b[1] - a[1]) + sq[2] * (a[1] - m[1])) / d
    cy = (sq[0] * (b[0] - m[0]) + sq[1] * (a[0] - b[0]) + sq[2] * (m[0] - a[0])) / d
    angle = lambda p: math.atan2(p[1] - cy, p[0] - cx)
    start, turn = angle(a), (angle(b) - angle(a)) % (2 * math.pi)
    if (angle(m) - start) % (2 * math.pi) > turn:
        turn -= 2 * math.pi
    n, r = max(2, math.ceil(abs(math.degrees(turn)) / step)), math.dist(a, (cx, cy))
    return [(cx + r * math.cos(start + turn * i / n), cy + r * math.sin(start + turn * i / n)) for i in range(n + 1)]


def read(text):
    lines, parts = [], {}
    for node in tree(text):
        if not isinstance(node, list):
            continue
        if node[0].startswith("gr_") and (get(node, "layer") or [""])[0] == "Edge.Cuts":
            if node[0] == "gr_line":
                lines.append([point(node, "start"), point(node, "end")])
            elif node[0] == "gr_arc":
                lines.append(arc(point(node, "start"), point(node, "mid"), point(node, "end")))
            elif node[0] == "gr_rect":
                (x0, y0), (x1, y1) = point(node, "start"), point(node, "end")
                lines.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
            elif node[0] == "gr_circle":
                (cx, cy), e = point(node, "center"), point(node, "end")
                r = math.dist((cx, cy), e)
                lines.append([(cx + r * math.cos(i * math.pi / 24), cy + r * math.sin(i * math.pi / 24)) for i in range(49)])
            else:
                raise SystemExit("can't read a %s on the board's edge" % node[0])
        elif node[0] == "footprint" and get(node, "layer") == ["F.Cu"]:
            name = next((n[2] for n in node if isinstance(n, list) and n[:2] == ["property", "Reference"]), None)
            if name:
                parts[name] = point(node, "at")
    if not lines or not parts:
        raise SystemExit("no edge or no parts found")
    near = lambda p: [round(v, 3) for v in p]
    return {"parts": {k: near(v) for k, v in sorted(parts.items())}, "lines": [[near(p) for p in line] for line in lines]}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    made = read(Path(sys.argv[1]).read_text(encoding="utf-8"))
    Path(sys.argv[2]).write_text(json.dumps(made, separators=(",", ":")) + "\n")
    print("%d parts, %d lines" % (len(made["parts"]), sum(len(p) - 1 for p in made["lines"])))
