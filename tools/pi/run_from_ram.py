"""On the Pi: start our firmware from the main board's memory. Flash is not written, so switching the YY1 off and on
brings NeoDen's firmware back, which then HOMES THE MACHINE BY ITSELF.

    sudo python3 tools/pi/run_from_ram.py firmware/build/yy1ram.bin
"""
import pathlib
import socket
import struct
import sys

SIZE = 0x8000


def main():
    path = pathlib.Path(sys.argv[1]).resolve()
    image = path.read_bytes()
    stack, start = struct.unpack_from("<2I", image)
    if not (len(image) <= SIZE and len(image) % 4 == 0 and 0x20008000 < stack <= 0x20020000 and 0x20000000 < start < 0x20000000 + SIZE):
        raise SystemExit("this is not the build for memory (yy1ram.bin)")
    if " " in str(path) or "{" in str(path):
        raise SystemExit("put the file in a folder without spaces")
    with socket.create_connection(("127.0.0.1", 6666), timeout=60) as s:
        def do(line):
            s.sendall(line.encode() + b"\x1a")
            answer = b""
            while not answer.endswith(b"\x1a"):
                got = s.recv(4096)
                if not got:
                    raise SystemExit("OpenOCD closed the connection")
                answer += got
            return answer[:-1].decode(errors="replace").strip()
        if int(do("read_memory 0xE0042000 32 1") or "0", 0) & 0xFFF != 0x413:
            raise SystemExit("the YY1's main board isn't answering. Is it switched on?")
        if int(do("read_memory 0x20000088 16 1") or "0", 0) != 0xFFF0:
            raise SystemExit("NeoDen's firmware is busy, or ours is already running. Nothing was changed.")
        print("This stops NeoDen's firmware and lets go of the motors. Is the bed clear, with nobody reaching in?")
        if input("Type yes to go on: ").strip().lower() != "yes":
            raise SystemExit("nothing was changed")
        for line in ("catch {rtt stop}", "reset halt", "load_image %s 0x20000000 bin" % path):
            do(line)
        # Not verify_image: OpenOCD would run its own checksum program at 0x20000000, on top of the copy.
        words = [int(w, 0) for w in do("read_memory 0x20000000 32 %d" % (len(image) // 4)).split()]
        if struct.pack("<%dI" % len(words), *words) != image:
            do("reset run")
            raise SystemExit("the copy didn't match. NeoDen's firmware was started again, AND HOMES THE MACHINE.")
        for line in ("reg primask 1", "reg msp %d" % stack, "reg pc %d" % (start & ~1), "resume"):
            do(line)
    print("Our firmware is running. The start page should appear within a few seconds.")


if __name__ == "__main__":
    main()
