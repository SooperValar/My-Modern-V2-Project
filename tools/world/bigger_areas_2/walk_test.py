"""walk_test.py <.dat folder> <.dat folder before>: every grolm reachable, no way into the black, nothing changed elsewhere, no leftover flags."""
import sys,struct,json
D=sys.argv[1]+'/'; m=open(D+'map.dat','rb').read(); it=open(D+'item.dat','rb').read(); o=open(sys.argv[2],'rb').read(); T=lambda x,y,m=m:struct.unpack_from('<HHIIIHhQ',m,(x+y*1024)*28)
mv=lambda x,y:not T(x,y)[7]&1 and not(T(x,y)[4] and it[T(x,y)[4]*634+281]&1); s={(627,700)}; q=[(627,700)]; leak=set()
while q:
    x,y=q.pop()
    for a,b in((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
        p=(x+a,y+b)
        if p in s or p[1]<700 or not mv(*p) or (a and b and not(mv(x+a,y) and mv(x,y+b))): continue
        if T(*p)[0]==1008: leak.add(p); continue
        s.add(p); q.append(p)
M=json.load(open('/tmp/quarry_made.json'))['spots']; print('reach',len(s),'leaks',sorted(leak),'grolms',len(M),'cut off',[v for v in M.values() if tuple(v) not in s])
ch=[(i%1024,i//1024) for i in range(1<<20) if m[i*28:i*28+28]!=o[i*28:i*28+28]]; print('changed',len(ch),'elsewhere',sum(1 for p in ch if not(576<=p[0]<=654 and 703<=p[1]<=796) and not(504<=p[0]<=574 and 863<=p[1]<=1006)))
print('flags left: quarry',sum(1 for p in s if p[1]>=712 and T(*p)[7]&0x6fe0),'temple',sum(1 for x in range(504,575) for y in range(863,1007) if T(x,y)[7]&0x6000))
