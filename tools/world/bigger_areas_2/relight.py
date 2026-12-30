"""relight.py <map.dat> <map.dat after `server light`>: takes over the light numbers, only inside the Deep Quarry's caves."""
import sys,struct
a=bytearray(open(sys.argv[1],'rb').read()); b=open(sys.argv[2],'rb').read(); n=0
for y in range(706,797):
    for x in range(576,655):
        i=(x+y*1024)*28; p=struct.unpack_from('<HHIIIHhQ',a,i); q=struct.unpack_from('<HHIIIHhQ',b,i)
        if not(p[7]&4 and (p[0]==402 or 35800<=p[0]<=35803) or p[1]==124): continue
        assert p[:5]==q[:5] and p[7]==q[7],(x,y)
        if p[5:7]!=q[5:7]: struct.pack_into('<HHIIIHhQ',a,i,*p[:5],q[5],q[6],p[7]); n+=1
open(sys.argv[1],'wb').write(a); print('light set on',n,'tiles')
