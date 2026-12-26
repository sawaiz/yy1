"""Board marks: reading the stock down-camera (M822) and working out how the board lies.

The camera answers with where the mark is in its picture and nothing about how sure it is, and NeoDen's
firmware believes any eight bytes. So a mark counts here only if it stays where it is on the bed when the
head moves. That one check catches stray answers, dirt on the lens and a wrong scale or direction.

Commands, scale and signs come from NeoDen's firmware (docs/DOWN_CAMERA.md).
"""
import math
import re

from .sim import rotate
from .upcam import CameraError, Rejected

COUNTS_PER_MM = 2500                        # close view
CENTRE = 12000
KINDS = ((8, 0), (10, 0), (10, -30), (17, 0), (23, 0))      # NeoDen's five searches: kind, change of threshold
LAST = 0x45


class StockDownCamera:
    def __init__(self, send, cfg):
        self.send, self.cfg, self.good = send, cfg, 0

    def look(self, kind, threshold):
        """(x, y) of a mark from the camera's axis in mm, or the reason there is none."""
        for line in self.send("M822 S%d K%d L%d" % (threshold, kind, LAST)):
            match = re.match(r"ok X:(\d+) Y:(\d+) P:\d+ Q:\d+$", line)
            if match:
                x, y = map(int, match.groups())
                if not (0 < x < 2 * CENTRE and 0 < y < 2 * CENTRE):
                    return "impossible numbers"
                return (x - CENTRE) / COUNTS_PER_MM, (CENTRE - y) / COUNTS_PER_MM
            if line.startswith("ok "):
                return {"NONE": "nothing seen", "GARBLED": "garbled answer",
                        "RESTARTED": "camera restarted"}.get(line[3:], "unknown answer")
        raise CameraError("no reply to the camera command")

    def shapes(self, threshold, wide, lamp=True):
        """Every bright shape in view: x, y from the camera's axis, size in mm, angle in degrees. NeoDen looks for loose
        parts this way, in the wide view only. Sizes use the same scale as positions: a 1.0 mm mark read 1.00 close and 1.04 wide."""
        per_mm, out = COUNTS_PER_MM / (2 if wide else 1), []
        for line in self.send("M823 S%d W%d%s" % (threshold, wide, "" if lamp else " L0")):
            m = re.match(r"SHAPE X:(\d+) Y:(\d+) W:(\d+) H:(\d+) A:(\d+) B:(\d+)$", line)
            if m:
                x, y, w, h, a, b = map(int, m.groups())
                out.append({"x": (x - CENTRE) / per_mm, "y": (CENTRE - y) / per_mm, "width": round(w / per_mm, 3),
                            "height": round(h / per_mm, 3), "angle": round(math.degrees(a / 1000), 1), "brightness": b})
            elif line == "ok NONE" or line.startswith("ok N:"):
                return out
            elif line.startswith("ok "):
                raise CameraError({"GARBLED": "garbled answer", "RESTARTED": "camera restarted"}.get(line[3:], "unknown answer"))
        raise CameraError("no reply to the camera command")

    def find_mark(self):
        """Try NeoDen's searches in turn, starting with the one that worked last."""
        notes = []
        for n in range(len(KINDS)):
            at = (self.good + n) % len(KINDS)
            kind, less = KINDS[at]
            seen = self.look(kind, min(255, max(1, self.cfg.down_threshold + less)))
            if not isinstance(seen, str):
                self.good = at
                return seen
            notes.append("%d: %s" % (kind, seen))
        raise Rejected("by search " + ", ".join(notes))


def on_board(lies, x, y):
    """Where a point on the board really is, from the board's expected origin."""
    dx, dy = rotate(x, y, lies["turn"])
    return lies["x"] + dx, lies["y"] + dy


def fit_board(pairs):
    """The shift and turn that best take each board point to where it was seen (least squares).

    pairs: ((board x, y), (seen x, y)), both from the board's expected origin. One mark gives the shift only.
    `error` is the largest distance left over: a wrong mark, or a stretched board.
    """
    n = len(pairs)
    bx, by, sx, sy = (sum(p[i][j] for p in pairs) / n for i in (0, 1) for j in (0, 1))
    along = across = 0.0
    for (x, y), (u, v) in pairs:
        x, y, u, v = x - bx, y - by, u - sx, v - sy
        along += x * u + y * v
        across += x * v - y * u
    turn = math.degrees(math.atan2(across, along)) if n > 1 else 0.0
    dx, dy = rotate(bx, by, turn)
    out = {"x": sx - dx, "y": sy - dy, "turn": turn, "marks": n}
    out["error"] = max(math.dist(on_board(out, *board), seen) for board, seen in pairs)
    return out
