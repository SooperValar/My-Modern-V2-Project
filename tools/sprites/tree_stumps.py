#!/usr/bin/env python3
"""Hide-mode stumps for MyV2's own trees (Dec 2): each tree 38100-38163 gets its own stump at sprite + 500 (38600-38663),
cut from its own trunk so it keeps the tree's trunk width, bark colour and place on the tile: the grass tuft at the foot,
the trunk's columns only (leaves dropped) up to 4 + trunk width pixels (+2 for dead trees), a light cut ring on top.
The Godot client draws them in hide mode (MapSpriteRules.LowSprite).   tree_stumps.py <output folder, e.g. Client/GFX>
Reads the trees from $MYV2_GFX (default ~/mnt/MyV2/Client/GFX)."""
import sys, os
from PIL import Image
G = os.environ.get('MYV2_GFX', os.path.expanduser('~/mnt/MyV2/Client/GFX')); OUT = sys.argv[1]
TREES = list(range(38100, 38112)) + list(range(38120, 38124)) + list(range(38130, 38134)) + list(range(38140, 38144)) + list(range(38150, 38158)) + list(range(38160, 38164))
MAG = (255, 0, 255, 255)
def isbg(p): return p[3] == 0 or (p[0] > 235 and p[1] < 25 and p[2] > 235)
def green(p): return p[1] > p[0] + 8 and p[1] >= p[2]
for t in TREES:
    im = Image.open(os.path.join(G, '%d.png' % t)).convert('RGBA'); px = im.load(); W, H = im.size
    b = None                                     # the trunk's foot: going up, the first row with a non-green pixel
    for y in range(H - 1, -1, -1):
        if any(not isbg(px[x, y]) and not green(px[x, y]) for x in range(W)): b = y; break
    cols = {x for y in range(b - 2, b + 1) for x in range(W) if not isbg(px[x, y]) and not green(px[x, y])}
    x0, x1 = min(cols), max(cols); w = x1 - x0 + 1
    top = b - (4 + w + (2 if t >= 38160 else 0)) + 1
    out = Image.new('RGBA', (W, H), MAG); po = out.load()
    for y in range(H):
        for x in range(W):
            p = px[x, y]
            if isbg(p): continue
            if y > b or (y >= top and x0 <= x <= x1): po[x, y] = p
    for x in range(x0, x1 + 1):
        if po[x, top] != MAG:
            po[x, top] = (196, 160, 112, 255) if x0 < x < x1 or w < 3 else (120, 88, 56, 255)
            if top + 1 <= b and w >= 4 and x0 < x < x1: po[x, top + 1] = (170, 132, 88, 255)
    out.save(os.path.join(OUT, '%d.png' % (t + 500)))
print('made', len(TREES))
