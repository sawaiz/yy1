"""Writes yy1-board-steps.json: the YY1's main board (TY309 v1.4) as simple shapes, for checking fits in SolidCraft.

Positions were read from the published board photo at 1500 px width, scaled so its four screw holes are
80 x 75 mm apart (they fit that within 0.3 %). Expect about 0.5 mm. Heights are typical for each part, not measured.
x runs right and y down from the board's top left corner. In the model Y = -y and z = 0 is the front face.
"""
import json
from pathlib import Path

mm = lambda px, py: (px * .13943 - 32.2, py * .13943 - 5.57)
W, H, T, R = 134.8, 84.85, 1.6, 4
SCREWS = [(50.6, 4.95), (130.5, 5.05), (50.64, 80.13), (130.4, 80.05)]
SWD = {"D": (89.86, 46.57), "C": (92.4, 46.57), "G": (94.94, 46.57)}
BOX = {  # photo pixels: left, top, right, bottom; then height in mm
    "SD socket": (193, 42, 412, 250, 3), "P SensorR": (450, 28, 523, 78, 8), "P YMotorR": (622, 28, 703, 80, 8), "P XMotor": (713, 28, 790, 80, 8),
    "P ZMotor": (801, 28, 880, 80, 8), "P Head1": (889, 28, 969, 80, 8), "P Head2": (974, 28, 1059, 80, 8), "P YMotorL": (1063, 28, 1149, 80, 8),
    "P SensorL": (1168, 100, 1222, 198, 8), "P Down camera": (1168, 202, 1222, 294, 8), "P Up camera": (1168, 303, 1222, 393, 8), "P Display": (1168, 398, 1222, 488, 8),
    "Pump terminal": (1138, 497, 1221, 592, 10), "P Placement head": (727, 252, 897, 293, 8), "P16 Vibrator": (497, 590, 538, 655, 9), "P12 PeelR": (675, 600, 713, 655, 9),
    "P13 PeelL": (878, 600, 920, 655, 9), "24 V jack": (163, 583, 304, 667, 11), "Power switch": (200, 360, 230, 508, 12),
    "U1": (501, 165, 609, 215, 1.2), "U2": (622, 145, 728, 195, 1.2), "U3": (742, 145, 847, 195, 1.2), "U4": (861, 145, 966, 195, 1.2), "U5": (980, 145, 1085, 195, 1.2),
    "U6": (979, 276, 1085, 327, 1.2), "U7 STM32": (664, 368, 785, 490, 1.6), "U8": (1033, 450, 1078, 490, 1.7), "U9": (860, 490, 910, 552, 1.8), "L2": (933, 420, 984, 474, 4.8),
    "Q5": (420, 553, 468, 637, 2.4), "Q2": (761, 553, 806, 637, 2.4), "Q3": (967, 553, 1012, 637, 2.4), "Q1": (1054, 553, 1098, 637, 2.4),
    "D5": (397, 560, 412, 596, 2.3), "D2": (738, 556, 756, 597, 2.3), "D3": (942, 556, 958, 597, 2.3), "D9": (1030, 556, 1047, 597, 2.3), "D1": (940, 482, 978, 505, 2.3),
    "Y1": (612, 413, 640, 437, 1), "C1 to C3": (588, 412, 610, 449, 1), "C10": (620, 456, 643, 469, 1), "C7": (679, 503, 693, 529, 1), "C4 C6": (768, 495, 794, 521, 1),
    "C5 C8 C17": (798, 361, 820, 400, 1), "L-VCC R19": (558, 381, 612, 397, 1), "R20 L-WORK": (840, 386, 889, 401, 1), "R30 to R35": (831, 424, 853, 475, 1),
    "R29 to R36": (862, 424, 883, 481, 1), "R28": (398, 604, 411, 630, 1), "R25": (740, 602, 754, 630, 1), "C46": (838, 508, 851, 533, 1), "C9": (661, 342, 682, 355, 1)}
ROUND = {"C14": (315, 303, 8, 11), "C15": (947, 284, 8, 11), "C13": (1077, 402, 6.3, 11), "24 V joint 1": (348, 393, 3.6, 2), "24 V joint 2": (378, 393, 3.6, 2),
         "24 V joint 3": (348, 472, 3.6, 2), "24 V joint 4": (378, 472, 3.6, 2)}  # centre in pixels, diameter and height in mm
out = []
r = lambda *v: [round(x, 3) for x in v]
add = lambda command, **p: out.append({"command": command, "params": p})
add("solid.box", corner=[0, -H, -T], length=W, width=H, height=T, operation="new", name="Board")
add("solid.fillet", edges=[[W, 0, -T / 2], [W, -H, -T / 2]], radius=R, name="Right corners")
for i, (x, y) in enumerate(SCREWS, 1):
    add("solid.box", corner=r(x - .7, -y - 1.8, -T - 1), length=1.4, width=3.6, height=T + 2, operation="cut", name="Slot %d" % i)
    for s in (-.7, .7):
        add("solid.cylinder", base=r(x + s, -y, -T - 1), diameter=3.6, height=T + 2, operation="cut", name="Slot %d end %g" % (i, s))
for n, (x, y) in SWD.items():
    add("solid.cylinder", base=r(x, -y, -T - 1), diameter=1, height=T + 2, operation="cut", name="SWD " + n)
for n, (a, b, c, d, h) in BOX.items():
    (x0, y0), (x1, y1) = mm(a, b), mm(c, d)
    add("solid.box", corner=r(x0, -y1, 0), length=round(x1 - x0, 3), width=round(y1 - y0, 3), height=h, operation="new", name=n)
for n, (a, b, d, h) in ROUND.items():
    x, y = mm(a, b)
    add("solid.cylinder", base=r(x, -y, 0), diameter=d, height=h, operation="new", name=n)
if __name__ == "__main__":
    Path(__file__).with_name("yy1-board-steps.json").write_text(json.dumps({"commands": out}, indent=1) + "\n")
    print(len(BOX) + len(ROUND) + 1, "bodies")
