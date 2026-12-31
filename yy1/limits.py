"""Finding out what the motors can do: speeds, accelerations, currents and lost steps.

Stop, arming and the ends of travel stay as they are during these tests.
"""
import contextlib
import math
import re
import time

from .core import finite, MachineError, operation


class Limits:
    @operation
    def set_motion(self, axis, speed, accel):
        """Top speed and acceleration of X or Y in mm, or of a nozzle's turning (I, J) in degrees, until the service restarts."""
        finite(speed=speed, accel=accel)
        if axis not in self.motion:
            raise MachineError("axis must be X, Y, I or J")
        top, most = (750, 30000) if axis in "XY" else (2800, 60000)
        if not (10 <= speed <= top and 100 <= accel <= most):
            raise MachineError("%s takes 10 to %d per second and 100 to %d per second squared" % (axis, top, most))
        self.motion = {**self.motion, axis: [float(speed), float(accel)]}
        self._limits(self.motion)
        return dict(self.motion)

    @operation
    def set_current(self, axis, percent):
        """Motor current: X, Y, Z, or E for both nozzle motors, 30 to 100 percent. Forgotten when the main board restarts."""
        finite(percent=percent)
        if axis not in ("X", "Y", "Z", "E") or not 30 <= percent <= 100:
            raise MachineError("current is X, Y, Z or E, 30 to 100 percent")
        reply = self._send("M906 %s%d" % (axis, percent))
        self.log("speed", "motor current %s: %d %%" % (axis, percent))
        return {"reply": reply}

    @operation
    def set_shaper(self, x=0.0, y=0.0, damping=0.1):
        """Input shaping: the frequencies to cancel, in Hz. 0 switches an axis off."""
        finite(x=x, y=y, damping=damping)
        return {"reply": self._send("M593 X%.2f Y%.2f D%.3f" % (x, y, damping))}

    @contextlib.contextmanager
    def _gently(self):
        """Moves inside run at a speed that has never lost a step."""
        was, self.motion = self.motion, {**self.motion, "X": [100.0, 800.0], "Y": [66.0, 800.0]}
        self._limits(self.motion)
        try:
            yield
        finally:
            self.motion = was
            if self.homed:
                self._limits(was)

    def _away(self, axis, distance):
        """To a distance from an axis's home switch end.

        X stays at the very back: its switch can only close there, and the board's guard against lost steps needs it.
        """
        self._travel(*((distance, self.cfg.y_max) if axis == "X" else (self.position["X"], self.cfg.y_max - distance)))

    def _find_edges(self, axis):
        """Where this axis's home switches close, always coming from the open side. Y has one on each side of the gantry."""
        names = ("X",) if axis == "X" else ("YL", "YR")

        def closed(distance):
            self._go(600, **({"X": distance} if axis == "X" else {"Y": self.cfg.y_max - distance}))
            for line in self._send("M119"):
                found = dict(re.findall(r"\b(X|YL|YR):([01])", line))
                if found:
                    return {n for n in names if found[n] == "1"}
            raise MachineError("no reading from the home switches")

        if axis == "X":
            self._travel(self.position["X"], self.cfg.y_max)
        self._away(axis, 5)
        if closed(2.0):
            return {}
        near = next((n / 10 for n in range(19, -1, -1) if closed(n / 10)), None)
        if near is None:
            return {}
        closed(near + .3)
        found = {}
        for n in range(round(near * 100) + 12, -1, -1):
            for name in closed(n / 100):
                found.setdefault(name, n / 100)
            if len(found) == len(names):
                return found
        return {}

    def _check_edges(self, axis, step):
        """Compare the home switches with where they were after homing. Raises if an axis lost steps."""
        found = self._find_edges(axis)
        if axis not in self.edges:
            if not found:
                self.homed = False
                raise MachineError("the %s home switch isn't where it should be: home again" % axis)
            self.edges[axis] = found
        off = {n: round(found[n] - self.edges[axis][n], 3) for n in found}
        if not found or any(abs(v) > .06 for v in off.values()):
            self.homed = False
            raise MachineError("%s lost steps %s: %s" % (axis, step, ", ".join("%s %+.2f mm" % i for i in off.items()) or "more than 1 mm"))
        return off

    @operation
    def check_edges(self, axis):
        if axis not in ("X", "Y"):
            raise MachineError("axis must be X or Y")
        with self._gently():
            return self._check_edges(axis, "since homing")

    @operation
    def try_axis(self, axis, stroke=300.0, repeats=2):
        """Find out whether an axis keeps its place at the speed and acceleration it is set to.

        Each direction is tried on its own, with the way back slow, so that a stalled motor can't send the head into the frame.
        """
        finite(stroke=stroke)
        if axis not in ("X", "Y") or not 10 <= stroke <= 325 or type(repeats) is not int or not 0 <= repeats <= 10:
            raise MachineError("axis X or Y, stroke 10 to 325 mm, 0 to 10 repeats")
        near, far, seconds = 15, 15 + stroke, []

        def fast(distance):
            begin = time.monotonic()
            self._away(axis, distance)
            seconds.append(round(time.monotonic() - begin, 3))

        try:
            with self._gently():
                self._check_edges(axis, "before the trial")
                self._away(axis, near)
            fast(far)
            with self._gently():
                off = self._check_edges(axis, "going away from the switch")
                self._away(axis, far)
            fast(near)
            with self._gently():
                off = self._check_edges(axis, "going towards the switch")
                self._away(axis, near)
            for _ in range(repeats):
                fast(far)
                fast(near)
            if repeats:
                with self._gently():
                    off = self._check_edges(axis, "going back and forth")
        except MachineError:
            failed, self.motion = self.motion[axis], {**self.motion, axis: self._usual_motion()[axis]}
            self.log("speed", "%s failed at %g mm/s, %g mm/s2" % (axis, *failed))
            raise
        self.log("speed", "%s held at %g mm/s, %g mm/s2" % (axis, *self.motion[axis]))
        return {"axis": axis, "speed": self.motion[axis][0], "accel": self.motion[axis][1], "seconds": seconds, "off": off}

    @operation
    def try_turning(self, nozzle, repeats=5):
        """Turn a nozzle back and forth, ending where it began. Only a held part under the up-camera shows whether it kept its angle."""
        self._check_nozzle(nozzle)
        if type(repeats) is not int or not 1 <= repeats <= 20:
            raise MachineError("1 to 20 repeats")
        axis, begin = self._turn_axis(nozzle), time.monotonic()
        for _ in range(repeats):
            self._go(self.cfg.feed_turn, **{axis: 170})
            self._go(self.cfg.feed_turn, **{axis: -170})
        self._go(self.cfg.feed_turn, **{axis: 0})
        return {"seconds": round(time.monotonic() - begin, 3)}

    @operation
    def set_lowering(self, speed, accel=300.0):
        """How fast nozzles go up and down away from contact, in mm/s and mm/s2, until the service restarts."""
        finite(speed=speed, accel=accel)
        top, most = 700, 16000                # what the board takes
        if not (25 <= speed <= top and 300 <= accel <= most):
            raise MachineError("lowering takes 25 to %d mm/s and 300 to %d mm/s2" % (top, most))
        self._level()
        self._z_limits(speed, accel)
        self.lowering = {"speed": float(speed), "accel": float(accel)}
        self.log("speed", "up and down: %g mm/s, %g mm/s2" % (speed, accel))
        return dict(self.lowering)

    def _find_z_edge(self):
        """Motor steps from level to where the height switch opens: about 50 after homing, or None if it isn't there."""
        def closed(steps):
            self._go(self.cfg.feed_z, Z=15.3 * (1 - math.cos(steps * math.pi / 6400)))
            for line in self._send("M119"):
                match = re.search(r"\bZ:([01])", line)
                if match:
                    return match.group(1) == "1"
            raise MachineError("no reading from the height switch")
        try:
            if not closed(0):
                return None
            return next((n for n in range(10, 121, 10) if not closed(n)), None)
        finally:
            if self.homed:
                self._go(self.cfg.feed_z, Z=0.0)

    def _check_height(self):
        """Has the height motor lost steps since homing? 10 steps are 0.08 mm or less."""
        self._level()
        edge = self._find_z_edge()
        if self.z_edge is None and edge is not None:
            self.z_edge = edge
        if edge is None or abs(edge - self.z_edge) > 10:
            self.homed = False
            self.lowering = {"speed": 25.0, "accel": 300.0}
            self.log("error", "the height motor lost steps (switch edge at %s, was %s): slowed down, home again" % (edge, self.z_edge))
            raise MachineError("the height motor lost steps; up and down is slow again, so home the YY1 first")
        return edge

    @operation
    def check_height(self):
        """Compare the height switch's edge with where it was after homing. Refuses to go on if steps were lost."""
        return {"edge": self._check_height()}

    @operation
    def try_lowering(self, slot, nozzle, strokes=3, clearance=4.0):
        """Up and down over a slot without touching it, at the speed set by set_lowering, checking for lost steps every time."""
        self._check_nozzle(nozzle)
        finite(clearance=clearance)
        if type(strokes) is not int or not 1 <= strokes <= 10 or not 4 <= clearance <= 12:
            raise MachineError("1 to 10 strokes, 4 to 12 mm above the bed")
        f = self._feeder(slot)
        self._nozzle_to(nozzle, f.x, f.y)
        self._check_height()
        seconds = []
        for _ in range(strokes):
            begin = time.monotonic()
            self._lower(nozzle, clearance)
            self._level()
            seconds.append(round(time.monotonic() - begin, 3))
            self._check_height()
        return {**self.lowering, "seconds": seconds, "edge": self.z_edge}
