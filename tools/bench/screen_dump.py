"""Copy the touchscreen's stored files over its serial line.

    python tools/bench/screen_dump.py FOLDER             files 16 to 63 and the database; only reads
    python tools/bench/screen_dump.py FOLDER --hidden    files 0 to 15; WRITES the display's flash, see below

The display refuses to send files 0 to 15, but can copy them inside its own flash. --hidden copies each to file 17, which
must be blank, reads it there, and blanks file 17 again. Every file is
checked against the checksum the display works out itself. Takes about 7 minutes. The main board is held still with its
motors off; switch the machine off and on afterwards. NEODEN'S FIRMWARE THEN HOMES THE MACHINE.
"""
import json
import pathlib
import sys
import time

from ports import Bench
from screen_text import ACK, read

BUFFER, WORDS = 0xC000, 0x2000          # display memory used for the copy; cleared at power-off
FILE_WORDS = 0x20000
SPEEDS = (28, 14, 10, 7, 4)             # DWIN's divider: 28 is 115200 baud, 4 is 806400
CPU = 206438400


def write_ram(bench, address, data):
    """Registers allowed here only read flash, work out checksums or set the speed until power-off."""
    if address not in (0x08, 0x0C, 0xAA, 0xE0) or (address, data[0]) not in ((8, 0x5A), (0x0C, 0x5A), (0xAA, 0x5A), (0xE0, 0x5A)):
        raise ValueError("register not allowed")
    if address == 0xAA and data[1] != 1:
        raise ValueError("mode 1 is the only one that doesn't write flash")
    reply, _ = bench.screen.ask(bytes([0x5A, 0xA5, 3 + len(data), 0x82, address >> 8, address & 255]) + data, .5, .02)
    if ACK not in reply:
        raise SystemExit("no answer from the display at register %02x" % address)


def finished(bench, address, words=1):
    for _ in range(1000):
        value = read(bench, address, words)
        if value[0] != 0x5A:
            return value
        time.sleep(.003)
    raise SystemExit("the display never finished register %02x" % address)


def alive(bench, divider):
    bench.w(0x40011008, round(16e6 / (CPU / 64 / divider)))
    time.sleep(.03)
    bench.screen.read()
    return b"\x83\x00\x0f\x01" in bench.screen.ask(bytes.fromhex("5AA50483000F01"), .3, .03)[0]


def speed(bench, divider):
    now = next((d for d in SPEEDS if alive(bench, d)), None)
    if now is None:
        raise SystemExit("the display isn't answering")
    for _ in range(3):
        if now == divider or (write_ram(bench, 0x0C, bytes([0x5A, 0, 0, divider])) or alive(bench, divider)):
            return
        alive(bench, now)
    raise SystemExit("speed not taken")


def buffer(bench, words=WORDS, each=64, batch=28):
    out, address = bytearray(), BUFFER
    while address < BUFFER + words:
        k = min(batch, (BUFFER + words - address) // each)
        heads = [(address + i * each).to_bytes(2, "big") + bytes([each]) for i in range(k)]
        size = 7 + 2 * each
        for _ in range(4):
            bench.screen.read()
            start = bench.screen.count()
            bench.screen.send(b"".join(b"\x5A\xA5\x04\x83" + h for h in heads))
            end = time.time() + 1.5
            while (bench.screen.count() - start) % 4096 < k * size and time.time() < end:
                time.sleep(.001)
            data = bench.screen.read()
            if len(data) == k * size and all(data[i * size:i * size + 7] == bytes([0x5A, 0xA5, 4 + 2 * each, 0x83]) + h for i, h in enumerate(heads)):
                break
        else:
            raise SystemExit("the display's answers were damaged")
        for i in range(k):
            out += data[i * size + 7:(i + 1) * size]
        address += k * each
    return bytes(out)


def crc(data):
    """CRC-16/Modbus, as the display uses."""
    c = 0xFFFF
    for x in data:
        c = c >> 8 ^ TABLE[(c ^ x) & 255]
    return c


TABLE = []
for x in range(256):
    for _ in range(8):
        x = x >> 1 ^ (0xA001 if x & 1 else 0)
    TABLE.append(x)


def checksum(bench, number):
    write_ram(bench, 0xE0, bytes([0x5A, 0, number, 64]))
    value = finished(bench, 0xE0, 2)
    return value[3] << 8 | value[2]


def flash(bench, number):
    out = b""
    for offset in range(0, FILE_WORDS, WORDS):
        write_ram(bench, 0xAA, bytes([0x5A, 1, number]) + offset.to_bytes(3, "big") + BUFFER.to_bytes(2, "big") + WORDS.to_bytes(2, "big") + b"\0\0")
        finished(bench, 0xAA)
        out += buffer(bench)
    return out


def database(bench):
    out = b""
    for offset in range(0, 0x40000, WORDS):
        write_ram(bench, 0x08, b"\x5A" + offset.to_bytes(3, "big") + BUFFER.to_bytes(2, "big") + WORDS.to_bytes(2, "big"))
        finished(bench, 0x08)
        out += buffer(bench)
    return out


SPARE = 17


def copy(bench, source, target):
    """Mode 3: the display copies one whole file. Only ever into the spare."""
    if target != SPARE or not 0 <= source < 16:
        raise ValueError("not allowed")
    bench.screen.ask(bytes([0x5A, 0xA5, 15, 0x82, 0, 0xAA, 0x5A, 3, 0, source, 0, target, 0, 1, 0, 0, 0, 0]), .5, .02)
    finished(bench, 0xAA)
    if checksum(bench, target) != checksum(bench, source):
        raise SystemExit("the copy of file %d is wrong" % source)


def hidden(folder, numbers=range(16)):
    folder.mkdir(parents=True, exist_ok=True)
    blank = crc(b"\xff" * 2 * FILE_WORDS)
    with Bench() as bench:
        speed(bench, 4)
        try:
            if checksum(bench, SPARE) != blank or checksum(bench, 15) != blank:
                raise SystemExit("files 15 and 17 must be blank; nothing written")
            try:
                for i in numbers:
                    copy(bench, i, SPARE)
                    data = flash(bench, SPARE)
                    if crc(data) != checksum(bench, i):
                        raise SystemExit("file %d doesn't match its checksum" % i)
                    (folder / ("%02d.bin" % i)).write_bytes(data)
                    print("file %d: copied and verified" % i, flush=True)
            finally:
                copy(bench, 15, SPARE)          # file 15 is blank, so this clears the spare
        finally:
            speed(bench, 28)


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    blank = b"\xff" * 2 * FILE_WORDS
    with Bench() as bench:
        try:
            speed(bench, 4)
            sums = [checksum(bench, i) for i in range(64)]
            for i in range(16, 64):
                for _ in range(3):
                    data = blank if sums[i] == crc(blank) else flash(bench, i)
                    if crc(data) == sums[i]:
                        break
                else:
                    raise SystemExit("file %d doesn't match its checksum" % i)
                (folder / ("%02d.bin" % i)).write_bytes(data)
                print("file %d: %s" % (i, "blank" if data == blank else "copied and verified"), flush=True)
            (folder / "nor-database.bin").write_bytes(database(bench))
            (folder / "checksums.json").write_text(json.dumps({i: "%04x" % s for i, s in enumerate(sums)}, indent=1))
        finally:
            speed(bench, 28)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[2] == "--hidden":
        hidden(pathlib.Path(sys.argv[1]))
    elif len(sys.argv) == 2:
        main(pathlib.Path(sys.argv[1]))
    else:
        raise SystemExit(__doc__)
