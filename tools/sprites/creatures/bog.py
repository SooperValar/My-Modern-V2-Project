"""Maud the Bog Witch and the Bog-men (Cody, Dec 29), for Sprite Studio, with pose sets of their own."""
import sys,tomllib,json,copy,math; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import make
from make import *
from beasts import B
from drowned import torn,own,plates
from forge import fixint
SW=tomllib.loads(open(F+'poses/swordsman.toml').read()); V=SW['values']
def poses(name,add,staff=(),only=('stand','walk'),low=('pick_up',)):
    """the swordsman's moves with these angles added (tenths of a degree); in `only` also those of `staff`"""
    def ch(p,a):
        p=list(p); k=0 if a in low else 1
        for n,v in add.items(): p[V.index(n)]+=round(v*k)
        for n in('left_elbow','right_elbow','left_knee','right_knee'): p[V.index(n)]=max(0,min(1500,p[V.index(n)]))
        if a in only:
            for n,v in dict(staff).items(): p[V.index(n)]+=v
            if 'upright' in dict(add0): p[V.index('weapon')]=1780-p[V.index('right_arm')]-p[V.index('right_elbow')]; p[V.index('weapon_out')]=0
        return p
    out=['name = "%s"'%name,'values = '+json.dumps(V),'turn = '+json.dumps(SW['turn'])]
    for a,v in SW.items():
        if a in('name','values','turn'): continue
        out.append(a+' = '+(json.dumps(ch(v,a)) if not isinstance(v[0],list) else '[\n'+''.join('  '+json.dumps(ch(q,a))+',\n' for q in v)+']'))
    open('fig/poses/%s.toml'%name.lower(),'w').write('\n'.join(out)+'\n')
add0={}
def save(g):
    g['parts']=fixint(g['parts']); g['worn']=fixint(g['worn']); n=g['name'].lower().replace(' ','_'); p='fig/%s.toml'%n; out=[]
    for a,v in g.items(): out.append(a+' = [\n'+''.join('  '+json.dumps(x)+',\n' for x in v)+']' if a in('materials','parts','worn') else a+' = '+json.dumps(v))
    open(p,'w').write('\n'.join(out)+'\n'); r=subprocess.run([P,'draw',p,'out/'+n,'--replace'],capture_output=True,text=True); print((r.stdout+r.stderr)[-300:].strip())
def pl(x): return x[:7]+['plate']+x[7:]
# ---------------------------------------------------------------- the Bog-men: gaunt things of peat and old bones, dripping weed
poses('Bogman',dict(lean=210,nod=-130,right_arm=120,left_arm=190,left_elbow=120,right_knee=150,left_knee=150,right_leg=70,left_leg=70,rise=-8))
def bogman(name,skull=False):
    f=copy.deepcopy(make.base); f['name']=name; f['poses']='bogman'; f['worn']=[]
    f.update(shoulder=62,shoulder_drop=26,neck=14,head=56,thigh=112,shin=118,upper_arm=88,forearm=94,hand=22,hip=20,torso=146,foot=50,weapon=164)
    f['materials']=[['skin',104,80,52,26,66,26,7,30],['wet',66,50,36,24,62,44,10,22],['moss',88,110,46,28,64,6,5,30],['bone',204,194,160,30,66,14,8,8],['eyes',214,255,120,120,20,0,1],['reed',122,136,58,30,62,6,6],['tail',112,66,34,26,60,8,6],['wood',112,86,58,24,62,8,6,26],['ring',176,142,96,28,60,6,6]]
    lo=[('left',30,20,60,-6,6),('right',30,12,64,-14,5),('left',-32,14,80,-10,6),('right',-34,24,84,8,6),('right',-24,34,70,-4,5)]
    f['parts']=[
     B('Waist','torso','middle','wet',[(-8,30,20,24),(16,26,16,20),(40,30,20,24)],(0,0),12,(5,4)),
     B('Chest','torso','middle','skin',[(36,34,22,28),(58,48,28,36),(80,52,26,38),(96,34,18,30),(106,18,12,20)],(0,0),14,(6,8)),
     B('Spine','torso','middle','bone',[(4,5,0,6),(90,6,0,7)],(-30,0),0,(2,2))[:7]+['plate',[4,5,0,6],[90,6,0,7]],
     B('Hips','hips','middle','wet',[(-20,26,20,22),(0,36,22,28),(10,32,20,26)],(0,0),14,(5,4)),
     B('Thigh','thigh','both','skin',[(-4,20,22,24),(40,20,22,22),(90,14,16,15)],(0,1),6,(5,4)),B('Knee','thigh','both','wet',[(92,17,20,16),(108,17,20,16)],(0,0),0,(5,5)),
     B('Calf','shin','both','wet',[(4,14,15,16),(34,15,15,20),(96,12,13,13)],(0,0),6,(4,4)),B('Foot','foot','both','wet',[(-26,16,17,12),(50,20,18,10),(140,14,8,5)],(0,0),8,(4,6)),
     B('Shoulder','upper arm','both','skin',[(-18,14,18,18),(2,24,25,26),(26,19,20,20)],(0,2),4,(7,6)),pl(B('Moss','upper arm','both','moss',[(-18,18,16,22),(-2,25,20,28),(14,20,14,22)],(-2,5),0,(4,4))),
     B('Upper arm','upper arm','both','skin',[(20,15,16,16),(60,15,17,16),(100,12,13,13)],(0,0),4,(4,5)),B('Elbow','upper arm','both','wet',[(94,14,15,15),(108,14,15,15)],(0,0),0,(5,5)),
     B('Forearm','forearm','both','wet',[(4,14,15,15),(40,16,18,17),(96,11,12,12)],(0,0),6,(4,3)),B('Hand','hand','both','wet',[(0,14,18,16),(80,17,19,16)],(0,0),12,(4,4))]
    for n,o in (('a',-9),('b',1),('c',11)): f['parts'].append(B('Claw '+n,'hand','both','wet',[(80,5,5,5),(210,3,3,3)],(4,o),0,(2,2)))
    f['parts']+=[pl(B('Rib %s%d'%(sd[0],i),'torso',sd,'bone',[(z,w,8,0),(z+7,w,8,0)],(fo,o),0,(2,2))) for i,(sd,z,w,o,fo) in enumerate([('right',44,13,14,20),('right',62,17,17,24),('right',80,16,17,21),('left',50,11,18,21),('left',70,15,20,23)])]
    f['parts']+=[B('Weed %d'%i,'torso',s_,'moss',[(z,w-2,w-2,w-2),((a+z)//2,w,w,w),(a,w,w,w)],(fo,o_),0,(1,2)) for i,(s_,fo,o_,a,z,w) in enumerate(lo)]
    f['parts']+=[B('Loin %d'%i,'hips',s_,'moss',[(z,3,3,3),(0,7,6,6)],(fo,o_),0,(1,2)) for i,(s_,fo,o_,z) in enumerate([('left',24,10,-86),('right',24,6,-100),('right',22,24,-66),('left',-26,12,-92),('right',-26,16,-74)])]
    f['parts']+=[B('Drip','forearm','both','moss',[(30,4,4,4),(112,2,2,2)],(-15,6),0,(1,2))]
    if skull:       # a drowned stag's skull for a head, antlers and all
        f['parts']+=[B('Skull','head','middle','bone',[(4,16,26,18),(34,25,27,25),(66,25,22,27),(90,18,12,20)],(4,0),16,(6,8)),B('Muzzle','head','middle','bone',[(-8,12,40,0),(10,15,38,0),(28,14,26,0)],(16,0),24,(4,4)),pl(B('Nose hole','head','middle','wet',[(2,6,8,0),(12,6,8,0)],(52,0),0,(2,2))),
          B('Eye pits','head','both','wet',[(40,11,8,0),(60,11,8,0)],(25,14),0,(3,3)),B('Eyes','head','both','eyes',[(45,6,8,0),(55,6,8,0)],(27,14),0,(2,2))]
        for i,(o1,f1,a,b,w) in enumerate([(18,0,84,104,6),(25,-3,100,122,6),(33,-6,116,140,5),(39,-8,134,162,5),(43,-10,156,186,4),(44,-10,180,206,4),(46,8,128,150,4),(50,16,144,168,3),(31,10,112,134,4),(32,16,130,150,3)]): f['parts'].append(B('Antler %d'%i,'head','both','bone',[(a,w,w,w),(b,w-1,w-1,w-1)],(f1,o1),0,(2,2)))
    else:
        f['parts']+=[B('Head','head','middle','skin',[(-4,20,24,20),(24,28,29,28),(60,30,28,33),(90,22,18,26),(104,10,8,12)],(2,0),8,(6,8)),pl(B('Brow','head','middle','moss',[(72,31,26,33),(90,24,22,28),(106,11,9,14)],(0,0),0,(5,8))),
          B('Eye pits','head','both','wet',[(38,11,8,0),(58,11,8,0)],(26,13),0,(3,3)),B('Eyes','head','both','eyes',[(43,6,8,0),(54,6,8,0)],(28,13),0,(2,2)),pl(B('Jaw','head','middle','wet',[(2,15,10,0),(18,17,10,0)],(23,0),0,(3,3))),pl(B('Teeth','head','middle','bone',[(9,11,8,0),(13,11,8,0)],(29,0),40,(1,1)))]
        f['parts']+=[B('Hang %d'%i,'head',s_,'moss',[(z,3,3,3),(80,6,6,6)],(fo,o_),0,(1,2)) for i,(s_,fo,o_,z) in enumerate([('left',2,29,-34),('right',-4,31,-46),('right',-26,14,-60),('left',-28,10,-40)])]
    for i,(s_,fo,o_,a,z,cat) in enumerate([('left',-26,12,86,156,1),('right',-30,18,84,140,0)]):
        f['parts'].append(B('Reed %d'%i,'torso',s_,'reed',[(a,3,3,3),(z,3,3,3)],(fo,o_),0,(0,2)))
        if cat: f['parts'].append(B('Cattail %d'%i,'torso',s_,'tail',[(z-14,6,6,6),(z+2,6,6,6)],(fo,o_),0,(3,3)))
    # a drowned branch for a club
    f['worn']=[['weapon','Branch',[],[],[B('Branch','weapon','right','wood',[(-22,7,7,7),(40,9,9,9),(80,14,14,14),(106,16,17,17)],(0,-4),6,(3,3)),B('Branch end','weapon','right','ring',[(106,13,14,14),(109,12,13,13)],(0,-4),6,(0,1)),B('Stub','weapon','right','wood',[(70,5,28,0),(77,5,31,0)],(0,-4),0,(3,3)),B('Branch weed','weapon','right','moss',[(56,9,0,16),(84,11,0,19)],(-3,-4),0,(3,3))]]]
    save(f)
if __name__=="__main__": bogman("Bog Man"); bogman('Bog Man antlered',True)
