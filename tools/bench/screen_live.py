"""Run our pages on the real touchscreen with a SIMULATED machine behind them. Nothing moves and no flash is written.

    python tools/bench/screen_live.py            leave it running and use the screen; Ctrl-C ends it
    python tools/bench/screen_live.py --check    press the buttons by simulated touch, check the answers, then end

Needs our pages on the display (screen_install.py). The main board is held still with its motors off, as in the other bench tools.
"""
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).parents[2]
sys.path.insert(0, str(ROOT))

import screen_dump  # noqa: E402
from ports import Bench  # noqa: E402

from yy1 import touchscreen as t  # noqa: E402
from yy1.config import Config  # noqa: E402
from yy1.display import DisplayLink as Link  # noqa: E402
from yy1.jobs import JobRunner  # noqa: E402
from yy1.loading import Loading  # noqa: E402
from yy1.machine import Machine  # noqa: E402
from yy1.panel import Panel  # noqa: E402
from yy1.sim import SimBoard, SimCamera, SimWorld  # noqa: E402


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
    expect("the main button arms", lambda: machine.armed)
    press("arm")
    expect("Disarm works with one tap", lambda: not machine.armed)
    press("arm")
    expect("Arm works with one tap", lambda: machine.armed)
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
