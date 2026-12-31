"""Run the desktop build of the firmware and look at the pulses it makes."""
import mmap
import struct
import subprocess
from pathlib import Path

import serial

from yy1.link import SerialLink

FIRMWARE = Path(__file__).resolve().parents[1] / "firmware"
HOST = FIRMWARE / "build" / "yy1host"
TICKS = 84e6
STEP, DIR, OUT, VREF, ENABLE = range(5)
X, YL, YR, Z, H1, H2 = range(6)


class Screen:
    """The simulated touchscreen, through the memory it shares with the firmware process."""

    def __init__(self, path):
        with open(path, "r+b") as f:
            self.memory = mmap.mmap(f.fileno(), 0)

    def read(self, address, words):
        return self.memory[2 * address:2 * (address + words)]

    @property
    def page(self):
        return int.from_bytes(self.read(0x85, 1), "big") if self.read(0x84, 1) == b"\x5A\x01" else None

    def press(self, key):
        self.memory[0x20001] = key

    def power(self, on):
        self.memory[0x20000] = on

    @property
    def fast(self):
        return self.memory[0x20002] == 1


class Firmware:
    def __init__(self, tmp_path, speed=200, start="8000,8000,0", fault=None, camera=None, screen=False, abandon=None, marks=(), stall=None):
        self.trace_path = tmp_path / "trace.bin"
        args = [str(HOST), "--speed", str(speed), "--trace", str(self.trace_path), "--start", start]
        if fault:
            args += ["--fault", fault]
        if stall:
            args += ["--stall", stall]
        if camera:
            args += ["--camera", camera]
        if marks:
            args += ["--marks", ";".join("%.4f,%.4f" % tuple(m) for m in marks)]
        if abandon:
            args += ["--abandon", str(abandon)]
        self.screen = None
        if screen:
            path = tmp_path / "screen.bin"
            path.write_bytes(bytes(0x20000) + b"\1" + bytes(63))        # memory, then: powered, key, speed
            args += ["--screen", str(path)]
            self.screen = Screen(path)
        self.start = [int(v) for v in start.split(",")]
        self.process = subprocess.Popen(args, stdout=subprocess.PIPE, text=True)
        self.port = self.process.stdout.readline().strip()
        self.pi_screen = self.process.stdout.readline().strip() if screen else None
        self.link = SerialLink(self.port)

    def close(self):
        self.link.close()
        self.process.kill()
        self.process.wait()

    def __call__(self, line, timeout=60):
        return self.link.command(line, timeout)

    def values(self, line):
        """`ok X:1.0 Y:2` as a dict."""
        (reply,) = self(line)
        return {k: float(v) for k, v in (w.split(":") for w in reply.split()[1:])}

    def values_of_health(self):
        return dict(w.split(":", 1) for w in self("M122")[0].split()[1:])

    def replay(self):
        """Every step as (seconds, positions), positions being true motor steps."""
        data = self.trace_path.read_bytes()
        x, y, z = self.start[:3]
        right = self.start[3] if len(self.start) > 3 else y
        at, level = [x, y, right, z, 0, 0], [0] * 6
        steps, outputs = [], []
        self.power, self.power_log = {}, []
        for ticks, kind, a, b in struct.iter_unpack("<QBBB5x", data[:len(data) // 16 * 16]):
            if kind == DIR:
                level[a] = b
            elif kind == ENABLE:
                self.power[a] = b
                self.power_log.append((ticks / TICKS, a, b))
            elif kind == OUT:
                outputs.append((ticks / TICKS, a, b))
            elif kind == STEP:
                for m in range(6):
                    if a >> m & 1:
                        away = not level[m] if m == YR else level[m]
                        at[m] += 1 if away else -1
                steps.append((ticks / TICKS, tuple(at)))
        return steps, outputs
