import pickle,sys,struct
ins,lit,calls,F,owner=pickle.load(open('d.pkl','rb'));d=open('fw.bin','rb').read()
def st(v):
    o=v-0x8000000
    if 0<=o<len(d):
        s=d[o:o+40].split(b'\0')[0]
        if len(s)>3 and all(32<=c<127 for c in s):return ' "%s"'%s.decode()
    return ''
def show(f):
    print('== %x  callers: %s'%(f,' '.join(sorted({'%x'%owner[c] for c in calls.get(f,())}))))
    for a in sorted(x for x in ins if owner[x]==f):
        s,m,o=ins[a];print('%x %s %s%s'%(a,m,o,' ;=%x%s'%(lit[a],st(lit[a])) if a in lit else ''))
if __name__=='__main__':
    for x in sys.argv[1:]:show(int(x,16))
