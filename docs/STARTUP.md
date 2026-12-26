# Start-up, and when the Pi is not there

Firmware 0.9 was [written to SN 1645's main board](REAL_TESTS.md#firmware-09-on-the-main-board) on 26 December 2026. It starts there and talks to the Pi; nothing has been moved with it yet.

![Start page](images/own-start.svg)

The main board draws this page by itself, over the display's normal cable. It works with no Pi connected.

## What happens after switching on

| Time | Main board | Screen |
|---|---|---|
| At once | Everything off, nothing moves | The display's own logo |
| When the display answers | Raises its speed from 115200 to 806400 baud | Start page, with a clock |
| Pi's program begins | Told by the Pi | "Pi is on, starting its software" |
| Pi's heartbeat arrives | Lends the screen to the Pi | Job page |
| No Pi after 3 minutes | Keeps waiting, forever if need be | "The controller isn't answering", and what to check |
| Settings file cannot be read | Waits; the Pi looks again every 10 seconds | "Setup isn't finished" |

**Before our firmware is written for good, NeoDen's still starts first.** Until then you see NeoDen's screens and the machine homes itself,
until [ours is started from memory](PI_SETUP.md#5-start-our-firmware-from-memory).

## When the Pi goes quiet

| After | What the main board does |
|---|---|
| 1 second | Finishes the move, lifts the nozzle, keeps the part and its position. During homing it stops instead |
| At the same time | Takes the screen back: "Connection to the Pi lost" |
| Pi returns | The Pi reconnects by itself and gets the screen back. **A person must arm and home again.** A paused job keeps its place if the Pi's program kept running |
| 15 minutes | Switches motors, pump and vacuum off. A held part drops |

During a disconnect the start page shows the vacuum sensor for each nozzle and the time until automatic shutoff while the pump or a valve is on. The rotation motors can rest after five minutes while a sensor still reads **held**. The countdown uses the main board's own shutoff timer.

On the start page, **Stop** and **Switch motors, pump and vacuum off** work without the Pi. Stop on every page is now handled by the
main board itself, so it works even if the Pi has frozen. It is still software: the power switch is the only real cut-off.

## Finding out what went wrong

The main board keeps its last 16 events in memory that survives a crash or a watchdog reset, but not a power cut: starts, stops, lost
connections, and the command or code address at a crash. `M122` lists them, and the Pi shows them as `board` in `/api/status`.

The Pi asks for this every five seconds. If the board restarted in the meantime, it disarms and says why. The answer also says whether the
pump, both vacuum valves and the nozzle motors are on, and the Pi corrects its own idea to match: a part whose vacuum went off counts as
dropped, and one whose nozzle motor rested (five minutes) has to be looked at again before it is placed.

## How the Pi and the board talk

    Pi program  <- ports 9001, 9002 ->  OpenOCD  <- D C G ->  mailbox in the main board's memory

The mailbox is SEGGER's RTT layout, which OpenOCD already supports. One stream carries commands, the other the touchscreen. Commands carry
a checksum, and a damaged one is sent again. Files: [mailbox.c](../firmware/src/mailbox.c), [screen.c](../firmware/src/screen.c),
[journal.c](../firmware/src/journal.c), [link.py](../yy1/link.py), [display.py](../yy1/display.py), [tools/pi](../tools/pi).

## Still open

- Timing on the real pads with a Pi Zero W: how fast the link is, and whether motor noise disturbs it
- Whether the Zero W keeps its one-second heartbeat under load. If not, a job would pause for no good reason
- Whether sensing the YY1's power on `D` works on the real pads ([how](PI_SETUP.md#4-install-the-control-service))
- If the Pi itself restarts, the job comes back paused at the same part ([how](JOBS.md#after-a-restart))
- The pages are on the real display, but not yet tried by touch
