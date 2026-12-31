# Jobs: KiCad files, restarts, part counts and measurements

Everything here is tested in simulation only. No real part has been placed with it.

## Running a job

1. Open **Job** on the web and add a file, or select a [saved job](#saved-jobs). Selecting never starts motion. A running or pausing job stays on both screens.
2. Open the board preview and search by reference, value or footprint. Check rotation, the red pin 1 dot and crossed-out skips without moving the head. The map uses the configured board size and job offset. To supply pin 1, set a quoted footprint key in the TOML `[pin1]` table to the verified X and Y offsets in millimetres from its centre at zero rotation, with positive Y up. Unknown pins are labelled.
3. On **Load**, confirm new, changed or unknown slots. The service remembers the value and footprint for each slot. Two different parts cannot share a slot in a job. Clear a confirmation if you change a reel.
4. Arm, home and start. For manual control press **Pause** and wait for the current part to finish. **Stop** remains available throughout.
5. For a rejected part, open **Camera checks** on the web and select the attempt. Green shows the expected outline, amber the measured box at each threshold. A missing reading shows an error. The last 100 inspections per job stay in memory until restart.

If the service cannot save progress, it pauses before another placement. Free space or fix the storage problem and choose **Retry save**. Saving does not move the machine. Check the job before continuing. If the service restarted, follow the recovery instructions below.

### Two parts per trip

If both heads carry the same nozzle, small parts go on whichever head is free: the YY1 picks two, then checks and places both. Press **Same nozzle on both heads** next to
Start (only a person can). With a measured nozzle holder it knows by itself, and fetches another nozzle when a part needs one. Changing a nozzle by hand
switches this off again. If the heads differ, a second part is still picked early when the file puts it on the other head.

- Parts over 5 mm always travel alone, on the head the file gives.
- If the second pick fails, the first part is still placed, and the second gets its own turn.
- Tested in simulation only.

## Saved jobs

Every job you add is saved on the Pi. Choose one on the touchscreen under **Job → Jobs**, or in the list on the web's **Job** page. After a job is
done, choose it again for the next board.

- Jobs in progress come first, then the saved ones, newest first.
- A file with the same name replaces the older one.
- Changed board marks and slots are kept for next time.
- If heights were measured again, a KiCad job is made again with the new ones. KiCad jobs added before 26 December 2026 can't do that: add those again.
- Deleting is only possible on the web page, and only by a person.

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

Enter the part thickness alone. The pick height adds the feeder support height and the place height adds the PCB surface height. Both heights use the bare bed as zero. After changing either surface or the bed depth, reimport affected KiCad jobs and exclude any parts already placed. Native YY1 files retain their explicit pick and place heights.

Slot, nozzle, check, thickness and size are remembered for each value and package.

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
- Tray pockets are numbered from 1, along X first. `pick` and `put_back` take an optional `pocket`, for tests and for sorting a tray by hand.
  Picking by number does not change which pocket a job takes next, and **the YY1 can't see whether the pocket you put a part in is empty**.

## Parts left

Enter the number of parts in step 2, Load, once a tape is marked as loaded. Every pick counts, and so do missed ones, because
the tape moves on each time. Trays are counted from their rows and columns.

The Place step and the touchscreen warn when a slot will run out before the job ends, or has fewer than `reel_spare` (5) parts to spare.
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

In `~/.config/yy1` of the user that runs the service: `jobs/` (in progress), `saved/`, `loaded.json`, `parts.json` and `measurements.jsonl` (about 5 MB, then one
older file). A damaged job file is reported and left in place; the service still starts.
