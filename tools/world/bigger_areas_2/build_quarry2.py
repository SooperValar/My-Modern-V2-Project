#!/usr/bin/env python3
"""The Deep Quarry as six caves (Dec 30): the entry cave where the old one was, the cut face, the flooded shaft, the old workings, a side pocket
and the Chieftain's den at the far end.

    MAPEDIT=<mapedit.py> build_quarry2.py <.dat folder>      on a stopped game's world; afterwards `./server light`

Shapes and the monsters' spots: quarry.json (made by quarry.py with the server's sight rule). The grolms there are copied for the new ones (same
strength and loot); the exploration point moves to the flooded shaft and stays the same one. Also clears leftover "no fight" / "no expire" flags of
the original map in the Sunken Temple. Running it twice is refused."""
import sys,os,random,json,struct
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(HERE,'..')]
from arealib import *
HERE=os.path.dirname(os.path.abspath(__file__))
A=Area(sys.argv[1],seed=1231); W=A.W; me=A.me; Q=json.load(open(os.path.join(HERE,'quarry.json')))
kind={(x,y):k for x,y,k in Q['kind']}; FLOOR,WALL=402,124
if W.tile(637,780)[0]==FLOOR: sys.exit('already built here: stopped')
isold=lambda x,y:616<=x<=643 and 706<=y<=745 and (W.tile(x,y)[0]==FLOOR or W.tile(x,y)[1]==WALL)
# ---- the monsters: all go, and come back at their new spots
names={}
for t in range(1,me.MAXTCHARS):
    o=t*me.CHAR_SIZE
    if W.tchar[o] and W.t_u64(t,me.C_FLAGS)&me.CF_RESPAWN:
        x,y=struct.unpack_from('<hh',W.tchar,o+me.C_X)
        if 616<=x<=643 and 708<=y<=745: names.setdefault(W.tname(t),[]).append(t)
assert {n:len(v) for n,v in names.items()}=={'Deep Grolm':7,'Deep Grolm Chieftain':1},names
rec={}
for t in sum(names.values(),[]):
    for c in W.living(t): W._free_char(rec,c)
    for x,y,p,n in W.pending():
        if p==t: W._keep(rec,'f',n); W.fx[n*me.FX_SIZE]=me.USE_EMPTY
box={p for p in kind if p[1]>=706}|{(x,y) for x in range(612,645) for y in range(706,746) if isold(x,y)}
assert not[p for p in box if W.tile(*p)[2]],'somebody stands here'
taken=[p for p in box if not isold(*p) and (W.tile(*p)[0]!=VOID or W.tile(*p)[1]) and W.tile(*p)[1]!=WALL]
W.copy_area(627,735,627,735); clip=W.clip
for x,y in box:
    k=kind.get((x,y))
    if (x,y) in taken: continue                      # the pit's own rim
    A.clear(x,y); [A.op(op='flag',x=x,y=y,bit=b,mode=0) for b in range(1,15) if b!=12]
    if k is None: A.op(op='floor',x=x,y=y,s=VOID,set=False); continue
    A.op(op='floor',x=x,y=y,s=random.choice(MURK) if k=='pool' else FLOOR,set=False); A.op(op='flag',x=x,y=y,bit=2,mode=1)
    if k=='pool': A.op(op='flag',x=x,y=y,bit=0,mode=1)
    if k=='cliff': A.op(op='object',x=x,y=y,s=WALL,block=3)
A.run('caves'); print('left alone at the pit',len(taken))
fl={tuple(p) for p in Q['floor']}; spots=[tuple(p) for p in Q['boss']+Q['guards']+Q['grolms']]
edge=lambda x,y:sum(kind.get((x+a,y+b))=='cliff' for a,b in((1,0),(-1,0),(0,1),(0,-1)))
roomy=lambda x,y:sum((x+a,y+b) in fl for a in(-2,-1,0,1,2) for b in(-2,-1,0,1,2))>=13
far=lambda p,L,d:all(max(abs(p[0]-a),abs(p[1]-b))>=d for a,b in L)
used=list(spots)
def scatter(n,ok,apart,items=None,objs=None):
    c=[p for p in sorted(fl) if ok(*p)]; random.shuffle(c); got=[]
    for p in c:
        if len(got)>=n: break
        if far(p,got,apart) and far(p,used,2): got.append(p)
    for p in got:
        if items: A.op(op='place',x=p[0],y=p[1],t=random.choice(items),fresh=1)
        else: A.op(op='object',x=p[0],y=p[1],s=random.choice(objs),block=1)
    used.extend(got); return len(got)
PIECES=[(CAMPFIRE,632,787),(BONES,634,789),(BONES,644,780),(BONES,630,776),(BARREL,609,764),(BARREL,610,765),(2010,617,767),(BARREL,597,723),(402,623,725),(402,628,721),(402,635,724),(402,603,737),(402,619,752)]
for t,x,y in PIECES:
    if (x,y) in fl and far((x,y),spots,2): A.op(op='place',x=x,y=y,t=t,fresh=1); used.append((x,y))
    else: print('  no room for',t,x,y)
print('green lights',scatter(28,lambda x,y:edge(x,y)==1 and roomy(x,y),6,items=[250]))
print('cut stone',scatter(10,lambda x,y:(603<=x<=626 and 747<=y<=768 or 592<=x<=612 and 719<=y<=739) and roomy(x,y) and edge(x,y)>0,3,objs=[101,1201,1215]))
print('loose rocks',scatter(16,lambda x,y:roomy(x,y) and edge(x,y)>0,5,objs=LOOSE_ROCKS))
A.run('pieces')
q=(581,741); assert q in fl and far(q,spots,2),q
A.op(op='erase',x=q[0],y=q[1]); A.run('pole'); W.clip=clip; A.op(op='paste',x=q[0],y=q[1],poles='same'); A.run('pole'); A.op(op='floor',x=q[0],y=q[1],s=FLOOR,set=False); A.run('pole')
# ---- monsters
G=names['Deep Grolm']; new=[]
while len(G)<len(spots)-1:
    src=names['Deep Grolm'][len(new)]; t=A.made({'op':'ctempnew','from':src,'name':'Deep Grolm'}); W._c_set(W.tchar,t,me.C_FLAGS,'<Q',W.t_u64(src,me.C_FLAGS))
    W.tchar[t*me.CHAR_SIZE+41:t*me.CHAR_SIZE+81]=W.tchar[src*me.CHAR_SIZE+41:src*me.CHAR_SIZE+81]; G.append(t); new.append(t)
made={}
for t,(x,y) in zip(names['Deep Grolm Chieftain']+G,spots):
    r=W.tile(x,y); assert not r[1] and not r[4] and not r[7]&1,(x,y,r)
    W._set_home(rec,t,x,y); d=2 if (x,y)==spots[0] else random.choice([1,2,3,4]); W.tchar[t*me.CHAR_SIZE+me.C_DIR]=d; W._c_set(W.tchar,t,me.C_DATA+30*4,'<i',d); assert W._spawn_timer(rec,t,x,y); made[t]=(x,y)
W.touched|=set(W.FILES)
# ---- zone, clear
p=os.path.join(A.dat,'zones.dat'); s=open(p,encoding='latin-1').read(); a='618 707 641 737 1 Deep Quarry'; assert s.count(a)==1
open(p,'w',encoding='latin-1').write(s.replace(a,'577 707 653 756 1 Deep Quarry\n600 757 653 796 1 Deep Quarry'))
qs,npcs=W.talk_load(); c=qs['clears'][11]; e=c['exp']; n0=len(c['npcs']); assert n0==8
c['npcs']=G+names['Deep Grolm Chieftain']; c['exp']=int(round(e*len(c['npcs'])/n0/500.0)*500); print('clear 11: %d monsters (were %d), exp %d (was %d)'%(len(c['npcs']),n0,c['exp'],e)); W.talk_save(qs,npcs)
# ---- the Sunken Temple's leftover flags (since Dec 30, 00:50)
n=0
for x in range(504,575):
    for y in range(863,1007):
        f=W.tile(x,y)[7]
        for b in(13,14):
            if f>>b&1: A.op(op='flag',x=x,y=y,bit=b,mode=0); n+=1
A.run('temple flags'); print('temple flags cleared',n); print(W.save()); json.dump({'new':new,'spots':{str(t):v for t,v in made.items()}},open('/tmp/quarry_made.json','w'))
