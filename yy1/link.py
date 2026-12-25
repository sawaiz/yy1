"""Line protocol to the main board.

The commands are the Quis03/neodenyy1 G-code dialect. Every command ends in
`COMPLETE` or `error: ...`. Our firmware adds two things the fork lacks:

  M115          -> `ok FIRMWARE:<name> CAPS:<comma list>` then COMPLETE
  0x18 (CAN)    stop now, even in the middle of a move. Position is lost.
  0x05 (ENQ)    heartbeat. With the `watchdog` capability the board stops
                itself when it has heard nothing for a second.
"""
import re
import threading

STOP = b"\x18"
HEARTBEAT = b"\x05"


class LinkError(Exception):
    """The board refused a command, or did not answer."""


class Link:
    simulated = False

    def command(self, line, timeout=60.0):
        """Send one line, return the reply lines before COMPLETE."""
        raise NotImplementedError

    def realtime(self, byte):
        """Send one byte without waiting for the command in progress."""
        raise NotImplementedError

    def close(self):
        pass

    def capabilities(self):
        for line in self.command("M115", timeout=5.0):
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

    def command(self, line, timeout=60.0):
        import time
        if "\n" in line or "\r" in line or len(line) > 250:
            raise LinkError("bad command line")
        with self._command_lock:
            if self._lost:
                raise LinkError("link out of step after a timeout; restart the service")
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
            # A late reply would be taken for the next command's answer.
            self._lost = True
            raise LinkError("no reply to %r within %gs" % (line, timeout))

    def realtime(self, byte):
        with self._write_lock:
            self._serial.write(byte)

    def close(self):
        self._serial.close()
