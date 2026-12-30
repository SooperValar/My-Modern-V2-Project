import sys; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from make import *
import tomllib
liz=tomllib.load(open(F+'lizard.toml','rb')); merc=base
def write(f):
    out=[]
    for a,v in f.items():
        if a in('materials','parts','worn'): out.append(a+' = [\n'+''.join('  '+json.dumps(x)+',\n' for x in v)+']')
        else: out.append(a+' = '+json.dumps(v))
    n=f['name'].lower().replace(' ','_'); fn='fig/%s.toml'%n; open(fn,'w').write('\n'.join(out)+'\n')
    r=subprocess.run([P,'draw',fn,'out/'+n,'--replace'],capture_output=True,text=True); print(n,(r.stdout+r.stderr).strip()[-500:])
def B(n,bone,side,m,rings,off=(0,0),sq=85,b=(3,3)): return [n,bone,side,m,sq,list(b),list(off)]+[list(r) for r in rings]
# --- golem: square blocks of stone, gaps of dark between them
g=copy.deepcopy(merc); g['name']='Try Golem'; g['shoulder']=92; g['neck']=2; g['thigh']=108; g['shin']=112; g['upper_arm']=88; g['forearm']=88; g['hip']=34; g['torso']=160
g['materials']=[['skin',128,120,110,26,74,14,5,26],['dark',54,50,48,30,60,0,1],['glow',255,150,40,130,20,0,1],['moss',84,104,58,28,66,0,1,26]]
g['parts']=[B('Core','torso','middle','dark',[(-8,52,26,30),(50,60,32,36),(96,50,28,32)]),
 B('Belly','torso','middle','skin',[(4,56,36,38),(34,60,38,40)]),B('Chest','torso','both','skin',[(42,42,44,46),(70,48,50,52),(94,42,38,42)],(0,46)),
 B('Hips','hips','middle','skin',[(-14,54,34,36),(2,60,36,40)]),
 B('Thigh','thigh','both','skin',[(12,28,32,32),(84,30,32,32)]),B('Knee','thigh','both','dark',[(80,20,22,22),(110,20,22,22)]),
 B('Calf','shin','both','skin',[(10,28,32,30),(60,34,36,36),(96,34,34,38)]),B('Foot','foot','both','skin',[(-26,32,30,20),(90,32,26,20)]),
 B('Shoulder','upper arm','both','skin',[(-22,30,38,38),(38,34,38,38)],(0,8)),B('Upper arm','upper arm','both','dark',[(20,20,22,22),(100,20,22,22)]),
 B('Forearm','forearm','both','skin',[(0,26,30,30),(60,32,36,36),(96,32,34,34)]),B('Hand','hand','both','skin',[(6,30,32,32),(150,28,28,28)]),
 B('Head','head','middle','skin',[(0,34,34,30),(50,36,36,32),(88,30,28,28)]),B('Eyes','head','both','glow',[(48,8,6,0),(62,8,6,0)],(34,15),0),
 B('Moss','torso','middle','moss',[(92,56,30,40),(100,40,22,30)],(-6,0),40)]
g['worn']=[]
if __name__=="__main__": write(g)
# --- ratling: thin, furry, a long snout, round ears, a bare tail
r=copy.deepcopy(liz); r['name']='Try Ratling'; r['shoulder']=66; r['hip']=30; r['torso']=136; r['head']=60
fur=['skin',104,86,70,26,72,8,5,30]
r['materials']=[fur,['bare',214,150,140,30,64,16,8],['claw',230,224,200,60,50,20,8],['dark',26,20,20,30,40,20,8],['eyes',255,60,40,130,20,0,1],['rag',92,74,44,34,62,4,6],['blade',130,132,150,20,55,50,12],['hilt',120,90,60,22,62,14,6]]
def slim(p,k):
    p=copy.deepcopy(p); i=8 if isinstance(p[7],str) else 7
    p[i:]=[[q[0]]+[round(x*k) for x in q[1:]] for q in p[i:]]; return p
r['parts']=[slim(p,.72) for p in r['parts']]
w={x[1]:x for x in r['worn']}
head=['head','Rat head',[],['Head'],[B('Skull','head','middle','skin',[(-6,30,24,28),(30,40,32,36),(66,36,26,36),(92,22,12,24)],sq=10,b=(10,10)),
 B('Snout','head','middle','skin',[(4,24,60,10),(24,26,64,10),(44,24,50,10)],(16,0),10,(8,8)),B('Snout end','head','middle','skin',[(4,14,28,10),(30,14,28,10)],(66,0),10,(6,6)),
 B('Nose','head','middle','bare',[(18,9,10,8),(34,9,10,8)],(94,0),0),B('Teeth','head','middle','claw',[(-22,7,5,4),(6,8,6,5)],(82,0),40,(0,0)),
 B('Eyes','head','both','eyes',[(48,8,8,8),(62,8,8,8)],(30,26),0),
 B('Ear','head','both','skin',[(70,14,6,8),(100,24,7,9),(128,20,6,8),(140,9,4,5)],(-8,40),0),B('Ear inside','head','both','bare',[(80,8,6,0),(102,15,7,0),(124,11,6,0)],(0,41),0)]]
tail=copy.deepcopy(piece('tail')['worn'][0]); 
for t in tail[4]: t[3]='bare'; t[7:]=[[q[0]]+[max(4,round(x*.55)) for x in q[1:]] for q in t[7:]]
claws=copy.deepcopy(w['Hand claws']); feet=copy.deepcopy(w['Foot claws'])
rag=['legs','Rag',[],[],[B('Cloth','hips','middle','rag',[(-58,34,30,34),(-20,36,30,34),(14,34,28,32)],sq=30),B('Strap','torso','middle','rag',[(2,38,26,32),(10,38,26,32)],sq=30)]]
r['worn']=[head,tail,claws,feet,rag,w['Lizard sword']]
if __name__=="__main__": write(r)
# --- gargoyle: the lizard's body in stone, wings in strips, horns
a=copy.deepcopy(liz); a['name']='Try Gargoyle'; a['shoulder']=84; a['torso']=150
a['materials']=[['skin',122,124,136,24,74,24,8,22],['wing',84,86,100,26,70,10,5,12],['claw',210,206,196,50,50,20,8],['eyes',255,196,60,130,20,0,1],['mouth',40,34,40,30,40,0,1]]
a['parts']=[slim(p,.86) for p in a['parts']]
gh=['head','Gargoyle head',[],['Head'],[B('Skull','head','middle','skin',[(-6,34,30,32),(30,42,38,38),(66,42,30,40),(96,28,16,28)],sq=20,b=(10,10)),B('Muzzle','head','middle','skin',[(-4,28,26,8),(26,30,28,8),(42,22,18,8)],(26,0),30),
 B('Mouth','head','middle','mouth',[(8,24,6,0),(14,24,6,0)],(50,0),30),B('Fang','head','both','claw',[(0,3,4,3),(14,6,5,4)],(54,16),0),B('Eyes','head','both','eyes',[(52,9,6,0),(64,9,6,0)],(34,18),0),
 B('Brow','head','both','skin',[(66,20,14,10),(78,16,10,8)],(28,18),10)]+[B('Horn %d'%i,'head','both','claw',[(z,s,s,s),(z+26,s-3,s-3,s-3)],(-6-i*5,o),0,(2,2)) for i,(z,o,s) in enumerate([(74,34,13),(92,46,11),(112,56,9),(134,62,7)])]]
wing=['back','Wings',[],[],[]]
for i,(o,lo,hi) in enumerate([(24,30,96),(42,18,112),(60,4,128),(78,-8,142),(96,-4,154),(112,12,162),(126,44,164),(137,84,160)]):
    wing[4].append(B('Wing %d'%i,'torso','both','wing',[(lo,4,3,3),(lo+10,11,4,4),(hi-8,11,5,5),(hi,8,5,5)],(-46-i*3,o),10,(0,0))); wing[4].append(B('Rim %d'%i,'torso','both','skin',[(hi-6,11,8,8),(hi+3,10,7,7)],(-46-i*3,o),0,(2,2)))
a['worn']=[gh,wing,copy.deepcopy(w['Hand claws']),copy.deepcopy(w['Foot claws'])]
for x in a['worn'][2:]:
    for q in x[4]: q[3]={'crest':'skin'}.get(q[3],q[3])
if __name__=="__main__": write(a)
