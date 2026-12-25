"""Unpack DWIN picture libraries from a screen dump.

    python tools/screens/icl.py DUMP_FOLDER OUTPUT_FOLDER

Libraries (.ICL) start with "DGUS_3" and a table of offsets. Each picture is width, height, JPEG header length and
JPEG data length, then a normal JPEG file. A library may run over several 256 KB files, so they are joined first.
"""
import pathlib
import struct
import sys

SIZE = 0x40000


def standard(data):
    """DWIN pads the scan header with FF bytes, which ordinary viewers reject. The picture data isn't touched."""
    i = 2
    while data[i] == 0xFF and data[i + 1] != 0xDA:
        i += 2 + struct.unpack_from(">H", data, i + 2)[0]
    length, parts = struct.unpack_from(">HB", data, i + 2)
    proper = 6 + 2 * parts
    if set(data[i + 2 + proper:i + 2 + length]) - {0xFF}:
        raise ValueError("unexpected scan header")
    end = data.rindex(b"\xff\xd9") + 2
    return data[:i + 2] + struct.pack(">H", proper) + data[i + 4:i + 2 + proper] + data[i + 2 + length:end]


def pictures(blob, start):
    count = struct.unpack_from(">H", blob, start + 14)[0]
    for number in range(count + 1024):
        at = start + 16 + 4 * number
        first = next((o for o in struct.unpack_from(">64I", blob, start + 16) if o), 0)
        if at >= start + first:
            return
        offset = struct.unpack_from(">I", blob, at)[0]
        if not offset:
            continue
        p = start + offset
        if p + 10 > len(blob):
            continue
        width, height, head, body = struct.unpack_from(">HHHI", blob, p)
        data = blob[p + 10:p + 10 + head + body]
        if data[:2] == b"\xff\xd8" and b"\xff\xd9" in data:
            yield number, width, height, standard(data)


def main(source, target):
    source, target = pathlib.Path(source), pathlib.Path(target)
    files = {int(f.stem): f.read_bytes() for f in source.glob("[0-9][0-9].bin")}
    blob = b"".join(files.get(i, b"\xff" * SIZE) for i in range(64))
    for i in range(64):
        if blob[i * SIZE:i * SIZE + 6] != b"DGUS_3":
            continue
        out = target / ("%02d" % i)
        out.mkdir(parents=True, exist_ok=True)
        n = 0
        for number, w, h, data in pictures(blob, i * SIZE):
            (out / ("%03d_%dx%d.jpg" % (number, w, h))).write_bytes(data)
            n += 1
        print("library %d: %d pictures" % (i, n))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
