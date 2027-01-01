"""The stock up-camera, through our main-board firmware (M820).

The camera reports the outline of whatever is brighter than a threshold, with
no hint of how sure it is. On the real machine it also reports a reflection in
an empty view, or the disc on nozzle 2, at thresholds up to about 105. So one answer proves nothing. A
part is accepted only when several looks, at different thresholds, have the
right size and agree with each other.

Scale and signs come from NeoDen's firmware (docs/STOCK_PROTOCOL.md).
"""
import math
import re
import statistics
import time

COUNTS_PER_MM = 2800          # close view; the wide view has half as many
CENTRE = 12000


class CameraError(Exception):
    """The camera itself misbehaved; another part will not help."""


class Rejected(Exception):
    """The camera works, but what it saw is not the expected part."""

    def __init__(self, text, size=None):
        super().__init__(text)
        self.size = size              # the last outline it did see, in mm


def decode(x, y, w, h, a, wide):
    """Counts to mm and degrees, or None if they cannot be a measurement.

    x, y: part centre from the nozzle axis. turn: how far the part is turned
    from square, -45 to 45; the camera cannot tell quarter turns apart.
    """
    if not (0 < x < 2 * CENTRE and 0 < y < 2 * CENTRE and w and h and a <= 1571):
        return None
    scale = (2 if wide else 1) / COUNTS_PER_MM
    turn = math.degrees(a / 1000)
    return {"x": (CENTRE - x) * scale, "y": (CENTRE - y) * scale,
            "size": (w * scale, h * scale), "turn": turn if a < 785 else turn - 90}


def right_size(seen, size, tolerance):
    (a, b), (w, h) = seen["size"], size
    return any(abs(a - p) <= tolerance and abs(b - q) <= tolerance for p, q in ((w, h), (h, w)))


def turn_gap(a, b):
    return abs((a - b + 45) % 90 - 45)


class StockUpCamera:
    def __init__(self, send, cfg, pause=None):
        """pause() gives the seconds the camera needs after an answer: asked again sooner, the real one stays silent,
        which looks exactly like seeing nothing."""
        self.send, self.cfg = send, cfg
        self.pause = pause or (lambda: cfg.up_rest_s)
        self.samples = []
        self.answered = None
        self.asked = None              # threshold and view of a photo whose answer is still to come
        self.warm = False              # it has answered since its light came on
        self.stay_lit = False          # during a job: the real camera is silent on the first look after its light comes on, which costs 1.5 s

    def look(self, threshold, wide, pause=None):
        """One measurement: a dict, or the reason there is none."""
        self._rest_first(pause)
        return self._read(self.send("M820 S%d W%d" % (threshold, wide)), wide)

    def _rest_first(self, pause=None):
        self.asked = None              # the board throws an old answer away itself
        if self.answered is not None:
            time.sleep(max(0, self.answered + (self.pause() if pause is None else pause) - time.monotonic()))
            self.answered = None

    def ask(self, size, taught=None, stand_s=None):
        """Take one photo. The head may leave as soon as this returns; `answer` judges it."""
        wide, _, thresholds, _ = self._expect(size, taught)
        self._rest_first()
        self.send("M820 S%d W%d Q%d" % (thresholds[0], wide, round(1000 * (self.cfg.exposure_s if stand_s is None else stand_s))))
        self.asked = thresholds[0], wide

    def answer(self, size, angle, taught=None):
        """What the photo showed, like `inspect`, or the reason to look again."""
        if not self.asked:
            raise CameraError("no photo was taken")
        (threshold, wide), self.asked = self.asked, None
        _, size, _, tolerance = self._expect(size, taught)
        seen = self._read(self.send("M825"), wide)
        if isinstance(seen, str):
            self.samples.append({"threshold": threshold, "error": seen})
            return seen
        turn = (seen["turn"] - angle + 45) % 90 - 45
        self.samples.append({**seen, "threshold": threshold, "turn": turn})
        if not right_size(seen, size, tolerance):
            return "%.1f x %.1f mm instead of %g x %g" % (*seen["size"], *size)
        return {"x": seen["x"], "y": seen["y"], "angle": angle + turn, "confidence": 1.0,
                "size": [round(v, 2) for v in seen["size"]], "looks": ["%d: size ok" % threshold]}

    def _expect(self, size, taught):
        """Wide view or not, the outline to see, the thresholds to try and how exact it has to be."""
        cfg = self.cfg
        if not size:
            raise CameraError("the camera check needs the part's size; add it to footprints")
        wide = max(size) > cfg.wide_view_mm
        if taught:
            return wide, taught["size"], taught["thresholds"], cfg.taught_tolerance_mm
        return wide, size, cfg.up_thresholds, min(cfg.size_tolerance_mm, max(0.15, 0.2 * min(size)))

    def _read(self, lines, wide):
        for line in lines:
            match = re.match(r"ok X:(\d+) Y:(\d+) W:(\d+) H:(\d+) A:(\d+)$", line)
            if match:
                self.answered, self.warm = time.monotonic(), True
                return decode(*map(int, match.groups()), wide) or "impossible numbers"
            if line.startswith("ok "):
                self.warm = self.warm and line != "ok RESTARTED"
                return {"NONE": "nothing seen", "GARBLED": "garbled answer",
                        "RESTARTED": "camera restarted"}.get(line[3:], "unknown answer")
        raise CameraError("no reply to the camera command")

    def inspect(self, nozzle, size, angle, taught=None):
        """`taught`: the outline and thresholds measured for this part, see Config.up_looks."""
        try:
            return self._inspect(size, angle, taught)
        finally:
            self.rest()

    def _inspect(self, size, angle, taught):
        cfg = self.cfg
        wide, size, thresholds, tolerance = self._expect(size, taught)
        enough = cfg.agree_looks if wide or taught else cfg.agree_looks_small
        good, notes, outline = [], [], None
        for sweep in range(2):
            for threshold in thresholds:
                seen = self.look(threshold, wide)
                self.samples.append({"threshold": threshold, "error": seen} if isinstance(seen, str)
                                    else {**seen, "threshold": threshold, "turn": (seen["turn"] - angle + 45) % 90 - 45})
                if isinstance(seen, str):
                    notes.append("%d: %s" % (threshold, seen))
                    continue
                outline = [round(v, 2) for v in seen["size"]]
                if not right_size(seen, size, tolerance):
                    notes.append("%d: %.1f x %.1f mm" % ((threshold,) + seen["size"]))
                    continue
                notes.append("%d: size ok" % threshold)
                seen["threshold"] = threshold
                # From here on: how far it is turned from where it should be.
                seen["turn"] = (seen["turn"] - angle + 45) % 90 - 45
                good.append(seen)
                group = [g for g in good
                         if math.hypot(g["x"] - seen["x"], g["y"] - seen["y"]) <= cfg.agree_mm
                         and turn_gap(g["turn"], seen["turn"]) <= cfg.agree_deg]
                if len(group) >= enough and len({g["threshold"] for g in group}) > 1:
                    first = group[0]["turn"]
                    turn = first + statistics.median(
                        (g["turn"] - first + 45) % 90 - 45 for g in group)
                    return {"x": statistics.median(g["x"] for g in group),
                            "y": statistics.median(g["y"] for g in group),
                            "angle": angle + turn, "confidence": len(group) / len(notes),
                            "size": [round(statistics.median(g["size"][i] for g in group), 2)
                                     for i in (0, 1)],
                            "looks": notes}
            if not good:
                break
        why = "looks of the right size disagree" if len(good) > 1 else "right size not seen often enough"
        text = "%s (expected %g x %g mm; by threshold %s)" % (why, *size, ", ".join(notes))
        if all("mm" not in n and "ok" not in n and "nothing" not in n for n in notes):
            raise CameraError(text)
        raise Rejected(text, outline)

    def rest(self):
        """Light off, unless it is to stay on. After a stop the board refuses this, which is fine."""
        if self.stay_lit:
            return
        self.warm, self.asked = False, None
        try:
            self.send("M821")
        except Exception:
            pass

    def image(self, which):
        raise CameraError("the stock cameras cannot send pictures")
