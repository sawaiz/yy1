"""Short, hard strokes to film or record, so that the head's vibration can be measured for input shaping. See docs/IDEAS.md.

One run does X, Y and both together at several angles, all around the middle of the bed, so that one fixed camera sees everything.
"""
import math

CENTRE = (182, 184)
ANGLES = (0, 90, 45, 135, 30, 60, 120, 150)      # degrees from X; X and Y alone come first
FASTEST = (9000, 4000)           # mm/min for X and Y, also as parts of a slanted stroke
STROKE = 40                      # mm: long enough to reach full speed and stop hard
STROKES = 6                      # for each angle: three stops at each end
PAUSE = 1.2                      # seconds of stillness after each stop, to see the shaking die away
COUNTDOWN = 10                   # seconds between homing and the first stroke, to start the film


def strokes(speed=1):
    """(what, target, feed, number of the direction). A buzz marks the start of each direction in picture and sound."""
    for n, angle in enumerate(ANGLES, 1):
        way = [round(f(math.radians(angle)), 6) for f in (math.cos, math.sin)]
        end = lambda side: {a: round(c + side * STROKE / 2 * w, 3) for a, c, w in zip("XY", CENTRE, way)}
        feed = int(speed * min(f / abs(w) for f, w in zip(FASTEST, way) if w))
        yield "go", end(-1), 3000, n
        yield "buzz", {}, 0, n
        for k in range(STROKES):
            yield "go", end(1 if k % 2 == 0 else -1), feed, n


def lines():
    """The same as commands for the main board."""
    for what, target, feed, _ in strokes():
        yield "M800 S1 Q150" if what == "buzz" else "G0 X%g Y%g F%d" % (target["X"], target["Y"], feed)
