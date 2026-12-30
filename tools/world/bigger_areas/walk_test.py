import struct,sys,collections,json
D=sys.argv[1]; m=open(D+'/map.dat','rb').read(); it=open(D+'/item.dat','rb').read(); T=lambda x,y:struct.unpack_from('<HHIIIHhQ',m,(x+y*1024)*28)
def walk(x,y):
    t=T(x,y)
    if t[7]&1: return False
    i=t[4]
    if i and struct.unpack_from('<Q',it,i*634+FL)[0]&MB and it[i*634+593]!=2: return False
    return True
FL=int(sys.argv[2]); MB=1<<int(sys.argv[3])
q=collections.deque([(449,848)]); seen={(449,848)}; void=[]
while q:
    x,y=q.popleft()
    if T(x,y)[0]==1008 and not T(x,y)[1]: void.append((x,y)); continue
    for a in(-1,0,1):
        for b in(-1,0,1):
            p=(x+a,y+b)
            if p not in seen and 280<=p[0]<=590 and 700<=p[1]<1024 and walk(*p) and (not(a and b) or (walk(x+a,y) and walk(x,y+b))): seen.add(p); q.append(p)
print('reachable',len(seen),'leaks',len(void),sorted(void))
M=json.load(open('/tmp/bigger_made.json')); bad=[(t,s) for t,s in M['spots'].items() if tuple(s) not in seen]; print('monsters',len(M['spots']),'unreachable',bad)
for n,p in dict(pole1=(351,846),pole2=(562,924),king=(313,810),maud=(384,940),altar=(541,953),pier=(446,992),wreck=(486,974)).items(): print(n,p in seen or any((p[0]+a,p[1]+b) in seen for a in(-1,0,1) for b in(-1,0,1)),end='; ')
print(); print([ (x,y,T(x,y)[1],T(x,y)[4]) for x in(416,417) for y in range(919,924)])
