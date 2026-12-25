# Runs suspected stock-firmware bugs in the emulator. Results are explained in docs/STOCK_FIRMWARE.md
from emu import *
def p32(u,a,v):u.mem_write(a,struct.pack('<I',v&0xffffffff))
def p16(u,a,v):u.mem_write(a,struct.pack('<H',v&0xffff))
R=lambda u,a:struct.unpack('<i',u.mem_read(a,4))[0]
def call(u,f,*a,n=50_000_000):
    for i,x in enumerate(a):u.reg_write([UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3][i],x&0xffffffff)
    u.reg_write(UC_ARM_REG_LR,0x8000001);u.emu_start(f|1,0x8000000,count=n);return u.reg_read(UC_ARM_REG_R0)
HEAD='NEODEN,YY1,P&P FILE,,,,,,,,,,\r\n,,,,,,,,,,,,\r\nPanelizedPCB,UnitLength,0,UnitWidth,0,Rows,1,Columns,1,\r\n,,,,,,,,,,,,\r\nFiducial,1-X,0,1-Y,0,OverallOffsetX,0,OverallOffsetY,0,\r\n,,,,,,,,,,,,\r\nNozzleChange,OFF,BeforeComponent,1,Head1,Drop,Station2,PickUp,Station1,\r\n,,,,,,,,,,,,\r\nDesignator,Comment,Footprint,Mid X(mm),Mid Y(mm) ,Rotation,Head ,FeederNo,Mount Speed(%),Pick Height(mm),Place Height(mm),Mode,Skip\r\n'
def parse(lines,u=None):
    u=u or mk();data=(HEAD+''.join(l+'\r\n' for l in lines)).encode();u.mem_write(0x20000046,b'\3')
    for i in range(0,len(data),256):
        c=data[i:i+256];u.mem_write(0x20019000+0x1500,c);call(u,0x8001d34,0x2001a500,len(c))
    return u
def rec(u,i):
    b=bytes(u.mem_read(0x20000d44+56*i,56));s=lambda o:b[o:o+10].split(b'\0')[0].decode('latin1')
    return dict(d=s(0),c=s(10),f=s(20),x=struct.unpack_from('<i',b,32)[0],y=struct.unpack_from('<i',b,36)[0],rest=[struct.unpack_from('<h',b,40)[0]]+list(b[42:46]),pick=struct.unpack_from('<h',b,46)[0],place=struct.unpack_from('<h',b,48)[0],mode=b[50],skip=b[51],grp=b[52])
if __name__=='__main__':
    L=['U1,nRF9151,LGA,10.50,20.25,90,2,53,100,1.2,1.0,4,0','R1,100,0402,1.234,2.5,359,1,3,100,0,0,1,0','R2,100,0402,-1.5,-0.05,327.67,1,3,100,0.5,-0.5,1,0','R3,GRM155R71C104KA88D,CAPACITOR_0402_1005,5,5,327.68,1,300,250,0,0,1,0','R4,GRM155R71C105KA12D,CAPACITOR_0402_1206,5,5,-180,2,4,100,0,0,1,0','R5,"1,5k",0402,.5,1e1,-359.99,0,5,100,0,0,1,1']
    u=parse(L);n=r16(u,0x20000118);print('type',r8(u,0x20000046),'rows',n);call(u,0x8001538)
    for i in range(n):print(' ',L[i],'\n     ->',rec(u,i))
    for N in(1799,1800,1801,1810):
        u=parse(['R%d,100R,0402,1,1,0,1,1,100,0,0,1,0'%i for i in range(N)]);print('rows sent',N,'stored',r16(u,0x20000118),'bytes past table:',bytes(u.mem_read(0x20019704,24)))
    u=parse(['C%d,V%d,0402,1,1,0,1,1,100,0,0,1,0'%(i,i) for i in range(300)]);call(u,0x8001538);print('300 different parts -> groups',[rec(u,i)['grp'] for i in(0,1,254,255,256,257,299)])
    # 1 reversing while moving
    u=mk();print('axis X: position, ramp index, direction pin')
    def isr():
        u.mem_write(0x40014410,b'\1\0');u.mem_write(0x4001440c,b'\1\0');call(u,0x800c1cc)
    D=lambda:R(u,0x42420294)
    p32(u,0x20000134,5000);call(u,0x801a8c8)
    for _ in range(1200):isr()
    print(' before',R(u,0x20000138),r16(u,0x20000168),'dir',D(),'ARR',r16(u,0x4001442c))
    p32(u,0x20000134,0);call(u,0x801a8c8);isr()
    print(' one step after reversing',R(u,0x20000138),r16(u,0x20000168),'dir',D(),'ARR',r16(u,0x4001442c))
    # 2 camera port with nobody waiting
    u=mk();ref=bytes(u.mem_read(0x20019d64,64))
    for i in range(300):rx(u,0x801a52c,0x40004800,0xEE)
    b=bytes(u.mem_read(0x20019ce4,300));print('unsolicited up-camera bytes stored',b.count(0xEE),'index',r8(u,0x20000107),'| overwrote down-camera send buffer:',bytes(u.mem_read(0x20019d64,64))!=ref,'and receive buffer:',r8(u,0x20019da4)==0xEE)
    # 3 stray byte ahead of a reply
    print('good      ',up(le(12000,12000,2800,2800,0)))
    print('stray byte',up((b'\x2e'+le(12000,12000,2800,2800,0))[:10]))
    # 4 late answer: 1st request times out, answer arrives during the 2nd wait
    A=le(12100,12100,2800,2800,0);B=le(11000,11000,2800,2800,0)
    print('late tail ',up((A[6:]+B)[:10]))
    # a camera that restarts while the main board waits (real text, read from SN 1645)
    print('camera restarts mid-measurement',up(b'camera start successfull\r\n'))
    # loose-part replies longer than the 128 bytes set aside
    for n in(10,11,20):
        u=mk()
        for b in bytes([n])+b'\xAB'*(12*n):rx(u,0x801a388,0x40004400,b)
        print('loose parts',n,'bytes written past the buffer:',sum(x==0xAB for x in u.mem_read(0x20019e24,300)))
    # homing with a switch that never closes: X and Y, 60 s of 1 ms ticks compressed
    for nm,st,tgt,pos,tv in(('Y',0x3e9,0x20000128,0x2000012c,64000),('X',0x7d1,0x20000134,0x20000138,-64000)):
        u=mk()
        for a,v in((0x20000010,0x20000900),(0x2000000c,0x20000700),(0x20000004,0x200001c0),(0x20000008,0x200005d0)):p32(u,a,v)
        p16(u,0x20000088,1);p16(u,0x2000008a,st);p32(u,tgt,tv);p32(u,pos,tv)
        for _ in range(20000):
            u.mem_write(0x40001010,b'\1\0');u.mem_write(0x4000100c,b'\1\0');call(u,0x800c324)
        print(nm,'homing after 20 s, move finished, switch open: state',r16(u,0x20000088),hex(r16(u,0x2000008a)),'message bytes queued',r16(u,0x200000fa))
    # CAD file (type 1) with a negative coordinate
    u=mk();u.mem_write(0x20000046,b'\1')
    t=b'"Designator","Footprint","Mid X","Mid Y","Layer","Rotation","Comment"\r\n"R1","0402","-1.50mm","2.50mm","T","-90","100R"\r\n"R2","0402","1.50mm","-2.50mm","T","90","100R"\r\n'
    u.mem_write(0x2001a500,t.ljust(256,b'\0'))
    call(u,0x8000668,0x2001a500,len(t));print('CAD type 1 rows',r16(u,0x20000118),[rec(u,i) for i in(0,1)])
    # a fault: does the step timer keep running?
    u=mk();call(u,0x800bffc,1499,49);call(u,0x800bda8,1499,29)
    p32(u,0x20000134,5000);call(u,0x801a8c8);print('X timer CR1 during a move',hex(r16(u,0x40014400)),'(bit0 run, bit3 one-pulse)');print('HardFault code',bytes(u.mem_read(0x801a870,4)).hex(),'; vector',hex(r16(u,0x800000c)|r16(u,0x800000e)<<16))
    def ftype(s):
        u=mk();u.mem_write(0x2001a500,s.encode().ljust(256,b'\0'));r=call(u,0x801a874,0x2001a500);return r&255,r8(u,0x20000046)
    for s in('NEODEN,YY1,P&P FILE','Designator,Footprint,Mid X','Name,Value,X,Y','REF,X,Y','Designator,Comment,Layer','"Designator","Footprint"','# KiCad pos','GEO,1,2'):print(repr(s),ftype(s))
