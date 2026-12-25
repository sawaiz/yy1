"""Runs OpenOCD while the YY1 is on. Started by yy1-link.service.

Driving the debug pads of a switched-off main board pushes current into its chip. So this first only listens: a powered
STM32F4 pulls D up through about 40 kohm, and an unpowered one doesn't. It drives nothing until then, and ends OpenOCD
again within a few seconds once the chip stops answering.
"""
import pathlib
import re
import signal
import socket
import subprocess
import sys
import time

D, C = 24, 23                    # GPIO numbers, pins 18 and 16
CONFIG = pathlib.Path(__file__).with_name("openocd.cfg")


def release():
    """Both pins as inputs, no pull. Also after OpenOCD, which may have died while driving them."""
    for pin in (D, C):
        subprocess.run(["pinctrl", "set", str(pin), "ip", "pn"], check=True)


def level():
    out = subprocess.run(["pinctrl", "get", str(D)], capture_output=True, text=True, check=True).stdout
    return bool(re.search(r"\|\s*hi\b", out))


def powered(read=level, looks=10, pause=.05):
    """High every time. A wire that hangs loose picks up noise, and shouldn't pass."""
    for _ in range(looks):
        if not read():
            return False
        time.sleep(pause)
    return True


def answers(port=6666):
    """Is the chip there? Only reads its identity."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=8) as s:
            s.sendall(b"catch {read_memory 0xE0042000 32 1} answer; set answer\x1a")
            got = b""
            while not got.endswith(b"\x1a"):
                more = s.recv(4096)
                if not more:
                    return False
                got += more
        return bool(re.fullmatch(rb"0x[0-9a-fA-F]*413", got[:-1].strip()))
    except OSError:
        return False


def watch(process, check=answers, start=15, pause=2):
    """Until OpenOCD ends or the chip has been silent twice."""
    end = time.monotonic() + start
    while process.poll() is None and not check():
        if time.monotonic() > end:
            return "the main board didn't answer"
        time.sleep(.5)
    missed = 0
    while process.poll() is None:
        time.sleep(pause)
        missed = 0 if check() else missed + 1
        if missed == 2:
            return "the main board went quiet"
    return "OpenOCD ended"


def stop(process):
    process.terminate()
    try:
        process.wait(3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    process = None
    try:
        release()
        print("waiting for the YY1 to be switched on", flush=True)
        while True:
            if not powered():
                time.sleep(1)
                continue
            print("the YY1 is on", flush=True)
            process = subprocess.Popen(["openocd", "-f", str(CONFIG)])
            print(watch(process), flush=True)
            stop(process)
            release()
            time.sleep(5)
    finally:
        if process:
            stop(process)
        release()


if __name__ == "__main__":
    main()
