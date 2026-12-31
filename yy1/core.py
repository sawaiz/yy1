"""What every part of the machine code shares: its errors, and the rule that one armed operation runs at a time."""
import contextlib
import functools
import math
import time

from .rack import NozzleProblem

ACTUATORS = {"pump": "P", "vacuum1": "V", "vacuum2": "W", "peel_left": "L",
             "peel_right": "R"}
DOING = {"home": "Homing", "move": "Moving", "jog": "Moving", "feed": "Advancing the tape", "pick": "Picking up",
         "_inspect": "Checking with the camera", "place": "Placing", "discard": "Throwing the part away",
         "locate_board": "Finding the board", "change_nozzle": "Changing the nozzle", "rehearse_change": "Rehearsing a nozzle change",
         "_shake": "Calibrating movement"}
BEFORE_SETUP = ("home", "move", "jog", "_shake", "look_for_mark", "look_for_shapes", "look_at_slot", "look_at_board", "locate_board", "zoom")      # what may run before the machine is measured; lowering stays slow


class MachineError(Exception):
    """The request cannot be done; the message says why."""


class NotArmed(MachineError):
    pass


class PickFailed(MachineError):
    pass


class VisionRejected(MachineError):
    pass


class MarkError(MachineError):
    """A board mark is missing or not where it should be."""


class NotThere(MarkError):
    """No mark here; it may be a little further along."""


class FeederEmpty(MachineError):
    pass


class NozzleError(MachineError):
    """A nozzle change that is not safe, or that a person has to look at."""


class PartLost(MachineError):
    """The part is somewhere on the machine: a person has to look."""


def operation(method):
    """One operation at a time, armed only, never carried on past a stop."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        self.manual_allowed()
        self.refuse_while_shaking()      # nothing may wait behind the test and then move by surprise
        with self._lock:
            self.manual_allowed()
            outermost = self._depth == 0
            if outermost and self.unmeasured and method.__name__ not in BEFORE_SETUP:
                # Switching something off is always fine.
                if not (method.__name__ == "actuate" and not (args[1] if len(args) > 1 else kwargs["on"])):
                    raise MachineError("Finish Machine / Setup first. Until then: homing, jogging and the movement calibration")
            if outermost:
                self._epoch = self._stops
            self._depth += 1
            try:
                self._require_armed()
                self.doing = DOING.get(method.__name__, self.doing)
                return method(self, *args, **kwargs)
            finally:
                self._depth -= 1
                if outermost:
                    self.doing = ""
                self._last_used = time.monotonic()
    return wrapper


@contextlib.contextmanager
def nozzle_errors():
    try:
        yield
    except NozzleProblem as error:
        raise NozzleError(str(error)) from error


def finite(**values):
    for name, value in values.items():
        if value is not None and not math.isfinite(value):
            raise MachineError("%s must be a finite number" % name)
