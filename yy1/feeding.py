"""Tape feeders: moving a tape with the needle while the peeler pulls its cover film."""
import math

from .core import ACTUATORS, MachineError, operation
from .link import LinkError


class Feeding:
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
            if peel:                              # its arm takes up the film's slack before the pull
                self._send("M800 %s1 Q%d" % (ACTUATORS[peel], round(self.cfg.peel_s * 1000)))
                self.actuators[peel] = True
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

    def reload_feeder(self, slot):
        self.manual_allowed()
        self._feeder(slot)
        with self._lock:
            self.used[slot] = 0
            self._taken(slot, 0)
        self.log("feeder", "feeder %d marked full" % slot)
        return {"feeder": slot}

    def _taken(self, slot, count):
        if self.on_stock:
            self.on_stock(slot, count, self.used[slot])

    def _feeder(self, slot):
        if slot not in self.cfg.feeders:
            raise MachineError("no feeder %s in the config" % slot)
        self.slot_measured(slot)
        return self.cfg.feeders[slot]
