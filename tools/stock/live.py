# Read-only: never halts, resets or writes to the chip's flash. Avoids registers that change when read (UARTs).
import struct,time,logging
from pyocd.core.helpers import ConnectHelper
s=ConnectHelper.session_with_chosen_probe(blocking=False,return_first=True,options={'target_override':'cortex_m','connect_mode':'attach','resume_on_disconnect':False,'frequency':1000000})
if s is None:raise SystemExit('no probe found')
with s:
    t=s.target;r=lambda a:t.read32(a)
    print('CPUID %08x'%r(0xE000ED00),'DBGMCU %08x'%r(0xE0042000),'flash KB',t.read16(0x1FFF7A22),'UID',['%08x'%x for x in t.read_memory_block32(0x1FFF7A10,3)][0][:4]+'...','state',t.get_state())
    cfgr,pll=r(0x40023808),r(0x40023804);print('RCC CR %08x CFGR %08x PLLCFGR %08x'%(r(0x40023800),cfgr,pll),'PLL M %d N %d P %d src %s'%(pll&63,pll>>6&511,((pll>>16&3)+1)*2,'HSE' if pll>>22&1 else 'HSI'))
    ram=bytes(t.read_memory_block8(0x20000000,0x1a000+0x1000));open('ram.bin','wb').write(ram)
    w=lambda a:struct.unpack_from('<i',ram,a-0x20000000)[0];h=lambda a:struct.unpack_from('<H',ram,a-0x20000000)[0]
    print('state',hex(h(0x20000088)),'sub',hex(h(0x2000008a)))
    for n,a in(('X',0x20000134),('Y',0x20000128),('Z',0x20000140),('H1',0x2000014c),('H2',0x20000158)):print(n,'target',w(a),'position',w(a+4))
    print('rows',h(0x20000118));print('up buffer',ram[0x19ce4:0x19ce4+16].hex(),'n',ram[0x107]);print('down buffer',ram[0x19da4:0x19da4+16].hex(),'n',ram[0x10f])
    fl=bytes(t.read_memory_block8(0x8004000,0x898));print('settings in RAM equal flash:',fl==ram[0x1c0:0x1c0+0x898])
    for i,p in enumerate('ABCDE'):
        b=0x40020000+0x400*i;print('GPIO'+p,'MODER %08x IDR %04x ODR %04x AFRL %08x AFRH %08x'%(r(b),r(b+16)&65535,r(b+20)&65535,r(b+32),r(b+36)))
    for n,a in(('TIM10',0x40014400),('TIM11',0x40014800),('TIM12',0x40001800),('TIM13',0x40001c00),('TIM14',0x40002000),('TIM4',0x40000800),('TIM6',0x40001000),('TIM7',0x40001400)):print(n,'CR1 %x PSC %d ARR %d'%(r(a),r(a+0x28),r(a+0x2c)))
    print('IWDG clock/LSI RCC_CSR %08x'%r(0x40023874),'state',t.get_state())
