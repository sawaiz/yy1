# NeoDen's stored calibration

NeoDen's firmware keeps this machine's positions in flash, 2200 bytes at `0x8004000`. We read them from the backup, so they don't
have to be measured again. Units are 0.00001 mm, signed 32 bit, unless noted. All meanings were read from NeoDen's code **[code]**.

![Positions over the 3D model](images/stock-positions.svg)

The drawing puts the numbers over the [3D model](MODEL.md), which was made from photos alone. Tray 53 lands within 0.2 mm, the waste box
and the up-camera within about 3.5 mm. The model itself is off by 2 to 8 mm in places, so this shows which number is which, not their accuracy.

## Slots, 20 bytes each

| Offset | Tape slots 1 to 52 | Slots 53 to 80 |
|---|---|---|
| 0, 4 | Pick point X, Y | First pocket X, Y |
| 8, 12 | **Sprocket hole X, Y**, where the needle goes down | 11: columns, 12: rows, 14: spacing in 0.01 mm |
| 16 | Tape advance, mm | 10: part rotation, in steps of 90 degrees |
| 17 | Part rotation, in steps of 90 degrees | |

Slots 1 to 26 pull the tape to the right, the others to the left. NeoDen pulls 0.2 mm further than the pitch.

**This showed a fault in our firmware service:** it sent the needle to the pick point, not the sprocket hole about 4 mm away.
It would have come down on the part. That's fixed, and no real tape was ever fed with it.

## Global values, from `0x7D0`

| Offset | Meaning | This machine |
|---|---|---|
| 0, 4 | Nozzle 1 from the down-camera; added to every target | 37.462, -0.719 |
| 8, 12 | Nozzle 2 | 16.481, -0.769 |
| 16, 20 | Needle | 52.969, -0.775 |
| 24, 28 | Head position with nozzle 1 over the up-camera | 32.375, 194.700 |
| 32, 36 | The same for nozzle 2 | 11.400, 194.663 |
| 40, 44 | PCB origin | 73.780, 77.960 |
| 48, 52 | Head position over the waste box, for both nozzles | 338, 197 |
| 56 to 59 | Speeds and camera thresholds, % (bytes) | 70, 20, 50, 45 |
| 60 | Nozzle height datum, 0.1 mm (byte) | 200, so 20.0 mm |
| 62, 64 | Photo delay, pick and place delay, ms | 60, 20 |
| 68, 72 | Nozzle holder | 37.370, 6.860 |

Nozzle depth = datum minus the job's pick or place height. The same datum serves feeders and board, so our "surface" and "board height"
values start at 0.

## Import

    sudo -u yy1 python -m yy1.import_stock yy1-stock-a.bin --config /etc/yy1.toml --data ~yy1/.config/yy1

- **Positions move by X -3.0, Y +2.0**, because the two firmwares count from different points. That was worked out, not measured, so jobs
  stay locked until a person has [checked two slots](PI_SETUP.md#4-install-the-control-service) with the camera. The check corrects the shift.
- **Left out:** 25 to 29, 51 and 52 share a position with another slot, so nobody ever set them up. The needle can't reach the hole of
  slot 24 within our travel limit: it is 0.7 mm too far back.
- **Not in the data:** the board's size. Enter it on the touchscreen.
- **Sprocket holes are rough:** most don't fit the tape standard, see [REAL_TESTS.md](REAL_TESTS.md#slot-check-and-first-tape-pulls-26-december-2026).
- **Worth checking on a first part:** rotation, because the motor's direction was only compared in code, and depth.
