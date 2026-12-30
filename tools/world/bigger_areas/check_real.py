"""How many monsters notice a player on the world as really built: check_real.py <.dat folder>. Wanderers are put at random up to 5 tiles from their spot."""
import sys,struct,json,random
D=sys.argv[1]; sys.argv=sys.argv[:1]
import guard; from guard import *
m=open(D+'/map.dat','rb').read(); T=lambda x,y:struct.unpack_from('<HHIIIHhQ',m,(x+y*1024)*28)
it=open(D+'/item.dat','rb').read()
def blk(x,y):
    t=T(x,y)
    return bool(t[7]&2) or bool(t[4] and struct.unpack_from('<Q',it,t[4]*634+281)[0]&2)
guard.blocks=blk; guard.walkable=lambda q:q; guard.k=lambda x,y:not T(x,y)[7]&1 and T(x,y)[0]!=1008
M=json.load(open('mobs.json')); Z={'The Bog':(356,416,864,1006),'Sunken Village':(417,503,858,1006),'Sunken Temple':(504,574,864,1006),'Barrow Hills':(300,403,759,861)}
r=random.Random(1)
def stray(z,i,p):
    if not(z=='The Bog' and i>0 or z=='Sunken Village' and i>1): return tuple(p)
    c=[(p[0]+a,p[1]+b) for a in range(-5,6) for b in range(-5,6) if guard.k(p[0]+a,p[1]+b)]; return r.choice(c)
W={z:[(x,y) for x in range(a,b+1) for y in range(c,d+1) if guard.k(x,y)] for z,(a,b,c,d) in Z.items()}
for R in(10,12):
    tot={}
    for n in range(4):
        al=[stray(z,i,p) for z in M for i,p in enumerate(M[z])]
        for z in M:
            for j,v in table(al,W[z],R).items(): tot.setdefault(z,{}).setdefault(j,[]).append(v)
    for z in M: print(R,'tiles',z,len(W[z]),{j:round(sum(v)/4,1) for j,v in sorted(tot[z].items())})
