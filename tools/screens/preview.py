"""Draw our pages with example values, as the display should show them.

    python tools/screens/preview.py OUTPUT_FOLDER

The built-in display font is replaced by Menlo, so live text looks smoother here than on the screen.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[2]))
import design  # noqa: E402
from yy1 import touchscreen  # noqa: E402


def draw(d, page, values):
    out = "".join(page.back + page.up)
    for kind, name, *a in page.previews:
        v = values.get(name)
        if v is None:
            continue
        if kind == "text":
            x, y, w, size, colour, align = a
            at, anchor = ((x, "start"), (x + w, "end"), (x + w / 2, "middle"))[align]
            out += '<text x="%g" y="%g" font-family="Menlo, monospace" font-size="%g" fill="%s" text-anchor="%s">%s</text>' % (at, y + size * .88, size * .83, colour, anchor, design.escape(v))
        elif kind == "state" and 0 <= v < d.live[name]["count"]:
            out += design.place(a[0], a[1], d.icons[d.live[name]["first"] + v][2])
        elif kind == "number":
            x, y, font, right = a
            f, s = d.live[font], str(v)
            x -= f["width"] * len(s) if right else 0
            out += "".join(design.place(x + i * f["width"], y, d.icons[f["first"] + int(c)][2]) for i, c in enumerate(s))
        elif kind == "drawing":
            hexed = lambda c: "#%02x%02x%02x" % ((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)
            for x0, y0, x1, y1, c in v:
                frame = d.live[name]["kind"] == "frames"
                out += design.rect(x0, y0, x1 - x0, y1 - y0, "none" if frame else hexed(c), 0, 'stroke="%s" stroke-width="2"' % hexed(c) if frame else "")
    return design.svg(out)


if __name__ == "__main__":
    d, out = design.design(), pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    values = touchscreen.example()
    for p in d.pages:
        (out / ("own-%s.svg" % next(k for k, v in touchscreen.MAP["pages"].items() if v == p.number))).write_bytes(draw(d, p, values))
