# Main board connector map (SN 1645)

Read from [our photo](images/yy1-1645-main-board.jpg), with labels hidden by cables taken from the
[published photo](https://raw.githubusercontent.com/mdepx/neodenyy1/master/images/stepper_board.jpg). Directions are as in the photo: SD slot top left.
Later close-ups: [top edge](images/yy1-1645-board-top-edge.jpg), [right edge](images/yy1-1645-board-right-edge.jpg),
[bottom edge](images/yy1-1645-board-bottom-edge.jpg).
**Nothing has been measured.** "?" means the photos don't show it.

## Power

| Label | Where | Wires seen | Notes |
|---|---|---|---|
| `+24V` jack | Left edge, bottom | Hidden | Machine's power input, next to a power switch higher on the same edge |
| `Pump` | Green screw terminal, bottom right | **+ (top): thick red.** - (bottom): a thinner dark wire shows behind it, colour unclear | The only screw terminal. Easy to reverse |
| `Vibrator` `P16` | Bottom, left | + (top): red. - (bottom): dark | Green sleeve, text not visible |
| `PeelR` `P12` | Bottom, middle | + (top): red. - (bottom): black, hidden | Sleeve reads `PeelR` |
| `PeelL` `P13` | Bottom, right of `PeelR` | + (top): red. - (bottom): black, hidden | Sleeve reads `PeelL` |

Two loose-looking red and black pairs pass behind the bottom left corner. Where they go isn't visible.

## Motors, top edge, left to right

All six plugs have the same shape and the same colours, left to right: **grey, red, white, green**.

| Label | Sleeve |
|---|---|
| `YMotorR` `P1` | `Ymotor...` |
| `XMotor` `P2` | `Xmotor` |
| `ZMotor` `P3` | `Zmotor` |
| `Head1` `P4` | `Head1` |
| `Head2` `P5` | `Head2`, partly visible |
| `YMotorL` `P6` | `Ymotor...`, last letter hidden |

## Sensors, cameras and display, right edge, top to bottom

All four sockets look the same: 5 positions with the second one empty.

| Label | Wires, top to bottom | Sleeve |
|---|---|---|
| `SensorL` `P15` | red, empty, white, green, black | `SensorL` |
| `Down Looking Camera` `P8` | red, empty, white, green, black | `DownLook` |
| `Up Looking Camera` `P9` | red, empty, white, green, black | `UpLook` |
| `Display` `P10` | red, empty, **grey, white**, black | `Display` |

## Others

| Label | Where | Wires |
|---|---|---|
| `SensorR` | Top left, beside the SD slot | Left to right: red, white, black. No green wire visible, unlike `SensorL` |
| `Placement head` `P7` | Middle, long white socket | White, black, orange, red and grey. Right-hand end: black, with white next to it or close by. Rest of the order: ? |
| `SWD` | Right of the large chip | Empty holes, left to right: `D`, `C`, `G`. `G` has the square pad |

## Plugs that can be swapped by mistake

- **The six motors.** A swapped Y or X plug makes homing drive the wrong axis.
- **The four right-edge sockets.** A sensor or camera on the display socket could be damaged.
- **The two peelers and the vibrator.**
- **Pump polarity.**

## Before unplugging

1. Switch off, unplug the 24 V supply, and wait for `L-VCC` to go out.
2. Take these photos, straight on and in good light. They fill the gaps above:
   - `SensorR`, straight down into the plug, to confirm its three wires
   - `Placement head`, looking into the plug so that every wire shows
   - The bottom left corner: 24 V jack, switch, vibrator, and the loose red and black pairs
   - The pump terminal from the side, with both wires visible
   - The vibrator sleeve, turned so its text shows
3. Put a numbered piece of tape on each plug and the same number beside its socket.
4. Unplug by the plastic body, never by the wires. Release the latch first.

## Fitting the debug header

1. **Consider the backup first.** A 3-pin header leaned sideways in the holes often makes good enough contact for
   [reading the chip](BRINGUP.md#part-2-check-the-lock-and-back-up), with the board still in the machine.
2. Four mounting screws are visible, one near each corner of the main area. Look for more under the cables. The
   jack, switch and SD slot sit at the left edge, so the board may have to slide out sideways.
3. Use a right-angle 2.54 mm header if the cover sits close. Check that the hole spacing matches first.
4. Solder with everything unplugged. Afterwards check with a meter that `D`, `C` and `G` aren't
   shorted to each other.
5. Refit, compare every plug with this page, then start the stock machine and home it **before** connecting the Pi.

## Screens, from the labels on their backs

| Screen | Pins in label order | Wires |
|---|---|---|
| Main display | `+5V`, `TX2`, `RX2`, `GND` | red, grey, white, black |
| Each camera screen | `3.3V`, `SDA`, `DC`, `SCL`, `RES`, `GND` | left plug: red, white, green, grey or orange, brown, black (order after green unsure) |

`TX2` is the display talking (to the main board's PA10), `RX2` is it listening (PA9). The `+5V` is a label, not a measurement.

**Is `P10` 5 V?** Very likely. `P10` is the main board end of this cable, its red wire goes to the pad marked `+5V`, and the display is marked `5V ONLY`. DWIN
specifies about 0.5 A lit and recommends a 1 A supply. Still unknown: the exact voltage and how much more it can give. Measure with the screen lit, then do the load test in
[BRINGUP.md](BRINGUP.md).

## Pi at the display, or on `D C G`?

| | At the display plug | `D C G` pads |
|---|---|---|
| Power | Labelled 5 V, spare current unknown | None: needs its own supply |
| Fitting | A plug-in cable, no solder | 3-pin header soldered on the main board |
| Data | One serial line at 115200, which the screen needs too. The Pi sits in the middle and needs two serial ports | Separate, faster, screen untouched |
| Flash and rescue the main board | Later updates probably, first flash and rescue no. See [DISPLAY.md](DISPLAY.md) | Yes |
| If the Pi stops | The screen stops too, unless there is a bypass | The screen keeps working |

**Choice: data over `D C G`. Power from the display plug only if the load test in [BRINGUP.md](BRINGUP.md) passes,** otherwise USB.
