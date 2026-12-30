"""before_live.py <.dat>: who and what (players, graves, loose things) is inside the areas about to be rebuilt."""
import sys,os,struct,collections
sys.path[:0]=[os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')]
from arealib import *
A=Area(sys.argv[1],seed=1); W=A.W; me=A.me
B=lambda x,y:299<=x<=403 and 757<=y<=862 or 356<=x<=574 and 853<=y<=1006
for c in range(1,me.MAXCHARS):
    o=c*me.CHAR_SIZE
    if not W.char[o]: continue
    x,y=struct.unpack_from('<hh',W.char,o+me.C_X); f=struct.unpack_from('<Q',W.char,o+me.C_FLAGS)[0]; t=struct.unpack_from('<H',W.char,o+me.C_TEMP)[0]
    if B(x,y) and not(t and W.tchar[t*me.CHAR_SIZE]): print('not a monster:',c,me.cstr(W.char[o+1:o+41]),x,y,hex(f),'used',W.char[o])
n=collections.Counter()
for x in range(299,575):
    for y in range(757,1007):
        if B(x,y):
            t=W.tile(x,y)
            if t[4]: n[me.cstr(W.item[t[4]*me.ITEM_SIZE+1:t[4]*me.ITEM_SIZE+41])]+=1
            if t[2]: o=t[2]*me.CHAR_SIZE; n['CHAR '+me.cstr(W.char[o+1:o+41])]+=1
print(dict(n))
