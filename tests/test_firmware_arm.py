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
    process = subprocess.Popen(
        ["qemu-system-arm", "-M", "netduinoplus2", "-display", "none", "-monitor", "none",
         "-serial", "unix:" + path, "-kernel", str(FIRMWARE / "build" / elf)],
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
        yield ask, wire
    finally:
        process.kill()
        process.wait()
        server.close()
        os.unlink(path)


@pytest.mark.parametrize("board", ["yy1fw.elf"], indirect=True)
def test_flash_image_boots_and_steps(board):
    ask, _ = board
    who = ask(b"M115\n")
    assert who[0].startswith("ok FIRMWARE:yy1fw-") and "CAPS:stop,watchdog" in who[0]
    assert ask(b"M810 A0 S1\n") == ["COMPLETE"]      # through TIM2 and its interrupt
    assert ask(b"M114\n") == ["ok X:0.0000 Y:368.0000 Z:0.0000 I:0.0000 J:0.0000", "COMPLETE"]
    assert ask(b"G0 X5\n") == ["error: machine not homed"]


@pytest.mark.parametrize("board", ["yy1emu.elf"], indirect=True)
def test_long_moves_and_stop_on_arm(board):
    ask, wire = board
    assert ask(b"M810 A0 S100\n") == ["COMPLETE"]
    assert ask(b"M203 Y4500\n")[0].split()[2] == "Y:4500.0000"
    assert ask(b"G28\n") == ["error: Z home switch not found"]   # no switches in the emulator
    assert ask(b"M114\n")[0].split()[3] != "Z:0.0000"            # it did count search steps
    wire.sendall(b"M800 S1 Q10000\n")
    time.sleep(0.05)
    began = time.monotonic()
    assert ask(b"\x18") == ["error: stopped"]
    assert time.monotonic() - began < 2
