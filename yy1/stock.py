"""The parts someone owns, in the machine or on the shelf, so a page or an agent can ask what there is.

A count is everything owned, in the machine and on the shelf: what a person entered, less what the machine took. Nothing is weighed or seen.
"""
import csv
import io
import re
import threading
from pathlib import Path

from .core import MachineError
from .store import LateFile, read_json
from .tapes import kind_of

COLUMNS = {"id": ("lcsc #", "lcsc part number", "lcsc", "lcsc#", "id", "sku"), "maker": ("manufacturer", "maker", "brand"),
           "mpn": ("mpn", "manufacture part number", "manufacturer part number", "mfr. part #", "part"),
           "description": ("description",), "footprint": ("package", "footprint"), "qty": ("qty", "order qty.", "quantity", "order qty")}
PACKAGE = re.compile(r"(?<![A-Z0-9])(0201|0402|0603|0805|1206|1210)(?![0-9])|\b((?:UFQFPN|LQFP|TSSOP|SOIC|SOP|QFN|LGA|SMD|SOT)-?\d+[A-Z]?)\b", re.I)
SCALE = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "": 1, "r": 1, "k": 1e3, "K": 1e3, "M": 1e6}


class StockError(MachineError):
    pass


def package_of(*texts):
    found = next((m for m in (PACKAGE.search(t or "") for t in texts) if m), None)
    return (found[1] or found[2]).upper() if found else ""


def value_of(text, kind):
    """10k, 10 kΩ, 4k7, 100nF and 0.1 µF as a number, or None."""
    text = str(text or "").replace("Ω", " ohm")
    if kind == "resistor":
        m = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([kKMRr]?)(\d*)(?=\s*(?:ohm|\b))", text)
    else:
        m = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([pnuµμ])(\d*)F?\b", text)
    if not m:
        return None
    return float(m[1] + ("." + m[3] if m[3] else "")) * SCALE["r" if m[2] == "R" else m[2]]


def read_order(text):
    """Rows from an LCSC order, copied from the page or exported as CSV."""
    text = text.strip("\ufeff\r\n ")
    if not text:
        raise StockError("nothing to read")
    first = text.splitlines()[0]
    rows = list(csv.reader(io.StringIO(text), delimiter="\t" if "\t" in first else ","))
    out, at = [], {}
    for row in rows:
        cells = [c.strip() for c in row]
        names = [c.lower() for c in cells]
        here = {k: next((names.index(n) for n in given if n in names), None) for k, given in COLUMNS.items()}
        if here["id"] is not None and here["qty"] is not None:          # a heading, perhaps not the first
            at = here
            continue
        if not any(cells):
            continue
        if not at:
            raise StockError("no heading with an LCSC number and a quantity")
        get = lambda k: cells[at[k]] if at[k] is not None and at[k] < len(cells) else ""
        count = get("qty").replace(",", "").replace(" ", "")
        if not re.fullmatch(r"C\d{1,12}", get("id")) or not count.isdigit():
            raise StockError("can't read this line: " + " ".join(cells)[:80])
        out.append({"id": get("id"), "maker": get("maker"), "mpn": get("mpn"), "description": get("description"),
                    "footprint": get("footprint") or package_of(get("description"), get("mpn")), "qty": int(count), "note": ""})
    if not out:
        raise StockError("no parts found")
    return out


def suits(item, part, footprint):
    """How an owned part fits what a job calls it: "same", "choose" (a person must decide), or None."""
    part, footprint = str(part or ""), str(footprint or "")
    mpn = item["mpn"].upper()
    if part.upper() in (mpn, item["id"].upper()) or len(part) > 5 and mpn.startswith(part.upper()):
        return "same"
    size = package_of(footprint, part)
    if not size or size != package_of(item["footprint"], item["description"]):
        return None
    wanted, have = kind_of(part, footprint), kind_of(item["description"], item["footprint"])
    if wanted == "led" or have == "led":
        return "choose" if wanted == have else None             # colours differ, so never by itself
    if wanted == "ic" or have == "ic":
        return None
    is_cap = "capacitor" in item["description"].lower()
    if (wanted == "capacitor") != is_cap:
        return None
    a, b = value_of(part, wanted), value_of(item["description"], wanted)
    return "same" if a and b and abs(a - b) < 1e-3 * a else None


class Stock:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self._lock = threading.RLock()
        self.items = read_json(self.path, {}) if self.path else {}
        self.log = lambda kind, message: None
        self.file = LateFile(self.path, lambda error: self.log("error", "the stock count could not be saved: %s" % error)) if self.path else None

    def _save(self):
        if self.file:
            self.file.save(self.items)

    def put(self, items, add=False):
        """Enter parts. With `add`, a part already there gets the new count on top; otherwise it is replaced."""
        with self._lock:
            for i in items:
                old = self.items.get(i["id"])
                fresh = {k: i.get(k, "") for k in ("id", "mpn", "maker", "description", "footprint", "note")} | {"qty": i["qty"]}
                if old and add:
                    fresh = {**fresh, "qty": old["qty"] + i["qty"], "note": i.get("note") or old["note"]}
                self.items[i["id"]] = fresh
            self._save()

    def set_count(self, item, qty):
        with self._lock:
            if item not in self.items:
                raise StockError("no part %s in the library" % item)
            self.items[item]["qty"] = qty
            self._save()

    def take(self, item, count):
        """The machine used some, or put one back."""
        with self._lock:
            if item in self.items and count:
                self.items[item]["qty"] = max(0, self.items[item]["qty"] - count)
                if self.file:
                    self.file.save_later(self.items)

    def remove(self, item):
        with self._lock:
            self.items.pop(item, None)
            self._save()

    def find(self, query="", loaded=None):
        """Every word has to occur somewhere. Each result says how many there are and which slot holds it."""
        words = str(query or "").lower().split()
        slots = {}
        for slot, v in sorted((loaded or {}).items()):
            if v.get("stock"):
                slots.setdefault(v["stock"], []).append((slot, v["left"]))
        out = []
        with self._lock:
            for item in self.items.values():
                there = slots.get(item["id"], [])
                text = " ".join(str(v) for v in item.values()).lower() + (" loaded slot" if there else " shelf")
                if all(w in text for w in words):
                    out.append({**item, "slots": [s for s, _ in there], "in_machine": there[0][1] if len(there) == 1 else None})
        return sorted(out, key=lambda i: (not i["footprint"], i["footprint"], i["mpn"]))

    def options(self, part, footprint):
        """Owned parts that could be used, those that surely fit first."""
        with self._lock:
            found = [(suits(i, part, footprint), i) for i in self.items.values()]
        return [{"id": i["id"], "mpn": i["mpn"], "description": i["description"], "footprint": i["footprint"], "qty": i["qty"], "sure": how == "same"}
                for how, i in sorted((f for f in found if f[0]), key=lambda f: (f[0] != "same", -f[1]["qty"]))]
