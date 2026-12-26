"""Fill Machine / Setup from the calibration in a backup of NeoDen's firmware.

    python -m yy1.import_stock backup/stock-.../yy1-stock-a.bin [--config /etc/yy1.toml] [--data DIR]

Nothing moves. The result is marked as unchecked, and jobs stay locked until a person has checked two slots
with the down-camera (Setup.check). What each number means was read from NeoDen's code: docs/STOCK_SETTINGS.md.
"""
import argparse
import struct
from pathlib import Path

from .config import load
from .setup import Setup
from .store import write_json

SETTINGS = 0x4000                # from the start of flash
SHIFT = (-3.0, 2.0)              # stock position + SHIFT = ours; worked out from where both zero, so check it
mm = lambda v: v / 1e5


def read(flash):
    """{key: value} in our coordinates, and {slot: why not}."""
    s = flash[SETTINGS:SETTINGS + 2200]
    if len(s) != 2200:
        raise ValueError("this is not a full copy of the flash")
    at = lambda offset, n: [mm(v) for v in struct.unpack_from("<%di" % n, s, offset)]
    ours = lambda x, y: (round(x + SHIFT[0], 3), round(y + SHIFT[1], 3))
    values, left_out = {}, {}

    def put(name, xy):
        values[name + ".X"], values[name + ".Y"] = (round(v, 3) for v in xy)

    n1x, n1y, n2x, n2y, nx, ny, c1x, c1y, c2x, c2y, bx, by, wx, wy = at(0x7D0, 14)
    depth = s[0x7D0 + 0x3C] / 10
    if not (15 < n1x - n2x < 27 and 10 < depth <= 20.3 and abs((c1x - n1x) - (c2x - n2x)) < .5):
        raise ValueError("the stored calibration doesn't look right")
    put("head1", (-n1x, -n1y))
    put("head2", (-n2x, -n2y))
    put("needle_offset", (-nx, -ny))
    put("up_camera", ours((c1x - n1x + c2x - n2x) / 2, (c1y - n1y + c2y - n2y) / 2))
    put("board_origin", ours(bx, by))
    # NeoDen sends the head to one place for both nozzles. Halfway between them puts each nozzle 10.5 mm to one side.
    put("waste", ours(wx - (n1x + n2x) / 2, wy - (n1y + n2y) / 2))
    values["touch_depth"] = depth    # "Nozzle Height Datum"; job heights count up from here, on feeders and on the board
    values["board_height"] = 0

    tapes = [s[20 * i:20 * i + 20] for i in range(52)]
    for slot, t in enumerate(tapes, 1):
        if sum(o[:16] == t[:16] for o in tapes) > 1:
            left_out[slot] = "never set up: it shares its position with another slot"
            continue
        x, y, hx, hy = (mm(v) for v in struct.unpack_from("<4i", t))
        values.update({"%d.%s" % (slot, k): v for k, v in zip(("x", "y", "hole_x", "hole_y"), ours(x, y) + ours(hx, hy))})
        values["%d.drag" % slot] = t[16] if slot <= 26 else -t[16]
        values["%d.angle" % slot] = (t[17] * 90 + 180) % 360 - 180
        values["%d.surface" % slot] = 0
    tray = s[1040:1060]
    values["53.x"], values["53.y"] = ours(*(mm(v) for v in struct.unpack_from("<2i", tray)))
    values["53.pitch_x"] = values["53.pitch_y"] = struct.unpack_from("<H", tray, 14)[0] / 100
    values["53.angle"], values["53.surface"] = (tray[10] * 90 + 180) % 360 - 180, 0
    values["53.columns"], values["53.rows"] = tray[11], tray[12]
    return values, left_out


def fill(setup, flash):
    """Put the values into an empty setup, unchecked. Returns {slot: why it was left out}."""
    values, left_out = read(flash)
    cfg = setup.cfg
    counts = values.pop("53.columns"), values.pop("53.rows")
    if 53 in cfg.feeders and cfg.feeders[53].kind != "tape" and (cfg.feeders[53].columns, cfg.feeders[53].rows) != counts:
        left_out[53] = "the settings file has another number of rows or columns than NeoDen's %d x %d" % counts
    nx, ny = values["needle_offset.X"], values["needle_offset.Y"]
    for slot in range(1, 53):
        if "%d.x" % slot not in values:
            continue
        points = [("the needle", values["%d.hole_x" % slot] - nx, values["%d.hole_y" % slot] - ny)]
        points += [("nozzle %d" % n, values["%d.x" % slot] - values["head%d.X" % n], values["%d.y" % slot] - values["head%d.Y" % n]) for n in (1, 2)]
        far = [who for who, x, y in points if not (0 <= x <= cfg.x_max and 0 <= y <= cfg.y_max)]
        if far:
            left_out[slot] = "out of reach for " + " and ".join(far)
    known = {key for key, *_ in setup.steps}
    saved = {k: v for k, v in values.items() if k in known and not (k.split(".")[0].isdigit() and int(k.split(".")[0]) in left_out)}
    setup.fill(saved)
    return {slot: why for slot, why in sorted(left_out.items()) if slot in cfg.feeders}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("backup")
    parser.add_argument("--config")
    parser.add_argument("--data", default=str(Path.home() / ".config" / "yy1"))
    args = parser.parse_args()
    setup = Setup(load(args.config), args.data)
    if setup.saved:
        old = setup.path.with_suffix(".before-import.json")
        write_json(old, {**setup.saved, "layout": setup.layout()})
        print("Kept the old measurements in", old)
    left_out = fill(setup, Path(args.backup).read_bytes())
    print("%d values filled in, not checked yet" % len(setup.saved))
    for slot, why in left_out.items():
        print("  slot %d left out: %s" % (slot, why))
    print("Still to enter: " + (", ".join(setup.missing()) or "nothing"))


if __name__ == "__main__":
    main()
