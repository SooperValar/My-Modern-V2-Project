from guard import *; import json,guard
bog=lambda x,y:e_bog(x,y)>3 and x<=414 and not near(HUT,x,y,3); vil=lambda x,y:e_village(x,y)>3 and 419<=x<=501 and y>=864 and k(x,y)!='flood' and (x,y) not in VROAD
tem=lambda x,y:k(x,y)=='flood' and x>513
def best(z,ok,fx,want,keeps,R=10,most=2):
    for keep in keeps:
        for s in range(8):
            b=place(z,ok,fx,want,R=R,most=most,seed=s,keep=keep)
            if len(b)==want: return b,keep
    raise SystemExit('no room')
P={}
P['bog']=best((358,416,880,988),bog,[(384,940)],16,range(17,10,-1)); P['village']=best((417,503,858,980),vil,[(486,976),(426,968)],28,range(17,10,-1)); P['temple']=best((505,572,880,985),tem,[(541,954)],14,range(19,10,-1))
BF=[(313,810),(334,772)]+[(324,805),(324,816)]; 
for m in MEDIUM: BF+=[(m[0]-2,m[1]-2),(m[0]+2,m[1]+2)]
hill=lambda x,y:k(x,y)=='grass' and barrow_edge(x,y)>3 and not(x>382 and 790<y<812)
P['barrow']=best((300,403,759,861),hill,BF,26,range(17,8,-1)); print({a:(len(b),c) for a,(b,c) in P.items()})
M={'The Bog':([(384,940)]+P['bog'][0],lambda x,y:x<=416 and y>=864 and e_bog(x,y)>=0),'Sunken Village':([(486,976),(426,968)]+P['village'][0],lambda x,y:417<=x<=503 and y>=858),'Sunken Temple':([(541,954)]+P['temple'][0],lambda x,y:x>=504 and y>=864),'Barrow Hills':(BF+P['barrow'][0],lambda x,y:x<=403 and y<=861)}
allm=sum((m for m,_ in M.values()),[])
W={n:[(x,y) for x in range(X0,X1+1) for y in range(Y0,Y1+1) if w(x,y) and walkable(k(x,y))] for n,(m,w) in M.items()}
print('PLAN share of the floor where so many monsters notice you: careful (10 tiles) / careless (12 tiles)')
for n in M: print('%-15s %3d monsters %5d floor %4d a monster'%(n,len(M[n][0]),len(W[n]),len(W[n])//len(M[n][0])),table(allm,W[n],10),table(allm,W[n],12))
json.dump({n:m for n,(m,_) in M.items()},open('mobs.json','w'))
# today
mob=[l.rstrip('\n').split('\t') for l in open('/tmp/mob.txt')]; mob=[(int(a[1]),int(a[2])) for a in mob if int(a[3])<=0]
guard.k=lambda x,y:kind_now(x,y); guard.blocks=lambda x,y:bool(T(x,y)[7]&2)
for n,b in (('Drowned Village',(416,504,853,950)),('Barrow Hills',(320,403,768,852))):
    m=[p for p in mob if b[0]<=p[0]<=b[1] and b[2]<=p[1]<=b[3]]; w=[(x,y) for x in range(b[0],b[1]+1) for y in range(b[2],b[3]+1) if walkable(kind_now(x,y))]
    print('NOW',n,len(m),len(w),table(m,w,10),table(m,w,12))
