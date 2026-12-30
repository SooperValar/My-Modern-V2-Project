"""Maud the Bog Witch (Cody, Dec 29), third design: tall, thin and ragged, like her Bog-men. A: bare-headed; B: hooded, a heron's skull."""
import sys,random; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from bog import *
poses('Maud',dict(lean=70,nod=-20,left_arm=30,left_elbow=1080,left_arm_out=150,right_arm_out=40))
make.base=tomllib.load(open(F+'female_sorcerer.toml','rb')); make.base.update(torso=148,thigh=112,shin=130,upper_arm=78,forearm=84,hand=24,shoulder=46,neck=12,head=50)
M=[['reeds',98,102,56,26,62,16,8,34],['reedd',58,64,36,24,60,18,8,30],['reedl',160,146,88,28,62,10,6,26],['hair',74,68,58,24,62,22,8,30],['hairl',112,104,88,26,62,16,8,24],['bone',226,220,196,38,62,14,8,6],['straw',186,152,82,30,62,8,6,18],['rag',70,54,48,26,62,6,5,30],['cord',112,92,60,26,62,8,6,14]]
def st(name,bone,side,mat,fo,ou,a,z,w): return B(name,bone,side,mat,sorted([(a,w,w,w),((a+z)//2,w,w,w),(z,2,2,2)]),(fo,ou),0,(1,2))
def maud(name,hood):
    f=copy.deepcopy(make.base); f['name']=name; f['poses']='maud'; r=random.Random(7); R=[]
    # reed after reed, hung in three layers round the shoulders, and long ones down to the ankles
    for k,(a,z,n,fr,bk,wd) in enumerate(((96,34,7,25,32,40),(70,2,7,30,36,43))):
        for i in range(n):
            t=(i+.5)/n*3.14159; import math; fo=round((fr if math.cos(t)>0 else bk)*math.cos(t)); ou=round(wd*math.sin(t))
            for sd in('left','right'): R.append(st('Reed %d%d%s'%(k,i,sd[0]),'torso',sd,r.choice(['reeds','reedd','reedl','reeds']),fo+r.randint(-3,3),ou+r.randint(-3,3),a-r.randint(0,8),z-r.randint(0,24),r.choice((5,6,6,7))))
    for i in range(9):
        t=(i+1.6)/10*3.14159; fo=round((32 if math.cos(t)>0 else 40)*math.cos(t)); ou=round(41*math.sin(t))
        for sd in('left','right'): R.append(st('Long %d%s'%(i,sd[0]),'hips',sd,r.choice(['reeds','reedd','reedl','reedd']),fo+r.randint(-3,3),ou+r.randint(-3,3),16,-r.randint(104,168 if fo>0 else 142),r.choice((5,6,7))))
    for i,(sd,fo,ou,a,z) in enumerate([('left',-10,46,84,118),('right',-16,44,82,112),('left',-26,34,86,126),('right',-24,38,84,122),('left',4,50,78,104),('right',6,49,80,108),('right',-30,16,90,124)]): R.append(B('Reed s%d'%i,'torso',sd,('reedl','reeds')[i%2],[(a,5,5,5),(z,2,2,2)],(fo,ou),0,(1,1)))
    for i,(sd,fo,ou,z) in enumerate([('left',10,52,-168),('right',4,54,-150),('left',-20,50,-140),('right',-24,49,-146),('left',-44,24,-138),('right',-46,18,-130),('left',30,36,-140),('right',34,30,-162)]): R.append(B('Long s%d'%i,'hips',sd,('reedl','reeds','reedd')[i%3],[(z,2,2,2),(z+60,6,6,6),(-40,5,5,5)],(fo,ou),0,(1,1)))
    for i in range(4):
        for sd in('left','right'): R.append(st('Arm %d%s'%(i,sd[0]),'upper arm',sd,r.choice(['reeds','reedd','reedl']),(-14,-4,10,16)[i],(6,14,12,2)[i],-10,r.randint(74,120),6))
    H=[B('Hair cap','head','middle','hair',[(30,24,-4,28),(56,27,12,31),(80,25,20,28),(100,13,12,18)],(-2,0),0,(4,6))]
    for i,(sd,fo,ou,z,w,m) in enumerate([('left',12,21,-90,5,'hair'),('right',14,20,-70,5,'hairl'),('left',2,26,-130,6,'hairl'),('right',0,26,-150,6,'hair'),('left',-12,24,-170,6,'hair'),('right',-14,24,-140,6,'hairl'),('left',-26,8,-190,7,'hair'),('right',-26,9,-170,7,'hairl'),('left',-20,18,-150,6,'hairl'),('right',-20,18,-185,6,'hair')]): H.append(st('Lock %d'%i,'head',sd,m,fo,ou,72,z,w))
    for n,sd,fo,ou,a in(('a','right',12,33,-14),('b','left',8,34,10),('c','right',-30,12,-60)): H+=[pl(B('Spine '+n,'head',sd,'bone',[(a,4,5,5),(a+96,4,5,5)],(fo,ou),0,(1,1)))]+[pl(B('Bone %s%d'%(n,j),'head',sd,'bone',[(a+q,w,5,5),(a+q+8,w,5,5)],(fo,ou),0,(0,0))) for j,(q,w) in enumerate(((10,10),(36,12),(62,10),(88,12)))]
    extra=[]
    if hood:
        extra=[B('Hood','head','middle','reedd',[(-20,34,8,34),(20,36,14,38),(60,35,26,38),(90,27,28,33),(112,12,14,22)],(-6,0),0,(4,5)),B('Cowl','torso','middle','reeds',[(72,50,30,36),(88,44,28,34),(104,28,20,26)],(0,0),4,(4,6)),
          B('Bird skull','head','middle','bone',[(62,15,24,16),(82,22,27,22),(102,17,20,18)],(20,0),10,(4,6)),*[B('Beak %d'%i,'head','middle','bone',[(b,w,w,w),(b+9,w,w,w)],(fo,0),0,(2,2)) for i,(fo,b,w) in enumerate(((42,68,11),(54,63,9),(65,57,8),(75,50,6),(84,42,5),(91,34,4)))],B('Bird eye','head','both','rag',[(78,8,7,0),(90,8,7,0)],(36,17),0,(2,2))]
    sick=dict(materials=[],worn=[['weapon','Sickle',[],[],[B('Haft','weapon','right','cord',[(-22,6,6,6),(44,6,6,6)],(0,-4),0,(3,3))]+[B('Hook %d'%i,'weapon','right','bone',[(a,3,w,w),(a+13,3,w,w)],(fo,-4),30,(1,1)) for i,(fo,a,w) in enumerate(((4,42,9),(11,52,9),(20,62,9),(30,70,8),(40,74,7),(50,72,6),(58,66,4)))]]],weapon=150)
    doll=[pl(B('Doll body','hips','left','straw',[(-52,8,8,6),(-30,7,8,6),(-14,8,8,6)],(40,20),0,(2,2))),pl(B('Doll head','hips','left','straw',[(-6,8,9,6),(4,8,9,6)],(38,20),0,(4,4))),pl(B('Doll arms','hips','left','straw',[(-26,16,7,4),(-20,16,7,4)],(42,20),0,(1,1)))]
    fig(name,[own('over','Under rags',M,[B('Shift','hips','middle','rag',[(-190,34,30,34),(-100,36,29,34),(-30,36,26,32),(8,32,22,28)],(0,0),8,(1,1))[:7]+['closed',[-164,33,27,30],[-100,32,26,30],[-30,33,24,29],[8,30,21,26]]],40),
        own('back','Reeds',[],[B('Under cape','torso','middle','reedd',[(10,38,24,31),(60,42,26,33),(86,42,24,32),(102,22,16,22)],(0,0),6,(2,4))]+R),own('hair','Long hair',[],H if not hood else H[1:7]),own('hat','Hood',[],extra) if hood else own('beard','Cord',[],[pl(B('Cord','torso','middle','cord',[(90,16,26,0),(94,16,26,0)],(0,0),0,(1,1)))]),own('tail','Doll',[],doll),sick],
        dict(skin=(172,174,138),eyes=(232,214,96,110,20,0,1),lips=(92,72,64),linen=(70,54,48)),shape=[["Arm width",82]])
    p='fig/%s.toml'%name.lower().replace(' ','_'); g=tomllib.load(open(p,'rb')); g['poses']='maud'
    for w in g['worn']:
        for x in w[4]:
            if x[0].split()[0] in('Reed','Long','Arm','Lock') and not isinstance(x[7],str): x.insert(7,'plate')
    g['parts']=[q for q in g['parts'] if q[0]!='Nose']+[pl(B('Long nose','head','middle','skin',[(26,6,20,0),(40,8,18,0),(56,8,9,0)],(19,0),0,(3,2))),B('Eyes m','head','both','eyes',[(46,6,7,0),(57,5,7,0)],(21,12),0,(2,2)),*[B('Finger '+n,'hand','both','skin',[(80,4,4,4),(190,2,2,2)],(4,o),0,(1,2)) for n,o in(('a',-8),('b',0),('c',8))]]
    for q in g['materials']:
        if q[0] in('skin','linen'): q[4:]=[28,64,10,8,18]
    save(g)
if __name__=="__main__": maud("Maud B",True)
