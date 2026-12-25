"""Short moves to film or record, so that the head's vibration can be measured. MOVES THE MACHINE.

    make -C firmware build/yy1ram.elf
    python tools/bench/shake.py

Runs from the YY1's memory through the Debug Probe. The machine homes before and after. Nozzles stay up. Film a sharp mark
on the head at 240 pictures a second, close up, phone on something that does not touch the YY1. See docs/IDEAS.md.
"""
import sys
import time

CENTRE = (182, 184)
STROKE = 40                      # mm: long enough to reach full speed and stop hard
PAUSE = 1.2                      # seconds of stillness after each stop, to see the shaking die away


def pattern():
    """(command, seconds to wait afterwards, what it is for)"""
    yield "M593 X0 Y0", 0, "shaping off"
    yield "G28", 0, "home"
    for axis, other, places in (("X", "Y", (60, 182, 304)), ("Y", "X", (60, 184, 308))):
        for place in places:
            yield "G0 %s%g %s%g F6000" % (axis, place - STROKE / 2, other, CENTRE[axis == "X"]), PAUSE, "go to the start"
            yield "M800 S1 Q150", PAUSE, "buzz: marks the start of %s at %g" % (axis, place)
            for n in range(4):
                yield "G0 %s%g F%d" % (axis, place + STROKE / 2 * (1 if n % 2 == 0 else -1), 9000 if axis == "X" else 4000), PAUSE, "stroke"


def main():
    print("The YY1 will move by itself: lid closed, bed clear, hands out, power switch in reach.")
    if input("Type yes to go on: ").strip().lower() != "yes":
        return
    import ram                   # resets the board, so only now
    try:
        for line, wait, why in pattern():
            print("%-26s %s" % (line, why))
            answer = ram.ask(line)
            if "error" in answer[-1]:
                sys.exit(answer[-1])
            end = time.time() + wait
            while time.time() < end:
                ram.push(b"\x05")
                time.sleep(.2)
    finally:
        ram.done()


if __name__ == "__main__":
    main()
