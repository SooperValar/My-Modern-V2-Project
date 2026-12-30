"""The Drowned Village's sailors and the Barrow Hills' wights (Cody, Dec 29), for Sprite Studio."""
import sys; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from make import *
from beasts import B
def plates(q,names):          # these lie on one side: what is under them is still seen beside them
    for w in q['worn']:
        for x in w[4]:
            if any(x[0].startswith(n) for n in names) and not isinstance(x[7],str): x.insert(7,'plate')
    return q
def torn(n,t=None,**ren):
    p=piece(n)
    if t is not None:
        for w in p['worn']: w[5:]=[t]
    if ren:                      # give this piece's material a name of its own, so two pieces can differ in colour
        s=json.dumps(p)
        for a,b in ren.items(): s=s.replace('"%s"'%a,'"%s"'%b)
        p=json.loads(s)
    return p
def own(place,name,mats,parts,t=None,cover=(),hide=()):
    w=[place,name,[list(c) for c in cover],list(hide),parts]
    if t: w.append(t)
    return plates(dict(materials=[list(m) for m in mats],worn=[w]),('Weed','Open','Lapel','Compass','Chain','Badge','Slab','Rune','Point','Nose guard','Torc end','Knot','Cuff','Trim','Stripe','Arm stripe','Bind','Leg bind','Belt','Bracer','Epaulette'))
WEED=['weed',58,104,50,30,62,14,8,20]
def weed(*spots):               # strands of seaweed: bone, side, forward, out, from, to
    return own('back','Seaweed',[WEED],[B('Weed %d'%i,b,s,'weed',sorted([(a,7,6,6),((a+z)//2,9,6,6),(z,3,4,4)]),(f,o),0,(1,1)) for i,(b,s,f,o,a,z) in enumerate(spots)])
def rot(skin,bone,raw,eyes):    # one drowned / dead body: colours for the rotting pieces
    return {'rotten skin':skin,'bone':bone,'raw flesh':raw,'red eyes':eyes+(110,20,0,1),'skin':skin}
SEA=rot((106,142,120),(182,196,172),(54,74,66),(190,255,220))
cut=dict(materials=[['rust',142,122,108,18,62,46,10,24],['hilt',178,140,60,24,66,24,10]],worn=[['weapon','Cutlass',[],[],[
    B('Blade','weapon','right','rust',[(4,5,13,9),(40,5,15,8),(76,5,18,4),(98,2,3,-2)],(2,-6),90,(0,0)),B('Guard','weapon','right','hilt',[(0,9,17,14),(7,7,20,14)],(2,-6),10,(1,1)),B('Grip','weapon','right','hilt',[(-14,5,5,5),(2,6,6,6)],(2,-6),0,(2,0))]]]); cut['weapon']=158
if __name__=='__main__':
    # a sailor in torn oilskins and sou'wester, seaweed over the shoulder, a rusted cutlass
    fig('Drowned Sailor',[torn('rotting_head',30),torn('rotting_trunk',30),torn('rotting_arm',35),
        dict(torn('rotting_leg',35)) , torn('gnawed_leg',40) if 0 else torn('shoes'),
        torn('short_trousers',45),torn('shirt',45),
        own('over','Oilskin',[['oil',138,122,66,26,60,20,8,14]],[B('Coat','torso','middle','oil',[(-6,55,40,45),(30,54,38,43),(60,62,43,46),(80,61,42,43),(95,36,28,30)],sq=20,b=(2,4)),B('Open coat','torso','middle','shirt',[(0,9,43,0),(60,12,46,0),(88,8,40,0)],sq=30,b=(0,0)),B('Coat skirt','hips','middle','oil',[(-78,58,38,46),(-30,52,34,42),(6,50,32,38)],sq=16,b=(1,1))[:7]+['closed']+B('x','hips','middle','oil',[(-78,58,38,46),(-30,52,34,42),(6,50,32,38)])[7:],B('Coat sleeve','upper arm','both','oil',[(-14,22,27,22),(20,28,30,26),(96,25,27,25)],(-3,2),0,(6,2))],20),
        own('hat',"Sou'wester",[['oil',138,122,66,26,60,20,8,14]],[B('Brim','head','middle','oil',[(58,42,40,66),(68,40,38,52)],(-4,0),0,(1,1)),B('Crown','head','middle','oil',[(64,32,34,34),(88,29,30,31),(106,15,16,18)],(-3,0),10,(0,6))],hide=['Bun','Mohawk']),
        weed(('torso','middle',38,-14,96,20),('torso','middle',40,14,70,4),('hips','middle',40,-20,2,-70),('upper arm','both',0,30,10,86)),cut],
        dict(SEA,trousers=(62,78,84),shirt=(150,158,136),belt=(70,58,42),boots=(52,52,46)))
    # the deckhand: striped jersey, bandana, bare rotten legs, a net over one side
    fig('Drowned Deckhand',[torn('rotting_head',35),torn('rotting_trunk',30),torn('rotting_arm',40),torn('rotting_leg',45),torn('short_trousers',50),torn('shirt',35),
        own('over','Stripes',[['stripe',44,70,92,34,62,4,6]],[B('Stripe %d'%i,'torso','middle','stripe',[(z,s+5,f+8,k+7),(z+8,s+5,f+8,k+7)],(3,0),24,(0,0)) for i,(z,s,f,k) in enumerate([(6,47,20,30),(22,44,20,26),(38,42,19,25),(54,49,26,29),(70,56,29,30)])]
            +[B('Arm stripe %d'%i,'upper arm','both','stripe',[(z,28,30,27),(z+12,28,30,27)],(-4,2),0,(0,0)) for i,z in enumerate((20,52,84))],20),
        own('hat','Bandana',[['band',146,52,42,34,62,4,6]],[B('Bandana','head','middle','band',[(58,30,31,33),(74,30,31,33),(94,20,20,22)],(-3,0),10,(0,6)),B('Knot','head','middle','band',[(30,7,5,12),(62,8,6,10)],(-36,0),0,(2,2))],hide=['Bun','Mohawk']),
        weed(('torso','middle',36,-18,90,30),('hips','middle',38,16,4,-80),('upper arm','both',2,30,16,90),('head','middle',-30,14,70,-60)),
        dict(materials=[['wood',116,86,54,24,62,10,6,14],['rust',142,122,108,18,62,46,10,24]],worn=[['weapon','Boat hook',[],[],[B('Pole','weapon','right','wood',[(-60,6,6,6),(100,6,6,6)],(0,-4),0,(2,2)),B('Point','weapon','right','rust',[(98,7,7,7),(118,2,2,2)],(0,-4),0,(1,0)),B('Hook','weapon','right','rust',[(92,4,24,0),(98,4,26,0)],(0,-4),40,(1,1)),B('Hook tip','weapon','right','rust',[(78,4,4,4),(96,4,4,4)],(24,-4),0,(0,0))]]],weapon=140)],
        dict(SEA,trousers=(88,82,66),shirt=(196,196,176),belt=(70,58,42)))
    # Captain Morrow: a long blue coat with brass, a three-cornered hat, a beard of weed, the brass compass at his belt
    fig('Captain Morrow',[torn('rotting_head',22),torn('rotting_trunk',15),torn('rotting_arm',20),'high_boots',torn('trousers') ,torn('shirt',10),
        own('over','Coat',[['coat',38,58,96,28,62,10,8,8],['brass',176,134,56,26,60,40,12]],[B('Coat','torso','middle','coat',[(-6,54,34,42),(30,52,30,40),(60,62,36,42),(80,62,36,40),(94,38,24,30)],sq=20,b=(2,4)),
            B('Open front','torso','middle','shirt',[(2,12,37,0),(60,16,40,0),(90,10,30,0)],sq=30,b=(0,0)),B('Lapel','torso','both','brass',[(8,4,37,0),(60,5,40,0),(88,5,31,0)],(0,17),20,(0,0)),
            B('Coat skirt','hips','middle','coat',[(-120,66,30,54),(-60,58,32,48),(6,53,33,42)],sq=16,b=(1,1))[:7]+['open']+[[-120,66,30,54],[-60,58,32,48],[6,53,33,42]],
            B('Sleeve','upper arm','both','coat',[(-14,24,28,24),(20,30,32,28),(100,27,29,27)],(-3,2),0,(6,2)),B('Low sleeve','forearm','both','coat',[(-4,26,27,26),(70,29,30,29)],(-4,2),0,(3,0)),B('Cuff','forearm','both','brass',[(66,31,32,31),(80,32,33,32)],(-4,2),0,(0,0)),B('Epaulette','upper arm','both','brass',[(-20,22,24,22),(-8,30,31,28)],(-3,8),10,(3,1)),
            B('Compass','hips','right','brass',[(-22,13,8,8),(-6,13,8,8)],(38,34),0,(5,5)),B('Chain','hips','right','brass',[(-4,2,3,3),(16,2,3,3)],(38,28),0,(0,0))],14),
        own('hat','Tricorn',[['hat',30,32,42,28,62,10,8],['brass',176,134,56,26,60,40,12]],[B('Brim','head','middle','hat',[(62,60,34,48),(84,66,42,54)],(-2,0),10,(0,0)),B('Trim','head','middle','brass',[(86,67,43,55),(89,65,41,53)],(-2,0),10,(0,0)),B('Crown','head','middle','hat',[(66,30,32,32),(104,26,26,28)],(-3,0),10,(0,6)),B('Badge','head','middle','brass',[(74,9,46,0),(88,9,47,0)],(-2,0),0,(2,2))],hide=['Bun','Mohawk']),
        torn('long_beard',hair='weed'),weed(('hips','middle',44,-26,4,-90),('upper arm','both',4,32,6,80)),cut],
        dict(SEA,trousers=(170,164,140),shirt=(190,186,160),belt=(90,60,34),boots=(44,38,36),leather=(44,38,36),weed=(62,104,56)),shape=[["Shoulders",108]])
    BAR=rot((158,172,190),(212,220,226),(74,82,100),(110,210,255)); STEEL=['steel',112,116,122,16,64,40,10,26]
    shroud=lambda t,c=(172,176,178):own('over','Shroud',[['shroud',c[0],c[1],c[2],32,62,4,6,10]],[B('Wrap','torso','middle','shroud',[(-6,48,30,36),(30,45,26,32),(60,55,33,36),(82,54,32,34),(94,32,22,26)],sq=16,b=(2,4)),B('Wrap skirt','hips','middle','shroud',[(-170,44,34,42),(-90,45,32,38),(-30,46,30,36),(6,46,28,34)],sq=8,b=(1,1))[:7]+['closed']+[[-170,44,34,42],[-90,45,32,38],[-30,46,30,36],[6,46,28,34]]],t)
    rsword=dict(materials=[['blade',138,150,160,18,62,50,12,22],['hilt',120,96,56,24,66,24,10]],worn=[['weapon','Old sword',[],[],[B('Blade','weapon','right','blade',[(6,5,12,12),(84,5,10,10),(100,2,3,3)],(2,-6),90,(0,0)),B('Guard','weapon','right','hilt',[(2,6,24,24),(8,6,24,24)],(2,-6),20,(1,1)),B('Grip','weapon','right','hilt',[(-16,5,5,5),(4,6,6,6)],(2,-6),0,(3,0))]]],weapon=164)
    # a dead warrior of the hill kings: rusty helm and mail over his grave-clothes, cold blue eyes
    fig('Barrow Wight',[torn('rotting_head',30),torn('rotting_trunk',20),torn('rotting_arm',30),torn('gnawed_arm',30,**{'right arm':'left arm'}),shroud(34),
        own('shoulders','Old mail',[STEEL,['belt',86,62,40,22,62,14,6]],[B('Mail','torso','middle','steel',[(24,48,30,36),(60,58,36,39),(82,57,35,37),(94,36,25,29)],sq=20,b=(2,4)),B('Mail arm','upper arm','both','steel',[(-16,22,26,22),(14,28,30,26),(56,25,27,24)],(-3,2),0,(6,1)),B('Belt','torso','middle','belt',[(-2,51,33,39),(10,50,32,38)],sq=20,b=(0,0))],24),
        own('hat','Old helm',[STEEL],[B('Helm','head','middle','steel',[(40,33,10,37),(58,34,26,38),(66,34,37,37),(90,27,32,30),(108,10,14,14)],(-3,0),16,(10,5)),B('Nose guard','head','middle','steel',[(34,4,38,0),(70,5,39,0)],(0,0),40,(0,0))],hide=['Bun','Mohawk','Hair']),rsword],
        dict(BAR))
    # one wrapped to the crown, only the eyes alight under the hood, an axe in its hand
    fig('Barrow Wight hooded',[torn('rotting_head',20),torn('rotting_trunk',20),torn('rotting_arm',30),torn('gnawed_arm',30,**{'right arm':'left arm'}),shroud(30,(136,144,152)),torn('hood',22,cloak='shroud2'),
        own('back','Bindings',[['bind',188,186,174,32,62,4,6]],[B('Bind %d'%i,'torso','middle','bind',[(z,s,f,k),(z+6,s,f,k)],(0,0),16,(0,0)) for i,(z,s,f,k) in enumerate([(8,49,31,37),(30,47,28,34),(52,54,34,37)])]+[B('Leg bind %d'%i,'hips','middle','bind',[(z,49,37,43),(z+8,49,37,43)],(0,0),8,(0,0)) for i,z in enumerate((-60,-110))]),
        dict(torn('axe'),weapon=138)],
        dict(BAR,shroud2=(120,128,138),wood=(92,74,54),iron=(120,132,142)))
    # the Scribe: a scholar's robe in rags, spectral ink on his hands, the slab of runes held to his chest
    fig('Barrow Wight Scribe',[torn('rotting_head',26),torn('rotting_trunk',20),torn('gnawed_arm',30),torn('gnawed_arm',30,**{'right arm':'left arm'}),torn('robe',34),torn('long_beard',hair='beard'),
        own('tail','Slab',[['slab',118,122,126,28,66,10,6,30],['rune',120,224,255,120,20,0,1]],[B('Slab','torso','middle','slab',[(18,36,52,0),(74,36,58,0)],sq=90,b=(0,2))]+[B('Rune %d'%i,'torso',sd,'rune',[(z,w,f,0),(z+5,w,f,0)],(0,o),40,(0,0)) for i,(z,sd,w,f,o) in enumerate([(62,'both',7,59,16),(50,'middle',18,57,0),(38,'both',6,56,18),(27,'middle',12,55,0)])]),
        own('hat','Cap',[['cap',52,44,66,30,62,5,8]],[B('Cap','head','middle','cap',[(66,31,30,32),(88,30,29,31),(98,26,25,27)],(-3,0),10,(0,3))])],
        dict(BAR,robe=(78,66,104),belt=(150,130,84),beard=(196,204,210)))
    # Barrow King Ulfgar: black grave-mail, the crown and the gold torc, a wolfskin, the old kings' long sword
    BLK=['black',54,56,66,16,62,62,14,14]; GOLD=['gold',204,152,54,26,60,48,12]
    fig('Barrow King Ulfgar',[torn('rotting_head',18),torn('rotting_trunk',10),torn('high_boots'),torn('gloves') if os.path.exists(F+'wardrobe/gloves.toml') else 'shoes',torn('fur_shoulders'),torn('cape',30,cloak='kcloak'),
        own('top','Grave-mail',[BLK,GOLD],[B('Mail','torso','middle','black',[(-6,54,33,40),(30,52,31,38),(60,64,39,43),(82,64,38,41),(96,36,26,30)],sq=22,b=(3,5)),B('Mail skirt','hips','middle','black',[(-84,60,42,46),(-30,55,36,42),(6,53,33,40)],sq=16,b=(1,1))[:7]+['closed']+[[-84,60,42,46],[-30,55,36,42],[6,53,33,40]],
            B('Mail arm','upper arm','both','black',[(-20,24,28,24),(14,31,33,29),(100,27,29,27)],(-3,3),0,(6,2)),B('Low arm','forearm','both','black',[(-4,25,27,25),(96,24,26,24)],(-4,2),0,(3,1)),B('Belt','torso','middle','gold',[(-3,56,35,42),(8,55,34,41)],sq=22,b=(0,0)),B('Bracer','forearm','both','gold',[(70,27,29,27),(84,27,29,27)],(-4,2),0,(0,0))],8),
        own('tail','Torc',[GOLD],[B('Torc','torso','middle','gold',[(96,30,31,27),(103,28,30,24)],(2,0),0,(2,2)),B('Torc end','torso','both','gold',[(92,7,7,7),(100,7,7,7)],(34,10),0,(3,3))]),
        own('hat','Crown',[GOLD],[B('Band','head','middle','gold',[(60,31,31,33),(74,32,32,34)],(-2,0),10,(0,0))]+[B('Point %d'%i,'head',s,'gold',[(72,7,6,6),(104,2,2,2)],o,0,(0,0)) for i,(s,o) in enumerate([('middle',(28,0)),('middle',(-34,0)),('both',(20,22)),('both',(-4,31)),('both',(-26,20))])]),
        own('hair','Hair',[['white',206,212,220,26,64,30,8]],[B('Hair','head','middle','white',[(-60,24,0,30),(-10,30,0,34),(40,29,2,33),(72,27,16,30)],(-6,0),0,(4,6))]),torn('long_beard',hair='white'),
        dict(materials=[['blade',160,176,196,20,60,60,14],['gold',204,152,54,26,60,48,12]],worn=[['weapon','Kings sword',[],[],[B('Blade','weapon','right','blade',[(6,6,15,15),(86,6,12,12),(102,2,3,3)],(2,-6),90,(0,0)),B('Guard','weapon','right','gold',[(1,7,30,30),(8,7,30,30)],(2,-6),20,(1,1)),B('Grip','weapon','right','gold',[(-20,6,6,6),(4,6,6,6)],(2,-6),0,(4,0))]]],weapon=184)],
        dict(BAR,white=(196,202,212),kcloak=(74,34,42),fur=(120,116,118),boots=(40,38,44),leather=(40,38,44)),shape=[["Shoulders",116],["Chest",110]])
