"""walk_test2.py <.dat folder> <map.dat before>: everything reachable, no way into the black, nothing changed elsewhere, no leftover flags, how many notice a player."""
import sys,struct,json,collections,random
D=sys.argv[1]+'/'; m=open(D+'map.dat','rb').read(); it=open(D+'item.dat','rb').read(); o=open(sys.argv[2],'rb').read(); T=lambda x,y,m=m:struct.unpack_from('<HHIIIHhQ',m,(x+y*1024)*28)
fl=lambda t,b:bool(t[4] and it[t[4]*634+281]>>b&1); mv=lambda x,y:not T(x,y)[7]&1 and not fl(T(x,y),0); op=lambda p:bool(T(*p)[7]&2) or fl(T(*p),1)
M={int(k):tuple(v) for k,v in json.load(open('/tmp/ashspires_made.json'))['spots'].items()}
def sight(a,b):
    n=max(abs(b[0]-a[0]),abs(b[1]-a[1])); return all(not op((round(a[0]+(b[0]-a[0])*i/n),round(a[1]+(b[1]-a[1])*i/n))) for i in range(1,n))
for name,start,inside,L in(('Ashen',(727,785),lambda x,y:x>=725 and y<=787,[(t,p) for t,p in M.items() if t<2361]),('Spires',(746,846),lambda x,y:y>=845,[(t,p) for t,p in M.items() if t>=2361])):
    s={start}; q=[start]; leak=set()
    while q:
        x,y=q.pop()
        for a,b in((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            p=(x+a,y+b)
            if p in s or not inside(*p) or not mv(*p) or (a and b and not(mv(x+a,y) and mv(x,y+b))): continue
            if T(*p)[0]==1008: leak.add(p); continue
            s.add(p); q.append(p)
    pole=(757,624) if name=='Ashen' else None
    print(name,'reach',len(s),'leaks',sorted(leak)[:5],'monsters',len(L),'cut off',[p for _,p in L if p not in s],'flags left',sum(1 for p in s if T(*p)[7]&0x6ff8))
    F=sorted(s); r=random.Random(2); gset=s
    for R in(10,12):
        tot=collections.Counter()
        for k in range(3):
            c=collections.Counter()
            for t,p in L:
                if name=='Ashen' and 2326<=t<=2350 and t not in(2333,2334,2335,2336,2337,2338,2339,2340,2341): p=r.choice([z for z in F if max(abs(z[0]-p[0]),abs(z[1]-p[1]))<=5])
                c.update(z for z in((x,y) for x in range(p[0]-R,p[0]+R+1) for y in range(p[1]-R,p[1]+R+1)) if z in gset and (z[0]-p[0])**2+(z[1]-p[1])**2<=R*R and sight(p,z))
            for z in F: tot[c[z]]+=1
        print('  within',R,{j:round(100*v/3/len(F),1) for j,v in sorted(tot.items())})
ch=[(i%1024,i//1024) for i in range(1<<20) if m[i*28:i*28+28]!=o[i*28:i*28+28]]; print('changed',len(ch),'elsewhere',[p for p in ch if not(718<=p[0]<=833 and 590<=p[1]<=787) and not(699<=p[0]<=834 and 845<=p[1]<=1022) and not(413<=p[0]<=420 and 916<=p[1]<=926)][:6])
L=[(x,y) for (x,y) in((x,y) for x in range(699,835) for y in range(845,1023)) if T(x,y)[0]==1008]; print('void in the gorge',len(L))
