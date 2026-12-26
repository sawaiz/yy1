# Loading parts

Step 2, **Load**, of the YY1's web page, and **Parts** on the touchscreen:

- **To load:** parts the current job needs, then parts you added to the list yourself. *Load this* names a free slot that takes the tape,
  draws the part in its tape, and gives the steps. If the job's own slot is taken, choose another: the job then uses that one.
- **Loaded:** every slot that holds something, with its tape and the parts left.

## Putting a tape in

Shut the Pi down and switch the YY1 off first. In pictures, drawn by `tools/screens/tape_loading.py`:

![The path of the tape and its film, from the side and from above](images/tape-path.svg)

Two different things hold a tape. **The tape itself has no latch:** a spring strip in the slot presses on it **[NeoDen's manual, 5.2]**. If a tape
slides too easily, that strip needs more bend; for a very thick one, less. **The cover film is what gets locked**, by the peeler's arm:

![Pull the curved top outwards, lay the film over the spool, push the arm back until it clicks](images/tape-lock.svg)

The arm has two clips. It hinges on the lower rod and snaps onto the upper one. Its shape is measured from spare parts, and the 3D model below turns
that way without hitting anything, ending as in NeoDen USA's photo of an open arm. **Confirmed on this machine
on 26 December 2026:** a real arm opens by pulling its curved top outwards. An earlier version of this picture had the hinge and the direction wrong.

### In 3D

Built and checked in SolidCraft, see [the model](../hardware/reference/tape-feeder/README.md). The arm of the slot being loaded is green.

![Slot, tape, film and peeler together](images/tape-3d-assembly.jpg)
![The arm open, with the film lying on the spool](images/tape-3d-open.jpg)
![Cut open: the film turns back at the second window and runs to the peeler](images/tape-3d-cutaway.jpg)

### With a film extender

![Five steps with a cover film extender](images/tape-extender.svg)
![Cut open: the extender glued on top of the cover film](images/tape-3d-extender.jpg)

- The film has to reach from the second window to the peeler. Without an extender the parts under that length are lost.
- Extenders are sold as *cover tape extenders* or *film extensions*, some with a yellow sticky end under a paper liner. The steps follow
  [Opulo's guide](https://docs.opulo.io/feeders/6-loading-tape/loading-tape), written for its own feeder. **Not tried on a YY1.**
- They aren't *splice tape*, which joins two carrier tapes end to end.

## Tape details

Each slot keeps its own: material, colour, width, spacing, pocket, part size, cathode direction and source. The drawings are made from them.
A few parts have their datasheet values in `yy1/tapes.py`. Anything else shows the usual tape for its size **and says that it is a guess**.
What you enter yourself is remembered for the next reel of the same part.

| KT-0603R red LED (LCSC C2286) | From the maker's sheet, rev A.0 |
|---|---|
| Tape | 8 mm wide, 4 mm between parts, 0.3 mm thick |
| Pocket | 1.75 x 0.9 x 0.7 mm |
| Part | 1.6 x 0.8 x 0.6 mm, clear flat lens |
| Cathode | Towards the sprocket holes; green mark |
| Reel | 4000 parts, 179 mm |
| Colour | Not in the sheet. Black, from a photo of the reel |

[Maker's sheet at JLCPCB](https://jlcpcb.com/partdetail/2632-KT_0603R/C2286) · ![Reel in slot 13](images/yy1-1645-slot-13-reel.jpg)

### The 0402 tapes

| Part | Tape | Between parts | Cathode | Source |
|---|---|---|---|---|
| BL-HUB37A red LED | 8 mm, embossed plastic | 4 mm, read from the drawing | Towards the holes | Bright LED sheet ver. 1.0 |
| TZ-P2-0402YT yellow LED | 8 mm, embossed plastic | 4 mm | Towards the holes | TUOZHAN sheet |
| XL-1005UGC green LED | 8 mm, embossed plastic | 4 mm | Towards the holes | XINGLIGHT sheet |
| 0402WGF resistors | 8 mm, paper | **2 mm** | | UNI-ROYAL V.3 |
| CL05B104KO5, CL05A105KA5 | 8 mm, paper | **2 mm** | | Samsung MLCC catalogue, 2015 |

No sheet names a tape colour, so the drawings show the usual one and say so. Check the first LED's green mark before a job.

## How far the needle pulls

By the tape's own spacing, so no part is skipped. Sprocket holes are 4 mm apart on every tape:

| Parts apart | What the needle does |
|---|---|
| 2 mm | Pulls 2 mm. The holes are then halfway, so every second pull starts 2 mm further on |
| 4, 8 or 12 mm | One pull of that length |
| 16 mm and more | Several pulls of 8 mm |

NeoDen's firmware does the same **[read from its code]**. Ours remembers across restarts whether a 2 mm tape stands halfway. If the tape was
moved by hand, press **Hole: at needle** beside the slot to switch it: started at the wrong place, the needle comes down on the tape
between two holes. If nobody has said what is in a slot, its usual advance from the setup is used. **Only run in simulation so far.**

### Testing a tape

In step 5 of the web page, **Check**, choose the slot and press **Forward one part** or **Back one part**. The needle moves the tape by its
own spacing, then the camera goes to the pickup point: the next part should be under the crosshair.

- It is locked until setup is finished and **the hole of that slot was checked**, because the needle has to hit a 1.5 mm hole.
- To check it: **Go to slot**, put the crosshair on the middle of the part, save; then **Check hole**, put it on the middle of the hole, save.
- The camera's first guess for a hole comes from the pickup point and the tape standard (EIA-481): 2 mm along the tape, and across it 3.5 mm for
  8 mm tape or 5.5 mm for 12 mm tape. NeoDen's stored holes are too rough. A hole more than 0.7 mm from that guess is refused.
- Jobs and agents need the check as well. A tape of another width in the slot, or a pickup point moved far, asks for it again.
- After each pull the needle first goes back 0.2 mm, as NeoDen's does **[read from its code]**. Without that it stayed pressed against the edge of the
  hole and didn't lift **[seen on the machine, 26 December 2026]**. If it still sticks, it is worked loose by 0.2 mm to each side; after four tries the
  machine stops and says so.
- Back is the same path in reverse, with the peeler off. The cover film gets looser each time, so go back only as far as you came.
- The count follows: forward takes one part off, back adds it again. A job feeds before it picks, so a part left at the pickup point is skipped.

## Parts you have

The Load page also lists parts that were bought, whether or not they are in the machine. Paste an LCSC order with its heading to add one.

- **Search** by any words: LCSC number, maker, part number, description, package. `shelf` leaves out what is loaded.
- **Choosing a reel:** *Load this* offers the parts that fit. Resistors and capacitors need the same value and size. LEDs are never chosen
  for you, because the colour is your decision.
- **Count:** everything you own of a part, loaded or not. The machine takes off each part it feeds or picks.
- Agents can search (`find_parts`, or `GET /api/stock?q=`) but not change anything.
- The list stays on the Pi, in `stock.json`. It is not in this repository.

## Which slot takes which tape

| Slots | Widest tape | Based on |
|---|---|---|
| 19 to 22, 44 to 47 | 12 mm | They are 15 to 19 mm apart in NeoDen's calibration. **Estimated, not tried** |
| The other tape slots | 8 mm | 12 mm apart |

NeoDen's manual gives no widths. The sprocket holes face the back of the machine on the left side and the front on the right, from the stored
needle positions.

The steps follow [NeoDen USA's guide](https://support.neodenusa.com/article/29-loading-tapes-and-reels) and
[NeoDen's manual](https://www.neodensmt.com/Content/upload/PDF/2019436761/User-Manual-NeoDen-YY1-PNP-machine.pdf), in our own words.

## Parts you have: drawings and counts

- Every part in the library has a drawing, made in `yy1/shapes.py`. Resistors, capacitors, LEDs and the common chip packages have their usual
  outline, with the size below. Connectors, the switch, the microphone and the battery clip are only a **rough shape** and say so.
- **A loaded reel and its library entry are one row.** It comes first, with the slot number and the tape. *Left in slot* is the only count to keep:
  changing it changes the total too, and anything beyond it is shown as "more on the shelf". The first count of a slot that was never counted takes
  it that everything you own was on that reel.
- Loaded parts that aren't in the library stay under *Loaded*.
