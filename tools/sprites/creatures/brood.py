"""The Broodmother and her hatchlings (Cody, Dec 29), for Sprite Studio. She is drawn at 1.45 times a lizard's size on
96x96 pictures: the tool's 64x64 picture taken twice, once 20 rows lower, and joined."""
import sys,tomllib,json,copy,math,glob,os; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from make import *
from beasts import B
from forge import fixint
from PIL import Image
LZ=tomllib.loads(open(F+'poses/lizard.toml').read()); V=LZ['values']; LIZ=tomllib.load(open(F+'lizard.toml','rb'))
pl=lambda x:x[:7]+['plate']+x[7:]
def poses(name,add,low=('pick_up',),limit={}):
    def ch(p,a):
        p=list(p); k=0 if a in low else 1
        for n,v in add.items(): p[V.index(n)]+=round(v*(1 if n=='rise' else k))
        for n in('left_elbow','right_elbow','left_knee','right_knee'): p[V.index(n)]=max(0,min(1500,p[V.index(n)]))
        return p
    out=['name = "%s"'%name,'values = '+json.dumps(V),'turn = '+json.dumps(LZ['turn'])]
    for a,v in LZ.items():
        if a in('name','values','turn'): continue
        out.append(a+' = '+json.dumps(ch(v,a) if not isinstance(v[0],list) else [ch(q,a) for q in v]))
    open('fig/poses/%s.toml'%name.lower(),'w').write('\n'.join(out)+'\n')
def save(g,to=None):
    g=copy.deepcopy(g); g['parts']=fixint(g['parts']); g['worn']=fixint(g['worn']); n=to or g['name'].lower().replace(' ','_'); p='fig/%s.toml'%n; out=[]
    for a,v in g.items(): out.append(a+' = [\n'+''.join('  '+json.dumps(x)+',\n' for x in v)+']' if a in('materials','parts','worn') else a+' = '+json.dumps(v))
    open(p,'w').write('\n'.join(out)+'\n'); r=subprocess.run([P,'draw',p,'out/'+n,'--replace'],capture_output=True,text=True); t=(r.stdout+r.stderr).strip()
    if '392' not in t: print(t[-400:])
def size(f,k,wide=1.0):
    """the figure k times as big; wide: its thickness on top of that"""
    f=copy.deepcopy(f)
    for a,v in f.items():
        if isinstance(v,(int,float)) and not isinstance(v,bool): f[a]=round(v*k)
    def part(q):
        j=8 if isinstance(q[7],str) else 7; q[5]=[round(v*k) for v in q[5]]; q[6]=[round(v*k*wide) for v in q[6]]; q[j:]=[[r[0]]+[round(v*k*wide) for v in r[1:]] for r in q[j:]]
    for q in f['parts']: part(q)
    for w in f['worn']:
        for q in w[4]: part(q)
    return f
def tall(f,add,name):
    out='out/'+name; os.makedirs(out,exist_ok=True); [os.unlink(x) for x in glob.glob(out+'/*.png')]
    for t,r in (('lo',40),('hi',-190)): poses(name+t,dict(add,rise=add.get('rise',0)+r)); g=dict(copy.deepcopy(f),poses=(name+t).lower()); save(g,name+'_'+t)
    for p in glob.glob('out/%s_lo/*.png'%name):
        b=os.path.basename(p); lo=Image.open(p).convert('RGBA'); hi=Image.open('out/%s_hi/%s'%(name,b)).convert('RGBA'); im=Image.new('RGBA',(96,96)); im.paste(hi,(16,13)); im.paste(lo.crop((0,41,64,60)),(16,77)); im.save(out+'/'+b)
def lizard(neck=32,thin=.74):
    """the lizard's own body and head, leaner"""
    f=copy.deepcopy(LIZ); f['neck']=neck
    for q in f['parts']:
        j=8 if isinstance(q[7],str) else 7; k=thin if q[0] in('Trunk','Chest','Shoulder blade','Seat') else .86 if q[0]!='Head' else 1
        q[j:]=[[r[0]]+[round(v*k) for v in r[1:]] for r in q[j:]]; q[6]=[round(v*k) for v in q[6]]
    f['worn']=[w for w in f['worn'] if w[0]!='weapon']; return f
def tail(m,rings,bone='hips'):       # a chain of thick pieces going back and down from the hips, nearly to the ground
    return [B('Tail %d'%i,bone,'middle',m,[(z,w,w,w),(z+h,w2,w2,w2)],(fo,0),0,(5,5)) for i,(fo,z,h,w,w2) in enumerate(rings)]
def broodmother():
    f=lizard(66,.70); f['name']='Broodmother'; f['shoulder']=80; f['torso']=150; f['head']=62; f['upper_arm']=86; f['forearm']=96; f['hand']=18
    f['materials']=[['skin',118,26,24,24,62,40,14,22],['belly',206,150,104,28,62,20,8,14],['crest',232,96,36,34,60,20,8,8],['web',164,38,30,34,56,14,8,12],['claw',236,226,196,60,50,20,8],['mouth',56,10,14,30,40,0,1],['eyes',255,206,60,125,20,0,1],['pupil',30,10,10,60,20,0,1],['bronze',190,132,56,26,60,54,13],['garnet',255,40,70,70,40,60,14],['dark',66,14,18,24,60,30,10,20]]
    P_=f['parts']
    # a pale plated belly, heavy with eggs
    P_+=[pl(B('Belly','torso','middle','belly',[(-12,26,34,0),(14,36,48,0),(40,36,46,0),(66,30,40,0),(90,18,30,0)],(4,0),0,(6,8)))]+[pl(B('Scute %d'%i,'torso','middle','dark',[(z,w,d,0),(z+3,w,d,0)],(6,0),0,(0,0))) for i,(z,w,d) in enumerate(((4,30,43),(22,35,48),(40,34,47),(58,30,42),(76,24,36)))]
    P_+=[pl(B('Throat','neck','middle','belly',[(0,18,34,0),(70,16,32,0),(140,16,26,0)],(2,0),0,(4,4)))]
    # spines down the neck and back, and a frill that stands up behind the head
    P_+=[B('Spine %d'%i,b,'middle','crest',[(z,6,0,w),(z+h,2,0,w+10)],(fo,0),0,(1,2)) for i,(b,z,h,w,fo) in enumerate((('torso',20,18,20,-28),('torso',44,18,24,-32),('torso',68,18,26,-32),('torso',90,16,24,-28),('neck',20,40,22,-24),('neck',80,40,20,-26)))]
    for i,(ou,fo,a,z,w) in enumerate(((44,-20,20,-22,8),(62,-24,26,10,8),(70,-28,40,52,8),(64,-30,52,96,8),(48,-30,62,128,8))): P_+=[B('Frill rib %d%d'%(i,k),'head','both','crest',sorted([(a+(z-a)*k/3,6-k,6-k,6-k),(a+(z-a)*(k+1)/3+(6 if z>a else -6),5-k,5-k,5-k)]),(fo,24+(ou+14-24)*(k+.5)/3),0,(2,2)) for k in range(3)]
    P_+=[B('Frill in','head','both','web',[(-16,22,4,5),(24,34,4,5),(70,34,4,5),(108,18,4,5),(120,6,3,4)],(-24,30),0,(4,4)),B('Frill out','head','both','web',[(-4,16,4,5),(36,24,4,5),(76,22,4,5),(100,10,3,4)],(-27,56),0,(4,4))]
    import math
    N=15; pts=[(-34-104*(t/N)**.85,-2-128*math.sin(t/N*1.5)**1.15) for t in range(N+1)]
    P_+=[B('Tail %d'%t,'hips','middle','skin',[(pts[t+1][1]-3,)+(max(4,round(31*(1-(t+1)/N)**.8)+3),)*3,(pts[t][1]+3,)+(max(4,round(31*(1-t/N)**.8)+3),)*3],((pts[t][0]+pts[t+1][0])/2,0),0,(4,4)) for t in range(N)]
    P_+=[B('Tail spine %d'%t,'hips','middle','crest',[(pts[t][1]-4,4,0,round(26*(1-t/N))+14),(pts[t][1]+10,2,0,round(26*(1-t/N))+20)],(pts[t][0],0),0,(1,1)) for t in range(1,12,2)]
    for w in f['worn']:
        for q in w[4]:
            if q[0] in('Brow','Ridge','Crest'): q[3]='crest'
            if q[0]=='Fang': q[-3:]=[[10,7,7,7],[52,6,6,6],[78,3,3,3]]
            if q[0].startswith('Toe claw'): q[-3:]=[[88,8,8,7],[124,6,6,5],[150,3,3,2]]
            if q[0]=='Heel claw': q[-3:]=[[-110,4,4,4],[-70,6,6,6],[-20,7,7,7]]
            if q[0].startswith('Finger claw') or q[0].startswith('Fist claw'): q[-3:]=[[r_[0]]+[max(3,v-1) for v in r_[1:]] for r_ in q[-3:]]; q[-1][0]=max(q[-2][0]+8,round(q[-1][0]*.82))
    # the crown of bronze and garnets
    f['worn'].append(['hat','Crown',[],[],[B('Band','head','middle','bronze',[(84,44,38,44),(100,46,40,46)],(-4,0),14,(1,1))]+[B('Point %d'%i,'head',s,'bronze',[(98,10,9,9),(146,3,3,3)],o,10,(1,1)) for i,(s,o) in enumerate((('middle',(32,0)),('both',(20,30)),('both',(-10,40)),('both',(-36,22)),('middle',(-46,0))))]
        +[pl(B('Garnet %d'%i,'head',s,'garnet',[(88,8,9,0),(98,8,9,0)],o,0,(4,4))) for i,(s,o) in enumerate((('middle',(34,0)),('both',(24,28))))]])
    tall(size(f,1.32),dict(lean=90,nod=-60,right_arm=130,left_arm=150,right_elbow=60,left_elbow=160,right_arm_out=70,left_arm_out=80,left_arm_turn=60,rise=36),'broodmother')
def hatchling():
    f=lizard(26,.66); f['name']='Lizard Hatchling'; f['poses']='hatchling'; f['torso']=112; f['shoulder']=62; f['head']=82; f['thigh']=78; f['shin']=70; f['hip']=38
    f['materials']=[['skin',158,184,84,32,62,30,10,10],['belly',236,230,192,34,60,36,12,8],['crest',214,112,60,32,60,16,8],['claw',250,246,226,60,50,20,8],['mouth',140,50,54,40,40,20,8],['eyes',255,150,30,125,20,0,1],['pupil',20,16,10,60,20,0,1],['shell',232,222,192,38,62,12,8,8],['slime',220,240,190,40,50,70,16]]
    P_=f['parts']
    P_+=[pl(B('Belly','torso','middle','belly',[(-12,28,32,0),(20,36,46,0),(50,34,42,0),(84,20,30,0)],(4,0),0,(6,8)))]
    P_+=[B('Back fin %d'%i,'torso','middle','crest',[(z,4,0,16),(z+16,2,0,20)],(-28,0),0,(1,1)) for i,z in enumerate((24,50,76))]
    P_+=tail('skin',[(-40,-14,24,24,26),(-60,-54,44,16,22),(-74,-98,46,9,15),(-92,-116,22,5,9)])
    # still wearing a piece of the egg
    f['worn'].append(['hat','Shell',[],[],[B('Shell','head','middle','shell',[(80,50,30,46),(100,46,30,42),(122,28,20,26)],(-12,0),0,(0,8))]+[B('Shell edge %d'%i,'head',s,'shell',[(62,3,4,4),(84,12,6,6)],o,20,(1,0)) for i,(s,o) in enumerate((('both',(4,40)),('both',(-26,44)),('middle',(-54,0)),('middle',(14,0))))]])
    f['worn']=[w for w in f['worn'] if w[0]!='feet']
    for w in f['worn']:
        for q in w[4]:
            if q[0]=='Fang': q[-3:]=[[40,6,6,6],[66,5,5,5],[84,2,2,2]]
            if 'claw' in q[0]: q[-1][0]=max(q[-2][0]+8,round(q[-1][0]*.7))
            if q[0]=='Eyes': q[-2:]=[[52,13,13,13],[76,13,13,13]]
            if q[0]=='Pupil': q[-2:]=[[56,5,14,14],[72,5,14,14]]; q[6]=[40,38]
    g=size(f,.82,.92); save(g)
if __name__=='__main__':
    poses('Hatchling',dict(lean=60,nod=-40,right_arm=220,left_arm=240,right_arm_out=60,left_arm_out=60,right_elbow=120,left_elbow=200)); hatchling(); broodmother()
