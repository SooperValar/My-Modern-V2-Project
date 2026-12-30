import numpy as np,random,struct,sys
from PIL import Image,ImageDraw,ImageFont
from layout import *
P='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'; Z=6; F=ImageFont.truetype(P,24); H=ImageFont.truetype(P,34)
C=dict(void=(26,26,28),grass=(126,134,78),tree=(56,78,44),path=(176,150,102),stone=(98,96,92),tomb=(120,98,74),marsh=(96,116,74),mud=(110,92,64),water=(52,78,82),deep=(36,66,102),sand=(206,186,132),wood=(104,78,52),wall=(66,62,58),flood=(66,110,146),fen=(82,98,66))
m=open('/tmp/tw/.dat/map.dat','rb').read(); T=lambda x,y:struct.unpack_from('<HHIIIHhQ',m,(x+y*1024)*28)
def kind_now(x,y):
    s,f,c,t,i,d,l,fl=T(x,y)
    if s==1008 and not f: return 'void'
    if f and fl&1: return 'tree' if (f in range(38140,38168) or f in(1238,1240,1112,1114,880,882)) else 'wall' if f not in(38160,38161) else 'tree'
    if 35000<=s<=35049: return 'path'
    if 35750<=s<=35799: return 'mud'
    if 35800<=s<=35849: return 'water'
    if s in(16933,16957,16958,16959): return 'flood' if fl&8 else 'deep'
    if 35200<=s<=35249: return 'sand'
    if 37000<=s<=37070: return 'wood'
    if y>=916 and 416<=x<=504 and fl&1: return 'deep'
    if s==989: return 'tomb'
    if 35700<=s<=35749 or 35850<=s<=35999: return 'marsh'
    return 'grass'
import plan
from plan import *
walkable=lambda k:k in('grass','path','tomb','marsh','mud','sand','wood','flood')
now=lambda x,y:kind_now(x,y)
def after(x,y):
    k=new_barrow(x,y)
    if k is None: k=new_village(x,y) if y>=850 and x>=356 else None
    return kind_now(x,y) if k is None else k
def picture(fn,x0,x1,y0,y1,title,labels,dots,extra=()):
    im=Image.new('RGB',((y1-y0+1)*Z,(x1-x0+1)*Z+56),C['void']); d=ImageDraw.Draw(im); d.text((12,8),title,font=H,fill=(240,232,210))
    for x in range(x0,x1+1):
        for y in range(y0,y1+1):
            k=fn(x,y)
            if k!='void': q=round((N.get((x,y),.5)-.5)*14); d.rectangle(((y-y0)*Z,(x-x0)*Z+56,(y-y0)*Z+Z-1,(x-x0)*Z+Z+55),fill=tuple(c+q for c in C[k]))
    for x,y in dots: d.ellipse(((y-y0)*Z-4,(x-x0)*Z+52,(y-y0)*Z+9,(x-x0)*Z+65),fill=(214,44,44),outline=(40,0,0))
    for x,y in extra: d.ellipse(((y-y0)*Z-4,(x-x0)*Z+52,(y-y0)*Z+9,(x-x0)*Z+65),fill=(250,214,60),outline=(60,44,0))
    for t,x,y in labels: d.text(((y-y0)*Z,(x-x0)*Z+56),t,font=F,fill=(255,255,255),stroke_width=4,stroke_fill=(0,0,0),anchor='mm')
    return im
def count(fn,x0,x1,y0,y1): return sum(walkable(fn(x,y)) for x in range(x0,x1+1) for y in range(y0,y1+1))
