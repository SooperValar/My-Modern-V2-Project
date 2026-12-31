#!/usr/bin/env python3
"""Shields, their merchant, and the two skill quests Shield and Armor Mastery (Dec 31, 2026). Game stopped:

    build_shields.py <.dat folder>          (tools/world/arealib.py)  -> made.json

- Six plain shields (at the price of the same metal's sword; left hand; the third byte of skill place 40 is a shield's own Block Chance, data.h IT_STAT), sold by
  Osric in Aston's Market beside Tabor.
- Bertram, a retired town guard, in a new house beside the Market (next to Gideon's): his Astonian Shield, which Argha (399, the
  robber chief in the Strange Forest) now carries and blocks with. He teaches Shield and gives the shield back.
- Ulfgar's Champion in the medium tomb at the north end of the Barrow Hills, with a Crystal Shield; his breastplate goes to
  Brigit, Fenwatch's smith, who teaches Armor Mastery (Seyan'Du, Warriors, Arch-Templars; Sorcerers and Harakim get a
  belt). He is far stronger than the hills around him and never attacks first.
Pictures 44560-44568. Afterwards: ./server light on a copy, map.dat back."""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from arealib import *
HERE = os.path.dirname(os.path.abspath(__file__)); DAT = sys.argv[1]
A = Area(DAT, seed=1231); W = A.W; M = {}
SK_ARMORM, SK_SHIELD, SK_MSHIELD = 37, 38, 11
BLOCK, BLOCKAMT = 40, 41                       # skill places whose third byte holds Block Chance / Block Amount
def at(t): f = A.tc(t); return f['x'], f['y']
def names(t): return A.tc(t)['name']
assert names(399) == 'Argha' and names(2015) == 'Tabor' and names(336), 'not the world this was written for'

# ---------------------------------------------------------------- the shields
def shield(name, desc, sprite, st, ag, chance, value, amount=0, rank=0, brave=0):
    a = [0] * 15; a[0] = brave; a[3 * 3 + 2] = ag; a[4 * 3 + 2] = st
    s = [0] * 150; s[BLOCK * 3 + 2] = chance; s[BLOCKAMT * 3 + 2] = amount
    return A.item(65, name, desc, sprite=[sprite, 0], attrib=a, skill=s, armor=[0, 0], value=value, min_rank=rank, placement=512)
M['shields'] = [shield('%s Shield' % n, 'A round shield %s. It goes in the left hand and stops part of some blows.' % d, 44560 + i, st, ag, c, v)
    for i, (n, d, st, ag, c, v) in enumerate((
        ('Bronze', 'with a rim of bronze', 16, 10, 25, 40), ('Steel', 'rimmed with steel', 24, 16, 28, 200), ('Golden', 'with a golden rim', 40, 26, 31, 1000),
        ('Emerald', 'of green emerald', 56, 38, 34, 2500), ('Crystal', 'of clear crystal', 72, 48, 37, 5000), ('Titanium', 'of dark titanium', 90, 60, 40, 25000)))]
M['astonian'] = shield('Astonian Shield', 'The blue and gold shield of Aston\'s town guard, from the days when every guard carried one. It gives heart to whoever bears it.', 44566, 32, 21, 30, 800, rank=5, brave=5)

# ---------------------------------------------------------------- Osric, in the Market
def merchant(name, src, look, x, y, d, stock, greet, desc):
    t = A.made({'op': 'ctempnew', 'from': src, 'name': name}); dd = list(A.tc(t)['data'])
    for i in list(range(0, 24)) + list(range(32, 36)) + [29, 41]: dd[i] = 0
    lk = A.tc(look); f = {'data': dd, 'item': list(stock) + [0] * (40 - len(stock)), 'description': desc, 'sprite': lk['sprite'], 'kindred': lk['kindred']}
    W.apply([{'op': 'ctempset', 't': t, 'fields': f, 'text': ['Hah!', 'Thief! Guards!', greet], 'respawn': False}], name)
    n, msgs = W.apply([{'op': 'npcplace', 't': t, 'x': x, 'y': y, 'dir': d}], 'place')
    for m in msgs: print('  !', name, m)
    return t
M['osric'] = merchant('Osric', 2015, 26, 568, 515, A.tc(2015)['dir'], M['shields'], 'Shields, %s! Six kinds, and any of them beats an empty hand.',
                      'Osric sells shields in the Market. One of his arms is clearly stronger than the other.')

# ---------------------------------------------------------------- Bertram's house, beside the Market
BOX = (551, 483, 557, 489); x0, y0, x1, y1 = BOX; DOOR = (554, 489); WALL, WINDOW, TABLE = [1214], 1218, 1242
for x in range(x0, x1 + 1):
    for y in range(y0, y1 + 1): assert not A.tile(x, y)[2], 'someone stands on the lot at %d,%d' % (x, y)
A.house(BOX, WALL, OAK, 'w', DOOR)
for x, y in ((552, 489), (556, 489)): A.op(op='object', x=x, y=y, s=WINDOW, block=1)
for x, y in ((552, 484), (552, 485)): A.op(op='object', x=x, y=y, s=TABLE, block=1)
A.run('house'); A.place((TORCH, 556, 484), (BARREL, 552, 488))
A.zone(x0, y0, x1, y1, "Bertram's House", 0)
G1 = "I guarded Aston thirty years, %s, till Argha of the Strange Forest took my shield. Bring it back and I'll teach you to use one."
M['bertram'] = b = A.person('Bertram', 7, 554, 485, A.tc(2137)['dir'], G1, 'A retired guard of Aston, grey and a little stiff in the left arm. He still stands as if on watch.')
A.quest(b, M['astonian'], 3200, give=M['astonian'], skill=SK_SHIELD, rmin=5)

# ---------------------------------------------------------------- Argha carries it, and is stronger now that he is a quest's target
assert A.tc(399)['hp'][0] == 150, 'Argha was changed already'
f = {k: list(A.tc(399)[k]) for k in ('hp', 'skill')}; f['hp'][0] = 190; assert f['skill'][3 * 6] == 30; f['skill'][3 * 6] = 40     # 3 = Sword; everything stronger would make him a First Sergeant
f['worn'] = list(A.tc(399)['worn']); f['worn'][7] = M['astonian']
W.apply([{'op': 'ctempset', 't': 399, 'fields': f, 'respawn': True}], 'Argha')
assert A.rank_of(399) == 'Master Sergeant'

# ---------------------------------------------------------------- the Champion and Brigit
M['breastplate'] = A.quest_item("Champion's Breastplate", "The battered breastplate of King Ulfgar's champion. Not one blade ever went through it. Brigit of Fenwatch wants it.", 44567)
M['belt'] = A.worn(2004, "Barrow Belt", 'A dark blue belt from the barrows, mended by Brigit of Fenwatch. It steadies the mind and a mage\'s shield.', 44568, rank=13, value=9000, skill={SK_MSHIELD: 6}, attrib={1: 3}, mana=25)
c = A.monster(336, "Ulfgar's Champion", 'Lieutenant Colonel', 325, 846, d=4, items=[M['breastplate']], group=35, passive=True,
              text=['The king is safe.', 'You will not pass to my king, %s. No blade has ever moved me!'],
              desc='The champion of King Ulfgar, still in the armor he was buried in, a crystal shield on his arm. He guards his king and nothing else.')
w = list(A.tc(c)['worn']); w[7] = M['shields'][4]; w[0], w[2], w[3], w[5], w[6], w[9] = 75, 76, 79, 78, 80, 77      # Crystal, as fits his rank
W.apply([{'op': 'ctempset', 't': c, 'fields': {'worn': w}, 'respawn': True}], 'champion'); M['champion'] = c
BR = A.by_name('Brigit')
G2 = "No blade ever got through the armor of Ulfgar's champion, %s. He lies in the north barrow. Bring me his breastplate and I'll teach you why."
A.quest(BR, M['breastplate'], 144000, give=0, skill=SK_ARMORM, greet=G2, rmin=13)
# (the Champion belongs to no area clear: clears are lists of templates, "clearnpc" in npctalk.dat; Cody, Dec 31)
A.save(M, HERE)

# ---------------------------------------------------------------- merchants.dat, npctalk.dat
p = os.path.join(DAT, 'merchants.dat'); s = open(p, encoding='latin-1').read().rstrip('\n')
s += '\n# Shields, Market (Dec 31)\nmerchant %d sell 0 buy 0 gold 0 kinds 1\nstock %d %s\n' % (M['osric'], M['osric'], ' '.join(map(str, M['shields'])))
open(p, 'w', encoding='latin-1').write(s)
p = os.path.join(DAT, 'npctalk.dat'); L = open(p, encoding='latin-1').read().rstrip('\n').split('\n')
def move(t, after):                             # the quest list (#quest): right behind the quest of template `after`
    num = lambda l: int(l.split()[2])
    get = lambda q: next(k for k, l in enumerate(L) if l.startswith('order %d ' % q))
    pos = num(L[get(after)]) + 1
    for k, l in enumerate(L):
        w = l.split()
        if w and w[0] in ('order', 'corder') and int(w[2]) >= pos and k != get(t): w[2] = str(int(w[2]) + 1); L[k] = ' '.join(w)
    k = get(t); w = L[k].split(); w[2] = str(pos); L[k] = ' '.join(w)
move(b, 2036); move(BR, 2445)                   # Bertram after Wynn (Staff Sergeant), Brigit after Brother Anselm (Lieutenant Colonel)
i = max(k for k, l in enumerate(L) if l.startswith('qclass '))
L.insert(i + 1, 'qclass %d sorcerer|harakim|archharakim 0 %d' % (BR, M['belt']))
L += ['', 'npc %d Bertram' % b, 'when near', 'if skill 38 >= 1', "answer Keep that shield up, %s, and keep your feet under it. The guard could use more like you.", 'end']
open(p, 'w', encoding='latin-1').write('\n'.join(L) + '\n')
print(M)
