"""The serial link against a fake firmware on a pseudo-terminal."""
import os
import threading
import tty

import pytest

from yy1.link import STOP, LinkError, SerialLink


@pytest.fixture
def wire():
    master, slave = os.openpty()
    tty.setraw(master)
    tty.setraw(slave)
    link = SerialLink(os.ttyname(slave))
    seen, replies = [], {}

    def firmware():
        buffer = b""
        while True:
            try:
                data = os.read(master, 100)
            except OSError:
                return
            if STOP in data:
                seen.append(STOP)
                os.write(master, b"error: stopped\r\n")
                data = data.replace(STOP, b"")
            buffer += data
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                seen.append(line)
                os.write(master, replies.get(line, b"COMPLETE\r\n"))
    threading.Thread(target=firmware, daemon=True).start()
    yield link, seen, replies
    link.close()
    os.close(slave)


def test_replies_and_errors(wire):
    link, seen, replies = wire
    replies[b"M114"] = b"ok X:1.0000 Y:2.0000\r\nCOMPLETE\r\n"
    replies[b"G0 X999"] = b"error: X out of range\r\n"
    assert link.command("M114") == ["ok X:1.0000 Y:2.0000"]
    with pytest.raises(LinkError, match="X out of range"):
        link.command("G0 X999")
    assert link.command("G28") == []


def test_capabilities(wire):
    link, _, replies = wire
    assert link.capabilities() == set()      # the fork just says COMPLETE
    replies[b"M115"] = b"ok FIRMWARE:yy1 CAPS:stop,watchdog\r\nCOMPLETE\r\n"
    assert link.capabilities() == {"stop", "watchdog"}


def test_stop_byte_cuts_into_a_command(wire):
    link, seen, replies = wire
    replies[b"G0 X300"] = b""                # still moving, no reply yet
    threading.Timer(0.3, link.realtime, [STOP]).start()
    with pytest.raises(LinkError, match="stopped"):
        link.command("G0 X300", timeout=5)


def test_timeout_poisons_the_link(wire):
    link, _, replies = wire
    replies[b"G28"] = b""
    with pytest.raises(LinkError, match="no reply"):
        link.command("G28", timeout=0.3)
    with pytest.raises(LinkError, match="out of step"):
        link.command("M114")


def test_no_line_injection(wire):
    with pytest.raises(LinkError):
        wire[0].command("M114\nG28")
