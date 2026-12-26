"""The touchscreen, lent to the Pi by the main board.

The main board shows its own start page until this service asks for the screen, and takes it back a second after the Pi
goes quiet. Stop on the screen is handled by the main board itself, whether or not anything here is alive.
"""
import threading
import time

from .link import SocketPort
from .machine import MachineError
from .setup import RELEASE


class DisplayLink:
    """The display's memory over serial. Button presses that arrive in between are kept, never dropped."""

    def __init__(self, port, network=False):
        self.network = network
        self.port, self.raw, self.events, self.acks, self.answer = port, b"", [], 0, None
        self.lock = threading.RLock()

    def poll(self):
        with self.lock:
            self.raw += self.port.read(4096, 0) if self.network else self.port.read()
            while len(self.raw) >= 3:
                if self.raw[:2] != b"\x5A\xA5":
                    self.raw = self.raw[1:]
                    continue
                size = self.raw[2]
                if len(self.raw) < 3 + size:
                    break
                frame, self.raw = self.raw[3:3 + size], self.raw[3 + size:]
                if frame[:1] == b"\x82":
                    self.acks += 1
                elif frame[:1] == b"\x83" and len(frame) >= 4:
                    address, data = int.from_bytes(frame[1:3], "big"), frame[4:]
                    if self.answer == (address, frame[3]):
                        self.answer = data
                    else:
                        self.events.append((address, data))

    def _send(self, body, done):
        for _ in range(4):
            self.port.send(bytes([0x5A, 0xA5, len(body)]) + body)
            end = time.monotonic() + .4
            while time.monotonic() < end:
                self.poll()
                if done():
                    return
                time.sleep(.003)
        raise OSError("the display isn't answering")

    def write(self, address, data):
        with self.lock:
            for i in range(0, len(data), 240):
                self.acks = 0
                self._send(b"\x82" + (address + i // 2).to_bytes(2, "big") + data[i:i + 240], lambda: self.acks)

    def read(self, address, words):
        with self.lock:
            self.answer = (address, words)
            self._send(b"\x83" + address.to_bytes(2, "big") + bytes([words]), lambda: isinstance(self.answer, bytes))
            answer, self.answer = self.answer, None
            return answer

    def take(self):
        self.poll()
        with self.lock:
            events, self.events = self.events, []
        return events


def installed_version(link):
    """Read the marker from flash, never trust an old value left in display RAM."""
    link.write(0xC000, bytes(8))
    link.write(0xAA, bytes.fromhex("5A 01 3B 01 FF FC C0 00 00 04 00 00"))
    for _ in range(50):
        if link.read(0xAA, 1)[0] != 0x5A:
            raw = link.read(0xC000, 4)
            return raw[4:].rstrip(b"\0").decode("ascii", "replace") if raw.startswith(b"YY1:") else None
        time.sleep(.01)
    raise OSError("screen version unreadable")


class ScreenService:
    """Keeps the pages up to date for as long as the program runs, and starts again after any break."""

    def __init__(self, panel, machine, host, port, again=2.0):
        self.panel, self.machine, self.port, self.again = panel, machine, SocketPort(host, port), again
        self.showing, self._told = False, None
        self._closing = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def close(self):
        self._closing.set()

    def _tell(self, what):
        """Once for each problem, not every time it is tried again."""
        if what != self._told:
            self.machine.log("screen", what)
            self._told = what

    def _run(self):
        while not self._closing.is_set():
            try:
                self.port.open()
                self.machine.lend_screen(True)
                link = DisplayLink(self.port, network=True)
                self.machine.screen_version = None
                self.machine.screen_version = installed_version(link)
                if self.machine.screen_version != RELEASE:
                    raise MachineError("screen pages missing or out of date")
                self.panel.screen.link = link
                self.panel.begin()
                self.showing, self._told = True, None
                self._serve(link)
            except (OSError, MachineError) as error:
                self._tell("touchscreen: %s" % error)
            except Exception as error:        # a bug in drawing must not leave the screen dead for good
                self._tell("touchscreen: %r" % error)
            if self.machine.screen_version == RELEASE:
                self.machine.screen_version = None
            self.showing = False
            try:
                self.machine.lend_screen(False)
            except MachineError:
                pass
            self.port.close()
            self._closing.wait(self.again)

    def _serve(self, link):
        shown = checked = time.monotonic()
        while not self._closing.is_set():
            for address, data in link.take():
                self.panel.handle(address, data)
            now = time.monotonic()
            if now - shown > .2:
                self.panel.refresh()
                shown = time.monotonic()
            if now - checked > 3:             # notices a screen that was taken back while nothing changed
                link.read(0x14, 1)
                checked = now
            self._closing.wait(.02)
