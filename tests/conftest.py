import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from yy1.config import Config
from yy1.machine import Machine
from yy1.sim import SimBoard, SimCamera, SimWorld

EXAMPLE = (Path(__file__).resolve().parents[1] / "examples" / "nrf9151.csv").read_text()


class Rig:
    def __init__(self, speed=200, caps=("stop", "watchdog"), seed=1, cfg=None, stock_camera=False):
        self.cfg = cfg or Config()
        self.codes = []
        self.world = SimWorld(self.cfg, speed, seed)
        self.board = SimBoard(self.world, caps)
        self.machine = Machine(self.cfg, self.board, None if stock_camera else SimCamera(self.board),
                               self.codes.append)

    def ready(self):
        self.machine.arm(self.codes[-1])
        self.machine.home()
        return self


def wait_for(check, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def make_rig():
    rigs = []

    def make(**kw):
        rigs.append(Rig(**kw))
        return rigs[-1]
    yield make
    for rig in rigs:
        rig.machine.close()


def confirm_example(loading):
    for slot, part, footprint in [(1, "100nF", "0603"), (27, "10k", "0603"), (53, "nRF9151", "LGA-NRF9151")]:
        loading.set(slot, part, footprint)
