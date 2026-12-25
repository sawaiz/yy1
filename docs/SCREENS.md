# NeoDen's touchscreen pages

**The pages are fixed.** Backgrounds, labels, buttons and field positions are stored in the display. The main board can
only fill in fields, switch page and hear which button was pressed.

Pictures are in NeoDen's manual, linked per page below (hosted by ManualsLib). They are not copied here because they
are NeoDen's. The manual shows a 2022 version; the job list on SN 1645 looks the same.

![Live text on the job list](images/photo-live-text.jpg)

*Our text on the real job list page, straightened from a photo. The full 20 characters fit.*

## Page map

Numbers come from the stock firmware. **Seen** means confirmed on the real screen; **code** means the firmware uses this
number and its buttons or fields fit the picture; **guess** is weaker.

| Page | What it is | Manual | How sure |
|---|---|---|---|
| 1 | Start-up, with a progress line | not shown | Code |
| 2 | Home and job list | [9](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=9#manual) | **Seen** |
| 4 | Job menu: edit component, edit fiducial, panelized PCB, mount | [10](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=10#manual) | Code |
| 5 | Manual test | [14](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=14#manual) | Code |
| 7 | Tape feeder, 1 to 52 | [15](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=15#manual) | Code |
| 8 | Flexible feeder, 53 to 80 | [16](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=16#manual) | Code |
| 9 | Bulk feeder, 81 to 99 | [17](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=17#manual) | Code |
| 10 | Password | [17](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=17#manual) | Guess |
| 11 | Basic parameters | [18](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=18#manual) | Code |
| 14 | Mount: the running job | [13](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=13#manual) | Code |
| 16 | Edit component | [11](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=11#manual) | Code |
| 27 | Automatic nozzle change | [30](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=30#manual) | Code |
| 28 | Unknown, opened from Mount | | |
| 29 | Edit fiducial | [12](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=12#manual) | Code |
| 30 | Panelized PCB | [12](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=12#manual) | Code |
| unknown | Head and needle calibration, 4 steps | [19 to 21](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=19#manual) | |
| unknown | Up-camera calibration, 4 steps | [21 to 23](https://www.manualslib.com/manual/2966670/Neoden-Yy1.html?page=21#manual) | |

The display switches some pages by itself, so not every number appears in the main board's firmware.

## Fields worth reusing

| Page | Field | Address | Size |
|---|---|---|---|
| 2 | 8 names, tested | `1050`, `1060` ... `10C0` | 20 characters |
| 2 | Up to 7 more names, not tested | probably `10D0` ... `1130` | 20 characters |
| 4 | File name; message at the bottom | `11C0`; `11F0` | 32 bytes |
| 14 | Status line ("Ready", "Mounting") | `1340` | 32 bytes |
| 14 | Part and comment, three rows | `12D0` `12E0`, `12F0` `1300`, `1310` `1320` | 10 bytes each |

Page 14 already looks like a job screen, so it is the best place for our live status: the current part, the next two,
and one line of status. All of page 4 and 14's addresses come from the code and are not tried yet.

## What cannot be changed without new screen files

- Printed labels: a field under "Feeder" always says "Feeder"
- Where fields and buttons are, and how many there are
- Fonts, colours, pictures, progress bars and maps

Buttons can get a new **meaning** in our firmware, but keep their printed name. Only reuse one where the name still fits.
