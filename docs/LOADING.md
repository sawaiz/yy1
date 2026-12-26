# Loading parts

The **Load** page of the YY1's web page:

- **To load:** parts the current job needs, then parts you added to the list yourself. *Load this* names a free slot that takes the tape,
  draws the part in its tape, and gives the steps. If the job's own slot is taken, choose another: the job then uses that one.
- **Loaded:** every slot that holds something, with its tape and the parts left.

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

## Which slot takes which tape

| Slots | Widest tape | Based on |
|---|---|---|
| 19 to 22, 44 to 47 | 12 mm | They are 15 to 19 mm apart in NeoDen's calibration. **Estimated, not tried** |
| The other tape slots | 8 mm | 12 mm apart |

NeoDen's manual gives no widths. The sprocket holes face the back of the machine on the left side and the front on the right, from the stored
needle positions.

The steps follow [NeoDen USA's guide](https://support.neodenusa.com/article/29-loading-tapes-and-reels) and
[NeoDen's manual](https://www.neodensmt.com/Content/upload/PDF/2019436761/User-Manual-NeoDen-YY1-PNP-machine.pdf), in our own words.
