"""The Champion's Breastplate on the game's own armor shape (Steel Armor 1305 / Titanium 1635), with a crown like the Ankh armor's ankh."""
import sys,os,colorsys
T=os.path.join('/home/claude/soopervalar/my-modern-v2-project','tools','world'); sys.argv=['x','/home/claude/artF','/tmp/ss']
exec(open(T+'/spritesheets.py').read().split('ids=sorted')[0])
from PIL import ImageFont
CROWN=["#..#..#","#.###.#","#######","##r#r##","ooooooo"]
def make(src,h,s,g,lift,emb,rim):
    im=load(src).convert('RGBA'); px=im.load(); W,H=im.size; box=im.getbbox()
    for y in range(H):
        for x in range(W):
            r,gg,b,a=px[x,y]
            if not a: px[x,y]=(0,0,0,0); continue
            l=min(1,max(r,gg,b)/255*g+lift); c=colorsys.hsv_to_rgb(h,s*(1-.6*max(0,l-.75)*4 if l>.75 else 1),l); px[x,y]=tuple(int(v*255) for v in c)+(255,)
    col={'#':(238,190,62),'o':(168,116,28),'r':(214,36,44)}
    if emb:
        n=len(CROWN[0]); x0=(box[0]+box[2])//2-n//2; y0=box[1]+8
        for j,row in enumerate(CROWN):
            for i,ch in enumerate(row):
                if ch in col: px[x0+i,y0+j]=col[ch]+(255,)
                if ch!='.' and j+1<=len(CROWN) and px[x0+i,y0+j+1][3] and (j+1==len(CROWN) or CROWN[j+1][i]=='.'): r,gg,b,a=px[x0+i,y0+j+1]; px[x0+i,y0+j+1]=(int(r*.55),int(gg*.55),int(b*.55),255)
    if rim:   # a golden collar and hem: the outermost pixels of the top and bottom
        for x in range(W):
            col_y=[y for y in range(H) if px[x,y][3]]
            if not col_y: continue
            for y,k in [(col_y[0],1),(col_y[0]+1,.8)]*(col_y[0]<box[1]+4)+[(col_y[-1],.75)]*(col_y[-1]>box[3]-4): px[x,y]=(int(238*k),int(190*k),int(62*k),255)
    return im
O={'C1':make(1305,.6,.10,1.0,0,1,1),'C2':make(1305,.68,.28,.62,0,1,1),'C3':make(1305,.07,.52,.85,0,1,1),'C4':make(1305,.68,.28,.62,0,1,0)}
F=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',22); L=[('Steel',load(1305)),('Ankh',load(16648))]+list(O.items())
w=Image.new('RGB',(len(L)*170+10,236),(50,46,46)); d=ImageDraw.Draw(w)
for i,(k,im) in enumerate(L):
    b=im.resize((im.width*5,im.height*5),0); w.paste(b,(10+170*i,5),b); w.paste(im,(20+170*i,176),im); d.text((110+170*i,192),k,font=F,fill=(255,210,40) if i>1 else (170,170,170),anchor='mm')
    if i>1: im.save('/tmp/f_%s.png'%k)
w.save('/tmp/champion_sheet.png')
