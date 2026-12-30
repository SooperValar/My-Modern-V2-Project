from draw import *; import json
M=json.load(open('mobs.json')); O='/mnt/user-data/outputs/'
mob=[l.rstrip('\n').split('\t') for l in open('/tmp/mob.txt')]; mob=[(int(a[1]),int(a[2]),a[4]) for a in mob if int(a[3])<=0]
COL={'Bog-man':(196,120,50),'Drowned Sailor':(226,60,50),'Water Spirit':(110,220,255),'boss':(255,220,60),'Barrow Wight':(226,60,50),'Barrow Skeleton':(240,236,220)}
BOSS={'Maud the Bog Witch','Captain Morrow','Sea Hag','Tide Sentinel','Barrow King Ulfgar','Barrow Wight Scribe'}
def pic(fn,box,title,labels,ms):
    im=picture(fn,*box,title,[],[]); d=ImageDraw.Draw(im); x0,_,y0,_=box
    for x,y,n in ms:
        b=n in BOSS; q=11 if b else 7; X,Y=(y-y0)*Z+3,(x-x0)*Z+59; d.ellipse((X-q,Y-q,X+q,Y+q),fill=COL['boss' if b else n],outline=(10,10,10),width=2)
    for t,x,y in labels: d.text(((y-y0)*Z,(x-x0)*Z+56),t,font=F,fill=(255,255,255),stroke_width=4,stroke_fill=(0,0,0),anchor='mm')
    return im
def pair(a,b,key,fn):
    S=Image.new('RGB',(a.width+b.width+16,a.height+50),(0,0,0)); S.paste(a,(0,0)); S.paste(b,(a.width+16,0)); d=ImageDraw.Draw(S); X=14
    for n,c in key: d.ellipse((X,S.height-36,X+20,S.height-16),fill=c,outline=(255,255,255)); d.text((X+28,S.height-40),n,font=F,fill=(235,228,210)); X+=60+d.textlength(n,font=F)
    S.save(O+fn); print(S.size)
nv=[(*M['The Bog'][0],'Maud the Bog Witch')]+[(*m,'Bog-man') for m in M['The Bog'][1:]]+[(*M['Sunken Village'][0],'Captain Morrow'),(*M['Sunken Village'][1],'Sea Hag')]+[(*m,'Drowned Sailor') for m in M['Sunken Village'][2:]]+[(*M['Sunken Temple'][0],'Tide Sentinel')]+[(*m,'Water Spirit') for m in M['Sunken Temple'][1:]]
V=[m for m in mob if 416<=m[0]<=504 and 853<=m[1]<=950]; B=[m for m in mob if 320<=m[0]<=403 and 768<=m[1]<=852]
pair(pic(now,(410,508,846,955),'Now: 45 monsters',[("Maud",426,906),('Flooded Chapel',453,904),('Captain Morrow',483,915),('Sea Hag',421,922)],V),pic(after,(352,578,846,1010),'Plan: 62 monsters, 4 times the space',[('THE BOG',363,930),('Maud',376,940),('SUNKEN VILLAGE',420,905),('Captain Morrow',480,970),('Sea Hag',420,962),('Old pier',446,1000),('SUNKEN TEMPLE',508,955),('Tide Sentinel',561,958),('from Fenwatch',444,862)],nv),
 [('Bog-man',COL['Bog-man']),('Drowned Sailor',COL['Drowned Sailor']),('Water Spirit',COL['Water Spirit']),('Boss',COL['boss'])],'Drowned Village plan.png') if False else None
a=pic(now,(352,578,846,1010),'Now: 45 monsters',[("Maud",426,906),('Flooded Chapel',453,904),('Captain Morrow',483,915),('Sea Hag',421,922)],V)
b=pic(after,(352,578,846,1010),'Plan: 62 monsters, 4 times the space',[('THE BOG',363,930),('Maud',376,940),('SUNKEN VILLAGE',421,900),('Captain Morrow',480,970),('Sea Hag',420,962),('Old pier',452,990),('SUNKEN TEMPLE',508,955),('Tide Sentinel',534,966),('from Fenwatch',444,862)],nv)
pair(a,b,[('Bog-man',COL['Bog-man']),('Drowned Sailor',COL['Drowned Sailor']),('Water Spirit',COL['Water Spirit']),('Boss',COL['boss'])],'Drowned Village plan.png')
h=M['Barrow Hills']; nb=[(*h[0],'Barrow King Ulfgar'),(*h[1],'Barrow Wight Scribe'),(*h[2],'Barrow Wight'),(*h[3],'Barrow Wight')]+[(*m,('Barrow Wight','Barrow Skeleton')[i%2]) for i,m in enumerate(h[4:])]
a=pic(now,(292,412,750,868),'Now: 34 monsters',[('King Ulfgar',329,806),('The Scribe',345,782)],B); b=pic(after,(292,412,750,868),'Plan: %d monsters, spread out'%len(nb),[('King Ulfgar',303,810),('The Scribe',327,776),('Stone ring',352,811),('to Fenwatch',409,801)],nb)
pair(a,b,[('Barrow Wight',COL['Barrow Wight']),('Barrow Skeleton',COL['Barrow Skeleton']),('Boss',COL['boss'])],'Barrow Hills plan.png')
