"""Which nozzle is on each head and in each place of the holder.

The YY1 cannot tell. This is what a person confirmed, updated by every change
the machine finishes, and saved so that a power cut in the middle of a change
is not forgotten.
"""
import json
import os
import threading
from pathlib import Path

HEADS, PLACES = (1, 2), (1, 2, 3)


class NozzleProblem(Exception):
    """The change cannot be done safely; the message says why."""


class Rack:
    def __init__(self, types, path=None):
        self.types, self.path = tuple(types), Path(path) if path else None
        self._lock = threading.RLock()
        self.fitted = dict.fromkeys(HEADS)    # nozzle name, "" for none, None for unknown
        self.places = dict.fromkeys(PLACES)
        self.confirmed = False                # by a person, since the service started
        self.check = ""                       # what a person still has to look at after a change
        self.moving = ""                      # a change that began and did not finish
        self._load()

    def _load(self):
        if not self.path or not self.path.exists():
            return
        try:
            saved = json.loads(self.path.read_text())
            fitted = {n: self._known(saved["fitted"][str(n)]) for n in HEADS}
            places = {n: self._known(saved["places"][str(n)]) for n in PLACES}
            self.check, self.moving = str(saved["check"]), str(saved["moving"])
            self.fitted, self.places = fitted, places
        except (ValueError, KeyError, TypeError, AttributeError):
            self.moving = "The saved nozzle list could not be read"

    def _known(self, name):
        return name if name == "" or name in self.types else None

    def _save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fresh = self.path.with_suffix(".new")
        with open(fresh, "w") as handle:
            json.dump({"fitted": self.fitted, "places": self.places, "check": self.check, "moving": self.moving}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(fresh, self.path)

    def as_dict(self):
        with self._lock:
            return {"fitted": {str(n): v for n, v in self.fitted.items()}, "places": {str(n): v for n, v in self.places.items()},
                    "confirmed": self.confirmed, "check": self.check, "moving": self.moving, "types": list(self.types)}

    # -- a person
    def confirm(self, fitted, places):
        for what, given, wanted in (("nozzle", fitted, HEADS), ("place", places, PLACES)):
            if set(given) != set(wanted):
                raise NozzleProblem("say what is on both heads and in all three places")
            for n, name in given.items():
                if name != "" and name not in self.types:
                    raise NozzleProblem("%s %d: unknown nozzle %r" % (what, n, name))
        with self._lock:
            self.fitted, self.places = dict(fitted), dict(places)
            self.confirmed, self.check, self.moving = True, "", ""
            self._save()

    def checked(self):
        with self._lock:
            self.check = ""
            self._save()

    # -- the machine
    def require_known(self):
        if self.moving:
            raise NozzleProblem("%s. Free the nozzle by hand, bring both nozzles level, then confirm the nozzles on the web page" % self.moving)
        if not self.confirmed:
            raise NozzleProblem("Confirm which nozzle is where on the web page first")
        if self.check:
            raise NozzleProblem(self.check)

    def free_place(self, wish=None):
        if wish is not None:
            if wish not in PLACES:
                raise NozzleProblem("the holder has places 1 to 3")
            if self.places[wish] != "":
                raise NozzleProblem("place %d already holds %s" % (wish, self.places[wish]))
            return wish
        for n, name in self.places.items():
            if name == "":
                return n
        raise NozzleProblem("no place in the holder is free")

    def where(self, name):
        for n, there in self.places.items():
            if there == name:
                return n
        raise NozzleProblem("%s is not in the holder" % name)

    def begin(self, what):
        with self._lock:
            self.moving = what
            self._save()

    def left(self, head, place):
        with self._lock:
            self.places[place], self.fitted[head], self.moving = self.fitted[head], "", ""
            self._save()

    def fetched(self, head, place, check):
        with self._lock:
            self.fitted[head], self.places[place], self.moving = self.places[place], "", ""
            self.check = check
            self._save()
