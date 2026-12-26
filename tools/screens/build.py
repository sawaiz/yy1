"""Build our touchscreen pages (design.py) as DWIN files. Works offline; tools/bench/screen_install.py loads the result.

    python tools/screens/build.py BACKUP_FOLDER OUTPUT_FOLDER

Needs opencv, numpy and rsvg-convert. Pages use numbers NeoDen leaves empty: 40 to 51, with pressed looks for the controls at 60 to 70. Pictures go in
blank files 57 to 59, icons in blank file 61, letters in blank files 18 to 21, and entries are added after NeoDen's own in files 13 (touch) and 14 (fields). No existing
entry is changed. Addresses are written to yy1/touchscreen.json, which the display driver reads,
and for the start page to firmware/src/screen_map.h.
"""
import json
import pathlib
import struct
import subprocess
import sys

import design
import font

SIZE = 0x40000
LIBRARY, LIBRARY_FILES = 57, 3
MAP = pathlib.Path(__file__).parents[2] / "yy1" / "touchscreen.json"
HEADER = pathlib.Path(__file__).parents[2] / "firmware" / "src" / "screen_map.h"
FONT = MAP.with_name("font.json")
FIRST_FREE, LAST_FREE = 37, 100
def crc16(data):
    c = 0xFFFF
    for x in data:
        c ^= x
        for _ in range(8):
            c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return c


# ---- DWIN file formats

def jpeg(svg, width=1024, height=600, quality=78):
    import cv2
    import numpy
    if sys.platform == "win32":
        import resvg_py
        png = resvg_py.svg_to_bytes(svg_string=svg.decode(), width=width, height=height)
    else:
        png = subprocess.run(["rsvg-convert", "-w", str(width), "-h", str(height)], input=svg, stdout=subprocess.PIPE, check=True).stdout
    image = cv2.imdecode(numpy.frombuffer(png, numpy.uint8), cv2.IMREAD_COLOR)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_OPTIMIZE, 0, cv2.IMWRITE_JPEG_PROGRESSIVE, 0])[1].tobytes()


def entry(data, width=1024, height=600):
    """One library picture. The scan header is padded so the picture data starts on a 4-byte boundary, as DWIN's own tool does."""
    i, kinds = 2, []
    while True:
        length = struct.unpack_from(">H", data, i + 2)[0]
        kinds.append(data[i + 1])
        if data[i + 1] == 0xDA:
            break
        i += 2 + length
    if kinds != [0xE0, 0xDB, 0xDB, 0xC0, 0xC4, 0xC4, 0xC4, 0xC4, 0xDA] or length != 12:
        raise ValueError("unexpected JPEG layout %s" % kinds)
    pad = -(10 + i + 2 + length) % 4
    head = data[:i + 2] + struct.pack(">H", length + pad) + data[i + 4:i + 2 + length] + b"\xff" * pad
    body = data[i + 2 + length:data.rindex(b"\xff\xd9") + 2]
    body += bytes(-len(body) % 4 + 8)
    return struct.pack(">HHHI", width, height, len(head), len(body)) + head + body


def library(pictures):
    """pictures: {number: JPEG, or (JPEG, width, height)}"""
    count = max(pictures) + 1
    if len(pictures) > 255:
        raise ValueError("too many pictures")
    table, blobs, at = [0] * count, b"", 16 + 4 * count
    for number, data in sorted(pictures.items()):
        table[number] = at + len(blobs)
        blobs += entry(*data) if isinstance(data, tuple) else entry(data)
    rest = struct.pack(">I", 8 + 4 * count + len(blobs)) + struct.pack(">HBB", 1024, len(pictures), 0) + struct.pack(">%dI" % count, *table) + blobs
    return b"DGUS_3" + struct.pack("<H", crc16(rest)) + rest


def touch_records(data):
    """Every touch area in file 13, and the offset where the list ends."""
    found, i = [], 0
    while data[i:i + 2] != b"\xff\xff":
        j = i + 16
        while data[j] == 0xFE:
            j += 16
        found.append(data[i:j])
        i = j
    return found, i


def add_touch(original, screens):
    records, end = touch_records(original)
    if any(r[1] in {s.number for s in screens} for r in records):
        raise ValueError("a page number is already in use")
    order = sorted(records + [b for s in screens for b in s.touch], key=lambda r: r[1])
    new = b"".join(order) + b"\xff\xff"
    return new + original[len(new):] if len(new) <= 0x8000 else None


def add_fields(original, screens):
    out, end = bytearray(original), max(struct.unpack_from(">I", original, 16 + 4 * p)[0] & 0xFFFFFF for p in range(4092))
    at = end
    for s in screens:
        if not FIRST_FREE <= s.number <= LAST_FREE or original[16 + 4 * s.number]:
            raise ValueError("page %d is in use" % s.number)
    by_page = {s.number: s.fields for s in screens}
    for page in range(min(by_page), 4092):
        rows = by_page.get(page, [])
        struct.pack_into(">I", out, 16 + 4 * page, len(rows) << 24 | at)
        for row in rows:
            assert len(row) == 32
            out[at:at + 32] = row
            at += 32
    if at > 0x8000:
        raise ValueError("too many fields for one block")
    return bytes(out)


def build(backup, pcb=None, base=None):
    d = design.design(pcb)
    read = lambda n: (pathlib.Path(backup) / ("%02d.bin" % n)).read_bytes()
    pictures = {}
    if base:
        # Keep the installed font metrics and the JPEGs of unrelated pages.
        from icl import pictures as unpack
        source = (base / "library.bin").read_bytes()
        end = 8 + int.from_bytes(source[8:12], "big")
        if (len(source) != LIBRARY_FILES * SIZE or source[-8:] != b"YY1:0.9\0"
                or crc16(source[8:end]) != int.from_bytes(source[6:8], "little")):
            raise ValueError("invalid base library or wrong release")
        pictures = {n: image for n, w, h, image in unpack(source, 0) if (w, h) == (1024, 600)}
    for p in d.pages:
        if p.number == design.PCB:
            continue  # static map shares the same picture while a menu key is down
        if not base or p.number == design.MACHINE:
            pictures[p.number], pictures[p.number + design.PRESSED] = jpeg(p.picture()), jpeg(p.picture(True), quality=56)
        if p.number not in pictures or p.number + design.PRESSED not in pictures:
            raise ValueError("incomplete base pages")
    page = next(p for p in d.pages if p.number == design.PCB)
    for quality in (87, 80, 72, 64, 56, 48):
        pictures[design.PCB] = jpeg(page.picture(), quality=quality)
        lib = library(pictures)
        if len(lib) <= LIBRARY_FILES * SIZE - 8:
            break
    icons = (base / "icons.bin").read_bytes() if base else library({
        i: (jpeg(design.svg(body, w, h), w, h, 88), w, h) for i, (w, h, body) in enumerate(d.icons)})
    if len(lib) > LIBRARY_FILES * SIZE or len(icons) > SIZE:
        raise ValueError("pictures don't fit: %d and %d bytes" % (len(lib), len(icons)))
    letters = {}
    for number in (design.BIG_FILE,) + design.FONT_FILES:
        glyphs = [(c, *style) for style, (file, _) in d.styles.items() if file == number for c in font.CHARS[style[0]]]
        if base:
            letters["font%d" % number] = (base / ("font%d.bin" % number)).read_bytes()
        else:
            letters["font%d" % number] = library({k: font.letter(*g) for k, g in enumerate(glyphs)}) if glyphs else b""
        if len(letters["font%d" % number]) > SIZE:
            raise ValueError("letters don't fit in file %d" % number)
    if base:
        for name, blob in dict(icons=icons, **letters).items():
            if (blob[:6] != b"DGUS_3" or len(blob) != int.from_bytes(blob[8:12], "big") + 8
                    or crc16(blob[8:]) != int.from_bytes(blob[6:8], "little")):
                raise ValueError("invalid base library: " + name)
    touch = add_touch(read(13), d.pages)
    if touch is None:
        raise ValueError("too many touch areas")
    # The Pi reads the final four words of file 59 via the display flash-read command.
    if len(lib) > LIBRARY_FILES * SIZE - 8:
        raise ValueError("no room for page version")
    lib = lib.ljust(LIBRARY_FILES * SIZE - 8, b"\xff") + b"YY1:0.9\0"
    return dict(library=lib, icons=icons, touch=touch, fields=add_fields(read(14), d.pages), **letters), d


def addresses(d):
    return dict(pages=design.PAGES, keys={str(v): k for k, v in design.KEY.items()}, key_address=design.KEYS, library=LIBRARY, live=d.live)



def header(d, widths):
    """What the main board needs to draw the start page by itself."""
    rows = ["headline", "board", "needle", "part", "camera", "controller"]
    texts = rows + ["advice", "time", "version"]
    items = ["boot_" + t for t in texts]
    table = lambda size: "\n".join("      " + " ".join("%d," % widths[size][chr(c)] for c in range(r, min(r + 16, 127))) for r in range(32, 127, 16))
    places = "\n".join("    { 0x%04X, %d, %d, %d, %d, %d, %d, %d }," % (v["address"], v["x"], v["y"], v["width"], v["align"], v["size"] == 36, v["file"], v["first"])
                       for v in (d.live[t] for t in items))
    return """/* Made by tools/screens/build.py from the page design. Don't edit. */
#ifndef SCREEN_MAP_H
#define SCREEN_MAP_H
#include <stdint.h>
#define SCREEN_PAGE     %d
#define SCREEN_LIBRARY  %d
#define SCREEN_KEYS     0x%04X
#define SCREEN_KEY_STOP %d
#define SCREEN_KEY_OFF  %d
/* The first SCREEN_LAMPS texts have a lamp beside them. */
enum { %s, SCREEN_TEXTS };
#define SCREEN_LAMPS    %d
enum { LAMP_GREY, LAMP_GREEN, LAMP_AMBER };
struct screen_text { uint16_t address, x, y, width; uint8_t right, large, file; uint16_t first; };
#ifdef SCREEN_MAP_DATA
static const uint16_t screen_lamp[SCREEN_LAMPS] = { %s };
static const struct screen_text screen_text[SCREEN_TEXTS] = {
%s
};
static const uint8_t screen_width[2][95] = {    /* 24 and 36 px letters, space to ~ */
    {
%s
    }, {
%s
    }
};
#endif
#endif
""" % (design.START, LIBRARY, design.KEYS, design.KEY["stop"], design.KEY["all_off"], ", ".join("SCREEN_" + t.upper() for t in texts), len(rows),
       ", ".join("0x%04X" % d.live["lamp_" + r]["address"] for r in rows), places, table("24"), table("36"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    made, d = build(sys.argv[1])
    out = pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for name, data in made.items():
        (out / (name + ".bin")).write_bytes(data)
    MAP.write_text(json.dumps(addresses(d), indent=1) + "\n", newline="\n")
    HEADER.write_text(header(d, font.measures()["widths"]), newline="\n")
    FONT.write_text(json.dumps(font.measures(), indent=0) + "\n", newline="\n")
    print("letters: " + ", ".join("%s %d bytes" % (n, len(v)) for n, v in made.items() if n.startswith("font")))
    print("%d pages %d bytes, %d icons %d bytes" % (len(d.pages), len(made["library"]), len(d.icons), len(made["icons"])))
