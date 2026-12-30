"""Bigger Barrow Hills and Drowned Village: the plan's shapes (Dec 29). x = row (south), y = column (east)."""
import math,random
ell=lambda x,y,cx,cy,rx,ry,w=0.0:((x-cx)/rx)**2+((y-cy)/ry)**2<=1.0+w*math.sin(x*1.3+y*.9)
def line(pts,w=1,wob=0):
    s=set()
    for (x0,y0),(x1,y1) in zip(pts,pts[1:]):
        n=max(abs(x1-x0),abs(y1-y0),1)
        for i in range(n+1):
            t=i/n; o=wob*math.sin((x0+y0)*.3+i/6.0)*math.sin(math.pi*t); x=x0+(x1-x0)*t; y=y0+(y1-y0)*t; L=math.hypot(x1-x0,y1-y0) or 1; x+=o*(y1-y0)/L; y-=o*(x1-x0)/L
            for a in range(-w,w+1):
                for b in range(-w,w+1):
                    if a*a+b*b<=w*w+1: s.add((round(x)+a,round(y)+b))
    return s
# ------------------------------------------------ Barrow Hills: was 320-403 x 768-852
BX=(300,403); BY=(759,861)
def barrow_edge(x,y): return min(x-BX[0]-2*math.sin(y/7.0)-1.5*math.sin(y/3.1), y-BY[0]-2*math.sin(x/6.0)-1.2*math.sin(x/2.7), BY[1]-y-2*math.sin(x/8.0+1)-1.2*math.sin(x/3.3))
KING=(318,810,11,13); SCRIBE=(334,775,7,8)
SMALL=[(387,775,4,5),(394,831,4,5),(374,849,5,4),(350,845,4,5),(311,777,4,4),(380,815,4,4)]; MEDIUM=[(325,846,6,6),(364,784,6,6)]
CIRCLE=(359,811)
BROAD=line([(403,801),(385,801),(368,808)],1,2); BTRAIL=line([(359,811),(344,808),(329,810)],1,2)|line([(372,806),(364,790)],0,1)|line([(359,811),(350,794),(341,777)],0,3)|line([(359,813),(344,830),(331,845)],0,3)|line([(368,810),(372,830),(374,845)],0,3)
# ------------------------------------------------ the Drowned Village split in three: bog, village, temple. Was one, 416-504 x 850-950
VX=(356,574); VY=(850,1006); w1=lambda t:1.5*math.sin(t/5.0)+1.1*math.sin(t/2.3)
shore=lambda x:977+round(3*math.sin(x/9.0)+1.8*math.sin(x/3.7))
def rr(x,y,x0,x1,y0,y1,r):          # how far inside a box with round corners
    cx=min(max(x,x0+r),x1-r); cy=min(max(y,y0+r),y1-r); d=math.hypot(x-cx,y-cy); return r-d if d>0 else min(x-x0,x1-x,y-y0,y1-y)
def e_village(x,y): return min(x-417,503-x)+w1(y)*.8 if y<872 else min(rr(x,y,417,503,840,1030,10),99)+w1(x+y)*.6
def e_bog(x,y): return rr(x,y,358,416,878,990,20)+w1(x+y*.7)
def e_temple(x,y): return rr(x,y,504,572,872,988,22)+w1(x*.8+y)
GATES=line([(424,926),(411,930)],1)|line([(496,924),(510,926)],1)          # the ways from the village into the bog and down to the temple
POND=[(372,905,9,13),(392,898,8,10),(384,938,13,17),(400,962,9,13),(372,968,9,12),(400,925,6,8)]; ISLE=(384,940,8,10); HUT=(381,937,387,943)
CAUSE=line([(411,930),(411,946),(410,963),(396,979),(380,982),(365,973),(367,950),(362,931),(364,913),(368,890)],1,1)|line([(424,926),(408,931),(398,936),(384,940)],1,2)|line([(408,931),(396,912),(384,900),(368,890)],0,3)|line([(398,936),(394,950),(386,964),(374,980)],0,3)
WRECK=(486,974); PIER=line([(446,966),(446,994)],1,0)
VROAD=line([(449,850),(450,872),(447,900),(450,930),(446,966)],1,2)|line([(449,926),(424,926)],1,2)|line([(450,924),(476,922),(500,925)],1,2)|line([(448,890),(474,888),(476,922)],0,3)|line([(448,892),(430,896),(430,926)],0,3)|line([(476,922),(484,950),(486,966)],0,2)
HOUSES=[(433,860,440,868),(456,862,463,870),(470,868,477,876),(424,876,431,884),(457,880,464,888),(437,880,444,888),(480,888,487,896),(464,898,471,907),(434,902,441,911),(420,904,426,912),(455,908,462,916),(434,932,441,940),(456,934,463,942),(422,942,429,950),(470,936,477,945),(436,950,442,958),(458,952,465,961),(488,934,495,942)]
# the temple: a flooded basin with an avenue of columns, a great hall, two side chapels; dry ledges to breathe on
BASIN=(541,931,25,46); LEDGES=[(533,902,3,4),(552,900,3,4),(530,948,3,5),(556,955,3,4)]
HALL=(530,915,552,950); APSE=(541,951,7,7); SIDE=[(516,927,524,937),(558,922,566,932)]; TGATE=(540,541,542); LANE=line([(508,925),(518,914),(526,900),(541,898),(541,915)],1,0)
COLS=[(x,y) for x in(535,547) for y in range(919,948,4)]+[(537,y) for y in(903,908)]+[(545,y) for y in(903,908)]
