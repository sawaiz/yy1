"""From switching on until the Pi is there, and what happens when it goes away. The real firmware core, a simulated
touchscreen, and a stand-in for OpenOCD between them and the real Pi service."""
import os
import select
import socket
import subprocess
import threading
import time

import pytest
from conftest import wait_for
from fw import FIRMWARE, Firmware

from yy1 import touchscreen as t
from yy1.config import Config
from yy1.display import ScreenService
from yy1.jobs import JobRunner
from yy1.link import LinkError, ProbeLink
from yy1.loading import Loading
from yy1.core import MachineError
from yy1.machine import Machine
from yy1.panel import Panel

KEY = {name: int(number) for number, name in t.MAP["keys"].items()}
PAGE = t.MAP["pages"]


@pytest.fixture(scope="session", autouse=True)
def build():
    subprocess.run(["make", "-s", "host"], cwd=FIRMWARE, check=True)


@pytest.fixture
def fw(tmp_path):
    made = []

    def make(**options):
        made.append(Firmware(tmp_path, screen=True, **options))
        return made[-1]
    yield make
    for f in made:
        f.close()


def says(f, name, text):
    """The main board's text is byte for byte what the Pi would send for the same words."""
    data = t.encode(name, text)
    return f.screen.read(t.LIVE[name]["address"], len(data) // 2) == data


def lamp(f, name):
    return int.from_bytes(f.screen.read(t.LIVE["lamp_" + name]["address"], 1), "big")


class OpenOCD:
    """Passes the firmware's two streams to network ports, and answers on the control port."""

    def __init__(self, f):
        self.files = [os.open(p, os.O_RDWR | os.O_NOCTTY) for p in (f.port, f.pi_screen)]
        self.asked, self.running, self.cut = [], True, False
        self.servers = [socket.create_server(("127.0.0.1", 0)) for _ in range(3)]
        self.ports = tuple(s.getsockname()[1] for s in self.servers)
        for server, file in zip(self.servers, self.files + [None]):
            threading.Thread(target=self.serve, args=(server, file), daemon=True).start()

    def serve(self, server, file):
        server.settimeout(.1)
        while self.running:
            try:
                wire, _ = server.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with wire:
                self.carry(wire, file)

    def carry(self, wire, file):
        while self.running:
            ready = select.select([wire] + ([file] if file else []), [], [], .05)[0]
            if self.cut:
                return
            try:
                if wire in ready:
                    data = wire.recv(4096)
                    if not data:
                        return
                    if file:
                        os.write(file, data)
                    else:
                        self.asked.append(data)
                        wire.sendall(b"\x1a")
                if file in ready:
                    wire.sendall(os.read(file, 4096))
            except OSError:
                return

    def close(self):
        self.running = False
        for s in self.servers:
            s.close()


@pytest.fixture
def pi(fw, tmp_path):
    """The Pi service on the real firmware. Call it to start the Pi; it can be cut off and come back."""
    closing = []

    def start(f):
        o = OpenOCD(f)
        link = ProbeLink(ports=o.ports)
        link.resync()
        link.capabilities()
        machine = Machine(Config(calibrated=True, settle_s=0), link)
        jobs = JobRunner(machine)
        panel = Panel(machine, jobs, Loading(machine.cfg), t.Touchscreen(None), "http://yy1.local", "", "Our firmware")
        service = ScreenService(panel, machine, "127.0.0.1", link.screen, again=.3)
        closing.extend([service, machine, o])
        return o, machine, service
    yield start
    for c in closing:
        c.close()


# ---- before the Pi is there

def test_start_page_comes_up_by_itself(fw):
    f = fw(speed=5)
    assert wait_for(lambda: f.screen.page == PAGE["start"], 5)
    assert f.screen.fast                                      # it also raised the display's speed
    for name, text in (("boot_headline", "Starting the controller"), ("boot_board", "Ready"), ("boot_needle", "Up"), ("boot_part", "None held"),
                       ("boot_camera", "Not heard yet"), ("boot_controller", "Waiting for the Pi"),
                       ("boot_version", "Firmware 0.10, last start: host"),
                       ("boot_advice", "This usually takes a minute or two. Nothing moves until it's ready.")):
        assert says(f, name, text), name
    assert (lamp(f, "headline"), lamp(f, "board"), lamp(f, "controller")) == (0, 1, 0)
    assert wait_for(lambda: says(f, "boot_time", "0:20"), 8)  # it counts
    f("M114")
    assert f.replay()[0] == []                                # and nothing has moved


def test_start_page_says_how_far_the_pi_is(fw):
    f = fw(speed=60)
    f("M851 S1")
    assert wait_for(lambda: says(f, "boot_controller", "Pi is on, starting its software"), 3)
    f("M851 S2")
    assert wait_for(lambda: says(f, "boot_headline", "Setup isn't finished"), 3)
    assert wait_for(lambda: says(f, "boot_controller", "Needs its settings file"), 3)     # the lines are sent one by one
    with pytest.raises(LinkError):
        f("M851 S3")


def test_a_pi_that_never_comes(fw):
    f = fw(speed=100)
    assert wait_for(lambda: says(f, "boot_headline", "The controller isn't answering"), 6)
    assert wait_for(lambda: says(f, "boot_advice", "Check the Raspberry Pi's power and its green light."), 2) and lamp(f, "controller") == 2


def test_display_that_starts_late_or_restarts(fw):
    f = fw(speed=5)
    f.screen.power(0)
    time.sleep(.3)
    f.screen.power(1)
    assert wait_for(lambda: f.screen.page == PAGE["start"] and says(f, "boot_board", "Ready"), 5)
    f.screen.power(0)                                         # forgets everything, including its speed
    time.sleep(.4)
    f.screen.power(1)
    assert wait_for(lambda: f.screen.page == PAGE["start"] and says(f, "boot_board", "Ready"), 5)
    assert "screen-lost" in " ".join(f("M122"))


def test_no_display_at_all_does_no_harm(tmp_path):
    f = Firmware(tmp_path, speed=100)
    try:
        assert f("G28") == [] and f("G0 X10") == []
        with pytest.raises(LinkError, match="display not answering"):
            f("M850 S1")
    finally:
        f.close()


def test_stop_and_all_off_on_the_start_page(fw):
    f = fw(speed=1, start="400,400,20")
    assert wait_for(lambda: f.screen.page == PAGE["start"], 5)
    threading.Timer(.6, f.screen.press, [KEY["stop"]]).start()
    with pytest.raises(LinkError, match="stopped"):
        f("G28", timeout=10)
    f("M114")
    assert any(f.power.values()) if f.replay() else False     # a stop keeps the motors powered
    f.screen.press(KEY["all_off"])
    time.sleep(.3)
    f("M114")
    f.replay()
    assert not any(f.power.values())
    log = " ".join(f("M122"))
    assert "stop 1" in log and "all-off" in log


# ---- damaged lines

def test_checksums(fw):
    f = fw(speed=100)
    assert f.link.capabilities() >= {"checksum"}
    assert f("M114")                                          # now sent with one
    f.link._checksums = False
    f.link._serial.write(b"M810 A0 S1*00\n")
    assert f.link._serial.readline() == b"error: bad checksum\n"
    f("M114")
    assert f.replay()[0] == []


# ---- with the Pi

def test_the_pi_takes_the_screen_and_gives_it_back(fw, pi):
    f = fw(speed=4, start="400,400,20")
    o, machine, service = pi(f)
    assert wait_for(lambda: f.screen.page == PAGE["empty"], 8), f.screen.page
    assert b"rtt start" in b"".join(o.asked)
    f.screen.press(KEY["arm"])                                # a tap reaches the Pi
    assert wait_for(lambda: machine.armed, 3)
    machine.home()
    assert machine.homed
    f.screen.press(KEY["stop"])                               # stops the board and the Pi
    assert wait_for(lambda: not machine.armed and not machine.homed, 3)
    assert wait_for(lambda: f.screen.page == PAGE["stopped"], 3)
    service.close()
    assert wait_for(lambda: f.screen.page == PAGE["start"], 4)
    assert wait_for(lambda: says(f, "boot_controller", "Connected"), 3)


def test_pi_gone_and_back(fw, pi):
    f = fw(speed=4, start="400,400,20")
    o, machine, _ = pi(f)
    assert wait_for(lambda: f.screen.page == PAGE["empty"], 8)
    machine.arm_by_person("in a test")
    machine.home()
    o.cut = True                                              # as if the Pi froze
    assert wait_for(lambda: f.screen.page == PAGE["start"], 4)
    assert wait_for(lambda: says(f, "boot_headline", "Connection to the Pi lost"), 2)
    assert says(f, "boot_advice", "The YY1 finished its move and waits here for the Pi.")
    assert wait_for(lambda: not machine.connected and not machine.armed, 3)
    with pytest.raises(MachineError):
        machine.home()
    o.cut = False
    assert wait_for(lambda: machine.connected, 8)
    assert wait_for(lambda: f.screen.page in (PAGE["empty"], PAGE["stopped"]), 8)
    assert not machine.homed and not machine.armed            # a person decides what happens next
    machine.arm_by_person("in a test")
    machine.home()
    log = " ".join(machine.link.command("M122"))
    assert "host-lost 1" in log and "host-back" in log


def test_stop_on_the_screen_works_when_the_pi_is_frozen(fw):
    f = fw(speed=1, start="400,400,20")
    assert wait_for(lambda: f.screen.page == PAGE["start"], 5)
    f("M850 S1")                                              # lent, but nobody is reading
    threading.Timer(.6, f.screen.press, [KEY["stop"]]).start()
    began = time.monotonic()
    with pytest.raises(LinkError, match="stopped"):
        f("G28", timeout=10)
    assert time.monotonic() - began < 1.2


def test_everything_goes_off_when_nobody_comes_back(fw):
    f = fw(speed=50, abandon=100000)
    f("G28")
    f("M800 P1 V1")
    f.link.realtime(b"\x05")                                  # then silence; a question would count as a sign of life

    f.replay()
    assert any(f.power.values())
    assert wait_for(lambda: f.replay() and not any(f.power.values()), 12)
    f("M114")
    assert not any({o: on for _, o, on in f.replay()[1]}.values())
    with pytest.raises(LinkError, match="not homed"):
        f("G0 X5")


def test_board_restart_is_noticed(fw, pi, monkeypatch):
    import yy1.machine as m
    monkeypatch.setattr(m, "HEALTH_S", .3)
    f = fw(speed=4, start="400,400,20")
    _, machine, _ = pi(f)
    machine.arm_by_person("in a test")
    machine.home()
    assert wait_for(lambda: machine.board.get("homed") == "1", 4)
    real = machine.link.command
    monkeypatch.setattr(machine.link, "command", lambda line, timeout=60: ["ok UP:0 RESET:watchdog HOMED:0"] if line == "M122" else real(line, timeout))
    assert wait_for(lambda: not machine.armed and not machine.homed, 3)
    assert "restarted (watchdog)" in machine.stopped


def test_the_pi_follows_what_the_board_switched_off(fw, pi):
    """Otherwise it never switches the pump on again, and goes on holding a part that has dropped."""
    f = fw(speed=4, start="400,400,20")
    _, machine, _ = pi(f)
    machine.arm_by_person("in a test")
    machine.home()
    machine.actuate("pump", True)
    machine.actuate("vacuum1", True)
    machine.held[1] = {"feeder": 1, "feeder_angle": 0, "measured": None, "check_vacuum": False, "big": False, "tray": None}
    machine._health()
    assert machine.held[1] and machine.actuators["pump"]
    real = machine.link.command

    def off(line, timeout=60):
        return [r.replace("PUMP:1", "PUMP:0").replace("VAC1:1", "VAC1:0") for r in real(line, timeout)]
    machine.link.command = off
    machine._health()
    assert machine.held[1] is None and not machine.actuators["pump"] and not machine.actuators["vacuum1"]


def test_a_rested_nozzle_needs_a_new_look(fw, pi):
    f = fw(speed=4, start="400,400,20")
    _, machine, _ = pi(f)
    machine.arm_by_person("in a test")
    machine.home()
    machine.actuate("vacuum1", True)
    machine.held[1] = {"feeder": 1, "feeder_angle": 0, "measured": {"x": 0}, "check_vacuum": False, "big": False, "tray": None}
    real = machine.link.command
    machine.link.command = lambda line, timeout=60: [r.replace("TURN:1", "TURN:0") for r in real(line, timeout)]
    machine._health()
    assert machine.held[1]["measured"] is None
    with pytest.raises(MachineError, match="may have turned"):
        machine.place(1, 5, 5)


def test_a_slow_health_check_does_not_stop_the_heartbeat(fw, pi, monkeypatch):
    import yy1.machine as m
    monkeypatch.setattr(m, "HEALTH_S", .3)
    f = fw(speed=4, start="400,400,20")
    _, machine, _ = pi(f)
    real, beats = machine.link.realtime, []
    machine.link.realtime = lambda byte: (beats.append(time.monotonic()), real(byte))
    machine._health = lambda: time.sleep(3)
    began = time.monotonic()
    while time.monotonic() - began < 4:
        time.sleep(.1)
    assert max(b - a for a, b in zip(beats, beats[1:])) < .8


def test_nobody_can_arm_a_board_that_is_not_there(fw, pi):
    f = fw(speed=4, start="400,400,20")
    _, machine, _ = pi(f)
    machine._link_down("in a test")
    with pytest.raises(MachineError, match="isn't answering"):
        machine.arm_by_person("in a test")


@pytest.mark.parametrize("head", [1, 2])
def test_disconnected_part_after_rotation_rests(fw, head):
    from test_touchscreen import text_on
    f = fw(speed=150, fault="held%d" % head)
    f("M800 P1 V1 W1")
    f.link.realtime(b"\x05")
    assert wait_for(lambda: "Vacuum off in" in text_on(f.screen, "boot_controller"), 30)     # 2 s on a quiet computer, 8 s on a busy one
    # The host may simulate fewer than 150 seconds per wall second under load.
    # Check the firmware clock through the trace, separately from the wall timeout.
    assert wait_for(lambda: f.replay() and f.power.get(3) == 0, 15)
    assert "%d held" % head in text_on(f.screen, "boot_part")
    assert "%d empty" % (3 - head) in text_on(f.screen, "boot_part")
    assert "Vacuum off in" in text_on(f.screen, "boot_controller")
    assert wait_for(lambda: text_on(f.screen, "boot_controller") == "No answer", 30), text_on(f.screen, "boot_controller")
    f("M114")  # flush trace after automatic shutoff
    outputs = f.replay()[1]
    on = next(t for t, o, enabled in outputs if o == head and enabled)
    off = next(t for t, o, enabled in outputs if o == head and not enabled and t > on)
    rest = next(t for t, group, enabled in f.power_log if group == 3 and not enabled and t > on)
    assert rest - on == pytest.approx(300, abs=1)
    assert off - on == pytest.approx(900, abs=2)
