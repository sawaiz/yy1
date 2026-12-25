"""Run our firmware from the YY1's RAM through the Debug Probe. Flash is never written.

    make -C firmware build/yy1ram.elf
    python tools/bench/ram.py M115 M119

Needs pyocd and arm-none-eabi-gcc. Resetting the board at the start and the end frees the motors, and the stock
firmware then HOMES THE MACHINE BY ITSELF. Keep the bed clear and a hand on the power switch.
"""
import subprocess,time,sys,logging
from pathlib import Path
from pyocd.core.helpers import ConnectHelper
logging.disable(logging.WARNING)
E=str(Path(__file__).resolve().parents[2]/'firmware/build/yy1ram.elf');IMG=E[:-3]+'img'
subprocess.run(['arm-none-eabi-objcopy','-O','binary',E,IMG],check=True)
sym={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['arm-none-eabi-nm',E],text=True).splitlines() if len(l.split())==3}
img=open(IMG,'rb').read()
s=ConnectHelper.session_with_chosen_probe(blocking=False,return_first=True,options=dict(target_override='cortex_m',connect_mode='attach',resume_on_disconnect=False,auto_unlock=False,frequency=2000000,no_config=True))
s.open();t=s.target
assert t.read32(0xE0042000)&0xfff==0x413
t.reset_and_halt();t.write_memory_block8(0x20000000,list(img));assert bytes(t.read_memory_block8(0x20000000,len(img)))==img
t.write_core_register('primask',1);t.write_core_register('sp',sym['_estack']);t.write_core_register('pc',sym['reset_handler']&~1);t.write_core_register('xpsr',0x01000000);t.resume()
time.sleep(.3);tail=0
def push(b):
    h=t.read32(sym['bench_in_head'])
    for i,c in enumerate(b):t.write8(sym['bench_in']+(h+i)%256,c)
    t.write32(sym['bench_in_head'],h+len(b))
def ask(line,wait=60):
    """Heartbeats while waiting: if this script dies, the firmware's own watchdog stops the machine."""
    global tail
    push(line.encode()+b'\n');t0=hb=time.time();out=b''
    while time.time()-t0<wait:
        n=t.read32(sym['bench_out_head'])
        while tail<n:out+=bytes([t.read8(sym['bench_out']+tail%4096)]);tail+=1
        if out.endswith(b'COMPLETE\n') or b'error:' in out and out.endswith(b'\n'):break
        if time.time()-hb>.2:push(b'\x05');hb=time.time()
        time.sleep(.004)
    else:push(b'\x18');raise SystemExit('no answer to '+line+'; stop sent')
    return out.decode().strip().split('\n')
def done():
    push(b'\x18');time.sleep(.1);t.reset();print('reset: stock firmware running, it homes itself');s.close()
if __name__=='__main__':
    try:
        for l in sys.argv[1:]:print(l,'->',ask(l))
    finally:done()
