# Runs NeoDen's nozzle change in the emulator. Results are explained in docs/NOZZLE_CHANGE.md
"""Runs NeoDen's own nozzle-change states in an emulator and prints every move. Nothing real moves."""
import bugs
from bugs import *
CAM=struct.unpack_from('<307H',fw,0x239f2)
BB=lambda reg,bit:0x42000000+(reg-0x40000000)*32+bit*4
PB4,PB5=BB(0x40020410,4),BB(0x40020410,5)
ST=(37.37,6.86)
ODR=lambda u:{p+str(b):R(u,BB(r+0x14,b)) for p,r in(('A',0x40020000),('B',0x40020400),('C',0x40020800),('D',0x40020c00),('E',0x40021000)) for b in range(16)}
def machine(table,row=0,rows=5,pos=(100.,100.),start=(5,0),skip=()):
    u=mk()
    cfg=0x20010000+0x800*0+0x9c0000*0; cfg=0x200001c0+100*20
    for a,v in((0x20000010,cfg),(0x2000000c,cfg+0x40*0+0),(0x20000004,0x200001c0),(0x20000008,0x200005d0)):p32(u,a,v)
    u.mem_write(0x200001c0,fw[0x4000:0x4000+2200])
    u.mem_write(0x20019704,b''.join(struct.pack('<BxHBBBx',*t) for t in table).ljust(32,b'\0'))
    for i in range(rows):u.mem_write(0x20000d44+56*i,bytes(43)+b'\1'+bytes(7)+bytes([i in skip])+bytes(4))
    p16(u,0x20000118,rows);p16(u,0x20000096,row);p16(u,0x20000088,start[0]);p16(u,0x2000008a,start[1])
    for a,v in((0x20000138,pos[0]*160),(0x20000134,pos[0]*160),(0x2000012c,pos[1]*160),(0x20000128,pos[1]*160)):p32(u,a,int(v))
    p32(u,0x2000013c,int(pos[0]*1e5));p32(u,0x20000130,int(pos[1]*1e5))
    p32(u,PB4,1);p32(u,PB5,0);return u
def tick(u):
    u.mem_write(0x40001010,b'\1\0');u.mem_write(0x4000100c,b'\1\0');call(u,0x800c324)
def z(v):
    i=min(range(307),key=lambda k:abs(CAM[k]-abs(v)));return '%s raised'%'both' if v==0 else 'nozzle %d down, height index %d (%d steps)'%(1 if v>0 else 2,i,abs(v))
def run(u,limit=60,stop=(6,),quiet=False):
    last=None;out=[];o0=ODR(u)
    for t in range(limit):
        tick(u);s=(r16(u,0x20000088),r16(u,0x2000008a))
        X,Y,Z=(R(u,0x20000134)/160,R(u,0x20000128)/160,R(u,0x20000140))
        now=(X,Y,Z)
        if now!=last:out.append((s[1],round(X,2),round(Y,2),z(Z),'psc X%d Y%d Z%d'%tuple(r16(u,a) for a in(0x40014428,0x40014828,0x40002028))));last=now
        for a,b in((0x20000138,0x20000134),(0x2000012c,0x20000128),(0x20000144,0x20000140)):p32(u,a,R(u,b))
        if s[0] in stop:break
    ch={k:v for k,v in ODR(u).items() if v!=o0[k]}
    return out,s,ch
if __name__=='__main__':
    for h in(1,2):
        for a,b in((1,2),(2,3),(3,1)):
            o,s,c=run(machine([(1,1,h,a,b)]));print('HEAD',h,'drop',a,'pick',b,'-> ends in state',s,'outputs changed',c)
            for l in o:print('   ',l)
    print('\nstation 0 / 4, head 0 / 3')
    for t in((1,1,1,4,2),(1,1,1,0,0),(1,1,3,1,2)):
        o,s,c=run(machine([t],pos=(200.,150.)));print(t,s);[print('   ',l) for l in o]
    print('\ntwo changes before the same part')
    o,s,c=run(machine([(1,1,1,1,2),(1,1,2,3,1)]));print(s,[l[1:4] for l in o])
    print('\nchange before a skipped row 1 (row 0 skipped)')
    u=machine([(1,1,1,1,2)],start=(4,1),skip=(0,));
    try:o,s,c=run(u);print(s,'row',r16(u,0x20000096),o)
    except Exception as e:print('ERR',e,hex(u.reg_read(UC_ARM_REG_PC)))
    print('\nsame, row not skipped');u=machine([(1,1,1,1,2)],start=(4,1))
    try:o,s,c=run(u);print(s,'row',r16(u,0x20000096),len(o),'moves')
    except Exception as e:print('ERR',e,hex(u.reg_read(UC_ARM_REG_PC)))
    print('\nneedle/Z inputs: PB5=1 at start, PB4=0 at end')
    u=machine([(1,1,1,1,2)]);p32(u,PB5,1);print('PB5=1:',run(u)[1:2]);u=machine([(1,1,1,1,2)]);p32(u,PB4,0);print('PB4=0:',run(u)[1:2])
    print('\noutputs that differ from the start, while the change itself runs')
    u=machine([(1,1,1,1,2)]);o0=ODR(u);seen={}
    for t in range(60):
        tick(u)
        if r16(u,0x20000088)!=5:break
        for k,v in ODR(u).items():
            if v!=o0[k]:seen[k]=v
        for a,b in((0x20000138,0x20000134),(0x2000012c,0x20000128),(0x20000144,0x20000140)):p32(u,a,R(u,b))
    print(seen,'(E3, E5 and D-pins are motor directions)')
    print('\nmay part 1 be picked together with part 2 (1 = yes)?')
    for t in((0,2,1,1,2),(1,2,1,1,2),(1,3,1,1,2)):print('   on %d, before part %d:'%t[:2],call(machine([t]),0x8003258,0))
    print('\nNozzleChange lines read from a job file')
    H=bugs.HEAD;A='NozzleChange,ON,BeforeComponent,%d,Head%d,Drop,Station%d,PickUp,Station%d,\r\n'
    def go(*rows):
        u=mk();bugs.HEAD=H.replace('NozzleChange,OFF,BeforeComponent,1,Head1,Drop,Station2,PickUp,Station1,\r\n',''.join(A%r for r in rows))
        return parse(['R1,100R,0402,1,1,0,1,1,100,0,0,1,0'],u)
    f=lambda u,n:[struct.unpack('<BxHBBBx',u.mem_read(0x20019704+8*i,8)) for i in range(n)]
    print('   normal     ',f(go((1,1,1,2),(12,2,3,1)),2));print('   no checks  ',f(go((1,3,4,9),(99,1,0,2)),2))
    print('   six lines  ',f(go(*[(i,1,1,2) for i in range(1,7)]),6),'(rows 5 and 6 are outside the table)')
    c=[15.3*(1-__import__('math').cos(v*6.283185307/12800))-i/10 for i,v in enumerate(CAM)];print('\nheight table against a 15.3 mm cam: worst difference %.3f mm'%max(map(abs,c)))
