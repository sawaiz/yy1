"""List every touch area in a display backup as a table.

    python tools/screens/areas.py BACKUP_FOLDER > docs/BUTTONS.md
"""
import pathlib
import struct
import sys

from build import touch_records

KINDS = {0: "number entry", 1: "popup list", 2: "step up or down", 5: "button", 6: "text entry", 8: "press, hold, release", 11: "page slide"}


def decode(r):
    page, x0, y0, x1, y1, opens, pressed, code = struct.unpack_from(">HHHHHHHH", r)
    if code >> 8 not in (0xFE, 0xFD):
        return None                                   # a key on an on-screen keyboard
    kind, address, value = code & 255, None, ""
    if kind == 8:
        address = struct.unpack_from(">H", r, 34)[0]
    elif kind != 11:
        address = struct.unpack_from(">H", r, 17)[0]
    if kind == 5:
        value = "%04x" % struct.unpack_from(">H", r, 20)[0]
    return page & 255, (x0, y0, x1, y1), KINDS.get(kind, "type %02x" % kind), address, value, None if opens >> 8 == 0xFF else opens & 255


def main(folder):
    records, _ = touch_records((pathlib.Path(folder) / "13.bin").read_bytes())
    rows = [d for d in map(decode, records) if d]
    print("""# Every button on NeoDen's screens

Decoded from the display's touch file (`13`) on SN 1645 by [`areas.py`](../tools/screens/areas.py). %d of %d areas; the rest are keys of the on-screen
keyboards. Page pictures: [SCREENS.md](SCREENS.md).

- **Box** is left, top, right, bottom in pixels, on the 1024 x 600 screen.
- **Address** is what the main board receives: `5A A5 06 83 <address> 01 <value>`. Addresses that only pages use never leave the display.
- **Opens** is a page the display changes to by itself, without asking the main board.
""" % (len(rows), len(records)))
    last = None
    for page, box, kind, address, value, opens in rows:
        if page != last:
            print("\n## Page %d\n\n| Box | Kind | Address | Value | Opens |\n|---|---|---|---|---|" % page)
            last = page
        print("| %d, %d, %d, %d | %s | %s | %s | %s |" % (*box, kind, "`%04x`" % address if address else "", "`%s`" % value if value else "", opens if opens is not None else ""))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
