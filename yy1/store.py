"""Small files that must survive a power cut: the old one stays until the new one is safely on the card."""
import atexit
import json
import os
import threading
import time
from pathlib import Path


def write_json(path, data):
    write_text(path, json.dumps(data))        # in one piece: writing it bit by bit takes the Pi 5 ms longer


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".new")
    with open(fresh, "w") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(fresh, path)


def read_json(path, default):
    """The file's contents, or the default if it is missing or damaged."""
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


class LateFile:
    """A JSON file whose small changes may reach the card a moment later, so that a job doesn't wait for it.

    A save takes the Pi about 25 ms. Only for things a power cut may lose, such as the last part's count.
    """

    def __init__(self, path, failed):
        self.path, self._failed = Path(path), failed        # told the error if a late save goes wrong
        self._text, self._ready = None, threading.Condition()
        self._writing, self._thread = threading.Lock(), None
        atexit.register(self.flush)

    def save(self, data):
        """Now. Raises OSError if it can't."""
        with self._writing:                   # an older, late one must not land on top of this
            with self._ready:
                self._text = None
            write_json(self.path, data)

    def save_later(self, data):
        with self._ready:
            self._text = json.dumps(data)     # as it is at this moment
            if not self._thread:
                self._thread = threading.Thread(target=self._run, daemon=True, name="late save")
                self._thread.start()
            self._ready.notify()

    def remove(self):
        with self._writing:
            with self._ready:
                self._text = None
            self.path.unlink(missing_ok=True)

    def flush(self):
        with self._writing:
            with self._ready:
                text, self._text = self._text, None
            if text is not None:
                try:
                    write_text(self.path, text)
                except OSError as error:
                    self._failed(error)

    def _run(self):
        while True:
            with self._ready:
                while self._text is None:
                    self._ready.wait()
            self.flush()


class LateLog:
    """Lines added to a file in the background, a second's worth at a time. The last second is lost in a power cut."""

    def __init__(self, path, most=5_000_000):        # bytes; then the file becomes the .old one
        self.path, self.most = Path(path), most
        self._lines, self._ready, self._writing = [], threading.Event(), threading.Lock()
        atexit.register(self.flush)
        threading.Thread(target=self._run, daemon=True, name="log").start()

    def add(self, row):
        self._lines.append(json.dumps(row))
        self._ready.set()

    def flush(self):
        with self._writing:
            lines = self._lines[:]
            del self._lines[:len(lines)]
            if not lines:
                return
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if self.path.exists() and self.path.stat().st_size > self.most:
                    os.replace(self.path, self.path.with_suffix(".old"))
                with open(self.path, "a") as handle:
                    handle.write("\n".join(lines) + "\n")
            except OSError:
                pass                          # the log must never stop the machine; the job's own saves report a full card

    def _run(self):
        while True:
            self._ready.wait()
            self._ready.clear()
            time.sleep(1)
            self.flush()
