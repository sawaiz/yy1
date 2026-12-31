"""Simulated YY1: main board, up/down cameras and the parts on the bed.

It speaks the same protocol as the real link and keeps its own ground truth
(where parts really are), so tests can check where a part ended up instead of
trusting what the service believes.
"""
import math
import random
import re
import struct
import threading
import time
import zlib

from .link import HEARTBEAT, STOP, Link, LinkError
from .upcam import Rejected

WATCHDOG_S = 1.0
ACTUATORS = "PVWDLRSTBE"


def rotate(x, y, degrees):
    a = math.radians(degrees)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def wrap(degrees):
    return (degrees + 180.0) % 360.0 - 180.0


class SimWorld:
    def __init__(self, cfg, speed=1.0, seed=1):
        self.cfg = cfg
        self.speed = speed            # 1 = real time, 100 = 100x faster
        self.random = random.Random(seed)
        self.board_error = (self.random.uniform(-0.4, 0.4), self.random.uniform(-0.4, 0.4))
        self.board_turn = 0.0         # degrees about the board's origin
        self.marks = None             # board marks that are really there; None = the ones a job asks for
        self.asked_marks = ()
        self.mark_view = None         # replaces what the down-camera sees, see mark_offset
        self.tape_ready = {s: False for s, f in cfg.feeders.items() if f.kind == "tape"}
        self.pitch = {s: abs(f.drag) for s, f in cfg.feeders.items() if f.kind == "tape"}      # mm between parts
        self.pulled = dict.fromkeys(self.pitch, 0.0)       # mm each tape has moved; a part is at the pick point every `pitch`
        self.empty = set()            # slots with no parts left
        self.taken = set()            # (slot, index) already picked from trays
        self.held = {1: None, 2: None}
        self.placed, self.wasted, self.dropped, self.crashes = [], [], [], []
        self.returned = []            # put back in a tray
        self.lost = {}                # mm by home switch: how much further away the head is than the counts say
        self.z_lost = 0               # motor steps the height motor has lost
        self.fail_picks = 0           # injected faults
        self.fail_vision = 0
        self.cling = 0                # dips a part survives with the vacuum off
        self.up_view = None           # stock up-camera: replaces what it reports, see _look
        self.lose_part = None         # "camera" or "board": falls off once it gets there
        self.fitted = {1: "CN065", 2: "CN400"}                 # what is really there
        self.places = {1: "", 2: "CN100", 3: ""}
        self.sizes = {s: (12.1, 11.1) if s >= 53 else (1.6, 0.8) for s in cfg.feeders}

    def sleep(self, seconds):
        time.sleep(seconds / self.speed)

    def on_bed(self, x, y):
        """Where a point on the board really is."""
        dx, dy = rotate(x, y, self.board_turn)
        return (self.cfg.board_origin[0] + self.board_error[0] + dx, self.cfg.board_origin[1] + self.board_error[1] + dy)

    def mark_offset(self, x, y):
        """The mark nearest to a camera at x, y, from the camera's axis, or None if none is in view."""
        seen = [(mx - x, my - y) for mx, my in (self.on_bed(*m) for m in (self.asked_marks if self.marks is None else self.marks))]
        seen = min((s for s in seen if max(map(abs, s)) < 4.7), key=lambda s: math.hypot(*s), default=None)
        if self.mark_view:
            return self.mark_view(seen)
        return seen and tuple(v + self.random.gauss(0, .003) for v in seen)

    def part_at(self, x, y):
        """The part under a nozzle: (slot, index, dx, dy) or None."""
        for slot, f in self.cfg.feeders.items():
            if slot in self.empty:
                continue
            if f.kind == "tape":
                if self.tape_ready[slot] and math.hypot(x - f.x, y - f.y) < 0.8:
                    return slot, 0, f.x - x, f.y - y
                continue
            for i in range(f.rows * f.columns):
                px = f.x + (i % f.columns) * f.pitch_x
                py = f.y + (i // f.columns) * f.pitch_y
                if (slot, i) not in self.taken and math.hypot(x - px, y - py) < 0.8:
                    return slot, i, px - x, py - y
        return None


class SimBoard(Link):
    simulated = True

    def __init__(self, world, caps=("stop", "watchdog")):
        self.world = world
        self.caps = tuple(caps)
        self.pos = dict.fromkeys("XYZIJ", 0.0)
        self.on = dict.fromkeys(ACTUATORS, False)
        self.pressed, self.sticky = 0, 0        # needle against the edge of a hole; how often it refuses to lift
        self.photo = None                       # when a photo was taken, and what it showed
        self.homed = False
        self.holder, self.stuck = None, False
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._heard = time.monotonic()

    # -- link interface
    def command(self, line, timeout=60.0):
        self._heard = time.monotonic()
        with self._lock:
            self._stop.clear()
            words = [(k, float(v)) for k, v in
                     re.findall(r"([A-Z])([-+]?\d*\.?\d+)", line.split(";")[0])]
            if not words:
                raise LinkError("bad gcode")
            code, args = "%s%d" % (words[0][0], words[0][1]), dict(words[1:])
            handler = {"G0": self._move, "G28": self._home, "M114": self._position,
                       "M105": self._sensor, "M800": self._actuate, "M820": self._look, "M825": self._answer, "M822": self._mark, "M823": self._shapes, "M824": self._view,
                       "M115": self._identify, "M830": self._holder, "M831": self._swap, "M832": self._free, "M18": self._off, "M119": self._inputs}.get(code)
            return (handler(args) or []) if handler else []

    def realtime(self, byte):
        self._heard = time.monotonic()
        if byte == STOP and "stop" in self.caps:
            self._stop.set()
            self.homed = False

    def _check_abort(self):
        if "watchdog" in self.caps and time.monotonic() - self._heard > WATCHDOG_S:
            self.homed = False
            raise LinkError("host timeout")
        if self._stop.is_set():
            self.homed = False
            raise LinkError("stopped")

    # -- commands
    def _identify(self, _):
        if not self.caps:
            return []                 # what the unmodified fork does
        return ["ok FIRMWARE:yy1-sim CAPS:" + ",".join(self.caps)]

    def _home(self, args):
        self.homed = False
        if self.stuck:
            raise LinkError("nozzle may be in the holder; free it, level both nozzles, then M832")
        self._run(2.0)
        self.pos = dict.fromkeys("XYZIJ", 0.0)
        self.pos["Y"] = self.world.cfg.y_max if args.get("B") == 1 else 0.0
        self.homed = True

    def _inputs(self, _):
        """The height switch is closed within 50 motor steps of level."""
        z = self.pos["Z"]
        steps = math.copysign(math.acos(1 - min(abs(z), 20) / 15.3) * 6400 / math.pi, z) + self.world.z_lost
        far = {"X": self.pos["X"], "YL": self.world.cfg.y_max - self.pos["Y"], "YR": self.world.cfg.y_max - self.pos["Y"]}
        shut = tuple(round(far[n] + self.world.lost.get(n, 0), 4) <= 1 for n in ("X", "YL", "YR"))
        shut = (shut[0] and far["YL"] < 4, *shut[1:])       # the X switch is out of reach unless the gantry is at the back
        return ["ok X:%d YL:%d YR:%d Z:%d NEEDLE:0 S1:0 S2:0" % (*shut, -150 <= round(steps) < 50)]

    def _off(self, _):
        self.homed = False

    def _holder(self, args):
        self._need("holder")
        if not all(0 <= args[k] <= top for k, top in (("X", 364), ("U", 364), ("Y", 368), ("V", 368))):
            raise LinkError("holder out of range")
        self.holder = {1: (args["X"], args["Y"]), 2: (args["U"], args["V"])}

    def _free(self, _):
        self._need("holder")
        self.homed = self.stuck = False

    def _need(self, cap):
        if cap not in self.caps:
            raise LinkError("unknown command")

    def _swap(self, args):
        """Leave or fetch a nozzle, as the firmware does it (see docs/NOZZLE_CHANGE.md)."""
        self._need("holder")
        world, head, place, leave = self.world, int(args["H"]), int(args["S"]), bool(args["D"])
        for wrong, why in ((not self.homed, "machine not homed"), (not self.holder, "holder position not set"),
                           (head not in (1, 2), "head must be 1 or 2"), (place not in (1, 2, 3), "place must be 1 to 3"),
                           (abs(self.pos["Z"]) > 1e-6, "raise the nozzles first"), (self.on["D"], "needle is down"),
                           (self.on["V"] or self.on["W"], "vacuum is on")):
            if wrong:
                raise LinkError(why)
        x, y = self.holder[head]
        open_x, held_x = x + {1: 0, 2: 0, 3: 47.5}[place], x + {1: -15, 2: 15, 3: 32.5}[place]
        begin, end = (open_x, held_x) if leave else (held_x, open_x)
        if not (0 <= begin <= world.cfg.x_max and 0 <= end <= world.cfg.x_max):
            raise LinkError("holder place out of reach")
        depth, feed = min(args.get("Z", 28), 27 if leave else 28), args.get("F", 960)
        self._travel({"X": begin, "Y": y}, 3000)
        self.stuck = depth > 0
        steps = (("Z", -depth if head == 1 else depth), ("X", end), ("Z", 0.0))
        for n, (axis, target) in enumerate(steps):
            start = self.pos[axis]
            self._run(abs(target - start) / (feed / 60.0) + 0.05,
                      lambda f: self.pos.__setitem__(axis, start + (target - start) * f))
            self.pos[axis] = target
            if depth < 20:
                continue
            if leave and n == 1:              # in the grip of the holder
                if world.places[place]:
                    world.crashes.append("nozzle pushed into the full place %d" % place)
                world.places[place], world.fitted[head] = world.fitted[head], ""
            elif not leave and n == 0:
                if world.fitted[head]:
                    world.crashes.append("head %d already had a nozzle" % head)
                world.fitted[head] = world.places[place]
            elif not leave and n == 1:
                world.places[place] = ""
        self.stuck = False

    def _position(self, _):
        return ["ok " + " ".join("%s:%.4f" % (a, self.pos[a]) for a in "XYZIJ")]

    def _sensor(self, args):
        nozzle = int(args.get("N", 0))
        if nozzle not in (1, 2):
            raise LinkError("unknown sensor")
        return ["ok %s:%d" % ("VW"[nozzle - 1], self.world.held[nozzle] is not None and self.on["P"] and self.on["VW"[nozzle - 1]])]

    def _look(self, args):
        """The stock up-camera's raw counts for what is really over it."""
        if "upcam" not in self.caps:
            raise LinkError("unknown command")
        if "Q" in args and "ask" in self.caps:
            self.photo = time.monotonic(), self._shown(args)
            self._run(args["Q"] / 1000)
            return []
        self.photo = None
        self._run(0.2)
        return self._shown(args)

    def _answer(self, _):
        """What an earlier M820 with Q saw, worked out while the head was driving."""
        if not self.photo:
            raise LinkError("nothing was asked")
        (taken, shown), self.photo = self.photo, None
        self._run(max(0, 0.2 - (time.monotonic() - taken)))
        return shown

    def _shown(self, args):
        world, wide, threshold = self.world, bool(args["W"]), args["S"]
        cx, cy = world.cfg.up_camera
        seen = None
        for nozzle in (1, 2):
            if world.held[nozzle]:
                x, y, angle = self.part_pose(nozzle, world.held[nozzle])
                if math.hypot(x - cx, y - cy) < 5:
                    seen = [x - cx, y - cy, *world.sizes[world.held[nozzle]["slot"]], angle]
        if seen is None:                      # the real one finds a reflection
            return ["ok X:11600 Y:11150 W:2050 H:2050 A:785" if threshold < 95 else "ok NONE"]
        big = seen[2] > 5
        if big:                               # only the shiny pads show, and below 185 the reflections beside them join in
            seen[2:4] = seen[2] - .75, seen[3] - .75
        if big and not world.up_view:
            if 150 < threshold < 185 or threshold > 245:
                return ["ok NONE"]
            if threshold <= 150:
                seen = [seen[0] + threshold / 80, seen[1] + 1.5, 15.9 - threshold / 40, 14.1, 0]
        if world.up_view:
            seen = world.up_view(threshold, seen)
            if isinstance(seen, str):
                return ["ok " + seen]
        x, y, w, h, angle = seen
        rnd, scale = world.random, 2800 / (2 if wide else 1)
        turn = angle % 180
        if turn >= 90:
            turn, w, h = turn - 90, h, w
        counts = (12000 - (x + rnd.gauss(0, .005)) * scale, 12000 - (y + rnd.gauss(0, .005)) * scale,
                  (w + rnd.gauss(0, .02)) * scale, (h + rnd.gauss(0, .02)) * scale,
                  math.radians(turn) * 1000)
        return ["ok X:%d Y:%d W:%d H:%d A:%d" % tuple(max(0, round(c)) for c in counts)]

    def _mark(self, args):
        """The stock down-camera's raw counts. Only search kind 10 finds these marks."""
        if "downcam" not in self.caps:
            raise LinkError("unknown command")
        seen = args["K"] == 10 and self.world.mark_offset(self.pos["X"], self.pos["Y"])
        self._run(0.2 if seen else 0.8)
        if not seen:
            return ["ok NONE"]
        return ["ok X:%d Y:%d P:700 Q:700" % (round(12000 + seen[0] * 2500), round(12000 - seen[1] * 2500))]

    def _shapes(self, args):
        if "shapes" not in self.caps:
            raise LinkError("unknown command")
        seen, scale = self.world.mark_offset(self.pos["X"], self.pos["Y"]), 1250 if args["W"] else 2500
        self._run(0.2)
        return (["SHAPE X:%d Y:%d W:%d H:%d A:0 B:127" % (round(12000 + seen[0] * scale), round(12000 - seen[1] * scale), scale, scale)]
                if seen else []) + ["ok N:%d" % bool(seen)]

    def _view(self, args):
        if "view" not in self.caps:
            raise LinkError("unknown command")
        self._run(0.4)

    def show_marks(self, marks):
        self.world.asked_marks = marks

    def _run(self, seconds, step=None):
        """Let time pass in slices so that a stop lands mid-move."""
        done = 0.0
        while done < seconds:
            self._check_abort()
            chunk = min(max(0.02, 0.002 * self.world.speed), seconds - done)
            self.world.sleep(chunk)
            done += chunk
            if step:
                step(done / seconds)
        self._check_abort()

    def _move(self, args):
        if not self.homed:
            raise LinkError("machine not homed")
        cfg = self.world.cfg
        limits = {"X": (0, cfg.x_max), "Y": (0, cfg.y_max), "Z": (-cfg.z_max, cfg.z_max),
                  "I": (-180, 180), "J": (-180, 180)}
        for axis, (low, high) in limits.items():
            if axis in args and not low <= args[axis] <= high:
                raise LinkError(axis + " out of range")
        feed = args.get("F") or 14000.0
        # Z goes last, like the reference firmware.
        self._travel({a: args[a] for a in "XYIJ" if a in args}, feed)
        self._travel({a: args[a] for a in "Z" if a in args}, feed)

    def _travel(self, target, feed):
        start = {a: self.pos[a] for a in target}
        travel = {a: target[a] - start[a] for a in target}
        if not any(travel.values()):
            return
        sideways = any(abs(travel.get(a, 0)) > 1e-6 for a in "XY")
        if sideways and abs(self.pos["Z"]) > 3.0:
            self.world.crashes.append("sideways move with a nozzle down, Z=%.2f" % self.pos["Z"])
        line = max((abs(travel[a]) for a in travel if a in "XYZ"), default=0.0) / (feed / 60.0)
        turn = max((abs(travel[a]) for a in travel if a in "IJ"), default=0.0) / 720.0

        def step(fraction):
            for axis in target:
                self.pos[axis] = start[axis] + travel[axis] * fraction

        self._run(max(line, turn) + 0.05, step)
        self.pos.update(target)
        if sideways and self.world.lose_part:
            spot = {"camera": self.world.cfg.up_camera, "board": self.world.cfg.board_origin}
            reach = {"camera": 5, "board": 120}[self.world.lose_part]
            for nozzle in (1, 2):
                x, y = self.nozzle_xy(nozzle)
                sx, sy = spot[self.world.lose_part]
                if self.world.held[nozzle] and math.hypot(x - sx, y - sy) < reach:
                    self.world.dropped.append(self.world.held[nozzle])
                    self.world.held[nozzle] = None
        if sideways and self.on["D"]:
            self._drag(start, target)
        self._contact()

    def _drag(self, start, target):
        way = target.get("X", self.pos["X"]) - start.get("X", self.pos["X"])
        if abs(way) > 1:
            self.pressed = math.copysign(1, way)            # the needle is against the edge of the hole
        else:                                               # less than the play in the hole: the tape stays put
            if way * self.pressed < 0:
                self.pressed = 0
            return
        nx, ny = self.world.cfg.needle_offset
        for slot, f in self.world.cfg.feeders.items():
            if f.kind != "tape":
                continue
            along = (start.get("X", self.pos["X"]) + nx - f.hole[0]) * math.copysign(1, f.drag)
            if abs(start.get("Y", self.pos["Y"]) + ny - f.hole[1]) > 0.5 or not -0.5 < along < 12.5:
                continue
            moved = target.get("X", self.pos["X"]) - start.get("X", self.pos["X"])
            w = self.world
            if abs((along - w.pulled[slot] + 2) % 4 - 2) > 0.5:             # sprocket holes are 4 mm apart on every tape
                w.crashes.append("needle beside the hole in slot %d" % slot)
            elif moved * f.drag > 0 and self.on[f.peel] or moved * f.drag < 0 and not self.on[f.peel]:
                w.pulled[slot] += math.copysign(round(abs(moved) - w.cfg.needle_extra, 1), moved * f.drag)
                w.tape_ready[slot] = abs((w.pulled[slot] + 1) % w.pitch[slot] - 1) < 0.3

    def _actuate(self, args):
        self._check_abort()
        for letter in ACTUATORS:
            if letter not in args:
                continue
            value = bool(args[letter])
            if letter == "D" and not value and self.on["D"] and (self.pressed or self.sticky > 0):
                self.sticky -= 1
                raise LinkError("needle is stuck down")
            if letter == "D" and value == self.on["D"]:
                raise LinkError("needle already " + ("set" if value else "cleared"))
            self.on[letter] = value
            if letter in "PVWD":
                self._run(0.15 if letter == "D" else args["Q"] / 1000 if letter in "VW" and "Q" in args else 0.25)
        self._contact()

    # -- parts
    def nozzle_xy(self, nozzle):
        ox, oy = self.world.cfg.nozzle_offsets[nozzle]
        return self.pos["X"] + ox, self.pos["Y"] + oy

    def _contact(self):
        world, cfg = self.world, self.world.cfg
        for nozzle in (1, 2):
            depth = self.pos["Z"] if nozzle == 2 else -self.pos["Z"]
            angle = self.pos["I" if nozzle == 1 else "J"]
            down = depth >= cfg.touch_depth - 4.0
            vacuum = self.on["P"] and self.on["V" if nozzle == 1 else "W"]
            x, y = self.nozzle_xy(nozzle)
            part = world.held[nozzle]
            if vacuum and down and part is None:
                found = world.part_at(x, y)
                if not found:
                    continue
                if world.fail_picks > 0:
                    world.fail_picks -= 1
                    continue
                slot, index, dx, dy = found
                feeder = cfg.feeders[slot]
                if feeder.kind == "tape":
                    world.tape_ready[slot] = False
                else:
                    world.taken.add((slot, index))
                rnd = world.random
                rx, ry = rotate(dx + rnd.uniform(-.3, .3), dy + rnd.uniform(-.3, .3), -angle)
                world.held[nozzle] = {"slot": slot, "x": rx, "y": ry,
                                      "angle": feeder.angle + rnd.uniform(-5, 5) - angle}
            elif part and not vacuum:
                if world.cling:
                    world.cling -= depth > 5
                    continue
                world.held[nozzle] = None
                px, py, pa = self.part_pose(nozzle, part)
                record = {"slot": part["slot"], "x": px, "y": py, "angle": wrap(pa)}
                bx, by = cfg.board_origin
                if math.hypot(x - cfg.waste[0], y - cfg.waste[1]) < 8:
                    world.wasted.append(record)
                elif down and 0 <= x - bx <= cfg.board_size[0] and 0 <= y - by <= cfg.board_size[1]:
                    ox, oy = world.on_bed(0, 0)
                    record["x"], record["y"] = rotate(px - ox, py - oy, -world.board_turn)
                    record["angle"] = wrap(pa - world.board_turn)
                    world.placed.append(record)
                elif down and self._pocket(part["slot"], x, y) is not None:
                    world.taken.discard((part["slot"], self._pocket(part["slot"], x, y)))
                    world.returned.append(record)
                else:
                    world.dropped.append(record)

    def _pocket(self, slot, x, y):
        """The empty tray pocket under a nozzle, or None."""
        f = self.world.cfg.feeders[slot]
        if f.kind == "tape":
            return None
        return next((i for i in range(f.rows * f.columns) if (slot, i) in self.world.taken
                     and math.hypot(f.x + (i % f.columns) * f.pitch_x - x, f.y + (i // f.columns) * f.pitch_y - y) < 0.3), None)

    def part_pose(self, nozzle, part):
        angle = self.pos["I" if nozzle == 1 else "J"]
        dx, dy = rotate(part["x"], part["y"], angle)
        x, y = self.nozzle_xy(nozzle)
        return x + dx, y + dy, part["angle"] + angle


class SimCamera:
    """Both cameras, without the stock ones' quirks (see SimBoard._look and _mark)."""

    def __init__(self, board):
        self.board, self.world = board, board.world

    def inspect(self, nozzle, size, angle=0.0):
        """Part centre relative to the up-camera axis, its angle, confidence."""
        world = self.world
        world.sleep(0.2)
        part = world.held[nozzle]
        if part is None:
            return {"x": 0.0, "y": 0.0, "angle": 0.0, "confidence": 0.0}
        if world.fail_vision > 0:
            world.fail_vision -= 1
            return {"x": 4.0, "y": -4.0, "angle": 0.0, "confidence": 0.2}
        x, y, angle = self.board.part_pose(nozzle, part)
        cx, cy = world.cfg.up_camera
        if math.hypot(x - cx, y - cy) > 5:
            return {"x": 0.0, "y": 0.0, "angle": 0.0, "confidence": 0.0}
        noise = lambda s: world.random.gauss(0, s)
        return {"x": x - cx + noise(.005), "y": y - cy + noise(.005),
                "angle": wrap(angle + noise(.05)), "confidence": 0.95}

    def find_mark(self):
        """A board mark's centre from the down-camera's axis."""
        self.world.sleep(0.2)
        seen = self.world.mark_offset(self.board.pos["X"], self.board.pos["Y"])
        if not seen:
            raise Rejected("nothing seen")
        return seen

    def image(self, which):
        width, height, scale = 160, 120, 6.0
        pixels = bytearray(b"\x18" * (width * height))
        shape = None
        if which == "up":
            for nozzle in (1, 2):
                part = self.world.held[nozzle]
                if part:
                    x, y, a = self.board.part_pose(nozzle, part)
                    cx, cy = self.world.cfg.up_camera
                    if math.hypot(x - cx, y - cy) < 8:
                        big = part["slot"] >= 53
                        shape = (x - cx, y - cy, a, *((12.1, 11.1) if big else (1.6, .8)), big)
        for py in range(height):
            for px in range(width):
                value = 0x18
                if shape:
                    dx, dy = rotate((px - width / 2) / scale - shape[0],
                                    (height / 2 - py) / scale - shape[1], -shape[2])
                    if abs(dx) < shape[3] / 2 and abs(dy) < shape[4] / 2:
                        value = 0x50
                        pad = any(abs(dx - i) < 1 and abs(dy - j) < 1
                                  for i in (-3, 0, 3) for j in (-3, 0, 3))
                        if not shape[5] or pad:
                            value = 0xE0
                    elif shape[5] and px > 135 and py < 25:
                        value = 0xF8      # the glare in the corner of the well
                pixels[py * width + px] = value
        return png(width, height, pixels)


def png(width, height, gray):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))
    rows = b"".join(b"\0" + bytes(gray[y * width:(y + 1) * width]) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
