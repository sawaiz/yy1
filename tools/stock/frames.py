"""List every byte run sent on each port. '??'=computed byte, with the code that makes it."""
from show import *
TX={0x80011a8:'DISP',0x80011d4:'U2',0x801a848:'U3'}
def frames(port=None):
    out=[];cur=None;pend=[]
    for a in sorted(ins):
        s,m,o=ins[a]
        t=int(o[1:],16) if m=='bl' else None
        if t in TX:
            p=TX[t];last=[x for x in pend if x[1].split('.')[0] in('mov','movs','movw') and x[2].startswith('r0, #')]
            c=pend and pend[-1] in last
            val='%02X'%(int(last[-1][2].split('#')[1],0)&255) if c else '??'
            new=cur is None or cur['p']!=p or cur['o']!=owner[a] or any(x[1][0]=='b' and x[1] not in('bic','bl','bics') for x in pend) or (val in('5A',) and p=='DISP') or (val=='55' and p!='DISP') or a-cur['e']>60
            if new:
                cur=dict(p=p,o=owner[a],a=a,b=[],src=[]);out.append(cur)
            cur['b'].append(val);cur['e']=a
            if val=='??':cur['src'].append('; '.join(f'{x[1]} {x[2]}'+(' =%x'%lit[x[0]] if x[0] in lit else '') for x in pend[-7:]))
            pend=[]
        elif a in owner:pend.append((a,m,o));pend=pend[-14:]
    return [f for f in out if not port or f['p']==port]
if __name__=='__main__':
    for p in('U2','U3'):
        print('#####',p)
        for f in frames(p):
            print('%x %s'%(f['a'],' '.join(f['b'])))
            for s in f['src']:print('      ??',s)
