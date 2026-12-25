"""Run our pages on the real touchscreen with a SIMULATED machine behind them. Nothing moves and no flash is written.

    python tools/bench/screen_live.py            leave it running and use the screen; Ctrl-C ends it
    python tools/bench/screen_live.py --check    press the buttons by simulated touch, check the answers, then end

Needs our pages on the display (screen_install.py). The main board is held still with its motors off, as in the other bench tools.
"""
import pathlib
import sys
import threading
import time

ROOT = pathlib.Path(__file__).parents[2]
sys.path.insert(0, str(ROOT))

import screen_dump  # noqa: E402
from ports import Bench  # noqa: E402

from yy1 import touchscreen as t  # noqa: E402
from yy1.config import Config  # noqa: E402
from yy1.jobs import JobRunner  # noqa: E402
from yy1.loading import Loading  # noqa: E402
from yy1.machine import Machine  # noqa: E402
from yy1.panel import Panel  # noqa: E402
from yy1.sim import SimBoard, SimCamera, SimWorld  # noqa: E402


class Link:
    """The display's memory over serial. Button presses that arrive in between are kept, never dropped."""

    def __init__(self, port):
        self.port, self.raw, self.events, self.acks, self.answer = port, b"", [], 0, None
        self.lock = threading.RLock()

    def poll(self):
        with self.lock:
            self.raw += self.port.read()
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


def check(run, link, panel, machine, jobs):
    """Real display, simulated finger, simulated machine."""
    sys.path.insert(0, str(ROOT / "tools" / "screens"))
    import design
    spots = {(p.number, a[4]): (a[0] + a[2] // 2, a[1] + a[3] // 2) for p in design.design().pages for a in p.areas}
    page = lambda: int.from_bytes(link.read(0x14, 1), "big")
    touch = lambda mode, at: link.write(0xD4, b"\x5A\xA5" + b"".join(v.to_bytes(2, "big") for v in (mode, *at, 0)))
    results = []

    def press(key):
        at = spots[page(), key]
        touch(1, at)
        run(.12)
        touch(2, at)
        run(.25)

    def hold(seconds):
        at = spots[page(), "hold"]
        touch(1, at)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            touch(3, at)
            run(.1)
        touch(2, at)
        run(.3)

    def expect(what, true, limit=20):
        end = time.monotonic() + limit
        while not true() and time.monotonic() < end:
            run(.05)
        results.append(bool(true()))
        print("%-52s %s" % (what, "ok" if results[-1] else "FAILED (page %d)" % page()), flush=True)

    P = t.MAP["pages"]
    expect("no job: the empty page shows", lambda: page() == P["empty"])
    job = jobs.load("nrf9151.csv", (ROOT / "examples" / "nrf9151.csv").read_text())
    expect("a loaded job brings up the Job page", lambda: page() == P["job"])
    press("tab_load")
    for _ in range(3):
        press("loaded")
    expect("three slots confirmed on the Load page", lambda: len(panel.loading.loaded) == 3)
    press("tab_job")
    press("main")
    expect("Start asks to arm first", lambda: page() == P["arm"] and not machine.armed)
    hold(.8)
    expect("a short hold doesn't arm", lambda: not machine.armed, 1)
    hold(2.8)
    expect("a full hold arms", lambda: machine.armed and page() == P["machine"])
    press("tab_job")
    press("main")
    expect("the main button homes", lambda: machine.homed)
    press("main")
    expect("then starts the job", lambda: job.state == "running")
    press("main")
    expect("Pause works during a job", lambda: job.state == "paused")
    press("skip")
    expect("Skip part works", lambda: len(job.skipped) == 1)
    press("main")
    expect("Continue works", lambda: job.state == "running")
    machine.link.world.speed = 1
    run(.5)
    press("stop")
    expect("Stop ends the job and shows the Stopped page", lambda: job.state == "stopped" and page() == P["stopped"], 5)
    print("%d of %d passed" % (sum(results), len(results)))
    return all(results)


def main():
    cfg = Config()
    with Bench() as bench:
        screen_dump.speed(bench, 28)
        bench.screen.read()
        board = SimBoard(SimWorld(cfg, speed=6), ("stop", "watchdog", "upcam"))
        machine = Machine(cfg, board, SimCamera(board))
        jobs, link = JobRunner(machine), Link(bench.screen)
        panel = Panel(machine, jobs, Loading(cfg), t.Touchscreen(link), "Not connected", "Not fitted", "Simulated")
        panel.begin()

        def run(seconds):
            end, shown = time.monotonic() + seconds, 0
            while time.monotonic() < end:
                for address, data in link.take():
                    panel.handle(address, data)
                if time.monotonic() - shown > .15:
                    panel.refresh()
                    shown = time.monotonic()
                time.sleep(.01)
        try:
            if sys.argv[1:] == ["--check"]:
                return 0 if check(run, link, panel, machine, jobs) else 1
            jobs.load("nrf9151.csv", (ROOT / "examples" / "nrf9151.csv").read_text())
            print("the screen is live, with a simulated machine", flush=True)
            while True:
                run(3600)
        except KeyboardInterrupt:
            return 0
        finally:
            machine.close()


if __name__ == "__main__":
    raise SystemExit(main())
