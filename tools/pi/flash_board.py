"""On the Pi: write our firmware into the main board's flash for good, or put NeoDen's back. THIS WRITES THE MAIN BOARD'S FLASH.

    python3 tools/pi/flash_board.py BACKUP firmware/build/yy1fw.bin
    python3 tools/pi/flash_board.py BACKUP --restore        NeoDen's firmware then HOMES THE MACHINE BY ITSELF

BACKUP is yy1-stock-a.bin of this very board. Ours is small: only the first two sectors (32 KB) are erased and written, so the rest of
NeoDen's firmware and settings stays where it is. Refuses unless everything else on the chip matches the backup.
Never touches the option bytes. Stop the control service first. Don't switch the YY1 off while it runs; if it breaks off, run it again.
"""
import pathlib
import socket
import struct
import sys

FLASH, PART, SIZE = 0x08000000, 0x8000, 0x80000


class Board:
    def __init__(self, port=6666):
        self.wire = socket.create_connection(("127.0.0.1", port), timeout=60)

    def do(self, line):
        self.wire.sendall(("list [catch {%s} answer] $answer" % line).encode() + b"\x1a")
        got = b""
        while not got.endswith(b"\x1a"):
            more = self.wire.recv(65536)
            if not more:
                raise SystemExit("OpenOCD closed the connection")
            got += more
        state, _, answer = got[:-1].decode(errors="replace").strip().partition(" ")
        if state != "0":
            raise SystemExit("OpenOCD: %s: %s" % (line, answer))
        return answer.strip("{} \n")

    def read(self, address, size):
        words = []
        while len(words) < size // 4:
            n = min(1024, size // 4 - len(words))
            got = [int(v, 0) for v in self.do("read_memory 0x%08x 32 %d" % (address + 4 * len(words), n)).split()]
            if len(got) != n:
                raise SystemExit("the board's answer was cut short")
            words += got
        return struct.pack("<%dI" % len(words), *words)


def write(board, stock, image, path):
    """`image` fills the first two sectors; `path` holds the same bytes for OpenOCD."""
    if board.read(0xE0042000, 4)[0] != 0x13 or board.read(0xE0042000, 4)[1] & 15 != 4:
        raise SystemExit("the YY1's main board isn't answering. Is it switched on?")
    before = board.read(FLASH, SIZE)
    if before[PART:] != stock[PART:]:
        raise SystemExit("the flash differs from this backup beyond our part. Nothing was changed.")
    if before[:PART] == image:
        print("already written; nothing to do")
        return
    board.do("reset halt")
    board.do("flash write_image erase %s 0x%08x bin" % (path, FLASH))
    if board.read(FLASH, SIZE) != image + stock[PART:]:
        raise SystemExit("THE FLASH DOESN'T MATCH. The board is stopped. Leave the YY1 on and run this again, or with --restore.")
    board.do("reset run")
    print("written and verified, all 512 KB read back")


def main(argv, port=6666):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    stock = pathlib.Path(argv[0]).read_bytes()
    if len(stock) != SIZE or stock[:8] != bytes.fromhex("80d8012079020008"):
        raise SystemExit("that is not the backup of NeoDen's firmware")
    if argv[1] == "--restore":
        image = stock[:PART]
    else:
        ours = pathlib.Path(argv[1]).read_bytes()
        stack, start = struct.unpack_from("<2I", ours)
        if not (len(ours) <= PART and stack == 0x20020000 and FLASH < start < FLASH + PART and b"FIRMWARE:yy1fw-" in ours):
            raise SystemExit("that is not our firmware for the flash (yy1fw.bin)")
        image = ours.ljust(PART, b"\xff")
    path = pathlib.Path.home() / ".yy1-flash.bin"
    if " " in str(path):
        raise SystemExit("the home folder must not contain spaces")
    path.write_bytes(image)
    try:
        write(Board(port), stock, image, path)
    finally:
        path.unlink()


if __name__ == "__main__":
    main(sys.argv[1:])
