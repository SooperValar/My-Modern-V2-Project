"""The Monastery's statues, carved from the plain monk (38479-38494)."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(1,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
from make import *; from statues import stone,statue,STONES
from PIL import Image
G=lambda k:(k,k,k,16,92,14,8)   # every piece the same stone, a little lighter or darker so the folds and edges read
r=lambda:sleeves(short_sleeves(piece('robe')),.86)
fig('Statue Monk',[r(),'shoes',mantle('mantle',(1,1,1))],dict(robe=G(150),belt=G(84),boots=G(116),mantle=G(108),skin=G(168),eyes=G(70),linen=G(150)))
fig('Statue Hooded',['robe','shoes','hood',stole('stole',(1,1,1))],dict(robe=G(150),belt=G(84),boots=G(116),cloak=G(120),stole=G(176),skin=G(150),eyes=G(60),linen=G(150)))
import random
def stone(im,stops,seed):   # like statues.stone, with the shading spread over the whole range, so the folds show
    q=random.Random(seed); px=im.load(); L=sorted((.3*p[0]+.59*p[1]+.11*p[2]) for p in im.getdata() if p[3]); lo,hi=L[int(len(L)*.03)],L[int(len(L)*.97)]; (d,m,l)=stops
    for y in range(im.height):
        for x in range(im.width):
            p=px[x,y]
            if not p[3]: continue
            t=(.3*p[0]+.59*p[1]+.11*p[2]-lo)/(hi-lo); t=min(1,max(0,.06+.80*t+q.uniform(-.035,.035)))
            c=[d[i]+(m[i]-d[i])*t*2 if t<.5 else m[i]+(l[i]-m[i])*(t-.5)*2 for i in range(3)]; px[x,y]=tuple(int(v) for v in c)+(255,)
    return im
def carve(name,out):
    os.makedirs(out,exist_ok=True)
    for k in range(8):
        f=Image.open('out/%s/%03d.png'%(name,8*k)).convert('RGBA')
        f=stone(f,STONES['granite'],64000+k)
        statue(f,STONES['granite']).save('%s/%d.png'%(out,38479+2*k)); statue(f,STONES['granite'],hide=True).save('%s/%d.png'%(out,38480+2*k))
carve('statue_monk','st_a')
