#!/usr/bin/env python3
"""Dec 2 world fixes, run on a STOPPED world (stop-send, then on Server/.dat, then update-world):
  1. Monsters that came out passive: NPC templates 2000+ whose data[43] (attack, 0 = never) is 0 while data[44..46] list a
     group (arealib.monster() kept data[43] of a passive source). data[43] = its own group (data[42]): attacks players and
     every other group, spares its own kind. The same for the characters made from those templates (char.dat).
  2. Fenwatch's palisade blocked sight (the game drew black behind it; the editor doesn't show sight): MF_SIGHTBLOCK off on
     every palisade tile (sprites 40180-40191), walking stays blocked.
fix_dec2.py <.dat folder> [--write]    (without --write: only lists what it would change)"""
import sys, os, struct
D = sys.argv[1]; WRITE = '--write' in sys.argv
CHAR_SIZE, C_TEMP, C_FLAGS, C_NAME, C_DATA = 3605, 319, 301, 1, 1605
CF_PLAYER = 1 << 5
def name(b, o): return b[o + C_NAME:o + C_NAME + 40].split(b'\0')[0].decode('latin-1')
def dat(b, o, i): return struct.unpack_from('<i', b, o + C_DATA + 4 * i)[0]

tc = bytearray(open(os.path.join(D, 'tchar.dat'), 'rb').read())
fix = {}
for t in range(2000, len(tc) // CHAR_SIZE):
    o = t * CHAR_SIZE
    if not tc[o + C_NAME]: continue
    if dat(tc, o, 43) == 0 and any(dat(tc, o, i) for i in (44, 45, 46)) and dat(tc, o, 42):
        fix[t] = dat(tc, o, 42)
        struct.pack_into('<i', tc, o + C_DATA + 43 * 4, fix[t])
names = {}
for t in fix: names.setdefault(name(tc, t * CHAR_SIZE), []).append(t)
for n, ts in sorted(names.items(), key=lambda kv: kv[1][0]): print('template %-28s %4d-%4d (%d)' % (n, ts[0], ts[-1], len(ts)))
print('templates:', len(fix))

cd = bytearray(open(os.path.join(D, 'char.dat'), 'rb').read()); nc = 0
for c in range(1, len(cd) // CHAR_SIZE):
    o = c * CHAR_SIZE
    if not cd[o]: continue
    if struct.unpack_from('<Q', cd, o + C_FLAGS)[0] & CF_PLAYER: continue
    t = struct.unpack_from('<H', cd, o + C_TEMP)[0]
    if t in fix and dat(cd, o, 43) == 0:
        struct.pack_into('<i', cd, o + C_DATA + 43 * 4, dat(cd, o, 42) or fix[t]); nc += 1
print('characters in the world:', nc)

m = bytearray(open(os.path.join(D, 'map.dat'), 'rb').read()); nf = 0
for i in range(0, len(m), 28):
    fs = struct.unpack_from('<H', m, i + 2)[0]
    if 40180 <= fs <= 40191:
        fl = struct.unpack_from('<Q', m, i + 20)[0]
        if fl & 2: struct.pack_into('<Q', m, i + 20, fl & ~2); nf += 1
print('palisade tiles no longer blocking sight:', nf)

if WRITE:
    for f, b in (('tchar.dat', tc), ('char.dat', cd), ('map.dat', m)):
        open(os.path.join(D, f), 'wb').write(b)
    print('written')
else: print('(dry run: add --write)')
