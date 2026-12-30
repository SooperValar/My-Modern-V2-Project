"""Water spirits for the Flooded Chapel (Cody, Dec 29): figures of water, drawn by Sprite Studio, then made see-through and set rippling."""
import sys,glob,os,math,random; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from bog import *
from PIL import Image
from maud import st
poses('Watersentinel',dict(lean=20,nod=-10,left_arm=120,left_elbow=330,left_arm_out=190,right_arm=130,right_elbow=360,right_arm_out=90,rise=44))
poses('Water',dict(lean=40,nod=-30,left_arm=120,left_elbow=330,left_arm_out=190,right_arm=60,right_elbow=260,right_arm_out=170,rise=36))
make.base=tomllib.load(open(F+'female_sorcerer.toml','rb'))
WM=[['skin',58,146,176,34,62,44,12],['deep',34,96,132,34,60,40,12],['foam',206,244,248,52,46,30,10],['eyes',236,255,255,130,20,0,1],['steel',150,160,146,24,62,46,10,24],['brass',150,122,66,24,62,36,10,16],['net',196,206,204,40,58,44,14],['coral',196,104,96,30,62,14,8]]
def base_parts(k=1.0):
    c=lambda R:[tuple([z]+[round(v*k) for v in q]) for z,*q in R]
    return [B('Trunk','torso','middle','skin',c([(-8,33,19,23),(14,30,17,20),(38,33,20,21),(62,42,25,25),(82,42,22,24),(97,22,16,18)]),(2,0),12,(4,8)),
     B('Neck','neck','middle','skin',c([(-30,15,15,15),(140,14,15,14)]),(0,0),0),
     # no legs: below the hips she is a gown of falling water that breaks into foam on the ground
     B('Gown a','hips','middle','skin',c([(-70,31,25,31),(-20,35,25,31),(10,33,22,27)]),(0,0),6,(4,4)),B('Gown b','hips','middle','deep',c([(-150,36,30,42),(-100,31,26,36),(-60,31,25,32)]),(0,0),6,(4,4)),B('Gown c','hips','middle','skin',c([(-214,50,42,62),(-184,43,36,52),(-140,36,30,42)]),(0,0),4,(3,4)),B('Hem','hips','middle','foam',c([(-226,54,45,68),(-216,51,43,64)]),(0,0),2,(1,2)),
     *[pl(B('Fall %d'%i,'hips',sd,m,sorted([tuple([a]+[round(v*k) for v in (4,4,4)]),tuple([z]+[round(v*k) for v in (w,w,w)])]),(round(fo*k),round(ou*k)),0,(1,1))) for i,(sd,m,fo,ou,a,z,w) in enumerate([('left','foam',25,8,-10,-120,5),('right','foam',24,16,-60,-180,5),('left','deep',28,20,-80,-200,8),('right','deep',26,4,-20,-110,7),('left','foam',-32,14,-40,-160,5),('right','foam',-40,8,-90,-206,5),('right','deep',-36,22,-30,-170,8),('left','deep',-42,26,-100,-206,8)])],
     B('Upper arm','upper arm','both','skin',c([(-10,14,16,15),(20,15,17,16),(100,11,12,12)]),(0,0),4,(8,4)),B('Forearm','forearm','both','skin',c([(0,11,12,12),(45,13,14,13),(100,9,10,10)]),(0,0),4,(4,3)),
     *[B('Finger '+n,'hand','both','skin',[(-10,6,7,6),(80,5,5,5),(240,2,2,2)],(2,o),0,(1,2)) for n,o in(('a',-8),('b',0),('c',8))],
     *[st('Sleeve %d'%i,'forearm',sd,m,fo,ou,-10,z,6) for i,(sd,m,fo,ou,z) in enumerate([('left','deep',-14,2,100),('right','deep',-14,2,110),('left','foam',-16,8,70),('right','foam',-16,8,64)])]]
def spirit():
    f=copy.deepcopy(make.base); f['name']='Water Spirit'; f['poses']='water'; f['worn']=[]; f['materials']=WM
    f.update(torso=140,shoulder=44,upper_arm=74,forearm=80,hand=22,head=52,neck=12,hip=14)
    P_=base_parts()
    P_+=[B('Head','head','middle','skin',[(-4,17,21,17),(26,23,26,24),(58,24,24,26),(90,16,14,18)],(2,0),0,(6,8)),B('Eyes','head','both','eyes',[(42,7,8,0),(54,6,8,0)],(20,11),0,(2,2)),
      pl(B('Sash','torso','middle','foam',[(62,42,27,0),(67,42,27,0)],(2,0),12,(1,1))),pl(B('Sash low','torso','middle','deep',[(44,37,25,0),(60,42,27,0)],(1,0),12,(1,1)))]
    # long hair, drifting as it does under water
    P_+=[B('Hair cap','head','middle','deep',[(26,22,-6,26),(56,27,8,30),(82,24,20,27),(104,12,12,16)],(-3,0),0,(3,6)),B('Hair fall','torso','middle','deep',[(30,14,0,12),(60,26,0,18),(90,30,2,20),(112,24,4,20)],(-26,0),0,(8,6))]
    for i,(bone,sd,m,fo,ou,a,z,w) in enumerate([('torso','left','skin',-34,20,104,14,8),('torso','right','skin',-36,18,104,2,8),('torso','left','foam',-44,8,100,24,5),('torso','right','deep',-42,30,98,30,8),('torso','left','deep',-38,34,96,40,8),('head','left','skin',6,27,80,-50,6),('head','right','skin',4,27,80,-70,6),('torso','right','foam',-46,16,70,-10,4),('torso','left','deep',-48,14,50,-24,6)]): P_.append(st('Lock %d'%i,bone,sd,m,fo,ou,a,z,w))
    f['parts']=P_; save(f)
def sentinel():
    f=copy.deepcopy(make.base); f['name']='Water Sentinel'; f['poses']='watersentinel'; f['materials']=WM
    f.update(torso=140,shoulder=58,upper_arm=76,forearm=80,hand=22,head=53,neck=12,hip=15,weapon=164)
    P_=base_parts(1.16)
    for q in P_:                                                   # the bigger body stands on the same ground
        if q[1]=='hips':
            j=8 if isinstance(q[7],str) else 7
            for x in q[j:]:
                if x[0]<0: x[0]=round(x[0]*.97)
    P_+=[ # what is left of a knight's armour, held up by the water in it
      B('Breastplate','torso','middle','steel',[(34,40,30,28),(58,56,38,34),(80,56,34,34),(95,34,24,26)],(2,0),20,(3,5)),pl(B('Emblem bar','torso','middle','brass',[(48,4,38,0),(86,4,38,0)],(3,0),30,(0,0))),pl(B('Emblem arm','torso','middle','brass',[(68,17,39,0),(73,17,39,0)],(3,0),30,(0,0))),
      B('Pauldron','upper arm','both','steel',[(-22,18,22,22),(-2,31,33,33),(22,28,30,30)],(0,4),8,(6,2)),B('Barnacles','upper arm','left','coral',[(-16,12,16,12),(2,14,20,12)],(6,14),0,(4,4)),
      B('Helm','head','middle','steel',[(-6,24,26,26),(30,30,31,32),(68,29,28,31),(96,17,16,20)],(0,0),14,(3,8)),pl(B('Visor','head','middle','deep',[(34,25,33,0),(56,24,32,0)],(1,0),20,(0,0))),B('Eyes','head','both','eyes',[(40,8,8,0),(52,8,8,0)],(28,13),0,(2,2)),
      *[B('Fin %d'%i,'head','middle','coral',[(z,4,w,w),(z+22,3,w-3,w-3)],(fo,0),0,(1,3)) for i,(z,w,fo) in enumerate(((78,16,-2),(92,14,-10),(96,10,8)))],
      *[st('Plume %d'%i,'head',sd,m,fo,ou,86,z,7) for i,(sd,m,fo,ou,z) in enumerate([('left','skin',-22,6,168),('right','deep',-26,8,150),('left','foam',-32,3,134)])],
      # the silver net round its arm
      *[B('Net %d'%i,'forearm','left','net',[(z,16,17,17),(z+6,16,17,17)],(0,0),0,(0,0)) for i,z in enumerate((14,34,54,74))],*[st('Net end %d'%i,'forearm','left','net',fo,ou,64,z,4) for i,(fo,ou,z) in enumerate(((-18,4,126),(-14,12,112)))]]
    f['parts']=P_
    f['worn']=[['weapon','Trident',[],[],[B('Shaft','weapon','right','net',[(-74,8,8,8),(86,8,8,8)],(0,-4),0,(2,2)),B('Bar','weapon','right','net',[(78,8,28,28),(87,8,28,28)],(0,-4),20,(1,1)),*[B('Prong %d'%i,'weapon','right','net',[(84,7,7,7),(z,4,4,4)],(fo,-4),0,(0,2)) for i,(fo,z) in enumerate(((0,122),(25,114),(-25,114)))]]]]
    save(f)
def spray(dp,sp,w,h,bb,n):
    """drops flung off the hands while a blow lands (pictures 3 to 6 of the three attacks)"""
    if not(192<=n<224 or 256<=n<320) or not 3<=n%8<=6: return
    top=[(x,y) for y in range(bb[1],bb[3]-22) for x in range(w) if sp[x,y][3]]; cx=sum(x for x,_ in top)/len(top); hx,hy=max(top,key=lambda p:abs(p[0]-cx)); s=1 if hx>cx else -1; t=n%8-3
    for i in range(16):
        a,b=noise(i*3+n//8,i+5),noise(i*7+2,i*2+n//8); x=round(hx+s*(a*3+t*(1+a*2.2))-s*b*5); y=round(hy+(b-.6)*9+t*t*.7*(.5+a)-t*b*1.5)
        if 0<=x<w and 0<=y<h-2 and dp[x,y][3]<150:
            al=round(235-t*45)
            for c in((x,y),)+(((x,y+1),) if i%3==0 else ()): dp[c]=(190,238,248,al)
FADE=30          # rows from the ground up over which the water thins out
def noise(x,y): return ((x*73856093)^(y*19349663)^((x*y+7)*83492791))%997/997
def fade(x,y,ground,ph):
    """how much of the water is left here: all of it at the hips, hardly any at the ground, with gaps that drift down"""
    up=(ground-y)/FADE
    if up>=1: return 1
    k=max(0,up)**.8; gap=noise(x//2,(y-ph)%8+(y//8)*8)
    return k*(.35 if gap>.5+up*.7 else 1)*.92
def mist(dp,w,h,bb,ph):
    """drops that fall away round the lower end, each on its own little loop of eight pictures"""
    mid=[x for y in range(bb[3]-26,bb[3]-14) if 0<=y<h for x in range(w) if dp[x,y][3]]
    if not mid: return
    cx=sum(mid)/len(mid)
    for i in range(11):
        a=noise(i+3,i*5+1); b=noise(i*7+2,i+9); p=(ph+round(a*8))%8; x=round(cx+(b-.5)*24*(.55+.45*p/7)); y=round(bb[3]-20+a*12+p*1.3)
        if 0<=x<w and 0<=y<min(h,bb[3]+1):
            al=round((150-p*15)*(.6+.4*b)); o=dp[x,y]
            if al>o[3]: dp[x,y]=(176,232,244,al)
def water(src,dst,splash=False):
    """see-through where it is water, solid where it is armour, foam or light; every picture set rippling, and eight for standing still"""
    os.makedirs(dst,exist_ok=True)
    for f in glob.glob(dst+'/*.png'): os.unlink(f)
    for f in sorted(glob.glob(src+'/*.png')):
        n=int(os.path.basename(f)[:-4]); im=Image.open(f).convert('RGBA'); w,h=im.size; sp=im.load(); bb=im.getbbox()
        for ph in (range(8) if n<64 else (n%8,)):
            t=2*math.pi*ph/8; o=Image.new('RGBA',(w,h),(0,0,0,0)); dp=o.load()
            for y in range(h):
                rel=(y-bb[1])/(bb[3]-bb[1]); amp=0 if rel<.45 else min(1.4,(rel-.45)*4)
                dx=round(amp*math.sin(t-y*.42))
                for x in range(w):
                    if not 0<=x-dx<w: continue
                    r,g,b,a=sp[x-dx,y]
                    if not a: continue
                    watery=b>r*1.45 and b>=g*.98
                    if watery:
                        k=1+.20*math.sin(y*.85+x*.45-t)+(.22 if math.sin(y*.5-x*.7+t)>.86 else 0); lum=(r+g+b)/3
                        c=[min(255,round(v*k+14)) for v in(r,g,b)]; edge=any(not(0<=x-dx+i<w and 0<=y+j<h) or not sp[x-dx+i,y+j][3] for i,j in((1,0),(-1,0),(0,-1),(0,1)))
                        al=205 if edge else 128+round(min(1,lum/150)*62)
                        if edge: c=[min(255,v+38) for v in c]
                        dp[x,y]=(*c,round(al*fade(x,y,bb[3],ph)))
                    else:
                        foam=(b>r*1.1 and g>r and b>150) or bb[3]-y<8          # the hem lies on the ground; nothing else reaches it
                        dp[x,y]=(r,g,b,round(225*fade(x,y,bb[3],ph)) if foam else 255)
            mist(dp,w,h,bb,ph)
            if splash: spray(dp,sp,w,h,bb,n)
            o.save('%s/%03d.png'%(dst,n+ph if n<64 else n))
if __name__=='__main__':
    spirit(); sentinel(); water('out/water_spirit','out/water_spirit_w'); water('out/water_sentinel','out/water_sentinel_w'); print(len(glob.glob('out/water_spirit_w/*')))
