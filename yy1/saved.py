"""Jobs a person can choose again later, on the touchscreen or the web page. Each one is a small file on the card."""
import re
import threading
from pathlib import Path

from .store import read_json, write_json


def title(name):
    """A file name without its ending, for the screens."""
    return re.sub(r"\.(csv|pos|txt)$", "", name.strip(), flags=re.I) or name


class SavedJobs:
    most = 200

    def __init__(self, folder=None):
        self.folder, self.jobs = Path(folder) if folder else None, {}
        self._lock = threading.Lock()
        for path in self.folder.glob("*.json") if self.folder else ():
            data = read_json(path, None)
            if path.stem.isdigit() and isinstance(data, dict) and all(isinstance(data.get(k), str) for k in ("name", "text")) \
                    and isinstance(data.get("order"), int) and isinstance(data.get("parts"), int) and isinstance(data.get("marks"), list):
                self.jobs[int(path.stem)] = data

    def newest_first(self):
        return sorted(list(self.jobs.items()), key=lambda i: -i[1]["order"])

    def named(self, name):
        return next((n for n, s in list(self.jobs.items()) if s["name"] == name), None)

    def keep(self, job, kicad=None):
        """Save a job's file. One with the same name is replaced: it is taken for a newer version."""
        with self._lock:
            number = self.named(job.name)
            if number is None:
                if len(self.jobs) >= self.most:
                    raise ValueError("%d jobs are saved already. Delete some to save more" % self.most)
                number = max(self.jobs, default=0) + 1
            order = max((s["order"] for s in self.jobs.values()), default=0) + 1
            self._write(number, {"name": job.name, "order": order, "kicad": kicad, **self._file(job)})
            return number

    def follow(self, job, old=None, new=None):
        """The job's board marks or a slot were changed: next time it should start from that."""
        with self._lock:
            number = self.named(job.name)
            if number is None:
                return
            data = {**self.jobs[number], **self._file(job)}
            if data["kicad"]:
                groups = [{**g, "slot": new if old is not None and g["slot"] == old else g["slot"]} for g in data["kicad"]["groups"]]
                data["kicad"] = {**data["kicad"], "groups": groups, "marks": data["marks"]}
            self._write(number, data)

    def delete(self, number):
        with self._lock:
            if self.folder:
                (self.folder / ("%d.json" % number)).unlink(missing_ok=True)
            del self.jobs[number]

    @staticmethod
    def _file(job):
        return {"text": job.text, "marks": [list(m) for m in job.file.marks], "surfaces": job.surfaces,
                "parts": sum(not p.skip for p in job.file.placements)}

    def _write(self, number, data):
        if self.folder:
            write_json(self.folder / ("%d.json" % number), data)
        self.jobs[number] = data
