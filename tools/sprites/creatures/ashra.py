"""Ashra the Cinder Witch (Cody, Dec 29): tall, burnt and veiled; Sprite Studio draws her, then her skin is set smouldering,
ash drifts from her veil and embers rise from her hem. Eight pictures for standing still in each direction."""
import sys,glob,os,math,random; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from bog import *
from water import noise
from maud import st
from PIL import Image
poses('Ashra',dict(lean=10,nod=10,left_arm=60,left_elbow=880,left_arm_out=170,right_arm=-20,right_elbow=150,right_arm_out=70))
make.base=tomllib.load(open(F+'female_sorcerer.toml','rb')); make.base.update(torso=146,thigh=114,shin=132,upper_arm=78,forearm=84,hand=24,shoulder=46,neck=20,head=50)
M=[['soot',62,54,56,26,64,18,8,28],['sootl',108,96,94,28,62,12,8,24],['soot2',40,34,38,24,62,26,10,20],['veil',118,112,136,32,62,8,6,18],['fire',255,120,24,108,20,0,1],['hot',255,200,70,120,20,0,1],['char',34,28,28,22,60,30,8,30]]
def ashra():
    f=copy.deepcopy(make.base); f['name']='Ashra'; f['poses']='ashra'; r=random.Random(11); R=[]
    # a long black dress in burnt strips; some of the ends still glow
    for i in range(12):
        t=(i+.5)/12*math.pi; fo=round((30 if math.cos(t)>0 else 40)*math.cos(t)); ou=round(38*math.sin(t))
        for sd in('left','right'):
            z=-r.randint(150,196 if fo>0 else 172); m=r.choice(['soot','soot2','sootl','soot']); o=(fo+r.randint(-2,3),ou+r.randint(-2,4)); w=r.choice((6,7,8))
            k=1.32; o2=(round(o[0]*k),round(o[1]*k)); mid=round(z*.5); R.append(B('Strip %d%s'%(i,sd[0]),'hips',sd,m,[(mid-4,w,w,w),(8,w-1,w-1,w-1)],o,0,(1,2))); R.append(B('Strip %dx%s'%(i,sd[0]),'hips',sd,m,[(z,2,2,2),(z+46,w-1,w-1,w-1),(mid+4,w,w,w)],o2,0,(1,2)))
            if r.random()<.72: R.append(B('Glow %d%s'%(i,sd[0]),'hips',sd,'fire',[(z-4,2,3,3),(z+18,4,5,5)],o2,0,(1,1)))
    for i in range(6):
        for sd in('left','right'):
            t=(i+.5)/6*math.pi; R.append(st('Bodice %d%s'%(i,sd[0]),'torso',sd,r.choice(['soot','soot2','sootl']),round((22 if math.cos(t)>0 else 27)*math.cos(t)),round(35*math.sin(t)),78-r.randint(0,6),r.randint(-6,16),6))
    for i in range(3):
        for sd in('left','right'): R.append(st('Sleeve %d%s'%(i,sd[0]),'upper arm',sd,('soot','sootl','soot2')[i],(-10,2,8)[i],(8,13,6)[i],-10,r.randint(60,96),6))
    # the veil: over the hair, down the back, its ends going to ash
    V_=[B('Veil top','head','middle','veil',[(24,26,0,31),(52,31,12,34),(80,29,22,31),(104,15,13,20)],(-3,0),0,(3,7)),B('Veil fall','torso','middle','veil',[(16,24,0,22),(50,34,0,26),(84,34,0,26),(112,26,0,24)],(-26,0),0,(8,4))]
    for i,(b,sd,fo,ou,a,z,w) in enumerate([('torso','left',-44,10,60,-40,8),('torso','right',-44,12,60,-56,8),('torso','left',-40,28,70,-24,8),('torso','right',-40,30,70,-34,8),('hips','left',-50,16,40,-60,7),('hips','right',-52,8,40,-86,7),('head','left',4,30,64,-60,6),('head','right',4,30,64,-76,6),('head','left',-12,32,60,-96,7),('head','right',-12,32,60,-84,7)]): V_.append(st('Veil %d'%i,b,sd,'veil',fo,ou,a,z,w))
    H=[B('Circlet','head','middle','char',[(72,28,29,31),(80,28,29,31)],(-1,0),0,(0,0))]+[B('Spike %d'%i,'head',s,'char',[(76,4,4,4),(t,1,1,1)],o,0,(1,1)) for i,(s,o,t) in enumerate((('middle',(27,0),132),('both',(20,16),124),('both',(4,27),118)))]+[pl(B('Cinder','head','middle','hot',[(72,5,8,0),(84,5,8,0)],(24,0),0,(3,3)))]
    wand=[['weapon','Burnt branch',[],[],[B('Branch','weapon','right','char',[(-26,6,6,6),(50,6,6,6),(92,8,8,8)],(0,-4),0,(3,2)),B('Coal','weapon','right','fire',[(84,10,10,10),(104,8,8,8)],(0,-4),0,(4,6)),B('Coal heart','weapon','right','hot',[(94,6,6,6),(108,4,4,4)],(3,-4),0,(3,4)),B('Twig','weapon','right','char',[(66,4,18,0),(74,4,20,0)],(0,-4),0,(1,1))]]]
    flame=[B('Palm fire','hand','left','fire',[(70,12,12,12),(150,15,15,15),(240,10,10,10),(330,3,3,3)],(8,0),0,(6,2)),B('Palm heart','hand','left','hot',[(80,7,7,7),(160,9,9,9),(230,4,4,4)],(12,0),0,(4,3))]
    fig('Ashra',[own('over','Shift',M,[B('Shift','hips','middle','soot2',[(-132,24,20,25),(-60,27,21,26),(8,29,20,25)],(0,0),8,(1,1))[:7]+['closed',[-132,24,20,25],[-60,27,21,26],[8,29,20,25]],
          B('Corset','torso','middle','soot',[(-6,30,21,25),(20,27,18,21),(48,31,21,22),(66,38,24,25),(80,38,20,24)],(2,0),12,(2,2))],45),own('back','Strips',[],R+V_),own('hat','Circlet',[],H),own('tail','Fire',[],flame),dict(materials=[],worn=wand,weapon=150)],
        dict(skin=(226,92,30),eyes=(255,246,190,125,20,0,1),lips=(120,30,16),linen=(40,34,36),hair=(60,54,60)),shape=[['Arm width',84]])
    g=tomllib.load(open('fig/ashra.toml','rb')); g['poses']='ashra'
    for w in g['worn']:
        for x in w[4]:
            if x[0].split()[0] in('Strip','Glow','Bodice','Sleeve') and not isinstance(x[7],str): x.insert(7,'plate')
    for q in g['materials']:
        if q[0]=='skin': q[4:]=[58,52,6,6,10]
    g['parts']=[q for q in g['parts']]+[B('Eyes a','head','both','eyes',[(46,7,7,0),(57,6,7,0)],(21,12),0,(2,2)),*[B('Finger '+n,'hand','both','skin',[(80,4,4,4),(180,2,2,2)],(4,o),0,(1,2)) for n,o in(('a',-8),('b',0),('c',8))]]
    save(g)
def smoulder(src,dst):
    os.makedirs(dst,exist_ok=True); [os.unlink(f) for f in glob.glob(dst+'/*.png')]
    for f in sorted(glob.glob(src+'/*.png')):
        n=int(os.path.basename(f)[:-4]); im=Image.open(f).convert('RGBA'); w,h=im.size; sp=im.load(); bb=im.getbbox()
        kind={}
        for y in range(h):
            for x in range(w):
                r,g,b,a=sp[x,y]
                if a: kind[x,y]='fire' if r>150 and r>b*2.2 and g>r*.36 else 'skin' if r>70 and r>g*1.5 and r>b*1.7 else 'veil' if b>r*1.06 and b>58 else 'dark'
        veil=[p for p,k in kind.items() if k=='veil']; vx=sum(p[0] for p in veil)/len(veil) if veil else 32
        for ph in (range(8) if n<64 else (n%8,)):
            t=2*math.pi*ph/8; o=Image.new('RGBA',(w,h),(0,0,0,0)); dp=o.load(); low=max([p[1] for p in veil] or [40])
            for (x,y),k in kind.items():
                r,g,b,a=sp[x,y]
                if k=='skin':       # charred skin with the fire showing through the cracks, breathing slowly
                    v=math.sin(x*1.9+math.sin(y*.9)*1.7)+math.sin(y*1.35-x*.8); heat=.5+.5*math.sin(t+y*.3)
                    if v<-.75: c=(r*.34,g*.34,b*.5)
                    elif v>1.0: c=(255,150+70*heat,50+60*heat)
                    else: c=(r*(.86+.22*heat),g*(.80+.34*heat),b)
                    dp[x,y]=tuple(min(255,round(q)) for q in c)+(255,)
                elif k=='fire':
                    fl=math.sin(t*2+y*1.3+x*2.1)*.5+.5; dp[x,y]=(255,min(255,round(g*(.8+.5*fl))),min(255,round(b*(.6+.9*fl))),255 if fl>.12 or y%2 else 170)
                elif k=='veil':     # thin cloth; its lower end crumbles
                    d=(low-y)/12; gone=d<1 and noise(x,y)>.25+d*.75
                    if gone: continue
                    dp[x,y]=(r,g,b,200 if d>1.4 else 165)
                else: dp[x,y]=(r,g,b,a)
            # flakes of ash falling away from the veil, embers climbing from the hem: loops of eight pictures
            for i in range(12):
                a1,b1,c1=noise(i+5,i*3+2),noise(i*7+1,i+4),noise(i*2+9,i*5+3); p=(ph+round(a1*8))%8
                x=round(vx+(b1-.5)*26+math.sin(t+i)*1.4); y=round(bb[1]+14+c1*26+p*1.6)
                if 0<=x<w and 0<=y<h-1 and (x,y) not in kind: q=round(118+60*b1); dp[x,y]=(q,q-4,q,round(210*math.sin(math.pi*(p+.5)/8)))
            for i in range(9):
                a1,b1,c1=noise(i+31,i*3+17),noise(i*7+13,i+29),noise(i*2+41,i*5+23); p=(ph+round(a1*8))%8
                x=round((bb[0]+bb[2])/2+(b1-.5)*34+math.sin(t+i*2)*1.6); y=round(bb[3]-4-c1*30-p*2.0)
                if 0<=x<w and 0<=y<h: dp[x,y]=(255,(214,150,96)[min(2,p//3)],(90,40,20)[min(2,p//3)],round(255*(1-p/9)))
            o.save('%s/%03d.png'%(dst,n+ph if n<64 else n))
if __name__=='__main__':
    ashra(); smoulder('out/ashra','out/ashra_w'); print(len(glob.glob('out/ashra_w/*')))
