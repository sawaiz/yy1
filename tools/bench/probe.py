"""The debug connection for the bench tools: a USB Debug Probe, or the Pi inside the YY1.

On the Pi itself nothing needs setting. From another computer, open a tunnel first and say so:

    ssh -L 6666:127.0.0.1:6666 sawaiz@yy1.local
    YY1_PROBE=127.0.0.1 python tools/bench/...

Stop the Pi's own control service first (sudo systemctl stop yy1), because both would use the board at once.
"""
import os
import re
import shutil
import socket
import struct
import subprocess

PORT, BLOCK = 6666, 1024           # words moved at once


class ProbeError(SystemExit):
    pass


class OpenOcd:
    """The few things the tools use, with pyOCD's names, through OpenOCD's command port. Can't write the board's flash."""

    def __init__(self, host="127.0.0.1", port=PORT):
        try:
            self.wire = socket.create_connection((host, port), timeout=30)
        except OSError:
            raise ProbeError("nothing answers at %s:%d. Is the YY1 on, and yy1-link running?" % (host, port)) from None
        self.wire.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.do("catch {rtt stop}")        # it writes to the mailbox's old place in memory

    def do(self, line):
        self.wire.sendall(("list [catch {%s} answer] $answer" % line).encode() + b"\x1a")
        got = b""
        while not got.endswith(b"\x1a"):
            more = self.wire.recv(65536)
            if not more:
                raise ProbeError("OpenOCD closed the connection")
            got += more
        state, _, answer = got[:-1].decode(errors="replace").strip().partition(" ")
        answer = answer.strip("{} \n")
        if state != "0":
            raise ProbeError("OpenOCD: %s: %s" % (line[:60], answer))
        return answer

    def _read(self, address, width, count):
        values = [int(v, 0) for v in self.do("read_memory 0x%08x %d %d" % (address, width, count)).split()]
        if len(values) != count:
            raise ProbeError("OpenOCD sent %d values instead of %d" % (len(values), count))
        return values

    def _write(self, address, width, values):
        self.do("write_memory 0x%08x %d {%s}" % (address, width, " ".join("0x%x" % v for v in values)))

    def read32(self, address):
        return self._read(address, 32, 1)[0]

    def read16(self, address):
        return self._read(address, 16, 1)[0]

    def read8(self, address):
        return self._read(address, 8, 1)[0]

    def write32(self, address, value):
        self._write(address, 32, [value])

    def write8(self, address, value):
        self._write(address, 8, [value])

    def read_memory_block8(self, address, size):
        out, start, end = b"", address & ~3, (address + size + 3) & ~3
        for at in range(start, end, 4 * BLOCK):
            words = self._read(at, 32, min(BLOCK, (end - at) // 4))
            out += struct.pack("<%dI" % len(words), *words)
        return list(out[address - start:address - start + size])

    def write_memory_block8(self, address, data):
        data, at = bytes(data), 0
        while at < len(data):
            left, here = len(data) - at, address + at
            if here & 3 or left < 4:                    # up to the next whole word, or the last odd bytes
                n = min(left, 4 - (here & 3))
                self._write(here, 8, data[at:at + n])
            else:
                n = min(left // 4, BLOCK) * 4
                self._write(here, 32, struct.unpack_from("<%dI" % (n // 4), data, at))
            at += n

    def reset_and_halt(self):
        self.do("reset halt")
        state = self.do("[target current] curstate")
        if state != "halted":
            raise ProbeError("the board did not stop after its reset: " + state)

    def write_core_register(self, name, value):
        self.do("reg %s 0x%x" % ({"sp": "msp"}.get(name, name), value))

    def resume(self):
        self.do("resume")

    def reset(self):
        self.do("reset run")

    def close(self):
        self.wire.close()


def service_running():
    return bool(shutil.which("systemctl")) and subprocess.run(["systemctl", "is-active", "--quiet", "yy1"]).returncode == 0


def connect():
    """(target, function that closes the connection)"""
    host = os.environ.get("YY1_PROBE", "")
    if not host:
        try:
            import pyocd  # noqa: F401
        except ImportError:
            host = "127.0.0.1"
    if host:
        if not re.fullmatch(r"[\w.-]+(:\d+)?", host):
            raise ProbeError("YY1_PROBE must be a host, or host:port")
        if service_running():
            raise ProbeError("the control service is using the board. First: sudo systemctl stop yy1")
        name, _, port = host.partition(":")
        target = OpenOcd(name, int(port or PORT))
        return target, target.close
    import logging

    from pyocd.core.helpers import ConnectHelper
    logging.disable(logging.WARNING)
    session = ConnectHelper.session_with_chosen_probe(blocking=False, return_first=True, options=dict(
        target_override="cortex_m", connect_mode="attach", resume_on_disconnect=False, auto_unlock=False, frequency=2000000, no_config=True))
    if session is None:
        raise ProbeError("Debug Probe not found on USB. To go through the Pi, see tools/bench/probe.py")
    session.open()
    return session.target, session.close
