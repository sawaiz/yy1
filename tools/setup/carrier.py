"""Finds a carrier's marks from camera readings, for a board whose design file doesn't have the carrier.

The board's own test pads are in the design, the carrier's marks aren't. So jog the down-camera's crosshair onto
test pads and marks, without moving the board in between, and give the X and Y the Move page shows:

    python tools/setup/carrier.py --pad TX 99.31 113.8 --pad SWIM 111.7 111.9 --pad GND ... \\
        --mark FID1 74.4 91.9 --mark FID2 136.9 138.0 --mark FID3 137.0 91.7 -o first-board.csv

Writes a KiCad position file with the marks in it, measured from the carrier's lower left corner. Without
readings it uses the positions estimated from photos, which are only good to about 0.4 mm: fine for practice in
the simulator, too coarse for a real job.

Made for HALO-90 0v6 (openKolibri/halo-90, commit a6b5b95) with the ring tab pointing away from you.
"""
import argparse
import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from yy1.marks import fit_board, on_board  # noqa: E402

DESIGN = Path(__file__).resolve().parents[2] / "examples/halo-90-0v6/design.csv"
CENTRE = (34.7, 32.75)          # the ring's centre from the carrier's lower left corner, from photos
# Test pads from the ring's centre, from the design. X to the right, Y away from you.
PADS = {"TX": (-6.2, 1.0), "RX": (-6.2, -1.0), "RST": (6.2, 1.0), "SWIM": (6.2, -1.0), "GND": (2.8, -5.5), "3V0": (-2.8, -5.5)}
ESTIMATE = {"FID1": (-31.1, -20.8), "FID2": (31.3, 25.4), "FID3": (31.4, -21.0), "FID4": (-31.1, 20.4)}


class Trouble(Exception):
    pass


def locate(pads, marks):
    """Marks from the ring's centre, and the largest misfit of the test pads, in mm."""
    if len(pads) < 3:
        raise Trouble("read at least three test pads")
    if len(marks) < 2:
        raise Trouble("read at least two marks")
    lies = fit_board([(PADS[n], at) for n, at in pads.items()])
    if lies["error"] > .15:
        raise Trouble("the test pads don't fit the design: %.2f mm off. Was the right pad read, with the tab away from you?" % lies["error"])
    out = {}
    for name, (x, y) in marks.items():
        a, dx, dy = math.radians(-lies["turn"]), x - lies["x"], y - lies["y"]
        out[name] = (dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a))
        assert math.dist(on_board(lies, *out[name]), (x, y)) < 1e-6
        if math.dist(out[name], ESTIMATE[name]) > 1.5:
            raise Trouble("%s is %.1f mm from where the photos show it" % (name, math.dist(out[name], ESTIMATE[name])))
    return out, lies


def provisional(pads, marks):
    """The same from fewer pads: takes the board to be as straight as the line through the two lower marks.

    One pad can't show a wrong reading, so this is good for a first try on tape, not for solder paste.
    """
    if not pads or not {"FID1", "FID3"} <= set(marks):
        raise Trouble("read one test pad and the two lower marks")
    (ax, ay), (bx, by) = marks["FID1"], marks["FID3"]
    a = -math.atan2(by - ay, bx - ax)
    turn = lambda x, y: (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
    seen = [(turn(*at), PADS[n]) for n, at in pads.items()]
    cx, cy = (sum(at[i] - pad[i] for at, pad in seen) / len(seen) for i in (0, 1))
    out = {}
    for name, at in marks.items():
        x, y = turn(*at)
        out[name] = (x - cx, y - cy)
        if math.dist(out[name], ESTIMATE[name]) > .5:
            raise Trouble("%s is %.1f mm from where the photos show it" % (name, math.dist(out[name], ESTIMATE[name])))
    return out


def from_ring(ring, marks):
    """Marks from the ring's centre, when ring_fit.py has found centre and turn from many pads."""
    if len(marks) < 2:
        raise Trouble("read at least two marks")
    out, a = {}, math.radians(-ring[2])
    for name, (x, y) in marks.items():
        dx, dy = x - ring[0], y - ring[1]
        out[name] = (dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a))
        if math.dist(out[name], ESTIMATE[name]) > .5:
            raise Trouble("%s is %.1f mm from where the photos show it" % (name, math.dist(out[name], ESTIMATE[name])))
    return out


def write(marks, out, only=None):
    rows = csv.writer(out, lineterminator="\n")
    with open(DESIGN) as f:
        design = list(csv.DictReader(f))
    rows.writerow(design[0].keys())
    for name, (x, y) in marks.items():
        rows.writerow([name, "mark", "Fiducial_1mm", "%.4f" % (x + CENTRE[0]), "%.4f" % (y + CENTRE[1]), 0, "top"])
    for r in design:
        if not only or r["Ref"] in only:
            rows.writerow([r["Ref"], r["Val"], r["Package"], "%.4f" % (float(r["PosX"]) + CENTRE[0]),
                           "%.4f" % (float(r["PosY"]) + CENTRE[1]), r["Rot"], "top"])


def main():
    p = argparse.ArgumentParser(description="Finds the HALO-90 carrier's marks from camera readings.")
    p.add_argument("--pad", nargs=3, action="append", default=[], metavar=("NAME", "X", "Y"), help=", ".join(PADS))
    p.add_argument("--mark", nargs=3, action="append", default=[], metavar=("NAME", "X", "Y"), help=", ".join(ESTIMATE))
    p.add_argument("--ring", nargs=3, type=float, metavar=("X", "Y", "TURN"), help="from ring_fit.py, in place of --pad")
    p.add_argument("--provisional", action="store_true", help="accept one pad; for a first try on tape only")
    p.add_argument("--only", help="just these parts, such as R1,R2,R3")
    p.add_argument("-o", "--output", required=True)
    a = p.parse_args()
    for given, known in ((a.pad, PADS), (a.mark, ESTIMATE)):
        for name, *_ in given:
            if name not in known:
                p.error("%s isn't one of %s" % (name, ", ".join(known)))
    try:
        read = [{n: (float(x), float(y)) for n, x, y in g} for g in (a.pad, a.mark)]
        if a.ring:
            marks = from_ring(a.ring, read[1])
        elif a.provisional:
            marks = provisional(*read)
            print("PROVISIONAL, from %d pad(s): try it on tape first" % len(read[0]))
        elif a.pad or a.mark:
            marks, lies = locate(*read)
            print("Board turned %.2f degrees, test pads fit within %.2f mm" % (lies["turn"], lies["error"]))
        else:
            marks = ESTIMATE
            print("Marks ESTIMATED from photos: for the simulator only")
    except Trouble as e:
        sys.exit("Not written: %s" % e)
    with open(a.output, "w") as f:
        write(marks, f, a.only and set(a.only.split(",")))
    print("Written:", a.output)


if __name__ == "__main__":
    main()
