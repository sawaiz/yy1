"""The movement calibration without the Pi, through the Debug Probe. MOVES THE MACHINE. With the Pi, use Machine > Calibrate on either screen.

    make -C firmware build/yy1ram.elf
    python tools/bench/shake.py

Runs from the YY1's memory. The machine homes before and after. Nozzles stay up. Film a sharp mark on the head at 240 pictures a
second, close up, phone on something that does not touch the YY1. See docs/IDEAS.md.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from yy1.shake import PAUSE, lines  # noqa: E402


def main():
    print("The YY1 will move by itself: lid closed, bed clear, hands out, power switch in reach.")
    if input("Type yes to go on: ").strip().lower() != "yes":
        return
    import ram                   # resets the board, so only now
    try:
        for line in ["M593 X0 Y0", "G28", *lines()]:
            print(line)
            answer = ram.ask(line)
            if "error" in answer[-1]:
                sys.exit(answer[-1])
            end = time.time() + PAUSE
            while time.time() < end:
                ram.push(b"\x05")
                time.sleep(.2)
    finally:
        ram.done()


if __name__ == "__main__":
    main()
