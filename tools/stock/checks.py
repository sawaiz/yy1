from emu import *
def p32(u,a,v):u.mem_write(a,struct.pack('<I',v))
def p16(u,a,v):u.mem_write(a,struct.pack('<H',v))
def r32(u,a):return struct.unpack('<i',u.mem_read(a,4))[0]
# threshold sent in Mode 4: job record 0 -> feeder n, global g, feeder value f
def thr(start,end,jobidx,n,g,f):
    u=mk();cfg=0x20010000;p32(u,0x20000010,cfg);u.mem_write(cfg+0x3b,bytes([g]))
    p16(u,jobidx,0);u.mem_write(0x20000d44+0x2b,bytes([n]))
    u.mem_write(0x200001c0+20*(n-1)+(0x13 if n<=80 else 0xe),bytes([f]))
    u.emu_start(start|1,end,count=20000)
    k=r16(u,0x20000102);return ' '.join('%02X'%b for b in u.mem_read(0x20019ca4,k))
for n,g,f in((10,0,0),(10,20,10),(53,20,10),(53,50,50),(90,20,10)):
    print('head1 feeder',n,'global',g,'feeder',f,'->',thr(0x8010946,0x8010a8c,0x200000a4,n,g,f))
# display framing
u=mk()
for i,b in enumerate(bytes.fromhex('5AA5068312550100 01'.replace(' ',''))):
    rx(u,0x801a198,0x40011000,b)
print('display 9 bytes: done flag',r8(u,0x200000ff),u.mem_read(0x20019c7c,9).hex())
u=mk()
for b in bytes.fromhex('5AA503824F4B'):rx(u,0x801a198,0x40011000,b)
print('display write ack: flag',r8(u,0x200000ff))
# down camera, command 01 reply (8 bytes)
def dn(rep):
    u=mk();p16(u,0x200000b6,1)
    for b in rep:rx(u,0x801a388,0x40004400,b)
    n=r8(u,0x2000010f);u.emu_start(0x800d506|1,0x800d566,count=2000);return n,r32(u,0x200000e0),r32(u,0x200000e4)
print('down 01',dn(le(12000,12000,0,0)),dn(le(12250,12500,0,0)))
def multi(rep,x=1000000,y=2000000):
    u=mk();p16(u,0x200000b6,2);p32(u,0x2000000c,0x20010000);p32(u,0x20010000,x);p32(u,0x20010004,y)
    for b in rep:rx(u,0x801a388,0x40004400,b)
    n=r8(u,0x2000010f)
    if n!=255:return n,None
    u.emu_start(0x800f504|1,0x800f5da,count=2000);return n,r32(u,0x200000ec)-x,r32(u,0x200000f0)-y,'turn90=%d'%r8(u,0x200000f4)
rec=lambda *v:le(*v)
print('down 03 one ',multi(b'\1'+rec(12250,12500,500,300,0,0)),multi(b'\1'+rec(12250,12500,500,300,900,0)),multi(b'\1'+rec(12000,12000,300,500,100,0)))
print('down 03 two of 2 records',multi(b'\2'+rec(12250,12500,500,300,0,0)+rec(1,1,1,1,1,1)),'short',multi(b'\2'+rec(12250,12500,500,300,0,0)),'none',multi(b'\0'))
