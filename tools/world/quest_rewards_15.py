#!/usr/bin/env python3
"""Quest and area clear exp at about 1.5 times (Dec 27), the Golem Foundry clear's typing mistake (1,000 -> 150,000) and
three new area clears: Joe's House, the Abandoned Gorn Clan Hall and the Wolfwood Forest.

    quest_rewards_15.py <.dat folder>            only looks: what would change
    quest_rewards_15.py <.dat folder> --apply    changes tchar.dat and npctalk.dat (the game must be stopped)

Every old value, name and zone is checked first. If anything differs from what is expected, nothing is written."""
import os, re, struct, sys

SIZE, NAME, POINTS_DATA51, POS = 3605, 1, 1605 + 51 * 4, 717      # struct character (data.h); x and y are shorts
TEMPLATES = {      # quest template: (giver, old exp, new exp)
    2141: ('Mirela', 200, 300), 50: ('Inga', 350, 525), 28: ('Sirjan', 450, 675), 90: ('Ingrid', 750, 1100),
    91: ('Steven', 900, 1200), 107: ('Cirrus', 1750, 2600), 363: ('Gunther', 2050, 3100), 2035: ('Tobias', 2100, 3200),
    2036: ('Wynn', 2100, 3200), 2203: ('Joss', 25000, 37500), 2144: ('Aldous', 51000, 76000), 2145: ('Petra', 37000, 55000),
    2146: ('Rook', 52000, 78000), 2271: ('Aldous', 52000, 78000), 2277: ('Hagar', 71000, 106000),
    2317: ('Hagar', 100000, 150000), 2444: ('Brother Anselm', 96000, 144000), 2445: ('Brother Anselm', 96000, 144000),
    2278: ('Varo', 130000, 195000), 2360: ('Varo', 130000, 195000), 2279: ('Commander Rhea', 160000, 240000),
    2404: ('Commander Rhea', 230000, 345000)}
BRANN = ((4000, 6000), (6000, 9000))                    # his two "give exp" lines (npc 2056)
CLEARS = {         # id: (zone, old exp, new exp)
    2: ('Cursed Tomb', 300, 450), 3: ('Haunted Castle', 750, 1100), 4: ('Skeleton Lord', 700, 1050),
    5: ('Templar Outlaws', 380, 600), 9: ('Bandit Hollow', 3200, 4800), 11: ('Deep Quarry', 6100, 9200),
    21: ('Drowned Village', 25000, 37500), 19: ('Flooded Chapel', 15000, 22500), 13: ('Barrow Hills', 51000, 76000),
    20: ('Lizard Hatcheries', 73000, 110000), 17: ('Golem Foundry', 1000, 150000),
    14: ('Monastery of the Still Hand', 130000, 195000), 16: ('Ashen Fields', 180000, 270000),
    15: ('Gargoyle Spires', 230000, 345000)}
NEW = (            # zone, exp, label, names of its enemies, how many of them
    ("Joe's House", 1200, 'Outlaws', {'Joshua', 'James', 'John', 'Joe'}, 4),
    ('Abandoned Gorn Clan Hall', 800, 'Ghosts', {'Ghost'}, 11),
    ('Wolfwood Forest', 3000, 'Grey Wolves', {'Grey Wolf'}, 44))


def main(folder, apply):
    bad, log = [], []
    tp, np = os.path.join(folder, 'tchar.dat'), os.path.join(folder, 'npctalk.dat')
    tchar = bytearray(open(tp, 'rb').read())
    text = open(np, encoding='latin-1', newline='').read()
    name = lambda buf, n: bytes(buf[n * SIZE + NAME:n * SIZE + NAME + 40]).split(b'\0')[0].decode('latin-1')

    for t, (who, old, new) in TEMPLATES.items():
        o = t * SIZE + POINTS_DATA51
        is_ = struct.unpack_from('<i', tchar, o)[0]
        if name(tchar, t) != who or is_ != old:
            bad.append('quest %d: expected %s with %d exp, found %s with %d' % (t, who, old, name(tchar, t), is_))
            continue
        struct.pack_into('<i', tchar, o, new)
        log.append('quest  %-28s %9s -> %s' % (who, format(old, ','), format(new, ',')))

    m = re.search(r'^npc 2056 Brann\r?\n.*?(?=^npc |\Z)', text, re.M | re.S)
    block = m.group() if m else ''
    for old, new in BRANN[::-1]:                        # the higher first: 4,000 becomes 6,000
        line = re.compile(r'^give exp %d(?=\r?$)' % old, re.M)
        if len(line.findall(block)) != 1:
            bad.append('Brann: no single "give exp %d"' % old)
            continue
        block = line.sub('give exp %d' % new, block)
        log.append('quest  %-28s %9s -> %s' % ('Brann', format(old, ','), format(new, ',')))
    if m:
        text = text[:m.start()] + block + text[m.end():]

    for i, (zone, old, new) in CLEARS.items():
        line = re.compile(r'^clear %d %d (\d) %s(?=\r?$)' % (i, old, re.escape(zone)), re.M)
        if len(line.findall(text)) != 1:
            bad.append('clear %d: expected "%s" with %d exp' % (i, zone, old))
            continue
        text = line.sub(lambda k: 'clear %d %d %s %s' % (i, new, k.group(1), zone), text)
        log.append('clear  %-28s %9s -> %s' % (zone, format(old, ','), format(new, ',')))

    # the enemies that live in the new clears' zones
    ids = [int(x) for x in re.findall(r'^clear (\d+) ', text, re.M)]
    boxes = {}
    for l in open(os.path.join(folder, 'zones.dat'), encoding='latin-1'):
        k = re.match(r'(\d+) (\d+) (\d+) (\d+) \d (.+?)\r?$', l)
        if k:
            boxes.setdefault(k.group(5), []).append(tuple(map(int, k.groups()[:4])))
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = []
    for zone, exp, label, names, want in NEW:
        if re.search(r'^clear \d+ \d+ \d %s\r?$' % re.escape(zone), text, re.M):
            bad.append('%s has an area clear already' % zone)
            continue
        t = []                                          # by their homes: one that is dead just now counts too
        for k in range(1, len(tchar) // SIZE):
            wants = struct.unpack_from('<i', tchar, k * SIZE + POINTS_DATA51 - 2 * 4)[0]     # data 49: a quest giver, not an enemy
            x, y = struct.unpack_from('<hh', tchar, k * SIZE + POS)
            if tchar[k * SIZE] and name(tchar, k) in names and not wants and any(a <= x <= c and b <= y <= d for a, b, c, d in boxes.get(zone, ())):
                t.append(k)
        if len(t) != want:
            bad.append('%s: expected %d enemies, found %d' % (zone, want, len(t)))
            continue
        i = max(ids) + 1
        ids.append(i)
        lines += ['clear %d %d 1 %s' % (i, exp, zone), 'clearlabel %d %s' % (i, label)]
        lines += ['clearnpc %d %s' % (i, ' '.join(map(str, t[k:k + 16]))) for k in range(0, len(t), 16)]
        log.append('clear  %-28s       new -> %s  (%d enemies)' % (zone, format(exp, ','), len(t)))
    at = [k.end() for k in re.finditer(r'^clearnpc .*\n', text, re.M)]
    if not at:
        bad.append('no area clears in npctalk.dat')
    elif lines:
        text = text[:at[-1]] + nl.join(lines) + nl + text[at[-1]:]

    print('\n'.join(log))
    if bad:
        sys.exit('\nNOTHING WRITTEN. Not as expected:\n  ' + '\n  '.join(bad))
    print('\n%d changes' % len(log))
    if apply:
        for path, data in ((tp, bytes(tchar)), (np, text.encode('latin-1'))):
            with open(path + '.new', 'wb') as f:
                f.write(data)
            os.replace(path + '.new', path)
        print('written')


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != '--apply'):
        sys.exit(__doc__)
    main(sys.argv[1], len(sys.argv) == 3)
