"""Movement calibration: strokes to film, from which the frame's vibration can be measured."""
import threading
import time

from . import shake
from .core import MachineError, NotArmed, operation


class Calibration:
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
        self._send("M593 X0 Y0")              # the shaking itself is what we want to see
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
