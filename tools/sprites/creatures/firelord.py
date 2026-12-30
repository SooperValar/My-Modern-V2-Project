"""The Flame Lord, second design (the first, a king standing in the game's own Flame, was refused: "looks really weird using the
same fire"). Made as Ashra was: a tall charred king, the fire showing through the cracks of his own body, blue-hot at the heart,
a burning cloak, flames rising from his head and shoulders. All the fire is drawn here, none of it is the old Flame."""
import sys,glob,os,math,random; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import bog
from bog import *
import brood
from brood import size
from maud import st
from water import noise
from PIL import Image
M=[['skin',74,46,38,34,64,18,8,30],['iron',54,54,68,28,66,44,14,14],['iron2',38,38,50,26,62,36,12,12],['cloth',60,34,34,26,62,10,8,28],['cloth2',44,24,26,24,60,10,8,24],['fire',255,122,26,108,20,0,1],['hot',255,206,84,120,20,0,1],['blue',96,160,255,118,20,0,1],['white',236,246,255,125,20,0,1]]
def lord():
    f=copy.deepcopy(make.base); f['name']='Fire Lord'; f['worn']=[]; f['materials']=M; f.update(torso=150,thigh=118,shin=126,upper_arm=86,forearm=90,hand=26,shoulder=58,neck=20,head=48,hip=24); r=random.Random(9)
    p=[B('Belly','torso','middle','skin',[(-8,24,26,22),(24,20,24,20),(46,27,32,28)],(0,0),8,(4,5)),B('Chest','torso','middle','skin',[(40,28,32,28),(66,34,46,38),(86,30,38,34),(98,18,22,20)],(0,0),14,(4,8)),
      pl(B('Heart ring','torso','middle','fire',[(32,10,38,0),(56,23,46,0),(80,12,42,0)],(3,0),0,(3,3))),pl(B('Heart','torso','middle','blue',[(40,11,44,0),(57,18,50,0),(74,11,47,0)],(4,0),0,(3,3))),pl(B('Heart core','torso','middle','white',[(49,6,50,0),(57,9,53,0),(66,6,51,0)],(5,0),0,(2,2))),
      B('Pelvis','hips','middle','skin',[(-24,20,24,24),(-4,28,30,30),(8,24,26,24)],(0,0),12,(3,4)),B('Girdle','hips','middle','iron',[(-8,33,30,31),(6,31,29,29)],(0,0),14,(2,2)),
      B('Thigh','thigh','both','skin',[(-4,17,20,20),(40,17,20,20),(112,12,14,14)],(0,0),6,(4,3)),B('Shin','shin','both','skin',[(0,12,15,14),(40,12,15,18),(116,8,10,10)],(0,0),6,(3,3)),B('Greave','shin','both','iron',[(10,13,20,0),(24,16,22,16),(84,13,17,14),(104,16,20,15)],(0,0),18,(3,2)),B('Foot','foot','both','iron2',[(0,11,13,12),(40,13,12,12),(78,8,8,8)],(0,0),16,(3,3)),
      B('Upper arm','upper arm','both','skin',[(-6,13,16,16),(40,14,16,16),(100,10,12,12)],(0,0),4,(3,3)),B('Forearm','forearm','both','skin',[(0,11,13,13),(34,13,14,14),(96,9,10,10)],(0,0),4,(3,3)),
      B('Pauldron','upper arm','both','iron',[(-28,12,16,16),(-14,26,28,28),(4,29,31,31),(20,20,23,23)],(0,8),12,(6,2)),*[B('Spike %d'%i,'upper arm','both','iron2',[(z,2,2,2),(-20,6,6,6)],(fo,ou),0,(1,1)) for i,(fo,ou,z) in enumerate(((0,18,-66),(12,26,-46),(-14,26,-50)))],
      B('Bracer','forearm','both','iron',[(36,16,18,18),(66,18,20,20),(90,15,17,17)],(0,0),18,(3,2)),B('Hand','hand','both','skin',[(0,12,15,14),(60,13,16,14)],(0,0),10,(3,3)),*[B('Claw %d'%i,'hand','both','skin',[(54,5,6,6),(140,2,2,2)],(6,o),0,(1,1)) for i,o in enumerate((-12,0,12))],
      B('Neck','neck','middle','skin',[(-40,12,14,14),(140,12,14,14)],(0,0),0,(2,2)),
      # a gaunt burnt face: brow, cheekbones, a jaw with fire behind the teeth
      B('Skull','head','middle','skin',[(-6,12,22,14),(16,20,27,24),(44,25,28,29),(72,22,24,26),(88,12,14,16)],(0,0),4,(4,5)),pl(B('Brow','head','middle','skin',[(58,22,32,0),(68,22,31,0)],(1,0),8,(3,1))),pl(B('Mouth','head','middle','fire',[(8,10,27,0),(18,12,29,0)],(1,0),0,(2,1))),
      pl(B('Eye fire','head','both','fire',[(36,9,9,0),(56,9,9,0)],(24,13),0,(2,2))),B('Eyes','head','both','white',[(41,6,7,0),(52,6,7,0)],(28,13),0,(1,1)),
      B('Crown','head','middle','iron',[(70,26,28,29),(82,27,29,30)],(0,0),10,(1,1))]
    # the crown: long uneven black thorns, sweeping outwards
    for i,(s,o,z) in enumerate((('middle',(25,0),134),('both',(17,18),150),('both',(-2,28),176),('both',(-20,18),160),('middle',(-28,0),150))): p.append(B('Thorn %d'%i,'head',s,'iron2',[(78,6,6,6),(110,4,4,4),(z,1,1,1)],o,0,(1,1)))
    # the cloak: burnt strips from the shoulders to the ground, their ends on fire; a torn kilt in front
    for i in range(7):
        for sd in('left','right'):
            ou=4+i*7; z=-r.randint(120,176); m=r.choice(['cloth','cloth2']); w=r.choice((8,9,10)); a=st('Cloak %d%s'%(i,sd[0]),'torso',sd,m,-46-(i%2)*4,ou*.9,84,-r.randint(30,84),w); p.append(a)
            p.append(pl(B('Tail %d%s'%(i,sd[0]),'hips',sd,m,[(z,3,3,3),(z+46,w-1,w-1,w-1),(4,w,w,w)],(-40-(i%2)*5,round(ou*.9)),0,(1,2)))); p.append(pl(B('Cloak end %d%s'%(i,sd[0]),'hips',sd,'fire',[(z-4,2,3,3),(z+16+r.randint(0,16),4,5,5)],(-41-(i%2)*5,round(ou*.9)),0,(1,1))))
    for i in range(4):
        for sd in('left','right'):
            z=-r.randint(70,130); fo=30-i*5; ou=4+i*9; p.append(pl(B('Kilt %d%s'%(i,sd[0]),'hips',sd,('cloth','cloth2')[i%2],[(z,3,3,3),(z+30,7,7,7),(0,8,8,8)],(fo,ou),0,(1,2))))
            if i%2==0: p.append(pl(B('Kilt end %d%s'%(i,sd[0]),'hips',sd,'fire',[(z-3,2,3,3),(z+14,4,5,5)],(fo+1,ou),0,(1,1))))
    f['parts']=p
    f['worn']=[['weapon','Brand',[],[],[B('Grip','weapon','right','iron2',[(-30,6,6,6),(20,6,6,6)],(0,-4),0,(1,1)),B('Guard','weapon','right','iron',[(18,7,28,28),(26,6,20,20)],(0,-4),20,(1,1)),B('Blade','weapon','right','iron2',[(24,5,12,12),(80,5,13,13),(120,5,11,11),(144,2,2,2)],(0,-4),0,(1,1)),B('Blade fire','weapon','right','fire',[(30,7,6,6),(90,7,7,7),(126,6,4,4)],(0,-4),0,(1,2)),B('Blade heart','weapon','right','hot',[(34,8,2,2),(110,8,2,2)],(0,-4),0,(1,1))]]]
    f['weapon']=160
    return f
def build():
    f=size(lord(),1.32); brood.LZ=bog.SW; brood.V=bog.V
    brood.tall(f,dict(lean=30,nod=-30,right_arm=60,right_elbow=230,right_arm_out=130,left_arm=60,left_elbow=300,left_arm_out=170,rise=30),'fire_lord')
RAMP=[(255,244,190),(255,206,84),(255,140,34),(226,78,18),(150,36,14)]
def burn(src='out/fire_lord',dst='out/fire_lord_w'):
    os.makedirs(dst,exist_ok=True); [os.unlink(f) for f in glob.glob(dst+'/*.png')]
    for f in sorted(glob.glob(src+'/*.png')):
        n=int(os.path.basename(f)[:-4]); im=Image.open(f).convert('RGBA'); w,h=im.size; sp=im.load(); bb=im.getbbox(); kind={}
        for y in range(h):
            for x in range(w):
                r,g,b,a=sp[x,y]
                if a: kind[x,y]='blue' if b>170 and b>r*1.05 else 'fire' if r>150 and r>b*1.7 else 'skin' if r>g*1.35 and g>b*1.02 and r>34 else 'dark'
        # where he burns: the top edge of his head and shoulders, and every burning thing on him
        src_=[]
        for (x,y),k in kind.items():
            if (x,y-1) in kind: continue
            if k=='fire': src_.append((x,y,7))
            elif y<bb[1]+34 and k!='blue': src_.append((x,y,12 if y<bb[1]+22 else 8))
        for ph in (range(8) if n<64 else (n%8,)):
            t=2*math.pi*ph/8; o=Image.new('RGBA',(w,h),(0,0,0,0)); dp=o.load()
            for x,y,H in src_:
                k=.5+.27*math.sin(t+x*1.15)+.23*math.sin(2*t-x*.62+1.3); L=round(H*max(0,k)*(.55+.75*noise(x,5)))
                for j in range(1,L+1):
                    q=j/L; xx=x+round(.9*math.sin(t+(y-j)*.55)*q); yy=y-j
                    if 0<=xx<w and 0<=yy<h and (xx,yy) not in kind:
                        c=RAMP[min(4,int(q*4.6)+(1 if H>7 else 0))]; dp[xx,yy]=c+(255 if q<.7 else 190,)
            for (x,y),k in kind.items():
                r,g,b,a=sp[x,y]
                if k=='skin':
                    v=math.sin(x*1.7+math.sin(y*.8)*1.9)+math.sin(y*1.25-x*.9); heat=.5+.5*math.sin(t+y*.28)
                    if v>1.12: dp[x,y]=(255,round(140+70*heat),round(36+50*heat),255)
                    elif v>.62: dp[x,y]=(round(150+50*heat),round(48+22*heat),22,255)
                    else: dp[x,y]=(round(r*.86),round(g*.8),round(b*.86),255)
                elif k=='fire':
                    fl=.5+.5*math.sin(t*2+y*1.3+x*2.1); dp[x,y]=(255,min(255,round(g*(.8+.5*fl))),min(255,round(b*(.6+.9*fl))),255)
                elif k=='blue':
                    q=.9+.14*math.sin(t); dp[x,y]=tuple(min(255,round(v*q)) for v in(r,g,b))+(255,)
                else: dp[x,y]=(r,g,b,255)
            for i in range(12):
                a1,b1,c1=noise(i+31,i*3+17),noise(i*7+13,i+29),noise(i*2+41,i*5+23); p=(ph+round(a1*8))%8; x=round((bb[0]+bb[2])/2+(b1-.5)*44+math.sin(t+i*2)*1.6); y=round(bb[3]-6-c1*52-p*2.2)
                if 0<=x<w and 0<=y<h and not dp[x,y][3]: dp[x,y]=(255,(214,150,96)[min(2,p//3)],(90,40,20)[min(2,p//3)],round(255*(1-p/9)))
            o.save('%s/%03d.png'%(dst,n+ph if n<64 else n))
if __name__=='__main__': build(); burn(); print(len(glob.glob('out/fire_lord_w/*')))
