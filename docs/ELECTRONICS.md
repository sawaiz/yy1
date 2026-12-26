# The board, NeoDen's firmware and ours, side by side

Every part that can be seen on the main board (`TY309 v1.4`), what NeoDen's firmware does with it, and what ours does. Checked on
25 December 2026.

- **Board:** from [our photos](images/yy1-1645-main-board.jpg) and the
  [published one](images/published-main-board-mdepx.jpg). No track has been followed with a meter, so which pin reaches which part is read
  from what the firmware does.
- **NeoDen's:** every pin access in the SN 1645 dump, and its set-up code run in an emulator ([`pins.py`](../tools/stock/pins.py),
  [`current.py`](../tools/stock/current.py)).
- **Ours:** firmware 0.8, `firmware/stm32/hal_stm32.c`.

## Outputs

| On the board | Pin | NeoDen's | Ours |
|---|---|---|---|
| 6 stepper drivers, LV8729 (`U1` to `U6`) | Steps PB8, PB9 (both Y), PA7, PA6, PB14 | Yes | Yes, but each Y motor by its own pin, PB6 and PB7 |
| Driver directions and enables | PE5, PC9, PC13, PE3, PD1, PD0; PE6, PA8, PC0, PE4, PD3, PA15 | Yes | Same pins |
| **Motor current** | PD12 to PD15, PWM at 40 kHz | 55 to 90 %, by motor and speed | **Was always 100 %. Fixed in 0.7**, see below |
| Pump, `Q1` | PB13 | Yes | Yes |
| Peelers, `Q2` and `Q3` | PB12, PB11 | Yes | Yes |
| Vibrator, `Q5` | PA3 | Yes | Yes |
| Two vacuum valves and the needle, `Q6` to `Q8` | PE2, PE1, PE0 | Yes | Yes |
| `L-WORK` light | PA12, probably | Half a second on, half off | **New in 0.7:** a short flash each second, so the two can be told apart |
| Nothing found | PA2 | Switched together with the vibrator, on its test page only | Left alone. Perhaps from an older board |
| Nothing found | PA0 | Set as an output, never used | Left alone |

## Inputs and data

| On the board | Pin | NeoDen's | Ours |
|---|---|---|---|
| Home switches X, Y left, Y right, Z | PC6, PC7, PC1, PB4 | Yes | Yes |
| Needle position | PB5 | Yes | Yes |
| Two vacuum sensors | PB3, PD4 | On or off only | Same. **No firmware measures a vacuum level:** the chip's analogue inputs are never used |
| Touchscreen, `P10` | PA9, PA10 | Yes | Yes |
| Up-camera, `P9` | PC10, PC11 | Yes | Yes |
| **Down-camera, `P8`** | PD5, PD6 | Sends and receives | Sends, and **receives from 0.8**. Not tried on the machine |
| **SD card slot** | PC8, PC12, PD2 | Job files | **Not used:** jobs come from the Pi |
| SD card inserted | PC2 | Yes | Not used |
| `D C G` | PA13, PA14 | Left on | The link to the Pi |
| Crystal `Y1` | PH0, PH1 | 16 MHz | Same, and measured at start |

Nothing on the board is unknown to both. It has no temperature sensor, fan output, emergency stop input, lid switch or motor position
sensor, so no firmware can add those without new hardware. The drivers can report a fault, but no pin that listens for it turned up.

## Motor current

The higher the share, the stronger and hotter the motor. What 100 % is in amps can't be read from the photos.

| NeoDen's speed setting | Nozzles | Z | X | Y |
|---|---|---|---|---|
| 0 to 20 | 55 % | 70 % | 60 % | 65 % |
| 30 | 55 % | 70 % | 60 % | 70 % |
| 40 | 55 % | 70 % | 65 % | 75 % |
| 50 to 70 | 55 % | 70 % | 70 % | 80 % |
| 80 and 90 | 55 % | 70 % | 75 % | 85 % |
| 100 | 55 % | 85 % | 85 % | 90 % |
| **Ours before 0.7** | **100 %** | **100 %** | **100 %** | **100 %** |
| **Ours from 0.7** | 55 % | 85 % | 85 % | 90 % |

NeoDen raises the nozzles to 70 % for a third of a second in one routine. Ours never goes above NeoDen's highest value for each motor.

Before this, a nozzle motor got 1.8 times its stock current, which is about 3.3 times the heat. The community firmware does the same, and
that may be why its author warns that the nozzle motors overheat the head. Our earlier [tests on the real machine](REAL_TESTS.md) also ran
at 100 %, so **0.7 still has to show that it loses no steps** at our own speeds. `M906` changes the values while running;
[the scan that finds the best ones](IDEAS.md#6-find-the-current-speed-and-acceleration-limits) is on the ideas list.

## NeoDen's features that ours lacks

| Feature | State |
|---|---|
| Board marks with the down-camera | Written in 0.8, in simulation only. [Details](DOWN_CAMERA.md#what-ours-does) |
| Calibration pages | Partly: ideas in [IDEAS.md](IDEAS.md) |
| Current that follows the speed | Fixed values for now |
| Jobs from the SD card, settings kept in the chip | Replaced by the Pi |

Ours adds what NeoDen's lacks: a watchdog, crash log, Stop at any moment, homing that reports faults, checked camera answers, input shaping
and control over the network. [The full bug comparison](STOCK_FIRMWARE.md#how-our-firmware-compares).
