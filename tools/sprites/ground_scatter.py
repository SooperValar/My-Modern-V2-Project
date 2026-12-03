#!/usr/bin/env python3
"""Ground overhaul step 2 (Dec 2): small things lying on the ground, drawn by the Godot client on plain ground tiles with
nothing on them (GroundScatter in the client picks one from a hash of the tile's map position, so it is the same for
everyone; walkable, not in the map). 32 x 32 like a floor, magenta background, kept inside the floor diamond (rows
17-31) so nothing reaches into the next tile; each variant sits in a different spot of the tile.

    ground_scatter.py <output folder, e.g. Client/GFX>

Sprites: grass tufts 40320-40327, marsh tufts 40344-40347. (Dec 2, Cody: the tufts are fine, the flowers, pebbles,
mushrooms, leaves, lily pads and path stones looked horrible: dropped; their numbers 40328-40343 and 40348-40359 are free
again. The drawing functions stay here for a better second try.)"""
import os, random, sys
from PIL import Image, ImageDraw

MAGENTA = (255, 0, 255, 255)
FIRST = 40320


def inside(x, y, margin=1.5):
    return abs((x + 0.5 - 16) / 16) + abs((y - 24) / 8) <= 1 - margin / 8


def spot(rnd):
    while True:
        x = rnd.randint(8, 23); y = rnd.randint(21, 28)
        if inside(x, y, 3): return x, y


def canvas():
    im = Image.new('RGBA', (32, 32), MAGENTA)
    return im, ImageDraw.Draw(im)


def put(d, x, y, colour):
    if inside(x, y, 0.5): d.point((x, y), fill=colour)


def blades(d, rnd, cx, cy, count, colours, height=(3, 5)):
    for _ in range(count):
        bx = cx + rnd.randint(-3, 3); h = rnd.randint(*height); lean = rnd.choice((-1, 0, 0, 1))
        colour = rnd.choice(colours)
        for k in range(h):
            put(d, bx + (lean if k >= h // 2 else 0), cy - k, colour)


def grass_tuft(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    blades(d, rnd, cx, cy, rnd.randint(5, 7), [(70, 150, 40), (96, 172, 56), (44, 112, 28)])
    return im


def flowers(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    petal = [(240, 214, 70), (244, 244, 236), (180, 124, 210), (222, 92, 82)][seed % 4]
    for _ in range(rnd.randint(2, 4)):
        bx = cx + rnd.randint(-4, 4); by = cy + rnd.randint(-1, 1); h = rnd.randint(2, 3)
        for k in range(h): put(d, bx, by - k, (60, 120, 36))
        for px, py in ((0, -h - 1), (-1, -h), (1, -h), (0, -h + 1)): put(d, bx + px, by + py, petal)
        put(d, bx, by - h, (250, 230, 120) if petal != (240, 214, 70) else (200, 130, 40))
    return im


def pebbles(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    for _ in range(rnd.randint(2, 3)):
        bx = cx + rnd.randint(-4, 4); by = cy + rnd.randint(-1, 2); w = rnd.randint(1, 2)
        grey = rnd.choice([(128, 124, 116), (110, 106, 100), (146, 140, 128)])
        for x in range(bx - w, bx + w + 1): put(d, x, by, grey); put(d, x, by + 1, tuple(int(c * 0.75) for c in grey))
        put(d, bx - w + 1, by, tuple(min(255, int(c * 1.3)) for c in grey))
    return im


def mushrooms(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    cap = [(176, 96, 56), (200, 190, 160), (150, 60, 50), (190, 140, 80)][seed % 4]
    for _ in range(rnd.randint(1, 3)):
        bx = cx + rnd.randint(-3, 3); by = cy + rnd.randint(-1, 1)
        put(d, bx, by, (222, 212, 190)); put(d, bx, by - 1, (222, 212, 190))
        for x in (bx - 1, bx, bx + 1): put(d, x, by - 2, cap)
        put(d, bx, by - 3, cap); put(d, bx - 1, by - 2, tuple(min(255, int(c * 1.25)) for c in cap))
    return im


def marsh_tuft(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    blades(d, rnd, cx, cy, rnd.randint(5, 8), [(120, 132, 60), (140, 150, 74), (96, 100, 44), (150, 120, 70)], (3, 6))
    return im


def leaves(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    for _ in range(rnd.randint(3, 5)):
        bx = cx + rnd.randint(-5, 5); by = cy + rnd.randint(-2, 2)
        colour = rnd.choice([(176, 124, 52), (154, 92, 40), (196, 156, 64), (140, 70, 34)])
        put(d, bx, by, colour); put(d, bx + 1, by, colour)
    return im


def lily_pad(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    for _ in range(rnd.randint(1, 2)):
        bx = cx + rnd.randint(-3, 3); by = cy + rnd.randint(-1, 1)
        d.ellipse((bx - 3, by - 1, bx + 3, by + 1), fill=(66, 110, 50))
        put(d, bx + 2, by, (32, 56, 50)); put(d, bx - 1, by - 1, (96, 146, 70))
        if rnd.random() < 0.4: put(d, bx, by - 1, (236, 206, 222)); put(d, bx, by - 2, (250, 236, 244))
    return im


def path_stones(seed):
    rnd = random.Random(seed); im, d = canvas(); cx, cy = spot(rnd)
    for _ in range(rnd.randint(1, 2)):
        bx = cx + rnd.randint(-4, 4); by = cy + rnd.randint(-1, 1); w = rnd.randint(2, 3)
        colour = rnd.choice([(170, 140, 104), (150, 130, 110), (186, 160, 124)])
        for x in range(bx - w, bx + w + 1):
            put(d, x, by, colour)
            if abs(x - bx) < w: put(d, x, by - 1, tuple(min(255, int(c * 1.12)) for c in colour))
        for x in range(bx - w + 1, bx + w): put(d, x, by + 1, tuple(int(c * 0.72) for c in colour))
    return im


SETS = [(grass_tuft, 40320, 8), (marsh_tuft, 40344, 4)]

if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    for make, first, count in SETS:
        for number in range(first, first + count):
            make((number - first) * 7919 + number).save(os.path.join(out, '%d.png' % number))
        print('made', first, '-', first + count - 1)
