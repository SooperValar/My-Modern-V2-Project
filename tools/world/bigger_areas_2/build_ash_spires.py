#!/usr/bin/env python3
"""Bigger Ashen Fields and Gargoyle Spires (Dec 30).

    MAPEDIT=<mapedit.py> build_ash_spires.py <.dat folder>       on a stopped game's world; afterwards `./server light`

The same mazes as before (ashen_fields/, gargoyle_spires/), stretched: shapes and the monsters' spots are in ashen.json and spires.json, made with
the server's sight rule. Every monster keeps its template (strength, loot, first kill); each boss has two guards close by. The exploration points
move and stay the same ones. Also turns a stray strip of mine wall between the Bog and the Sunken Village into trees. Running it twice is refused."""
import sys,os,random,json,struct,math,collections
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(HERE,'..'),os.path.join(HERE,'..','..','sprites')]
from arealib import *
import world_ground as wg
HERE=os.path.dirname(os.path.abspath(__file__)); SP=os.path.join(HERE,'..','..','sprites'); J=lambda n:json.load(open(os.path.join(SP,n)))
AJ,OJ,FJ,CJ=J('world_ash.json'),J('world_ashen.json'),J('world_foundry.json'),J('world_chasm.json')
A=Area(sys.argv[1],seed=1232); W=A.W; me=A.me; R=random.Random(1232)
AS,GS=(json.load(open(os.path.join(HERE,n+'.json'))) for n in('ashen','spires')); OLD=json.load(open(os.path.join(HERE,'..','ashen_fields','made_terrain.json')))
CLIFF,BOULDER=[1204,1206],1208; SNOW=[35400,35401,35402,35403]; SNOWY=[36100,36101,36102,36103]; SNOWPINE=[38154,38155,38156,38157]
ASH,CIND,LAVA=AJ['plain']['ash'],AJ['plain']['cinders'],FJ['molten']['plain']; CHARRED,STUMP=OJ['charred tree'],OJ['charred stump']; BELL,FRAME=38463,38465
if any(z[4]=='Ashen Fields' and z[1]<650 for z in W.areas): sys.exit('already built here: stopped')
T=lambda x,y:W.tile(x,y); IF=lambda i:W.i_u64(i,me.I_FLAGS) if hasattr(W,'i_u64') else struct.unpack_from('<Q',W.item,i*me.ITEM_SIZE+me.I_FLAGS)[0]
walk=lambda x,y:T(x,y)[0]!=VOID and not T(x,y)[7]&1 and not(T(x,y)[4] and IF(T(x,y)[4])&1)
def flood(a):
    d={a:0}; q=collections.deque([a])
    while q:
        p=q.popleft()
        for e in((1,0),(-1,0),(0,1),(0,-1)):
            n=(p[0]+e[0],p[1]+e[1])
            if n not in d and walk(*n): d[n]=d[p]+1; q.append(n)
    return d
wipe=lambda x,y:(A.clear(x,y),[A.op(op='flag',x=x,y=y,bit=b,mode=0) for b in range(1,15) if b!=12])
# ---------------------------------------------------------------- who is there now, and how far from the gate
def people(box,gate):
    d=flood(gate); L=[]
    for t in range(1,me.MAXTCHARS):
        o=t*me.CHAR_SIZE
        if W.tchar[o] and W.t_u64(t,me.C_FLAGS)&me.CF_RESPAWN:
            x,y=struct.unpack_from('<hh',W.tchar,o+me.C_X)
            if box[0]<=x<=box[1] and box[2]<=y<=box[3]: L.append((min((v for p,v in d.items() if abs(p[0]-x)+abs(p[1]-y)<=1),default=999),t,W.tname(t)))
    return sorted(L)
pa,pg=people((725,815,690,783),(727,785)),people((712,820,846,945),(746,846)); cnt=lambda L:dict(collections.Counter(n for _,_,n in L))
assert cnt(pa)=={'Flame':23,'Ash Gargoyle':16,'Ashra the Cinder Witch':1,'Flame Lord':1},cnt(pa); assert cnt(pg)=={'Gargoyle Knight':29,'Gargoyle Mage':12,'Gargoyle Bellkeeper':1,'Shrike':1},cnt(pg)
rec={}
for _,t,_ in pa+pg:
    for c in W.living(t): W._free_char(rec,c)
    for x,y,p,n in W.pending():
        if p==t: W._keep(rec,'f',n); W.fx[n*me.FX_SIZE]=me.USE_EMPTY
def grab(x,y): assert 'items' in W.copy_area(x,y,x,y); return W.clip
poleA,poleS=grab(751,703),grab(757,933)
def pole(clip,q):
    A.op(op='erase',x=q[0],y=q[1]); A.run('pole'); f=T(*q)[:]; W.clip=clip; A.op(op='paste',x=q[0],y=q[1],poles='same'); A.run('pole')
    A.op(op='floor',x=q[0],y=q[1],s=f[0],set=False); [A.op(op='flag',x=q[0],y=q[1],bit=b,mode=1 if f[7]>>b&1 else 0) for b in(0,1,2,3)]; A.run('pole')
# ================================================================ the Ashen Fields
C={(x,y):(k,p,t,c) for x,y,k,p,t,c in AS['cells']}
oldc={(c[0],c[1]) for c in OLD['canyon']}; olds={(x+a,y+b) for x,y in oldc for a in range(-3,4) for b in range(-3,4)}
olds={p for p in olds if 725<=p[0]<=816 and 687<=p[1]<=787 and (p in oldc or T(*p)[1] in CLIFF)}
rock={}
for (x,y),v in C.items():
    for a in range(-3,4):
        for b in range(-3,4):
            q=(x+a,y+b)
            if q not in C: rock[q]=min(rock.get(q,(9,9)),(abs(a)+abs(b),v[2]))
mine=lambda p:p in olds or T(*p)[0]==VOID and not T(*p)[1] and not T(*p)[4]
left=[p for p in list(C)+list(rock) if not mine(p)]; print('Ashen Fields: tiles of the neighbours left alone',len(left),sorted(left)[:4])
assert not[p for p in set(C)|olds if T(*p)[2]],'somebody stands here'
def ground(x,y):
    k,part,t,_=C[x,y]; n=.5+.35*math.sin(x*.31+1)*math.sin(y*.27+2)+.2*math.sin((x-y)*.23+3)+R.uniform(-.05,.05)
    if t<.03: return SNOWY
    if t<.30 and n>.78-.6*(.30-t): return SNOW
    if part=='cavern': return CIND
    if part in('smoking steps','scorch','false turn','hollow'): return CIND if n>.5 else ASH
    return CIND if t>.5 and n>1.2-.7*t else ASH
todo={p for p in set(C)|set(rock) if mine(p)}|olds
for p in sorted(todo):
    x,y=p; wipe(x,y)
    if p in C and C[p][0]!='pillar':
        lava=C[p][0]=='lava'; A.op(op='floor',x=x,y=y,s=R.choice(LAVA if lava else ground(x,y)),set=False)
        if lava: A.op(op='flag',x=x,y=y,bit=0,mode=1)
    elif p in C or p in rock:
        A.op(op='floor',x=x,y=y,s=R.choice(SNOW if (C[p][2] if p in C else rock[p][1])<.42 else ASH),set=False); A.op(op='object',x=x,y=y,s=R.choice(CLIFF),block=3)
    else: A.op(op='floor',x=x,y=y,s=VOID,set=False)
A.run('ashen fields')
KIND={**{s:'cinders' for s in CIND},**{s:'soft snow' for s in SNOW},**{s:'snowy grass' for s in SNOWY}}
for x,y in sorted(todo):
    if A.floor(x,y) not in ASH: continue
    for name in('cinders','soft snow','snowy grass'):
        m=wg.mask_of(lambda dx,dy:KIND.get(A.floor(x+dx,y+dy))==name)
        if m: A.op(op='floor',x=x,y=y,s=AJ['ash_base'][name][str(m)],set=False); break
A.run('ash edges'); lava={p for p in C if C[p][0]=='lava'}
for x,y in sorted(C):
    if (x,y) in lava or A.floor(x,y) not in CIND: continue
    m=wg.mask_of(lambda dx,dy:(x+dx,y+dy) in lava)
    if m: A.op(op='floor',x=x,y=y,s=AJ['cinders_base']['molten'][str(m)],set=False)
A.run('lava edges')
spotA=[tuple(p) for p in AS['boss']+AS['guards']+AS['rest']]; spotG=[tuple(p) for p in GS['boss']+GS['guards']+GS['rest']]
used=set(spotA); PA=(757,624); m3=GS['islands']['m3'][0]; PS=min(((x,y) for x,y,k,l in GS['cells'] if k=='snow' and y>m3[1] and (x,y) not in used),key=lambda p:(p[0]-m3[0])**2+(p[1]-m3[1]-3)**2); used.add(PA)
far=lambda p,k=3:all(abs(p[0]-a)+abs(p[1]-b)>=k for a,b in used)
free=[p for p in sorted(C) if C[p][0] not in('lava','pillar') and C[p][2]>.04 and all((p[0]+a,p[1]+b) in C and C[p[0]+a,p[1]+b][0] not in('pillar','lava') for a in(-1,0,1) for b in(-1,0,1))]; R.shuffle(free)
ROCK_T=[t for t in range(2060,2090) if W.titem[t*me.ITEM_SIZE] and me.cstr(W.titem[t*me.ITEM_SIZE+1:t*me.ITEM_SIZE+41])=='Cinder Rock']; print('cinder rock templates',ROCK_T)
for kind,n in{'vent':17,'slag':26,'boulder':22,'rock':24,'dead':34,'stump':14}.items():
    c=0
    for p in free:
        if c>=n: break
        k,part,t,cd=C[p]
        if not far(p) or cd<=1.6 or part=='cavern' or kind=='slag' and t<.4 or kind=='vent' and t<.35: continue
        used.add(p); c+=1; x,y=p
        if kind=='vent': A.op(op='place',x=x,y=y,t=R.choice((2069,2070)),fresh=1)
        elif kind=='slag': A.op(op='place',x=x,y=y,t=R.choice(ROCK_T),fresh=1)
        else: A.op(op='object',x=x,y=y,s={'boulder':BOULDER,'rock':16376,'dead':R.choice(CHARRED),'stump':R.choice(STUMP)}[kind],block=3 if kind in('boulder','rock') else 1)
    print('  ',kind,c)
rim=[p for p in sorted(C) if p not in lava and C[p][0]!='pillar' and C[p][1]=='cavern' and any((p[0]+a,p[1]+b) in lava for a in(-1,0,1) for b in(-1,0,1))]; R.shuffle(rim); k=0
for p in rim:
    if k<9 and far(p,5): used.add(p); k+=1; A.op(op='place',x=p[0],y=p[1],t=R.choice((2069,2070)),fresh=1)
A.run('scenery'); pole(poleA,PA)
# ================================================================ the Spires
K={(x,y):(k,l) for x,y,k,l in GS['cells']}; assert not[p for p in K if T(*p)[2]],'somebody stands here'
gate={(x,y) for x in range(744,750) for y in range(845,849)}
other=[p for p in K if p[1]>965 and T(*p)[0]!=VOID]; assert not other,other[:5]
for p in sorted(K):
    x,y=p; k,l=K[p]; wipe(x,y)
    if k in('snow','bridge','stone'): A.op(op='floor',x=x,y=y,s=R.choice(SNOW if k=='snow' else FLAGSTONE),set=False)
    elif k in('rock','pillar','wall'): A.op(op='floor',x=x,y=y,s=R.choice(FLAGSTONE if k=='wall' else SNOW),set=False); A.op(op='object',x=x,y=y,s=R.choice(W_CRACKED if k=='wall' else CLIFF),block=3)
A.run('spires'); solid=lambda x,y:K[x,y][0]!='chasm' if (x,y) in K else A.floor(x,y)!=VOID
for (x,y),(k,l) in sorted(K.items()):
    if k!='chasm': continue
    m=solid(x-1,y)*1+solid(x,y+1)*2+solid(x-1,y+1)*4+solid(x-2,y+1)*8+solid(x-1,y+2)*16+solid(x-2,y+2)*32
    A.op(op='floor',x=x,y=y,s=CJ['base']+2*m+R.randrange(2),set=False); A.op(op='flag',x=x,y=y,bit=0,mode=1)
A.run('the chasm'); used|=set(spotG)|{PS}
b=GS['islands']['bell'][0]
for (dx,dy),s in(((1,2),BELL),((0,3),FRAME)):
    q=(b[0]+dx,b[1]+dy); q=q if q not in used else (q[0]+2,q[1]); assert K[q][0]=='stone' and q not in used,q; used.add(q); A.op(op='object',x=q[0],y=q[1],s=s,block=3)
land={p for p,v in K.items() if v[1] and v[0]=='snow'}; op_=[p for p in sorted(land) if p not in gate and all((p[0]+a,p[1]+c) in land for a in(-2,-1,0,1,2) for c in(-2,-1,0,1,2)) and math.hypot(p[0]-b[0],p[1]-b[1])>8]; R.shuffle(op_); n=0
for p in op_:
    if n<34 and far(p,4): s=R.choice([BOULDER]+SNOWPINE); A.op(op='object',x=p[0],y=p[1],s=s,block=3 if s==BOULDER else 1); used.add(p); n+=1
print('spires: boulders and pines',n); A.run('scenery'); pole(poleS,PS)
# ================================================================ monsters
made={}
def settle(L,boss,guard,spots,gate,leash=()):
    d=flood(gate); by={n:t for _,t,n in L if n in boss}; order=[by[n] for n in boss]; rest=[(t,n) for _,t,n in L if n not in boss]; G=[]
    for i,n in enumerate(guard):                                 # guards: taken from the ones that stood nearest to that boss
        bx,by_=struct.unpack_from('<hh',W.tchar,order[i//2]*me.CHAR_SIZE+me.C_X)
        t=min((t for t,m in rest if m==n and t not in G),key=lambda t:sum(abs(u-v) for u,v in zip(struct.unpack_from('<hh',W.tchar,t*me.CHAR_SIZE+me.C_X),(bx,by_)))); G.append(t)
    where=list(zip(order+G,spots))+list(zip([t for t,_ in rest if t not in G],sorted(spots[len(order)+len(G):],key=lambda p:d.get(p,9999)))); assert len(where)==len(L)==len(spots)
    for t,p in where:
        assert p in d and not T(*p)[4] and not T(*p)[1] and not T(*p)[7]&33,(t,p,T(*p)); W._set_home(rec,t,*p); r=R.choice([1,2,3,4]); W.tchar[t*me.CHAR_SIZE+me.C_DIR]=r; W._c_set(W.tchar,t,me.C_DATA+30*4,'<i',r)
        if W.tname(t) in leash: W._c_set(W.tchar,t,me.C_DATA+73*4,'<i',5)
        assert W._spawn_timer(rec,t,*p); made[t]=p
settle(pa,['Ashra the Cinder Witch','Flame Lord'],['Flame']*4,spotA,(727,785),leash=('Ash Gargoyle',))
settle(pg,['Gargoyle Bellkeeper','Shrike'],['Gargoyle Knight']*4,spotG,(746,846))
W.touched|=set(W.FILES)
# ================================================================ the stray strip by the Bog
s=[(x,y) for x in(416,417) for y in range(919,924)]
for x,y in s: wipe(x,y); A.op(op='floor',x=x,y=y,s=R.choice(MARSH),set=False); A.op(op='object',x=x,y=y,s=R.choice(WILLOW+PINE),block=3)
A.run('strip'); A.marsh_edges((414,917,419,925))
# ================================================================ zones and words
p=os.path.join(A.dat,'zones.dat'); z=open(p,encoding='latin-1').read(); I=GS['islands']; e=I['eyrie'][0]; bx=lambda c,r:'%d %d %d %d'%(c[0]-r,c[1]-r,c[0]+r,c[1]+r); H=AS['chambers']
xs,ys=[q[0] for q in C],[q[1] for q in C]
for a,b_ in(('725 690 815 787 1 Ashen Fields','725 %d %d 787 1 Ashen Fields'%(min(ys)-3,max(xs)+3)),("741 689 756 704 0 Ashra's Hollow",bx(H['hollow'][0],12)+" 0 Ashra's Hollow"),('793 691 815 713 1 Ember Cavern',bx(H['cavern'][0],16)+' 1 Ember Cavern'),
     ('788 720 800 732 1 Smoking Steps',bx(H['smoking steps'][0],9)+' 1 Smoking Steps'),('724 845 812 940 1 Gargoyle Spires\n',''),('753 880 775 937 1 Broken Causeway','751 902 774 991 1 Broken Causeway'),('730 920 744 934 1 Bell Spire',bx(b,10)+' 1 Bell Spire'),
     ("789 921 805 937 0 Shrike's Eyrie",bx(e,11)+" 0 Shrike's Eyrie"),('699 845 834 965 1 Gargoyle Spires','699 845 834 1022 1 Gargoyle Spires')): assert z.count(a)==1,a; z=z.replace(a,b_)
open(p,'w',encoding='latin-1').write(z)
SAY=[("her eyrie is at the Spires' far south end","her eyrie is at the Spires' far south-east end"),("in the ruined tower at the Spires' north end","in the ruined tower at the Spires' north-east end"),("Their Bellkeeper, at the north end,","Their Bellkeeper, at the north-east end,")]
p=os.path.join(A.dat,'npctalk.dat'); q=open(p,encoding='latin-1').read(); n=0
for a,c in SAY: n+=q.count(a); q=q.replace(a,c)
open(p,'w',encoding='latin-1').write(q)
for t in range(1,me.MAXTCHARS):
    o=t*me.CHAR_SIZE
    if not W.tchar[o]: continue
    for i in range(9):
        f=o+me.CT_TEXT+i*160; v=me.cstr(W.tchar[f:f+160]); w=v
        for a,c in SAY: w=w.replace(a,c)
        if w!=v:
            assert len(w)<=155,(len(w),w); n+=1; w=w.encode('latin-1').ljust(160,b'\0'); W.tchar[f:f+160]=w
            for c in W.living(t): u=c*me.CHAR_SIZE+me.CT_TEXT+i*160; W.char[u:u+160]=w
print('poles',PA,PS); assert all(any((q[0]+a,q[1]+b) in flood(g) for a in(-1,0,1) for b in(-1,0,1)) for q,g in((PA,(727,785)),(PS,(746,846)))); print('lines changed',n,'monsters',len(made)); print(W.save()); json.dump({'spots':{str(t):v for t,v in made.items()}},open('/tmp/ashspires_made.json','w'))
