"""One part from its feeder to the board: gripping, checking with the up-camera, placing, and getting rid of it."""
import math
import re
import time

from .core import ACTUATORS, FeederEmpty, finite, MachineError, NozzleError, operation, PartLost, PickFailed, VisionRejected
from .marks import on_board
from .sim import rotate, wrap
from .upcam import CameraError, Rejected, StockUpCamera


class Parts:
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

    def _lower(self, nozzle, height, footprint=None):
        depth = self.cfg.touch_depth - height
        self.touch = self._touch_for(footprint)
        self._plunge(-depth if nozzle == 1 else depth)

    def _valve(self, nozzle, on, seconds):
        """Switch a nozzle's vacuum and give the part this long to grip or let go."""
        name = "vacuum%d" % nozzle
        self._send("M800 %s%d Q%d" % (ACTUATORS[name], on, round(seconds * 1000)))
        self.actuators[name] = bool(on)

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

    def _check_nozzle(self, nozzle):
        if nozzle not in (1, 2):
            raise MachineError("nozzle must be 1 or 2")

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
    def pick(self, slot, nozzle, height=0.0, speed=100, check_vacuum=True, pocket=None, footprint=None, sense=False):
        """Pick the next part, or the one in a numbered tray pocket. A pick by number is tried once and does not
        change which pocket a job takes next. `sense` reports what the vacuum sensor says at that moment, without acting on it."""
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
            felt = self._has_part(nozzle) if check_vacuum or sense else None
            if not check_vacuum or felt:
                self.held[nozzle] = {"feeder": slot, "feeder_angle": f.angle, "measured": None,
                                     "check_vacuum": check_vacuum, "big": False, "footprint": footprint,
                                     "tray": None if index is None else {"index": index, "x": x, "y": y, "height": height, "counted": pocket is None}}
                if pocket is not None:
                    self._taken(slot, 1)
                self.log("pick", "picked from feeder %d%s with nozzle %d" % (slot, "" if pocket is None else " pocket %d" % pocket, nozzle))
                return {"nozzle": nozzle, "feeder": slot, "attempts": attempt,
                        "vacuum_checked": check_vacuum, "vacuum": felt}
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
    def photo(self, nozzle, footprint, angle, x, y, speed=100, identity=None, stand_s=None):
        """One up-camera photo, then straight on to the part's place on the board, judging the answer there.

        Never lowers anything. True: measured, ready to place. False: in doubt, so `inspect` has to look again.
        None: no photo taken, because this part or camera can't do it yet.
        `stand_s` tries another time to stand still after asking, for this photo only.
        """
        self._check_nozzle(nozzle)
        finite(angle=angle, x=x, y=y, stand_s=stand_s or 0)
        if not 0 <= (stand_s or 0) <= 0.5:
            raise MachineError("stand still for 0 to 0.5 s")
        part, camera, cfg = self.held[nozzle], self.camera, self.cfg
        if not part:
            raise MachineError("nozzle %d holds nothing" % nozzle)
        size, taught = cfg.footprints.get(str(footprint or "").upper()), self._taught(footprint)
        if not (cfg.photo_then_go and isinstance(camera, StockUpCamera) and camera.stay_lit and camera.warm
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
            camera.ask(size, taught, stand_s)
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
