# The touchscreen: updating it, and a Pi in its case

Nothing here has been tried on the machine except the live text in [REAL_TESTS.md](REAL_TESTS.md).
Sources: the display's [datasheet][ds], DWIN's [DGUS II guide][dg] and ST's [AN2606][an].

| Inside the case | A Pi Zero W in the corner |
|---|---|
| ![Display board](images/photo-display-inside.jpg) | ![Pi in the display case](images/photo-pi-in-display.jpg) |

## What it is

DWIN DMG10600C070_03WTC: 1024 x 600, capacitive touch, 16 MB flash, 5 V. It draws **500 mA** lit, 120 mA with the
backlight off; DWIN recommends a 1 A supply. The panel is a 50-pin RGB type. `TX2`/`RX2` is the port in use; `TX4`/`RX4`
are spare, but only work with custom code inside the display.

## Is the corner a good place for a Pi?

**Yes for space, if the cover still closes.** It's a large bare area, and the Pi covers the spot DWIN reserved for a Wi-Fi module
and its antenna. Still to check:

- **Depth:** the Pi needs roughly 5 mm for its own parts, plus insulation below and room for wires.
- **Shorts:** the display has bare pads and folded metal tabs under and beside the Pi. Use a plastic sheet or nylon standoffs, not tape alone.
- **Wi-Fi:** the rear cover is also a circuit board. Test signal strength with it closed.
- **Heat:** a closed plastic case with the backlight running. Check the Pi's temperature after an hour.
- **SD card:** it faces the case wall, so allow a way to remove it.

### Power

The display's `+5V` is right there. The display needs 0.5 A and a Zero W can briefly need about as much again, so allow 1 A in
total. What the main board can supply is **unknown**: run the load test in [BRINGUP.md](BRINGUP.md) first. Never power the Pi by USB at the same time.

### Data: the Pi in the middle

```
main board  PA9  TX ---> Pi serial 1 RX        Pi serial 2 TX ---> display RX2
main board  PA10 RX <--- Pi serial 1 TX        Pi serial 2 RX <--- display TX2
                       common ground everywhere
```

Lift the `TX2` and `RX2` wires inside the case and join both halves to the Pi. The Zero W has one serial port on its header,
so the display side needs a small **3.3 V** USB serial adapter. **Measure first:** a jumper selects 3.3 V logic or RS-232, and
RS-232 would destroy the Pi. An idle `TX2` near 3.3 V is logic level; a negative voltage is RS-232.

This works only with **our** firmware on the main board. NeoDen's firmware expects a screen there, not commands. It also means that a
crashed Pi takes the touchscreen with it, so fit a plug that can bypass the Pi.

## Serial line or `D C G`?

| Feature | Serial (display cable) | `D C G` debug pads |
|---|---|---|
| Commands, stop, status, watchdog | Yes, with our firmware | Yes, with our firmware |
| Live text and new screen pages | Yes | Yes, passed on by the main board |
| First installation of our firmware | **No** | Yes |
| Later main board updates | Probably, see below | Yes |
| Rescue a board that won't start | No, unless `BOOT0` can be reached | Yes |
| Live debugging, reading memory | No | Yes |
| Speed | About 11 KB/s at 115200 baud | Much faster |
| Wire length | Made for a cable | Keep under about 15 cm, so not from the display case |
| Touchscreen's line stays free | No, shared or split | Yes |

**Use `D C G` once with the Debug Probe to install and rescue.** Daily control can then run over either.

## Updating the main board over the display cable

The STM32F407 has a loader in ROM that listens on USART1, `PA9`/`PA10`: the display's own line. It uses 8 bits, **even**
parity, 1 stop bit. Our firmware could stop everything and jump to it on command. Before relying on that:

- Every output must be safe while the loader runs, because our code isn't running. Test with the motors unplugged.
- The loader takes the first port that talks. It also listens on `PC10`/`PC11`, the up-camera's line, so that has to be quiet.
- An interrupted update leaves no working firmware. Recovery then needs `D C G`, so do it with the probe at hand.
- Never send its "readout unprotect" command.

## New screen pages without opening the display

DWIN's guide documents this, with an example. Register `0x00AA` copies a 32 KB block from the display's memory to its flash:

1. Write 32 KB to display memory in about 137 messages of 240 bytes.
2. `5A A5 0F 82 00AA 5A 02 <block> <address> <delay> 00000000` starts the copy. Block = file number x 8.
3. Read `0x00AA` until the first byte is no longer `5A`, then go to the next block.
4. Restart the display: `5A A5 07 82 0004 55AA 5AA5`.

At 115200 baud a block takes about 3 s and a megabyte at least 90 s.

**Risks**

- **It overwrites NeoDen's pages and we have no copy.** The guide does describe a serial read (`0x00AA`, mode `10`), but only for files
  16 to 31. Backgrounds usually start at 32, and touch areas and fields are in 13 and 14, so that isn't a full backup.
- A block written to the wrong place gives a black screen. The SD slot inside the case is the way back, but only with a full set of files.
- Don't update the display's own system (the `T5L` files) over serial.

**Order of work:** save files 16 to 31, ask NeoDen for the rest or buy a second display, load one unused file number, then real pages.

## Driving the panel directly from the Pi

Possible, but it replaces DWIN's board, and the main board's own screen stops working.

| Way | Needs | Verdict |
|---|---|---|
| Keep DWIN's board, own pages | Screen files | **Start here.** Any layout, live values, and pictures sent over serial at a few seconds each |
| HDMI board to the 50-pin panel cable | A driver board matching the panel, touch wired to the Pi's I2C, 5 V for both | Best for a fully free interface. Reversible: the cables plug back in |
| Pi header straight to the panel | About 20 to 28 pins, plus backlight and panel voltages | No: it uses the serial pins |

50-pin panels are not all wired alike, and a wrong one can be damaged. The label on the panel itself has to be read first. For a rich interface, the
phone or computer page is far less work.

[ds]: https://evelta.com/content/datasheets/353-DMG10600C070_03WTC.pdf
[dg]: https://dwin-global.ir/downloads/T5L_DGUS_V2.8.pdf
[an]: https://www.st.com/resource/en/application_note/cd00167594-stm32-microcontroller-system-memory-boot-mode-stmicroelectronics.pdf
