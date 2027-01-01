"""Machine geometry and limits.

All positions are millimetres in the machine frame. X/Y is where the
down-looking camera points; nozzles and needle are offsets from it.

The defaults describe the SIMULATED machine only. The axis ranges come from
the community firmware, everything else is a placeholder that has to be
measured on the real YY1. The service verifies the saved touchscreen
measurements before arming.
"""
import math
import tomllib
from dataclasses import dataclass, field, fields


@dataclass
class Feeder:
    kind: str                 # "tape" or "grid" (tray / strip)
    x: float                  # first pick position
    y: float
    angle: float = 0.0        # part angle as it sits in the feeder
    drag: float = 0.0         # tape: signed needle travel per part, along X
    peel: str = "L"           # tape: peel bank
    columns: int = 1          # grid
    rows: int = 1
    pitch_x: float = 0.0
    pitch_y: float = 0.0
    surface: float = 0.0
    width: float = 8.0        # tape: the widest that fits
    hole_x: float | None = None   # tape: sprocket hole for the needle; None = at the part, as in the simulator
    hole_y: float | None = None

    @property
    def hole(self):
        return (self.x if self.hole_x is None else self.hole_x, self.y if self.hole_y is None else self.hole_y)


# These slots are 15 to 19 mm apart instead of 12, so they should take 12 mm tape. Worked out from the positions in
# NeoDen's calibration: the manual gives no widths. NOT tried with a real tape.
WIDE_SLOTS = (19, 20, 21, 22, 44, 45, 46, 47)


def default_feeders():
    """Placeholder layout: two tape banks and one tray on slot 53."""
    feeders = {}
    for slot in range(1, 27):
        feeders[slot] = Feeder("tape", 20, 20 + 12 * (slot - 1), 0, 4, "L")
    for slot in range(27, 53):
        feeders[slot] = Feeder("tape", 300, 20 + 12 * (slot - 27), 180, -4, "R")
    for slot in WIDE_SLOTS:
        feeders[slot].width = 12.0
    feeders[53] = Feeder("grid", 100, 20, columns=6, rows=1, pitch_x=15, pitch_y=15)
    return feeders


@dataclass
class Config:
    calibrated: bool = False
    x_max: float = 364.0
    y_max: float = 368.0
    park: tuple = (0.0, 360.0)    # where the head waits after homing: at the back, clear of the board
    z_max: float = 20.3
    fastest: tuple = (21000.0, 18000.0)   # mm/min for X and Y at 100 %: about 70 % of where steps were lost. NeoDen: 17800 and 11900
    accel: tuple = (5000.0, 4000.0)       # mm/s2 for X and Y
    turning: tuple = (1000.0, 10000.0)    # nozzles: degrees/s and degrees/s2
    homing: tuple = (10000.0, 4000.0)     # the firmware's own limits; homing runs at the switches with them
    feed_turn: float = 3000.0     # degrees/min, turning a nozzle on the spot
    feed_z: float = 1500.0        # mm/min near contact
    lower_speed: float = 180.0    # mm/s up and down, away from contact
    lower_accel: float = 2500.0   # mm/s2 up and down
    slow_end_mm: float = 2.0      # this close to the lowest point a faster nozzle slows to feed_z
    # Parts tuned on the real machine: footprint -> (slow_end_mm, mm/s near contact, grip_s) instead of the usual ones.
    touchdown: dict = field(default_factory=lambda: {n: (2.0, 25.0, 0.05) for n in ("NRF9151", "LGA-NRF9151")})
    feed_drag: float = 1200.0
    peel_s: float = 0.0           # s from switching the film peeler on to the pull; none, as in NeoDen's firmware
    nozzle_offsets: dict = field(default_factory=lambda: {1: (-45.0, 0.0), 2: (-24.0, 0.0)})
    needle_offset: tuple = (-55.0, 0.0)
    needle_extra: float = 0.2     # mm to pull too far, as NeoDen does: the needle is thinner than the hole
    touch_depth: float = 12.0     # nozzle travel from level to the bed surface
    up_camera: tuple = (60.0, 350.0)
    waste: tuple = (170.0, 350.0)
    board_origin: tuple = (110.0, 100.0)
    board_height: float = 0.0
    pin1: dict = field(default_factory=dict)  # footprint -> verified local x,y from centre
    board_size: tuple = (160.0, 200.0)
    settle_s: float = 0.15
    grip_s: float = 0.3           # whole wait after a valve opens or closes, before the nozzle lifts; NeoDen waits 0.02
    shake_mm: float = 15.0        # NeoDen's quick dip over the waste box: small parts cling to the nozzle with the vacuum off
    shakes: int = 3               # dips before asking a person to take the part off
    max_correction_mm: float = 1.5
    max_correction_deg: float = 20.0
    min_confidence: float = 0.6
    pick_attempts: int = 3
    vision_attempts: int = 2
    # Stock up-camera. With nothing held, the real one still saw things at 105 and below.
    up_thresholds: tuple = (140, 120, 160, 130, 180, 200)
    up_rest_s: float = 0.15       # pause after each answer, or the camera ignores the next request; 0.1 was enough in every look
    size_tolerance_mm: float = 0.6
    # Photo, then go: one photo, judged while the head drives to the board. In doubt it comes back for the full check.
    photo_then_go: bool = True
    exposure_s: float = 0.12      # stand still this long after asking; 0.05 gave 2 wrong photos in 24. NeoDen: 0.03
    doubt_share: float = 0.2      # a part that needs the full check more often than this gets it by default
    doubt_least: int = 10         # photos before that is judged
    agree_looks: int = 3
    agree_looks_small: int = 2    # parts seen in the close view; a third look only if two disagree
    agree_mm: float = 0.08
    agree_deg: float = 1.5
    wide_view_mm: float = 6.0     # longest side above this uses the wide view
    # Board marks, seen by the stock down-camera.
    down_threshold: int = 150     # NeoDen's default: 50 + 2 x 50 %
    mark_search_mm: float = 3.0   # a mark further than this from where it should be is refused
    mark_agree_mm: float = 0.05   # looks at one mark have to agree this well
    mark_fit_mm: float = 0.15     # and the marks with each other
    mark_apart_mm: float = 20.0   # closer marks cannot show a turn
    max_board_turn: float = 3.0   # degrees
    big_part_mm: float = 5.0      # longest side above this always needs vacuum
    reel_spare: int = 5           # warn when a slot has fewer parts than this left over at the end
    # When to suspect a nozzle or feeder. Guesses until there are real numbers.
    warn_miss_rate: float = 0.1   # share of picks missed, or of parts rejected
    warn_offset_mm: float = 0.2   # average distance of parts from the nozzle's centre
    arm_idle_s: float = 0.0       # disarm after this long without use; 0 = only by hand
    # Nozzle holder. Bed position of the gap between places 1 and 2; None = change nozzles by hand.
    holder: tuple | None = None
    holder_feed: float = 960.0    # mm/min while a nozzle is down; NeoDen peaks near 3840
    nozzle_check: str = "ask"     # after each change: "ask" a person to look, or "trust" it
    nozzle_types: tuple = ("CN030", "CN040", "CN065", "CN100", "CN140", "CN220", "CN400")
    part_nozzles: dict = field(default_factory=dict)      # footprint: nozzle, instead of NozzleChange lines
    footprints: dict = field(default_factory=lambda: {
        "0402": (1.0, 0.5), "0603": (1.6, 0.8), "0805": (2.0, 1.25),
        "NRF9151": (12.1, 11.1), "LGA-NRF9151": (12.1, 11.1)})
    # Parts the up-camera sees otherwise than they are: the outline it reports, and the thresholds where that is steady.
    # From 220 up every look answered, the first one too. At 200 and 210 the first look after the light came on was always lost, 1.5 s each time.
    # nRF9151: measured on the real machine (docs/REAL_TESTS.md). Below 185 the reflections in the camera well join in.
    up_looks: dict = field(default_factory=lambda: {
        name: {"size": (11.35, 10.35), "thresholds": (220, 230, 240, 210, 200, 190)} for name in ("NRF9151", "LGA-NRF9151")})
    taught_tolerance_mm: float = 0.35
    feeders: dict = field(default_factory=default_feeders)


def load(path=None):
    cfg = Config()
    if not path:
        return cfg
    with open(path, "rb") as handle:
        data = tomllib.load(handle)
    known = {f.name for f in fields(Config)}
    unknown = set(data) - known
    if unknown:
        raise ValueError("unknown config keys: " + ", ".join(sorted(unknown)))
    for key, value in data.items():
        if key == "calibrated":
            continue  # legacy flag cannot establish that the geometry was measured
        if key == "pin1":
            if not isinstance(value, dict) or any(
                not isinstance(v, list) or len(v) != 2 or any(type(x) not in (int, float) or not math.isfinite(x) for x in v)
                for v in value.values()
            ):
                raise ValueError("pin1 needs X and Y offsets for each footprint")
            value = {k.upper(): tuple(v) for k, v in value.items()}
        elif key == "feeders":
            value = {int(slot): Feeder(**spec) for slot, spec in value.items()}
        elif key == "nozzle_offsets":
            value = {int(n): tuple(xy) for n, xy in value.items()}
        elif key == "footprints":
            value = {**cfg.footprints, **{k.upper(): tuple(v) for k, v in value.items()}}
        elif key == "up_looks":
            for name, look in value.items():
                size, thresholds = look.get("size", ()), look.get("thresholds", ())
                if (len(size) != 2 or not all(type(v) in (int, float) and 0 < v < 30 for v in size)
                        or len(thresholds) < 3 or not all(type(t) is int and 1 <= t <= 255 for t in thresholds)):
                    raise ValueError("up_looks needs a size and at least 3 thresholds from 1 to 255 for each footprint")
            value = {**cfg.up_looks, **{k.upper(): {"size": tuple(v["size"]), "thresholds": tuple(v["thresholds"])} for k, v in value.items()}}
        elif key == "part_nozzles":
            value = {k.upper(): v for k, v in value.items()}
        elif isinstance(value, list):
            value = tuple(value)
        setattr(cfg, key, value)
    if set(cfg.nozzle_offsets) != {1, 2}:
        raise ValueError("nozzle_offsets needs entries 1 and 2")
    if cfg.holder is not None and len(cfg.holder) != 2:
        raise ValueError("holder needs X and Y")
    if cfg.nozzle_check not in ("ask", "trust"):
        raise ValueError('nozzle_check must be "ask" or "trust"')
    if not 60 <= cfg.holder_feed <= 3840:
        raise ValueError("holder_feed must be 60 to 3840")
    wrong = set(cfg.part_nozzles.values()) - set(cfg.nozzle_types)
    if wrong:
        raise ValueError("part_nozzles uses unknown nozzles: " + ", ".join(sorted(wrong)))
    return cfg
