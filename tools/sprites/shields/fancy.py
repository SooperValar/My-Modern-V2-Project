import math
from PIL import Image,ImageDraw,ImageFilter,ImageFont
import numpy as np
S=16; N=32*S
def poly(d,p,**k): d.polygon([(x*S,y*S) for x,y in p],**k)
def shade(im,light=(-.6,-.8),amt=.55,bulge=None):
    """soft top-left light and a dark lower right, like the game's own pictures"""
    a=np.array(im).astype(float); h,w=a.shape[:2]; yy,xx=np.mgrid[0:h,0:w]; u=(xx/w-.5)*2; v=(yy/h-.5)*2
    f=1+amt*(u*light[0]+v*light[1])*.75-.18*(u*u+v*v); a[...,:3]=np.clip(a[...,:3]*f[...,None],0,255); return Image.fromarray(a.astype('uint8'))
def finish(im,rng=6,seed=1):
    im=shade(im); s=im.resize((32,32),Image.LANCZOS); a=np.array(s).astype(int); r=np.random.RandomState(seed); m=a[...,3]>110
    a[...,:3]+=r.randint(-rng,rng+1,a.shape[:2])[...,None]; a[...,:3]=np.clip(a[...,:3],0,255); a[...,3]=np.where(m,255,0)
    e=m.copy()
    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)): e&=np.roll(np.roll(m,dy,0),dx,1)
    edge=m&~e; a[edge,:3]=(a[edge,:3]*.72).astype(int); return Image.fromarray(a.astype('uint8'))
GOLD=(236,190,70,255); DG=(150,104,24,255); BLUE=(38,72,168,255); NAVY=(24,44,112,255); WHITE=(226,230,238,255); RED=(196,36,40,255); STEEL=(150,158,172,255); DST=(84,92,108,255); IRON=(70,72,84,255)
def new(): im=Image.new('RGBA',(N,N),(0,0,0,0)); return im,ImageDraw.Draw(im)
def heater(k,cx=16,cy=15.5):   # a pointed shield outline, k = size
    top=[(-1,-.95),(-.5,-1.05),(0,-.9),(.5,-1.05),(1,-.95)]; side=[(1,-.2),(.86,.32),(.5,.78),(0,1.12)]
    p=top+side+[(-x,y) for x,y in side[::-1][1:]]; return [(cx+x*k*.86,cy+y*k) for x,y in p]
def circ(d,x,y,r,**k): d.ellipse(((x-r)*S,(y-r)*S,(x+r)*S,(y+r)*S),**k)
def star(cx,cy,R,r,n,rot=0): return [(cx+(R if i%2==0 else r)*math.sin(math.pi*i/n+rot),cy-(R if i%2==0 else r)*math.cos(math.pi*i/n+rot)) for i in range(2*n)]
def sA():   # pointed, blue, gold rim, golden sun
    im,d=new(); poly(d,heater(13.4),fill=DG); poly(d,heater(12.6),fill=GOLD); poly(d,heater(10.4),fill=NAVY); poly(d,heater(9.8),fill=BLUE)
    poly(d,star(16,14.6,6.6,3.1,8),fill=GOLD); circ(d,16,14.6,2.9,fill=DG); circ(d,16,14.6,2.3,fill=(255,226,120,255)); return im
def sB():   # pointed, quartered blue and white, golden cross
    im,d=new(); poly(d,heater(13.4),fill=DG); poly(d,heater(12.6),fill=GOLD); q,dq=new(); dq.rectangle((0,0,16*S,15*S),fill=BLUE); dq.rectangle((16*S,0,N,15*S),fill=WHITE); dq.rectangle((0,15*S,16*S,N),fill=WHITE); dq.rectangle((16*S,15*S,N,N),fill=BLUE)
    m=Image.new('L',(N,N),0); poly(ImageDraw.Draw(m),heater(10.3),fill=255); im.paste(q,(0,0),m); d=ImageDraw.Draw(im)
    g,dg=new(); dg.rectangle((14.9*S,0,17.1*S,N),fill=GOLD); dg.rectangle((0,13.9*S,N,16.1*S),fill=GOLD); im.paste(g,(0,0),Image.composite(g.split()[3],Image.new('L',(N,N),0),m)); circ(d,16,15,2.9,fill=DG); circ(d,16,15,2.1,fill=RED); return im
def sC():   # round, blue, gold rim with rivets, silver boss and spokes
    im,d=new(); circ(d,16,16,13.6,fill=DG); circ(d,16,16,12.9,fill=GOLD); circ(d,16,16,10.2,fill=NAVY); circ(d,16,16,9.6,fill=BLUE)
    for i in range(8): a=i*math.pi/4+.39; circ(d,16+11.5*math.cos(a),16+11.5*math.sin(a),.95,fill=(120,80,16,255))
    poly(d,star(16,16,9.2,2.6,4),fill=GOLD); poly(d,star(16,16,6.6,2.4,4,math.pi/4),fill=WHITE); circ(d,16,16,3.4,fill=DST); circ(d,16,16,2.7,fill=STEEL); circ(d,15.2,15.2,1.1,fill=WHITE); return im
def plate(main,dark,trim,dt,style):
    im,d=new(); nk=[(9.5,4),(12.5,6)]; sd=[(10,27.5),(8.2,21),(6.2,13.5),(4,10.5),(5.6,5.8)]; mr=lambda p:[(32-x,y) for x,y in p[::-1]]; full=nk+[(16,7)]+mr(nk)+mr(sd)+[(16,29)]+sd
    def grow(p,k,cx=16,cy=16.5): return [(cx+(x-cx)*k,cy+(y-cy)*k) for x,y in p]
    poly(d,full,fill=dt); poly(d,grow(full,.94),fill=trim); poly(d,grow(full,.84),fill=main)
    poly(d,[(16,9),(9.4,11),(10,17.5),(15.7,18.5)],fill=tuple(min(255,int(c*1.18)) for c in main[:3])+(255,)); poly(d,[(16.3,9),(22.6,11),(22,17.5),(16.3,18.5)],fill=main); poly(d,[(10.4,19),(21.6,19),(20.8,20.2),(11.2,20.2)],fill=dark)
    for y in (22,24.4): poly(d,[(10.6,y),(16,y+1.1),(21.4,y),(21.2,y+.9),(16,y+2),(10.8,y+.9)],fill=dark)
    d.line((16*S,8*S,16*S,27*S),fill=dark,width=int(.7*S)); circ(d,7.6,8.6,2.5,fill=dt); circ(d,24.4,8.6,2.5,fill=dt); circ(d,7.6,8.6,1.7,fill=trim); circ(d,24.4,8.6,1.7,fill=trim)
    if style=='sun': poly(d,star(16,13.7,4.4,2,8),fill=trim); circ(d,16,13.7,1.6,fill=RED)
    if style=='crown': poly(d,[(11.6,16.4),(11,11),(13.6,13.2),(16,10),(18.4,13.2),(21,11),(20.4,16.4)],fill=trim); circ(d,16,15,.9,fill=RED)
    if style=='rune':
        d.line((16*S,10.5*S,16*S,17.6*S),fill=(120,230,220,255),width=S); d.line((16*S,12*S,19*S,10.4*S),fill=(120,230,220,255),width=int(.9*S)); d.line((16*S,14.4*S,13*S,12.6*S),fill=(120,230,220,255),width=int(.9*S))
    return im
P={'S1':sA(),'S2':sB(),'S3':sC(),'B1':plate((112,118,134,255),(52,56,70,255),GOLD,DG,'crown'),'B2':plate((70,66,84,255),(34,32,46,255),(196,120,60,255),(104,56,24,255),'rune'),'B3':plate((156,104,58,255),(84,50,26,255),GOLD,DG,'sun')}
F=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',22); w=Image.new('RGB',(6*170+10,236),(50,46,46)); d=ImageDraw.Draw(w)
for i,(k,im) in enumerate(P.items()):
    s=finish(im,seed=i); s.save(f'/tmp/f_{k}.png'); b=s.resize((160,160),0); w.paste(b,(10+170*i,5),b); w.paste(s,(20+170*i,176),s); d.text((110+170*i,192),k,font=F,fill=(255,210,40),anchor='mm')
w.save('/tmp/fancy_sheet.png')
