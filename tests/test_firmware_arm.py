"""Boot the image meant for the board in an emulator.

QEMU has an STM32F405 (same core, UART and TIM2 as the F407) but no model of
the YY1, the GPIO inputs or the clock tree, and its timers are not at the
right speed. So this checks start-up, interrupts, the FPU and the protocol of
the ARM build, not timing or pins.

QEMU 11 also schedules every TIM2 alarm after the first far too late. The
image for the board is therefore only asked for single steps, and long moves
use a build stepped by the millisecond tick (-DEMULATOR). Reloading the
running timer, hal_timer_next(), can only be proven on the real board.
"""
import os
import shutil
import socket
import struct
import subprocess
import time

import pytest
from fw import FIRMWARE

pytestmark = pytest.mark.skipif(
    not (shutil.which("qemu-system-arm") and shutil.which("arm-none-eabi-gcc")),
    reason="needs qemu-system-arm and arm-none-eabi-gcc")


@pytest.fixture
def board(request):
    elf = request.param
    subprocess.run(["make", "-s", "build/" + elf], cwd=FIRMWARE, check=True, stdout=subprocess.DEVNULL)
    path = "/tmp/yy1-qemu-%d.sock" % (time.time_ns() % 10**9)
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(1)
    server.settimeout(15)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    process = subprocess.Popen(
        ["qemu-system-arm", "-M", "netduinoplus2", "-display", "none", "-monitor", "none",
         "-serial", "unix:" + path, "-gdb", "tcp:127.0.0.1:%d" % port, "-kernel", str(FIRMWARE / "build" / elf)],
        stderr=subprocess.PIPE)
    try:
        wire, _ = server.accept()
        wire.settimeout(6)

        def ask(data):
            wire.sendall(data)
            reply = b""
            while not (reply.endswith(b"\n") and (b"COMPLETE" in reply or b"error" in reply)):
                got = wire.recv(200)
                assert got, "emulator closed the line"
                reply += got
            return reply.decode().split("\n")[:-1]
        time.sleep(1)
        yield ask, wire, port
    finally:
        process.kill()
        process.wait()
        server.close()
        os.unlink(path)


class Debugger:
    """The least of GDB's protocol, to read and write the running chip's memory as the debug pads do."""

    def __init__(self, port):
        for _ in range(50):
            try:
                self.wire = socket.create_connection(("127.0.0.1", port), timeout=10)
                break
            except OSError:
                time.sleep(.1)
        self.go()

    def packet(self, body):
        self.wire.sendall(b"$%s#%02x" % (body, sum(body) & 255))

    def reply(self):
        data = b""
        while not (b"#" in data and len(data.split(b"#", 1)[1]) >= 2):
            data += self.wire.recv(65536)
        self.wire.sendall(b"+")
        return data.split(b"$", 1)[1].split(b"#")[0]

    def go(self):
        self.packet(b"c")

    def halt(self):
        self.wire.sendall(b"\x03")
        self.reply()

    def read(self, address, n):
        self.packet(b"m%x,%x" % (address, n))
        return bytes.fromhex(self.reply().decode())

    def write(self, address, data):
        self.packet(b"M%x,%x:%s" % (address, len(data), data.hex().encode()))
        assert self.reply() == b"OK"


class Mailbox:
    """What OpenOCD does with the mailbox."""

    def __init__(self, debugger):
        self.d = debugger
        self.d.halt()
        ram = b"".join(self.d.read(0x20000000 + a, 1024) for a in range(0, 0x4000, 1024))
        self.d.go()
        assert ram.count(b"SEGGER RTT") == 1
        self.at = 0x20000000 + ram.index(b"SEGGER RTT")

    def ring(self, up, channel):
        at = self.at + 24 + 24 * (channel + (0 if up else 2))
        return at, struct.unpack("<6I", self.d.read(at, 24))

    def send(self, channel, data):
        self.d.halt()
        at, (_, buffer, size, write, read, _) = self.ring(False, channel)
        for byte in data:
            self.d.write(buffer + write, bytes([byte]))
            write = (write + 1) % size
        self.d.write(at + 12, struct.pack("<I", write))
        self.d.go()

    def receive(self, channel):
        self.d.halt()
        at, (_, buffer, size, write, read, _) = self.ring(True, channel)
        data = self.d.read(buffer, size)
        self.d.write(at + 16, struct.pack("<I", write))
        self.d.go()
        return data[read:write] if write >= read else data[read:] + data[:write]

    def ask(self, line):
        self.send(0, line + b"\n")
        out, end = b"", time.monotonic() + 8
        while not (out.endswith(b"\n") and (b"COMPLETE" in out or b"error" in out)):
            assert time.monotonic() < end, out
            time.sleep(.03)
            out += self.receive(0)
        return out.decode().split("\n")[:-1]


@pytest.mark.parametrize("board", ["yy1fw.elf"], indirect=True)
def test_flash_image_through_the_debug_pads(board):
    """The image for the board: commands in the mailbox, the touchscreen on the serial port."""
    _, wire, port = board
    box = Mailbox(Debugger(port))
    who = box.ask(b"M115")
    assert who[0].startswith("ok FIRMWARE:yy1fw-") and "CAPS:stop,watchdog" in who[0]
    assert box.ask(b"M810 A0 S1") == ["COMPLETE"]    # through TIM2 and its interrupt
    assert box.ask(b"M114") == ["ok X:0.0000 Y:368.0000 Z:0.0000 I:0.0000 J:0.0000", "COMPLETE"]
    assert box.ask(b"G0 X5") == ["error: machine not homed"]

    def currents():
        """The compare values of TIM4: nozzles, Z, X, Y."""
        box.d.halt()
        values = struct.unpack("<4I", box.d.read(0x40000834, 16))
        period = struct.unpack("<I", box.d.read(0x4000082C, 4))[0]
        box.d.go()
        assert period == 99
        return values
    assert box.ask(b"M18") == ["COMPLETE"] and currents() == (0, 0, 0, 0)
    assert box.ask(b"M800 E1") == ["COMPLETE"] and currents() == (55, 0, 0, 0)
    assert box.ask(b"M906 E40")[1] == "COMPLETE" and currents() == (40, 0, 0, 0)    # at once
    assert box.ask(b"M18") == ["COMPLETE"] and currents() == (0, 0, 0, 0)
    assert box.ask(b"M810 A0 S1") == ["COMPLETE"] and currents()[2] == 85
    assert box.ask(b"M122")[0].startswith("ok UP:")
    # it looks for the display by itself: select picture library 57
    heard = b""
    while bytes.fromhex("5AA5078200DE5A000039") not in heard:
        heard += wire.recv(200)
    assert box.ask(b"M850 S1") == ["error: display not answering"]


@pytest.mark.parametrize("board", ["yy1fw.elf"], indirect=True)
def test_answers_nobody_reads_do_not_hold_it_up(board):
    """It used to wait 20 ms for every letter, long enough for the watchdog to reset it with a part in the air."""
    _, _, port = board
    box = Mailbox(Debugger(port))

    def answered():
        """Has it finished with every line? The queue is empty again."""
        names = subprocess.check_output(["arm-none-eabi-nm", str(FIRMWARE / "build/yy1fw.elf")], text=True)
        at = {w[2]: int(w[0], 16) for w in map(str.split, names.splitlines()) if len(w) == 3}
        box.d.halt()
        head, tail = (box.d.read(at[n], 1)[0] for n in ("q_head", "q_tail"))
        _, (_, _, _, write, read, _) = box.ring(False, 0)
        box.d.go()
        return head == tail and write == read

    slowest = 0
    for _ in range(30):                          # about 100 letters each; the mailbox holds 2047
        box.send(0, b"M122\n")
        began = time.monotonic()
        time.sleep(.02)
        while not answered():
            assert time.monotonic() - began < 6
            time.sleep(.02)
        slowest = max(slowest, time.monotonic() - began)
    assert slowest < 1
    box.receive(0)
    assert box.ask(b"M115")[-1] == "COMPLETE"    # and it speaks again once somebody reads


@pytest.mark.parametrize("board", ["yy1emu.elf"], indirect=True)
def test_long_moves_and_stop_on_arm(board):
    ask, wire, _ = board
    assert ask(b"M810 A0 S100\n") == ["COMPLETE"]
    assert ask(b"M203 Y4500\n")[0].split()[2] == "Y:4500.0000"
    assert ask(b"G28\n") == ["error: Z home switch not found"]   # no switches in the emulator
    assert ask(b"M114\n")[0].split()[3] != "Z:0.0000"            # it did count search steps
    wire.sendall(b"M800 S1 Q10000\n")
    time.sleep(0.05)
    began = time.monotonic()
    assert ask(b"\x18") == ["error: stopped"]
    assert time.monotonic() - began < 2
