"""Feeds down-camera replies to NeoDen's own code in an emulator and shows what it makes of them.

Needs fw.bin (the stock firmware) in the current folder. Nothing touches a machine.
"""
import struct
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu import mk, rx, r8, r16, le
from unicorn import UC_HOOK_CODE

COUNT, STEP2, STATE, STEP, WAIT, BUF = 0x2000010F, 0x200000B6, 0x20000088, 0x2000008A, 0x200000B2, 0x20019DA4
SETTINGS = 0x2000000C                          # where the firmware keeps its pointer to the feeder settings
s32 = lambda u, a: struct.unpack('<i', u.mem_read(a, 4))[0]
half = lambda v: struct.pack('<H', v)
USART2 = 0x40004400


def ready(expect):
    u = mk()
    u.mem_write(STEP2, half(expect))
    u.mem_map(0x30000000, 0x1000)                  # a settings block of our own
    u.mem_write(WAIT, half(1))
    return u


def feed(u, data):
    """Bytes the receive interrupt takes before it calls the answer complete, or None."""
    for i, b in enumerate(data):
        rx(u, 0x801A388, USART2, b)
        if r8(u, COUNT) == 255:
            return i + 1
    return None


def run(u, start, stop):
    u.emu_start(start | 1, stop, count=200000)


def mark(reply, u=None):
    """(bytes used, X, Y, state after). X and Y in mm; state 4 means the mark was accepted."""
    u = u or ready(1)
    used = feed(u, reply)
    u.mem_write(STATE, half(3)); u.mem_write(STEP, half(3))
    run(u, 0x800D506, 0x800D608)
    return used, s32(u, 0x200000E0) / 100, s32(u, 0x200000E4) / 100, r16(u, STATE)


def loose(reply, u=None):
    """(bytes used, X mm, Y mm, extra 90 degrees, state after). State 7 means go and pick."""
    u = u or ready(2)
    u.mem_write(SETTINGS, struct.pack('<I', 0x30000000))
    used = feed(u, reply)
    if used is None:
        return (None,)
    u.mem_write(STATE, half(6)); u.mem_write(STEP, half(0x1FA7))
    run(u, 0x800F4A4, 0x800F5E6)
    return used, s32(u, 0x200000EC) / 1e5, s32(u, 0x200000F0) / 1e5, r8(u, 0x200000F4), r16(u, STATE)


def part(x, y, w, h, angle, last=0):
    return le(x, y, w, h, angle, last)


if __name__ == '__main__':
    print('ONE MARK: bytes used, X mm, Y mm, state (4 = accepted)')
    for name, r in (('centred', le(12000, 12000, 700, 700)), ('X +2500', le(14500, 12000, 700, 700)),
                    ('Y +2500', le(12000, 14500, 700, 700)), ('size zero', le(12000, 12000, 0, 0)),
                    ('all FF', b'\xff' * 8), ('all zero', bytes(8))):
        print(' %-10s' % name, mark(r))
    print('LOOSE PARTS: bytes used, X mm, Y mm, add 90, state (7 = go and pick)')
    for name, r in (
        ('real reply', bytes.fromhex('016432d417a716770500007f00')),
        ('X +2500', b'\1' + part(14500, 12000, 1000, 500, 0)),
        ('Y +2500', b'\1' + part(12000, 14500, 1000, 500, 0)),
        ('wide 0', b'\1' + part(12000, 12000, 1000, 500, 0)),
        ('wide 30 deg', b'\1' + part(12000, 12000, 1000, 500, 524)),
        ('wide 90 deg', b'\1' + part(12000, 12000, 1000, 500, 1571)),
        ('tall 0', b'\1' + part(12000, 12000, 500, 1000, 0)),
        ('tall 90 deg', b'\1' + part(12000, 12000, 500, 1000, 1571)),
        ('square 90', b'\1' + part(12000, 12000, 500, 500, 1571)),
        ('two parts', b'\2' + part(14500, 12000, 1000, 500, 0) + part(9500, 12000, 1000, 500, 0)),
        ('none found', b'\0')):
        print(' %-12s' % name, loose(r))
    u = ready(2)
    loose(b'\1' + part(14500, 9500, 1000, 500, 0), u)
    u.mem_write(COUNT, b'\0')
    print(' then "none"  ', loose(b'\0', u), '<- the previous part again')
