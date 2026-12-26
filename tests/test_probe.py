"""The bench tools through OpenOCD on the Pi, and the service that decides when OpenOCD may run. OpenOCD, the chip and the
display are stand-ins here: nothing below proves the real pads."""
import collections
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

TOOLS = Path(__file__).parent.parent / "tools"
sys.path[:0] = [str(TOOLS / "bench"), str(TOOLS / "pi")]
import link as pi_link  # noqa: E402
import ports  # noqa: E402
import probe  # noqa: E402
import screen_install  # noqa: E402
import screen_text  # noqa: E402

RX, TX, RING = 0x40026444, 0x400264B8, 0x2000A000


class Chip:
    """Memory, OpenOCD's command port, and a display behind the serial port's DMA."""

    def __init__(self):
        self.memory, self.display, self.asked = collections.defaultdict(int), collections.defaultdict(int), []
        self.state, self.alive, self.place = "running", True, 0
        self.set(0xE0042000, 0x10076413, 4)
        self.set(0x08000000, 0x2001D880, 4)            # NeoDen's firmware in the flash, idle
        self.set(0x20000088, 0xFFF0, 2)
        self.server = socket.create_server(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def get(self, a, n):
        return int.from_bytes(bytes(self.memory[a + i] for i in range(n)), "little")

    def set(self, a, v, n):
        for i, b in enumerate(v.to_bytes(n, "little")):
            self.memory[a + i] = b

    def accept(self):
        while True:
            try:
                wire = self.server.accept()[0]
            except OSError:
                return
            threading.Thread(target=self.serve, args=(wire,), daemon=True).start()

    def serve(self, wire):
        got = b""
        while more := wire.recv(65536):
            got += more
            while b"\x1a" in got:
                line, got = got.split(b"\x1a", 1)
                line = line.decode()
                wrapped = re.fullmatch(r"list \[catch \{(.*)\} answer\] \$answer", line, re.S)
                bare = re.fullmatch(r"catch \{(.*)\} answer; set answer", line)
                try:
                    code, answer = 0, self.run((wrapped or bare)[1])
                except ValueError as error:
                    code, answer = 1, str(error)
                if wrapped:
                    answer = "%d %s" % (code, "{%s}" % answer if " " in answer or not answer else answer)
                wire.sendall(answer.encode() + b"\x1a")

    def run(self, line):
        self.asked.append(line)
        if not self.alive:
            raise ValueError("failed to read memory")
        if m := re.fullmatch(r"read_memory (\w+) (\d+) (\d+)", line):
            a, n = int(m[1], 0), int(m[2]) // 8
            if a % n:
                raise ValueError("not aligned")
            return " ".join(hex(self.get(a + i * n, n)) for i in range(int(m[3])))
        if m := re.fullmatch(r"write_memory (\w+) (\d+) \{(.*)\}", line):
            a, n = int(m[1], 0), int(m[2]) // 8
            if a % n:
                raise ValueError("not aligned")
            for i, v in enumerate(m[3].split()):
                self.set(a + i * n, int(v, 0), n)
            if a == TX and self.get(TX, 4) & 1:
                self.send()
            return ""
        if line in ("reset halt", "resume", "reset run"):
            self.state = "halted" if "halt" in line else "running"
            return ""
        if line == "[target current] curstate":
            return self.state
        if re.fullmatch(r"reg (primask|msp|pc|xpsr) 0x\w+|catch \{rtt stop\}", line):
            return ""
        raise ValueError("invalid command name")

    def send(self):
        """What the display does with the bytes that DMA sends it."""
        n, a = self.get(TX + 4, 4), self.get(TX + 12, 4)
        out = bytes(self.memory[a + i] for i in range(n))
        while out:
            size = out[2]
            body, out = out[3:3 + size], out[3 + size:]
            at = int.from_bytes(body[1:3], "big")
            if body[0] == 0x82:
                for i in range(0, len(body) - 3, 2):
                    self.display[at + i // 2] = int.from_bytes(body[3 + i:5 + i], "big")
                reply = screen_text.ACK
            else:
                data = b"".join(self.display[at + i].to_bytes(2, "big") for i in range(body[3]))
                reply = bytes([0x5A, 0xA5, 4 + len(data), 0x83]) + body[1:4] + data
            for b in reply:
                self.memory[RING + self.place] = b
                self.place = (self.place + 1) % 4096
            self.set(RX, 4096 - self.place, 4)


@pytest.fixture
def chip(monkeypatch):
    c = Chip()
    monkeypatch.setenv("YY1_PROBE", "127.0.0.1:%d" % c.port)
    monkeypatch.setattr(probe, "service_running", lambda: False)
    yield c
    c.server.close()


def test_memory_at_any_place_and_length(chip):
    t, close = probe.connect()
    for start, size in ((0x20001000, 5000), (0x20001001, 1), (0x20001003, 6), (0x20001002, 4099), (0x20001000, 2)):
        data = [(i * 7 + size) & 255 for i in range(size)]
        t.write_memory_block8(start - 4, [0xEE] * (size + 8))
        t.write_memory_block8(start, data)
        assert t.read_memory_block8(start, size) == data
        assert t.read8(start - 1) == 0xEE and t.read8(start + size) == 0xEE
    close()


def test_failures_are_told(chip):
    t, close = probe.connect()
    with pytest.raises(SystemExit, match="not aligned"):
        t.read32(0x20000001)
    chip.alive = False
    with pytest.raises(SystemExit, match="failed to read"):
        t.read32(0x20000000)
    close()


def test_the_display_tools_work_through_the_pi(chip):
    with ports.Bench() as bench:
        assert chip.asked[0] == "catch {rtt stop}" and chip.asked.index("reset halt") < chip.asked.index("resume")
        for turn in range(6):                      # enough to go round the 4096-byte ring
            data = bytes((i + turn) & 255 for i in range(2000))
            screen_install.put(bench, 0x8000, data)
            assert b"".join(screen_text.read(bench, 0x8000 + i, 100) for i in range(0, 1000, 100)) == data


def test_a_busy_machine_is_left_alone(chip):
    chip.set(0x20000088, 0x1234, 2)
    with pytest.raises(SystemExit, match="busy"):
        ports.Bench().__enter__()
    assert "reset halt" not in chip.asked


def test_our_firmware_in_the_flash_is_recognised(chip):
    chip.set(0x08000000, 0x20020000, 4)
    chip.set(0x20000088, 0x1234, 2)                # means nothing in ours
    chip.set(0x40000000, 1, 4)                     # its step timer runs
    with pytest.raises(SystemExit, match="busy"):
        ports.Bench().__enter__()
    assert "reset halt" not in chip.asked
    chip.set(0x40000000, 0, 4)
    with ports.Bench():
        assert "reset halt" in chip.asked


def test_refuses_while_the_service_uses_the_board(chip, monkeypatch):
    monkeypatch.setattr(probe, "service_running", lambda: True)
    with pytest.raises(SystemExit, match="stop yy1"):
        probe.connect()
    assert not chip.asked


# ---- when may OpenOCD drive the pads?

def test_only_a_steady_high_counts_as_power():
    assert pi_link.powered(lambda: True, pause=0)
    assert not pi_link.powered(lambda: False, pause=0)
    noise = iter([True] * 30 + [False])
    assert not pi_link.powered(lambda: next(noise), pause=0)


@pytest.mark.parametrize("text,high", [("24: ip    pn | hi // GPIO24 = input\n", True), ("24: ip    pn | lo // GPIO24 = input\n", False)])
def test_reads_the_pin(monkeypatch, text, high):
    monkeypatch.setattr(pi_link.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, text))
    assert pi_link.level() is high


def test_openocd_ends_when_the_board_goes_off(chip):
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    said = []
    try:
        check = lambda: pi_link.answers(chip.port)
        t = threading.Thread(target=lambda: said.append(pi_link.watch(process, check, pause=.1)))
        t.start()
        time.sleep(.5)
        assert t.is_alive()
        chip.alive = False
        t.join(3)
        assert said == ["the main board went quiet"]
    finally:
        pi_link.stop(process)
    assert process.poll() is not None


def test_openocd_ends_if_the_board_never_answers(chip):
    chip.alive = False
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        assert "didn't answer" in pi_link.watch(process, lambda: pi_link.answers(chip.port), start=.2)
    finally:
        pi_link.stop(process)
