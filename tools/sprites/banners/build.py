#!/usr/bin/env python3
"""Wall banners, 32 x 64: cloth on a rod, hanging on the inner side of a wall. build.py <GFX folder>
Each look has four numbers: +0 on the wall towards smaller x (up left), +2 on the wall towards larger y (up right), +1 / +3 empty: with "hide walls" it goes with its wall.
A new look: one more line in LOOKS (first number, cloth, edge, symbol's color, symbol)."""
import os,random,sys
from PIL import Image
def ring(dx,dy): r=(dx*dx+dy*dy)**.5; return 2.6<=r<=4.3 or r<1.1
def broken(dx,dy): r=(dx*dx+dy*dy)**.5; return (2.6<=r<=4.3 and not(dx>0 and abs(dy+dx)<1.3)) or r<1.1
LOOKS=[(44573,(226,222,208),(190,150,66),(62,74,104),broken)]          # the order (the trial's monastery)
def banner(cloth,edge,mark,symbol):
    R=random.Random(2); im=Image.new('RGBA',(32,64),(0,0,0,0)); p=im.load()
    for x in range(2,15):
        u=(x-2)/12; base=56-x/2; top=int(base-41); bot=int(base-10-6*(1-abs(u-.5)*2))
        for y in range(top,bot):
            v=(y-top)/(base-10-top); col=cloth
            if x in(2,14) or y>=bot-1: col=edge
            elif symbol((u-.5)*12,y-(base-27)): col=mark
            s=(1.10 if x%5 in(1,2) else .92)*(1-.22*v)+R.uniform(-.03,.03)
            p[x,y]=tuple(max(0,min(255,int(c*s))) for c in col)+(255,)
    for x in range(1,16): y=int(56-x/2-43); p[x,y]=(120,86,48,255); p[x,y+1]=(70,48,26,255)
    return im
for n,c,e,m,s in LOOKS:
    b=banner(c,e,m,s); none=Image.new('RGBA',(32,64),(0,0,0,0))
    for k,i in enumerate((b,none,b.transpose(Image.FLIP_LEFT_RIGHT),none)): i.save(os.path.join(sys.argv[1],'%05d.png'%(n+k)))
