"""The nozzle holder: leaving and fetching nozzles. See docs/NOZZLE_CHANGE.md."""
from .core import finite, MachineError, nozzle_errors, NozzleError, operation
from .link import LinkError
from .rack import Rack

HOLDER_X = {True: {1: 0.0, 2: 0.0, 3: 47.5}, False: {1: -15.0, 2: 15.0, 3: 32.5}}      # open point, place; from the gap


class Holder:
    def _need_rack(self):
        if not self.rack:
            raise MachineError("no automatic nozzle change: the holder is not measured")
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
