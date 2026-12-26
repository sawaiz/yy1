"""Finds where a HALO-90 lies on the bed from the pads the down-camera saw (needs numpy and scipy).

    python tools/setup/ring_fit.py examples/halo-90-0v6/pads-seen.csv

The table comes from look_for_shapes, close view, threshold 190, at many places over the board: where the camera was
and where each shape was reported. Every shape is matched to the nearest pad of the design. Besides the board's place
and turn, this solves for the camera's own small turn and scale, which matter away from the middle of its picture.
Start within about 0.5 mm: the pads of the ring are 0.8 mm apart.
"""
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

PADS = Path(__file__).resolve().parents[2] / "model/guide_data.json"
START = (107.693, 111.022)


def turned(xy, a):
    return xy @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])


def fit(rows, start=START):
    pads = np.array([[sum(p[0::2]) / 4, sum(p[1::2]) / 4] for p in json.loads(PADS.read_text())["pads"]])
    camera, seen, tree = rows[:, :2], rows[:, 2:4], cKDTree(pads)

    def on_board(v, k=slice(None)):
        off = turned((seen[k] - camera[k]) * v[3:5], v[5])
        return turned(camera[k] + off - start - v[:2], -v[2])

    tries = [least_squares(lambda v: tree.query(on_board(v))[0], [dx, dy, 0, 1.01, 1.01, 0], loss="soft_l1", f_scale=.05)
             for dx in (-.3, 0, .3) for dy in (-.3, 0, .3)]
    v = min(tries, key=lambda t: t.cost).x
    far, near = tree.query(on_board(v))
    k = np.where(far < .2)[0]
    v = least_squares(lambda v: (on_board(v, k) - pads[near[k]]).ravel(), v, loss="soft_l1", f_scale=.05).x
    left = np.hypot(*(on_board(v, k) - pads[near[k]]).T)
    return {"x": start[0] + v[0], "y": start[1] + v[1], "turn": math.degrees(v[2]), "matched": len(k), "of": len(rows),
            "rms": float(np.sqrt((left ** 2).mean())), "worst": float(left.max()), "camera_turn": math.degrees(v[5]), "scale": v[3:5].tolist()}


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        table = np.array([[float(x) for x in r] for r in list(csv.reader(f))[1:]])
    print({k: np.round(x, 4).tolist() for k, x in fit(table).items()})
