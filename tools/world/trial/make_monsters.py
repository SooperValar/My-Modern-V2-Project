#!/usr/bin/env python3
"""The trial's monsters: MAPEDIT=<mapedit.py> make_monsters.py <.dat folder>   on a stopped game's world, after build_rooms.py.

Only the looks, names and manners: hitpoints, armor, weapon, skills and rank are set when a trial is built (trial.c, spawn()), from a table of what is normal
at the soulstone's level. Adds "monster <theme> <role> <template>" lines to trial.dat; the roles: common, second, guard, boss."""
import sys,os
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(HERE,'..')]
from arealib import *
A=Area(sys.argv[1]); p=os.path.join(sys.argv[1],'trial.dat'); s=open(p).read(); assert 'monster ' not in s,'the monsters are made already'
GROUP=41
LIST=[ # theme, role, looks and manners of, name, sprite, what one sees
 ('dead','common',2208,'Crypt Skeleton',None,'Old bones in rusty rags, held together by something that will not let go.'),
 ('dead','second',2206,'Pale Wight',None,'A gaunt corpse with cold lights for eyes. Its touch weakens the living.'),
 ('dead','guard',328,'Crypt Warden',None,'One of the dead who still stands guard. It was strong in life, and it has not forgotten.'),
 ('dead','boss',2239,'Hollow King',None,'A crowned corpse on a throne nobody remembers. The dead here listen to him.'),
 ('guardians','common',323,'Stone Sentinel',None,'A heavy figure of stone. It has waited a long time for somebody to strike.'),
 ('guardians','second',324,'Temple Gargoyle',None,'A gargoyle that watched over the temple above, long ago.'),
 ('guardians','guard',2361,'Temple Guardian',None,'A great gargoyle with a blade as long as a man.'),
 ('guardians','boss',2316,'Temple Colossus',None,'A giant that fills the hall. The ground shakes with each of its steps.'),
 ('order','common',2406,'Forsworn Monk',None,'A monk who broke his vows and was buried with his brothers. His fists are like iron.'),
 ('order','second',2408,'Forsworn Mystic',None,'A mystic in grey robes. The air around him crackles.'),
 ('order','guard',2435,'Forsworn Blade',None,'The best fighter of his order, and the first to betray it.'),
 ('order','boss',2440,'Forsworn Abbot',None,'He led his order down here, away from the light. He is not glad about visitors.'),
]
# what they say: when they have killed somebody, when they attack (%s: the player); stone doesn't speak
SAY={'Pale Wight':('Cold... at last.','Warm blood, %s!'),'Crypt Warden':('The gate holds.','None shall pass, %s.'),'Hollow King':('Kneel among my dead.','You brought me a soul, %s. I will have yours as well.'),
 'Forsworn Monk':('Silence again.','You should not have come down, %s.'),'Forsworn Mystic':('Ash and quiet.','Burn, %s!'),'Forsworn Blade':('Too slow.','Show me your guard, %s.'),
 'Forsworn Abbot':('Be buried with us.','The light lied to us, %s. It lies to you, too.')}
for theme,role,src,name,spr,desc in LIST:
    t=A.monster(src,name,None,0,0,items=(),desc=desc,sprite=spr or A.tc(src)['sprite'],group=GROUP,pct=100,place=False)
    f=A.tc(t); d=list(f['data']); d[29]=d[30]=0
    A.W.apply([{'op':'ctempset','t':t,'fields':{'worn':[0]*20,'item':[0]*40,'citem':0,'gold':0,'data':d,'x':0,'y':0},'text':list(SAY.get(name,('','')))+['']*8,'respawn':False}],name)
    f=A.tc(t); assert not f['flags']&0x10 and not any(f['worn']) and not any(f['item']),name
    s+='monster %s %s %d\n'%(theme,role,t); print(t,theme,role,name,'sprite',f['sprite'],'flags %x'%f['flags'],'class',f['class'])
open(p,'w').write(s); print(A.W.save())
