"""The Drowned Sailor Head item (44524): the head of the new sailor alone, drawn 3.3 times as big by Sprite Studio."""
import sys,tomllib,copy; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from beasts import *
from PIL import Image
K=3.3
f=tomllib.load(open('fig/drowned_sailor.toml','rb')); f['name']='Sailor Head'
def big(p):
    q=copy.deepcopy(p); i=5; q[i]=[round(v*K) for v in q[i]]; q[i+1]=[round(v*K) for v in q[i+1]]; j=8 if isinstance(q[7],str) else 7
    q[j:]=[[r[0]]+[round(v*K) for v in r[1:]] for r in q[j:]]; return q
f['head']=round(f['head']*K); f['parts']=[big(p) for p in f['parts'] if p[1]=='head']+[big(B(n,'head',sd,'weed',r,o,0,(3,3))[:7]+['plate']+[list(x) for x in r]) for n,sd,o,r in (('Weed top','middle',(-3,0),[(70,29,27,32),(92,27,25,29),(108,14,12,15)]),('Weed lock','middle',(30,2),[(44,2,3,3),(66,4,4,4),(88,6,5,5)]),('Weed lock b','both',(26,19),[(58,2,3,3),(72,4,4,4),(90,6,5,5)]),('Weed side','both',(0,25),[(-6,3,4,4),(40,5,6,6),(86,6,7,7)]))]
f['worn']=[[w[0],w[1],[c for c in w[2]],w[3],[big(p) for p in w[4]]]+w[5:] for w in f['worn'] if w[0]=='head']
f['worn'][0][2]=[['rotten skin','Head']]
for w in f['worn']: 
    if w[0]=='head': w[5:]=[22]
write(f)
a=Image.open('out/sailor_head/048.png').convert('RGBA'); a=a.crop(a.getbbox()); print(a.size)
o=Image.new('RGBA',(32,32),(0,0,0,0)); 
if a.width>28 or a.height>27: k=min(28/a.width,27/a.height); a=a.resize((round(a.width*k),round(a.height*k)),Image.LANCZOS); a.putalpha(a.split()[3].point(lambda v:255 if v>110 else 0))
o.alpha_composite(a,((32-a.width)//2,30-a.height)); px=o.load()
for y in (27,28,29):
    for x in range(11,21):
        if y>=28 or not px[x,y][3]: px[x,y]=((120,18,18,255) if y==29 else (74,98,84,255) if 12<=x<=19 else (0,0,0,0)) if y<29 or 12<=x<=19 else px[x,y]
o.save('out/44524.png')
