"""The Sea Hag (Cody, Dec 29), for Sprite Studio: a bent crone of the drowned shore with a pose set of her own."""
import sys,tomllib,json,re,copy; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import make
from make import *
from beasts import B
from drowned import torn,own,weed,plates
# the swordsman's moves, bent forward: every pose leans more and looks up again
src=open(F+'poses/swordsman.toml').read()
po=tomllib.loads(src); V=po['values']; L,N=V.index('lean'),V.index('nod'); LE=V.index('left_elbow'); LA=V.index('left_arm'); RK,LK=V.index('right_knee'),V.index('left_knee'); RL,LL=V.index('right_leg'),V.index('left_leg')
W=V.index('weapon'); WO=V.index('weapon_out'); RA,RE=V.index('right_arm'),V.index('right_elbow')
def bend(p,k,staff=False):
    p=list(p)
    if staff: p[RA]+=130; p[RE]+=330; p[W]=1780-(p[RA]+p[RE])+0; p[WO]=0     # the staff upright, its foot on the ground
    p=list(p); p[L]+=round(190*k); p[N]-=round(120*k); p[LE]+=round(260*k); p[LA]+=round(150*k); return p
out=['name = "Hag"','values = '+json.dumps(V),'turn = '+json.dumps(po['turn'])]
for a,v in po.items():
    if a in('name','values','turn'): continue
    k=1 if a in('stand','walk') or 'turn' in a else .7
    st=a in('stand','walk')
    if a in('pick_up','give','drop','use'): k=.35
    out.append(a+' = '+(json.dumps(bend(v,k,st)) if not isinstance(v[0],list) else '[\n'+''.join('  '+json.dumps(bend(q,k,st))+',\n' for q in v)+']'))
import os
if os.path.islink('fig/poses'):
    t=os.path.realpath('fig/poses'); os.unlink('fig/poses'); import shutil; shutil.copytree(t,'fig/poses')
open('fig/poses/hag.toml','w').write('\n'.join(out)+'\n'); print([a for a in po if a not in('name','values','turn')])
make.base=tomllib.load(open(F+'female_sorcerer.toml','rb'))
CORAL=['coral',188,96,88,30,62,16,8]; SHELL=['shell',226,214,190,30,62,24,10]; NET=['net',96,108,96,28,62,4,6]
staff=dict(materials=[['wood',132,116,92,24,64,8,6,16],['pearl',120,240,210,92,34,20,8],['weed',58,104,50,30,62,14,8,20]],worn=[['weapon','Driftwood staff',[],[],[
    B('Staff','weapon','right','wood',[(-122,6,7,7),(-20,8,8,8),(40,7,8,8),(100,9,9,9)],(0,-4),0,(4,4)),B('Fork','weapon','right','wood',[(96,6,18,6),(108,5,20,-6),(122,4,15,-4)],(0,-4),0,(2,2)),B('Fork back','weapon','right','wood',[(96,6,6,16),(108,5,-6,18),(120,3,-6,14)],(0,-4),0,(2,2)),
    B('Pearl','weapon','right','pearl',[(106,11,11,11),(116,11,11,11)],(0,-4),0,(9,9)),B('Weed s','weapon','right','weed',[(70,4,14,0),(96,6,12,0)],(4,-4),0,(1,1))]]],weapon=160)
fig('Sea Hag',[torn('dress',42),
    own('over','Net',[NET],[B('Shawl','torso','middle','net',[(46,54,34,38),(66,58,38,42),(84,52,32,38),(96,32,22,28)],(0,0),16,(3,4)),B('Shawl end','torso','middle','net',[(10,12,34,0),(50,18,38,0)],(4,0),20,(2,0))[:7]+['plate',[10,12,34,0],[50,18,38,0]],B('Net arm','upper arm','both','net',[(-14,20,24,20),(40,25,27,24),(80,24,26,23)],(-3,1),0,(6,2))],36),
    torn('long_hair',24),
    own('hat','Coral',[CORAL,SHELL],[B('Coral band','head','middle','coral',[(66,26,26,29),(76,26,26,29)],(-2,0),10,(1,1))]+[B('Branch %d'%i,'head',sd,'coral',[(z,5,5,5),((z+t)//2,4,4,4),(t,3,3,3)],o,0,(2,2)) for i,(sd,o,z,t) in enumerate([('both',(10,20),72,132),('both',(-8,26),70,118),('middle',(-22,0),74,136),('both',(20,30),92,112)])]),
    own('back','Hangings',[['weed',58,104,50,30,62,14,8,20],SHELL,['pouch',120,78,46,26,64,10,6]],
        [B('Weed %d'%i,b,s,'weed',sorted([(a,8,6,6),((a+z)//2,10,7,7),(z,3,4,4)]),(f,o),0,(1,1)) for i,(b,s,f,o,a,z) in enumerate([('torso','middle',34,-16,92,16),('torso','middle',-34,14,88,10),('hips','middle',40,-20,4,-96),('hips','middle',38,14,2,-70),('hips','middle',-36,-8,4,-104),('forearm','left',4,8,4,80)])]
        +[B('Bead %d'%i,'torso',sd,'shell',[(z,5,5,5),(z+5,5,5,5)],o,0,(3,3)) for i,(sd,o,z) in enumerate([('middle',(36,0),70),('both',(35,11),76),('both',(31,21),84)])]
        +[B('Pouch','hips','left','pouch',[(-34,13,12,6),(-14,14,13,6),(0,8,8,6)],(26,34),10,(5,2)),B('Pouch tie','hips','left','shell',[(-3,9,9,7),(1,9,9,7)],(26,34),10,(0,0))]),
    staff],
    dict(skin=(122,146,158),eyes=(170,255,214,110,20,0,1),lips=(74,92,108),dress=(52,72,84),belt=(96,88,66),linen=(52,72,84),hair=(186,204,196,30,62,20,6)))
# plates: what hangs on one side; a hooked nose and lit eyes
p='fig/sea_hag.toml'; g=tomllib.load(open(p,'rb')); g['poses']='hag'
plates(g,('Weed ','Bead','Pouch')); g['parts']=[q for q in g['parts'] if q[0] not in('Nose',)]+[B('Hook nose','head','middle','skin',[(30,7,18,0),(42,9,17,0),(56,9,9,0)],(20,0),0,(3,2)),B('Hag eyes','head','both','eyes',[(40,9,9,0),(54,8,9,0)],(23,12),0,(2,2))]
out=[]
for a,v in g.items(): out.append(a+' = [\n'+''.join('  '+json.dumps(x)+',\n' for x in v)+']' if a in('materials','parts','worn') else a+' = '+json.dumps(v))
open(p,'w').write('\n'.join(out)+'\n'); r=subprocess.run([P,'draw',p,'out/sea_hag','--replace'],capture_output=True,text=True); print((r.stdout+r.stderr)[-300:])
