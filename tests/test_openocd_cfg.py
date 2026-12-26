"""The order that keeps OpenOCD 0.12 from crashing on a real chip."""
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_polling_is_set_only_after_the_mailbox_is_found():
    lines = [l.strip() for l in (ROOT / "tools/pi/openocd.cfg").read_text().splitlines()]
    assert not any(l.startswith("rtt polling_interval") for l in lines)
    assert "catch {rtt start; rtt polling_interval 10}" in (ROOT / "yy1/link.py").read_text()
