"""Load our own pages into the touchscreen over serial, or put NeoDen's files back. THIS WRITES THE DISPLAY'S FLASH.

    python tools/bench/screen_install.py BACKUP PAGES            load pages made by tools/screens/build.py
    python tools/bench/screen_install.py BACKUP PAGES --demo     show them with example values (writes no flash)
    python tools/bench/screen_install.py BACKUP --restore        put NeoDen's files 13 and 14 back and blank 57 to 59

Refuses to write unless BACKUP holds all 64 files and each matches the display, apart from files this tool changes. The library goes in
files that are blank from the factory. Files 13 and 14 keep all of NeoDen's entries. At power-on the display uses NeoDen's
pictures; registers DE and DF select ours until power-off. The main board is held still with its motors off. Switch the
machine off and on afterwards: NEODEN'S FIRMWARE THEN HOMES THE MACHINE. Don't switch it off during a write.
"""
import json
import pathlib
import struct
import sys
import time

import screen_dump as d
from ports import Bench
from screen_text import ACK, read

FILE, BLOCK = 0x40000, 0x8000
OURS = {13, 14, 57, 58, 59}
STAGE = 0x8000                     # display memory used for a block before it is written


def put(bench, address, data):
    frames = [(address + i // 2, data[i:i + 240]) for i in range(0, len(data), 240)]
    for k in range(0, len(frames), 8):
        group = frames[k:k + 8]
        request = b"".join(bytes([0x5A, 0xA5, 3 + len(p), 0x82, a >> 8, a & 255]) + p for a, p in group)
        for _ in range(4):
            if bench.screen.ask(request, 1.5, .03)[0] == ACK * len(group):
                break
        else:
            raise SystemExit("the display didn't confirm a memory write")


def register(bench, address, data):
    if bench.screen.ask(bytes([0x5A, 0xA5, 3 + len(data), 0x82, address >> 8, address & 255]) + data, .5, .02)[0].find(ACK) < 0:
        raise SystemExit("no answer at register %02x" % address)


def write_file(bench, number, data):
    """Only blocks that change are written, and the display's own checksum must match afterwards."""
    if number not in OURS or len(data) != FILE:
        raise ValueError("not a file this tool may write")
    if d.checksum(bench, number) == d.crc(data):
        return 0
    blocks = range(1) if number < 16 else range(8)
    for i in blocks:
        part = data[i * BLOCK:(i + 1) * BLOCK]
        put(bench, STAGE, part)
        block = number * 8 + i
        register(bench, 0xAA, bytes([0x5A, 2]) + block.to_bytes(2, "big") + STAGE.to_bytes(2, "big") + bytes([0, 20, 0, 0, 0, 0]))
        d.finished(bench, 0xAA)
        time.sleep(.05)
    if d.checksum(bench, number) != d.crc(data):
        raise SystemExit("file %d doesn't match after writing. Don't switch off; run --restore" % number)
    return len(blocks)


def check(bench, backup, allow_ours):
    files = {i: (backup / ("%02d.bin" % i)).read_bytes() for i in range(64)}
    wrong = [i for i in range(64) if d.checksum(bench, i) != d.crc(files[i])]
    if [i for i in wrong if not (allow_ours and i in OURS)]:
        raise SystemExit("the display differs from the backup in files %s; nothing written" % wrong)
    return files


def wanted(files, pages):
    lib = (pages / "library.bin").read_bytes().ljust(3 * FILE, b"\xff")
    out = {57 + i: lib[i * FILE:(i + 1) * FILE] for i in range(3)}
    out[14], out[13] = (pages / "fields.bin").read_bytes(), (pages / "touch.bin").read_bytes()
    for n in (13, 14):
        if out[n][BLOCK:] != files[n][BLOCK:]:
            raise SystemExit("file %d changes beyond its first block" % n)
    return out


def text(bench, address, value):
    register(bench, address, value.encode("ascii", "replace")[:60].ljust(64, b"\0"))


def shape(bench, address, command, items):
    put(bench, address, struct.pack(">HH", command, len(items)) + b"".join(struct.pack(">%dH" % len(i), *i) for i in items) + b"\xff\0")


def restart(bench):
    """The display reads its touch and field files only when it starts. This restarts the display, not the machine."""
    bench.screen.ask(bytes.fromhex("5AA507820004") + b"\x55\xAA\x5A\xA5", .3, .05)     # it restarts without confirming
    time.sleep(3)
    bench.screen.read()
    d.speed(bench, 4)


def show(bench, page, number=57):
    register(bench, 0xDE, bytes([0x5A, 0, 0, number]))
    register(bench, 0x84, bytes([0x5A, 1]) + page.to_bytes(2, "big"))
    time.sleep(.2)
    return int.from_bytes(read(bench, 0x14, 1), "big")


def rgb(r, g, b):
    return r >> 3 << 11 | g >> 2 << 5 | b >> 3


def demo(bench, names):
    values = dict(state="DEMO  not a real job", job="nrf9151-board.csv", progress="32 of 50 placed   1 reject", part="U1  nRF9151", feeder="53",
                  nozzle="2  CN400", step="Checking on up-camera", agent="Agent: next, place U1", change="Change 3 of 7", slot="Slot 14",
                  load_part="GRM155R71C104KA88D", load_value="100 nF 16 V 0402", load_tape="8 mm wide, 2 mm pitch", load_face="Holes to the left",
                  verdict="PASS  3 of 4 agree", expected="12.1 x 11.1 mm", measured="12.1 x 11.0 mm", offset="X +0.25  Y +0.17", turned="+4.0 degrees",
                  vacuum="Holding", looks="140 ok  120 ok  130 ok")
    for name, value in values.items():
        text(bench, names[name], value)
    green, grey, yellow = rgb(34, 197, 94), rgb(71, 85, 105), rgb(250, 204, 21)
    shape(bench, names["draw_progress"], 4, [(20, 128, 430, 158, green)])
    shape(bench, names["draw_board"], 4, [(734 + i % 4 * 60, 140 + i // 4 * 60, 756 + i % 4 * 60, 156 + i // 4 * 60, yellow if i == 15 else green if i < 15 else grey) for i in range(24)])
    shape(bench, names["draw_slots"], 4, [(712 + i // 13 * 176, 120 + i % 13 * 31, 798 + i // 13 * 176, 144 + i % 13 * 31, yellow if i == 13 else green if i % 3 else grey) for i in range(26)])
    shape(bench, names["draw_outline"], 3, [(140, 140, 430, 406, yellow), (135, 135, 425, 401, grey)])


if __name__ == "__main__":
    if not (len(sys.argv) == 3 and sys.argv[2] != "--demo" or len(sys.argv) == 4 and sys.argv[3] == "--demo"):
        raise SystemExit(__doc__)
    backup, args = pathlib.Path(sys.argv[1]), sys.argv[2:]
    with Bench() as bench:
        d.speed(bench, 4)
        try:
            if args == ["--restore"]:
                files = check(bench, backup, True)
                for n in (13, 14, 57, 58, 59):
                    print("file %d: %d blocks written, verified" % (n, write_file(bench, n, files[n])), flush=True)
                restart(bench)
                check(bench, backup, False)
                print("all 64 files match NeoDen's originals")
            elif args[1:] == ["--demo"]:
                demo(bench, json.loads((pathlib.Path(args[0]) / "names.json").read_text()))
                print("showing page", show(bench, 40))
            else:
                files = check(bench, backup, True)
                for n, data in wanted(files, pathlib.Path(args[0])).items():
                    print("file %d: %d blocks written, verified" % (n, write_file(bench, n, data)), flush=True)
                restart(bench)
        finally:
            d.speed(bench, 28)
