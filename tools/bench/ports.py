"""Talk to the YY1's cameras and display through the main board, without touching its flash.

The chip is reset and held, so every pin is released and the motors, pump and valves are off. A two-instruction
idle loop runs from RAM; the serial ports are driven by DMA over the debug link. Power-cycling brings back the stock
firmware. Only stock camera commands and DGUS II reads belong here: the camera firmware has no backup.
"""
import struct,time,logging
from pyocd.core.helpers import ConnectHelper
logging.disable(logging.WARNING)
RCC=0x40023800
class Port:
    #            usart      rx stream   tx stream   flag reg/clear, shifts      port pins(tx,rx)
    def __init__(s,b,usart,dma,rs,ts,gpio,tx,rx,buf):
        s.b,s.u,s.dma,s.rs,s.ts,s.buf=b,usart,dma,rs,ts,buf;s.seen=0;w,r=b.w,b.r
        for p in(tx,rx):
            r32=r(gpio);w(gpio,(r32&~(3<<2*p))|2<<2*p);v=r(gpio+12);w(gpio+12,(v&~(3<<2*p))|1<<2*p)
            a=gpio+0x20+4*(p>>3);v=r(a);w(a,(v&~(15<<4*(p&7)))|7<<4*(p&7))
        w(usart+8,139);w(usart+0x14,0xC0);w(usart+12,0x200C)       # 115200 from 16 MHz, DMA both ways
        st=dma+0x10+0x18*rs;w(st,0);w(st+8,usart+4);w(st+12,buf);w(st+4,4096);w(st,4<<25|1<<10|1<<8|1)
    def count(s):return (4096-s.b.r(s.dma+0x10+0x18*s.rs+4))%4096
    def read(s):
        n=s.count()
        if n==s.seen:return b''
        d=bytes(s.b.t.read_memory_block8(s.buf,4096));o=d[s.seen:n] if n>s.seen else d[s.seen:]+d[:n];s.seen=n;return o
    def send(s,data):
        t=s.b.t;a=s.buf+4096;t.write_memory_block8(a,list(data));st=s.dma+0x10+0x18*s.ts;s.b.w(st,0)
        s.b.w(s.dma+(8 if s.ts<4 else 12),0x3F<<(0,6,16,22)[s.ts&3]);s.b.w(st+8,s.u+4);s.b.w(st+12,a);s.b.w(st+4,len(data));s.b.w(st,4<<25|1<<10|1<<6|1)
    def ask(s,data,wait=1.0,quiet=.12):
        s.read();s.send(data);t0=time.time();out=b'';first=None;last=None
        while time.time()-t0<wait:
            o=s.read()
            if o:out+=o;last=time.time();first=first or last-t0
            elif last and time.time()-last>quiet:break
            time.sleep(.005)
        return out,first
class Bench:
    def __enter__(s):
        s.s=ConnectHelper.session_with_chosen_probe(blocking=False,return_first=True,options=dict(target_override='cortex_m',connect_mode='attach',resume_on_disconnect=False,auto_unlock=False,frequency=2000000,no_config=True))
        if s.s is None:raise SystemExit('Debug Probe not found on USB')
        s.s.open();t=s.t=s.s.target
        if t.read32(0xE0042000)&0xfff!=0x413:raise SystemExit('not the YY1 main board')
        ours=t.read32(0x20010000)==0xE7FEB672
        if not ours and t.read16(0x20000088)!=0xfff0:raise SystemExit('machine is busy; nothing touched')
        t.reset_and_halt();t.write32(0x20010000,0xE7FEB672)                 # cpsid i; b .
        t.write_core_register('primask',1);t.write_core_register('sp',0x20018000);t.write_core_register('pc',0x20010000);t.write_core_register('xpsr',0x01000000);t.resume()
        s.w=t.write32;s.r=t.read32
        s.w(RCC+0x30,s.r(RCC+0x30)|0x1F|1<<21|1<<22);s.w(RCC+0x40,s.r(RCC+0x40)|1<<17|1<<18);s.w(RCC+0x44,s.r(RCC+0x44)|1<<4)
        s.up=Port(s,0x40004800,0x40026000,1,3,0x40020800,10,11,0x20002000)
        s.down=Port(s,0x40004400,0x40026000,5,6,0x40020C00,5,6,0x20006000)
        s.screen=Port(s,0x40011000,0x40026400,2,7,0x40020000,9,10,0x2000A000)
        return s
    def __exit__(s,*a):s.s.close()
