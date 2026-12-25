"""Adds preview pictures and preset names to a .bgcode file, which PrusaSlicer's command line leaves out.

    python3 add_previews.py sliced.bgcode picture.png out.bgcode "print preset" "filament preset" "printer preset"

The picture needs a transparent background. Every other block, the G-code included, is copied unchanged.
Needs Pillow. Sizes are the ones the Core One's own preset asks for.
"""
import io, struct, sys, zlib
from PIL import Image

SIZES = [(16, 16, "QOI"), (313, 173, "QOI"), (480, 240, "QOI"), (380, 285, "PNG")]
KIND = {"PNG": 0, "JPG": 1, "QOI": 2}
THUMB, SLICER, PRINTER = 5, 2, 3


def blocks(data):
    magic, version, checksum = struct.unpack_from("<4sIH", data)
    assert (magic, version, checksum) == (b"GCDE", 1, 1), "not a .bgcode file with checksums"
    at = 10
    while at < len(data):
        kind, packing, size = struct.unpack_from("<HHI", data, at)
        head = 12 if packing else 8
        stored = struct.unpack_from("<I", data, at + 8)[0] if packing else size
        params = 6 if kind == THUMB else 2
        end = at + head + params + stored
        assert struct.unpack_from("<I", data, end)[0] == zlib.crc32(data[at:end]), "damaged block"
        yield kind, packing, data[at + head:at + head + params], data[at + head + params:end], data[at:end + 4]
        at = end + 4


def block(kind, params, body, packed=False):
    data = zlib.compress(body, 9) if packed else body
    out = struct.pack("<HHI", kind, int(packed), len(body)) + (struct.pack("<I", len(data)) if packed else b"") + params + data
    return out + struct.pack("<I", zlib.crc32(out))


def previews(path):
    art = Image.open(path).convert("RGBA")
    art = art.crop(art.getchannel("A").getbbox())
    for w, h, form in SIZES:
        k = min(w * .92 / art.width, h * .92 / art.height)
        small = art.resize((max(1, round(art.width * k)), max(1, round(art.height * k))), Image.LANCZOS)
        page = Image.new("RGBA", (w, h))
        page.paste(small, ((w - small.width) // 2, (h - small.height) // 2))
        raw = io.BytesIO()
        page.save(raw, form)
        yield block(THUMB, struct.pack("<HHH", KIND[form], w, h), raw.getvalue())


def main(source, picture, target, *names):
    data = open(source, "rb").read()
    out = [data[:10]]
    for kind, packing, params, body, whole in blocks(data):
        if kind == THUMB:
            continue
        if kind == SLICER and packing == 1 and names:
            text = zlib.decompress(body).decode()
            for key, name in zip(("print_settings_id", "filament_settings_id", "printer_settings_id"), names):
                text = "\n".join(key + "=" + (name if key[0] != "f" else '"%s"' % name) if l.startswith(key + "=") else l for l in text.split("\n"))
            whole = block(SLICER, params, text.encode(), True)
        out.append(whole)
        if kind == PRINTER:
            out += previews(picture)
    open(target, "wb").write(b"".join(out))


if __name__ == "__main__":
    main(*sys.argv[1:])
