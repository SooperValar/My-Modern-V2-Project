#!/usr/bin/env python3
"""The trial's shrine (driver 78): MAPEDIT=<mapedit.py> place_shrine.py <.dat folder> x y   on a stopped game's world. The place in Aston is still open (Dec 31)."""
import sys,os
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(HERE,'..')]
from arealib import *
A=Area(sys.argv[1]); x,y=int(sys.argv[2]),int(sys.argv[3])
t=A.item(603,'Shrine of the Trial','An old shrine of pure gold. A cold breath rises from the ground below it. It seems to wait for a soul.',driver=78,data=[0]*10)
A.op(op='place',x=x,y=y,t=t,fresh=1); A.run('shrine'); print('shrine template',t,'at',x,y); print(A.W.save())
