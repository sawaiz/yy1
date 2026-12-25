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

## Ours: built, and tried only in simulation

Nothing here has moved a real head. The tests run the real firmware core on a computer and check its step pulses against
the path above, for both heads and all three places.

**Heights fixed.** The cam radius is now 15.3 mm, as in NeoDen's table (it was 15.0, about 2% too deep). Normal moves still
stop at 111 degrees, now 20.8 mm. Only the holder move may go to 28 mm.

**Main board** ([commands](../firmware/README.md))
- `M830` says where the holder's gap is. It is forgotten at every reset, and nothing works without it.
- `M831` does one half of a change: leave or fetch. Everything is checked before the first step: homed, nozzles level,
  needle up, both vacuums off, place 1 to 3, both ends within reach. It runs at a quarter of NeoDen's speed.
- **Stopped inside the holder, it stays put.** It refuses to home until `M832` says that a person has freed the nozzle.
- If the Pi goes quiet, the half that began is finished, so the nozzle is not left in the holder.

**Pi service**
- Remembers what is on each head and in each place, in `~/.config/yy1/nozzles.json`. A person confirms the list on the
  web page's Load page after every start of the service.
- A change is written down before it begins, so a power cut in the middle is noticed at the next start.
- Refuses to drop into a full place, fetch from an empty one, or change with a part held.
- A job's list becomes "from this part on, this nozzle", which avoids stock bugs 19 to 21. A list that cannot work is
  refused before the job starts. `part_nozzles` in the config can choose nozzles by footprint instead.
- **After each fetch the job pauses until a person has looked**, because we have no proven way to sense a nozzle.
  `nozzle_check = "trust"` turns that off. Agents can change nozzles, but cannot confirm the list or the look.
- Without a measured `holder` in the config, jobs ask for a change by hand, as before.

**After a stop in the holder:** disarm, press **Motors off** on the Load page, free the nozzle, and **turn the head until both
nozzles are level**. Then confirm the list and home. Homing swings around the present height to find its switch, so with a
nozzle still far down it would push deeper. Neither the firmware nor the service can check this.

**On the machine, in this order**
1. Measure `G` in our coordinates and set `holder` in the config. NeoDen's cannot be copied: our zero is different, and head 2 at place 1 is at X 1.37,
   which may be just outside our X limit.
2. Go through the X and Y path with the nozzles up: `POST /api/nozzles/rehearse` with `depth` 0.
3. Repeat at `depth` 14 with **no nozzles fitted and an empty holder**. The service refuses a rehearsal otherwise.
4. Full depth, empty holder, slowly.
5. Drop and fetch one nozzle by single steps, with a person at the power switch. Then 20 times in a row.

Then try the vacuum sensor with the nozzle open and closed, to see if it can tell fitted from missing **[guess]**.

**Needed from the machine:** a photo straight down on the holder with a ruler beside it, one from the side, and which
nozzle sits in which place.

## Idea: a printed holder with more places

Asked for by the owner, who has more nozzles than places and sees free space around the holder. Not designed yet.

- It can use the same screw holes, but every place needs the same grip height and an open side for the 15 mm slide.
- The firmware and the nozzle list assume three places at fixed distances. Both would need the places as settings.
- NeoDen's own firmware would still know only places 1 to 3, so those should stay where they are.
- Both heads must reach every place: nozzle 2 sits 21 mm to the right of nozzle 1.
- **To measure:** screw hole spacing, a nozzle's groove and flange, and the free space, with photos from above and the side.

### First step: a test gauge
The parts that grip a nozzle can't be measured well enough from photos, so there is a small [nozzle gauge](../hardware/nozzle-gauge/README.md) to print first. The holder waits for its readings.

Estimates from one photo of SN 1645, good to about 0.5 mm at best:

| Stock holder | Estimate |
|---|---|
| Slot width | 5 mm |
| Nozzle centre to the closed end of the slot | 4 mm |
| Lip thickness | 2 to 3.5 mm |
| Height of the posts | 26 to 31 mm |
| Screws | **Three**, about 29 mm and 47 mm apart |
| Free space to the right, up to the blue strip tray | About 25 mm |

One more place fits before the blue tray, with about 1 mm to spare. Places 5 and 6 would need the tray moved about 50 mm. The number of places is still open. The screw spacing needs checking before the full holder is printed.
