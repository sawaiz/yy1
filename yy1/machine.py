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
import hmac
import math
import secrets
import threading
import time

from . import shake
from .core import ACTUATORS, finite, MachineError, NotArmed, nozzle_errors, operation
from .board import Board
from .calibration import Calibration
from .feeding import Feeding
from .holder import Holder
from .limits import Limits
from .link import FEATURES, HEARTBEAT, LinkError, STOP
from .marks import StockDownCamera
from .parts import Parts
from .rack import Rack
from .setup import RELEASE
from .sim import wrap
from .upcam import CameraError, StockUpCamera

SQUARE = {"x": 0.0, "y": 0.0, "turn": 0.0, "marks": 0, "error": 0.0}
HEALTH_S = 5.0                   # how often to ask the main board how it is
JOG_LIMITS = {"x": 10, "y": 10, "down1": 5, "down2": 5, "turn1": 90, "turn2": 90}


class Machine(Parts, Feeding, Board, Holder, Limits, Calibration):
    def __init__(self, cfg, link, camera=None, show_code=None, rack_file=None, setup=None):
        self.setup = setup
        self.job_owner = None
        self.screen_version = RELEASE if link.simulated else None
        if not link.simulated and not cfg.calibrated and setup is None:
            raise MachineError("a real machine needs calibrated geometry from touchscreen setup")
        self.cfg, self.link, self.camera = cfg, link, camera
        self._check_firmware()
        if camera is None:
            self.camera = StockUpCamera(self._send, cfg, lambda: 0 if self.link.simulated else cfg.up_rest_s)
        self.mark_camera = camera if hasattr(camera, "find_mark") else StockDownCamera(self._send, cfg)
        self.rack = Rack(cfg.nozzle_types, rack_file) if cfg.holder else None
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
        self.on_log = None                    # told every event, for the log on the card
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
        event = {"id": self._event_id, "time": time.time(), "kind": kind, "message": message}
        self.events.append(event)
        if self.on_log:
            self.on_log(event)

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
        return {"stopped": not self._in_flight}

    def _check_firmware(self):
        """The service and the main board's firmware are installed together. Anything else is refused, not adapted to."""
        self.caps = set(self.link.capabilities())
        missing = FEATURES - self.caps
        if missing:
            raise MachineError("the main board's firmware doesn't match this service (missing: %s). Install both again" % ", ".join(sorted(missing)))

    def _heart(self):
        """Nothing else may run here: a second without a beat pauses the machine."""
        while not self._closing.wait(0.25):
            try:
                if not self.link.lost:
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
            elif now > look:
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
            self._check_firmware()
        except LinkError:
            return
        except MachineError as error:
            if self.stopped != str(error):
                self.stopped = str(error)
                self.log("error", self.stopped)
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

    def _switch(self, name, on):
        self._send("M800 %s%d" % (ACTUATORS[name], on))
        self.actuators[name] = bool(on)

    # -- operations
    @operation
    def home(self):
        if self.rack and self.rack.moving:
            with nozzle_errors():
                self.rack.require_known()
        self._limits({"X": [self.cfg.homing[0] / 60, 1500.0], "Y": [self.cfg.homing[1] / 60, 800.0]})
        self.edges, self.touch = {}, None
        self._z_limits(94, 300)
        self.z_edge = None
        self.board_marks = None               # two homings differ by up to 0.08 mm
        self._send("G28 B1", timeout=120)     # to the back, where the switch is
        self.position = {**dict.fromkeys("XYZIJ", 0.0), "Y": self.cfg.y_max}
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
        self._send("M203 X%.0f Y%.0f" % (motion["X"][0] * 60, motion["Y"][0] * 60))
        usual = {"X": [0, 1500], "Y": [0, 800], "I": [351.5, 1125], "J": [351.5, 1125]}
        if self._tuned or any(motion[a][1] != usual[a][1] for a in motion) or any(motion.get(a, usual[a]) != usual[a] for a in "IJ"):
            self._tuned = True
            both = {**usual, **motion}
            self._send("M204 " + " ".join("%s%.0f" % (a, both[a][1]) for a in "XYIJ"))
            self._send("M203 " + " ".join("%s%.0f" % (a, both[a][0] * 60) for a in "IJ"))

    @operation
    def move(self, x, y, speed=100):
        """Point the down-looking camera at machine position x, y."""
        self._travel(x, y, speed)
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
