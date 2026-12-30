"""What kind of ground every tile of the plan is (used by the pictures, guard.py and build.py)."""
import random,math
from layout import *
rnd=random.Random(3); N={(x,y):rnd.random() for x in range(270,600) for y in range(740,1024)}
DOORS={(329,809),(329,810),(329,811),(328,810),(328,809),(328,811)}|{(x,y) for x in(339,340,341) for y in(775,776)}|{(331,846),(330,846),(329,846),(364,790),(364,789),(364,788)}|{(391,775),(390,775),(389,775),(394,826),(394,827),(394,828),(374,845),(374,846),(374,847),(354,845),(353,845),(352,845),(315,777),(314,777),(313,777),(384,815),(383,815),(382,815)}
def tomb(x,y,b):
    if (x,y) in DOORS: return 'tomb'
    if ell(x,y,*b): return 'tomb' if ell(x,y,b[0],b[1],b[2]-1.3,b[3]-1.3) else 'wall'
def new_barrow(x,y):
    if x>403 or not(BY[0]<=y<=BY[1]) or x<BX[0]: return None
    e=barrow_edge(x,y)
    if y>850: e=min(e,403-x+.9)
    if e<0: return 'void'
    if (x,y) in BROAD|BTRAIL and not any(ell(x,y,*b) and not ell(x,y,b[0],b[1],b[2]-1.3,b[3]-1.3) for b in ()): return 'path'
    for b in [KING,SCRIBE]+SMALL+MEDIUM:
        k=tomb(x,y,b)
        if b is KING and k=='tomb' and x==319 and y not in(809,810,811): return 'wall'      # guards in front, the king alone behind
        if k: return k
    if e<3: return 'tree' if N[x,y]<.92 else 'grass'
    for k in range(12):
        a=k*math.pi/6+.2
        if (x,y)==(round(CIRCLE[0]+7*math.sin(a)),round(CIRCLE[1]+7*math.cos(a))): return 'stone'
    return 'tree' if N[x,y]<.035 else 'grass'
pr=random.Random(5); POOLS=[]
def near(b,x,y,p): return b[0]-p<=x<=b[2]+p and b[1]-p<=y<=b[3]+p
while len(POOLS)<78:
    a,b=pr.randint(422,498),pr.randint(856,964)
    if e_village(a,b)<5 or any(near(h,a,b,1) and pr.random()<.25 for h in HOUSES): continue
    POOLS.append((a,b,pr.uniform(2,5)*(1+(b-900)/160),pr.uniform(2.2,6.5)*(1+(b-900)/160)))
BPOOLS=[(pr.randint(362,412),pr.randint(884,984),pr.uniform(2,5),pr.uniform(2,6)) for _ in range(34)]
MUDS=[(pr.randint(360,500),pr.randint(856,984),pr.uniform(1.5,4),pr.uniform(1.5,4.5)) for _ in range(90)]
def new_village(x,y):
    if y<850 or y>1006 or not 356<=x<=574: return None
    ev,eb,et=e_village(x,y),e_bog(x,y),e_temple(x,y); gate=(x,y) in GATES
    if eb>=0 and x<=416 and (ev<0 or eb>=ev):
        if near(HUT,x,y,0): return 'wall' if (x in(381,387) or y in(937,943)) and (x,y)!=(387,940) else 'wood'
        if (x,y) in CAUSE or gate: return 'mud'
        if eb<3: return 'tree' if N[x,y]<.92 else 'marsh'
        if ell(x,y,*ISLE,.2): return 'marsh'
        if any(ell(x,y,*p,.25) for p in POND+BPOOLS): return 'water'
        return 'tree' if N[x,y]<.10 else 'mud' if any(ell(x,y,*p,.3) for p in MUDS) or N[x,y]>.8 else 'marsh'
    if et>=0 and x>=504 and (ev<0 or et>=ev):
        if any((x,y)==c for c in COLS): return 'stone'
        inh=near(HALL,x,y,0); ap=ell(x,y,*APSE) and y>950
        if inh and (x in(530,552) or y in(915,950)) and not(y==915 and x in TGATE) and not(y==950 and 537<=x<=545): return 'wall'
        if ap and not ell(x,y,541,951,5.8,5.8): return 'wall'
        for k,h in enumerate(SIDE):
            if near(h,x,y,0) and (x in(h[0],h[2]) or y in(h[1],h[3])) and not((x==h[2] if k==0 else x==h[0]) and abs(y-(h[1]+h[3])//2)<=1): return 'wall'
        if (x,y) in LANE or gate: return 'flood' if x>510 else 'path'
        if any(ell(x,y,*p) for p in LEDGES) and not inh: return 'sand'
        if ell(x,y,*BASIN,.05) or inh or ap or any(near(h,x,y,0) for h in SIDE): return 'flood'
        if et<3: return 'tree' if N[x,y]<.92 else 'marsh'
        if ell(x,y,BASIN[0],BASIN[1],BASIN[2]+4,BASIN[3]+5,.05): return 'sand'
        return 'tree' if N[x,y]<.05 else 'marsh'
    if ev<0 or x<414 or x>506: return 'void'
    if ell(x,y,WRECK[0],WRECK[1],3.4,8.5): return 'wood'
    if (x,y) in PIER and y>968: return 'wood'
    if y>=shore(x): return 'deep'
    if gate or (x,y) in VROAD: return 'path'
    if y>=shore(x)-6-round(2*math.sin(x/5.0)): return 'sand'
    if ev<3: return 'tree' if N[x,y]<.92 else 'marsh'
    h=next((h for h in HOUSES if near(h,x,y,0)),None)
    if h and (x in(h[0],h[2]) or y in(h[1],h[3])) and N[x,y]<.55: return 'wall'
    if any(ell(x,y,*p,.25) for p in POOLS): return 'water'
    if h: return 'wood'
    if any(ell(x,y,*p,.3) for p in MUDS): return 'mud'
    return 'tree' if N[x,y]<.04 else 'marsh'

def kind(x,y):
    if x<=403 and y<=861: return new_barrow(x,y) or 'void'
    q=new_village(x,y) if y>=850 and x>=356 else None
    if (q or 'void') in('void','tree') and 860<=y and (x,y) in GATES|VROAD|CAUSE: return 'path' if x>=415 else 'mud'
    if (q or 'void')=='void' and 864<=y<=985 and (413<=x<=420 or 499<=x<=508): return 'tree'          # the belts between the three parts are closed
    return q or 'void'
hall=lambda x,y:(near(HALL,x,y,0) or (ell(x,y,*APSE) and y>950) or any(near(h,x,y,0) for h in SIDE)) and x>504
house=lambda x,y:next((i for i,h in enumerate(HOUSES) if near(h,x,y,0)),1)
def belt(x,y):
    if x<=403 and y<=861: return min(barrow_edge(x,y),403-x+.9 if y>850 else 99)<3
    return max(e_village(x,y) if 417<=x<=503 else -9,e_bog(x,y) if x<=416 else -9,e_temple(x,y) if x>=504 else -9)<3
