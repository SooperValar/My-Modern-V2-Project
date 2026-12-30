"""The Old Quarry's golems (Cody, Dec 29: "lets see what you come up with, but otherwise i like them as they are"): lean figures
stacked from rough slabs of sandstone, half finished, iron wedges still in them, at work with the quarry's tools."""
import sys,glob,os,math,random; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import bog
from bog import *
from water import noise
from PIL import Image
bog.poses('Quarry',dict(lean=70,nod=-20,right_arm=60,right_elbow=170,right_arm_out=110,left_arm=60,left_elbow=200,left_arm_out=130,right_knee=60,left_knee=60,right_leg=30,left_leg=30))
bog.poses('Quarrytwo',dict(lean=100,nod=-60,right_arm=240,right_elbow=420,right_arm_out=60,left_arm=60,left_elbow=160,left_arm_out=150,right_knee=60,left_knee=60,right_leg=30,left_leg=30))
def mats(k=1.0,cold=0):
    c=lambda r,g,b:[round(r*k),round(g*k),round(b*k+cold)]
    return [['s1',*c(204,162,108),26,62,10,6,44],['s2',*c(168,130,86),26,62,10,6,44],['s3',*c(232,198,144),26,62,10,6,40],['s4',*c(124,97,68),24,60,8,6,44],['gap',46,34,26,22,50,4,6,30],['iron',74,74,82,26,64,40,12,18],['wood',104,74,44,28,60,12,8,26],['moss',104,128,58,26,60,6,6,40],['eyes',255,196,96,118,20,0,1],['rope',150,122,78,28,60,6,6,30]]
def golem(name,seed,kind,k=1.0,prime=False):
    r=random.Random(seed); f=copy.deepcopy(make.base); f['name']=name; f['worn']=[]; f['materials']=mats(k); f['poses']='quarrytwo' if kind=='sledge' else 'quarry'; f['weapon']=170
    f.update(torso=142,thigh=100,shin=112,upper_arm=88,forearm=96,hand=30,shoulder=66,neck=8,head=48,hip=28); p=[]
    def stack(n,bone,side,z0,z1,cnt,w,d,off=(0,0),j=5,b=(3,4),sq=34):
        """slabs one on the other, each cut and set a little differently, dark joints between them"""
        sides=('left','right') if side=='both' else (side,)
        for sd in sides:
            zs=[z0+(z1-z0)*i/cnt for i in range(cnt+1)]; zs=[zs[0]]+[z+r.randint(-3,3) for z in zs[1:-1]]+[zs[-1]]
            W=w if callable(w) else (lambda t,w=w:w); D=d if callable(d) else (lambda t,d=d:d)
            p.append(B(n+' core '+sd[0],bone,sd,'gap',[(z0,W(0)*.62,D(0)*.62,D(0)*.62),(z1,W(1)*.62,D(1)*.62,D(1)*.62)],off,sq,(1,1)))
            for i in range(cnt):
                t=(i+.5)/cnt; ww=W(t)*r.uniform(.88,1.14); dd=D(t)*r.uniform(.9,1.12); a,c=zs[i]+2,zs[i+1]-2; e=r.uniform(.84,1); g=r.uniform(.84,1)
                p.append(B('%s %d%s'%(n,i,sd[0]),bone,sd,r.choice(('s1','s1','s2','s2','s3','s4')),[(a,ww*e,dd*e,dd*e),((a+c)/2,ww,dd,dd),(c,ww*g,dd*g,dd*g)],(off[0]+r.randint(-j,j),off[1]+r.randint(-j,j)),sq,b))
    stack('Hip','hips','middle',-26,8,2,33,27,j=3)
    stack('Trunk','torso','middle',-2,48,3,lambda t:28+t*8,lambda t:22+t*6,j=4)
    stack('Chest','torso','middle',48,96,2,lambda t:50-t*8,lambda t:35-t*5,j=3,b=(4,6))
    stack('Thigh','thigh','both',-6,98,3,lambda t:23-t*5,lambda t:24-t*5); stack('Shin','shin','both',2,108,3,lambda t:18+t*4,lambda t:18+t*4)
    p.append(B('Foot','foot','both','s2',[(-6,17,18,14),(40,18,16,14),(84,14,11,12)],(0,0),36,(3,4)))
    stack('Upper arm','upper arm','both',-4,84,3,lambda t:19-t*3,lambda t:20-t*3,j=3); stack('Forearm','forearm','both',2,92,3,lambda t:17+t*5,lambda t:18+t*5,j=3)
    p.append(B('Fist','hand','both','s1',[(-4,19,20,20),(40,22,23,22),(78,17,18,18)],(0,0),40,(3,4)))
    # shoulders of uncut rock, one much bigger than the other
    big,small=('left','right')
    p+=[B('Boulder','upper arm',big,'s2',[(-46,16,18,18),(-24,36,38,36),(4,40,40,40),(30,28,30,30)],(-3,10),22,(6,3)),B('Boulder top','upper arm',big,'s4',[(-62,8,10,10),(-44,22,24,22),(-26,24,26,24)],(-8,2),24,(4,3)),B('Shoulder','upper arm',small,'s3',[(-26,15,16,16),(-8,27,28,28),(16,25,26,26)],(0,5),34,(4,3))]
    # the head: a block whose face was only begun: brow, nose, two deep eyes with a dull light
    p+=[B('Neck','neck','middle','gap',[(-60,16,18,18),(140,16,18,18)],(0,0),20,(1,1)),B('Head','head','middle','s1',[(-6,23,26,22),(14,28,30,28),(56,29,30,30),(84,23,24,26)],(0,0),38,(3,4)),B('Head top','head','middle','s4',[(80,20,18,22),(98,13,9,16)],(-4,5),36,(4,4)),pl(B('Brow','head','middle','s3',[(56,25,35,0),(68,27,35,0)],(0,0),30,(1,1))),pl(B('Nose','head','middle','s3',[(22,6,38,0),(58,5,36,0)],(0,0),20,(1,1))),
        pl(B('Eye hole','head','both','gap',[(38,9,33,0),(56,9,33,0)],(0,15),10,(2,2))),B('Eyes','head','both','eyes',[(42,6,6,0),(53,6,6,0)],(28,14),0,(1,1)),pl(B('Mouth','head','middle','gap',[(6,14,31,0),(12,14,31,0)],(0,0),10,(1,1)))]
    # the quarrymen's iron wedges, never pulled out; moss where the rain sits
    for i,(fo,ou,z) in enumerate(((-26,-20,70),(-24,14,84),(20,-26,84))): p.append(B('Wedge %d'%i,'torso','middle','iron',[(z,5,7,7),(z+30,6,8,8),(z+34,9,10,10),(z+38,9,10,10)],(fo,ou),30,(1,1)))
    p+=[B('Moss a','upper arm',big,'moss',[(-60,10,12,12),(-50,20,24,22),(-40,18,22,20)],(-8,2),10,(2,2)),pl(B('Moss b','torso','middle','moss',[(78,12,0,34),(98,16,0,28)],(-3,-14),10,(3,3)))]
    if kind=='sledge': tool=[B('Handle','weapon','right','wood',[(-40,6,6,6),(112,6,6,6)],(0,-4),0,(1,1)),B('Block','weapon','right','s3',[(92,17,34,34),(128,17,34,34)],(0,-4),40,(2,3)),B('Binding','weapon','right','rope',[(100,19,12,12),(120,19,12,12)],(0,-4),40,(1,1))]
    else: tool=[B('Handle','weapon','right','wood',[(-40,6,6,6),(116,6,6,6)],(0,-4),0,(1,1)),B('Eye','weapon','right','iron',[(98,8,12,12),(116,8,12,12)],(0,-4),30,(1,1)),B('Pick a','weapon','right','iron',[(100,5,34,34),(112,5,36,36)],(0,-4),20,(1,1)),B('Pick b','weapon','right','iron',[(90,4,50,50),(102,4,48,48)],(0,-4),20,(1,1))]
    if kind!='bare': f['worn']=[['weapon','Tool',[],[],tool]]
    if prime:       # the first one ever cut: rock on both shoulders, a broken crest of stone, the foreman's brass seal on a rope
        f['materials']+=[['brass',214,160,60,30,70,44,10,8]]
        p[:]=[q for q in p if q[0]!='Shoulder']
        p+=[B('Boulder two','upper arm','right','s1',[(-48,16,18,18),(-26,34,36,34),(2,38,38,38),(28,27,28,28)],(-3,10),24,(6,3)),B('Hump','torso','middle','s2',[(60,24,0,40),(92,34,0,46),(116,22,0,30)],(-16,0),26,(4,6)),B('Hump top','torso','middle','s4',[(108,16,0,24),(128,8,0,12)],(-20,6),20,(3,3))]
        p+=[B('Crag %d'%i,'torso','middle',m,[(a,15,17,17),(z-14,11,12,12),(z,5,7,7)],(fo,ou),20,(3,3)) for i,(m,a,z,fo,ou) in enumerate((('s2',90,136,-24,-36),('s4',90,124,-28,34),('s3',98,140,-32,8)))]
        p+=[pl(B('Rope','torso','both','rope',[(66,4,40,0),(96,4,30,0)],(2,10),0,(1,1))),B('Seal','torso','middle','brass',[(44,9,42,0),(50,13,43,0),(62,13,43,0),(68,9,42,0)],(3,0),20,(1,1)),pl(B('Seal mark','torso','middle','gap',[(53,5,46,0),(59,5,46,0)],(3,0),0,(1,1)))]
        f['parts']=p; return f
    f['parts']=p; save(f); return f
def prime():
    import brood; from brood import size
    f=size(golem('Prime Golem',21,'bare',1.0,True),1.32); brood.LZ=bog.SW; brood.V=bog.V
    brood.tall(f,dict(lean=90,nod=-60,right_arm=90,right_elbow=230,right_arm_out=150,left_arm=70,left_elbow=250,left_arm_out=170,right_knee=60,left_knee=60,right_leg=30,left_leg=30,rise=30),'prime_golem')
    import attacks
    for h in('lo','hi'): attacks.redraw('prime_golem_'+h,'colossus')
    for q in glob.glob('out/prime_golem_lo/*.png'):
        b=os.path.basename(q); lo=Image.open(q).convert('RGBA'); hi=Image.open('out/prime_golem_hi/'+b).convert('RGBA'); im=Image.new('RGBA',(96,96)); im.paste(hi,(16,13)); im.paste(lo.crop((0,41,64,60)),(16,77)); im.save('out/prime_golem/'+b)
if __name__=='__main__':
    golem('Quarry Golem pick',4,'pick'); golem('Quarry Golem sledge',12,'sledge',.94); prime()
