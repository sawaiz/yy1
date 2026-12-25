import struct
from unicorn import *;from unicorn.arm_const import *
fw=open('fw.bin','rb').read()
def mk():
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS);u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
    u.mem_map(0x8000000,0x80000);u.mem_write(0x8000000,fw);u.mem_map(0x20000000,0x20000)
    u.mem_map(0x40000000,0x80000);u.mem_map(0x42000000,0x2000000);u.mem_map(0xE0000000,0x100000)
    u.mem_write(0xE000ED88,struct.pack('<I',0xF<<20));u.reg_write(UC_ARM_REG_FPEXC,0x40000000)
    try:u.reg_write(UC_ARM_REG_CPACR if 'UC_ARM_REG_CPACR' in globals() else UC_ARM_REG_C1_C0_2,0xF<<20)
    except Exception:pass
    u.reg_write(UC_ARM_REG_SP,0x2001f000);return u
r8=lambda u,a:u.mem_read(a,1)[0]
r16=lambda u,a:struct.unpack('<H',u.mem_read(a,2))[0]
def rx(u,handler,base,byte):
    u.mem_write(base,struct.pack('<H',0x20));u.mem_write(base+4,struct.pack('<H',byte));u.mem_write(base+12,struct.pack('<H',0x202c))
    u.reg_write(UC_ARM_REG_LR,0x8000001);u.emu_start(handler|1,0x8000000,count=5000)
def up(reply,mode=1,threshold_step=0x15):
    u=mk();u.mem_write(0x200000b4,struct.pack('<H',0x15));u.mem_write(0x20000d44+0x32,bytes([mode]))
    for i,b in enumerate(reply):
        rx(u,0x801a52c,0x40004800,b)
    n=r8(u,0x20000107)
    if n!=255:return n,None
    u.emu_start(0x801157c|1,0x8011810,count=200000)
    x,y,w,h,a=struct.unpack('<ffHHf',u.mem_read(0x20019780,16));return n,(round(x,2),round(y,2),w,h,round(a,2)),'accepted=%d'%r8(u,0x200000cc)
def le(*v):return struct.pack('<%dH'%len(v),*v)
if __name__=='__main__':
    print('centre      ',up(le(12000,12000,2800,2800,0)))
    print('offset      ',up(le(12280,11720,2800,5600,100)))
    print('mode 4      ',up(le(12280,11720,2800,5600,100),4))
    print('angle 1471  ',up(le(12000,12000,2800,2800,1471)))
    print('9 bytes     ',up(le(12000,12000,2800,2800,0)[:9]))
    print('size 0x0    ',up(le(12000,12000,0,0,0)))
    print('size max    ',up(le(12000,12000,65535,65535,0),4))
    print('all 0xFF    ',up(b'\xff'*10,4))
