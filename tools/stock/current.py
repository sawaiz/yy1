from emu import *
R=lambda u,a:struct.unpack('<I',u.mem_read(a,4))[0]
def go(arg,master=100):
    u=mk();cfg=0x20010000;u.mem_write(0x20000010,struct.pack('<I',cfg));u.mem_write(cfg+0x38,bytes([master]))
    u.reg_write(UC_ARM_REG_R0,arg);u.reg_write(UC_ARM_REG_LR,0x8000001);u.emu_start(0x800b910|1,0x8000000,count=3000)
    return [R(u,0x40000834+4*i) for i in range(4)],[R(u,a)&0xffff for a in(0x20000090,0x20000092,0x20000094,0x40001c28)]
print('argument: current% [nozzles Z X Y]   timer values (smaller = faster)')
for s in range(0,101,10):print(s,*go(s))
