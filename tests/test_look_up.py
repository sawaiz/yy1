"""Raw looks with the up-camera: the baseline before the camera is opened."""
import pytest

from yy1.machine import MachineError

CAPS = ("stop", "watchdog", "upcam")


def test_an_empty_nozzle_shows_the_reflection_and_then_nothing(make_rig):
    m = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready().machine
    seen = m.look_up(1, (60, 105, 140))
    assert [sorted(l) for l in seen["looks"]] == [["size", "threshold", "turn", "x", "y"], ["nothing", "threshold"], ["nothing", "threshold"]]
    assert seen["vacuum"] is False
    x, y = m.cfg.up_camera
    ox, oy = m.cfg.nozzle_offsets[2]
    m.look_up(2, (140,), wide=False, turn=45, off_x=2, off_y=-1)
    assert (m.position["X"], m.position["Y"], m.position["J"]) == pytest.approx((x + 2 - ox, y - 1 - oy, 45))
    assert m.position["Z"] == 0


@pytest.mark.parametrize("ask", [dict(nozzle=3), dict(nozzle=1, thresholds=()), dict(nozzle=1, thresholds=(0,)),
                                 dict(nozzle=1, thresholds=(256,)), dict(nozzle=1, off_x=6), dict(nozzle=1, turn=float("nan"))])
def test_senseless_looks_are_refused_before_anything_moves(make_rig, ask):
    m = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready().machine
    before = dict(m.position)
    with pytest.raises((MachineError, ValueError)):
        m.look_up(**ask)
    assert m.position == before


def test_it_needs_arming_and_switches_the_light_off_after_a_fault(make_rig):
    rig = make_rig(speed=5000, caps=CAPS, stock_camera=True).ready()
    sent, real = [], rig.machine.camera.send

    def send(line):
        sent.append(line)
        return ["odd"] if line.startswith("M820") else real(line)
    rig.machine.camera.send = send
    with pytest.raises(MachineError, match="up-camera"):
        rig.machine.look_up(1, (140,))
    assert sent[-1] == "M821"
    rig.machine.disarm()
    with pytest.raises(MachineError):
        rig.machine.look_up(1)


def test_the_camera_gets_its_pause_after_an_answer_but_not_after_silence(monkeypatch):
    """The real one ignores a request that comes too soon after an answer: every second look was lost."""
    from yy1 import upcam
    from yy1.config import Config
    now, free = [0.0], [0.0]
    monkeypatch.setattr(upcam.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(upcam.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))

    def send(line):
        if now[0] < free[0]:
            now[0] += 1.5
            return ["ok NONE"]
        now[0] += .2
        if "S200" in line:
            return ["ok NONE"]
        free[0] = now[0] + .8
        return ["ok X:12000 Y:12000 W:16940 H:15540 A:0"]
    cam = upcam.StockUpCamera(send, Config())
    assert all(isinstance(cam.look(140, True), dict) for _ in range(4))
    start = now[0]
    assert cam.look(200, True) == "nothing seen" and cam.look(200, True) == "nothing seen"
    assert now[0] - start < 1.5                        # one pause, not two
    cam.look(140, True)
    assert cam.look(140, True, pause=0) == "nothing seen"
