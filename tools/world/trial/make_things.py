#!/usr/bin/env python3
"""What rises in the boss hall when the boss is dead: MAPEDIT=<mapedit.py> make_things.py <.dat folder>   on a stopped game's world, after build_rooms.py.
The pole (green, blue, purple), the altar and the portal home, the chests of the wrong turns: item driver 79 (trial.c, use_trial_thing), data[0] says which; the rune: driver 80 (altar.c). Adds "thing <name> <template>" to trial.dat."""
import sys,os
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(HERE,'..')]
from arealib import *
A=Area(sys.argv[1]); p=os.path.join(sys.argv[1],'trial.dat'); s=open(p).read(); assert '\nthing ' not in s,'made already'
RUNE=44569      # + 0 fighting, 1 defense, 2 magic, 3 healing (tools/sprites/runes)
LIST=[('green','Green Pole',1012,'A green pole, warm to the touch. Use it to receive your reward for passing the trial.'),
 ('blue','Blue Pole',1019,'A blue pole that hums softly. The trial was generous today. Use it to receive your reward.'),
 ('purple','Purple Pole',1144,'A purple pole. Few have ever seen one. Use it to receive your reward.'),
 ('altar','Altar of Souls',16813,'An altar older than the temple above. What you have earned waits for you here.'),
 ('portal','Portal to the Shrine',906,'A portal back to the shrine. Use it when you are done here.')]
for k,(key,name,spr,desc) in enumerate(LIST):
    t=A.item(603,name,desc,driver=79,data=[k+1]+[0]*9,sprite=[spr,0],light=[60 if key!='portal' else 25,0]); s+='thing %s %d\n'%(key,t); print(t,key,name)
t=A.item(2000,'Old Chest','A chest that has stood here for a long time. Use it to see what is in it.',driver=79,data=[6]+[0]*9); s+='thing chest %d\n'%t; print(t,'chest')
t=A.item(1146,'Rune','A rune from the trial.',driver=80,data=[0]*10,sprite=[RUNE,0],value=0,placement=0); s+='thing rune %d\n'%t; print(t,'rune')
open(p,'w').write(s); print(A.W.save())
