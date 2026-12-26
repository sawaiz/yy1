# The touchscreen: our own pages, and Wi-Fi in its case

**Our own pages work on the real display, loaded over its existing serial cable.** NeoDen's files are all backed up and can be put back the
same way. The Wi-Fi parts of this page are plans.
Sources: the display's [datasheet][ds], DWIN's [DGUS II guide][dg] and ST's [AN2606][an].

| Inside the case | A Pi Zero W in the corner |
|---|---|
| ![Display board](images/photo-display-inside.jpg) | ![Pi in the display case](images/photo-pi-in-display.jpg) |

## What it is

DWIN DMG10600C070_03WTC: 1024 x 600, capacitive touch, 16 MB flash, 5 V. It draws **500 mA** lit, 120 mA with the
backlight off; DWIN recommends a 1 A supply. The panel is a 50-pin RGB type. `TX2`/`RX2` is the port in use; `TX4`/`RX4`
are spare, but only work with custom code inside the display.

## A Pi in the corner?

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

Done on SN 1645 on 25 December 2026, over the display's own serial line, with NeoDen's main board firmware held still.

| Before a job | Job | Parts |
|---|---|---|
| ![Before a job](images/own-ready.svg) | ![Job](images/own-job.svg) | ![Parts](images/own-load.svg) |
| **Needs you** | **Stopped** | **Saved jobs** |
| ![Needs you](images/own-problem.svg) | ![Stopped](images/own-stopped.svg) | ![Saved jobs](images/own-queue.svg) |
| **Machine** | **Move by hand** | **Setup** |
| ![Machine](images/own-machine.svg) | ![Move by hand](images/own-move.svg) | ![Setup](images/own-setup.svg) |

The Machine page also opens the [movement calibration](IDEAS.md#3-measure-shaking-with-a-phone):

![Movement calibration](images/own-shake.svg)

Drawings from the same source as the files, with example values.

One more page, for [starting up](STARTUP.md), is drawn by the main board itself.

### The design

Two of [four variations](images/ui-options) were chosen on 26 December 2026: the **night poster** ([C](images/ui-options/c-night-poster.jpg)) for the
touchscreen, and the **flight plan** ([D](images/ui-options/d-flight-plan.jpg)) for the [web page](../yy1/page.html). Not used:
[manual page](images/ui-options/a-manual-page.jpg) and [signage](images/ui-options/b-signage.jpg).

Both follow the rules of NASA's 1976 [Graphics Standards Manual](https://www.nasa.gov/wp-content/uploads/2015/01/nasa_graphics_manual_nhb_1430-2_jan_1976.pdf): Helvetica in few sizes, set flush left on fixed
columns, thin rules, empty space, one strong colour. No NASA logo is used, and none may be added: it would suggest a connection that doesn't exist.

- **The board is the picture.** Each job's own board is drawn live in lines, on the Job page too. An outline is still to place, filled is placed, red comes next.
- **Red** means Stop, or what needs a person. A state never depends on colour alone: it also has a word, a mark or a filled shape.
- **Menu, Arm/Disarm and Stop** are in the same place on every page. Every touch area is at least 72 pixels, about 11 mm.
- **Same order on both screens:** Choose, Load, Arm, Home, Check, Place. The mock-ups had Check before Arm, but the camera can only go to a slot when the YY1 is armed and homed.
- **Arming** is one tap on the touchscreen. The web page shows its warnings first, because whoever taps may not see the machine. The button does only what
  it said: a tap on "Disarm" never arms, even if the machine changed a moment earlier. Disarming during a job lets the move finish, then pauses.
- **Job** shows time left, parts placed and the finish time.
  The time comes from this job's own pace, or the last job's until three parts are done.
- **Parts** goes through the slots one at a time, unloaded ones first. The YY1 can't tell what is in a slot, so it shows what someone confirmed.
- **No Camera page.** The size check is on the Job page. If it fails, the job pauses and shows the expected and measured size.
- **Big parts** (over 5 mm) are kept on the nozzle when the camera rejects them. Look again, or put the part back in its tray. Parts from a tape can only be
  thrown away. A big part has to be put back or thrown away before the part can be skipped.

### Results

| Check | Result |
|---|---|
| Loading | Each written file matches the checksum the display works out itself |
| Undo | `--restore` brought all 64 files back to NeoDen's originals, with an earlier set of our pages |
| The earlier light pages | 47 of 47 buttons and a 12-step job by simulated touch. With a real finger the buttons worked, but **holding to arm did not**, so it is gone |
| The black and green Console pages | Loaded through the Pi on 26 December 2026, each file verified |
| **These pages** | Loaded on 26 December 2026, on the second try ([why](REAL_TESTS.md#version-010-flight-plan-and-night-poster-first-attempt)), each file verified. The board drawing shows; the buttons are not confirmed yet |

### The PCB map

**Tap the board** on the Job page, or **Machine → See the board**, for page 51. Astra added the page; it draws live, so one page serves every board. **The drawing is confirmed on the real display; tapping a part is simulated only.**

![The PCB map](images/own-pcb.svg)

- **Tap a part** and the camera goes there at once, if the YY1 is armed and homed and no job is running. Nothing is lowered. The first time, it finds the board marks.
- A tap picks the **nearest** part within 40 pixels. The arrows step to the one before or after, which is how to reach a single LED on the HALO-90.
- **Marks** steps through the board marks instead. The four small arrows jog by 0.1 or 1 mm.
- An outline is still to do, filled is placed, red is selected.

The outline comes from [`yy1/boards`](../yy1/boards) when the job's parts match a stored board; otherwise four corners mark the area. To add a board, choose its
`.kicad_pcb` file in the web page's first step. The browser sends only the edge and where the parts sit, and the Pi keeps that. Or, for the repository:

    python tools/setup/board_outline.py board.kicad_pcb yy1/boards/NAME.json

The page uses two display functions: line drawing (DWIN's basic graphics, command `000A`), which works on the real screen, and the last touch position (register `0016`), not yet confirmed there.
The web's Place step has the same drawing.

### How it works

- **Pages** 40 to 52. Pictures 60 to 72 show their pressed controls. Pictures go in files 57 to 59 and icons in 61, all blank from the factory. Writing
  `5A00 0039` to register `0xDE` selects our pictures; `5A00 0020` selects NeoDen's. After a power cycle the display uses NeoDen's again.
- **Page version** lives in the last eight bytes of file 59, after the picture data. The Pi reads this marker each time it takes the display. The marker identifies the page release. It cannot detect damage to an individual font, button or field file.
- **Fields and buttons** are added to files 14 and 13. All of NeoDen's entries stay as they were. The display reads these two files only when it
  starts, so it needs a restart: `5A A5 07 82 0004 55AA 5AA5`.
- **Fixed words, states and large numbers** are pictures, so they are smooth. Names, measurements and other live text are
  set letter by letter from small pictures of each letter ([Live text](#live-text)).
- **Buttons** report a number at `2F00`: `5A A5 06 83 2F00 01 <number>`.
- **Addresses and button numbers** are in [`touchscreen.json`](../yy1/touchscreen.json), written by the builder and read by the driver.

| Code | Job |
|---|---|
| [`tools/screens/design.py`](../tools/screens/design.py) | What each page looks like |
| [`tools/screens/build.py`](../tools/screens/build.py) | Turns the design into DWIN files |
| [`yy1/touchscreen.py`](../yy1/touchscreen.py) | Sends only what changed |
| [`yy1/panel.py`](../yy1/panel.py) | Connects buttons and pages to the machine, jobs and slots |

From firmware 0.5 the main board handles the on-screen Stop itself, so it doesn't need the Pi. It never replaces the power switch.

### Live text

Loaded on the real display, not yet looked at closely.

DWIN's own smooth font files (`GTF`, or a "gray word library" for text) aren't documented, and this display holds no example. So each letter is a small
icon, and the controller works out where every letter goes:

- **Letters** are 101 characters of Helvetica Neue in six size and colour styles, plus digits for the large figures, drawn by
  [`font.py`](../tools/screens/font.py) on black into blank files 18 to 21.
  They cover plain English text plus `… ° ± µ Ω × –`. Accents are dropped, and anything else shows as `?`.
- **A line of text** is one "basic graphics" field (`5A21`). The controller writes `<file>07`, the number of letters, then X, Y and icon number for each,
  and `FF00`. That is 6 bytes for each letter, where the built-in font needed 1.
- **Letter widths** are in [`font.json`](../yy1/font.json). The driver uses them to align text, and ends a line that is too long with `…`.

| Measured on the real display | One display cycle |
|---|---|
| Nothing drawn this way | 114 ms |
| 10 letters pasted from a stored page | 170 ms |
| 40 letters pasted from a stored page | 347 ms |

Pasting is too slow, which is why letters are icons. **Icon speed hasn't been measured yet.** If icons are slow too, the fallback is the built-in font for the
longest lines.

### Commands

```
python tools/bench/screen_dump.py FOLDER              copy files 16 to 63
python tools/bench/screen_dump.py FOLDER --hidden     copy files 0 to 15, through blank file 17
python tools/screens/build.py FOLDER PAGES            make our pages
python tools/screens/preview.py FOLDER                draw them with example values
python tools/bench/screen_install.py FOLDER PAGES     check the backup, then load them
python tools/bench/screen_install.py FOLDER PAGES --demo
python tools/bench/screen_install.py FOLDER --restore
python tools/bench/screen_live.py                     real screen, simulated machine (--check presses the buttons itself)
```

They need the Debug Probe. Loading takes about 2 minutes. **Never switch off or interrupt a write.** The display should keep answering on
serial even with damaged pages, because its own system is separate, but that hasn't been tested. Never update the display's system (`T5L` files) this way.

### What a page can do

| Wanted | Possible? |
|---|---|
| Any layout, colours, labels, icons | Yes. A page picture is 40 to 100 KB, about 5 to 10 s to load |
| Live text, numbers, bars, maps, outlines, curves | Yes |
| Buttons, number and text entry, sliders, popups | Yes. Buttons are tested, the others are used by NeoDen's pages |
| Room | The twelve pages with the HALO-90 map fill about 99% of files 57 to 59, the icons 84% of file 61, and the letters up to 84% of files 18 to 21. More fits in blank files or if NeoDen pages are given up |
| A small camera picture | Probably: the display can show a JPEG from its memory. A 20 KB one takes about 2 s at 115200 baud, 0.3 s at 806400. Not tried |
| Live video | No |

## Backup of the stock screens

**Complete: all 64 files, 16 MB**, from SN 1645. Every file matches the CRC-16 the display works out itself (register `0xE0`).

| File | Content |
|---|---|
| 0 | Built-in font |
| 1 to 12 | Not studied |
| 13 | 370 touch areas, listed in [BUTTONS.md](BUTTONS.md) |
| 14 | Fields: an index of pages, then 32 bytes for each field |
| 16 | **Sounds**, such as the button beep: 8 clips of sign-and-level samples, 0.1 to 1 s long at 32 kHz. Earlier notes called this a font, which was wrong |
| 22 | Start-up values for the fields |
| 23 to 29 | Looks like fonts |
| 32 to 56 | **57 full-screen pictures** |
| 60 | 58 icons: buttons, locks, arrows, sliders |
| 62 | One test icon, "flash1" |
| 15, 17 to 21, 30, 31, 57 to 59, 61, 63 | Blank. Our pages use 57 to 59 and 61, and our letters 18 to 21 |

The internal database (512 KB) is copied too. It looks random, its purpose is unknown, and there is no checksum to compare.

**The files are in [backup/display-20261225](../backup/display-20261225/), with every picture as an ordinary JPEG.** They are NeoDen's work, with no licence
from them. The database is kept out of the repository because nobody knows what it holds. The display's own system can't be read this way and isn't in the backup.

### Register `0x00AA`

| Job | Data after `5A A5 0F 82 00AA` |
|---|---|
| Read, files 16 to 63 only | `5A 01 <file> <offset, 3 bytes, in words> <address> <words> 0000` |
| **Write** 32 KB | `5A 02 <block, file x 8> <address> <delay> 00000000` |
| **Copy** files 0 to 31 inside the display | `5A 03 <from> <to> <count> 00000000`, two bytes each |

Poll `0x00AA` until the first byte is no longer `5A`. The display refuses to send files 0 to 15, but copying each to a blank file and reading that works.
DWIN's V2.8 guide prints the read mode as `10`, which does nothing; [V2.9][dg29] corrects it to `01`.

Register `0x0C` changes the serial speed until it is changed back or the power is cut. 806400 baud was stable for the whole backup, seven times the
stock speed. The pixel export (`0xE2`) never finished on this display (version `65 22`).

### Library format (`.ICL`)

`DGUS_3`, CRC-16/Modbus of the rest (low byte first), size of the rest (4 bytes), width `0400`, picture count, `00`, then a 4-byte offset for each page number
(0 = none). Each picture is width, height, JPEG header length, 4-byte data length, then a baseline JPEG. Its scan header is padded with `FF` so the data starts
on a 4-byte boundary, which ordinary viewers reject; [`icl.py`](../tools/screens/icl.py) undoes that.

## Wi-Fi inside the display: an ESP instead of a Pi

**Yes, this could work, and it's how Prusa does it.** The empty footprint at the top of the display board (`TXD RXD IO1 IO0 GND 3V3 RST`)
matches the pins of DWIN's WIFI-10 module, which is an ESP8266. According to [DWIN's module guide][wifi]:

- it has **its own serial port** on the display's processor, at 921600 baud, separate from the main board's cable
- it reads and writes the display's memory with the same `82` and `83` commands
- it needs 3.3 V at up to 300 mA

So an ESP there could leave a command in the display's memory and the main board could collect it over the cable it already has. **No wire would be cut.**

```
browser, phone, agent  <-- Wi-Fi -->  ESP  <-- 921600 -->  display memory  <-- existing cable -->  main board
```

**Prusa's version:** the ESP is [only a network card][prusa]. The web pages and all logic run in the printer's own STM32. Here the ESP would serve the page itself,
because the link to the main board is slower.

| | ESP on the display | Pi Zero W |
|---|---|---|
| Web page, status, start, pause, manual control | Yes | Yes |
| API for an agent | Yes, simple | Yes, with the existing Python tools |
| Job keeps running if Wi-Fi drops | Only if the **main board** runs the job | Yes, the Pi runs it |
| Live screen pages | Yes, next to the memory they use | Through the main board |
| Extra camera, photo storage | No, or very limited | Yes |
| First flash and rescue of the main board | No | Yes, on `D C G` |
| Start-up, power | About a second, 0.3 A peak at 3.3 V | Much slower, more power |
| Update over Wi-Fi | Yes, itself. Screen pages too. Main board only with a loader | All of it |

**Suggestion:** ESP for the web page and screen, with the job runner moved into the main-board firmware. Add a Pi or use a computer only for extra cameras
and heavier work.

**Which module:** only a 7-pad module like DWIN's own fits the pads, and it has little memory. An ESP-12 has 16 pads and doesn't fit. A small
**ESP32-S3 or C3 board** (about 18 x 22 mm) on four short wires is the better choice: `+5V`, `GND`, `TXD`, `RXD`.

**The power parts are missing.** The photo shows an empty outline for a regulator and empty places for its capacitors, so `3V3` on these pads is
almost certainly dead. A module on the pads would need all of them fitted. A small ESP32 board has its own regulator and runs from `+5V` instead.

### How much 5 V is there?

Nobody has published what the main board can supply. Known: the display needs 0.5 A and DWIN recommends a 1 A supply. The rest are typical figures, not measurements:

| On the display's 5 V | Usual total | Short peaks |
|---|---|---|
| Display alone | 0.5 A | - |
| With a small ESP32 board | about 0.6 A | 0.85 to 1 A |
| With a Pi Zero W | 0.65 to 0.85 A | about 1 A |

**A Pi Zero W is probably not too much**, but it minds a voltage dip more: it can restart or damage its SD card. The load test in [BRINGUP.md](BRINGUP.md) (10 ohm,
5 W, screen lit) covers both. Above 4.75 V, either is fine. If it fails, use a separate 5 V supply with a shared ground.

**Not proven yet**
1. That this port is switched on in the display as sold. It's marked reserved in the datasheet.
2. That `+5V` has enough current to spare.
3. Which direction `TXD` and `RXD` are named for.
4. Whether the display keeps up when both ports are busy.

**First test, no soldering to the machine's wiring:** with the screen lit, measure `TXD` and `RXD` to `GND`; neither may be above 3.3 V. Then connect a 3.3 V USB serial adapter's
receive, transmit and ground to the pads and send `5A A5 04 83 00 0F 01` at 921600 baud. A reply starting `5A A5 06 83` proves the idea.

## Driving the panel directly from the Pi

Possible, but it replaces DWIN's board, and the main board's own screen stops working.

| Way | Needs | Verdict |
|---|---|---|
| Keep DWIN's board, own pages | Screen files | **Works, see above** |
| HDMI board to the 50-pin panel cable | A driver board matching the panel, touch wired to the Pi's I2C, 5 V for both | Best for a fully free interface. Reversible: the cables plug back in |
| Pi header straight to the panel | About 20 to 28 pins, plus backlight and panel voltages | No: it uses the serial pins |

50-pin panels are not all wired alike, and a wrong one can be damaged. The label on the panel itself has to be read first. For a rich interface, the
phone or computer page is far less work.

[ds]: https://evelta.com/content/datasheets/353-DMG10600C070_03WTC.pdf
[dg]: https://dwin-global.ir/downloads/T5L_DGUS_V2.8.pdf
[an]: https://www.st.com/resource/en/application_note/cd00167594-stm32-microcontroller-system-memory-boot-mode-stmicroelectronics.pdf
[dg29]: https://ecdn6.globalso.com/upload/p/1355/source/2025-02/T5L_DGUSII-Application-Development-Guide-V2.9-0207.pdf
[wifi]: https://ecdn6.globalso.com/upload/p/1355/source/2025-04/WiFi-Module-Interface-User-Guide_V1.3.4.pdf
[prusa]: https://github.com/prusa3d/Prusa-Firmware-Buddy/blob/master/doc/wifi/esp-nic.md
