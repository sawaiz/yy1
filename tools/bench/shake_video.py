"""Follows the head in a slow-motion film of the movement calibration, for input shaping. Needs ffmpeg, numpy and opencv.

    python shake_video.py FILM OUT_FOLDER [PROCESSES]

For each stroke: finds it by the change between pictures, then follows the plate on the head and fixed things around it
(their movement is the phone's). Saves pictures x (head x, y, phone x, y, share of good points) as strokeNN.npy and a list
as strokes.json. Heavy: run it on a big computer. Each process holds only a few pictures at a time.
"""
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np

W, H, SMALL = 1920, 1080, (480, 270)
PLATE = (590, 320, 830, 700)                                 # the plate in the picture at 200 s of the film of 26 December 2026
FIXED = ((0, 700, 520, 1075), (1180, 780, 1900, 1075))       # places in the picture where nothing moves
AFTER = 280                                                  # pictures to follow after each stop


def pictures(film, start, count, size=(W, H)):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "1", "-ss", "%.4f" % start, "-i", film, "-frames:v", str(count),
                          "-vf", "scale=%d:%d,format=gray" % size, "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    n = size[0] * size[1]
    while len(d := p.stdout.read(n)) == n:
        yield np.frombuffer(d, np.uint8).reshape(size[1], size[0])
    p.wait()


def change(job):
    film, start, count = job
    before, out = None, []
    for f in pictures(film, start, count, SMALL):
        f = f.astype(np.float32)
        out.append(0 if before is None else float(np.abs(f - before).mean()))
        before = f
    return out


def find(m):
    w = np.lib.stride_tricks.sliding_window_view(np.pad(m, 12, "edge"), 25)
    on = np.median(w, 1) > 1.62
    runs, start = [], None
    for e in np.flatnonzero(np.diff(on.astype(int))):
        if on[e + 1]:
            start = e + 1
        elif start is not None:
            if runs and start - runs[-1][1] < 25:
                runs[-1][1] = int(e + 1)
            else:
                runs.append([int(start), int(e + 1)])
    return [r for r in runs if 30 < r[1] - r[0] < 260 and r[0] > 1000 and r[1] < len(m) - 420]


def follow(job):
    film, fps, i, (a, b), plate, out = job
    cv2.setNumThreads(1)
    first = a - 25
    count = b + AFTER - first
    still = next(pictures(film, (first + count - 1) / fps, 1))
    _, score, _, at = cv2.minMaxLoc(cv2.matchTemplate(still, plate, cv2.TM_CCOEFF_NORMED))
    points = lambda x0, y0, x1, y1: (cv2.goodFeaturesToTrack(still[y0:y1, x0:x1], 60, .02, 14).reshape(-1, 2) + [x0, y0]).astype(np.float32)
    h, w = plate.shape
    head = points(at[0] + 5, at[1], at[0] + w - 5, at[1] + h - 5)
    fixed = np.vstack([points(*box) for box in FIXED])
    everything, middle, n = np.vstack([head, fixed]).reshape(-1, 1, 2), np.median(head, 0), len(head)
    template = cv2.resize(still[at[1]:at[1] + h, at[0]:at[0] + w], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    rows = []
    for f in pictures(film, first / fps, count):
        _, _, _, now = cv2.minMaxLoc(cv2.matchTemplate(cv2.resize(f, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA), template, cv2.TM_CCOEFF_NORMED))
        guess = everything.copy()
        guess[:n, 0] += np.float32([now[0] * 2 - at[0], now[1] * 2 - at[1]])
        new, _, _ = cv2.calcOpticalFlowPyrLK(still, f, everything, guess, flags=cv2.OPTFLOW_USE_INITIAL_FLOW, winSize=(31, 31),
                                             maxLevel=3, criteria=(3, 40, .003))
        fit, good = cv2.estimateAffinePartial2D(fixed, new[n:, 0], ransacReprojThreshold=1.5)
        phone = fit @ [*middle, 1] - middle if fit is not None else [np.nan] * 2
        rows.append([*np.median((new - everything)[:n, 0], 0), *phone, good.mean() if good is not None else 0])
    np.save(out / ("stroke%02d.npy" % i), np.array(rows))
    return {"n": i, "start": a, "stop": b, "first": first, "score": round(score, 3)}


if __name__ == "__main__":
    film, out, many = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 4
    out.mkdir(parents=True, exist_ok=True)
    info = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate,nb_frames",
                                    "-of", "csv=p=0", film], text=True).strip().split(",")
    fps, frames = eval(info[0], {"__builtins__": {}}) if set(info[0]) <= set("0123456789/") else 30, int(info[1])
    x0, y0, x1, y1 = PLATE
    plate = next(pictures(film, 200, 1))[y0:y1, x0:x1].copy()
    with Pool(many) as pool:
        step = frames // (many * 2) + 1
        m = np.concatenate(pool.map(change, [(film, s / fps, step) for s in range(0, frames, step)], 1))
        np.save(out / "change.npy", m)
        runs = find(m)
        print(len(runs), "strokes", flush=True)
        done = pool.map(follow, [(film, fps, i, r, plate, out) for i, r in enumerate(runs)], 1)
    (out / "strokes.json").write_text(json.dumps(done))
    print("done")
