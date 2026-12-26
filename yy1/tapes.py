"""What the tape of a part is like: from its datasheet, from a person, or the usual tape for its size.

Millimetres. `source` says where the numbers came from, and None means that it is not known.
`cathode` is where an LED or diode's cathode points: "holes" (the sprocket holes) or "away".
"""
import re

FIELDS = ("material", "colour", "width", "pitch", "pocket", "hole", "edge_to_hole", "hole_to_part", "thickness",
          "body", "cathode", "reel", "source", "notes")
SIZES = {"0201": (.6, .3), "0402": (1, .5), "0603": (1.6, .8), "0805": (2, 1.25), "1206": (3.2, 1.6), "1210": (3.2, 2.5),
         "SOT-23": (2.9, 2.4), "SOD-123": (3.6, 1.7)}
HOLE_TO_PART = {8: 3.5, 12: 5.5, 16: 7.5, 24: 11.5}      # EIA-481

# Read from the maker's own sheets. Only what the sheet says, except where noted.
DATASHEETS = {
    "KT-0603R": {
        "material": "embossed plastic", "colour": "black", "width": 8, "pitch": 4, "pocket": [1.75, .9, .7], "hole": 1.5,
        "edge_to_hole": 1.75, "hole_to_part": 3.5, "thickness": .3, "body": [1.6, .8, .6], "cathode": "holes", "reel": 4000,
        "source": "Hubei KENTO 0603-0.6 red, rev A.0, 2018-12-06",
        "notes": "Clear flat lens, green mark at the cathode. 179 mm reel. Use within 7 days of opening the bag, or bake 24 h at 60 °C. "
                 "Reflow 260 °C for 10 s at most. The sheet names no tape colour or plastic: black is from a photo of this reel."},
}


def size_of(footprint):
    """(length, width) from a package name, or None."""
    text = str(footprint or "").upper()
    given = re.search(r"(\d+(?:\.\d+)?)X(\d+(?:\.\d+)?)", text)
    if given:
        return float(given[1]), float(given[2])
    return next((v for k, v in SIZES.items() if k in text), None)


def kind_of(part, footprint="", note=""):
    text = " ".join((part or "", footprint or "", note or ""))
    if re.search(r"\bLED|LED_", text, re.I):
        return "led"
    if not re.search(r"0201|0402|0603|0805|1206|1210", text):
        return "ic"
    return "capacitor" if re.search(r"\d\s*[pnuµ]F?\b|(^|\s)C_", text, re.I) else "resistor"


def usual(part, footprint="", note=""):
    """The common EIA-481 tape for this size. A guess, and marked as one."""
    size, kind = size_of(footprint) or size_of(part), kind_of(part, footprint, note)
    if not size:
        return dict.fromkeys(FIELDS) | {"source": None}
    long, short = max(size), min(size)
    flat = kind in ("resistor", "capacitor") and long <= 3.2 and short <= 1.6
    width = 8 if long <= 3.4 else 12 if long <= 8 else 16 if long <= 12.5 else 24
    pitch = 2 if long <= 1 else 4 if long <= 3.4 else 8 if long <= 7 else 12 if long <= 9 else 16
    high = min(.6, short) if kind != "ic" else .8
    return {"material": "paper" if flat else "embossed plastic", "colour": "white" if flat else "black", "width": width, "pitch": pitch,
            "pocket": [round(long + .2, 2), round(short + .2, 2), round(high + .1, 2)], "hole": 1.5, "edge_to_hole": 1.75,
            "hole_to_part": HOLE_TO_PART[width], "thickness": .3 if not flat else None, "body": [long, short, high],
            "cathode": None, "reel": None, "source": None, "notes": ""}


def from_datasheet(part):
    text = str(part or "").upper()
    found = next((v for k, v in DATASHEETS.items() if k in text), None)
    return dict(found) if found else None


def describe(part, footprint="", note="", stored=None):
    """Everything known, gaps filled with the usual tape. `guessed` lists what was filled in."""
    known = {k: v for k, v in (stored or {}).items() if k in FIELDS and v is not None and v != ""}
    out = usual(part, footprint, note)
    guessed = [k for k in ("material", "colour", "width", "pitch", "pocket", "body") if k not in known and out[k] is not None]
    return {**out, **known, "guessed": guessed, "kind": kind_of(part, footprint, note)}
