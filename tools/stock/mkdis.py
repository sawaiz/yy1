"""Recursive disassembly of the stock image: functions, callers, literals."""
import struct,re,pickle,collections
from capstone import *
from capstone.arm import *
B=0x8000000;d=open('fw.bin','rb').read();N=0x4f000
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS);md.detail=True
w=lambda a:struct.unpack_from('<I',d,a-B)[0]
ins={};lit={};calls=collections.defaultdict(set);F=set();todo=[]
for i in range(1,98):
    v=w(B+4*i)
    if v&1 and B<=v<B+N:F.add(v&~1)
todo=[(f,f) for f in F];owner={}
def walk(q):
    while q:
        a,f=q.pop()
        while B<=a<B+N and a not in ins:
            try:i=next(md.disasm(d[a-B:a-B+4],a,1))
            except StopIteration:break
            ins[a]=(i.size,i.mnemonic,i.op_str);owner[a]=f;m=i.mnemonic.split('.')[0]
            if m.startswith('ldr') or m.startswith('vldr'):
                x=re.search(r'\[pc, #(0x[0-9a-f]+|\d+)\]',i.op_str)
                if x:
                    la=((a+4)&~3)+int(x[1],0)
                    if la-B<N:lit[a]=w(la)
            t=[o.imm for o in i.operands if o.type==ARM_OP_IMM] if i.operands else []
            if m in('bl','blx') and t:
                F.add(t[0]);calls[t[0]].add(a);q.append((t[0],t[0]))
            elif m in('cbz','cbnz') and t:q.append((t[-1],f))
            elif m[0]=='b' and m not in('bl','blx','bx','bic','bics','bfi','bfc','bkpt') and t:
                q.append((t[0],f))
                if m=='b':break
            elif m in('tbb','tbh'):
                k=1 if m=='tbb' else 2;base=a+4;prev=[ins[p] for p in range(a-14,a) if p in ins]
                n=None
                for p in prev:
                    if p[1].startswith('cmp') and '#' in p[2]:n=int(p[2].split('#')[1],0)+1
                for j in range(n or 0):
                    v=d[base-B+j] if k==1 else struct.unpack_from('<H',d,base-B+2*j)[0]
                    q.append((base+2*v,f))
                break
            elif (m=='bx') or (m=='pop' and 'pc' in i.op_str) or (m.startswith('ldm') and 'pc' in i.op_str) or (m=='mov' and i.op_str.startswith('pc')):break
            a+=i.size
walk(todo)
for _ in range(4):
    for a,v in list(lit.items()):
        n=ins.get(a+ins[a][0])
        n2=ins.get(a+ins[a][0]+(n[0] if n else 0))
        if v&1 and B<=v<B+N and any(x and x[1] in('bx','blx') for x in(n,n2)):
            F.add(v&~1);walk([(v&~1,v&~1)])
# prologues not reached
for a in range(B+0x188,B+N,2):
    h=struct.unpack_from('<H',d,a-B)[0]
    if a not in ins and ((h&0xff00)==0xb500 or (h==0xe92d and d[a-B+3]&0x40)) and a-B<0x1c000:
        F.add(a);walk([(a,a)])
if __name__=='__main__':
    pickle.dump((ins,lit,dict(calls),F,owner),open('d.pkl','wb'));print(len(ins),len(F))
