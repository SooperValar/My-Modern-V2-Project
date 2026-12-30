"""Where the monsters stand, so that a careful player wakes one or two at a time.
A monster notices a player when distance^2 x f <= 200 + 2 x Perception (do_char_can_see; undead see in the dark), with free sight, at most 12 tiles away;
f = (Stealth+20)/20 slow, (Stealth+50)/50 normal, (Stealth+100)/100 fast."""
import sys; from draw import *; import numpy as np
X0,X1,Y0,Y1=296,576,745,1010
K={}
def k(x,y):
    if (x,y) not in K: K[x,y]=plan.kind(x,y)
    return K[x,y]
blocks=lambda x,y:k(x,y) in('wall','stone') or (k(x,y)=='tree' and (N[x,y]*997%1<.6 or plan.belt(x,y)))      # living trees hide, dead ones don't
def sight(a,b):
    (x0,y0),(x1,y1)=a,b; n=max(abs(x1-x0),abs(y1-y0))
    for i in range(1,n):
        if blocks(round(x0+(x1-x0)*i/n),round(y0+(y1-y0)*i/n)): return False
    return True
def seen_from(m,R): return {(x,y) for x in range(m[0]-R,m[0]+R+1) for y in range(m[1]-R,m[1]+R+1) if (x-m[0])**2+(y-m[1])**2<=R*R and walkable(k(x,y)) and sight(m,(x,y))}
def place(zone,ok,fixed,want,R=10,most=2,home=4,seed=1,keep=11):
    """greedy: a new monster only where nobody standing anywhere would then be noticed by more than `most`"""
    r=random.Random(seed); cells=[(x,y) for x in range(zone[0],zone[1]+1) for y in range(zone[2],zone[3]+1) if ok(x,y) and walkable(k(x,y))]
    cnt={}; out=[]
    def add(m):
        for c in seen_from(m,R): cnt[c]=cnt.get(c,0)+1
    for m in fixed: add(m)
    r.shuffle(cells)
    for m in cells:
        if len(out)>=want: break
        if any(math.hypot(m[0]-a,m[1]-b)<keep for a,b in out+fixed): continue
        s=seen_from(m,R)
        if any(cnt.get(c,0)>=most for c in s): continue
        out.append(m); add(m)
    return out
def table(mobs,where,R):
    cnt={}
    for m in mobs:
        for c in seen_from(m,R): cnt[c]=cnt.get(c,0)+1
    A=[cnt.get(c,0) for c in where]; n=len(A); return {j:round(100*sum(a==j for a in A)/n,1) for j in range(max(A)+1)}
