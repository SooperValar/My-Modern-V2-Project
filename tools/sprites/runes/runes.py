"""The trial's runes, 44569-44572: a small dark stone with a glowing sign. orange = fighting, blue = defense, pink = magic, green = healing and potions.
usage: runes.py <out folder>"""
import sys,os,math
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
S=16; N=32*S
def P(pts): return [(x*S,y*S) for x,y in pts]
STONE=[(11,6.5),(15.5,4.6),(20.4,5.8),(23.4,10.2),(23.8,18),(22.2,24.4),(17.8,27.4),(12.6,26.8),(9.2,22.6),(8.2,15.4),(8.9,9.8)]
SIGN={ # strokes
 'fight':[[(16,9.5),(16,22.8)],[(12.4,13.6),(16,9.5),(19.6,13.6)],[(12.8,18.4),(19.2,18.4)]],
 'guard':[[(12.3,10.4),(19.7,10.4),(19.7,16.8),(16,22.4),(12.3,16.8),(12.3,10.4)],[(16,10.4),(16,17.4)]],
 'magic':[[(16,9.2),(16,22.8)],[(12,12.4),(20,19.6)],[(20,12.4),(12,19.6)]],
 'heal':[[(16,13.2),(14.2,10.9),(12.1,11.6),(11.8,14.4),(13.2,17.6),(16,21.4),(18.8,17.6),(20.2,14.4),(19.9,11.6),(17.8,10.9),(16,13.2)]]}
COL={'fight':(255,150,40),'guard':(80,160,255),'magic':(255,110,215),'heal':(90,230,90)}
def rune(kind,seed):
    c=COL[kind]; im=Image.new('RGBA',(N,N)); d=ImageDraw.Draw(im)
    d.polygon(P(STONE),fill=(46,46,52,255)); cx,cy=16,16
    d.polygon(P([(cx+(x-cx)*.88-.4,cy+(y-cy)*.9-.5) for x,y in STONE]),fill=(104,104,114,255))
    d.polygon(P([(cx+(x-cx)*.74,cy+(y-cy)*.78) for x,y in STONE]),fill=(74,74,84,255))
    a=np.array(im).astype(float); yy,xx=np.mgrid[0:N,0:N]; u=(xx/N-.5)*2; v=(yy/N-.5)*2
    a[...,:3]*=(1-.45*(.6*u+.8*v))[...,None]; im=Image.fromarray(np.clip(a,0,255).astype('uint8'))
    g=Image.new('RGBA',(N,N)); e=ImageDraw.Draw(g)
    for st in SIGN[kind]:
        e.line(P(st),fill=c+(255,),width=int(2.1*S),joint='curve')
        for x,y in P(st): r=1.05*S; e.ellipse((x-r,y-r,x+r,y+r),fill=c+(255,))
    halo=g.filter(ImageFilter.GaussianBlur(1.5*S)); h=np.array(halo); h[...,3]=(h[...,3]*.75).astype('uint8'); h[...,:3]=c
    base=im.copy(); base.alpha_composite(Image.fromarray(h)); base.alpha_composite(g)
    hot=Image.new('RGBA',(N,N)); e=ImageDraw.Draw(hot)
    for st in SIGN[kind]: e.line(P(st),fill=tuple((255*2+v)//3 for v in c)+(255,),width=int(.9*S),joint='curve')
    base.alpha_composite(hot); alpha=im.split()[3]; base.putalpha(alpha)
    s=base.resize((32,32),Image.LANCZOS); b=np.array(s).astype(int); m=b[...,3]>110
    b[...,:3]+=np.random.RandomState(seed).randint(-6,7,b.shape[:2])[...,None]; b[...,:3]=b[...,:3].clip(0,255); b[...,3]=np.where(m,255,0)
    return Image.fromarray(b.astype('uint8'))
out=sys.argv[1]
for n,k in enumerate(('fight','guard','magic','heal')): rune(k,n).save(os.path.join(out,'%d.png'%(44569+n)))
