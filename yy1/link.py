"""Line protocol to the main board.

The commands are the Quis03/neodenyy1 G-code dialect. Every command ends in
`COMPLETE` or `error: ...`. Our firmware adds two things the fork lacks:

  M115          -> `ok FIRMWARE:<name> CAPS:<comma list>` then COMPLETE
  0x18 (CAN)    stop now, even in the middle of a move. Position is lost.
  0x05 (ENQ)    heartbeat. With the `watchdog` capability the board stops
                itself when it has heard nothing for a second.

A line may end in *HH, a checksum, if the board lists `checksum`.
"""
import functools
import operator
import re
import select
import socket
import threading
import time

STOP = b"\x18"
HEARTBEAT = b"\x05"


# What our main-board firmware can do. The service needs all of it: the two are installed together.
FEATURES = frozenset("stop watchdog shaper upcam downcam shapes view holder checksum health screen back guard valve ask peel".split())


class LinkError(Exception):
    """The board refused a command, or did not answer."""


class Link:
    simulated = False
    lost = False

    def resync(self):
        """Get back in step after a break, or raise LinkError."""

    def command(self, line, timeout=60.0):
        """Send one line, return the reply lines before COMPLETE."""
        raise NotImplementedError

    def realtime(self, byte):
        """Send one byte without waiting for the command in progress."""
        raise NotImplementedError

    def show_marks(self, marks):
        """Only the simulator draws the marks a job looks for."""

    def close(self):
        pass

    def capabilities(self):
        self.firmware = None
        for line in self.command("M115", timeout=5.0):
            version = re.search(r"FIRMWARE:yy1fw-([0-9.]+)\b", line)
            if version:
                self.firmware = version[1]
            match = re.search(r"CAPS:(\S*)", line)
            if match:
                return {c for c in match.group(1).split(",") if c}
        return set()


class SerialLink(Link):
    def __init__(self, port, baud=115200, serial_obj=None):
        if serial_obj is None:
            import serial
            serial_obj = serial.Serial(port, baud, timeout=0.1, write_timeout=2)
        self._serial = serial_obj
        self._command_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._lost = False
        self._checksums = False

    @property
    def lost(self):
        """True when replies can no longer be trusted. Only resync() clears it."""
        return self._lost

    def capabilities(self):
        caps = super().capabilities()
        self._checksums = "checksum" in caps
        return caps

    def command(self, line, timeout=60.0):
        if "\n" in line or "\r" in line or "*" in line or len(line) > 240:
            raise LinkError("bad command line")
        with self._command_lock:
            if self._lost:
                raise LinkError("link out of step after a timeout")
            if self._checksums:
                line += "*%02X" % functools.reduce(operator.xor, line.encode("ascii"), 0)
            for _ in range(3):
                try:
                    return self._exchange(line, timeout)
                except LinkError as error:
                    if str(error) != "bad checksum":      # damaged on the way, so nothing was done: send it again
                        raise
            raise LinkError("commands keep arriving damaged")

    def _exchange(self, line, timeout):
        try:
            self._serial.reset_input_buffer()
            with self._write_lock:
                self._serial.write(line.encode("ascii") + b"\n")
            replies, buffer = [], b""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                buffer += self._serial.read(max(1, self._serial.in_waiting))
                while b"\n" in buffer:
                    raw, buffer = buffer.split(b"\n", 1)
                    text = raw.decode("ascii", "replace").strip()
                    if text == "COMPLETE":
                        return replies
                    if text.startswith("error:"):
                        raise LinkError(text[6:].strip())
                    if text:
                        replies.append(text)
        except OSError as error:
            self._lost = True
            raise LinkError("connection lost: %s" % error) from error
        # A late reply would be taken for the next command's answer.
        self._lost = True
        raise LinkError("no reply to %r within %gs" % (line, timeout))

    def resync(self):
        """Start afresh after a break. Stops the machine: nobody knows what it was told last."""
        with self._command_lock:
            try:
                self._reopen()
                with self._write_lock:
                    self._serial.write(STOP + b"\n")         # the line end also finishes half a command
                quiet = time.monotonic() + 0.4
                while time.monotonic() < quiet:
                    self._serial.read(max(1, self._serial.in_waiting))
                self._serial.reset_input_buffer()
            except OSError as error:
                raise LinkError("connection lost: %s" % error) from error
            self._lost = False
        try:
            self.command("M114", timeout=1.0)
        except LinkError:
            self._lost = True
            raise

    def _reopen(self):
        pass

    def realtime(self, byte):
        with self._write_lock:
            self._serial.write(byte)

    def close(self):
        self._serial.close()


class SocketPort:
    """A network port that looks like a serial port. OpenOCD offers the board's mailbox this way."""

    def __init__(self, host, port):
        self.address, self._socket = (host, port), None

    def open(self):
        self.close()
        self._socket = socket.create_connection(self.address, timeout=2)
        self._socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def _connected(self):
        if not self._socket:
            raise OSError("not connected")
        return self._socket

    in_waiting = 4096

    def read(self, size, wait=0.05):
        s = self._connected()
        try:
            if not select.select([s], [], [], wait)[0]:
                return b""
            data = s.recv(size)
        except ValueError as error:                        # closed by another thread just now
            raise OSError("connection closed") from error
        if not data:
            raise OSError("closed by OpenOCD")
        return data

    def write(self, data):
        self._connected().sendall(data)

    send = write

    def reset_input_buffer(self):
        while self.read(4096, 0):
            pass

    def close(self):
        if self._socket:
            self._socket.close()
            self._socket = None


class ProbeLink(SerialLink):
    """The main board through its debug pads: OpenOCD passes the firmware's mailbox to two local ports."""
    COMMANDS, SCREEN, CONTROL = 9001, 9002, 6666

    def __init__(self, host="127.0.0.1", ports=None):
        self.host = host
        self.commands, self.screen, self.control = ports or (self.COMMANDS, self.SCREEN, self.CONTROL)
        super().__init__(None, serial_obj=SocketPort(host, self.commands))
        self._lost = True                                  # until the first resync()

    def openocd(self, *lines):
        """OpenOCD's own command port. Only fixed lines from this class are ever sent there."""
        with socket.create_connection((self.host, self.control), timeout=15) as s:     # searching all the memory takes seconds
            for line in lines:
                s.sendall(line.encode() + b"\x1a")
                answer = b""
                while not answer.endswith(b"\x1a"):
                    got = s.recv(4096)
                    if not got:
                        raise OSError("OpenOCD closed the connection")
                    answer += got

    def _reopen(self):
        # Look for the mailbox again: the board may have restarted, or been switched off.
        self.openocd("catch {rtt stop}", 'rtt setup 0x20000000 131072 "SEGGER RTT"', "catch {rtt start; rtt polling_interval 10}")
        self._serial.open()
