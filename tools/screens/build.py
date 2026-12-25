"""Build our touchscreen pages (design.py) as DWIN files. Works offline; tools/bench/screen_install.py loads the result.

    python tools/screens/build.py BACKUP_FOLDER OUTPUT_FOLDER

Needs opencv, numpy and rsvg-convert. Pages use numbers NeoDen leaves empty: 40 to 48, with their pressed looks at 60 to 68. Pictures go in
blank files 57 to 59, icons in blank file 61, letters in blank files 19 to 21, and entries are added after NeoDen's own in files 13 (touch) and 14 (fields). No existing
entry is changed. Addresses are written to yy1/touchscreen.json, which the display driver reads.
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
FIRST_FREE, LAST_FREE = 37, 100
def crc16(data):
    c = 0xFFFF
    for x in data:
        c ^= x
        for _ in range(8):
            c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return c


# ---- DWIN file formats

def jpeg(svg, width=1024, height=600, quality=90):
    import cv2
    import numpy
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


def build(backup):
    d = design.design()
    read = lambda n: (pathlib.Path(backup) / ("%02d.bin" % n)).read_bytes()
    pictures = {}
    for p in d.pages:
        pictures[p.number], pictures[p.number + design.PRESSED] = jpeg(p.picture()), jpeg(p.picture(True), quality=72)
    lib = library(pictures)
    icons = library({i: (jpeg(design.svg(body, w, h), w, h, 93), w, h) for i, (w, h, body) in enumerate(d.icons)})
    if len(lib) > LIBRARY_FILES * SIZE or len(icons) > SIZE:
        raise ValueError("pictures don't fit: %d and %d bytes" % (len(lib), len(icons)))
    if len(d.styles) > 2 * len(design.FONT_FILES):
        raise ValueError("too many text styles")
    letters = {}
    for i, number in enumerate(design.FONT_FILES):
        glyphs = [(c, *style) for style in d.styles[2 * i:2 * i + 2] for c in font.CHARS]
        letters["font%d" % number] = library({k: font.letter(*g) for k, g in enumerate(glyphs)}) if glyphs else b""
        if len(letters["font%d" % number]) > SIZE:
            raise ValueError("letters don't fit in file %d" % number)
    touch = add_touch(read(13), d.pages)
    if touch is None:
        raise ValueError("too many touch areas")
    return dict(library=lib, icons=icons, touch=touch, fields=add_fields(read(14), d.pages), **letters), d


def addresses(d):
    return dict(pages={"job": design.JOB, "load": design.LOAD, "camera": design.CAMERA, "manual": design.MANUAL, "machine": design.MACHINE, "arm": design.ARM,
                       "empty": design.EMPTY, "problem": design.PROBLEM, "stopped": design.STOPPED},
                keys={str(v): k for k, v in design.KEY.items()}, key_address=design.KEYS, hold_address=design.HOLD, release_address=design.RELEASE,
                library=LIBRARY, live={n: v for n, v in d.live.items() if v["kind"] != "font"})


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    made, d = build(sys.argv[1])
    out = pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for name, data in made.items():
        (out / (name + ".bin")).write_bytes(data)
    MAP.write_text(json.dumps(addresses(d), indent=1) + "\n")
    font.WIDTHS.write_text(json.dumps({"chars": font.CHARS, "widths": font.widths()}, indent=0) + "\n")
    print("letters: " + ", ".join("%s %d bytes" % (n, len(v)) for n, v in made.items() if n.startswith("font")))
    print("%d pages %d bytes, %d icons %d bytes" % (len(d.pages), len(made["library"]), len(d.icons), len(made["icons"])))
