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

**On either screen: Machine, then Calibrate.** Arm the YY1, then start. It homes, counts down 10 seconds for you to start filming, then
makes 40 mm strokes around the middle of the bed in 8 directions: X, Y, and both together at 45, 135, 30, 60, 120 and 150 degrees. Each
direction gets a buzz and then 6 strokes, with 1.2 s of stillness after each. It takes about 2 minutes, all in one video. "End" ends it
after the current stroke. Stop and Disarm work as always.

Nothing else can move meanwhile, it won't start with a part held or a job running, and agents can't start it. Home the machine
afterwards, because hard strokes can lose steps. Without the Pi, [`tools/bench/shake.py`](../tools/bench/shake.py) runs the same strokes
through the Debug Probe.

**First film, 26 December 2026: no usable result.** 38 strokes were tracked. Most answers sat at the lowest frequency searched (6 Hz), the rest were
scattered up to 24 Hz, and the tracking lost much of its detail. **Don't set input shaping from it.** Next time put the phone on a stand,
fill the picture with the place where the head *stops*, and use longer and faster strokes once the speed limits are known.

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
| No wait for the film peeler: `peel_s` in `yy1/config.py` | None | **Built, not tried on real tape yet.** It was 0.25 s, or 24 s over 96 parts. If film stays on the parts, raise it |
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

## 6. Find the current, speed and acceleration limits

Lost steps set the outer limits, shaking sets the useful ones. So: rough limits first, then the [movement calibration](#3-measure-shaking-with-a-phone),
then the final acceleration. The motor current has to be fixed before the movement calibration, because it changes how stiffly a motor holds and so
can shift the frequency.

**How one test works:** home, make 20 hard moves in the middle of the bed, creep onto the home switch, and compare with where it closed
before. A shift means lost steps. First repeat it ten times at 50 mm/s: that spread is the smallest shift that counts.
A second look at a board mark checks the same thing without the switch.

**Done on 31 December for X, Y and Z:** [results](REAL_TESTS.md#speed-and-acceleration-limits). X held at 500 mm/s and 8000 mm/s2, Y at 450 and 6000, at NeoDen's current.
Homing keeps its old speed. A held nRF9151 did not slip when carried at 450 and 400 mm/s, or turned at 1500 deg/s. Still open: small parts, warm motors, current and shaking.

| Step | Change | Hold | Stop when |
|---|---|---|---|
| 1. Baseline | Nothing | NeoDen's current, 50 mm/s | The spread is known |
| 2. Speed | `M203` up in 10 % steps, X then Y | Gentle acceleration | Steps are lost. Keep 70 % of that |
| 3. Acceleration | `M204` up in 10 % steps | The speed from 2 | Steps are lost. Keep 70 % |
| 4. Current | `M906` down in 5 % steps | 2 and 3 | Steps are lost. Go back up by a third, never above NeoDen's |
| 5. Movement calibration | Film or accelerometer | 2 to 4 | Frequency and damping are known: `M593` |
| 6. Final acceleration | `M204`, shaping on | The rest | The mark still moves when the camera looks, or parts land worse |
| 7. Proof | 30 minutes of mixed moves, motors warm | Everything | No shift, and no motor too hot to touch |

- **Y** has two motors. One side can lose steps alone, so both switches are compared. The community firmware's author saw Y lose steps above
  about 67 mm/s.
- **Nozzle motors** have no switch: turn a held part under the up-camera before and after. The part slipping on the nozzle may be the real limit.
- **Z** is a cam. Test it with both nozzles over empty bed and never near the bottom.
- Changes are lost at a reset.
- A person has to be at the power switch: after lost steps the machine is not where it thinks it is.
- **NeoDen's limits are the reference:** [297 mm/s on X and 198 mm/s on Y](STOCK_FIRMWARE.md#speed-and-acceleration). They were probably set with a
  margin, so going past them is reasonable for speed and acceleration, in 10 % steps and with the lost-step test after each. Not for current:
  that limit is heat.

**Which current to test.** Keep NeoDen's percentages until the amps at 100 % are known ([why](ELECTRONICS.md#motor-drivers)). Then the ceiling is the
lowest of the motor's rated current and 1.5 A peak, which leaves the driver room for heat. A motor's label usually gives the current per phase as RMS or
peak without saying which; assume peak, the safer reading. The firmware accepts up to 100 %, so this is for the person testing to keep to.

**For comparison,** NeoDen averages 2900 mm/s2 on X and 1290 on Y at its highest setting, on the same motors and at the same
current, and briefly reaches 7473 and 3321. Ours normally uses 1500 and 800. Calculated at 250 mm/s:

| Move | Now | At NeoDen's average |
|---|---|---|
| X, 150 mm | 0.77 s | 0.69 s |
| X, 30 mm | 0.28 s | 0.21 s |
| Y, 100 mm | 0.71 s | 0.59 s |
| Y, 30 mm | 0.39 s | 0.30 s |

**Firmware features that would help, best first:**

1. **Current by phase of the move:** full while accelerating, less at constant speed, about half when still. Cooler motors, same torque where it
   counts. The drop at standstill can shift the head by a few um, so check it with a board mark.
2. **Acceleration that falls with speed.** A stepper has most torque when slow, so start hard and ease off. Gains most on short moves.
3. **Smooth acceleration (S-curve),** as NeoDen does, with input shaping on top. Less shake allows a higher average.
4. **A lost-step check** after each batch, because the drivers can't report a stall.

Finer microsteps, a higher supply voltage and new driver boards aren't worth it: the first adds nothing, the second also feeds the pump and valves,
and the drivers are soldered on.

## 7. Plan moves better

Today every move stops completely, X and Y are tied to one straight line, and Z waits for both. Jobs ask for 50 mm/s.

**Faster up and down** can be set until the service restarts: `POST /api/lowering` takes 25 to 150 mm/s and 300 to 1200 mm/s2, and the last 2 mm
before contact stay at 25 mm/s. `POST /api/lowering/try` runs it over a slot, at least 4 mm above the bed. After each stroke it finds the edge of the
height switch again: if that moved, the motor lost steps, and the YY1 slows down and has to be homed. The switch can't show steps lost and regained within a stroke.
Calculated times, without settling:

| Limits | X, 150 mm | Y, 100 mm |
|---|---|---|
| Today: 50 mm/s, 1500 (X) and 800 (Y) mm/s2 | 3.0 s | 2.1 s |
| Firmware's own defaults: 167 and 67 mm/s | 1.0 s | 1.6 s |
| 200 mm/s, 3000 mm/s2, if the motors manage it | 0.8 s | 0.6 s |

Printers use lookahead to keep speed through thousands of short segments. A pick-and-place makes a few long moves that end in a stop, so
lookahead for corners alone gains little. In order of use:

1. **Raise the limits** (6). Most of the gain, and no new code.
2. **Pick two, then place two.** One trip to the feeders instead of two. In the Pi's job runner.
3. **Shorter routes:** order parts by slot and position, small parts still first.
4. **Overlap Z with X and Y.** Start sideways once the nozzle is clear, and start lowering just before arrival. Needs a queue of two or
   three moves in the firmware; this is where lookahead belongs. The nozzle must be proven clear of parts, clamps and tapes at every point.
5. **X and Y each at their own best speed** instead of a straight line. Straight lines only matter in the nozzle holder.
6. **Smoother starts (S-curve).** Probably unneeded with shaping on. Decide after the movement calibration.

A queue makes stopping harder to get right: Stop, a lost Pi and a lost part must all empty it, and the position must stay known. The present
one-move-at-a-time design is simple for that reason, so 4 comes after a whole job has run.

## 8. More looks only for the parts that need them

**Rule from the owner, 31 December 2026, and built the same day:** every part gets one photo and the head drives on. A kind of part that needs
a second look more than about 20 % of the time gets several looks by default. It is judged over its last 50 photos, from the 10th on, and shown
on the web page, where "Trust one photo again" starts the count afresh. The numbers are `doubt_share` and `doubt_least` in `yy1/config.py`.

## Order I would do them in

1. Record boxes from a held nRF9151 while turning it (1), together with the nozzle axis (2)
2. Learn camera settings per part (4). The job's place and each part's measurements are [saved already](JOBS.md)
3. Rough current, speed and acceleration limits, then the movement calibration, then the final acceleration (6, 3)
4. Two parts per trip and shorter routes; overlapping moves after a whole job has run (7)

### Finding the limits

The caps were lifted on 31 December: X and Y up to 750 mm/s and 30000 mm/s2, current up to 100 %. Nothing uses that by itself. `POST /api/tune` sets an axis until the
service restarts, and `POST /api/tune/try` tries it:

1. It finds where the home switches close, to 0.01 mm. Y has one on each side, so both motors are checked.
2. Fast away from the switch, slowly back, and the switches again. Then slowly away, fast back, and again. A stall in either direction is found while the way back is slow.
3. Then back and forth at full speed, and once more.

The X switch can only close with the gantry within about 4 mm of the back, measured 31 December. So X is tried at Y 368, and the main board's guard against lost
steps protects X only there; for Y it works everywhere.

More than 0.06 mm off counts as lost steps: the axis goes back to its old speed and the YY1 has to home. **If only one Y motor stalls, the gantry twists.** Homing refuses
when its sides differ by over 3 mm, and a person has to straighten it with the motors off. So raise Y in small steps.
