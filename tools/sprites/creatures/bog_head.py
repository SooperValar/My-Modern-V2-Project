"""The Bog-man Head item (44525): the new Bog-man's head alone, drawn 2.9 times as big."""
import sys,tomllib; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from bog import *
from PIL import Image
K=2.9; f=tomllib.load(open('fig/bog_man.toml','rb')); f['name']='Bog Head'; f['poses']='swordsman'; f['worn']=[]
def big(q):
    q=copy.deepcopy(q); q[5]=[round(v*K) for v in q[5]]; q[6]=[round(v*K) for v in q[6]]; j=8 if isinstance(q[7],str) else 7
    q[j:]=[[r[0]]+[round(v*K) for v in r[1:]] for r in q[j:]]; return q
f['head']=round(f['head']*K); f['parts']=[big(q) for q in f['parts'] if q[1]=='head' and q[0]!='Teeth']+[big(pl(B('Teeth %d'%i,'head','both' if i else 'middle','bone',[(12,3,9,0),(21,3,9,0)],(40,i*8),0,(1,1)))) for i in (0,1,2)]+[big(B('Reed r%d'%i,'head','middle','reed',[(90,3,3,3),(z,2,2,2)],(-6,o),0,(1,1))) for i,(o,z) in enumerate(((-14,136),(10,128)))]
save(f); a=Image.open('out/bog_head/048.png').convert('RGBA'); a=a.crop(a.getbbox()); print(a.size)
if a.width>28 or a.height>28: k=min(28/a.width,28/a.height); a=a.resize((round(a.width*k),round(a.height*k)),Image.LANCZOS); a.putalpha(a.split()[3].point(lambda v:255 if v>110 else 0))
o=Image.new('RGBA',(32,32),(0,0,0,0)); o.alpha_composite(a,((32-a.width)//2,30-a.height)); o.save('out/44525.png')
