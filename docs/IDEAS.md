# Ideas

Not built unless it says so. Numbers marked *simulated* come from simple models on a computer, not from a YY1.

## 1. Turn the part and look again

**For:** the nRF9151 and other big parts, where glare joins the camera's box. **Needs:** Pi code only.

The up-camera answers with one box: centre, width, height, angle. Take a box at several nozzle angles, turn each back by the nozzle's angle,
and keep only the area that all of them share. Glare stands still while the part turns, so it stretches a different side each time and
drops out. This gives the outer outline, not a picture and not a CT scan: pads, holes and notches stay invisible.

Simulated, 12.1 x 11.1 mm part up to 0.35 mm off centre and 3 degrees askew, 0.02 mm of camera noise:

| Glare | One look: centre / size error | 4 angles | 8 angles |
|---|---|---|---|
| None | 0.02 / 0.00 mm | 0.01 / 0.05 | 0.01 / 0.06 |
| In one corner | 1.22 / 1.95 mm | 0.01 / 0.04 | **0.01 / 0.06** |
| In two opposite corners | 0.20 / 4.79 mm | 0.20 / 4.81 | **0.02 / 0.03** |
| In all four corners | 0.19 / 3.70 mm | 0.19 / 3.67 | 0.19 / 3.67: no help |

- **8 angles** is the number to use. 4 is not enough for opposite corners. About 2 to 4 s extra per part.
- Reject the part if the first angle, repeated at the end, no longer agrees: it slipped.
- Every box must contain the body. If the camera locks onto the pads instead, the size check still has to catch it.
- **May not fit the view.** Corner to corner the nRF9151 is 16.4 mm. The numbers the camera can send cover about 17 mm in the wide view, and
  the real picture may be smaller in one direction. Off centre or at 45 degrees a corner can leave the view. Check this first.

**First step:** record all boxes from one held chip, before writing the rest.

## 2. Calibrate with the camera and a turning part

**Needs:** a square test part of known size, for example a cut piece of matt card. All of it uses commands we already have.

| Find | How | Why |
|---|---|---|
| Nozzle axis in the camera | Turn the part in 8 steps; the box centres lie on a circle, and its middle is the axis. Simulated error 0.01 mm | Replaces the fixed "12000" taken from NeoDen's firmware |
| Bent or off-centre nozzle | Size of that circle, with a mark on the nozzle tip | Tells when to replace a nozzle |
| Camera scale and tilt | Move the head by known steps and compare | Replaces NeoDen's "2800 counts per mm" |
| Distance between nozzle 1 and 2 | Do the same with both | Now a measured setting |
| Play in X and Y | Reach the same spot from both sides | Can be taken out by always arriving from one side |
| Drift during a job | Repeat a short version every 50 parts | Warms up, then moves: better than assuming |

This measures the head **over the camera**. It doesn't say where the board is; that needs the down-camera or a test placement.

## 3. Measure shaking with a phone

**For:** input shaping without an accelerometer. **Needs:** someone at the power switch, and our firmware running.

**On either screen: Machine, then Shake test.** Arm the YY1, then start. It homes, counts down 10 seconds for you to start filming, then
makes 40 mm strokes around the middle of the bed in 8 directions: X, Y, and both together at 45, 135, 30, 60, 120 and 150 degrees. Each
direction gets a buzz and then 6 strokes, with 1.2 s of stillness after each. It takes about 2 minutes, all in one video. "End test" ends it
after the current stroke. Stop and Disarm work as always.

Nothing else can move meanwhile, it won't start with a part held or a job running, and agents can't start it. Home the machine
afterwards, because hard strokes can lose steps. Without the Pi, [`tools/bench/shake.py`](../tools/bench/shake.py) runs the same strokes
through the Debug Probe. Tried in simulation only.

- **Film at 240 pictures a second**, close up, on a sharp black and white mark on the head. The view has to cover about 60 mm. Mark
  something fixed in the same view, to subtract the phone's own shake. The phone must not touch the YY1 or its table.
- **Film from straight above** if you can, with a ruler in view: only then are all directions seen equally well.
- X and Y alone give the settings. The slanted strokes check that they still hold when both move, and show whether one shakes the other.
- One place only: it doesn't show how the shaking differs near the edges of the bed.
- What it gives: frequency up to about 100 Hz, and how fast the shaking dies away. Those are the two numbers `M593` needs.
- Expected movement is only 0.02 to 0.1 mm *(simulated)*, so the mark should fill much of the picture.
- **Sound** is a cross-check. Motors and drivers are loud at their step rate, which hides the head's own low note. The buzz before each
  direction marks the start in both picture and sound.
- It does not calibrate positions. A phone picture has no reliable scale over the whole bed.

An accelerometer stays more exact, and measures the head directly.

## 4. Work for the Pi

The Zero W has one slow core. It is good at small sums and at remembering, and must never be needed for step timing.

| Job | Load | Worth it |
|---|---|---|
| Combine the boxes from idea 1 | Tiny: 0.05 ms for 16 boxes on a Mac, so a few ms on the Pi | **Yes** |
| Calibration sums from idea 2 | Tiny | **Yes** |
| Learn per part: thresholds that worked, reject rate, pick height | Tiny | **Yes.** Fewer looks for each part |
| Warn early: a slot or nozzle that misses more often than before | Tiny | **Yes** |
| Choose the placing order for the shortest way and fewest nozzle changes | Small, before the job | Yes, once jobs run |
| Save the job's place, to go on after a Pi restart | Tiny | **Built**, see [JOBS.md](JOBS.md) |
| Correction map for X and Y | Tiny | After idea 2 |
| Vibration from an accelerometer | Moderate, not during a job | Yes |
| Photos from an overview camera | One at a time, between moves | Yes |
| Finding parts in whole pictures, or live video | Too slow | On a Mac or a Pi Zero 2 W |

## 5. For the main board

- **Ask before the first homing if a nozzle is down.** After power-on nobody knows which nozzle is low, and the search moves both ways.
  After a stop this is now solved.
- **Watch the vacuum during every move** and report a lost part at once, not at the next check.
- **Lower motor current when still.** X, Y and Z keep their moving current while armed.
- **Quicker timing for long, slow, shaped moves.** Rounding makes steps uneven by about a microsecond after ten seconds. Harmless, not pretty.

## 6. Scan motor current and speed

Find the least current and the best speed that lose no steps, instead of borrowing NeoDen's values. `M906` sets the current while running,
from 30 % up to [NeoDen's highest](ELECTRONICS.md#motor-current); `M203` and `M204` set speed and acceleration.

1. Home. Then for each step of the scan, make 20 hard moves back and forth and return to just before the home switch.
2. Creep onto the switch. If it closes at a different place than after homing, steps were lost. No new hardware needed.
3. Lower the current until steps are lost, for a few speeds and accelerations. Keep a margin of about a third above that point.
4. **Nozzle motors** have no switch. Turn a part under the up-camera before and after, and compare its angle.
5. Repeat the chosen values with the motors warm, and touch-test or measure the motors after ten minutes.

X, Y and Z need to be scanned separately. It fits well after the [shake test](#3-measure-shaking-with-a-phone), because shaping changes which
accelerations are useful. A person has to be there: lost steps mean the machine isn't where it thinks it is, so moves stay in the
middle of the bed with both nozzles up.

## Order I would do them in

1. Record boxes from a held nRF9151 while turning it (1), together with the nozzle axis (2)
2. Learn camera settings per part (4). The job's place and each part's measurements are [saved already](JOBS.md)
3. Film the shake test (3), then scan current and speed (6)
