"""Line the photo model up with the machine's own coordinates: python3 model/fit_machine.py

model = machine + offset. Only places a person or a camera checked on the real machine count. The photo model places parts
to about 3 mm, the machine to about 0.1 mm, so parts that disagree are moved to where the machine says they are.
"""
import json, pathlib, statistics
H = pathlib.Path(__file__).resolve().parent
M = json.loads((H / "measured.json").read_text())
S = M["slots"]
corner = M["board_centre"][1] - 32.75                  # lower edge of the 70 x 70 mm carrier, against the rail
left, right = (statistics.median(S[k][0] for k in S if (int(k) < 27) == west) for west in (True, False))
PHOTO = {  # place: machine value, where the photos alone put it
    "x": {"up-camera lens": (M["up_camera"][0], -160.5), "middle between the slot banks": ((left + right) / 2, 0)},
    "y": {"up-camera lens": (M["up_camera"][1], 209.7), "front edge of the board": (corner, 91.7),
          "slots 1 to 13": (statistics.mean(S[str(n)][1] for n in range(1, 14)), 107.45),
          "slots 30 to 39": (statistics.mean(S[str(n)][1] for n in range(30, 40)), 130.5)}}
OFF = {k: round(statistics.mean(p - m for m, p in v.values()), 1) for k, v in PHOTO.items()}
if __name__ == "__main__":
    print("offset", OFF)
    for k, v in PHOTO.items():
        for n, (m, p) in v.items(): print("  %s %-32s photos %7.1f, machine %7.1f, off by %+.1f" % (k, n, p, m + OFF[k], p - m - OFF[k]))
