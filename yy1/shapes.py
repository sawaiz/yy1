"""What an owned part looks like, as simple solids for the page to draw.

Millimetres, z up from the board, nearest corner at large x and y. The solids are listed back to front.
  ["box", x0, x1, y0, y1, z0, z1, colour]   ["oval", x, y, z, radius, colour]   ["rod", x, y, z0, z1, radius, colour]
`exact` is False where only the kind of part is known and not its measurements.
"""
import re

from .tapes import from_datasheet, kind_of, size_of

METAL, GOLD, BLACK, WHITE = "#dfe4e4", "#dcb45a", "#5d6864", "#f1eee3"
GLOW = {"red": "#ff5a4d", "green": "#4fe07f", "blue": "#5aa2ff", "yellow": "#ffdf57", "orange": "#ff9c40", "white": "#fdfdf5"}
# length, width and height of the body, spacing of the pins, pins per long side: the usual outline of each package
PACKAGES = {"UFQFPN-28": (4, 4, .55, .5, 7), "LGA-14": (3, 2.5, .86, .5, 4), "TSSOP-20": (6.5, 4.4, 1, .65, 10), "SOP-28": (17.9, 7.5, 2.4, 1.27, 14)}


def box(x0, x1, y0, y1, z0, z1, colour):
    return ["box", *(round(v, 3) for v in (x0, x1, y0, y1, z0, z1)), colour]


def block(l, w, z0, z1, colour):
    return box(-l / 2, l / 2, -w / 2, w / 2, z0, z1, colour)


def row(n, pitch):
    return [(i - (n - 1) / 2) * pitch for i in range(n)]


def chip(l, w, h, body):
    e = l * .2
    return [box(-l / 2, -l / 2 + e, -w / 2, w / 2, 0, h, METAL), box(-l / 2 + e, l / 2 - e, -w / 2, w / 2, 0, h, body),
            box(l / 2 - e, l / 2, -w / 2, w / 2, 0, h, METAL)]


def led(l, w, h, glow, mark):
    e, m = l * .19, h * .47
    out = [block(l, w, 0, m, WHITE), box(-l / 2, -l / 2 + e, -w / 2, w / 2, m, m, METAL), box(l / 2 - e, l / 2, -w / 2, w / 2, m, m, METAL)]
    if mark:
        out.append(box(l / 2 - e, l / 2, w * .2, w / 2, m, m, "#25b05a"))
    return out + [box(-l * .1, l * .1, -w * .2, w * .2, m, m, glow), box(-l / 2 + e, l / 2 - e, -w / 2 + .03, w / 2 - .03, m, h, "glass")]


def flat_ic(l, w, h, pitch, n):
    across = [y for y in row(n if l == w else 3, pitch)]
    t = min(l, w) * .012
    pads = [box(x - pitch * .28, x + pitch * .28, w / 2, w / 2 + t, 0, h * .25, METAL) for x in row(n, pitch)]
    pads += [box(l / 2, l / 2 + t, y - pitch * .28, y + pitch * .28, 0, h * .25, METAL) for y in across]
    return [block(l, w, .02, h, BLACK), *pads, ["oval", -l * .36, -w * .34, h, min(l, w) * .06, "#dfe5e2"]]


def gull_ic(l, w, h, pitch, n):
    reach, wide, up, thin = w * .2, pitch * .32, h * .45, h * .12

    def leg(x, side):
        def y(a, b):
            return (a, b) if side > 0 else (-b, -a)
        parts = [box(x - wide / 2, x + wide / 2, *y(w / 2, w / 2 + reach * .5), up - thin, up, METAL),
                 box(x - wide / 2, x + wide / 2, *y(w / 2 + reach * .4, w / 2 + reach * .55), 0, up, METAL),
                 box(x - wide / 2, x + wide / 2, *y(w / 2 + reach * .5, w / 2 + reach), 0, thin, METAL)]
        return parts if side > 0 else parts[::-1]
    return [p for x in row(n, pitch) for p in leg(x, -1)] + [block(l, w, h * .08, h, BLACK)] + [p for x in row(n, pitch) for p in leg(x, 1)] + [
        ["oval", -l * .44, w * .28, h, w * .06, "#dfe5e2"]]


def header(l=20.3, w=8.8, h=9):
    wall, floor, dark = 1.1, 2.5, "#5a6561"
    pins = [box(x - .32, x + .32, y - .32, y + .32, floor, h - 1.5, GOLD) for y in (-1.27, 1.27) for x in row(6, 2.54)]
    return [block(l, w, 0, floor, dark), box(-l / 2, l / 2, -w / 2, -w / 2 + wall, floor, h, dark), box(-l / 2, -l / 2 + wall, -w / 2, w / 2, floor, h, dark),
            *pins, box(l / 2 - wall, l / 2, -w / 2, w / 2, floor, h, dark), box(-l / 2, -2.2, w / 2 - wall, w / 2, floor, h, dark),
            box(2.2, l / 2, w / 2 - wall, w / 2, floor, h, dark)]                 # the gap is the key


def side_header(l=20.3, w=9, h=8.8):
    face = w / 2
    pins = [box(x - .32, x + .32, face, face + .05, z - .32, z + .32, GOLD) for z in (h / 2 - 1.27, h / 2 + 1.27) for x in row(6, 2.54)]
    return [block(l, w, 0, h, "#5a6561"), box(-l / 2 + 1.1, l / 2 - 1.1, face, face, 1.1, h - 1.1, "#101312"), *pins]


def cable_socket(l=17.3, w=6, h=11):
    holes = [box(x - .45, x + .45, y - .45, y + .45, h, h, "#0b0d0c") for y in (-1.27, 1.27) for x in row(6, 2.54)]
    return [block(l, w * .8, 0, h * .18, "#5a6561"), block(l, w, h * .24, h * .5, "#5a6561"), block(l, w, h * .55, h, "#5a6561"), *holes]


def pogo(springs, l=16, w=4.8, h=3):
    top = [["rod", x, 0, h, h + (1.2 if springs else .1), .65, GOLD] for x in row(4, 2.5)]
    return [block(l, w, 0, h, "#5a6561"), ["oval", -l * .4, 0, h, 1.2, METAL], *top, ["oval", l * .4, 0, h, 1.2, METAL]]


def clip(l=21, w=7, h=3.6):
    return [box(-l / 2 - 2, -l / 2 + 1, -w / 2, w / 2, 0, .3, METAL), box(-l / 2, -l / 2 + .4, -w / 2, w / 2, .3, h, METAL),
            block(l, w, h, h + .3, METAL), box(-3.5, 3.5, -1.2, 1.2, h + .3, h + .3, "#8d9592"),
            box(l / 2 - .4, l / 2, -w / 2, w / 2, .3, h, METAL), box(l / 2, l / 2 + 2, -w / 2, w / 2, 0, .3, METAL)]


def look_of(item):
    """{"solids", "size", "exact"} for a part of the library, or None if nothing tells what it is."""
    text = " ".join(str(item.get(k) or "") for k in ("mpn", "description", "footprint"))
    low, sheet, foot = text.lower(), from_datasheet(item.get("mpn")) or {}, str(item.get("footprint") or "").upper()
    given = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*mm", low)
    given = (float(given[1]), float(given[2])) if given else None

    def out(solids, size, exact=True):
        return {"solids": solids, "size": size and " × ".join("%g" % v for v in size) + " mm", "exact": exact}
    if foot in PACKAGES:
        l, w, h, pitch, n = PACKAGES[foot]
        return out((gull_ic if "SOP" in foot else flat_ic)(l, w, h, pitch, n), (l, w))
    if "microphone" in low:
        l, w = given or (2.8, 1.8)
        return out([block(l, w, 0, .2, "#2f6b4a"), block(l * .94, w * .92, .2, .9, "#d9d3bd"), ["oval", l * .22, 0, .9, .25, "#0b0d0c"]], given, False)
    if "switch" in low:
        l, w = given or (3, 2)
        return out([block(l * 1.15, w * .5, 0, .12, METAL), block(l, w, 0, .45, BLACK), block(l * .92, w * .9, .45, .52, METAL),
                    ["rod", 0, 0, .52, .75, w * .24, "#5b6460"]], given, False)
    size = size_of(item.get("footprint")) or size_of(item.get("description"))
    if re.search(r"0201|0402|0603|0805|1206|1210", text) and size:
        l, w, *h = sheet.get("body") or size
        kind = kind_of(item.get("description"), item.get("footprint"))
        if kind == "led":
            glow = next((v for k, v in GLOW.items() if re.search(r"\b%s\b" % k, low)), "#e8c25a")
            return out(led(l, w, h[0] if h else w * .8, glow, "green mark" in (sheet.get("notes") or "")), (l, w))
        if kind == "capacitor":
            return out(chip(l, w, h[0] if h else min(w, .8), "#c9a877"), (l, w))
        return out(chip(l, w, h[0] if h else w * .7, "#3d4549"), (l, w))
    if "battery" in low:
        return out(clip(), None, False)
    if "pogo" in low:
        return out(pogo("receptacle" not in low), None, False)
    if "idc" in low:
        return out(side_header() if "right angle" in low else cable_socket() if "3-piece" in low else header(), None, False)
    if "connector" in low:
        blades = [box(x - .25, x + .25, 3, 5, 1.2, 2.6, GOLD) for x in row(4, 2)]
        return out([block(11, 6, 0, 4.2, "#5a6561"), *blades], None, False)
    return None
