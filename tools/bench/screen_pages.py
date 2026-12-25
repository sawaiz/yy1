"""Step through the touchscreen's stored pages so they can be filmed. Nothing is flashed.

    python tools/bench/screen_pages.py --check     (switch quickly, report which page numbers exist)
    python tools/bench/screen_pages.py 0 40        (wait for a tap on a job name, then show each page)

The main board is held still with its motors off, so buttons on the screen do nothing. Before each page the job list
shows that page's number. Switch the machine off and on afterwards: NEODEN'S FIRMWARE THEN HOMES THE MACHINE.
"""
import sys
import time

from ports import Bench
from screen_text import ACK, read, show

HOME = 2


def go(bench, page):
    reply, _first = bench.screen.ask(bytes([0x5A, 0xA5, 7, 0x82, 0, 0x84, 0x5A, 1, page >> 8, page & 255]), .5, .02)
    if ACK not in reply:
        raise SystemExit("page change to %d not acknowledged: %s" % (page, reply.hex()))


def now(bench):
    return int.from_bytes(read(bench, 0x14, 1), "big")


def check(bench, pages):
    missing = []
    for page in pages:
        go(bench, page)
        time.sleep(.12)
        if now(bench) != page:
            missing.append((page, now(bench)))
    go(bench, HOME)
    time.sleep(.2)
    print("asked for %d pages; page number not taken: %s; back on page %d" % (len(pages), missing, now(bench)))


def wait_for_tap(bench, seconds):
    bench.screen.read()
    end = time.time() + seconds
    while time.time() < end:
        data = bench.screen.read()
        if b"\x83" in data:
            return data.hex(" ")
        time.sleep(.05)
    raise SystemExit("no tap; nothing shown")


def film(bench, pages):
    go(bench, HOME)
    print("ready:", show(bench, ["READY TO FILM", "1. Start video", "2. Tap this icon", "3. Do not touch", "Takes 3 minutes"]), flush=True)
    print("tap:", wait_for_tap(bench, 1500), flush=True)
    start = time.time()
    for page in pages:
        go(bench, HOME)
        show(bench, ["NEXT PAGE: %d" % page] * 8)
        time.sleep(1.0)
        go(bench, page)
        time.sleep(2.6)
        print("%5.1f s page %d, display says %d" % (time.time() - start, page, now(bench)), flush=True)
    go(bench, HOME)
    print("done:", show(bench, ["FINISHED", "Stop the video", "Power off/on to exit"]))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    with Bench() as b:
        if sys.argv[1] == "--check":
            check(b, range(0, 41))
        else:
            film(b, range(int(sys.argv[1]), int(sys.argv[2]) + 1))
