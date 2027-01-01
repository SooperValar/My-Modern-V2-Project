#!/usr/bin/env python3
"""The trial's room workshop: hand-made room designs on the map that the server (trial.c) copies, turns and joins into a trial.

    MAPEDIT=<mapedit.py> build_rooms.py <.dat folder>      on a stopped game's world; afterwards `./server light`

Each design is 15 x 15 tiles: rock round the edge, and an opening 3 wide in the middle of ALL four sides (the server closes the ones it
doesn't need, a narrow way in as far as it stays narrow). Turning and mirroring is free as long as nothing in the room has a direction.
Where the designs and the places for the trials are: .dat/trial.dat ("design <x> <y> <kind> <name>", "slot <x> <y>"), so a room drawn in
the editor only needs its line there. Kinds: start, hall, room, end (a wrong turn), vault, boss. A boss room is two designs put together:
each is a half whose right side (x 14) is wide open. Afterwards: make_monsters.py."""
import sys,os,random
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(HERE,'..')]
from arealib import *
A=Area(sys.argv[1],seed=5); W=A.W
FLOOR,ROCK=402,124; S=15; X0,Y0,PITCH,COLS=905,458,18,6
SLOTS=[(650,458),(735,458),(820,458)]
RUBBLE=[101,1201,1215]; LIGHT=FIREBOWL
def arm(x,y): return 6<=x<=8 or 6<=y<=8                     # the cross through the middle that reaches all four openings
def blob(r,ragged=0.0,seed=0):                              # a cave about r tiles round the middle
    R=random.Random(seed); n={(a,b):R.random() for a in range(S) for b in range(S)}
    def f(x,y):
        d=((x-7)**2+(y-7)**2)**.5+(n[(x,y)]-.5)*ragged
        return d<=r
    return f
def box(r): return lambda x,y: max(abs(x-7),abs(y-7))<=r
def far(x,y): return max(abs(x-7),abs(y-7))
L4=lambda d:{(7-d,7-d),(7+d,7-d),(7-d,7+d),(7+d,7+d)}
DESIGNS=[
 # kind, name, floor(x,y) besides the cross, rock inside, lights, rubble, pool, bones
 ('start','Landing',      blob(5.2,1.2,1), set(), L4(3), set(), set(), set()),
 ('hall', 'Crossing',     box(2),          set(), {(5,5)}, {(9,9)}, set(), set()),
 ('hall', 'Round passage',box(4),          {(a,b) for a in(6,7,8) for b in(6,7,8)}, {(3,3),(11,11)}, set(), set(), set()),
 ('hall', 'Narrows',      box(1),          set(), set(), set(), set(), set()),
 ('room', 'Great cave',   blob(6.3,1.4,3), set(), {(3,7),(11,7)}, {(5,4),(10,10)}, set(), {(9,5)}),
 ('room', 'Pillared hall',box(5),          {(a+i,b+j) for a in(4,9) for b in(4,9) for i in(0,1) for j in(0,1)}, {(7,7)}, set(), set(), set()),
 ('room', 'Still pool',   blob(6.0,0.8,7), set(), L4(4), set(), {(a,b) for a in range(5,10) for b in range(5,10) if abs(a-7)+abs(b-7)<=3}, set()),
 ('room', 'Broken wall',  box(5),          {(a,a) for a in(3,4,5,9,10,11)}|{(a+1,a) for a in(3,4,9,10)}, {(10,4),(4,10)}, {(7,5)}, set(), {(11,5)}),
 ('room', 'Rockfall',     blob(5.6,1.6,11),set(), {(4,9)}, {(5,5),(9,4),(10,7),(6,10),(9,9),(4,6)}, set(), set()),
 ('end',  'Nook',         blob(3.3,0.6,2), set(), {(5,9)}, {(9,5)}, set(), {(9,9)}),
 ('end',  'Collapsed den',blob(4.2,1.4,9), set(), {(9,9)}, {(5,5),(4,7),(7,10)}, set(), {(5,9)}),
 ('vault','Guarded vault',box(4),          {(4,4),(10,4),(4,10),(10,10)}, {(3,7),(11,7),(7,3),(7,11)}, set(), set(), set()),
 ('boss', 'Deep hall',    lambda x,y: x>=3 and 1<=y<=13 and not (x<=4 and y in(1,2,12,13)) and not (x<=6 and y in(1,13)), {(9,4),(9,10)}, {(5,4),(5,10),(13,2),(13,12)}, set(), set(), {(6,11)}),
 ('boss', 'Broken hall',  lambda x,y: x>=4 and 2<=y<=12 and not (x<=5 and y in(2,3,11,12)), set(), {(6,4),(6,10),(12,3),(12,11)}, {(8,3),(10,11)}, set(), {(7,10),(11,4)}),
]
if W.tile(X0+7,Y0+7)[0]==FLOOR: sys.exit('already built here: stopped')
need={(x,y) for i in range(len(DESIGNS)) for x in range(X0+i%COLS*PITCH-1,X0+i%COLS*PITCH+S+1) for y in range(Y0+i//COLS*PITCH-1,Y0+i//COLS*PITCH+S+1)}
need|={(x,y) for a,b in SLOTS for x in range(a-1,a+76) for y in range(b-1,b+76)}
bad=[p for p in need if W.tile(*p)[0]!=VOID or W.tile(*p)[1] or W.tile(*p)[4] or W.tile(*p)[2]]; assert not bad,bad[:5]
lines=['# the trial (trial.c): places for the trials, and the room designs it builds them from']+['slot %d %d'%s for s in SLOTS]
for p in need:
    for b in range(0,15): A.op(op='flag',x=p[0],y=p[1],bit=b,mode=0)
A.run('flags')
for i,(kind,name,f,rock,lights,rubble,pool,bones) in enumerate(DESIGNS):
    ox,oy=X0+i%COLS*PITCH,Y0+i//COLS*PITCH; lines.append('design %d %d %s %s'%(ox,oy,kind,name)); art=[]
    for y in range(S):
        row=''
        for x in range(S):
            p=(x,y); m=dict(x=ox+x,y=oy+y); edge=x in(0,S-1) or y in(0,S-1)
            open_=(arm(x,y) if edge and not (kind=='boss' and x==S-1) else arm(x,y) or f(x,y)) and p not in rock
            A.op(op='floor',s=random.choice(MURK) if p in pool else FLOOR,set=False,**m); A.op(op='flag',bit=2,mode=1,**m)
            c='.'
            if not open_: A.op(op='object',s=ROCK,block=3,**m); c='#'
            elif p in pool: A.op(op='flag',bit=0,mode=1,**m); c='~'
            elif p in lights: A.op(op='place',t=LIGHT,fresh=1,**m); c='*'
            elif p in rubble: A.op(op='object',s=random.choice(RUBBLE),block=1,**m); c='o'
            elif p in bones: A.op(op='place',t=BONES,fresh=1,**m); c='b'
            row+=c
        art.append(row)
    A.run(name); print('%-14s %-6s %d,%d'%(name,kind,ox,oy)); print('   '+'\n   '.join(art))
open(os.path.join(sys.argv[1],'trial.dat'),'w').write('\n'.join(lines)+'\n'); print(W.save())
