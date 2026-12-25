# Jobs: KiCad files, restarts, part counts and measurements

Everything here is tested in simulation only. No real part has been placed with it.

## KiCad files

1. In the PCB editor, put the drill/place origin on the board's **lower left corner** (Place, Drill/Place File Origin).
2. Export the positions: File, Fabrication Outputs, Component Placement. Choose CSV or plain text, millimetres, and tick
   "Use drill/place file origin".
3. Add the file on the web page's Job tab. Parts are grouped by value and package.
4. For each group choose the slot, nozzle, check and part height, then press **Make job**. "Leave out" skips a group.

| What | How it is decided |
|---|---|
| Slot | The slot where that part is marked as loaded, or else the one used last time. Otherwise it stays empty for a person to choose |
| Check | Big chip for parts over 5 mm, otherwise camera and vacuum |
| Size | Known for 0201 to 1210. For QFN, DFN, SON, LGA, BGA and CSP it is read from the name. For anything else the page asks, because names of parts with legs give only the body |
| Order | By nozzle and slot, with big parts last so that nothing passes over them |
| Board marks | Up to three fiducials: the one nearest the origin first, then the two that make the widest triangle |

Slot, nozzle, check, height and size are remembered for each value and package.

It refuses negative positions (wrong origin) and files with only bottom-side parts. Bottom-side parts in a mixed file are left out with a
note. A CSV doesn't say its unit, so a board under 8 mm across brings a warning and a "Read as inches" button.

**Check before the first real board:** KiCad's rotation counts from how the footprint was drawn, and a reel can hold the part turned.
Compare each new part's angle with the board, and correct the feeder's `angle` in the settings if needed. Polarised parts matter most.

Checked with files exported by KiCad 10 (`tests/data`). Agents can use `read_kicad` and `load_kicad_job`.

## After a restart

The job is saved before a part goes down and again after it, so at most one part is in doubt.

| When the service died | What you see |
|---|---|
| Between parts, or while picking or looking | The job is paused at the same part. Arm, home, and press Continue |
| While a part was going down | **"Check the last part"**. If it is there, press "It's on the board" (on the touchscreen: Skip part) and it counts as placed. If not, press Try again |

- The machine always needs arming and homing again, and the board marks are measured again.
- A small part still held from before is thrown away. A part over 5 mm is never thrown away: the job stops and asks you to take it off.
- Empty tray pockets are remembered. Finished jobs are not kept.

## Parts left

Enter the number of parts on the Load page once a tape is marked as loaded. Every pick counts, and so do missed ones, because
the tape moves on each time. Trays are counted from their rows and columns.

The Job page and the touchscreen warn when a slot will run out before the job ends, or has fewer than `reel_spare` (5) parts to spare.
An empty count means unknown and gives no warning. Loading a different part clears the count.

## Measurements

One line is kept for every part a job tries: slot, nozzle, missed picks, offset, turn, size, confidence, and whether it was placed,
rejected or never picked. The Machine page shows what stands out and has a download button.

| Sign | Suspected |
|---|---|
| Many missed picks in one slot | The feeder: tape, cover or pick position |
| Many missed picks in most of a nozzle's slots | The nozzle |
| Many parts rejected by the camera | The part or its size; the nozzle if several slots do it |
| Parts off centre the same way in one slot | That slot's pick position |
| Off centre the same way in several slots | The nozzle: bent, or its position is wrong |

It needs 20 parts from a slot and looks at the last 50. The limits (`warn_miss_rate` 10 %, `warn_offset_mm` 0.2 mm) are guesses until
there are real numbers. It only warns; it changes nothing.

Without the nozzle holder set up, rows say "Head 1" or "Head 2", so changing nozzles by hand mixes their numbers.

## Where it is kept

In `~/.config/yy1` of the user that runs the service: `jobs/`, `loaded.json`, `parts.json` and `measurements.jsonl` (about 5 MB, then one
older file). A damaged job file is reported and left in place; the service still starts.
