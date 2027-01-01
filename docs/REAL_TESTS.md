# Tests on the real machine

SN 1645, 25 December 2026. Our firmware ran **from RAM** through the Debug Probe; no main board or camera flash was written.
A reset brings the stock firmware back, which then homes the machine by itself. Tools: [tools/bench](../tools/bench/).

## Main-board firmware 0.3

- Starts, finds the 16 MHz crystal, runs at 168 MHz. One board second is one real second.
- Each motor moves the right way, checked against its own switch in 0.5 mm steps. Moving one side of the gantry
  drags the other, so a single motor can also trip the far switch.
- `G28` homed the machine three times without a fault, in about 14 s. Straight moves up to 368 mm at 3000 mm/min worked.
- **Not tried:** the serial line to the Pi (commands went through memory), stop during a real move, vacuum, needle,
  peelers, repeatability, shaping, or a real pick and place.

## Up-camera

| Finding | Detail |
|---|---|
| Answer time | 185 to 235 ms. Silence when nothing is bright enough |
| Lost command | Exposure sent 20 ms after a view change was ignored. With 200 ms it worked. Nothing is acknowledged |
| Field of view, wide | About 17 mm in X and 13.7 mm in Y |
| Position steps | 50 counts when square on, 0.036 mm wide or 0.018 mm close |
| Empty view | A thin reflection, 5.4 x 0.7 mm and 8 mm off the middle, at 60 under nozzle 1. Nothing at 105 and above |
| **Asked too soon** | For a while after an answer it ignores the next request and stays silent, which looks like "nothing seen". [Details](#every-second-look-was-lost) |
| Direction | Moving the head +X or +Y moves the picture +X or +Y, as the stock code implies |
| Exact scale | Not proven: that needs a held part of known size |

### Nozzle 2, nothing held

**The numbers in this part are partly wrong.** They were taken in quick succession, so the second answer of each set was lost. That
is 140 for nozzle 2 and 40 and 105 for nozzle 1. See the corrected table [below](#every-second-look-was-lost).

The first survey showed a bright strip beside nozzle 2 at thresholds up to 200. **That was our mistake:** the light of the
down-camera, next to nozzle 2, was still on. The stock firmware switches it off before an up-look, and ours now does too.
The same survey with it off:

| Threshold | Nozzle 2, printed disc fitted | Nozzle 1 |
|---|---|---|
| 60 | The disc, about 14 x 13 mm | Nothing |
| 105 | Specks, and parts of the disc when off centre | Nothing |
| 140 | Nothing, except one speck with the head 2 mm off | Not tried with the light off |
| 200 | Nothing | Not tried with the light off |

At 60 the disc is close to the nRF9151 in size (12.1 x 11.1 mm). So size alone is not enough: the checks use thresholds
of 120 and up, and need vacuum. A photo of the up-camera's screen shows one box around both the bright corners of the view and the nozzle ring, so it
seems to join everything bright into one part. **Why Mode 4 rejects the nRF9151 is still open**; it needs a look with the part held.

### Every second look was lost

31 December 2026, nothing held, both nozzles raised. Seven looks in a row at one threshold gave an answer, silence, an answer, silence, to the end,
under both nozzles. Asked one at a time, about 1.4 s apart, the camera answered every time and with the same numbers. So the silence came from asking too
soon, not from the picture.

**A wait of 0.1 s after each answer cured it:** eight looks in a row at each wait from 0.1 to 1 s, and none was lost except sometimes the first one in the
close view. The light has only just come on then, which may be why. With no wait, every second look was lost again. The service waited 0.3 s from then on, and 0.15 s since later that day (not yet timed on the machine).

Until then our own part check lost about half its looks. It could only make the check refuse too often, never accept wrongly.

Three single looks each, wide view:

| Threshold | Nozzle 2: size and distance from the middle | Nozzle 1 |
|---|---|---|
| 60 | 14.1 x 12.9 mm at 2.0, 1.4 | 5.4 x 0.7 mm at -0.4, 8.1 |
| 105 | 3.4 x 12.8 mm at 7.0, 2.2 | Nothing |
| 120 | 3.2 x 12.0 mm at 7.3, 2.7 | Nothing |
| 140 | 1.1 x 2.0 mm at 5.8, 7.5 | Nothing |
| 170 and 200 | Nothing | Nothing |

**Something shines about 6 to 7 mm beside nozzle 2, up to a threshold of 140.** Turning the nozzle doesn't change it, so it isn't the nozzle or its disc. It could
be the down-camera, which sits on that side. The camera seems to join everything bright into one outline. If so, this strip would stretch and shift
the outline of an nRF9151 on nozzle 2. That could be why Mode 4 has trouble with it, but it is **not proven** until a part is held there.

The full set, taken with the camera board still closed: [`data/up-camera-closed-2026-12-31.json`](data/up-camera-closed-2026-12-31.json). Take it again with
`tools/bench/up_camera_baseline.py` if the camera has been opened, and compare.

**Why a whole set sometimes looked brighter and larger:** the camera had missed the command to change to the wide view, but not the one for the
brighter picture. The service then doubled a close-view answer. One such set gave 15.21 x 15.43 mm at -0.82, 0.79; the close view of the same scene
gave 7.61 x 7.75 mm at -0.41, 0.38. A held LED later showed the same doubling. Why the camera misses it isn't known. The firmware now sends the
command twice; that is tested in simulation, not yet on the machine. Until then the part check is safe: a part of twice its size is rejected.

## First part picked with our firmware

31 December 2026. A KT-0603R LED (1.6 x 0.8 mm) from slot 13, nozzle 1, lowered to 20.0 mm, which the owner had measured as just touching.

- **First try: nothing picked.** The cover film was loose at the peeler, so the LED was still covered. NeoDen's firmware times the peeler as ours does: on when the pull starts, off when it ends.
- **Second try, film clamped: picked.** The vacuum sensor reported a part, and the up-camera saw it at every threshold from 60 to 200. At 105 it measured 1.55 x 0.82 mm.
- It stayed on through a turn to 90, 180, -90 and back to 0 degrees, and came back to the same place within 0.002 mm.
- **It did not drop over the waste box,** though the service said it had. See below.

Turning the LED also shows where the nozzle really turns, in the camera's own view:

| Nozzle angle | X | Y |
|---|---|---|
| 0 | -0.615 | 0.245 |
| 90 | -0.496 | 0.374 |
| 180 | -0.626 | 0.516 |
| -90 | -0.753 | 0.373 |
| **Middle: the nozzle's axis** | **-0.622** | **0.375** |

- **The LED sat only 0.13 mm off the nozzle's axis,** so the pickup point and nozzle 1's offset are good.
- **The up-camera's centre in setup is about 0.7 mm off for nozzle 1.** Moving the nozzle 1 mm to either side moved the picture 0.95 mm the same way, on
  X and on Y. So the centre has to move by about **X +0.65, Y -0.40 mm**. It isn't corrected yet. Part offsets are measured from that centre, so every part placed after a camera
  check would land about 0.7 mm out. It must be corrected before the first placement. Nozzle 2 has to be measured the same way.

### The LED that would not drop

The valve closed over the waste box, but the owner saw the LED still on the nozzle, minutes later and with the pump off.

| Tried over the waste box | Result |
|---|---|
| Dip of 15 mm and back, in steps of 5 mm at half our normal speed | Still on |
| Pump off, valve opened four times to let air in | Still on |
| Three dips of 5 mm and quick quarter turns | Still on |

**It isn't suction.** Read from the main board's pins, the valve and pump outputs switch as told, and the vacuum sensor lets go at once when the valve closes.
So the LED sticks to the tip itself. A likely cause is glue: on the first try the nozzle was pressed onto the loose cover film. That isn't proven.

NeoDen's firmware expects this. It closes the valve, then flicks the nozzle 15 mm down and back with a timer divider of 5; its fastest travel setting
uses 15. It also waits (20 ms as stored on this machine) after the valve opens on a pick and after it closes on a placement. Ours did none of that.

The service now waits 50 ms at both, dips up to three times over the waste box, and then **opens the valve again to feel whether the part is still
there**. If it is, it says so and keeps counting the nozzle as full. Our dip is much gentler than NeoDen's, so it may not free a part as stuck as this one.
After a placement nothing checks yet that the part stayed on the board. All this passes in simulation; it isn't installed yet.

## A big chip on nozzle 2: the original problem, seen and avoided

31 December 2026. The owner put a scrap chip on nozzle 2 by hand, pads down. Its outline fits the nRF9151 (12.1 x 11.1 mm). Wide view.

| Brightness threshold | What the up-camera reported |
|---|---|
| 60 | 3.4 x 14.3 mm at the same place however the chip was turned: not the chip |
| 80 | A different size and angle nearly every time |
| 105 to 140 | Sides of 10.8 to 15.9 mm and centres that jump about, or nothing. **This looks like NeoDen's failure in mode 4** |
| 170 | Nothing, six times out of six |
| **185 to 240** | **A steady 11.1 to 11.5 x 10.2 to 10.5 mm that turns with the chip** |
| 250, 255 | Nothing, one look each |

- From 210 to 240, over five angles, the centre moved by at most 0.04 mm between thresholds, and the angle by about 0.6 degrees.
- Turned by 90, 180 and -90 degrees, the chip's centre stayed 0.55 mm from the nozzle's axis, to within 0.01 mm.
- The outline reads about 0.75 mm smaller than the package. Part of that is scale (below); the rest may be the pads, which shine and end short of the edge.
- **Our part check would have rejected it:** it starts at thresholds that fail, and expects the package's size. The nRF9151 now has its own
  (`up_looks` in `yy1/config.py`): 11.35 x 10.35 mm, give or take 0.35, at thresholds 190 to 240. Three looks still have to agree. Tested in simulation.
- Some looks answer nothing inside the good range, above all the first look of a set. The cause isn't known; the check already looks again.

**Both nozzles agree on the camera's centre,** in its own view:

| | X | Y |
|---|---|---|
| Nozzle 1, LED, close view | -0.622 | 0.375 |
| Nozzle 2, chip, wide view | -0.644 | 0.365 |

A move of 1 mm shows as about 0.95 mm, in both views. So the centre in setup has to move by about **X +0.67, Y -0.39 mm**, one correction for both nozzles.

### Picked from its tray, checked, and put back

The same day, with the measured thresholds, outline and camera centre installed. The owner centred the crosshair on the chip in pocket 1 of slot 53
(X 67.894, Y 161.062) and found that nozzle 2 just touches it at 18.6 mm, so the pick height is 1.4 mm above the bed.

| Step | Result |
|---|---|
| Pick, first try | Held, by the vacuum sensor |
| Check at 0 degrees | **Accepted:** 11.30 x 10.32 mm, centre X -0.03, Y +0.01 mm, turned 0.8 degrees |
| Check at 90 degrees | **Accepted:** 11.29 x 10.29 mm, centre X -0.04, Y 0.00 mm |
| Put back in pocket 1 | The nozzle was empty afterwards |

**The up-camera did not have to be opened for this.** NeoDen's mode 4 kept rejecting this kind of chip. It is one chip, picked once, and nothing was placed on a board.

Two of the five looks in each check saw nothing, at 210 and 200, each just after a higher threshold. That left the confidence at 0.6, the lowest that
is accepted. With rising thresholds only the first look of a set was lost, five sets out of five, so the thresholds now rise.
Why the camera does this isn't known.

### Repeated, and moved between pockets

The same single chip, with nothing placed on a board. The trips to the camera ran at full speed, the others at half:

| Run | Accepted | Off centre | Turned | Confidence | Time each |
|---|---|---|---|---|---|
| Pocket 1 and back, at 0, 90, 180, -90 and +-45 degrees, old threshold order | 8 of 8 | at most 0.05 mm in X or Y | under 1 degree | 0.6 six times, 1.0 twice | 12 to 14 s |
| Pocket 6 to 5 to 4 to 3 to 2 to 1, rising thresholds | 5 of 5 | 0.18 mm at first, 0.11 mm at the end, in X or Y | under 1 degree | 0.75 every time | 13 to 16 s |

- With rising thresholds only the first look, at 200, was lost each time.
- The offset changed a little from pocket to pocket. The full-speed run below shows that it goes with the pocket.
- The 15 mm pocket spacing holds over the whole row: the owner saw the crosshair in the middle of pocket 6, worked out from pocket 1.

### At full speed

Every sideways move at 250 mm/s; up and down stayed at 25 mm/s. The route was 1 to 2 to 3 to 4 to 5 to 6 to 1. On each trip the chip was checked, carried over
the next pocket and back to the camera, and checked again, to see whether it slips on the nozzle.

- **Held on 6 of 6 trips, and all 12 checks were accepted.**
- **No clear slip:** the second check differed by at most 0.04 mm and 0.2 degrees, about as much as the camera's own steps.

Where the chip sat on the nozzle, by the pocket it was picked from, in mm:

| Pocket | X, 6-to-1 run | X, full speed | Y, 6-to-1 run | Y, full speed |
|---|---|---|---|---|
| 1 | - | -0.07 | - | -0.02 |
| 2 | -0.07 | -0.07 | -0.11 | -0.07 |
| 3 | -0.11 | -0.11 | -0.14 | -0.07 |
| 4 | -0.14 | -0.14 | -0.16 | -0.11 |
| 5 | -0.12 | -0.11 | -0.18 | -0.14 |
| 6 | -0.18 | -0.17 | -0.18 | -0.17 |

X repeats within 0.01 mm in both directions, which looked like the pockets guiding the chip. **The next test does not support that:** after a new homing,
the same chip in pocket 1 sat at X -0.17, Y -0.14 six times running, close to where it had last been put down (-0.17, -0.17). Homing differences or a small shift on every
trip could explain it too, so the cause is open. The camera measures the offset before a part is placed.

### Faster up and down

Nozzle 2 over pocket 1, empty, down to 4 mm above the bed and back. The last 2 mm stay at 25 mm/s. After every stroke the edge of the height switch was looked for again.

| Top speed, mm/s | Acceleration, mm/s2 | Down and up, s | Switch edge, steps |
|---|---|---|---|
| 25 (before) | 300 | 2.09 | 60 |
| 40 | 300 | 1.63 | 60 |
| 60 | 300 | 1.38 | 60 |
| 90 | 300 | 1.32 | 60 |
| 90 | 450 | 1.13 | 60 |
| 90 | 600 | 1.02 | 60 |
| 110 | 800 | 0.90 | 60 |

**No lost steps in 21 strokes.** Then with the chip, in pocket 1: twice at 90 mm/s and 300 mm/s2, four times at 90 and 600. All 6 were accepted, the switch edge stayed at 60, and the
measured position varied by less than 0.02 mm. A cycle of pick, check and put back took 10.5 to 10.6 s at the faster setting, of which **the camera check was 6.7 s**.

The setting went back to 25 mm/s afterwards. Not tested: nozzle 1, a long run with a warm motor, and steps lost and regained within one stroke.

## Speed and acceleration limits

31 December 2026, nozzles raised, stock motor current (X 85 %, Y 90 %). Each step: 300 mm out and back, each direction on its own, then twice back and
forth. The home switches are measured to 0.01 mm after each part. Times are for one 300 mm stroke, with the Pi's delay.

**X, at Y 368:**

| Speed, mm/s | Acceleration, mm/s2 | One stroke, s | Result |
|---|---|---|---|
| 250 (before) | 1500 | 1.38 | Held, 0.00 mm |
| 250 | 3000 | 1.29 | Held, 0.00 mm |
| 300 | 3000 | 1.11 | Held, 0.00 mm |
| 350 | 4000 | 0.95 | Held, 0.00 mm |
| 400 | 5000 | 0.84 | Held, 0.00 mm |
| 450 | 6000 | 0.75 | Held, 0.00 mm |
| **500** | **8000** | **0.67** | **Held, 0.00 mm** |
| 550 | 10000 | | **Lost more than 1 mm**, but only going back and forth. Each direction alone was fine |

Whether speed or acceleration broke it isn't known; both were raised together. It homed again without trouble.

**The X home switch only works at the very back.** The first try stopped before any fast move, because at Y 360 that switch never closes. Recorded during homing, it
closes 0.97 mm before zero and opens once the gantry has moved between 1.3 and 4.2 mm forward. The two Y switches close 0.97 and 1.04 mm before zero.

**Y, with the head in the middle at X 180.** Both sides are measured:

| Speed, mm/s | Acceleration, mm/s2 | One stroke, s | Result |
|---|---|---|---|
| 250 (before) | 800 | 1.51 | Held, 0.01 mm |
| 250 | 1200 | 1.42 | Held, 0.00 mm |
| 250 | 1800 | 1.35 | Held, 0.00 mm |
| 300 | 2400 | 1.13 | Held, 0.00 mm |
| 300 | 3200 | 1.10 | Held, 0.00 mm |
| 350 | 4000 | 0.95 | Held, 0.00 mm |
| 400 | 5000 | 0.84 | Held, 0.00 mm |
| 400 | 6000 | 0.83 | Held, -0.01 mm |
| **450** | **6000** | **0.75** | **Held, -0.01 mm** |
| 450 | 7000 | | **Lost more than 1 mm** on the first stroke forward |

So acceleration is what stops Y. It homed again without the two sides disagreeing.

**Longer proof, about 70 % of the limits:** 22 strokes of 325 mm each. X at 350 mm/s and 5000 mm/s2, Y at 300 and 4000. Both came back to within 0.01 mm.

**Up and down,** nozzle 2 empty over pocket 1, 4 strokes each, 4 mm above the bed at the lowest, the last 2 mm at 25 mm/s:

| Speed, mm/s | Acceleration, mm/s2 | Down and up, s | Switch edge, steps |
|---|---|---|---|
| 25 (before) | 300 | 2.09 | 60 |
| 110 | 800 | 0.90 | 60 |
| 130 | 1200 | 0.78 | 60 |
| 150 | 1800 | 0.69 | 60 |
| 180 | 2500 | 0.60 | 60 |
| 210 | 3500 | 0.55 | 60 |
| 250 | 5000 | 0.49 | 60 |

Nothing was lost, so the Z limit is still higher. The stroke is short, so the fastest speeds may never have been reached.

### Thirty minutes at the 70 % speeds

31 December 2026: 1,488 moves of X, Y and Z with turning, at X 350 mm/s and 5000 mm/s2, Y 300 and 4000. The board mark was measured every minute.
At the end it read 0.021 mm off in X and 0.020 mm in Y, at most 0.03 mm on the way, without growing. The height switch closed at the same step throughout. These speeds are now the
normal ones. Felt by hand directly afterwards, the motors were barely warm. No temperature was measured.

### Where the camera check loses time

Same day, nRF9151 on nozzle 2, 20 sets of looks in three pick-ups, three of them whole checks, the chip put back in pocket 1 each time:

| First threshold | Sets | First look |
|---|---|---|
| 200 or 210 | 14 | Never answered: 1.5 s lost. The next one, higher, did |
| 220 or 230 | 6 | Always answered. In the two sets that went **lower** straight after, that look was lost and the third answered |

So the low thresholds seem to need the light to have been on for about 2 seconds; why isn't known. The nRF9151 now starts at 220, and the light stays on during a job.
A whole check took 6.4 to 6.8 s before this. The new time has not been measured yet.

**After the change**, on the machine with three whole checks each (it was 6.4 to 6.8 s):

| Light | Whole check, nRF9151 |
|---|---|
| Switched on for each check | 5.4 to 5.5 s |
| Left on, as during a job | 4.8 s for the first, then 4.0 s |

### Quicker touchdown: not tested yet

Same day, eight touchdown settings were compared over pocket 1 and seemed to gain nothing. **That comparison was wrong:** the test never told the pick
which part it was, so every row ran with the usual settings (last 2 mm at 25 mm/s). On top of that, our firmware then added a fixed 0.25 s to every
valve wait. All it shows is that the usual settings held the chip in 32 of 32 picks, within about 0.03 mm.

### A short grip holds the nRF9151

Same day, repeated with the part named, reading back the wait really sent to the board. Pocket 1, three rounds each, the last 2 mm at 25 mm/s, no vacuum check:

| Wait after the valve | Pick | Put back | Off its first place |
|---|---|---|---|
| 0.30 s | 1.15 to 1.17 s | 1.44 to 1.45 s | - |
| 0.10 s | 0.93 to 0.96 s | 1.22 to 1.27 s | under 0.01 mm |
| 0.05 s | 0.91 to 0.93 s | 1.20 s | under 0.01 mm |
| 0.02 s | 0.83 to 0.89 s | 1.12 to 1.16 s | under 0.01 mm |

All 24 picks at eight waits held. The nRF9151 now uses 0.05 s. **Still to check:** that the vacuum sensor already reports the part after so short a wait.

### Where a pick spends its time

Same day, watching the commands between the Pi and the board during two picks and two put-backs of the nRF9151, the head starting over the tray:

| Step | Time |
|---|---|
| Down or up, 16.6 mm | 0.21 to 0.22 s each |
| Last 2 mm, down or up | 0.09 to 0.10 s each |
| **Valve switch** | **0.26 s**, nearly all of it the fixed wait |
| Up-camera to tray, sideways | 0.29 s |
| A command that only asks something | 0.01 s, so the link through the Pi is not the brake |
| Everything the Pi does in between | 0.2 to 0.26 s in all |

The wait can now be set for each kind of part (`M800 V1 Q20`, firmware capability `valve`). Until a part is tuned it keeps 0.30 s in all, the wait every pick so far has had.

### Checked with the camera on a board mark

The home switches only show whether an axis kept its place. A mark on the board (lower right, about X 138.8, Y 89.9) also checks X and Y moving together,
where parts are really placed. Approached slowly from six sides, the reading spread over 0.027 mm in X and 0.038 mm in Y. The table gives the shift
from the middle of those six readings, after fast trips out and back:

| Trip | X 350 and 5000, Y 300 and 4000 | X 450 and 6000, Y 400 and 5000 |
|---|---|---|
| X only, 6 trips | +0.018, +0.018 mm | -0.006, +0.023 mm |
| Y only, 6 trips | -0.002, +0.010 mm | -0.016, +0.015 mm |
| Diagonal, 6 trips | +0.013, +0.012 mm | -0.005, +0.023 mm |
| Zigzag of four points, 6 trips | +0.004, +0.019 mm | -0.016, +0.029 mm |

**No lost steps in 48 trips,** and no shift larger than the camera's own spread. Y crept from about +0.01 to +0.03 mm over the 2.5 minutes. That is too
small to be sure of; warming parts could do it, so it is worth repeating over half an hour.

The camera can't show shaking right after a stop: one look takes about 0.2 s, and the search waits first.

### Carrying and turning the nRF9151 faster

A real chip (12.1 x 11.1 mm) on nozzle 2, picked from tray pocket 1 and raised. The up-camera measured it before and after each step. Two looks without moving
differed by up to 0.006 mm. The shift is counted from the first look, so slow creeping would show.

**Carried,** 12 moves across the bed per step, most of them diagonal:

| X, mm/s and mm/s2 | Y, mm/s and mm/s2 | 12 moves, s | Shift in X, Y | Turn |
|---|---|---|---|---|
| 250, 1500 (before) | 250, 800 | 14.6 | +0.003, +0.033 mm | -0.06 deg |
| 300, 3000 | 300, 2400 | 11.6 | 0.000, +0.026 mm | 0.00 deg |
| 350, 5000 | 300, 4000 | 9.6 | -0.001, +0.024 mm | 0.00 deg |
| 400, 5000 | 350, 4000 | 8.8 | +0.003, +0.041 mm | -0.06 deg |
| 450, 6000 | 400, 5000 | 8.2 | -0.001, +0.024 mm | 0.00 deg |

**Turned,** five times to +170 and -170 degrees per step, X and Y still:

| Speed, deg/s | Acceleration, deg/s2 | Time, s | Shift in X, Y | Turn |
|---|---|---|---|---|
| 351.5 (before) | 1125 | 13.0 | +0.009, +0.002 mm | 0.00 deg |
| 500 | 3000 | 8.7 | +0.006, -0.006 mm | -0.06 deg |
| 800 | 6000 | 5.9 | +0.008, -0.006 mm | -0.06 deg |
| 1100 | 10000 | 4.5 | +0.008, -0.006 mm | -0.06 deg |
| 1500 | 16000 | 3.4 | +0.004, -0.006 mm | -0.06 deg |

**It never slipped and no limit was found.** Most of the 0.03 mm in Y came with the first step, at the old speed, and did not grow. 0.06 degrees is the camera's
own step. This was one run with one chip and one nozzle; other parts and nozzles can hold less well. The chip went back into pocket 1.

**The normal settings have not changed yet.** Not tested: small parts and other nozzles at these speeds, warm motors, nozzle 1, and
shaking. More motor current wasn't tried.

### Photos taken just before driving on

1 January 2027. The nRF9151 on nozzle 2, picked from pocket 1 with the 0.05 s grip. At each angle one whole check standing still, then three photos, each
with 0.05 s of standing after the request and then straight to a place over the board. Nothing was lowered there. Offsets in mm, turn in degrees:

| Angle | Standing: X, Y, turn | To 10, 10 | To 60, 60 | To 60, 10 |
|---|---|---|---|---|
| 0 | -0.035, 0.081, 0.74 | -0.032, 0.076, 0.80 | -0.035, 0.078, 0.80 | **0.106, 0.014**, 0.92 |
| 90 | -0.086, 0.004, 0.00 | -0.076, 0.019, 0.40 | -0.071, 0.036, 0.00 | -0.074, 0.019, 0.40 |
| 180 | 0.029, -0.040, 1.60 | 0.023, -0.040, 1.60 | 0.023, -0.040, 1.60 | 0.031, -0.048, 1.55 |
| -90 | 0.044, 0.039, 0.86 | 0.011, 0.036, 0.80 | 0.044, 0.036, 0.86 | 0.014, 0.032, 0.86 |

- **All 12 photos were accepted.** Eleven were within 0.04 mm of the standing check. **One was 0.16 mm out and still passed,** because the size was right.
- The photos read up to 0.13 mm larger than the standing check, most of all the bad one. That fits a head that leaves before the picture is finished. Not proven yet:
  the time standing still can now be set for one photo (`stand_s` in `/api/photo`), to compare several.
- **Time:** 1.5 to 2.1 s with the drive to the board, against 3.3 to 3.9 s for the whole check without that drive.
- The chip did not slip: the last standing check was within 0.01 mm of the first. The vacuum sensor saw it after the 0.05 s grip, read over a second later.

### How long to stand still for a photo

The same day and the same chip at angle 0: 48 photos at four standing times, taken in turn, each followed by a drive over the board. Compared with a whole
standing check just before:

| Standing still | Accepted | Worst offset | Mean offset |
|---|---|---|---|
| 0.05 s | 12 of 12 | **0.181 mm** | 0.038 mm |
| 0.08 s | 12 of 12 | 0.036 mm | 0.030 mm |
| 0.12 s | 12 of 12 | 0.036 mm | 0.032 mm |
| 0.20 s | 12 of 12 | 0.036 mm | 0.032 mm |

- **At 0.05 s, 2 of 24 photos were wrong** over both tests (0.16 and 0.18 mm), and both were accepted. From 0.08 s, none of 36 were. So leaving too early is
  very likely the cause; if it were not, 36 good ones in a row would happen about 1 time in 20.
- **Now 0.12 s** (`exposure_s`): 0.07 s more per part, with some margin over 0.08 s.
- The size check cannot catch this fault: the wrong photos were only about 0.1 mm larger than the others.
- The two standing checks differed by 0.033 mm in Y, so most of the remaining offset is the camera's own spread.
- **Vacuum sensor:** read straight after the 0.05 s grip, it saw the chip on 6 of 6 picks. Empty picks were not part of this test.

## Live text on the touchscreen

Done on NeoDen's own job list (page 2), with the main board held still and its motors off. No screen files were loaded.

| Test | Result |
|---|---|
| Change all 8 file name fields | Acknowledged, and read back correctly |
| 200 quick updates to one field | 200 acknowledged, about 15 a second through the Debug Probe |
| Put the old values back | Addresses `1000` to `17FF` identical to the copy taken first |

The fields start at `1050`, 16 words apart, plain ASCII. Fill the unused part with zeros. A photo shows all eight lines
complete and readable, including one of 20 characters ([SCREENS.md](SCREENS.md)). Repeat it with
[`tools/bench/screen_text.py`](../tools/bench/screen_text.py).

**Do not read the display while the stock firmware is running:** answers to a read have the same form as a touch, so it could take one for a button press.

## Can the boards be updated through the main board?

**Touchscreen: yes.** It answered DGUS II commands: versions `65 22`, page 2, scratch memory written,
read back and restored. Its flash interface also works for reading 4 words of its user storage (command at `0x0008`).

### Our own pages

The display's **flash** was written for the first time, with NeoDen's 64 files backed up first. Pages 40 to 42 were loaded, shown, and pressed
with simulated touches, then everything was restored to the originals and loaded again. Method and results: [DISPLAY.md](DISPLAY.md#new-screen-pages-without-opening-the-display).
The main board's flash was not written.

### Cameras

**Cameras: no known way.** The stock main board never sends an update command. Unknown commands were not tried,
because one could erase a camera that has no backup. The way in is the camera board's programming pads.

## Stock positions in our coordinates

Stock X minus 3.0 and stock Y plus 2.0 should give ours, from where both zero on the switches. Check before relying on it.

| | Stock | Ours |
|---|---|---|
| Nozzle 1 over up-camera | 32.375, 194.700 | 29.375, 196.700 |
| Nozzle 2 over up-camera | 11.400, 194.663 | 8.400, 196.663 |

## All screen pages

`tools/bench/screen_pages.py` stepped the display through pages 0 to 40 with the main board held and its motors off. Every
request was accepted. The video shows 37 real pages, 0 to 36; higher numbers leave page 36 showing. They are pictured in
[SCREENS.md](SCREENS.md). Nothing was flashed and no screen files were loaded.

## New touchscreen pages, 25 December 2026

SN 1645, main board held still with its motors off, everything over the display's own serial line.

| Test | Result |
|---|---|
| Six files loaded | Each matches the checksum the display works out itself |
| Every button on all nine pages, by simulated touch | 47 of 47 right, each with its own number. The tabs, which repeat on most pages, were pressed on the Job page only |
| A job run from the screen with a simulated machine (`screen_live.py --check`) | 12 of 12 steps passed, including Stop during a job |
| Holding the arm button | Reported about five times a second. 0.8 s doesn't arm, 2 s does |

Not tested: the real machine behind it.

**Seen and used by a person:** the light set of pages showed up on the real display and its buttons worked under a finger. Press and hold
for arming did not, so it is now one Arm/Disarm button. The black and green Console pages that replaced this set, their smooth lettering and
the start page were loaded a day later, [below](#firmware-09-on-the-main-board).

## Pi on the debug pads, 26 December 2026

SN 1645 running NeoDen's firmware, Pi Zero W wired to `D C G`. Nothing was flashed.

| Test | Result |
|---|---|
| First wiring | The chip answered only valid requests, but the identity came back garbled, the same way 140 times out of 140 at three speeds. It fits `0x2BA01477` if `C` gets an extra pulse whenever the chip pulls `D` low |
| `C` resistor replaced with 100 ohm | Right identity on every connection since |
| Chip type and first flash words | `0x101F6413`, and `2001D880 08000279` as in the backup |
| OpenOCD 0.12 with `rtt polling_interval` in its settings | Crashes right after connecting to a real chip. Without that line it stays up |

One mistake: a test program that should have ended kept using the wires together with the link service. OpenOCD then reported one failed
write to the chip's memory at `0x200004A8`. Only one program may use the pads at a time. Power-cycle the YY1 after something like this.

### Firmware 0.9 on the main board

| Test | Result |
|---|---|
| Console pages loaded through the Pi | All ten files written; each matches the display's own checksum. The Pi reads page version 0.9 back |
| Starting from memory, first try | Refused: the copy "didn't match", and NeoDen's firmware was started again. The check itself was wrong: OpenOCD's `verify_image` runs a helper at `0x20000000`, on top of the copy. It now reads the copy back |
| Starting from memory, second try | Ran, but the Pi couldn't find the mailbox: every read through the pads returned the same rubbish word while the core slept. With the DMA1 clock on, 100 of 100 reads were right. The firmware now turns it on |
| Web page, versions, access | Page opens from another computer. Service, firmware and screen all report 0.9. The agent's token can't arm or home |
| **Written to flash for good** | Sectors 0 and 1 (32 KB) replaced, all 512 KB read back and right. The rest of NeoDen's firmware is still there |

Not tested yet: anything that moves, the pump and valves, both cameras, the touch buttons of these pages, a power cycle, and putting
NeoDen's firmware back. Arming stays locked until the measurements in Machine / Setup are complete.

## Board marks with the down-camera

26 December 2026, firmware 0.9 and the Pi. First homing with the head parking at the back, then a slow search for three marks on the HALO-90
carrier (70 x 70 mm). Nothing was lowered.

| Mark | Machine X | Machine Y | Expected | Off by |
|---|---|---|---|---|
| Lower left | 76.519 | 90.018 | 74.38, 91.91 | +2.14, -1.89 |
| Lower right | 138.832 | 90.024 | 136.88, 91.71 | +1.95, -1.69 |
| Upper right | 138.821 | 136.317 | 136.78, 138.11 | +2.04, -1.79 |

| Between marks | Camera | From photos |
|---|---|---|
| Across | 62.313 mm | 62.40 mm |
| Up | 46.293 mm | 46.40 mm |
| Diagonal | 77.622 mm | 77.72 mm |

- **They are the right marks:** all three distances agree with the photos to about 0.1 mm.
- **The carrier lies straight** to about 0.02 degrees, and the corner is square to the same amount.
- **It sits about 2.0 mm right and 1.8 mm forward** of where NeoDen's stored board corner puts it. Marks correct for that.
- Not known yet: repeatability, and where the board itself sits between the marks (photos give about 0.4 mm, too coarse for 0402).

### Test pads on the board

Right after the marks, with nothing touched in between. The search is made for round marks, not pads.

| Pad | Result |
|---|---|
| TX | X 101.493, Y 112.022: 0.17 and 0.10 mm from the estimate |
| GND | Refused: the reading moved with the camera |
| SWIM | Refused: a different answer on each look |

One pad is not enough for a job file, so none was made. If TX is right, the ring's centre is at X 107.693, Y 111.022. The marks then sit at
-31.17 and +31.13 mm across and -21.00 mm down from it. Being that even suggests TX is right, but it is not proof.
SWIM should then be at X 113.893, Y 110.022 and GND at X 110.493, Y 105.522.

### The fourth mark, and the first shape searches

Same day, after installing the zoom. The head was jogged to X 76.50, Y 131.30, over the upper left mark, and nothing was lowered.

| Look | Result |
|---|---|
| Mark search, twice | X 76.528, Y 131.268 and X 76.507, Y 131.266 (expected 76.55, 131.29) |
| Shapes, close view, threshold 90 to 190 | The mark at +0.02, -0.02 mm, 0.92 to 1.08 mm across |
| Shapes, wide view, threshold 90 to 190 | The mark at about +0.04, -0.04 mm, 0.88 to 1.19 mm across |

- **Both views work, and their scales are right:** 2500 counts per mm close and 1250 wide, for sizes as well as positions. That was a guess before.
- **Repeats agree** to 0.02 mm for the mark search.
- The mark is round and 1.0 mm. At threshold 120 or 150 it is found every time; at 60 it is lost.
- Other shapes show up too, mostly specks under 0.2 mm, so filter by size.
- This mark isn't in the job files, which use the other three.

### The board's own pads

Same day, after homing again. The shape search looked at 36 places over the board, close view, threshold 190, nothing lowered. The camera lists at most
8 shapes, starting at the front of its picture, so pads further back are left out: aim about 3.4 mm behind a pad to read it.

- **All six test pads were seen**, SWIM and GND included, about 0.95 mm across and within 0.05 mm of the design.
- **191 of 193 shapes match a pad of the design**, 0.04 mm off on average and 0.08 mm at worst ([`ring_fit.py`](../tools/setup/ring_fit.py)).
- The ring's centre is at X 107.654, Y 110.971, turned 0.12 degrees. Refits with views left out moved it by about 0.005 mm. Other ways of fitting moved it by up to 0.015 mm.
- Away from the middle of its picture the camera reads 1.4 to 2 percent short, and it seems turned by about 0.3 degrees. In the middle neither matters.

The four outer marks, read twice each in the same session:

| Mark | X | Y | Two readings agree within |
|---|---|---|---|
| Lower left | 76.522 | 89.949 | 0.023 mm |
| Lower right | 138.830 | 89.937 | 0.006 mm |
| Upper right | 138.794 | 136.257 | 0.007 mm |
| Upper left | 76.506 | 131.257 | 0.014 mm |

The three read before homing again had moved by 0.06 to 0.08 mm, almost all in Y. So positions from different homings must not be mixed.

**Slow page:** the zoom switch took 1.2 to 2.6 s. The page asked for news every second even when the last answer was still on its way, and six requests at a time kept the Pi busy.
Each switch also ran a needless search. Both are changed; not timed on the machine yet.

### Outer holes of the carrier

Same day, same place. The carrier has four holes of about 2 mm. Their places come from a photo, fitted to the measured marks. The camera looked
at nine points around each, with all five mark searches.

| Hole | Expected X, Y | Seen |
|---|---|---|
| Lower left | 84.26, 85.03 | Nothing |
| Lower right | 131.15, 84.99 | Nothing |
| Upper left | 84.21, 136.32 | Nothing |
| Upper right | 131.23, 141.33 | Nothing |

The likely reason: these searches are meant for bright round marks, and the holes are dark. The shape search (`M823`) is the next thing to try.
The photo also shows a fourth small mark, expected at X 76.55, Y 131.29. It has not been looked at.

### Full speed and the shape search installed

On 26 December the service with 250 mm/s travel went onto the Pi and the firmware with `M823` into the main board's flash. All 512 KB were read back
and matched. The board started, the service reconnected, and nothing moved. **Not tried yet:** a move at 250 mm/s, and `M823` on the real camera.
On the Pi Zero W the web page took 1 min 40 s to come back after the installation.

### PCB map, slot check and lamp switch installed

26 December, the machine disarmed and nothing moved.

| Step | Result |
|---|---|
| Firmware with `M824` (camera view and lamp) in the main board's flash | Written, all 512 KB read back and right |
| Service and web page | Installed on the Pi |
| New touchscreen pages, first try | Refused: the loader read NeoDen's "idle" address, which means nothing in our firmware. It now recognises ours and looks at the step timer |
| Second try | Files 57 to 59, 61, 14 and 13 written in about 4 minutes, each matching the display's own checksum. The letters were already right |

**Not tried yet:** the PCB map on the real display (line drawing and touch position), a tap that moves the camera, and the lamp switch.

### Slot check and first tape pulls, 26 December 2026

- Slots 13 and 34 were checked with the crosshair and saved, so every slot is corrected.
- The needle found the sprocket hole of slot 13 and moved the tape one part forward and back. This was the first real pull with our firmware.
- **The needle stayed down afterwards.** Two causes. Our pull ended with the needle pressed against the hole's edge, where NeoDen's backs off 0.2 mm.
  And the stored hole was in the wrong place: with the back-off installed, the needle still stuck in three pulls, four tries each.
- After the hole was moved by X +0.10, Y -0.50 with the camera, all three pulls went through without sticking.

Slot 13, sprocket hole to part, against the KT-0603R datasheet (EIA-481, 8 mm tape):

| | Datasheet | NeoDen's stored | Corrected by camera |
|---|---|---|---|
| Along the tape | 2.00 mm | 2.10 mm | 1.90 mm |
| Across the tape | 3.50 mm | 3.81 mm | 3.41 mm |

The rest is 0.1 mm each way, one step of the jog buttons. **NeoDen's stored holes of most other slots fit worse:** only 1, 2, 18 and 50 are within
0.3 mm of the standard both ways, and 32 of the 45 are more than 0.5 mm off. For the wide slots this assumes 12 mm tape.
That is why the service now works the hole out from the pickup point, and the needle waits until a person has [seen that hole](LOADING.md).

## Version 0.10 (flight plan and night poster), first attempt

26 December 2026, through the Pi, disarmed.

| Check | Result |
|---|---|
| Service | Installed |
| Main board | Written; its first 32 KB read back equal to our 0.10 file |
| Touchscreen pictures (files 57 to 59) | Written and verified |
| Touchscreen icons (file 61) | **The display hung at block 5 of 8.** It still answered reads, but every command register stayed pending for minutes: flash write, checksum and its own restart |

It was showing our start page at the time, which draws icons from file 61. That may be the cause, but it isn't proven. The loader now restarts the
display first, so it shows NeoDen's pages while ours are written. It writes the file with the version last, and says so if the display has hung. Only a power cycle clears that.

**Second attempt, after a power cycle:** all ten files written and verified in about four minutes, with NeoDen's pages showing. Service, main board and
screen all report 0.10. **The live line drawing works:** the HALO-90 appears
in lines on the Job page, confirmed by the owner. Tapping a part in it, and the other buttons of this set, are not confirmed yet.

## The Pi's own work for each part, 31 December

Timed on the Zero W with a pretend board, so without any movement.

| | Before | Now |
|---|---|---|
| Decide between one photo and the full check, with 5000 records | 49 ms | under 0.1 ms |
| Look for worn nozzles and bad slots, with 5000 records | 115 ms | 13 ms |
| Save the parts counts, two files | about 50 ms | in the background |
| Save that a part is placed | about 20 ms | in the background |
| Save that a part is about to be placed | about 20 ms | the same: the nozzle waits for it on purpose |
| All sums and 16 commands for a pick and a put back | 7 ms | not changed |

With a full history that is about 0.12 s per part, or 11 s for the 96 parts of a HALO-90. Calculated from these, not timed in a real job.
