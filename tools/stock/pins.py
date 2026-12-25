# run the stock set-up functions and show how each pin ends up
from emu import *
import sys
u=mk()
from unicorn import *
def run(f,r0=0,r1=0,r2=0):
    u.reg_write(UC_ARM_REG_R0,r0);u.reg_write(UC_ARM_REG_R1,r1);u.reg_write(UC_ARM_REG_R2,r2)
    u.reg_write(UC_ARM_REG_LR,0x8000001);u.emu_start(f|1,0x8000000,count=300000)
run(0x80016dc)
for f,a,b in((0x801a2c8,115200,0),(0x801a474,115200,0),(0x801a5f4,115200,0),(0x800c214,0x63,0x14),(0x800c0c0,0x5db,0x31),(0x800bffc,0x5db,0x31),(0x800bf38,0x5db,0x31),(0x800be70,0x5db,0xf),(0x800bda8,0x5db,0x1d)):run(f,a,b)
if len(sys.argv)>1:
    run(0x801a9e8,int(sys.argv[1]));run(0x801aa50,int(sys.argv[1]))
R=lambda a:struct.unpack('<I',u.mem_read(a,4))[0]
for p in range(5):
    b=0x40020000+0x400*p
    for n in range(16):
        m=R(b)>>2*n&3;af=R(b+0x20+4*(n>>3))>>4*(n&7)&15;pu=R(b+12)>>2*n&3;od=R(b+4)>>n&1
        if m or pu:print('P%s%d %s%s%s'%('ABCDE'[p],n,('in','out','AF%d'%af,'analog')[m],' od' if od else '',('',' pullup',' pulldown','')[pu]),end='; ')
print()
for n,a in(('TIM10 X',0x40014400),('TIM11 Y',0x40014800),('TIM12 H2',0x40001800),('TIM13 H1',0x40001c00),('TIM14 Z',0x40002000),('TIM4',0x40000800)):print(n,'CR1 %x PSC %d ARR %d CCMR1 %x CCMR2 %x CCER %x CCR %d %d %d %d'%tuple(R(a+o) for o in(0,0x28,0x2c,0x18,0x1c,0x20,0x34,0x38,0x3c,0x40)))
print('NVIC prio AIRCR...',{i:u.mem_read(0xE000E400+i,1)[0]>>4 for i in(25,26,37,38,39,43,44,45,54,55)})
