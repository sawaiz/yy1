"""Where the board is: finding its marks with the down-camera, and other things that camera can see."""
import math
import time

from .core import finite, MachineError, MarkError, NotThere, operation
from .marks import fit_board, on_board
from .sim import rotate
from .upcam import CameraError, Rejected

SQUARE = {"x": 0.0, "y": 0.0, "turn": 0.0, "marks": 0, "error": 0.0}
ARC_STEP = 3.5                   # mm between looks along the arc; the camera sees 4.8 to each side
NUDGE = 0.5                      # mm to one side, to check that a mark stays put on the bed


class Board:
    def check_marks(self, marks):
        """The marks as a tuple of (x, y) on the board, or an error."""
        marks = tuple((float(x), float(y)) for x, y in marks)
        if len(marks) > 3:
            raise MachineError("use one, two or three marks")
        for x, y in marks:
            finite(x=x, y=y)
            if not (0 <= x <= self.cfg.board_size[0] and 0 <= y <= self.cfg.board_size[1]):
                raise MachineError("a mark at %g, %g is outside the board area" % (x, y))
        for i, a in enumerate(marks):
            for b in marks[:i]:
                if math.dist(a, b) < self.cfg.mark_apart_mm:
                    raise MachineError("marks have to be at least %g mm apart" % self.cfg.mark_apart_mm)
        return marks

    def forget_board(self):
        """Take the board to lie exactly where the config says."""
        self.board_fit, self.board_marks = dict(SQUARE), None

    @property
    def board_corner(self):
        """The board's lower left corner as stored. Before setup is finished, only setup itself knows it."""
        saved = self.setup.saved if self.setup else {}
        return tuple(saved.get("board_origin." + a, d) for a, d in zip("XY", self.cfg.board_origin))

    @operation
    def look_at_board(self, marks, x, y):
        """Bring the down-camera over a place on the board, with everything raised.

        The first time after homing or arming it finds the board's marks, so that the place is the real one.
        """
        finite(x=x, y=y)
        marks = self.check_marks(marks)
        if not marks:
            self.forget_board()
        elif self.board_marks != marks:
            self.locate_board(marks)
        (ox, oy), (bx, by) = self.board_corner, on_board(self.board_fit, x, y)
        self._travel(ox + bx, oy + by)
        return dict(self.position)

    @operation
    def locate_board(self, marks):
        """Find the marks at these board positions and correct for how the board lies."""
        marks = self.check_marks(marks)
        if not marks:
            raise MachineError("no marks given")
        cfg, (ox, oy) = self.cfg, self.board_corner
        self.forget_board()                   # an old answer must not outlive a failed search
        self.link.show_marks(marks)
        first, found, guess = marks[0], [], dict(SQUARE)
        # Nearest first: each one makes the guess for the next, which a turned board moves further, better.
        for mark in sorted(marks, key=lambda m: math.dist(m, first)):
            problem = None
            for lies in self._guesses(guess, found, mark):
                x, y = on_board(lies, *mark)
                try:
                    x, y = self._find_mark("the mark at %g, %g" % mark, ox + x, oy + y)
                    break
                except NotThere as error:
                    problem = problem or MarkError(str(error))
            else:
                raise problem
            found.append((mark, (x - ox, y - oy)))
            guess = fit_board(found)
        if guess["error"] > cfg.mark_fit_mm:
            raise MarkError("the marks don't fit the board: %.2f mm off. Is it the right board, with the right marks?" % guess["error"])
        if abs(guess["turn"]) > cfg.max_board_turn:
            raise MarkError("the board is turned %.1f degrees: straighten it" % guess["turn"])
        self.board_fit, self.board_marks = guess, marks
        self.log("marks", "board shifted by %.3f, %.3f mm" % (guess["x"], guess["y"]) +
                 (", turned by %.3f degrees, %.3f mm left over" % (guess["turn"], guess["error"]) if len(marks) > 1
                  else ". One mark cannot show a turn"))
        return dict(guess)

    def _guesses(self, guess, found, mark):
        """Ways the board may lie. After one mark, the next can be anywhere on an arc around it."""
        yield guess
        if len(found) != 1:
            return
        (first, seen), = found
        step = math.degrees(ARC_STEP / math.dist(first, mark))
        for n in range(1, math.ceil(self.cfg.max_board_turn / step) + 1):
            for turn in (n * step, -n * step):
                dx, dy = rotate(*first, turn)
                yield {**guess, "x": seen[0] - dx, "y": seen[1] - dy, "turn": turn}

    def _find_mark(self, name, x, y):
        """Where a mark really is on the bed: centre it, look again, then look from beside it."""
        cfg, at, spot = self.cfg, (x, y), None
        for _ in range(4):
            seen = self._see_mark(name, *at)
            if math.dist(seen, (x, y)) > cfg.mark_search_mm:
                raise NotThere("%s seems to be %.1f mm away from where it should be" % (name, math.dist(seen, (x, y))))
            if spot and math.dist(seen, spot) <= cfg.mark_agree_mm:
                break
            at = spot = seen
        else:
            raise MarkError("the camera keeps changing its mind about %s" % name)
        beside = self._see_mark(name, at[0] + NUDGE, at[1] + NUDGE)
        if math.dist(beside, seen) > 2 * cfg.mark_agree_mm:
            raise MarkError("%s moved with the camera: dirt on the lens, or the wrong camera scale" % name)
        return seen

    @operation
    def look_for_mark(self, x, y):
        """Search about 3 mm around machine position x, y for a board mark and measure it. Nothing is lowered."""
        finite(x=x, y=y)
        steps, problem = (0, 3, -3), None
        for dx, dy in sorted(((a, b) for a in steps for b in steps), key=lambda s: math.hypot(*s)):
            if not (0 <= x + dx <= self.cfg.x_max and 0 <= y + dy <= self.cfg.y_max):
                continue
            try:
                seen = self._see_mark("a mark near %.1f, %.1f" % (x, y), x + dx, y + dy)
                sx, sy = self._find_mark("the mark near %.1f, %.1f" % (x, y), *seen)
            except MarkError as error:
                problem = problem or error
                continue
            self.log("marks", "mark found at X %.3f, Y %.3f" % (sx, sy))
            return {"x": round(sx, 3), "y": round(sy, 3)}
        raise problem or MachineError("that is outside the machine's reach")

    @operation
    def look_for_shapes(self, x, y, wide=True, threshold=120, lamp=True):
        """Everything bright the down-camera sees from machine position x, y: pads, holes against a light bed, parts.
        A hint, not a measurement: nothing here is checked by a second look."""
        finite(x=x, y=y)
        if not 1 <= threshold <= 255:
            raise MachineError("the threshold must be 1 to 255")
        self._travel(x, y)
        time.sleep(0 if self.link.simulated else self.cfg.settle_s)
        try:
            seen = self.mark_camera.shapes(int(threshold), bool(wide), bool(lamp))
        except CameraError as error:
            raise MachineError("down-camera: %s" % error) from error
        return {"shapes": [{**s, "x": round(x + s["x"], 3), "y": round(y + s["y"], 3)} for s in seen]}

    def _see_mark(self, name, x, y):
        self._travel(x, y)
        time.sleep(0 if self.link.simulated else self.cfg.settle_s)
        try:
            dx, dy = self.mark_camera.find_mark()
        except CameraError as error:
            raise MachineError("down-camera: %s" % error) from error
        except Rejected as error:
            raise NotThere("can't see %s (%s)" % (name, error)) from error
        return x + dx, y + dy

    @operation
    def zoom(self, wide, lamp=True):
        """Close or wide view on the down-camera's own screen, which has nothing between, and its lamp on or off."""
        self._send("M824 W%d L%d" % (bool(wide), bool(lamp)))
        return {"view": "wide" if wide else "close", "lamp": bool(lamp)}

    @operation
    def look_at_slot(self, slot, what="pickup", pocket=None):
        """Go over a slot with everything raised, for a person to compare by eye.

        pickup and hole bring the down-camera there. needle, nozzle1 and nozzle2 bring that tool over the place where it would go down.
        """
        if what not in ("pickup", "hole", "needle", "nozzle1", "nozzle2"):
            raise MachineError("look at the pickup or hole, or with the needle, nozzle1 or nozzle2")
        kind = "hole" if what in ("hole", "needle") else "pickup"
        f = self.cfg.feeders.get(slot)
        if not f or kind == "hole" and f.kind != "tape":
            raise MachineError("slot %s has no %s" % (slot, "sprocket hole" if f else "position"))
        # Before setup is finished, only setup itself knows the real places.
        saved = self.setup.point(slot, kind) if self.setup else None
        if not saved and self.setup and not self.link.simulated:
            raise MachineError("slot %d has no stored position" % slot)
        x, y = saved or (f.hole if kind == "hole" else (f.x, f.y))
        if saved and self.setup.unchecked and self.setup.seen:
            dx, dy = list(self.setup.seen.values())[-1][:2]      # the other slot was off by this much, so this one is too
            x, y = x + dx, y + dy
        if pocket is not None:
            if kind == "hole":
                raise MachineError("only the pickup has numbered pockets")
            _, px, py = self._pocket(f, slot, pocket)
            x, y = x + px - f.x, y + py - f.y
        if what in ("pickup", "hole"):
            offset = (0, 0)
        else:
            values = self.setup.saved if self.setup else {}
            name, default = ("needle_offset", self.cfg.needle_offset) if what == "needle" else ("head" + what[-1], self.cfg.nozzle_offsets[int(what[-1])])
            offset = tuple(values.get("%s.%s" % (name, a), d) for a, d in zip("XY", default))
        if kind == "hole" and slot in self.shifted:
            x += math.copysign(2, f.drag)            # a 2 mm tape that is halfway: its hole is 2 mm further on
        self._travel(x - offset[0], y - offset[1])
        if what in ("pickup", "hole"):
            try:                                     # close view and lamp on, for the camera's own screen
                self.zoom(False)
            except MachineError:
                self._require_armed()
        return dict(self.position)

    def correct_slot(self, slot, what):
        """A person sees the crosshair on this slot's pick point or sprocket hole. Callers must keep agents out."""
        self.manual_allowed()
        self.refuse_while_shaking()
        if what not in ("pickup", "hole"):
            raise MachineError("correct the pickup or the hole")
        if not self.setup:
            raise MachineError("nothing to correct")
        with self._lock:
            if not self.homed:
                raise MachineError("home the machine first")
            if abs(self.position["Z"]) > 1e-6:
                raise MachineError("raise the nozzles first")
            try:
                half = math.copysign(2, self.cfg.feeders[slot].drag) if what == "hole" and slot in self.shifted else 0
                text = self.setup.correct(slot, what, self.position["X"] - half, self.position["Y"])
            except ValueError as error:
                self.log("setup", "slot %d not saved: %s" % (slot, error))
                raise MachineError(str(error)) from error
        self.log("setup", text)
        return self.setup.summary()
