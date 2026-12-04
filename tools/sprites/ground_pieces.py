#!/usr/bin/env python3
"""Ground overhaul (Dec 2): each ground drawn as one pattern that repeats every 4 x 4 tiles, cut into 16 floor pieces.
The Godot client shows the piece for a tile's map position: first + (x % 4) * 4 + (y % 4) (GroundKinds in the client),
so patches, blades, ruts and ripples run on across tile edges. The pattern is sampled in tile space, so the pieces join
seamlessly; the big patches are sums of sine waves with whole-number frequencies over the 4-tile period, which keeps
them from lining up with the tile grid.

    ground_pieces.py <output folder, e.g. Client/GFX> [ground ...]      (default: every ground below)
    ground_pieces.py <output folder> --atlas <client folder>           (the ground shader's atlas, sprite 40400)

Sprites (40240-40319): grass 40240-40255, marsh grass 40256-40271, path 40272-40287, marsh mud 40288-40303,
murky water 40304-40319. Each piece is 32 x 32 with the floor diamond in the bottom rows, magenta elsewhere,
like the game's own floors. Colours follow the grounds they replace (551, 35700, 35000, 35750, 35800)."""
import io, math, os, random, struct, sys
from PIL import Image

PERIOD = 4
TAU = 2 * math.pi
MAGENTA = (255, 0, 255, 255)
BIG = [(1, 0, 1), (0, 1, 1), (1, 1, .8), (1, -1, .8), (2, 1, .5), (1, 2, .5), (2, -1, .45), (1, -2, .45), (3, 1, .25), (1, 3, .25)]
MID = [(3, 2, 1), (2, 3, 1), (3, -2, .9), (2, -3, .9), (4, 1, .6), (1, 4, .6), (5, 2, .4), (2, 5, .4), (4, -3, .4)]


def cell_hash(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 2246822519) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    return ((h ^ (h >> 16)) & 0xffff) / 65535.0


_phases = {}


def waves(u, v, seed, terms):
    if (seed, id(terms)) not in _phases:
        rnd = random.Random(seed)
        _phases[(seed, id(terms))] = [rnd.random() * TAU for _ in terms]
    phases = _phases[(seed, id(terms))]
    total = sum(amp for _, _, amp in terms)
    s = sum(amp * math.sin(TAU * (a * u + b * v) / PERIOD + ph) for (a, b, amp), ph in zip(terms, phases))
    return 0.5 + 0.5 * s / total


def grain(u, v, seed, scale=24):
    """fine grain in cells of about 2 pixels (single-pixel grain shimmers while the map glides); cells wrap with the
    period, so the pieces stay seamless"""
    n = PERIOD * scale
    return cell_hash(int(u * scale) % n, int(v * scale) % n, seed)


def strokes(u, v, seed, su, sv):
    return cell_hash(int(u * su) % (PERIOD * su), int(v * sv) % (PERIOD * sv), seed)


def clamp(c):
    return tuple(max(0, min(255, int(round(x)))) for x in c) + (255,)


def scaled(c, k):
    return [c[0] * k[0], c[1] * k[1], c[2] * k[2]]


def grass(u, v):
    patch = waves(u, v, 111, BIG); worn = waves(u, v, 123, MID)
    blade = strokes(u, v, 107, 18, 36); blade2 = strokes(u, v, 108, 36, 18)
    k = 0.84 + 0.3 * patch
    c = [34 * k, 128 * k, 22 * k]
    if worn < 0.28: c = scaled(c, (1.15, 0.9, 1.1))
    if blade > 0.93 or blade2 > 0.96: c = scaled(c, (1.25, 1.1, 1.2))
    elif blade < 0.06 or blade2 < 0.03: c = scaled(c, (0.8, 0.85, 0.8))
    j = (grain(u, v, 105) - 0.5) * 6
    return clamp((c[0] + j * 0.5, c[1] + j * 1.2, c[2] + j * 0.4))


def marsh(u, v):
    patch = waves(u, v, 11, BIG); damp = waves(u, v, 23, MID)
    blade = strokes(u, v, 7, 18, 36); blade2 = strokes(u, v, 8, 36, 18)
    k = 0.86 + 0.26 * patch
    c = [96 * k, 112 * k, 50 * k]
    if damp < 0.30: c = scaled(c, (0.86, 0.9, 0.84))
    if blade > 0.93 or blade2 > 0.96: c = scaled(c, (1.12, 1.15, 1.03))
    elif blade < 0.06 or blade2 < 0.03: c = scaled(c, (0.85, 0.86, 0.82))
    j = (grain(u, v, 5) - 0.5) * 6
    return clamp((c[0] + j, c[1] + j * 1.1, c[2] + j * 0.6))


def path(u, v):
    patch = waves(u, v, 31, BIG); rut = waves(u, v, 41, MID)
    pebble = strokes(u, v, 13, 11, 11); dark = strokes(u, v, 14, 16, 16)
    k = 0.88 + 0.22 * patch
    c = [146 * k, 110 * k, 72 * k]
    if rut < 0.3: c = scaled(c, (0.88, 0.86, 0.83))
    if pebble > 0.96: c = scaled(c, (1.12, 1.11, 1.1))
    elif dark < 0.03: c = scaled(c, (0.86, 0.85, 0.83))
    j = (grain(u, v, 9) - 0.5) * 7
    return clamp((c[0] + j, c[1] + j, c[2] + j))


def mud(u, v):
    patch = waves(u, v, 51, BIG); wet = waves(u, v, 61, MID)
    k = 0.85 + 0.3 * patch
    c = [80 * k, 60 * k, 40 * k]
    if wet > 0.72: c = scaled(c, (1.18, 1.18, 1.25))
    elif wet < 0.22: c = scaled(c, (0.88, 0.86, 0.84))
    j = (grain(u, v, 3) - 0.5) * 5
    return clamp((c[0] + j, c[1] + j, c[2] + j))


def murky(u, v):
    patch = waves(u, v, 71, BIG)
    c = [30 + 14 * patch, 54 + 16 * patch, 48 + 14 * patch]
    if strokes(u + v, u - v, 83, 5, 13) > 0.975: c = [c[0] + 20, c[1] + 25, c[2] + 24]
    elif strokes(u + v, u - v, 84, 5, 13) > 0.985: c = [c[0] - 6, c[1] - 6, c[2] - 5]
    j = (grain(u, v, 4) - 0.5) * 3
    return clamp((c[0] + j, c[1] + j, c[2] + j))


GROUNDS = {'grass': (40240, grass), 'marsh': (40256, marsh), 'path': (40272, path), 'mud': (40288, mud), 'murky': (40304, murky)}


def piece(tx, ty, shade):
    """32 x 32, the game's floor diamond: rows 17-31, full width on row 24 (the shape of floor 551); screen x = 16 (x + y),
    y = 8 (x - y) per tile. The client's ground edges map pixels the same way (GroundBlend)."""
    im = Image.new('RGBA', (32, 32), MAGENTA); px = im.load()
    for py in range(17, 32):
        for pxx in range(32):
            dx = (pxx + 0.5 - 16) / 16; dy = (py - 24) / 8
            if abs(dx) + abs(dy) > 1.0 + 1e-9: continue
            u = tx + 0.5 + (dx + dy) / 2; v = ty + 0.5 + (dx - dy) / 2
            px[pxx, py] = shade(u, v)
    return im


ATLAS = 40400
TEXELS_PER_TILE = 32
# Rows of the atlas, as the client's ground ids 1, 2, 3... (GroundKinds.All in the client: keep the two in the same
# order). The first five are drawn here; the rest are the game's own floors (Dec 3), turned from screen diamonds into
# map-space squares, their variants spread over the 4 x 4 tiles, so they look as they always did.
ATLAS_ORDER = ['grass', 'marsh', 'path', 'mud', 'murky', 'dusty path', 'pale sand', 'golden sand', 'dune sand',
               'red desert', 'soft snow', 'bluish snow', 'bright snow', 'clear water', 'snowy grass', 'ash', 'cinders',
               'forest floor', 'swamp', 'dark forest', 'flower meadow', 'dark stone', 'stone ground', 'rocky ground',
               'red rock', 'cave', 'desert sand', 'dunes', 'frost']
GAME_FLOORS = {
    'dusty path': [35100, 35101, 35102, 35103],
    'pale sand': [35200, 35201, 35202, 35203],
    'golden sand': [35250, 35251, 35252, 35253],
    'dune sand': [35300, 35301, 35302, 35303],
    'red desert': [35350, 35351, 35352, 35353],
    'soft snow': [35400, 35401, 35402, 35403],
    'bluish snow': [35450, 35451, 35452, 35453],
    'bright snow': [35600, 35601, 35602, 35603],
    'clear water': [35500, 35501, 35502, 35503],
    'snowy grass': [36100, 36101, 36102, 36103],
    'ash': [37100, 37101, 37102, 37103],
    'cinders': [37104, 37105, 37106, 37107],
    'forest floor': [1118],
    'swamp': [1003, 1005, 1006, 1007],
    'dark forest': [16728],
    'flower meadow': [989],
    'dark stone': [402],
    'stone ground': [500],
    'rocky ground': list(range(950, 959)),
    'red rock': [558],
    'cave': [1014],
    'desert sand': [1002],
    'dunes': [116],
    'frost': [16670, 16671, 16672, 16673],
}


class Sprites:
    """the client's lookup order: GFX\\NNNNN.png, pnglib, gx00 (RGB565)"""
    def __init__(self, client):
        self.client = client
        self.gfx = os.path.join(client, 'GFX') if os.path.isdir(os.path.join(client, 'GFX')) else os.path.join(client, 'gfx')
        self.pidx = open(os.path.join(client, 'pnglib.idx'), 'rb').read()
        self.pdat = open(os.path.join(client, 'pnglib.dat'), 'rb').read()
        self.gidx = open(os.path.join(client, 'gx00.idx'), 'rb').read()
        self.gdat = open(os.path.join(client, 'gx00.dat'), 'rb')

    def load(self, nr):
        loose = os.path.join(self.gfx, '%05d.png' % nr)
        if os.path.exists(loose):
            return Image.open(loose).convert('RGBA')
        if nr * 4 + 4 <= len(self.pidx):
            offset = struct.unpack_from('<i', self.pidx, nr * 4)[0]
            if offset:
                return Image.open(io.BytesIO(self.pdat[offset:])).convert('RGBA')
        width, height, offset = struct.unpack_from('<3i', self.gidx, nr * 12)
        self.gdat.seek(offset)
        raw = struct.unpack('<%dH' % (width * height), self.gdat.read(width * height * 2))
        im = Image.new('RGBA', (width, height))
        im.putdata([(((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31, 255) for c in raw])
        return im


def is_key(colour):
    return colour[3] < 128 or (colour[0] > 240 and colour[1] < 20 and colour[2] > 240)


def nearest_floor_pixel(pixels, px, py):
    """some floors leave a corner pixel of the diamond as the colour key: take the closest drawn pixel instead"""
    for reach in range(4):
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                x, y = px + dx, py + dy
                if 0 <= x < 32 and 0 <= y < 32 and not is_key(pixels[x, y]):
                    return pixels[x, y][:3]
    return pixels[px, py][:3]


def game_floor_shade(sprites, numbers):
    """a game floor's diamond read back in map space: map (u, v) within a tile is the diamond pixel the client draws
    there (the inverse of piece()), and each tile of the 4 x 4 pattern takes one of the floor's variants"""
    diamonds = [sprites.load(nr).load() for nr in numbers]

    def shade(u, v):
        tx, ty = int(u), int(v)
        fu, fv = u - tx, v - ty
        px = min(31, max(0, int(16 + 16 * (fu + fv - 1))))
        py = min(31, max(17, int(round(24 + 8 * (fu - fv)))))
        variant = diamonds[int(cell_hash(tx, ty, 977) * len(diamonds)) % len(diamonds)]
        return nearest_floor_pixel(variant, px, py) + (255,)
    return shade


def atlas(client):
    """the ground shader's art (Dec 3): each ground as one 128 x 128 texture over its 4 x 4-tile pattern in map space
    (32 texels a tile edge: texel (x, y) is map u = (x + 0.5) / 32, v = (y + 0.5) / 32 within the pattern), stacked
    in ATLAS_ORDER into one 128 x 640 picture, sprite ATLAS. The client's ground shader samples it by map position."""
    side = PERIOD * TEXELS_PER_TILE
    sprites = Sprites(client)
    im = Image.new('RGBA', (side, side * len(ATLAS_ORDER)), (0, 0, 0, 255)); px = im.load()
    for row, name in enumerate(ATLAS_ORDER):
        shade = GROUNDS[name][1] if name in GROUNDS else game_floor_shade(sprites, GAME_FLOORS[name])
        for ty in range(side):
            for tx in range(side):
                px[tx, row * side + ty] = shade((tx + 0.5) / TEXELS_PER_TILE, (ty + 0.5) / TEXELS_PER_TILE)
    return im


if __name__ == '__main__' and len(sys.argv) > 2 and sys.argv[2] == '--atlas':
    atlas(sys.argv[3]).save(os.path.join(sys.argv[1], '%d.png' % ATLAS)); print('atlas', ATLAS); sys.exit()

if __name__ == '__main__':
    out = sys.argv[1]; names = sys.argv[2:] or list(GROUNDS)
    os.makedirs(out, exist_ok=True)
    for name in names:
        first, shade = GROUNDS[name]
        for tx in range(PERIOD):
            for ty in range(PERIOD):
                piece(tx, ty, shade).save(os.path.join(out, '%d.png' % (first + tx * PERIOD + ty)))
        print(name, first, '-', first + PERIOD * PERIOD - 1)
