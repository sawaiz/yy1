"""What the up-camera reports now, to compare with after it has been opened. Run on the Pi; the machine MOVES.

    sudo python3 -I tools/bench/up_camera_baseline.py [label] > baseline.json

The YY1 has to be armed and homed by a person first. Both nozzles stay raised.
"""
import json
import sys
import urllib.request

TOKEN = open("/home/yy1/.config/yy1/agent-token").read().strip()


def api(path, body=None):
    request = urllib.request.Request("http://127.0.0.1" + path, headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"},
                                     data=None if body is None else json.dumps(body).encode())
    try:
        return json.load(urllib.request.urlopen(request, timeout=90))
    except urllib.error.HTTPError as error:
        sys.exit("refused: " + error.read().decode()[:300])


state = api("/api/status")
if not (state["armed"] and state["homed"]) or state["busy"]:
    sys.exit("not armed, not homed, or busy: nothing was moved")
FULL, SHORT = [40, 60, 80, 105, 120, 140, 170, 200], [60, 105, 140]
looks = []
for nozzle in (1, 2):
    plan = [dict(wide=wide, thresholds=FULL) for wide in (True, False) for _ in range(2)]
    plan += [dict(off_x=x, off_y=y, thresholds=SHORT) for x, y in ((2, 0), (-2, 0), (0, 2), (0, -2))]
    plan += [dict(turn=turn, thresholds=SHORT) for turn in (45, 90)] + [dict(thresholds=SHORT)]
    for ask in plan:
        looks.append({**ask, **api("/api/look_up", {"nozzle": nozzle, **ask})})
        print(nozzle, {k: v for k, v in ask.items() if k != "thresholds"},
              {l["threshold"]: l.get("nothing") or [*l["size"], l["x"], l["y"], l["turn"]] for l in looks[-1]["looks"]}, file=sys.stderr, flush=True)
json.dump({"label": " ".join(sys.argv[1:]), "looks": looks}, sys.stdout, indent=1)
