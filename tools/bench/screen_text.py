"""Show text on NeoDen's own job list page. Nothing is flashed and no screen files are loaded.

    python tools/bench/screen_text.py "Line 1" "Line 2" ...     (up to 8 lines of 20 characters)
    python tools/bench/screen_text.py --test                    (change, time, restore, compare)

The main board is held still with its motors off, and stays held afterwards so the text stays up. Switch the machine
off and on to bring NeoDen's firmware back: IT THEN HOMES ITSELF. Only the eight file name fields are written.
"""
import sys
import time

from ports import Bench

FIELDS = [0x1050 + 16 * i for i in range(8)]
ACK = bytes.fromhex("5AA503824F4B")


def read(bench, address, words):
    want = bytes([0x83, address >> 8, address & 255, words])
    for _ in range(3):
        reply, _first = bench.screen.ask(bytes([0x5A, 0xA5, 4]) + want, .6, .03)
        if len(reply) == 7 + 2 * words and reply[3:7] == want:
            return reply[7:]
    raise SystemExit("bad reply from the screen at %04x: %s" % (address, reply.hex()))


def write(bench, address, data):
    if address not in FIELDS or len(data) != 32:
        raise ValueError("only the file name fields may be written")
    reply, _first = bench.screen.ask(bytes([0x5A, 0xA5, 35, 0x82, address >> 8, address & 255]) + data, .5, .004)
    return reply == ACK


def field(text):
    return text.encode("ascii", "replace")[:20].ljust(32, b"\0")


def show(bench, lines):
    lines = (list(lines) + [""] * 8)[:8]
    done = [write(bench, a, field(s)) for a, s in zip(FIELDS, lines)]
    return all(done) and all(read(bench, a, 16) == field(s) for a, s in zip(FIELDS, lines))


def test(bench):
    everything = lambda: b"".join(read(bench, a, 64) for a in range(0x1000, 0x1800, 64))
    before = everything()
    try:
        print("8 lines written and read back:", show(bench, ["Test line %d" % i for i in range(1, 9)]))
        start = time.time()
        good = sum(write(bench, FIELDS[3], field("Count %d of 100" % (i + 1))) for i in range(100))
        print("%d of 100 updates acknowledged, %.0f a second" % (good, 100 / (time.time() - start)))
    finally:
        for a in FIELDS:
            write(bench, a, before[2 * (a - 0x1000):][:32])
    print("restored exactly:", everything() == before)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    with Bench() as b:
        if read(b, 0x14, 1) != b"\0\2":
            raise SystemExit("the screen is not on the job list (page 2); nothing changed")
        if sys.argv[1] == "--test":
            test(b)
        else:
            print("shown and read back:", show(b, sys.argv[1:]))
