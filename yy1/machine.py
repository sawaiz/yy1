"""Machine operations with the safety rules in one place.

Rules:
  * Nothing moves or switches until a person arms the machine with the code
    shown at the machine. Agents never see that code.
  * stop() always works, whoever calls it and whatever is running. It also
    disarms and forgets the position, so a person has to arm again.
  * Nozzles are levelled before any X/Y move.
"""
import collections
import contextlib
import functools
import hmac
import math
import re
import secrets
import threading
from .setup import RELEASE
import time

from . import shake
from .link import HEARTBEAT, STOP, LinkError
from .marks import StockDownCamera, fit_board, on_board
from .rack import NozzleProblem, Rack
from .sim import rotate, wrap
from .upcam import CameraError, Rejected, StockUpCamera

ACTUATORS = {"pump": "P", "vacuum1": "V", "vacuum2": "W", "peel_left": "L",
             "peel_right": "R"}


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


DOING = {"home": "Homing", "move": "Moving", "jog": "Moving", "feed": "Advancing the tape", "pick": "Picking up",
         "_inspect": "Checking with the camera", "place": "Placing", "discard": "Throwing the part away",
         "locate_board": "Finding the board", "change_nozzle": "Changing the nozzle", "rehearse_change": "Rehearsing a nozzle change",
         "_shake": "Calibrating movement"}
HOLDER_X = {True: {1: 0.0, 2: 0.0, 3: 47.5}, False: {1: -15.0, 2: 15.0, 3: 32.5}}      # open point, place; from the gap
SQUARE = {"x": 0.0, "y": 0.0, "turn": 0.0, "marks": 0, "error": 0.0}
ARC_STEP = 3.5                   # mm between looks along the arc; the camera sees 4.8 to each side
NUDGE = 0.5                      # mm to one side, to check that a mark stays put on the bed
HEALTH_S = 5.0                   # how often to ask the main board how it is
BEFORE_SETUP = ("home", "move", "jog", "_shake", "look_for_mark", "look_for_shapes", "look_at_slot", "look_at_board", "locate_board", "zoom")      # what may run before the machine is measured; lowering stays slow
JOG_LIMITS = {"x": 10, "y": 10, "down1": 5, "down2": 5, "turn1": 90, "turn2": 90}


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


class Machine:
    def __init__(self, cfg, link, camera=None, show_code=None, rack_file=None, setup=None):
        self.setup = setup
        self.job_owner = None
        self.screen_version = RELEASE if link.simulated else None
        if not link.simulated and not cfg.calibrated and setup is None:
            raise MachineError("a real machine needs calibrated geometry from touchscreen setup")
        self.cfg, self.link, self.camera = cfg, link, camera
        self.caps = link.capabilities()
        if camera is None and "upcam" in self.caps:
            self.camera = StockUpCamera(self._send, cfg, lambda: 0 if self.link.simulated else cfg.up_rest_s)
        self.mark_camera = camera if hasattr(camera, "find_mark") else StockDownCamera(self._send, cfg) if "downcam" in self.caps else None
        if not link.simulated and "stop" not in self.caps and not cfg.allow_no_stop:
            raise MachineError("this firmware cannot stop a move in progress; "
                               "set allow_no_stop = true to accept that")
        self.rack = Rack(cfg.nozzle_types, rack_file) if cfg.holder and "holder" in self.caps else None
        self._lock = threading.RLock()
        self._depth = 0
        self._stops = 0
        self._epoch = 0
        self._in_flight = False
        self._show_code = show_code or (lambda code: None)
        self._code_lock = threading.Lock()
        self._wrong_codes = 0
        self._locked_until = 0.0
        self.armed = False
        self.stopped = None                   # why it was stopped, until someone arms it again
        self.agent_allowed = True             # a person can switch this off; agents cannot change it
        self.doing = ""
        self.last_look = None
        self._last_used = time.monotonic()
        self.homed = False
        self.connected = True
        self.board = {}                       # the main board's own report
        self.position = dict.fromkeys("XYZIJ", 0.0)
        self.actuators = dict.fromkeys(ACTUATORS, False)
        self.held = {1: None, 2: None}
        self.used = collections.Counter()     # parts taken per tray feeder
        self.motion = self._usual_motion()    # axis: [top speed, acceleration], mm/s or degrees/s
        self._tuned = False                   # have the board's accelerations been changed since it started?
        self.edges = {}                       # where the home switches closed after homing, in mm from zero
        self.lowering = {"speed": cfg.lower_speed, "accel": cfg.lower_accel}
        self.touch = None                     # how the nozzle that is down now touched: see _touch_for
        self.z_edge = None                    # motor steps from level to the height switch's edge, since homing
        self.pitch = lambda slot: None        # mm between the parts on the tape in a slot, if someone said
        self.shifted = set()                  # slots whose needle starts 2 mm further on next time, see feed()
        self.on_shift = None                  # told after `shifted` changed
        self.on_stock = None                  # told (slot, parts taken, tray pockets used) after each pick
        self._nozzles_checked = False         # a part may still hang on a nozzle from before a restart
        self.board_fit = dict(SQUARE)         # how the board really lies
        self.board_marks = None               # the marks that showed it, while that still holds
        self.events = collections.deque(maxlen=500)
        self._event_id = 0
        self._closing = threading.Event()
        self._shaker = None                   # the thread that runs the movement calibration
        self._shake_end = False
        self.shake_text = "Homes first, then counts down %d seconds." % shake.COUNTDOWN
        self._new_code()
        threading.Thread(target=self._heart, daemon=True).start()
        threading.Thread(target=self._housekeeping, daemon=True).start()

    # -- arming, stopping, reporting
    def log(self, kind, message):
        self._event_id += 1
        self.events.append({"id": self._event_id, "time": time.time(),
                            "kind": kind, "message": message})

    def _new_code(self):
        self._code = "%06d" % secrets.randbelow(1000000)
        self._wrong_codes = 0
        self._show_code(self._code)

    def arm(self, code):
        with self._code_lock:
            if time.monotonic() < self._locked_until:
                raise MachineError("too many wrong codes; wait a minute")
            if not hmac.compare_digest(str(code).encode(), self._code.encode()):
                self._wrong_codes += 1
                if self._wrong_codes >= 5:
                    self._locked_until = time.monotonic() + 60
                    self._new_code()
                raise MachineError("wrong arming code")
            self._new_code()              # a code works once
            self.arm_by_person("with the code")

    def manual_allowed(self):
        if self.job_owner and self.job_owner is not threading.current_thread():
            raise MachineError("Pause and wait for the current part to finish")

    def readiness(self):
        versions = {"service": RELEASE, "firmware": RELEASE if self.link.simulated else getattr(self.link, "firmware", None),
                    "screen": self.screen_version}
        errors = [f"{k} {v or 'unreadable'} (need {RELEASE})" for k, v in versions.items() if v != RELEASE]
        arming = list(errors)                 # these block everything; missing measurements only block jobs
        if self.unmeasured:
            errors.append(self.setup.error())
        return {"versions": versions, "errors": errors, "arming": arming, "basic_only": self.unmeasured}

    def slot_measured(self, slot):
        if self.setup and not self.link.simulated and not self.setup.slot_ready(slot):
            raise MachineError("slot %d isn't measured yet: on the touchscreen, Machine / Setup" % slot)
        self.needle_allowed(slot)

    def slot_problem(self, slot):
        """Why a job can't use this slot yet, or nothing."""
        try:
            self.slot_measured(slot)
        except MachineError as error:
            return str(error)
        return ""

    def needle_allowed(self, slot):
        """The needle only goes down where a person saw a sprocket hole. Beside one it jams or tears the tape."""
        f = self.cfg.feeders.get(slot)
        if f and f.kind == "tape" and self.setup and not self.link.simulated and not self.setup.hole_seen(slot):
            raise MachineError("check the sprocket hole of slot %d first: on the web page, step 5, Check" % slot)

    def check_setup(self, slot):
        """A person sees the down-camera's crosshair on this slot's pick point. Callers must keep agents out."""
        self.manual_allowed()
        self.refuse_while_shaking()
        if not self.setup:
            raise MachineError("nothing to check")
        with self._lock:
            if not self.homed:
                raise MachineError("home the machine first")
            try:
                text = self.setup.check(slot, self.position["X"], self.position["Y"])
            except ValueError as error:
                self.log("setup", "slot %d not saved: %s" % (slot, error))
                raise MachineError(str(error)) from error
        self.log("setup", text)
        return self.setup.summary()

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

    @property
    def unmeasured(self):
        """Setup isn't finished: only BEFORE_SETUP may run."""
        return bool(self.setup) and not self.link.simulated and not self.setup.ready

    def arm_by_person(self, where):
        """Only for a control that a person used. Callers must make sure an agent cannot reach it."""
        if self.setup and not self.link.simulated:
            errors = self.readiness()["arming"]
            if errors:
                raise MachineError(", ".join(errors))
        if not self.connected:
            raise MachineError("the main board isn't answering")
        self._last_used = time.monotonic()
        self.stopped = None
        self.armed = True
        self.log("arm", "armed " + where + (", for basic moves only" if self.unmeasured else ""))

    def allow_agent(self, on):
        self.agent_allowed = bool(on)
        self.log("agent", "agent control switched %s" % ("on" if on else "off"))

    def disarm(self, reason="disarmed"):
        self.board_marks = None               # a person may now reach in and move the board
        if self.armed:
            self.armed = False
            self.log("arm", reason)

    def _require_armed(self):
        if self._stops != self._epoch:
            raise MachineError("stopped")
        if not self.armed:
            raise NotArmed("not armed: a person must arm it")

    def stop(self, reason="stop requested"):
        """Does not take the operation lock: it must work during a move."""
        self._stops += 1
        self.armed = False
        self.homed = False
        self.stopped = reason
        try:
            self.link.realtime(STOP)
        except OSError as error:              # the board stops by itself a second after the link goes
            self.log("error", "stop could not be sent: %s" % error)
        # Repeat, in case the byte landed just before a command started.
        deadline = time.monotonic() + 2.0
        while self._in_flight and time.monotonic() < deadline:
            time.sleep(0.02)
            with contextlib.suppress(OSError):
                self.link.realtime(STOP)
        self.log("stop", reason)
        return {"stopped": not self._in_flight,
                "can_interrupt_moves": "stop" in self.caps}

    def _heart(self):
        """Nothing else may run here: a second without a beat pauses the machine."""
        while not self._closing.wait(0.25):
            try:
                if "watchdog" in self.caps and not self.link.lost:
                    self.link.realtime(HEARTBEAT)
            except Exception as error:
                self._link_down("link lost: %s" % error)

    def _housekeeping(self):
        look, retry = time.monotonic() + HEALTH_S, 0.0
        while not self._closing.wait(0.25):
            now = time.monotonic()
            if self.link.lost:
                self._link_down("the main board isn't answering")
                if now > retry:
                    self._link_back()
                    retry = time.monotonic() + 2
            elif now > look and "health" in self.caps:
                self._health()
                look = time.monotonic() + HEALTH_S
            if (self.cfg.arm_idle_s and self.armed and self._depth == 0
                    and time.monotonic() - self._last_used > self.cfg.arm_idle_s):
                self.disarm("disarmed after being idle")

    def _link_down(self, reason):
        if self.connected:
            if not self.link.simulated:
                self.screen_version = None
            self.connected = False
            self.homed = False
            self.stopped = reason
            self.armed = False
            self.log("link", reason)

    def _link_back(self):
        try:
            self.link.resync()
            self.caps = self.link.capabilities()
        except LinkError:
            return
        with self._lock:
            self.connected = True
            self.homed = False                # whatever happened meanwhile, home first
        self.log("link", "the main board is back")
        self._health()

    def _health(self):
        """Ask the board how it is. Finds out if it restarted while nobody was talking to it."""
        if not self._lock.acquire(blocking=False):
            return                            # busy: its commands will tell
        try:
            self._compare(self.link.command("M122", timeout=3))
        except LinkError:
            return
        finally:
            self._lock.release()

    def _compare(self, lines):
        """The board knows best what is switched on. It can have switched things off by itself."""
        words = dict(w.split(":", 1) for line in lines if line.startswith("ok ") for w in line.split()[1:] if ":" in w)
        log = [line[4:] for line in lines if line.startswith("log ")]
        before, self.board = self.board, {**{k.lower(): v for k, v in words.items()}, "log": log}
        try:
            restarted = before and int(self.board["up"]) < int(before["up"])
        except (KeyError, ValueError):
            return
        if restarted:
            self.homed = False
            self.stopped = "the main board restarted (%s)" % self.board.get("reset", "unknown reason")
            self.disarm(self.stopped)
            self.log("link", self.stopped)
        elif self.homed and self.board.get("homed") == "0":
            self.homed = False                # for example Stop on the start page
        for name, key in (("pump", "pump"), ("vacuum1", "vac1"), ("vacuum2", "vac2")):
            if key in self.board:
                self.actuators[name] = self.board[key] == "1"
        for nozzle, part in self.held.items():
            if part and self.board.get("vac%d" % nozzle) == "0":
                self.held[nozzle] = None
                self.log("error", "the vacuum went off, so nozzle %d dropped its part" % nozzle)
            elif part and self.board.get("turn") == "0" and not part.get("angle_lost"):
                part["measured"], part["angle_lost"] = None, True
                self.log("vision", "nozzle %d rested, so the angle of its part is no longer certain" % nozzle)

    def lend_screen(self, on):
        """Ask the main board for its touchscreen, or give it back. Moves nothing, so it needs no arming."""
        try:
            self.link.command("M850 S%d" % bool(on), timeout=90)
        except LinkError as error:
            raise MachineError("main board: %s" % error) from error

    def close(self):
        self._closing.set()
        self.link.close()

    def status(self):
        return {"readiness": self.readiness(), "simulated": self.link.simulated, "armed": self.armed, "homed": self.homed,
                "busy": self._depth > 0, "doing": self.doing, "stopped": self.stopped,
                "agent_allowed": self.agent_allowed, "last_look": self.last_look, "position": dict(self.position),
                "actuators": dict(self.actuators),
                "held": {str(n): dict(p) if p else None for n, p in self.held.items()},
                "board_fit": dict(self.board_fit), "rack": self.rack and self.rack.as_dict(),
                "shake": {"running": self.shaking, "text": self.shake_text},
                "connected": self.connected, "board": dict(self.board),
                "capabilities": sorted(self.caps), "camera": self.camera is not None}

    # -- low level
    def _send(self, line, timeout=60.0):
        self._require_armed()
        self._in_flight = True
        try:
            replies = self.link.command(line, timeout)
        except LinkError as error:
            self.homed = False
            self.log("error", "%s: %s" % (line, error))
            raise MachineError("main board: %s" % error) from error
        finally:
            self._in_flight = False
        self._require_armed()
        return replies

    def _go(self, feed, **axes):
        cfg = self.cfg
        finite(**axes)
        if not self.homed:
            raise MachineError("not homed")
        limits = {"X": (0, cfg.x_max), "Y": (0, cfg.y_max), "Z": (-cfg.z_max, cfg.z_max),
                  "I": (-180, 180), "J": (-180, 180)}
        for axis, value in axes.items():
            low, high = limits[axis]
            if not low <= value <= high:
                raise MachineError("%s=%.2f is outside %g to %g" % (axis, value, low, high))
        words = " ".join("%s%.4f" % item for item in axes.items())
        self._send("G0 %s F%.0f" % (words, feed))
        self.position.update(axes)

    def _level(self):
        if abs(self.position["Z"]) > 1e-6:
            self._plunge(0.0)
        self.touch = None

    def _touch_for(self, footprint):
        """(mm of slow travel before contact, mm/s there, seconds for the vacuum to grip or let go) for a part."""
        cfg = self.cfg
        return cfg.touchdown.get(str(footprint or "").upper()) or (cfg.slow_end_mm, cfg.feed_z / 60, cfg.grip_s)

    @operation
    def set_touchdown(self, footprint, slow_mm, speed, grip_s):
        """How one kind of part is touched, until the service restarts."""
        finite(slow_mm=slow_mm, speed=speed, grip_s=grip_s)
        name = str(footprint or "").upper()
        if name not in self.cfg.footprints:
            raise MachineError("unknown footprint %s" % footprint)
        if not (0.3 <= slow_mm <= 5 and 5 <= speed <= 100 and 0.01 <= grip_s <= 2):
            raise MachineError("touchdown takes 0.3 to 5 mm, 5 to 100 mm/s and 0.01 to 2 s")
        self.cfg.touchdown = {**self.cfg.touchdown, name: (float(slow_mm), float(speed), float(grip_s))}
        self.log("speed", "%s touches down at %g mm/s for the last %g mm, waits %g s" % (name, speed, slow_mm, grip_s))
        return {"footprint": name, "slow_mm": slow_mm, "speed": speed, "grip_s": grip_s}

    def _plunge(self, z):
        """Up or down to z: slowly within slow_end_mm of the lowest point, faster above it."""
        cfg, now = self.cfg, self.position["Z"]
        slow, contact, _ = self.touch or self._touch_for(None)
        contact *= 60
        fast = self.lowering["speed"] * 60
        if fast > contact and abs(z - now) > slow:
            low = z if abs(z) > abs(now) else now
            between = low - math.copysign(slow, low)
            down = low == z
            self._go(fast if down else contact, Z=between)
            self._go(contact if down else fast, Z=z)
        else:
            self._go(contact, Z=z)

    def _z_limits(self, speed, accel):
        """The height motor's limits. It turns a cam, so the board wants degrees: 2.7 per mm where it is steepest."""
        if "shaper" in self.caps:
            degrees = 133.2 * 360 / 12800
            self._send("M203 Z%.0f" % (max(speed, 94) * 60 * degrees))
            self._send("M204 Z%.0f" % (accel * degrees))

    def _travel(self, x, y, speed=100, **turn):
        self._level()
        way = abs(x - self.position["X"]), abs(y - self.position["Y"])
        length = math.hypot(*way)
        feed = min(top * length / w for top, w in zip((60 * self.motion["X"][0], 60 * self.motion["Y"][0]), way) if w > 1e-6) if length > 1e-3 else self.cfg.feed_turn
        self._go(feed * self._speed(speed), X=x, Y=y, **turn)

    def _nozzle_to(self, nozzle, x, y, speed=100, angle=None):
        ox, oy = self.cfg.nozzle_offsets[nozzle]
        turn = {} if angle is None else {self._turn_axis(nozzle): wrap(angle)}
        self._travel(x - ox, y - oy, speed, **turn)

    @staticmethod
    def _speed(percent):
        finite(speed=percent)
        if not 1 <= percent <= 100:
            raise MachineError("speed must be 1 to 100 percent")
        return percent / 100.0

    @staticmethod
    def _turn_axis(nozzle):
        return "I" if nozzle == 1 else "J"

    def _check_nozzle(self, nozzle):
        if nozzle not in (1, 2):
            raise MachineError("nozzle must be 1 or 2")

    def _lower(self, nozzle, height, footprint=None):
        depth = self.cfg.touch_depth - height
        self.touch = self._touch_for(footprint)
        self._plunge(-depth if nozzle == 1 else depth)

    def _switch(self, name, on):
        self._send("M800 %s%d" % (ACTUATORS[name], on))
        self.actuators[name] = bool(on)

    def _valve(self, nozzle, on, seconds):
        """Switch a nozzle's vacuum and give the part this long to grip or let go."""
        name = "vacuum%d" % nozzle
        if "valve" in self.caps:
            self._send("M800 %s%d Q%d" % (ACTUATORS[name], on, round(seconds * 1000)))
            self.actuators[name] = bool(on)
        else:                                  # older firmware always waits 0.25 s by itself
            self._switch(name, on)
            self._wait(max(0, seconds - .25))

    def _has_part(self, nozzle):
        for line in self._send("M105 N%d" % nozzle):
            match = re.match(r"ok [VW]:(\d)", line)
            if match:
                return match.group(1) == "1"
        raise MachineError("no reading from the vacuum sensor")

    def _taught(self, footprint):
        return self.cfg.up_looks.get(str(footprint or "").upper()) if isinstance(self.camera, StockUpCamera) else None

    def needs_vacuum(self, footprint):
        """Parts too big to lose quietly."""
        size = self.cfg.footprints.get(str(footprint or "").upper())
        return bool(size) and max(size) > self.cfg.big_part_mm

    def _check_still_held(self, nozzle, when):
        part = self.held[nozzle]
        if part["check_vacuum"] and not self._has_part(nozzle):
            self.held[nozzle] = None
            self._switch("vacuum%d" % nozzle, False)
            self.log("error", "nozzle %d lost its part %s" % (nozzle, when))
            raise PartLost("nozzle %d lost its part %s; find it before going on" % (nozzle, when))

    def _taken(self, slot, count):
        if self.on_stock:
            try:
                self.on_stock(slot, count, self.used[slot])
            except OSError as error:          # a full card must not stop a job
                self.log("error", "the parts count could not be saved: %s" % error)

    def _feeder(self, slot):
        if slot not in self.cfg.feeders:
            raise MachineError("no feeder %s in the config" % slot)
        self.slot_measured(slot)
        return self.cfg.feeders[slot]

    # -- operations
    @operation
    def home(self):
        if self.rack and self.rack.moving:
            with nozzle_errors():
                self.rack.require_known()
        self._limits({"X": [self.cfg.homing[0] / 60, 1500.0], "Y": [self.cfg.homing[1] / 60, 800.0]})
        self.edges, self.touch = {}, None
        if "guard" not in self.caps:          # older firmware refuses more
            self.motion = {**self.motion, "X": [min(self.motion["X"][0], 250.0), min(self.motion["X"][1], 1500.0)],
                           "Y": [min(self.motion["Y"][0], 250.0), min(self.motion["Y"][1], 800.0)], "I": [351.5, 1125.0], "J": [351.5, 1125.0]}
            top, most = (110.0, 800.0) if "shaper" in self.caps else (25.0, 300.0)      # not our firmware: as gentle as ever
            self.lowering = {"speed": min(self.lowering["speed"], top), "accel": min(self.lowering["accel"], most)}
        self._z_limits(94, 300)
        self.z_edge = None
        self.board_marks = None               # two homings differ by up to 0.08 mm
        at_back = "back" in self.caps         # the switch is there; older firmware goes to the front first
        self._send("G28 B1" if at_back else "G28", timeout=120)
        self.position = {**dict.fromkeys("XYZIJ", 0.0), "Y": self.cfg.y_max if at_back else 0.0}
        self.homed = True
        self._limits(self.motion)
        self._z_limits(**self.lowering)
        self._travel(*self.cfg.park)
        self.log("home", "homed, head parked at the back")
        return self.status()

    def _usual_motion(self):
        cfg = self.cfg
        return {"X": [cfg.fastest[0] / 60, cfg.accel[0]], "Y": [cfg.fastest[1] / 60, cfg.accel[1]], "I": list(cfg.turning), "J": list(cfg.turning)}

    def _limits(self, motion):
        if "shaper" not in self.caps:         # not our firmware: it has its own limits
            return
        self._send("M203 X%.0f Y%.0f" % (motion["X"][0] * 60, motion["Y"][0] * 60))
        usual = {"X": [0, 1500], "Y": [0, 800], "I": [351.5, 1125], "J": [351.5, 1125]}
        if self._tuned or any(motion[a][1] != usual[a][1] for a in motion) or any(motion.get(a, usual[a]) != usual[a] for a in "IJ"):
            self._tuned = True
            both = {**usual, **motion}
            self._send("M204 " + " ".join("%s%.0f" % (a, both[a][1]) for a in "XYIJ"))
            self._send("M203 " + " ".join("%s%.0f" % (a, both[a][0] * 60) for a in "IJ"))

    # -- finding the limits. Stop, arming and the ends of travel stay as they are.
    def _need_guard(self):
        if "guard" not in self.caps:
            raise MachineError("this needs newer main-board firmware, which stops when a home switch closes too early")

    @operation
    def set_motion(self, axis, speed, accel):
        """Top speed and acceleration of X or Y in mm, or of a nozzle's turning (I, J) in degrees, until the service restarts."""
        self._need_guard()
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
        self._need_guard()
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
        self._need_guard()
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
        top, most = (700, 16000) if "guard" in self.caps else (150, 1200)      # what the board takes
        if not (25 <= speed <= top and 300 <= accel <= most):
            raise MachineError("lowering takes 25 to %d mm/s and 300 to %d mm/s2" % (top, most))
        if "shaper" not in self.caps:
            raise MachineError("this needs our own main-board firmware")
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

    @operation
    def move(self, x, y, speed=100):
        """Point the down-looking camera at machine position x, y."""
        self._travel(x, y, speed)
        return dict(self.position)

    @operation
    def zoom(self, wide, lamp=True):
        """Close or wide view on the down-camera's own screen, which has nothing between, and its lamp on or off."""
        if "view" in self.caps:
            self._send("M824 W%d L%d" % (bool(wide), bool(lamp)))
            return {"view": "wide" if wide else "close", "lamp": bool(lamp)}
        if not lamp:
            raise MachineError("the main board's firmware can't switch the camera's lamp")
        if "shapes" not in self.caps:
            raise MachineError("the main board's firmware can't switch the camera's view")
        try:
            self.mark_camera.shapes(120, bool(wide))     # the search sets the view first, and the view stays
        except CameraError as error:
            raise MachineError("down-camera: %s" % error) from error
        return {"view": "wide" if wide else "close", "lamp": True}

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
        if what in ("pickup", "hole") and "shapes" in self.caps:
            try:                                     # close view and lamp on, for the camera's own screen
                self.zoom(False)
            except MachineError:
                self._require_armed()
        return dict(self.position)

    @operation
    def jog(self, axis, distance):
        """One small step by hand: x, y, down1, down2 in mm, or turn1, turn2 in degrees."""
        if axis not in JOG_LIMITS:
            raise MachineError("jog one of " + ", ".join(JOG_LIMITS))
        finite(distance=distance)
        if abs(distance) > JOG_LIMITS[axis]:
            raise MachineError("one step of %s is at most %g" % (axis, JOG_LIMITS[axis]))
        p, cfg, slow = self.position, self.cfg, self.unmeasured
        if slow and axis.startswith("down") and distance > 1:
            raise MachineError("Before setup is finished, lower a nozzle by 1 mm at most")
        if axis == "x":
            self._travel(p["X"] + distance, p["Y"])
        elif axis == "y":
            self._travel(p["X"], p["Y"] + distance)
        elif axis.startswith("down"):
            self._go(cfg.feed_z / (4 if slow else 2), Z=round(p["Z"] + (-distance if axis == "down1" else distance), 4))
        else:
            name = self._turn_axis(int(axis[-1]))
            self._go(cfg.feed_turn / (2 if slow else 1), **{name: wrap(p[name] + distance)})
            self._rest_rotation()
        return dict(p)

    @operation
    def actuate(self, name, on):
        if name not in ACTUATORS:
            raise MachineError("unknown actuator; use one of " + ", ".join(sorted(ACTUATORS)))
        self._switch(name, on)
        return dict(self.actuators)

    @operation
    def feed(self, slot, back=False):
        """Advance a tape feeder by one part with the needle, or move it one part back.

        Sprocket holes are always 4 mm apart. A tape with parts every 2 mm is pulled 2 mm, so its holes are then
        halfway: every second pull starts 2 mm further on, as NeoDen does. Longer steps end with a hole in place.

        Back is the same path the other way: the needle goes down where a pull ends and returns. The peeler stays off,
        so the cover film gets one part looser. It is for testing; jobs never do it.
        """
        f = self._feeder(slot)
        if f.kind != "tape":
            raise MachineError("feeder %d is a tray; it does not advance" % slot)
        self.needle_allowed(slot)
        nx, ny = self.cfg.needle_offset
        peel = "peel_left" if f.peel == "L" else "peel_right"
        x, y, pitch = f.hole[0] - nx, f.hole[1] - ny, self.pitch(slot) or abs(f.drag)
        if pitch != 2 and (pitch % 4 or not 4 <= pitch <= 24):
            raise MachineError("slot %d: can't feed parts that are %g mm apart" % (slot, pitch))
        if pitch != 2 and slot in self.shifted:
            raise MachineError("slot %d: a sprocket hole is 2 mm off; line the tape up and load it again" % slot)
        for pull in [pitch] if pitch <= 12 else [8] * int(pitch // 8) + [4] * int(pitch % 8 // 4):
            start = 2 if slot in self.shifted else 0
            if back:
                start = pull if start == 0 else 2      # a 2 mm tape: from 4 to 2 when its holes are in place, else from 2 to 0
                start += 2 if pull == 2 and slot not in self.shifted else 0
            self._pull(slot, None if back else peel, x + math.copysign(start, f.drag), y, math.copysign(pull, -f.drag if back else f.drag))
        self._taken(slot, -1 if back else 1)
        return {"feeder": slot}

    @operation
    def try_tape(self, slot, back=False):
        """Move a tape by one part, then bring the camera over the pickup point, for a person to see where the part is now."""
        self.feed(slot, back)
        self.log("feed", "slot %d moved one part %s by hand" % (slot, "back" if back else "forward"))
        return self.look_at_slot(slot)

    def _pull(self, slot, peel, x, y, pull):
        self._travel(x, y)
        self._send("M800 D1")
        try:
            if peel:
                self._switch(peel, True)
            self._go(self.cfg.feed_drag, X=x + pull + math.copysign(self.cfg.needle_extra, pull))
            if abs(pull) == 2:
                self.shifted ^= {slot}
                if self.on_shift:
                    self.on_shift()
        except BaseException:
            # After a stop these are refused, which is right: a person looks.
            if self.armed and self._stops == self._epoch:
                if peel:
                    self._switch(peel, False)
                self._send("M800 D0")
            raise
        if peel:
            self._switch(peel, False)
        self._lift(x + pull, math.copysign(self.cfg.needle_extra, pull))

    def _lift(self, x, extra):
        """Take the needle out after a pull.

        The pull ends with the needle pressed against the edge of the hole, and its spring can't lift it like that. So go
        back by what was pulled too far first, as NeoDen does. If it still sticks, try a little to each side.
        """
        for beside in (0, -1, 1, 0):
            self._go(self.cfg.feed_drag, X=x + beside * extra)
            self._require_armed()
            self._in_flight = True
            try:
                self.link.command("M800 D0", 60.0)
                break
            except LinkError as error:
                if "already cleared" in str(error):        # it came out during the move
                    break
                if "stuck down" not in str(error):
                    self.homed = False
                    self.log("error", "M800 D0: %s" % error)
                    raise MachineError("main board: %s" % error) from error
                self.log("feed", "the needle is stuck in the tape, trying a little to the side")
            finally:
                self._in_flight = False
        else:
            self.homed = False                             # so nothing drags the tape along
            raise MachineError("the needle is stuck down: disarm, lift it by hand, then arm and home")
        self._require_armed()

    @staticmethod
    def _pocket(f, slot, pocket):
        """A tray pocket's place in the row and its position. Pockets are numbered from 1, along X first."""
        if f.kind == "tape":
            raise MachineError("slot %d is a tape, it has no pockets" % slot)
        if type(pocket) is not int or not 1 <= pocket <= f.rows * f.columns:
            raise MachineError("slot %d has pockets 1 to %d" % (slot, f.rows * f.columns))
        index = pocket - 1
        return index, f.x + (index % f.columns) * f.pitch_x, f.y + (index // f.columns) * f.pitch_y

    @operation
    def pick(self, slot, nozzle, height=0.0, speed=100, check_vacuum=True, pocket=None, footprint=None):
        """Pick the next part, or the one in a numbered tray pocket. A pick by number is tried once and does not
        change which pocket a job takes next."""
        self._check_nozzle(nozzle)
        finite(height=height)
        if not 0 <= height <= 12:
            raise MachineError("height must be 0 to 12 mm")
        if self.held[nozzle]:
            raise MachineError("nozzle %d already holds a part" % nozzle)
        if self.rack and self.rack.check:
            raise NozzleError(self.rack.check)
        if self.rack and self.rack.confirmed and self.rack.fitted[nozzle] == "":
            raise NozzleError("head %d has no nozzle" % nozzle)
        if check_vacuum and self.actuators["vacuum%d" % nozzle] and self._has_part(nozzle):
            raise MachineError("something is already on nozzle %d: throw it away first" % nozzle)
        f = self._feeder(slot)
        if pocket is not None:
            self._pocket(f, slot, pocket)             # refuse a wrong number before anything moves
        attempts = 1 if pocket is not None else self.cfg.pick_attempts
        for attempt in range(1, attempts + 1):
            x, y, index = f.x, f.y, None
            if f.kind == "tape":
                self.feed(slot)
            else:
                if pocket is None and self.used[slot] >= f.rows * f.columns:
                    raise FeederEmpty("feeder %d is empty; refill it, then reload it" % slot)
                index, x, y = self._pocket(f, slot, self.used[slot] + 1 if pocket is None else pocket)
            if not self.actuators["pump"]:
                self._switch("pump", True)
            self._nozzle_to(nozzle, x, y, speed, angle=0.0)
            self._lower(nozzle, height, footprint)
            self._valve(nozzle, True, self.touch[2])
            self._level()
            if f.kind != "tape" and pocket is None:
                self.used[slot] += 1
                self._taken(slot, 1)
            if not check_vacuum or self._has_part(nozzle):
                self.held[nozzle] = {"feeder": slot, "feeder_angle": f.angle, "measured": None,
                                     "check_vacuum": check_vacuum, "big": False, "footprint": footprint,
                                     "tray": None if index is None else {"index": index, "x": x, "y": y, "height": height, "counted": pocket is None}}
                if pocket is not None:
                    self._taken(slot, 1)
                self.log("pick", "picked from feeder %d%s with nozzle %d" % (slot, "" if pocket is None else " pocket %d" % pocket, nozzle))
                return {"nozzle": nozzle, "feeder": slot, "attempts": attempt,
                        "vacuum_checked": check_vacuum}
            self._switch("vacuum%d" % nozzle, False)
            self.log("retry", "nothing picked from feeder %d (attempt %d)" % (slot, attempt))
        raise PickFailed("feeder %d: no part after %d attempts" % (slot, attempts))

    def inspect(self, nozzle, footprint=None, angle=0.0, identity=None):
        """Measure a held part, and remember what was seen for the screens."""
        size = self.cfg.footprints.get(str(footprint or "").upper())
        if self._taught(footprint):
            size = self._taught(footprint)["size"]
        look = {**(identity or {}), "samples": [], "nozzle": nozzle, "footprint": footprint, "angle": angle, "expected": size, "verdict": "looking"}
        try:
            seen = self._inspect(nozzle, footprint, angle, look)
        except VisionRejected as error:
            self.last_look = {**look, "verdict": "bad", "note": str(error)}
            raise
        except MachineError as error:
            if self.last_look is look:
                self.last_look = {**look, "verdict": "unsure", "note": str(error)}
            raise
        self.last_look = {**look, "verdict": "good", "x": seen["x"], "y": seen["y"], "size": seen.get("size"),
                          "turned": wrap(seen["angle"] - angle)}
        return seen

    @operation
    def _inspect(self, nozzle, footprint, angle, look):
        """Measure a held part over the up-looking camera.

        `angle` is the angle the part should end up at; it is turned there
        first so the remaining correction is small.
        """
        self._check_nozzle(nozzle)
        finite(angle=angle)
        part = self.held[nozzle]
        if not part:
            raise MachineError("nozzle %d holds nothing" % nozzle)
        self.last_look = look
        if isinstance(self.camera, StockUpCamera):
            self.camera.samples = look["samples"]
        if not self.camera:
            raise MachineError("no camera link yet")
        size = self.cfg.footprints.get(str(footprint or "").upper())
        part["measured"] = None               # an old answer must not outlive a failed look
        part["check_vacuum"] = part["check_vacuum"] or self.needs_vacuum(footprint)
        turn = wrap(angle - part["feeder_angle"])
        self._nozzle_to(nozzle, *self.cfg.up_camera, angle=turn)
        self._check_still_held(nozzle, "on the way to the camera")
        time.sleep(0 if self.link.simulated else self.cfg.settle_s)
        for _ in range(self.cfg.vision_attempts):
            self._require_armed()
            try:
                taught = self._taught(footprint)
                seen = self.camera.inspect(nozzle, size, angle, **({"taught": taught} if taught else {}))
                if not isinstance(self.camera, StockUpCamera):
                    look["samples"].append({"threshold": None, "size": seen.get("size"), "x": seen["x"], "y": seen["y"], "turn": wrap(seen["angle"] - angle)})
            except CameraError as error:
                raise MachineError("up-camera: %s" % error) from error
            except Rejected as error:
                look["size"] = error.size
                self._check_still_held(nozzle, "over the camera")
                raise VisionRejected("part on nozzle %d rejected: %s" % (nozzle, error)) from error
            error = wrap(seen["angle"] - angle)
            good = (seen["confidence"] >= self.cfg.min_confidence
                    and math.hypot(seen["x"], seen["y"]) <= self.cfg.max_correction_mm
                    and abs(error) <= self.cfg.max_correction_deg)
            if good:
                self._check_still_held(nozzle, "over the camera")
                # Offset from the nozzle axis, at the nozzle angle it was seen at.
                part["measured"] = {"x": seen["x"], "y": seen["y"], "angle": wrap(seen["angle"]),
                                    "nozzle_angle": turn, "confidence": seen["confidence"]}
                part.pop("angle_lost", None)
                if "size" in seen:
                    part["measured"].update(size=seen["size"], looks=seen["looks"])
                self.log("vision", "measured part on nozzle %d: x %.3f, y %.3f, off by %.2f deg"
                         % (nozzle, seen["x"], seen["y"], error))
                return dict(part["measured"])
        raise VisionRejected("part on nozzle %d rejected: x %.2f, y %.2f, off by %.1f deg, "
                             "confidence %.2f" % (nozzle, seen["x"], seen["y"], error,
                                                  seen["confidence"]))

    @operation
    def place(self, nozzle, x, y, rotation=0.0, height=0.0, speed=100):
        """Place a held part at board coordinates, corrected if inspected."""
        self._check_nozzle(nozzle)
        finite(x=x, y=y, rotation=rotation, height=height)
        cfg, part = self.cfg, self.held[nozzle]
        if not part:
            raise MachineError("nozzle %d holds nothing" % nozzle)
        if not (0 <= x <= cfg.board_size[0] and 0 <= y <= cfg.board_size[1]):
            raise MachineError("x, y is outside the board area")
        if not 0 <= height <= 12:
            raise MachineError("height must be 0 to 12 mm")
        if part.get("angle_lost"):
            raise MachineError("the nozzle motors rested, so the part may have turned: check it with the camera or throw it away")
        seen = part["measured"]
        mx, my, turn = self._spot(part, x, y, rotation)
        self._nozzle_to(nozzle, mx, my, speed, angle=turn)
        self._check_still_held(nozzle, "on the way to the board")
        self._lower(nozzle, height, part["footprint"])
        self._release(nozzle)
        self._level()
        self._rest_rotation()
        self.log("place", "placed at x %.2f, y %.2f, %g deg%s" % (x, y, rotation, "" if seen else
                                                      " (not inspected)"))
        return {"x": x, "y": y, "rotation": rotation, "corrected": bool(seen)}

    def _spot(self, part, x, y, rotation):
        """Where the nozzle has to be, and its angle, to put a held part at board coordinates."""
        dx = dy = 0.0
        lies = rotation + self.board_fit["turn"]
        turn, seen = wrap(lies - part["feeder_angle"]), part["measured"]
        if seen:
            turn = wrap(seen["nozzle_angle"] + lies - seen["angle"])
            dx, dy = rotate(seen["x"], seen["y"], turn - seen["nozzle_angle"])
        bx, by = on_board(self.board_fit, x, y)
        return self.cfg.board_origin[0] + bx - dx, self.cfg.board_origin[1] + by - dy, turn

    @operation
    def photo(self, nozzle, footprint, angle, x, y, speed=100, identity=None):
        """One up-camera photo, then straight on to the part's place on the board, judging the answer there.

        Never lowers anything. True: measured, ready to place. False: in doubt, so `inspect` has to look again.
        None: no photo taken, because this part, camera or firmware can't do it yet.
        """
        self._check_nozzle(nozzle)
        finite(angle=angle, x=x, y=y)
        part, camera, cfg = self.held[nozzle], self.camera, self.cfg
        if not part:
            raise MachineError("nozzle %d holds nothing" % nozzle)
        size, taught = cfg.footprints.get(str(footprint or "").upper()), self._taught(footprint)
        if not (cfg.photo_then_go and "ask" in self.caps and isinstance(camera, StockUpCamera) and camera.stay_lit and camera.warm
                and size and 0 <= x <= cfg.board_size[0] and 0 <= y <= cfg.board_size[1]):
            return None
        part["measured"] = None
        part["check_vacuum"] = part["check_vacuum"] or self.needs_vacuum(footprint)
        turn = wrap(angle - part["feeder_angle"])
        look = {**(identity or {}), "samples": [], "nozzle": nozzle, "footprint": footprint, "angle": angle,
                "expected": taught["size"] if taught else size, "verdict": "looking"}
        self._nozzle_to(nozzle, *cfg.up_camera, angle=turn)
        self._check_still_held(nozzle, "on the way to the camera")
        self._wait(cfg.settle_s)
        self.last_look, camera.samples = look, look["samples"]
        try:
            camera.ask(size, taught)
            mx, my, there = self._spot(part, x, y, angle)
            self._nozzle_to(nozzle, mx, my, speed, angle=there)
            seen = camera.answer(size, angle, taught)
        except CameraError as error:
            raise MachineError("up-camera: %s" % error) from error
        if not isinstance(seen, str):
            off, error = math.hypot(seen["x"], seen["y"]), wrap(seen["angle"] - angle)
            if off > cfg.max_correction_mm or abs(error) > cfg.max_correction_deg:
                seen = "%.2f mm and %.1f deg off" % (off, error)
        if isinstance(seen, str):
            self.last_look = {**look, "verdict": "unsure", "note": seen}
            self.log("vision", "one photo of the part on nozzle %d wasn't enough: %s. Going back to look again" % (nozzle, seen))
            return False
        self._check_still_held(nozzle, "on the way to the board")
        part["measured"] = {"x": seen["x"], "y": seen["y"], "angle": wrap(seen["angle"]), "nozzle_angle": turn,
                            "confidence": 1.0, "size": seen["size"], "looks": seen["looks"]}
        part.pop("angle_lost", None)
        self.last_look = {**look, "verdict": "good", "x": seen["x"], "y": seen["y"], "size": seen["size"], "turned": error}
        self.log("vision", "measured part on nozzle %d on the way: x %.3f, y %.3f, off by %.2f deg" % (nozzle, seen["x"], seen["y"], error))
        return True

    def _release(self, nozzle):
        # Keep the nozzle angle powered while the part lets go.
        self._send("M800 E1")
        self._valve(nozzle, False, self._touch_for((self.held[nozzle] or {}).get("footprint"))[2])
        self.held[nozzle] = None

    def _wait(self, seconds):
        time.sleep(0 if self.link.simulated else seconds)

    def _clings(self, nozzle):
        """Is a part still there with the valve closed? Only suction can tell, so it is opened for a moment."""
        try:
            self._switch("vacuum%d" % nozzle, True)
            self._wait(0.5)
            return self._has_part(nozzle)
        finally:
            self._switch("vacuum%d" % nozzle, False)
            self._wait(self.cfg.grip_s)

    def _rest_rotation(self):
        """Let the rotation drivers cool; left powered they overheat the head."""
        if not any(self.held.values()):
            self._send("M800 E0")

    @operation
    def clear_nozzles(self, big=()):
        """Once after this service starts: empty nozzles that still hold a part from before.

        `big` are the nozzles whose part would be costly. A person has to take those off.
        """
        if self._nozzles_checked:
            return
        for n in (1, 2):
            if self.held[n]:
                continue
            if self._has_part(n):
                if n in big:
                    raise MachineError("nozzle %d still holds a big part from before the restart: take it off by hand" % n)
                self.discard(n)
            else:
                self._switch("vacuum%d" % n, False)
        self._nozzles_checked = True

    @operation
    def discard(self, nozzle):
        self._check_nozzle(nozzle)
        part, pump = self.held[nozzle], self.actuators["pump"]
        self._nozzle_to(nozzle, *self.cfg.waste)
        if not pump:
            self._switch("pump", True)
            self._wait(1.0)
        self._release(nozzle)
        self.held[nozzle] = part          # until it is known to be gone
        depth = min(self.cfg.shake_mm, 0.75 * self.cfg.touch_depth)
        for _ in range(self.cfg.shakes):
            self._go(self.cfg.feed_z, Z=-depth if nozzle == 1 else depth)
            self._level()
            if not self._clings(nozzle):
                break
        else:
            raise MachineError("the part won't come off nozzle %d: disarm and take it off by hand" % nozzle)
        self.held[nozzle] = None
        if not pump:
            self._switch("pump", False)
        self._rest_rotation()
        self.log("discard", "nozzle %d emptied over the waste box" % nozzle)
        return {"nozzle": nozzle}

    @operation
    def put_back(self, nozzle, pocket=None):
        """Return a held part to the tray pocket it came from, or to another one that a person knows is empty.

        The YY1 cannot see whether a pocket is empty.
        """
        self._check_nozzle(nozzle)
        part = self.held[nozzle]
        if not part:
            raise MachineError("nozzle %d holds nothing" % nozzle)
        tray, slot = part["tray"], part["feeder"]
        if not tray:
            raise MachineError("this part came from a tape, so it can't go back")
        index, x, y = tray["index"], tray["x"], tray["y"]
        if pocket is not None:
            index, x, y = self._pocket(self._feeder(slot), slot, pocket)
        self._nozzle_to(nozzle, x, y, angle=0.0)
        self._check_still_held(nozzle, "on the way back to the tray")
        self._lower(nozzle, tray["height"], part["footprint"])
        self._release(nozzle)
        self._level()
        self._rest_rotation()
        if tray["counted"] and index == tray["index"] and self.used[slot] == index + 1:
            self.used[slot] -= 1                      # nothing was taken since, so it is the next part again
        self._taken(slot, -1)
        self.log("tray", "nozzle %d put its part in feeder %d pocket %d" % (nozzle, slot, index + 1))
        return {"nozzle": nozzle, "feeder": slot, "pocket": index + 1}

    # -- nozzle holder
    def _need_rack(self):
        if not self.rack:
            raise MachineError("no automatic nozzle change: the holder is not measured, or the firmware is too old")
        return self.rack

    def confirm_nozzles(self, fitted, places):
        """What a person saw on both heads and in the holder. Callers must keep agents out."""
        self.manual_allowed()
        rack = self._need_rack()
        with self._lock:
            self.manual_allowed()
            if any(self.held.values()):
                raise MachineError("a part is still held")
            unfinished = rack.moving
            with nozzle_errors():
                Rack(rack.types).confirm(fitted, places)          # a wrong list must change nothing
                if unfinished:
                    self.homed = False
                    try:
                        self.link.command("M832")
                    except LinkError as error:
                        raise MachineError("main board: %s" % error) from error
                rack.confirm(fitted, places)
        self.log("nozzle", "nozzles confirmed by a person")

    def nozzle_checked(self):
        """A person looked, and the last change went well."""
        self.manual_allowed()
        rack = self._need_rack()
        if rack.check:
            rack.checked()
            self.log("nozzle", "nozzle change checked by a person")

    def free_head(self):
        """Motors off, so that a person can lift a nozzle out of the holder."""
        self.manual_allowed()
        rack = self._need_rack()
        if not rack.moving or self.armed:
            raise MachineError("only after a nozzle change was stopped")
        with self._lock:
            self.homed = False
            try:
                self.link.command("M18")
            except LinkError as error:
                raise MachineError("main board: %s" % error) from error
        self.log("nozzle", "motors off to free the nozzle")

    def _at_holder(self, head):
        ox, oy = self.cfg.nozzle_offsets[head]
        return self.cfg.holder[0] - ox, self.cfg.holder[1] - oy

    def _holder_ready(self, head, places):
        """Every reason to refuse, before anything moves."""
        if not self.homed:
            raise MachineError("not homed")
        if any(self.held.values()):
            raise NozzleError("a part is still held")
        if self.actuators["vacuum1"] or self.actuators["vacuum2"]:
            raise NozzleError("switch the vacuum off first")
        x, y = self._at_holder(head)
        for place in places:
            for points in HOLDER_X.values():
                if not (0 <= x + points[place] <= self.cfg.x_max and 0 <= y <= self.cfg.y_max):
                    raise NozzleError("head %d cannot reach place %d" % (head, place))
        self._level()
        self._send("M800 E0")
        self._send("M830 X%.4f Y%.4f U%.4f V%.4f" % (*self._at_holder(1), *self._at_holder(2)))

    def _swap(self, head, place, leave, depth=28.0):
        self._send("M831 H%d S%d D%d F%.0f Z%.1f" % (head, place, leave, self.cfg.holder_feed, depth))
        x, y = self._at_holder(head)
        self.position.update(X=x + HOLDER_X[not leave][place], Y=y, Z=0.0)

    @operation
    def change_nozzle(self, nozzle, name, leave_in=None):
        """Put away what is on a head and fetch `name` from the holder. An empty name only puts away."""
        self._check_nozzle(nozzle)
        rack = self._need_rack()
        with nozzle_errors():
            rack.require_known()
            if rack.fitted[nozzle] == name:
                return rack.as_dict()
            fetch = rack.where(name) if name else None
            leave = rack.free_place(leave_in) if rack.fitted[nozzle] else None
        self._holder_ready(nozzle, [p for p in (leave, fetch) if p])
        if leave:
            rack.begin("Stopped while head %d was leaving %s in place %d" % (nozzle, rack.fitted[nozzle], leave))
            self._swap(nozzle, leave, True)
            self.log("nozzle", "head %d left %s in place %d" % (nozzle, rack.fitted[nozzle], leave))
            rack.left(nozzle, leave)
        if fetch:
            rack.begin("Stopped while head %d was fetching %s from place %d" % (nozzle, name, fetch))
            self._swap(nozzle, fetch, False)
            ask = "Check that head %d now has %s" % (nozzle, name) if self.cfg.nozzle_check == "ask" else ""
            rack.fetched(nozzle, fetch, ask)
            self.log("nozzle", "head %d fetched %s from place %d" % (nozzle, name, fetch))
        return rack.as_dict()

    @operation
    def rehearse_change(self, nozzle, place, depth=0.0):
        """Go through both halves at one place with no nozzles anywhere, `depth` mm down at most."""
        self._check_nozzle(nozzle)
        rack = self._need_rack()
        finite(depth=depth)
        if place not in HOLDER_X[True] or not 0 <= depth <= 28:
            raise MachineError("place must be 1 to 3 and depth 0 to 28 mm")
        with nozzle_errors():
            rack.require_known()
        if any((*rack.fitted.values(), *rack.places.values())):
            raise NozzleError("rehearse with no nozzle on either head and an empty holder")
        self._holder_ready(nozzle, [place])
        rack.begin("Stopped during a rehearsal at place %d" % place)
        self._swap(nozzle, place, True, depth)
        self._swap(nozzle, place, False, depth)
        rack.begin("")
        self.log("nozzle", "rehearsed place %d with head %d, %g mm deep" % (place, nozzle, depth))
        return dict(self.position)

    # -- movement calibration
    @property
    def shaking(self):
        return self._shaker is not None

    def refuse_while_shaking(self):
        if self.shaking and threading.current_thread() is not self._shaker:
            raise MachineError("the movement calibration is running")

    def start_shake(self):
        """Strokes in several directions for a person to film. Returns at once. Use JobRunner.shake, which also looks at the jobs."""
        self.manual_allowed()
        self.refuse_while_shaking()
        if not self._lock.acquire(timeout=1):
            raise MachineError("the machine is busy")
        try:
            self.refuse_while_shaking()
            if not self.armed:
                raise NotArmed("not armed: a person must arm it")
            if any(self.held.values()):
                raise MachineError("a part is still held")
            self._shake_end, self.shake_text = False, "Homing first"
            self._shaker = threading.Thread(target=self._shake_thread, args=(self._stops,), daemon=True)
            self._shaker.start()
        finally:
            self._lock.release()

    def end_shake(self):
        """End the test after the stroke that is under way. The machine stays armed."""
        self._shake_end = True

    def _shake_thread(self, stops):
        text = "Ended early. Home the machine before the next job."
        try:
            if stops == self._stops and self._shake():
                text = "Finished. Home the machine before the next job."
        except MachineError as error:
            self.log("shake", "movement calibration ended: %s" % error)
            if self.armed:
                text = "Ended: %s" % error
        except Exception as error:
            self.log("error", "movement calibration: %r" % error)
        finally:
            self.homed = False                # hard strokes can lose steps
            self.shake_text = text
            self._shaker = None

    def _shake_wait(self, seconds):
        """True once the time is up, False if a person ended the test."""
        end = time.monotonic() + seconds
        while not self._shake_end and time.monotonic() < end:
            self._require_armed()
            time.sleep(min(.05, max(0, end - time.monotonic())))
        return not self._shake_end

    @operation
    def _shake(self):
        self.home()
        if "shaper" in self.caps:
            self._send("M593 X0 Y0")          # the shaking itself is what we want to see
        for left in range(shake.COUNTDOWN, 0, -1):
            self.shake_text = "Start filming. The strokes begin in %d" % left
            if not self._shake_wait(1):
                return False
        self.log("shake", "movement calibration started")
        for what, target, feed, n in shake.strokes():
            self.shake_text = "Direction %d of %d. Keep filming." % (n, len(shake.ANGLES))
            if what == "buzz":
                self._send("M800 S1 Q150")
            else:
                self._go(feed, **target)
            if not self._shake_wait(shake.PAUSE):
                return False
        self.log("shake", "movement calibration finished")
        return True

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
        if not self.mark_camera:
            raise MachineError("this main-board firmware cannot read the down-camera")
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
        if not self.mark_camera:
            raise MachineError("this main-board firmware cannot read the down-camera")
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
        if "shapes" not in self.caps:
            raise MachineError("this main-board firmware cannot look for shapes")
        if not lamp and "view" not in self.caps:
            raise MachineError("the main board's firmware can't switch the camera's lamp")
        if not 1 <= threshold <= 255:
            raise MachineError("the threshold must be 1 to 255")
        self._travel(x, y)
        time.sleep(0 if self.link.simulated else self.cfg.settle_s)
        try:
            seen = self.mark_camera.shapes(int(threshold), bool(wide), bool(lamp))
        except CameraError as error:
            raise MachineError("down-camera: %s" % error) from error
        return {"shapes": [{**s, "x": round(x + s["x"], 3), "y": round(y + s["y"], 3)} for s in seen]}

    def keep_up_light(self, on):
        """Leave the up-camera's light on between checks, or switch it off now."""
        if isinstance(self.camera, StockUpCamera):
            self.camera.stay_lit = bool(on)
            self.camera.rest()

    @operation
    def look_up(self, nozzle, thresholds=(60, 105, 140, 200), wide=True, turn=0.0, off_x=0.0, off_y=0.0, pause=None):
        """What the up-camera reports under a raised nozzle, part or no part, one answer per threshold.
        It judges nothing, so it can never let a part through: inspect does that."""
        self._check_nozzle(nozzle)
        finite(turn=turn, off_x=off_x, off_y=off_y, pause=pause or 0)
        if not 0 <= (pause or 0) <= 3:
            raise MachineError("the pause must be 0 to 3 s")
        if not isinstance(self.camera, StockUpCamera):
            raise MachineError("no up-camera link")
        if not 1 <= len(thresholds) <= 20 or not all(1 <= t <= 255 for t in thresholds):
            raise MachineError("give 1 to 20 thresholds, each 1 to 255")
        if max(abs(off_x), abs(off_y)) > 5:
            raise MachineError("look at most 5 mm off the middle")
        x, y = self.cfg.up_camera
        self._nozzle_to(nozzle, x + off_x, y + off_y, angle=turn)
        time.sleep(0 if self.link.simulated else self.cfg.settle_s)
        looks = []
        try:
            for threshold in thresholds:
                self._require_armed()
                seen = self.camera.look(int(threshold), bool(wide), pause)
                looks.append({"threshold": int(threshold), **({"nothing": seen} if isinstance(seen, str) else
                              {"x": round(seen["x"], 3), "y": round(seen["y"], 3), "turn": round(seen["turn"], 2),
                               "size": [round(v, 2) for v in seen["size"]]})})
        except CameraError as error:
            raise MachineError("up-camera: %s" % error) from error
        finally:
            self.camera.rest()
        return {"nozzle": nozzle, "wide": bool(wide), "vacuum": self._has_part(nozzle), "looks": looks}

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

    def reload_feeder(self, slot):
        self.manual_allowed()
        self._feeder(slot)
        with self._lock:
            self.used[slot] = 0
            self._taken(slot, 0)
        self.log("feeder", "feeder %d marked full" % slot)
        return {"feeder": slot}

    def image(self, which):
        if which not in ("up", "down"):
            raise MachineError("camera must be up or down")
        if not self.camera:
            raise MachineError("no camera link yet")
        return self._camera_call(self.camera.image, which)

    @staticmethod
    def _camera_call(method, *args):
        try:
            return method(*args)
        except CameraError as error:
            raise MachineError(str(error)) from error
