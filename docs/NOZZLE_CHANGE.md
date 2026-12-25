# Automatic nozzle change: how NeoDen does it, and our plan

Worked out from the stock firmware of SN 1645 on 25 December 2026. Nothing was moved.

**[run]** NeoDen's own code ran in an emulator. **[code]** Read in the code. **[saved]** From this machine's saved
settings. **[guess]** Not proven. Repeat the emulator runs with [`tools/stock/nozzle.py`](../tools/stock/nozzle.py).

## In short

The holder has three places and an open gap. To put a nozzle away, the head goes down **in the open**, slides 15 mm
sideways so the holder grips the nozzle, then lifts off without it. To fetch one, it goes down onto the nozzle and
slides 15 mm out. Nothing checks that it worked.

```text
        15 mm     15 mm          17.5 mm        15 mm
  [1] <------- G -------> [2] <----------> [3] -------> H
```

`G` is the gap between places 1 and 2, and `H` is the open side of place 3. On this machine `G` is saved as
**X 37.37, Y 6.86 mm** **[saved]**. Everything else is a fixed distance from it:

| Point | Nozzle 1 over it, X | Nozzle 2 over it, X |
|---|---|---|
| Place 1 | 22.37 | 1.37 |
| Gap `G` | 37.37 | 16.37 |
| Place 2 | 52.37 | 31.37 |
| Place 3 | 69.87 | 48.87 |
| Open side `H` | 84.87 | 63.87 |

Y stays at 6.86 throughout **[run]**. These are head positions in NeoDen's coordinates. Nozzle 2 is taken to be exactly
21.0 mm from nozzle 1; the camera calibration on this machine says 20.98 mm. The position is set on NeoDen's page 11
(basic parameters), addresses `13e5` and `13e6` **[code]**.

## The steps

All of this is state 5 of the 1 ms interrupt **[run]** It was run for both heads, dropping at and picking from every place.

| Step | What happens |
|---|---|
| 0 | Wait for the feed needle to be up. Look for an enabled change whose number is the next part |
| 1 | Move X and Y to the open point beside the place to drop at: `G` for 1 and 2, `H` for 3 |
| 2 | Lower that nozzle by 27.0 mm |
| 10 | Slide 15 mm into the place |
| 11 | Raise fully. The nozzle stays behind |
| 12 | Move over the place to pick from |
| 13 | Lower by 28.0 mm, 1 mm deeper than for the drop, to push onto the nozzle |
| 14 | Slide 15 mm out to the open point |
| 15 | Raise fully |
| 16 | Wait for the height switch, then go on to pick the part |

Example, head 1 dropping at 1 and picking up from 2: X 37.37, down, X 22.37, up, X 52.37, down, X 37.37, up.

- **Speed:** X uses clock divider 60 (homing uses 50), which works out as about 64 mm/s at the peak of a slide.
  Lowering takes about 0.75 s. Both are calculated from the code, not timed **[code]**.
- **Vacuum and pump are not touched,** and the head does not wait between steps **[run]**.
- **Two parts are never picked together** if a change comes between them **[run]**.
- **Settings come from the job:** up to four changes, each with a part number, head, drop place and pick place. The
  table is 4 x 8 bytes at `0x20019704`: on, part (16 bit), head, drop, pick.

## What can go wrong with the stock firmware

| Problem | Evidence |
|---|---|
| **Nothing checks which places are full.** Dropping into a full place would hit the nozzle already there. NeoDen's page only warns about it | [code] |
| **Nothing checks that a nozzle was left or fetched** | [code] |
| **A wrong place number lowers the nozzle where the head happens to be.** A job file with `Station4` or `Station0` is accepted, and the nozzle goes down 27 mm there, which could be over the board | [run] |
| **A change is lost if its part is skipped.** The job carries on with the old nozzle | [run] |
| **Two changes before the same part:** only the first is done | [run] |
| **Each new board of a panel starts the list again,** with whatever nozzle the last one ended with | [code] |
| **More than four lines in a file** overwrite the job's file name | [run] |

**For stock jobs:** use only places 1 to 3 and at most four lines, never skip the part that a change is attached to, and
give each change its own part. For panels, the list must also be right when it starts again from the last nozzle.

## Two things this showed about our own firmware

1. **Our heights are about 2% too deep.** NeoDen's height table fits a cam radius of **15.3 mm** to within 0.01 mm; ours
   uses 15.0 from the community firmware. Asking for 20 mm gives about 20.4 mm.
2. **We cannot reach the holder yet.** Our limit is 111 degrees of cam, about 20 mm. The change needs 28 mm, 146 degrees.
   The deeper limit should apply only at the holder.

Neither is changed yet.

## Plan for ours

**Before any move**
- Remember what is in each place and on each head, ask a person to confirm it when that is unknown, and save it.
- Refuse a drop into a full place, a pick from an empty one, and any number outside 1 to 3 or heads 1 and 2.
- Refuse while either nozzle holds a part, while disarmed, or before homing.
- Plan changes by the nozzle each part needs, so skipping parts or repeating a panel cannot break the order.

**During the change**
- Same path as NeoDen's. The slide with the nozzle down is allowed only along this line, at this Y.
- A quarter of the speed at first. A stop leaves the nozzle where it is and asks for a person: **it must not lift or
  home by itself while the nozzle is halfway into the holder.**

**After the change**
- Try the vacuum sensor with the nozzle open and closed to tell fitted from missing **[guess]**; if it can't, look with
  the up-camera. If the check fails, stop and ask.

**On the machine, in this order**
1. Measure `G` in our coordinates. NeoDen's cannot be copied: our zero is different, and head 2 at place 1 is at X 1.37,
   which may be just outside our X limit.
2. Go through the X and Y path with the nozzles up.
3. Repeat at half depth with **no nozzles fitted and an empty holder**.
4. Full depth, empty holder, slowly.
5. Drop and fetch one nozzle by single steps, with a person at the power switch. Then 20 times in a row.

**Needed from the machine:** a photo straight down on the holder with a ruler beside it, one from the side, and which
nozzle sits in which place.
