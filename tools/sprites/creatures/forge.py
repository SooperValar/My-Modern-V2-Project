"""The Golem Foundry's creatures as old clockwork automatons (Cody, Dec 29), for Sprite Studio."""
import sys; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from beasts import *
def disc(n,bone,m,z,rad,back,th=5,off=0):      # a wheel standing upright behind (back<0) or before the body, seen from behind / front
    import math; R=[]
    for i in range(-4,5):
        t=i/4; R.append((z+t*rad/1.5, max(3,rad*math.sqrt(max(0,1-t*t))), th, th))
    return B(n,bone,'middle',m,R,(back,0),0,(0,0))
_=0
def auto(name,iron,dark,brass,extra=(),bones={},mats=(),chest=1.0,face=True,plates='skin'):
    f=copy.deepcopy(merc); f['name']=name; f['worn']=[]
    f.update(shoulder=80,neck=8,head=54,thigh=106,shin=116,upper_arm=80,forearm=87,hip=34,torso=154); f.update(bones)
    f['materials']=[['skin']+iron,['dark']+dark,['band']+brass,['glow',255,120,24,112,20,0,1],['hot',255,132,30,116,20,0,1]]+list(mats)
    c=lambda R:[(z,)+tuple(round(v*chest) for v in q) for z,*q in R]
    f['parts']=[
     # hips and a bare spine with two rods, so the waist is open
     B('Pelvis','hips','middle','skin',[(-22,26,26,28),(-6,46,32,34),(8,40,28,30)],sq=30),B('Hip ball','thigh','both','band',[(-14,15,17,17),(10,15,17,17)],sq=0,b=(5,5)),
     B('Spine','torso','middle','dark',[(-4,13,14,16),(48,13,14,16)],sq=20),B('Rod','torso','both','band',[(-4,6,7,7),(46,6,7,7)],(8,27),0,(0,0)),
     B('Breast','torso','middle',plates,c([(34,34,28,32),(46,60,44,44),(66,76,52,52),(84,72,44,48),(98,40,28,34)]),sq=22,b=(5,8)),B('Hem','torso','middle','band',c([(38,48,38,40),(45,60,46,46)]),sq=24,b=(0,0)),
     # limbs: plates over thin dark shafts, brass balls in the joints
     B('Shaft','thigh','both','dark',[(0,11,12,12),(106,11,12,12)],sq=0),B('Thigh','thigh','both','skin',[(16,22,25,27),(44,27,29,30),(78,20,22,23)],sq=20,b=(4,2)),B('Knee','thigh','both','band',[(94,16,19,17),(106,16,19,17)],sq=0,b=(5,5)),
     B('Shin shaft','shin','both','dark',[(0,10,11,11),(110,10,11,11)],sq=0),B('Calf','shin','both','skin',[(14,20,24,22),(46,27,29,32),(92,23,25,28)],sq=25,b=(4,2)),B('Anklet','shin','both','band',[(84,27,29,32),(94,27,29,32)],sq=25,b=(0,0)),B('Foot','foot','both','skin',[(-26,24,26,17),(40,28,28,18),(110,18,12,10)],sq=30),
     B('Shoulder','upper arm','both',plates,[(-26,22,26,26),(-4,37,39,39),(20,36,38,38),(34,28,31,31)],(0,6),15,(7,2)),B('Shoulder rim','upper arm','both','band',[(20,38,40,40),(28,35,38,38)],(0,6),15,(0,0)),
     B('Arm shaft','upper arm','both','dark',[(20,12,13,13),(104,12,13,13)],sq=0),B('Elbow','upper arm','both','band',[(92,16,18,18),(106,16,18,18)],sq=0,b=(5,5)),
     B('Forearm','forearm','both','skin',[(10,21,24,24),(48,28,31,31),(90,24,27,27)],sq=25,b=(4,2)),B('Wrist','forearm','both','band',[(80,28,31,31),(90,28,31,31)],sq=25,b=(0,0)),
     B('Palm','hand','both','dark',[(0,20,24,24),(70,22,25,24)],sq=30),B('Finger in','hand','both','skin',[(60,8,10,10),(135,6,8,8)],(8,-10),20,(1,1)),B('Finger out','hand','both','skin',[(60,8,10,10),(135,6,8,8)],(8,12),20,(1,1)),B('Thumb','hand','both','skin',[(30,8,8,8),(120,6,6,6)],(24,0),20,(1,1)),
     B('Neck','neck','middle','dark',[(-60,13,14,14),(140,13,14,14)],sq=0),
     B('Head','head','middle','skin',[(0,24,28,26),(30,33,34,33),(62,33,32,33),(92,20,18,21)],sq=16,b=(4,8)),B('Jaw','head','middle','band',[(-8,20,32,8),(14,26,36,8)],sq=30,b=(2,0)),B('Comb','head','middle','band',[(70,4,34,36),(98,4,22,26),(114,3,6,8)],sq=30,b=(0,0))]
    if face: f['parts']+=[B('Eye hole','head','both','dark',[(34,12,8,0),(60,12,8,0)],(29,14),0,(2,2)),B('Eyes','head','both','glow',[(40,8,8,0),(56,8,8,0)],(32,14),0,(1,1))]
    f['parts']+=list(extra); write(f)
def door(r=30,z=64,fr=50,m='hot'):       # the round furnace door in the chest: a brass ring, fire behind it, one bar across
    return [disc('Door rim','torso','band',z,r+10,fr-2,8),disc('Door fire','torso',m,z,r,fr+2,8),B('Door bar','torso','middle','dark',[(z-r/1.5,4,8,0),(z+r/1.5,4,8,0)],(fr+4,0),40,(0,0)),B('Door bar across','torso','middle','dark',[(z-2,r,8,0),(z+2,r,8,0)],(fr+4,0),40,(0,0))]
def wheel(r=40,z=66,back=-58):         # the winding wheel on the back
    return [B('Axle','torso','middle','dark',[(z-6,10,6,14),(z+6,10,6,14)],(back+8,0),0),disc('Wheel','torso','band',z,r,back-4,5),disc('Wheel in','torso','dark',z,r-12,back-6,5),disc('Hub','torso','band',z,11,back-9,6),
            B('Spoke','torso','middle','band',[(z-(r-6)/1.5,4,5,5),(z+(r-6)/1.5,4,5,5)],(back-8,0),30,(0,0)),B('Spoke across','torso','middle','band',[(z-2.5,r-6,5,5),(z+2.5,r-6,5,5)],(back-8,0),30,(0,0))]
def fixint(o):
    return [fixint(x) for x in o] if isinstance(o,list) else (round(o) if isinstance(o,float) else o)
def hammer(m,h,s=1.0,L=100): return [B('Handle','weapon','right',h,[(-30,7,7,7),(L,7,7,7)],(2,-6),10,(0,0)),B('Hammer head','weapon','right',m,[(L-14*s,18*s,40*s,40*s),(L+8*s,18*s,40*s,40*s)],(2,-6),70,(3,3)),B('Hammer band','weapon','right','band',[(L-15*s,20*s,10*s,10*s),(L+9*s,20*s,10*s,10*s)],(2,-6),70,(3,3))]
_w=write
def write(f): f['parts']=fixint(f['parts']); _w(f)
IRON=[92,98,112,24,62,44,10,20]; DARK=[44,42,46,28,52,16,6]; BRASS=[196,146,62,28,62,50,12]
if __name__=='__main__':
    auto('Iron Golem',IRON,DARK,BRASS,door()+wheel())
    auto('Iron Golem hammer',[128,88,62,24,64,30,8,28],DARK,[150,150,160,26,60,50,12],door()+wheel()+hammer('band','dark',.95,88))
    auto('Iron Golem unfinished',[72,74,84,26,64,22,6,32],DARK,[112,106,104,26,60,30,8],door(24)+[
       B('Hot arm','forearm','left','glow',[(8,22,25,25),(48,30,33,33),(92,25,28,28)],sq=25,b=(4,2)),B('Hot core','forearm','left','hot',[(30,24,34,20),(66,24,34,20)],sq=25,b=(6,6)),B('Hot hand','hand','left','hot',[(0,21,25,25),(70,23,26,25),(150,12,14,14)],sq=30)])
    auto('Forgemaster',[156,70,38,38,64,30,8,22],[70,34,26,40,50,12,6],[232,160,62,40,62,46,12],door(26,70)+wheel(44)+[
       B('Apron','hips','middle','apron',[(-104,30,40,0),(-50,38,40,0),(6,42,38,0)],sq=30,b=(0,0)),B('Apron belt','torso','middle','dark',[(-10,46,38,38),(0,46,38,38)],sq=30,b=(0,0)),
       B('Beard','head','middle','iron',[(-66,8,30,0),(-34,20,40,0),(8,27,38,0)],(6,0),30,(3,0)),B('Brow','head','middle','iron',[(64,36,40,36),(76,36,40,36)],sq=20,b=(0,0))]+hammer('iron','apron',1.25,92),
       bones=dict(shoulder=88,torso=160),chest=1.1,mats=[['apron',98,66,44,30,66,6,5,12],['iron',92,96,108,24,62,50,12]])
    auto('Brass Colossus',[198,146,54,26,60,54,13],[84,56,28,28,56,20,8],[250,212,120,30,60,60,16],door(34,68,56)+wheel(50,66,-64)+[
       B('Crown','head','middle','band',[(64,36,37,36),(76,36,37,36)],sq=16,b=(0,0))]+[B('Crown point %s'%n,'head',sd,'band',[(74,7,6,6),(116,2,2,2)],o,0,(0,0)) for n,sd,o in(('front','middle',(32,0)),('back','middle',(-32,0)),('side','both',(0,32)),('corner','both',(24,24)))]+[
       B('Shoulder crest','upper arm','both','band',[(-46,6,24,24),(-16,8,38,38)],(0,8),20,(2,0))],bones=dict(shoulder=92,torso=162,neck=6),chest=1.14)
