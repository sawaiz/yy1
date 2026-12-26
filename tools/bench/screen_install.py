"""Load our own pages into the touchscreen over serial, or put NeoDen's files back. THIS WRITES THE DISPLAY'S FLASH.

    python tools/bench/screen_install.py BACKUP PAGES            load pages made by tools/screens/build.py
    python tools/bench/screen_install.py BACKUP PAGES --demo     show them with example values (writes no flash)
    python tools/bench/screen_install.py BACKUP --restore        put NeoDen's files 13 and 14 back and blank 18 to 21, 57 to 59 and 61

Refuses to write unless BACKUP holds all 64 files and each matches the display, apart from files this tool changes. Pictures and
icons go in files that are blank from the factory. Files 13 and 14 keep all of NeoDen's entries. At power-on the display uses NeoDen's
pictures; registers DE and DF select ours until power-off. The main board is held still with its motors off. Switch the
machine off and on afterwards: NEODEN'S FIRMWARE THEN HOMES THE MACHINE. Don't switch it off during a write.
"""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parents[2]))

import screen_dump as d  # noqa: E402
from ports import Bench  # noqa: E402
from screen_text import ACK, read  # noqa: E402

FILE, BLOCK = 0x40000, 0x8000
OURS = {13, 14, 18, 19, 20, 21, 57, 58, 59, 61}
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
        block = number * 8 + i
        for tries in range(3):         # writing a block again is harmless
            try:
                put(bench, STAGE, part)
                register(bench, 0xAA, bytes([0x5A, 2]) + block.to_bytes(2, "big") + STAGE.to_bytes(2, "big") + bytes([0, 20, 0, 0, 0, 0]))
                d.finished(bench, 0xAA)
                break
            except SystemExit as error:
                if tries == 2:
                    raise
                print("file %d block %d: %s. Restarting the display and trying again" % (number, i, error), flush=True)
                restart(bench)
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
    out[61] = (pages / "icons.bin").read_bytes().ljust(FILE, b"\xff")
    for n in (18, 19, 20, 21):
        out[n] = (pages / ("font%d.bin" % n)).read_bytes().ljust(FILE, b"\xff")
    out[14], out[13] = (pages / "fields.bin").read_bytes(), (pages / "touch.bin").read_bytes()
    for n in (13, 14):
        if out[n][BLOCK:] != files[n][BLOCK:]:
            raise SystemExit("file %d changes beyond its first block" % n)
    out[59] = out.pop(59)              # last, because it carries the version: a half-loaded set must not pass for a whole one
    return out


def restart(bench):
    """The display reads its touch and field files only when it starts. This restarts the display, not the machine."""
    bench.screen.ask(bytes.fromhex("5AA507820004") + b"\x55\xAA\x5A\xA5", .3, .05)     # it restarts without confirming
    time.sleep(3)
    bench.screen.read()
    d.speed(bench, 4)
    if read(bench, 0x04, 2) == b"\x55\xAA\x5A\xA5":
        raise SystemExit("the display has hung: it ignores its restart command. Switch the YY1 off and on (Pi off first), then run this again")


class Link:
    """What yy1/touchscreen.py needs to reach the display through the Debug Probe."""

    def __init__(self, bench):
        self.bench = bench

    def write(self, address, data):
        put(self.bench, address, data + bytes(len(data) % 2))

    def read(self, address, words):
        return read(self.bench, address, words)


def demo(bench, page="job"):
    from yy1 import touchscreen
    screen = touchscreen.Touchscreen(Link(bench))
    screen.begin()
    screen.update(touchscreen.example())
    screen.show(page)
    time.sleep(.3)
    return int.from_bytes(read(bench, 0x14, 1), "big")


if __name__ == "__main__":
    if not (len(sys.argv) == 3 and sys.argv[2] != "--demo" or len(sys.argv) == 4 and sys.argv[3] == "--demo"):
        raise SystemExit(__doc__)
    backup, args = pathlib.Path(sys.argv[1]), sys.argv[2:]
    with Bench() as bench:
        d.speed(bench, 4)
        try:
            if args == ["--restore"]:
                files = check(bench, backup, True)
                for n in (13, 14, 18, 19, 20, 21, 57, 58, 59, 61):
                    print("file %d: %d blocks written, verified" % (n, write_file(bench, n, files[n])), flush=True)
                restart(bench)
                check(bench, backup, False)
                print("all 64 files match NeoDen's originals")
            elif args[1:] == ["--demo"]:
                print("showing page", demo(bench))
            else:
                files = check(bench, backup, True)
                pages = wanted(files, pathlib.Path(args[0]))
                restart(bench)             # it then shows NeoDen's pages, so nothing on screen is drawn from the files being written
                for n, data in pages.items():
                    print("file %d: %d blocks written, verified" % (n, write_file(bench, n, data)), flush=True)
                restart(bench)
        finally:
            d.speed(bench, 28)
