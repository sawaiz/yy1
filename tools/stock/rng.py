import sys
from show import *
NAME={0x40011000:'USART1',0x40004400:'USART2',0x40004800:'USART3',0x20019ce4:'U3RX',0x20019da4:'U2RX',0x20019c7c:'DRX',0x20000107:'U3n',0x2000010f:'U2n',0x200000ff:'Dn',0x200000b4:'STEP3',0x200000b6:'STEP2',0x20000110:'U2act',0x20000010:'*CFG',0x2000000c:'*CFG2'}
TX={0x80011a8:'D<-',0x80011d4:'U2<-',0x801a848:'U3<-'}
def n(v):
    v=v&0xffffffff
    if v in NAME:return NAME[v]
    if 0x42000000<=v<0x44000000:
        o=v-0x42000000;by=o//32;b=(o%32)//4;p=0x40000000+by
        if 0x40020000<=p<0x40022400:
            r=(p-0x40020000)&0x3ff;return 'P%s%s.%d'%('ABCDEFGHI'[(p-0x40020000)>>10],{0x10:'IDR',0x11:'IDR+',0x14:'ODR',0x15:'ODR+'}.get(r,'+%x'%r),b+8*(r&1))
        return 'bb %x.%d'%(p,b)
    return '%x'%v+st(v)
def rng(lo,hi):
    line=''
    for a in sorted(x for x in ins if lo<=x<hi):
        s,m,o=ins[a]
        if m=='bl':o=TX.get(int(o[1:],16),o)
        if a in lit:o=o.split(',')[0]+' ='+n(lit[a])
        t='%s %s'%(m,o.replace('#',''))
        if m[0]=='b' and m not in('bic','bics','bfi') or len(line)>150:print('%s%s'%(line,t));line='%x: '%(a+s)
        else:line=(line or '%x: '%a)+t+' | '
    print(line)
if __name__=='__main__':
    for x in sys.argv[1:]:
        lo,hi=[int(y,16) for y in x.split('-')];print('=====',x);rng(lo,hi)
