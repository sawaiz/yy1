"""Draw our pages with example values, as the display should show them.

    python tools/screens/preview.py OUTPUT_FOLDER
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[2]))
import design  # noqa: E402
import font  # noqa: E402
from yy1 import touchscreen  # noqa: E402


def draw(d, page, values):
    out = "".join(page.back + page.up)
    for kind, name, *a in page.previews:
        v = values.get(name)
        if v is None:
            continue
        if kind == "text":
            x, y, w, size, colour, align = a
            place = next(n for n, i in d.live.items() if (n == name or i.get("same_as") == name) and (i["x"], i["y"], i["size"]) == (x, y, size))
            out += "".join('<text x="%g" y="%g" font-size="%g" font-weight="%d" fill="%s">%s</text>' % (at, y + font.baseline(size), font.FACES[size][0], font.WEIGHT[font.FACES[size][1]], colour, design.escape(c))
                           for c, at in touchscreen.typeset(d.live[place], v))
        elif kind == "state" and 0 <= v < d.live[name]["count"]:
            out += design.place(a[0], a[1], d.icons[d.live[name]["first"] + v][2])
        elif kind == "drawing":
            hexed = lambda c: "#%02x%02x%02x" % ((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)
            for x0, y0, x1, y1, c in v:
                out += design.rect(x0, y0, x1 - x0, y1 - y0, hexed(c))
        elif kind == "lines":
            hexed = lambda c: "#%02x%02x%02x" % ((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)
            for c, x0, y0, x1, y1 in v:
                out += '<path d="M%d %dL%d %d" stroke="%s" stroke-linecap="square"/>' % (x0, y0, x1, y1, hexed(c))
    return design.svg(out)


if __name__ == "__main__":
    d, out = design.design(), pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    values = touchscreen.example()
    for p in d.pages:
        (out / ("own-%s.svg" % next(k for k, v in touchscreen.MAP["pages"].items() if v == p.number))).write_bytes(
            draw(d, p, {**values, **{"problem": {"state": 4}, "stopped": {"state": 5, "arm": 0}, "empty": {"state": 1, "banner": ""},
                                          "ready": {"state": 0, "arm": 0, "main": 3, "banner": "", "map_pick": [], "map_lines": [(touchscreen.WAITING if c == touchscreen.WHITE else c, *r) for c, *r in values["map_lines"]]}}.get(p.title, {})}))
