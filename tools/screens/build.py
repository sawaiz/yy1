"""Build our own touchscreen pages as DWIN files. Works offline; tools/bench/screen_install.py loads the result.

    python tools/screens/build.py BACKUP_FOLDER OUTPUT_FOLDER

Needs opencv, numpy and rsvg-convert. Pages use numbers NeoDen leaves empty (40 to 42), a library in blank files 57 to 59, and
entries added after NeoDen's own in files 13 (touch) and 14 (fields). No existing entry is changed.
"""
import json
import pathlib
import struct
import subprocess
import sys

from mockups import CARD, DIM, INK, Page

SIZE = 0x40000
LIBRARY, LIBRARY_FILES = 57, 3
FIRST_FREE, LAST_FREE = 37, 100
KEY = 0x2F00                       # every button reports its number here
COLOURS = {INK: 0xF7BE, "green": 0x4F0F, "amber": 0xFE27, "red": 0xF9E7}


def crc16(data):
    c = 0xFFFF
    for x in data:
        c ^= x
        for _ in range(8):
            c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return c


# ---- page design

class Screen(Page):
    """A page whose live values and buttons become display fields and touch areas."""
    names = {}

    def __init__(self, number, title, tabs):
        self.o, self.number, self.fields, self.buttons = [], number, [], []
        self.rect(0, 0, 1024, 600, "#0f172a", 0)
        self.rect(0, 0, 1024, 56, CARD, 0)
        self.text(20, 37, title, 24, bold=True)
        self.value("state", 480, 8, 340, 40, 24)
        self.press(1, 840, 8, 170, 40, "STOP", "#dc2626")
        for i, (page, name) in enumerate(tabs):
            self.press(10 + i, 12 + i * 337, 544, 326, 48, name, "#2563eb" if page == number else "#334155", page)

    def value(self, name, x, y, w, h, size=24, colour=INK):
        address = self.names.setdefault(name, 0x2000 + 0x20 * len(self.names))
        self.rect(x, y, w, h, "#111c33", 5, 'stroke="#334155"')
        self.fields.append(struct.pack(">HHHH", 0x5A11, 0xFFFF, 13, address) + struct.pack(">HHH", x + 8, y + 2, COLOURS[colour])
                           + struct.pack(">HHHHH", x + 8, y + 2, x + w - 8, y + h - 2, min(60, (w - 16) // (size // 2)))
                           + bytes([0, 0x17, size, size, 0x11, 0, 0, 0]))

    def drawing(self, name, x, y, w, h):
        address = self.names.setdefault(name, 0x2800 + 0x200 * sum(n.startswith("draw") for n in self.names))
        self.fields.append(struct.pack(">HHHH", 0x5A21, 0xFFFF, 8, address) + struct.pack(">HHHH", x, y, x + w, y + h) + bytes(16))

    def press(self, key, x, y, w, h, label, fill="#334155", page=0xFF00):
        self.rect(x, y, w, h, fill)
        self.text(x + w / 2, y + h / 2 + 8, label, 22, bold=True, anchor="middle")
        self.buttons.append(struct.pack(">HHHHHHHH", self.number, x, y, x + w, y + h, page, 0xFF00, 0xFE05)
                            + b"\xfe" + struct.pack(">HBH", KEY, 0, key) + bytes(10))

    def svg(self):
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="600" font-family="Helvetica, Arial, sans-serif">'
                + "".join(self.o) + "</svg>").encode()


def pages():
    Screen.names = {}
    tabs = ((40, "Job"), (41, "Load parts"), (42, "Camera"))
    job = Screen(40, "Job", tabs)
    job.value("job", 20, 72, 640, 44, 32)
    job.rect(20, 128, 640, 30, "#334155", 0)
    job.drawing("draw_progress", 20, 128, 640, 30)
    job.value("progress", 20, 170, 640, 40)
    for i, (k, v) in enumerate((("Part", "part"), ("Feeder", "feeder"), ("Nozzle", "nozzle"), ("Step", "step"))):
        job.text(20, 253 + i * 52, k, 21, DIM)
        job.value(v, 130, 226 + i * 52, 530, 42)
    job.value("agent", 20, 436, 640, 42, 24, "amber")
    for i, (n, c) in enumerate((("Pause", "#b45309"), ("Resume", "#15803d"), ("Skip part", "#334155"))):
        job.press(2 + i, 20 + i * 217, 486, 206, 48, n, c)
    job.rect(684, 72, 320, 462, CARD)
    job.text(700, 104, "Board", 20, DIM)
    job.rect(714, 120, 260, 390, "#166534", 0)
    job.drawing("draw_board", 714, 120, 260, 390)

    load = Screen(41, "Load parts", tabs)
    load.value("change", 20, 72, 640, 42)
    load.rect(20, 124, 640, 350, CARD)
    load.value("slot", 40, 136, 600, 60, 48)
    for i, (k, v) in enumerate((("Part", "load_part"), ("Value", "load_value"), ("Tape", "load_tape"), ("Face", "load_face"))):
        load.text(40, 242 + i * 62, k, 21, DIM)
        load.value(v, 140, 213 + i * 62, 500, 44)
    load.press(5, 20, 486, 310, 48, "Back")
    load.press(6, 350, 486, 310, 48, "Loaded", "#15803d")
    load.rect(684, 72, 320, 462, CARD)
    load.text(700, 104, "Where", 20, DIM)
    load.drawing("draw_slots", 704, 112, 280, 416)

    camera = Screen(42, "Camera check", tabs)
    camera.rect(20, 72, 520, 400, "#020617", 0)
    camera.rect(279, 82, 2, 380, "#7f1d1d", 0)
    camera.rect(30, 271, 500, 2, "#7f1d1d", 0)
    camera.drawing("draw_outline", 20, 72, 520, 400)
    camera.value("verdict", 564, 72, 440, 52, 32, "green")
    for i, (k, v) in enumerate((("Expected", "expected"), ("Measured", "measured"), ("Offset", "offset"), ("Turned", "turned"), ("Vacuum", "vacuum"))):
        camera.text(564, 168 + i * 56, k, 21, DIM)
        camera.value(v, 684, 140 + i * 56, 320, 44)
    camera.value("looks", 564, 424, 440, 48)
    for i, (n, c) in enumerate((("Look again", "#334155"), ("Place it", "#15803d"), ("Throw away", "#b91c1c"))):
        camera.press(7 + i if i < 2 else 9, 20 + i * 332, 486, 320, 48, n, c)
    return [job, load, camera]


# ---- DWIN file formats

def jpeg(svg):
    import cv2
    import numpy
    png = subprocess.run(["rsvg-convert", "-w", "1024", "-h", "600"], input=svg, stdout=subprocess.PIPE, check=True).stdout
    image = cv2.imdecode(numpy.frombuffer(png, numpy.uint8), cv2.IMREAD_COLOR)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90, cv2.IMWRITE_JPEG_OPTIMIZE, 0, cv2.IMWRITE_JPEG_PROGRESSIVE, 0])[1].tobytes()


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
    """pictures: {page number: JPEG}"""
    count = max(pictures) + 1
    table, blobs, at = [0] * count, b"", 16 + 4 * count
    for number, data in sorted(pictures.items()):
        table[number] = at + len(blobs)
        blobs += entry(data)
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
    order = sorted(records + [b for s in screens for b in s.buttons], key=lambda r: r[1])
    new = b"".join(order) + b"\xff\xff"
    return new + original[len(new):] if len(new) <= 0x4000 else None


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
    screens = pages()
    read = lambda n: (pathlib.Path(backup) / ("%02d.bin" % n)).read_bytes()
    lib = library({s.number: jpeg(s.svg()) for s in screens})
    if len(lib) > LIBRARY_FILES * SIZE:
        raise ValueError("pictures don't fit")
    touch, fields = add_touch(read(13), screens), add_fields(read(14), screens)
    if touch is None:
        raise ValueError("too many touch areas")
    return dict(library=lib, touch=touch, fields=fields, names=dict(Screen.names)), screens


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    made, screens = build(sys.argv[1])
    out = pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for name in ("library", "touch", "fields"):
        (out / (name + ".bin")).write_bytes(made[name])
    (out / "names.json").write_text(json.dumps(made["names"], indent=1))
    for s in screens:
        (out / ("page-%d.svg" % s.number)).write_bytes(s.svg())
    print("%d pages, library %d bytes" % (len(screens), len(made["library"])))
