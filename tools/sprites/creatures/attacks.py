"""New attacks for the empty-handed (Cody, Dec 29: "option B"): monks strike and kick, automatons pound, the Broodmother and
her hatchlings claw and bite, the Water Spirit lashes, the Scribe clutches. Only the three attacks change (pictures
192-223, 256-319); every other picture has to come out byte for byte as before."""
import sys,tomllib,json,os,glob,subprocess,shutil; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from make import P,F
from PIL import Image
NAME=dict(RA='right_arm',RO='right_arm_out',RT='right_arm_turn',RE='right_elbow',LA='left_arm',LO='left_arm_out',LT='left_arm_turn',LE='left_elbow')
def k(**v): return v
def mirror(m):
    def f(p):
        q={}
        for a,v in p.items():
            b={'R':'L','L':'R'}.get(a[0],a[0])+a[1:] if a in NAME else a.replace('right','#').replace('left','right').replace('#','left')
            q[b]=-v if a in('twist','look','sway') else v
        return q
    return [f(p) for p in m]
GUARD=k(lean=60,RA=330,RE=1150,RO=60,RT=0,LA=480,LE=950,LO=60,LT=0,left_leg=170,left_knee=120,right_leg=-140,right_knee=60)
S=dict(left_leg=300,left_knee=300,right_leg=-330,right_knee=40,right_ankle=60)       # a long step into the blow
def g(**v): return dict(GUARD,**v)
STYLES={}
STYLES['monk']=[
 [GUARD, g(twist=-260,RA=-250,RE=1300,LA=800,LE=200), g(twist=60,RA=350,RE=900,LA=500,LE=700,**S), g(lean=140,twist=340,RA=930,RE=0,RO=-60,LA=-150,LE=1250,**S), g(lean=140,twist=360,RA=930,RE=0,RO=-60,LA=-150,LE=1250,**S), g(lean=100,twist=180,RA=700,RE=500,LA=100,LE=1200,left_leg=230,left_knee=200,right_leg=-230), g(twist=0), {}],
 # open hand: a step, and the heel of the left hand from below
 [GUARD, g(twist=300,LA=-200,LE=1200,RA=850,RE=500,lean=160), g(twist=0,LA=300,LE=900,RA=500,RE=900,lean=140,**S), g(lean=60,twist=-320,LA=1050,LE=60,LO=-40,RA=-100,RE=1300,**S), g(lean=60,twist=-340,LA=1080,LE=0,LO=-40,RA=-100,RE=1300,**S), g(lean=60,twist=-200,LA=800,LE=500,RA=100,RE=1200,left_leg=230,left_knee=200,right_leg=-230), GUARD, {}],
 # both palms at once, out of a deep step (a kick was tried: the robe can't follow the leg; Cody, Dec 29)
 [GUARD, g(lean=0,RA=-100,RE=1350,LA=-100,LE=1350,RO=120,LO=120), g(lean=-60,RA=-250,RE=1450,LA=-250,LE=1450,RO=140,LO=140), g(lean=120,RA=500,RE=800,LA=500,LE=800,**S), g(lean=200,RA=1000,RE=0,LA=1000,LE=0,RO=-40,LO=-40,**S), g(lean=210,RA=1020,RE=0,LA=1020,LE=0,RO=-40,LO=-40,**S), g(lean=120,RA=700,RE=600,LA=700,LE=600,left_leg=230,left_knee=200,right_leg=-230), {}]]
A=dict(left_leg=240,left_knee=220,right_leg=-260,right_knee=60)
STYLES['machine']=[
 # a piston: slow back, hard out
 [k(lean=20,twist=-120,RA=0,RE=700,LA=250,LE=700), k(lean=-40,twist=-330,RA=-420,RE=1150,LA=600,LE=600,**A), k(lean=-40,twist=-360,RA=-450,RE=1200,LA=600,LE=600,**A), k(lean=170,twist=300,RA=880,RE=0,RO=0,LA=-200,LE=700,**A), k(lean=190,twist=330,RA=900,RE=0,RO=0,LA=-220,LE=700,**A), k(lean=170,twist=300,RA=860,RE=60,LA=-200,LE=700,**A), k(lean=80,twist=100,RA=500,RE=500,LA=0,LE=400), {}],
 # the arm swung wide like a gate
 [k(twist=-150,RA=300,RO=500,RE=200), k(twist=-420,RA=500,RO=1000,RE=100,LA=200,LE=600,**A), k(twist=-450,RA=600,RO=1050,RE=100,LA=200,LE=600,**A), k(lean=120,twist=-50,RA=850,RO=450,RE=100,LA=0,LE=600,**A), k(lean=160,twist=330,RA=900,RO=-150,RE=100,LA=-250,LE=500,**A), k(lean=140,twist=440,RA=800,RO=-350,RE=250,LA=-300,LE=500,**A), k(lean=60,twist=200,RA=400,RO=-100,RE=300), {}],
 # both fists down from above
 [k(lean=-40,RA=700,RE=800,LA=700,LE=800), k(lean=-160,RA=1500,RE=500,LA=1500,LE=500), k(lean=-220,RA=1800,RE=350,LA=1800,LE=350,**A), k(lean=100,RA=1300,RE=100,LA=1300,LE=100,**A), k(lean=420,nod=200,RA=700,RE=0,RO=-60,LA=700,LE=0,LO=-60,**A), k(lean=440,nod=200,RA=660,RE=0,RO=-60,LA=660,LE=0,LO=-60,**A), k(lean=200,RA=400,RE=200,LA=400,LE=200), {}]]
L=dict(left_leg=260,left_knee=260,right_leg=-240,right_knee=120)
RAKE=[k(lean=100,twist=-200,RA=500,RO=500,RE=900,LA=300,LE=900), k(lean=20,twist=-400,RA=1250,RO=600,RE=900,LA=350,LE=900,**L), k(lean=20,twist=-420,RA=1400,RO=600,RE=700,LA=350,LE=900,**L), k(lean=220,twist=50,RA=1100,RO=150,RE=150,LA=100,LE=1000,**L), k(lean=330,twist=350,RA=650,RO=-250,RE=100,LA=-100,LE=1000,**L), k(lean=300,twist=420,RA=350,RO=-350,RE=250,LA=-100,LE=1000,**L), k(lean=180,twist=180,RA=150,RO=0,RE=600), {}]
STYLES['beast']=[RAKE,mirror(RAKE),
 # the bite: drawn back, then the whole neck thrown forward, arms wide
 [k(lean=0,nod=60,RA=100,RE=1000,LA=100,LE=1000), k(lean=-140,nod=250,RA=-200,RO=450,RE=1000,LA=-200,LO=450,LE=1000,right_leg=-200), k(lean=-160,nod=280,RA=-250,RO=500,RE=1000,LA=-250,LO=500,LE=1000,right_leg=-200), k(forward=-50,lean=360,nod=-150,RA=-100,RO=600,RE=700,LA=-100,LO=600,LE=700,**L), k(forward=-70,lean=580,nod=-350,RA=-50,RO=650,RE=600,LA=-50,LO=650,LE=600,**L), k(forward=-70,lean=560,nod=-250,look=150,RA=-50,RO=650,RE=600,LA=-50,LO=650,LE=600,**L), k(lean=320,nod=-50,RA=0,RO=300,RE=800,LA=0,LO=300,LE=800), {}]]
STYLES['water']=[
 # a lash: the arm drawn far back and thrown across like a breaking wave
 [k(twist=-150,RA=200,RO=600,RE=300), k(lean=-60,twist=-420,RA=300,RO=1250,RE=500,LA=400,LE=200), k(lean=-80,twist=-450,RA=800,RO=1400,RE=600,LA=400,LE=200), k(lean=140,twist=0,RA=1150,RO=500,RE=0,LA=0,LE=300), k(lean=240,twist=350,RA=900,RO=-150,RE=0,LA=-250,LE=300), k(lean=240,twist=450,RA=700,RO=-450,RE=0,LA=-300,LE=300), k(lean=140,twist=200,RA=400,RO=-200,RE=100), {}],
 # both hands push a wave out
 [k(RA=400,RE=900,LA=400,LE=900), k(lean=-100,RA=-150,RE=1300,LA=-150,LE=1300), k(lean=-140,RA=-250,RE=1350,LA=-250,LE=1350), k(lean=140,RA=600,RE=500,LA=600,LE=500,RO=50,LO=50), k(lean=300,RA=950,RE=0,LA=950,LE=0,RO=50,LO=50), k(lean=320,RA=1000,RE=0,LA=1000,LE=0,RO=120,LO=120), k(lean=160,RA=700,RE=200,LA=700,LE=200,RO=250,LO=250), {}],
 # rises, and crashes down
 [k(RA=700,RO=400,RE=200,LA=700,LO=400,LE=200), k(lean=-100,RA=1400,RO=350,RE=350,LA=1400,LO=350,LE=350), k(lean=-180,nod=-150,RA=1700,RO=200,RE=450,LA=1700,LO=200,LE=450), k(lean=180,RA=1450,RE=0,RO=50,LA=1450,LE=0,LO=50), k(lean=480,nod=100,RA=900,RE=0,LA=900,LE=0,RO=0,LO=0), k(lean=560,nod=100,RA=550,RE=0,LA=550,LE=0,RO=0,LO=0), k(lean=260,RA=350,RE=200,LA=350,LE=200), {}]]
STYLES['colossus']=[[{a:(round(v*.35) if 'leg' in a or 'knee' in a else v) for a,v in p.items()} for p in m] for m in STYLES['machine']]     # shorter steps: he fills his picture
STYLES['scribe']=[
 # clutches at the living with one long arm
 [k(twist=-120,RA=300,RE=900,LA=100,LE=300), k(lean=-60,twist=-330,RA=500,RE=1400,LA=700,LE=300), k(lean=0,twist=-200,RA=800,RE=1200,LA=500,LE=500), k(lean=220,twist=250,RA=950,RE=100,LA=0,LE=600,**L), k(lean=280,twist=330,RA=930,RE=0,LA=-100,LE=700,**L), k(lean=160,twist=160,RA=800,RE=800,LA=0,LE=600,**L), k(twist=0,RA=500,RE=1200), {}],
 STYLES['machine'][1],
 # both hands lifted for a curse, then flung forward
 [k(RA=500,RE=900,LA=500,LE=900), k(lean=-80,nod=-150,RA=1200,RO=450,RE=700,LA=1200,LO=450,LE=700), k(lean=-140,nod=-200,RA=1500,RO=450,RE=400,LA=1500,LO=450,LE=400), k(lean=80,RA=1200,RE=300,RO=200,LA=1200,LE=300,LO=200), k(lean=260,nod=100,RA=950,RE=0,LA=950,LE=0,RO=80,LO=80), k(lean=280,nod=100,RA=930,RE=0,LA=930,LE=0,RO=120,LO=120), k(lean=140,RA=600,RE=400,LA=600,LE=400), {}]]
LIM=dict(lean=(-900,1200),twist=(-900,900),nod=(-800,800),look=(-900,900),right_leg=(-900,1300),left_leg=(-900,1300))
def poseset(old,new,style):
    d=tomllib.loads(open('fig/poses/%s.toml'%old).read() if os.path.exists('fig/poses/%s.toml'%old) else open(F+'poses/%s.toml'%old).read()); V=d['values']; st=d['stand']
    for a,moves in zip(('attack','attack_around','attack_other'),STYLES[style]):
        rows=[]
        for i,m in enumerate(moves):
            p=list(st)
            for n,v in m.items():
                j=V.index(NAME.get(n,n)); add=n in('lean','twist','nod','look','sway')
                p[j]=v+(st[j] if add else 0)
                lo,hi=LIM.get(n,(-9999,9999)); p[j]=max(lo,min(hi,p[j]))
            for n in('left_elbow','right_elbow','left_knee','right_knee'): p[V.index(n)]=max(0,min(1500,p[V.index(n)]))
            for n in('right_arm','left_arm'): p[V.index(n)]=max(-900,min(2000,p[V.index(n)]))
            p[V.index('cape')]=(0,60,80,160,200,160,80,0)[i]; rows.append(p)
        d[a]=rows
    d['name']=new
    open('fig/poses/%s.toml'%new,'w').write('\n'.join('%s = %s'%(a,json.dumps(v)) for a,v in d.items())+'\n')
ATT=set(range(192,224))|set(range(256,320))
def redraw(fig,style,out=None):
    """draws the figure again with the new attacks into out/<fig>, after checking that nothing else changed"""
    p='fig/%s.toml'%fig; t=open(p).read(); old=tomllib.loads(t)['poses']; base=old.split('_x_')[0]; new=base+'_x_'+style
    poseset(base,new,style); open(p,'w').write(t.replace('poses = "%s"'%old,'poses = "%s"'%new))
    r=subprocess.run([P,'draw',p,'new/'+fig,'--replace'],capture_output=True,text=True)
    if '392' not in r.stdout+r.stderr: print(fig,(r.stdout+r.stderr)[-500:]); return False
    bad=[]
    for f in sorted(glob.glob('new/%s/*.png'%fig)):
        n=os.path.basename(f); o='out/%s/%s'%(fig,n)
        if int(n[:-4]) in ATT: shutil.copy(f,o)
        elif os.path.exists(o) and Image.open(f).convert('RGBA').tobytes()!=Image.open(o).convert('RGBA').tobytes(): bad.append(n)
    print(fig,style,'ok' if not bad else 'OTHER PICTURES CHANGED: %s'%bad[:8]); return True
WHO=[(n,'monk') for n in('fallen_monk','fallen_mystic','master_kesh','fallen_abbot','brother_anselm')]+[('iron_golem','machine'),('iron_golem_unfinished','machine'),('brass_colossus','colossus'),('barrow_wight_scribe','scribe'),('water_spirit','water'),('broodmother_lo','beast'),('broodmother_hi','beast'),('lizard_hatchling','beast')]
if __name__=='__main__':
    os.makedirs('new',exist_ok=True)
    for w in WHO: redraw(*w)
    from water import water
    water('out/water_spirit','out/water_spirit_w',True)
    for p in glob.glob('out/broodmother_lo/*.png'):      # as brood.py joins them
        b=os.path.basename(p); lo=Image.open(p).convert('RGBA'); hi=Image.open('out/broodmother_hi/'+b).convert('RGBA'); im=Image.new('RGBA',(96,96)); im.paste(hi,(16,13)); im.paste(lo.crop((0,41,64,60)),(16,77)); im.save('out/broodmother/'+b)
    os.makedirs('out/brass_colossus_big',exist_ok=True)
    for p in glob.glob('out/brass_colossus/*.png'):      # 1.4 times, on 96x96
        im=Image.new('RGBA',(96,96)); im.paste(Image.open(p).convert('RGBA').resize((90,90),0),(3,10)); im.save(p.replace('brass_colossus','brass_colossus_big'))
