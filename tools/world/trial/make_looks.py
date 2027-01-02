#!/usr/bin/env python3
"""The looks of the trial's themes: make_looks.py <.dat folder>   writes the "look <theme> <part> <numbers>" lines of trial.dat (again, if they are there).

The room designs are a plain cave (floor 402, rock 124); the server (trial.c, look_tile / look_things) swaps these for the theme's pieces, one of the numbers
at random. With "hide walls" the client draws the picture after an object's own (number + 1), so each one here needs a fitting one. Parts: floor; aisle (the floor from opening to opening); wall; web (webbed walls, 3 of 10); weave (walls that take turns, for bricks that fit
together); pillar (a small block of rock that stands alone); rubble; light (a template); flat (lies about); bones (1: the piles drawn into a design stay); north / east / corner (hangs on the two walls whose
inner side one sees); stand (furniture by the wall, blocks); rug (nw n ne w e sw s se, then the middle); door (what seals the boss hall)."""
import os,sys
p=os.path.join(sys.argv[1],'trial.dat'); s=[l for l in open(p).read().split('\n') if l and not l.startswith('look ')]
r=lambda a,n=4:list(range(a,a+n))
LOOKS={
 'dead':dict(floor=r(37060),wall=r(36040),web=r(39039,3),rubble=[36048],flat=[39302,39303],north=[624],east=[620],corner=[39300],bones=[1],door=r(36050)),      # a crypt; no graves (Cody: they look as if one could loot them)
 'guardians':dict(floor=[144],aisle=r(37050),weave=[100,104],pillar=[106],rubble=[36018],door=r(36040)),                                                            # a temple hall like the one above
 'order':dict(floor=r(37010),wall=r(36050),rubble=[38477],light=[1055],north=[44573],east=[44575],stand=[38469,38469,38467,38471],
              rug=[523,524,525,530,526,529,528,527,520,521,522],door=r(36040)),                                                                                   # a hidden monastery
}
for t,parts in LOOKS.items():
    for k,v in parts.items(): s.append('look %s %s %s'%(t,k,' '.join(map(str,v))))
open(p,'w').write('\n'.join(s)+'\n'); print(len(LOOKS),'looks')
