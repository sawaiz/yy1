"""Home with our firmware, then see what the up-camera reports without a part. The machine MOVES. See ram.py."""
import ram,re,time
a=ram.ask
def look(th,w=1):
    r=a('M820 S%d W%d'%(th,w),5)[0];m=re.match(r'ok X:(\d+) Y:(\d+) W:(\d+) H:(\d+) A:(\d+)',r)
    if not m:return r[3:]
    x,y,W,H,A=map(int,m.groups());k=(2 if w else 1)/2800
    return tuple(round(v,2) for v in((12000-x)*k,(12000-y)*k,W*k,H*k,A/17.4533))
t0=time.time()
try:
    r=a('G28',60);print('G28',r)
    if r==['COMPLETE']:
        X,Y=8.4,196.66
        a('G0 X%.2f Y%.2f F3000'%(X,Y))
        for dx,dy in((0,0),(-3,0),(-1.5,0),(1.5,0),(3,0),(0,-2),(0,2),(0,0)):
            a('G0 X%.2f Y%.2f F1500'%(X+dx,Y+dy));time.sleep(.25);print('N2 moved',dx,dy,{th:look(th) for th in(105,140,200)},round(time.time()-t0),'s',flush=True)
        for i in(45,90):
            a('G0 J%d'%i);time.sleep(.2);print('N2 turned',i,{th:look(th) for th in(60,140,200)},flush=True)
        a('G0 J0');a('G0 X29.375 Y196.7 F3000');time.sleep(.2);print('N1',{th:look(th) for th in(20,40,60,105)},flush=True)
        a('G0 X100 Y196.7 F3000');time.sleep(.2);print('head away',{th:look(th) for th in(20,40,60,105)},flush=True)
        a('M821')
finally:ram.done()
