# How NeoDen uses the down-camera

Traced in the stock firmware of SN 1645: every byte sent to the camera, every place that reads its answers, and every use of the
results. **[code]** is read from the firmware, **[run]** comes from running NeoDen's own code in an emulator
([`downcam.py`](../tools/stock/downcam.py)), **[real]** was seen on the machine, **[guess]** is a guess.

**In short:** the camera has four jobs. It finds one board mark per board, finds one loose part in a tray, checks that a mark can be
recognised when you set it up, and shows a crosshair picture for lining things up by eye. Only the first two change where the
head goes.

## Where it is used [code]

| When | What is sent | What happens with the answer |
|---|---|---|
| Power-on | `36 00`, then `37 C8 00` | Nothing is read |
| **Job starts, or the next board of a panel** | Close view, then up to five `01` searches | **Shifts every part on that board** |
| **Picking from a loose-part tray** | Wide view, then one `03` search | **Sets the pick position**, and turns the part by 0 or 90 degrees |
| Edit Fiducial (page 29), step 2, `DONE` | Up to two `01` searches | Only whether an answer came. The numbers aren't used |
| Test button `14B3` for loose parts | One `03` search | Not used. You look at the camera's own screen |
| Every screen for lining up by eye | View and light only | Nothing is sent back |

The other calibration pages, for the heads, the needle and the PCB origin, never ask the down-camera for a measurement. You jog until the crosshair
is right and the firmware saves the head's position.

## Finding the board mark

**Setting it up (page 29):**

1. You jog to a reference part and press `DONE`. The firmware saves the difference between the head's position and where the part should be.
2. You jog to the mark and press `DONE`. The camera gets search `09`, then `17` if nothing came within 0.8 s, both with last byte `70`.
3. If it answers, the mark is saved at **the head's position**, less the PCB origin and the step 1 difference. How far off-centre the camera saw it is ignored.
4. If neither answers, the mark is saved as 0, 0, which means "no mark".

**In a job:**

1. If the mark's X or Y is 0, the search is skipped.
2. Switch to the close view and move to the mark: PCB origin + mark + column and row spacing.
3. Wait for the head to stop, plus 0.13 s.
4. Try these in order, 0.5 s each with 0.1 s between. The first 8-byte answer wins:

| Try | Command | Threshold with the default 50% |
|---|---|---|
| 1 | `55 06 01 00 08 tt 45 00` | 150 |
| 2 | `55 06 01 00 0A tt 45 00` | 150 |
| 3 | `55 06 01 00 0A tt 45 00` | **120** |
| 4 | `55 06 01 00 11 tt 45 00` | 150 |
| 5 | `55 06 01 00 17 tt 45 00` | 150 |

`tt` is 50 + 2 x the "Down-Looking Camera Threshold" on page 11, or 20 + 2 x for try 3. The meaning of `08` to `17`, `45` and `70` is still unknown.

5. Offset in mm = (X - 12000) x 0.0004, and (12000 - Y) x 0.0004 **[run]**. The view is about 9.6 mm across if counts run from 0 to 24000 **[guess]**.
6. Each part goes to: PCB origin + nozzle offset + part position + **mark offset** + overall offset (page 29) + column and row spacing.
7. If all five fail, it beeps, shows `Can't find fiducial` and waits. I found no code that carries on from there, so Stop is the way out.

## Finding a loose part

1. Move the camera over the saved tray position, switch to the wide view and wait 0.5 s.
2. Send `55 02 03 tt`, where `tt` is 20 + 2 x that feeder's own threshold. Wait up to 1.5 s.
3. The answer is a count, then 12 bytes per part: X, Y, width, height, angle, unknown. **Only the first part is used.**
4. Offset in mm = (X - 12000) x 0.0008, and (12000 - Y) x 0.0008 **[run]**. That is twice the close view's scale.
5. The angle is compared with 785, which is 45 degrees in thousandths of a radian. It adds a quarter turn if the long side points the other way, and is otherwise ignored.
6. With no answer, it beeps and picks at the middle of the tray anyway.

A real answer from this machine, `01 6432 D417 A716 7705 0000 7F00`, is one part 0.72 mm right and 4.72 mm up from the centre **[real, run]**.

## View and light [code]

| Command | When |
|---|---|
| `32 01`, close | Mark search, Edit Fiducial, entering the settings with their code (`13A1`), view button `12BE` = 0 |
| `32 00`, wide | Home, tape feeder page, loose-part pick, leaving Edit Fiducial, view button `12BE` = 1 |
| `37 64 00` or `37 C8 00` | Sent once, about 0.2 s after each `32`: `64` for close, `C8` for wide. 100 and 200 match the 1 : 2 scale, so it may be a zoom or crosshair scale **[guess]** |
| `35 01`, light on | Normal state, about 0.35 s after the last up-camera look, and at job stop |
| `35 00`, light off | Before every up-camera look, and in up-camera calibration |
| `35` toggled | `DOWN-LOOKING` on page 5 |

## Receiving [code]

USART2, PD6. The interrupt counts bytes and nothing else: 8 for a mark, or 12 x count + 1 for loose parts. There is no header, length or
checksum. An answer is dropped after about 1 s if nothing more arrives and nobody has used it. The buffer isn't cleared between searches.

## Weak points

| Problem | Effect | Evidence |
|---|---|---|
| **One mark only** | Corrects a shifted board, never a turned or stretched one. A board turned by 0.5 degrees is 0.87 mm out 100 mm from its mark | [code] |
| **Any 8 bytes are accepted** | Size zero counts as a mark. Eight zeros shift the board by 4.8 mm, eight `FF` by 21.41 mm | [run] |
| **"No loose parts" still picks** | It reuses the previous part's position, or goes 9.6 mm off with an empty buffer | [run] |
| **Loose parts lying at an angle** | A part at 30 degrees is treated as straight. A mode with an up-camera look may correct that later | [run] |
| **Set-up ignores the measured offset** | If you jog 0.2 mm off the mark, every board is shifted by that much | [code] |
| **Late answers** | An answer to try 1 that arrives during try 2 is taken as try 2's | [code] |
| **A mark at exactly X 0 or Y 0** | Treated as no mark | [code] |

Whether the camera ever really sends such answers isn't known. In our tests it stayed silent when it found nothing **[real]**.

## What ours should do

Nothing below is built yet.

1. **Receive on PD6**, the way the up-camera already works, with the buffer cleared before each question.
2. **Use the same commands and scales**, starting with NeoDen's five searches.
3. **Look twice.** Centre the mark, look again, and reject it if the two disagree or it is too far away.
4. **Use two or three marks** so that turning and stretch are corrected too.
5. **Save the mark from the measurement**, not from where the head was jogged to.
6. **Refuse a count of 0** for loose parts, and turn the part by its real angle.
7. **Check the scale and direction first** by moving the head a known distance over one mark. Real mark answers haven't been seen yet: no mark was in view when we tried.

## Repeat it

In a folder with the stock firmware as `fw.bin`:

```bash
python tools/stock/downcam.py
```
