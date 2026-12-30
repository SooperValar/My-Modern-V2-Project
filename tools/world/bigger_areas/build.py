#!/usr/bin/env python3
"""Bigger Barrow Hills, and the Drowned Village in three parts: the Bog, the Sunken Village, the Sunken Temple (Dec 30).

    MAPEDIT=<mapedit.py> build.py <.dat folder>          on a stopped game's world; afterwards ./server light

Shapes: layout.py; monsters' spots: mobs.json (made by final.py: nobody stands where more than two would notice a careful player).
Kept: every monster template with its strength, loot and first kill; the two exploration points (moved, same numbers); the patch of mine
wall and stone piles at 416-417 / 919-923. Running it twice is refused."""
import sys,os,random,json,struct
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
from arealib import *
from layout import *
import plan; from plan import near
HERE=os.path.dirname(os.path.abspath(__file__))
A=Area(sys.argv[1],seed=1230); W=A.W; me=A.me
if any(z[4]=='Sunken Temple' for z in W.areas): sys.exit('already built here: stopped')
KEEP={(x,y) for x in(416,417) for y in range(919,924)}
FILL=VOID; k=plan.kind; N=plan.N; solid=lambda x,y:N[x,y]*997%1<.6
box=[(x,y) for x in range(BX[0]-1,404) for y in range(BY[0]-1,BY[1]+2)]+[(x,y) for x in range(356,575) for y in range(850,1007)]
spot={}
# ---------------------------------------------------------------- what is there now
OLD=[(320,403,768,852),(416,504,853,950)]; CLEAR={}
qs,_=W.talk_load()
def tpl(n): return struct.unpack_from('<hh',W.tchar,n*me.CHAR_SIZE+me.C_X)
names={}
for t in range(1,me.MAXTCHARS):
    if W.tchar[t*me.CHAR_SIZE] and W.t_u64(t,me.C_FLAGS)&me.CF_RESPAWN:
        x,y=tpl(t)
        if any(a<=x<=b and c<=y<=d for a,b,c,d in OLD): names.setdefault(W.tname(t),[]).append(t)
print({n:len(v) for n,v in names.items()})
want={'Barrow King Ulfgar':1,'Barrow Wight Scribe':1,'Barrow Wight':17,'Barrow Skeleton':15,'Bog-man':14,'Drowned Sailor':22,'Water Spirit':5,'Tide Sentinel':1,'Captain Morrow':1,'Sea Hag':1,'Maud the Bog Witch':1}
assert {n:len(v) for n,v in names.items()}==want,'the monsters here are not the ones expected'
rec={}
for t in sum(names.values(),[]):                        # they all go; each comes back at its new spot when the game starts
    for c in W.living(t): W._free_char(rec,c)
    for x,y,p,n in W.pending():
        if p==t: W._keep(rec,'f',n); W.fx[n*me.FX_SIZE]=me.USE_EMPTY
left=[(x,y,W.tile(x,y)[2]) for x,y in box if W.tile(x,y)[2]]
assert not left,'somebody else stands here: %s'%left[:5]
POLES={(351,834):(351,846),(458,909):(562,924)}
clips={}
for p in POLES: assert 'items' in W.copy_area(*p,*p); clips[p]=W.clip
# ---------------------------------------------------------------- ground
SEA=lambda x,y:46000+(x%4)*4+y%4
trees=dict(marsh=WILLOW+OLDTREES[:2]+PINE,grass=PINE+OLDTREES)
LAND={(x,y) for x in range(270,600) for y in range(740,1012) if W.tile(x,y)[0]!=FILL or W.tile(x,y)[1]}   # what was there before
stays=lambda x,y:k(x,y)=='void' and (x,y) in LAND and (y<=852 and x>=404 or x>=505 and y<=862)          # Fenwatch's marsh next door is left alone
def rim(x,y): return any(k(x+a,y+b)=='void' and not stays(x+a,y+b) for a in(-1,0,1) for b in(-1,0,1))
for x,y in box:
    if (x,y) in KEEP or (x>=404 and y<=852 and not(416<=x<=504)): continue
    if stays(x,y): continue
    q=k(x,y); hill=x<=403 and y<=861; base=GRASS if hill else MARSH
    if q=='void':
        if W.tile(x,y)[0]!=FILL or W.tile(x,y)[1] or W.tile(x,y)[4]: A.clear(x,y,FILL); A.op(op='flag',x=x,y=y,bit=2,mode=0)
        continue
    A.clear(x,y); A.op(op='flag',x=x,y=y,bit=2,mode=0); obj=None; fl=base; bits=[]
    if q=='deep': fl=[SEA(x,y)]; bits=[0]
    elif q=='water': fl=MURK; bits=[0]
    elif q=='flood': fl=FLAGSTONE if plan.hall(x,y) else MURK; bits=[3]+([2] if plan.hall(x,y) else [])
    elif q=='sand': fl=SAND
    elif q=='mud': fl=MUD
    elif q=='path': fl=PATH
    elif q=='wood': fl=DARKWOOD; bits=[2] if near(HUT,x,y,0) else []
    elif q=='tomb': fl=[DIRT]; bits=[] if (x,y) in plan.DOORS else [2]
    elif q=='stone': fl,obj=(MURK,(1160,3)) if x>404 else (GRASS,(random.choice(ROCKS),3)); bits=[3] if x>404 else []
    elif q=='wall':
        if hill: fl=[DIRT]; obj=(random.choice(W_MOSSY if ell(x,y,KING[0],KING[1],KING[2]+1,KING[3]+1) or ell(x,y,SCRIBE[0],SCRIBE[1],SCRIBE[2]+1,SCRIBE[3]+1) else W_FIELDSTONE),3)
        elif near(HUT,x,y,0): fl=DARKWOOD; obj=(random.choice(W_MOSSY),3); bits=[2]
        elif x>=504: fl=FLAGSTONE; obj=(random.choice(W_CRACKED),3); bits=[3]
        else: obj=(random.choice(W_MOSSY if plan.house(x,y)%3==0 else W_TIMBER),3)
    elif q=='tree':
        r=random.random()
        if solid(x,y) or plan.belt(x,y): obj=(random.choice(trees['grass' if hill else 'marsh']),3)
        else: obj=(random.choice(DEAD+DEAD+STUMPS),1)
    if rim(x,y) and q not in('deep','path','mud') and not(q=='tree' and obj[1]==3): obj=(random.choice(trees['grass' if hill else 'marsh']),3); fl=base; bits=[]
    A.op(op='floor',x=x,y=y,s=random.choice(fl),set=False)
    for b in bits: A.op(op='flag',x=x,y=y,bit=b,mode=1)
    if obj: A.op(op='object',x=x,y=y,s=obj[0],block=obj[1])
A.run('ground')
for x in range(417,504): A.op(op='flag',x=x,y=850,bit=5,mode=1)                         # no monsters toward Fenwatch's marsh (849 has it already)
A.run('no-monster strip')
for x,y in [(x,853) for x in range(404,417)]+[(416,y) for y in range(850,854)]+[(x,y) for x in(504,505) for y in range(848,854)]:
    if W.tile(x,y)[0]==FILL or not W.tile(x,y)[7]&1:
        if W.tile(x,y)[4]: continue
        A.op(op='floor',x=x,y=y,s=random.choice(MARSH),set=False); A.op(op='object',x=x,y=y,s=random.choice(PINE+WILLOW),block=3)
A.run('close the ends')
A.marsh_edges((356,850,574,1000)); A.ground_edges((BX[0],BY[0],403,BY[1]))
# reeds along the water, as before
fl=lambda x,y:W.tile(x,y)[0]; wet=lambda x,y:fl(x,y) in MURK
for x,y in box:
    t=W.tile(x,y)
    if y<853 or t[1] or t[4] or (x,y) in KEEP or k(x,y) not in('marsh','mud','water') or (x,y) in CAUSE or (x>=504 and wet(x,y)): continue
    if any((x+a,y+b) in VROAD or (x+a,y+b) in CAUSE or (x+a,y+b) in GATES for a in(-1,0,1) for b in(-1,0,1)): continue
    shore_=any(0<=y+b<1024 and wet(x+a,y+b)!=wet(x,y) for a in(-1,0,1) for b in(-1,0,1)); r=random.random()
    if shore_ and r<(.16 if wet(x,y) else .34) or (not wet(x,y) and r<(.05 if x<=416 else .02)): A.op(op='object',x=x,y=y,s=random.choice(REEDS),block=0)
A.run('reeds')
# ---------------------------------------------------------------- pieces
P=[(FIREBOWL,310,804),(FIREBOWL,310,816),(FIREBOWL,325,804),(FIREBOWL,325,817),(BONES,315,806),(BONES,323,811),(BONES,334,779),(TORCH,331,771),(BONES,359,808),(BONES,387,775),(BONES,394,831),(BONES,326,849),(BONES,363,781),
   (TOMBSTONE,366,820),(TOMBSTONE,372,797),(TOMBSTONE,391,794),(TOMBSTONE,396,818),(TOMBSTONE,347,828),(TOMBSTONE,336,795),(TOMBSTONE,361,853),(TOMBSTONE,324,836),(TOMBSTONE,307,790),(TOMBSTONE,340,763),(TOMBSTONE,380,767),(TOMBSTONE,310,832),
   (FIREBOWL,383,939),(CAMPFIRE,390,937),(BONES,389,944),(BONES,381,947),(BONES,391,942),(BONES,372,889),(BONES,374,979),
   (CAMPFIRE,474,963),(BARREL,480,968),(BARREL,481,970),(BARREL,491,970),(BARREL,486,979),(2010,476,970),(BONES,484,966),(BARREL,447,975),(BARREL,445,980),(BARREL,447,990),(CAMPFIRE,443,905),
   (1050,541,955),(268,539,955),(268,543,955),(268,533,948),(268,549,948),(268,533,918),(268,549,918),(268,520,934),(268,562,929),(TOMBSTONE,518,900),(TOMBSTONE,522,945),(TOMBSTONE,563,942),(TOMBSTONE,560,908)]
for t,x,y in P:
    q=W.tile(x,y); 
    if q[1] or q[4] or (q[7]&1): print('  no room for',t,x,y,k(x,y)); continue
    A.op(op='place',x=x,y=y,t=t,fresh=1)
A.run('pieces')
A.op(op='erase',x=387,y=940); A.op(op='flag',x=387,y=940,bit=0,mode=0); A.run('door'); A.op(op='place',x=387,y=940,t=DOOR_I,fresh=1); A.run('door')
for y in range(968,982):                                                              # the wreck's ribs
    for x in(483,489):
        if ell(x+(1 if x==483 else -1),y,WRECK[0],WRECK[1],3.4,8.5) and random.random()<.8 and not W.tile(x,y)[4]: A.op(op='object',x=x,y=y,s=FENCE['brown'],block=1)
A.run('wreck')
for p,q in POLES.items():                                                             # the exploration points: the same ones, elsewhere
    A.op(op='erase',x=q[0],y=q[1]); A.run('pole'); W.clip=clips[p]; f=W.tile(*q)[:]; A.op(op='paste',x=q[0],y=q[1],poles='same'); A.run('pole')
    A.op(op='floor',x=q[0],y=q[1],s=f[0],set=False); [A.op(op='flag',x=q[0],y=q[1],bit=b,mode=1 if f[7]>>b&1 else 0) for b in(0,1,2,3)]; A.run('pole')
# ---------------------------------------------------------------- monsters
S=json.load(open(os.path.join(HERE,'mobs.json'))); bog,vil,tem,bar=(S[n] for n in('The Bog','Sunken Village','Sunken Temple','Barrow Hills'))
where=[('Maud the Bog Witch',bog[:1]),('Bog-man',bog[1:]),('Captain Morrow',vil[:1]),('Sea Hag',vil[1:2]),('Drowned Sailor',vil[2:]),('Tide Sentinel',tem[:1]),('Water Spirit',tem[1:]),
       ('Barrow King Ulfgar',bar[:1]),('Barrow Wight Scribe',bar[1:2]),('Barrow Wight',bar[2:4]+bar[4:8:2]+bar[8::2]),('Barrow Skeleton',bar[5:8:2]+bar[9::2])]
FACE={'Barrow King Ulfgar':4,'Barrow Wight Scribe':4,'Maud the Bog Witch':2,'Captain Morrow':3,'Sea Hag':3,'Tide Sentinel':3}
def ok(x,y): t=W.tile(x,y); return not t[1] and not t[4] and not t[7]&1 and not t[7]&(1<<5)
final={}; new=[]
for n,sp in where:
    T_=list(names[n]); 
    while len(T_)<len(sp):                       # more of them: copies of the ones there are, taken in turn (strength, loot, look)
        src=names[n][(len(T_)-len(names[n]))%len(names[n])]; T_.append(A.made({'op':'ctempnew','from':src,'name':n})); new.append((T_[-1],src))
        g=W.t_u64(src,me.C_FLAGS); W._c_set(W.tchar,T_[-1],me.C_FLAGS,'<Q',g); W.tchar[T_[-1]*me.CHAR_SIZE+41:T_[-1]*me.CHAR_SIZE+81]=W.tchar[src*me.CHAR_SIZE+41:src*me.CHAR_SIZE+81]
    assert len(T_)==len(sp),(n,len(T_),len(sp)); final[n]=T_
    for t,(x,y) in zip(T_,sp):
        s=next((x+a,y+b) for r in range(4) for a in range(-r,r+1) for b in range(-r,r+1) if max(abs(a),abs(b))==r and ok(x+a,y+b)); 
        W._set_home(rec,t,*s); d=FACE.get(n) or random.choice([1,2,3,4]); o=t*me.CHAR_SIZE; W.tchar[o+me.C_DIR]=d; W._c_set(W.tchar,t,me.C_DATA+30*4,'<i',d)
        if n in('Drowned Sailor','Bog-man'): W._c_set(W.tchar,t,me.C_DATA+73*4,'<i',5)       # wanders, but stays within 5 tiles of its spot (it had no limit)
        assert W._spawn_timer(rec,t,*s); spot[t]=s
W.touched|=set(W.FILES)
# ---------------------------------------------------------------- zones, clears, what people say
p=os.path.join(A.dat,'zones.dat'); L=open(p,encoding='latin-1').read().split('\n'); gone=('Drowned Village','Flooded Chapel',"King's Barrow","Scribe's Barrow",'Barrow Hills'); i=min(j for j,l in enumerate(L) if any(l.endswith(' '+g) for g in gone))
Z=['504 868 574 992 1 Sunken Temple','417 853 504 1006 1 Sunken Village','356 874 416 994 1 Bog',"307 797 329 823 1 King's Barrow","327 767 341 783 1 Scribe's Barrow",'299 758 403 862 1 Barrow Hills']
L=[l for l in L if not any(l.endswith(' '+g) for g in gone)]; L[i:i]=Z; open(p,'w',encoding='latin-1').write('\n'.join(L))
qs,npcs=W.talk_load(); C=qs['clears']; was={18:(23,names['Drowned Sailor']+names['Captain Morrow']),19:(6,names['Water Spirit']+names['Tide Sentinel']),21:(16,names['Bog-man'])}
TEMPLE=40000                                                                          # chosen by hand (in proportion: about 56,000)
RN=lambda v:int(round(v/500.0)*500)
for c,zone,label,L_ in ((18,'Sunken Village','Drowned Sailors',final['Drowned Sailor']+final['Captain Morrow']+final['Sea Hag']),(19,'Sunken Temple','Water Spirits',final['Water Spirit']+final['Tide Sentinel']),(21,'Bog','Bog-men',final['Bog-man']+final['Maud the Bog Witch'])):
    e=C[c]['exp']; n0=len(C[c]['npcs']); C[c].update(zone=zone,label=label,npcs=L_,exp=TEMPLE if c==19 else RN(e*len(L_)/n0)); print('  clear %d %-15s %d monsters (were %d), exp %d (was %d)'%(c,zone,len(L_),n0,C[c]['exp'],e))
print(W.talk_save(qs,npcs))
SAY=[("the drowned village's flooded chapel","the sunken temple south of the village"),("from the drowned village's chapel","from the sunken temple"),("on her island in the drowned village","on her island in the bog north of the village"),("from her island in the drowned village","from her island in the bog"),
     ("Bog-men lurk in the drowned village east of town","Bog-men lurk in the bog past the sunken village"),("bog-men from the drowned village","bog-men from the marsh out east"),("the drowned village","the sunken village"),("in the flooded chapel","in the sunken temple")]
p=os.path.join(A.dat,'npctalk.dat'); s=open(p,encoding='latin-1').read(); c0=0
for a,b in SAY: c0+=s.count(a); s=s.replace(a,b)
open(p,'w',encoding='latin-1').write(s); c1=0
def desc(buf,o,n=200):
    v=me.cstr(buf[o:o+n]); w=v
    for a,b in SAY: w=w.replace(a,b)
    if w!=v: assert len(w)<n-1; buf[o:o+n]=w.encode('latin-1').ljust(n,b'\0')
    return w!=v
d1=sum(desc(W.tchar,t*me.CHAR_SIZE+81) for t in range(1,me.MAXTCHARS) if W.tchar[t*me.CHAR_SIZE]); d2=sum(desc(W.titem,t*me.ITEM_SIZE+me.I_DESC) for t in range(1,me.MAXTITEM) if W.titem[t*me.ITEM_SIZE]); d3=sum(desc(W.item,t*me.ITEM_SIZE+me.I_DESC) for t in range(1,me.MAXITEM) if W.item[t*me.ITEM_SIZE])
print('descriptions',d1,d2,d3)
for t in range(1,me.MAXTCHARS):
    o=t*me.CHAR_SIZE
    if not W.tchar[o]: continue
    for i in range(9):
        q=o+me.CT_TEXT+i*160; v=me.cstr(W.tchar[q:q+160]); w=v
        for a,b in SAY: w=w.replace(a,b)
        if w!=v:
            assert len(w)<=155,(t,len(w),w); W.tchar[q:q+160]=w.encode('latin-1').ljust(160,b'\0'); c1+=1; print('  %d %s: %s'%(t,W.tname(t),w))
            for c in W.living(t): W.char[c*me.CHAR_SIZE+me.CT_TEXT+i*160:c*me.CHAR_SIZE+me.CT_TEXT+i*160+160]=w.encode('latin-1').ljust(160,b'\0')
print('lines changed: dialogue',c0,'greetings',c1); print('new monsters',len(new)); print(W.save())
json.dump({'final':final,'new':new,'spots':{str(a):b for a,b in spot.items()}},open('/tmp/bigger_made.json','w'))
