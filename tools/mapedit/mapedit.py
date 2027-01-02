#!/usr/bin/env python3
"""MyV2 Editor - the Mercenaries of Astonia v2 map editor, in the browser.

Run it in the server's folder (where .dat/ and ./server are), then open
http://localhost:8080 in your browser:

    python3 mapedit.py
    python3 mapedit.py --client /mnt/c/Users/Cody/Desktop/MyV2/Client --port 8080

Editing works only while the game server is stopped; while it runs the map
can be looked at but not changed. Changes are kept in memory until Save, which
first copies map.dat and item.dat into .dat/mapedit-backups/<date-time>/.
Only the Python standard library is needed.

Files read: .dat/map.dat, item.dat, titem.dat, char.dat (written: map.dat,
item.dat), area.c (zone names), the client's GFX/, pnglib.dat/.idx and
gx00.dat/.idx (sprites), and optionally a minimap picture (world_minimap.png).
"""
from collections import Counter
import argparse, collections, glob, io, json, mmap, os, re, shutil, struct, subprocess, sys, threading, time, zlib, random
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# ---------------------------------------------------------------- data layout
# (offsets from the server's data.h; checked against the file sizes at start)
MAPX = MAPY = 1024
MAXITEM, MAXCHARS, MAXTITEM, MAXTCHARS, MAXEFFECT = 98304, 8192, 4548, 4548, 4096
FX_SIZE = 47                      # effect: used B, flags B, type B, duration I, data 10I
NPC_FIRST_NEW = 2000              # templates the editor makes (one per placed NPC) are numbered from here
PLAYER_START = {2, 3, 4, 13, 76, 77, 78, 79, 543, 544, 545, 546, 547, 548, 549, 550, 551, 552}   # new player characters are made from these
PENTA_TEMPLATES = set(range(364, 386)) | set(range(538, 543)) | set(range(1094, 1098))
MAP_SIZE, ITEM_SIZE, CHAR_SIZE = 28, 634, 3605
USE_EMPTY, USE_ACTIVE = 0, 1
TICKS_SPAWN = 18                  # a placed NPC appears about a second after the server starts
# map: sprite H, fsprite H, ch I, to_ch I, it I, dlight H, light h, flags Q
MAP_FMT = '<HHIIIHhQ'
# item
I_USED, I_NAME, I_DESC, I_FLAGS, I_TEMP, I_SPRITE, I_X, I_Y, I_CARRIED, I_DRIVER, I_DATA, I_ACTIVE, I_LIGHT = \
    0, 1, 81, 281, 295, 537, 529, 531, 533, 593, 594, 525, 509
I_PLACEMENT = 293
# character
C_USED, C_NAME, C_FLAGS, C_SPRITE, C_TEMP, C_X, C_Y, C_DIR = 0, 1, 301, 297, 319, 717, 719, 733
C_ALIGN, C_TOX, C_FRX, C_STATUS, C_ITEM, C_WORN, C_SPELL, C_CITEM, C_DATA = 309, 721, 725, 729, 738, 898, 978, 1058, 1605
CF_RESPAWN, CF_MERCHANT = 1 << 4, 1 << 10
DIRS = {1: 'south', 2: 'north', 3: 'west', 4: 'east'}     # DX_RIGHT +x, DX_LEFT -x, DX_UP -y, DX_DOWN +y (minimap: north = smaller x)

# template fields: name -> (offset, struct format); strings are 'Ns'
CT_FIELDS = {
    'name': (1, '40s'), 'reference': (41, '40s'), 'description': (81, '200s'), 'kindred': (281, '<i'),
    'sprite': (297, '<H'), 'sound': (299, '<H'), 'flags': (301, '<Q'), 'alignment': (309, '<h'),
    'attrib': (321, '30B'), 'hp': (351, '<6H'), 'end': (363, '<6H'), 'mana': (375, '<6H'), 'skill': (387, '300B'),
    'weapon_bonus': (687, 'B'), 'armor_bonus': (688, 'B'), 'points_tot': (709, '<i'), 'x': (717, '<h'), 'y': (719, '<h'),
    'dir': (733, 'B'), 'gold': (734, '<i'), 'item': (738, '<40I'), 'worn': (898, '<20I'), 'citem': (1058, '<I'),
    'speed_mod': (1132, 'b'), 'gethit_dam': (1136, 'b'), 'gethit_bonus': (1137, 'b'), 'light_bonus': (1138, 'B'),
    'class': (1549, '<i'), 'data': (1605, '<100i'),
}
CT_TEXT = 2005                    # text[10][160]
# extra fields of a player character
PL_FIELDS = dict(CT_FIELDS, **{
    'points': (705, '<i'), 'luck': (1533, '<i'), 'depot': (1281, '<62I'), 'depot_cost': (1529, '<i'),
    'creation_date': (1062, '<i'), 'login_date': (1066, '<i'), 'logout_date': (1601, '<i'), 'addr': (1070, '<I'),
    'current_online_time': (1074, '<I'), 'total_online_time': (1078, '<I'), 'temple_x': (311, '<H'), 'temple_y': (313, '<H'),
    'tavern_x': (315, '<H'), 'tavern_y': (317, '<H'), 'pass1': (289, '<I'), 'pass2': (293, '<I'), 'used': (0, 'B'),
    'a_hp': (689, '<i'), 'a_end': (693, '<i'), 'a_mana': (697, '<i'), 'armor': (713, '<h'), 'weapon': (715, '<h'), 'temp': (319, '<H'),
})
KIN = [(0, 'Mercenary'), (1, 'Seyan\'Du'), (2, 'Purple'), (4, 'Templar'), (5, 'Arch-Templar'), (6, 'Harakim'), (9, 'Arch-Harakim'),
       (10, 'Warrior'), (11, 'Sorcerer'), (7, 'male'), (8, 'female')]
RANKS = ['Private', 'Private First Class', 'Lance Corporal', 'Corporal', 'Sergeant', 'Staff Sergeant', 'Master Sergeant', 'First Sergeant',
         'Sergeant Major', 'Second Lieutenant', 'First Lieutenant', 'Captain', 'Major', 'Lieutenant Colonel', 'Colonel', 'Brigadier General',
         'Major General', 'Lieutenant General', 'General', 'Field Marshal', 'Knight of Astonia', 'Baron of Astonia', 'Earl of Astonia',
         'Warlord of Astonia']
RANK_PTS = [50, 850, 4900, 17700, 48950, 113750, 233800, 438600, 766650, 1266650, 1998700, 3035500, 4463550, 6384350, 8915600,
            12192400, 16368450, 21617250, 28133300, 36133300, 49014500, 63000600, 80977100]     # helper.c points2rank()


def points2rank(v):
    for i, p in enumerate(RANK_PTS):
        if v < p:
            return i
    return 23
IT_FIELDS = {
    'name': (1, '40s'), 'reference': (41, '40s'), 'description': (81, '200s'), 'flags': (281, '<Q'), 'value': (289, '<I'),
    'placement': (293, '<H'), 'max_age': (298, '<2I'), 'max_damage': (314, '<I'), 'attrib': (322, '15b'),
    'hp': (337, '<3h'), 'end': (343, '<3h'), 'mana': (349, '<3h'), 'skill': (355, '150b'), 'armor': (505, '2b'),
    'weapon': (507, '2b'), 'light': (509, '<2h'), 'duration': (513, '<I'), 'cost': (517, '<I'), 'power': (521, '<I'),
    'sprite_override': (535, '<H'), 'sprite': (537, '<2H'), 'status': (541, '2B'), 'gethit_dam': (543, '2b'),
    'min_rank': (545, 'b'), 'speedb': (546, '3B'), 'driver': (593, 'B'), 'data': (594, '<10i'),
}


def tpl_read(buf, base, fields):
    out = {}
    for k, (off, fmt) in fields.items():
        if fmt.endswith('s'):
            out[k] = cstr(buf[base + off:base + off + int(fmt[:-1])])
        else:
            v = struct.unpack_from(fmt, buf, base + off)
            out[k] = list(v) if len(v) > 1 else v[0]
    return out


def tpl_write(buf, base, fields, vals):
    for k, v in vals.items():
        if k not in fields:
            continue
        off, fmt = fields[k]
        if fmt.endswith('s'):
            n = int(fmt[:-1])
            b = str(v).encode('latin-1', 'replace')[:n - 1]
            buf[base + off:base + off + n] = b + b'\0' * (n - len(b))
            continue
        cnt = struct.calcsize(fmt) // struct.calcsize(fmt.lstrip('<0123456789'))
        code = fmt.lstrip('<0123456789')
        lim = {'B': (0, 255), 'b': (-128, 127), 'H': (0, 65535), 'h': (-32768, 32767), 'I': (0, 2 ** 32 - 1),
               'i': (-2 ** 31, 2 ** 31 - 1), 'Q': (0, 2 ** 64 - 1)}[code]
        vs = list(v) if isinstance(v, list) else [v]
        if len(vs) != cnt:
            continue
        vs = [max(lim[0], min(lim[1], int(x))) for x in vs]
        struct.pack_into(fmt, buf, base + off, *vs)


def template_points(t):
    """experience value of an NPC template, as reset_char() works it out"""
    a, hp, en, ma, sk = t['attrib'], t['hp'], t['end'], t['mana'], t['skill']
    pts = 0
    for z in range(5):
        for m in range(10, a[z * 6]): pts += m * m * m * 3 // 20
    for m in range(50, hp[0]): pts += m * 3
    for m in range(50, en[0]): pts += m * 2 // 2
    for m in range(50, ma[0]): pts += m * 3
    for z in range(50):
        if z in (9, 8, 7):        # perception, stealth, lock-picking don't count
            continue
        for m in range(1, sk[z * 6]):
            v = m * m * m * 2 // 40
            pts += v if v > m else m
    return pts


MF = ['move block', 'sight block', 'indoors', 'under water', 'no lag', 'no monsters', 'bank', 'tavern',
      'no magic', 'death trap', 'no light', 'arena', 'lit', 'no expire', 'no fight']
MF_MOVEBLOCK, MF_SIGHTBLOCK = 1, 2
IF_ARMOR = 1 << 8
IF_LABYDESTROY = 1 << 30
IF_WEAPON = (1 << 16) | (1 << 17) | (1 << 18) | (1 << 19) | (1 << 20)
IF_USEDESTROY = 1 << 21
CF_PLAYER, CF_BODY = 1 << 5, 1 << 17
IF_MOVEBLOCK, IF_SIGHTBLOCK, IF_TAKE, IF_LOOK, IF_LOOKSPECIAL, IF_USE, IF_USESPECIAL = 1, 2, 4, 16, 32, 512, 1024

def weapon_skill(fl):
    """the skill an item template is fought with when wielded (as get_fight_skill in svr_do.c), -1: not a weapon"""
    if fl & (1 << 18) and fl & (1 << 20): return 36       # greataxe
    for bitn, sk in ((16, 3), (17, 2), (18, 4), (19, 5), (20, 6)):
        if fl & (1 << bitn): return sk
    return -1

# class names in npctalk.dat ("if class ...", "qclass ..."; npctalk.c classname[])
CLASS_NAMES = ('templar', 'archtemplar', 'mercenary', 'warrior', 'sorcerer', 'seyan', 'harakim', 'archharakim')

# the player classes whose maximums "Scale to this rank" can keep to (their male templates)
CLASS_CAPS = [('Mercenary', 2), ('Templar', 3), ('Harakim', 4), ("Seyan'Du", 13), ('Warrior-Mercenary', 547),
              ('Sorcerer-Mercenary', 546), ('Arch-Templar', 544), ('Arch-Harakim', 545)]

# build mode's random floors: picking one of these paints a random one of its set (same as the game)
FLOOR_SETS = {1003: [1003, 1005, 1006, 1007], 542: list(range(542, 551)), 551: list(range(551, 555)),
              133: list(range(133, 142)), 142: [142, 143, 144, 145], 170: list(range(170, 176)),
              704: [704, 659, 660, 688], 950: list(range(950, 959)), 16670: list(range(16670, 16674)),
              16933: [16933, 16957, 16958, 16959]}

# new grounds with soft edges into grass (tools/sprites/world_ground.py makes the sprites and this table):
# each has 4 plain variants and an edge tile for every mask of neighbours (1 x+1, 2 y+1, 4 x-1, 8 y-1 sides;
# 16 x+1,y+1, 32 x-1,y+1, 64 x-1,y-1, 128 x+1,y-1 corners, a corner only when neither of its sides is the ground)
WORLD_GROUND = json.loads('''{"grass": [551, 552, 553, 554], "sets": {"path": {"plain": [35000, 35001, 35002, 35003], "edges": {"1": 35004, "2": 35005, "3": 35006, "4": 35007, "5": 35008, "6": 35009, "7": 35010, "8": 35011, "9": 35012, "10": 35013, "11": 35014, "12": 35015, "13": 35016, "14": 35017, "15": 35018, "16": 35019, "20": 35020, "24": 35021, "28": 35022, "32": 35023, "33": 35024, "40": 35025, "41": 35026, "48": 35027, "56": 35028, "64": 35029, "65": 35030, "66": 35031, "67": 35032, "80": 35033, "96": 35034, "97": 35035, "112": 35036, "128": 35037, "130": 35038, "132": 35039, "134": 35040, "144": 35041, "148": 35042, "160": 35043, "176": 35044, "192": 35045, "194": 35046, "208": 35047, "224": 35048, "240": 35049}}, "dusty path": {"plain": [35100, 35101, 35102, 35103], "edges": {"1": 35104, "2": 35105, "3": 35106, "4": 35107, "5": 35108, "6": 35109, "7": 35110, "8": 35111, "9": 35112, "10": 35113, "11": 35114, "12": 35115, "13": 35116, "14": 35117, "15": 35118, "16": 35119, "20": 35120, "24": 35121, "28": 35122, "32": 35123, "33": 35124, "40": 35125, "41": 35126, "48": 35127, "56": 35128, "64": 35129, "65": 35130, "66": 35131, "67": 35132, "80": 35133, "96": 35134, "97": 35135, "112": 35136, "128": 35137, "130": 35138, "132": 35139, "134": 35140, "144": 35141, "148": 35142, "160": 35143, "176": 35144, "192": 35145, "194": 35146, "208": 35147, "224": 35148, "240": 35149}}, "clear water": {"plain": [35500, 35501, 35502, 35503], "edges": {"1": 35504, "2": 35505, "3": 35506, "4": 35507, "5": 35508, "6": 35509, "7": 35510, "8": 35511, "9": 35512, "10": 35513, "11": 35514, "12": 35515, "13": 35516, "14": 35517, "15": 35518, "16": 35519, "20": 35520, "24": 35521, "28": 35522, "32": 35523, "33": 35524, "40": 35525, "41": 35526, "48": 35527, "56": 35528, "64": 35529, "65": 35530, "66": 35531, "67": 35532, "80": 35533, "96": 35534, "97": 35535, "112": 35536, "128": 35537, "130": 35538, "132": 35539, "134": 35540, "144": 35541, "148": 35542, "160": 35543, "176": 35544, "192": 35545, "194": 35546, "208": 35547, "224": 35548, "240": 35549}}, "pale sand": {"plain": [35200, 35201, 35202, 35203], "edges": {"1": 35204, "2": 35205, "3": 35206, "4": 35207, "5": 35208, "6": 35209, "7": 35210, "8": 35211, "9": 35212, "10": 35213, "11": 35214, "12": 35215, "13": 35216, "14": 35217, "15": 35218, "16": 35219, "20": 35220, "24": 35221, "28": 35222, "32": 35223, "33": 35224, "40": 35225, "41": 35226, "48": 35227, "56": 35228, "64": 35229, "65": 35230, "66": 35231, "67": 35232, "80": 35233, "96": 35234, "97": 35235, "112": 35236, "128": 35237, "130": 35238, "132": 35239, "134": 35240, "144": 35241, "148": 35242, "160": 35243, "176": 35244, "192": 35245, "194": 35246, "208": 35247, "224": 35248, "240": 35249}}, "golden sand": {"plain": [35250, 35251, 35252, 35253], "edges": {"1": 35254, "2": 35255, "3": 35256, "4": 35257, "5": 35258, "6": 35259, "7": 35260, "8": 35261, "9": 35262, "10": 35263, "11": 35264, "12": 35265, "13": 35266, "14": 35267, "15": 35268, "16": 35269, "20": 35270, "24": 35271, "28": 35272, "32": 35273, "33": 35274, "40": 35275, "41": 35276, "48": 35277, "56": 35278, "64": 35279, "65": 35280, "66": 35281, "67": 35282, "80": 35283, "96": 35284, "97": 35285, "112": 35286, "128": 35287, "130": 35288, "132": 35289, "134": 35290, "144": 35291, "148": 35292, "160": 35293, "176": 35294, "192": 35295, "194": 35296, "208": 35297, "224": 35298, "240": 35299}}, "dune sand": {"plain": [35300, 35301, 35302, 35303], "edges": {"1": 35304, "2": 35305, "3": 35306, "4": 35307, "5": 35308, "6": 35309, "7": 35310, "8": 35311, "9": 35312, "10": 35313, "11": 35314, "12": 35315, "13": 35316, "14": 35317, "15": 35318, "16": 35319, "20": 35320, "24": 35321, "28": 35322, "32": 35323, "33": 35324, "40": 35325, "41": 35326, "48": 35327, "56": 35328, "64": 35329, "65": 35330, "66": 35331, "67": 35332, "80": 35333, "96": 35334, "97": 35335, "112": 35336, "128": 35337, "130": 35338, "132": 35339, "134": 35340, "144": 35341, "148": 35342, "160": 35343, "176": 35344, "192": 35345, "194": 35346, "208": 35347, "224": 35348, "240": 35349}}, "red desert": {"plain": [35350, 35351, 35352, 35353], "edges": {"1": 35354, "2": 35355, "3": 35356, "4": 35357, "5": 35358, "6": 35359, "7": 35360, "8": 35361, "9": 35362, "10": 35363, "11": 35364, "12": 35365, "13": 35366, "14": 35367, "15": 35368, "16": 35369, "20": 35370, "24": 35371, "28": 35372, "32": 35373, "33": 35374, "40": 35375, "41": 35376, "48": 35377, "56": 35378, "64": 35379, "65": 35380, "66": 35381, "67": 35382, "80": 35383, "96": 35384, "97": 35385, "112": 35386, "128": 35387, "130": 35388, "132": 35389, "134": 35390, "144": 35391, "148": 35392, "160": 35393, "176": 35394, "192": 35395, "194": 35396, "208": 35397, "224": 35398, "240": 35399}}, "soft snow": {"plain": [35400, 35401, 35402, 35403], "edges": {"1": 35404, "2": 35405, "3": 35406, "4": 35407, "5": 35408, "6": 35409, "7": 35410, "8": 35411, "9": 35412, "10": 35413, "11": 35414, "12": 35415, "13": 35416, "14": 35417, "15": 35418, "16": 35419, "20": 35420, "24": 35421, "28": 35422, "32": 35423, "33": 35424, "40": 35425, "41": 35426, "48": 35427, "56": 35428, "64": 35429, "65": 35430, "66": 35431, "67": 35432, "80": 35433, "96": 35434, "97": 35435, "112": 35436, "128": 35437, "130": 35438, "132": 35439, "134": 35440, "144": 35441, "148": 35442, "160": 35443, "176": 35444, "192": 35445, "194": 35446, "208": 35447, "224": 35448, "240": 35449}}, "bluish snow": {"plain": [35450, 35451, 35452, 35453], "edges": {"1": 35454, "2": 35455, "3": 35456, "4": 35457, "5": 35458, "6": 35459, "7": 35460, "8": 35461, "9": 35462, "10": 35463, "11": 35464, "12": 35465, "13": 35466, "14": 35467, "15": 35468, "16": 35469, "20": 35470, "24": 35471, "28": 35472, "32": 35473, "33": 35474, "40": 35475, "41": 35476, "48": 35477, "56": 35478, "64": 35479, "65": 35480, "66": 35481, "67": 35482, "80": 35483, "96": 35484, "97": 35485, "112": 35486, "128": 35487, "130": 35488, "132": 35489, "134": 35490, "144": 35491, "148": 35492, "160": 35493, "176": 35494, "192": 35495, "194": 35496, "208": 35497, "224": 35498, "240": 35499}}, "bright snow": {"plain": [35600, 35601, 35602, 35603], "edges": {"1": 35604, "2": 35605, "3": 35606, "4": 35607, "5": 35608, "6": 35609, "7": 35610, "8": 35611, "9": 35612, "10": 35613, "11": 35614, "12": 35615, "13": 35616, "14": 35617, "15": 35618, "16": 35619, "20": 35620, "24": 35621, "28": 35622, "32": 35623, "33": 35624, "40": 35625, "41": 35626, "48": 35627, "56": 35628, "64": 35629, "65": 35630, "66": 35631, "67": 35632, "80": 35633, "96": 35634, "97": 35635, "112": 35636, "128": 35637, "130": 35638, "132": 35639, "134": 35640, "144": 35641, "148": 35642, "160": 35643, "176": 35644, "192": 35645, "194": 35646, "208": 35647, "224": 35648, "240": 35649}}}}''')
WORLD_GROUND['sets'] = {n: {'plain': g['plain'], 'edges': {int(m): s for m, s in g['edges'].items()}} for n, g in WORLD_GROUND['sets'].items()}
WG_ORDER = ['clear water', 'path', 'dusty path', 'pale sand', 'golden sand', 'dune sand', 'red desert', 'soft snow', 'bluish snow', 'bright snow']   # a grass tile between two grounds shows the edge of the first
# new floors (tools/sprites/world_floors.py, world_floors.json): [first sprite, name, [4 variants]], painted at random like the game's floor sets
WORLD_FLOORS = json.loads('''[[37000, "Oak Planks", [37000, 37001, 37002, 37003]], [37004, "Oak Planks (grain)", [37004, 37005, 37006, 37007]], [37010, "Dark Wood Planks", [37010, 37011, 37012, 37013]], [37014, "Dark Wood Planks (grain)", [37014, 37015, 37016, 37017]], [37020, "Flagstone", [37020, 37021, 37022, 37023]], [37024, "Flagstone (grain)", [37024, 37025, 37026, 37027]], [37030, "Checkered Marble", [37030, 37031, 37032, 37033]], [37034, "Checkered Marble (grain)", [37034, 37035, 37036, 37037]], [37040, "Terracotta Tiles", [37040, 37041, 37042, 37043]], [37044, "Terracotta Tiles (grain)", [37044, 37045, 37046, 37047]], [37050, "White Marble", [37050, 37051, 37052, 37053]], [37054, "White Marble (grain)", [37054, 37055, 37056, 37057]], [37060, "Stone Setts", [37060, 37061, 37062, 37063]], [37064, "Stone Setts (grain)", [37064, 37065, 37066, 37067]]]''')
for _f in WORLD_FLOORS:
    FLOOR_SETS[_f[0]] = list(_f[2])
# new walls (tools/sprites/world_walls.py, world_walls.json): [first sprite, name, [4 variants]], drawn into the tile, block walking and sight
WORLD_WALLS = json.loads('''[[36000, "Sandstone Wall", [36000, 36001, 36002, 36003]], [36004, "Sandstone Wall (grain)", [36004, 36005, 36006, 36007]], [36010, "White Temple Wall", [36010, 36011, 36012, 36013]], [36014, "White Temple Wall (grain)", [36014, 36015, 36016, 36017]], [36020, "Red Brick Wall", [36020, 36021, 36022, 36023]], [36024, "Red Brick Wall (grain)", [36024, 36025, 36026, 36027]], [36030, "Mossy Stone Wall", [36030, 36031, 36032, 36033]], [36034, "Mossy Stone Wall (grain)", [36034, 36035, 36036, 36037]], [36040, "Cracked Stone Wall", [36040, 36041, 36042, 36043]], [36044, "Cracked Stone Wall (grain)", [36044, 36045, 36046, 36047]], [36050, "Dark Slate Wall", [36050, 36051, 36052, 36053]], [36054, "Dark Slate Wall (grain)", [36054, 36055, 36056, 36057]], [36060, "Timber-Framed Wall", [36060, 36061, 36062, 36063]], [36064, "Timber-Framed Wall (grain)", [36064, 36065, 36066, 36067]], [36070, "Fieldstone Wall", [36070, 36071, 36072, 36073]], [36074, "Fieldstone Wall (grain)", [36074, 36075, 36076, 36077]]]''')
WORLD_WALLS += [[1204, 'Granite Cliff (Stonehold: the game\'s pale granite, 1204 / 1206 at random)', [1204, 1206]],
                [1208, 'Granite Boulder (a lone rounded block)', [1208]]]      # Nov 17, Cody: Stonehold's rocks by name
# window walls (the game's own 4, then tools/sprites/game_wall_windows.py for the game's other walls, then world_windows.py for the new walls): [sprite, name, blocks 1 = walking only, you see through]; sprite+1 = its cut-down hidden form
WORLD_WINDOWS = json.loads('''[[1218, "Grey Brick Wall, window (the game's)", 1], [1232, "Red Stone Wall, window (the game's)", 1], [1168, "Marble Wall, window left (the game's)", 1], [1170, "Marble Wall, window right (the game's)", 1], [36700, "Greek Wall, window", 1], [36702, "Greek Wall II, window", 1], [36704, "Greek Wall III, window", 1], [36706, "Mine Wall (gold), window", 1], [36708, "Mine Wall (coal), window", 1], [36710, "Mine Wall (lava), window", 1], [36712, "Stone Wall, window", 1], [36714, "Stone Wall II, window", 1], [36716, "Stone Wall III, window", 1], [36718, "Stone Wall IV, window", 1], [36720, "Dark Stone Wall (pebbles), window", 1], [36722, "Stone Wall V, window", 1], [36724, "Black Stone Wall, window", 1], [36726, "Brown Stone Wall, window", 1], [36728, "Lava Wall, window", 1], [36730, "Black Stronghold Wall, window", 1], [36732, "Black Stronghold Wall II, window", 1], [36734, "Dark Stone Wall, window", 1], [36736, "Earth Wall, window", 1], [36738, "Earth Wall II, window", 1], [36740, "Black Stronghold Wall (hole), window", 1], [36742, "Black Stronghold Wall (hole II), window", 1], [36744, "Black Stronghold Wall (ember), window", 1], [36746, "Black Stronghold Wall (ember II), window", 1], [36748, "Black Stronghold Wall (ember III), window", 1], [36750, "Black Stronghold Wall (ember IV), window", 1], [36752, "Black Stronghold Wall (ember V), window", 1], [36754, "Lava Wall II, window", 1], [36756, "Green Glowing Stone Wall, window", 1], [36600, "Sandstone Wall, window", 1], [36604, "Sandstone Wall (grain), window", 1], [36608, "White Temple Wall, window", 1], [36612, "White Temple Wall (grain), window", 1], [36616, "Red Brick Wall, window", 1], [36620, "Red Brick Wall (grain), window", 1], [36624, "Mossy Stone Wall, window", 1], [36628, "Mossy Stone Wall (grain), window", 1], [36632, "Cracked Stone Wall, window", 1], [36636, "Cracked Stone Wall (grain), window", 1], [36640, "Dark Slate Wall, window", 1], [36644, "Dark Slate Wall (grain), window", 1], [36648, "Timber-Framed Wall, window", 1], [36652, "Timber-Framed Wall (grain), window", 1], [36656, "Fieldstone Wall, window", 1], [36660, "Fieldstone Wall (grain), window", 1]]''')
# new fences (tools/sprites/world_fences.py): [sprite, name, blocks]; six pieces a type like the game's Wooden Fence, sprite+1 = hidden copy
WORLD_FENCES = json.loads('''[[40100, "Split-Rail Fence, along y ↗", 1], [40102, "Split-Rail Fence, along x ↘", 1], [40104, "Split-Rail Fence, corner left", 1], [40106, "Split-Rail Fence, corner right", 1], [40108, "Split-Rail Fence, corner top", 1], [40110, "Split-Rail Fence, corner bottom", 1], [40120, "Wattle Fence, along y ↗", 1], [40122, "Wattle Fence, along x ↘", 1], [40124, "Wattle Fence, corner left", 1], [40126, "Wattle Fence, corner right", 1], [40128, "Wattle Fence, corner top", 1], [40130, "Wattle Fence, corner bottom", 1], [40140, "Wrought Iron Fence, along y ↗", 1], [40142, "Wrought Iron Fence, along x ↘", 1], [40144, "Wrought Iron Fence, corner left", 1], [40146, "Wrought Iron Fence, corner right", 1], [40148, "Wrought Iron Fence, corner top", 1], [40150, "Wrought Iron Fence, corner bottom", 1], [40160, "Low Fieldstone Wall, along y ↗", 1], [40162, "Low Fieldstone Wall, along x ↘", 1], [40164, "Low Fieldstone Wall, corner left", 1], [40166, "Low Fieldstone Wall, corner right", 1], [40168, "Low Fieldstone Wall, corner top", 1], [40170, "Low Fieldstone Wall, corner bottom", 1], [40180, "Log Palisade, along y ↗", 3], [40182, "Log Palisade, along x ↘", 3], [40184, "Log Palisade, corner left", 3], [40186, "Log Palisade, corner right", 3], [40188, "Log Palisade, corner top", 3], [40190, "Log Palisade, corner bottom", 3], [40200, "Hedge, along y ↗", 1], [40202, "Hedge, along x ↘", 1], [40204, "Hedge, corner left", 1], [40206, "Hedge, corner right", 1], [40208, "Hedge, corner top", 1], [40210, "Hedge, corner bottom", 1], [40220, "Brown Wooden Fence, along y ↗", 1], [40222, "Brown Wooden Fence, along x ↘", 1], [40224, "Brown Wooden Fence, corner left", 1], [40226, "Brown Wooden Fence, corner right", 1], [40228, "Brown Wooden Fence, corner top", 1], [40230, "Brown Wooden Fence, corner bottom", 1]]''')
# new plants (tools/sprites/world_plants.py): [sprite, name, blocks (1 walking, 2 sight)], drawn into the tile like the area brushes' trees
WORLD_PLANTS = [[38000, 'Saguaro', 1], [38001, 'Saguaro (left arm)', 1], [38002, 'Saguaro (right arm)', 1], [38003, 'Saguaro (no arms)', 1],
                [38004, 'Barrel cactus (flowers)', 1], [38005, 'Barrel cactus', 1], [38006, 'Prickly pear', 1],
                [38200, 'Reeds I', 0], [38202, 'Reeds II', 0], [38204, 'Reeds III', 0], [38206, 'Reeds IV', 0]]   # tools/sprites/world_marsh.py; N+1 the cut-down form
# stone arches and the bridges that widen them (tools/sprites/arch_bridge.py). An arch is two halves, the second 4 tiles
# from the first; the up-right one is the game's down-right arch mirrored. Wider: N bridges on the tiles right after the
# first half, the second half N tiles further.
WORLD_ARCHES = [[942, 'Arch ↘ first half', 1], [36401, 'Arch ↘ bridge', 0], [934, 'Arch ↘ second half (4 tiles ↘)', 1],
                [36402, 'Arch ↗ first half', 1], [36400, 'Arch ↗ bridge', 0], [36403, 'Arch ↗ second half (4 tiles ↗)', 1],
                # the 'light' look: specks out, grain softer
                [36404, 'Smooth arch ↘ first half', 1], [36406, 'Smooth arch ↘ bridge', 0], [36405, 'Smooth arch ↘ second half (4 tiles ↘)', 1],
                [36407, 'Smooth arch ↗ first half', 1], [36408, 'Smooth arch ↗ bridge', 0], [36409, 'Smooth arch ↗ second half (4 tiles ↗)', 1]]
# foundry, workshop and shop pieces (tools/sprites/world_foundry.py, Nov 17; Cody: for the Golem Foundry, armor shops, the
# market and the traders): [sprite, name, blocks]; each N+1 is its hide-walls copy
WORLD_PROPS = [[38400, 'Anvil on a log', 1], [38402, 'Anvil on a granite block', 1], [38404, 'Crucible of molten iron', 1],
               [38406, 'Quench bucket', 1], [38408, 'Grindstone', 1], [38410, 'Stack of iron ingots', 1], [38412, 'Casting mould', 1],
               [38414, 'Stone furnace', 3], [38416, 'Toppled iron golem', 1], [38418, 'Wrecked golem limbs', 1],
               [38424, 'Tool rack', 1], [38426, 'Stack of crates', 1],
               [38428, 'Crates, a barrel and a sack', 1], [38430, 'Stack of iron-bound crates', 1],
               # workbench pieces like the game's tables: each fills its tile, side by side they make one long bench
               [38432, 'Workbench piece, legs ↗', 1], [38434, 'Workbench piece', 1], [38436, 'Workbench piece, hammer and tongs', 1],
               [38438, 'Workbench piece, blade and chain', 1], [38440, 'Workbench piece, drawer shelf', 1], [38442, 'Workbench piece, legs and hammer ↗', 1],
               [38444, 'Workbench piece, legs ↘', 1], [38446, 'Workbench piece, legs and hammer ↘', 1]]
# new trees (tools/sprites/world_trees.py): one cell a kind paints one of its 4 at random; blocks like the game's trees
WORLD_TREES = [
    [38100, 'Autumn tree (orange)', 3, [38100, 38101, 38102, 38103]],
    [38104, 'Autumn tree (red)', 3, [38104, 38105, 38106, 38107]],
    [38108, 'Autumn tree (yellow)', 3, [38108, 38109, 38110, 38111]],
    [38120, 'Blossom tree', 3, [38120, 38121, 38122, 38123]],
    [38130, 'Birch', 3, [38130, 38131, 38132, 38133]],
    [38140, 'Willow', 3, [38140, 38141, 38142, 38143]],
    [38150, 'Pine', 3, [38150, 38151, 38152, 38153]],
    [38154, 'Snowy pine', 3, [38154, 38155, 38156, 38157]],
    [38160, 'Dead tree', 1, [38160, 38161, 38162, 38163]],
    [38164, 'Stump / log', 1, [38164, 38165, 38166, 38167]],
]
# cobwebbed copies (tools/sprites/cobwebs.py, 39000+): walls (3 at random), furniture (decoration only), loose webs
WORLD_COBWEBS = {"walls": [[39000, "Cobwebbed Brick wall", 3, [39000, 39001, 39002]], [39003, "Cobwebbed Dark stone wall", 3, [39003, 39004, 39005]], [39006, "Cobwebbed Dark stone wall II", 3, [39006, 39007, 39008]], [39009, "Cobwebbed Black stone wall", 3, [39009, 39010, 39011]], [39012, "Cobwebbed Marble wall", 3, [39012, 39013, 39014]], [39015, "Cobwebbed Red brick wall", 3, [39015, 39016, 39017]], [39018, "Cobwebbed Grey brick wall", 3, [39018, 39019, 39020]], [39021, "Cobwebbed Dark red wall", 3, [39021, 39022, 39023]], [39024, "Cobwebbed Green stone wall", 3, [39024, 39025, 39026]], [39027, "Cobwebbed Sandstone wall", 3, [39027, 39028, 39029]], [39030, "Cobwebbed White temple wall", 3, [39030, 39031, 39032]], [39033, "Cobwebbed Red brick wall II", 3, [39033, 39034, 39035]], [39036, "Cobwebbed Mossy stone wall", 3, [39036, 39037, 39038]], [39039, "Cobwebbed Cracked stone wall", 3, [39039, 39040, 39041]], [39042, "Cobwebbed Dark slate wall", 3, [39042, 39043, 39044]], [39045, "Cobwebbed Timber-framed wall", 3, [39045, 39046, 39047]], [39048, "Cobwebbed Fieldstone wall", 3, [39048, 39049, 39050]]], "furniture": [[39200, "Cobwebbed Chest", 1], [39201, "Cobwebbed Chest (open)", 1], [39202, "Cobwebbed Chest II", 1], [39203, "Cobwebbed Chest II (open)", 1], [39204, "Cobwebbed Bookshelf", 1], [39205, "Cobwebbed Bookshelf II", 1], [39206, "Cobwebbed Bookshelf III", 1], [39207, "Cobwebbed Bookshelf IV", 1], [39208, "Cobwebbed Bookshelf V", 1], [39209, "Cobwebbed Bookshelf VI", 1], [39210, "Cobwebbed Marble table", 1], [39211, "Cobwebbed Table with vase", 1], [39212, "Cobwebbed Table", 1], [39213, "Cobwebbed Red table", 1], [39214, "Cobwebbed Table with scroll", 1], [39215, "Cobwebbed Candle", 1], [39216, "Cobwebbed Red candle", 1], [39217, "Cobwebbed Candle holder", 1], [39218, "Cobwebbed Golden candlestick", 1], [39219, "Cobwebbed Golden candle", 1], [39220, "Cobwebbed Purple candle", 1], [39221, "Cobwebbed Purple candle II", 1], [39222, "Cobwebbed Black candle", 1], [39223, "Cobwebbed Candle holder II", 1], [39224, "Cobwebbed Marble candlestick", 1]], "webs": [[39300, "Hanging web ↘", 0], [39301, "Hanging web ↗", 0], [39302, "Web on the floor", 0], [39303, "Torn web scraps", 0], [39304, "Web with a spider", 0]], "doors": [[39100, "Cobwebbed Door I", [39100, 39101], 1216], [39102, "Cobwebbed Door II", [39102, 39103], 1212], [39104, "Cobwebbed Marble door", [39104, 39105], 514], [39106, "Cobwebbed White door", [39106, 39107], 502], [39108, "Cobwebbed Red door", [39108, 39109], 564], [39110, "Cobwebbed Red door II", [39110, 39111], 568], [39112, "Cobwebbed Earth door", [39112, 39113], 1284], [39114, "Cobwebbed Iron gate door", [39114, 39115], 980], [39116, "Cobwebbed Iron gate door II", [39116, 39117], 972], [39118, "Cobwebbed Oak door I", [39118, 39119], 36500], [39120, "Cobwebbed Oak door II", [39120, 39121], 36502], [39122, "Cobwebbed Dark wood door I", [39122, 39123], 36510], [39124, "Cobwebbed Dark wood door II", [39124, 39125], 36512], [39126, "Cobwebbed Iron-bound door I", [39126, 39127], 36520], [39128, "Cobwebbed Iron-bound door II", [39128, 39129], 36522], [39130, "Cobwebbed Iron door I", [39130, 39131], 36530], [39132, "Cobwebbed Iron door II", [39132, 39133], 36532], [39134, "Cobwebbed Temple door I", [39134, 39135], 36540], [39136, "Cobwebbed Temple door II", [39136, 39137], 36542], [39138, "Cobwebbed Sandstone door I", [39138, 39139], 36550], [39140, "Cobwebbed Sandstone door II", [39140, 39141], 36552], [39142, "Cobwebbed Iron gate I", [39142, 39143], 36560], [39144, "Cobwebbed Iron gate II", [39144, 39145], 36562], [39146, "Cobwebbed Curtain I", [39146, 39147], 36570], [39148, "Cobwebbed Curtain II", [39148, 39149], 36572]], "more": [[39400, "Cobwebbed Bare tree", 3], [39401, "Cobwebbed Dead tree", 1], [39402, "Cobwebbed Dead tree II", 1], [39403, "Cobwebbed Dead tree III", 1], [39404, "Cobwebbed Dead tree IV", 1], [39405, "Cobwebbed Stump", 1], [39406, "Cobwebbed Mossy stump", 1], [39407, "Cobwebbed Broken stump", 1], [39408, "Cobwebbed Fallen log", 1], [39409, "Cobwebbed Wooden fence", 1], [39410, "Cobwebbed Wooden fence II", 1], [39411, "Cobwebbed Fence corner I", 1], [39412, "Cobwebbed Fence corner II", 1], [39413, "Cobwebbed Fence corner III", 1], [39414, "Cobwebbed Fence corner IV", 1], [39415, "Cobwebbed Marble pillar", 3], [39416, "Cobwebbed Greek pillar", 3], [39417, "Cobwebbed Black pillar", 3], [39418, "Cobwebbed Sandstone column", 3], [39419, "Cobwebbed Pedestal", 1], [39420, "Cobwebbed Small white table", 1], [39421, "Cobwebbed Small red table", 1]]}
# marsh (tools/sprites/world_marsh.py, Nov 16): three more grounds with grass edges (marsh grass, marsh mud, murky water),
# and soft edges on a MARSH GRASS base (murky water, path or marsh mud creeping into marsh grass)
_WM = json.loads('''{"grass_base":{"marsh grass":{"plain":[35700,35701,35702,35703],"edges":{"1":35704,"2":35705,"3":35706,"4":35707,"5":35708,"6":35709,"7":35710,"8":35711,"9":35712,"10":35713,"11":35714,"12":35715,"13":35716,"14":35717,"15":35718,"16":35719,"20":35720,"24":35721,"28":35722,"32":35723,"33":35724,"40":35725,"41":35726,"48":35727,"56":35728,"64":35729,"65":35730,"66":35731,"67":35732,"80":35733,"96":35734,"97":35735,"112":35736,"128":35737,"130":35738,"132":35739,"134":35740,"144":35741,"148":35742,"160":35743,"176":35744,"192":35745,"194":35746,"208":35747,"224":35748,"240":35749}},"marsh mud":{"plain":[35750,35751,35752,35753],"edges":{"1":35754,"2":35755,"3":35756,"4":35757,"5":35758,"6":35759,"7":35760,"8":35761,"9":35762,"10":35763,"11":35764,"12":35765,"13":35766,"14":35767,"15":35768,"16":35769,"20":35770,"24":35771,"28":35772,"32":35773,"33":35774,"40":35775,"41":35776,"48":35777,"56":35778,"64":35779,"65":35780,"66":35781,"67":35782,"80":35783,"96":35784,"97":35785,"112":35786,"128":35787,"130":35788,"132":35789,"134":35790,"144":35791,"148":35792,"160":35793,"176":35794,"192":35795,"194":35796,"208":35797,"224":35798,"240":35799}},"murky water":{"plain":[35800,35801,35802,35803],"edges":{"1":35804,"2":35805,"3":35806,"4":35807,"5":35808,"6":35809,"7":35810,"8":35811,"9":35812,"10":35813,"11":35814,"12":35815,"13":35816,"14":35817,"15":35818,"16":35819,"20":35820,"24":35821,"28":35822,"32":35823,"33":35824,"40":35825,"41":35826,"48":35827,"56":35828,"64":35829,"65":35830,"66":35831,"67":35832,"80":35833,"96":35834,"97":35835,"112":35836,"128":35837,"130":35838,"132":35839,"134":35840,"144":35841,"148":35842,"160":35843,"176":35844,"192":35845,"194":35846,"208":35847,"224":35848,"240":35849}}},"marsh_base":{"murky water":{"1":35850,"2":35851,"3":35852,"4":35853,"5":35854,"6":35855,"7":35856,"8":35857,"9":35858,"10":35859,"11":35860,"12":35861,"13":35862,"14":35863,"15":35864,"16":35865,"20":35866,"24":35867,"28":35868,"32":35869,"33":35870,"40":35871,"41":35872,"48":35873,"56":35874,"64":35875,"65":35876,"66":35877,"67":35878,"80":35879,"96":35880,"97":35881,"112":35882,"128":35883,"130":35884,"132":35885,"134":35886,"144":35887,"148":35888,"160":35889,"176":35890,"192":35891,"194":35892,"208":35893,"224":35894,"240":35895},"marsh mud":{"1":35900,"2":35901,"3":35902,"4":35903,"5":35904,"6":35905,"7":35906,"8":35907,"9":35908,"10":35909,"11":35910,"12":35911,"13":35912,"14":35913,"15":35914,"16":35915,"20":35916,"24":35917,"28":35918,"32":35919,"33":35920,"40":35921,"41":35922,"48":35923,"56":35924,"64":35925,"65":35926,"66":35927,"67":35928,"80":35929,"96":35930,"97":35931,"112":35932,"128":35933,"130":35934,"132":35935,"134":35936,"144":35937,"148":35938,"160":35939,"176":35940,"192":35941,"194":35942,"208":35943,"224":35944,"240":35945},"path":{"1":35950,"2":35951,"3":35952,"4":35953,"5":35954,"6":35955,"7":35956,"8":35957,"9":35958,"10":35959,"11":35960,"12":35961,"13":35962,"14":35963,"15":35964,"16":35965,"20":35966,"24":35967,"28":35968,"32":35969,"33":35970,"40":35971,"41":35972,"48":35973,"56":35974,"64":35975,"65":35976,"66":35977,"67":35978,"80":35979,"96":35980,"97":35981,"112":35982,"128":35983,"130":35984,"132":35985,"134":35986,"144":35987,"148":35988,"160":35989,"176":35990,"192":35991,"194":35992,"208":35993,"224":35994,"240":35995},"forest floor":{"1":35650,"2":35651,"3":35652,"4":35653,"5":35654,"6":35655,"7":35656,"8":35657,"9":35658,"10":35659,"11":35660,"12":35661,"13":35662,"14":35663,"15":35664,"16":35665,"20":35666,"24":35667,"28":35668,"32":35669,"33":35670,"40":35671,"41":35672,"48":35673,"56":35674,"64":35675,"65":35676,"66":35677,"67":35678,"80":35679,"96":35680,"97":35681,"112":35682,"128":35683,"130":35684,"132":35685,"134":35686,"144":35687,"148":35688,"160":35689,"176":35690,"192":35691,"194":35692,"208":35693,"224":35694,"240":35695}}}''')
for _n, _g in _WM['grass_base'].items():
    WORLD_GROUND['sets'][_n] = {'plain': _g['plain'], 'edges': {int(m): s for m, s in _g['edges'].items()}}
WG_ORDER[1:1] = ['murky water']; WG_ORDER += ['marsh grass', 'marsh mud']
WORLD_MARSH = {n: {int(m): s for m, s in e.items()} for n, e in _WM['marsh_base'].items()}
WM_ORDER = ['murky water', 'path', 'marsh mud', 'forest floor']
WM_KIND = {1118: 'forest floor'}      # the game's forest ground (the Wolfwood) creeping into marsh grass
WM_BASE = set(WORLD_GROUND['sets']['marsh grass']['plain'])
WM_EDGE = {s for e in WORLD_MARSH.values() for s in e.values()}
# snowy grass (tools/sprites/world_snowgrass.py, Nov 17; Stonehold): a ground with grass edges, and soft edges on a SNOWY
# GRASS base (soft snow, path or dusty path creeping into snowy grass), handled like the marsh grass above
_WS = json.loads('''{"grass_base":{"snowy grass":{"plain":[36100,36101,36102,36103],"edges":{"1":36104,"2":36105,"3":36106,"4":36107,"5":36108,"6":36109,"7":36110,"8":36111,"9":36112,"10":36113,"11":36114,"12":36115,"13":36116,"14":36117,"15":36118,"16":36119,"20":36120,"24":36121,"28":36122,"32":36123,"33":36124,"40":36125,"41":36126,"48":36127,"56":36128,"64":36129,"65":36130,"66":36131,"67":36132,"80":36133,"96":36134,"97":36135,"112":36136,"128":36137,"130":36138,"132":36139,"134":36140,"144":36141,"148":36142,"160":36143,"176":36144,"192":36145,"194":36146,"208":36147,"224":36148,"240":36149}}},"snowy_base":{"soft snow":{"1":36150,"2":36151,"3":36152,"4":36153,"5":36154,"6":36155,"7":36156,"8":36157,"9":36158,"10":36159,"11":36160,"12":36161,"13":36162,"14":36163,"15":36164,"16":36165,"20":36166,"24":36167,"28":36168,"32":36169,"33":36170,"40":36171,"41":36172,"48":36173,"56":36174,"64":36175,"65":36176,"66":36177,"67":36178,"80":36179,"96":36180,"97":36181,"112":36182,"128":36183,"130":36184,"132":36185,"134":36186,"144":36187,"148":36188,"160":36189,"176":36190,"192":36191,"194":36192,"208":36193,"224":36194,"240":36195},"path":{"1":36196,"2":36197,"3":36198,"4":36199,"5":36200,"6":36201,"7":36202,"8":36203,"9":36204,"10":36205,"11":36206,"12":36207,"13":36208,"14":36209,"15":36210,"16":36211,"20":36212,"24":36213,"28":36214,"32":36215,"33":36216,"40":36217,"41":36218,"48":36219,"56":36220,"64":36221,"65":36222,"66":36223,"67":36224,"80":36225,"96":36226,"97":36227,"112":36228,"128":36229,"130":36230,"132":36231,"134":36232,"144":36233,"148":36234,"160":36235,"176":36236,"192":36237,"194":36238,"208":36239,"224":36240,"240":36241},"dusty path":{"1":36242,"2":36243,"3":36244,"4":36245,"5":36246,"6":36247,"7":36248,"8":36249,"9":36250,"10":36251,"11":36252,"12":36253,"13":36254,"14":36255,"15":36256,"16":36257,"20":36258,"24":36259,"28":36260,"32":36261,"33":36262,"40":36263,"41":36264,"48":36265,"56":36266,"64":36267,"65":36268,"66":36269,"67":36270,"80":36271,"96":36272,"97":36273,"112":36274,"128":36275,"130":36276,"132":36277,"134":36278,"144":36279,"148":36280,"160":36281,"176":36282,"192":36283,"194":36284,"208":36285,"224":36286,"240":36287}}}''')
for _n, _g in _WS['grass_base'].items():
    WORLD_GROUND['sets'][_n] = {'plain': _g['plain'], 'edges': {int(m): s for m, s in _g['edges'].items()}}
WG_ORDER += ['snowy grass']
WORLD_SNOWY = {n: {int(m): s for m, s in e.items()} for n, e in _WS['snowy_base'].items()}
WS_ORDER = ['soft snow', 'path', 'dusty path']
WS_BASE = set(WORLD_GROUND['sets']['snowy grass']['plain'])
WS_EDGE = {s for e in WORLD_SNOWY.values() for s in e.values()}
# ash (tools/sprites/world_ash.py, Nov 18; the Ashen Fields): ash and cinders, no grass edges; soft edges on an ASH base
# (cinders, soft snow or snowy grass creeping into ash), handled like the snowy grass above
_WA = json.loads('''{"plain":{"ash":[37100,37101,37102,37103],"cinders":[37104,37105,37106,37107]},"ash_base":{"cinders":{"1":37108,"2":37109,"3":37110,"4":37111,"5":37112,"6":37113,"7":37114,"8":37115,"9":37116,"10":37117,"11":37118,"12":37119,"13":37120,"14":37121,"15":37122,"16":37123,"20":37124,"24":37125,"28":37126,"32":37127,"33":37128,"40":37129,"41":37130,"48":37131,"56":37132,"64":37133,"65":37134,"66":37135,"67":37136,"80":37137,"96":37138,"97":37139,"112":37140,"128":37141,"130":37142,"132":37143,"134":37144,"144":37145,"148":37146,"160":37147,"176":37148,"192":37149,"194":37150,"208":37151,"224":37152,"240":37153},"soft snow":{"1":37154,"2":37155,"3":37156,"4":37157,"5":37158,"6":37159,"7":37160,"8":37161,"9":37162,"10":37163,"11":37164,"12":37165,"13":37166,"14":37167,"15":37168,"16":37169,"20":37170,"24":37171,"28":37172,"32":37173,"33":37174,"40":37175,"41":37176,"48":37177,"56":37178,"64":37179,"65":37180,"66":37181,"67":37182,"80":37183,"96":37184,"97":37185,"112":37186,"128":37187,"130":37188,"132":37189,"134":37190,"144":37191,"148":37192,"160":37193,"176":37194,"192":37195,"194":37196,"208":37197,"224":37198,"240":37199},"snowy grass":{"1":37200,"2":37201,"3":37202,"4":37203,"5":37204,"6":37205,"7":37206,"8":37207,"9":37208,"10":37209,"11":37210,"12":37211,"13":37212,"14":37213,"15":37214,"16":37215,"20":37216,"24":37217,"28":37218,"32":37219,"33":37220,"40":37221,"41":37222,"48":37223,"56":37224,"64":37225,"65":37226,"66":37227,"67":37228,"80":37229,"96":37230,"97":37231,"112":37232,"128":37233,"130":37234,"132":37235,"134":37236,"144":37237,"148":37238,"160":37239,"176":37240,"192":37241,"194":37242,"208":37243,"224":37244,"240":37245}}}''')
for _n, _p in _WA['plain'].items():
    WORLD_GROUND['sets'][_n] = {'plain': _p, 'edges': {}}
WG_ORDER += ['ash', 'cinders']
WORLD_ASH = {n: {int(m): s for m, s in e.items()} for n, e in _WA['ash_base'].items()}
WA_ORDER = ['cinders', 'soft snow', 'snowy grass']
WA_BASE = set(WORLD_GROUND['sets']['ash']['plain'])
WA_EDGE = {s for e in WORLD_ASH.values() for s in e.values()}
# the chasm (tools/sprites/world_chasm.py, Nov 19; Cody: "both" - a brush and a box button): a drop into dark mist with
# cliff walls under the ground beside it. 37400 + 2*mask + variant; the mask is which of six tiles are ground (not chasm,
# not the black void): (x-1,y)=1 (x,y+1)=2 (x-1,y+1)=4 (x-2,y+1)=8 (x-1,y+2)=16 (x-2,y+2)=32 - as build_spires.py does it
# Water below the ground works the same way (tools/sprites/world_water.py, Nov 19): sea cliffs 46000 + 16*mask +
# 4*(x%4) + (y%4) - its water is one picture 4 x 4 tiles big, so the sprite follows the map position.
# Low banks 48026 and the stone canal 47024 the same way, their water 3 x 3 tiles big: + 9*mask + 3*(x%3) + (y%3).
# DROPS: name, first sprite, sprites per mask, the water picture's size in tiles (0: no picture - keep the tile's own variant)
DROPS = [('chasm', 37400, 2, 0), ('sea', 46000, 16, 4), ('banks', 48026, 9, 3), ('canal', 47024, 9, 3)]
CHASM_NB = ((-1, 0, 1), (0, 1, 2), (-1, 1, 4), (-2, 1, 8), (-1, 2, 16), (-2, 2, 32))
def drop_of(s):
    for d in DROPS:
        if d[1] <= s < d[1] + 64 * d[2]:
            return d
    return None
is_chasm = lambda s: drop_of(s) is not None          # any drop: chasm or water
# Ledges (tools/sprites/world_ledge.py, Nov 19; Cody: "a ledge higher than the one below"): LOWER ground one step
# (13 px earth face) or two (26 px, earth over rock) below the ground beside it. Mask: higher ground at the chasm's six
# tiles plus (x+1,y)=64 and (x,y-1)=128 (a dark line where the higher ground lies in front). Levels: ground 0, lower -1,
# deep -2; a tile is higher if its level is above this one's (the void and the drops never are).
# LEDGES: name, first sprite, layout, level. ledge: base + 4*mask + k; cliff: mask 0 -> base + k, else base + 3 + mask
LEDGES = [('lower grass', 48602, 'ledge', -1), ('deep grass', 49626, 'cliff', -2)]
LEDGE_NB = CHASM_NB + ((1, 0, 64), (0, -1, 128))
def ledge_of(s):
    for L in LEDGES:
        if L[1] <= s < L[1] + (1024 if L[2] == 'ledge' else 259):
            return L
    return None
def level_of(s):
    L = ledge_of(s)
    return L[3] if L else -99 if s == 1008 or drop_of(s) else 0
def ledge_sprite(L, m, k):
    return L[1] + 4 * m + k if L[2] == 'ledge' else (L[1] + k if m == 0 else L[1] + 3 + m)
def ledge_k(L, s):
    o = s - L[1]
    return o % 4 if L[2] == 'ledge' else (o if o < 4 else (o - 3) % 4)
# Steps up a ledge (tools/sprites/world_steps.py): pieces (objects) on the tiles a flight covers, every mix of flights side
# by side; a tile is a flight's own tile (where it was put) when its piece holds offset (0, 0). STEP_KINDS: direction
# (N: up toward x-1, E: toward y+1), wall height, offsets from the flight's tile, {bits: sprite}
STEP_KINDS = [['N', 13, [(0, -1), (0, 0)], {1: 37532, 2: 37533, 3: 37534}], ['E', 13, [(0, 0), (1, 0)], {1: 37535, 2: 37536, 3: 37537}], ['N', 26, [(0, -1), (0, 0), (1, -2), (1, -1)], {1: 37538, 2: 37539, 3: 37540, 4: 37541, 5: 37542, 6: 37543, 7: 37544, 8: 37545, 9: 37546, 10: 37547, 11: 37548, 12: 37549, 13: 37550, 14: 37551, 15: 37552}], ['E', 26, [(0, 0), (1, -1), (1, 0), (2, -1)], {1: 37553, 2: 37554, 3: 37555, 4: 37556, 5: 37557, 6: 37558, 7: 37559, 8: 37560, 9: 37561, 10: 37562, 11: 37563, 12: 37564, 13: 37565, 14: 37566, 15: 37567}]]
STEP_OF = {sp: (i, b) for i, k in enumerate(STEP_KINDS) for b, sp in k[3].items()}
for _L in LEDGES:
    WORLD_GROUND['sets'][_L[0]] = {'plain': [ledge_sprite(_L, 0, k) for k in range(4)], 'edges': {}}
for _d in DROPS:     # the brushes: walls come by themselves
    WORLD_GROUND['sets'][_d[0]] = {'plain': [_d[1] + k for k in range(_d[2])], 'edges': {}}
WG_PLAIN = {s: n for n, g in WORLD_GROUND['sets'].items() for s in g['plain']}
WG_EDGE = {s for g in WORLD_GROUND['sets'].values() for s in g['edges'].values()}
WG_GRASS = set(WORLD_GROUND['grass'])
for _g in WORLD_GROUND['sets'].values():
    FLOOR_SETS[_g['plain'][0]] = list(_g['plain'])


def wg_mask(is_ground):
    m = 0
    for k, (dx, dy) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
        if is_ground(dx, dy):
            m |= 1 << k
    for k, (dx, dy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        if is_ground(dx, dy) and not m & (1 << k) and not m & (1 << ((k + 1) % 4)):
            m |= 16 << k
    return m


def cstr(b):
    return b.split(b'\0', 1)[0].decode('latin-1')


# ---------------------------------------------------------------- NPC dialogue (.dat/npctalk.dat, read by npctalk.c)
OPS = ('=', '!=', '<', '>', '<=', '>=')


def talk_parse(text):
    quests, npcs, cur, e = {}, {}, None, None
    steps, chests, chest, order, qrew, clears, alias = {}, {}, None, {}, {}, {}, {}
    corder, crank = {}, {}
    kills = {}
    fks = {}
    fkone = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        w = line.split(None, 1)
        k, rest = w[0], (w[1] if len(w) > 1 else '')
        a = rest.split()
        try:
            if chest is not None:
                if k == 'end':
                    chest = None
                elif k == 'refill' and a:
                    chest['refill'] = int(a[0])
                elif k == 'once':
                    chest['once'] = 1
                elif k == 'first' and a:
                    chest['first'] = int(a[0])
                elif k == 'reward' and a:
                    if a[0] in ('item', 'unique', 'gold'): chest['rewards'].append({'type': a[0], 'v': int(a[1]), 'w': int(a[2])})
                    elif a[0] == 'nothing': chest['rewards'].append({'type': 'nothing', 'w': int(a[1])})
                    elif a[0] == 'tier' and len(a) >= 7:
                        chest['rewards'].append({'type': 'tier', 'tiers': a[1].split(','), 'metals': 'fit' if a[2] in ('fit', 'any') else a[2].split(','),
                                                 'piece': a[3], 'lo': int(a[4]), 'hi': int(a[5]), 'w': int(a[6])})
                    elif a[0] == 'tier':        # the older form: tier metal piece weight (its level: the metal's own range)
                        chest['rewards'].append({'type': 'tier', 'tiers': [a[1]], 'metals': 'fit' if a[2] == 'any' else [a[2]],
                                                 'piece': a[3], 'lo': 0, 'hi': 0, 'w': int(a[4])})
                continue
            if k == 'chest' and len(a) >= 2:
                chest = {'refill': 0, 'once': 0, 'rewards': []}
                chests['%d,%d' % (int(a[0]), int(a[1]))] = chest
                cur, e = None, None
                continue
            if k == 'fkone' and a:                   # a named one-of-a-kind enemy's first kill ("You killed X for the first time")
                fkone.add((int(a[0]), 'the' if len(a) > 1 and a[1] == 'the' else ''))
                continue
            if k == 'fk' and len(a) >= 2:             # first kills: fk <monster class> <name> (npctalk.c; Nov 20)
                fks[int(a[0])] = rest.split(None, 1)[1].strip()
                continue
            if k == 'clear' and len(a) >= 4:          # area clears (Quests page): id, exp, again as Seyan'Du, zone name
                c = clears.setdefault(int(a[0]), {'id': int(a[0]), 'label': '', 'npcs': []})
                c.update({'exp': int(a[1]), 'seyan': int(a[2]), 'zone': rest.split(None, 3)[3].strip()})
                continue
            if k == 'clearlabel' and a:
                clears.setdefault(int(a[0]), {'id': int(a[0]), 'npcs': [], 'exp': 0, 'seyan': 1, 'zone': ''})['label'] = rest.split(None, 1)[1].strip() if len(a) > 1 else ''
                continue
            if k == 'clearnpc' and a:
                clears.setdefault(int(a[0]), {'id': int(a[0]), 'npcs': [], 'exp': 0, 'seyan': 1, 'zone': '', 'label': ''})['npcs'] += [int(v) for v in a[1:] if v.isdigit()]
                continue
            if k.startswith('kq') and a:                # kill quests (Quests page)
                kq_parse_line(kills, k, a, rest)
                continue
            if k == 'qreward' and len(a) >= 4:        # item quest: times, first times, gold (Quests page); then qstage lines
                v = [int(x) for x in a[1:7] if x.lstrip('-').isdigit()]
                old = qrew.get(int(a[0]), {})
                r = qrew[int(a[0])] = {'lim': v[0], 'first': v[1], 'gold': v[2], 'st': [], 'rmin': old.get('rmin', -1), 'rmax': old.get('rmax', -1), 'n': old.get('n', 1)}
                if len(v) >= 6 and any(v[3:6]):      # the older one-step form
                    r['st'].append([0, v[3], v[4], v[5]])
            elif k == 'qcount' and len(a) >= 2:        # how many of the first reward's item
                qrew.setdefault(int(a[0]), {'lim': 0, 'first': 0, 'gold': 0, 'st': []})['n'] = max(1, int(a[1]))
            elif k == 'qrank' and len(a) >= 3:         # who may do it: lowest and highest rank, -1 = none
                r = qrew.setdefault(int(a[0]), {'lim': 0, 'first': 0, 'gold': 0, 'st': []})
                r['rmin'], r['rmax'] = int(a[1]), int(a[2])
            elif k == 'qclass' and len(a) >= 4 and not a[1].isdigit():   # class rewards: classes (joined by |), skill, item (-1 = as for everyone)
                r = qrew.setdefault(int(a[0]), {'lim': 0, 'first': 0, 'gold': 0, 'st': []})
                r.setdefault('cls', []).append({'c': a[1].lower(), 's': [int(v) for v in a[2].split(',') if v.lstrip('-').isdigit()] or [-1], 'i': int(a[3])})
            elif k == 'qstage' and len(a) >= 5 and int(a[0]) in qrew:
                qrew[int(a[0])]['st'].append([int(x) for x in a[1:5]])
            elif k == 'qalias' and len(a) >= 2:         # an extra item quest of an NPC: quest template (an unplaced copy), the NPC
                alias[int(a[0])] = int(a[1])
            elif k == 'order' and len(a) >= 2:          # #quest list order (Quests page): template, place (-1 = not listed)
                order[int(a[0])] = int(a[1])
            elif k == 'corder' and len(a) >= 2:         # a chain quest's place in #quest (-1 = not listed)
                corder[int(a[0])] = int(a[1])
            elif k == 'crank' and len(a) >= 3:          # a chain quest's ranks
                crank[int(a[0])] = [int(a[1]), int(a[2])]
            elif k == 'quest' and a:
                quests[int(a[0])] = rest.split(None, 1)[1] if len(a) > 1 else ''
            elif k == 'step' and len(a) >= 2:
                steps.setdefault(int(a[0]), []).append([int(a[1]), rest.split(None, 2)[2] if len(a) > 2 else ''])
            elif k == 'npc' and a:
                cur, e = int(a[0]), None
                npcs.setdefault(cur, [])
            elif k == 'at' and len(a) >= 2:
                cur, e = '@%d,%d' % (int(a[0]), int(a[1])), None
                npcs.setdefault(cur, [])
            elif k == 'when' and cur is not None and a:
                e = {'when': 'use' if isinstance(cur, str) else a[0] if a[0] in ('give', 'kill', 'near', 'money') else 'say', 'words': '', 'item': 0, 'conds': [], 'answers': [], 'acts': []}
                if a[0] in ('give', 'money'):
                    e['item'] = int(a[1])
                else:
                    e['words'] = rest.split(None, 1)[1] if len(a) > 1 else ''
                npcs[cur].append(e)
            elif e is None:
                continue
            elif k == 'end':
                e = None
            elif k == 'if':
                if a[0] == 'quest': e['conds'].append({'type': 'quest', 'n': int(a[1]), 'op': a[2], 'v': int(a[3])})
                elif a[0] == 'has': e['conds'].append({'type': 'has', 't': int(a[1])})
                elif a[0] == '!has': e['conds'].append({'type': 'hasnot', 't': int(a[1])})
                elif a[0] == 'rank': e['conds'].append({'type': 'rank', 'op': a[1], 'v': int(a[2])})
                elif a[0] == 'area': e['conds'].append({'type': 'area', 's': rest.split(None, 1)[1] if len(a) > 1 else ''})
                elif a[0] == 'skill': e['conds'].append({'type': 'skill', 'n': int(a[1]), 'op': a[2], 'v': int(a[3])})
                elif a[0] == 'gold': e['conds'].append({'type': 'gold', 'op': a[1], 'v': int(a[2])})
                elif a[0] == 'done': e['conds'].append({'type': 'done', 't': int(a[1]), 'op': a[2], 'v': int(a[3])})
                elif a[0] in ('class', '!class') and len(a) > 1:   # the player's class: names joined by |
                    e['conds'].append({'type': 'class', 'not': a[0] == '!class', 'c': a[1].lower()})
            elif k == 'answer':
                e['answers'].append(rest)
            elif k in ('set', 'add') and a[0] == 'quest':
                e['acts'].append({'type': k, 'n': int(a[1]), 'v': int(a[2])})
            elif k == 'give' and a[0] in ('item', 'exp', 'gold', 'luck'):
                e['acts'].append({'type': a[0], 'v': int(a[1])})
            elif k in ('tell', 'announce'):
                e['acts'].append({'type': k, 's': rest})
            elif k == 'teach' and a[0] == 'skill':
                e['acts'].append({'type': 'skill', 'v': int(a[1])})
            elif k == 'teleport':
                e['acts'].append({'type': 'teleport', 'x': int(a[0]), 'y': int(a[1])})
            elif k == 'take' and a[0] == 'item':
                e['acts'].append({'type': 'take', 'v': int(a[1])})
            elif k == 'take' and a[0] == 'gold':
                e['acts'].append({'type': 'takegold', 'v': int(a[1])})
            elif k == 'cast' and len(a) >= 2:
                e['acts'].append({'type': 'cast', 's': a[0], 'v': int(a[1])})
            elif k in ('keep', 'pass'):
                e['acts'].append({'type': k})
        except (IndexError, ValueError):
            continue
    return {'names': quests, 'steps': steps, 'chests': chests, 'order': order, 'qrew': qrew, 'clears': clears, 'alias': alias, 'corder': corder, 'crank': crank,
            'kills': {i: k for i, k in kills.items() if k['giver'] > 0}, 'fks': fks, 'fkone': sorted(fkone)}, npcs


# kill quests (npctalk.c "kq" lines; the Quests page; the top of npctalk.c lists them all)
KQ_TEXTS = ('offer', 'accept', 'busy', 'done', 'low', 'high', 'class', 'max', 'late', 'wait', 'full', 'req')


def kq_new(i):
    return {'id': i, 'giver': 0, 'count': 5, 'limit': 1, 'exp': 0, 'gold': 0, 'item': 0, 'skill': 0, 'first': 0, 'st': [],
            'kill': '', 'zone': '', 'label': '', 'rmin': -1, 'rmax': -1, 'vmin': -1, 'vmax': -1, 'cls': '', 'tlimit': 0, 'cool': 0, 'txt': {},
            'req': [], 'sets': []}


def cond_parse(a, rest):
    """an "if" condition (the words after "if") -> the editor's condition dict, or None"""
    if a[0] == 'quest': return {'type': 'quest', 'n': int(a[1]), 'op': a[2], 'v': int(a[3])}
    if a[0] == 'has': return {'type': 'has', 't': int(a[1])}
    if a[0] == '!has': return {'type': 'hasnot', 't': int(a[1])}
    if a[0] == 'rank': return {'type': 'rank', 'op': a[1], 'v': int(a[2])}
    if a[0] == 'area': return {'type': 'area', 's': rest.split(None, 1)[1] if len(a) > 1 else ''}
    if a[0] == 'skill': return {'type': 'skill', 'n': int(a[1]), 'op': a[2], 'v': int(a[3])}
    if a[0] == 'gold': return {'type': 'gold', 'op': a[1], 'v': int(a[2])}
    if a[0] == 'done': return {'type': 'done', 't': int(a[1]), 'op': a[2], 'v': int(a[3])}
    if a[0] in ('class', '!class') and len(a) > 1: return {'type': 'class', 'not': a[0] == '!class', 'c': a[1].lower()}
    return None


def cond_line(c):
    """the editor's condition dict -> the words after "if" (or '' if it is not complete)"""
    ty, clean = c.get('type'), lambda v: ' '.join(str(v).split())
    if ty == 'quest' and c.get('op') in OPS: return 'quest %d %s %d' % (int(c['n']), c['op'], int(c['v']))
    if ty == 'has': return 'has %d' % int(c['t'])
    if ty == 'hasnot': return '!has %d' % int(c['t'])
    if ty == 'rank' and c.get('op') in OPS: return 'rank %s %d' % (c['op'], int(c['v']))
    if ty == 'area' and clean(c.get('s', '')): return 'area ' + clean(c['s']).lower()
    if ty == 'skill' and c.get('op') in OPS: return 'skill %d %s %d' % (int(c['n']), c['op'], int(c['v']))
    if ty == 'gold' and c.get('op') in OPS: return 'gold %s %d' % (c['op'], int(c['v']))
    if ty == 'done' and c.get('op') in OPS and int(c.get('t', 0)) > 0: return 'done %d %s %d' % (int(c['t']), c['op'], int(c['v']))
    if ty == 'class' and re.fullmatch(r'[a-z|]+', str(c.get('c', ''))): return '%sclass %s' % ('!' if c.get('not') else '', c['c'])
    return ''


def kq_parse_line(kills, k, a, rest):
    i = int(a[0])
    q = kills.setdefault(i, kq_new(i))
    tail = rest.split(None, 1)[1].strip() if len(a) > 1 else ''
    if k == 'kq' and len(a) >= 7:
        q.update(dict(zip(('giver', 'count', 'limit', 'exp', 'gold', 'item'), [int(v) for v in a[1:7]])))
    elif k in ('kqkill', 'kqzone', 'kqlabel'):
        q[k[2:]] = tail
    elif k in ('kqrank', 'kqvrank') and len(a) >= 3:
        p = 'r' if k == 'kqrank' else 'v'
        q[p + 'min'], q[p + 'max'] = int(a[1]), int(a[2])
    elif k == 'kqclass' and len(a) >= 2:
        q['cls'] = a[1].lower()
    elif k == 'kqtime' and len(a) >= 3:
        q['tlimit'], q['cool'] = int(a[1]), int(a[2])
    elif k == 'kqskill' and len(a) >= 2:
        q['skill'] = int(a[1])
    elif k == 'kqfirst' and len(a) >= 2:
        q['first'] = int(a[1])
    elif k == 'kqstage' and len(a) >= 5:
        q['st'].append([int(v) for v in a[1:5]])
    elif k == 'kqif' and len(a) >= 2:
        c = cond_parse(a[1:], rest.split(None, 1)[1])
        if c: q['req'].append(c)
    elif k == 'kqset' and len(a) >= 4 and a[1] in ('set', 'add'):
        q['sets'].append({'type': a[1], 'n': int(a[2]), 'v': int(a[3])})
    elif k == 'kqtext' and len(a) >= 2 and a[1] in KQ_TEXTS:
        q['txt'][a[1]] = rest.split(None, 2)[2].strip() if len(a) > 2 else ''


def kq_lines(i, k, name):
    out = ['kq %d %d %d %d %d %d %d %s' % (i, int(k['giver']), max(1, int(k.get('count', 1))), max(0, int(k.get('limit', 0))),
                                         max(0, int(k.get('exp', 0))), max(0, int(k.get('gold', 0))), max(0, int(k.get('item', 0))), name)]
    for key in ('kill', 'zone', 'label'):
        v = ' '.join(str(k.get(key, '')).split())
        if v:
            out.append('kq%s %d %s' % (key, i, v))
    if int(k.get('rmin', -1)) >= 0 or int(k.get('rmax', -1)) >= 0:
        out.append('kqrank %d %d %d' % (i, int(k.get('rmin', -1)), int(k.get('rmax', -1))))
    if int(k.get('vmin', -1)) >= 0 or int(k.get('vmax', -1)) >= 0:
        out.append('kqvrank %d %d %d' % (i, int(k.get('vmin', -1)), int(k.get('vmax', -1))))
    if str(k.get('cls', '')).strip():
        out.append('kqclass %d %s' % (i, str(k['cls']).strip().lower()))
    if int(k.get('tlimit', 0)) > 0 or int(k.get('cool', 0)) > 0:
        out.append('kqtime %d %d %d' % (i, max(0, int(k.get('tlimit', 0))), max(0, int(k.get('cool', 0)))))
    if int(k.get('skill', 0)) > 0:
        out.append('kqskill %d %d' % (i, int(k['skill'])))
    st = [s for s in (k.get('st') or [])][:7]
    if int(k.get('first', 0)) > 0 and st:
        out.append('kqfirst %d %d' % (i, int(k['first'])))
        for x in st:
            out.append('kqstage %d %d %d %d %d' % (i, *[max(0, int(v)) for v in (list(x) + [0] * 4)[:4]]))
    for c in (k.get('req') or [])[:8]:
        w = cond_line(c)
        if w:
            out.append('kqif %d %s' % (i, w))
    for x in (k.get('sets') or [])[:4]:
        if x.get('type') in ('set', 'add') and 1 <= int(x.get('n', 0)) <= 255:
            out.append('kqset %d %s %d %d' % (i, x['type'], int(x['n']), int(x.get('v', 0))))
    for t in KQ_TEXTS:
        v = ' '.join(str((k.get('txt') or {}).get(t, '')).split())
        if v:
            out.append('kqtext %d %s %s' % (i, t, v))
    return out


def talk_text(quests, npcs, names):
    out = ['# MyV2 custom NPC dialogue, kill tracking and quest steps - written by the MyV2 Editor (the server reads it: npctalk.c)', '']
    qn, qs = quests.get('names', {}), quests.get('steps', {})
    od = {int(t): int(v) for t, v in (quests.get('order') or {}).items() if int(v)}
    if od:
        out.append('# #quest list: order <NPC template> <place> (-1 = not listed) - the Quests page')
        for t in sorted(od, key=lambda t: (od[t] < 0, abs(od[t]), t)):
            out.append('order %d %d %s' % (t, od[t], names.get(t, '')))
        out.append('')
    co = {int(n): int(v) for n, v in (quests.get('corder') or {}).items() if int(v)}
    cr = {int(n): v for n, v in (quests.get('crank') or {}).items() if int(v[0]) >= 0 or int(v[1]) >= 0}
    if co or cr:
        out.append('# chain quests in #quest: corder <quest> <place> (-1 = not listed), crank <quest> <lowest> <highest rank> - the Quests page')
        for n in sorted(co): out.append('corder %d %d' % (n, co[n]))
        for n in sorted(cr): out.append('crank %d %d %d' % (n, int(cr[n][0]), int(cr[n][1])))
        out.append('')
    al = {int(t): int(n) for t, n in (quests.get('alias') or {}).items() if int(t) != int(n)}
    if al:
        out.append('# extra item quests of an NPC: qalias <quest template (an unplaced copy of the NPC)> <NPC template> - the Quests page')
        for t in sorted(al):
            out.append('qalias %d %d %s' % (t, al[t], names.get(al[t], '')))
        out.append('')
    qr = {int(t): r for t, r in (quests.get('qrew') or {}).items() if r.get('lim') or r.get('first') or r.get('gold') or r.get('st')
          or r.get('rmin', -1) >= 0 or r.get('rmax', -1) >= 0 or r.get('cls') or int(r.get('n', 1) or 1) > 1}
    if qr:
        out.append('# item quests: qreward <NPC template> <times, 0 = forever> <the first reward for the first n times> <its gold>,')
        out.append('# then qstage <NPC template> <times, 0 = every time after> <item> <exp> <gold> for each later reward (gold in silver)')
        for t in sorted(qr):
            r = qr[t]
            out.append('qreward %d %d %d %d %s' % (t, int(r.get('lim', 0)), int(r.get('first', 0)), int(r.get('gold', 0)), names.get(t, '')))
            for st in (r.get('st') or [])[:7]:
                out.append('qstage %d %d %d %d %d' % (t, *[max(0, int(v)) for v in (list(st) + [0] * 4)[:4]]))
            if int(r.get('n', 1) or 1) > 1:
                out.append('qcount %d %d' % (t, min(50, int(r['n']))))
            if r.get('rmin', -1) >= 0 or r.get('rmax', -1) >= 0:
                out.append('qrank %d %d %d' % (t, int(r.get('rmin', -1)), int(r.get('rmax', -1))))
            for c in (r.get('cls') or []):
                sk = c['s'] if isinstance(c['s'], list) else [c['s']]
                out.append('qclass %d %s %s %d' % (t, c['c'], ','.join(str(int(v)) for v in sk[:4]) or '-1', int(c['i'])))
        out.append('')
    fk = quests.get('fks') or {}
    if fk:
        out.append('# first kills: fk <monster class> <name> ("You just killed your first <name>"; the class is each NPC template\'s class)')
        for i in sorted(fk, key=int):
            if str(fk[i]).strip():
                out.append('fk %d %s' % (int(i), ' '.join(str(fk[i]).split())))
        for i, art in sorted((int(c[0]), c[1]) if isinstance(c, (list, tuple)) else (int(c), '') for c in (quests.get('fkone') or [])):
            out.append(('fkone %d %s' % (i, art)).strip())
        out.append('')
    cl = quests.get('clears') or {}
    if cl:
        out.append('# area clears: clear <id> <exp> <again as Seyan\'Du 0/1> <zone>; clearlabel <id> <text>; clearnpc <id> <NPC templates> - the Quests page')
        for i in sorted(cl, key=int):
            c = cl[i]
            if not str(c.get('zone', '')).strip():
                continue
            out.append('clear %d %d %d %s' % (int(i), int(c.get('exp', 0)), 1 if c.get('seyan') else 0, ' '.join(str(c['zone']).split())))
            if str(c.get('label', '')).strip():
                out.append('clearlabel %d %s' % (int(i), ' '.join(str(c['label']).split())))
            cnp = [int(t) for t in c.get('npcs', []) if int(t) > 0][:64]
            for k in range(0, len(cnp), 16):
                out.append('clearnpc %d %s' % (int(i), ' '.join(str(t) for t in cnp[k:k + 16])))
        out.append('')
    kl = quests.get('kills') or {}
    if kl:
        out.append('# kill quests: kq <id> <giver template> <count> <times, 0 = forever> <exp> <gold in silver> <item>, then kqkill, kqzone,')
        out.append('# kqlabel, kqrank, kqvrank, kqclass, kqtime, kqskill, kqfirst, kqstage, kqtext lines (see npctalk.c) - the Quests page')
        for i in sorted(kl, key=int):
            k = kl[i]
            if int(k.get('giver', 0)) <= 0 or not str(k.get('kill', '')).strip():
                continue
            out += kq_lines(int(i), k, names.get(int(k['giver']), ''))
        out.append('')
    for n in sorted(set(qn) | set(qs)):
        out.append('quest %d %s' % (n, ' '.join(str(qn.get(n, '')).split())))
        for v, t in sorted(qs.get(n, []), key=lambda x: int(x[0])):
            if str(t).strip():
                out.append('step %d %d %s' % (n, int(v), ' '.join(str(t).split())))
    for key, c in sorted(quests.get('chests', {}).items()):
        if not c.get('rewards') and not c.get('first'):
            continue
        x, y = key.split(',')
        out += ['', 'chest %d %d %s' % (int(x), int(y), names.get('chest ' + key, ''))]
        if int(c.get('refill', 0) or 0) > 0: out.append('refill %d' % int(c['refill']))
        if c.get('once'): out.append('once player')
        if int(c.get('first', 0) or 0) > 0: out.append('first %d' % int(c['first']))
        for r in c['rewards']:
            w = max(1, int(r.get('w', 1)))
            if r['type'] in ('item', 'unique', 'gold'): out.append('reward %s %d %d' % (r['type'], int(r['v']), w))
            elif r['type'] == 'nothing': out.append('reward nothing %d' % w)
            elif r['type'] == 'tier':
                tiers = [t for t in (r.get('tiers') or ['magic']) if t in ('magic', 'rare', 'epic')] or ['magic']
                mets = r.get('metals') or 'fit'
                mets = 'fit' if mets == 'fit' else ','.join(m for m in mets if m in ('bronze', 'steel', 'golden', 'emerald', 'crystal', 'titanium')) or 'fit'
                lo, hi = int(r.get('lo') or 0), int(r.get('hi') or 0)
                out.append('reward tier %s %s %s %d %d %d' % (','.join(tiers), mets, r.get('piece', 'any') if r.get('piece') in ('helm', 'armor') else 'any', lo, max(lo, hi), w))
        out.append('end')
    for t in sorted(npcs, key=lambda k: (isinstance(k, str), str(k).zfill(12))):
        if not npcs[t]:
            continue
        if isinstance(t, str):
            x, y = t[1:].split(',')
            out += ['', 'at %d %d %s' % (int(x), int(y), names.get(t, ''))]
        else:
            out += ['', 'npc %d %s' % (t, names.get(t, ''))]
        for e in npcs[t]:
            clean = lambda x: ' '.join(str(x).split())
            if isinstance(t, str) or e.get('when') == 'use': out.append('when use')
            elif e.get('when') == 'give': out.append('when give %d' % int(e.get('item', 0)))
            elif e.get('when') == 'kill': out.append('when kill ' + clean(e.get('words', '')).lower())
            elif e.get('when') == 'near': out.append('when near')
            elif e.get('when') == 'money': out.append('when money %d' % max(1, int(e.get('item', 1) or 1)))
            else: out.append('when say ' + clean(e.get('words', '')).lower())
            for c in e.get('conds', []):
                ty = c.get('type')
                if ty == 'quest' and c.get('op') in OPS: out.append('if quest %d %s %d' % (int(c['n']), c['op'], int(c['v'])))
                elif ty == 'has': out.append('if has %d' % int(c['t']))
                elif ty == 'hasnot': out.append('if !has %d' % int(c['t']))
                elif ty == 'rank' and c.get('op') in OPS: out.append('if rank %s %d' % (c['op'], int(c['v'])))
                elif ty == 'area' and clean(c.get('s', '')): out.append('if area ' + clean(c['s']).lower())
                elif ty == 'skill' and c.get('op') in OPS: out.append('if skill %d %s %d' % (int(c['n']), c['op'], int(c['v'])))
                elif ty == 'gold' and c.get('op') in OPS: out.append('if gold %s %d' % (c['op'], int(c['v'])))
                elif ty == 'done' and c.get('op') in OPS and int(c.get('t', 0)) > 0: out.append('if done %d %s %d' % (int(c['t']), c['op'], int(c['v'])))
                elif ty == 'class' and re.fullmatch(r'[a-z|]+', str(c.get('c', ''))): out.append('if %sclass %s' % ('!' if c.get('not') else '', c['c']))
            for a in e.get('answers', []):
                if clean(a):
                    out.append('answer ' + clean(a)[:400])
            for a in e.get('acts', []):
                ty = a.get('type')
                if ty in ('set', 'add'): out.append('%s quest %d %d' % (ty, int(a['n']), int(a['v'])))
                elif ty in ('item', 'exp', 'gold', 'luck'): out.append('give %s %d' % (ty, int(a['v'])))
                elif ty in ('tell', 'announce') and clean(a.get('s', '')): out.append('%s %s' % (ty, clean(a['s'])[:400]))
                elif ty == 'skill': out.append('teach skill %d' % int(a['v']))
                elif ty == 'teleport': out.append('teleport %d %d' % (int(a['x']), int(a['y'])))
                elif ty == 'take': out.append('take item %d' % int(a['v']))
                elif ty == 'takegold' and int(a.get('v', 0)) > 0: out.append('take gold %d' % int(a['v']))
                elif ty == 'cast' and a.get('s') in ('bless', 'protect', 'enhance', 'mshield', 'light', 'heal'): out.append('cast %s %d' % (a['s'], max(1, int(a['v']))))
                elif ty in ('keep', 'pass'): out.append(ty)
            out.append('end')
    return '\n'.join(out) + '\n'


# ---------------------------------------------------------------- world
# rugs: corners and sides placed by position, the middle filled at random (found on the game's own map).
# Directions as the minimap: north = smaller x, west = smaller y.
BUILTIN_RUGS = [
    {"name": "Red rug", "nw": 523, "n": 524, "ne": 525, "w": 530, "e": 526, "sw": 529, "s": 528, "se": 527, "fill": [[520, 312], [521, 249], [522, 264]], "from": [22, 596]},
    {"name": "Blue rug", "nw": 534, "n": 535, "ne": 536, "w": 541, "e": 537, "sw": 540, "s": 539, "se": 538, "fill": [[531, 57], [532, 21], [533, 51]], "from": [27, 522]},
]
RUG_KEYS = ('nw', 'n', 'ne', 'w', 'e', 'sw', 's', 'se')

BUILTIN_AREAS = [
    # the new areas (Nov 17, Cody): Fenwatch's marsh, the Lizard Hatcheries, Stonehold's mountain, the Golem Foundry
    {"name": "Marsh", "floors": [[35700, 22.0], [35701, 22.0], [35702, 22.0], [35703, 22.0], [35750, 4.0], [35751, 4.0]], "scatter": [{"k": "o", "s": 38200, "b": 0, "p": 0.012}, {"k": "o", "s": 38202, "b": 0, "p": 0.012}, {"k": "o", "s": 38204, "b": 0, "p": 0.012}, {"k": "o", "s": 38206, "b": 0, "p": 0.012}, {"k": "o", "s": 38140, "b": 3, "p": 0.004}, {"k": "o", "s": 38141, "b": 3, "p": 0.004}, {"k": "o", "s": 38142, "b": 3, "p": 0.004}, {"k": "o", "s": 38143, "b": 3, "p": 0.004}, {"k": "o", "s": 38160, "b": 1, "p": 0.002}, {"k": "o", "s": 38161, "b": 1, "p": 0.002}, {"k": "o", "s": 38162, "b": 1, "p": 0.002}, {"k": "o", "s": 38163, "b": 1, "p": 0.002}], "apart": True, "from": [0, 0, 0, 0]},
    {"name": "Lizard Marsh", "floors": [[35700, 20.0], [35701, 20.0], [35702, 20.0], [35703, 20.0], [35750, 10.0], [35751, 10.0]], "scatter": [{"k": "o", "s": 38200, "b": 0, "p": 0.01}, {"k": "o", "s": 38202, "b": 0, "p": 0.01}, {"k": "o", "s": 38204, "b": 0, "p": 0.01}, {"k": "o", "s": 38206, "b": 0, "p": 0.01}, {"k": "o", "s": 38140, "b": 3, "p": 0.003}, {"k": "o", "s": 38142, "b": 3, "p": 0.003}, {"k": "o", "s": 38160, "b": 1, "p": 0.003}, {"k": "o", "s": 38162, "b": 1, "p": 0.003}, {"k": "t", "t": 2056, "p": 0.002}, {"k": "t", "t": 2057, "p": 0.002}, {"k": "t", "t": 2058, "p": 0.002}], "apart": True, "from": [0, 0, 0, 0]},
    {"name": "Mountain Meadow", "floors": [[36100, 22.0], [36101, 22.0], [36102, 22.0], [36103, 22.0], [35400, 3.0], [35401, 3.0], [35402, 3.0], [35403, 3.0]], "scatter": [{"k": "o", "s": 38154, "b": 3, "p": 0.004}, {"k": "o", "s": 38155, "b": 3, "p": 0.004}, {"k": "o", "s": 38156, "b": 3, "p": 0.004}, {"k": "o", "s": 38157, "b": 3, "p": 0.004}, {"k": "o", "s": 1208, "b": 3, "p": 0.006}, {"k": "o", "s": 16352, "b": 3, "p": 0.002}, {"k": "o", "s": 38160, "b": 1, "p": 0.001}, {"k": "o", "s": 38161, "b": 1, "p": 0.001}], "apart": True, "from": [0, 0, 0, 0]},
    {"name": "Foundry Yard", "floors": [[36100, 21.0], [36101, 21.0], [36102, 21.0], [36103, 21.0], [35400, 4.0], [35401, 4.0], [35402, 4.0], [35403, 4.0]], "scatter": [{"k": "t", "t": 517, "p": 0.006}, {"k": "t", "t": 518, "p": 0.006}, {"k": "t", "t": 519, "p": 0.006}, {"k": "o", "s": 38416, "b": 1, "p": 0.003}, {"k": "o", "s": 38418, "b": 1, "p": 0.004}, {"k": "o", "s": 38426, "b": 1, "p": 0.002}, {"k": "o", "s": 38428, "b": 1, "p": 0.002}, {"k": "o", "s": 1208, "b": 3, "p": 0.003}, {"k": "o", "s": 38154, "b": 3, "p": 0.002}, {"k": "o", "s": 38156, "b": 3, "p": 0.002}], "apart": True, "from": [0, 0, 0, 0]},
    {"name": "Foundry Floor", "floors": [[37020, 25.0], [37021, 25.0], [37022, 25.0], [37023, 25.0]], "scatter": [{"k": "o", "s": 38410, "b": 1, "p": 0.006}, {"k": "o", "s": 38426, "b": 1, "p": 0.004}, {"k": "o", "s": 38430, "b": 1, "p": 0.003}, {"k": "o", "s": 38406, "b": 1, "p": 0.004}, {"k": "o", "s": 38418, "b": 1, "p": 0.003}, {"k": "t", "t": 517, "p": 0.003}, {"k": "t", "t": 518, "p": 0.003}], "apart": True, "from": [0, 0, 0, 0]},

    {"name": "Desert", "floors": [[35250, 25.0], [35251, 25.0], [35252, 25.0], [35253, 25.0]], "scatter": [{"k": "o", "s": 38000, "b": 1, "p": 0.004}, {"k": "o", "s": 38001, "b": 1, "p": 0.003}, {"k": "o", "s": 38002, "b": 1, "p": 0.003}, {"k": "o", "s": 38003, "b": 1, "p": 0.002}, {"k": "o", "s": 38004, "b": 1, "p": 0.004}, {"k": "o", "s": 38005, "b": 1, "p": 0.005}, {"k": "o", "s": 38006, "b": 1, "p": 0.004}], "apart": True},
    {"name": "Pale Desert", "floors": [[35200, 25.0], [35201, 25.0], [35202, 25.0], [35203, 25.0]], "scatter": [{"k": "o", "s": 38000, "b": 1, "p": 0.0032}, {"k": "o", "s": 38001, "b": 1, "p": 0.0024}, {"k": "o", "s": 38002, "b": 1, "p": 0.0024}, {"k": "o", "s": 38003, "b": 1, "p": 0.0016}, {"k": "o", "s": 38004, "b": 1, "p": 0.0032}, {"k": "o", "s": 38005, "b": 1, "p": 0.004}, {"k": "o", "s": 38006, "b": 1, "p": 0.0032}], "apart": True},
    {"name": "Desert Dunes", "floors": [[35300, 25.0], [35301, 25.0], [35302, 25.0], [35303, 25.0]], "scatter": [{"k": "o", "s": 38000, "b": 1, "p": 0.0016}, {"k": "o", "s": 38001, "b": 1, "p": 0.0012}, {"k": "o", "s": 38002, "b": 1, "p": 0.0012}, {"k": "o", "s": 38003, "b": 1, "p": 0.0008}, {"k": "o", "s": 38004, "b": 1, "p": 0.0016}, {"k": "o", "s": 38005, "b": 1, "p": 0.002}, {"k": "o", "s": 38006, "b": 1, "p": 0.0016}], "apart": True},
    {"name": "Red Desert", "floors": [[35350, 25.0], [35351, 25.0], [35352, 25.0], [35353, 25.0]], "scatter": [{"k": "o", "s": 38000, "b": 1, "p": 0.004}, {"k": "o", "s": 38001, "b": 1, "p": 0.003}, {"k": "o", "s": 38002, "b": 1, "p": 0.003}, {"k": "o", "s": 38003, "b": 1, "p": 0.002}, {"k": "o", "s": 38004, "b": 1, "p": 0.004}, {"k": "o", "s": 38005, "b": 1, "p": 0.005}, {"k": "o", "s": 38006, "b": 1, "p": 0.004}], "apart": True},
    {"name": "Autumn Forest", "floors": [[1118, 100.0]], "scatter": [{"k": "o", "s": 38100, "b": 3, "p": 0.0035}, {"k": "o", "s": 38101, "b": 3, "p": 0.0035}, {"k": "o", "s": 38102, "b": 3, "p": 0.0035}, {"k": "o", "s": 38103, "b": 3, "p": 0.0035}, {"k": "o", "s": 38104, "b": 3, "p": 0.0035}, {"k": "o", "s": 38105, "b": 3, "p": 0.0035}, {"k": "o", "s": 38106, "b": 3, "p": 0.0035}, {"k": "o", "s": 38107, "b": 3, "p": 0.0035}, {"k": "o", "s": 38108, "b": 3, "p": 0.0035}, {"k": "o", "s": 38109, "b": 3, "p": 0.0035}, {"k": "o", "s": 38110, "b": 3, "p": 0.0035}, {"k": "o", "s": 38111, "b": 3, "p": 0.0035}, {"k": "o", "s": 1114, "b": 3, "p": 0.004}, {"k": "o", "s": 1112, "b": 3, "p": 0.004}, {"k": "o", "s": 38130, "b": 3, "p": 0.002}, {"k": "o", "s": 38131, "b": 3, "p": 0.002}], "apart": True, "from": [0, 0, 0, 0]},
    {"name": "Pine Forest", "floors": [[1118, 100.0]], "scatter": [{"k": "o", "s": 38150, "b": 3, "p": 0.012}, {"k": "o", "s": 38151, "b": 3, "p": 0.012}, {"k": "o", "s": 38152, "b": 3, "p": 0.012}, {"k": "o", "s": 38153, "b": 3, "p": 0.012}, {"k": "o", "s": 38164, "b": 1, "p": 0.001}, {"k": "o", "s": 38166, "b": 1, "p": 0.001}], "apart": True, "from": [0, 0, 0, 0]},
    {"name": "Snowy Forest", "floors": [[35400, 25.0], [35401, 25.0], [35402, 25.0], [35403, 25.0]], "scatter": [{"k": "o", "s": 38154, "b": 3, "p": 0.012}, {"k": "o", "s": 38155, "b": 3, "p": 0.012}, {"k": "o", "s": 38156, "b": 3, "p": 0.012}, {"k": "o", "s": 38157, "b": 3, "p": 0.012}, {"k": "o", "s": 38160, "b": 1, "p": 0.001}, {"k": "o", "s": 38161, "b": 1, "p": 0.001}], "apart": True, "from": [0, 0, 0, 0]},
    {"name":"City Park","floors":[[553,22.2],[551,18.6],[554,17.5],[552,17.4]],"scatter":[{"k":"o","s":1114,"b":3,"p":0.00985},
    {"k":"o","s":1238,"b":3,"p":0.00923},
    {"k":"o","s":1112,"b":3,"p":0.00862},
    {"k":"o","s":1240,"b":3,"p":0.00492},
    {"k":"o","s":880,"b":3,"p":0.00308},
    {"k":"t","t":16,"p":0.01415},
    {"k":"t","t":17,"p":0.01292},
    {"k":"t","t":45,"p":0.01108},
    {"k":"t","t":47,"p":0.01046},
    {"k":"t","t":1133,"p":0.00554}],"apart":True,"from":[578,566,633,596]},
    {"name":"Forest","floors":[[1118,98.1],[989,1.1]],"scatter":[{"k":"o","s":1114,"b":3,"p":0.01212},
    {"k":"o","s":1112,"b":3,"p":0.01204},
    {"k":"o","s":1238,"b":3,"p":0.01122},
    {"k":"o","s":880,"b":3,"p":0.00817},
    {"k":"o","s":1240,"b":3,"p":0.00718},
    {"k":"o","s":882,"b":3,"p":0.00454},
    {"k":"o","s":1116,"b":3,"p":0.00214},
    {"k":"o","s":884,"b":3,"p":0.00099},
    {"k":"t","t":47,"p":0.00899},
    {"k":"t","t":17,"p":0.00775},
    {"k":"t","t":1133,"p":0.00289},
    {"k":"t","t":45,"p":0.00148},
    {"k":"t","t":16,"p":0.00115}],"apart":True,"from":[480,300,600,400]},
    {"name":"Dense Forest","floors":[[1118,92.5]],"scatter":[{"k":"o","s":1238,"b":3,"p":0.07616},
    {"k":"o","s":1240,"b":3,"p":0.04572}],"apart":False,"from":[24,600,120,696]},
    {"name":"Jungle","floors":[[1006,26.1],[1003,25.4],[1007,24.1],[1005,23.6]],"scatter":[{"k":"o","s":358,"b":3,"p":0.01528},
    {"k":"o","s":340,"b":0,"p":0.01445},
    {"k":"o","s":360,"b":3,"p":0.01321},
    {"k":"o","s":350,"b":0,"p":0.01156},
    {"k":"o","s":356,"b":3,"p":0.01115},
    {"k":"o","s":354,"b":0,"p":0.00991},
    {"k":"o","s":342,"b":0,"p":0.0095},
    {"k":"o","s":352,"b":0,"p":0.00826},
    {"k":"t","t":201,"p":0.01404},
    {"k":"t","t":203,"p":0.00867},
    {"k":"t","t":202,"p":0.00702}],"apart":True,"from":[500,145,540,205]},
    {"name":"Cave","floors":[[1014,97.5]],"scatter":[{"k":"o","s":1274,"b":1,"p":0.01981},
    {"k":"o","s":1282,"b":0,"p":0.00696},
    {"k":"o","s":1280,"b":0,"p":0.00634},
    {"k":"o","s":1278,"b":1,"p":0.00608},
    {"k":"o","s":1276,"b":1,"p":0.00452},
    {"k":"t","t":171,"p":0.00506}],"apart":False,"from":[215,445,405,595]},
    {"name":"Fire Cave","floors":[[704,25.5],[659,25.5],[688,25.0],[660,24.1]],"scatter":[{"k":"o","s":674,"b":1,"p":0.00651},
    {"k":"o","s":678,"b":1,"p":0.00359},
    {"k":"o","s":682,"b":1,"p":0.00219},
    {"k":"o","s":686,"b":1,"p":0.0014},
    {"k":"t","t":522,"p":0.00322}],"apart":True,"from":[275,305,405,435]},
    {"name":"Ice Cave","floors":[[16672,21.9],[16670,21.6],[16673,20.7],[16671,20.6]],"scatter":[{"k":"o","s":16696,"b":1,"p":0.00698},
    {"k":"o","s":16690,"b":1,"p":0.00537},
    {"k":"o","s":16692,"b":1,"p":0.00322},
    {"k":"o","s":16694,"b":1,"p":0.00269},
    {"k":"t","t":812,"p":0.00725}],"apart":True,"from":[330,246,408,299]}]     # learned from the game's own areas (area_learn), walls and stray pieces left out


# names for the floor sets in the Floors tab (Nov 17, Cody): the game's own sets by look, the new floors and grounds by name
GAME_SET_NAMES = {1003: 'Jungle Floor', 542: 'Grey Cobbles', 551: 'Grass', 133: 'Red Brick Floor', 142: 'Pale Stone Floor',
                  170: 'Light Stone Floor', 704: 'Fire Cave Floor', 950: 'Dark Stone Floor', 16670: 'Ice', 16933: 'Deep Water'}
def set_names():
    n = dict(GAME_SET_NAMES)
    for f in WORLD_FLOORS: n[f[0]] = f[1]
    for k, g in WORLD_GROUND['sets'].items(): n[g['plain'][0]] = k[0].upper() + k[1:]
    return n


def first_picture(look):
    """a character look's first picture. 40900-40975 are "shelf" looks: their 448 pictures each lie above the numbers the
    server can send, from 65536 on (the client's CharacterLooks.cs and firstPic() in mapedit.html are the same)"""
    return 65536 + (look - 40900) * 448 if 40900 <= look < 40976 else look


class World:
    FILES = ('map.dat', 'item.dat', 'char.dat', 'tchar.dat', 'effect.dat', 'titem.dat')
    KIND_FILE = {'m': 'map.dat', 'i': 'item.dat', 'c': 'char.dat', 't': 'tchar.dat', 'f': 'effect.dat', 'T': 'titem.dat'}

    def __init__(self, dat, server_dir, area_file):
        self.dat, self.server_dir, self.area_file = dat, server_dir, area_file
        self.lock = threading.RLock()
        self.load()

    def load(self):
        with self.lock:
            p = lambda n: os.path.join(self.dat, n)
            self.map = bytearray(open(p('map.dat'), 'rb').read())
            self.item = bytearray(open(p('item.dat'), 'rb').read())
            self.titem = bytearray(open(p('titem.dat'), 'rb').read())
            self.char = bytearray(open(p('char.dat'), 'rb').read())
            self.tchar = bytearray(open(p('tchar.dat'), 'rb').read()) if os.path.exists(p('tchar.dat')) else None
            self.fx = bytearray(open(p('effect.dat'), 'rb').read()) if os.path.exists(p('effect.dat')) else None
            if self.tchar is not None and len(self.tchar) < MAXTCHARS * CHAR_SIZE: self.tchar = None
            if self.fx is not None and len(self.fx) < MAXEFFECT * FX_SIZE: self.fx = None
            if len(self.map) < MAPX * MAPY * MAP_SIZE or len(self.item) < MAXITEM * ITEM_SIZE \
                    or len(self.titem) < MAXTITEM * ITEM_SIZE:
                sys.exit('The .dat files are smaller than this editor expects - wrong folder or another server version.')
            self.mtimes = {n: os.path.getmtime(p(n)) for n in self.FILES if os.path.exists(p(n))}
            self.touched = set()
            self.made = None
            self.talk_copies = []
            self.live, self.live_actions, self.live_backup = False, [], None
            self.undo, self.redo, self.dirty = [], [], 0
            self.free_hint = 1
            self.areas = self.read_areas()
            self.gen = getattr(self, 'gen', 0) + 1      # the browser fetches everything again when this changes
            self.loaded = time.time()
            if not hasattr(self, 'history'):
                self.history = []

    def refresh_live(self):
        """while the game runs, read its files again now and then so NPCs and changes show"""
        with self.lock:
            if self.dirty or time.time() - self.loaded < 8:
                return
            p = lambda n: os.path.join(self.dat, n)
            try:
                self.map = bytearray(open(p('map.dat'), 'rb').read())
                self.item = bytearray(open(p('item.dat'), 'rb').read())
                self.titem = bytearray(open(p('titem.dat'), 'rb').read())
                self.char = bytearray(open(p('char.dat'), 'rb').read())
                if self.tchar is not None: self.tchar = bytearray(open(p('tchar.dat'), 'rb').read())
                if self.fx is not None: self.fx = bytearray(open(p('effect.dat'), 'rb').read())
            except OSError:
                return
            self.mtimes = {n: os.path.getmtime(p(n)) for n in self.FILES if os.path.exists(p(n))}
            # changes made offline can't be undone any more; live edits can (they check what they find)
            self.undo = [e for e in self.undo if ('L', 0) in e]
            self.redo = [e for e in self.redo if ('L', 0) in e]
            self.gen += 1
            self.loaded = time.time()

    def reload_now(self):
        """read the running game's files right now (it keeps them in shared memory, so they are current)"""
        with self.lock:
            self.loaded = 0
            d = self.dirty; self.dirty = 0
            self.refresh_live()
            self.dirty = d

    def online(self):
        n = 0
        for c in range(1, MAXCHARS):
            o = c * CHAR_SIZE
            if self.char[o + C_USED] == USE_ACTIVE and struct.unpack_from('<Q', self.char, o + C_FLAGS)[0] & CF_PLAYER:
                n += 1
        return n

    def chars(self):
        """every NPC and player standing somewhere in the world"""
        out = []
        for c in range(1, MAXCHARS):
            o = c * CHAR_SIZE
            if not self.char[o + C_USED]:
                continue
            fl = struct.unpack_from('<Q', self.char, o + C_FLAGS)[0]
            if fl & CF_BODY:
                continue
            x, y = struct.unpack_from('<HH', self.char, o + C_X)
            if not x and not y:
                continue
            out.append([c, cstr(self.char[o + C_NAME:o + C_NAME + 40]), x, y,
                        struct.unpack_from('<H', self.char, o + C_TEMP)[0], 1 if fl & CF_PLAYER else 0,
                        self.char_sprite(c), 1 if self.char[o + C_USED] == USE_ACTIVE else 0])
        return out

    def search(self, q):
        q = q.strip().lower()
        out = []
        if not q:
            return out
        m = re.match(r'^(\d+)[ ,]+(\d+)$', q)
        if m:
            out.append({'type': 'place', 'name': 'Position %s, %s' % m.groups(), 'x': int(m.group(1)), 'y': int(m.group(2))})
        seen = set()
        for a, b, c, d, n, f in self.areas:
            if q in n.lower() and n not in seen:
                seen.add(n)
                out.append({'type': 'place', 'name': n, 'x': (a + c) // 2, 'y': (b + d) // 2})
        for c in self.chars():
            if q in c[1].lower():
                out.append({'type': 'player' if c[5] else 'npc', 'name': c[1], 'x': c[2], 'y': c[3], 'temp': c[4],
                            'sprite': c[6], 'online': c[7]})
                if len(out) > 60:
                    break
        for t in range(1, MAXTITEM):
            o = t * ITEM_SIZE
            if not self.titem[o + I_USED]:
                continue
            name = cstr(self.titem[o + I_NAME:o + I_NAME + 40])
            if q in name.lower() or q == str(t):
                out.append({'type': 'item', 'name': name, 't': t, 'sprite': self.ti_u16(t, I_SPRITE)})
                if len(out) > 100:
                    break
        return out[:100]

    # --- zones: names made of one or more boxes (every box with the same name is one zone).
    # .dat/zones.dat ("x1 y1 x2 y2 flag name", one box a line) when it exists, else the server's area.c table.
    def zones_path(self):
        return os.path.join(self.dat, 'zones.dat')

    def read_areas(self):
        out = []
        try:
            for line in open(self.zones_path(), encoding='latin-1'):
                m = re.match(r'\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-3])\s+(.+?)\s*$', line)
                if m and not line.lstrip().startswith('#'):
                    out.append([int(m.group(i)) for i in range(1, 5)] + [m.group(6), int(m.group(5))])
            if out:
                self.zone_src = 'zones.dat'
                return out
        except OSError:
            pass
        self.zone_src = 'area.c'
        try:
            src = open(self.area_file, encoding='latin-1').read()
        except OSError:
            return []
        for a, b, c, d, n, f in re.findall(r'\{\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*"([^"]+)",\s*(\d)\s*\}', src):
            out.append([int(a), int(b), int(c), int(d), n, int(f)])
        return out

    def zone(self, x, y):
        names = []
        for a, b, c, d, n, f in self.areas:
            if a <= x <= c and b <= y <= d and n not in names:
                names.append(n)
        return ', '.join(names)

    def zones_save(self, zones, ctl=None):
        """zones: [{name, flag, boxes: [[x1, y1, x2, y2], ...]}, ...] in the order the game lists them"""
        rows, seen = [], set()
        for z in zones:
            n = re.sub(r'\s+', ' ', str(z.get('name', ''))).strip()
            if not n:
                return 'A zone has no name.'
            if len(n) > 45:
                return 'The name "%s" is too long (at most 45 letters).' % n
            if n.lower() in seen:
                return 'Two zones are called "%s": give one another name (or join their boxes).' % n
            seen.add(n.lower())
            f = int(z.get('flag', 0))
            if not 0 <= f <= 3:
                return 'Bad flag for "%s".' % n
            if not z.get('boxes'):
                return 'The zone "%s" has no boxes: draw one, or delete the zone.' % n
            for bx in z['boxes']:
                x1, y1, x2, y2 = [int(v) for v in bx[:4]]
                x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
                x2, y2 = min(x2, MAPX - 1), min(y2, MAPY - 1)      # area.c had some boxes ending at 1024
                if x1 < 0 or y1 < 0 or x1 > x2 or y1 > y2:
                    return 'A box of "%s" is off the map.' % n
                rows.append([x1, y1, x2, y2, n, f])
        p = self.zones_path()
        if os.path.exists(p):
            bk = os.path.join(self.dat, 'mapedit-backups')
            os.makedirs(bk, exist_ok=True)
            shutil.copy2(p, os.path.join(bk, 'zones-%s.dat' % time.strftime('%Y%m%d-%H%M%S')))
        with open(p + '.tmp', 'w', encoding='latin-1', errors='replace') as fh:
            fh.write('# Zones: x1 y1 x2 y2 flag name - one box a line; boxes with the same name are one zone.\n'
                     '# flag: 0 "in", 1 "in the", 2 "on" (a street), 3 "at". Written by the MyV2 Editor.\n')
            for r in rows:
                fh.write('%d %d %d %d %d %s\n' % (r[0], r[1], r[2], r[3], r[5], r[4]))
        os.replace(p + '.tmp', p)
        self.areas = self.read_areas()
        if ctl and server_running():
            r = ctl.console('zonereload', 5)
            if r and 'Zones loaded' in r:
                return ''
            return 'later'
        return ''

    # --- waypoints (Waypoints tab): .dat/waypoints.dat, read by the game's waypoint.c ("wpreload").
    #   next <n>  /  wp <nr> <x> <y> <look> <picture> <name>|<line>     (in list order; nr 1-255, never used twice)
    # The game makes and removes the nine circle pieces itself; the picture of waypoint nr is sprite 18400 + nr.
    def waypoints_path(self):
        return os.path.join(self.dat, 'waypoints.dat')

    def waypoints_read(self):
        nxt, out = 1, []
        try:
            for line in open(self.waypoints_path(), encoding='latin-1'):
                line = line.rstrip('\r\n')
                m = re.match(r'next\s+(\d+)', line)
                if m:
                    nxt = int(m.group(1))
                m = re.match(r'wp\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s(.*)$', line)
                if m:
                    name, _, say = m.group(6).partition('|')
                    out.append({'nr': int(m.group(1)), 'x': int(m.group(2)), 'y': int(m.group(3)), 'look': int(m.group(4)),
                                'pic': int(m.group(5)), 'name': name.strip(), 'line': say.strip()})
        except OSError:
            pass
        nxt = max([nxt] + [w['nr'] + 1 for w in out])
        return {'next': nxt, 'list': out}

    def waypoints_save(self, lst, ctl=None):
        """lst: [{nr (0 = new), x, y, look, name, line}, ...] in the order of the travel window. Returns (error, later)."""
        cur = self.waypoints_read()
        nxt, known, rows, seen = cur['next'], {w['nr'] for w in cur['list']}, [], set()
        for w in lst:
            name = re.sub(r'\s+', ' ', str(w.get('name', ''))).replace('|', '/').strip()
            say = re.sub(r'\s+', ' ', str(w.get('line', ''))).replace('|', '/').strip()
            if not name:
                return 'A waypoint has no name.', False
            if len(name) > 31:
                return 'The name "%s" is too long (at most 31 letters).' % name, False
            if len(say) > 34:
                return 'The line of "%s" is too long (at most 34 letters).' % name, False
            try:
                name.encode('latin-1'); say.encode('latin-1')
            except UnicodeError:
                return 'The name or line of "%s" has letters the game cannot show.' % name, False
            x, y, nr = int(w.get('x', 0)), int(w.get('y', 0)), int(w.get('nr', 0))
            if not (2 <= x < MAPX - 2 and 2 <= y < MAPY - 2):
                return '"%s" is off the map.' % name, False
            for r in rows:
                if abs(r['x'] - x) <= 2 and abs(r['y'] - y) <= 2:
                    return '"%s" and "%s" overlap: move one of them.' % (name, r['name']), False
            if nr not in known or nr in seen:
                nr = 0
            if not nr:
                if nxt > 255:
                    return 'No waypoint numbers left (255 were made in all).', False
                nr, nxt = nxt, nxt + 1
            seen.add(nr)
            rows.append({'nr': nr, 'x': x, 'y': y, 'look': 1 if int(w.get('look', 0)) == 1 else 0, 'pic': 18400 + nr, 'name': name, 'line': say})
        p = self.waypoints_path()
        if os.path.exists(p):
            bk = os.path.join(self.dat, 'mapedit-backups')
            os.makedirs(bk, exist_ok=True)
            shutil.copy2(p, os.path.join(bk, 'waypoints-%s.dat' % time.strftime('%Y%m%d-%H%M%S')))
        with open(p + '.tmp', 'w', encoding='latin-1', errors='replace') as fh:
            fh.write('# Waypoints: wp <nr> <x> <y> <look 0 runes / 1 pentagram> <picture sprite> <name>|<line>, in list order.\n'
                     '# A number is never used twice. Written by the MyV2 Editor (Waypoints tab).\n')
            fh.write('next %d\n' % nxt)
            for r in rows:
                fh.write('wp %d %d %d %d %d %s|%s\n' % (r['nr'], r['x'], r['y'], r['look'], r['pic'], r['name'], r['line']))
        os.replace(p + '.tmp', p)
        if ctl and server_running():
            r = ctl.console('wpreload', 8)
            return '', not (r and 'Waypoints loaded' in r)
        return '', False

    # --- raw access
    def tile(self, x, y):
        return list(struct.unpack_from(MAP_FMT, self.map, (x + y * MAPX) * MAP_SIZE))

    def set_tile(self, x, y, t):
        struct.pack_into(MAP_FMT, self.map, (x + y * MAPX) * MAP_SIZE, *t)

    def it_u8(self, i, off): return self.item[i * ITEM_SIZE + off]
    def it_u16(self, i, off): return struct.unpack_from('<H', self.item, i * ITEM_SIZE + off)[0]
    def it_u64(self, i, off): return struct.unpack_from('<Q', self.item, i * ITEM_SIZE + off)[0]
    def ti_u16(self, t, off): return struct.unpack_from('<H', self.titem, t * ITEM_SIZE + off)[0]
    def ti_u64(self, t, off): return struct.unpack_from('<Q', self.titem, t * ITEM_SIZE + off)[0]

    def item_sprite(self, i):
        o = i * ITEM_SIZE
        s0, s1 = struct.unpack_from('<HH', self.item, o + I_SPRITE)
        active = struct.unpack_from('<i', self.item, o + I_ACTIVE)[0]
        return (s1 if active and s1 else s0) & 0xffff

    def char_sprite(self, c):
        o = c * CHAR_SIZE
        spr = struct.unpack_from('<H', self.char, o + C_SPRITE)[0]
        d = self.char[o + C_DIR]
        return first_picture(spr) + {3: 0, 4: 8, 2: 16, 1: 24, 5: 32, 6: 40, 7: 48, 8: 56}.get(d, 0) if spr else 0

    # --- reading for the browser
    def region(self, x0, y0, x1, y1):
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(MAPX - 1, x1), min(MAPY - 1, y1)
        g, f, fl, it, ch, li = [], [], [], [], [], []
        with self.lock:
            pl = self.pending()
            pend = {(x, y): self.tchar_sprite(tp) for x, y, tp, _ in pl if x0 <= x <= x1 and y0 <= y <= y1}
            pname = {(x, y): self.tname(tp) for x, y, tp, _ in pl if x0 <= x <= x1 and y0 <= y <= y1}
            pc, nm = [], {}      # nm: tile index -> [name, 1 player / 0 NPC / 2 waiting to spawn]
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    s, fs, c, _, i, dl, lt, flags = struct.unpack_from(MAP_FMT, self.map, (x + y * MAPX) * MAP_SIZE)
                    g.append(s); f.append(fs); fl.append(flags & 0xffffffff); li.append(max(0, lt))
                    it.append(self.item_sprite(i) if 0 < i < MAXITEM and self.it_u8(i, I_USED) else 0)
                    ch.append(self.char_sprite(c) if 0 < c < MAXCHARS and self.char[c * CHAR_SIZE + C_USED] else 0)
                    pc.append(pend.get((x, y), 0) if not ch[-1] else 0)
                    if ch[-1]:
                        o = c * CHAR_SIZE
                        nm[len(ch) - 1] = [cstr(self.char[o + C_NAME:o + C_NAME + 40]), 1 if struct.unpack_from('<Q', self.char, o + C_FLAGS)[0] & CF_PLAYER else 0]
                    elif pc[-1]:
                        nm[len(ch) - 1] = [pname[(x, y)], 2]
        return {'x0': x0, 'y0': y0, 'w': x1 - x0 + 1, 'h': y1 - y0 + 1, 'g': g, 'f': f, 'fl': fl, 'it': it, 'ch': ch, 'li': li, 'pc': pc, 'nm': nm}

    def tile_info(self, x, y):
        with self.lock:
            s, fs, c, _, i, dl, li, flags = self.tile(x, y)
            r = {'x': x, 'y': y, 'zone': self.zone(x, y), 'floor': s, 'object': fs, 'light': li, 'dlight': dl,
                 'flags': [MF[b] for b in range(len(MF)) if flags >> b & 1]}
            if 0 < i < MAXITEM and self.it_u8(i, I_USED):
                o = i * ITEM_SIZE
                r['item'] = {'index': i, 'name': cstr(self.item[o + I_NAME:o + I_NAME + 40]), 'temp': self.it_u16(i, I_TEMP),
                             'sprite': self.item_sprite(i), 'driver': self.item[o + I_DRIVER],
                             'data': list(struct.unpack_from('<10i', self.item, o + I_DATA)),
                             'duration': struct.unpack_from('<I', self.item, o + 513)[0],
                             'desc': cstr(self.item[o + I_DESC:o + I_DESC + 200])}
            if 0 < c < MAXCHARS and self.char[c * CHAR_SIZE + C_USED]:
                o = c * CHAR_SIZE
                tp = struct.unpack_from('<H', self.char, o + C_TEMP)[0]
                fl = struct.unpack_from('<Q', self.char, o + C_FLAGS)[0]
                r['char'] = {'index': c, 'name': cstr(self.char[o + C_NAME:o + C_NAME + 40]), 'temp': tp,
                             'dir': self.char[o + C_DIR], 'player': 1 if fl & CF_PLAYER else 0,
                             'merchant': 1 if fl & CF_MERCHANT else 0,
                             'alignment': struct.unpack_from('<h', self.char, o + C_ALIGN)[0]}
                r['char'].update(self.spawn_info(tp, c))
            else:
                for px, py, tp, n in self.pending():
                    if (px, py) == (x, y):
                        r['pending'] = {'temp': tp, 'name': self.tname(tp), 'sprite': self.tchar_sprite(tp), 'dir': self.tchar[tp * CHAR_SIZE + C_DIR]}
                        r['pending'].update(self.spawn_info(tp, 0))
                        break
            return r

    # --- NPCs: every template is one NPC with its own spawn spot (x, y; data[29] = its resting place)
    def t_u16(self, t, off): return struct.unpack_from('<H', self.tchar, t * CHAR_SIZE + off)[0]
    def t_u64(self, t, off): return struct.unpack_from('<Q', self.tchar, t * CHAR_SIZE + off)[0]
    def tname(self, t): return cstr(self.tchar[t * CHAR_SIZE + C_NAME:t * CHAR_SIZE + C_NAME + 40])

    def tchar_sprite(self, t, d=None):
        o = t * CHAR_SIZE
        spr = struct.unpack_from('<H', self.tchar, o + C_SPRITE)[0]
        d = self.tchar[o + C_DIR] if d is None else d
        return first_picture(spr) + {3: 0, 4: 8, 2: 16, 1: 24}.get(d, 8) if spr else 0

    def pending(self):
        """NPCs waiting to (re)spawn: respawn timers in effect.dat -> (x, y, template, effect)"""
        out = []
        if self.fx is None or self.tchar is None:
            return out
        for n in range(1, MAXEFFECT):
            o = n * FX_SIZE
            if self.fx[o] == USE_ACTIVE and self.fx[o + 2] == 2:
                x, y, tp = struct.unpack_from('<3I', self.fx, o + 7)
                if 0 < tp < MAXTCHARS and x < MAPX and y < MAPY:
                    out.append((x, y, tp, n))
        return out

    def living(self, tp):
        out = []
        for c in range(1, MAXCHARS):
            o = c * CHAR_SIZE
            if self.char[o + C_USED] == USE_ACTIVE and struct.unpack_from('<H', self.char, o + C_TEMP)[0] == tp \
                    and not struct.unpack_from('<Q', self.char, o + C_FLAGS)[0] & (CF_PLAYER | CF_BODY):
                out.append(c)
        return out

    def is_home(self, tp, c):
        """is this NPC the one its template spawns (not a copy a spawner or a quest made somewhere else)?"""
        if self.tchar is None or not self.tchar[tp * CHAR_SIZE + C_USED] or not self.t_u64(tp, C_FLAGS) & CF_RESPAWN:
            return False
        if not c:
            return True
        return struct.unpack_from('<i', self.char, c * CHAR_SIZE + C_DATA + 29 * 4)[0] == \
            struct.unpack_from('<i', self.tchar, tp * CHAR_SIZE + C_DATA + 29 * 4)[0]

    def spawn_info(self, tp, c):
        if self.tchar is None or not (0 < tp < MAXTCHARS):
            return {'home': None}
        hx, hy = struct.unpack_from('<hh', self.tchar, tp * CHAR_SIZE + C_X)
        src, n = (self.char, c) if c else (self.tchar, tp)
        stops = [v for v in struct.unpack_from('<9i', src, n * CHAR_SIZE + C_DATA + 40) if v]
        return {'patrol': [[v % MAPX, v // MAPX] for v in stops], 'home': [hx, hy] if self.is_home(tp, c) else None, 'respawns': 1 if self.t_u64(tp, C_FLAGS) & CF_RESPAWN else 0,
                'made': 1 if tp >= NPC_FIRST_NEW else 0, 'count': len(self.living(tp))}

    def npc_templates(self):
        if self.tchar is None:
            return []
        hidden = set(self.talk_load()[0].get('alias', {}))     # extra item quests: copies that hold a quest, not NPCs
        count = {}
        for c in range(1, MAXCHARS):
            o = c * CHAR_SIZE
            if self.char[o + C_USED] == USE_ACTIVE and not struct.unpack_from('<Q', self.char, o + C_FLAGS)[0] & (CF_PLAYER | CF_BODY):
                tp = struct.unpack_from('<H', self.char, o + C_TEMP)[0]
                count[tp] = count.get(tp, 0) + 1
        out = []
        for t in range(1, MAXTCHARS):
            o = t * CHAR_SIZE
            if not self.tchar[o + C_USED]:
                continue
            fl = self.t_u64(t, C_FLAGS)
            if fl & CF_PLAYER or t in PLAYER_START or t == 1 or t in hidden:
                continue
            x, y = struct.unpack_from('<hh', self.tchar, o + C_X)
            al = struct.unpack_from('<h', self.tchar, o + C_ALIGN)[0]
            # [number, name, sprite, kind (merchant / enemy / friendly), how many in the world, spawn x, spawn y, made by the editor,
            #  placed (has a spawn spot and respawns), sprite base]
            out.append([t, self.tname(t), self.tchar_sprite(t, 4), 'merchant' if fl & CF_MERCHANT else 'enemy' if al < 0 else 'friendly',
                        count.get(t, 0), x, y, 1 if t >= NPC_FIRST_NEW else 0, 1 if fl & CF_RESPAWN and (x or y) else 0,
                        struct.unpack_from('<H', self.tchar, o + C_SPRITE)[0]])
        return out

    def npc_world(self):
        """every NPC that is in the game: alive, or waiting to (re)spawn"""
        out = []
        for c in range(1, MAXCHARS):
            o = c * CHAR_SIZE
            if self.char[o + C_USED] != USE_ACTIVE:
                continue
            fl = struct.unpack_from('<Q', self.char, o + C_FLAGS)[0]
            if fl & (CF_PLAYER | CF_BODY):
                continue
            x, y = struct.unpack_from('<hh', self.char, o + C_X)
            tp = struct.unpack_from('<H', self.char, o + C_TEMP)[0]
            al = struct.unpack_from('<h', self.char, o + C_ALIGN)[0]
            out.append([c, cstr(self.char[o + C_NAME:o + C_NAME + 40]), x, y, tp, self.char_sprite(c), 'alive',
                        'merchant' if fl & CF_MERCHANT else 'enemy' if al < 0 else 'friendly', self.zone(x, y)])
        if self.tchar is not None:
            for x, y, tp, n in self.pending():
                fl = self.t_u64(tp, C_FLAGS)
                al = struct.unpack_from('<h', self.tchar, tp * CHAR_SIZE + C_ALIGN)[0]
                out.append([0, self.tname(tp), x, y, tp, self.tchar_sprite(tp), 'waiting',
                            'merchant' if fl & CF_MERCHANT else 'enemy' if al < 0 else 'friendly', self.zone(x, y)])
        return out

    def plain_base(self, kind):
        """a plain NPC of this kind to start a new one from: placed in the world, no special code, no patrol, the weakest"""
        best = None
        for t in range(2, MAXTCHARS):
            o = t * CHAR_SIZE
            if not self.tchar[o + C_USED] or t in PLAYER_START or t in PENTA_TEMPLATES:
                continue
            fl = self.t_u64(t, C_FLAGS)
            al = struct.unpack_from('<h', self.tchar, o + C_ALIGN)[0]
            k = 'merchant' if fl & CF_MERCHANT else 'enemy' if al < 0 else 'friendly'
            d = struct.unpack_from('<100i', self.tchar, o + C_DATA)
            pts = struct.unpack_from('<i', self.tchar, o + 709)[0]
            x, y = struct.unpack_from('<hh', self.tchar, o + C_X)
            if k != kind or fl & (CF_PLAYER | 1 | (1 << 15) | (1 << 19)) or d[25] or d[26] or d[10] or pts <= 0 or not (x or y) or not fl & CF_RESPAWN:
                continue
            if kind == 'friendly' and (al <= 0 or d[24] or d[42]):      # a townsperson: good, stays out of fights, no group
                continue
            if best is None or pts < best[0]:
                best = (pts, t)
        return best[1] if best else 0

    def palette(self):
        with self.lock:
            floors, objs, inside = {}, {}, {}
            mv = memoryview(self.map)
            for k in range(MAPX * MAPY):
                s, fs = struct.unpack_from('<HH', mv, k * MAP_SIZE)
                floors[s] = floors.get(s, 0) + 1
                if mv[k * MAP_SIZE + 20] & 4:          # MF_INDOORS: the Floors tab sorts inside floors from outside ground
                    inside[s] = inside.get(s, 0) + 1
                if fs:
                    objs[fs] = objs.get(fs, 0) + 1
            temps = []
            placed = {}       # how many of each template lie in the world (the builder shows the most used version of a look)
            iv = memoryview(self.item)
            for i in range(1, MAXITEM):
                if iv[i * ITEM_SIZE + I_USED]:
                    tp = struct.unpack_from('<H', iv, i * ITEM_SIZE + I_TEMP)[0]
                    placed[tp] = placed.get(tp, 0) + 1
            wanted = set()      # item templates some NPC asks for (its data 49): quest items
            if self.tchar is not None:
                for n in range(1, MAXTCHARS):
                    if self.tchar[n * CHAR_SIZE + C_USED]:
                        v = struct.unpack_from('<i', self.tchar, n * CHAR_SIZE + C_DATA + 49 * 4)[0]
                        if v > 0: wanted.add(v)
            for t in range(1, MAXTITEM):
                o = t * ITEM_SIZE
                if not self.titem[o + I_USED]:
                    continue
                fl = self.ti_u64(t, I_FLAGS)
                # [number, name, sprite, can be picked up, driver, blocks (1 walking, 2 sight), becomes an item (else drawn into the tile)]
                temps.append([t, cstr(self.titem[o + I_NAME:o + I_NAME + 40]), self.ti_u16(t, I_SPRITE),
                              1 if fl & IF_TAKE else 0, self.titem[o + I_DRIVER],
                              (1 if fl & IF_MOVEBLOCK else 0) | (2 if fl & IF_SIGHTBLOCK else 0),
                              1 if fl & (IF_TAKE | IF_LOOK | IF_LOOKSPECIAL | IF_USE | IF_USESPECIAL) else 0,
                              struct.unpack_from('<H', self.titem, o + I_PLACEMENT)[0], weapon_skill(fl),
                              # 9: second sprite (open door, lit lamp...), 10: how many in the world, 11: data[0] (a door's key)
                              struct.unpack_from('<H', self.titem, o + I_SPRITE + 2)[0], placed.get(t, 0),
                              struct.unpack_from('<i', self.titem, o + I_DATA)[0],
                              # 12: for the Items tab's sections: 1 used up when used (potions, flowers), 2 a weapon, 4 a labyrinth
                              # item (vanishes when its owner leaves the labyrinth), 8 an NPC asks for it (quest), 16 armor
                              (1 if fl & IF_USEDESTROY else 0) | (2 if fl & IF_WEAPON else 0) | (4 if fl & IF_LABYDESTROY else 0) |
                              (8 if t in wanted else 0) | (16 if fl & IF_ARMOR else 0)])
        fl_sorted = sorted([(k, v, inside.get(k, 0)) for k, v in floors.items()], key=lambda a: -a[1])
        ob_sorted = sorted(objs.items(), key=lambda a: -a[1])
        return {'floors': fl_sorted, 'objects': ob_sorted, 'templates': temps, 'flags': MF, 'sets': FLOOR_SETS, 'setnames': set_names(),
                'ground': [[n, g['plain'][0]] for n, g in WORLD_GROUND['sets'].items()],
                'wg': {'grass': WORLD_GROUND['grass'], 'order': WG_ORDER, 'sets': WORLD_GROUND['sets']},
                'plants': WORLD_PLANTS, 'fences': WORLD_FENCES, 'windows': WORLD_WINDOWS, 'arches': WORLD_ARCHES, 'trees': WORLD_TREES, 'cobwebs': WORLD_COBWEBS, 'props': WORLD_PROPS,
                'newwalls': WORLD_WALLS,
                'newfloors': WORLD_FLOORS,
                'drops': [[d[0], d[1], 64 * d[2]] for d in DROPS] + [[L[0], L[1], 1024 if L[2] == 'ledge' else 259] for L in LEDGES]
                         + [['steps', min(STEP_OF), len(STEP_OF)]],     # chasm / water / ledge pieces: in their own folded box
                'npcs': self.npc_templates()}

    # --- editing: every change remembers the old bytes so a batch can be undone
    EXPLORE_MAX = 1024      # MyV2: points 0-127 are bits in data 0-3 (the original); 128-1023 have their number in data 5

    def _explore_nr(self, o):
        """the point number of the exploration point at item offset o, or None"""
        v = [struct.unpack_from('<I', self.item, o + I_DATA + 4 * k)[0] for k in range(6)]
        for k in range(4):
            for j in range(32):
                if v[k] >> j & 1:
                    return k * 32 + j
        return v[5] if 128 <= v[5] < self.EXPLORE_MAX else None

    def _free_explore_bit(self, skip):
        """the lowest exploration point number (0-1023) no other point in the world uses"""
        used = set()
        for i in range(1, MAXITEM):
            o = i * ITEM_SIZE
            if i != skip and self.item[o + I_USED] and self.item[o + I_DRIVER] == 57:
                for k in range(4):
                    w = struct.unpack_from('<I', self.item, o + I_DATA + 4 * k)[0]
                    for j in range(32):
                        if w >> j & 1:
                            used.add(k * 32 + j)
                v5 = struct.unpack_from('<I', self.item, o + I_DATA + 20)[0]
                if 128 <= v5 < self.EXPLORE_MAX:
                    used.add(v5)
        for b_ in range(self.EXPLORE_MAX):
            if b_ not in used:
                return b_
        return None

    def _set_explore(self, o, nr):
        """give the exploration point at item offset o the number nr"""
        for k in range(4):
            struct.pack_into('<I', self.item, o + I_DATA + 4 * k, (1 << (nr % 32)) if nr < 128 and nr // 32 == k else 0)
        struct.pack_into('<I', self.item, o + I_DATA + 20, nr if nr >= 128 else 0)

    def _autoedge(self, rec):
        """new grounds (WORLD_GROUND): the grass tiles around tiles whose floor changed get the right soft-edge tile
        (or plain grass again when no new ground is next to them any more)"""
        floor = lambda x, y: struct.unpack_from('<H', self.map, (x + y * MAPX) * MAP_SIZE)[0]
        changed = [(k[1], k[2]) for k, old in list(rec.items()) if k[0] == 'm' and struct.unpack_from('<H', old, 0)[0] != floor(k[1], k[2])]
        todo = {(x + dx, y + dy) for x, y in changed for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        for x, y in todo:
            if not (0 < x < MAPX - 1 and 0 < y < MAPY - 1):
                continue
            cur = floor(x, y)
            if cur in WA_BASE or cur in WA_EDGE:          # ash: cinders, snow or snowy grass creeping in
                new = None
                for name in WA_ORDER:
                    m = wg_mask(lambda dx, dy: WG_PLAIN.get(floor(x + dx, y + dy)) == name)
                    if m:
                        new = WORLD_ASH[name][m]
                        break
                if new is None:
                    if cur in WA_BASE:
                        continue
                    new = random.choice(WORLD_GROUND['sets']['ash']['plain'])
                if new != cur:
                    self._save_map(rec, x, y)
                    t = self.tile(x, y); t[0] = new; self.set_tile(x, y, t)
                continue
            if cur in WS_BASE or cur in WS_EDGE:          # snowy grass: snow or a path creeping in (as marsh grass below)
                new = None
                for name in WS_ORDER:
                    m = wg_mask(lambda dx, dy: WG_PLAIN.get(floor(x + dx, y + dy)) == name)
                    if m:
                        new = WORLD_SNOWY[name][m]
                        break
                if new is None:
                    if cur in WS_BASE:
                        continue
                    new = random.choice(WORLD_GROUND['sets']['snowy grass']['plain'])
                if new != cur:
                    self._save_map(rec, x, y)
                    t = self.tile(x, y); t[0] = new; self.set_tile(x, y, t)
                continue
            if cur in WM_BASE or cur in WM_EDGE:          # marsh grass: water, path or mud creeping in
                new = None
                for name in WM_ORDER:
                    m = wg_mask(lambda dx, dy: (WM_KIND.get(floor(x + dx, y + dy)) or WG_PLAIN.get(floor(x + dx, y + dy))) == name)
                    if m:
                        new = WORLD_MARSH[name][m]
                        break
                if new is None:
                    if cur in WM_BASE:
                        continue
                    new = random.choice(WORLD_GROUND['sets']['marsh grass']['plain'])
                if new != cur:
                    self._save_map(rec, x, y)
                    t = self.tile(x, y); t[0] = new; self.set_tile(x, y, t)
                continue
            if cur not in WG_GRASS and cur not in WG_EDGE:
                continue
            new = None
            for name in WG_ORDER:
                m = wg_mask(lambda dx, dy: WG_PLAIN.get(floor(x + dx, y + dy)) == name)
                if m and m in WORLD_GROUND['sets'][name]['edges']:     # ash and cinders have no grass edges
                    new = WORLD_GROUND['sets'][name]['edges'][m]
                    break
            if new is None:
                if cur in WG_GRASS:
                    continue
                new = random.choice(WORLD_GROUND['grass'])
            if new != cur:
                self._save_map(rec, x, y)
                t = self.tile(x, y); t[0] = new; self.set_tile(x, y, t)
        self._chasmedge(rec)

    def _chasmedge(self, rec):
        """the chasm, the water and the ledges: every such tile that looks at a changed tile (or lies in a 'chasmfix' box)
        gets the walls of the ground beside it. Chasm and water block walking; a lower tile blocks walking where higher
        ground is next to it (not where steps go up); ground painted over them can be walked again (unless a wall or
        object stands there). Then the steps (_steps)."""
        floor = lambda x, y: struct.unpack_from('<H', self.map, (x + y * MAPX) * MAP_SIZE)[0]
        changed = [(k[1], k[2], struct.unpack_from('<H', old, 0)[0]) for k, old in list(rec.items())
                   if k[0] == 'm' and struct.unpack_from('<H', old, 0)[0] != floor(k[1], k[2])]
        todo = set(getattr(self, '_chasm_box', None) or ()); self._chasm_box = None
        stepped = set(getattr(self, '_steps_todo', None) or ())
        for x, y, old in changed:
            cur = floor(x, y)
            if (is_chasm(old) or ledge_of(old)) and not is_chasm(cur) and not ledge_of(cur):
                t = self.tile(x, y)
                if t[7] & MF_MOVEBLOCK and not t[1]:
                    t[7] &= ~MF_MOVEBLOCK; self.set_tile(x, y, t)
            todo.add((x, y))
            for dx, dy, _ in LEDGE_NB:
                todo.add((x - dx, y - dy))
            if level_of(old) != level_of(cur):
                stepped.add((x, y))
        for x, y in todo:
            if not (2 <= x < MAPX - 2 and 2 <= y < MAPY - 2):
                continue
            cur = floor(x, y)
            L = ledge_of(cur)
            if L:
                m = 0
                for dx, dy, b in LEDGE_NB:
                    if level_of(floor(x + dx, y + dy)) > L[3]:
                        m |= b
                new = ledge_sprite(L, m, ledge_k(L, cur))
                if new != cur:
                    self._save_map(rec, x, y); t = self.tile(x, y); t[0] = new; self.set_tile(x, y, t)
                continue
            if not is_chasm(cur):
                continue
            m = 0
            for dx, dy, b in CHASM_NB:
                s_ = floor(x + dx, y + dy)
                if not is_chasm(s_) and s_ != 1008:
                    m |= b
            dr = drop_of(cur)
            P = dr[3]
            new = dr[1] + dr[2] * m + ((x % P) * P + (y % P) if P else (cur - dr[1]) % dr[2])
            t = self.tile(x, y)
            if new != cur or not t[7] & MF_MOVEBLOCK:
                self._save_map(rec, x, y)
                t[0] = new; t[7] |= MF_MOVEBLOCK; self.set_tile(x, y, t)
        self._steps_todo = None
        sadd = getattr(self, '_steps_add', None) or {}; self._steps_add = None
        self._steps(rec, stepped, sadd); stepped = stepped | set(sadd)
        # walking on lower ground: blocked next to higher ground, except on steps and under other objects (theirs stays)
        for x, y in todo | {(a + dx, b + dy) for a, b in stepped for dx in range(-3, 4) for dy in range(-3, 4)}:
            if not (2 <= x < MAPX - 2 and 2 <= y < MAPY - 2):
                continue
            t = self.tile(x, y); L = ledge_of(t[0])
            if not L:
                continue
            if t[1] in STEP_OF:
                want = 0
            elif t[1]:
                continue
            else:
                want = MF_MOVEBLOCK if any(level_of(floor(x + dx, y + dy)) > L[3] for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))) else 0
            if (t[7] & MF_MOVEBLOCK) != want:
                self._save_map(rec, x, y); t[7] = (t[7] & ~MF_MOVEBLOCK) | want; self.set_tile(x, y, t)

    def _steps(self, rec, around, add):
        """the step pieces near the tiles in 'around' (and the flights in 'add': {(x, y): True to put a flight there,
        False to take it away}): each flight's kind follows the ledge it stands at (up toward the higher side, earth or
        stone by its height); a flight with no higher ground behind it goes"""
        if not around and not add:
            return
        floor = lambda x, y: struct.unpack_from('<H', self.map, (x + y * MAPX) * MAP_SIZE)[0]
        area = {(a + dx, b + dy) for a, b in list(around) + list(add) for dx in range(-3, 4) for dy in range(-3, 4)
                if 2 <= a + dx < MAPX - 2 and 2 <= b + dy < MAPY - 2}
        far = {(a + dx, b + dy) for a, b in area for dx in range(-3, 4) for dy in range(-3, 4)
               if 2 <= a + dx < MAPX - 2 and 2 <= b + dy < MAPY - 2}
        flights = set()
        for x, y in far:          # the flights already there: their own tile's piece holds offset (0, 0)
            sp = self.tile(x, y)[1]
            if sp in STEP_OF:
                i, b = STEP_OF[sp]; offs = STEP_KINDS[i][2]
                if (0, 0) in offs and b >> offs.index((0, 0)) & 1:
                    flights.add((x, y))
        for p, on in add.items():
            (flights.add if on else flights.discard)(p)
        kind = {}
        for x, y in flights:
            L = ledge_of(floor(x, y))
            if not L:
                continue
            me = L[3]; h = 13 if L[2] == 'ledge' else 26
            dr = 'N' if level_of(floor(x - 1, y)) > me else 'E' if level_of(floor(x, y + 1)) > me else None
            if dr:
                kind[(x, y)] = [i for i, k in enumerate(STEP_KINDS) if k[0] == dr and k[1] == h][0]
        for x, y in area:
            best = 0
            for i, k in enumerate(STEP_KINDS):
                bits = sum(1 << j for j, (dx, dy) in enumerate(k[2]) if kind.get((x - dx, y - dy)) == i)
                if bits and (not best or bin(bits).count('1') > bin(best[1]).count('1')):
                    best = (i, bits)
            new = STEP_KINDS[best[0]][3][best[1]] if best else 0
            t = self.tile(x, y)
            if t[1] == new or (t[1] and t[1] not in STEP_OF):        # never over another object
                continue
            self._save_map(rec, x, y); t[1] = new
            if new:
                t[7] &= ~(MF_MOVEBLOCK | MF_SIGHTBLOCK)
            self.set_tile(x, y, t)

    def _save_map(self, rec, x, y):
        k = ('m', x, y)
        if k not in rec:
            o = (x + y * MAPX) * MAP_SIZE
            rec[k] = bytes(self.map[o:o + MAP_SIZE])

    def _buf(self, kind):
        return {'i': (self.item, ITEM_SIZE), 'c': (self.char, CHAR_SIZE), 't': (self.tchar, CHAR_SIZE), 'f': (self.fx, FX_SIZE),
                'T': (self.titem, ITEM_SIZE)}[kind]

    def _keep(self, rec, kind, n):
        k = (kind, n)
        if k not in rec:
            b, sz = self._buf(kind)
            rec[k] = bytes(b[n * sz:(n + 1) * sz])

    def _save_item(self, rec, i):
        self._keep(rec, 'i', i)

    def _cur(self, key):
        if key[0] == 'm':
            o = (key[1] + key[2] * MAPX) * MAP_SIZE
            return bytes(self.map[o:o + MAP_SIZE])
        b, sz = self._buf(key[0])
        return bytes(b[key[1] * sz:(key[1] + 1) * sz])

    # --- NPC editing helpers
    def _c_set(self, buf, n, off, fmt, *v):
        struct.pack_into(fmt, buf, n * CHAR_SIZE + off, *v)

    def _char_at(self, x, y):
        c = self.tile(x, y)[2]
        if 0 < c < MAXCHARS and self.char[c * CHAR_SIZE + C_USED] == USE_ACTIVE:
            return c
        return 0

    def _pending_at(self, x, y):
        return [(tp, n) for px, py, tp, n in self.pending() if (px, py) == (x, y)]

    def _free_tchar(self):
        for t in range(NPC_FIRST_NEW, MAXTCHARS):
            if not self.tchar[t * CHAR_SIZE + C_USED]:
                return t
        return 0

    def _free_fx(self):
        for n in range(1, MAXEFFECT):
            if not self.fx[n * FX_SIZE]:
                return n
        return 0

    def _free_spot(self, x, y):
        t = self.tile(x, y)
        if t[7] & MF_MOVEBLOCK or t[0] == 1008:
            return 'blocked (a wall, an object or the void)'
        if self._char_at(x, y):
            return 'someone is standing there'
        if self._pending_at(x, y):
            return 'an NPC is waiting to spawn there'
        i = t[4]
        if 0 < i < MAXITEM and self.it_u8(i, I_USED) and self.it_u64(i, I_FLAGS) & IF_MOVEBLOCK:
            return 'an item there blocks walking'
        return ''

    def _spawn_timer(self, rec, tp, x, y):
        n = self._free_fx()
        if not n:
            return False
        self._keep(rec, 'f', n)
        o = n * FX_SIZE
        self.fx[o:o + FX_SIZE] = b'\0' * FX_SIZE
        self.fx[o] = USE_ACTIVE; self.fx[o + 2] = 2                    # a respawn timer, as when an NPC dies
        struct.pack_into('<I3I', self.fx, o + 3, TICKS_SPAWN, x, y, tp)
        return True

    def _set_home(self, rec, tp, x, y):
        self._keep(rec, 't', tp)
        self._c_set(self.tchar, tp, C_X, '<hhhh', x, y, x, y)
        self._c_set(self.tchar, tp, C_DATA + 29 * 4, '<i', x + y * MAPX)

    def _free_char(self, rec, c):
        """take a living NPC out of the world: off its tile, its items gone"""
        o = c * CHAR_SIZE
        x, y = struct.unpack_from('<hh', self.char, o + C_X)
        if 0 <= x < MAPX and 0 <= y < MAPY:
            t = self.tile(x, y)
            if t[2] == c:
                self._save_map(rec, x, y); t[2] = 0; self.set_tile(x, y, t)
        ids = list(struct.unpack_from('<40I', self.char, o + C_ITEM)) + list(struct.unpack_from('<20I', self.char, o + C_WORN)) + \
            list(struct.unpack_from('<20I', self.char, o + C_SPELL)) + [struct.unpack_from('<I', self.char, o + C_CITEM)[0]]
        for i in ids:
            if 0 < i < MAXITEM and not i & 0x80000000:
                self._save_item(rec, i); self.item[i * ITEM_SIZE + I_USED] = USE_EMPTY
        self._keep(rec, 'c', c)
        self.char[o + C_USED] = USE_EMPTY

    # --- NPC dialogue
    def talk_path(self):
        return os.path.join(self.dat, 'npctalk.dat')

    def talk_load(self):
        try:
            return talk_parse(open(self.talk_path(), encoding='latin-1').read())
        except OSError:
            return {'names': {}, 'steps': {}, 'chests': {}, 'order': {}, 'qrew': {}, 'clears': {}, 'alias': {}, 'kills': {}}, {}

    def talk_save(self, quests, npcs, ctl=None):
        p = self.talk_path()
        if os.path.exists(p):
            bk = os.path.join(self.dat, 'mapedit-backups')
            os.makedirs(bk, exist_ok=True)
            shutil.copy2(p, os.path.join(bk, 'npctalk-%s.dat' % time.strftime('%Y%m%d-%H%M%S')))
        names = {t: self.tname(t) for t in list(npcs) + list((quests.get('order') or {}).keys()) + list((quests.get('qrew') or {}).keys())
                 + [int(k.get('giver', 0)) for k in (quests.get('kills') or {}).values()] if isinstance(t, int) and self.tchar is not None and 0 < t < MAXTCHARS}
        for key in quests.get('chests', {}):
            x, y = map(int, key.split(','))
            i = self.tile(x, y)[4] if 0 <= x < MAPX and 0 <= y < MAPY else 0
            names['chest ' + key] = cstr(self.item[i * ITEM_SIZE + I_NAME:i * ITEM_SIZE + I_NAME + 40]) if 0 < i < MAXITEM else ''
        for t in npcs:
            if isinstance(t, str):
                x, y = map(int, t[1:].split(','))
                i = self.tile(x, y)[4] if 0 <= x < MAPX and 0 <= y < MAPY else 0
                names[t] = cstr(self.item[i * ITEM_SIZE + I_NAME:i * ITEM_SIZE + I_NAME + 40]) if 0 < i < MAXITEM else ''
        with open(p + '.tmp', 'w', encoding='latin-1', errors='replace') as f:
            f.write(talk_text(quests, npcs, names))
        os.replace(p + '.tmp', p)
        if ctl and server_running():
            r = ctl.console('talkreload', 5)
            return 'Saved; the game uses it now.' if r and 'loaded' in r else 'Saved. (The game reads it at its next start: the running server is older.)'
        return 'Saved. The game uses it when the server starts.'

    def quests_view(self):
        """the Quests page: every NPC that wants an item (the #quest list), and the chain quests of npctalk.dat"""
        qs, npcs = self.talk_load()
        order, qrew = qs.get('order', {}), qs.get('qrew', {})
        simple = []
        if self.tchar is not None:
            for t in range(1, MAXTCHARS):
                o = t * CHAR_SIZE
                if not self.tchar[o + C_USED]:
                    continue
                d = list(struct.unpack_from('<100i', self.tchar, o + C_DATA))
                if d[49] <= 0:
                    continue
                npc = int(qs.get('alias', {}).get(t, t))          # an extra quest: its NPC's place and count
                x, y = struct.unpack_from('<hh', self.tchar, npc * CHAR_SIZE + C_X)
                where = self.zone(x, y) if (x or y) else ''
                simple.append({'t': t, 'name': self.tname(t), 'sprite': self.tchar_sprite(t, 4), 'extra_of': npc if npc != t else 0,
                               'x': x, 'y': y, 'where': where, 'data': d, 'hint': cstr(self.tchar[o + CT_TEXT + 2 * 160:o + CT_TEXT + 3 * 160]),
                               'order': order.get(t, 0), 'rew': dict({'lim': 0, 'first': 0, 'gold': 0, 'st': [], 'rmin': -1, 'rmax': -1, 'n': 1}, **qrew.get(t, {})), 'puzzle': bool(d[50] == 0 and ('Labyrinth' in where or 'Tower' in where)),
                               'count': len(self.living(npc)) + len([p for p in self.pending() if p[2] == npc])})
        refs = {}
        for who, ents in npcs.items():
            label = ('tile %s' % who[1:]) if isinstance(who, str) else self.tname(who) if self.tchar is not None and 0 < who < MAXTCHARS else str(who)
            for e in ents:
                for c in e.get('conds', []):
                    if c.get('type') == 'quest':
                        refs.setdefault(c['n'], {}).setdefault(str(who), {'who': who, 'label': label, 'kinds': set()})['kinds'].add('checks')
                for a in e.get('acts', []):
                    if a.get('type') in ('set', 'add'):
                        refs.setdefault(a['n'], {}).setdefault(str(who), {'who': who, 'label': label, 'kinds': set()})['kinds'].add('moves it on' if a['type'] == 'add' else 'sets it')
        chain = []
        OPS = {'=': lambda a, b: a == b, '!=': lambda a, b: a != b, '<': lambda a, b: a < b, '>': lambda a, b: a > b, '<=': lambda a, b: a <= b, '>=': lambda a, b: a >= b}
        for n in sorted(set(qs['names']) | set(qs['steps']) | set(refs)):
            steps = sorted(qs['steps'].get(n, []), key=lambda v: int(v[0]))
            # its giver: the NPC whose line sets it to its lowest value (as the server's chain_giver)
            giver, gv = 0, 1 << 30
            for who, ents in npcs.items():
                if not isinstance(who, int): continue
                for e in ents:
                    for a in e.get('acts', []):
                        if a.get('type') == 'set' and a['n'] == n and a['v'] < gv: giver, gv = who, a['v']
            # its parts (the journal steps but the last), each with its rewards and lowest rank (as the server's chain_step)
            parts, vals = [], [int(v[0]) for v in steps]
            for v in vals[:-1]:
                items, exp, lo = [], 0, -1
                for who, ents in npcs.items():
                    for e in ents:
                        if any(c.get('type') == 'quest' and c['n'] == n and not OPS.get(c['op'], lambda a, b: False)(v, c['v']) for c in e.get('conds', [])): continue
                        if not any(a.get('type') == 'set' and a['n'] == n and a['v'] > v or a.get('type') == 'add' and a['n'] == n and a['v'] > 0 for a in e.get('acts', [])): continue
                        for c in e.get('conds', []):
                            if c.get('type') == 'rank' and c['op'] in ('>=', '>'): lo = max(lo, c['v'] + (1 if c['op'] == '>' else 0))
                        for a in e.get('acts', []):
                            if a.get('type') == 'exp': exp += a['v']
                            elif a.get('type') == 'item': items.append(self.iname(a['v']) if self.titem is not None else str(a['v']))
                parts.append({'v': v, 'items': items, 'exp': exp, 'rank': lo, 'text': dict((int(x[0]), x[1]) for x in steps).get(v, '')})
            gx, gy = struct.unpack_from('<hh', self.tchar, giver * CHAR_SIZE + C_X) if giver and self.tchar is not None else (0, 0)
            chain.append({'n': n, 'name': qs['names'].get(n, ''), 'steps': steps,
                          'refs': [{'who': r['who'], 'label': r['label'], 'kinds': sorted(r['kinds'])} for r in refs.get(n, {}).values()],
                          'giver': giver, 'gname': self.tname(giver) if giver and self.tchar is not None else '', 'sprite': self.tchar_sprite(giver, 4) if giver and self.tchar is not None else 0,
                          'x': gx, 'y': gy, 'where': self.zone(gx, gy) if (gx or gy) else '', 'parts': parts,
                          'corder': int(qs.get('corder', {}).get(n, 0)), 'crank': qs.get('crank', {}).get(n, [-1, -1])})
        clears = sorted(qs.get('clears', {}).values(), key=lambda c: c['id'])
        return {'simple': simple, 'chain': chain, 'clears': clears, 'kills': [self.kq_view(k) for k in sorted(qs.get('kills', {}).values(), key=lambda k: k['id'])]}

    def kq_giver(self, t):
        """a kill quest giver for the Quests page: name, picture, place, whether it greets players, how many in the world"""
        if self.tchar is None or not 0 < t < MAXTCHARS or not self.tchar[t * CHAR_SIZE + C_USED]:
            return {'name': 'template %d (empty!)' % t, 'sprite': 0, 'x': 0, 'y': 0, 'where': '', 'greets': 0, 'count': 0}
        o = t * CHAR_SIZE
        x, y = struct.unpack_from('<hh', self.tchar, o + C_X)
        d = struct.unpack_from('<100i', self.tchar, o + C_DATA)
        return {'name': self.tname(t), 'sprite': self.tchar_sprite(t, 4), 'x': x, 'y': y, 'where': self.zone(x, y) if (x or y) else '',
                'greets': 1 if d[37] else 0, 'count': len(self.living(t)) + len([p for p in self.pending() if p[2] == t])}

    def kq_view(self, k):
        return dict(k, g=self.kq_giver(int(k['giver'])))

    def kills_save(self, kills, ctl=None):
        qs, npcs = self.talk_load()
        out = {}
        for k in kills:
            i = int(k.get('id', 0))
            if not 1 <= i <= 64 or int(k.get('giver', 0)) <= 0 or not str(k.get('kill', '')).strip():
                continue
            q = kq_new(i)
            q.update({'giver': int(k['giver']), 'count': min(60000, max(1, int(k.get('count', 1)))), 'limit': max(0, int(k.get('limit', 0))),
                      'exp': max(0, int(k.get('exp', 0))), 'gold': max(0, int(k.get('gold', 0))), 'item': max(0, int(k.get('item', 0))),
                      'skill': max(0, min(49, int(k.get('skill', 0)))), 'first': max(0, int(k.get('first', 0))),
                      'st': [[int(v) for v in (list(x) + [0] * 4)[:4]] for x in (k.get('st') or [])][:7],
                      'kill': ' '.join(str(k.get('kill', '')).split())[:300], 'zone': ' '.join(str(k.get('zone', '')).split())[:60],
                      'label': ' '.join(str(k.get('label', '')).split())[:60], 'cls': re.sub(r'[^a-z|]', '', str(k.get('cls', '')).lower()),
                      'tlimit': max(0, int(k.get('tlimit', 0))), 'cool': max(0, int(k.get('cool', 0))),
                      'txt': {t: ' '.join(str(v).split())[:200] for t, v in (k.get('txt') or {}).items() if t in KQ_TEXTS and str(v).strip()},
                      'req': [c for c in (k.get('req') or []) if isinstance(c, dict) and cond_line(c)][:8],
                      'sets': [{'type': x['type'], 'n': int(x['n']), 'v': int(x.get('v', 0))} for x in (k.get('sets') or [])
                               if isinstance(x, dict) and x.get('type') in ('set', 'add') and 1 <= int(x.get('n', 0)) <= 255][:4]})
            for f in ('rmin', 'rmax', 'vmin', 'vmax'):
                q[f] = max(-1, min(23, int(k.get(f, -1))))
            out[i] = q
        qs['kills'] = out
        return self.talk_save(qs, npcs, ctl)

    def zone_npcs(self, zone):
        """NPC templates whose spawn spot is inside the zone (any of its boxes): the candidates for an area clear"""
        boxes = [a for a in self.areas if a[4].lower() == str(zone).lower()]
        out = []
        if self.tchar is None or not boxes:
            return out
        for t in range(1, MAXTCHARS):
            o = t * CHAR_SIZE
            if not self.tchar[o + C_USED]:
                continue
            x, y = struct.unpack_from('<hh', self.tchar, o + C_X)
            if not (x or y) or not any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes):
                continue
            fl = struct.unpack_from('<Q', self.tchar, o + C_FLAGS)[0]
            al = struct.unpack_from('<h', self.tchar, o + C_ALIGN)[0]
            out.append({'t': t, 'name': self.tname(t), 'x': x, 'y': y, 'sprite': self.tchar_sprite(t, 4), 'pts': struct.unpack_from('<i', self.tchar, o + 709)[0],
                        'kind': 'merchant' if fl & CF_MERCHANT else 'enemy' if al < 0 else 'friendly'})
        return out

    def clears_save(self, clears, ctl=None):
        qs, npcs = self.talk_load()
        qs['clears'] = {int(c['id']): {'id': int(c['id']), 'exp': max(0, int(c.get('exp', 0))), 'seyan': 1 if c.get('seyan') else 0,
                                       'zone': str(c.get('zone', ''))[:45], 'label': str(c.get('label', ''))[:38],
                                       'npcs': [int(t) for t in c.get('npcs', [])][:64]}
                        for c in clears if 1 <= int(c.get('id', 0)) <= 64 and str(c.get('zone', '')).strip()}
        return self.talk_save(qs, npcs, ctl)

    # --- merchants: .dat/merchants.dat, read by the server (merch.c; console "merchreload")
    MK = (('armor', 1, 1 << 8), ('weapons', 2, (1 << 16) | (1 << 17) | (1 << 18) | (1 << 19) | (1 << 20)), ('magic', 4, 1 << 24), ('other', 8, 1 << 25))

    def class_caps(self):
        """the most a player of each class can have: attributes, hit points / endurance / mana, skills"""
        out = []
        for name, t in CLASS_CAPS:
            r = self.ctemp(t)
            if not r:
                continue
            out.append({'name': name, 'attrib': [r['attrib'][z * 6 + 2] for z in range(5)], 'hp': r['hp'][2], 'end': r['end'][2],
                        'mana': r['mana'][2], 'skill': [r['skill'][z * 6 + 2] for z in range(50)]})
        return out

    def merchants_path(self):
        return os.path.join(self.dat, 'merchants.dat')

    def merchants_file(self):
        out = {}
        try:
            with open(self.merchants_path(), encoding='latin-1') as fh:
                for line in fh:
                    a = line.split()
                    if len(a) < 2 or a[0] not in ('merchant', 'stock') or not a[1].isdigit():
                        continue
                    m = out.setdefault(int(a[1]), {'sell': 0, 'buy': 0, 'gold': 0, 'kinds': -1, 'stock': None})
                    if a[0] == 'stock':
                        m['stock'] = (m['stock'] or []) + [int(v) for v in a[2:] if v.isdigit()]
                    else:
                        for k, v in zip(a[2::2], a[3::2]):
                            if k in ('sell', 'buy', 'gold', 'kinds'):
                                try:
                                    m[k] = int(v)
                                except ValueError:
                                    pass
        except OSError:
            pass
        return out

    def _it_u(self, t, field):
        off, fmt = IT_FIELDS[field]
        return struct.unpack_from(fmt, self.titem, t * ITEM_SIZE + off)[0]

    def merchant_default(self, t):
        """what the game does for a merchant that is not in merchants.dat: his stock and what he buys"""
        r = tpl_read(self.tchar, t * CHAR_SIZE, {'data': CT_FIELDS['data'], 'item': CT_FIELDS['item']})
        st = []
        for v in list(r['data'][:10]) + list(r['item']):
            if 0 < v < MAXTITEM and v not in st:
                st.append(v)
        st.sort(key=lambda v: -self._it_u(v, 'value'))
        d0, kinds = r['data'][0], 0
        if 0 < d0 < MAXTITEM:
            fl = self._it_u(d0, 'flags')
            for _, bit, f in self.MK:
                if fl & f:
                    kinds |= bit
        return st, kinds

    def merchants(self):
        """every merchant template (not the gods' shops), with what he sells and buys"""
        if self.tchar is None:
            return []
        f, where, out = self.merchants_file(), {}, []
        for c in self.npc_world():
            if c[7] == 'merchant' and c[4] not in where:
                where[c[4]] = [c[2], c[3], c[8]]
        for t in range(1, MAXTCHARS):
            o = t * CHAR_SIZE
            if t == 1 or not self.tchar[o + C_USED] or 1180 <= t < 1190 or not self.t_u64(t, C_FLAGS) & CF_MERCHANT:
                continue
            st, kinds = self.merchant_default(t)
            m = f.get(t)
            out.append({'t': t, 'name': self.tname(t), 'sprite': self.tchar_sprite(t), 'where': where.get(t), 'custom': m is not None,
                        'stock': m['stock'] if m and m['stock'] is not None else st, 'dstock': st,
                        'kinds': m['kinds'] if m and m['kinds'] >= 0 else kinds, 'dkinds': kinds,
                        'sell': m['sell'] if m else 0, 'buy': m['buy'] if m else 0, 'gold': m['gold'] if m else 0,
                        'tgold': struct.unpack_from('<i', self.tchar, o + CT_FIELDS['gold'][0])[0]})
        return out

    def merchants_save(self, body, ctl=None):
        """one merchant's settings (or reset: back to the game's own); writes merchants.dat and has the game read it"""
        t = int(body.get('t', 0))
        if not (0 < t < MAXTCHARS) or self.tchar is None or not self.tchar[t * CHAR_SIZE + C_USED] or not self.t_u64(t, C_FLAGS) & CF_MERCHANT:
            return {'error': 'That is not a merchant.'}
        f = self.merchants_file()
        if body.get('reset'):
            f.pop(t, None)
        else:
            st, kinds = self.merchant_default(t)
            stock = [int(v) for v in body.get('stock') or [] if 0 < int(v) < MAXTITEM and self.titem[int(v) * ITEM_SIZE + I_USED]][:240]
            cl = lambda v, hi: max(0, min(int(v or 0), hi))
            m = {'sell': cl(body.get('sell'), 1000), 'buy': cl(body.get('buy'), 1000), 'gold': cl(body.get('gold'), 2000000000),
                 'kinds': cl(body.get('kinds'), 15), 'stock': stock}
            if m['stock'] == st:
                m['stock'] = None              # the game's own list: it follows the NPC's backpack again
            if m['kinds'] == kinds:
                m['kinds'] = -1
            if m['stock'] is None and m['kinds'] < 0 and not m['sell'] and not m['buy'] and not m['gold']:
                f.pop(t, None)
            else:
                f[t] = m
        p = self.merchants_path()
        if os.path.exists(p):
            bk = os.path.join(self.dat, 'mapedit-backups')
            os.makedirs(bk, exist_ok=True)
            shutil.copy2(p, os.path.join(bk, 'merchants-%s.dat' % time.strftime('%Y%m%d-%H%M%S')))
        with open(p + '.tmp', 'w', encoding='latin-1') as fh:
            fh.write('# Merchants (MyV2 Editor, Merchants tab; the server: merch.c, console "merchreload").\n'
                     '# merchant <template> sell <%> buy <%> gold <silver> kinds <1 armor, 2 weapons, 4 magic, 8 other; -1 the game\'s own>\n'
                     '# stock <template> <item templates...> (lines add up, in the shop\'s order). 0 = normal.\n')
            for k in sorted(f):
                m = f[k]
                fh.write('merchant %d sell %d buy %d gold %d kinds %d\n' % (k, m['sell'], m['buy'], m['gold'], m['kinds']))
                if m['stock'] is not None:
                    s = m['stock']
                    if not s:
                        fh.write('stock %d\n' % k)
                    for i in range(0, len(s), 30):
                        fh.write('stock %d %s\n' % (k, ' '.join(str(v) for v in s[i:i + 30])))
        os.replace(p + '.tmp', p)
        msg = 'saved'
        if ctl and server_running():
            r = ctl.console('merchreload', 5)
            msg = 'saved; the game has it now' if r and 'Merchants loaded' in r else 'saved; the game reads it at its next start (it did not answer)'
        return {'msg': msg}

    # --- recipes: .dat/recipes.dat, read by the server (recipe.c; console "recipereload") - the Items page, Recipes
    def recipes_path(self):
        return os.path.join(self.dat, 'recipes.dat')

    def recipes(self):
        out = []
        try:
            with open(self.recipes_path(), encoding='latin-1') as fh:
                for ln in fh:
                    w = ln.rstrip('\r\n').split(' ', 8)
                    if w[0] != 'recipe' or len(w) < 8:
                        continue
                    try:
                        a, b, r, f, k, nd, nv = (int(v) for v in w[1:8])
                    except ValueError:
                        continue
                    out.append({'a': a, 'b': b, 'res': r, 'flags': f, 'rank': k, 'need': nd, 'needv': nv, 'text': w[8] if len(w) > 8 else ''})
        except OSError:
            pass
        return out

    def recipes_save(self, body, ctl=None):
        ok = lambda t: 0 < t < MAXTITEM and self.titem[t * ITEM_SIZE + I_USED]
        rows, bad = [], []
        for n, r in enumerate(body.get('recipes') or []):
            a, b, res = int(r.get('a') or 0), int(r.get('b') or 0), int(r.get('res') or 0)
            if not (ok(a) and ok(b) and ok(res)):
                bad.append(n + 1); continue
            text = re.sub(r'[\r\n]+', ' ', str(r.get('text') or ''))[:190].strip()
            nd = int(r.get('need', -1) if r.get('need') is not None else -1)
            nd = nd if 0 <= nd < 50 or 100 <= nd < 105 else -1
            nv = max(0, min(1000, int(r.get('needv') or 0))) if nd >= 0 else 0
            rows.append((a, b, res, int(r.get('flags') or 0) & 7, max(0, min(23, int(r.get('rank') or 0))), nd if nv else -1, nv, text))
        if bad:
            return {'error': 'Recipe %s: pick all three items first.' % ', '.join(map(str, bad))}
        seen = {}
        for a, b, res, f, k, nd, nv, t in rows:
            for key in ((a, b),) + (() if f & 4 else ((b, a),)):
                if key in seen and seen[key] != (a, b, res):
                    return {'error': 'Two recipes use the same two items (%s and %s): the game would only ever use the first.' % key}
                seen[key] = (a, b, res)
        p = self.recipes_path()
        if os.path.exists(p):
            bk = os.path.join(self.dat, 'mapedit-backups')
            os.makedirs(bk, exist_ok=True)
            shutil.copy2(p, os.path.join(bk, 'recipes-%s.dat' % time.strftime('%Y%m%d-%H%M%S')))
        with open(p + '.tmp', 'w', encoding='latin-1', errors='replace') as fh:
            fh.write('# Recipes (MyV2 Editor, Items page; the server: recipe.c, console "recipereload").\n'
                     '# recipe <item A> <item B> <result> <flags: 1 keep A, 2 keep B, 4 only B held + A used> <min rank> <need: skill 0-49, attribute 100-104, -1 none> <need value> <text>\n')
            for row in rows:
                fh.write('recipe %d %d %d %d %d %d %d %s\n' % row)
        os.replace(p + '.tmp', p)
        msg = 'saved'
        if ctl and server_running():
            r = ctl.console('recipereload', 5)
            msg = 'saved; the game has them now' if r and 'Recipes loaded' in r else 'saved; the game reads them at its next start (it did not answer: it needs the newer server)'
        return {'msg': msg}

    def quests_order_save(self, order, rewards=None, ctl=None, alias=None, only_alias=False, corder=None, crank=None):
        qs, npcs = self.talk_load()
        if corder is not None:
            qs['corder'] = {int(n): max(-1, min(30000, int(v))) for n, v in corder.items() if 1 <= int(n) <= 255}
        if crank is not None:
            qs['crank'] = {int(n): [max(-1, min(23, int(v[0]))), max(-1, min(23, int(v[1])))] for n, v in crank.items() if 1 <= int(n) <= 255}
        if alias is not None:
            qs['alias'] = {int(t): int(n) for t, n in alias.items() if 0 < int(t) < MAXTCHARS and 0 < int(n) < MAXTCHARS and int(t) != int(n)}
        if only_alias:                  # a new extra quest: just its NPC link, the order and rewards stay
            return self.talk_save(qs, npcs, ctl)
        qs['order'] = {int(t): int(v) for t, v in order.items() if int(v) and 0 < int(t) < MAXTCHARS and -1 <= int(v) <= 30000}
        if rewards is not None:
            cl = lambda v: max(0, min(int(v or 0), 2000000000))
            rk = lambda v: max(-1, min(23, int(-1 if v is None else v)))
            qs['qrew'] = {int(t): {'lim': cl(r.get('lim')), 'first': cl(r.get('first')), 'gold': cl(r.get('gold')),
                                   'st': [[cl(v) for v in (list(x) + [0] * 4)[:4]] for x in (r.get('st') or [])[:7]],
                                   'rmin': rk(r.get('rmin')), 'rmax': rk(r.get('rmax')), 'n': max(1, min(50, int(r.get('n') or 1))),
                                   'cls': [{'c': '|'.join(n for n in str(c.get('c', '')).lower().split('|') if n in CLASS_NAMES),
                                            's': [max(-1, min(49, int(v))) for v in (c.get('s') if isinstance(c.get('s'), list) else [c.get('s', -1)])][:4] or [-1],
                                            'i': max(-1, min(MAXTITEM - 1, int(c.get('i', -1))))}
                                           for c in (r.get('cls') or []) if isinstance(c, dict)
                                           and any(n in CLASS_NAMES for n in str(c.get('c', '')).lower().split('|'))][:16]}
                          for t, r in rewards.items() if 0 < int(t) < MAXTCHARS}
        return self.talk_save(qs, npcs, ctl)

    def talk_copy(self, src, dst, ctl=None):
        """a copied NPC template gets the original's dialogue (and a freed number loses its own)"""
        q, npcs = self.talk_load()
        if src in npcs and npcs[src]:
            npcs[dst] = json.loads(json.dumps(npcs[src]))
        elif dst in npcs:
            del npcs[dst]
        else:
            return
        self.talk_save(q, npcs, ctl)

    # --- templates: reading and changing them
    def ctemp(self, t):
        if self.tchar is None or not (0 < t < MAXTCHARS) or not self.tchar[t * CHAR_SIZE + C_USED]:
            return None
        base = t * CHAR_SIZE
        r = tpl_read(self.tchar, base, CT_FIELDS)
        r['text'] = [cstr(self.tchar[base + CT_TEXT + i * 160:base + CT_TEXT + i * 160 + 160]) for i in range(10)]
        r['t'] = t
        r['count'] = len(self.living(t))
        r['pending'] = len([p for p in self.pending() if p[2] == t])
        r['made'] = 1 if t >= NPC_FIRST_NEW else 0
        r['names'] = {'worn': [self.iname(v) for v in r['worn']], 'item': [self.iname(v) for v in r['item']],
                      'citem': self.iname(r['citem']), 'want': self.iname(r['data'][49]), 'give': self.iname(r['data'][66])}
        return r

    # --- player characters
    def is_player(self, c):
        o = c * CHAR_SIZE
        return 0 < c < MAXCHARS and self.char[o + C_USED] != USE_EMPTY and \
            struct.unpack_from('<Q', self.char, o + C_FLAGS)[0] & CF_PLAYER and not struct.unpack_from('<Q', self.char, o + C_FLAGS)[0] & CF_BODY

    def kin_name(self, k):
        cls = [n for b, n in KIN if b not in (7, 8) and k >> b & 1]
        return (cls[0] if cls else '?') + (' (f)' if k >> 8 & 1 else ' (m)' if k >> 7 & 1 else '')

    def players(self):
        out = []
        for c in range(1, MAXCHARS):
            if not self.is_player(c):
                continue
            o = c * CHAR_SIZE
            pt = struct.unpack_from('<i', self.char, o + 709)[0]
            out.append({'c': c, 'name': cstr(self.char[o + 1:o + 41]), 'online': 1 if self.char[o] == USE_ACTIVE else 0,
                        'rank': RANKS[points2rank(pt)], 'points': pt, 'kin': self.kin_name(struct.unpack_from('<i', self.char, o + 281)[0]),
                        'login': max(struct.unpack_from('<i', self.char, o + 1066)[0], struct.unpack_from('<i', self.char, o + 1601)[0]),
                        'sprite': self.char_sprite(c), 'flags': struct.unpack_from('<Q', self.char, o + C_FLAGS)[0]})
        out.sort(key=lambda p: (-p['online'], -p['login']))
        return out

    def iteminfo(self, i):
        if not (0 < i < MAXITEM) or i & 0x80000000 or not self.item[i * ITEM_SIZE + I_USED]:
            return None
        o = i * ITEM_SIZE
        return {'i': i, 'name': cstr(self.item[o + 1:o + 41]), 'temp': self.it_u16(i, I_TEMP), 'sprite': self.item_sprite(i),
                'desc': cstr(self.item[o + I_DESC:o + I_DESC + 200]), 'value': struct.unpack_from('<I', self.item, o + 289)[0]}

    def pchar(self, c):
        if not self.is_player(c):
            return None
        o = c * CHAR_SIZE
        r = tpl_read(self.char, o, PL_FIELDS)
        r['text'] = []
        r['c'] = c
        r['online'] = 1 if self.char[o] == USE_ACTIVE else 0
        r['rank'] = RANKS[points2rank(r['points_tot'])]
        r['kin_name'] = self.kin_name(r['kindred'])
        r['bank'] = r['data'][13]
        r['items'] = {'item': [self.iteminfo(i) for i in r['item']], 'worn': [self.iteminfo(i) for i in r['worn'][:12]],
                      'depot': [self.iteminfo(i) for i in r['depot']], 'citem': self.iteminfo(r['citem'])}
        r['ip'] = '%d.%d.%d.%d' % (r['addr'] & 255, r['addr'] >> 8 & 255, r['addr'] >> 16 & 255, r['addr'] >> 24) if r['addr'] else ''
        r['quests'] = {}
        try:      # quest steps (npctalk.c's quest.dat)
            with open(os.path.join(self.dat, 'quest.dat'), 'rb') as f:
                h = f.read(16)
                if h[:8] == b'MYV2QST2':
                    nv, rs = struct.unpack_from('<ii', h, 8)
                    f.seek(16 + c * rs)
                    row = f.read(rs)
                    if len(row) == rs and struct.unpack_from('<i', row)[0] == r['creation_date']:
                        r['quests'] = {n + 1: v for n, v in enumerate(struct.unpack_from('<%dH' % nv, row, 4)) if v}
        except OSError:
            pass
        return r

    def moa(self, c, secret):
        """the client's character file: struct key, struct pdata, then the 32-byte login key the game just made.
        The game keeps only the key's hash, so a file can only be made right after a reset."""
        p = self.pchar(c)
        if not p:
            return None
        name = p['name'].encode('latin-1', 'replace')[:39]
        key = struct.pack('<III40si', c, 0, 0, name, p['temp'] if 0 < p['temp'] < 1000 else 2)
        pd = bytearray(480)
        pd[0:len(name)] = name
        ref = p['reference'].encode('latin-1', 'replace')[:79]; pd[80:80 + len(ref)] = ref
        de = p['description'].encode('latin-1', 'replace')[:159]; pd[160:160 + len(de)] = de
        struct.pack_into('<iii', pd, 324, 0, 1, 1)                   # hide, show names, show percentages
        for n in range(12):                                         # the skill buttons: empty
            pd[336 + n * 12:336 + n * 12 + 2] = b'-\0'
            struct.pack_into('<i', pd, 336 + n * 12 + 8, -1)
        return key + bytes(pd) + secret

    def phistory(self, c, limit=400):
        """what server.log says about this character"""
        p = self.pchar(c)
        if not p:
            return []
        pat = re.compile(r'^(\d\d)\.(\d\d)\.(\d\d) (\d\d:\d\d:\d\d): (.+?) \((\d+) at (\d+),(\d+) from ([\d.]+), ID=-?\d+\): (.*)$')
        key = ' (%d at ' % c
        out = []
        for fn in ('server.log.1', 'server.log'):
            try:
                f = open(os.path.join(self.server_dir, fn), 'rb')
            except OSError:
                continue
            with f:
                for line in f:
                    if key.encode() not in line:
                        continue
                    m = pat.match(line.decode('latin-1').rstrip('\n'))
                    if not m or m.group(5).split(' [')[0] != p['name']:
                        continue
                    t = m.group(10)
                    kind = 'login' if t.startswith('Login successful') else 'logout' if t.startswith(('Connection closed', 'Idle timeout', 'Exit', 'Pressed F12', 'Punished for leaving')) \
                        else 'kill' if t.startswith('Killed ') else 'death' if t.startswith(('Died', 'new player body')) or 'killed by' in t.lower() else 'other'
                    out.append({'t': '20%s-%s-%s %s' % (m.group(3), m.group(2), m.group(1), m.group(4)), 'x': int(m.group(7)), 'y': int(m.group(8)),
                                'ip': m.group(9), 'kind': kind, 'text': t[:200]})
                    if len(out) > 20000:
                        del out[:10000]
        return out[-limit:]

    def iname(self, t):
        if 0 < t < MAXTITEM and self.titem[t * ITEM_SIZE + I_USED]:
            return cstr(self.titem[t * ITEM_SIZE + I_NAME:t * ITEM_SIZE + I_NAME + 40])
        return ''

    def itemp(self, t):
        if not (0 < t < MAXTITEM) or not self.titem[t * ITEM_SIZE + I_USED]:
            return None
        r = tpl_read(self.titem, t * ITEM_SIZE, IT_FIELDS)
        r['t'] = t
        r['onmap'] = sum(1 for i in range(1, MAXITEM) if self.item[i * ITEM_SIZE + I_USED] == USE_ACTIVE
                         and self.it_u16(i, I_TEMP) == t and not self.it_u16(i, I_CARRIED))
        r['made'] = 1 if t >= NPC_FIRST_NEW else 0
        r['held_npc'] = r['held_player'] = 0      # copies carried / worn / in a depot
        for i in range(1, MAXITEM):
            if self.item[i * ITEM_SIZE + I_USED] == USE_ACTIVE and self.it_u16(i, I_TEMP) == t:
                c = self.it_u16(i, I_CARRIED)
                if c:
                    r['held_player' if self.is_player(c) else 'held_npc'] += 1
        return r

    def itemlist(self):
        """the Items page: every item template with what the list shows, and how many copies exist where"""
        with self.lock:
            cnt = {}
            for i in range(1, MAXITEM):
                o = i * ITEM_SIZE
                if self.item[o + I_USED] != USE_ACTIVE:
                    continue
                tp, c = self.it_u16(i, I_TEMP), self.it_u16(i, I_CARRIED)
                k = cnt.setdefault(tp, [0, 0, 0])
                k[0 if not c else 2 if self.is_player(c) else 1] += 1
            wanted = set()
            if self.tchar is not None:
                for n in range(1, MAXTCHARS):
                    if self.tchar[n * CHAR_SIZE + C_USED]:
                        v = struct.unpack_from('<i', self.tchar, n * CHAR_SIZE + C_DATA + 49 * 4)[0]
                        if v > 0: wanted.add(v)
            out = []
            for t in range(1, MAXTITEM):
                o = t * ITEM_SIZE
                if not self.titem[o + I_USED]:
                    continue
                r = tpl_read(self.titem, o, {k: IT_FIELDS[k] for k in ('name', 'flags', 'value', 'placement', 'sprite', 'armor', 'weapon', 'min_rank', 'driver')})
                out.append({'t': t, 'name': r['name'], 'flags': r['flags'], 'value': r['value'], 'placement': r['placement'],
                            'sprite': r['sprite'][0], 'armor': r['armor'][0], 'weapon': r['weapon'][0], 'min_rank': r['min_rank'],
                            'driver': r['driver'], 'n': cnt.get(t, [0, 0, 0]), 'made': 1 if t >= NPC_FIRST_NEW else 0,
                            'quest': 1 if t in wanted else 0})
            return out

    def _respawn_template(self, rec, tp):
        """like the game's reset_char: the NPCs of this template go, and it spawns again (with the changes) at its spot"""
        if self.live:          # the game does it itself
            self.live_actions.append(((23, tp, 0, 0, 0), (23, tp, 0, 0, 0)))
            return
        for c in self.living(tp):
            self._free_char(rec, c)
        for x, y, ptp, n in self.pending():
            if ptp == tp:
                self._keep(rec, 'f', n); self.fx[n * FX_SIZE] = USE_EMPTY
        hx, hy = struct.unpack_from('<hh', self.tchar, tp * CHAR_SIZE + C_X)
        if self.t_u64(tp, C_FLAGS) & CF_RESPAWN and (hx or hy):
            self._spawn_timer(rec, tp, hx, hy)

    def player_op(self, rec, op):
        c = int(op['c'])
        if not self.is_player(c):
            return 'not a player character'
        o = c * CHAR_SIZE
        k = op['op']
        if k == 'pset':
            f = {k2: v for k2, v in (op.get('fields') or {}).items() if k2 in PL_FIELDS and k2 not in
                 ('item', 'worn', 'depot', 'citem', 'used', 'pass1', 'pass2', 'temp', 'x', 'y', 'a_hp', 'a_end', 'a_mana', 'armor', 'weapon',
                  'creation_date', 'login_date', 'logout_date', 'addr', 'current_online_time', 'total_online_time')}
            self._keep(rec, 'c', c)
            if 'bank' in op:
                d = list(struct.unpack_from('<100i', self.char, o + C_DATA)); d[13] = int(op['bank']); f['data'] = d
            tpl_write(self.char, o, PL_FIELDS, f)
            return ''
        where, slot = op.get('where'), int(op.get('slot', 0))
        off, cnt = {'item': (C_ITEM, 40), 'worn': (C_WORN, 12), 'depot': (1281, 62), 'citem': (C_CITEM, 1)}.get(where, (0, 0))
        if not cnt or not (0 <= slot < cnt):
            return 'bad slot'
        cur = struct.unpack_from('<I', self.char, o + off + 4 * slot)[0]
        if k == 'pdelitem':
            if not cur:
                return 'that slot is empty'
            self._keep(rec, 'c', c)
            if 0 < cur < MAXITEM and not cur & 0x80000000:
                self._save_item(rec, cur); self.item[cur * ITEM_SIZE + I_USED] = USE_EMPTY
            struct.pack_into('<I', self.char, o + off + 4 * slot, 0)
            return ''
        if k == 'padditem':
            tp = int(op['t'])
            if not self.itemp(tp):
                return 'item template %d does not exist' % tp
            if cur:
                return 'that slot is taken'
            i = self._free_item()
            if not i:
                return 'no free item slot'
            self._save_item(rec, i); self._keep(rec, 'c', c)
            io = i * ITEM_SIZE
            self.item[io:io + ITEM_SIZE] = self.titem[tp * ITEM_SIZE:(tp + 1) * ITEM_SIZE]
            self.item[io + I_USED] = USE_ACTIVE
            struct.pack_into('<H', self.item, io + I_TEMP, tp)
            struct.pack_into('<hhH', self.item, io + I_X, 0, 0, c)
            struct.pack_into('<i', self.item, io + I_ACTIVE, 0)
            struct.pack_into('<I', self.char, o + off + 4 * slot, i)
            return ''
        return 'unknown player edit'

    def temp_op(self, rec, op):
        k = op['op']
        if k == 'ctempset':
            if self.tchar is None:
                return 'tchar.dat is missing'
            t = int(op['t'])
            if not self.ctemp(t):
                return 'NPC template %d does not exist' % t
            base = t * CHAR_SIZE
            self._keep(rec, 't', t)
            before = bytes(self.tchar[base:base + CHAR_SIZE])
            f = dict(op.get('fields') or {})
            for k2 in ('x', 'y', 'points_tot'):
                f.pop(k2, None)
            tpl_write(self.tchar, base, CT_FIELDS, f)
            for i, txt in enumerate(op.get('text') or []):
                if i < 9 and txt is not None:      # text 9 is the NPC's own memory
                    b = str(txt).encode('latin-1', 'replace')[:159]
                    self.tchar[base + CT_TEXT + i * 160:base + CT_TEXT + i * 160 + 160] = b + b'\0' * (160 - len(b))
            if any(k2 in f for k2 in ('attrib', 'hp', 'end', 'mana', 'skill')):
                struct.pack_into('<i', self.tchar, base + 709, template_points(tpl_read(self.tchar, base, CT_FIELDS)))
            if 'dir' in f:
                struct.pack_into('<i', self.tchar, base + C_DATA + 30 * 4, int(f['dir']))
            if bytes(self.tchar[base:base + CHAR_SIZE]) != before and op.get('respawn', True):
                self._respawn_template(rec, t)
            return ''
        if k == 'ctempnew':
            src = int(op['from'])
            if not self.ctemp(src):
                return 'NPC template %d does not exist' % src
            t = self._free_tchar()
            if not t:
                return 'no free NPC template number left'
            self._keep(rec, 't', t)
            o = t * CHAR_SIZE
            self.tchar[o:o + CHAR_SIZE] = self.tchar[src * CHAR_SIZE:(src + 1) * CHAR_SIZE]
            self.talk_copies.append((src, t))
            self._c_set(self.tchar, t, C_TEMP, '<H', t)
            self._c_set(self.tchar, t, C_X, '<hhhh', 0, 0, 0, 0)          # not placed yet: the NPC brush places it
            self._c_set(self.tchar, t, C_DATA + 29 * 4, '<i', 0)
            # no respawning until it is placed (else the game keeps trying to spawn it at 0,0: "Could not drop char")
            self._c_set(self.tchar, t, C_FLAGS, '<Q', self.t_u64(t, C_FLAGS) & ~CF_RESPAWN)
            for i in range(10, 19):
                self._c_set(self.tchar, t, C_DATA + i * 4, '<i', 0)       # no patrol of the original
            if op.get('name'):
                tpl_write(self.tchar, o, CT_FIELDS, {'name': op['name'], 'reference': op['name']})
            self.made = ('npc', t)
            return ''
        if k == 'ctempblank':           # + New NPC: a plain one of a kind, with a name and a look
            kind = op.get('kind', 'friendly')
            src = self.plain_base(kind)
            if not src:
                return 'no plain %s NPC found to start from' % kind
            t = self._free_tchar()
            if not t:
                return 'no free NPC template number left'
            self._keep(rec, 't', t)
            o = t * CHAR_SIZE
            self.tchar[o:o + CHAR_SIZE] = self.tchar[src * CHAR_SIZE:(src + 1) * CHAR_SIZE]
            self._c_set(self.tchar, t, C_TEMP, '<H', t)
            self._c_set(self.tchar, t, C_X, '<hhhh', 0, 0, 0, 0)
            self._c_set(self.tchar, t, C_FLAGS, '<Q', self.t_u64(t, C_FLAGS) & ~CF_RESPAWN)    # placing it turns this on
            d = list(struct.unpack_from('<100i', self.tchar, o + C_DATA))
            for i in list(range(10, 24)) + [29, 31, 32, 33, 34, 35, 41, 47, 48, 49, 50, 51, 52, 53, 54, 55, 59, 60, 63, 64, 66, 69, 73, 79, 93, 95]:
                d[i] = 0                     # no patrol, doors, lights, quest, helpers or attack zone of the original
            d[37] = 1                        # greets players (its greeting line is empty until you write one)
            struct.pack_into('<100i', self.tchar, o + C_DATA, *d)
            self.tchar[o + CT_TEXT:o + CT_TEXT + 1600] = b'\0' * 1600
            name = str(op.get('name') or 'New NPC')
            f = {'name': name, 'reference': name, 'description': str(op.get('description') or '')}
            if op.get('sprite'):
                f['sprite'] = int(op['sprite'])
            if kind != 'merchant':
                f['item'] = [0] * 40         # an empty backpack (a merchant keeps its stock to start from)
            tpl_write(self.tchar, o, CT_FIELDS, f)
            self.made = ('npc', t)
            return ''
        if k == 'itempset':
            t = int(op['t'])
            if not self.itemp(t):
                return 'item template %d does not exist' % t
            base = t * ITEM_SIZE
            self._keep(rec, 'T', t)
            before = bytes(self.titem[base:base + ITEM_SIZE])
            tpl_write(self.titem, base, IT_FIELDS, op.get('fields') or {})
            after = bytes(self.titem[base:base + ITEM_SIZE])
            everywhere = op.get('copies') == 'all'      # also the carried ones (NPCs, players: backpack, worn, depot)
            if (op.get('update_map', True) or everywhere) and after != before:
                # the copies lying on the map get the new values - wherever a copy still had the template's old value
                # (so their own changes, like a portal's destination or a sign's text, stay)
                old, new = tpl_read(before, 0, IT_FIELDS), tpl_read(after, 0, IT_FIELDS)
                chg = {k2 for k2 in IT_FIELDS if old[k2] != new[k2]}
                for i in range(1, MAXITEM):
                    o = i * ITEM_SIZE
                    if self.item[o + I_USED] != USE_ACTIVE or self.it_u16(i, I_TEMP) != t or (self.it_u16(i, I_CARRIED) and not everywhere):
                        continue
                    cur = tpl_read(self.item, o, {k2: IT_FIELDS[k2] for k2 in chg})
                    upd = {}
                    for k2 in chg:
                        if isinstance(new[k2], list):
                            v = [nv if cv == ov else cv for cv, ov, nv in zip(cur[k2], old[k2], new[k2])]
                            if v != cur[k2]: upd[k2] = v
                        elif cur[k2] == old[k2]:
                            upd[k2] = new[k2]
                    if upd:
                        self._save_item(rec, i)
                        tpl_write(self.item, o, IT_FIELDS, upd)
                        x, y = self.it_u16(i, I_X), self.it_u16(i, I_Y)
                        if not self.it_u16(i, I_CARRIED) and 0 <= x < MAPX and 0 <= y < MAPY:
                            self._save_map(rec, x, y)
            return ''
        if k == 'itempblank':        # + New item on the Items page: an empty one that can be picked up and looked at
            t = next((n for n in range(NPC_FIRST_NEW, MAXTITEM) if not self.titem[n * ITEM_SIZE + I_USED]), 0)
            if not t:
                return 'no free item template number left'
            self._keep(rec, 'T', t)
            o = t * ITEM_SIZE
            self.titem[o:o + ITEM_SIZE] = b'\0' * ITEM_SIZE
            self.titem[o + I_USED] = USE_ACTIVE
            struct.pack_into('<H', self.titem, o + I_TEMP, t)
            name = str(op.get('name') or 'New item')
            tpl_write(self.titem, o, IT_FIELDS, {'name': name, 'reference': name.lower(), 'flags': IF_TAKE | IF_LOOK,
                                                 'sprite': [int(op.get('sprite') or 0), 0]})
            self.made = ('item', t)
            return ''
        if k == 'itempnew':
            src = int(op['from'])
            if not self.itemp(src):
                return 'item template %d does not exist' % src
            t = next((n for n in range(NPC_FIRST_NEW, MAXTITEM) if not self.titem[n * ITEM_SIZE + I_USED]), 0)
            if not t:
                return 'no free item template number left'
            self._keep(rec, 'T', t)
            o = t * ITEM_SIZE
            self.titem[o:o + ITEM_SIZE] = self.titem[src * ITEM_SIZE:(src + 1) * ITEM_SIZE]
            struct.pack_into('<H', self.titem, o + I_TEMP, t)
            if op.get('name'):
                tpl_write(self.titem, o, IT_FIELDS, {'name': op['name'], 'reference': op['name'].lower()})
            self.made = ('item', t)
            return ''
        return 'unknown template edit'

    def npc_op(self, rec, op, x, y):
        """place / move / turn / remove an NPC; returns an error text or ''"""
        if self.tchar is None or self.fx is None:
            return 'tchar.dat or effect.dat is missing: NPCs cannot be edited'
        k = op['op']
        if k == 'npcplace':
            src = int(op['t'])
            if not (0 < src < MAXTCHARS) or not self.tchar[src * CHAR_SIZE + C_USED]:
                return 'NPC template %d does not exist' % src
            why = self._free_spot(x, y)
            if why:
                return '%d,%d: %s' % (x, y, why)
            hx, hy = struct.unpack_from('<hh', self.tchar, src * CHAR_SIZE + C_X)
            if src >= NPC_FIRST_NEW and not hx and not hy and not self.living(src):
                tp = src               # a new NPC made in the editor and not placed yet: this is its spot
                for px, py, ptp, pn in self.pending():      # a stale spawn timer of it (at 0,0) goes
                    if ptp == src:
                        self._keep(rec, 'f', pn); self.fx[pn * FX_SIZE] = USE_EMPTY
            else:
                tp = self._free_tchar()
            if not tp:
                return 'no free NPC template number left'
            d = int(op.get('dir', 4))
            self._keep(rec, 't', tp)
            o = tp * CHAR_SIZE
            if tp != src:
                self.tchar[o:o + CHAR_SIZE] = self.tchar[src * CHAR_SIZE:(src + 1) * CHAR_SIZE]
                self.talk_copies.append((src, tp))
            self.tchar[o + C_USED] = USE_ACTIVE
            self._c_set(self.tchar, tp, C_TEMP, '<H', tp)
            self._c_set(self.tchar, tp, C_FLAGS, '<Q', self.t_u64(tp, C_FLAGS) | CF_RESPAWN)
            self.tchar[o + C_DIR] = d
            self._c_set(self.tchar, tp, C_DATA + 30 * 4, '<i', d)
            self._set_home(rec, tp, x, y)
            if not self._spawn_timer(rec, tp, x, y):
                return 'no free effect slot for the spawn'
            self._save_map(rec, x, y)
            return ''
        c = self._char_at(x, y)
        pend = self._pending_at(x, y)
        if c and struct.unpack_from('<Q', self.char, c * CHAR_SIZE + C_FLAGS)[0] & CF_PLAYER:
            return 'that is a player'
        if not c and not pend:
            return 'no NPC on %d,%d' % (x, y)
        tp = struct.unpack_from('<H', self.char, c * CHAR_SIZE + C_TEMP)[0] if c else pend[0][0]
        home = self.is_home(tp, c)
        self._save_map(rec, x, y)
        if k == 'npcdir':
            d = int(op['dir'])
            if d not in DIRS:
                return 'bad direction'
            if c and self.live:
                self.live_actions.append(((22, c, tp, d, 0), (22, c, tp, self.char[c * CHAR_SIZE + C_DIR], 0)))
            elif c:
                self._keep(rec, 'c', c)
                self.char[c * CHAR_SIZE + C_DIR] = d
                self._c_set(self.char, c, C_DATA + 30 * 4, '<i', d)
                self._c_set(self.char, c, C_STATUS, '<h', 0)
            if home:
                self._keep(rec, 't', tp)
                self.tchar[tp * CHAR_SIZE + C_DIR] = d
                self._c_set(self.tchar, tp, C_DATA + 30 * 4, '<i', d)
            return ''
        if k == 'npcmove':
            tx, ty = int(op['tx']), int(op['ty'])
            if not (0 <= tx < MAPX and 0 <= ty < MAPY):
                return 'outside the map'
            why = self._free_spot(tx, ty)
            if why:
                return '%d,%d: %s' % (tx, ty, why)
            self._save_map(rec, tx, ty)
            if c and self.live:
                self.live_actions.append(((21, c, tp, tx, ty), (21, c, tp, x, y)))
            elif c:
                t0 = self.tile(x, y); t0[2] = 0; self.set_tile(x, y, t0)
                t1 = self.tile(tx, ty); t1[2] = c; self.set_tile(tx, ty, t1)
                self._keep(rec, 'c', c)
                self._c_set(self.char, c, C_X, '<hhhhhh', tx, ty, tx, ty, tx, ty)
                self._c_set(self.char, c, C_DATA + 29 * 4, '<i', tx + ty * MAPX)
            if home:
                self._set_home(rec, tp, tx, ty)
                for _, n in self._pending_at(x, y) if not c else []:
                    self._keep(rec, 'f', n); struct.pack_into('<2I', self.fx, n * FX_SIZE + 7, tx, ty)
            return ''
        if k == 'npcremove':
            if c and self.live:
                self.live_actions.append(((20, c, tp, 0, 0), (23, tp, 0, 0, 0)))
            elif c:
                self._free_char(rec, c)
            for ptp, n in pend:
                self._keep(rec, 'f', n); self.fx[n * FX_SIZE] = USE_EMPTY
            if home:     # it should not come back: its template stops respawning (one the editor made is freed)
                self._keep(rec, 't', tp)
                if tp >= NPC_FIRST_NEW:
                    self.tchar[tp * CHAR_SIZE + C_USED] = USE_EMPTY
                    self.talk_copies.append((0, tp))     # its dialogue goes too
                else:
                    self._c_set(self.tchar, tp, C_FLAGS, '<Q', self.t_u64(tp, C_FLAGS) & ~CF_RESPAWN)
                for n in range(1, MAXEFFECT):     # and any other respawn timer it has
                    o = n * FX_SIZE
                    if self.fx[o] == USE_ACTIVE and self.fx[o + 2] == 2 and struct.unpack_from('<I', self.fx, o + 15)[0] == tp:
                        self._keep(rec, 'f', n); self.fx[o] = USE_EMPTY
            return ''
        return 'unknown NPC edit'

    # --- copy / paste a selection (the toolbar's Copy tool): floors, walls / objects, the tile flags and the items
    # (each pasted item is a new copy; editor chests get their rewards copied by the page). NPCs are not copied.
    def copy_area(self, x0, y0, x1, y1):
        x0, x1, y0, y1 = max(0, min(x0, x1)), min(MAPX - 1, max(x0, x1)), max(0, min(y0, y1)), min(MAPY - 1, max(y0, y1))
        if (x1 - x0 + 1) * (y1 - y0 + 1) > 40000:
            return {'error': 'That area is too big (at most 200x200 at once).'}
        tiles, items, npcs, chests, poles = [], 0, 0, [], 0
        qs = self.talk_load()[0].get('chests', {})
        with self.lock:
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    t = self.tile(x, y)
                    ib = None
                    if 0 < t[4] < MAXITEM and self.it_u8(t[4], I_USED):
                        ib = bytes(self.item[t[4] * ITEM_SIZE:(t[4] + 1) * ITEM_SIZE]); items += 1
                        if ib[I_DRIVER] == 57:
                            poles += 1
                        c = qs.get('%d,%d' % (x, y))
                        if c:
                            chests.append([x - x0, y - y0, c])
                    if t[2]:
                        npcs += 1
                    tiles.append((x - x0, y - y0, t[0], t[1], t[7] & 0xffff, ib))
            self.clip = {'w': x1 - x0 + 1, 'h': y1 - y0 + 1, 'tiles': tiles, 'from': (x0, y0)}
        return {'w': x1 - x0 + 1, 'h': y1 - y0 + 1, 'items': items, 'npcs': npcs, 'chests': chests, 'poles': poles}

    def _paste(self, rec, x, y, msgs, poles='new'):
        cl = getattr(self, 'clip', None)
        if not cl:
            msgs.append('Nothing copied yet.'); return 0
        n = 0
        for dx, dy, fl, ob, mf, ib in cl['tiles']:
            tx, ty = x + dx, y + dy
            if not (0 <= tx < MAPX and 0 <= ty < MAPY):
                continue
            self._save_map(rec, tx, ty)
            self._remove_item(rec, tx, ty)
            t = self.tile(tx, ty)
            t[0], t[1], t[7] = fl, ob, (t[7] & ~0xffff) | mf
            if ib:
                i = self._free_item()
                if not i:
                    msgs.append('no free item slot'); ib = None
                else:
                    self._save_item(rec, i)
                    o = i * ITEM_SIZE
                    self.item[o:o + ITEM_SIZE] = ib
                    struct.pack_into('<hhH', self.item, o + I_X, tx, ty, 0)
                    if self.item[o + I_DRIVER] == 57 and poles != 'same':   # an exploration point: a number of its own (Cody),
                        bit = self._free_explore_bit(i)                        # unless asked to keep the same point
                        if bit is None:
                            msgs.append('all 1024 exploration point numbers are in use: the pasted one is the same point as the original')
                        else:
                            self._set_explore(o, bit)
                    if self.item[o + I_DRIVER] == 19 and cl.get('from'):    # a lever working something copied with it: the copy
                        m = struct.unpack_from('<I', self.item, o + I_DATA)[0]   # works the pasted one
                        fx, fy = cl['from']; lx, ly = m % MAPX - fx, m // MAPX - fy
                        if 0 <= lx < cl['w'] and 0 <= ly < cl['h'] and 0 <= x + lx < MAPX and 0 <= y + ly < MAPY:
                            struct.pack_into('<I', self.item, o + I_DATA, (x + lx) + (y + ly) * MAPX)
                    t[4] = i
            self.set_tile(tx, ty, t)
            n += 1
        return n

    def _free_item(self):
        for i in list(range(self.free_hint, MAXITEM)) + list(range(1, self.free_hint)):
            if not self.item[i * ITEM_SIZE + I_USED]:
                self.free_hint = i + 1
                return i
        return 0

    # --- area brushes: a floor mix plus scattered trees, plants, rocks... learned from a real area
    AREA_STOP = ('candle', 'shield', 'sign', 'torch', 'lamp', 'street', 'shrine', 'inscription', 'hole', 'door',
                 'chest', 'portal', 'book', 'table', 'chair', 'bed', 'lever', 'statue', 'pentagram', 'grave')

    # trees, plants, stumps and rocks are never walls, however close they grow (Nov 17: a grove of willows or dead trees
    # has blocking neighbours on two sides like a wall, so "Learn from the map" left the marsh's trees out)
    NOT_WALLS = ({s for tr in WORLD_TREES for s in tr[3]} | {p[0] for p in WORLD_PLANTS} | {p[0] + 1 for p in WORLD_PLANTS} |
                 {m[0] for m in WORLD_COBWEBS['more'] if any(w in m[1].lower() for w in ('tree', 'stump', 'log'))} |
                 {1112, 1113, 1114, 1115, 1238, 1239, 1240, 1241, 880, 881, 882, 883, 16352, 16360, 16368, 16376})

    def area_learn(self, x0, y0, x1, y1, name=''):
        """measure an area: its floors (weights), and how often each loose piece stands on a free tile"""
        x0, x1 = sorted((max(1, int(x0)), min(MAPX - 2, int(x1))))
        y0, y1 = sorted((max(1, int(y0)), min(MAPY - 2, int(y1))))
        with self.lock:
            T = {(x, y): self.tile(x, y) for y in range(y0 - 1, y1 + 2) for x in range(x0 - 1, x1 + 2)}
            blk = lambda x, y: (x, y) in T and T[(x, y)][1] and (T[(x, y)][7] & MF_MOVEBLOCK)
            # wall-like sprites: most of them have blocking pieces on two or more sides (walls run in lines)
            seen, walled = Counter(), Counter()
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    s = T[(x, y)][1]
                    if s and T[(x, y)][7] & MF_MOVEBLOCK:
                        seen[s] += 1
                        if sum(1 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if blk(x + dx, y + dy)) >= 2:
                            walled[s] += 1
            walls = {s for s in seen if s not in self.NOT_WALLS and walled[s] >= 0.5 * seen[s]}
            floors, objs, items, blockers = Counter(), Counter(), Counter(), []
            open_tiles = 0
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    t = T[(x, y)]
                    if t[1] in walls or t[0] in (0, 1008):
                        continue
                    open_tiles += 1
                    floors[t[0]] += 1
                    if t[1]:
                        objs[(t[1], t[7] & 3)] += 1
                        if t[7] & MF_MOVEBLOCK:
                            blockers.append((x, y))
                    i = t[4]
                    if i and 0 < i < MAXITEM and self.it_u8(i, I_USED):
                        tp = self.it_u16(i, I_TEMP)
                        if not (0 < tp < MAXTITEM) or not self.titem[tp * ITEM_SIZE + I_USED]:
                            continue
                        fl, drv = self.ti_u64(tp, I_FLAGS), self.titem[tp * ITEM_SIZE + I_DRIVER]
                        nm = self.titem[tp * ITEM_SIZE + I_NAME:tp * ITEM_SIZE + I_NAME + 40].split(b'\0')[0].decode('latin-1')
                        if fl & IF_TAKE or drv not in (0, 1, 42) or (drv == 0 and fl & IF_USE) or any(w in nm.lower() for w in self.AREA_STOP):
                            continue
                        items[tp] += 1
                        if fl & IF_MOVEBLOCK:
                            blockers.append((x, y))
            bset = set(blockers)
            close = sum(1 for x, y in blockers if any((x + dx, y + dy) in bset for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy))
            n = max(1, open_tiles)
            scatter = [{'k': 'o', 's': s, 'b': b, 'p': round(c / n, 5), 'n': c} for (s, b), c in objs.most_common() if c >= 2]
            scatter += [{'k': 't', 't': tp, 'p': round(c / n, 5), 'n': c} for tp, c in items.most_common() if c >= 2]
            fl_tot = sum(floors.values()) or 1
            return {'name': name or self.zone((x0 + x1) // 2, (y0 + y1) // 2) or 'New area',
                    'floors': [[f, round(c * 100 / fl_tot, 1)] for f, c in floors.most_common(12) if c * 100 >= fl_tot],
                    'scatter': scatter, 'apart': close < 0.25 * max(1, len(blockers)),
                    'from': [x0, y0, x1, y1], 'tiles': open_tiles, 'walls': sorted(walls)}

    def areas_path(self):
        return os.path.join(self.dat, 'mapedit-areas.json')

    def area_presets(self):
        user = {}
        try:
            user = {a['name']: a for a in json.load(open(self.areas_path(), encoding='utf-8'))}
        except (OSError, ValueError):
            pass
        out = [dict(a, builtin=1) for a in BUILTIN_AREAS if a['name'] not in user]
        own = {a['name'] for a in BUILTIN_AREAS}
        return out + [dict(a, builtin=0, hasdefault=1 if a['name'] in own else 0) for a in user.values()]

    # --- rugs (Floors tab): a rectangle's corners and sides by position, the middle at random
    def rugs_path(self):
        return os.path.join(self.dat, 'mapedit-rugs.json')

    def rugs(self):
        user = []
        try:
            user = json.load(open(self.rugs_path(), encoding='utf-8'))
        except (OSError, ValueError):
            pass
        names = {r['name'] for r in user}
        return [dict(r, builtin=1) for r in BUILTIN_RUGS if r['name'] not in names] + [dict(r, builtin=0) for r in user]

    def rug_save(self, rug=None, delete=None, rename=None):
        try:
            user = json.load(open(self.rugs_path(), encoding='utf-8'))
        except (OSError, ValueError):
            user = []
        if delete:
            user = [r for r in user if r['name'] != delete]
        if rename and rename[0] != rename[1]:
            for r in user:
                if r['name'] == rename[0]:
                    r['name'] = rename[1]
        if rug:
            r = {k: int(rug[k]) for k in RUG_KEYS}
            r['name'] = str(rug['name']).strip()[:40]
            r['fill'] = [[int(a), max(1, int(b))] for a, b in rug.get('fill', []) if int(a)]
            if rug.get('from'): r['from'] = [int(v) for v in rug['from'][:2]]
            user = [u for u in user if u['name'] != r['name']] + [r]
        json.dump(user, open(self.rugs_path(), 'w', encoding='utf-8'), indent=1)
        return self.rugs()

    def rug_learn(self, x0, y0, x1, y1):
        """a rug from the map: the rectangle's corner tiles, its sides (the most common floor on each), its middle"""
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return {'error': 'Drag over the whole rug, its border included (at least 3 × 3).'}
        g = lambda x, y: self.tile(x, y)[0]
        most = lambda vals: collections.Counter(vals).most_common(1)[0][0]
        r = {'nw': g(x0, y0), 'ne': g(x0, y1), 'sw': g(x1, y0), 'se': g(x1, y1),
             'n': most([g(x0, y) for y in range(y0 + 1, y1)]), 's': most([g(x1, y) for y in range(y0 + 1, y1)]),
             'w': most([g(x, y0) for x in range(x0 + 1, x1)]), 'e': most([g(x, y1) for x in range(x0 + 1, x1)]),
             'fill': [[a, b] for a, b in collections.Counter(g(x, y) for x in range(x0 + 1, x1) for y in range(y0 + 1, y1)).most_common(8)],
             'from': [x0, y0], 'name': ''}
        return r

    def area_save(self, preset=None, delete=None):
        try:
            user = json.load(open(self.areas_path(), encoding='utf-8'))
        except (OSError, ValueError):
            user = []
        if delete:
            user = [a for a in user if a['name'] != delete]
        if preset:
            keep = ('name', 'floors', 'scatter', 'apart', 'from', 'dens')
            p = {k: preset[k] for k in keep if k in preset}
            user = [a for a in user if a['name'] != p['name']] + [p]
        json.dump(user, open(self.areas_path(), 'w', encoding='utf-8'), indent=1)
        self._areas = None

    def area_get(self, name):
        if getattr(self, '_areas', None) is None:
            self._areas = {a['name']: a for a in self.area_presets()}
        return self._areas.get(name)

    def area_pick(self, pr, x, y, t):
        """what an area brush puts on a free tile: None, ('o', sprite, block) or ('t', template)"""
        if t[1] or t[2] or t[3] or (t[4] and self.it_u8(t[4], I_USED)) or t[7] & MF_MOVEBLOCK or t[0] in (0, 1008):
            return None
        r, acc, dens = random.random(), 0.0, float(pr.get('dens', 1) or 0)
        for e in pr.get('scatter', []):
            if e.get('off'):
                continue
            acc += float(e.get('p', 0)) * dens
            if r < acc:
                if e['k'] == 'o':
                    b = int(e.get('b', 0)); pick = ('o', int(e['s']), b)
                else:
                    tp = int(e['t'])
                    if not (0 < tp < MAXTITEM) or not self.titem[tp * ITEM_SIZE + I_USED]:
                        return None
                    b = 1 if self.ti_u64(tp, I_FLAGS) & IF_MOVEBLOCK else 0; pick = ('t', tp)
                if b & 1 and pr.get('apart'):
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            if not (dx or dy):
                                continue
                            n = self.tile(x + dx, y + dy)
                            if n[7] & MF_MOVEBLOCK:
                                return None
                            i = n[4]
                            if i and 0 < i < MAXITEM and self.it_u8(i, I_USED) and self.it_u64(i, I_FLAGS) & IF_MOVEBLOCK:
                                return None
                return pick
        return None

    def _remove_item(self, rec, x, y):
        t = self.tile(x, y)
        i = t[4]
        if 0 < i < MAXITEM:
            self._save_item(rec, i)
            self.item[i * ITEM_SIZE + I_USED] = USE_EMPTY
        t[4] = 0
        self.set_tile(x, y, t)

    def apply(self, ops, label=''):
        """ops: list of dicts; returns (tiles changed, messages)"""
        rec, msgs, n = {}, [], 0
        with self.lock:
            self.made = None
            self.talk_copies = []
            for op in ops:
                if op['op'] in ('pset', 'padditem', 'pdelitem'):
                    err = self.player_op(rec, op)
                    if err:
                        msgs.append(err)
                    else:
                        n += 1
                    continue
                if op['op'] in ('ctempset', 'ctempnew', 'ctempblank', 'itempset', 'itempnew', 'itempblank'):
                    err = self.temp_op(rec, op)
                    if err:
                        msgs.append(err)
                    else:
                        n += 1
                    continue
                x, y = int(op['x']), int(op['y'])
                if not (0 <= x < MAPX and 0 <= y < MAPY):
                    continue
                k = op['op']
                if k == 'steps':              # put a flight of steps up the ledge here (or take it away: mode 0)
                    self._steps_add = (getattr(self, '_steps_add', None) or {}); self._steps_add[(x, y)] = bool(op.get('mode', 1))
                    n += 1
                    continue
                if k == 'chasmfix':           # a box (x, y) - (x1, y1): its chasm tiles get the right walls (_chasmedge)
                    x1, y1 = min(MAPX - 1, int(op.get('x1', x))), min(MAPY - 1, int(op.get('y1', y)))
                    self._chasm_box = (getattr(self, '_chasm_box', None) or set()) | {(a, b) for a in range(x, x1 + 1) for b in range(y, y1 + 1)}
                    self._steps_todo = (getattr(self, '_steps_todo', None) or set()) | {(a, b) for a in range(x, x1 + 1) for b in range(y, y1 + 1)}
                    n += 1
                    continue
                if k == 'paste':              # the copied selection, its top corner on x, y
                    n += self._paste(rec, x, y, msgs, op.get('poles', 'new'))
                    continue
                if k.startswith('npc'):
                    err = self.npc_op(rec, op, x, y)
                    if err:
                        msgs.append(err)
                    else:
                        n += 1
                    continue
                self._save_map(rec, x, y)
                t = self.tile(x, y)
                if k == 'area':               # an area brush: its floor mix, and maybe one of its loose pieces
                    pr = op['pr'] if isinstance(op.get('pr'), dict) else self.area_get(op.get('a', ''))     # pr: a scatter brush's own list
                    if not pr:
                        msgs.append('no area brush called %s' % op.get('a')); continue
                    if isinstance(op.get('pr'), dict):     # a scatter brush: only pieces, numbers checked
                        pr = {'scatter': [e for e in pr.get('scatter', []) if isinstance(e, dict) and e.get('k') in ('o', 't')][:64],
                              'dens': max(0.0, min(1.0, float(pr.get('dens', 0.1) or 0))), 'apart': bool(pr.get('apart'))}
                    if op.get('floor', True) and pr.get('floors'):     # also on the black void (new ground)
                        fs = [f for f in pr['floors'] if not (len(f) > 2 and f[2])] or pr['floors']     # [floor, weight, off]
                        t[0] = int(random.choices([f[0] for f in fs], weights=[max(0.01, float(f[1])) for f in fs])[0])
                        self.set_tile(x, y, t)
                    pick = self.area_pick(pr, x, y, t)
                    if not pick:
                        n += 1; continue
                    if pick[0] == 'o':
                        k, op = 'object', {'op': 'object', 'x': x, 'y': y, 's': pick[1], 'block': pick[2]}
                    else:
                        k, op = 'place', {'op': 'place', 'x': x, 'y': y, 't': pick[1]}
                if k == 'floor':
                    s = int(op['s'])
                    t[0] = random.choice(FLOOR_SETS[s]) if s in FLOOR_SETS and op.get('set', True) else s
                    self.set_tile(x, y, t)
                elif k == 'object':           # a raw object sprite (eyedropper), with its blocking
                    t[1] = int(op['s'])
                    blk = int(op.get('block', 3))
                    t[7] = (t[7] & ~3) | (MF_MOVEBLOCK if blk & 1 else 0) | (MF_SIGHTBLOCK if blk & 2 else 0)
                    if not t[1]:
                        t[7] &= ~3
                    self.set_tile(x, y, t)
                elif k == 'place':            # a template, like build mode
                    tp = int(op['t'])
                    if not (0 < tp < MAXTITEM) or not self.titem[tp * ITEM_SIZE + I_USED]:
                        msgs.append('template %d does not exist' % tp); continue
                    fl = self.ti_u64(tp, I_FLAGS)
                    if fl & (IF_TAKE | IF_LOOK | IF_LOOKSPECIAL | IF_USE | IF_USESPECIAL):
                        if t[4] and 0 < t[4] < MAXITEM and self.it_u8(t[4], I_USED):
                            if not op.get('replace'):
                                msgs.append('%d,%d already has an item' % (x, y)); continue
                            self._remove_item(rec, x, y); t = self.tile(x, y)
                        if self.titem[tp * ITEM_SIZE + I_DRIVER] == 33:
                            msgs.append('pentagrams need build mode in game (they get numbered there)'); continue
                        i = self._free_item()
                        if not i:
                            msgs.append('no free item slot'); continue
                        self._save_item(rec, i)
                        o = i * ITEM_SIZE
                        self.item[o:o + ITEM_SIZE] = self.titem[tp * ITEM_SIZE:(tp + 1) * ITEM_SIZE]
                        self.item[o + I_USED] = USE_ACTIVE
                        struct.pack_into('<H', self.item, o + I_TEMP, tp)
                        struct.pack_into('<hhH', self.item, o + I_X, x, y, 0)
                        struct.pack_into('<i', self.item, o + I_ACTIVE, 0)
                        if self.item[o + I_DRIVER] == 57:     # an exploration point needs a number of its own (0-1023)
                            bit = self._free_explore_bit(i)
                            if bit is None:
                                msgs.append('all 1024 exploration point numbers are in use: this one counts as an existing one')
                            else:
                                self._set_explore(o, bit)
                        if op.get('fresh'):       # the builder's one-of-each-look list: start clean, nothing from another placed copy
                            drv = self.item[o + I_DRIVER]
                            clear = {2: 4, 20: 4, 6: 3, 16: 2, 19: 1, 42: 10}.get(drv, 0)   # door (2, 20): key, locked, pick difficulty, key vanishes;
                            # portal: x, y, lab; ladder: offset; lever: what it works; item chest (42): what it gives
                            for k in range(clear):
                                struct.pack_into('<I', self.item, o + I_DATA + 4 * k, 0)
                            nm0 = self.item[o + I_NAME:o + I_NAME + 40].split(b'\0')[0].decode('latin-1')
                            if drv == 0 and nm0.lower().startswith('sign'):     # a sign: blank, its text written in the tile panel
                                self.item[o + I_NAME:o + I_NAME + 40] = b'Sign'.ljust(40, b'\0')
                                self.item[o + I_DESC:o + I_DESC + 200] = b'\0' * 200
                        if op.get('clr'):         # flags to take off the placed copy (a labyrinth quest item placed elsewhere)
                            struct.pack_into('<Q', self.item, o + I_FLAGS, struct.unpack_from('<Q', self.item, o + I_FLAGS)[0] & ~int(op['clr']))
                        t[1] = 0          # an item replaces an object sprite (as in the game)
                        t[4] = i
                    else:                             # a plain piece: drawn into the tile
                        t[1] = self.ti_u16(tp, I_SPRITE)
                        t[7] = (t[7] & ~3) | (MF_MOVEBLOCK if fl & IF_MOVEBLOCK else 0) | (MF_SIGHTBLOCK if fl & IF_SIGHTBLOCK else 0)
                    self.set_tile(x, y, t)
                elif k == 'erase':            # like left-click in build mode: object and item go, floor stays
                    if t[1] in STEP_OF:       # a step piece: the whole flight (or flights) it belongs to goes
                        i_, b_ = STEP_OF[t[1]]
                        self._steps_add = (getattr(self, '_steps_add', None) or {})
                        for j_, (dx_, dy_) in enumerate(STEP_KINDS[i_][2]):
                            if b_ >> j_ & 1: self._steps_add[(x - dx_, y - dy_)] = False
                    self._remove_item(rec, x, y)
                    t = self.tile(x, y)
                    t[1] = 0
                    t[7] &= ~3
                    self.set_tile(x, y, t)
                elif k == 'itemedit':        # change the item on the tile: name, description, data values
                    i = t[4]
                    if not (0 < i < MAXITEM) or not self.it_u8(i, I_USED):
                        msgs.append('no item on %d,%d' % (x, y)); continue
                    self._save_item(rec, i)
                    o = i * ITEM_SIZE
                    if 'name' in op:
                        b = str(op['name']).encode('latin-1', 'replace')[:39]
                        self.item[o + I_NAME:o + I_NAME + 40] = b + b'\0' * (40 - len(b))
                        r = b.lower()     # the reference ("a portal") follows the name
                        self.item[o + 41:o + 81] = r + b'\0' * (40 - len(r))
                    if 'desc' in op:
                        b = str(op['desc']).encode('latin-1', 'replace')[:199]
                        self.item[o + I_DESC:o + I_DESC + 200] = b + b'\0' * (200 - len(b))
                    for kk, v in (op.get('data') or {}).items():
                        if 0 <= int(kk) < 10:
                            struct.pack_into('<i', self.item, o + I_DATA + 4 * int(kk), int(v))
                    if 'driver' in op:
                        self.item[o + I_DRIVER] = int(op['driver']) & 255
                    if 'duration' in op:
                        struct.pack_into('<I', self.item, o + 513, max(0, int(op['duration'])))
                    if 'sprite' in op:          # its look: [closed, open] (a chest's facing)
                        struct.pack_into('<2h', self.item, o + 537, int(op['sprite'][0]), int(op['sprite'][1]))
                    self.set_tile(x, y, t)
                elif k == 'flag':
                    b = 1 << int(op['bit'])
                    m = int(op.get('mode', 2))
                    t[7] = (t[7] | b) if m == 1 else (t[7] & ~b) if m == 0 else (t[7] ^ b)
                    self.set_tile(x, y, t)
                n += 1
            self._autoedge(rec)
            # keep only real changes
            real = {}
            for key, old in rec.items():
                if self._cur(key) != old:
                    real[key] = old
            npc_moved = any(key[0] in 'ctf' for key in real)
            if npc_moved and not any(key[0] == 'm' for key in real) and 'x' in ops[0]:     # an NPC spawn: remember its tile for the history
                real[('m', int(ops[0]['x']), int(ops[0]['y']))] = self._cur(('m', int(ops[0]['x']), int(ops[0]['y'])))
            if real or self.live_actions:
                self.touched |= {self.KIND_FILE[key[0]] for key in real}
                self.undo.append(real)
                self.redo.clear()
                self.dirty += 1
                tiles = [k for k in real if k[0] == 'm']
                fx, fy = (tiles[0][1], tiles[0][2]) if tiles else (int(ops[0].get('x', 0)), int(ops[0].get('y', 0)))
                self.history.append({'t': time.strftime('%H:%M:%S'), 'what': label or 'edit', 'tiles': max(1, len(tiles)),
                                     'x': fx, 'y': fy})
            return max(len([k for k in real if k[0] == 'm']), n if real else 0), msgs

    # --- live editing: the changes go to the running game as a patch (see edpatch in console.c)
    KIND_NR = {'m': 0, 'i': 1, 'c': 2, 't': 3, 'T': 4, 'f': 5}

    def _write_patch(self, pairs, actions):
        """pairs: {key: (bytes the game should have now, bytes to write)}"""
        out, cnt = [], 0
        for key, (exp, new) in pairs.items():
            idx = key[1] + key[2] * MAPX if key[0] == 'm' else key[1]
            diff = [i for i in range(len(new)) if exp[i] != new[i]]
            runs = []
            for i in diff:              # runs of changed bytes; close ones go together
                if runs and i - runs[-1][1] <= 2:
                    runs[-1][1] = i + 1
                else:
                    runs.append([i, i + 1])
            for i, j in runs:
                out.append(struct.pack('<BIHH', self.KIND_NR[key[0]], idx, i, j - i) + exp[i:j] + new[i:j])
                cnt += 1
        body = b'MYV2PATCH1' + struct.pack('<I', cnt) + b''.join(out) + struct.pack('<I', len(actions)) + \
            b''.join(struct.pack('<B4i', *a) for a in actions)
        path = os.path.abspath(os.path.join(self.server_dir, '.edpatch.bin'))
        with open(path, 'wb') as f:
            f.write(body)
        return path, cnt

    def _send_patch(self, ctl, pairs, actions):
        path, cnt = self._write_patch(pairs, actions)
        if not cnt and not actions:
            return True, ''
        r = ctl.console('edpatch ' + path, timeout=60) if ctl else None
        if r is None:
            return False, 'The game server did not answer on its control port (it needs the newer server: Update code & restart).'
        if r.startswith('ok'):
            notes = [l[5:] for l in r.splitlines() if l.startswith('note ')]
            return True, '; '.join(notes)
        if 'Unknown command' in r:
            return False, 'The running server is older than live editing: use "Update code & restart" on the Server page once.'
        return False, 'Not done: the game changed something there since the editor looked (an NPC walked by, an item was picked up…). Try again.' \
            if 'conflict' in r else r.strip()

    def _live_backup(self):
        if self.live_backup:
            return
        bk = os.path.join(self.dat, 'mapedit-backups', time.strftime('%Y%m%d-%H%M%S') + '-live')
        os.makedirs(bk, exist_ok=True)
        for n in self.FILES:
            if os.path.exists(os.path.join(self.dat, n)):
                shutil.copy2(os.path.join(self.dat, n), os.path.join(bk, n))
        self.live_backup = bk

    def apply_live(self, ops, label, ctl):
        with self.lock:
            if self.dirty:
                return 0, ['There are unsaved changes from before the server started: save or discard them first.']
            self.reload_now()
            self._live_backup()
            n0, h0 = len(self.undo), len(self.history)
            self.live, self.live_actions = True, []
            try:
                changed, msgs = self.apply(ops, label + ' (live)')
            finally:
                self.live = False
            acts, self.live_actions = self.live_actions, []
            if len(self.undo) == n0:
                self.dirty = 0
                return changed, msgs
            rec = self.undo[-1]
            new = {k: self._cur(k) for k in rec}
            ok, note = self._send_patch(ctl, {k: (rec[k], new[k]) for k in rec}, [a for a, _ in acts])
            if not ok:
                self._swap(rec)
                self.undo.pop(); del self.history[h0:]
                self.dirty = 0; self.touched = set()
                return 0, msgs + [note]
            rec[('L', 0)] = (new, [a for a, _ in acts], [b for _, b in reversed(acts)])
            self.dirty = 0; self.touched = set()
            for a, b in self.talk_copies:
                self.talk_copy(a, b, ctl)
            self.reload_now()
            return changed, msgs + ([note] if note else [])

    def undo_live(self, which, ctl):
        with self.lock:
            src, dst = (self.undo, self.redo) if which == 'undo' else (self.redo, self.undo)
            if not src:
                return [], ''
            rec = src[-1]
            if ('L', 0) not in rec:
                src.pop()
                return [], 'That change was made while the server was stopped; it can\'t be undone while it runs.'
            new, acts, inv = rec[('L', 0)]
            old = {k: v for k, v in rec.items() if k != ('L', 0)}
            self.reload_now()
            ok, note = self._send_patch(ctl, {k: (new[k], old[k]) for k in old}, inv)
            if not ok:
                return [], note
            src.pop()
            back = dict(new); back[('L', 0)] = (old, inv, acts)
            dst.append(back)
            self.reload_now()
            pos = [[k[1], k[2]] for k in old if k[0] == 'm']
            self.history.append({'t': time.strftime('%H:%M:%S'), 'what': which + ' (live)', 'tiles': len(pos),
                                 'x': pos[0][0] if pos else 0, 'y': pos[0][1] if pos else 0})
            return pos, note

    def _swap(self, rec):
        back = {}
        for key, old in rec.items():
            if key[0] == 'L':
                continue
            back[key] = self._cur(key)
            if key[0] == 'm':
                o = (key[1] + key[2] * MAPX) * MAP_SIZE
                self.map[o:o + MAP_SIZE] = old
            else:
                b, sz = self._buf(key[0])
                b[key[1] * sz:(key[1] + 1) * sz] = old
            self.touched.add(self.KIND_FILE[key[0]])
        return back

    def undo_redo(self, which):
        with self.lock:
            src, dst = (self.undo, self.redo) if which == 'undo' else (self.redo, self.undo)
            if not src:
                return []
            rec = src.pop()
            dst.append(self._swap(rec))
            self.dirty += 1
            pos = [[k[1], k[2]] for k in rec if k[0] == 'm']
            for k in rec:          # items changed on their own (renamed, a portal's destination): where they lie
                if k[0] == 'i':
                    ix, iy = struct.unpack_from('<hh', self.item, k[1] * ITEM_SIZE + I_X)
                    if 0 <= ix < MAPX and 0 <= iy < MAPY and [ix, iy] not in pos:
                        pos.append([ix, iy])
                elif k[0] in 'ct':
                    b = self.char if k[0] == 'c' else self.tchar
                    ix, iy = struct.unpack_from('<hh', b, k[1] * CHAR_SIZE + C_X)
                    if 0 < ix < MAPX and 0 < iy < MAPY and [ix, iy] not in pos:
                        pos.append([ix, iy])
            if pos:
                self.history.append({'t': time.strftime('%H:%M:%S'), 'what': which, 'tiles': len(pos), 'x': pos[0][0], 'y': pos[0][1]})
            return pos

    def save(self):
        with self.lock:
            p = lambda n: os.path.join(self.dat, n)
            files = [n for n in self.FILES if n in self.touched or n in ('map.dat', 'item.dat')]
            for n in files:
                if n in self.mtimes and abs(os.path.getmtime(p(n)) - self.mtimes[n]) > 1:
                    return 'The world files changed on disk since they were loaded (the server ran?). Reload first - your unsaved changes would overwrite them.'
            bk = os.path.join(self.dat, 'mapedit-backups', time.strftime('%Y%m%d-%H%M%S'))
            os.makedirs(bk, exist_ok=True)
            for n in files:
                shutil.copy2(p(n), os.path.join(bk, n))
            bufs = {'map.dat': self.map, 'item.dat': self.item, 'char.dat': self.char, 'tchar.dat': self.tchar, 'effect.dat': self.fx,
                    'titem.dat': self.titem}
            for n in files:
                data = bufs[n]
                with open(p(n) + '.tmp', 'wb') as f:
                    f.write(data)
                os.replace(p(n) + '.tmp', p(n))
                self.mtimes[n] = os.path.getmtime(p(n))
            self.dirty = 0
            self.touched = set()
            self.history.append({'t': time.strftime('%H:%M:%S'), 'what': 'saved to the game', 'tiles': 0})
            return 'Saved. Backup of the old files: ' + bk

    def backups(self):
        d = os.path.join(self.dat, 'mapedit-backups')
        if not os.path.isdir(d):
            return []
        return sorted(n for n in os.listdir(d) if re.match(r'^\d{8}-\d{6}$', n))

    def restore_last(self):
        """put the files from before the last save back (that backup is then marked used)"""
        with self.lock:
            b = self.backups()
            if not b:
                return 'There is no saved backup to go back to.'
            src = os.path.join(self.dat, 'mapedit-backups', b[-1])
            for n in self.FILES:
                if os.path.exists(os.path.join(src, n)):
                    shutil.copy2(os.path.join(src, n), os.path.join(self.dat, n))
            os.rename(src, src + '-restored')
            self.load()
            self.history.append({'t': time.strftime('%H:%M:%S'), 'what': 'undid the save of ' + b[-1], 'tiles': 0})
            return 'Went back to the world as it was before the save of %s.' % b[-1]


def reap():
    """collect finished child processes (a server this editor started, also before it restarted itself)"""
    try:
        while os.waitpid(-1, os.WNOHANG)[0] > 0:
            pass
    except (ChildProcessError, OSError):
        pass


def server_running():
    reap()
    try:
        out = subprocess.run(['pgrep', '-x', 'server'], capture_output=True, text=True).stdout.split()
        for p in out:
            if int(p) == os.getpid():
                continue
            try:                       # a finished process nobody collected yet is not running
                if open('/proc/%s/stat' % p).read().rsplit(')', 1)[1].split()[0] == 'Z':
                    continue
            except (OSError, IndexError):
                pass
            return True
        return False
    except Exception:
        return False


# ---------------------------------------------------------------- the game server: control
CONSOLE_PORT = 5556


BACKUP = {'on': False, 'dir': ''}


# --- the encrypted connection: stunnel takes the players in on port 5555 and passes them to the game (127.0.0.1:5565).
# It is set up when <server>/myv2-tls/stunnel.conf exists (tools/tls/setup.sh); cert.pem and key.pem are next to it.
class Tls:
    WARN_DAYS = 21

    def __init__(self, server_dir):
        self.dir = os.path.join(server_dir, 'myv2-tls')
        self.conf, self.cert = os.path.join(self.dir, 'stunnel.conf'), os.path.join(self.dir, 'cert.pem')
        self.checked, self.renewed, self.warned, self.loaded = 0, 0, '', None
        self.info = {}

    def pid(self):
        try:
            p = int(open(os.path.join(self.dir, 'stunnel.pid')).read())
            return p if 'stunnel' in open('/proc/%d/comm' % p).read() else 0
        except (OSError, ValueError):
            return 0

    def days(self):
        """whole days the certificate is still good, or None"""
        r = subprocess.run(['openssl', 'x509', '-enddate', '-noout', '-in', self.cert], capture_output=True, text=True)
        m = re.match(r'notAfter=(.+)', r.stdout)
        if not m:
            return None
        import calendar
        return int((calendar.timegm(time.strptime(m.group(1).strip(), '%b %d %H:%M:%S %Y %Z')) - time.time()) // 86400)

    def check(self, say):
        """every half minute: stunnel runs and uses the newest certificate; once a day: renew it if due, warn if it runs out"""
        if not os.path.exists(self.conf) or time.time() - self.checked < 30:
            return
        self.checked = time.time()
        acme = os.path.expanduser('~/.acme.sh/acme.sh')
        if os.path.exists(acme) and time.time() - self.renewed > 86400:
            self.renewed = time.time()
            subprocess.run([acme, '--cron'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        stamp = os.path.getmtime(self.cert) if os.path.exists(self.cert) else None
        pid = self.pid()
        if not pid:
            subprocess.run(['stunnel4', self.conf], cwd=self.dir, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            time.sleep(1)
            pid = self.pid()
        elif self.loaded is not None and stamp != self.loaded:
            os.kill(pid, 1)                  # SIGHUP: read the renewed certificate; players stay connected
        self.loaded = stamp
        d = self.days()
        self.info = {'running': bool(pid), 'days': d}
        bad = 'The encrypted connection is not running: nobody can log in.' if not pid else \
            'The certificate cannot be read.' if d is None else \
            'The certificate has run out: nobody can log in.' if d < 0 else \
            'The certificate runs out in %d days and did not renew itself.' % d if d < self.WARN_DAYS else ''
        self.info['warning'] = bad
        key = time.strftime('%Y%m%d ') + re.sub(r'\d+', '', bad)
        if bad and self.warned != key:       # once a day for each problem
            self.warned = key
            say(bad)


# --- encrypted backups (age, https://age-encryption.org). The server folder holds only the PUBLIC key
# (backup-public-key.txt): it can lock backups, not open them. The private key is shown once by --new-backup-key and
# never saved here. Without a public key file backups are made unencrypted, and every backup line says so.
def backup_key_file(server_dir):
    return os.path.join(server_dir, 'backup-public-key.txt')


def backup_recipient(server_dir):
    """the public key, or '' when no key is set up; a damaged key file is an error (never a silent plain backup)"""
    p = backup_key_file(server_dir)
    if not os.path.exists(p):
        return ''
    for ln in open(p, encoding='utf-8'):
        if ln.strip() and not ln.startswith('#'):
            if re.fullmatch(r'age1[0-9a-z]{58}', ln.strip()):
                return ln.strip()
            break
    raise RuntimeError('%s holds no valid public key' % p)


def new_backup_key(server_dir):
    p = backup_key_file(server_dir)
    if os.path.exists(p):
        sys.exit('There is already a backup key (%s). Move that file away first if you really want a new one:\n'
                 'backups made with the old key still need the old private key.' % p)
    if not shutil.which('age') or not shutil.which('age-keygen'):
        sys.exit('The program "age" is missing. Install it first:  sudo apt install age')
    out = subprocess.run(['age-keygen'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout.decode()
    secret = next(l.strip() for l in out.splitlines() if l.startswith('AGE-SECRET-KEY-'))
    public = subprocess.run(['age-keygen', '-y'], input=out.encode(), stdout=subprocess.PIPE, check=True).stdout.decode().strip()
    print('\nYour PRIVATE backup key. It is shown only this once and is not saved on this PC:\n\n    %s\n' % secret)
    print('Write it down on paper and keep it on your phone. Without it no encrypted backup can be opened.')
    print('Do not paste it into a chat.\n')
    import getpass
    while True:
        try:
            t = getpass.getpass('Type or paste it back from your copy to check it (nothing shows while you type): ')
        except (EOFError, KeyboardInterrupt):
            sys.exit('\nStopped. No key was set up; run this again.')
        if t.strip().upper() == secret:
            break
        print('That is not the same. Check your copy and try again (Ctrl+C stops; then no key is set up).')
    with open(p, 'w', encoding='utf-8') as fh:
        fh.write('# MyV2 backups are encrypted to this public key (it cannot open them)\n%s\n' % public)
    print('\nDone. New backups are encrypted from now on. You can clear this window (type: clear).')


def open_backup(path, folder):
    """unpack a backup (.tar.gz or .tar.gz.age) into a new or empty folder; the live world is never touched"""
    import tarfile, tempfile, getpass
    if not os.path.isfile(path):
        sys.exit('No such backup: %s' % path)
    if os.path.exists(folder) and (not os.path.isdir(folder) or os.listdir(folder)):
        sys.exit('%s is not empty. Give a new folder.' % folder)
    with tempfile.TemporaryFile() as plain:
        if path.endswith('.age'):
            key = getpass.getpass('Private backup key (nothing shows while you type): ').strip().upper()
            r, w = os.pipe()             # the key goes to age through a pipe: never on disk or in the process list
            os.write(w, key.encode() + b'\n')
            os.close(w)
            try:
                res = subprocess.run(['age', '-d', '-i', '/dev/fd/%d' % r, path], stdout=plain, stderr=subprocess.PIPE, pass_fds=(r,))
            finally:
                os.close(r)
            if res.returncode:
                sys.exit('Could not open it: wrong key, or the file is damaged.')
        else:
            with open(path, 'rb') as fh:
                shutil.copyfileobj(fh, plain)
        plain.seek(0)
        os.makedirs(folder, exist_ok=True)
        n = 0
        with tarfile.open(fileobj=plain, mode='r:gz') as tf:
            for m in tf:
                if m.isfile() and re.fullmatch(r'\.dat/[^/]+\.dat', m.name):
                    with tf.extractfile(m) as src, open(os.path.join(folder, os.path.basename(m.name)), 'wb') as dst:
                        shutil.copyfileobj(src, dst)
                    n += 1
    print('Unpacked %d files into %s' % (n, folder))


RANK_SHORT = dict(zip(          # server helper.c rank_name -> who_rank_name (the short ranks of the game's who list)
    ['Private', 'Private First Class', 'Lance Corporal', 'Corporal', 'Sergeant', 'Staff Sergeant', 'Master Sergeant',
     'First Sergeant', 'Sergeant Major', 'Second Lieutenant', 'First Lieutenant', 'Captain', 'Major', 'Lieutenant Colonel',
     'Colonel', 'Brigadier General', 'Major General', 'Lieutenant General', 'General', 'Field Marshal', 'Knight of Astonia',
     'Baron of Astonia', 'Earl of Astonia', 'Warlord of Astonia'],
    ['Pvt', 'PFC', 'LCp', 'Cpl', 'Sgt', 'SSg', 'MSg', '1Sg', 'SgM', '2Lieu', '1Lieu', 'Captn', 'Major', 'LtCol', 'Colnl',
     'BrGen', 'MaGen', 'LtGen', 'Genrl', 'FDMAR', 'KNIGT', 'BARON', 'EARL', 'WARLD']))


def HL(t):
    """a heading line in a Discord ```ansi block: bold blue text, no band (Cody, Nov 14; desktop Discord, phones show it plain).
    Discord now draws ansi backgrounds in standard colours: 40 black, 42 green, 44 blue (Cody picked blue, Nov 14)"""
    return '\x1b[1;34m' + t + '\x1b[0m'


def dcode(text, lang=''):
    """a Discord code block (Cody, Nov 16: everything the bots post is code, except #game-chat)"""
    t = str(text).replace('```', "'''").strip('\n')
    return '```%s\n%s\n```' % (lang, t)


def dhook(server_dir, *names):
    """the first webhook address found in these files of the Server folder (secrets: never in the project or git)"""
    for n in names:
        try:
            for l in open(os.path.join(server_dir, n), encoding='utf-8-sig').read().splitlines():
                l = l.strip()
                if l.startswith(('https://discord.com/api/webhooks/', 'https://discordapp.com/api/webhooks/')):
                    return l
        except OSError:
            pass
    return ''


class DiscordLink:
    """Mercenaries of Asgard v2 <-> Discord (all secrets in the Server folder, never in git). Every post is a code block
    except #game-chat (Cody, Nov 16). The bots post in three channels only (#updates is Cody's own, #commits GitHub's):
    - discord-system-webhook.txt  #announcements: guard shouts, game announcements, players entering / leaving,
                                  [Server] messages and the server going up / down (unless discord-webhook.txt exists)
    - discord-chat-webhook.txt    #game-chat: in-game shouts, posted as the player ("Name: text"), plain text
    - discord-board-webhook.txt   #info (was #status): two messages kept up to date in place: who is online, and the rankings
                                  (top 10 by experience + the best 3 of each class)
    - discord-bot.txt             line 1 the bot's token, line 2 the #game-chat channel id: messages written there are
                                  shown in game ("[Discord] Name: text"; bad words refused by the server)
    The game side is the console: feed <since> (shouts C / system S), dshout <name> <text>, rankings, who."""

    API = 'https://discord.com/api/v10'

    def __init__(self, ctl):
        self.ctl = ctl
        self.dir = os.path.dirname(ctl.control)
        self.state_file = os.path.join(ctl.control, 'discord-state.json')
        try:
            self.state = json.load(open(self.state_file))
        except (OSError, ValueError):
            self.state = {}
        self.feed_next = None         # the editor starts at the newest line: nothing old is posted again
        self.board_t = self.rank_t = self.bot_t = 0
        self.guild = ''               # our Discord server's id, asked once
        self.nicks = {}               # account id -> (server nickname, when to ask again)
        self.last = {}

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def _save(self):
        try:
            json.dump(self.state, open(self.state_file, 'w'))
        except OSError:
            pass

    def _file(self, name):
        try:
            return [l.strip() for l in open(os.path.join(self.dir, name), encoding='utf-8-sig').read().splitlines() if l.strip()]
        except OSError:
            return []

    def _hook(self, name):
        l = self._file(name)
        return l[0] if l and l[0].startswith(('https://discord.com/api/webhooks/', 'https://discordapp.com/api/webhooks/')) else ''

    def _http(self, method, url, body=None, bot=None):
        import urllib.request, urllib.error
        h = {'Content-Type': 'application/json', 'User-Agent': 'DiscordBot (https://github.com, 1.0) MercenariesOfAsgardV2-Editor'}
        if bot:
            h['Authorization'] = 'Bot ' + bot
        for _ in range(3):
            req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
            try:
                r = urllib.request.urlopen(req, timeout=15).read()
                return json.loads(r) if r else {}
            except urllib.error.HTTPError as e:
                if e.code == 429:             # rate limited: wait as asked
                    try:
                        time.sleep(min(30, float(json.loads(e.read()).get('retry_after', 2))))
                    except Exception:
                        time.sleep(2)
                    continue
                return {'_error': e.code}
            except Exception as e:
                return {'_error': str(e)}
        return {'_error': 429}

    def _post(self, hook, text, name=None):
        if not hook or not text:
            return
        b = {'content': text[:1990], 'allowed_mentions': {'parse': []}, 'username': (name or 'Mercenaries of Asgard v2')[:80]}
        self._http('POST', hook, b)

    def _board(self, key, hook, text):
        """one message in #status, edited in place (a new one if it was deleted)"""
        if not hook or self.last.get(key) == text:
            return
        mid = self.state.get(key + '_' + hook[-12:])
        if mid:
            r = self._http('PATCH', hook + '/messages/' + mid, {'content': text, 'allowed_mentions': {'parse': []}})
            if '_error' not in r:
                self.last[key] = text; return
        r = self._http('POST', hook + '?wait=true', {'content': text, 'allowed_mentions': {'parse': []}, 'username': 'Mercenaries of Asgard v2'})
        if r.get('id'):
            self.state[key + '_' + hook[-12:]] = r['id']; self._save(); self.last[key] = text

    # --- the parts
    def _feed(self):
        r = self.ctl.console('feed %d' % (self.feed_next or 0), 3)
        if r is None:
            return
        lines = r.splitlines()
        nxt = next((int(l.split()[1]) for l in lines if l.startswith('next ')), None)
        if nxt is None:
            return
        if self.feed_next is None or nxt < self.feed_next:      # first look, or the server restarted
            first = self.feed_next is None
            self.feed_next = nxt if first else 0
            if first:
                return
            r = self.ctl.console('feed 0', 3) or ''
            lines = r.splitlines(); nxt = next((int(l.split()[1]) for l in lines if l.startswith('next ')), 0)
        chat, system, status = [], [], []
        for l in lines:
            m = re.match(r'(\d+) ([CS]) (.*)$', l)
            if m:                             # [Server] messages (restart warnings...) go to #server-status (Cody)
                (chat if m.group(2) == 'C' else status if m.group(3).startswith('[Server]') else system).append(m.group(3))
        self.feed_next = nxt
        ch_hook, sys_hook = self._hook('discord-chat-webhook.txt'), self._hook('discord-system-webhook.txt')
        for t in chat:
            name, _, text = t.partition(': ')
            self._post(ch_hook, text, name)
        if system:
            self._post(sys_hook, dcode('\n'.join(system)))
        if status:
            self._post(dhook(self.dir, 'discord-webhook.txt', 'discord-system-webhook.txt'),
                       dcode('\n'.join('[Server] ' + t[len('[Server]'):].strip() for t in status)))

    def _status_board(self):
        hook = self._hook('discord-board-webhook.txt')
        if not hook:
            return
        running = server_running()
        who = self.ctl.console('who', 3) if running else None
        if running and who is None:
            return
        bar = HL('-' * 52)              # ansi code block: blue on a dark blue band (like the red of a diff block)
        if not running:
            text = '```ansi\n%s\n%s\n  The server is offline.\n%s\n```' % (HL('Players Online:'), bar, bar)
        else:
            pl = []
            for l in who.splitlines():       # console.c con_who: "  %-20s %-22s %s"
                if len(l) > 24 and l.startswith('  ') and not l.strip().endswith('online.') and '[god]' not in l and '[imp]' not in l:
                    area = l[46:].replace('[god]', '').replace('[imp]', '').strip()
                    pl.append((l[2:22].strip(), l[23:45].strip(), area or 'the world'))
            rows = '\n'.join('  %-5s %-16s %s' % (RANK_SHORT.get(r, r[:5]), n, a[:34]) for n, r, a in pl[:40]) or '  Nobody is online right now.'
            text = '```ansi\n%s\n%s\n%s\n%s\n  %d player%s online.\n```' % (HL('Players Online:'), bar, rows, bar, len(pl), '' if len(pl) == 1 else 's')
        gt = self.ctl.console('gametime', 3) if running else None
        m = re.match(r'\s*(\d+) (\d+) (\d+)', gt or '')
        if m:                                 # like the game's #time (helper.c show_time) and its moon (svr_glob.c)
            t, dd, yr = int(m.group(1)), int(m.group(2)), int(m.group(3))
            day, month = dd % 28 + 1, dd // 28 + 1
            th = lambda n: 'st' if n in (1, 21) else 'nd' if n in (2, 22) else 'rd' if n in (3, 23) else 'th'
            # the moon (svr_glob.c, skill_driver.c, svr_do.c regen): a game day is 86400 ticks = 80 real minutes; the
            # 28-day month has a new moon on day 1 (spells 15% weaker, regeneration halved) and a full moon on day 15
            # (spells 15% stronger, regeneration doubled)
            real = lambda ticks: '%dh %02dm' % (ticks // 18 // 3600, ticks // 18 // 60 % 60)
            d = dd % 28
            until = lambda target: ((target - d) % 28) * 86400 - t
            if d == 0:
                moon = 'Bad Moon tonight! Spells are 15%% weaker and regeneration is halved (%s more).' % real(86400 - t)
            elif d == 14:
                moon = 'Good Moon tonight! Spells are 15%% stronger and regeneration is doubled (%s more).' % real(86400 - t)
            elif d < 14:
                moon = 'The Moon is growing. Good Moon in about %s.' % real(until(14))
            else:
                moon = 'The Moon is dwindling. Bad Moon in about %s.' % real(until(0))
            text += '\n```ansi\nIt\'s %d:%02d on the %d%s of the %d%s month of the year %d.\n  %s\n```' % (
                t // 3600, t // 60 % 60, day, th(day), month, th(month), yr, moon)
        text += '\n-# updated <t:%d:R>' % (int(time.time()) // 60 * 60)
        self._board('status', hook, text)

    def _reorder(self):
        """#status: the rankings first, who's online below (Cody, Nov 14): the old messages go, new ones are posted"""
        hook = self._hook('discord-board-webhook.txt')
        if not hook or self.state.get('order') == 2:
            return
        for k in ('status', 'rankings'):
            mid = self.state.pop(k + '_' + hook[-12:], None)
            if mid:
                self._http('DELETE', hook + '/messages/' + mid)
        self.last = {}
        self.state['order'] = 2; self._save()

    def _rankings(self):
        hook = self._hook('discord-board-webhook.txt')
        r = self.ctl.console('rankings', 5) if hook and server_running() else None
        if not r:
            return
        rows = []
        for l in r.splitlines():
            p = l.split('|')
            if len(p) == 5 and p[0].lstrip('-').isdigit():
                rows.append((int(p[0]), p[1], p[2], p[3]))
        rows.sort(key=lambda x: -x[0])
        sh = lambda x: RANK_SHORT.get(x[2], x[2][:5])
        top = '\n'.join('  %2d. %-5s %-16s %-13s %13s' % (k + 1, sh(x), x[1], x[3], format(x[0], ',')) for k, x in enumerate(rows[:10]))
        text = '```ansi\n' + HL('Top Characters:') + '\n' + (top or '  No characters yet.') + '\n\n' + HL('Best of Each Class:') + '\n'
        for c in ("Seyan'Du", 'Arch-Templar', 'Arch-Harakim', 'Warrior', 'Sorcerer', 'Templar', 'Harakim', 'Mercenary'):
            for k, x in enumerate([x for x in rows if x[3] == c][:3]):
                text += '  %-13s %-5s %-16s %13s\n' % (c if k == 0 else '', sh(x), x[1], format(x[0], ','))
        text += '```\n-# updated <t:%d:R>' % (int(time.time()) // 60 * 60)
        self._board('rankings', hook, text[:1990])

    NICK_KEEP = 300                   # seconds a nickname is remembered before Discord is asked again

    def _nick(self, tok, cid, uid):
        """the name someone goes by on our Discord server ('' = none set). The channel's messages don't carry it."""
        known = self.nicks.get(uid)
        if known and time.time() < known[1]:
            return known[0]
        if not self.guild:
            self.guild = (self._http('GET', '%s/channels/%s' % (self.API, cid), bot=tok) or {}).get('guild_id') or ''
        r = self._http('GET', '%s/guilds/%s/members/%s' % (self.API, self.guild, uid), bot=tok) if self.guild else {'_error': 'no server'}
        if r.get('_error'):
            print('Discord bot: nickname:', r)
            nick, keep = (known[0] if known else ''), 60
        else:
            nick, keep = r.get('nick') or '', self.NICK_KEEP
        self.nicks[uid] = (nick, time.time() + keep)
        return nick

    def _shown_name(self, tok, cid, author):
        """as Discord shows it: the server nickname, else the display name, else the account name (first with usable letters)"""
        nick = self._nick(tok, cid, author['id']) if author.get('id') else ''
        for name in (nick, author.get('global_name'), author.get('username')):
            name = re.sub(r'[^A-Za-z0-9 \'-]', '', name or '').strip()[:30].strip()
            if name:
                return name
        return 'someone'

    def _bot(self):
        cfg = self._file('discord-bot.txt')
        if len(cfg) < 2 or not cfg[1].isdigit():
            return
        tok, cid = cfg[0], cfg[1]
        after = self.state.get('bot_after')
        if not after:                         # first time: start after the newest message
            r = self._http('GET', '%s/channels/%s/messages?limit=1' % (self.API, cid), bot=tok)
            if isinstance(r, list):
                self.state['bot_after'] = r[0]['id'] if r else '0'; self.state.pop('bot_error', None); self._save()
            elif r.get('_error') and self.state.get('bot_error') != str(r['_error']):
                print('Discord bot:', r)      # 401: the token is wrong; 403 / 404: the bot can't see the channel
                self.state['bot_error'] = str(r['_error']); self._save()
            return
        r = self._http('GET', '%s/channels/%s/messages?after=%s&limit=50' % (self.API, cid, after), bot=tok)
        if not isinstance(r, list):
            if r.get('_error'):
                print('Discord bot:', r)
            return
        for m in sorted(r, key=lambda m: int(m['id'])):
            self.state['bot_after'] = m['id']
            a = m.get('author') or {}
            if m.get('webhook_id') or a.get('bot'):
                continue                      # our own posts, other bots
            text = re.sub(r'<a?:(\w+):\d+>', r':\1:', m.get('content') or '')          # custom emoji -> :name:
            text = re.sub(r'<[@#][!&]?\d+>', '', text)                                     # mentions out
            text = ' '.join(text.split())
            text = text.encode('latin-1', 'replace').decode('latin-1')[:200]
            if not text:
                continue
            name = self._shown_name(tok, cid, a)
            if server_running():
                self.ctl.console('dshout %s %s' % (name.replace(' ', '_'), text), 3)
        self._save()

    def _loop(self):
        while True:
            now = time.time()
            for what, every, attr in ((self._reorder, 60, 'order_t'), (self._feed, 3, 'feed_t'), (self._bot, 3, 'bot_t'),
                                      (self._rankings, 600, 'rank_t'), (self._status_board, 60, 'board_t')):
                if now - getattr(self, attr, 0) >= every:
                    setattr(self, attr, now)
                    try:
                        what()
                    except Exception as e:
                        print('Discord:', what.__name__, e)
            time.sleep(1)


class ServerCtl:
    """Runs and talks to the game server.
    - console(): a command over the server's control port (127.0.0.1:5556, console.c)
    - jobs (one at a time, in a thread): start, stop, restart, update code (claude-sync.sh get:
      copies the source Claude changed and rebuilds), update world (claude-sync.sh get-world).
      Stopping warns players first if any are online.
    - requests from Claude: JSON files dropped into <control>/requests/ are carried out and
      answered in <control>/responses/<id>.json; <control>/status.json is kept up to date.
    """

    def __init__(self, server_dir, control_dir, world):
        self.dir, self.control, self.world = server_dir, control_dir, world
        self.job = None            # {'name', 'step', 'log': [...], 'done', 'ok', 'started'}
        self.lock = threading.Lock()
        self.requests = []         # what Claude asked for, newest last
        self.was_running = server_running()
        self.started_at = None
        if control_dir:
            for d in ('requests', 'responses'):
                try:
                    os.makedirs(os.path.join(control_dir, d), exist_ok=True)
                except OSError:
                    pass
        threading.Thread(target=self._watch, daemon=True).start()
        if control_dir:
            DiscordLink(self).start()
        self.bk_info = {}
        self.tls = Tls(server_dir)
        self.stopping = None       # the reason while this editor stops the server (for the Discord post)
        self.dc_up = None          # Discord: last seen state / uptime
        if BACKUP['on']:
            threading.Thread(target=self._backup_loop, daemon=True).start()

    # --- automatic backups of the game data (.dat/*.dat): at 0, 6, 12 and 18 o'clock, while this editor runs.
    # Each one goes to <server>/myv2-backups and to the off-PC folder (--backup-dir, default the D: drive), in three
    # tiers: recent/ (every one, the last 8 = two days), daily/ (the 6 o'clock one, 14 days), weekly/ (Sunday 6 o'clock, 8 weeks).
    BK_HOURS = (0, 6, 12, 18)
    BK_KEEP = {'recent': 8, 'daily': 14, 'weekly': 8}

    def _bk_slot(self, now=None):
        t = time.localtime(now)
        hs = [h for h in self.BK_HOURS if h <= t.tm_hour]
        if hs:
            return time.strftime('%Y%m%d', t) + '-%02d' % hs[-1], hs[-1], t.tm_wday
        y = time.localtime(time.mktime(t) - 86400)
        return time.strftime('%Y%m%d', y) + '-%02d' % self.BK_HOURS[-1], self.BK_HOURS[-1], y.tm_wday

    def _bk_state(self, key=None):
        p = os.path.join(self.dir, 'myv2-backups', 'last-slot.txt')
        if key is None:
            try:
                return open(p).read().strip()
            except OSError:
                return ''
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w').write(key)

    def _backup_loop(self):
        time.sleep(30)
        while True:
            try:
                key, hour, wday = self._bk_slot()
                if key != self._bk_state():
                    self.backup(tiers=['recent'] + (['daily'] if hour == 6 else []) + (['weekly'] if hour == 6 and wday == 6 else []))
                    self._bk_state(key)
            except Exception as e:
                self.bk_info = {'time': time.strftime('%Y-%m-%d %H:%M'), 'ok': False, 'msg': 'backup failed: %s' % e}
            time.sleep(60)

    @staticmethod
    def _bk_write(dat, tmp, to):
        import tarfile
        files = sorted(glob.glob(os.path.join(dat, '*.dat')))
        if not to:
            with tarfile.open(tmp, 'w:gz', compresslevel=6) as tf:
                for f in files:
                    tf.add(f, arcname='.dat/' + os.path.basename(f))
            return
        # straight into age: no unencrypted backup file is ever written
        if not shutil.which('age'):
            raise RuntimeError('the program "age" is missing (sudo apt install age)')
        p = subprocess.Popen(['age', '-r', to, '-o', tmp], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        err = None
        try:
            with tarfile.open(fileobj=p.stdin, mode='w|gz') as tf:
                for f in files:
                    tf.add(f, arcname='.dat/' + os.path.basename(f))
        except Exception as e:
            err = e
            p.kill()                     # a half-written backup must not look finished
        try:
            p.stdin.close()
        except OSError:
            pass
        said = p.stderr.read().decode(errors='replace').strip()
        if p.wait() or err:
            raise RuntimeError('encrypting failed: %s' % (said or err or 'age stopped'))

    def backup(self, tiers=('recent',)):
        dat = self.world.dat
        to = backup_recipient(self.dir)
        name = 'myv2-%s.tar.gz' % time.strftime('%Y%m%d-%H%M') + ('.age' if to else '')
        local = os.path.join(self.dir, 'myv2-backups')
        os.makedirs(os.path.join(local, 'recent'), exist_ok=True)
        tmp = os.path.join(local, name + '.part')
        try:
            self._bk_write(dat, tmp, to)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        size = os.path.getsize(tmp)
        msgs, ok = [], True
        for root, label in ((local, 'here'), (BACKUP['dir'], 'off-PC')):
            try:
                for tr in tiers:
                    d = os.path.join(root, tr)
                    os.makedirs(d, exist_ok=True)
                    shutil.copyfile(tmp, os.path.join(d, name))
                    old = sorted(glob.glob(os.path.join(d, 'myv2-*.tar.gz')) + glob.glob(os.path.join(d, 'myv2-*.tar.gz.age')))
                    for f in old[:-self.BK_KEEP[tr]]:
                        os.remove(f)
                msgs.append('%s ok' % label)
            except OSError as e:
                ok = False
                msgs.append('%s FAILED (%s)' % (label, e))
        os.remove(tmp)
        line = '%s  %s  %.1f MB  %s  %s' % (time.strftime('%Y-%m-%d %H:%M'), name, size / 1e6, '+'.join(tiers), ', '.join(msgs) + ('  encrypted' if to else '  NOT ENCRYPTED'))
        for root in (local, BACKUP['dir']):
            try:
                with open(os.path.join(root, 'backup.log'), 'a') as fh:
                    fh.write(line + '\n')
            except OSError:
                pass
        print('Backup: ' + line)
        self.bk_info = {'time': time.strftime('%Y-%m-%d %H:%M'), 'ok': ok, 'msg': line, 'dir': BACKUP['dir']}
        return ok, line

    # --- Discord: posts to #announcements, as a code block (server up / going down / back after a crash; or to
    # discord-webhook.txt if it exists). The webhook addresses are secrets: they live only in the Server folder, never in git.
    def discord_url(self):
        d = os.path.dirname(self.control) if self.control else ''
        return dhook(d, 'discord-webhook.txt', 'discord-system-webhook.txt') if d else ''

    def discord(self, text, wait=False, lang='', url=None):
        url = url or self.discord_url()
        if not url:
            return 'no webhook for #announcements (put its address in discord-system-webhook.txt in the Server folder)'
        text = dcode(text, lang)
        def post():
            import urllib.request
            try:
                req = urllib.request.Request(url, data=json.dumps({'content': text, 'username': 'Mercenaries of Asgard v2',
                                                                  'allowed_mentions': {'parse': []}}).encode(),
                                             headers={'Content-Type': 'application/json',
                                                      'User-Agent': 'MercenariesOfAsgardV2-Editor (local, 1.0)'})
                urllib.request.urlopen(req, timeout=10).read()
                return ''
            except Exception as e:
                print('Discord post failed:', e)
                return str(e)
        if wait:
            return post()
        threading.Thread(target=post, daemon=True).start()
        return ''

    def _system_note(self, text):
        """a problem for Cody: Discord #system and the editor's own output"""
        print('TLS: ' + text)
        url = dhook(os.path.dirname(self.control), 'discord-system-webhook.txt') if self.control else ''
        if url:
            self.discord('[Server] ' + text, url=url)

    def _discord_watch(self):
        """called every few seconds: posts when the game comes up, goes down, or restarted by itself (a crash)"""
        running = server_running()
        up = None
        if running:
            r = self.console('status', 2)
            if r is None:
                return                        # starting, or busy: decide next time
            m = re.search(r'uptime=(\d+)', r)
            up = int(m.group(1)) if m else 0
        prev = self.dc_up
        self.dc_up = (running, up)
        if prev is None:
            return                            # the editor just started: no post for the state it found
        was, prev_up = prev
        if running and not was:
            self.discord('\x1b[1;32m● Mercenaries of Asgard v2 is online.\x1b[0m Come on in!', lang='ansi')
        elif was and not running:
            why = self.stopping
            self.discord('\x1b[1;31m● The server is offline\x1b[0m' + (' for %s. It will be back soon.' % why if why else '.'), lang='ansi')
        elif running and was and prev_up is not None and up is not None and up + 30 < prev_up:
            self.discord('\x1b[1;33m● The server restarted by itself\x1b[0m (a crash?) and is online again.', lang='ansi')

    # --- the control port
    def console(self, cmd, timeout=5):
        import socket
        try:
            s = socket.create_connection(('127.0.0.1', CONSOLE_PORT), timeout=timeout)
        except OSError:
            return None
        try:
            s.sendall((cmd.replace('\n', ' ') + '\n').encode('latin-1', 'replace'))
            buf = b''
            end = time.time() + timeout
            while not (buf.endswith(b'\n.\n') or buf == b'.\n') and time.time() < end:
                d = s.recv(65536)
                if not d:
                    break
                buf += d
        except OSError:
            return None
        finally:
            s.close()
        t = buf.decode('latin-1')
        return t[:-2] if t.endswith('.\n') else t

    def port_ok(self):
        """is the running server's control port answering (live editing needs it)? checked at most every 10 s"""
        now = time.time()
        if now - getattr(self, '_port_t', 0) > 10:
            self._port_t, self._port = now, self.console('status', 2) is not None
        return self._port

    def status(self):
        running = server_running()
        st = {'running': running, 'online': 0, 'uptime': None, 'port': False, 'players': []}
        if running:
            r = self.console('status', 2)
            if r is not None:
                st['port'] = True
                for kv in r.split():
                    k, _, v = kv.partition('=')
                    if v.lstrip('-').isdigit():
                        st[k] = int(v)
                w = self.console('whotab', 2) or ''
                for line in w.splitlines():
                    f = line.split('\t')
                    if len(f) >= 7:
                        st['players'].append({'name': f[0], 'rank': f[1], 'x': int(f[2]), 'y': int(f[3]), 'where': f[4],
                                              'role': f[5], 'points': int(f[6])})
            else:
                st['online'] = self.world.online()
        with self.lock:
            st['job'] = dict(self.job) if self.job else None
            if st['job']:
                st['job']['log'] = list(self.job['log'][-60:])
            st['requests'] = self.requests[-30:]
        st['backup'] = self.bk_info
        st['tls'] = self.tls.info
        return st

    # --- jobs
    def _log(self, msg):
        with self.lock:
            if self.job:
                self.job['log'].append(time.strftime('%H:%M:%S ') + msg)
                self.job['step'] = msg

    def run_job(self, name, warn=30, reason='a restart', on_done=None):
        with self.lock:
            if self.job and not self.job['done']:
                return 'Busy: %s is still running.' % self.job['name']
            self.job = {'name': name, 'step': 'starting', 'log': [], 'done': False, 'ok': None, 'started': time.strftime('%H:%M:%S')}
        threading.Thread(target=self._job, args=(name, warn, reason, on_done), daemon=True).start()
        return None

    def _job(self, name, warn, reason, on_done):
        ok = False
        try:
            if name == 'start':
                ok = self._start()
            elif name == 'stop':
                ok = self._stop(warn, reason or 'maintenance')
            elif name == 'restart':
                ok = self._stop(warn, reason or 'a restart') and self._start()
            elif name == 'update-code':
                ok = self._stop(warn, reason or 'an update') and self._sync('get') and self._start()
            elif name == 'update-world':
                ok = self._stop(warn, reason or 'a world update') and self._sync('get-world') and self._start()
            elif name == 'rebuild':
                ok = self._run(['make', 'server'], 'make server')
            elif name == 'send':                 # Ubuntu -> Windows: the source, and the world files if the server is stopped
                ok = self._sync('send')
            elif name == 'stop-send':            # stop and send the saved world, then stay stopped (for world edits)
                ok = self._stop(warn, reason or 'maintenance') and self._sync('send')
            elif name == 'get':                  # Windows -> Ubuntu: the source Claude changed, rebuilt (no restart)
                ok = self._sync('get')
            elif name == 'get-world':            # Windows -> Ubuntu: the world files (only while stopped)
                if server_running():
                    self._log('stop the server first'); ok = False
                else:
                    ok = self._sync('get-world')
            else:
                self._log('unknown job ' + name)
        except Exception as e:
            self._log('failed: %s' % e)
        with self.lock:
            self.job['done'], self.job['ok'] = True, ok
        self._log('done' if ok else 'stopped with an error')
        if on_done:
            on_done(ok, list(self.job['log']))

    def _run(self, args, label):
        self._log('running ' + label)
        try:
            p = subprocess.run(args, cwd=self.dir, capture_output=True, text=True, timeout=900)
        except Exception as e:
            self._log('%s failed: %s' % (label, e)); return False
        for line in (p.stdout + p.stderr).splitlines()[-40:]:
            self._log('  ' + line)
        if p.returncode:
            self._log('%s ended with code %d' % (label, p.returncode)); return False
        return True

    def _sync(self, what):
        sc = os.path.join(self.dir, 'claude-sync.sh')
        if not os.path.exists(sc):
            self._log('no claude-sync.sh in ' + self.dir); return False
        return self._run(['bash', sc, what], 'claude-sync.sh ' + what)

    def _start(self):
        if server_running():
            self._log('the server is already running'); return True
        exe = os.path.join(self.dir, 'server')
        if not os.path.exists(exe):
            self._log('no ./server here - build it first'); return False
        self._log('starting ./server loop (its output goes to server.log)')
        log = open(os.path.join(self.dir, 'server.log'), 'a')
        subprocess.Popen([exe, 'loop'], cwd=self.dir, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True)       # keeps running when the editor is closed
        for _ in range(60):
            time.sleep(1)
            if self.console('status', 1) is not None:
                self._log('the server is up'); self.started_at = time.time(); return True
            if not server_running() and _ > 5:
                self._log('the server stopped right away - see the log'); return False
        self._log('the server runs, but its control port does not answer (an old ./server? update the code)')
        return server_running()

    def _stop(self, warn, reason):
        if not server_running():
            self._log('the server is not running'); return True
        st = self.status()
        self.stopping = reason
        self.discord('\x1b[1;33m● The server goes down\x1b[0m for %s%s.' % (reason, ' in %d seconds' % warn if warn and st.get('online') else ''), lang='ansi')
        if warn and st.get('online'):
            self._log('warning %d player(s): going down in %d seconds' % (st['online'], warn))
            self.console('announce The server goes down for %s in %d seconds.' % (reason, warn))
            left = warn
            while left > 0:
                step = 10 if left > 10 else left
                time.sleep(step)
                left -= step
                if left in (30, 10):
                    self.console('announce The server goes down in %d seconds.' % left)
        self._log('shutting down (saves everything)')
        if self.console('shutdown', 3) is None:
            self._log('control port not answering: sending the stop signal instead')
            subprocess.run(['pkill', '-TERM', '-x', 'server'])
        for _ in range(90):
            time.sleep(1)
            if not server_running():
                self._log('the server has stopped'); return True
        self._log('the server did not stop within 90 seconds'); return False

    # --- Claude's requests, and keeping the world view right
    def _watch(self):
        while True:
            try:
                running = server_running()
                if self.was_running and not running and not self.world.dirty:
                    self.world.load()                  # it saved its files when it stopped
                self.was_running = running
                if self.control:
                    self._requests()
                    self._status_file()
                self.tls.check(self._system_note)
                if time.time() - getattr(self, 'dc_t', 0) >= 6:
                    self.dc_t = time.time()
                    self._discord_watch()
                    if running and self.stopping and self.dc_up and self.dc_up[0]:
                        self.stopping = None
            except Exception as e:
                print('control:', e)
            time.sleep(2)

    def _status_file(self):
        st = self.status()
        st['time'] = time.strftime('%Y-%m-%d %H:%M:%S')
        st['editor'] = 'MyV2 Editor'
        p = os.path.join(self.control, 'status.json')
        try:
            with open(p + '.tmp', 'w') as f:
                json.dump(st, f, indent=1)
            os.replace(p + '.tmp', p)
        except OSError:
            pass

    def _answer(self, rid, obj):
        p = os.path.join(self.control, 'responses', rid + '.json')
        try:
            with open(p + '.tmp', 'w') as f:
                json.dump(obj, f, indent=1)
            os.replace(p + '.tmp', p)
        except OSError:
            pass

    def _requests(self):
        d = os.path.join(self.control, 'requests')
        try:
            names = sorted(n for n in os.listdir(d) if n.endswith('.json'))
        except OSError:
            return
        for n in names:
            p = os.path.join(d, n)
            try:
                req = json.load(open(p))
                os.remove(p)
            except (OSError, ValueError):
                try:
                    os.remove(p)
                except OSError:
                    pass
                continue
            rid = re.sub(r'[^\w.-]', '_', str(req.get('id') or n[:-5]))
            act = req.get('action', '')
            entry = {'id': rid, 'time': time.strftime('%H:%M:%S'), 'action': act, 'cmd': req.get('cmd', ''), 'note': req.get('note', ''), 'result': 'working'}
            with self.lock:
                self.requests.append(entry)
            print('Claude asks: %s %s' % (act, req.get('cmd', '')))
            if act == 'console' and str(req.get('cmd', '')).split()[:1] == ['authreset']:
                entry['result'] = 'refused'          # its answer holds a login key: never into a file
                self._answer(rid, {'ok': False, 'error': 'Logins are reset on the Players page.'})
            elif act == 'status':
                entry['result'] = 'done'
                self._answer(rid, {'ok': True, 'status': self.status()})
            elif act == 'console':
                r = self.console(req.get('cmd', ''))
                entry['result'] = 'done' if r is not None else 'server not reachable'
                self._answer(rid, {'ok': r is not None, 'output': r})
            elif act == 'log':
                entry['result'] = 'done'
                self._answer(rid, {'ok': True, 'log': self.log_tail(int(req.get('lines', 200)))})
            elif act == 'discord':              # post to Discord #announcements, as a code block
                err = self.discord(str(req.get('msg', ''))[:1900], wait=True)
                entry['result'] = 'done' if not err else 'failed'
                self._answer(rid, {'ok': not err, 'error': err})
            elif act == 'backup':               # a backup now (into recent/ only)
                try:
                    ok, line = self.backup()
                    entry['result'] = 'done' if ok else 'failed'
                    self._answer(rid, {'ok': ok, 'msg': line})
                except Exception as e:
                    entry['result'] = 'failed'
                    self._answer(rid, {'ok': False, 'error': str(e)})
            elif act == 'reload-editor':         # start this editor again (after it was updated)
                entry['result'] = 'done'
                self._answer(rid, {'ok': True, 'note': 'the editor restarts now'})
                threading.Thread(target=self._reexec, daemon=True).start()
            elif act in ('start', 'stop', 'restart', 'update-code', 'update-world', 'rebuild', 'send', 'stop-send', 'get', 'get-world'):
                def done(ok, log, entry=entry, rid=rid):
                    entry['result'] = 'done' if ok else 'failed'
                    self._answer(rid, {'ok': ok, 'log': log})
                err = self.run_job(act, int(req.get('warn', 30)), req.get('reason', ''), done)
                if err:
                    entry['result'] = err
                    self._answer(rid, {'ok': False, 'error': err})
            else:
                entry['result'] = 'unknown action'
                self._answer(rid, {'ok': False, 'error': 'unknown action ' + act})

    def _reexec(self):
        time.sleep(1.5)
        if self.world.dirty:
            print('Not restarting the editor: there are unsaved map changes.')
            return
        print('Restarting the editor (requested by Claude) ...')
        os.execv(sys.executable, [sys.executable] + sys.argv)

    def log_tail(self, n=200):
        p = os.path.join(self.dir, 'server.log')
        try:
            with open(p, 'rb') as f:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - 256 * 1024))
                lines = f.read().decode('latin-1').splitlines()
            return lines[-n:]
        except OSError:
            return []


# ---------------------------------------------------------------- sprites
class Sprites:
    def __init__(self, client):
        self.client = client
        self.gfx = {}
        for d in ('GFX', 'gfx'):
            for f in glob.glob(os.path.join(client, d, '*')):
                n, e = os.path.splitext(os.path.basename(f))
                if n.isdigit():
                    self.gfx.setdefault(int(n), {})[e.lower()] = f
        try:
            pi = open(os.path.join(client, 'pnglib.idx'), 'rb').read()
            self.pidx = struct.unpack('<%di' % (len(pi) // 4), pi)
            self.pdat = open(os.path.join(client, 'pnglib.dat'), 'rb').read()
        except OSError:
            self.pidx, self.pdat = (), b''
        try:
            self.gidx = open(os.path.join(client, 'gx00.idx'), 'rb').read()
            f = open(os.path.join(client, 'gx00.dat'), 'rb')
            self.gdat = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError):
            self.gidx, self.gdat = b'', None
        self.cache = {}
        self.lock = threading.Lock()

    @staticmethod
    def png(w, h, rgba):
        raw = b''.join(b'\0' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
        def chunk(t, d):
            c = t + d
            return struct.pack('>I', len(d)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)
        return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + \
            chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')

    def get(self, nr):
        """(content type, bytes) or None; the client looks in the same order"""
        with self.lock:
            if nr in self.cache:
                return self.cache[nr]
        r = None
        d = self.gfx.get(nr, {})
        if '.png' in d:
            r = ('image/png', open(d['.png'], 'rb').read())
        elif nr < len(self.pidx) and self.pidx[nr]:
            st = self.pidx[nr]
            end = min([v for v in self.pidx if v > st] or [len(self.pdat)])
            r = ('image/png', self.pdat[st:end])
        elif '.bmp' in d:
            r = ('image/bmp', open(d['.bmp'], 'rb').read())
        elif self.gdat is not None and nr * 12 + 12 <= len(self.gidx):
            xs, ys, off = struct.unpack_from('<3i', self.gidx, nr * 12)
            if 0 < xs <= 2048 and 0 < ys <= 2048:
                px = struct.unpack_from('<%dH' % (xs * ys), self.gdat, off)
                out = bytearray(xs * ys * 4)
                for k, v in enumerate(px):
                    if v != 0xF81F:
                        out[k * 4] = ((v >> 11) & 31) * 255 // 31
                        out[k * 4 + 1] = ((v >> 5) & 63) * 255 // 63
                        out[k * 4 + 2] = (v & 31) * 255 // 31
                        out[k * 4 + 3] = 255
                r = ('image/png', self.png(xs, ys, bytes(out)))
        with self.lock:
            self.cache[nr] = r
        return r


# ---------------------------------------------------------------- web server
def make_handler(world, sprites, page, minimap, ctl):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, ctype, body, cache=False):
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'max-age=60' if cache else 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def js(self, obj):
            self.send(200, 'application/json', json.dumps(obj).encode())

        def own(self):
            """only pages of this editor, in a browser on this PC: another web site (or a name that points here) could
            otherwise send commands, or read a new login key"""
            ok = ('localhost', '127.0.0.1', '[::1]')
            host = (self.headers.get('Host') or '').rsplit(':', 1)[0]
            org = self.headers.get('Origin')
            if host in ok and (not org or urlparse(org).netloc == self.headers.get('Host')):
                return True
            self.send(403, 'text/plain', b'The editor only answers its own page on this PC.')
            return False

        def do_GET(self):
            if not self.own():
                return
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == '/':
                return self.send(200, 'text/html; charset=utf-8', page)
            if u.path.startswith('/sprite/'):
                try:
                    r = sprites.get(int(u.path[8:]))
                except ValueError:
                    r = None
                return self.send(200, r[0], r[1], True) if r else self.send(404, 'text/plain', b'no sprite')
            if u.path in ('/icon.ico', '/favicon.ico'):   # the game's own icon, from the client folder
                for n in ('res_icon_1.ico', 'TLB.ICO', 'tlb.ico'):
                    f = os.path.join(sprites.client, n)
                    if os.path.exists(f):
                        return self.send(200, 'image/x-icon', open(f, 'rb').read(), True)
                return self.send(404, 'text/plain', b'none')
            if u.path == '/minimap.png':
                if minimap and os.path.exists(minimap):
                    return self.send(200, 'image/png', open(minimap, 'rb').read(), True)
                return self.send(404, 'text/plain', b'none')
            if u.path == '/api/info':
                running = server_running()
                if running:
                    world.refresh_live()
                return self.js({'running': running, 'live': bool(running and ctl and ctl.port_ok()), 'online': world.online(), 'gen': world.gen, 'dirty': world.dirty,
                                'undo': len(world.undo), 'redo': len(world.redo), 'areas': world.areas, 'zonesrc': world.zone_src,
                                'minimap': bool(minimap and os.path.exists(minimap)), 'dat': os.path.abspath(world.dat),
                                'backups': len(world.backups())})
            if u.path == '/api/srv/status':
                return self.js(ctl.status())
            if u.path == '/api/srv/log':
                return self.js({'log': ctl.log_tail(int(q.get('n', 300)))})
            if u.path == '/api/search':
                return self.js(world.search(q.get('q', '')))
            if u.path == '/api/chars':
                return self.js(world.chars())
            if u.path == '/api/npcs':
                return self.js(world.npc_templates())
            if u.path == '/api/npcworld':
                return self.js(world.npc_world())
            if u.path == '/api/players':
                return self.js(world.players())
            if u.path == '/api/pchar':
                return self.js(world.pchar(int(q['c'])) or {'error': 'no such player'})
            if u.path == '/api/phist':
                return self.js(world.phistory(int(q['c'])))
            if u.path == '/api/areas':
                return self.js(BUILTIN_AREAS if q.get('defaults') else world.area_presets())
            if u.path == '/api/rugs':
                return self.js(world.rugs())
            if u.path == '/api/chest':
                qs, npcs = world.talk_load()
                return self.js({'chest': qs['chests'].get('%d,%d' % (int(q['x']), int(q['y'])))})
            if u.path == '/api/talk':
                qs, npcs = world.talk_load()
                return self.js({'quests': {str(k): v for k, v in qs['names'].items()}, 'steps': {str(k): v for k, v in qs['steps'].items()},
                                'entries': npcs.get('@' + q['at'] if 'at' in q else int(q.get('t', 0)), []),
                                'givers': {str(t): len(v) for t, v in npcs.items() if v}})
            if u.path == '/api/ctemp':
                return self.js(world.ctemp(int(q['t'])) or {'error': 'no such NPC template'})
            if u.path == '/api/quests':
                return self.js(world.quests_view())
            if u.path == '/api/merchants':
                return self.js(world.merchants())
            if u.path == '/api/waypoints':
                r = world.waypoints_read()
                for w in r['list']:
                    w['haspic'] = '.png' in sprites.gfx.get(18400 + w['nr'], {})
                return self.js(r)
            if u.path == '/api/deletedchars':          # backups of deleted characters (the game lists them: chardeleted)
                if not (ctl and server_running()):
                    return self.js({'error': 'The game is not running.', 'files': []})
                r = ctl.console('chardeleted', 5) or ''
                return self.js({'files': sorted([l.strip() for l in r.splitlines() if l.strip().endswith('.chr')], key=lambda f: f.rsplit('-', 2)[-2:], reverse=True)})
            if u.path == '/api/classcaps':
                return self.js(world.class_caps())
            if u.path == '/api/zonenpcs':
                return self.js(world.zone_npcs(q.get('zone', '')))
            if u.path == '/api/recipes':
                return self.js({'recipes': world.recipes()})
            if u.path == '/api/itemlist':
                return self.js(world.itemlist())
            if u.path == '/api/itemp':
                return self.js(world.itemp(int(q['t'])) or {'error': 'no such item template'})
            if u.path == '/api/history':
                return self.js({'history': world.history[-300:], 'backups': world.backups()})
            if u.path == '/api/region':
                return self.js(world.region(int(q['x0']), int(q['y0']), int(q['x1']), int(q['y1'])))
            if u.path == '/api/tile':
                return self.js(world.tile_info(int(q['x']), int(q['y'])))
            if u.path == '/api/palette':
                return self.js(world.palette())
            self.send(404, 'text/plain', b'not found')

        def do_POST(self):
            if not self.own():
                return
            u = urlparse(self.path)
            n = int(self.headers.get('Content-Length') or 0)
            body = json.loads(self.rfile.read(n) or b'{}')
            if u.path == '/api/srv/cmd':
                r = ctl.console(str(body.get('cmd', '')))
                return self.js({'output': r} if r is not None else {'error': 'The server does not answer on its control port (is it running, with the new code?).'})
            if u.path == '/api/srv/action':
                err = ctl.run_job(str(body.get('action', '')), int(body.get('warn', 30)), str(body.get('reason', '')))
                return self.js({'error': err} if err else {'ok': True})
            if u.path in ('/api/edit', '/api/undo', '/api/redo') and server_running():
                if u.path == '/api/edit':      # live: the changes go straight into the running game
                    changed, msgs = world.apply_live(body.get('ops', []), body.get('label', ''), ctl)
                    return self.js({'changed': changed, 'msgs': msgs, 'dirty': world.dirty, 'undo': len(world.undo),
                                    'redo': len(world.redo), 'made': world.made, 'live': True})
                n0 = len(world.undo) + len(world.redo)
                tiles, note = world.undo_live(u.path[5:], ctl)
                ok = note == '' or bool(tiles)
                return self.js({'tiles': tiles, 'done': ok, 'error': None if ok else note, 'note': note if ok else '',
                                'dirty': world.dirty, 'undo': len(world.undo), 'redo': len(world.redo)})
            if u.path in ('/api/save', '/api/relight', '/api/restore') and server_running():
                return self.js({'error': 'The game server is running: live edits are already in the game, there is nothing to save.'})
            if u.path == '/api/rugs':
                if body.get('learn'):
                    return self.js(world.rug_learn(*[int(v) for v in body['learn'][:4]]))
                if body.get('save') and not str(body['save'].get('name', '')).strip():
                    return self.js({'error': 'Give the rug a name.'})
                return self.js({'rugs': world.rug_save(body.get('save'), body.get('delete'), body.get('rename'))})
            if u.path == '/api/clears':
                return self.js({'msg': world.clears_save(body.get('clears') or [], ctl)})
            if u.path == '/api/waypoints':
                err, later = world.waypoints_save(body.get('list') or [], ctl)
                if err:
                    return self.js({'error': err})
                r = world.waypoints_read()
                for w in r['list']:
                    w['haspic'] = '.png' in sprites.gfx.get(18400 + w['nr'], {})
                r['msg'] = 'Waypoints saved: %d. %s' % (len(r['list']),
                    'The game reads them at its next start (the running server is older).' if later else
                    'The game has made the circles.' if server_running() else 'The game makes the circles when the server starts.')
                if server_running() and not later:
                    world.refresh_live()
                return self.js(r)
            if u.path == '/api/wppic':                  # the travel window's picture of a waypoint: a 64x32 PNG into the client's GFX folder
                import base64
                nr = int(body.get('nr', 0))
                if not 1 <= nr <= 255:
                    return self.js({'error': 'Save the waypoint first.'})
                try:
                    png = base64.b64decode(str(body.get('png', '')).split(',', 1)[-1])
                except Exception:
                    png = b''
                if png[:8] != b'\x89PNG\r\n\x1a\n' or len(png) > 200000 or struct.unpack('>II', png[16:24]) != (64, 32):
                    return self.js({'error': 'That is not a 64 x 32 picture.'})
                d = os.path.join(sprites.client, 'GFX')
                if not os.path.isdir(d):
                    d = os.path.join(sprites.client, 'gfx')
                if not os.path.isdir(d):
                    return self.js({'error': 'The client folder has no GFX folder.'})
                f = os.path.join(d, '%05d.png' % (18400 + nr))
                with open(f, 'wb') as fh:
                    fh.write(png)
                sprites.gfx.setdefault(18400 + nr, {})['.png'] = f
                with sprites.lock:
                    sprites.cache.pop(18400 + nr, None)
                return self.js({'msg': 'Picture saved as GFX\\%05d.png. Players get it with the next client update.' % (18400 + nr), 'sprite': 18400 + nr})
            if u.path == '/api/killquests':
                return self.js({'msg': world.kills_save(body.get('kills') or [], ctl)})
            if u.path == '/api/kqgiver':
                return self.js(world.kq_giver(int(body.get('t', 0))))
            if u.path == '/api/merchants':
                return self.js(world.merchants_save(body, ctl))
            if u.path == '/api/recipes':
                return self.js(world.recipes_save(body, ctl))
            if u.path == '/api/playeraction':          # reset to a brand new character / delete (with a backup) / restore: done by the game
                if not (ctl and server_running()):
                    return self.js({'error': 'Start the game first: resetting, deleting and restoring characters is done by the running game.'})
                act = str(body.get('act', ''))
                if act in ('login', 'nopass'):       # a new .moa (the old one stops working, no password) / only the password goes
                    c, nm = int(body.get('c', 0)), str(body.get('name', ''))
                    if not re.fullmatch(r'[A-Za-z]+', nm):
                        return self.js({'error': 'Bad name.'})
                    r = (ctl.console('auth%s %d %s' % ('reset' if act == 'login' else 'nopass', c, nm), 10) or '').strip()
                    world.refresh_live()
                    if act == 'nopass':
                        return self.js({'msg': nm + ' has no password any more. The .moa file works as before.'} if 'password removed' in r else {'error': r.split('\n')[0] or 'The game did not answer.'})
                    m = re.search(r'AUTH (\d+) ([0-9a-f]{64})', r)
                    if not m or int(m.group(1)) != c:
                        return self.js({'error': 'The game did not make a new login.'})
                    import base64
                    return self.js({'msg': 'New login for %s.' % nm, 'moa': base64.b64encode(world.moa(c, bytes.fromhex(m.group(2)))).decode()})
                if act == 'restore':
                    f = str(body.get('file', ''))
                    if not re.fullmatch(r'[A-Za-z0-9_]+-\d{8}-\d{6}\.chr', f):
                        return self.js({'error': 'Bad backup name.'})
                    cmd = 'charrestore ' + f
                elif act in ('reset', 'delete'):
                    c, nm = int(body.get('c', 0)), str(body.get('name', ''))
                    if not re.fullmatch(r'[A-Za-z]+', nm):
                        return self.js({'error': 'Bad name.'})
                    cmd = 'char%s %d %s' % (act, c, nm)
                else:
                    return self.js({'error': 'What should happen?'})
                r = (ctl.console(cmd, 10) or '').strip()
                world.refresh_live()
                ok = any(w in r for w in ('is a new', 'deleted (backup', 'is back'))
                return self.js({'msg': r} if ok else {'error': r or 'The game did not answer.'})
            if u.path == '/api/questorder':
                return self.js({'msg': world.quests_order_save(body.get('order') or {}, body.get('rewards'), ctl, body.get('alias'), body.get('only') == 'alias', body.get('corder'), body.get('crank'))})
            if u.path == '/api/minimap':          # redraw the minimap picture from the map as the editor has it now (Nov 17, Cody)
                tool = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(minimap or '.'))), 'tools', 'world', 'worldmap.py')
                if not minimap or not os.path.exists(tool):
                    return self.js({'error': 'The minimap tool (tools/world/worldmap.py) was not found.'})
                import tempfile
                with world.lock, tempfile.TemporaryDirectory() as td:
                    os.makedirs(os.path.join(td, '.dat'))
                    open(os.path.join(td, '.dat', 'map.dat'), 'wb').write(bytes(world.map))
                    open(os.path.join(td, '.dat', 'item.dat'), 'wb').write(bytes(world.item))
                    r = subprocess.run([sys.executable, tool, world.client if hasattr(world, 'client') else sprites.client, td, minimap + '.tmp'], capture_output=True, text=True, timeout=120)
                    if r.returncode or not os.path.exists(minimap + '.tmp'):
                        return self.js({'error': 'The minimap could not be drawn: ' + (r.stderr or r.stdout)[-300:]})
                    os.replace(minimap + '.tmp', minimap)
                return self.js({'msg': 'Minimap redrawn.'})
            if u.path == '/api/zones':
                err = world.zones_save(body.get('zones') or [], ctl)
                if err and err != 'later':
                    return self.js({'error': err})
                n = len({a[4] for a in world.areas})
                return self.js({'areas': world.areas, 'msg': 'Zones saved: %d zones in %d boxes. %s' % (n, len(world.areas),
                                'The game uses them now.' if server_running() and not err else
                                'The game reads them at its next start (the running server is older).' if err else
                                'The game uses them when the server starts.')})
            if u.path == '/api/areas':
                if body.get('learn'):
                    return self.js(world.area_learn(*body['learn'][:4], name=body.get('name', '')))
                if body.get('save') or body.get('delete'):
                    if body.get('save') and not str(body['save'].get('name', '')).strip():
                        return self.js({'error': 'Give the area brush a name.'})
                    world.area_save(body.get('save'), body.get('delete'))
                    return self.js({'msg': 'saved', 'areas': world.area_presets()})
                return self.js({'error': 'nothing to do'})
            if u.path == '/api/copy':
                return self.js(world.copy_area(int(body['x0']), int(body['y0']), int(body['x1']), int(body['y1'])))
            if u.path == '/api/chest':
                qs, npcs = world.talk_load()
                key = '%d,%d' % (int(body['x']), int(body['y']))
                if body.get('chest'):
                    qs['chests'][key] = body['chest']
                else:
                    qs['chests'].pop(key, None)
                return self.js({'msg': world.talk_save(qs, npcs, ctl)})
            if u.path == '/api/talk':
                qs, npcs = world.talk_load()
                if 'quests' in body:
                    qs['names'] = {int(k): str(v)[:60] for k, v in body['quests'].items() if 1 <= int(k) <= 255 and str(v).strip()}
                if 'steps' in body:
                    qs['steps'] = {int(k): [[int(a), str(b)[:300]] for a, b in v] for k, v in body['steps'].items() if 1 <= int(k) <= 255}
                if 'at' in body:
                    npcs['@%d,%d' % tuple(int(v) for v in body['at'])] = body.get('entries') or []
                elif 't' in body:
                    npcs[int(body['t'])] = body.get('entries') or []
                return self.js({'msg': world.talk_save(qs, npcs, ctl)})
            if u.path == '/api/edit':
                changed, msgs = world.apply(body.get('ops', []), body.get('label', ''))
                for a, b in world.talk_copies:
                    world.talk_copy(a, b, ctl)
                return self.js({'changed': changed, 'msgs': msgs, 'dirty': world.dirty, 'undo': len(world.undo), 'redo': len(world.redo),
                                'made': world.made})
            if u.path in ('/api/undo', '/api/redo'):
                n0 = len(world.undo if u.path == '/api/undo' else world.redo)
                tiles = world.undo_redo(u.path[5:])
                return self.js({'tiles': tiles, 'done': n0 > 0, 'dirty': world.dirty, 'undo': len(world.undo), 'redo': len(world.redo)})
            if u.path == '/api/save':
                return self.js({'msg': world.save(), 'dirty': world.dirty})
            if u.path == '/api/restore':
                if world.dirty:
                    return self.js({'error': 'There are unsaved changes: save or discard them first.'})
                return self.js({'msg': world.restore_last()})
            if u.path == '/api/reload':
                world.load()
                return self.js({'msg': 'Reloaded from disk.'})
            if u.path == '/api/relight':
                if world.dirty:
                    return self.js({'error': 'Save first.'})
                exe = os.path.join(world.server_dir, 'server')
                if not os.path.exists(exe):
                    return self.js({'error': 'No ./server here to recompute the lights.'})
                try:
                    subprocess.run([exe, 'light'], cwd=world.server_dir, capture_output=True, timeout=600)
                except subprocess.TimeoutExpired:
                    return self.js({'error': 'Relight took too long.'})
                world.load()
                return self.js({'msg': 'Lights recomputed (./server light) and the map reloaded.'})
            self.send(404, 'text/plain', b'not found')
    return H


def main():
    ap = argparse.ArgumentParser(description='MyV2 Editor: the Astonia v2 map editor (browser)')
    ap.add_argument('--dat', default='.dat', help='folder with map.dat etc. (default .dat)')
    ap.add_argument('--client', default='/mnt/c/Users/Cody/Desktop/MyV2/Client', help='the game client folder (sprites)')
    ap.add_argument('--area', default='area.c', help="the server's area.c (zone names)")
    ap.add_argument('--minimap', default=None, help='world minimap picture (default: the project docs one)')
    ap.add_argument('--port', type=int, default=8080)
    ap.add_argument('--start-server', action='store_true', help='start the game server too if it is not running (myv2-start.sh, Windows start-up)')
    ap.add_argument('--backup-dir', default='/mnt/d/MyV2 Backups', help='off-PC copy of the automatic backups (every 6 hours); "" = no automatic backups')
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--control', default='/mnt/c/Users/Cody/Desktop/MyV2/Server/control',
                    help='folder where Claude leaves requests (status, console commands, restarts, updates); "" = off')
    ap.add_argument('--new-backup-key', action='store_true', help='set up encrypted backups (shows the private key once), then stop')
    ap.add_argument('--open-backup', nargs=2, metavar=('BACKUP', 'FOLDER'), help='unpack a backup into a new folder, then stop')
    a = ap.parse_args()
    if a.new_backup_key:
        return new_backup_key(os.path.dirname(os.path.abspath(a.dat)))
    if a.open_backup:
        return open_backup(*a.open_backup)
    if a.minimap is None:
        a.minimap = os.path.join(a.client, 'Claude outputs', 'My-Modern-V2-Project', 'docs', 'world_minimap.png')
    if not os.path.exists(os.path.join(a.dat, 'map.dat')):
        sys.exit('No %s/map.dat - run this in the server folder, or give --dat.' % a.dat)
    print('Loading the world from %s ...' % os.path.abspath(a.dat))
    world = World(a.dat, os.path.dirname(os.path.abspath(a.dat)), a.area)
    sprites = Sprites(a.client)
    if not sprites.gfx and not sprites.pidx and sprites.gdat is None:
        print('Warning: no sprites found in %s (give --client)' % a.client)
    page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mapedit.html'), 'rb').read() \
        if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mapedit.html')) else PAGE.encode()
    BACKUP['on'], BACKUP['dir'] = bool(a.backup_dir), a.backup_dir
    ctl = ServerCtl(world.server_dir, a.control if a.control and os.path.isdir(os.path.dirname(a.control)) else None, world)
    if a.start_server and not server_running():
        print('Starting the game server ...')
        ctl.run_job('start')
    handler = make_handler(world, sprites, page, a.minimap, ctl)
    httpd = None
    for port in [a.port] + [p for p in range(8090, 8100) if p != a.port]:
        try:
            httpd = ThreadingHTTPServer((a.host, port), handler)
            break
        except OSError as e:          # in use, or reserved by Windows (WSL mirrored networking reserves 8080 on some PCs)
            print('Port %d is not available (%s), trying another.' % (port, e.strerror or e))
    if httpd is None:
        sys.exit('No free port for the editor between 8090 and 8099: start it with --port <number>.')
    a.port = port
    print('MyV2 Editor: open http://localhost:%d in your browser.%s Ctrl+C to quit.' %
          (a.port, ' (The game server is running: view only.)' if server_running() else ''))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        if world.dirty:
            print('\nQuit with unsaved changes - they were not written.')
        print('Bye.')


PAGE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MyV2 Editor</title>
<link rel="icon" href="/icon.ico">
<style>
:root {
  --bg: #121316; --rail: #17181c; --panel: #1b1c20; --panel2: #232429; --panel3: #2b2d33; --line: #2f3137; --text: #e7e4dc;
  --dim: #8f8c84; --dim2: #6c6a64; --gold: #d6a443; --gold2: #f0c463; --goldbg: #3a2f17; --ok: #6cc070; --okbg: #1d2e1f; --bad: #e0675a; --badbg: #3a1f1c;
}
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text); font: 13px/1.4 system-ui, "Segoe UI", sans-serif; overflow: hidden; }
button, input, select { font: inherit; color: var(--text); }
button { cursor: pointer; background: none; border: 0; }
input[type=text], input[type=number], select { background: var(--panel2); border: 1px solid var(--line); border-radius: 6px; padding: 5px 9px; outline: none; }
input[type=text]:focus, input[type=number]:focus { border-color: var(--gold); }
input[type=checkbox] { accent-color: var(--gold); width: 15px; height: 15px; margin: 0; }
kbd { background: var(--panel3); border: 1px solid var(--line); border-radius: 3px; padding: 0 4px; font: 11px ui-monospace, Consolas, monospace; color: var(--text); }
.mono { font-family: ui-monospace, Consolas, monospace; }
svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; display: block; }

/* layout */
#app { --lw: 280px; display: grid; grid-template-columns: 64px var(--lw) 1fr 280px; grid-template-rows: 52px 1fr; height: 100%; }
#app.noright { grid-template-columns: 64px var(--lw) 1fr 0; }
header { grid-column: 1 / -1; display: flex; align-items: center; gap: 14px; padding: 0 14px; border-bottom: 1px solid var(--line); background: var(--rail); }
.logo { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 15px; min-width: 316px; }
.logo img { width: 32px; height: 32px; border-radius: 6px; image-rendering: pixelated; box-shadow: 0 0 0 1px #3b3d44; }
.logo .ed { color: var(--gold); }
#search { position: relative; flex: 1; max-width: 560px; margin: 0 auto; }
#search input { width: 100%; padding: 8px 12px 8px 34px; border-radius: 8px; background: var(--panel); }
#search > svg { position: absolute; left: 11px; top: 9px; width: 16px; height: 16px; color: var(--dim); }
#search .hint { position: absolute; right: 9px; top: 7px; }
#results { position: absolute; left: 0; right: 0; top: 40px; background: var(--panel); border: 1px solid var(--line); border-radius: 8px; max-height: 420px; overflow-y: auto; display: none; z-index: 20; box-shadow: 0 12px 30px rgba(0,0,0,.5); }
#results .r { display: flex; gap: 10px; align-items: center; padding: 6px 10px; cursor: pointer; }
#results .r:hover, #results .r.act { background: var(--panel3); }
#results .r canvas { width: 30px; height: 30px; flex: none; }
#results .ty { font-size: 10px; text-transform: uppercase; letter-spacing: .06em; color: var(--dim2); width: 46px; flex: none; }
#results .sub { color: var(--dim); font-size: 11px; margin-left: auto; }
#pill { margin-left: 10px; padding: 4px 12px; border-radius: 99px; font-size: 12px; white-space: nowrap; }
#pill.up { background: var(--okbg); color: var(--ok); border: 1px solid #2c4a2f; }
#hsave { margin-left: auto; display: flex; align-items: center; gap: 6px; }
#hsave #dirty { margin: 0 4px 0 0; font-size: 12px; white-space: nowrap; max-width: 300px; overflow: hidden; text-overflow: ellipsis; }
#hsave .btn { padding: 5px 12px; font-size: 12px; }
#hsave #undosave, #hsave #relight { color: var(--dim); font-size: 12px; padding: 5px 8px; white-space: nowrap; }
#hsave #undosave:hover:not(:disabled), #hsave #relight:hover { color: var(--text); }
#hsave #undosave:disabled { opacity: .4; }
#showdock { position: absolute; right: 26px; top: 62px; z-index: 3; width: 300px; max-height: calc(100% - 320px); display: flex; flex-direction: column;
  background: rgba(23,24,28,.95); border: 1px solid #8a7140; border-radius: 8px; box-shadow: 0 6px 20px rgba(0,0,0,.5); }
#view.hasban #showdock { top: 96px; }
#showdock.shut { display: none; }
#showdock .ttl { padding: 9px 12px 0; color: #cfc3a6; font-size: 11px; letter-spacing: .08em; text-transform: uppercase; }
#sdbody { overflow-y: auto; padding: 0 12px 10px; min-height: 0; }
#sdbody .sect { padding: 10px 0 4px; }
#pill.down { background: var(--goldbg); color: var(--gold2); border: 1px solid #574420; }

nav { background: linear-gradient(180deg, #1f1b15 0%, #15130f 100%); border-right: 1px solid #3a3022; display: flex; flex-direction: column; align-items: center; padding: 10px 0; gap: 8px; }
nav button { position: relative; width: 56px; color: #a8987a; display: flex; flex-direction: column; align-items: center; gap: 4px; font-size: 10.5px; letter-spacing: .02em; }
nav button .ico { width: 42px; height: 42px; border-radius: 3px; display: grid; place-items: center;
  background: radial-gradient(circle at 50% 35%, #3a3226 0%, #221d16 75%); border: 1px solid #4d4130;
  box-shadow: inset 0 0 0 1px rgba(0,0,0,.55), inset 0 2px 3px rgba(255,230,170,.06); }
nav button svg { width: 22px; height: 22px; stroke-width: 1.6; }
nav button:hover { color: #eadcb9; }
nav button:hover .ico { border-color: #8a7140; color: #fff3d6; }
nav button.on { color: #f0c463; }
nav button.on .ico { color: #ffe39a; border-color: #d6a443; background: radial-gradient(circle at 50% 35%, #5a4520 0%, #2a2014 80%);
  box-shadow: 0 0 10px rgba(214,164,67,.35), inset 0 0 0 1px rgba(0,0,0,.4); }
nav button.on::after { content: ''; position: absolute; right: -4px; top: 13px; width: 3px; height: 18px; border-radius: 2px; background: #d6a443; }
nav .grow { flex: 1; }

#left { background: var(--panel); border-right: 1px solid var(--line); display: flex; flex-direction: column; min-height: 0; }
.tabs { display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px; padding: 10px 10px 10px; border-bottom: 1px solid #3a3022; }
.tabs button { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 2px 4px; border-radius: 3px; color: #a8987a; font-size: 11px;
  background: linear-gradient(180deg, #29231a, #1c1913); border: 1px solid #40362a; }
.tabs button svg { width: 18px; height: 18px; stroke-width: 1.6; }
.tabs button:hover { color: #fff3d6; border-color: #8a7140; }
.tabs button.on { color: #ffe39a; border-color: #d6a443; background: linear-gradient(180deg, #4a3a1c, #2a2014); box-shadow: 0 0 8px rgba(214,164,67,.25); }
.seg { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 4px; margin: 2px 0 10px; }
.seg button { padding: 6px 4px; border-radius: 3px; color: #a8987a; background: linear-gradient(180deg, #29231a, #1c1913); border: 1px solid #40362a; font-size: 12px; }
.seg button:hover { color: #fff3d6; border-color: #8a7140; }
.seg button.on { color: #ffe39a; border-color: #d6a443; background: linear-gradient(180deg, #4a3a1c, #2a2014); }
.newnpc { background: var(--panel2); border: 1px solid #40362a; border-radius: 4px; padding: 10px; margin-bottom: 12px; display: flex; flex-direction: column; gap: 6px; }
.newnpc .lb { color: var(--dim); font-size: 12px; }
.newnpc .hint { color: var(--dim2); font-size: 11.5px; }
.newnpc input[type=text] { width: 100%; }
.newnpc .seg { margin: 0; }
.newnpc .looks { display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; max-height: 210px; overflow-y: auto; }
.newnpc .look { border: 1px solid #40362a; border-radius: 3px; display: grid; place-items: center; cursor: pointer; background: #1c1913; }
.newnpc .look:hover { border-color: #8a7140; }
.newnpc .look.on { border-color: #d6a443; box-shadow: 0 0 6px rgba(214,164,67,.35); }
#palwrap .row button.sm { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 1px 7px; font-size: 11px; }
#palwrap .row button.sm:hover { color: var(--text); border-color: var(--gold); }
.tabs button.title { grid-column: 1 / -1; flex-direction: row; justify-content: center; gap: 8px; font-size: 12.5px; padding: 7px; }
/* map mode: the tabs as a column, the open tab's sections as a second column (sub-tabs), then the palette */
#left:not(.single) { flex-direction: row; }
#lmain { flex: 1; min-width: 0; display: flex; flex-direction: column; min-height: 0; }
#left:not(.single) .tabs { grid-template-columns: 1fr; align-content: start; width: 78px; flex: none; border-bottom: none; border-right: 1px solid #3a3022; overflow-y: auto; padding: 10px 6px; }
.subtabs { width: 108px; flex: none; display: flex; flex-direction: column; gap: 4px; padding: 10px 6px; border-right: 1px solid #3a3022; overflow-y: auto; }
#left.single .subtabs { display: none; }
.subtabs button { text-align: left; padding: 6px 7px; border-radius: 3px; color: #a8987a; font-size: 11.5px; line-height: 1.2; background: linear-gradient(180deg, #29231a, #1c1913); border: 1px solid #40362a; }
.subtabs button:hover { color: #fff3d6; border-color: #8a7140; }
.subtabs button.on { color: #ffe39a; border-color: #d6a443; background: linear-gradient(180deg, #4a3a1c, #2a2014); box-shadow: 0 0 8px rgba(214,164,67,.25); }
#lsearch { margin: 10px; }
.subhead { font-size: 10.5px; letter-spacing: .06em; text-transform: uppercase; color: #8d7d5e; padding: 10px 2px 6px; }
#card.mix::-webkit-scrollbar { width: 13px; }
#card.mix::-webkit-scrollbar-thumb { background: #5a4a2c; border-radius: 6px; border: 3px solid var(--panel); }
#card.mix::-webkit-scrollbar-track { background: transparent; }
#card.mix { scrollbar-width: auto; }
.sect { font-size: 11px; letter-spacing: .08em; text-transform: uppercase; color: var(--dim2); padding: 6px 12px 6px; }
#palwrap { flex: 1; overflow-y: auto; padding: 0 8px 10px 10px; min-height: 0; }
.grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.cell { aspect-ratio: 1 / 1.08; background: var(--panel2); border: 1px solid var(--line); border-radius: 7px; cursor: pointer; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; padding: 2px 2px 3px; font: 10px ui-monospace, Consolas, monospace; color: var(--dim); overflow: hidden; text-align: center; line-height: 1.1; }
.cell:hover { border-color: #4a4c53; }
.cell.sel { border-color: var(--gold); background: var(--goldbg); color: var(--gold2); box-shadow: 0 0 0 1px var(--gold) inset; }
.cell canvas { width: 100%; flex: 1; min-height: 0; object-fit: contain; }
.cell .sw { width: 20px; height: 20px; border-radius: 5px; margin: auto 0 6px; }
.cell .lab { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.list .row { display: flex; gap: 10px; align-items: center; padding: 5px 6px; border-radius: 6px; cursor: pointer; border: 1px solid transparent; }
.list .row:hover { background: var(--panel2); }
.list .row.sel { border-color: var(--gold); background: var(--goldbg); }
.list .row canvas { width: 34px; height: 34px; flex: none; }
.list .row .n { color: var(--dim); font-size: 11px; }
.empty { color: var(--dim); padding: 10px 4px; }
#erasing { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; padding: 8px 12px; background: #4a1a14; border-top: 2px solid #ff5544; color: #ffd9d2; font-size: 12px; }
#erasing[hidden] { display: none; }
#erasing b { color: #fff; }
#erasing button { border: 1px solid #ff8a7a; border-radius: 4px; padding: 3px 8px; color: #fff; }
#card { border-top: 1px solid var(--line); padding: 10px 12px; display: flex; gap: 12px; align-items: center; min-height: 62px; }
#card canvas { width: 40px; height: 40px; flex: none; background: var(--panel2); border-radius: 6px; }
#card .t { font-weight: 600; }
#card .s { color: var(--dim); font-size: 12px; }
#card.mix { flex-direction: column; align-items: stretch; gap: 8px; max-height: 46%; overflow-y: auto; }
#card .mixhd { display: flex; align-items: baseline; gap: 8px; }
#card .mixhd .t { flex: 1; }
.mixrow { display: flex; align-items: center; gap: 8px; }
.mixrow canvas { width: 30px !important; height: 30px !important; }
.mixrow .num { width: 40px; font: 11px ui-monospace, Consolas, monospace; color: var(--dim); }
.mixrow input[type=range] { flex: 1; accent-color: var(--gold); min-width: 0; }
.mixrow .pct { width: 34px; text-align: right; font-size: 11px; color: var(--dim); }
.mixrow .x, .mixbtns button { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 1px 7px; font-size: 11px; }
.mixrow .x:hover { color: var(--bad); border-color: var(--bad); }
.mixbtns { display: flex; gap: 6px; flex-wrap: wrap; }
.mixbtns button:hover { color: var(--text); border-color: var(--gold); }
.cell .badge { position: absolute; top: 3px; right: 4px; font-size: 9px; color: var(--gold2); }
.cell { position: relative; }
.cell.inmix { border-color: #8a6a2a; }

#view { position: relative; min-width: 0; min-height: 0; overflow: hidden; background: #050506; }
#cv { width: 100%; height: 100%; display: block; }
/* map tools: a hotbar column on the left, view switches top right, zoom at the bottom */
#tools { position: absolute; left: 10px; top: 10px; display: flex; flex-direction: row; align-items: center; gap: 4px; padding: 5px 6px; z-index: 3;
  background: linear-gradient(180deg, #2a241b 0%, #1a1712 100%); border: 1px solid #4a3d26; border-radius: 4px;
  box-shadow: 0 6px 18px rgba(0,0,0,.55), inset 0 1px 0 rgba(255,220,150,.08); }
#tools .sep { width: 1px; align-self: stretch; margin: 2px 4px; background: linear-gradient(180deg, transparent, #6b5630, transparent); }
.slot { position: relative; width: 40px; height: 40px; border-radius: 3px; color: #d8c9a6; display: grid; place-items: center;
  background: radial-gradient(circle at 50% 35%, #3a3226 0%, #221d16 75%); border: 1px solid #4d4130;
  box-shadow: inset 0 0 0 1px rgba(0,0,0,.55), inset 0 2px 3px rgba(255,230,170,.06); }
.slot svg { width: 22px; height: 22px; stroke-width: 1.6; }
.slot i { position: absolute; right: 3px; bottom: 1px; font: 600 9px ui-monospace, Consolas, monospace; font-style: normal; color: #9c8a64; }
.slot:hover:not(:disabled) { color: #fff3d6; border-color: #8a7140; }
.slot.on { color: #ffe39a; border-color: #d6a443; background: radial-gradient(circle at 50% 35%, #5a4520 0%, #2a2014 80%);
  box-shadow: 0 0 10px rgba(214,164,67,.35), inset 0 0 0 1px rgba(0,0,0,.4); }
.slot.on::before { content: ''; position: absolute; bottom: -6px; left: 12px; height: 3px; width: 16px; border-radius: 2px; background: #d6a443; }
#toolgrp .slot.on[data-t^=erase] { color: #fff; border-color: #ff5544; background: #6b1f16; }
#toolgrp .slot.on[data-t^=erase]::before { background: #ff5544; }
.slot:disabled { opacity: .35; cursor: default; }
.slot.sz { font: 700 13px ui-monospace, Consolas, monospace; color: #e8d8b0; }
.slot.sz small { position: absolute; left: 3px; top: 1px; font-size: 8px; color: #9c8a64; font-weight: 500; }
#view.hasban #tools { top: 44px; }
#view.hasban #viewbar { top: 43px; }
#viewbar { position: absolute; right: 26px; top: 9px; display: flex; gap: 6px; z-index: 3; }
#tright { position: absolute; right: 0; top: 50%; transform: translateY(-50%); z-index: 3; width: 18px; height: 70px; border-radius: 7px 0 0 7px;
  background: linear-gradient(90deg, #2a241b, #1f1b15); border: 1px solid #4a3d26; border-right: 0; color: #d6a443; font: 700 18px/1 system-ui; display: grid; place-items: center; padding: 0 0 2px; }
#tright:hover { color: #ffe39a; background: linear-gradient(90deg, #3a3022, #251f17); }
#viewbar .rnd { width: 42px; height: 42px; border-radius: 50%; display: grid; place-items: center; color: #cfc3a6;
  background: radial-gradient(circle at 50% 30%, #332c21, #1b1813); border: 1px solid #4d4130; box-shadow: 0 3px 10px rgba(0,0,0,.45); }
#viewbar .rnd svg { width: 24px; height: 24px; }
#viewbar .rnd:hover { color: #fff3d6; border-color: #8a7140; }
#viewbar .rnd.on { color: #ffe39a; border-color: #d6a443; box-shadow: 0 0 9px rgba(214,164,67,.4); }
#zoombar { position: absolute; left: 50%; transform: translateX(-50%); bottom: 10px; display: flex; align-items: center; gap: 8px; z-index: 3;
  background: rgba(26,23,18,.92); border: 1px solid #4a3d26; border-radius: 4px; padding: 4px 10px; }
#zoombar button { color: #cfc3a6; width: 22px; height: 22px; display: grid; place-items: center; }
#zoombar button svg { width: 16px; height: 16px; }
#zoombar button:hover { color: #fff3d6; }
#zoombar input[type=range] { width: 140px; accent-color: #d6a443; }
#zoombar .zv { width: 44px; text-align: right; color: #b8a982; font: 12px ui-monospace, Consolas, monospace; }
#size { display: none; }
#bar .rgt { margin-left: auto; }
#coords { position: absolute; left: 10px; bottom: 10px; background: rgba(23,24,28,.92); border: 1px solid var(--line); border-radius: 7px; padding: 4px 10px; color: var(--dim); font: 12px ui-monospace, Consolas, monospace; pointer-events: none; z-index: 3; }
#mini { position: absolute; right: 10px; bottom: 10px; width: 220px; height: 220px; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: #000; z-index: 3; box-shadow: 0 6px 20px rgba(0,0,0,.5); display: none; }
#mini #mrf { position: absolute; right: 5px; top: 4px; z-index: 2; font-size: 12px; line-height: 1; padding: 2px 5px; border-radius: 5px; border: 1px solid var(--line); background: rgba(0,0,0,.55); color: #ddd; cursor: pointer; }
#mini .t { position: absolute; left: 8px; top: 5px; font-size: 10px; letter-spacing: .08em; color: rgba(255,255,255,.65); text-shadow: 0 1px 2px #000; pointer-events: none; }
#mini canvas { width: 100%; height: 100%; cursor: crosshair; image-rendering: pixelated; }
#world { position: absolute; inset: 0; background: rgba(5,5,6,.82); z-index: 10; display: none; place-items: center; }
#world canvas { width: min(92%, 88vh); aspect-ratio: 1; image-rendering: pixelated; border: 1px solid var(--line); border-radius: 8px; cursor: crosshair; }
#world .t { position: absolute; top: 14px; color: var(--dim); }
#banner.live { background: var(--okbg); color: #d6f5d8; border-color: #2f5a33; }
#banner { position: absolute; left: 0; right: 0; top: 0; background: var(--badbg); color: #ffd6cf; border-bottom: 1px solid #5a2c26; padding: 7px 14px 7px 70px; z-index: 4; display: none; font-size: 12px; }
#toast { position: absolute; left: 50%; transform: translateX(-50%); bottom: 16px; max-width: 70%; background: var(--panel); border: 1px solid var(--line); border-left: 3px solid var(--gold); padding: 8px 14px; border-radius: 7px; display: none; z-index: 12; white-space: pre-line; }

#qp, #ip { grid-column: 4 / 5; grid-row: 2; overflow-y: auto; padding: 16px 14px 60px; display: none; background: var(--bg); min-width: 0; }
#app.qmode { grid-template-columns: 64px 0 0 1fr; }
#app.qmode #left, #app.qmode #right { display: none; }
#app.qmode #qp { display: block; }
#app.imode { grid-template-columns: 64px 0 0 1fr; }
#app.imode #left, #app.imode #right { display: none; }
#app.imode #ip { display: block; }
#app.imode #toast { position: fixed; left: calc(50% + 32px); }
#ip .qhd { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
#ip .qhd h3 { margin: 0; flex: 1; }
#ip .hint { color: var(--dim2); font-size: 12px; margin: 0 0 10px; }
.vprice { margin-left: 18px; border-collapse: collapse; font-size: 12px; color: var(--dim); }
.vprice th { font-weight: 600; font-size: 10px; text-transform: uppercase; letter-spacing: .05em; color: var(--dim2); padding: 0 10px 2px 0; text-align: right; }
.vprice td { padding: 0 10px 0 0; text-align: right; white-space: nowrap; }
.vprice td:first-child, .vprice th:first-child { text-align: left; }
.vprice td:nth-child(2) { color: var(--gold2); }
#ip .ifilt { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
#ip .ifilt input[type=search] { width: 260px; background: var(--panel2); color: var(--text); border: 1px solid var(--line); border-radius: 6px; padding: 6px 9px; }
#ip .ifilt input[type=search]:focus { border-color: var(--gold); outline: none; }
#ip .qtab th.so { cursor: pointer; user-select: none; }
#ip .qtab th.so:hover, #ip .qtab th.by { color: var(--gold2); }
#ip .qtab tr.it { cursor: pointer; }
#ip .qtab tr.it:hover td { background: rgba(214,164,67,.06); }
#ip .qtab td.r { text-align: right; white-space: nowrap; }
#ip .qtab td.k { color: var(--dim); font-size: 12px; white-space: nowrap; }
#ip .qtab td.cp { color: var(--dim); font-size: 12px; white-space: nowrap; }
#ip .qtab .who canvas { width: 32px; height: 32px; }
#ip button.sm { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 1px 7px; font-size: 12px; white-space: nowrap; }
#ip button.sm:hover { color: var(--text); border-color: var(--gold); }
#app.qmode #toast { position: fixed; left: calc(50% + 32px); }
#qp .box { margin-bottom: 16px; }
#qp .box.qitems { min-width: 0; }
#qp .qhd { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
#qp .qhd h3 { margin: 0; flex: 1; }
#qp .kq .kgiver { display: flex; gap: 6px; align-items: center; padding: 2px 8px 2px 2px; border: 1px solid var(--line); border-radius: 6px; }
#qp .kq .kgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 8px 12px; margin-top: 8px; }
#qp .kq .kgrid label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; color: var(--dim2); min-width: 0; }
#qp .kq .kgrid label.wide { grid-column: span 2; }
#qp .kq .kgrid input[type=text] { width: 100%; box-sizing: border-box; }
#qp .kq .kgrid .ipick { display: flex; gap: 6px; align-items: center; margin: 0; }
#qp .kq.need { outline: 1px solid #ffd36a; }
#qp .kq .ksum { color: var(--text); font-weight: 600; }
#qp .kq .ksec { margin-top: 12px; padding-top: 8px; border-top: 1px solid #2a241b; }
#qp .kq .ksec h4 { margin: 0 0 4px; color: var(--gold2); font-size: 12px; text-transform: uppercase; letter-spacing: .06em; }
#qp .kq .kgrid label.full { grid-column: 1 / -1; }
#qp .kq .kgrid label label { flex-direction: row; display: inline-flex; gap: 6px; align-items: center; color: var(--text); font-size: 13px; }
#qp .kq .krules, #qp .kq .kzone { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; color: var(--text); }
#qp .kq .kchip { display: inline-flex; gap: 6px; align-items: center; padding: 3px 4px 3px 9px; border: 1px solid var(--gold); border-radius: 12px; color: var(--text); font-size: 12px; }
#qp .kq .kchip.ex { border-color: var(--bad); }
#qp .kq .kchip button { padding: 0 5px; color: var(--dim); }
#qp .kq .kchip.pick { padding: 2px 9px 2px 3px; border-color: var(--line); cursor: pointer; background: none; }
#qp .kq .kchip.pick.on { border-color: var(--gold); background: rgba(214,164,67,.18); }
#qp .kq .kchip.pick.fr { opacity: .65; }
#qp .kq .ksteps { display: flex; flex-direction: column; gap: 6px; color: var(--text); }
#qp .kq .ksteps > div { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
#qp .kq .ksteps input[type=number] { width: 70px; }
#qp .hint { color: var(--dim2); font-size: 12px; margin: 0 0 10px; }
.qtab { width: 100%; border-collapse: collapse; font-size: 13px; }
.qtab th { text-align: left; color: var(--dim2); font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; padding: 6px; border-bottom: 1px solid var(--line); white-space: nowrap; }
.qtab td { padding: 5px 4px; border-bottom: 1px solid #2a241b; vertical-align: middle; }
.qtab tr.ch td { background: rgba(214,164,67,.08); }
.qtab tr.off td:not(.keep) { opacity: .45; }
.qtab .num { color: var(--gold2); font-weight: 650; text-align: right; width: 26px; }
.qtab .mv { white-space: nowrap; }
.qtab .mv button, .qtab button.sm, #qp button.sm { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 1px 7px; font-size: 12px; white-space: nowrap; }
.qtab .mv button:hover, #qp button.sm:hover { color: var(--text); border-color: var(--gold); }
.qtab .mv button:disabled { opacity: .3; }
.qtab .who { display: flex; gap: 8px; align-items: center; min-width: 150px; }
.qtab .who canvas { width: 30px; height: 30px; flex: none; }
.qtab .who .n { color: var(--dim2); font-size: 11px; }
.qtab .who a { color: var(--text); cursor: pointer; }
.qtab .who a:hover { color: var(--gold2); text-decoration: underline; }
.qtab .where { color: var(--dim); font-size: 12px; max-width: 140px; }
.qscroll { overflow-x: auto; }
.qpick { display: flex; gap: 4px; align-items: center; }
.qpick .pb { display: flex; gap: 6px; align-items: center; border: 1px solid var(--line); border-radius: 6px; padding: 2px 8px 2px 4px; background: var(--panel2); min-width: 130px; max-width: 180px; text-align: left; }
.qpick .pb:hover { border-color: var(--gold); }
.qpick .pb canvas { width: 24px; height: 24px; flex: none; }
.qpick .pb span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.qpick .pb.none span { color: var(--dim2); }
.qpick .x { color: var(--dim2); padding: 2px 4px; }
.qpick .x:hover { color: var(--text); }
.qtab input[type=number].exp { width: 86px; }
.qtab input[type=number].gold { width: 72px; }
.qtab button.tm { color: var(--text); border: 1px solid var(--line); border-radius: 6px; padding: 3px 9px; font-size: 12px; background: var(--panel2); max-width: 130px; text-align: left; line-height: 1.3; }
.qtab button.tm:hover, .qtab button.tm.on { border-color: var(--gold); color: var(--gold2); }
.qtab tr.rep td { background: var(--panel2); border-bottom: 1px solid var(--line); padding: 10px 12px 12px 60px; }
.qrep { display: grid; grid-template-columns: 200px 1fr; gap: 10px 14px; align-items: center; max-width: 900px; }
.qrep .lb { color: var(--dim); font-size: 12px; }
.qrep .seg { margin: 0; max-width: 330px; }
.qrep .ln { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; color: var(--dim); font-size: 12px; }
.qrep .ln input[type=number] { width: 72px; }
.qtab select { max-width: 150px; }
.qtab input.hintin { width: 100%; min-width: 110px; }
.qtab .giv { display: flex; align-items: center; gap: 4px; white-space: nowrap; }
.qtab .giv .x { color: var(--dim2); font-size: 12px; }
.qtab .giv input.cnt { width: 44px; padding-left: 6px; padding-right: 2px; }
.qtab td.hintc { width: 22%; }
.qchain { border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; margin-bottom: 10px; background: var(--panel2); }
.qchain .qch { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.qchain .qch .qn { color: var(--gold2); font-weight: 650; min-width: 64px; }
.qchain .qch input { flex: 1; min-width: 200px; }
.qchain .steps { display: grid; grid-template-columns: 70px 1fr auto; gap: 5px 8px; margin-top: 8px; align-items: center; }
.qchain .steps .lb { color: var(--dim2); font-size: 11px; text-transform: uppercase; letter-spacing: .05em; }
.qchain .steps input[type=number] { width: 70px; }
.qchain .refs { margin-top: 8px; display: flex; gap: 6px; flex-wrap: wrap; align-items: center; color: var(--dim2); font-size: 12px; }
.qchain .refs button { color: var(--text); border: 1px solid var(--line); border-radius: 12px; padding: 2px 10px; font-size: 12px; background: var(--panel); }
.qchain .refs button:hover { border-color: var(--gold); color: var(--gold2); }
.qchain .refs button small { color: var(--dim2); margin-left: 4px; }
#srv { grid-column: 3 / 5; overflow-y: auto; padding: 20px 24px 40px; display: none; background: var(--bg); }
#app.srvmode #view, #app.srvmode #right { display: none; }
#app.srvmode #srv { display: block; }
#app.srvmode #left { display: none; }
#app.srvmode { grid-template-columns: 64px 0 1fr 0; }
.sgrid { display: grid; grid-template-columns: minmax(320px, 1fr) minmax(320px, 1fr); gap: 16px; max-width: 1400px; }
.box { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; min-width: 0; }
.box h3 { margin: 0 0 10px; font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--dim2); font-weight: 600; display: flex; align-items: center; gap: 8px; }
.box.wide { grid-column: 1 / -1; }
.big { font-size: 22px; font-weight: 600; display: flex; align-items: center; gap: 10px; }
.dotst { width: 11px; height: 11px; border-radius: 50%; background: var(--dim2); }
.dotst.up { background: var(--ok); box-shadow: 0 0 8px var(--ok); }
.facts { display: flex; gap: 22px; margin: 10px 0 14px; color: var(--dim); flex-wrap: wrap; }
.facts b { color: var(--text); font-weight: 600; }
.acts { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.btn.sec { background: var(--panel3); border: 1px solid var(--line); }
.btn.sec:hover:not(:disabled) { border-color: var(--gold); }
.btn.danger:hover:not(:disabled) { border-color: var(--bad); color: #ffd6cf; }
.jobbox { margin-top: 12px; background: #0e0f11; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; font: 12px/1.5 ui-monospace, Consolas, monospace; color: #c9c6be; max-height: 220px; overflow-y: auto; white-space: pre-wrap; display: none; }
table.pl { width: 100%; border-collapse: collapse; }
table.pl td, table.pl th { text-align: left; padding: 6px 6px; border-bottom: 1px solid var(--line); white-space: nowrap; }
table.pl th { color: var(--dim2); font-weight: 500; font-size: 12px; }
table.pl td.w { white-space: normal; color: var(--dim); }
table.pl button { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 1px 7px; font-size: 11px; margin-right: 3px; }
table.pl button:hover { color: var(--text); border-color: var(--gold); }
.row2 { display: flex; gap: 8px; }
.row2 input { flex: 1; min-width: 0; }
#conout, #logbox { background: #0e0f11; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; font: 12px/1.45 ui-monospace, Consolas, monospace; color: #c9c6be; white-space: pre-wrap; overflow-y: auto; }
#conout { height: 180px; margin-top: 8px; }
#logbox { height: 340px; }
.req { padding: 5px 0; border-bottom: 1px solid var(--line); color: var(--dim); font-size: 12px; }
.req b { color: var(--text); font-weight: 500; }
#right { background: var(--panel); border-left: 1px solid var(--line); display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
#rscroll { flex: 1; overflow-y: auto; padding: 4px 14px 10px; min-height: 0; }
#right .sect { padding: 14px 0 8px; }
#tile { color: var(--dim); }
#tile .hd { color: var(--text); font-weight: 600; }
#tile .kv { display: grid; grid-template-columns: 62px 1fr; gap: 6px 8px; align-items: center; margin-top: 8px; }
#tile .kv .k { color: var(--dim2); font-size: 12px; }
#tile .kv .v { display: flex; gap: 6px; align-items: center; min-width: 0; }
#tile .kv canvas { width: 28px; height: 28px; flex: none; background: var(--panel2); border-radius: 4px; }
#tile .kv input[type=number] { width: 72px; padding: 3px 6px; }
#tile .x { color: var(--dim); padding: 1px 6px; border: 1px solid var(--line); border-radius: 5px; font-size: 11px; }
#tile .x:hover { color: var(--bad); border-color: var(--bad); }
#tile .nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text); }
#tile .ied { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--line); display: flex; flex-direction: column; gap: 6px; }
#tile .ied .lb { color: var(--dim2); font-size: 12px; }
#tile .ied input[type=text], #tile .ied textarea { width: 100%; background: var(--panel2); border: 1px solid var(--line); border-radius: 6px; padding: 4px 8px; color: var(--text); font: inherit; }
#tile .ied textarea { height: 54px; resize: vertical; }
#tile .ied .dest { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
#tile .ied .dest input { width: 64px; }
#tile .ied .dgrid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; }
#tile .ied .dgrid input { width: 100%; padding: 3px 4px; font-size: 11px; }
#tile .ied .warn { color: var(--gold2); font-size: 12px; }
#tile .ied button.sm { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 2px 8px; font-size: 12px; }
#tile .ied button.sm:hover { color: var(--text); border-color: var(--gold); }
#tile .ied button.sm.on { color: var(--gold2); border-color: var(--gold); background: var(--goldbg); }
.face { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
.face button { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 2px 8px; font-size: 12px; }
.face button:hover { color: var(--text); border-color: var(--gold); }
.face button.on { color: var(--gold2); border-color: var(--gold); background: var(--goldbg); }
#tile .ied .note { color: var(--dim); font-size: 12px; }
#tile .chestg { display: flex; flex-direction: column; gap: 6px; }
#tile .chestg .rw { display: flex; flex-direction: column; gap: 4px; padding: 6px; border: 1px solid #40362a; border-radius: 4px; background: #1c1913; }
#tile .chestg .ipick { display: flex; gap: 5px; align-items: center; flex-wrap: wrap; }
#tile .chestg input[type=number] { width: 64px; padding: 3px 6px; }
#tile .chestg select { padding: 3px 6px; max-width: 100%; }
#tile .chestg .hint { color: var(--dim2); font-size: 11px; }
#tile .chestg .chips { display: flex; flex-wrap: wrap; gap: 3px; }
#tile .chestg .chip { padding: 2px 7px; border-radius: 10px; font-size: 11px; color: #a8987a; border: 1px solid #40362a; background: #221d16; }
#tile .chestg .chip:hover { color: #fff3d6; border-color: #8a7140; }
#tile .chestg .chip.on { color: #ffe39a; border-color: #d6a443; background: #3a2f17; }
#tile .flg { display: grid; grid-template-columns: 1fr 1fr; gap: 3px 8px; margin-top: 8px; }
.chk { display: flex; align-items: center; gap: 8px; padding: 3px 0; cursor: pointer; user-select: none; }
.chk .dot { width: 9px; height: 9px; border-radius: 3px; flex: none; }
.chk span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.flags2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 10px; }
.keys { color: var(--dim); font-size: 12px; line-height: 1.75; }
#foot { border-top: 1px solid var(--line); padding: 10px 14px 12px; }
#foot .sect { padding: 0 0 6px; }
#dirty { color: var(--dim); margin-bottom: 8px; }
#dirty.on { color: var(--gold2); }
.btns { display: flex; gap: 8px; align-items: center; }
.btn { padding: 7px 14px; border-radius: 7px; }
.btn.pri { background: #9a7428; color: #fff7e6; font-weight: 600; }
.btn.pri:hover:not(:disabled) { background: #b38630; }
.btn.ghost { color: var(--dim); }
.btn.ghost:hover:not(:disabled) { color: var(--text); }
.btn:disabled { opacity: .4; cursor: default; }
#undosave { margin-top: 0; color: var(--dim2); font-size: 12px; padding: 0; }
#undosave:hover:not(:disabled) { color: var(--text); }
#undosave:disabled { opacity: .5; cursor: default; }
/* template editor */
#tpl { position: fixed; inset: 0; background: rgba(5,5,6,.72); z-index: 30; display: none; place-items: center; }
#tpl.on { display: grid; }
#tpl.picking { background: transparent; pointer-events: none; }
#tpl.picking .mbox { display: none; }
#tpl .mbox { width: min(980px, 94vw); height: min(760px, 92vh); background: var(--panel); border: 1px solid var(--line); border-radius: 12px; display: grid; grid-template-rows: auto auto 1fr auto; overflow: hidden; box-shadow: 0 20px 60px rgba(0,0,0,.5); }
#tpl .mhd { display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-bottom: 1px solid var(--line); }
#tpl .mhd .ttl { font-size: 15px; font-weight: 650; flex: 1; }
#tpl .mhd .ttl small { color: var(--dim); font-weight: 400; margin-left: 8px; }
#tpl .mtabs { display: flex; gap: 2px; padding: 0 12px; border-bottom: 1px solid var(--line); overflow-x: auto; }
#tpl .mtabs button { padding: 9px 12px; color: var(--dim); border-bottom: 2px solid transparent; white-space: nowrap; }
#tpl .mtabs button.on { color: var(--gold2); border-bottom-color: var(--gold); }
#tpl .mbody { overflow-y: auto; padding: 14px 18px 24px; }
#tpl .cbar { display: flex; height: 22px; border-radius: 6px; overflow: hidden; margin: 2px 0 12px; border: 1px solid var(--line); }
#tpl .cbar div { min-width: 18px; display: grid; place-items: center; font-size: 11px; color: #15120d; font-weight: 700; border-right: 1px solid rgba(0,0,0,.35); }
#tpl .rwl { display: flex; flex-direction: column; gap: 10px; }
#tpl .rwc { border: 1px solid #40362a; border-left: 4px solid; border-radius: 8px; background: #1c1913; padding: 10px 12px; display: flex; flex-direction: column; gap: 10px; }
#tpl .rwh { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
#tpl .rwh > b { color: var(--dim); min-width: 14px; }
#tpl .rwh .sp { flex: 1; }
#tpl .rwh .pct { color: var(--gold2); font-weight: 650; min-width: 38px; }
#tpl .rwh .ipick input { width: 64px; }
#tpl .seg2 { display: flex; border: 1px solid #40362a; border-radius: 7px; overflow: hidden; }
#tpl .seg2 button { padding: 4px 10px; color: #a8987a; background: #221d16; border-right: 1px solid #40362a; font-size: 12px; }
#tpl .seg2 button:last-child { border-right: 0; }
#tpl .seg2 button.on { color: #ffe39a; background: #3a2f17; }
#tpl .chips { display: flex; flex-wrap: wrap; gap: 4px; }
#tpl .chip { padding: 3px 10px; border-radius: 12px; font-size: 12px; color: #a8987a; border: 1px solid #40362a; background: #221d16; }
#tpl .chip:hover { color: #fff3d6; border-color: #8a7140; }
#tpl .chip.on { color: #ffe39a; border-color: #d6a443; background: #3a2f17; }
.cchips { display: inline-flex; flex-wrap: wrap; gap: 3px; }
.cchip { padding: 2px 8px; border-radius: 11px; font-size: 11.5px; color: #a8987a; border: 1px solid #40362a; background: #221d16; cursor: pointer; }
.cchip:hover { color: #fff3d6; border-color: #8a7140; }
.cchip.on { color: #ffe39a; border-color: #d6a443; background: #3a2f17; }
#tpl .rwadd { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 14px; }
#tpl .note2 { line-height: 1.6; }
#tpl .arows { display: flex; flex-direction: column; gap: 6px; margin-bottom: 8px; }
#tpl .arow { display: flex; align-items: center; gap: 10px; padding: 4px 8px; border: 1px solid #40362a; border-radius: 8px; background: #1c1913; }
#tpl .arow .an { min-width: 200px; flex: 1; }
#tpl .arow input[type=number] { width: 72px; }
#tpl .arow .pct { color: var(--gold2); min-width: 36px; }
#tpl .arow input[type=range] { width: 160px; accent-color: #d6a443; }
#tpl .arow .tag { min-width: 92px; }
#tpl .arow.off { opacity: .45; }
#tpl .arow.dens .an { min-width: 200px; flex: 0 0 auto; }
.athumb { position: relative; flex: none; }
.athumb canvas { position: absolute; flex: none; min-height: 0; }
.athumb .af { left: 0; top: 0; width: 100%; height: 100%; opacity: .9; }
.athumb .as { width: 62%; height: 62%; }
.athumb .as0 { left: 2%; bottom: 4%; } .athumb .as1 { right: 0; bottom: 14%; }
.cell .athumb { width: 100% !important; height: auto !important; flex: 1; min-height: 0; }
.rugthumb { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1px; flex: none; margin: 0 auto; }
.rugthumb canvas { width: 100%; height: auto; aspect-ratio: 1; }
.areatop { display: flex; gap: 8px; align-items: center; justify-content: space-between; padding: 4px 2px 8px; flex-wrap: wrap; }
.faces { display: flex; gap: 8px; margin: 4px 0; }
.faces .face { padding: 3px; border: 1px solid #40362a; border-radius: 8px; background: #221d16; position: relative; }
.faces .face .fl { position: absolute; left: 4px; top: 2px; font-size: 11px; font-weight: 700; color: #a8987a; }
.faces .face.on .fl { color: #ffe39a; }
.faces .face:hover { border-color: #8a7140; }
.faces .face.on { border-color: #d6a443; background: #3a2f17; box-shadow: 0 0 0 1px #d6a443 inset; }
#tpl .grid2 > label { display: flex; gap: 8px; align-items: center; }
#tpl .mft { display: flex; gap: 10px; align-items: center; padding: 10px 16px; border-top: 1px solid var(--line); flex-wrap: wrap; }
#tpl .mft .sp { flex: 1; }
#tpl .grid2 { display: grid; grid-template-columns: 170px 1fr; gap: 8px 14px; align-items: center; }
#tpl .grid2 > .lb { color: var(--dim); }
#tpl .hint { color: var(--dim2); font-size: 12px; }
#tpl h4 { margin: 18px 0 8px; color: var(--gold2); font-size: 13px; font-weight: 650; }
#tpl h4:first-child { margin-top: 0; }
#tpl input[type=text], #tpl textarea { width: 100%; }
#tpl textarea { background: var(--panel2); border: 1px solid var(--line); border-radius: 6px; padding: 5px 9px; color: var(--text); font: inherit; height: 60px; resize: vertical; outline: none; }
#tpl input[type=number] { width: 90px; }
#tpl .chks { display: flex; flex-wrap: wrap; gap: 6px 16px; }
#tpl .chks label { display: flex; gap: 6px; align-items: center; }
#tpl table.st { border-collapse: collapse; }
#tpl table.st td, #tpl table.st th { padding: 3px 10px 3px 0; text-align: left; }
#tpl table.st th { color: var(--dim2); font-weight: 500; font-size: 12px; }
#tpl table.st input { width: 72px; }
#tpl .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 0 28px; }
#tpl .ipick { display: flex; gap: 6px; align-items: center; min-width: 0; }
#tpl .ipick input { width: 76px; }
#tpl .ipick .nm { color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; min-width: 0; }
#tpl .ipick .nm.none { color: var(--dim2); }
#tpl button.sm { color: var(--dim); border: 1px solid var(--line); border-radius: 5px; padding: 2px 8px; font-size: 12px; white-space: nowrap; }
#tpl button.sm:hover { color: var(--text); border-color: var(--gold); }
#tpl .stop { display: grid; grid-template-columns: 28px 70px 70px auto; gap: 6px; align-items: center; margin-bottom: 6px; }
#tpl .dgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 6px 14px; }
#tpl .dgrid label { display: grid; grid-template-columns: 1fr 86px; gap: 6px; align-items: center; color: var(--dim); font-size: 12px; }
#tpl .dgrid label input { width: 86px; }
#tpl .note { background: var(--panel2); border: 1px solid var(--line); border-radius: 8px; padding: 9px 12px; color: var(--dim); margin: 10px 0; }
#ipop { position: fixed; z-index: 40; width: 340px; max-height: 380px; background: var(--panel); border: 1px solid var(--gold); border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,.5); display: none; flex-direction: column; }
#ipop input { margin: 8px; }
#ipop .lst { overflow-y: auto; padding: 0 4px 6px; }
#ipop .r { display: flex; gap: 8px; align-items: center; padding: 3px 6px; border-radius: 5px; cursor: pointer; }
#ipop .r:hover { background: var(--panel3); }
#ipop .r .n { color: var(--dim2); font-size: 11px; margin-left: auto; }
#ipop .r .qitag, .qitag { color: #ffb15c; font-size: 11px; font-weight: 600; }
</style>
</head>
<body>
<div id="app">
<header>
  <div class="logo"><img src="/icon.ico" alt=""><div>MyV2 <span class="ed">Editor</span></div></div>
  <div id="search">
    <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
    <input id="q" type="text" placeholder="Search items, NPCs, players, places… or type x y" autocomplete="off">
    <span class="hint"><kbd>Ctrl K</kbd></span>
    <div id="results"></div>
  </div>
  <div id="hsave">
    <div id="dirty">No unsaved changes</div>
    <button class="btn pri" id="save">Save to the game</button>
    <button class="btn ghost" id="discard">Discard</button>
    <button id="undosave" title="Put the world back as it was before the last save (from its backup)">Undo last save</button>
  </div>
  <div id="pill" class="down">…</div>
</header>

<nav>
  <button data-m="map" class="on" title="Build the map"><span class="ico"><svg viewBox="0 0 24 24"><path d="M4 5c3-1.5 5 1.5 8 0s5-1.5 8 0v14c-3-1.5-5 1.5-8 0s-5-1.5-8 0z"/><path d="M7 9.5l2 1.5 3-2 2 2.5" stroke-dasharray="1.6 1.6"/><path d="M15.5 13.5l3 3M18.5 13.5l-3 3"/></svg></span>Map</button>
  <button data-m="items" title="Every item: edit one for all its copies, or make new ones"><span class="ico"><svg viewBox="0 0 24 24"><path d="M19 3l-9.5 9.5M19 3v4l-8 8M19 3h-4l-8 8"/><path d="M6.5 13.5l4 4M4 20l3.5-3.5"/></svg></span>Items</button>
  <button data-m="players" title="Player characters: stats, backpack, depot, history, character file"><span class="ico"><svg viewBox="0 0 24 24"><path d="M5 13c0-5 3-9 7-9s7 4 7 9v5l-2 2H7l-2-2z"/><path d="M5 12.5h14M12 12.5V20M8.5 15.5h1.5M14 15.5h1.5"/></svg></span>Players</button>
  <button data-m="npcs" title="Every NPC and player in the world"><span class="ico"><svg viewBox="0 0 24 24"><path d="M12 3c-4 0-6.5 3.5-6.5 8.5V21h13v-9.5C18.5 6.5 16 3 12 3z"/><path d="M8.5 13c.5-3 1.8-4.5 3.5-4.5s3 1.5 3.5 4.5c-1 1.5-2.2 2-3.5 2s-2.5-.5-3.5-2z"/></svg></span>NPCs</button>
  <button data-m="quests" title="Every quest on one page: item quests (#quest) and chain quests (#journal)"><span class="ico"><svg viewBox="0 0 24 24"><path d="M6 3h10l3 3v15H6z"/><path d="M16 3v3h3"/><path d="M9 10h7M9 14h7M9 18h4"/><path d="M3.5 7.5l1.2 1.2 2-2.4" stroke-width="1.6"/></svg></span>Quests</button>
  <button data-m="history" title="What you changed, and the saves"><span class="ico"><svg viewBox="0 0 24 24"><path d="M6 3h12M6 21h12"/><path d="M7 3c0 5 5 6 5 9s-5 4-5 9M17 3c0 5-5 6-5 9s5 4 5 9"/><path d="M9.5 18.5h5" opacity=".6"/></svg></span>History</button>
  <button data-m="server" title="Run and control the game server"><span class="ico"><svg viewBox="0 0 24 24"><path d="M5 21V8h2V5h2v3h2V5h2v3h2V5h2v3h2v13z"/><path d="M10 21v-4a2 2 0 0 1 4 0v4M8 12h2M14 12h2"/></svg></span>Server</button>
  <div class="grow"></div>
  <button data-m="help" title="How it works"><span class="ico"><svg viewBox="0 0 24 24"><path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11"/><path d="M10.5 7.5a2 2 0 1 1 2.6 1.9c-.6.2-1.1.6-1.1 1.2"/></svg></span>Help</button>
</nav>

<aside id="left">
  <div class="tabs" id="tabs"></div>
  <div class="subtabs" id="subtabs"></div>
  <div id="lmain">
    <input id="lsearch" type="text" placeholder="Search name or number" autocomplete="off">
    <div id="palwrap"></div>
    <div id="erasing" hidden><b>Eraser is on</b><span>Painting takes walls, objects and items away.</span><button class="sm">Paint instead (B)</button></div>
    <div id="card"></div>
  </div>
</aside>

<main id="view">
  <canvas id="cv"></canvas>
  <div id="tools">
    <div id="toolgrp" style="display:flex;flex-direction:row;gap:4px"></div>
    <div class="sep"></div>
    <button class="slot sz" id="szbtn" title="Brush size: click for bigger, right-click for smaller ([ and ])"><small>size</small><span>1</span></button>
    <select id="size"><option value="1">1×1</option><option value="2">2×2</option><option value="3">3×3</option><option value="5">5×5</option><option value="7">7×7</option><option value="9">9×9</option></select>
    <div class="sep"></div>
    <button class="slot" id="undo" title="Undo (Ctrl+Z)"><svg viewBox="0 0 24 24"><path d="M8 7H4V3"/><path d="M4.6 7A8 8 0 1 1 4 13"/><circle cx="12" cy="12" r="1.2"/></svg></button>
    <button class="slot" id="redo" title="Redo (Ctrl+Y)"><svg viewBox="0 0 24 24"><path d="M16 7h4V3"/><path d="M19.4 7A8 8 0 1 0 20 13"/><circle cx="12" cy="12" r="1.2"/></svg></button>
  </div>
  <div id="viewbar">
    <button class="rnd" id="tgrid" title="Grid (G)"><svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="17" height="17" rx="1"/><path d="M9.2 3.5v17M14.8 3.5v17M3.5 9.2h17M3.5 14.8h17"/></svg></button>
    <button class="rnd" id="twalls" title="See through walls (W)"><svg viewBox="0 0 24 24"><rect x="2.5" y="3.5" width="8.5" height="4.5" rx=".6" fill="currentColor" fill-opacity="0.0" stroke-dasharray="1.5 1.3" stroke-opacity=".7"/><rect x="12.5" y="3.5" width="9" height="4.5" rx=".6" fill="currentColor" fill-opacity="0.0" stroke-dasharray="1.5 1.3" stroke-opacity=".7"/><rect x="2.5" y="10" width="4" height="4.5" rx=".6" fill="currentColor" fill-opacity="0.45"/><rect x="8" y="10" width="8" height="4.5" rx=".6" fill="currentColor" fill-opacity="0.4"/><rect x="17.5" y="10" width="4" height="4.5" rx=".6" fill="currentColor" fill-opacity="0.12" stroke-dasharray="1.5 1.3" stroke-opacity=".7"/><rect x="2.5" y="16.5" width="8.5" height="4.5" rx=".6" fill="currentColor" fill-opacity="0.95"/><rect x="12.5" y="16.5" width="9" height="4.5" rx=".6" fill="currentColor" fill-opacity="0.6"/></svg></button>
    <button class="rnd" id="tlight" title="Light from lamps, as at night (L)"><svg viewBox="0 0 24 24"><path d="M3.5 11a8.6 8.6 0 0 1 14.6-5.2L20.5 8"/><path d="M20.5 3.3V8h-4.7"/><path d="M20.5 13a8.6 8.6 0 0 1-14.6 5.2L3.5 16"/><path d="M3.5 20.7V16h4.7"/><rect x="10.1" y="12" width="3.8" height="5.6" rx=".5" fill="currentColor" fill-opacity=".3"/><path d="M12 12v-1.1"/><path d="M12 10.6c-1.3-.8-1.4-2.3-.3-3.8.3 1 .8 1.3 1.1 1.4-.1-.7.2-1.4.7-1.8.2 1.5 1 2.1.3 3.4-.3.6-1 1-1.8.8z" fill="currentColor" stroke-width=".9"/></svg></button>
    <button class="rnd" id="sdhd" title="What the map shows, and which flags"><svg viewBox="0 0 24 24"><path d="M2.5 12.5c2.4-4 5.6-6 9.5-6s7.1 2 9.5 6c-2.4 4-5.6 6-9.5 6s-7.1-2-9.5-6z"/><circle cx="12" cy="12.5" r="3.2"/><circle cx="12" cy="12.5" r="1.1" fill="currentColor"/><path d="M17.5 2.5v6.5" stroke-width="1.3"/><path d="M17.5 2.8h4l-1.2 1.5 1.2 1.5h-4" fill="currentColor" fill-opacity=".5" stroke-width="1.1"/></svg></button>
    <button class="rnd" id="tref" title="Load the world again from disk"><svg viewBox="0 0 24 24"><path d="M3.5 11a8.6 8.6 0 0 1 14.6-5.2L20.5 8"/><path d="M20.5 3.3V8h-4.7"/><path d="M20.5 13a8.6 8.6 0 0 1-14.6 5.2L3.5 16"/><path d="M3.5 20.7V16h4.7"/><circle cx="12" cy="12" r="4.9"/><path d="M7.1 12h9.8M12 7.1c-1.7 1.5-1.7 8.3 0 9.8M12 7.1c1.7 1.5 1.7 8.3 0 9.8"/></svg></button>
  </div>
  <div id="showdock" class="shut"><div class="ttl">Show &amp; flags</div>
    <div id="sdbody"><div class="sect">Show</div><div id="layers"></div><div class="sect">Show flags</div><div id="flagshow" class="flags2"></div></div></div>
  <button id="tright" title="Hide the right panel">›</button>
  <div id="zoombar">
    <button id="zout" title="Zoom out (wheel)"><svg viewBox="0 0 24 24"><path d="M12 5 19 12 12 19 5 12z"/><path d="M9 12h6"/></svg></button>
    <input type="range" id="zr" min="0" max="100" step="1" title="Zoom (mouse wheel)">
    <button id="zin" title="Zoom in (wheel)"><svg viewBox="0 0 24 24"><path d="M12 3 21 12 12 21 3 12z"/><path d="M8.5 12h7M12 8.5v7"/></svg></button>
    <span class="zv" id="zv">100%</span>
  </div>
  <div id="banner">The game server is running: you can look around, but editing is off. Stop the server to edit.</div>
  <div id="coords">–</div>
  <div id="mini"><span class="t">MAP</span><button id="mrf" title="Redraw the minimap from the map as it is now">&#8635;</button><canvas id="mcv" width="1024" height="1024" title="Click to go there · M for the big map"></canvas></div>
  <div id="tpl"><div class="mbox"><div class="mhd"><div class="ttl"></div><button class="btn sec" id="tgoto" style="display:none" title="Close this and show it on the map">Go to</button><button class="btn ghost" onclick="closeTemplate()">✕</button></div><div class="mtabs"></div><div class="mbody"></div><div class="mft"></div></div></div>
  <div id="ipop"><input type="text" placeholder="Search an item by name or number"><div class="lst"></div></div>
  <div id="world"><span class="t">World map — click to go there · M or Esc to close</span><canvas id="wcv" width="1024" height="1024"></canvas></div>
  <div id="toast"></div>
</main>

<aside id="right">
  <div id="rscroll">
    <div class="sect">Selected</div>
    <div id="tile">Pick the select tool (<kbd>V</kbd>) and click a tile to see and change what is on it.</div>
  </div>
  <div id="foot">
    <div class="sect">Keys</div>
    <div class="keys">
      <kbd>V</kbd> select · <kbd>B</kbd> brush · <kbd>U</kbd> rectangle · <kbd>F</kbd> fill · <kbd>E</kbd> erase · <kbd>R</kbd> erase a rectangle · <kbd>I</kbd> pick · <kbd>H</kbd> or <kbd>Space</kbd> move<br>
      Right-drag moves · wheel zooms · <kbd>[</kbd> <kbd>]</kbd> brush size<br>
      <kbd>Alt</kbd> paints the opposite (clears a flag, erases)<br>
      <kbd>Ctrl Z</kbd> / <kbd>Ctrl Y</kbd> undo / redo · <kbd>Ctrl S</kbd> save<br>
      <kbd>M</kbd> world map · <kbd>Ctrl K</kbd> search · <kbd>G</kbd> <kbd>W</kbd> <kbd>L</kbd> grid, walls, light
    </div>
  </div>
</aside>

<section id="qp"></section>
<section id="ip"></section>
<section id="srv">
  <div class="sgrid">
    <div class="box">
      <h3>Game server</h3>
      <div class="big"><span class="dotst" id="sdot"></span><span id="sstate">…</span></div>
      <div class="facts" id="sfacts"></div>
      <div class="acts">
        <button class="btn pri" id="sstart">Start</button>
        <button class="btn sec" id="srestart">Restart</button>
        <button class="btn sec danger" id="sstop">Stop</button>
        <span style="color:var(--dim2);font-size:12px;margin-left:6px">Warn players</span>
        <select id="swarn"><option value="0">no wait</option><option value="30" selected>30 s</option><option value="60">1 min</option><option value="120">2 min</option><option value="300">5 min</option></select>
      </div>
      <div class="acts" style="margin-top:10px">
        <button class="btn sec" id="supcode" title="Stop, take the source Claude changed (claude-sync.sh get), rebuild, start">Update code &amp; restart</button>
        <button class="btn sec" id="supworld" title="Stop, take the world files from the Windows folder (claude-sync.sh get-world), start">Update world &amp; restart</button>
      </div>
      <div class="acts" style="margin-top:10px">
        <span style="color:var(--dim2);font-size:12px;margin-right:6px">Sync only</span>
        <button class="btn sec" id="ssend" title="Copy Ubuntu files to the Windows folder (claude-sync.sh send; world files only while stopped)">Send to Windows</button>
        <button class="btn sec" id="sget" title="Take changed source from Windows and rebuild, without restarting (claude-sync.sh get)">Get code</button>
        <button class="btn sec" id="sgetw" title="Take the world files from Windows (claude-sync.sh get-world; server must be stopped)">Get world</button>
      </div>
      <div class="jobbox" id="sjob"></div>
    </div>
    <div class="box">
      <h3>Announce</h3>
      <div class="row2"><input type="text" id="sann" placeholder="A message every player sees as [Server] …"><button class="btn sec" id="sannb">Send</button></div>
      <h3 style="margin-top:16px">Console</h3>
      <div class="row2"><input type="text" id="scmd" placeholder="help · who · raise Bob 5000 · gold Bob 50 · tell Bob hi · kick Bob"><button class="btn sec" id="scmdb">Run</button></div>
      <div id="conout"></div>
    </div>
    <div class="box wide">
      <h3>Players online <span id="pcount" style="color:var(--dim)"></span></h3>
      <div id="plist"></div>
    </div>
    <div class="box wide">
      <h3>Server log <label class="chk" style="margin-left:auto;text-transform:none;letter-spacing:0;font-weight:400"><input type="checkbox" id="lfollow" checked><span>follow</span></label>
        <input type="text" id="lfilter" placeholder="filter" style="width:180px;text-transform:none;letter-spacing:0;font-weight:400"></h3>
      <div id="logbox"></div>
    </div>
    <div class="box wide">
      <h3>Requests from Claude</h3>
      <div id="sreq" class="empty">None yet. When you ask Claude to check or restart the server, its requests show up here.</div>
    </div>
  </div>
</section>
</div>

<script>
const SPRITE_V = Date.now();
'use strict';
const MAPX = 1024, CH = 32;
const $ = s => document.querySelector(s);
const cv = $('#cv'), ctx = cv.getContext('2d');
const base = document.createElement('canvas'), bctx = base.getContext('2d');
let W = 0, H = 0, cam = { x: 0, y: 0 }, zoom = 1;
let info = { running: false, online: 0, dirty: 0, undo: 0, redo: 0, areas: [], gen: 0, backups: 0 };
let pal = null, mode = 'map', tab = 'builder', tool = 'brush';
let brush = { kind: 'floor', s: 142, set: true };
let recent = [];
try { recent = JSON.parse(localStorage.getItem('myv2.recent') || '[]').filter(b => b && b.kind); } catch (e) {}
let size = 1;
const show = { ground: true, floors: true, walls: true, items: true, chars: true, see: false, light: false, grid: false, names: true, npcnames: false };
try { show.npcnames = localStorage.getItem('myv2.npcnames') === '1'; show.ground = localStorage.getItem('myv2.ground') !== '0'; } catch (e) {}
const flagOn = new Set();
let flagRemove = false;     // Flags tab: painting removes the flag (Alt does the other one)
let selTile = null;
const chunks = new Map(), sprites = new Map();
let hover = null, stroke = null, rect = null, panning = null, spaceDown = false, needDraw = true, baseDirty = true;

const FLAGS = ['blocks walking', 'blocks sight', 'indoors', 'under water', 'no lag', 'no monsters', 'bank', 'tavern',
  'no magic', 'death trap', 'no light', 'arena', 'lit', 'no expire', 'no fighting'];
const FCOL = ['#ef5a50', '#b48cff', '#5b8ff5', '#3cc9d8', '#8c96a8', '#47c98a', '#e8b44a', '#f08a3c', '#d468e8', '#ff5a3c', '#5d6470', '#f06ea6', '#ffe9a8', '#a6d65c', '#2fbfa0'];
const TOOLS = [     // the editor's own icon set: diamond tiles, quill, pickaxe, compass
  ['select', 'V', 'Select: look at a tile and change it', '<path d="M12 14 21 18.5 12 23 3 18.5z" opacity=".5"/><path d="M8 2v13l3.2-3 2.3 5 2-1-2.3-4.8H17z"/>'],
  ['brush', 'B', 'Brush: paint the chosen piece', '<g transform="rotate(45 12 12)"><rect x="10.6" y="0.5" width="2.8" height="11" rx="1.4"/><rect x="9.6" y="11.5" width="4.8" height="3" rx=".6"/><path d="M9.6 14.5h4.8v1.8c0 2.6-1.1 5-2.4 6.2-1.3-1.2-2.4-3.6-2.4-6.2z" fill="currentColor" fill-opacity=".35"/></g>'],
  ['rect', 'U', 'Rectangle: drag an area', '<rect x="4" y="6" width="16" height="12" stroke-dasharray="3 2.2"/><rect x="2.6" y="4.6" width="2.8" height="2.8" fill="currentColor"/><rect x="18.6" y="4.6" width="2.8" height="2.8" fill="currentColor"/><rect x="2.6" y="16.6" width="2.8" height="2.8" fill="currentColor"/><rect x="18.6" y="16.6" width="2.8" height="2.8" fill="currentColor"/>'],
  ['fill', 'F', 'Fill: a room (up to its walls, indoors or outdoors like the tile you click) or, with a floor, a patch of the same floor', '<rect x="7.6" y="7.6" width="4" height="4" fill="currentColor" fill-opacity=".35"/><rect x="12.4" y="7.6" width="4" height="4" fill="currentColor" fill-opacity=".35"/><rect x="7.6" y="12.4" width="4" height="4" fill="currentColor" fill-opacity=".35"/><rect x="12.4" y="12.4" width="4" height="4" fill="currentColor" fill-opacity=".35"/><path d="M12 5.6V1.2M10.2 3 12 1.2 13.8 3M12 18.4v4.4M10.2 21 12 22.8 13.8 21M5.6 12H1.2M3 10.2 1.2 12 3 13.8M18.4 12h4.4M21 10.2 22.8 12 21 13.8"/>'],
  ['erase', 'E', 'Erase: remove walls, objects and items (floor stays)', '<g transform="rotate(-38 12 12)"><rect x="3" y="8" width="18" height="8" rx="1.6"/><path d="M10 8v8"/><path d="M4.6 8h5.4v8H4.6A1.6 1.6 0 0 1 3 14.4V9.6A1.6 1.6 0 0 1 4.6 8z" fill="currentColor" fill-opacity=".35"/></g><path d="M13 21.5h8" opacity=".55"/>'],
  ['erasebox', 'R', 'Erase a rectangle: drag over an area to clear its walls, objects and items (floor stays). Shift+drag does it with the eraser too', '<rect x="3" y="5" width="18" height="14" stroke-dasharray="3 2.2"/><g transform="rotate(-38 12 12) translate(3.5 3.2) scale(.7)"><rect x="3" y="8" width="18" height="8" rx="1.6"/><path d="M10 8v8"/><path d="M4.6 8h5.4v8H4.6A1.6 1.6 0 0 1 3 14.4V9.6A1.6 1.6 0 0 1 4.6 8z" fill="currentColor" fill-opacity=".35"/></g>'],
  ['chasmbox', 'K', 'Chasm and water edges: drag a box; every chasm, sea, banks or canal tile in it gets the right walls (paint it with that ground first)', '<path d="M2 9h7l3 3 3-3h7"/><path d="M9 9v4M15 9v4" opacity=".6"/><path d="M5 17.5c2-1 4 1 7 0s5-1 7 0" stroke-dasharray="2 1.6" opacity=".7"/><rect x="2.5" y="4" width="19" height="16" rx="1" stroke-dasharray="3 2.2" opacity=".55"/>'],
  ['pick', 'I', 'Pick: take what is on a tile as the brush', '<g transform="rotate(45 12 12)"><rect x="9.6" y="0.6" width="4.8" height="5.4" rx="2.4" fill="currentColor" fill-opacity=".35"/><rect x="8.4" y="6" width="7.2" height="2" rx=".6"/><path d="M10.6 8h2.8v9.4L12 20.4l-1.4-3z"/><path d="M10.6 13h2.8" opacity=".55"/></g><path d="M4.2 18.2c-.8 1.1-1.3 1.9-1.3 2.5a1.3 1.3 0 0 0 2.6 0c0-.6-.5-1.4-1.3-2.5z" fill="currentColor" stroke="none"/>'],
  ['copy', 'C', 'Copy and paste: drag to copy an area (floors, walls, objects, flags, items; not NPCs), then click to paste it, as often as you like. Shift+drag copies a new area, Esc forgets the copy', '<rect x="3" y="3" width="12" height="12" rx="1.2" stroke-dasharray="2.6 1.8"/><rect x="9" y="9" width="12" height="12" rx="1.2" fill="currentColor" fill-opacity=".35"/>'],
  ['pan', 'H', 'Move the view', '<g transform="translate(12 12.4) scale(.56) translate(-12 -12)" stroke-width="2.7"><path d="M8 13V6a1.5 1.5 0 0 1 3 0v6M11 11V4a1.5 1.5 0 0 1 3 0v7M14 11V5.5a1.5 1.5 0 0 1 3 0V13M17 9.5a1.5 1.5 0 0 1 3 0V15a6 6 0 0 1-6 6h-1a7 7 0 0 1-5.5-2.7L4.3 14a1.6 1.6 0 0 1 2.4-2l1.3 1.3"/></g><path d="M12 4.2V.9M10.5 2.4 12 .9l1.5 1.5M12 20.2v3M10.5 21.7 12 23.2l1.5-1.5M4.2 12H.9M2.4 10.5.9 12l1.5 1.5M19.8 12h3.3M21.6 10.5 23.1 12l-1.5 1.5"/>'],
];

// ---------------------------------------------------------------- helpers
const isErase = () => tool === 'erase' || tool === 'erasebox';
const RO = () => info.running && !info.live;     // view only: the server runs and live editing is not available
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  return r.json();
}
let toastT = 0;
function toast(msg, bad) {
  const t = $('#toast'); t.textContent = msg; t.style.display = 'block';
  t.style.borderLeftColor = bad ? 'var(--bad)' : 'var(--gold)';
  clearTimeout(toastT); toastT = setTimeout(() => t.style.display = 'none', bad ? 6000 : 3500);
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const wx = (x, y) => 16 * (x + y), wy = (x, y) => 8 * (x - y);
function screenToTile(sx, sy) {
  const px = (sx - W / 2) / zoom + cam.x, py = (sy - H / 2) / zoom + cam.y;
  const u = (px - 32) / 16, v = (py - 56) / 8;
  return { x: Math.round((u + v) / 2), y: Math.round((u - v) / 2) };
}
function tileToScreen(x, y) { return { sx: (wx(x, y) + 32 - cam.x) * zoom + W / 2, sy: (wy(x, y) + 56 - cam.y) * zoom + H / 2 }; }
function centerOn(x, y) { cam.x = wx(x, y) + 32; cam.y = wy(x, y) + 56; redraw(); }
function redraw() { needDraw = true; baseDirty = true; }
function redrawTop() { needDraw = true; }

// ---------------------------------------------------------------- sprites
const waiting = new Map();
function sprite(n) {
  if (!n) return null;
  let s = sprites.get(n);
  if (s) return s.img;
  s = { img: null }; sprites.set(n, s);
  const im = new Image();
  im.onload = () => {
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    try {
      const d = g.getImageData(0, 0, c.width, c.height), a = d.data;
      for (let i = 0; i < a.length; i += 4) if (a[i] > 240 && a[i + 1] < 16 && a[i + 2] > 240) a[i + 3] = 0;
      g.putImageData(d, 0, 0);
    } catch (e) {}
    s.img = c; redraw();
    const l = waiting.get(n); if (l) { waiting.delete(n); l.forEach(paintThumb); }
  };
  im.src = '/sprite/' + n + '?v=' + SPRITE_V;     // a new address every page load: a changed sprite shows after F5
  return null;
}
function thumb(n, w, h) {
  const c = document.createElement('canvas'); c.width = w; c.height = h || w; c.dataset.spr = n;
  paintThumb(c); return c;
}
function paintThumb(c) {
  const n = +c.dataset.spr, im = sprite(n), g = c.getContext('2d');
  g.clearRect(0, 0, c.width, c.height);
  if (!n) return;
  if (!im) { if (!waiting.has(n)) waiting.set(n, []); waiting.get(n).push(c); return; }
  const s = Math.min(c.width / im.width, c.height / im.height, 2);
  g.imageSmoothingEnabled = s < 1;
  g.drawImage(im, (c.width - im.width * s) / 2, (c.height - im.height * s) / 2 + (im.height > im.width ? 0 : c.height * .08), im.width * s, im.height * s);
  c.dispatchEvent(new Event('painted'));     // (mix / scatter cells redraw their little collage)
}

// ---------------------------------------------------------------- map data
function chunk(cx, cy) {
  const k = cx + ',' + cy;
  let c = chunks.get(k);
  if (c) return c.data;
  c = { data: null }; chunks.set(k, c);
  api(`/api/region?x0=${cx * CH}&y0=${cy * CH}&x1=${cx * CH + CH - 1}&y1=${cy * CH + CH - 1}`).then(d => { c.data = d; redraw(); });
  return null;
}
function refetch(tiles) {
  const seen = new Set();
  for (const [x, y] of tiles) {
    const cx = Math.floor(x / CH), cy = Math.floor(y / CH), k = cx + ',' + cy;
    if (seen.has(k)) continue; seen.add(k);
    const old = chunks.get(k), c = { data: old ? old.data : null }; chunks.set(k, c);
    api(`/api/region?x0=${cx * CH}&y0=${cy * CH}&x1=${cx * CH + CH - 1}&y1=${cy * CH + CH - 1}`).then(d => { c.data = d; redraw(); });
  }
}
function softReload() {     // the game's data changed: fetch what is on screen again, showing the old picture until the new one is here (no black flash)
  const v = visible();
  for (const [k, c] of [...chunks]) {
    const [cx, cy] = k.split(',').map(Number);
    if (cx * CH > v.x1 + CH || cx * CH + CH - 1 < v.x0 - CH || cy * CH > v.y1 + CH || cy * CH + CH - 1 < v.y0 - CH || !c.data) { chunks.delete(k); continue; }
    const n = { data: c.data }; chunks.set(k, n);
    api(`/api/region?x0=${cx * CH}&y0=${cy * CH}&x1=${cx * CH + CH - 1}&y1=${cy * CH + CH - 1}`).then(d => { if (chunks.get(k) === n && d && !d.error) { n.data = d; redraw(); } });
  }
}
function T(x, y) {
  if (x < 0 || y < 0 || x >= MAPX || y >= MAPX) return null;
  const d = chunk(Math.floor(x / CH), Math.floor(y / CH));
  return d ? { d, i: (y - d.y0) * d.w + (x - d.x0) } : null;
}

// ---------------------------------------------------------------- the game client's ground
// The Godot client draws natural ground itself (soft wavy edges where grounds meet, banks below water, curbs below
// paving, the dark at the foot of walls) from one atlas, sprite 40400. This is the same drawing, on the graphics card,
// so the editor shows the map as players see it. The tables and the shader are copies of the client's GroundKinds.cs,
// GroundWarp.cs, WallShade.cs and ground_bake.gdshader (branch feat/ground-overhaul): change them together.
const GROUND_ATLAS = 40400;
const GROUND_KINDS = [      // [name, priority, lifts, sunken, [first, last] ...]; the place in this list is the id - 1
  ['grass', 27, 1, 0, [551, 554], [35004, 35049], [35104, 35149], [35204, 35249], [35254, 35299], [35304, 35349], [35354, 35399],
    [35404, 35449], [35454, 35499], [35504, 35549], [35604, 35649], [35704, 35749], [35754, 35799], [35804, 35849], [36104, 36149]],
  ['marsh grass', 22, 1, 0, [35700, 35703], [35650, 35695], [35850, 35995]],
  ['path', 3, 0, 0, [35000, 35003]], ['marsh mud', 2, 0, 0, [35750, 35753]], ['murky water', 0, 0, 1, [35800, 35803]],
  ['dusty path', 11, 0, 0, [35100, 35103]], ['pale sand', 17, 0, 0, [35200, 35203]], ['golden sand', 16, 0, 0, [35250, 35253]],
  ['dune sand', 15, 0, 0, [35300, 35303]], ['red desert', 12, 0, 0, [35350, 35353]], ['soft snow', 21, 0, 0, [35400, 35403]],
  ['bluish snow', 20, 0, 0, [35450, 35453]], ['bright snow', 19, 0, 0, [35600, 35603]], ['clear water', 1, 0, 1, [35500, 35503]],
  ['snowy grass', 23, 1, 0, [36100, 36103], [36150, 36287]], ['ash', 10, 0, 0, [37100, 37103], [37108, 37245]],
  ['cinders', 4, 0, 0, [37104, 37107]], ['forest floor', 28, 1, 0, [1118, 1118]], ['swamp', 24, 1, 0, [1003, 1003], [1005, 1007]],
  ['dark forest', 26, 1, 0, [16728, 16728]], ['flower meadow', 25, 1, 0, [989, 989]], ['dark stone', 7, 0, 0, [402, 402]],
  ['stone ground', 8, 0, 0, [500, 500]], ['rocky ground', 9, 0, 0, [950, 958]], ['red rock', 5, 0, 0, [558, 558]],
  ['cave', 6, 0, 0, [1014, 1014]], ['desert sand', 14, 0, 0, [1002, 1002]], ['dunes', 13, 0, 0, [116, 116]],
  ['frost', 18, 0, 0, [16670, 16673]],
];
const GROUND_LOOSE = 253, GROUND_OTHER = 254, GROUND_PAVED = 255;
const GROUND_ID = new Uint8Array(65536).fill(GROUND_OTHER);
GROUND_ID[0] = 0;
for (const [first, last] of [[542, 550], [171, 175], [808, 811], [1052, 1052], [1100, 1100], [1158, 1158], [37020, 37023], [37060, 37063]])
  for (let n = first; n <= last; n++) GROUND_ID[n] = GROUND_PAVED;
GROUND_KINDS.forEach((k, index) => k.slice(4).forEach(([first, last]) => { for (let n = first; n <= last; n++) GROUND_ID[n] = index + 1; }));
// WallShade.Casts: a standing object taller than a floor, but not a tree or a plant (items and doors aren't in d.f)
const SHADELESS_TREES = new Set([320, 356, 358, 360, 362, 880, 882, 884, 1112, 1114, 1116, 1238, 1240]);
const castsWallShade = n => n && !SHADELESS_TREES.has(n) && !(n >= 38000 && n < 39000) && (sprite(n) || { height: 0 }).height > 32;

function groundWarpTable() {        // GroundWarp.cs: rg = map-space shift of the edge, 32 steps a tile, repeating every 16 tiles
  const LARGE = [[1, 0, 1], [0, 1, 1], [1, 1, .8], [1, -1, .8], [2, 1, .5], [1, 2, .5], [2, -1, .45], [1, -2, .45], [3, 1, .25], [1, 3, .25]];
  const SMALL = [[3, 2, 1], [2, 3, 1], [3, -2, .9], [2, -3, .9], [4, 1, .6], [1, 4, .6], [5, 2, .4], [2, 5, .4], [4, -3, .4]];
  const waveSet = (waves, period, seed) => {
    const phases = waves.map((w, index) => {
      let mixed = (Math.imul(seed, 374761393) + Math.imul(index, 668265263)) >>> 0;
      mixed = Math.imul(mixed ^ (mixed >>> 13), 1274126177) >>> 0;
      return ((mixed ^ (mixed >>> 16)) >>> 0) % 65536 / 65536 * 2 * Math.PI;
    });
    const total = waves.reduce((sum, w) => sum + w[2], 0);
    return (u, v) => { let sum = 0; waves.forEach((w, index) => { sum += w[2] * Math.sin(2 * Math.PI * (w[0] * u + w[1] * v) / period + phases[index]); }); return .5 + .5 * sum / total; };
  };
  const smallU = waveSet(SMALL, 8, 91), largeU = waveSet(LARGE, 16, 93), smallV = waveSet(SMALL, 8, 97), largeV = waveSet(LARGE, 16, 95);
  const side = 512, table = new Float32Array(side * side * 2);
  for (let row = 0; row < side; row++) for (let column = 0; column < side; column++) {
    const u = (column + .5) / 32, v = (row + .5) / 32, at = (row * side + column) * 2;
    table[at] = .18 * (smallU(u, v) - .5) + .08 * (largeU(u, v) - .5);
    table[at + 1] = .18 * (smallV(u, v) - .5) + .08 * (largeV(u, v) - .5);
  }
  return table;
}

const GROUND_SHADER = `#version 300 es
precision highp float; precision highp int; precision highp usampler2D;
uniform usampler2D tiles;       // per tile in view: r = ground id (0 none, natural 1.., 253 loose paving, 254 other floor, 255 paving), g = a wall stands there
uniform sampler2D atlas, warp;
uniform ivec2 tile_base, tile_count;
uniform vec2 cam, screen; uniform float zoom;
uniform int ground_count; uniform int ground_priority[64]; uniform int ground_traits[64];
out vec4 outColour;
const int NONE = 0, DECK = 254, PAVED = 255, LIFTS = 1, SUNKEN = 2;
const float TEXELS_PER_TILE = 32.0, PATTERN_TILES = 4.0, WARP_PERIOD = 16.0, PULL_RADIUS = 1.0, OWN_GROUND_REACH = 0.3;
const int BANK_HEIGHT = 4, BANK_SHADOW = 3, RAISED_FACE = 3, RAISED_SHADOW = 2;
const float SHADOW_DARKENING = 0.72, WALL_SHADE_REACH = 1.25, WALL_SHADE_DEPTH = 0.45;
const vec3 LIFTED_TINT = vec3(1.12, 1.15, 1.05);
const vec3 BANK[4] = vec3[](vec3(124.0, 100.0, 68.0), vec3(98.0, 78.0, 54.0), vec3(80.0, 63.0, 44.0), vec3(64.0, 50.0, 36.0));
const vec3 CURB[3] = vec3[](vec3(176.0, 172.0, 164.0), vec3(104.0, 100.0, 94.0), vec3(78.0, 74.0, 70.0));
const vec3 DECK_EDGE[3] = vec3[](vec3(92.0, 60.0, 34.0), vec3(68.0, 44.0, 26.0), vec3(50.0, 32.0, 18.0));
uvec4 tile_data(ivec2 tile) {
  ivec2 at = tile - tile_base;
  if (at.x < 0 || at.y < 0 || at.x >= tile_count.x || at.y >= tile_count.y) return uvec4(0u);
  return texelFetch(tiles, at, 0);
}
int ground_at_tile(ivec2 tile) { return int(tile_data(tile).r); }
bool is_ground(int id) { return id >= 1 && id <= ground_count; }
int priority(int id) { return ground_priority[id]; }
bool lifts(int id) { return (ground_traits[id] & LIFTS) != 0; }
bool sunken(int id) { return (ground_traits[id] & SUNKEN) != 0; }
void locate(ivec2 pixel, out ivec2 tile, out vec2 position) {     // tile (x, y)'s diamond is centred on (16 (x + y) + 32, 8 (x - y) + 56)
  float across = (float(pixel.x) + 0.5 - 32.0) / 16.0;
  float down = (float(pixel.y) - 56.0) / 8.0;
  position = vec2((across + down) / 2.0 + 0.5, (across - down) / 2.0 + 0.5);
  if (fract(down) == 0.0) {
    float sum = 2.0 * round((across - down) / 2.0) + down;
    tile = ivec2(int(floor((sum + down) / 2.0 + 0.5)), int(floor((sum - down) / 2.0 + 0.5)));
  } else tile = ivec2(floor(position));
}
vec2 warped(vec2 position) {
  ivec2 cell = ivec2(mod(floor(position * TEXELS_PER_TILE), WARP_PERIOD * TEXELS_PER_TILE));
  return position + texelFetch(warp, cell, 0).rg;
}
int pulled(int id, int centre) { return is_ground(id) ? id : centre; }
int ground_at(ivec2 pixel) {
  ivec2 tile; vec2 position; locate(pixel, tile, position);
  int centre = ground_at_tile(tile);
  if (!is_ground(centre)) return centre;
  vec2 point = warped(position), own = vec2(tile) + 0.5;
  if (abs(point.x - own.x) <= OWN_GROUND_REACH && abs(point.y - own.y) <= OWN_GROUND_REACH) return centre;
  int ids[9]; float pulls[9]; int count = 0;
  for (int sy = -1; sy <= 1; sy++) for (int sx = -1; sx <= 1; sx++) {
    ivec2 near = tile + ivec2(sx, sy);
    vec2 offset = point - (vec2(near) + 0.5), square = offset * offset;
    float reach = max(0.0, 1.0 - sqrt(dot(square, square)) / (PULL_RADIUS * PULL_RADIUS));
    int id = pulled(ground_at_tile(near), centre), slot = count;
    for (int known = 0; known < count; known++) if (ids[known] == id) slot = known;
    if (slot == count) { ids[count] = id; pulls[count] = 0.0; count++; }
    pulls[slot] += reach * reach;
  }
  int strongest = centre; float strongest_pull = 0.0;
  for (int known = 0; known < count; known++) if (ids[known] == centre) strongest_pull = pulls[known];
  for (int known = 0; known < count; known++) {
    bool stronger = pulls[known] > strongest_pull;
    bool tie_to_lower = pulls[known] == strongest_pull && strongest != centre && ids[known] < strongest;
    if (stronger || tie_to_lower) { strongest = ids[known]; strongest_pull = pulls[known]; }
  }
  return strongest;
}
float wall_shade(ivec2 tile, vec2 position) {
  float covered = 0.0;
  for (int sy = -1; sy <= 1; sy++) for (int sx = -1; sx <= 1; sx++) {
    ivec2 near = tile + ivec2(sx, sy);
    if (tile_data(near).g > 0u) {
      vec2 offset = position - (vec2(near) + 0.5);
      float closeness = max(0.0, 1.0 - dot(offset, offset) / (WALL_SHADE_REACH * WALL_SHADE_REACH));
      covered += closeness * closeness;
    }
  }
  return 1.0 - WALL_SHADE_DEPTH * smoothstep(0.0, 1.0, min(covered, 1.0));
}
int raised_at(ivec2 pixel) { ivec2 tile; vec2 position; locate(pixel, tile, position); return ground_at_tile(tile); }
vec3 pattern(int id, vec2 position) {
  ivec2 texel = ivec2(floor(mod(position, PATTERN_TILES) * TEXELS_PER_TILE)) + ivec2(0, (id - 1) * int(PATTERN_TILES * TEXELS_PER_TILE));
  return texelFetch(atlas, texel, 0).rgb;
}
bool plain_tile(ivec2 tile, int centre) {
  for (int sy = -1; sy <= 1; sy++) for (int sx = -1; sx <= 1; sx++) {
    int near = ground_at_tile(tile + ivec2(sx, sy));
    if (near != centre && near != NONE) return false;
  }
  return true;
}
void main() {
  vec2 onScreen = vec2(gl_FragCoord.x, screen.y - gl_FragCoord.y);
  ivec2 pixel = ivec2(floor((onScreen - screen / 2.0) / zoom + cam));
  ivec2 tile; vec2 position; locate(pixel, tile, position);
  int centre = ground_at_tile(tile);
  vec4 colour;
  if (!is_ground(centre)) {
    float shade = centre == NONE ? 1.0 : wall_shade(tile, position);
    colour = vec4(0.0, 0.0, 0.0, 1.0 - shade);
  } else if (plain_tile(tile, centre)) {
    colour = vec4(pattern(centre, position) * wall_shade(tile, position), 1.0);
  } else {
    int id = ground_at(pixel);
    vec3 c = pattern(id, position);
    bool edged = false;
    int reach = sunken(id) ? BANK_HEIGHT + BANK_SHADOW : RAISED_FACE + RAISED_SHADOW;
    for (int up = 1; up <= reach && !edged; up++) {
      int above_tile = raised_at(pixel - ivec2(0, up));
      if (above_tile == PAVED || (above_tile == DECK && sunken(id))) {
        edged = true;
        if (up <= RAISED_FACE) c = (above_tile == PAVED ? CURB[up - 1] : DECK_EDGE[up - 1]) / 255.0;
        else if (up <= RAISED_FACE + RAISED_SHADOW) c *= SHADOW_DARKENING;
      } else if (sunken(id)) {
        int above = ground_at(pixel - ivec2(0, up));
        if (is_ground(above) && !sunken(above)) { edged = true; c = up <= BANK_HEIGHT ? BANK[up - 1] / 255.0 : c * SHADOW_DARKENING; }
      }
    }
    if (!edged) {
      bool lower_nearby = false;
      ivec2 steps[4] = ivec2[](ivec2(1, 0), ivec2(-1, 0), ivec2(0, 1), ivec2(0, -1));
      for (int index = 0; index < 4 && !lower_nearby; index++) {
        int near = ground_at(pixel + steps[index]);
        lower_nearby = is_ground(near) && priority(near) < priority(id);
      }
      if (lower_nearby && lifts(id)) c = min(c * LIFTED_TINT, vec3(1.0));
    }
    colour = vec4(c * wall_shade(tile, position), 1.0);
  }
  outColour = vec4(colour.rgb * colour.a, colour.a);
}`;

const groundGL = { canvas: null, gl: null, program: null, failed: false, atlasReady: false, tiles: null, atlas: null, warp: null, loc: {} };
function groundSetUp() {
  if (groundGL.gl || groundGL.failed) return groundGL.gl;
  const canvas = document.createElement('canvas'), gl = canvas.getContext('webgl2', { premultipliedAlpha: true });
  if (!gl) { groundGL.failed = true; return null; }
  const shader = (type, text) => { const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
  try {
    const program = gl.createProgram();
    gl.attachShader(program, shader(gl.VERTEX_SHADER, '#version 300 es\nin vec2 corner; void main() { gl_Position = vec4(corner, 0.0, 1.0); }'));
    gl.attachShader(program, shader(gl.FRAGMENT_SHADER, GROUND_SHADER));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    groundGL.program = program;
  } catch (e) { console.error('ground shader:', e); groundGL.failed = true; return null; }
  gl.useProgram(groundGL.program);
  const corners = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, corners);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const at = gl.getAttribLocation(groundGL.program, 'corner'); gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
  const texture = (unit) => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE); return t; };
  groundGL.tiles = texture(0); groundGL.atlas = texture(1); groundGL.warp = texture(2);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG32F, 512, 512, 0, gl.RG, gl.FLOAT, groundWarpTable());
  const uniform = name => gl.getUniformLocation(groundGL.program, name);
  gl.uniform1i(uniform('tiles'), 0); gl.uniform1i(uniform('atlas'), 1); gl.uniform1i(uniform('warp'), 2);
  gl.uniform1i(uniform('ground_count'), GROUND_KINDS.length);
  const priorities = new Int32Array(64), traits = new Int32Array(64);
  GROUND_KINDS.forEach((k, index) => { priorities[index + 1] = k[1]; traits[index + 1] = (k[2] ? 1 : 0) | (k[3] ? 2 : 0); });
  gl.uniform1iv(uniform('ground_priority'), priorities); gl.uniform1iv(uniform('ground_traits'), traits);
  for (const name of ['tile_base', 'tile_count', 'cam', 'screen', 'zoom']) groundGL.loc[name] = uniform(name);
  groundGL.canvas = canvas; groundGL.gl = gl;
  return gl;
}
// GroundKinds.Settle: paving stands on a curb only inside a paved 2 x 2 block; stepping stones lie flat
function inPavedBlock(x, y) {
  const paved = (px, py) => { const t = T(px, py); return !!t && GROUND_ID[t.d.g[t.i]] === GROUND_PAVED; };
  return [[1, 1], [1, -1], [-1, 1], [-1, -1]].some(([sx, sy]) => paved(x + sx, y) && paved(x, y + sy) && paved(x + sx, y + sy));
}
// Draws the game's ground over the floors just drawn into g2 (the base picture, in screen pixels); false when it can't
// (no WebGL 2, or the atlas isn't loaded yet), so the plain floors stay.
function drawGround(v) {
  const gl = groundSetUp();
  if (!gl) return false;
  if (!groundGL.atlasReady) {
    const atlas = sprite(GROUND_ATLAS);
    if (!atlas) return false;
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, groundGL.atlas);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, atlas);
    groundGL.atlasReady = true;
  }
  const x0 = v.x0 - 1, y0 = v.y0 - 1, w = v.x1 - v.x0 + 3, h = v.y1 - v.y0 + 3, data = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const t = T(x0 + x, y0 + y);
    if (!t) continue;
    const at = (y * w + x) * 4, g = t.d.g[t.i];
    data[at] = g === 1008 ? 0 : GROUND_ID[g];
    if (data[at] === GROUND_PAVED && !inPavedBlock(x0 + x, y0 + y)) data[at] = GROUND_LOOSE;
    data[at + 1] = castsWallShade(t.d.f[t.i]) ? 1 : 0;
  }
  if (groundGL.canvas.width !== W || groundGL.canvas.height !== H) { groundGL.canvas.width = W; groundGL.canvas.height = H; }
  gl.viewport(0, 0, W, H);
  gl.useProgram(groundGL.program);
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, groundGL.tiles);
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8UI, w, h, 0, gl.RGBA_INTEGER, gl.UNSIGNED_BYTE, data);
  gl.uniform2i(groundGL.loc.tile_base, x0, y0); gl.uniform2i(groundGL.loc.tile_count, w, h);
  gl.uniform2f(groundGL.loc.cam, cam.x, cam.y); gl.uniform2f(groundGL.loc.screen, W, H); gl.uniform1f(groundGL.loc.zoom, zoom);
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
  gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  g2.save(); g2.setTransform(1, 0, 0, 1, 0, 0); g2.drawImage(groundGL.canvas, 0, 0); g2.restore();
  return true;
}

// ---------------------------------------------------------------- drawing
function visible() {
  const pts = [[0, 0], [W, 0], [0, H], [W, H]].map(([sx, sy]) => {
    const px = (sx - W / 2) / zoom + cam.x, py = (sy - H / 2) / zoom + cam.y;
    const u = (px - 32) / 16, v = (py - 56) / 8;
    return [(u + v) / 2, (u - v) / 2];
  });
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  return { x0: Math.max(0, Math.floor(Math.min(...xs)) - 2), x1: Math.min(MAPX - 1, Math.ceil(Math.max(...xs)) + 8),
           y0: Math.max(0, Math.floor(Math.min(...ys)) - 8), y1: Math.min(MAPX - 1, Math.ceil(Math.max(...ys)) + 2) };
}
let g2 = bctx;
function put(n, x, y, a) {
  const im = sprite(n);
  if (!im) return;
  if (a !== undefined) g2.globalAlpha = a;
  g2.drawImage(im, wx(x, y) - im.width / 2 + 32, wy(x, y) - im.height + 64);
  if (a !== undefined) g2.globalAlpha = 1;
}
function diamond(x, y, c) {
  c = c || g2;
  const cx = wx(x, y) + 32, cy = wy(x, y) + 56;
  c.beginPath(); c.moveTo(cx - 16, cy); c.lineTo(cx, cy - 8); c.lineTo(cx + 16, cy); c.lineTo(cx, cy + 8); c.closePath();
}
function draw() {
  needDraw = false;
  const v = visible();
  if (baseDirty) {
    baseDirty = false;
    if (base.width !== W || base.height !== H) { base.width = W; base.height = H; }
    g2 = bctx;
    g2.setTransform(1, 0, 0, 1, 0, 0);
    g2.fillStyle = '#050506'; g2.fillRect(0, 0, W, H);
    g2.setTransform(zoom, 0, 0, zoom, W / 2 - cam.x * zoom, H / 2 - cam.y * zoom);
    g2.imageSmoothingEnabled = zoom < 1;
    if (show.floors) for (let y = v.y1; y >= v.y0; y--) for (let x = v.x0; x <= v.x1; x++) {
      const t = T(x, y);
      if (!t) continue;
      const g = t.d.g[t.i];
      if (g && g !== 1008) put(g, x, y);
    }
    if (show.floors && show.ground) drawGround(v);
    const fl = [...flagOn];
    if (fl.length || show.grid || show.light) {
      g2.lineWidth = 1 / zoom;
      for (let y = v.y1; y >= v.y0; y--) for (let x = v.x0; x <= v.x1; x++) {
        const t = T(x, y);
        if (!t) continue;
        const f = t.d.fl[t.i];
        if (show.light && t.d.g[t.i] !== 1008) {
          const lit = (f >>> 12) & 1, l = lit ? 64 : t.d.li[t.i];
          const a = Math.max(0, Math.min(.86, 1 - l / 48));
          if (a > .02) { diamond(x, y); g2.fillStyle = `rgba(0,0,8,${a})`; g2.fill(); }
        }
        for (const b of fl) if ((f >>> b) & 1) { diamond(x, y); g2.fillStyle = FCOL[b] + '70'; g2.fill(); }
        if (show.grid && zoom >= .45) { diamond(x, y); g2.strokeStyle = 'rgba(255,255,255,.13)'; g2.stroke(); }
      }
    }
    const chars = show.chars && zoom >= .3;
    for (let y = v.y1; y >= v.y0; y--) for (let x = v.x0; x <= v.x1; x++) {
      const t = T(x, y);
      if (!t) continue;
      const d = t.d, i = t.i;
      if (show.walls && d.f[i]) put(d.f[i], x, y, show.see ? .28 : undefined);
      if (show.items && d.it[i]) put(d.it[i], x, y);
      if (chars && d.ch[i]) put(d.ch[i], x, y);
      else if (chars && d.pc && d.pc[i]) {     // waiting to (re)spawn: faded, on a dashed ring
        diamond(x, y); g2.setLineDash([3 / zoom, 3 / zoom]); g2.lineWidth = 1.5 / zoom; g2.strokeStyle = 'rgba(255,211,106,.85)'; g2.stroke(); g2.setLineDash([]);
        put(d.pc[i], x, y, .6);
      }
    }
    drawMini(v);
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.drawImage(base, 0, 0);
  ctx.setTransform(zoom, 0, 0, zoom, W / 2 - cam.x * zoom, H / 2 - cam.y * zoom);
  if (rect) {
    ctx.fillStyle = (isErase() && !rect.learn && !rect.rug && !rect.zone) || rect.alt ? 'rgba(255,70,50,.4)' : 'rgba(214,164,67,.33)';
    for (let y = Math.min(rect.a.y, rect.b.y); y <= Math.max(rect.a.y, rect.b.y); y++)
      for (let x = Math.min(rect.a.x, rect.b.x); x <= Math.max(rect.a.x, rect.b.x); x++) { diamond(x, y, ctx); ctx.fill(); }
  }
  zonesOverlay(ctx);
  waypointsOverlay(ctx);
  if (clip && tool === 'copy' && hover && !rect) {      // where a paste would go
    const b = [hover.x, hover.y, hover.x + clip.w - 1, hover.y + clip.h - 1];
    zoneBoxPath(b, ctx); ctx.fillStyle = 'rgba(111,176,255,.16)'; ctx.fill();
    ctx.setLineDash([6 / zoom, 4 / zoom]); ctx.lineWidth = 2 / zoom; ctx.strokeStyle = '#6fb0ff'; ctx.stroke(); ctx.setLineDash([]);
  }
  if (hover && tool !== 'pan') {
    const er = isErase();          // the eraser: red, crossed out
    ctx.lineWidth = (er ? 2 : 1.6) / zoom; ctx.strokeStyle = er ? '#ff5544' : '#ffd36a'; ctx.fillStyle = 'rgba(255,70,50,.28)';
    for (const [x, y] of footprint(hover.x, hover.y)) {
      diamond(x, y, ctx); if (er) ctx.fill(); ctx.stroke();
      if (er) { const a = wx(x, y) + 32, b = wy(x, y) + 56; ctx.beginPath(); ctx.moveTo(a - 8, b - 4); ctx.lineTo(a + 8, b + 4); ctx.moveTo(a + 8, b - 4); ctx.lineTo(a - 8, b + 4); ctx.stroke(); }
    }
  }
  if (selTile) { diamond(selTile.x, selTile.y, ctx); ctx.lineWidth = 2.2 / zoom; ctx.strokeStyle = '#6fb0ff'; ctx.stroke(); }
  if (selPatrol && selTile) {    // its patrol route: stop to stop, and back to the first
    const P = selPatrol.slice(1), c = (p) => [wx(p[0], p[1]) + 32, wy(p[0], p[1]) + 56];
    ctx.lineWidth = 2 / zoom; ctx.strokeStyle = 'rgba(111,176,255,.9)'; ctx.setLineDash([6 / zoom, 4 / zoom]);
    ctx.beginPath(); P.forEach((p, i) => { const [a, b] = c(p); i ? ctx.lineTo(a, b) : ctx.moveTo(a, b); }); if (P.length > 1) ctx.closePath(); ctx.stroke(); ctx.setLineDash([]);
    ctx.font = `bold ${12 / zoom}px system-ui`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    P.forEach((p, i) => { const [a, b] = c(p); ctx.fillStyle = '#1b3a66'; ctx.beginPath(); ctx.arc(a, b, 8 / zoom, 0, 7); ctx.fill(); ctx.fillStyle = '#cfe4ff'; ctx.fillText(i + 1, a, b); });
  }
  // area names, in screen space
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  if (show.npcnames && show.chars && zoom >= .3) {     // names over the characters
    ctx.font = `600 ${zoom >= .7 ? 12 : 10}px system-ui, Segoe UI, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    for (let y = v.y1; y >= v.y0; y--) for (let x = v.x0; x <= v.x1; x++) {
      const t = T(x, y);
      if (!t || !t.d.nm) continue;
      const n = t.d.nm[t.i];
      if (!n) continue;
      const p = tileToScreen(x, y), ty = p.sy - 68 * zoom;
      if (p.sx < -60 || p.sx > W + 60 || ty < -20 || ty > H + 20) continue;
      const w = ctx.measureText(n[0]).width + 8;
      ctx.fillStyle = 'rgba(10,10,12,.62)'; ctx.fillRect(p.sx - w / 2, ty - 8, w, 16);
      ctx.fillStyle = n[1] === 1 ? '#8fc4ff' : n[1] === 2 ? 'rgba(255,211,106,.6)' : '#f3e6c4';
      ctx.fillText(n[0], p.sx, ty + 1);
    }
  }
  if (show.names && zoom >= .35) {
    ctx.font = '600 12px system-ui, Segoe UI, sans-serif'; ctx.textBaseline = 'middle';
    const used = [];
    for (const a of info.areas) {
      if (a[2] < v.x0 || a[0] > v.x1 || a[3] < v.y0 || a[1] > v.y1) continue;
      if ((a[2] - a[0]) * (a[3] - a[1]) < 12) continue;
      const p = tileToScreen((a[0] + a[2]) / 2, (a[1] + a[3]) / 2);
      if (p.sx < 0 || p.sy < 0 || p.sx > W || p.sy > H) continue;
      if (used.some(u => Math.abs(u[0] - p.sx) < 110 && Math.abs(u[1] - p.sy) < 22)) continue;
      used.push([p.sx, p.sy]);
      const w = ctx.measureText(a[4]).width + 14;
      ctx.fillStyle = 'rgba(20,18,12,.78)'; ctx.strokeStyle = 'rgba(214,164,67,.5)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.roundRect(p.sx - w / 2, p.sy - 10, w, 20, 4); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#f3d79b'; ctx.textAlign = 'center'; ctx.fillText(a[4], p.sx, p.sy + 1);
    }
  }
}
function loop() {
  try {
    if (!W || !H) { const r = $('#view').getBoundingClientRect(); if (r.width && r.height) resize(); }   // the map area got its size
    else if (needDraw) draw();
  } catch (e) { console.error(e); }      // never let one bad frame stop the drawing for good
  requestAnimationFrame(loop);
}

// ---------------------------------------------------------------- minimap and world map
const mini = new Image(); let miniOk = false;
document.addEventListener('click', async e => {       // the minimap's redraw button
  if (!e.target || e.target.id !== 'mrf') return;
  e.stopPropagation(); toast('Redrawing the minimap…');
  const r = await api('/api/minimap', {});
  if (r.error) return toast(r.error, true);
  mini.onload = () => { miniOk = true; redraw(); }; mini.src = '/minimap.png?v=' + Date.now(); toast(r.msg);
}, true);
function drawMap(c, v) {
  const g = c.getContext('2d');
  g.drawImage(mini, 0, 0, 1024, 1024);
  if (!v) return;
  g.strokeStyle = '#ffd36a'; g.lineWidth = c === $('#mcv') ? 10 : 4;
  g.strokeRect(v.y0, v.x0, Math.max(10, v.y1 - v.y0), Math.max(10, v.x1 - v.x0));   // minimap: column = map y, row = map x
}
function drawMini(v) { if (miniOk) drawMap($('#mcv'), v); }
function mapClick(e) {
  const r = e.target.getBoundingClientRect();
  const x = Math.floor((e.clientY - r.top) / r.height * 1024), y = Math.floor((e.clientX - r.left) / r.width * 1024);
  if (destPick) { setDestination({ x, y }); return; }    // a portal's destination, picked on the world map
  centerOn(x, y);
}
$('#mcv').onclick = mapClick;
$('#wcv').onclick = e => { mapClick(e); toggleWorld(false); };
function toggleWorld(on) {
  if (!miniOk) return toast('No world map picture found (docs/world_minimap.png).', true);
  const w = $('#world'); on = on === undefined ? w.style.display !== 'grid' : on;
  w.style.display = on ? 'grid' : 'none';
  if (on) drawMap($('#wcv'), visible());
}

// ---------------------------------------------------------------- left panel
let npcSub = 'world', newNpc = null;    // NPCs tab: In the world / Blueprints; the + New NPC form
const TABS = { builder: 'Builder', floors: 'Floors', areas: 'Areas', walls: 'Walls', objects: 'Objects', items: 'Items', npcs: 'NPCs', merchants: 'Merchants', flags: 'Flags', zones: 'Zones', waypoints: 'Waypoints' };
const TAB_ICONS = {      // the editor's own icons, same set as the toolbar
  builder: '<path d="M14 4l6 6-3 3-6-6z"/><path d="M11 7 3.5 14.5a2 2 0 0 0 0 2.8l3.2 3.2a2 2 0 0 0 2.8 0L17 13"/>',
  floors: '<path d="M12 4 21 9.5 12 15 3 9.5z" fill="currentColor" fill-opacity=".25"/><path d="M12 4 21 9.5 12 15 3 9.5z"/><path d="M3 13.5 12 19l9-5.5" opacity=".6"/>',
  walls: '<path d="M3 5h18v14H3z"/><path d="M3 9.7h18M3 14.3h18M9 5v4.7M15 5v4.7M6 9.7v4.6M12 9.7v4.6M18 9.7v4.6M9 14.3V19M15 14.3V19"/>',
  objects: '<path d="M6 5h12l1 3v11H5V8z"/><path d="M5 8h14M5 13h14M10 13v3h4v-3"/>',
  items: '<path d="M19 3l-9.5 9.5M19 3v4l-8 8M19 3h-4l-8 8"/><path d="M6.5 13.5l4 4M4 20l3.5-3.5"/>',
  npcs: '<path d="M12 3c-4 0-6.5 3.5-6.5 8.5V21h13v-9.5C18.5 6.5 16 3 12 3z"/><path d="M8.5 13c.5-3 1.8-4.5 3.5-4.5s3 1.5 3.5 4.5c-1 1.5-2.2 2-3.5 2s-2.5-.5-3.5-2z"/>',
  flags: '<path d="M5 21V3"/><path d="M5 4h13l-3 4 3 4H5"/>',
  areas: '<path d="M7 3 3.5 10h7z"/><path d="M7 10v4"/><circle cx="16.5" cy="8" r="3.5"/><path d="M16.5 11.5V15"/><path d="M2 18c3-2 6-2 10 0s7 2 10 0" opacity=".7"/><path d="M2 21.5c3-2 6-2 10 0s7 2 10 0" opacity=".4"/>',
  zones: '<path d="M3 4h9v6h9v10H3z" fill="currentColor" fill-opacity=".22"/><path d="M3 4h9v6h9v10H3z"/><path d="M12 10v4H3" stroke-dasharray="2 2" opacity=".7"/>',
  waypoints: '<ellipse cx="12" cy="14" rx="9" ry="5"/><ellipse cx="12" cy="14" rx="5" ry="2.6" opacity=".7"/><path d="M12 3v8M9 6l3-3 3 3"/>',
  title: '<path d="M12 3 21 12 12 21 3 12z"/>',
  merchants: '<path d="M5 8h14l-1.2 12H6.2z" fill="currentColor" fill-opacity=".22"/><path d="M5 8h14l-1.2 12H6.2z"/><path d="M9 8V6.5a3 3 0 0 1 6 0V8"/>',
};
// facing, named the way the minimap shows it (north = smaller x, west = smaller y); the game's DX_ numbers
const FACE = [[2, 'N', 'north (−x)'], [4, 'E', 'east (+y)'], [1, 'S', 'south (+x)'], [3, 'W', 'west (−y)']];
const FACEN = { 1: 'south', 2: 'north', 3: 'west', 4: 'east' };
function faceRow(cur, onpick, disabled) {
  const d = document.createElement('div'); d.className = 'face';
  d.innerHTML = '<span style="color:var(--dim2);font-size:12px;margin-right:2px">Facing</span>' + FACE.map(([v, k, t]) => `<button data-d="${v}" title="${t}" class="${v === cur ? 'on' : ''}" ${disabled ? 'disabled' : ''}>${k}</button>`).join('');
  d.querySelectorAll('button').forEach(b => b.onclick = () => { d.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); onpick(+b.dataset.d); });
  return d;
}
// Many templates look the same and differ only in their settings (each locked door its own key, each portal its own
// destination, each exploration point its own experience): the builder shows one of each look, and the placed piece
// gets its own settings in the tile panel. "Show every version" (or searching a template number) lists them all.
let allVersions = false;
try { allVersions = localStorage.getItem('myv2.allversions') === '1'; } catch (e) {}
// one cell per look: the same picture in the same category is one piece (chests with their own contents, portals with
// their own destinations, locked doors with their own keys: the placed piece gets its settings in the tile panel)
const lookKey = t => [t[2], t[6], t[5] & 3, (t[5] & 2) && !t[6] ? 'w' : objectKind(t)].join(':');
function onePerLook(list) {
  const groups = new Map();
  for (const t of list) { const k = lookKey(t); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(t); }
  const out = [];
  for (const g of groups.values()) {
    // the one to place: no key / lock of its own first (doors), then the most used in the world, then the lowest number
    const pick = g.slice().sort((a, b) => ((a[4] === 2 && a[11]) - (b[4] === 2 && b[11])) || ((b[10] || 0) - (a[10] || 0)) || a[0] - b[0])[0];
    const rep = pick.slice(); rep.versions = g;
    if (g.length > 1) rep[1] = pick[1].replace(/^(Unlocked|Locked)\s+/i, '').replace(/(\s+([IVXLC]+|[\d/#.:-]+))+$/, '').replace(/^Explotation/, 'Exploration') || pick[1];
    out.push(rep);
  }
  return out;
}
function cats(all) {
  // [number, name, sprite, take, driver, blocks, item, placement, skill, sprite 2, in the world, data 0]
  const t = pal.templates, one = l => all || allVersions ? l : onePerLook(l);
  return {
    walls: one(t.filter(x => !x[3] && !x[6] && (x[5] & 2))),          // drawn into the tile and block sight: walls, trees, pillars
    objects: one(t.filter(x => !x[3] && !(!x[6] && (x[5] & 2)))),
    items: t.filter(x => x[3]),                                         // never grouped: keys open doors by their own template
  };
}
function brushKey(b) { return b.kind + ':' + (b.kind === 'area' || b.kind === 'rug' || b.kind === 'brick' ? b.name : b.kind === 'place' ? b.t[0] + (b.clr ? 'c' : '') : b.kind === 'npc' ? b.t[0] : b.kind === 'flag' ? b.bit : b.kind === 'mix' ? b.items.map(i => i.s + 'x' + i.w).join(',') : b.kind === 'scatter' ? b.items.map(scatterKey).join(',') : b.s); }
// ---- floor mixes: several floors painted at random, each with a weight
let mixes = [];
try { mixes = JSON.parse(localStorage.getItem('myv2.mixes') || '[]'); } catch (e) {}
function saveMixes() { try { localStorage.setItem('myv2.mixes', JSON.stringify(mixes)); } catch (e) {} }
function mixPick(items) {
  let tot = 0; for (const i of items) tot += i.w;
  let r = Math.random() * tot;
  for (const i of items) { r -= i.w; if (r < 0) return i.s; }
  return items[items.length - 1].s;
}
function toggleMix(s) {   // Ctrl/Shift+click on a floor
  let items = brush.kind === 'mix' ? brush.items.map(i => ({ ...i })) : brush.kind === 'floor' ? [{ s: brush.s, w: 5 }] : [];
  const k = items.findIndex(i => i.s === s);
  if (k >= 0) items.splice(k, 1); else items.push({ s, w: 5 });
  if (!items.length) return;
  if (items.length === 1) setBrush({ kind: 'floor', s: items[0].s, set: false });
  else setBrush({ kind: 'mix', items, name: '' });
}
// ---- brick brushes: walls whose bricks run on into the next tile. Two end pieces take turns, and the middle piece may stand
// between them (a longer brick): end - (middle) - other end. What already stands beside the tile decides what fits.
const BRICKS = [{ name: 'Greek Wall (bricks)', set: [100, 102, 104] }];     // end, middle, other end
let brickLong = 50;             // how often a middle piece goes in, in percent
try { brickLong = +(localStorage.getItem('myv2.bricklong') ?? 50); } catch (e) {}
let brickAxis = 0, brickLast = null;      // the line being drawn: 0 along x, 1 along y
function brickPick(x, y, set, axis) {     // axis: only the walls along it count (at a crossing where not everything can fit)
  const at = (a, b) => { const t = T(a, b); return t ? set.indexOf(t.d.f[t.i]) : -1; }, D = axis === 0 ? [[-1, 0], [1, 0]] : axis === 1 ? [[0, -1], [0, 1]] : [[-1, 0], [0, -1], [1, 0], [0, 1]];
  const farEnd = (a, b, dx, dy) => {          // the middle piece on a,b: the end on its far side (or round a corner)
    const e = at(a + dx, b + dy); if (e === 0 || e === 2) return e;
    return D.filter(([p, q]) => p !== -dx || q !== -dy).map(([p, q]) => at(a + p, b + q)).find(q => q === 0 || q === 2);
  };
  // what may stand beside the piece v (0 end, 1 middle, 2 other end); far: the end behind v, if v is a middle piece
  const beside = (v, far) => v !== 1 ? [1, 2 - v] : far === undefined ? [0, 2] : [2 - far];
  const fits = (c, L) => L.every(([v, far]) => beside(v, far).includes(c)) && !(c === 1 && L.length > 1 && (L.some(([v]) => v !== 2 - L[0][0] && v !== L[0][0]) || L.every(([v]) => v === L[0][0])));
  const near = D.map(([dx, dy]) => [at(x + dx, y + dy), dx, dy]), L = near.filter(n => n[0] >= 0).map(([v, dx, dy]) => [v, v === 1 ? farEnd(x + dx, y + dy, dx, dy) : undefined]);
  const all = [0, 1, 2].filter(c => (c !== 1 || L.length) && fits(c, L));
  const end0 = L.length && L[0][0] !== 1 ? L[0][0] : undefined;
  // a gap with more of the wall behind it: the rest of it must still fit (up to 7 tiles away)
  const goesOn = (v, end, a, b, dx, dy, n) => {
    const w = at(a, b), can = m => v === 1 ? m !== 1 && (end === undefined || m === 2 - end) : m === 1 || m === 2 - v;
    if (w >= 0) return can(w) && (w !== 1 || v === 2 - (farEnd(a, b, dx, dy) ?? 2 - v));
    return !n || [0, 1, 2].some(m => can(m) && goesOn(m, v, a + dx, b + dy, dx, dy, n - 1));
  };
  const ahead = c => near.every(([v, dx, dy]) => v >= 0 || goesOn(c, end0, x + dx, y + dy, dx, dy, 7));
  let ok = all.filter(ahead);
  if (!ok.length && axis === undefined) return brickPick(x, y, set, brickAxis);
  if (!ok.length) ok = all;
  if (!ok.length) return set[end0 === undefined ? 0 : 2 - end0];
  const ends = ok.filter(c => c !== 1);
  return set[ok.includes(1) && (!ends.length || Math.random() * 100 < brickLong) ? 1 : ends[0]];
}
function brickCard(c) {
  c.innerHTML = `<div class="mixhd"><span class="t"></span><span class="s">bricks fit together</span></div>
    <div class="mixrow"><span class="num" style="width:auto">Long bricks</span><input type="range" min="0" max="100" step="5" value="${brickLong}" title="How often the middle piece goes between the two ends"><span class="pct" style="width:44px">${brickLong}%</span></div>
    <div class="s">0%: every brick short (1-3-1-3). 100%: every brick long (1-2-3-2). It goes on from the walls beside it · Alt+paint erases.</div>`;
  c.querySelector('.t').textContent = brush.name;
  c.querySelector('input').oninput = e => { brickLong = +e.target.value; c.querySelector('.pct').textContent = brickLong + '%'; try { localStorage.setItem('myv2.bricklong', brickLong); } catch (x) {} };
}
function cellBrick(b) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = brushKey({ kind: 'brick', name: b.name });
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = b.name + ': lays the three pieces so that the bricks fit together, short and long ones at random';
  c.appendChild(thumb(b.set[1], 64, 64)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = b.name; c.appendChild(l);
  c.onclick = () => setBrush({ kind: 'brick', name: b.name, set: b.set });
  return c;
}
// ---- scatter brushes: trees, plants, flowers, rocks or items painted at random, each with a weight, on free ground only
// (Ctrl+click pieces in the Objects / Walls / Items tabs; saved ones live in this browser). Painted with the area brushes'
// own placing (free tiles only, "keep apart" for pieces that block), floor left as it is; Alt+paint removes pieces.
let scatters = [], scAdd = false;     // scAdd: the scatter card's "Add item" is on: a click on a piece adds it
try { scatters = JSON.parse(localStorage.getItem('myv2.scatters') || '[]'); } catch (e) {}
function saveScatters() { try { localStorage.setItem('myv2.scatters', JSON.stringify(scatters)); } catch (e) {} }
const SC_TREE = (s, name) => ({ k: 'o', s, b: 3, w: 5, name });
const SC_NEW = (first, name) => ({ k: 'o', s: first, b: 3, w: 5, vars: [first, first + 1, first + 2, first + 3], name });
const SC_T = (t, name, w) => ({ k: 't', t, w: w || 5, name });
const SCATTER_PRESETS = [
  { name: 'Mixed trees', dens: 0.12, apart: true, items: [SC_TREE(1112, 'Tree I'), SC_TREE(1114, 'Tree II'), SC_TREE(1238, 'Tree III'), SC_TREE(1240, 'Tree IV'), SC_TREE(880, 'Tree I (tall)'), SC_TREE(882, 'Tree I (big)')] },
  { name: 'Autumn trees', dens: 0.1, apart: true, items: [SC_NEW(38100, 'Autumn tree (orange)'), SC_NEW(38104, 'Autumn tree (red)'), SC_NEW(38108, 'Autumn tree (yellow)')] },
  { name: 'Pines', dens: 0.12, apart: true, items: [SC_NEW(38150, 'Pine')] },
  { name: 'Birches & blossom', dens: 0.08, apart: true, items: [SC_NEW(38130, 'Birch'), SC_NEW(38120, 'Blossom tree')] },
  { name: 'Wildflowers', dens: 0.12, apart: false, items: [SC_T(16, 'Red Flower'), SC_T(45, 'Purple Flower'), SC_T(137, 'Yellow Flower'), SC_T(138, 'Blue Flower'), SC_T(139, 'Green Flower'), SC_T(17, 'Small green plant', 3)] },
  { name: 'Undergrowth', dens: 0.15, apart: false, items: [SC_T(17, 'Small green plant'), SC_T(47, 'Small dark-green plant'), SC_T(1133, 'Growing Mushroom', 1)] },
  // the new areas' pieces (Nov 17, Cody): reeds and marsh trees (Fenwatch, Hatcheries), mountain (Stonehold), foundry
  { name: 'Reeds', dens: 0.18, apart: false, items: [{ k: 'o', s: 38200, b: 0, w: 5, name: 'Reeds I' }, { k: 'o', s: 38202, b: 0, w: 5, name: 'Reeds II' }, { k: 'o', s: 38204, b: 0, w: 5, name: 'Reeds III' }, { k: 'o', s: 38206, b: 0, w: 5, name: 'Reeds IV' }] },
  { name: 'Marsh trees', dens: 0.07, apart: true, items: [SC_NEW(38140, 'Willow'), { k: 'o', s: 38160, b: 1, w: 3, vars: [38160, 38161, 38162, 38163], name: 'Dead tree' }] },
  { name: 'Snowy pines', dens: 0.10, apart: true, items: [SC_NEW(38154, 'Snowy pine'), { k: 'o', s: 38160, b: 1, w: 1, vars: [38160, 38161, 38162, 38163], name: 'Dead tree' }] },
  { name: 'Boulders', dens: 0.03, apart: true, items: [SC_TREE(1208, 'Granite boulder'), SC_TREE(16352, 'Rock'), SC_TREE(16376, 'Grey rock')] },
  { name: 'Granite outcrops', dens: 0.10, apart: false, items: [{ k: 'o', s: 1204, b: 3, w: 5, vars: [1204, 1206], name: 'Granite cliff' }, SC_TREE(1208, 'Granite boulder')] },
  { name: 'Slag heaps', dens: 0.05, apart: true, items: [SC_T(517, 'Lava Stone'), SC_T(518, 'Lava Stone II'), SC_T(519, 'Lava Stone III')] },
  { name: 'Golem wrecks', dens: 0.03, apart: true, items: [{ k: 'o', s: 38416, b: 1, w: 2, name: 'Toppled iron golem' }, { k: 'o', s: 38418, b: 1, w: 3, name: 'Wrecked golem limbs' }] },
  { name: 'Crates', dens: 0.04, apart: true, items: [{ k: 'o', s: 38426, b: 1, w: 3, name: 'Stack of crates' }, { k: 'o', s: 38428, b: 1, w: 2, name: 'Crates, a barrel and a sack' }, { k: 'o', s: 38430, b: 1, w: 2, name: 'Iron-bound crates' }] },
  { name: 'Lizard egg nests', dens: 0.04, apart: true, items: [SC_T(2056, 'Lizard Egg nest'), SC_T(2057, 'Lizard Egg nest II'), SC_T(2058, 'Lizard Egg nest III')] },
  { name: 'Rocks', dens: 0.04, apart: true, items: [SC_TREE(16352, 'Rock'), SC_TREE(16360, 'Rock II'), SC_TREE(16368, 'Rock III'), SC_TREE(16376, 'Grey rock')] },
];
const scatterKey = e => e.k === 't' ? 't' + e.t : 'o' + e.s;
function pieceOf(b) {      // the current single-piece brush as a scatter entry
  if (b.kind === 'object') return { k: 'o', s: b.s, b: b.block || 0, vars: b.vars, w: 5, name: b.name || 'Piece ' + b.s };
  if (b.kind === 'place') return b.t[6] ? { k: 't', t: b.t[0], w: 5, name: b.t[1] } : { k: 'o', s: b.t[2], b: b.t[5] & 3, w: 5, name: b.t[1] };
  return null;
}
function toggleScatter(e) {   // Ctrl/Shift+click on a piece
  const was = brush.kind === 'scatter';
  let items = was ? brush.items.map(i => ({ ...i })) : (pieceOf(brush) ? [pieceOf(brush)] : []);
  const k = items.findIndex(i => scatterKey(i) === scatterKey(e));
  if (k >= 0) items.splice(k, 1); else items.push(e);
  if (!items.length) return;
  setBrush({ kind: 'scatter', items, dens: was ? brush.dens : 0.1, apart: was ? brush.apart : true, name: was ? brush.name : '' });     // the eraser, select... give way to the brush, as with any other piece
  if (!was) toast('Scatter brush: Ctrl+click more pieces to add them; set how many and how often on the card.');
}
function scatterProfile(b) {
  const tot = b.items.reduce((a, i) => a + i.w, 0) || 1, sc = [];
  for (const i of b.items) {
    const p = i.w / tot;
    if (i.k === 'o') { const vs = i.vars && i.vars.length ? i.vars : [i.s]; vs.forEach(s => sc.push({ k: 'o', s, b: i.b || 0, p: p / vs.length })); }
    else sc.push({ k: 't', t: i.t, p });
  }
  return { scatter: sc, dens: b.dens, apart: !!b.apart };
}
const inScatter = (k) => brush.kind === 'scatter' && brush.items.some(i => scatterKey(i) === k);
function scatterCard(c) {
  const tot = () => brush.items.reduce((a, i) => a + i.w, 0) || 1;
  c.innerHTML = `<div class="mixhd"><span class="t"></span><span class="s">${brush.items.length} pieces</span></div>`;
  c.querySelector('.t').textContent = brush.name ? 'Scatter: ' + brush.name : 'Scatter brush';
  for (const it of brush.items) {
    const r = document.createElement('div'); r.className = 'mixrow';
    r.appendChild(thumb(scatterSprite(it), 30));
    r.insertAdjacentHTML('beforeend', `<span class="num" style="width:auto;flex:0 1 92px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"></span><input type="range" min="1" max="10" value="${it.w}" title="How often this one is picked"><span class="pct">${Math.round(it.w / tot() * 100)}%</span><button class="x" title="Take it out">×</button>`);
    r.querySelector('.num').textContent = it.name || (it.k === 't' ? iname(it.t) : 'Piece ' + it.s); r.querySelector('.num').title = r.querySelector('.num').textContent;
    r.querySelector('input').oninput = e => { it.w = +e.target.value; c.querySelectorAll('.mixrow.pc').forEach((row, k) => row.querySelector('.pct').textContent = Math.round(brush.items[k].w / tot() * 100) + '%'); };
    r.classList.add('pc');
    r.querySelector('.x').onclick = () => { const items = brush.items.filter(i => i !== it); if (!items.length) return; setBrush({ ...brush, items }, true); };
    c.appendChild(r);
  }
  const d = document.createElement('div'); d.className = 'mixrow';
  d.innerHTML = `<span class="num" style="width:auto">How full</span><input type="range" min="1" max="100" value="${Math.round(brush.dens * 100)}" title="How many pieces per 100 free tiles"><span class="pct" style="width:64px">${Math.round(brush.dens * 100)} / 100</span>`;
  d.querySelector('input').oninput = e => { brush.dens = +e.target.value / 100; d.querySelector('.pct').textContent = e.target.value + ' / 100'; };
  c.appendChild(d);
  const b = document.createElement('div'); b.className = 'mixbtns';
  b.innerHTML = '<label class="chk" style="margin-right:6px" title="Pieces that block walking never stand right next to each other, so there is always a way through"><input type="checkbox"><span>Keep apart</span></label><button data-a="add" title="Then click trees, plants, flowers, rocks or items on the left to add them (or take them out)"></button><button data-a="save" title="Keep this brush in the list (in this browser)">Save brush</button>';
  const ab = b.querySelector('[data-a=add]'); ab.textContent = scAdd ? 'Done adding' : 'Add item';
  if (scAdd) { ab.style.borderColor = 'var(--gold)'; ab.style.color = 'var(--gold2)'; }
  ab.onclick = () => { scAdd = !scAdd; card(); if (scAdd) toast('Click pieces on the left (Objects, Walls or Items) to add them to this brush; click one that is in it to take it out. "Done adding" when finished.'); };
  const cb = b.querySelector('input'); cb.checked = !!brush.apart; cb.onchange = () => { brush.apart = cb.checked; };
  b.querySelector('[data-a=save]').onclick = () => {
    const name = prompt('Name for this scatter brush (e.g. River bank trees):', brush.name || '');
    if (!name) return;
    scatters = scatters.filter(m => m.name !== name); scatters.unshift({ name, dens: brush.dens, apart: !!brush.apart, items: brush.items.map(i => ({ ...i })) }); saveScatters();
    brush.name = name; card(); leftUI(); toast('Saved the scatter brush "' + name + '"');
  };
  c.appendChild(b);
  c.insertAdjacentHTML('beforeend', '<div class="s">Paints only on free ground and keeps the floor. Ctrl+click trees, plants, flowers, rocks or items on the left to add or remove them · Alt+paint removes pieces.</div>');
}
function cellScatter(m, saved) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = brushKey({ kind: 'scatter', items: m.items });
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = (m.name || 'Scatter') + ': ' + m.items.map(i => i.name || scatterKey(i)).join(', ') + (saved ? ' · right-click to delete' : ' · one of the editor\'s own');
  const cv = document.createElement('canvas'); cv.width = 64; cv.height = 64;
  const g = cv.getContext('2d'), n = Math.min(3, m.items.length);
  const ts = m.items.slice(0, 3).map(it => thumb(scatterSprite(it), 40, 40));
  const draw = () => { g.clearRect(0, 0, 64, 64); ts.forEach((t, k) => g.drawImage(t, n === 1 ? 12 : k * 12, n === 1 ? 12 : 24 - k * 8)); };
  ts.forEach(t => t.addEventListener('painted', draw)); setTimeout(draw, 50);
  c.appendChild(cv);
  const l = document.createElement('div'); l.className = 'lab'; l.textContent = m.name || 'scatter'; c.appendChild(l);
  c.onclick = () => setBrush({ kind: 'scatter', items: m.items.map(i => ({ ...i })), dens: m.dens, apart: m.apart, name: m.name });
  if (saved) c.oncontextmenu = e => { e.preventDefault(); if (confirm('Delete the scatter brush "' + m.name + '"?')) { scatters = scatters.filter(x => x !== m); saveScatters(); leftUI(); } };
  return c;
}
const avgCache = new Map();
function avgColor(n) {   // the average color of a floor sprite (to find look-alikes)
  if (avgCache.has(n)) return Promise.resolve(avgCache.get(n));
  return new Promise(res => {
    const done = () => {
      const im = sprites.get(n) && sprites.get(n).img;
      if (!im) return false;
      const d = im.getContext('2d').getImageData(0, 0, im.width, im.height).data;
      let r = 0, g = 0, b = 0, c = 0;
      for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200) { r += d[i]; g += d[i + 1]; b += d[i + 2]; c++; }
      const v = c ? [r / c, g / c, b / c] : null; avgCache.set(n, v); res(v); return true;
    };
    sprite(n);
    if (done()) return;
    let tries = 0; const t = setInterval(() => { if (done() || ++tries > 60) { clearInterval(t); if (!avgCache.has(n)) res(null); } }, 100);
  });
}
async function addSimilar() {
  const items = brush.kind === 'mix' ? brush.items : brush.kind === 'floor' ? [{ s: brush.s, w: 5 }] : null;
  if (!items) return;
  toast('Looking for floors that look alike…');
  const want = await Promise.all(items.map(i => avgColor(i.s)));
  const ref = want.filter(Boolean); if (!ref.length) return;
  const m = ref.reduce((a, v) => [a[0] + v[0] / ref.length, a[1] + v[1] / ref.length, a[2] + v[2] / ref.length], [0, 0, 0]);
  const cand = pal.floors.map(f => f[0]).filter(s => s !== 1008 && !items.some(i => i.s === s)).slice(0, 400);
  const cols = await Promise.all(cand.map(avgColor));
  const scored = cand.map((s, i) => [s, cols[i] ? Math.hypot(cols[i][0] - m[0], cols[i][1] - m[1], cols[i][2] - m[2]) : 1e9]).sort((a, b) => a[1] - b[1]);
  const add = scored.filter(x => x[1] < 28).slice(0, 4);
  if (!add.length) return toast('No floors that look close enough.', true);
  setBrush({ kind: 'mix', items: [...items.map(i => ({ ...i })), ...add.map(([s]) => ({ s, w: 2 }))], name: brush.name || '' }, true);
  toast('Added ' + add.map(a => a[0]).join(', ') + ' (lower weight: lower the sliders or remove any you don\'t like)');
}
function setBrush(b, keepTool) {
  if (chestCopy && !(b && b.kind === 'place' && b.t && b.t[0] === chestCopy.temp)) chestCopy = null;   // another brush: no more copies
  brush = b; if (b.kind !== 'scatter') scAdd = false;
  const k = brushKey(b);
  recent = [b, ...recent.filter(r => brushKey(r) !== k)].slice(0, 120);
  try { localStorage.setItem('myv2.recent', JSON.stringify(recent)); } catch (e) {}
  if (!keepTool && (tool === 'select' || tool === 'pick' || tool === 'pan' || tool === 'erase' || tool === 'erasebox' || tool === 'chasmbox' || tool === 'copy')) setTool('brush');
  card(); document.querySelectorAll('#palwrap [data-k]').forEach(el => el.classList.toggle('sel', el.dataset.k === k));
}
function card() {
  const c = $('#card'); c.innerHTML = ''; c.classList.toggle('mix', brush.kind === 'mix' || brush.kind === 'scatter' || brush.kind === 'brick');
  if (brush.kind === 'mix') return mixCard(c);
  if (brush.kind === 'brick') return brickCard(c);
  if (brush.kind === 'scatter') return scatterCard(c);
  if (brush.kind === 'rug') return rugCard(c);
  if (brush.kind === 'area') {
    const a = areaByName(brush.name) || { name: brush.name, floors: [], scatter: [] };
    c.appendChild(areaThumb(a, 40));
    const d = document.createElement('div'); d.innerHTML = '<div class="t"></div><div class="s"></div>';
    d.firstChild.textContent = 'Area: ' + a.name;
    d.lastChild.textContent = `${areaFloor ? 'Lays its floor and scatters' : 'Keeps the floor, scatters'} ${a.scatter.length} kinds of pieces · Alt+paint removes pieces`;
    const m = document.createElement('div'); m.className = 'mixbtns'; m.style.marginTop = '6px';
    m.innerHTML = '<label class="chk" style="margin-right:6px"><input type="checkbox"><span>Floor too</span></label><button>Edit…</button>';
    const cb = m.querySelector('input'); cb.checked = areaFloor; cb.onchange = () => { setAreaFloor(cb.checked); card(); if (mode === 'map' && tab === 'areas') leftUI(); };
    m.querySelector('button').onclick = () => openArea(a); d.appendChild(m); c.appendChild(d);
    return;
  }
  let spr = 0, t = '', s = '';
  if (brush.kind === 'floor') { spr = brush.s; t = 'Floor ' + brush.s; s = brush.set && pal && pal.sets[brush.s] ? 'Floor sprite ' + brush.s + ' (random variants ' + pal.sets[brush.s].join(', ') + ')' : 'Floor sprite ' + brush.s; }
  else if (brush.kind === 'place') { spr = brush.t[2]; t = brush.t[1]; s = `Template ${brush.t[0]} · ${brush.t[6] ? 'item' : 'drawn into the tile'}${brush.t[5] & 1 ? ' · blocks walking' : ''}`; }
  else if (brush.kind === 'object') { spr = brush.s; t = 'Object ' + brush.s; s = 'Picked from the map' + (brush.block & 1 ? ' · blocks walking' : '') + (brush.block & 2 ? ' · blocks sight' : ''); }
  else if (brush.kind === 'steps') { spr = brush.s + 1; t = 'Steps'; s = 'Click a lower or deep grass tile at the foot of its ledge: steps up to the higher ground behind it · Alt+click takes them away'; }
  else if (brush.kind === 'flag') { t = 'Flag: ' + FLAGS[brush.bit]; s = (flagRemove ? 'Remove mode: painting clears it · Alt sets it' : 'Add mode: painting sets it · Alt clears it') + ' · Shift+drag or the Rectangle tool: a whole rectangle'; }
  else if (brush.kind === 'npc') { spr = brush.t[2]; t = brush.t[1]; s = `NPC template ${brush.t[0]} · ${brush.t[3]} · click a free tile to place one (it respawns there) · Alt+click removes an NPC`; }
  if (brush.kind === 'flag') { const d = document.createElement('div'); d.style.cssText = `width:40px;height:40px;border-radius:8px;background:${FCOL[brush.bit]};flex:none`; c.appendChild(d); }
  else c.appendChild(thumb(spr, 40));
  const d = document.createElement('div'); d.innerHTML = `<div class="t"></div><div class="s"></div>`;
  d.firstChild.textContent = t; d.lastChild.textContent = s; c.appendChild(d);
  if (brush.kind === 'npc') { const f = faceRow(brush.dir || 4, v => { brush.dir = v; }); f.style.marginTop = '6px'; d.appendChild(f); }
  if (brush.kind === 'npc' || brush.kind === 'place') {
    const m = document.createElement('div'); m.className = 'mixbtns'; m.style.marginTop = '6px';
    m.innerHTML = `<button title="Change this template: ${brush.kind === 'npc' ? 'name, look, stats, equipment, talk, patrol…' : 'name, look, stats, flags…'}">Edit template…</button>`;
    m.firstChild.onclick = () => openTemplate(brush.kind === 'npc' ? 'npc' : 'item', brush.t[0]); d.appendChild(m);
  }
  if (brush.kind === 'floor') {   // start a mix from this floor
    const m = document.createElement('div'); m.className = 'mixbtns'; m.style.marginTop = '6px';
    m.innerHTML = '<button data-a="sim" title="Make a mix: add floors whose color is close to this one">+ look-alikes</button>';
    m.firstChild.onclick = addSimilar; d.appendChild(m);
  }
}
function mixCard(c) {
  const tot = brush.items.reduce((a, i) => a + i.w, 0);
  c.innerHTML = `<div class="mixhd"><span class="t"></span><span class="s">${brush.items.length} floors</span></div>`;
  c.querySelector('.t').textContent = brush.name ? 'Mix: ' + brush.name : 'Floor mix';
  for (const it of brush.items) {
    const r = document.createElement('div'); r.className = 'mixrow';
    r.appendChild(thumb(it.s, 30));
    r.insertAdjacentHTML('beforeend', `<span class="num">${it.s}</span><input type="range" min="1" max="10" value="${it.w}" title="How often this one is painted"><span class="pct">${Math.round(it.w / tot * 100)}%</span><button class="x" title="Take it out of the mix">×</button>`);
    r.querySelector('input').oninput = e => { it.w = +e.target.value; const t2 = brush.items.reduce((a, i) => a + i.w, 0); c.querySelectorAll('.mixrow').forEach((row, k) => row.querySelector('.pct').textContent = Math.round(brush.items[k].w / t2 * 100) + '%'); };
    r.querySelector('.x').onclick = () => { const items = brush.items.filter(i => i !== it); items.length === 1 ? setBrush({ kind: 'floor', s: items[0].s, set: false }, true) : setBrush({ kind: 'mix', items, name: brush.name }, true); };
    c.appendChild(r);
  }
  const b = document.createElement('div'); b.className = 'mixbtns';
  b.innerHTML = '<button data-a="sim" title="Add floors whose color is close to these">+ look-alikes</button><button data-a="save" title="Keep this mix in the list (in this browser)">Save mix</button>';
  b.querySelector('[data-a=sim]').onclick = addSimilar;
  b.querySelector('[data-a=save]').onclick = () => {
    const name = prompt('Name for this mix (e.g. Aston grass):', brush.name || '');
    if (!name) return;
    mixes = mixes.filter(m => m.name !== name); mixes.unshift({ name, items: brush.items.map(i => ({ ...i })) }); saveMixes();
    brush.name = name; card(); leftUI(); toast('Saved the mix "' + name + '"');
  };
  c.appendChild(b);
  c.insertAdjacentHTML('beforeend', '<div class="s">Ctrl+click floors on the left to add or remove them.</div>');
}
function lazy(container, items, make) {
  container.innerHTML = '';
  let shown = 0;
  const more = () => {
    const end = Math.min(items.length, shown + 96);
    for (; shown < end; shown++) container.appendChild(make(items[shown]));
    if (shown < items.length) {
      const s = document.createElement('div'); s.style.cssText = 'height:10px;grid-column:1/-1'; container.appendChild(s);
      const io = new IntersectionObserver(es => { if (es[0].isIntersecting) { io.disconnect(); s.remove(); more(); } }, { root: $('#palwrap') });
      io.observe(s);
    }
  };
  more();
  if (!items.length) container.innerHTML = '<div class="empty" style="grid-column:1/-1">Nothing matches.</div>';
}
function cellFloor(s, n) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = 'floor:' + s;
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = `Floor ${s}` + (n ? ` · on ${n} tiles` : '') + (pal.sets[s] ? ' · paints random variants' : '');
  c.appendChild(thumb(s, 64, 48)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = s; c.appendChild(l);
  if (brush.kind === 'mix' && brush.items.some(i => i.s === s)) { c.classList.add('inmix'); c.insertAdjacentHTML('beforeend', '<span class="badge">mix</span>'); }
  c.title += ' · Ctrl+click: add to a mix';
  c.onclick = e => (e.ctrlKey || e.metaKey || e.shiftKey) ? toggleMix(s) : setBrush({ kind: 'floor', s, set: true });
  return c;
}
function cellPlant([s, name, block, vars]) {     // a new plant or wall: an object sprite drawn into the tile (vars: variants painted at random)
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = brushKey({ kind: 'object', s, block });
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = `${name} · sprite ${vars ? vars.join(', ') + ' (at random)' : s}`; c.appendChild(thumb(s, 64, 64));
  const l = document.createElement('div'); l.className = 'lab'; l.textContent = name; c.appendChild(l);
  if (inScatter('o' + s)) { c.classList.add('inmix'); c.insertAdjacentHTML('beforeend', '<span class="badge">scatter</span>'); }
  c.title += ' · Ctrl+click: add to a scatter brush';
  c.onclick = e => (e.ctrlKey || e.metaKey || e.shiftKey || (scAdd && brush.kind === 'scatter')) ? toggleScatter({ k: 'o', s, b: block, vars, w: 5, name }) : setBrush(vars ? { kind: 'object', s, block, vars, name } : { kind: 'object', s, block, name });
  return c;
}
function cellMix(m, saved) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = brushKey({ kind: 'mix', items: m.items });
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = (m.name || 'Mix') + ': ' + m.items.map(i => i.s).join(', ') + (saved ? ' · right-click to delete' : '');
  const cv = document.createElement('canvas'); cv.width = 64; cv.height = 48;
  const g = cv.getContext('2d'), n = Math.min(4, m.items.length);
  const ts = m.items.slice(0, 4).map(it => thumb(it.s, 32, 24));
  const draw = () => { g.clearRect(0, 0, 64, 48); ts.forEach((t, k) => g.drawImage(t, (k % 2) * 32, Math.floor(k / 2) * 24 + (n <= 2 ? 12 : 0))); };
  ts.forEach(t => t.addEventListener('painted', draw)); setTimeout(draw, 50);      // redrawn as each floor picture arrives
  c.appendChild(cv);
  const l = document.createElement('div'); l.className = 'lab'; l.textContent = m.name || 'mix'; c.appendChild(l);
  c.onclick = () => setBrush({ kind: 'mix', items: m.items.map(i => ({ ...i })), name: m.name });
  if (saved) c.oncontextmenu = e => { e.preventDefault(); if (confirm('Delete the mix "' + m.name + '"?')) { mixes = mixes.filter(x => x !== m); saveMixes(); leftUI(); } };
  return c;
}
// Flags tab: add / remove, brush / rectangle, and clearing one flag from the view or a zone
function flagControls(w, sect) {
  const b = brush.kind === 'flag' ? brush.bit : -1;
  const box = document.createElement('div'); box.className = 'flagctl';
  const zs = (Z && zoneDirty ? Z : zonesFromInfo()).map(z => z.name).sort((a, c) => a.localeCompare(c));
  box.innerHTML = `<div class="sect" style="padding:4px 2px 6px">Painting</div>
    <div class="seg md"><button data-m="0" title="Painting sets the flag (Alt clears it)">Add</button><button data-m="1" title="Painting clears the flag (Alt sets it)">Remove</button></div>
    <div class="seg sh"><button data-t="brush" title="Paint tile by tile (B)">Brush</button><button data-t="rect" title="Drag a rectangle (U); Shift+drag works with any tool">Rectangle</button></div>
    <div class="sect" style="padding:4px 2px 6px">Clear ${b < 0 ? 'a flag (pick one below first)' : '<span style="color:' + FCOL[b] + '">' + FLAGS[b] + '</span>'}</div>
    <div class="seg cl"><button data-c="view" title="Every tile you can see on the map now">In the view</button><button data-c="zone" title="Every tile of the zone chosen below">In a zone</button></div>
    <select class="zn" style="width:100%;margin:-4px 0 10px">${zs.map(n => `<option>${esc(n)}</option>`).join('')}</select>
    <div class="n cnt" style="color:var(--dim);font-size:12px;margin:-4px 2px 6px"></div>`;
  w.appendChild(box);
  const upd = () => {
    box.querySelectorAll('.md button').forEach(x => x.classList.toggle('on', +x.dataset.m === (flagRemove ? 1 : 0)));
    box.querySelectorAll('.sh button').forEach(x => x.classList.toggle('on', x.dataset.t === tool));
    box.querySelectorAll('.cl button').forEach(x => x.disabled = b < 0);
    if (b >= 0) { const v = visible(); let n = 0;
      for (let y = v.y0; y <= v.y1; y++) for (let x = v.x0; x <= v.x1; x++) { const d = T(x, y); if (d && (d.d.fl[d.i] >> b) & 1) n++; }
      box.querySelector('.cnt').textContent = `${n} tile${n === 1 ? '' : 's'} with ${FLAGS[b]} in the view`; }
  };
  box.querySelectorAll('.md button').forEach(x => x.onclick = () => { flagRemove = x.dataset.m === '1'; card(); upd(); });
  box.querySelectorAll('.sh button').forEach(x => x.onclick = () => { setTool(x.dataset.t); upd(); });
  box.querySelectorAll('.cl button').forEach(x => x.onclick = () => {
    if (b < 0 || RO()) return toast(RO() ? 'The game server is running: editing is off.' : 'Pick a flag first.', true);
    const ops = [], seen = new Set();
    const add = (x, y) => { const k = x + ',' + y; if (seen.has(k)) return; seen.add(k); const d = T(x, y); if (d && !((d.d.fl[d.i] >> b) & 1)) return; ops.push({ op: 'flag', x, y, bit: b, mode: 0 }); };
    let where;
    if (x.dataset.c === 'view') { const v = visible(); for (let y = v.y0; y <= v.y1; y++) for (let xx = v.x0; xx <= v.x1; xx++) { const d = T(xx, y); if (d && (d.d.fl[d.i] >> b) & 1) add(xx, y); } where = 'the view'; }
    else { const n = box.querySelector('.zn').value, z = (Z && zoneDirty ? Z : zonesFromInfo()).find(z => z.name === n); if (!z) return;
      for (const [x0, y0, x1, y1] of z.boxes) for (let y = y0; y <= y1; y++) for (let xx = x0; xx <= x1; xx++) add(xx, y); where = n; }
    if (!ops.length) return toast(`No ${FLAGS[b]} in ${where}.`);
    if (ops.length > 60000) return toast('That is too big at once (over 60,000 tiles).', true);
    if (!confirm(`Clear ${FLAGS[b]} from ${ops.length} tile${ops.length === 1 ? '' : 's'} in ${where}? (Undo works.)`)) return;
    ops.forEach(preview); edit(ops, `cleared ${FLAGS[b]} in ${where} (${ops.length})`).then(upd);
  });
  upd();
}
function cellFlag(b) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = 'flag:' + b;
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = 'Paint the ' + FLAGS[b] + ' flag (Alt+paint clears it)';
  c.innerHTML = `<div class="sw" style="background:${FCOL[b]}"></div><div class="lab"></div>`;
  c.lastChild.textContent = FLAGS[b];
  c.onclick = () => { setBrush({ kind: 'flag', bit: b }); if (!flagOn.has(b)) { flagOn.add(b); layersUI(); redraw(); } if (mode === 'map' && tab === 'flags') leftUI(); };
  return c;
}
function cellTemp(t) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = 'place:' + t[0];
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = `${t[1]} · template ${t[0]} · ${t[6] ? 'item' : 'drawn into the tile'}${t[5] & 1 ? ' · blocks walking' : ''}${t[5] & 2 ? ' · blocks sight' : ''}`;
  c.appendChild(thumb(t[2], 64, 64)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = t[1]; c.appendChild(l);
  c.onclick = e => (e.ctrlKey || e.metaKey || e.shiftKey || (scAdd && brush.kind === 'scatter')) ? toggleScatter(t[6] ? { k: 't', t: t[0], w: 5, name: t[1] } : { k: 'o', s: t[2], b: t[5] & 3, w: 5, name: t[1] }) : setBrush(placeBrush(t));
  if (inScatter(t[6] ? 't' + t[0] : 'o' + t[2])) { c.classList.add('inmix'); c.insertAdjacentHTML('beforeend', '<span class="badge">scatter</span>'); }
  c.oncontextmenu = e => { e.preventDefault(); openTemplate('item', t[0]); };
  c.title += ' · right-click to edit the template · Ctrl+click: add to a scatter brush';
  return c;
}
function cellNpc(t) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = 'npc:' + t[0];
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = `${t[1]} · template ${t[0]} · ${t[3]}${t[7] ? ' · placed with the editor' : ''} · ${t[4]} in the world` + (t[5] || t[6] ? ` · spawns at ${t[5]}, ${t[6]}` : '');
  c.appendChild(thumb(t[2], 64, 64)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = t[1]; c.appendChild(l);
  c.onclick = () => setBrush({ kind: 'npc', t, dir: brush.kind === 'npc' ? brush.dir : 4 });
  c.oncontextmenu = e => { e.preventDefault(); openTemplate('npc', t[0]); };
  c.title += ' · right-click to edit';
  return c;
}
// which section a template goes in (Objects and Items tabs), worked out from its own data and name
function objectKind(t) {
  const n = t[1], d = t[4];
  if ([40, 42, 53, 59, 75].includes(d) || /chest/i.test(n)) return 'Chests';
  if ([2, 35, 66].includes(d) || /door|gate/i.test(n)) return 'Doors';
  if ([6, 15, 16, 45, 46, 62, 71].includes(d) || /portal|ladder|hole|stair|teleport/i.test(n)) return 'Transport';
  if ([22, 25, 26].includes(d) || /mine wall|stone pile/i.test(n)) return 'Mines';
  if ([54, 69, 70].includes(d) || /candle|torch|brazier|lamp|lantern|light|fire|campfire/i.test(n)) return 'Torches';
  if (/fence/i.test(n)) return 'Fences';
  if (d === 43 || /web/i.test(n)) return 'Webs';
  if (d === 1 || /plant|flower|bush|mushroom|fern|shrub|cact|vine|weed/i.test(n)) return 'Plants';
  if (/\bsign\b/i.test(n)) return 'Signs';
  return 'Misc.';
}
function itemKind(t) {
  const n = t[1], d = t[4], pl = t[7], f = t[12] || 0;
  if (/scroll/i.test(n) || d === 48) return 'Scrolls';
  if (f & 1) return 'Potions';
  if ([68, 73, 74].includes(d)) return 'Misc.';
  if ((f & 2) || (pl & (256 | 2048 | 512))) return 'Weapons';
  if (pl & (1 | 4 | 8 | 32 | 64 | 128 | 1024)) return 'Armor';
  if (pl & 4096) return 'Rings';
  if (pl & 2) return 'Jewelry';
  if (/key/i.test(n)) return 'Keys';
  if (f & (4 | 8)) return 'Quest';
  return 'Misc.';
}
// which Builder section a recently used brush goes in
function recentKind(b) {
  if (b.kind === 'flag') return 'Flags';
  if (b.kind === 'floor' || b.kind === 'mix' || b.kind === 'rug' || b.kind === 'area') return 'Floors';
  if (b.kind === 'scatter') return 'Objects';
  if (b.kind === 'brick') return 'Walls';
  if (b.kind === 'object') return (b.block & 2) ? 'Walls' : 'Objects';
  if (b.kind === 'place') return b.t[3] ? 'Items' : (!b.t[6] && (b.t[5] & 2)) ? 'Walls' : 'Objects';
  return null;
}
// a template as the brush; a labyrinth quest item asks whether to keep the flag that makes it vanish when its owner
// leaves the labyrinth (placed elsewhere it would just disappear) - by default the placed copies go without it
function placeBrush(t) {
  if (t[3] && ((t[12] || 0) & 4)) {
    const keep = confirm(`${t[1]} is a labyrinth item: it vanishes when a player carrying it leaves the labyrinth.\n\nOK = place it without that (it stays like a normal item)\nCancel = keep it (for placing inside a labyrinth)`);
    return keep ? { kind: 'place', t, clr: 1 << 30 } : { kind: 'place', t };
  }
  return { kind: 'place', t };
}
function cellRecent(b) {
  if (b.kind === 'area') { const a = areaByName(b.name); if (a) return cellArea(a); }
  if (b.kind === 'npc') return cellNpc(b.t);
  if (b.kind === 'mix') return cellMix(b, false);
  if (b.kind === 'scatter') return cellScatter(b, false);
  if (b.kind === 'brick') return cellBrick(b);
  if (b.kind === 'floor') return cellFloor(b.s, 0);
  if (b.kind === 'flag') return cellFlag(b.bit);
  if (b.kind === 'place') return cellTemp(b.t);
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = brushKey(b);
  c.appendChild(thumb(b.s, 64, 64)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = b.name || 'obj ' + b.s; c.appendChild(l);
  c.onclick = () => setBrush(b); return c;
}
function leftUI() {
  const tabs = $('#tabs'), w = $('#palwrap'), q = $('#lsearch').value.trim().toLowerCase();
  if (mode === 'map') {
    tabs.innerHTML = Object.entries(TABS).map(([k, v]) => `<button data-tab="${k}" class="${k === tab ? 'on' : ''}"><svg viewBox="0 0 24 24">${TAB_ICONS[k]}</svg>${v}</button>`).join('');
    tabs.querySelectorAll('button').forEach(b => b.onclick = () => { tab = b.dataset.tab; $('#lsearch').value = ''; leftUI(); });
    $('#lsearch').style.display = ''; $('#card').style.display = ['zones', 'waypoints', 'merchants'].includes(tab) ? 'none' : '';   // the brush card only where you paint
    $('#lsearch').placeholder = 'Search name or number';
  } else {
    tabs.innerHTML = `<button class="on title"><svg viewBox="0 0 24 24">${TAB_ICONS.title}</svg>${{ npcs: 'NPCs and players', players: 'Player characters', history: 'History', help: 'Help' }[mode]}</button>`;
    $('#lsearch').style.display = mode === 'npcs' || mode === 'players' ? '' : 'none'; $('#card').style.display = 'none';
    $('#lsearch').placeholder = 'Search a name';
  }
  w.innerHTML = '';
  if (!pal && mode === 'map') { w.innerHTML = '<div class="empty">Loading…</div>'; return; }
  const sect = t => { const s = document.createElement('div'); s.className = 'sect'; s.style.padding = '8px 2px 8px'; s.textContent = t; w.appendChild(s); };
  const grid = () => { const g = document.createElement('div'); g.className = 'grid'; w.appendChild(g); return g; };
  const match = (name, num) => !q || name.toLowerCase().includes(q) || String(num) === q || String(num).startsWith(q);
  function mixSection(withSets) {
    const saved = mixes.filter(m => match(m.name, ''));
    const sets = withSets ? Object.entries(pal.sets).map(([k, v]) => ({ name: (pal.setnames || {})[k] || 'set ' + k, items: v.map(s => ({ s, w: 5 })) })) : [];
    if (!saved.length && !sets.length) return;
    sect(saved.length ? 'Floor mixes' + (sets.length ? ' · and the game\'s own sets' : '') : 'The game\'s own floor sets');
    const g = grid();
    saved.forEach(m => g.appendChild(cellMix(m, true)));
    sets.forEach(m => g.appendChild(cellMix(m, false)));
  }
  if (mode === 'map') {
    const C = cats();
    if (tab === 'builder') {   // what you used lately, by kind
      const rname = b => b.kind === 'place' || b.kind === 'npc' ? b.t[1] : b.kind === 'flag' ? FLAGS[b.bit] : (b.name || '');
      const rnum = b => b.kind === 'place' || b.kind === 'npc' ? b.t[0] : b.s ?? '';
      for (const k of ['Flags', 'Floors', 'Walls', 'Objects', 'Items']) {
        sect(k + ' · recently used');
        const l = recent.filter(b => recentKind(b) === k && match(rname(b), rnum(b)));
        if (l.length) lazy(grid(), l, cellRecent);
        else w.insertAdjacentHTML('beforeend', `<div class="empty">Nothing yet: what you pick in the ${k} tab shows up here.</div>`);
      }
    } else if (tab === 'floors') {
      const sub = t => { const d = document.createElement('div'); d.className = 'subhead'; d.textContent = t; w.appendChild(d); };
      // Areas: rugs and floor sets (the game's own and your saved mixes)
      sect('Areas · rugs and floor sets');
      rugSection(w, sub, grid, match);
      const saved = mixes.filter(m => match(m.name, ''));
      const sets = Object.entries(pal.sets).filter(([k]) => match((pal.setnames || {})[k] || '', k)).map(([k, v]) => ({ name: (pal.setnames || {})[k] || 'set ' + k, items: v.map(s2 => ({ s: s2, w: 5 })) }));
      if (saved.length || sets.length) { sub('Floor sets · your mixes and the game\'s own sets (Ctrl+click floors to mix)'); const g = grid(); saved.forEach(m => g.appendChild(cellMix(m, true))); sets.forEach(m => g.appendChild(cellMix(m, false))); }
      // the game's floors by where they lie: inside (indoors) or outside, the rest as tiles
      const ground = new Set([...(pal.wg ? pal.wg.grass : []), ...Object.values(pal.wg ? pal.wg.sets : {}).flatMap(g => [...g.plain, ...Object.values(g.edges)])]);
      const newfl = new Set((pal.newfloors || []).flatMap(f => f[2] || [f[0]]));
      const kind = ([s2, n, nin]) => ground.has(s2) ? 'g' : newfl.has(s2) ? 'f' : !n ? 't' : nin / n >= 0.6 ? 'f' : nin / n <= 0.15 ? 'g' : 't';
      const isDrop = s2 => (pal.drops || []).some(([, b, c]) => s2 >= b && s2 < b + c);     // chasm / sea pieces: the brushes pick them
      const list = pal.floors.filter(([s2]) => s2 && match('', s2) && !isDrop(s2));
      if (/^\d+$/.test(q) && !list.some(([s2]) => String(s2) === q)) list.unshift([+q, 0, 0]);
      sect('Floors · inside: rooms, halls, houses');
      const nf = (pal.newfloors || []).filter(f => match(f[1], f[0]));
      if (nf.length) { sub('New floors · 4 variants each, painted at random'); const g = grid(); nf.forEach(([s2, nm]) => { const c = cellFloor(s2, 0); c.querySelector('.lab').textContent = nm; c.title = nm + ' · 4 random variants'; g.appendChild(c); }); }
      sub('The game\'s floors used mostly indoors · Ctrl+click to mix'); lazy(grid(), list.filter(f => kind(f) === 'f' && !newfl.has(f[0])), f => cellFloor(f[0], f[1]));
      sect('Grounds · outside: grass, paths, sand, snow, water');
      if (!q && pal.ground && pal.ground.length) {
        sub('New ground · soft edges into grass');
        const g = grid(); pal.ground.forEach(([nm, s2]) => { const c = cellFloor(s2, 0); c.querySelector('.lab').textContent = nm; c.title = nm === 'chasm' ? 'chasm · a drop into dark mist: the cliff walls under the ground beside it come by themselves, and it blocks walking (Chasm edges tool, K: fix a whole box)' : nm === 'sea' ? 'sea · sea cliffs: the game\'s water below rock walls that come by themselves; blocks walking (Chasm edges tool, K: fix a whole box)' : nm === 'lower grass' ? 'lower grass · one step down: a low earth ledge where it meets higher ground; blocks walking along the ledge (put Steps where the way up goes)' : nm === 'deep grass' ? 'deep grass · two steps down: a tall cliff (earth over rock) where it meets higher ground; blocks walking along it (Steps for the way up)' : nm === 'banks' ? 'banks · low earth banks down to the water (rivers, ponds): the banks come by themselves; blocks walking (K: fix a whole box)' : nm === 'canal' ? 'canal · fitted stone walls down to still water (canals, moats): the walls come by themselves; blocks walking (K: fix a whole box)' : nm + ' · 4 random variants; the grass tiles around it get soft edges by themselves'; g.appendChild(c); });
      }
      if (!q && (pal.drops || []).some(d => d[0] === 'steps')) {     // the way up a ledge or cliff: a flight of steps on a lower tile
        const sd = pal.drops.find(d => d[0] === 'steps');
        const c = cellFloor(sd[1] + 1, 0); c.querySelector('.lab').textContent = 'steps';
        c.dataset.k = 'steps:' + sd[1]; c.classList.toggle('sel', brushKey(brush) === c.dataset.k);
        c.title = 'steps · click a lower or deep grass tile at the foot of its ledge: a flight of steps goes up to the higher ground behind it (several side by side make a wide flight). Alt+click or erase: take it away';
        c.onclick = () => setBrush({ kind: 'steps', s: sd[1], name: 'steps' });
        const g = grid(); g.appendChild(c);
      }
      if ((pal.drops || []).length) {     // Cody (Nov 19): the chasm and sea pieces in a box of their own, folded away
        const det = document.createElement('details'); det.style.margin = '2px 2px 8px';
        const n = pal.drops.reduce((a, [, , c]) => a + c, 0);
        det.innerHTML = `<summary class="subhead" style="cursor:pointer">Chasm and water pieces · ${n} (the chasm, water, ledge and steps brushes pick these by themselves)</summary>`;
        w.appendChild(det);
        det.open = !!window._dropsOpen;     // stays open while the palette redraws
        det.ontoggle = () => { window._dropsOpen = det.open; if (!det.open || det.dataset.done) return; det.dataset.done = 1;
          pal.drops.forEach(([nm, b, c]) => { const h = document.createElement('div'); h.className = 'subhead'; h.textContent = nm; det.appendChild(h);
            const g = document.createElement('div'); g.className = 'grid'; det.appendChild(g);
            lazy(g, Array.from({ length: c }, (_, i) => b + i), s3 => cellFloor(s3, 0)); }); };
      }
      sub('The game\'s ground used mostly outdoors · Ctrl+click to mix'); lazy(grid(), list.filter(f => kind(f) === 'g' && !ground.has(f[0])), f => cellFloor(f[0], f[1]));
      sect('Tiles · everything else (used both inside and out, or rarely)');
      lazy(grid(), list.filter(f => kind(f) === 't'), f => cellFloor(f[0], f[1]));
    } else if (tab === 'npcs') {
      const all = pal.npcs || [], blue = all.filter(t => !t[8] || (t[7] && !t[4])), made = blue.filter(t => t[7]);
      const seg = document.createElement('div'); seg.className = 'seg';
      seg.innerHTML = `<button data-s="world" class="${npcSub === 'world' ? 'on' : ''}">In the world</button><button data-s="blue" class="${npcSub === 'blue' ? 'on' : ''}">Blueprints · ${blue.length}</button>`;
      seg.querySelectorAll('button').forEach(b => b.onclick = () => { npcSub = b.dataset.s; leftUI(); });
      w.appendChild(seg);
      if (npcSub === 'world') {
        const box = document.createElement('div'); box.className = 'list'; w.appendChild(box);
        box.innerHTML = '<div class="empty">Loading…</div>';
        api('/api/npcworld').then(list => {
          if (mode !== 'map' || tab !== 'npcs' || npcSub !== 'world') return;
          list = list.filter(c => !q || c[1].toLowerCase().includes(q) || String(c[4]) === q || (c[8] || '').toLowerCase().includes(q));
          list.sort((a, b) => a[1].localeCompare(b[1]) || a[4] - b[4]);
          box.innerHTML = '';
          const s2 = document.createElement('div'); s2.className = 'sect'; s2.style.padding = '2px 2px 8px';
          s2.textContent = `${list.length} NPC${list.length === 1 ? '' : 's'} · click to go there · right-click to edit`; box.appendChild(s2);
          lazy(box, list, c => {
            const r = document.createElement('div'); r.className = 'row';
            const th = thumb(c[5], 34); if (c[6] === 'waiting') th.style.opacity = .45; r.appendChild(th);
            const d = document.createElement('div'); d.style.flex = '1'; d.style.minWidth = '0'; d.innerHTML = '<div></div><div class="n"></div>';
            d.firstChild.textContent = c[1];
            d.lastChild.textContent = `${c[6] === 'waiting' ? 'respawning · ' : ''}${c[8] ? c[8] + ' · ' : ''}${c[2]}, ${c[3]} · template ${c[4]}`;
            r.appendChild(d);
            const cp = document.createElement('button'); cp.className = 'sm'; cp.textContent = 'Copy'; cp.title = 'Place copies of it: pick this as the NPC brush';
            cp.onclick = e => { e.stopPropagation(); const t = all.find(x => x[0] === c[4]); if (t) setBrush({ kind: 'npc', t, dir: 4 }); else toast('That template is not in the list (a player start template?).', true); };
            r.appendChild(cp);
            r.onclick = () => { centerOn(c[2], c[3]); selectTile(c[2], c[3]); };
            r.oncontextmenu = e => { e.preventDefault(); openTemplate('npc', c[4]); };
            return r;
          });
        });
      } else {
        // + New NPC
        const nb = document.createElement('button'); nb.className = 'btn pri'; nb.style.cssText = 'width:100%;margin:2px 0 8px'; nb.textContent = '+ New NPC…';
        w.appendChild(nb);
        const form = document.createElement('div'); form.className = 'newnpc'; form.style.display = newNpc ? '' : 'none'; w.appendChild(form);
        nb.onclick = () => { newNpc = newNpc ? null : { name: '', kind: 'friendly', sprite: 0 }; leftUI(); };
        if (newNpc) {
          form.innerHTML = `<div class="lb">Name</div><input type="text" maxlength="39" class="nn" placeholder="e.g. Old Sage">
            <div class="lb">Kind</div><div class="seg k"><button data-k="friendly">Friendly</button><button data-k="merchant">Merchant</button><button data-k="enemy">Enemy</button></div>
            <div class="lb">Look · pick one</div><div class="looks"></div>
            <div class="hint">It starts as a plain ${newNpc.kind} (the game's ${newNpc.kind === 'merchant' ? 'Ruth' : newNpc.kind === 'enemy' ? 'Thief' : 'townsfolk'}) without its own lines, patrol or quest. Afterwards: set its rank, gear and lines, then place it with the NPC brush.</div>
            <button class="btn pri go" style="width:100%;margin-top:8px">Create</button>`;
          const nn = form.querySelector('.nn'); nn.value = newNpc.name; nn.oninput = () => newNpc.name = nn.value;
          form.querySelectorAll('.k button').forEach(b => { b.classList.toggle('on', b.dataset.k === newNpc.kind); b.onclick = () => { newNpc.kind = b.dataset.k; leftUI(); }; });
          const looks = form.querySelector('.looks'), seen = new Set();
          for (const t of all) {
            if (!t[9] || seen.has(t[9])) continue; seen.add(t[9]);
            const c = document.createElement('div'); c.className = 'look' + (newNpc.sprite === t[9] ? ' on' : ''); c.title = 'Looks like ' + t[1];
            c.appendChild(thumb(t[9] + 8, 40, 48)); c.onclick = () => { newNpc.sprite = t[9]; looks.querySelectorAll('.look').forEach(x => x.classList.toggle('on', x === c)); };
            looks.appendChild(c);
          }
          form.querySelector('.go').onclick = async () => {
            if (RO()) return toast('The game server is running and live editing is not available.', true);
            if (!newNpc.name.trim()) return toast('Give it a name first.', true);
            const r = await api('/api/edit', { ops: [{ op: 'ctempblank', kind: newNpc.kind, name: newNpc.name.trim(), sprite: newNpc.sprite || 0 }], label: 'new NPC ' + newNpc.name });
            if (r.error || !r.made) return toast(r.error || (r.msgs || []).join('\n') || 'Could not make it.', true);
            Object.assign(info, { dirty: r.dirty ?? info.dirty, undo: r.undo ?? info.undo }); status();
            pal.npcs = await api('/api/npcs'); newNpc = null; leftUI();
            const row = pal.npcs.find(x => x[0] === r.made[1]); if (row) setBrush({ kind: 'npc', t: row, dir: 4 });
            openTemplate('npc', r.made[1]);
            toast('Made. Set it up here, then click a free tile on the map to place it (the NPC brush is ready).');
          };
        }
        const mine = made.filter(t => match(t[1], t[0])), game = blue.filter(t => !t[7] && match(t[1], t[0]));
        if (mine.length) { sect('Your new NPCs · not placed yet'); lazy(grid(), mine, cellNpc); }
        if (game.length) { sect("The game's own · spawned by its code (pentagrams, labyrinth, summons…)"); lazy(grid(), game.sort((a, b) => a[1].localeCompare(b[1])), cellNpc); }
        if (!mine.length && !game.length) w.insertAdjacentHTML('beforeend', '<div class="empty">Nothing matches.</div>');
      }
    } else if (tab === 'areas') {
      areasTab(w, sect, grid, match);
    } else if (tab === 'merchants') {
      merchantsTab(w, sect, q);
    } else if (tab === 'zones') {
      zonesTab(w, sect, match);
    } else if (tab === 'waypoints') {
      waypointsTab(w, sect, match);
    } else if (tab === 'flags') {
      flagControls(w, sect);
      sect('Pick a flag'); lazy(grid(), FLAGS.map((f, i) => i).filter(i => match(FLAGS[i], '')), cellFlag);
    } else {
      const C2 = /^\d+$/.test(q) && tab !== 'items' ? cats(true) : C;      // a template number: every version
      const list = C2[tab].filter(t => match(t[1], t[0]));
      if (tab !== 'items') {
        const sw = document.createElement('label'); sw.className = 'chk'; sw.style.cssText = 'display:flex;gap:6px;align-items:center;margin:2px 4px 6px;font-size:12px;color:var(--dim)';
        sw.innerHTML = '<input type="checkbox"><span>Show every version (doors with their own keys, each portal, each exploration point…)</span>';
        sw.firstChild.checked = allVersions;
        sw.firstChild.onchange = () => { allVersions = sw.firstChild.checked; try { localStorage.setItem('myv2.allversions', allVersions ? '1' : '0'); } catch (e) {} leftUI(); };
        w.appendChild(sw);
      }
      // each tab's sections, in order; every piece goes into one of them
      const ORDER = {
        walls: [['Walls', 'building and cave walls'], ['Webbed Walls', 'cobwebbed copies, each paints one of its 3 at random'], ['Windows', 'open slits like the game\'s brick windows: block walking, you see through'],
                ['Trees', 'block walking and sight; the new ones paint one of their 4 at random'], ['Columns', 'pillars and columns'], ['Misc.', 'arches, gates, rubble…']],
        objects: [['Chests', 'put one in and choose what it gives'], ['Scatter Brushes', 'paint trees, plants, flowers or rocks at random · Ctrl+click pieces (or Add item) to make your own'],
                  ['Torches', 'candles, braziers, lamps, torches, fires'], ['Workshop', 'anvils, furnaces, molten iron, benches, tool racks, crates'], ['Fences', ''], ['Plants', 'flowers, bushes, cacti'], ['Webs', 'webs on their own and webbed objects'],
                  ['Transport', 'portals, holes, ladders'], ['Doors', 'doors and gates'], ['Signs', ''], ['Mines', 'mine walls and stone piles players can mine'], ['Misc.', 'everything else']],
        items: [['Weapons', ''], ['Armor', 'helmets, body armor, sleeves, leggings, boots, cloaks, belts'], ['Rings', ''], ['Jewelry', 'amulets and other jewelry'],
                ['Quest', 'items NPCs ask for, and labyrinth items'], ['Potions', 'potions, flowers, drinks'], ['Scrolls', 'spell and attribute scrolls'], ['Keys', ''], ['Misc.', 'everything else']],
      }[tab];
      const S = new Map(ORDER.map(([k]) => [k, []]));
      const put = (k, f) => S.get(k).push(f);
      const plant = p => () => cellPlant(p), temp = t => () => cellTemp(t);
      if (tab === 'walls') {
        for (const b of BRICKS.filter(x => match(x.name, ''))) put('Walls', () => cellBrick(b));
        for (const nw of (pal.newwalls || []).filter(x => match(x[1], x[0]))) put('Walls', plant([nw[0], nw[1], 3, nw[2]]));
        for (const t of list) put(/tree/i.test(t[1]) ? 'Trees' : /pillar|column/i.test(t[1]) ? 'Columns' : /window/i.test(t[1]) ? 'Windows' : /wall/i.test(t[1]) && !/rubble/i.test(t[1]) ? 'Walls' : 'Misc.', temp(t));
        for (const p of (pal.cobwebs ? pal.cobwebs.walls : []).filter(x => match(x[1], x[0]))) put('Webbed Walls', plant(p));
        for (const p of (pal.windows || []).filter(x => match(x[1], x[0]))) put('Windows', plant(p));
        for (const p of (pal.trees || []).filter(x => match(x[1], x[0]) || x[3].some(v => String(v) === q))) put('Trees', plant(p));
        for (const p of (pal.arches || []).filter(x => match(x[1], x[0]))) put('Misc.', plant(p));
      } else if (tab === 'objects') {
        if (match('chest', '')) put('Chests', () => cellChest());
        for (const m of [...SCATTER_PRESETS, ...scatters].filter(m => match(m.name, ''))) put('Scatter Brushes', () => cellScatter(m, scatters.includes(m)));
        for (const t of list) if (!/window/i.test(t[1])) put(objectKind(t), temp(t));     // (the windows are in Walls)
        for (const p of (pal.fences || []).filter(x => match(x[1], x[0]))) put('Fences', plant(p));
        for (const p of (pal.plants || []).filter(x => match(x[1], x[0]))) put('Plants', plant(p));
        for (const p of (pal.props || []).filter(x => match(x[1], x[0]))) put('Workshop', plant(p));
        if (pal.cobwebs) for (const p of [...pal.cobwebs.webs, ...(pal.cobwebs.more || []), ...pal.cobwebs.furniture].filter(x => match(x[1], x[0]))) put('Webs', plant(p));
      } else {
        for (const t of list) put(itemKind(t), temp(t));
      }
      for (const [k, note] of ORDER) {
        const l = S.get(k);
        if (!l.length && q) continue;
        sect(k + (note ? ' · ' + note : ''));
        if (l.length) lazy(grid(), l, f => f());
        else w.insertAdjacentHTML('beforeend', '<div class="empty">Nothing here yet.</div>');
      }
    }
  } else if (mode === 'npcs') {
    w.innerHTML = '<div class="empty">Loading…</div>';
    api('/api/chars').then(list => {
      if (mode !== 'npcs') return;
      list = list.filter(c => !q || c[1].toLowerCase().includes(q) || String(c[4]) === q);
      list.sort((a, b) => b[5] - a[5] || a[1].localeCompare(b[1]));
      const box = document.createElement('div'); box.className = 'list'; w.innerHTML = ''; w.appendChild(box);
      const s = document.createElement('div'); s.className = 'sect'; s.style.padding = '2px 2px 8px'; s.textContent = `${list.length} in the world · click to go there`; box.appendChild(s);
      lazy(box, list, c => {
        const r = document.createElement('div'); r.className = 'row';
        r.appendChild(thumb(c[6], 34));
        const d = document.createElement('div'); d.innerHTML = '<div></div><div class="n"></div>';
        d.firstChild.textContent = c[1]; d.lastChild.textContent = `${c[5] ? (c[7] ? 'player · online' : 'player · offline') : 'template ' + c[4]} · ${c[2]}, ${c[3]}`;
        r.appendChild(d); r.onclick = () => { centerOn(c[2], c[3]); selectTile(c[2], c[3]); };
        return r;
      });
    });
  } else if (mode === 'players') {
    w.innerHTML = '<div class="empty">Loading…</div>';
    api('/api/players').then(list => {
      if (mode !== 'players') return;
      list = list.filter(p => !q || p.name.toLowerCase().includes(q) || String(p.c) === q);
      const box = document.createElement('div'); box.className = 'list'; w.innerHTML = ''; w.appendChild(box);
      const s = document.createElement('div'); s.className = 'sect'; s.style.padding = '2px 2px 8px';
      s.textContent = `${list.length} character${list.length === 1 ? '' : 's'} · ${list.filter(p => p.online).length} online · click to open`; box.appendChild(s);
      lazy(box, list, p => {
        const r = document.createElement('div'); r.className = 'row';
        r.appendChild(thumb(p.sprite, 34));
        const d = document.createElement('div'); d.innerHTML = '<div></div><div class="n"></div>';
        d.firstChild.innerHTML = (p.online ? '<span style="color:var(--ok)">● </span>' : '') + esc(p.name);
        d.lastChild.textContent = `${p.rank} · ${p.kin} · ${p.online ? 'online' : p.login ? 'last seen ' + new Date(p.login * 1000).toLocaleDateString() : 'never'}`;
        r.appendChild(d); r.onclick = () => openPlayer(p.c);
        return r;
      });
      // deleted characters (backups kept by the game): bring one back
      const del = document.createElement('div'); del.className = 'list'; w.appendChild(del);
      api('/api/deletedchars').then(dl => {
        if (mode !== 'players' || !dl.files || !dl.files.length) return;
        const h = document.createElement('div'); h.className = 'sect'; h.style.padding = '14px 2px 8px'; h.textContent = 'Deleted characters · backups'; del.appendChild(h);
        for (const f of dl.files) {
          const r = document.createElement('div'); r.className = 'row';
          const m = f.match(/^(.*)-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})\d{2}\.chr$/);
          const d = document.createElement('div'); d.style.flex = '1'; d.innerHTML = '<div></div><div class="n"></div>';
          d.firstChild.textContent = m ? m[1] : f; d.lastChild.textContent = m ? `deleted ${m[2]}-${m[3]}-${m[4]} ${m[5]}:${m[6]}` : '';
          const b = document.createElement('button'); b.className = 'sm'; b.textContent = 'Restore';
          b.onclick = async e => { e.stopPropagation(); if (!confirm(`Bring ${m ? m[1] : f} back, with everything it had?`)) return;
            const res = await api('/api/playeraction', { act: 'restore', file: f }); toast(res.error || res.msg, !!res.error); leftUI(); };
          r.append(d, b); del.appendChild(r);
        }
      });
    });
  } else if (mode === 'history') {
    w.innerHTML = '<div class="empty">Loading…</div>';
    api('/api/history').then(h => {
      if (mode !== 'history') return;
      const box = document.createElement('div'); box.className = 'list'; w.innerHTML = ''; w.appendChild(box);
      const s = document.createElement('div'); s.className = 'sect'; s.style.padding = '2px 2px 8px'; s.textContent = 'This session, newest first'; box.appendChild(s);
      const items = h.history.slice().reverse();
      if (!items.length) box.insertAdjacentHTML('beforeend', '<div class="empty">Nothing changed yet.</div>');
      for (const e of items) {
        const r = document.createElement('div'); r.className = 'row';
        r.innerHTML = `<div><div></div><div class="n"></div></div>`;
        r.firstChild.firstChild.textContent = e.what;
        r.querySelector('.n').textContent = e.t + (e.tiles ? ` · ${e.tiles} tile${e.tiles === 1 ? '' : 's'} · ${e.x}, ${e.y}` : '');
        if (e.tiles) r.onclick = () => centerOn(e.x, e.y);
        box.appendChild(r);
      }
      const s2 = document.createElement('div'); s2.className = 'sect'; s2.style.padding = '14px 2px 8px'; s2.textContent = 'Backups from saves'; box.appendChild(s2);
      if (!h.backups.length) box.insertAdjacentHTML('beforeend', '<div class="empty">None yet: every save keeps a copy of the files from before it.</div>');
      h.backups.slice().reverse().forEach((b, i) => {
        const r = document.createElement('div'); r.className = 'row';
        r.innerHTML = `<div><div class="mono"></div><div class="n"></div></div>`;
        r.querySelector('.mono').textContent = b.replace(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)$/, '$1-$2-$3 $4:$5:$6');
        r.querySelector('.n').textContent = i === 0 ? 'the world before the last save · "Undo last save" goes back to it' : 'the world before an earlier save';
        box.appendChild(r);
      });
    });
  } else if (mode === 'help') {
    w.innerHTML = `<div class="keys" style="padding:4px 2px">
      <p><b style="color:var(--gold2)">Editing</b> works while the game server is stopped. While it runs you can look around: NPCs and players are shown live.</p>
      <p><b style="color:var(--gold2)">Pick something</b> on the left (a floor, a flag, a wall, an object or an item), then paint it with the
      <b>brush</b>, a <b>rectangle</b> or <b>fill</b>. Fill covers the room you click into (up to its walls), or with a floor, the patch of the same floor.</p>
      <p><b style="color:var(--gold2)">Alt</b> paints the opposite: with a flag it clears it, with a wall/object/item it erases.</p>
      <p><b style="color:var(--gold2)">Select</b> (V) a tile to see everything on it in the right panel and change it there: floor, object, item, flags.</p>
      <p><b style="color:var(--gold2)">Save to the game</b> writes the map; the files from before are kept as a backup, and <b>Undo last save</b> puts them back. Afterwards the lighting can be recomputed with <span class="mono">./server light</span> (button in the right panel after a save).</p>
      <p><b style="color:var(--gold2)">NPCs</b> (tab NPCs): pick one, choose where it faces, click a free tile. You get your own copy of it (a new template from 2000 up) that spawns and respawns on that tile, with its items, about a second after the server starts; until then it shows faded. Select an NPC to turn it, move it or remove it. Alt+click with an NPC picked removes the NPC on that tile.</p>
      <p><b style="color:var(--gold2)">Pentagrams</b> still need build mode in the game (they are numbered there).</p></div>`;
  }  subtabsUI(w, q);
}
// ---- sub-tabs (map mode): the second column lists the open tab's sections; only the picked one shows (all while searching)
let subSel = {};
try { subSel = JSON.parse(localStorage.getItem('myv2.subtabs') || '{}'); } catch (e) {}
function subtabsUI(w, q) {
  const col = $('#subtabs'), left = $('#left'); col.innerHTML = '';
  left.classList.toggle('single', mode !== 'map');
  const groups = []; let cur = null;
  if (mode === 'map') for (const el of [...w.children]) {
    if (el.classList.contains('sect')) { cur = { title: el.textContent, els: [el] }; groups.push(cur); }
    else if (cur) cur.els.push(el);
  }
  const lw = mode !== 'map' ? '280px' : groups.length >= 2 ? '474px' : '366px';
  if ($('#app').style.getPropertyValue('--lw') !== lw) { $('#app').style.setProperty('--lw', lw); setTimeout(resize, 0); }
  col.style.display = groups.length >= 2 ? '' : 'none';
  if (groups.length < 2) return;
  const short = t => t.split(' · ')[0].trim();
  let pick = groups.find(g => short(g.title) === subSel[tab]) || groups[0];
  const show = g => {
    pick = g; if (!q) { subSel[tab] = short(g.title); try { localStorage.setItem('myv2.subtabs', JSON.stringify(subSel)); } catch (e) {} }
    groups.forEach(x => x.els.forEach(el => { el.style.display = (q || x === g) ? '' : 'none'; }));
    col.querySelectorAll('button').forEach((b, i) => b.classList.toggle('on', !q && groups[i] === g));
  };
  groups.forEach(g => {
    const b = document.createElement('button'); b.textContent = short(g.title); b.title = g.title;
    b.onclick = () => { if (q) { g.els[0].scrollIntoView({ block: 'start' }); return; } show(g); $('#palwrap').scrollTop = 0; };
    col.appendChild(b);
  });
  show(pick);
}
$('#lsearch').oninput = () => leftUI();
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  mode = b.dataset.m; document.querySelectorAll('nav button').forEach(x => x.classList.toggle('on', x === b)); $('#lsearch').value = '';
  $('#app').classList.toggle('srvmode', mode === 'server');
  $('#app').classList.toggle('qmode', mode === 'quests');
  $('#app').classList.toggle('imode', mode === 'items');
  if (mode === 'items') { itemsLoad(); return; }
  if (mode === 'server') { srvRefresh(); logRefresh(true); return; }
  if (mode === 'quests') { if (!qAnyDirty()) { QS = null; questsRender(); questsLoad(); } else questsRender(); return; }
  leftUI(); setTimeout(resize, 0);
});

// ---------------------------------------------------------------- right panel
function layersUI() {
  const L = [['floors', 'Floors'], ['ground', 'Ground as in the game (soft edges, shade by walls)'], ['walls', 'Walls and objects'], ['items', 'Items'], ['chars', 'Characters'], ['npcnames', 'NPC and player names (N)'], ['see', 'See through walls (W)'], ['light', 'Light from lamps (L)'], ['grid', 'Grid (G)'], ['names', 'Area names']];
  $('#layers').innerHTML = L.map(([k, v]) => `<label class="chk"><input type="checkbox" data-l="${k}" ${show[k] ? 'checked' : ''}><span>${v}</span></label>`).join('');
  $('#layers').querySelectorAll('input').forEach(i => i.onchange = () => { show[i.dataset.l] = i.checked; toggles(); redraw(); try { localStorage.setItem('myv2.npcnames', show.npcnames ? '1' : '0'); localStorage.setItem('myv2.ground', show.ground ? '1' : '0'); } catch (e) {} });
  $('#flagshow').innerHTML = FLAGS.map((f, i) => `<label class="chk"><input type="checkbox" data-f="${i}" ${flagOn.has(i) ? 'checked' : ''}><span class="dot" style="background:${FCOL[i]}"></span><span>${f}</span></label>`).join('');
  $('#flagshow').querySelectorAll('input').forEach(i => i.onchange = () => { const b = +i.dataset.f; i.checked ? flagOn.add(b) : flagOn.delete(b); redraw(); });
  toggles();
}
function toggles() {
  $('#tgrid').classList.toggle('on', show.grid); $('#twalls').classList.toggle('on', show.see); $('#tlight').classList.toggle('on', show.light);
}
function flipShow(k) { show[k] = !show[k]; layersUI(); redraw(); }
$('#tgrid').onclick = () => flipShow('grid'); $('#twalls').onclick = () => flipShow('see'); $('#tlight').onclick = () => flipShow('light');
function showDock(open) { $('#showdock').classList.toggle('shut', !open); $('#sdhd').classList.toggle('on', open); try { localStorage.setItem('myv2.showdock', open ? '1' : '0'); } catch (e) {} }
try { if (localStorage.getItem('myv2.showdock') === '1') showDock(true); } catch (e) {}
$('#sdhd').onclick = () => showDock($('#showdock').classList.contains('shut'));
$('#tright').onclick = () => {
  const hid = $('#app').classList.toggle('noright');
  $('#tright').textContent = hid ? '‹' : '›'; $('#tright').title = hid ? 'Show the right panel' : 'Hide the right panel';
  setTimeout(resize, 0);
};

let selPatrol = null;   // the patrol route of the selected NPC: [[x, y], ...]
async function selectTile(x, y) {
  selTile = { x, y }; selPatrol = null; redrawTop();
  const r = await api(`/api/tile?x=${x}&y=${y}`);
  if (!selTile || selTile.x !== x || selTile.y !== y) return;
  const ro = RO();
  const el = $('#tile');
  el.innerHTML = `<div class="hd mono">${x}, ${y}</div><div>${esc(r.zone || 'no zone')}</div>
    <div class="kv">
      <span class="k">Floor</span><span class="v" id="tf"></span>
      <span class="k">Object</span><span class="v" id="to"></span>
      <span class="k">Item</span><span class="v" id="ti"></span>
      ${r.char || r.pending ? `<span class="k">${r.char && r.char.player ? 'Player' : 'NPC'}</span><span class="v" id="tc"></span>` : ''}
      <span class="k">Light</span><span class="v">${r.light}</span>
    </div>
    <div class="flg" id="tfl"></div>`;
  const tf = $('#tf'); tf.appendChild(thumb(r.floor, 28));
  const fin = document.createElement('input'); fin.type = 'number'; fin.value = r.floor; fin.disabled = ro; fin.title = 'Type a floor sprite number';
  fin.onchange = () => edit([{ op: 'floor', x, y, s: +fin.value, set: false }], 'floor ' + fin.value, true);
  tf.appendChild(fin);
  const to = $('#to');
  if (r.object) {
    to.appendChild(thumb(r.object, 28)); to.insertAdjacentHTML('beforeend', `<span class="nm mono">${r.object}${r.flags.includes('move block') ? ' · blocks' : ''}</span>`);
    if (!ro) { const b = document.createElement('button'); b.className = 'x'; b.textContent = 'remove'; b.onclick = () => edit([{ op: 'erase', x, y }], 'erase', true); to.appendChild(b); }
  } else to.textContent = '–';
  const ti = $('#ti');
  if (r.item) {
    ti.appendChild(thumb(r.item.sprite, 28));
    const n = document.createElement('span'); n.className = 'nm'; n.textContent = r.item.name; n.title = `template ${r.item.temp} · driver ${r.item.driver}${r.item.desc ? '\n' + r.item.desc : ''}`; ti.appendChild(n);
    if (!ro) { const b = document.createElement('button'); b.className = 'x'; b.textContent = 'remove'; b.onclick = () => edit([{ op: 'erase', x, y }], 'erase', true); ti.appendChild(b); }
  } else ti.textContent = '–';
  if (r.char) { const n = document.createElement('span'); n.className = 'nm'; n.textContent = `${r.char.name} (template ${r.char.temp})`; $('#tc').appendChild(n); }
  if (r.pending) { $('#tc').appendChild(thumb(r.pending.sprite, 28)); const n = document.createElement('span'); n.className = 'nm'; n.textContent = `${r.pending.name} (template ${r.pending.temp}) · spawns here`; $('#tc').appendChild(n); }
  if ((r.char && !r.char.player) || r.pending) npcEditor(el, r, x, y, ro);
  const pr = (r.char || r.pending || {}).patrol;
  if (pr && pr.length) { selPatrol = [[x, y], ...pr]; redrawTop(); }
  if (r.item) { lootEditor(el, r, x, y, ro); const df = decorFacing(x, y, r.item, ro); if (df) el.appendChild(df); itemEditor(el, r, x, y, ro); }
  const fl = $('#tfl');
  FLAGS.forEach((f, i) => {
    const on = r.flags.includes({ 'blocks walking': 'move block', 'blocks sight': 'sight block', 'no fighting': 'no fight' }[f] || f);
    const l = document.createElement('label'); l.className = 'chk';
    l.innerHTML = `<input type="checkbox" ${on ? 'checked' : ''} ${ro ? 'disabled' : ''}><span class="dot" style="background:${FCOL[i]}"></span><span></span>`;
    l.lastChild.textContent = f;
    l.firstChild.onchange = e => edit([{ op: 'flag', x, y, bit: i, mode: e.target.checked ? 1 : 0 }], (e.target.checked ? 'set ' : 'cleared ') + f, true);
    fl.appendChild(l);
  });
}


// ---- loot: chests, flowers, shelves... (item drivers that give something when used)
const LOOT = { 1: 'gives one item', 42: 'gives one item at random', 59: 'gives gold', 30: 'needs an item in the hand, which it takes', 53: 'gives an item engraved with the player\'s name', 54: 'gives an item and alerts the monsters nearby', 75: 'MyV2 chest' };
const LEGACY_TIER = { 57: ['bronze', 'helm'], 59: ['bronze', 'armor'], 63: ['steel', 'helm'], 65: ['steel', 'armor'], 69: ['golden', 'helm'], 71: ['golden', 'armor'],
  75: ['crystal', 'helm'], 76: ['crystal', 'armor'], 94: ['titanium', 'helm'], 95: ['titanium', 'armor'], 981: ['emerald', 'helm'], 982: ['emerald', 'armor'] };
const METALS = [['any', 'any metal'], ['bronze', 'Bronze'], ['steel', 'Steel'], ['golden', 'Golden'], ['emerald', 'Emerald'], ['crystal', 'Crystal'], ['titanium', 'Titanium']];
const durText = t => { const s2 = Math.round(t / 18); return s2 >= 3600 ? (s2 / 3600).toFixed(s2 % 3600 ? 1 : 0) + ' h' : s2 >= 60 ? Math.round(s2 / 60) + ' min' : s2 + ' s'; };
function legacyRewards(it) {     // what an old-style loot item gives, as editor rewards
  const d = it.data, out = [];
  if (it.driver === 59) out.push({ type: 'gold', v: d[0] * 100, w: 1 });
  else if (it.driver === 42) {
    const cnt = {}; for (const v of d) if (v) cnt[v] = (cnt[v] || 0) + 1;
    const LV = { bronze: 3, steel: 6, golden: 9, emerald: 12, crystal: 15, titanium: 18 };     // as the old chests made them
    for (const [t, w] of Object.entries(cnt)) { const lt = LEGACY_TIER[t]; out.push(lt ? { type: 'tier', tiers: ['magic'], metals: [lt[0]], piece: lt[1], lo: LV[lt[0]] - 1, hi: LV[lt[0]] + 1, w } : { type: 'item', v: +t, w }); }
  } else if (d[0]) out.push({ type: 'item', v: d[0], w: 1 });
  return out;
}
function rewardText(r) {
  if (r.type === 'gold') return `${Math.floor(r.v / 100)}G ${r.v % 100}S`;
  if (r.type === 'nothing') return 'nothing ("It\'s empty...")';
  if (r.type === 'tier') return `a new ${(r.tiers || ['magic']).join('/')} ${r.metals === 'fit' || !r.metals ? '' : r.metals.join('/') + ' '}${r.piece === 'any' ? 'helmet or armor' : r.piece === 'helm' ? 'helmet' : 'body armor'}${r.lo ? `, level ${r.lo}${r.hi > r.lo ? '-' + r.hi : ''}` : ''}`;
  return (iname(r.v) || 'template ' + r.v) + (r.type === 'unique' ? ' (only once on the server)' : '');
}
// the chest on a tile: a short summary in the side panel; the editing happens in the big window (openChest)
async function lootEditor(el, r, x, y, ro) {
  const it = r.item;
  if (!(it.driver in LOOT)) return;
  const box = document.createElement('div'); box.className = 'ied'; el.appendChild(box);
  const tk = await api(`/api/chest?x=${x}&y=${y}`);
  if (!box.isConnected) return;
  const isNew = it.driver === 75, C = isNew ? tk.chest : null;
  const rw = C ? C.rewards : legacyRewards(it), tot = rw.reduce((a, b) => a + (+b.w || 0), 0) || 1;
  box.innerHTML = `<div class="lb" style="color:var(--gold2)">${isNew ? 'Chest' : 'Loot · ' + esc(LOOT[it.driver])}</div><div class="note"></div>`;
  const ul = box.querySelector('.note');
  ul.innerHTML = rw.length ? rw.map(q => `${esc(rewardText(q))}${rw.length > 1 ? ` <span class="hint">· ${Math.round((+q.w || 0) / tot * 100)}%</span>` : ''}`).join('<br>')
    : `<span class="hint">${isNew ? 'no rewards set yet: it is empty' : 'nothing set'}</span>`;
  if (it.driver === 30) ul.innerHTML += `<br><span class="hint">takes: ${esc(iname(it.data[1]) || 'template ' + it.data[1])}</span>`;
  if (C && C.first) ul.innerHTML = `<span class="hint">first time for each player:</span> ${esc(iname(C.first) || 'template ' + C.first)}<br>` + ul.innerHTML;
  ul.innerHTML += `<br><span class="hint">opens again after ${C ? durText((C.refill || 0) * 18) : durText(it.duration)}${C && C.once ? ' · once per player' : ''}</span>`;
  const b = document.createElement('button'); b.className = 'sm'; b.style.marginTop = '6px';
  b.textContent = isNew ? 'Edit chest…' : 'Convert to an editor chest…';
  b.title = 'Opens the chest editor: weighted rewards with items, gold, tier armor, once-only items, once per player, its own refill time';
  b.onclick = () => openChest(x, y);
  const fc = chestFacing(x, y, it, ro);
  if (fc) { const l = document.createElement('div'); l.className = 'lb'; l.textContent = 'Facing'; box.append(l, fc); }
  box.append(b);
}

async function openChest(x, y) {
  if (tplDirty() && !confirm('You have changes here you did not apply. Leave them?')) return;
  const [r, tk] = await Promise.all([api(`/api/tile?x=${x}&y=${y}`), api(`/api/chest?x=${x}&y=${y}`)]);
  const it = r.item;
  if (!it || !(it.driver in LOOT)) return toast(`There is no chest on ${x}, ${y}.`, true);
  const isNew = it.driver === 75;
  let C = isNew && tk.chest ? JSON.parse(JSON.stringify(tk.chest)) : null;
  if (isNew && !C) C = { refill: 3600, once: 0, rewards: [] };
  TP = { kind: 'chest', t: x + ',' + y, x, y, it, isNew, name: it.name, C, orig: {}, cur: {}, tab: 'chest' };
  TP.Corig = JSON.stringify(C) + '|' + it.name;
  $('#tpl').classList.add('on'); $('#tpl').classList.remove('picking'); tplRender();
}
// a chest's facing: the game's own chest in its two looks (220/221 lock facing south, 222/223 lock facing west)
const CHEST_FACES = [[220, 221, 'S', 'south'], [222, 223, 'W', 'west']];
function chestFacing(x, y, it, ro, after) {
  const cur = CHEST_FACES.findIndex(f => f[0] === it.sprite || f[1] === it.sprite);
  if (cur < 0) return null;
  const d = document.createElement('div'); d.className = 'faces';
  CHEST_FACES.forEach((f, i) => {
    const b = document.createElement('button'); b.className = 'face' + (i === cur ? ' on' : ''); b.disabled = ro;
    b.title = 'Lock facing ' + f[3];
    b.append(thumb(f[0], 44, 44), Object.assign(document.createElement('span'), { className: 'fl', textContent: f[2] }));
    b.onclick = async () => { if (i === cur) return; await edit([{ op: 'itemedit', x, y, sprite: [f[0], f[1]] }], `turned the chest at ${x},${y} to face ${f[3]}`, false); it.sprite = f[0]; if (after) after(); };
    d.append(b);
  });
  return d;
}
// the facing of a placed decoration (Nov 16): the same thing for each wall - S, W: seen from the front; N, E: its back
// (the wall is in front of it; it shows with hide walls). tools/sprites/wall_decor*.py, sprites 48000-48025.
const W4 = (s, w, n, e) => [[s, 0, 'S', 'wall south'], [w, 0, 'W', 'wall west'], [n, 0, 'N', 'wall north (its back)'], [e, 0, 'E', 'wall east (its back)']];
const DECOR_FACES = [
  [[792, 0, 'S', 'facing south'], [48020, 0, 'W', 'facing west'], [48021, 0, 'N', 'facing north'], [48022, 0, 'E', 'facing east']],
  [[914, 0, 'S', 'facing south'], [48023, 0, 'W', 'facing west'], [48024, 0, 'N', 'facing north'], [48025, 0, 'E', 'facing east']],
  W4(572, 48001, 48004, 48007), W4(580, 48002, 48005, 48008), W4(48000, 48003, 48006, 48009), W4(16553, 16552, 48010, 48011),
  W4(16554, 16555, 48012, 48013), W4(16556, 16557, 48014, 48015), W4(16908, 16897, 48018, 48019), W4(16909, 16898, 48018, 48019),
  W4(620, 622, 626, 624)];
function decorFacing(x, y, it, ro) {
  const set = DECOR_FACES.find(s => s.some(f => f[0] === it.sprite));
  if (!set) return null;
  const cur = set.findIndex(f => f[0] === it.sprite);
  const d = document.createElement('div'); d.className = 'faces';
  set.forEach((f, i) => {
    const b = document.createElement('button'); b.className = 'face' + (i === cur ? ' on' : ''); b.disabled = ro; b.title = f[3];
    b.append(thumb(f[0], 44, 44), Object.assign(document.createElement('span'), { className: 'fl', textContent: f[2] }));
    b.onclick = async () => { if (i === cur) return; await edit([{ op: 'itemedit', x, y, sprite: [f[0], f[1]] }], `turned ${it.name || 'the item'} at ${x},${y}: ${f[3]}`, false); selectTile(x, y); };
    d.append(b);
  });
  const box = document.createElement('div'); box.className = 'ied';
  const l = document.createElement('div'); l.className = 'lb'; l.textContent = 'Facing'; box.append(l, d);
  return box;
}
function chestDirty() { return TP && TP.kind === 'chest' && JSON.stringify(TP.C) + '|' + TP.name !== TP.Corig; }

const RW_TYPES = [['item', 'Item', 'One item from a template'], ['gold', 'Gold', 'A sum of money'], ['tier', 'Tier armor', 'A newly made magic, rare or epic helmet or body armor'],
  ['unique', 'Once on the server', 'An item only one player ever gets'], ['nothing', 'Nothing', '"It\'s empty..." (makes the good things rarer)']];
const RW_COL = { item: '#8fb6d8', gold: '#e2b84a', tier: '#b58be0', unique: '#e0775a', nothing: '#6f675a' };
function newReward(type, w) {
  return type === 'tier' ? { type, tiers: ['magic'], metals: 'fit', piece: 'any', lo: 1, hi: 6, w } : type === 'gold' ? { type, v: 1000, w } : type === 'nothing' ? { type, w } : { type, v: 0, w };
}
function chestRender(el) {
  const it = TP.it, ro = RO();
  el.querySelector('.ttl').innerHTML = '';
  el.querySelector('.ttl').append(thumb(it.sprite, 34));
  el.querySelector('.ttl').insertAdjacentHTML('beforeend', '<span style="vertical-align:middle;margin-left:8px"></span><small></small>');
  el.querySelector('.ttl span').textContent = TP.name || 'Chest';
  el.querySelector('.ttl small').textContent = `chest on ${TP.x}, ${TP.y}${TP.isNew ? '' : ' · ' + LOOT[it.driver]}`;
  el.querySelector('.mtabs').innerHTML = '<button class="on">Rewards</button>';
  const body = el.querySelector('.mbody'); body.innerHTML = '';
  const again = () => { const st = body.scrollTop; chestRender(el); el.querySelector('.mbody').scrollTop = st; };
  const ft = el.querySelector('.mft');
  if (!TP.C) {        // an old-style one: what it gives now, and Convert
    const rw = legacyRewards(it), tot = rw.reduce((a, b) => a + b.w, 0);
    body.innerHTML = `<h4>What it gives now</h4><div class="note2"></div>
      <h4>Make it an editor chest</h4><div class="hint" style="max-width:640px">Then you choose its rewards here: items, gold, newly made tier armor and items only one player ever gets, each with a chance.
      You also set how long it stays empty after it is opened, and whether each player gets something from it only once. What it gives now is filled in to start with.</div>`;
    const n2 = body.querySelector('.note2');
    n2.innerHTML = (rw.length ? rw.map(q => `${esc(rewardText(q))}${rw.length > 1 ? ` <span class="hint">· ${Math.round(q.w / tot * 100)}%</span>` : ''}`).join('<br>') : '<span class="hint">nothing set</span>')
      + (it.driver === 30 ? `<br><span class="hint">takes: ${esc(iname(it.data[1]) || 'template ' + it.data[1])}</span>` : '')
      + `<br><span class="hint">opens again after ${durText(it.duration)}</span>`;
    ft.innerHTML = '<span class="sp"></span><button class="btn ghost" id="tcancel">Close</button><button class="btn pri" id="tconv">Convert…</button>';
    $('#tcancel').onclick = closeTemplate;
    $('#tconv').disabled = ro;
    $('#tconv').onclick = () => {
      if ([30, 53, 54].includes(it.driver) && !confirm('Converting drops its special part (' + LOOT[it.driver] + '). Convert anyway?')) return;
      TP.C = { refill: Math.round(it.duration / 18), once: 0, rewards: rw.length ? rw : [newReward('item', 1)] }; again();
    };
    return;
  }
  const C = TP.C;
  // --- how it opens
  body.insertAdjacentHTML('beforeend', '<h4>The chest</h4>');
  const g = document.createElement('div'); g.className = 'grid2'; body.append(g);
  const nm = document.createElement('input'); nm.type = 'text'; nm.maxLength = 39; nm.value = TP.name; nm.oninput = () => { TP.name = nm.value; };
  const rf = document.createElement('div'); rf.className = 'ipick';
  rf.append(num(() => Math.round((C.refill || 0) / 60), v => { C.refill = v * 60; }, 0, 100000), 'minutes', Object.assign(document.createElement('span'), { className: 'hint', textContent: '(0 = right away; 60 = an hour)' }));
  const fc = chestFacing(TP.x, TP.y, TP.it, ro, () => chestRender(el));
  if (fc) g.append(Object.assign(document.createElement('div'), { className: 'lb', textContent: 'Facing' }), fc);
  g.append(Object.assign(document.createElement('div'), { className: 'lb', textContent: 'Name players see' }), nm,
    Object.assign(document.createElement('div'), { className: 'lb', textContent: 'Stays empty for' }), rf,
    Object.assign(document.createElement('div'), { className: 'lb', textContent: 'Once per player' }),
    chk('Each player gets something from it only once (others still can)', () => !!C.once, on => C.once = on ? 1 : 0),
    Object.assign(document.createElement('div'), { className: 'lb', textContent: 'First-time reward' }),
    chk('The first time each player opens it, they get a special item', () => C.first !== undefined && C.first !== null, on => { if (on) C.first = C.first || 0; else delete C.first; again(); }));
  if (C.first !== undefined && C.first !== null) {
    g.append(document.createElement('div'), ipick(() => C.first, v => { C.first = v; }, { filter: t => t[3], none: 'pick one' }),
      document.createElement('div'), Object.assign(document.createElement('div'), { className: 'hint',
        textContent: 'Every player gets this once, the first time they open the chest, instead of a draw. The chest stays closed for the others. After that it gives from the rewards below as usual, but that player first has to wait the "Stays empty for" time.' + (C.once ? ' With "once per player" on, that is one draw after the first-time item.' : '') }));
  }
  // --- the chances
  const tot = C.rewards.reduce((a, b) => a + (+b.w || 0), 0) || 1;
  body.insertAdjacentHTML('beforeend', `<h4>Rewards <span class="hint" style="font-weight:400">· one is drawn by its chance each time it is opened</span></h4>`);
  if (C.rewards.length) {
    const bar = document.createElement('div'); bar.className = 'cbar';
    C.rewards.forEach((q, i) => { const s = document.createElement('div'); s.style.flex = String(+q.w || 0); s.style.background = RW_COL[q.type]; s.title = `${i + 1}. ${rewardText(q)} · ${Math.round((+q.w || 0) / tot * 100)}%`; s.textContent = i + 1; bar.append(s); });
    body.append(bar);
  } else body.insertAdjacentHTML('beforeend', '<div class="hint">No rewards yet: it is empty. Add one below.</div>');
  const list = document.createElement('div'); list.className = 'rwl'; body.append(list);
  C.rewards.forEach((q, i) => {
    const card = document.createElement('div'); card.className = 'rwc'; card.style.borderLeftColor = RW_COL[q.type];
    const hd = document.createElement('div'); hd.className = 'rwh';
    hd.insertAdjacentHTML('beforeend', `<b>${i + 1}</b>`);
    const ty = document.createElement('div'); ty.className = 'seg2';
    for (const [v, l, tip] of RW_TYPES) {
      const b = document.createElement('button'); b.textContent = l; b.title = tip; b.className = q.type === v ? 'on' : '';
      b.onclick = () => { if (q.type !== v) { C.rewards[i] = (v === 'unique' && q.type === 'item') || (v === 'item' && q.type === 'unique') ? { ...q, type: v } : newReward(v, q.w); again(); } };
      ty.append(b);
    }
    hd.append(ty, Object.assign(document.createElement('span'), { className: 'sp' }));
    const wt = document.createElement('div'); wt.className = 'ipick';
    wt.append('chance weight', num(() => q.w, v => { q.w = v; again(); }, 1, 1000), Object.assign(document.createElement('span'), { className: 'pct', textContent: Math.round((+q.w || 0) / tot * 100) + '%' }));
    const up = document.createElement('button'); up.className = 'sm'; up.textContent = '↑'; up.title = 'Move up'; up.disabled = !i;
    up.onclick = () => { C.rewards.splice(i - 1, 0, C.rewards.splice(i, 1)[0]); again(); };
    const cp = document.createElement('button'); cp.className = 'sm'; cp.textContent = 'Copy'; cp.title = 'Add a copy of this reward';
    cp.onclick = () => { C.rewards.splice(i + 1, 0, JSON.parse(JSON.stringify(q))); again(); };
    const xx = document.createElement('button'); xx.className = 'sm'; xx.textContent = '×'; xx.title = 'Remove this reward';
    xx.onclick = () => { C.rewards.splice(i, 1); again(); };
    hd.append(wt, up, cp, xx); card.append(hd);
    const bd = document.createElement('div'); bd.className = 'grid2'; card.append(bd);
    const row = (l, e) => { bd.append(Object.assign(document.createElement('div'), { className: 'lb', textContent: l }), e); };
    if (q.type === 'item' || q.type === 'unique') {
      row('Item', ipick(() => q.v, v => { q.v = v; }, { filter: t => t[3], none: 'pick one' }));
      if (q.type === 'unique') bd.append(document.createElement('div'), Object.assign(document.createElement('div'), { className: 'hint', textContent: 'Only one player ever gets it from this chest; after that it is left out of the draw. (Items marked Unique are also left out while a copy exists anywhere.)' }));
    } else if (q.type === 'gold') {
      const d2 = document.createElement('div'); d2.className = 'ipick';
      d2.append(num(() => Math.floor(q.v / 100), v => { q.v = v * 100 + q.v % 100; }, 0), 'gold', num(() => q.v % 100, v => { q.v = Math.floor(q.v / 100) * 100 + v; }, 0, 99), 'silver');
      row('Amount', d2);
    } else if (q.type === 'tier') {
      const chips = (opts, has, toggle) => { const d2 = document.createElement('div'); d2.className = 'chips';
        for (const [v, l] of opts) { const b2 = document.createElement('button'); b2.className = 'chip' + (has(v) ? ' on' : ''); b2.textContent = l; b2.onclick = () => { toggle(v); again(); }; d2.append(b2); }
        return d2; };
      q.tiers = q.tiers || ['magic'];
      row('Tier', chips([['magic', 'Magic'], ['rare', 'Rare'], ['epic', 'Epic']], v => q.tiers.includes(v),
        v => { q.tiers = q.tiers.includes(v) ? q.tiers.filter(x => x !== v) : [...q.tiers, v]; if (!q.tiers.length) q.tiers = [v]; }));
      const lv = document.createElement('div'); lv.className = 'ipick';
      lv.append(num(() => q.lo || 1, v => { q.lo = v; if ((q.hi || 0) < v) q.hi = v; again(); }, 1, 20), 'to', num(() => q.hi || q.lo || 1, v => { q.hi = Math.max(v, q.lo || 1); if (!q.lo) q.lo = 1; again(); }, 1, 20));
      row('Level', lv);
      row('Metal', chips([['fit', 'Fits the level'], ...METALS.slice(1)], v => v === 'fit' ? q.metals === 'fit' : Array.isArray(q.metals) && q.metals.includes(v),
        v => { if (v === 'fit') q.metals = 'fit'; else { const cur = Array.isArray(q.metals) ? q.metals : []; q.metals = cur.includes(v) ? cur.filter(x => x !== v) : [...cur, v]; if (!q.metals.length) q.metals = 'fit'; } }));
      row('Piece', chips([['any', 'Helmet or body armor'], ['helm', 'Helmet'], ['armor', 'Body armor']], v => (q.piece || 'any') === v, v => { q.piece = v; }));
      bd.append(document.createElement('div'), Object.assign(document.createElement('div'), { className: 'hint',
        textContent: (q.tiers.length > 1 ? 'Several tiers: drawn like monster drops (Magic 70 : Rare 22 : Epic 8). ' : '') +
          (q.metals === 'fit' ? 'Metal: one that fits the level, like monster drops (Bronze 1-6, Steel 1-20, Golden 5-14, Emerald 9-17, Crystal 11-20, Titanium 16-20).' : 'Metal: one of these, at a level in your range.') + (q.lo ? '' : ' Level: the old chest\'s own range (set one to change it).') }));
    } else row('', Object.assign(document.createElement('div'), { className: 'hint', textContent: 'The player gets nothing ("It\'s empty..."). Use it to make the other rewards rarer.' }));
    list.append(card);
  });
  const ad = document.createElement('div'); ad.className = 'rwadd';
  ad.append(Object.assign(document.createElement('span'), { className: 'hint', textContent: 'Add:' }));
  for (const [v, l, tip] of RW_TYPES) { const b = document.createElement('button'); b.className = 'btn sec'; b.textContent = '+ ' + l; b.title = tip; b.onclick = () => { C.rewards.push(newReward(v, 1)); again(); setTimeout(() => { const m = el.querySelector('.mbody'); m.scrollTop = m.scrollHeight; }, 0); }; ad.append(b); }
  body.append(ad);
  ft.innerHTML = `${TP.isNew ? '<button class="btn sec" id="tcopy" title="Put down new chests with these rewards, name and facing: click spots on the map. Each copy is its own chest (own timer, own once-per-player list).">Copy this chest…</button>' : ''}<span class="hint">${TP.isNew ? '' : 'Saving makes it an editor chest. '}${info.running ? 'Live: goes straight into the running game.' : ''}</span><span class="sp"></span><button class="btn ghost" id="tcancel">Close</button><button class="btn pri" id="tapply">${TP.isNew ? 'Save chest' : 'Save and convert'}</button>`;
  $('#tcancel').onclick = closeTemplate;
  if ($('#tcopy')) { $('#tcopy').onclick = startChestCopy; $('#tcopy').disabled = ro; }
  $('#tapply').disabled = ro;
  $('#tapply').onclick = async () => {
    if (C.rewards.some(q => (q.type === 'item' || q.type === 'unique') && !q.v)) return toast('Pick an item for every item reward.', true);
    if (C.first === 0) return toast('Pick the first-time item (or untick First-time reward).', true);
    const r2 = await api('/api/chest', { x: TP.x, y: TP.y, chest: C });
    if (r2.error) return toast(r2.error, true);
    const op = { op: 'itemedit', x: TP.x, y: TP.y };
    if (!TP.isNew) op.driver = 75;
    if (TP.name !== TP.it.name) op.name = TP.name;
    if (Object.keys(op).length > 3) await edit([op], `${TP.isNew ? 'chest' : 'converted ' + TP.it.name + ' to an editor chest'} at ${TP.x},${TP.y}`, false);
    TP.isNew = true; TP.it = { ...TP.it, driver: 75, name: TP.name };
    TP.Corig = JSON.stringify(C) + '|' + TP.name;
    toast('Chest: ' + r2.msg); chestRender(el);
    if (selTile && selTile.x === TP.x && selTile.y === TP.y) selectTile(TP.x, TP.y);
  };
}

// ---- Copy this chest: the chest brush puts down new chests with the same rewards, name and facing (each its own chest:
// its own refill timer, its own once-per-player list - those go by the spot)
let chestCopy = null;   // {temp, C, name, face}
function startChestCopy() {
  if (chestDirty()) return toast('Save the chest first, then copy it.', true);
  const row = pal.templates.find(t => t[0] === TP.it.temp);
  if (!row) return toast('Its item template is not in the list.', true);
  const face = CHEST_FACES.find(f => f[0] === TP.it.sprite || f[1] === TP.it.sprite);
  const cp = { temp: row[0], C: JSON.parse(JSON.stringify(TP.C)), name: TP.name, face: face ? [face[0], face[1]] : null };
  closeTemplate(); if (TP) return;
  if (mode !== 'map') { const nb = document.querySelector('nav button[data-m="map"]'); if (nb) nb.click(); }
  setBrush({ kind: 'place', t: row }); chestCopy = cp;
  toast(`Copying "${cp.name}": click free spots on the map to put copies there (pick another brush to stop).`);
}
async function placeChestCopy(x, y) {
  const cp = chestCopy;
  const r2 = await api('/api/chest', { x, y, chest: cp.C });
  if (r2.error) return toast(r2.error, true);
  const op = { op: 'itemedit', x, y };
  const it = (await api(`/api/tile?x=${x}&y=${y}`)).item || {};
  if (cp.name && cp.name !== it.name) op.name = cp.name;
  if (cp.face && it.sprite !== cp.face[0]) op.sprite = cp.face;
  if (Object.keys(op).length > 3) await edit([op], `copied chest at ${x},${y}`, false);
  selectTile(x, y);
  toast(`Copy of "${cp.name}" on ${x}, ${y} · its own chest (own timer). Click another spot for more, or pick another brush.`);
}

// ---- + Chest: one plain chest for the whole map; each one placed gets its own rewards
async function chestBrush() {
  let row = pal.templates.find(t => t[4] === 75 && t[1] === 'Chest') || pal.templates.find(t => t[4] === 75);
  if (!row) {
    if (RO()) return toast('The game server is running and live editing is not available.', true);
    const src = pal.templates.find(t => t[1] === 'Treasure Chest' && t[4] === 42) || pal.templates.find(t => /chest/i.test(t[1]) && !t[3]);
    if (!src) return toast('No chest template found to start from.', true);
    const r = await api('/api/edit', { ops: [{ op: 'itempnew', from: src[0], name: 'Chest' }], label: 'new item template Chest' });
    if (r.error || !r.made) return toast(r.error || (r.msgs || []).join('\n') || 'Could not make it.', true);
    const t = r.made[1];
    await edit([{ op: 'itempset', t, fields: { driver: 75, data: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0] }, update_map: false }], 'Chest template ' + t + ' is an editor chest');
    const it = await api('/api/itemp?t=' + t);
    row = [t, it.name, it.sprite[0], bit(it.flags, 2) ? 1 : 0, it.driver, (bit(it.flags, 0) ? 1 : 0) | (bit(it.flags, 1) ? 2 : 0),
      (bit(it.flags, 2) || bit(it.flags, 4) || bit(it.flags, 5) || bit(it.flags, 9) || bit(it.flags, 10)) ? 1 : 0];
    pal.templates.push(row);
  }
  setBrush({ kind: 'place', t: row });
  if (mode === 'map') leftUI();
  toast('Chest brush ready: click a free spot on the map; its rewards window opens.');
}
function cellChest() {
  const c = document.createElement('div'); c.className = 'cell chestcell';
  const row = pal.templates.find(t => t[4] === 75 && t[1] === 'Chest');
  c.dataset.k = row ? 'place:' + row[0] : 'chest:new';
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = 'A plain chest. Click a spot on the map to put one there, then choose what it gives. Every chest you place has its own rewards.';
  c.appendChild(thumb(row ? row[2] : 220, 64, 64)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = '+ Chest'; c.appendChild(l);
  c.onclick = chestBrush;
  return c;
}

// ---- area brushes: a floor mix plus scattered trees, plants, rocks... (Areas tab)
let areas = [], areaLearn = false;
let areaFloor = true;
try { areaFloor = localStorage.getItem('myv2.areafloor') !== '0'; } catch (e) {}
function setAreaFloor(on) { areaFloor = on; try { localStorage.setItem('myv2.areafloor', on ? '1' : '0'); } catch (e) {} }
// ---- rugs (Floors tab): drag a rectangle; corners and sides go where they belong, the middle at random.
// Slots by the minimap: north = smaller x (the first row), west = smaller y.
let rugs = [], rugLearn = false;
function loadRugs() { return api('/api/rugs').then(r => { if (Array.isArray(r)) rugs = r; return rugs; }); }
const rugByName = n => rugs.find(r => r.name === n);
function rugOps(R, x0, y0, x1, y1) {
  const ops = [], fill = (R.fill && R.fill.length ? R.fill : [[R.n, 1]]).map(([s, w]) => ({ s, w }));
  for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) {
    const N = x === x0, S = x === x1, W = y === y0, E = y === y1;
    const s = N && W ? R.nw : N && E ? R.ne : S && W ? R.sw : S && E ? R.se : N ? R.n : S ? R.s : W ? R.w : E ? R.e : mixPick(fill);
    ops.push({ op: 'floor', x, y, s, set: false });
  }
  return ops;
}
function rugThumb(R, w) {          // the rug as a small 3 x 3 (its corners, sides and middle)
  const c = document.createElement('div'); c.className = 'rugthumb'; c.style.width = c.style.height = w + 'px';
  const grid = [[R.nw, R.n, R.ne], [R.w, (R.fill && R.fill[0] || [R.n])[0], R.e], [R.sw, R.s, R.se]];
  grid.forEach(row => row.forEach(s => c.appendChild(thumb(s, Math.floor(w / 3), Math.floor(w / 3)))));
  return c;
}
function cellRug(R) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = 'rug:' + R.name;
  if (brush.kind === 'rug' && brush.name === R.name) c.classList.add('sel');
  c.title = `${R.name} · drag a rectangle on the map${R.builtin ? ' · from the game\'s own map' : ' · right-click to rename or delete'}`;
  c.appendChild(rugThumb(R, 60)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = R.name; c.appendChild(l);
  c.onclick = () => setBrush({ kind: 'rug', name: R.name });
  c.oncontextmenu = e => { e.preventDefault(); rugMenu(R); };
  return c;
}
async function rugMenu(R) {
  if (R.builtin) return toast('This rug comes from the game\'s own map. Learn your own with "+ Learn a rug from the map".');
  const n = prompt(`Rename "${R.name}" (empty = delete it):`, R.name);
  if (n === null) return;
  if (!n.trim()) { if (!confirm(`Delete the rug "${R.name}"?`)) return; const r = await api('/api/rugs', { delete: R.name }); rugs = r.rugs || rugs; }
  else { const r = await api('/api/rugs', { rename: [R.name, n.trim()] }); rugs = r.rugs || rugs; if (brush.kind === 'rug' && brush.name === R.name) brush.name = n.trim(); }
  leftUI(); card();
}
function rugSection(w, sect, grid, match) {
  const list = rugs.filter(r => match(r.name, ''));
  const top = document.createElement('div'); top.className = 'areatop';
  top.innerHTML = `<span class="sect" style="padding:0">Rugs · drag a rectangle</span><button class="btn sec" title="Drag over a rug on the map, its border included: its corners, sides and middle become a rug brush">+ Learn a rug from the map</button>`;
  top.querySelector('button').onclick = () => { rugLearn = true; cv.style.cursor = 'crosshair'; toast('Drag over a whole rug on the map, its border included. Esc cancels.'); };
  w.appendChild(top);
  if (list.length) { const g = grid(); list.forEach(r => g.appendChild(cellRug(r))); }
}
async function finishRugLearn(x0, y0, x1, y1) {
  rugLearn = false; setTool(tool);
  const r = await api('/api/rugs', { learn: [x0, y0, x1, y1] });
  if (r.error) return toast(r.error, true);
  const name = prompt('Name for this rug:', 'Rug ' + (rugs.filter(x => !x.builtin).length + 1));
  if (!name || !name.trim()) return toast('Not saved.');
  r.name = name.trim();
  const s = await api('/api/rugs', { save: r });
  if (s.error) return toast(s.error, true);
  rugs = s.rugs; setBrush({ kind: 'rug', name: r.name }); if (mode === 'map') leftUI();
  toast(`Rug "${r.name}" saved: drag a rectangle on the map to lay it.`);
}
function rugCard(c) {
  const R = rugByName(brush.name) || { name: brush.name };
  c.appendChild(rugThumb(R, 42));
  const d = document.createElement('div'); d.innerHTML = '<div class="t"></div><div class="s"></div>';
  d.firstChild.textContent = 'Rug: ' + R.name;
  d.lastChild.textContent = `Drag a rectangle (at least 2 × 2): corners and sides at the edge, the middle ${R.fill && R.fill.length > 1 ? 'at random from ' + R.fill.map(f => f[0]).join(', ') : 'filled'}.`;
  c.appendChild(d);
}
function loadAreas() { return api('/api/areas').then(a => { if (Array.isArray(a)) { a.forEach(x => { if (x.dens === undefined) x.dens = 1; }); areas = a; } return areas; }); }
const areaByName = n => areas.find(a => a.name === n);
function scatterSprite(e) { if (e.k === 'o') return e.s; const r = pal && pal.templates.find(t => t[0] === e.t); return r ? r[2] : 0; }
function scatterName(e) { return e.k === 'o' ? 'Piece ' + e.s : (iname(e.t) || 'template ' + e.t); }
function areaThumb(a, w) {          // its floor with its two most common pieces on it
  const c = document.createElement('div'); c.className = 'athumb'; c.style.width = c.style.height = w + 'px';
  const f = thumb(a.floors && a.floors[0] ? a.floors[0][0] : 0, w, w); f.classList.add('af'); c.appendChild(f);
  (a.scatter || []).slice(0, 2).forEach((e, i) => { const s = thumb(scatterSprite(e), Math.round(w * .62), Math.round(w * .62)); s.classList.add('as', 'as' + i); c.appendChild(s); });
  return c;
}
function cellArea(a) {
  const c = document.createElement('div'); c.className = 'cell'; c.dataset.k = 'area:' + a.name;
  if (brushKey(brush) === c.dataset.k) c.classList.add('sel');
  c.title = `${a.name} · ${(a.floors || []).length} floors, ${(a.scatter || []).length} kinds of pieces · right-click to edit`;
  c.appendChild(areaThumb(a, 64)); const l = document.createElement('div'); l.className = 'lab'; l.textContent = a.name; c.appendChild(l);
  c.onclick = () => setBrush({ kind: 'area', name: a.name });
  c.oncontextmenu = e => { e.preventDefault(); openArea(a); };
  return c;
}
function areasTab(w, sect, grid, match) {
  const top = document.createElement('div'); top.className = 'areatop';
  top.innerHTML = `<label class="chk"><input type="checkbox"><span>Also lay the floor</span></label>
    <button class="btn sec" title="Drag over a part of the map: its floors and loose pieces (trees, plants, rocks…) become a new area brush">+ Learn from the map</button>`;
  const cb = top.querySelector('input'); cb.checked = areaFloor; cb.onchange = () => { setAreaFloor(cb.checked); card(); };
  top.querySelector('button').onclick = startAreaLearn;
  w.appendChild(top);
  w.insertAdjacentHTML('beforeend', '<div class="hint" style="padding:0 2px 6px">Paint with brush, rectangle or fill: each tile gets the area\'s floor (if ticked) and, on free tiles, now and then one of its trees, plants or rocks. Alt+paint removes pieces. Walls, items and NPCs are left alone. On the black void, tick "Also lay the floor" (pieces need ground to stand on).</div>');
  const list = areas.filter(a => match(a.name, ''));
  const mine = list.filter(a => !a.builtin), game = list.filter(a => a.builtin);
  if (game.length) { sect('From the game\'s own areas'); const g = grid(); game.forEach(a => g.appendChild(cellArea(a))); }
  if (mine.length) { sect('Your area brushes'); const g = grid(); mine.forEach(a => g.appendChild(cellArea(a))); }
  if (!list.length) w.insertAdjacentHTML('beforeend', '<div class="empty">' + (areas.length ? 'Nothing matches.' : 'Loading…') + '</div>');
}
// ---- zones (Zones tab): a zone is one name made of one or more boxes; the game lists it once.
// Saved to .dat/zones.dat; a running game reads it at once ("zonereload").
let Z = null, zoneSel = -1, zoneDirty = false, zoneDraw = false;
const ZFLAG = ['in', 'in the', 'on', 'at'];
function zonesFromInfo() {
  const m = new Map();
  for (const a of info.areas || []) {
    if (!m.has(a[4])) m.set(a[4], { name: a[4], flag: a[5] || 0, boxes: [], fc: [0, 0, 0, 0] });
    const z = m.get(a[4]); z.boxes.push([a[0], a[1], a[2], a[3]]); z.fc[(a[5] || 0) & 3]++;
  }
  // boxes of one name with different words ("in" / "in the"): the zone takes the one most of its boxes have
  return [...m.values()].map(z => { const f = z.fc.indexOf(Math.max(...z.fc)); delete z.fc; z.flag = f; return z; });
}
const zoneSize = z => z.boxes.reduce((t, b) => t + (b[2] - b[0] + 1) * (b[3] - b[1] + 1), 0);
const inBox = (b, x, y) => b[0] <= x && x <= b[2] && b[1] <= y && y <= b[3];
function zoneAt(x, y) {          // the smallest zone there
  let best = -1, bs = Infinity;
  Z.forEach((z, i) => { if (z.boxes.some(b => inBox(b, x, y))) { const s = zoneSize(z); if (s < bs) { bs = s; best = i; } } });
  return best;
}
function zoneGo(z) {
  if (!z.boxes.length) return;
  const b = z.boxes.reduce((p, c) => (c[2] - c[0] + 1) * (c[3] - c[1] + 1) > (p[2] - p[0] + 1) * (p[3] - p[1] + 1) ? c : p);
  centerOn((b[0] + b[2]) >> 1, (b[1] + b[3]) >> 1);
}
// unsaved zone edits live only in this page: keep a draft in the browser so a refresh or an editor restart can't lose them
const ZDRAFT = 'myv2.zonedraft';
function zoneDraftSave() { try { localStorage.setItem(ZDRAFT, JSON.stringify({ t: Date.now(), z: Z })); } catch (e) {} }
function zoneDraftDrop() { try { localStorage.removeItem(ZDRAFT); } catch (e) {} }
function zoneDraftGet() { try { const d = JSON.parse(localStorage.getItem(ZDRAFT) || 'null'); return d && Array.isArray(d.z) ? d : null; } catch (e) { return null; } }
function zoneChanged() { zoneDirty = true; zoneDraftSave(); leftUI(); redrawTop(); }
window.addEventListener('beforeunload', e => {
  let d = zoneDirty; try { d = d || tplDirty(); } catch (x) {}
  if (d) { e.preventDefault(); e.returnValue = ''; }
});
function zoneArm(on) {
  zoneDraw = on; if (on) cv.style.cursor = 'crosshair'; else setTool(tool);
  if (on) toast(`Drag on the map to add a box to ${Z[zoneSel].name} (a click adds one tile). Esc or "Done" stops.`);
}
function zoneBoxPath(b, c) {      // the outline of box b: left, top, right and bottom corner tiles
  const P = (x, y, dx, dy) => [wx(x, y) + 32 + dx, wy(x, y) + 56 + dy];
  c.beginPath(); c.moveTo(...P(b[0], b[1], -16, 0)); c.lineTo(...P(b[0], b[3], 0, -8)); c.lineTo(...P(b[2], b[3], 16, 0)); c.lineTo(...P(b[2], b[1], 0, 8)); c.closePath();
}
function zonesOverlay(c) {
  if (mode !== 'map' || tab !== 'zones' || !Z) return;
  c.lineWidth = 1.2 / zoom; c.strokeStyle = 'rgba(255,211,106,.38)';
  Z.forEach((z, i) => { if (i !== zoneSel) z.boxes.forEach(b => { zoneBoxPath(b, c); c.stroke(); }); });
  const z = Z[zoneSel];
  if (z) {
    c.fillStyle = 'rgba(111,176,255,.20)';
    z.boxes.forEach(b => { zoneBoxPath(b, c); c.fill(); });
    c.lineWidth = 2 / zoom; c.strokeStyle = '#6fb0ff';
    z.boxes.forEach(b => { zoneBoxPath(b, c); c.stroke(); });
  }
}
function zoneMouseUp(x0, y0, x1, y1) {
  if (zoneDraw && Z[zoneSel]) {
    Z[zoneSel].boxes.push([x0, y0, x1, y1]); zoneChanged();
    toast(`Box ${x0},${y0} – ${x1},${y1} added to ${Z[zoneSel].name}.`);
    return;
  }
  const i = zoneAt(x0, y0);
  zoneSel = i; leftUI(); redrawTop();
  if (i < 0) toast('No zone there.');
}
function zoneAltClick(x, y) {
  const z = Z[zoneSel];
  if (!z) return toast('Pick a zone first.', true);
  const k = z.boxes.findIndex(b => inBox(b, x, y));
  if (k < 0) return toast(`No box of ${z.name} there.`, true);
  z.boxes.splice(k, 1); zoneChanged(); toast('Box removed.' + (z.boxes.length ? '' : ' The zone has no boxes left: draw one or delete it.'));
}
function zonesTab(w, sect, match) {
  if (!zoneDirty || !Z) Z = zonesFromInfo();
  if (zoneSel >= Z.length) zoneSel = -1;
  const top = document.createElement('div'); top.className = 'areatop';
  top.innerHTML = `<button class="btn sec nz">+ New zone</button><span style="flex:1"></span>
    <button class="btn sec rv" ${zoneDirty ? '' : 'disabled'} title="Forget the changes since the last save">Undo changes</button>
    <button class="btn pri sv" ${zoneDirty ? '' : 'disabled'}>Save zones</button>`;
  top.querySelector('.nz').onclick = () => {
    let n = 'New zone', k = 2; while (Z.some(z => z.name.toLowerCase() === n.toLowerCase())) n = 'New zone ' + k++;
    Z.push({ name: n, flag: 1, boxes: [] }); zoneSel = Z.length - 1; zoneDirty = true; zoneDraftSave(); leftUI(); zoneArm(true);
  };
  top.querySelector('.rv').onclick = () => { if (!confirm('Forget your zone changes?')) return; zoneDirty = false; zoneDraftDrop(); Z = null; zoneSel = -1; if (zoneDraw) zoneArm(false); leftUI(); redrawTop(); };
  top.querySelector('.sv').onclick = async () => {
    const r = await api('/api/zones', { zones: Z });
    if (r.error) return toast(r.error, true);
    info.areas = r.areas; info.zonesrc = 'zones.dat'; zoneDirty = false; zoneDraftDrop(); if (zoneDraw) zoneArm(false);
    const n = Z[zoneSel] && Z[zoneSel].name; Z = zonesFromInfo(); zoneSel = Z.findIndex(z => z.name === n);
    leftUI(); redraw(); toast(r.msg);
  };
  w.appendChild(top);
  if (zoneDirty) w.insertAdjacentHTML('beforeend', '<div class="hint" style="padding:6px 8px;margin-bottom:8px;border:1px solid #ffd36a;border-radius:6px;color:#ffd36a">Unsaved zone changes: the game and the area clears don\'t see them until you click <b>Save zones</b>.</div>');
  const dr = !zoneDirty && zoneDraftGet();
  if (dr) {
    const b = document.createElement('div'); b.className = 'hint';
    b.style.cssText = 'padding:8px;margin-bottom:8px;border:1px solid #ffd36a;border-radius:6px;color:#ffd36a';
    b.innerHTML = `You have zone changes from ${new Date(dr.t).toLocaleString()} that were never saved (${dr.z.length} zones). <button class="btn pri rs">Restore them</button> <button class="btn sec ds">Throw away</button>`;
    b.querySelector('.rs').onclick = () => { Z = dr.z; zoneSel = -1; zoneDirty = true; leftUI(); redrawTop(); toast('Unsaved zone changes restored. Click Save zones to keep them.'); };
    b.querySelector('.ds').onclick = () => { if (!confirm('Throw away those unsaved zone changes?')) return; zoneDraftDrop(); leftUI(); };
    w.appendChild(b);
  }
  w.insertAdjacentHTML('beforeend', `<div class="hint" style="padding:0 2px 8px">A zone is a name made of one or more boxes: all its boxes are one place, named once (odd shapes are several boxes). Click the map to pick the zone there; with a zone picked, <b>Add box</b> and drag on the map. Alt+click removes the picked zone's box under the mouse.${info.zonesrc === 'area.c' ? ' Now read from the server\'s area.c; the first save makes .dat/zones.dat, which the game uses from then on.' : ''}</div>`);
  const z = Z[zoneSel];
  if (z) {
    const ed = document.createElement('div'); ed.className = 'newnpc'; ed.style.marginBottom = '10px';
    ed.innerHTML = `<div class="lb">Name</div><input type="text" maxlength="45" class="zn">
      <div class="lb">The game says</div><div class="seg zf">${ZFLAG.map((f, i) => `<button data-f="${i}" class="${i === z.flag ? 'on' : ''}">${f}</button>`).join('')}</div>
      <div class="hint zs"></div>
      <div style="display:flex;gap:6px;margin:6px 0"><button class="btn ${zoneDraw ? 'pri' : 'sec'} ab" style="flex:1">${zoneDraw ? 'Done adding boxes' : '+ Add box (drag on the map)'}</button><button class="btn sec danger dz">Delete zone</button></div>
      <div class="list zb"></div>`;
    const zn = ed.querySelector('.zn'); zn.value = z.name;
    const say = () => ed.querySelector('.zs').textContent = `"You are ${ZFLAG[z.flag]} ${z.name}" · ${z.boxes.length} box${z.boxes.length === 1 ? '' : 'es'}, ${zoneSize(z)} tiles`;
    say();
    zn.onchange = () => {
      const n = zn.value.replace(/\s+/g, ' ').trim();
      if (!n) { zn.value = z.name; return toast('A zone needs a name.', true); }
      const o = Z.findIndex(q => q !== z && q.name.toLowerCase() === n.toLowerCase());
      if (o >= 0) {
        if (!confirm(`There is already a zone called ${Z[o].name}. Join this zone's boxes into it?`)) { zn.value = z.name; return; }
        Z[o].boxes.push(...z.boxes); Z.splice(zoneSel, 1); zoneSel = Z.indexOf(Z[o > zoneSel ? o - 1 : o]); zoneChanged(); return;
      }
      z.name = n; zoneChanged();
    };
    ed.querySelectorAll('.zf button').forEach(b => b.onclick = () => { z.flag = +b.dataset.f; zoneChanged(); });
    ed.querySelector('.ab').onclick = () => { zoneArm(!zoneDraw); leftUI(); };
    ed.querySelector('.dz').onclick = () => { if (!confirm(`Delete the zone ${z.name} (${z.boxes.length} boxes)?`)) return; Z.splice(zoneSel, 1); zoneSel = -1; if (zoneDraw) zoneArm(false); zoneChanged(); };
    const bl = ed.querySelector('.zb');
    z.boxes.forEach((b, k) => {
      const r = document.createElement('div'); r.className = 'row';
      r.innerHTML = `<div style="flex:1;min-width:0"><div>${b[0]},${b[1]} – ${b[2]},${b[3]}</div><div class="n">${b[2] - b[0] + 1} × ${b[3] - b[1] + 1} tiles</div></div><button class="sm">Remove</button>`;
      r.onclick = () => centerOn((b[0] + b[2]) >> 1, (b[1] + b[3]) >> 1);
      r.querySelector('button').onclick = e => { e.stopPropagation(); z.boxes.splice(k, 1); zoneChanged(); };
      bl.appendChild(r);
    });
    w.appendChild(ed);
  }
  const list = Z.map((z, i) => [z, i]).filter(([z]) => match(z.name, ''));
  sect(`${list.length} zone${list.length === 1 ? '' : 's'} · in the order the game names them · click to pick and go there`);
  const box = document.createElement('div'); box.className = 'list'; w.appendChild(box);
  lazy(box, list, ([z, i]) => {
    const r = document.createElement('div'); r.className = 'row' + (i === zoneSel ? ' sel' : '');
    r.innerHTML = '<div style="flex:1;min-width:0"><div></div><div class="n"></div></div>';
    r.firstChild.firstChild.textContent = z.name;
    r.firstChild.lastChild.textContent = `${ZFLAG[z.flag]} · ${z.boxes.length} box${z.boxes.length === 1 ? '' : 'es'}`;
    r.onclick = () => { zoneSel = i; if (zoneDraw) zoneArm(false); leftUI(); zoneGo(z); redrawTop(); };
    return r;
  });
}
// ---- waypoints (Waypoints tab): a 3x3 circle players click to travel between the ones they have found.
// Saved to .dat/waypoints.dat; the game makes the nine circle pieces itself ("wpreload"), so nothing is placed by hand:
// build the floor and pillars around the spot with the other tabs. The picture of the travel window is taken from the map.
let WP = null, wpSel = -1, wpDirty = false, wpPlace = 0, wpLoading = false;     // wpPlace: 1 = the next map click places a new one, 2 = moves the picked one
async function wpLoad() {
  if (wpLoading) return; wpLoading = true;
  try { const r = await api('/api/waypoints'); WP = r.list || []; wpDirty = false; if (wpSel >= WP.length) wpSel = -1; } finally { wpLoading = false; }
  leftUI(); redrawTop();
}
function wpArm(v) { wpPlace = v; if (v) cv.style.cursor = 'crosshair'; else setTool(tool); }
function wpChanged() { wpDirty = true; leftUI(); redrawTop(); }
function wpFree(x, y, me) { return !WP.some(w => w !== me && Math.abs(w.x - x) <= 2 && Math.abs(w.y - y) <= 2); }
function wpClick(x, y) {
  if (wpPlace) {
    if (x < 2 || y < 2 || x > 1021 || y > 1021) return toast('Too close to the edge of the map.', true);
    const me = wpPlace === 2 ? WP[wpSel] : null;
    if (!wpFree(x, y, me)) return toast('Too close to another waypoint.', true);
    if (me) { me.x = x; me.y = y; toast(`${me.name} moved to ${x},${y}. Save to move the circle in the game.`); }
    else {
      let n = 'New waypoint', k = 2; while (WP.some(w => w.name.toLowerCase() === n.toLowerCase())) n = 'New waypoint ' + k++;
      WP.push({ nr: 0, x, y, look: 0, pic: 0, name: n, line: '' }); wpSel = WP.length - 1;
      toast('Waypoint placed: give it a name and a line, then Save waypoints.');
    }
    wpArm(0); wpChanged(); return;
  }
  wpSel = WP.findIndex(w => Math.abs(w.x - x) <= 1 && Math.abs(w.y - y) <= 1);
  leftUI(); redrawTop();
}
function waypointsOverlay(c) {
  if (mode !== 'map' || tab !== 'waypoints' || !WP) return;
  WP.forEach((w, i) => {
    zoneBoxPath([w.x - 1, w.y - 1, w.x + 1, w.y + 1], c);
    c.fillStyle = i === wpSel ? 'rgba(111,176,255,.30)' : 'rgba(111,176,255,.12)'; c.fill();
    c.lineWidth = (i === wpSel ? 2 : 1.2) / zoom; c.strokeStyle = i === wpSel ? '#6fb0ff' : 'rgba(111,176,255,.7)'; c.stroke();
  });
  if (wpPlace && hover) { zoneBoxPath([hover.x - 1, hover.y - 1, hover.x + 1, hover.y + 1], c); c.setLineDash([6 / zoom, 4 / zoom]); c.lineWidth = 2 / zoom; c.strokeStyle = '#ffd36a'; c.stroke(); c.setLineDash([]); }
}
// your own picture (a screenshot): any image, cut to 2:1 around its middle and saved at 64 x 32
async function wpOwnPic(w, blob) {
  if (!w.nr || wpDirty) return toast('Save the waypoints first.', true);
  let im;
  try { im = await createImageBitmap(blob); } catch (e) { return toast('That is not a picture.', true); }
  let sw = im.width, sh = im.height;
  if (sw > sh * 2) sw = sh * 2; else sh = sw / 2;
  const c = document.createElement('canvas'); c.width = 64; c.height = 32;
  const g = c.getContext('2d'); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
  g.fillStyle = '#000'; g.fillRect(0, 0, 64, 32);
  // big screenshots: halve in steps, so the small picture stays clean
  let src = im, w0 = sw, h0 = sh, x0 = (im.width - sw) / 2, y0 = (im.height - sh) / 2;
  while (w0 > 256) {
    const t = document.createElement('canvas'); t.width = Math.round(w0 / 2); t.height = Math.round(h0 / 2);
    const tg = t.getContext('2d'); tg.imageSmoothingQuality = 'high'; tg.drawImage(src, x0, y0, w0, h0, 0, 0, t.width, t.height);
    src = t; w0 = t.width; h0 = t.height; x0 = 0; y0 = 0;
  }
  g.drawImage(src, x0, y0, w0, h0, 0, 0, 64, 32);
  const r = await api('/api/wppic', { nr: w.nr, png: c.toDataURL('image/png') });
  if (r.error) return toast(r.error, true);
  w.haspic = true; sprites.delete(r.sprite); toast(r.msg); leftUI();
}
document.addEventListener('paste', e => {      // Ctrl+V on the Waypoints tab: a screenshot from the clipboard becomes the picked waypoint's picture
  if (mode !== 'map' || tab !== 'waypoints' || !WP || !WP[wpSel]) return;
  if (e.target && /^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
  const it = [...(e.clipboardData ? e.clipboardData.items : [])].find(i => i.type.startsWith('image/'));
  if (!it) return;
  e.preventDefault(); wpOwnPic(WP[wpSel], it.getAsFile());
});
async function wpShot(w) {        // the travel window's picture: 128 x 64 map pixels around the circle, at half size
  if (!w.nr || wpDirty) return toast('Save the waypoints first.', true);
  const s = tileToScreen(w.x, w.y), zw = 128 * zoom, zh = 64 * zoom, sx = s.sx - zw / 2, sy = s.sy - zh / 2 - 10 * zoom;
  if (sx < 0 || sy < 0 || sx + zw > W || sy + zh > H || zoom < 1) { if (zoom < 1) { zoom = 1; } centerOn(w.x, w.y); return toast('The map now shows the waypoint: check the picture area is what you want (grid and flags off), then click again.'); }
  if (needDraw || baseDirty) return toast('The map is still drawing: click again in a moment.');
  const c = document.createElement('canvas'); c.width = 64; c.height = 32;
  const g = c.getContext('2d'); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
  g.drawImage(base, sx, sy, zw, zh, 0, 0, 64, 32);
  const r = await api('/api/wppic', { nr: w.nr, png: c.toDataURL('image/png') });
  if (r.error) return toast(r.error, true);
  w.haspic = true; sprites.delete(r.sprite); toast(r.msg); leftUI();
}
function waypointsTab(w, sect, match) {
  if (!WP) { wpLoad(); w.insertAdjacentHTML('beforeend', '<div class="empty">Loading…</div>'); return; }
  const top = document.createElement('div'); top.style.cssText = 'display:flex;gap:6px;margin-bottom:8px';
  top.innerHTML = `<button class="btn ${wpPlace === 1 ? 'pri' : 'sec'} nw">${wpPlace === 1 ? 'Click the map…' : '+ New waypoint'}</button><span style="flex:1"></span>
    <button class="btn sec rv" ${wpDirty ? '' : 'disabled'} title="Forget the changes since the last save">Undo changes</button>
    <button class="btn pri sv" ${wpDirty ? '' : 'disabled'}>Save waypoints</button>`;
  top.querySelector('.nw').onclick = () => { wpArm(wpPlace === 1 ? 0 : 1); leftUI(); if (wpPlace) toast('Click the tile that will be the middle of the circle (3 x 3 tiles). Esc cancels.'); };
  top.querySelector('.rv').onclick = () => { if (!confirm('Forget your waypoint changes?')) return; WP = null; wpSel = -1; wpArm(0); leftUI(); redrawTop(); };
  top.querySelector('.sv').onclick = async () => {
    const name = WP[wpSel] && WP[wpSel].name;
    const r = await api('/api/waypoints', { list: WP });
    if (r.error) return toast(r.error, true);
    WP = r.list; wpDirty = false; wpSel = WP.findIndex(q => q.name === name); wpArm(0);
    toast(r.msg); leftUI(); redraw();
  };
  w.appendChild(top);
  if (wpDirty) w.insertAdjacentHTML('beforeend', '<div class="hint" style="padding:6px 8px;margin-bottom:8px;border:1px solid #ffd36a;border-radius:6px;color:#ffd36a">Unsaved waypoint changes: the game doesn\'t see them until you click <b>Save waypoints</b>.</div>');
  w.insertAdjacentHTML('beforeend', `<div class="hint" style="padding:0 2px 8px">A waypoint is a 3 × 3 circle on the ground. A player who clicks it has found it and can travel, for free, between the waypoints they found. <b>The game lays the circle itself</b> on whatever floor is there when you save (and takes it away when you delete or move the waypoint): build the floor and pillars around it with the other tabs. The nine tiles must be free of other objects. The list order is the order of the travel window.</div>`);
  const p = WP[wpSel];
  if (p) {
    const ed = document.createElement('div'); ed.className = 'newnpc'; ed.style.marginBottom = '10px';
    ed.innerHTML = `<div class="lb">Name ("Town, Place")</div><input type="text" maxlength="31" class="wn">
      <div class="lb">Line under it</div><input type="text" maxlength="34" class="wl" placeholder='"Between ivory and violet."'>
      <div class="lb">Look</div><div class="seg wk"><button data-k="0" class="${p.look ? '' : 'on'}">Rune circle</button><button data-k="1" class="${p.look ? 'on' : ''}">Pentagram</button></div>
      <div class="hint ws"></div>
      <div style="display:flex;gap:6px;margin:6px 0;flex-wrap:wrap"><button class="btn ${wpPlace === 2 ? 'pri' : 'sec'} mv">${wpPlace === 2 ? 'Click the map…' : 'Move'}</button><button class="btn sec up" title="Earlier in the travel window">▲</button><button class="btn sec dn" title="Later in the travel window">▼</button><span style="flex:1"></span><button class="btn sec danger dl">Delete</button></div>
      <div class="lb">Picture in the travel window</div>
      <div style="display:flex;gap:10px;align-items:center;margin-bottom:4px"><span class="wp" style="width:128px;height:64px;border:1px solid var(--line);background:#111;display:inline-block;flex:none"></span><div style="flex:1;display:flex;flex-direction:column;gap:6px"><button class="btn pri op">Use my own picture…</button><button class="btn sec sh">Take it from the editor's map</button></div></div>
      <input type="file" accept="image/*" class="of" style="display:none">
      <div class="hint"><b>Your own screenshot:</b> pick an image file, or copy a screenshot (in Windows: Win+Shift+S) and press <b>Ctrl+V</b> here with this waypoint picked. Any size works: it is cut to twice as wide as high around its middle and shrunk to 64 × 32, so snip an area about that shape (e.g. 256 × 128) with the place in the middle. Saved as sprite ${p.nr ? 18400 + p.nr : '18400 + its number'}; players get it with the next client update, until then they see a stock picture.</div>`;
    const wn = ed.querySelector('.wn'), wl = ed.querySelector('.wl'); wn.value = p.name; wl.value = p.line;
    ed.querySelector('.ws').textContent = `Middle at ${p.x},${p.y}${p.nr ? ' · number ' + p.nr : ' · not saved yet'}`;
    if (p.haspic && p.nr) { const im = new Image(); im.src = '/sprite/' + (18400 + p.nr) + '?' + Date.now(); im.style.cssText = 'width:128px;height:64px;image-rendering:pixelated'; ed.querySelector('.wp').appendChild(im); }
    wn.onchange = () => { const n = wn.value.replace(/\s+/g, ' ').trim(); if (!n) { wn.value = p.name; return toast('A waypoint needs a name.', true); } p.name = n; wpChanged(); };
    wl.onchange = () => { p.line = wl.value.replace(/\s+/g, ' ').trim(); wpChanged(); };
    ed.querySelectorAll('.wk button').forEach(b => b.onclick = () => { p.look = +b.dataset.k; wpChanged(); });
    ed.querySelector('.mv').onclick = () => { wpArm(wpPlace === 2 ? 0 : 2); leftUI(); if (wpPlace) toast('Click the new middle tile. Esc cancels.'); };
    ed.querySelector('.up').onclick = () => { if (wpSel > 0) { WP.splice(wpSel - 1, 0, WP.splice(wpSel, 1)[0]); wpSel--; wpChanged(); } };
    ed.querySelector('.dn').onclick = () => { if (wpSel < WP.length - 1) { WP.splice(wpSel + 1, 0, WP.splice(wpSel, 1)[0]); wpSel++; wpChanged(); } };
    ed.querySelector('.dl').onclick = () => { if (!confirm(`Delete the waypoint ${p.name}? Players who found it lose it; a new one in the same place must be found again.`)) return; WP.splice(wpSel, 1); wpSel = -1; wpArm(0); wpChanged(); };
    ed.querySelector('.sh').onclick = () => wpShot(p);
    const of = ed.querySelector('.of');
    ed.querySelector('.op').onclick = () => of.click();
    of.onchange = () => { if (of.files[0]) wpOwnPic(p, of.files[0]); };
    w.appendChild(ed);
  }
  const list = WP.map((z, i) => [z, i]).filter(([z]) => match(z.name, ''));
  sect(`${list.length} waypoint${list.length === 1 ? '' : 's'} · in the order of the travel window · click to pick and go there`);
  const box = document.createElement('div'); box.className = 'list'; w.appendChild(box);
  lazy(box, list, ([z, i]) => {
    const r = document.createElement('div'); r.className = 'row' + (i === wpSel ? ' sel' : '');
    r.innerHTML = '<div style="flex:1;min-width:0"><div></div><div class="n"></div></div>';
    r.firstChild.firstChild.textContent = z.name;
    r.firstChild.lastChild.textContent = `${z.line || 'no line'} · ${z.x},${z.y}${z.nr ? '' : ' · new'}${z.nr && !z.haspic ? ' · no picture' : ''}`;
    r.onclick = () => { wpSel = i; wpArm(0); leftUI(); centerOn(z.x, z.y); };
    return r;
  });
}
function startAreaLearn() {
  areaLearn = true; cv.style.cursor = 'crosshair';
  toast('Drag over the part of the map to learn from (trees, plants and floors inside it). Esc cancels.');
}
async function finishAreaLearn(x0, y0, x1, y1) {
  areaLearn = false; setTool(tool);
  if ((x1 - x0 + 1) * (y1 - y0 + 1) < 25) return toast('Drag over a bigger part (at least 5×5).', true);
  const a = await api('/api/areas', { learn: [x0, y0, x1, y1] });
  if (a.error) return toast(a.error, true);
  if (!a.scatter.length && !a.floors.length) return toast('Nothing to learn there.', true);
  a.isNew = true; openArea(a);
}
function openArea(a) {
  if (tplDirty() && !confirm('You have changes here you did not apply. Leave them?')) return;
  TP = { kind: 'area', t: a.name, A: JSON.parse(JSON.stringify(a)), orig: {}, cur: {}, tab: 'area' };
  if (TP.A.dens === undefined) TP.A.dens = 1;
  TP.Aorig = a.isNew ? '' : JSON.stringify(TP.A);
  $('#tpl').classList.add('on'); $('#tpl').classList.remove('picking'); tplRender();
}
function areaDirty() { return TP && TP.kind === 'area' && JSON.stringify(TP.A) !== TP.Aorig; }
function areaRender(el) {
  const A = TP.A, again = () => { const st = el.querySelector('.mbody').scrollTop; areaRender(el); el.querySelector('.mbody').scrollTop = st; };
  el.querySelector('.ttl').innerHTML = ''; el.querySelector('.ttl').append(areaThumb(A, 34));
  el.querySelector('.ttl').insertAdjacentHTML('beforeend', '<span style="vertical-align:middle;margin-left:8px"></span><small></small>');
  el.querySelector('.ttl span').textContent = 'Area brush: ' + (A.name || 'new');
  el.querySelector('.ttl small').textContent = A.from ? `learned from ${A.from[0]},${A.from[1]} – ${A.from[2]},${A.from[3]}` : '';
  el.querySelector('.mtabs').innerHTML = '<button class="on">Area brush</button>';
  const body = el.querySelector('.mbody'); body.innerHTML = '';
  const g = document.createElement('div'); g.className = 'grid2'; body.append(g);
  const nm = document.createElement('input'); nm.type = 'text'; nm.maxLength = 40; nm.value = A.name || ''; nm.oninput = () => { A.name = nm.value; };
  g.append(Object.assign(document.createElement('div'), { className: 'lb', textContent: 'Name' }), nm,
    Object.assign(document.createElement('div'), { className: 'lb', textContent: 'Spacing' }),
    chk('Keep pieces that block walking apart (never two side by side)', () => !!A.apart, on => { A.apart = on; }));
  if (A.from) {
    const gt = document.createElement('button'); gt.className = 'sm'; gt.textContent = 'Go to where it was learned';
    gt.onclick = () => { centerOn(Math.round((A.from[0] + A.from[2]) / 2), Math.round((A.from[1] + A.from[3]) / 2)); };
    g.append(document.createElement('div'), gt);
  }
  // overall density
  if (A.dens === undefined) A.dens = 1;
  const dn = document.createElement('div'); dn.className = 'arow dens';
  const dr = document.createElement('input'); dr.type = 'range'; dr.min = 0; dr.max = 300; dr.step = 5; dr.value = Math.round(A.dens * 100);
  const dl = Object.assign(document.createElement('span'), { className: 'pct' });
  const showD = () => { dl.textContent = Math.round(A.dens * 100) + '%'; };
  dr.oninput = () => { A.dens = +dr.value / 100; showD(); }; showD();
  dn.append(Object.assign(document.createElement('span'), { className: 'an', textContent: 'Overall amount of pieces' }), dr, dl,
    Object.assign(document.createElement('span'), { className: 'hint', textContent: '100% = as in the real area' }));
  body.insertAdjacentHTML('beforeend', '<h4>Amount</h4>'); body.append(dn);
  // a row: on/off, picture, name, slider + number, %, remove
  const row = (list, i, spr, name, tag, get, set, max, step, unit, pctOf) => {
    const it = list[i], r = document.createElement('div'); r.className = 'arow' + (isOff(it) ? ' off' : '');
    const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !isOff(it); cb.title = 'On / off (off: never painted, kept in the list)';
    cb.onchange = () => { setOff(it, !cb.checked); again(); };
    const sl = document.createElement('input'); sl.type = 'range'; sl.min = 0; sl.max = max; sl.step = step; sl.value = Math.min(max, get());
    const nb = document.createElement('input'); nb.type = 'number'; nb.min = 0; nb.step = step; nb.value = +get().toFixed(2);
    const pc = Object.assign(document.createElement('span'), { className: 'pct' });
    const showP = () => { pc.textContent = pctOf ? pctOf() : ''; };
    sl.oninput = () => { set(+sl.value); nb.value = +(+sl.value).toFixed(2); showP(); };
    sl.onchange = () => again();
    nb.onchange = () => { set(Math.max(0, +nb.value || 0)); again(); };
    const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.title = 'Take it out of the list'; x.onclick = () => { list.splice(i, 1); again(); };
    r.append(cb, thumb(spr, 34), Object.assign(document.createElement('span'), { className: 'an', textContent: name }),
      Object.assign(document.createElement('span'), { className: 'hint tag', textContent: tag }), sl, nb, unit, pc, x);
    showP(); return r;
  };
  const isOff = it => Array.isArray(it) ? !!it[2] : !!it.off;
  const setOff = (it, on) => { if (Array.isArray(it)) { if (on) it[2] = 1; else it.length = 2; } else if (on) it.off = 1; else delete it.off; };
  // floors
  const ftot = () => (A.floors || []).filter(f => !f[2]).reduce((s2, f) => s2 + (+f[1] || 0), 0) || 1;
  body.insertAdjacentHTML('beforeend', '<h4>Floors <span class="hint" style="font-weight:400">· painted at random by weight (when "Also lay the floor" is ticked)</span></h4>');
  const fl = document.createElement('div'); fl.className = 'arows'; body.append(fl);
  (A.floors || []).forEach((f, i) => fl.append(row(A.floors, i, f[0], 'Floor ' + f[0], '', () => +f[1] || 0, v => { f[1] = v; }, 100, 0.5, 'weight',
    () => f[2] ? 'off' : Math.round((+f[1] || 0) / ftot() * 100) + '%')));
  const af = document.createElement('button'); af.className = 'btn sec'; af.textContent = '+ Add the floor brush';
  af.title = 'Pick a floor in the Floors tab first'; af.onclick = () => {
    const ss = brush.kind === 'floor' ? [brush.s] : brush.kind === 'mix' ? brush.items.map(i => i.s) : [];
    if (!ss.length) return toast('Pick a floor (or floor mix) as the brush first, then press this.', true);
    A.floors = A.floors || []; for (const s2 of ss) if (!A.floors.some(f => f[0] === s2)) A.floors.push([s2, 10]); again();
  };
  body.append(af);
  // pieces
  const dens = () => (A.scatter || []).filter(e => !e.off).reduce((s2, e) => s2 + (+e.p || 0), 0) * A.dens;
  body.insertAdjacentHTML('beforeend', `<h4>Pieces <span class="hint" style="font-weight:400">· how many per 100 free tiles · together about ${(dens() * 100).toFixed(1)}</span></h4>`);
  const sl = document.createElement('div'); sl.className = 'arows'; body.append(sl);
  (A.scatter || []).forEach((e, i) => sl.append(row(A.scatter, i, scatterSprite(e), scatterName(e),
    e.k === 'o' ? ((e.b & 1) ? 'blocks walking' : 'walk through') : 'item',
    () => (+e.p || 0) * 100, v => { e.p = v / 100; }, 5, 0.05, 'per 100', () => e.off ? 'off' : '')));
  const ap = document.createElement('button'); ap.className = 'btn sec'; ap.textContent = '+ Add the current brush';
  ap.title = 'Pick a tree, plant, rock or item in the Objects / Items tabs (or with the eye dropper) first';
  ap.onclick = () => {
    A.scatter = A.scatter || [];
    if (brush.kind === 'place') A.scatter.push(brush.t[6] ? { k: 't', t: brush.t[0], p: 0.01 } : { k: 'o', s: brush.t[2], b: brush.t[5] & 3, p: 0.01 });
    else if (brush.kind === 'object') A.scatter.push({ k: 'o', s: brush.s, b: brush.block || 0, p: 0.01 });
    else return toast('Pick a piece (Objects, Items, or the eye dropper) as the brush first, then press this.', true);
    again();
  };
  body.append(ap);
  const ft = el.querySelector('.mft');
  const own = !!(A.builtin || A.hasdefault);       // one of the editor's own (or your version of one)
  ft.innerHTML = `${!A.isNew && !A.builtin && !A.hasdefault ? '<button class="btn ghost" id="adel">Delete</button>' : ''}
    <button class="btn ghost" id="areset" title="${own ? 'Back to the editor\'s own settings for this area' : A.from ? 'Learn it again from the part of the map it came from' : ''}">Reset to defaults</button>
    <span class="hint">${own ? 'One of the editor\'s own: Save keeps your version under its name.' : ''}</span>
    <span class="sp"></span><button class="btn ghost" id="tcancel">Close</button>
    ${A.isNew ? '' : '<button class="btn sec" id="anew" title="Keep these settings as another area type; this one stays as it is">Save as new area type…</button>'}
    <button class="btn pri" id="tapply">${A.isNew ? 'Save as a new area type' : 'Save'}</button>`;
  $('#areset').disabled = !own && !A.from;
  $('#tcancel').onclick = closeTemplate;
  if ($('#adel')) $('#adel').onclick = async () => {
    if (!confirm(`Delete the area type "${A.name}"?`)) return;
    const r = await api('/api/areas', { delete: TP.t }); if (r.error) return toast(r.error, true);
    areas = r.areas; TP.Aorig = JSON.stringify(TP.A); closeTemplate(); if (mode === 'map') leftUI(); toast('Deleted.');
  };
  $('#areset').onclick = async () => {
    if (own) {
      const defs = await api('/api/areas?defaults=1'), d = Array.isArray(defs) && defs.find(x => x.name === TP.t);
      if (!d) return toast('The editor has no default for "' + TP.t + '".', true);
      if (!confirm(`Reset "${TP.t}" to the editor's own settings?` + (A.hasdefault ? ' Your saved version is removed.' : ' Your changes here are dropped.'))) return;
      if (A.hasdefault) { const r = await api('/api/areas', { delete: TP.t }); if (r.error) return toast(r.error, true); }
      areas = await loadAreas();
      TP.A = JSON.parse(JSON.stringify(Object.assign({ dens: 1 }, d, { builtin: 1 }))); TP.Aorig = JSON.stringify(TP.A);
      if (mode === 'map') leftUI(); card(); areaRender(el); toast('Reset to the editor\'s own settings.');
    } else {
      if (!confirm(`Learn "${A.name}" again from ${A.from[0]},${A.from[1]} – ${A.from[2]},${A.from[3]}? Your changes to its floors, pieces and amount are dropped (click Save to keep the result).`)) return;
      const n = await api('/api/areas', { learn: A.from });
      if (n.error) return toast(n.error, true);
      TP.A = Object.assign(n, { name: A.name, builtin: 0, dens: 1 }); areaRender(el); toast('Learned again. Click Save to keep it.');
    }
  };
  if ($('#anew')) $('#anew').onclick = async () => {
    let name = prompt('Name for the new area type:', (A.name || 'Area') + ' 2');
    if (!name || !(name = name.trim())) return;
    if (areas.some(a => a.name === name)) return toast(`There is already one called "${name}". Pick another name.`, true);
    const copy = JSON.parse(JSON.stringify(A)); copy.name = name; delete copy.builtin; delete copy.hasdefault; delete copy.isNew;
    const r = await api('/api/areas', { save: copy }); if (r.error) return toast(r.error, true);
    areas = await loadAreas();
    const was = areaByName(TP.t);           // the one you started from stays as it was saved
    TP.A = JSON.parse(JSON.stringify(areaByName(name) || copy)); TP.t = name; TP.Aorig = JSON.stringify(TP.A);
    setBrush({ kind: 'area', name }); if (mode === 'map') leftUI(); areaRender(el);
    toast(`Saved as a new area type: ${name}` + (was ? ` ("${was.name}" is unchanged)` : ''));
  };
  $('#tapply').onclick = async () => {
    if (!(A.name || '').trim()) return toast('Give it a name.', true);
    if (A.name !== TP.t && areas.some(a => a.name === A.name) && !confirm(`There is already one called "${A.name}". Replace it?`)) return;
    const r = await api('/api/areas', { save: A }); if (r.error) return toast(r.error, true);
    if (TP.t && TP.t !== A.name && !A.isNew && !A.builtin && !A.hasdefault) await api('/api/areas', { delete: TP.t });
    areas = (await loadAreas()); delete A.isNew; TP.t = A.name; TP.A = JSON.parse(JSON.stringify(areaByName(A.name) || A)); TP.Aorig = JSON.stringify(TP.A);
    toast('Area type saved: ' + A.name); setBrush({ kind: 'area', name: A.name }); if (mode === 'map') leftUI(); areaRender(el);
  };
}

// ---- the NPC on the selected tile: facing, move, remove
let npcPick = null;    // {x, y}: the next click on the map moves this NPC there
function npcEditor(el, r, x, y, ro) {
  const c = r.char || r.pending, live = !!r.char;
  const box = document.createElement('div'); box.className = 'ied';
  let note = '';
  if (c.home) note = `Spawns at ${c.home[0]}, ${c.home[1]}` + (c.made ? ' · placed with the editor' : '') + (live ? '' : ' · appears when the server runs');
  else if (live) note = c.respawns ? `Its template spawns at another spot: this one was made by a spawner or quest. Moving or removing it changes only this one.` : 'Does not respawn (made by a spawner, a quest or a god).';
  if (c.count > 1) note += ` · ${c.count} of this template are in the world`;
  box.innerHTML = `<div class="lb">NPC</div><div class="note"></div><div class="fr"></div>
    <div class="dest"><button class="sm mv" title="Then click the free tile it should go to">Move (pick on map)</button><button class="sm rm">Remove</button><button class="sm ed" title="Name, look, stats, equipment, what it says, patrol route…">Edit NPC…</button></div>`;
  box.querySelector('.note').textContent = note;
  box.querySelector('.fr').appendChild(faceRow(c.dir || 0, d => edit([{ op: 'npcdir', x, y, dir: d }], `${c.name} faces ${FACEN[d]}`, true), ro || (!live && !c.home)));
  const mv = box.querySelector('.mv'), rm = box.querySelector('.rm');
  box.querySelector('.ed').onclick = () => openTemplate('npc', c.temp);
  mv.disabled = rm.disabled = ro;
  mv.onclick = () => { npcPick = { x, y, name: c.name }; mv.classList.add('on'); cv.style.cursor = 'cell'; toast(`Click the free tile ${c.name} should move to. (Esc cancels)`); };
  rm.onclick = () => {
    const perm = c.home ? (c.made ? 'It was placed with the editor; it is taken out completely.' : 'It will not respawn any more (its template stops respawning).') : 'Only this one goes.';
    if (!confirm(`Remove ${c.name} from ${x}, ${y}? ${perm} (Ctrl+Z undoes it before you save.)`)) return;
    edit([{ op: 'npcremove', x, y }], 'removed ' + c.name, true);
  };
  el.appendChild(box);
}
function moveNpc(t) {
  const p = npcPick; npcPick = null; setTool(tool);
  edit([{ op: 'npcmove', x: p.x, y: p.y, tx: t.x, ty: t.y }], `moved ${p.name} to ${t.x},${t.y}`, false).then(() => selectTile(t.x, t.y));
}

// ---- the item on the selected tile: name, description, where a portal leads, data values
let destPick = null;   // {x, y}: the next click on the map sets where this portal leads
function itemEditor(el, r, x, y, ro) {
  const it = r.item, lad = it.driver === 16, tele = it.driver === 6 || lad;   // 6: a portal (leads to x, y); 16: a ladder / hole (leads by an offset from its own spot)
  const box = document.createElement('div'); box.className = 'ied';
  box.innerHTML = `<div class="lb">Item name</div><input type="text" maxlength="39" class="nm2">
    <div class="lb">Description (what players read when they look at it)</div><textarea maxlength="199" class="ds2"></textarea>
    ${tele ? `<div class="lb">Leads to</div><div class="dest">x <input type="number" class="dx"> y <input type="number" class="dy">
      <button class="sm pk" title="Then click the spot on the map">Pick on map</button><button class="sm gt">Go there</button></div>
      ${it.data[2] ? '<div class="warn">This is a labyrinth portal (data 2 = ' + it.data[2] + '): it takes players to their next lab part, not to x, y. <button class="sm np">Make it a normal portal</button></div>' : ''}` : ''}
    ${it.driver === 2 || it.driver === 20 ? `<div class="lb">Door · lock</div><div class="dlock"></div>` : ''}
    ${it.driver === 19 ? `<div class="lb">Lever · what it works</div><div class="dest">x <input type="number" class="lx"> y <input type="number" class="ly">
      <button class="sm lpk" title="Then click the door, gate or other thing on the map">Pick on map</button><button class="sm lgt">Go there</button></div><div class="hint lh"></div>` : ''}
    ${it.driver === 42 ? `<div class="lb">Chest · what it gives (one of these at random, each time it is opened)</div><div class="cgive"></div>` : ''}
    ${it.driver === 57 ? `<div class="lb">Exploration point · experience</div><div class="dest"><input type="number" class="xp" min="0" style="width:110px"> exp</div><div class="hint xph" style="line-height:1.5"></div>` : ''}
    <details><summary class="lb" style="cursor:pointer">Data values (advanced, driver ${it.driver})</summary><div class="dgrid">${it.data.map((v, i) => `<input type="number" data-i="${i}" value="${v}" title="data[${i}]">`).join('')}</div></details>
    <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><button class="btn pri" style="padding:5px 12px">Save item</button><button class="sm et" title="Change what every ${esc(it.name)} is made from: look, stats, flags…">Edit its template…</button><button class="sm qr" title="What happens when a player uses it, by quest step (a portal that leads elsewhere, a door that only opens after a quest…)">Quest rules…</button></div>`;
  el.appendChild(box);
  const nm = box.querySelector('.nm2'), ds = box.querySelector('.ds2');
  nm.value = it.name; ds.value = it.desc || '';
  if (tele) { box.querySelector('.dx').value = lad ? x + it.data[0] : it.data[0]; box.querySelector('.dy').value = lad ? y + it.data[1] : it.data[1]; }
  box.querySelectorAll('.dgrid input').forEach(i => { if (tele && (i.dataset.i === '0' || i.dataset.i === '1')) i.disabled = true; });
  if (it.driver === 57) {     // an exploration point ("pole"): use_driver.c explorer_point(), data[4] = its experience
    const xp = box.querySelector('.xp'), xh = box.querySelector('.xph'), d4 = box.querySelector('.dgrid input[data-i="4"]');
    const show = () => { const n = Math.max(0, +xp.value || 0), f = v => Math.round(v).toLocaleString();
      xh.textContent = `Gives ${f(n / 2)} to ${f(n * 1.5)} exp (about ${f(n)}), once per character, and +10 luck. Never more than 10% of the player's total experience (plus up to 10% more), so the whole amount needs about ${f(n * 10)} total exp; looking at it, players under ${f(n * 5)} are told it's too early (under ${f(n * 7)}: a bit early).`; };
    xp.value = it.data[4]; show();
    { let nr = -1; for (let k = 0; k < 4; k++) for (let j = 0; j < 32; j++) if ((it.data[k] >>> j) & 1) nr = k * 32 + j;
      if (nr < 0 && it.data[5] >= 128) nr = it.data[5];      // MyV2: points 128-1023 keep their number in data 5
      xh.insertAdjacentText('beforeend', nr >= 0 ? ` Point number ${nr} of 1024 (each point has its own; a new one placed from the builder gets a free number).` : ' No point number yet: it gives nothing.'); }
    xp.oninput = () => { d4.value = Math.max(0, +xp.value || 0); show(); };
    d4.addEventListener('input', () => { xp.value = d4.value; show(); });
  }
  if (it.driver === 19) {     // a lever (use_driver.c use_lever): data 0 = the map spot (x + y*1024) of the item it works
    const D0 = box.querySelector('.dgrid input[data-i="0"]'), lx = box.querySelector('.lx'), ly = box.querySelector('.ly'), lh = box.querySelector('.lh');
    const m = it.data[0]; lx.value = m ? m % 1024 : ''; ly.value = m ? Math.floor(m / 1024) : '';
    const sync = () => { D0.value = (+lx.value || 0) + (+ly.value || 0) * 1024; };
    lx.oninput = ly.oninput = sync; D0.disabled = true;
    lh.textContent = m ? 'Using the lever works the item on that spot (opens a door or gate, switches it…), as if it was used.' : 'Not set yet: pick the door, gate or other thing it works.';
    if (m) api(`/api/tile?x=${m % 1024}&y=${Math.floor(m / 1024)}`).then(t => { if (t && t.item) lh.textContent = `Works: ${t.item.name} at ${m % 1024}, ${Math.floor(m / 1024)}.`; else if (t) lh.textContent = `Nothing usable at ${m % 1024}, ${Math.floor(m / 1024)} yet: put the door or gate there, or pick another spot.`; });
    box.querySelector('.lpk').onclick = () => { destPick = { x, y, lever: 1 }; toast('Click the door, gate or other thing this lever should work. (Esc cancels)'); cv.style.cursor = 'cell'; };
    box.querySelector('.lgt').onclick = () => { if (+lx.value || +ly.value) { centerOn(+lx.value, +ly.value); toast('That is what it works. The lever: ' + x + ', ' + y); } };
  }
  if (it.driver === 42) {     // an item chest (use_driver.c use_create_item3): data 0-9 = item templates, one at random
    const cg = box.querySelector('.cgive'), D = i => box.querySelector(`.dgrid input[data-i="${i}"]`);
    const draw = () => {
      cg.innerHTML = ''; let n = 0; while (n < 10 && +D(n).value) n++;
      for (let i = 0; i <= Math.min(n, 9); i++) {
        const r = document.createElement('div'); r.className = 'dest'; r.style.cssText = 'display:flex;gap:6px;align-items:center;margin:3px 0';
        r.append(qpick(() => +D(i).value, v => { D(i).value = v || 0;
          if (!v) { for (let k = i; k < 9; k++) D(k).value = D(k + 1).value; D(9).value = 0; }    // emptied: the rest move up
          draw(); }, n ? 'add another item' : 'pick the item it gives'));
        cg.append(r);
      }
      if (!n) cg.append(Object.assign(document.createElement('div'), { className: 'hint', textContent: 'Empty: players find nothing. Pick what it gives, then Save item.' }));
    };
    draw();
  }
  if (it.driver === 2 || it.driver === 20) {      // a door (use_driver.c use_door): data 0 = the key's template (0 = no lock), 1 = locked now,
    // 2 = how hard it is to pick (0 = it can't be picked), 3 = the key vanishes when used
    const dl = box.querySelector('.dlock'), D = i => box.querySelector(`.dgrid input[data-i="${i}"]`); let want = false;
    const draw = () => {
      dl.innerHTML = ''; const k = +D(0).value;
      const row = (lab, el, hint) => { const r = document.createElement('div'); r.className = 'dest'; r.style.cssText = 'display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:3px 0';
        r.append(Object.assign(document.createElement('span'), { textContent: lab })); if (el) r.append(el);
        if (hint) r.append(Object.assign(document.createElement('span'), { className: 'hint', textContent: hint, style: 'margin:0' })); dl.append(r); return r; };
      const mode = document.createElement('select');
      mode.innerHTML = '<option value="0">No lock: anyone can open it</option><option value="1">Locked with a key</option>' + (k >= 65500 ? '<option value="2">Special lock (game code)</option>' : '');
      mode.value = k >= 65500 ? '2' : k || want ? '1' : '0';
      mode.onchange = () => { want = mode.value === '1'; if (mode.value === '0') { D(0).value = 0; D(1).value = 0; } else if (want && (!k || k >= 65500)) { D(0).value = 0; D(1).value = 1; } draw(); };
      row('', mode);
      if (k >= 65500) { row('', null, `Opened by the game's own code (data 0 = ${k}, e.g. the Black Stronghold coins): leave it as is.`); return; }
      if (mode.value === '1') {
        row('Key:', qpick(() => +D(0).value, v => { D(0).value = v; draw(); }, 'pick the key item'));
        const lk = chk('Locked when the game starts (and again after it is closed with the key)', () => +D(1).value === 1, v => { D(1).value = v ? 1 : 0; });
        row('', lk);
        const pick = document.createElement('input'); pick.type = 'number'; pick.min = 0; pick.style.width = '80px'; pick.value = +D(2).value;
        pick.oninput = () => { D(2).value = Math.max(0, +pick.value || 0); };
        row('Lock-picking:', pick, '0 = it can\'t be picked; else the Lock-Picking skill (+ the lock pick) a player needs, about 60-140 in the game');
        row('', chk('The key vanishes when it is used', () => +D(3).value !== 0, v => { D(3).value = v ? 1 : 0; }));
      }
    };
    draw();
  }
  box.querySelectorAll('input,textarea,button,select').forEach(e => e.disabled = ro);
  const collect = () => {
    const data = {};
    box.querySelectorAll('.dgrid input').forEach(i => { if (+i.value !== it.data[+i.dataset.i]) data[i.dataset.i] = +i.value; });
    if (tele) { data[0] = +box.querySelector('.dx').value - (lad ? x : 0); data[1] = +box.querySelector('.dy').value - (lad ? y : 0); }
    return { op: 'itemedit', x, y, name: nm.value, desc: ds.value, data };
  };
  box.querySelector('.btn').onclick = () => edit([collect()], 'item ' + nm.value, true);
  box.querySelector('.et').disabled = false; box.querySelector('.et').onclick = () => openTemplate('item', it.temp);
  box.querySelector('.qr').disabled = false; box.querySelector('.qr').onclick = () => openTemplate('use', [x, y, it.name]);
  if (tele) {
    const pk = box.querySelector('.pk');
    pk.onclick = () => { destPick = { x, y, rel: lad }; pk.classList.add('on'); toast(`Click the spot on the map where this ${lad ? 'ladder' : 'portal'} should lead. (Esc cancels)`); cv.style.cursor = 'cell'; };
    const np = box.querySelector('.np');
    if (np) np.onclick = () => edit([{ op: 'itemedit', x, y, data: { 2: 0, 3: 0 } }], 'normal portal', true);
    box.querySelector('.gt').onclick = () => { const dx = +box.querySelector('.dx').value, dy = +box.querySelector('.dy').value; centerOn(dx, dy); toast('That is where it leads. Its own spot: ' + x + ', ' + y); };
  }
}
function setDestination(t) {
  const d = destPick; destPick = null; setTool(tool);
  if (d.lever) {      // a lever: data 0 = the spot of the thing it works
    return edit([{ op: 'itemedit', x: d.x, y: d.y, data: { 0: t.x + t.y * 1024 } }], `lever at ${d.x},${d.y} works ${t.x},${t.y}`, false)
      .then(() => { toast(`The lever at ${d.x}, ${d.y} now works what is at ${t.x}, ${t.y} (only this lever).`); centerOn(d.x, d.y); selectTile(d.x, d.y); });
  }
  const data = d.rel ? { 0: t.x - d.x, 1: t.y - d.y } : { 0: t.x, 1: t.y };     // a ladder / hole keeps an offset from its own spot
  edit([{ op: 'itemedit', x: d.x, y: d.y, data }], `${d.rel ? 'ladder' : 'portal'} at ${d.x},${d.y} leads to ${t.x},${t.y}`, false)
    .then(() => { toast(`The ${d.rel ? 'ladder' : 'portal'} at ${d.x}, ${d.y} now leads to ${t.x}, ${t.y} (only this one).`); centerOn(d.x, d.y); selectTile(d.x, d.y); });
}

// ---------------------------------------------------------------- template editor (NPCs and items)
const ATTRS = ['Braveness', 'Willpower', 'Intuition', 'Agility', 'Strength'];
const SKILLS = ['Hand to Hand', 'Karate', 'Dagger', 'Sword', 'Axe', 'Staff', 'Two-Handed', 'Lock-Picking', 'Stealth', 'Perception',
  'Swimming', 'Magic Shield', 'Bartering', 'Repair', 'Light', 'Recall', 'Guardian Angel', 'Protection', 'Enhance Weapon', 'Stun',
  'Curse', 'Bless', 'Identify', 'Resistance', 'Blast', 'Dispel Magic', 'Heal', 'Ghost Companion', 'Regenerate', 'Rest',
  'Meditate', 'Sense Magic', 'Immunity', 'Surround Hit', 'Concentrate', 'Warcry', 'Greataxe', 'Armor Mastery', 'Shield'];
// MyV2 (Dec 31): the bonus stats of an item, in percent (server data.h ST_*, IT_STAT): name, the most a character can have, what it does.
// They sit in the skill places from 39 on (worn / active); the last four in the third byte of places 39 to 42 (worn and active alike).
const STAT0 = 39, STATN = 11, STATS = [
  ['Accuracy', 50, 'takes this share off the misses'], ['Crit Chance', 25, 'a blow does 1.5 times damage, after armor'], ['Crit Damage', 50, 'on top of the 150%'],
  ['Dodge', 20, 'blows miss, from any side; at most 20 together with Parry'], ['Parry', 20, 'blows turned, weapon in hand and not from behind; at most 20 together with Dodge'],
  ['Spell Crit', 20, 'Blast and Heal do 1.5 times'], ['Spell Power', 20, 'stronger spells; at most 35 together with the target\'s Attunement'], ['Spell Length', 50, 'helpful spells last longer'],
  ['Attunement', 20, 'Bless, Protection, Enhance Weapon and Magic Shield on the wearer are stronger'], ['Healing Received', 30, 'heals and healing potions give more'],
  ['Potion Strength', 30, 'stronger potion effects'], ['Potion Length', 100, 'potion effects last longer'],
  ['Block Chance', 15, 'on a shield (Left hand): its own chance, which makes it a shield and counts in full; on other gear: added to it, at most 15 together'], ['Block Amount', 20, 'on top of the 30% a block stops (up to 60% with the Shield skill)'],
  ['Damage Bonus', 100, 'a score, not percent: every 10 of it is 1% more damage, after armor']];
const WEAR_PL = [1, 2, 4, 8, 32, 64, 128, 512, 256 | 2048, 1024, 4096, 4096];   // what fits each worn slot (PL_ bits)
const WEAR = ['Head', 'Neck', 'Body', 'Arms', 'Belt', 'Legs', 'Feet', 'Left hand (shield)', 'Right hand (weapon)', 'Cloak', 'Left ring', 'Right ring'];
const CTEXT = [
  [2, 'Greeting', 'said when a player comes close (needs "Greets players" on the Behaviour tab)'],
  [6, 'Keyword', 'a word players can say to make it stop attacking them (the password)'],
  [7, 'Reply to the keyword', ''],
  [8, 'Warning', 'said before it attacks someone coming too close (Attack distance)'],
  [1, 'Attacking', 'said when it attacks someone'],
  [0, 'Killed an enemy', ''],
  [3, 'Dying words', 'said when it is killed (chance: Dying words chance)'],
  [4, 'Shouting for help', ''],
  [5, 'Coming to help', ''],
];
const AREAS = [[0, 'Only general things'], [4, 'Aston (the city)'], [1, 'Thieves'], [5, 'Thieves 2'], [2, 'The castle'], [3, 'Grolms'],
  [6, 'The tomb'], [7, 'Joe'], [8, 'Purple'], [9, 'Skeleton lord'], [10, 'Outlaws'], [11, 'Magic maze'], [12, 'Lizards'],
  [13, 'Underground I'], [14, 'Knights'], [15, 'The mine'], [16, 'The stronghold'], [17, 'The nest'],
  [21, 'Riddle 1'], [22, 'Riddle 2'], [23, 'Riddle 3'], [24, 'Riddle 4'], [25, 'Riddle 5'], [12345, 'Everything']];
const DATA_NAMES = { 0: 'Driver 1', 1: 'Driver 2', 2: 'Driver 3', 3: 'Driver 4', 4: 'Driver 5', 5: 'Driver 6', 6: 'Driver 7', 7: 'Driver 8', 8: 'Driver 9', 9: 'Driver 10',
  10: 'Patrol 1', 11: 'Patrol 2', 12: 'Patrol 3', 13: 'Patrol 4', 14: 'Patrol 5', 15: 'Patrol 6', 16: 'Patrol 7', 17: 'Patrol 8', 18: 'Patrol 9',
  20: 'Close door', 21: 'Close door', 22: 'Close door', 23: 'Close door', 24: 'Prevent fights', 25: 'Special driver', 26: 'Special sub-driver',
  29: 'Resting position', 30: 'Resting dir', 31: 'Protect template', 32: 'Light to keep lit', 33: 'Light to keep lit', 34: 'Light to keep lit', 35: 'Light to keep lit',
  37: 'Greet everyone', 41: 'Street light template', 42: 'Group', 43: 'Attack all but group', 44: 'Attack all but group', 45: 'Attack all but group',
  46: 'Attack all but group', 47: 'Donate trash', 48: 'Dying words %', 49: 'Wants item', 50: 'Teaches skill', 51: 'Gives exp', 52: 'Shout help code',
  53: 'Come help code', 59: 'Protect group', 60: 'Random walk time', 62: 'Create light', 64: 'Self destruct', 66: 'Gives item', 68: 'Knowledge level',
  69: 'Accepts money', 71: 'Talkativity', 72: 'Area of knowledge', 73: 'Random walk max dist', 79: 'Rest at patrol stops', 93: 'Attack distance', 95: 'Keyword action' };
const NPC_FLAGS = [[4, 'Respawns'], [10, 'Merchant (sells its backpack)'], [0, 'Immortal'], [16, 'Sees in the dark'], [19, 'Undead (holy water hurts)'],
  [18, 'Never sleeps'], [15, 'Invisible'], [27, 'Simple animation'], [31, 'Ignores spells'], [12, 'No HP regeneration']];
const ITEM_FLAGS = [
  ['What it is', [[8, 'Armor'], [16, 'Sword'], [17, 'Dagger'], [18, 'Axe'], [19, 'Staff / club'], [20, 'Two-handed'], [24, 'Magic'], [25, 'Misc'], [28, 'Unique'], [3, 'Money']]],
  ['What players can do', [[2, 'Pick it up'], [4, 'Look at it'], [5, 'Look (special)'], [9, 'Use it'], [10, 'Use (special, driver)'], [21, 'Using it destroys it'], [22, 'Can be turned on'], [23, 'Can be turned off']]],
  ['On the map', [[0, 'Blocks walking'], [1, 'Blocks sight'], [32, 'Hidden (data 9 = how hard to see)'], [33, 'Does something when stepped on']]],
  ['Rules', [[38, 'Never expires'], [34, 'Can\'t go in the depot'], [12, 'Destroyed in shops (quest item)'], [30, 'Destroyed when leaving the labyrinth'], [29, 'Donate (cheap)'], [31, 'Fixed price'], [7, 'Can\'t be repaired'], [40, 'Needs identifying'], [11, 'Single age'], [14, 'Expires when inactive'], [15, 'Expires when active'], [35, 'Ages faster in light']]]];
const PLACES = [[1, 'Head'], [2, 'Neck'], [4, 'Body'], [8, 'Arms'], [32, 'Belt'], [64, 'Legs'], [128, 'Feet'], [256, 'Weapon hand'], [512, 'Shield hand'], [1024, 'Cloak'], [2048, 'Two-handed'], [4096, 'Ring']];

const RANK_NAMES = ['Private', 'Private First Class', 'Lance Corporal', 'Corporal', 'Sergeant', 'Staff Sergeant', 'Master Sergeant', 'First Sergeant',
  'Sergeant Major', 'Second Lieutenant', 'First Lieutenant', 'Captain', 'Major', 'Lieutenant Colonel', 'Colonel', 'Brigadier General', 'Major General',
  'Lieutenant General', 'General', 'Field Marshal', 'Knight of Astonia', 'Baron of Astonia', 'Earl of Astonia', 'Warlord of Astonia'];
const RANK_PTS = [50, 850, 4900, 17700, 48950, 113750, 233800, 438600, 766650, 1266650, 1998700, 3035500, 4463550, 6384350, 8915600,
  12192400, 16368450, 21617250, 28133300, 36133300, 49014500, 63000600, 80977100];      // helper.c points2rank()
const rankOf = p => { let i = 0; while (i < RANK_PTS.length && p >= RANK_PTS[i]) i++; return i; };
function npcPoints(c) {     // an NPC's experience value, as the server's reset_char() works it out from its stats
  let p = 0;
  for (let z = 0; z < 5; z++) for (let m = 10; m < c.attrib[z * 6]; m++) p += Math.floor(m * m * m * 3 / 20);
  for (let m = 50; m < c.hp[0]; m++) p += m * 3;
  for (let m = 50; m < c.end[0]; m++) p += Math.floor(m * 2 / 2);
  for (let m = 50; m < c.mana[0]; m++) p += m * 3;
  for (let z = 0; z < 50; z++) { if (z === 7 || z === 8 || z === 9) continue; for (let m = 1; m < c.skill[z * 6]; m++) p += Math.max(m, Math.floor(m * m * m * 2 / 40)); }
  return p;
}
const bit = (f, b) => Math.floor(f / 2 ** b) % 2 === 1;
const setBit = (f, b, on) => bit(f, b) === on ? f : f + (on ? 1 : -1) * 2 ** b;
const pos = v => v ? [v % 1024, Math.floor(v / 1024)] : null;

let TP = null;   // {kind: 'npc'|'item', t, orig, cur, tab}
let classCaps = null, scaleCls = null;   // "Scale to this rank": the player classes' maximums, and which one is picked
const weaponSkill = fl => { const b = n => Math.floor(fl / 2 ** n) % 2 === 1; if (b(18) && b(20)) return 36; for (const [n, sk] of [[16, 3], [17, 2], [18, 4], [19, 5], [20, 6]]) if (b(n)) return sk; return -1; };
function talkDirty() { return TP && TP.talk && JSON.stringify(TP.talk) !== TP.talkOrig; }
function tplDirty() { return TP && ((TP.kind === 'merchant' && JSON.stringify(TP.cur) !== JSON.stringify(TP.orig)) || chestDirty() || areaDirty() || Object.keys(tplChanged()).length || talkDirty() || (TP.kind === 'npc' && JSON.stringify(TP.cur.text) !== JSON.stringify(TP.orig.text))); }
function openTemplate(kind, t) {
  if (tplDirty() && !(TP.kind === kind && TP.t === t) && !confirm('You have changes here you did not apply. Leave them?')) return;
  if (kind === 'use') {    // quest rules of the item on a tile: t = [x, y, name]
    api(`/api/talk?at=${t[0]},${t[1]}`).then(tk => {
      TP = { kind, t: t[0] + ',' + t[1], x: t[0], y: t[1], orig: { name: t[2] }, cur: { name: t[2] }, tab: 'conv' };
      TP.talk = { entries: tk.entries || [], quests: tk.quests || {}, steps: tk.steps || {} }; TP.talkOrig = JSON.stringify(TP.talk);
      $('#tpl').classList.add('on'); $('#tpl').classList.remove('picking'); tplRender();
    });
    return;
  }
  Promise.all([api(`/api/${kind === 'npc' ? 'ctemp' : 'itemp'}?t=${t}`), kind === 'npc' ? api('/api/talk?t=' + t) : null]).then(([r, tk]) => {
    if (r.error) return toast(r.error, true);
    TP = { kind, t, orig: JSON.parse(JSON.stringify(r)), cur: r, tab: TP && TP.kind === kind ? TP.tab : 'general' };
    if (tk) { TP.talk = { entries: tk.entries || [], quests: tk.quests || {}, steps: tk.steps || {} }; TP.talkOrig = JSON.stringify(TP.talk); }
    $('#tpl').classList.add('on'); $('#tpl').classList.remove('picking');
    tplRender();
  });
}
// "Go to" in the window's top right: close it and show the NPC / player / tile on the map.
// An NPC: the living ones of that template in turn (each click the next), else its spawn spot.
function tplGotoButton() {
  const b = $('#tgoto'); if (!b) return;
  const k = TP && TP.kind;
  b.style.display = k === 'npc' || k === 'player' || k === 'use' || k === 'merchant' ? '' : 'none';
  b.textContent = 'Go to'; b.onclick = tplGoto;
}
const gotoTurn = {};       // NPC template -> which of its living ones is next
async function tplGoto() {
  if (!TP) return;
  let x, y, what = '';
  if (TP.kind === 'use') { x = TP.x; y = TP.y; }
  else if (TP.kind === 'player') { x = TP.cur.x; y = TP.cur.y; what = TP.cur.name; }
  else if (TP.kind === 'npc' || TP.kind === 'merchant') {
    const t = TP.t, list = (await api('/api/npcworld')).filter(c => c[4] === t && (c[2] || c[3]));
    list.sort((a, b) => (a[6] === 'waiting') - (b[6] === 'waiting'));
    if (list.length) { const i = (gotoTurn[t] || 0) % list.length, c = list[i]; gotoTurn[t] = i + 1; x = c[2]; y = c[3]; what = `${c[1]}${list.length > 1 ? ` (${i + 1} of ${list.length}; Go to on it again shows the next)` : ''}${c[6] === 'waiting' ? ' · respawning there' : ''}`; }
    else if (TP.cur.x || TP.cur.y) { x = TP.cur.x; y = TP.cur.y; what = TP.cur.name + ' · not in the world now: its spawn spot'; }
  }
  if (!x && !y) return toast('It is not anywhere on the map.', true);
  closeTemplate(); if (TP) return;              // kept open: unapplied changes
  if (mode !== 'map') { const nb = document.querySelector('nav button[data-m="map"]'); if (nb) nb.click(); }
  setTimeout(() => { centerOn(x, y); selectTile(x, y); if (what) toast(what + ` · ${x}, ${y}`); }, 60);
}
function closeTemplate() { if (tplDirty() && !confirm('Close without applying your changes?')) return; TP = null; $('#tpl').classList.remove('on', 'picking'); $('#ipop').style.display = 'none'; }
function tplTabs() {
  if (TP.kind === 'use') return { conv: 'Quest rules' };
  if (TP.kind === 'player') return { overview: 'Overview', stats: 'Stats & skills', gear: 'Worn & backpack', depot: 'Depot', history: 'History', account: 'Account' };
  return TP.kind === 'npc'
    ? { general: 'General', stats: 'Stats & skills', gear: 'Equipment & stock', behave: 'Behaviour', patrol: 'Patrol & chores', talk: 'Talk & quest', conv: 'Conversations', adv: 'Advanced' }
    : { general: 'General', stats: 'Stats & requirements', adv: 'Advanced' };
}
function tplRender() {
  const c = TP.cur, el = $('#tpl');
  tplGotoButton();
  if (TP.kind === 'chest') return chestRender(el);
  if (TP.kind === 'merchant') return merchRender(el);
  if (TP.kind === 'area') return areaRender(el);
  if (TP.kind === 'use') {
    el.querySelector('.ttl').innerHTML = '<span style="vertical-align:middle"></span><small></small>';
    el.querySelector('.ttl span').textContent = 'Quest rules: ' + (c.name || 'item');
    el.querySelector('.ttl small').textContent = `on ${TP.x}, ${TP.y} · when a player uses it`;
    el.querySelector('.mtabs').innerHTML = '<button class="on">Quest rules</button>';
    const body = el.querySelector('.mbody'); body.innerHTML = ''; NPC_TABS.conv(body, c);
    el.querySelector('.mft').innerHTML = '<span class="sp"></span><button class="btn ghost" id="tcancel">Close</button><button class="btn pri" id="tapply">Apply</button>';
    $('#tcancel').onclick = closeTemplate;
    $('#tapply').onclick = async () => {
      const tr = await api('/api/talk', { at: [TP.x, TP.y], entries: TP.talk.entries, quests: TP.talk.quests, steps: TP.talk.steps });
      toast(tr.error || 'Quest rules: ' + tr.msg, !!tr.error); TP.talkOrig = JSON.stringify(TP.talk);
    };
    return;
  }
  if (TP.kind === 'player') {
    el.querySelector('.ttl').innerHTML = '';
    el.querySelector('.ttl').append(thumb(firstPic(c.sprite) + 8, 34));
    el.querySelector('.ttl').insertAdjacentHTML('beforeend', '<span style="vertical-align:middle;margin-left:8px"></span><small></small>');
    el.querySelector('.ttl span').textContent = c.name;
    el.querySelector('.ttl small').textContent = `${c.rank} · ${c.kin_name} · ${c.online ? 'online' : 'offline'} · character ${c.c}`;
    el.querySelector('.mtabs').innerHTML = Object.entries(tplTabs()).map(([k, v]) => `<button data-k="${k}" class="${k === TP.tab ? 'on' : ''}">${v}</button>`).join('');
    el.querySelectorAll('.mtabs button').forEach(bt => bt.onclick = () => { TP.tab = bt.dataset.k; tplRender(); });
    const body = el.querySelector('.mbody'); body.innerHTML = ''; PLAYER_TABS[TP.tab](body, c);
    el.querySelector('.mft').innerHTML = `<span class="hint">${c.online ? 'Live: Apply changes the character in the running game.' : info.running ? 'Offline character: Apply changes it in the running game\'s files.' : 'Server stopped: Apply, then Save to the game.'}</span><span class="sp"></span><button class="btn ghost" id="tcancel">Close</button><button class="btn pri" id="tapply">Apply</button>`;
    $('#tcancel').onclick = closeTemplate;
    $('#tapply').onclick = async () => {
      if (RO()) return toast('The game server is running and live editing is not available.', true);
      const f = tplChanged(), op = { op: 'pset', c: c.c, fields: f };
      delete f.bank; if (c.bank !== TP.orig.bank) op.bank = c.bank;
      if (!Object.keys(f).length && op.bank === undefined) return toast('Nothing changed.');
      await edit([op], 'changed player ' + c.name);
      TP.orig = JSON.parse(JSON.stringify(TP.cur)); openPlayer(c.c);
    };
    if (RO()) $('#tapply').disabled = true;
    return;
  }
  el.querySelector('.ttl').innerHTML = '';
  el.querySelector('.ttl').append(thumb(TP.kind === 'npc' ? firstPic(c.sprite) + 8 : c.sprite[0], 34));
  el.querySelector('.ttl').insertAdjacentHTML('beforeend', `<span style="vertical-align:middle;margin-left:8px"></span><small></small>`);
  el.querySelector('.ttl span').textContent = c.name || '(no name)';
  el.querySelector('.ttl small').textContent = TP.kind === 'npc'
    ? `${RANK_NAMES[rankOf(npcPoints(c))]} · NPC template ${TP.t}${c.made ? ' · made with the editor' : ''} · ${c.count} in the world${c.pending ? ' · ' + c.pending + ' waiting to spawn' : ''}${c.x || c.y ? ` · spawns at ${c.x}, ${c.y}` : ' · not placed'}`
    : `Item template ${TP.t}${c.made ? ' · made with the editor' : ''} · ${c.onmap} on the map · ${c.held_npc || 0} with NPCs · ${c.held_player || 0} with players`;
  const tabs = tplTabs();
  el.querySelector('.mtabs').innerHTML = Object.entries(tabs).map(([k, v]) => `<button data-k="${k}" class="${k === TP.tab ? 'on' : ''}">${v}</button>`).join('');
  el.querySelectorAll('.mtabs button').forEach(b => b.onclick = () => { TP.tab = b.dataset.k; tplRender(); });
  const body = el.querySelector('.mbody'); body.innerHTML = '';
  (TP.kind === 'npc' ? NPC_TABS : ITEM_TABS)[TP.tab](body, c);
  const ft = el.querySelector('.mft');
  ft.innerHTML = TP.kind === 'npc'
    ? `<label class="chk"><input type="checkbox" id="tresp" checked><span>Respawn the ones in the world with the changes</span></label>`
    : `<label class="chk" title="Only the values a copy still has from the template change; what a copy changed itself (a portal's destination, a sign's text, an upgraded stat) stays."><input type="checkbox" id="tmap" checked><span>Also change the copies that exist: ${c.onmap} on the map, ${c.held_npc || 0} with NPCs, ${c.held_player || 0} with players</span></label>`;
  ft.insertAdjacentHTML('beforeend', `<span class="sp"></span><button class="btn sec" id="tnew">Save as a new ${TP.kind === 'npc' ? 'NPC' : 'item'}…</button>
    <button class="btn ghost" id="tcancel">Close</button><button class="btn pri" id="tapply">Apply</button>`);
  $('#tcancel').onclick = closeTemplate;
  $('#tapply').onclick = () => tplApply(false);
  $('#tnew').onclick = () => tplApply(true);
  if (RO()) { $('#tapply').disabled = $('#tnew').disabled = true; $('#tapply').title = 'The game server is running: editing is off.'; }
  else if (info.running) $('#tapply').title = 'Live: goes straight into the running game';
}
function tplChanged() {
  const out = {}, o = TP.orig, c = TP.cur;
  if (TP.kind === 'use' || TP.kind === 'chest' || TP.kind === 'area' || TP.kind === 'merchant') return out;
  // a player's gear and depot change item by item (padditem / pitem), an NPC template's with the other fields
  const skip = ['t', 'count', 'pending', 'made', 'names', 'onmap', 'held_npc', 'held_player', 'text', 'items', 'depot', 'rank', 'kin_name', 'ip', 'quests', 'online', 'c'];
  if (TP.kind === 'player') skip.push('item', 'worn', 'citem');
  for (const k of Object.keys(c)) {
    if (skip.includes(k)) continue;
    if (JSON.stringify(c[k]) !== JSON.stringify(o[k])) out[k] = c[k];
  }
  return out;
}
async function tplApply(asNew) {
  if (RO()) return toast('The game server is running: editing is off.', true);
  const f = tplChanged(), text = TP.kind === 'npc' && JSON.stringify(TP.cur.text) !== JSON.stringify(TP.orig.text) ? TP.cur.text : null;
  let t = TP.t;
  if (asNew) {
    const name = prompt(`Name for the new ${TP.kind === 'npc' ? 'NPC' : 'item'}:`, TP.cur.name);
    if (!name) return;
    const r = await api('/api/edit', { ops: [{ op: TP.kind === 'npc' ? 'ctempnew' : 'itempnew', from: TP.t, name }], label: 'new template ' + name });
    if (r.error || !r.made) return toast(r.error || (r.msgs || []).join('\n') || 'Could not make it.', true);
    t = r.made[1];
    f.name = name; f.reference = TP.kind === 'npc' ? name : name.toLowerCase();
  }
  if (TP.kind === 'npc' && TP.talk && TP.talk.entries.some(e => e.when === 'near') && !TP.cur.data[37]) { TP.cur.data[37] = 1; f.data = TP.cur.data; }
  if (TP.talk && (talkDirty() || (asNew && TP.talk.entries.length))) {
    const tr = await api('/api/talk', { t, entries: TP.talk.entries, quests: TP.talk.quests, steps: TP.talk.steps });
    toast(tr.error || 'Conversations: ' + tr.msg, !!tr.error);
    TP.talkOrig = JSON.stringify(TP.talk);
  }
  if (Object.keys(f).length || text) {
    const op = TP.kind === 'npc' ? { op: 'ctempset', t, fields: f, text, respawn: asNew ? false : $('#tresp').checked }
      : { op: 'itempset', t, fields: f, update_map: asNew ? false : $('#tmap').checked, copies: !asNew && $('#tmap').checked ? 'all' : '' };
    await edit([op], `${asNew ? 'new' : 'changed'} ${TP.kind === 'npc' ? 'NPC' : 'item'} template ${t} (${f.name || TP.cur.name})`);
  } else if (!asNew && !TP.talk) return toast('Nothing changed.');
  if (TP.kind === 'item') {     // the palette and the map show the new name and look
    const i = pal.templates.findIndex(x => x[0] === t), r = await api('/api/itemp?t=' + t);
    const row = [t, r.name, r.sprite[0], bit(r.flags, 2) ? 1 : 0, r.driver, (bit(r.flags, 0) ? 1 : 0) | (bit(r.flags, 1) ? 2 : 0),
      (bit(r.flags, 2) || bit(r.flags, 4) || bit(r.flags, 5) || bit(r.flags, 9) || bit(r.flags, 10)) ? 1 : 0, r.placement || 0, weaponSkill(r.flags)];
    if (i >= 0) pal.templates[i] = row; else pal.templates.push(row);
    chunks.clear(); redraw();
    if (asNew) setBrush({ kind: 'place', t: row });
  } else if (asNew) {
    const n = await api('/api/npcs'); pal.npcs = n;
    const row = n.find(x => x[0] === t); if (row) setBrush({ kind: 'npc', t: row, dir: 4 });
    toast(`New NPC ${t} made. Click a free tile to place it.`);
  } else chunks.clear(), redraw();
  if (mode === 'map') leftUI();
  if (mode === 'items') itemsLoad();
  TP.orig = JSON.parse(JSON.stringify(TP.cur));
  openTemplate(TP.kind, t);
}

// the player's class in conversation conditions ("if class ...") and class rewards ("qclass ...", npctalk.c)
const CLASS_LIST = [['templar', 'Templar'], ['archtemplar', 'Arch-Templar'], ['mercenary', 'Mercenary'], ['warrior', 'Warrior'], ['sorcerer', 'Sorcerer'], ['seyan', "Seyan'Du"], ['harakim', 'Harakim'], ['archharakim', 'Arch-Harakim']];
const CLASS_OPTS = [['templar|archtemplar'], ['mercenary|warrior|sorcerer|seyan'], ['harakim|archharakim']];   // "By class": the three lines to start from
function classChips(get, set) {     // click the classes (gold = picked); at least one stays picked
  const d = document.createElement('div'); d.className = 'cchips';
  const cur = () => String(get() || '').split('|').filter(Boolean);
  for (const [k, l] of CLASS_LIST) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'cchip' + (cur().includes(k) ? ' on' : ''); b.textContent = l;
    b.onclick = () => { const c = cur(), n = c.includes(k) ? c.filter(x => x !== k) : [...c, k]; if (!n.length) return toast('Keep at least one class.', true); set(CLASS_LIST.map(x => x[0]).filter(x => n.includes(x)).join('|')); };
    d.append(b);
  }
  return d;
}
// ---- small form builders
function row(box, label, input, hint) {
  const l = document.createElement('div'); l.className = 'lb'; l.textContent = label; box.appendChild(l);
  const d = document.createElement('div'); if (input) d.append(input);
  if (hint) { const h = document.createElement('div'); h.className = 'hint'; h.textContent = hint; d.append(h); }
  box.appendChild(d); return d;
}
function grid2(body, title) {
  if (title) { const h = document.createElement('h4'); h.textContent = title; body.appendChild(h); }
  const g = document.createElement('div'); g.className = 'grid2'; body.appendChild(g); return g;
}
function txt(get, set, max, area) {
  const i = document.createElement(area ? 'textarea' : 'input'); if (!area) i.type = 'text'; i.maxLength = max; i.value = get();
  i.oninput = () => set(i.value); return i;
}
function num(get, set, min, max) {
  const i = document.createElement('input'); i.type = 'number'; i.value = get(); if (min !== undefined) i.min = min; if (max !== undefined) i.max = max;
  i.onchange = () => { let v = Math.round(+i.value || 0); if (min !== undefined) v = Math.max(min, v); if (max !== undefined) v = Math.min(max, v); i.value = v; set(v); };
  return i;
}
function sel(opts, get, set) {
  const s = document.createElement('select');
  s.innerHTML = opts.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('');
  if (!opts.some(o => o[0] === get())) s.insertAdjacentHTML('beforeend', `<option value="${get()}">${get()} (other)</option>`);
  s.value = get(); s.onchange = () => set(+s.value); return s;
}
function chk(label, get, set) {
  const l = document.createElement('label'); l.innerHTML = '<input type="checkbox"><span></span>';
  l.lastChild.textContent = label; l.firstChild.checked = get(); l.firstChild.onchange = () => set(l.firstChild.checked); return l;
}
function chks(items) { const d = document.createElement('div'); d.className = 'chks'; items.forEach(i => d.append(i)); return d; }
// ---- Merchants tab: what each merchant sells (with pages in the game when more than 40), what he buys, his prices
// NPC classes: name, kindred bit, the look of a man, of a woman (the game's own player templates)
let ownLookT = null;     // the NPC whose "own look" box is ticked while its sprite is still the base one
const NPC_LOOKS = [['Mercenary', 0x1, 5072, 7120], ['Templar', 0x10, 2000, 8144], ['Harakim', 0x40, 4048, 6096], ["Seyan'Du", 0x2, 3024, 11216],
  ['Arch-Templar', 0x20, 23504, 24528], ['Arch-Harakim', 0x200, 29648, 30672], ['Warrior', 0x400, 25552, 26576], ['Sorcerer', 0x800, 28624, 27600]];
const MK_KINDS = [[1, 'Armor'], [2, 'Weapons'], [4, 'Magic'], [8, 'Other']];
function merchantsTab(w, sect, q) {
  const box = document.createElement('div'); box.className = 'list'; w.appendChild(box);
  box.innerHTML = '<div class="empty">Loading…</div>';
  api('/api/merchants').then(list => {
    if (mode !== 'map' || tab !== 'merchants') return;
    if (list.error) { box.innerHTML = ''; box.append(Object.assign(document.createElement('div'), { className: 'empty', textContent: list.error })); return; }
    list = list.filter(m => !q || m.name.toLowerCase().includes(q) || String(m.t) === q || (m.where && (m.where[2] || '').toLowerCase().includes(q)) || m.stock.some(t => iname(t).toLowerCase().includes(q)));
    list.sort((a, b) => a.name.localeCompare(b.name) || a.t - b.t);
    box.innerHTML = '';
    const s2 = document.createElement('div'); s2.className = 'sect'; s2.style.padding = '2px 2px 8px';
    s2.textContent = `${list.length} merchant${list.length === 1 ? '' : 's'} · click to edit the shop · right-click: the NPC`; box.append(s2);
    lazy(box, list, m => {
      const r = document.createElement('div'); r.className = 'row';
      r.append(thumb(m.sprite, 34));
      const d = document.createElement('div'); d.style.flex = '1'; d.style.minWidth = '0'; d.innerHTML = '<div></div><div class="n"></div>';
      d.firstChild.textContent = m.name + (m.custom ? ' ✎' : '');
      d.lastChild.textContent = `${m.stock.length} item${m.stock.length === 1 ? '' : 's'}${m.stock.length > 40 ? ' (' + Math.ceil(m.stock.length / 38) + ' pages)' : ''} · ${m.where ? (m.where[2] ? m.where[2] + ' · ' : '') + m.where[0] + ', ' + m.where[1] : 'not in the world'} · template ${m.t}`;
      r.append(d);
      r.onclick = () => openMerchant(m);
      r.oncontextmenu = e => { e.preventDefault(); openTemplate('npc', m.t); };
      return r;
    });
    if (!list.length) box.insertAdjacentHTML('beforeend', '<div class="empty">Nothing matches.</div>');
  });
}
function openMerchant(m) {
  if (tplDirty() && !(TP.kind === 'merchant' && TP.t === m.t) && !confirm('You have changes here you did not apply. Leave them?')) return;
  const cur = { stock: [...m.stock], kinds: m.kinds, sell: m.sell, buy: m.buy, gold: m.gold };
  TP = { kind: 'merchant', t: m.t, m, cur, orig: JSON.parse(JSON.stringify(cur)) };
  $('#tpl').classList.add('on'); $('#tpl').classList.remove('picking'); tplRender();
}
function merchRender(el) {
  const m = TP.m, c = TP.cur, ro = RO();
  el.querySelector('.ttl').innerHTML = '';
  el.querySelector('.ttl').append(thumb(m.sprite, 34));
  el.querySelector('.ttl').insertAdjacentHTML('beforeend', '<span style="vertical-align:middle;margin-left:8px"></span><small></small>');
  el.querySelector('.ttl span').textContent = m.name;
  el.querySelector('.ttl small').textContent = `merchant · NPC template ${m.t}${m.where ? ' · ' + (m.where[2] ? m.where[2] + ', ' : '') + m.where[0] + ', ' + m.where[1] : ' · not in the world'}${m.custom ? ' · own settings' : ' · the game\'s own settings'}`;
  el.querySelector('.mtabs').innerHTML = '<button class="on">Shop</button>';
  const body = el.querySelector('.mbody'); body.innerHTML = '';
  const again = () => { const st = body.scrollTop; merchRender(el); el.querySelector('.mbody').scrollTop = st; };
  const g = document.createElement('div'); g.className = 'grid2'; body.append(g);
  const row = (l, e, tip) => { const a = Object.assign(document.createElement('div'), { className: 'lb', textContent: l }); if (tip) a.title = tip; g.append(a, e); };
  const pct = (get, set, word) => { const d = document.createElement('div'); d.className = 'ipick';
    const i = document.createElement('input'); i.type = 'number'; i.min = 0; i.max = 1000; i.placeholder = 'normal'; i.value = get() || ''; i.style.width = '90px';
    i.onchange = () => { let v = Math.round(+i.value || 0); v = Math.max(0, Math.min(1000, v)); i.value = v || ''; set(v); again(); };
    d.append(i, '%', Object.assign(document.createElement('span'), { className: 'hint', textContent: get() ? (get() < 100 ? `${100 - get()}% ${word[0]}` : get() > 100 ? `${get() - 100}% ${word[1]}` : 'the same as normal') : 'empty = the normal price' }));
    return d; };
  row('Sells at', pct(() => c.sell, v => c.sell = v, ['cheaper', 'dearer']), 'Of the normal price (up to 4x the value, less with Bartering)');
  row('Pays when buying', pct(() => c.buy, v => c.buy = v, ['less', 'more']), 'Of the normal price (a quarter of the value, more with Bartering)');
  const kd = document.createElement('div'); kd.className = 'chips';
  for (const [bit, l] of MK_KINDS) {
    const b = document.createElement('button'); b.className = 'chip' + (c.kinds & bit ? ' on' : ''); b.textContent = l;
    b.onclick = () => { c.kinds ^= bit; again(); }; kd.append(b);
  }
  row('Buys from players', kd, 'What players can sell him');
  const gd = document.createElement('div'); gd.className = 'ipick';
  gd.append(num(() => Math.floor(c.gold / 100), v => { c.gold = v * 100; again(); }, 0), 'gold',
    Object.assign(document.createElement('span'), { className: 'hint', textContent: c.gold ? 'the most he pays for one item' : `0 = his own: ${Math.floor(m.tgold / 100)} gold` }));
  row('Gold', gd, 'The most he can pay for one item');
  body.insertAdjacentHTML('beforeend', `<h4 style="margin-top:18px">Stock · ${c.stock.length} item${c.stock.length === 1 ? '' : 's'}${c.stock.length > 40 ? ` · ${Math.ceil(c.stock.length / 38)} pages in the game (38 a page, arrows to turn)` : ''}</h4>
    <div class="hint" style="margin:-4px 0 8px">Always in stock, in this order. After these come the things players sold him: the seller can buy one back for what he got until he deals with someone else (or 10 minutes); then the merchant keeps it at his normal price, or throws it away if he would not sell it (Fire / Ice pieces, damaged things).</div>`);
  const ls = document.createElement('div'); ls.className = 'arows'; body.append(ls);
  c.stock.forEach((t, i) => {
    const r = document.createElement('div'); r.className = 'ipick';
    const n = Object.assign(document.createElement('span'), { className: 'hint', textContent: String(i + 1) }); n.style.width = '24px';
    const x = pal.templates.find(q => q[0] === t);
    const nm = Object.assign(document.createElement('span'), { textContent: x ? x[1] : 'template ' + t + ' (empty!)' }); nm.style.flex = '1';
    if (isQuestItem(x)) nm.append(Object.assign(document.createElement('span'), { className: 'qitag', textContent: ' (Quest)', title: 'A quest item: an NPC wants it, or a labyrinth needs it' }));
    const tn = Object.assign(document.createElement('span'), { className: 'hint', textContent: '#' + t });
    const up = document.createElement('button'); up.className = 'sm'; up.textContent = '↑'; up.disabled = !i; up.title = 'Move up';
    up.onclick = () => { c.stock.splice(i - 1, 0, c.stock.splice(i, 1)[0]); again(); };
    const dn = document.createElement('button'); dn.className = 'sm'; dn.textContent = '↓'; dn.disabled = i === c.stock.length - 1; dn.title = 'Move down';
    dn.onclick = () => { c.stock.splice(i + 1, 0, c.stock.splice(i, 1)[0]); again(); };
    const ed = document.createElement('button'); ed.className = 'sm'; ed.textContent = 'Edit'; ed.title = 'Open this item template'; ed.onclick = () => openTemplate('item', t);
    const xx = document.createElement('button'); xx.className = 'sm'; xx.textContent = '×'; xx.title = 'Take it out of the stock';
    xx.onclick = () => { c.stock.splice(i, 1); again(); };
    r.append(n, thumb(x ? x[2] : 0, 26), nm, tn, up, dn, ed, xx); ls.append(r);
  });
  const add = document.createElement('div'); add.className = 'rwadd';
  const ab = document.createElement('button'); ab.className = 'btn sec'; ab.textContent = '+ Add an item…';
  ab.onclick = () => itemPopup(ab, v => { if (c.stock.includes(v)) return toast('He sells that already.', true); if (c.stock.length >= 240) return toast('At most 240 items.', true); c.stock.push(v); again(); }, t => t[3]);
  const sb = document.createElement('button'); sb.className = 'btn ghost'; sb.textContent = 'Sort by name';
  sb.onclick = () => { c.stock.sort((a, b) => iname(a).localeCompare(iname(b))); again(); };
  add.append(ab, sb); body.append(add);
  const ft = el.querySelector('.mft');
  ft.innerHTML = `<button class="btn ghost" id="mreset" title="Forget this merchant's own settings: his stock follows his NPC backpack and sale list again, normal prices">Back to the game's own</button><span class="sp"></span><button class="btn ghost" id="tcancel">Close</button><button class="btn pri" id="tapply">Apply</button>`;
  $('#tcancel').onclick = closeTemplate;
  const save = async body2 => {
    const r = await api('/api/merchants', body2);
    if (r.error) return toast(r.error, true);
    toast(m.name + ': ' + r.msg);
    const list = await api('/api/merchants'), nm2 = list.find(x => x.t === m.t);
    if (nm2) { TP = null; openMerchant(nm2); }
    if (tab === 'merchants') leftUI();
  };
  $('#tapply').onclick = () => save({ t: m.t, stock: c.stock, kinds: c.kinds, sell: c.sell, buy: c.buy, gold: c.gold });
  $('#mreset').onclick = () => { if (confirm(`Forget ${m.name}'s own shop settings?`)) save({ t: m.t, reset: 1 }); };
  $('#mreset').disabled = !m.custom;
  if (ro) { $('#tapply').disabled = $('#mreset').disabled = true; $('#tapply').title = 'The game server is running and live editing is not available.'; }
}
function iname(t) { const x = t && pal.templates.find(r => r[0] === t); return x ? x[1] : ''; }
function ipick(get, set, opts) {   // an item template: number, name, Pick…, ×
  const d = document.createElement('div'); d.className = 'ipick';
  const n = document.createElement('input'); n.type = 'number'; n.min = 0; n.value = get() || 0;
  const th = thumb(0, 24); const nm = document.createElement('span'); nm.className = 'nm';
  const show = () => { const v = +n.value; const x = v && pal.templates.find(r => r[0] === v); nm.textContent = v ? (x ? x[1] + qtag(v) : 'template ' + v + ' (empty!)') : (opts && opts.none) || 'none'; nm.classList.toggle('none', !v); th.dataset.spr = x ? x[2] : 0; paintThumb(th); };
  n.onchange = () => { set(+n.value || 0); show(); };
  const b = document.createElement('button'); b.className = 'sm'; b.textContent = 'Pick…';
  b.onclick = () => itemPopup(b, v => { n.value = v; set(v); show(); }, opts && opts.filter);
  const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.title = 'Empty';
  x.onclick = () => { n.value = 0; set(0); show(); };
  const e = document.createElement('button'); e.className = 'sm'; e.textContent = 'Edit'; e.title = 'Open this item template';
  e.onclick = () => { if (+n.value) openTemplate('item', +n.value); };
  d.append(n, th, nm, b, x, e); show(); return d;
}
// every look an NPC has in the game (and the class looks), for the NPC editor's look picker
// a character look's first picture; 40900-40975 are "shelf" looks (first_picture() in the editor's server part)
function firstPic(n) { return n >= 40900 && n < 40976 ? 65536 + (n - 40900) * 448 : n; }
function npcLooks() {
  const m = new Map();
  for (const l of NPC_LOOKS) { m.set(l[2], { s: l[2], names: [l[0] + ' man'] }); m.set(l[3], { s: l[3], names: [l[0] + ' woman'] }); }
  for (const t of (pal && pal.npcs) || []) {
    if (!t[9]) continue;
    const e = m.get(t[9]) || { s: t[9], names: [] }; m.set(t[9], e);
    if (!e.names.includes(t[1]) && e.names.length < 6) e.names.push(t[1]);
  }
  return [...m.values()];
}
function lookName(s2) { const e = npcLooks().find(x => x.s === s2); return e ? e.names.slice(0, 3).join(', ') : s2 ? 'sprite ' + s2 : 'none'; }
function lookPopup(anchor, pick) {
  const p = $('#ipop'), r = anchor.getBoundingClientRect();
  p.style.display = 'flex'; p.style.width = '520px'; p.style.maxHeight = '520px';
  p.style.left = Math.min(window.innerWidth - 530, r.left) + 'px'; p.style.top = Math.max(8, Math.min(window.innerHeight - 530, r.bottom + 4)) + 'px';
  const q = p.querySelector('input'), lst = p.querySelector('.lst'); q.value = ''; q.placeholder = 'Search a look by an NPC that has it (wolf, guard, Inga…)';
  const fill = () => {
    const s = q.value.trim().toLowerCase();
    const looks = npcLooks().filter(e => !s || e.names.some(n => n.toLowerCase().includes(s)) || String(e.s) === s);
    lst.innerHTML = ''; lst.style.display = 'grid'; lst.style.gridTemplateColumns = 'repeat(4, 1fr)'; lst.style.gap = '4px';
    for (const e of looks) {
      const d = document.createElement('div'); d.className = 'r'; d.style.cssText = 'flex-direction:column;gap:2px;padding:4px;text-align:center';
      d.title = e.names.join(', ') + ' · sprite ' + e.s;
      d.append(thumb(firstPic(e.s) + 8, 56, 64));
      const a = document.createElement('span'); a.style.cssText = 'font-size:11px;line-height:1.2;max-height:2.4em;overflow:hidden'; a.textContent = e.names.slice(0, 2).join(', '); d.append(a);
      d.onmousedown = ev => { ev.preventDefault(); p.style.display = 'none'; p.style.width = ''; p.style.maxHeight = ''; lst.style.display = ''; pick(e.s); };
      lst.append(d);
    }
    if (!looks.length) { lst.style.display = ''; lst.innerHTML = '<div class="hint" style="padding:6px">Nothing matches.</div>'; }
  };
  q.oninput = fill; fill(); setTimeout(() => q.focus(), 0);
}
// a quest item: an NPC wants it (an item quest) or a labyrinth needs it (palette flags: 8 wanted, 4 labyrinth)
const isQuestItem = t => !!t && ((t[12] || 0) & 12) !== 0;
const qtag = v => { const x = v && pal.templates.find(r => r[0] === v); return x && isQuestItem(x) ? ' (Quest)' : ''; };
function itemPopup(anchor, pick, filter) {
  const p = $('#ipop'), r = anchor.getBoundingClientRect();
  p.style.width = ''; p.style.maxHeight = ''; p.querySelector('.lst').style.display = '';      // (the look picker makes it a grid)
  p.style.display = 'flex'; p.style.left = Math.min(window.innerWidth - 350, r.left) + 'px'; p.style.top = Math.min(window.innerHeight - 390, r.bottom + 4) + 'px';
  const q = p.querySelector('input'), lst = p.querySelector('.lst'); q.value = ''; q.placeholder = 'Search an item by name or number';
  const fill = () => {
    const s = q.value.trim().toLowerCase();
    const items = pal.templates.filter(t => (!filter || filter(t)) && (!s || t[1].toLowerCase().includes(s) || String(t[0]) === s)).slice(0, 80);
    lst.innerHTML = '';
    for (const t of items) {
      const e = document.createElement('div'); e.className = 'r'; e.append(thumb(t[2], 26));
      const a = document.createElement('span'); a.textContent = t[1]; e.append(a);
      if (isQuestItem(t)) { const qi = document.createElement('span'); qi.className = 'qitag'; qi.textContent = '(Quest)'; qi.title = 'An NPC wants it for a quest, or a labyrinth needs it: think twice before selling or giving it'; e.append(qi); }
      const b = document.createElement('span'); b.className = 'n'; b.textContent = t[0]; e.append(b);
      e.onmousedown = ev => { ev.preventDefault(); p.style.display = 'none'; pick(t[0]); };
      lst.append(e);
    }
    if (!items.length) lst.innerHTML = '<div class="hint" style="padding:6px">Nothing matches.</div>';
  };
  q.oninput = fill; fill(); setTimeout(() => q.focus(), 0);
}
document.addEventListener('mousedown', e => { const p = $('#ipop'); if (p.style.display !== 'none' && !p.contains(e.target)) p.style.display = 'none'; });

// ---- picking a spot on the map from inside the editor (patrol stops)
let tplPick = null;
function pickSpot(msg, done) {
  tplPick = done; $('#tpl').classList.add('picking'); cv.style.cursor = 'cell'; toast(msg + ' (Esc cancels)');
}
function tplPicked(t) { const f = tplPick; tplPick = null; $('#tpl').classList.remove('picking'); setTool(tool); if (f && t) f(t); tplRender(); }

// ---- NPC tabs
const NPC_TABS = {
  general(b, c) {
    const g = grid2(b);
    row(g, 'Name', txt(() => c.name, v => { const same = c.reference === c.name; c.name = v; if (same) c.reference = v; }, 39), 'Names must be unique for players to tell them apart; the reference is used in sentences ("the guard").');
    row(g, 'Reference', txt(() => c.reference, v => c.reference = v, 39));
    row(g, 'Description', txt(() => c.description, v => c.description = v, 199, true), 'What players read when they look at it.');
    // class and look: the class (and man / woman) gives the base look, the game's own for that class; a cosmetic look
    // replaces it only where it differs (a recoloured monster, a wolf...)
    const CMASK = 0xE73, GMASK = 0x180;
    const cls = NPC_LOOKS.find(l => c.kindred & l[1]);
    const gen = c.kindred & 0x100 ? 'f' : c.kindred & 0x80 ? 'm' : '';
    const base = cls ? cls[gen === 'f' ? 3 : 2] : 0;
    const cr = document.createElement('div'); cr.className = 'ipick';
    const setCls = (bitsC, g2) => {
      const nl = NPC_LOOKS.find(l => l[1] === bitsC), nb = nl ? nl[g2 === 'f' ? 3 : 2] : 0;
      if (nb && (!base || c.sprite === base)) c.sprite = nb;            // no cosmetic look: it takes the new class's look
      c.kindred = (c.kindred & ~(CMASK | GMASK)) | bitsC | (g2 === 'f' ? 0x100 : g2 === 'm' ? 0x80 : 0);
      tplRender();
    };
    cr.append(sel([[0, 'no class (monster, animal…)'], ...NPC_LOOKS.map(l => [l[1], l[0]])], () => cls ? cls[1] : 0, v => setCls(+v, gen || 'm')),
      (() => { const s2 = document.createElement('select'); s2.innerHTML = '<option value="m">man</option><option value="f">woman</option><option value="">–</option>';
        s2.value = gen; s2.onchange = () => setCls(cls ? cls[1] : 0, s2.value); return s2; })());
    row(g, 'Class', cr, 'Its class and whether a man or a woman: like a player of that class (its kind; quests and spells can tell). The class gives the base look.');
    if (base) {
      const bl = document.createElement('div'); bl.className = 'ipick'; bl.append(thumb(base + 8, 48), document.createTextNode(` the ${cls[0]} ${gen === 'f' ? 'woman' : 'man'} (sprite ${base})`));
      row(g, 'Base look', bl);
    }
    const own = !base || c.sprite !== base || ownLookT === TP.t;
    const sp = document.createElement('div'); sp.className = 'ipick';
    if (base) sp.append(chk('own look', () => own, on => { ownLookT = on ? TP.t : null; if (!on) c.sprite = base; tplRender(); }));
    if (own) {
      const th = thumb(firstPic(c.sprite) + 8, 48);
      const nm = document.createElement('span'); nm.className = 'nm'; nm.textContent = lookName(c.sprite);
      const pk = document.createElement('button'); pk.className = 'btn sec'; pk.textContent = 'Choose a look ▾';
      pk.onclick = () => lookPopup(pk, v => { c.sprite = v; tplRender(); });
      sp.append(th, nm, pk, num(() => c.sprite, v => { c.sprite = v; th.dataset.spr = firstPic(v) + 8; paintThumb(th); nm.textContent = lookName(v); }, 0, 65535));
    }
    row(g, base ? 'Cosmetic look' : 'Look (sprite base)', sp, base ? 'Only if it should not look like its class: tick, then choose the look from the list (every look an NPC has in the game).' : 'Choose it from the list (every look an NPC has in the game), or type its number.');
    row(g, 'Facing', faceRow(c.dir, v => c.dir = v));
    row(g, 'Alignment', num(() => c.alignment, v => c.alignment = v, -32768, 32767), 'Good or evil, not who may attack it (anyone can). Exactly 10,000 = a shopkeeper or quest giver: area spells leave it alone, and killing it costs the killer luck ("a god looks into your soul"). Killing any NPC moves the killer\'s alignment by minus this / 50. Below 0: it may loot graves and sometimes carries a random unique item.');
    const gold = document.createElement('div'); gold.className = 'ipick';
    gold.append(num(() => Math.floor(c.gold / 100), v => c.gold = v * 100 + c.gold % 100, 0), document.createTextNode(' gold '),
      num(() => c.gold % 100, v => c.gold = Math.floor(c.gold / 100) * 100 + v, 0, 99), document.createTextNode(' silver'));
    row(g, 'Money it carries', gold);
    row(g, 'Monster class', num(() => c.class, v => c.class = v), 'A number (some quests count kills of a class).');
    const g2 = grid2(b, 'Flags');
    row(g2, '', chks(NPC_FLAGS.map(([bt, l]) => chk(l, () => bit(c.flags, bt), on => c.flags = setBit(c.flags, bt, on)))));
  },
  stats(b, c) {
    const sc = document.createElement('div'); sc.className = 'ipick';
    const pct = num(() => 100, () => {}, 10, 400);
    const go = document.createElement('button'); go.className = 'sm'; go.textContent = 'Scale everything';
    go.onclick = () => {
      const p = +pct.value / 100, cl = (v, m) => Math.max(0, Math.min(m, Math.round(v * p)));
      for (let z = 0; z < 5; z++) { c.attrib[z * 6] = cl(c.attrib[z * 6], 250); c.attrib[z * 6 + 2] = Math.max(c.attrib[z * 6 + 2], c.attrib[z * 6]); }
      for (const k of ['hp', 'end', 'mana']) { c[k][0] = cl(c[k][0], 999); c[k][2] = Math.max(c[k][2], c[k][0]); }
      for (let z = 0; z < 50; z++) if (c.skill[z * 6]) { c.skill[z * 6] = cl(c.skill[z * 6], 250); c.skill[z * 6 + 2] = Math.max(c.skill[z * 6 + 2], c.skill[z * 6]); }
      tplRender(); toast('Scaled to ' + pct.value + '% (press Apply to keep it)');
    };
    sc.append(pct, document.createTextNode(' % '), go);
    const g = grid2(b);
    // rank: comes from the stats (the server works it out again at every respawn), so it is set by scaling them
    const rk = document.createElement('div'); rk.className = 'ipick';
    const now = npcPoints(c), cur = rankOf(now);
    const rs = sel(RANK_NAMES.map((n, i) => [i, `${i} · ${n}`]), () => cur, () => {});
    // limits: the most a player of that class can have (a monster may have no limits)
    if (!classCaps) { api('/api/classcaps').then(r => { classCaps = Array.isArray(r) ? r : []; if (TP && TP.tab === 'stats') tplRender(); }); }
    if (scaleCls === null) scaleCls = c.alignment < 0 ? -1 : 3;     // enemies: no limits; others: Seyan'Du
    const cs = sel([[-1, 'no limits (monsters)'], ...(classCaps || []).map((k, i) => [i, 'limits like ' + k.name])], () => scaleCls, v => { scaleCls = v; });
    const go2 = document.createElement('button'); go2.className = 'sm'; go2.textContent = 'Scale to this rank';
    go2.onclick = () => {
      const want = +rs.value, lo = want ? RANK_PTS[want - 1] : 0, hi = want < RANK_PTS.length ? RANK_PTS[want] : Infinity;
      const caps = scaleCls >= 0 && classCaps ? classCaps[scaleCls] : null;
      const base = JSON.parse(JSON.stringify({ attrib: c.attrib, hp: c.hp, end: c.end, mana: c.mana, skill: c.skill }));
      // it fights with the skill of the weapon in its right hand: its best fighting skill goes there
      const WSK = [0, 1, 2, 3, 4, 5, 6, 36], wt = c.worn[8] && pal.templates.find(x => x[0] === c.worn[8]);
      const main = wt && wt[8] >= 0 ? wt[8] : (base.skill[1 * 6] > base.skill[0] ? 1 : 0);
      let moved = '';
      const bestW = WSK.reduce((b, z) => base.skill[z * 6] > base.skill[b * 6] ? z : b, main);
      if (bestW !== main) {
        const v = base.skill[bestW * 6]; base.skill[bestW * 6] = base.skill[main * 6]; base.skill[main * 6] = v;
        moved = ` ${SKILLS[bestW]} ${v} moved to ${SKILLS[main]} (what it fights with).`;
      }
      if (!base.skill[main * 6]) base.skill[main * 6] = 1;
      const capA = z => caps ? caps.attrib[z] : 250, capS = z => caps ? (caps.skill[z] || base.skill[z * 6]) : 250;
      const capH = k => caps ? caps[k] : 999;
      const scaled = f => {
        const t = JSON.parse(JSON.stringify(base)), cl = (v, m) => Math.max(0, Math.min(m, Math.round(v * f)));
        for (let z = 0; z < 5; z++) { t.attrib[z * 6] = Math.max(1, cl(base.attrib[z * 6], capA(z))); t.attrib[z * 6 + 2] = Math.max(t.attrib[z * 6 + 2], t.attrib[z * 6]); }
        for (const k of ['hp', 'end', 'mana']) { t[k][0] = cl(base[k][0], capH(k)); t[k][2] = Math.max(t[k][2], t[k][0]); }
        for (let z = 0; z < 50; z++) if (base.skill[z * 6]) { t.skill[z * 6] = Math.max(1, cl(base.skill[z * 6], capS(z))); t.skill[z * 6 + 2] = Math.max(t.skill[z * 6 + 2], t.skill[z * 6]); }
        return t;
      };
      let a = 0.02, z = 40, best = null;                // the smallest scale that reaches the rank
      if (npcPoints(scaled(z)) < lo) return toast(`It can't reach ${RANK_NAMES[want]} ${caps ? 'within the ' + caps.name + ' limits' : 'by scaling (its stats hit the maximum)'}. ${caps ? 'Pick a stronger class, or give it more skills first.' : 'Give it more skills first.'}`, true);
      for (let k = 0; k < 40; k++) { const m = (a + z) / 2, p = npcPoints(scaled(m)); if (p >= lo) { z = m; best = m; } else a = m; }
      const t = scaled(best ?? z), p = npcPoints(t);
      if (p >= hi) return toast(`Its stats can't be scaled finely enough to land exactly on ${RANK_NAMES[want]} (it jumps to ${RANK_NAMES[rankOf(p)]}). Try the rank next to it, or change a few values by hand.`, true);
      Object.assign(c, t); tplRender();
      toast(`Now ${RANK_NAMES[rankOf(p)]} (${p.toLocaleString()} points, stats × ${(best ?? z).toFixed(2)}${caps ? ', ' + caps.name + ' limits' : ''}).${moved} Press Apply to keep it.`);
    };
    rk.append(rs, cs, go2);
    row(g, 'Rank', rk, `Now ${RANK_NAMES[cur]} (${now.toLocaleString()} points). An NPC's rank comes from its stats; this scales them all until it is the rank you pick. It also sets the experience players get for killing it.`);
    row(g, 'Make it stronger or weaker', sc, 'Attributes, hit points, endurance, mana and skills together. 120 = 20% stronger.');
    const cols = document.createElement('div'); cols.className = 'cols'; b.append(cols);
    const t1 = document.createElement('table'); t1.className = 'st'; t1.innerHTML = '<tr><th>Attribute</th><th>Value</th></tr>';
    const put = (t, name, get, set, max) => { const r = t.insertRow(); r.insertCell().textContent = name; r.insertCell().append(num(get, set, 0, max)); };
    ATTRS.forEach((a, z) => put(t1, a, () => c.attrib[z * 6], v => { c.attrib[z * 6] = v; c.attrib[z * 6 + 2] = Math.max(c.attrib[z * 6 + 2], v); }, 250));
    put(t1, 'Hit points', () => c.hp[0], v => { c.hp[0] = v; c.hp[2] = Math.max(c.hp[2], v); }, 999);
    put(t1, 'Endurance', () => c.end[0], v => { c.end[0] = v; c.end[2] = Math.max(c.end[2], v); }, 999);
    put(t1, 'Mana', () => c.mana[0], v => { c.mana[0] = v; c.mana[2] = Math.max(c.mana[2], v); }, 999);
    const h = document.createElement('div');
    h.innerHTML = '<h4>Body</h4>'; h.append(t1);
    const t3 = document.createElement('table'); t3.className = 'st';
    put(t3, 'Weapon bonus', () => c.weapon_bonus, v => c.weapon_bonus = v, 255);
    put(t3, 'Armor bonus', () => c.armor_bonus, v => c.armor_bonus = v, 255);
    put(t3, 'Damage to attackers', () => c.gethit_dam, v => c.gethit_dam = v, 127);
    put(t3, 'Glows (light)', () => c.light_bonus, v => c.light_bonus = v, 255);
    const r = t3.insertRow(); r.insertCell().textContent = 'Speed'; r.insertCell().append(num(() => c.speed_mod, v => c.speed_mod = v, -128, 127));
    h.insertAdjacentHTML('beforeend', '<h4>Bonuses</h4>'); h.append(t3);
    cols.append(h);
    const t2 = document.createElement('table'); t2.className = 'st'; t2.innerHTML = '<tr><th>Skill</th><th>Value</th></tr>';
    SKILLS.forEach((s, z) => put(t2, s, () => c.skill[z * 6], v => { c.skill[z * 6] = v; c.skill[z * 6 + 2] = Math.max(c.skill[z * 6 + 2], v); }, 250));
    const h2 = document.createElement('div'); h2.innerHTML = '<h4>Skills (0 = doesn\'t have it)</h4>'; h2.append(t2); cols.append(h2);
    b.insertAdjacentHTML('beforeend', `<div class="note">Rank and the experience players get for killing it are worked out from these values: now ${npcPoints(c).toLocaleString()} points, ${RANK_NAMES[rankOf(npcPoints(c))]}.</div>`);
  },
  gear(b, c) {
    const g = grid2(b, 'Worn (it fights with these)');
    WEAR.forEach((w, i) => row(g, w, ipick(() => c.worn[i], v => c.worn[i] = v, { filter: t => (t[7] || 0) & WEAR_PL[i] })));   // Pick… lists what fits that slot
    const g2 = grid2(b, bit(c.flags, 10) ? 'Backpack: what it sells (merchant)' : 'Backpack (dropped when it dies)');
    const free = c.item.findIndex(v => !v);
    for (let i = 0; i < 40; i++) {
      if (!c.item[i] && i !== free) continue;
      row(g2, c.item[i] ? 'Slot ' + (i + 1) : 'Add', ipick(() => c.item[i], v => { c.item[i] = v; tplRender(); }, { filter: t => t[3] }));
    }
    const g3 = grid2(b, 'In its hand');
    row(g3, 'Carried item', ipick(() => c.citem, v => c.citem = v), 'Rarely used.');
  },
  behave(b, c) {
    const d = c.data, g = grid2(b, 'Fighting');
    row(g, 'Takes part in fights', sel([[0, 'Stays out of fights'], [1, 'Defends good people'], [-1, 'Defends evil people']], () => d[24], v => d[24] = v));
    row(g, 'Attack distance', num(() => d[93], v => d[93] = v, 0, 100), 'Warns (Warning text), then attacks anyone who comes closer than this. 0 = off.');
    row(g, 'Keyword', sel([[0, 'Normal'], [1, 'Attacks unless the keyword is said'], [2, 'Only attacks near its resting spot']], () => d[95], v => d[95] = v), 'The keyword itself is on Talk & quest.');
    row(g, 'Group', num(() => d[42], v => d[42] = v), 'NPCs with the same group number belong together.');
    const ab = document.createElement('div'); ab.className = 'ipick';
    for (let i = 43; i <= 46; i++) ab.append(num(() => d[i], v => d[i] = v));
    row(g, 'Attacks everyone but groups', ab, 'If the first is set, it attacks every character not in one of these groups.');
    row(g, 'Helps group', num(() => d[59], v => d[59] = v), 'Comes to help members of this group.');
    row(g, 'Shouts for help, code', num(() => d[52], v => d[52] = v), 'When attacked; NPCs with the same "comes to help" code come running.');
    row(g, 'Comes to help, code', num(() => d[53], v => d[53] = v));
    const g2 = grid2(b, 'Moving around');
    row(g2, 'Random walk every', num(() => Math.round(d[60] / 18), v => d[60] = v * 18, 0), 'seconds (0 = stays put). A patrol route is on its own tab.');
    row(g2, 'Random walk at most', num(() => d[73], v => d[73] = v, 0), 'tiles from its resting spot (0 = no limit).');
    row(g2, 'Resting spot', document.createTextNode(d[29] ? pos(d[29]).join(', ') : '— (set when it is placed)'), 'Where it goes back to. Move the NPC on the map to change it.');
    const g3 = grid2(b, 'Other');
    row(g3, 'Greets players', chk('Says its greeting to players who come close', () => !!d[37], on => d[37] = on ? 1 : 0));
    row(g3, 'Light', sel([[0, 'Never'], [1, 'Lights a torch when dark'], [2, 'When dark and not resting'], [3, 'When dark and fighting']], () => d[62], v => d[62] = v));
    row(g3, 'Picks up trash', num(() => d[47], v => d[47] = v), '1 = picks up and destroys garbage lying around.');
    row(g3, 'Disappears after', num(() => d[64], v => d[64] = v, 0), 'ticks (18 per second; 0 = never). For summons.');
  },
  patrol(b, c) {
    const d = c.data;
    b.insertAdjacentHTML('beforeend', '<div class="note">It walks from stop to stop and then starts again at the first one. Up to 9 stops. Leave it empty for an NPC that stays at its resting spot. A stop counts as reached within 4 tiles, so space them out. Like every NPC, it only moves while a player is near (or with "Never sleeps").</div>');
    const box = document.createElement('div'); b.append(box);
    const stops = []; for (let i = 10; i <= 18; i++) if (d[i]) stops.push(pos(d[i]));
    const save = () => { for (let i = 0; i < 9; i++) d[10 + i] = stops[i] ? stops[i][0] + stops[i][1] * 1024 : 0; };
    stops.forEach((p, i) => {
      const r = document.createElement('div'); r.className = 'stop';
      r.innerHTML = `<b style="color:var(--gold2)">${i + 1}</b>`;
      r.append(num(() => p[0], v => { p[0] = v; save(); }, 0, 1023), num(() => p[1], v => { p[1] = v; save(); }, 0, 1023));
      const a = document.createElement('div'); a.className = 'ipick';
      const mk = (t, f) => { const x = document.createElement('button'); x.className = 'sm'; x.textContent = t; x.onclick = f; a.append(x); };
      mk('Pick on map', () => pickSpot(`Click stop ${i + 1}`, t => { p[0] = t.x; p[1] = t.y; save(); }));
      if (i > 0) mk('↑', () => { [stops[i - 1], stops[i]] = [stops[i], stops[i - 1]]; save(); tplRender(); });
      mk('Remove', () => { stops.splice(i, 1); save(); tplRender(); });
      r.append(a); box.append(r);
    });
    if (stops.length < 9) {
      const add = document.createElement('button'); add.className = 'btn sec'; add.textContent = '+ Add a stop (pick on map)';
      add.onclick = () => pickSpot(`Click stop ${stops.length + 1}`, t => { stops.push([t.x, t.y]); save(); });
      b.append(add);
    }
    const g = grid2(b, 'Timing');
    row(g, 'Waits at each stop', num(() => Math.round(d[79] / 18), v => d[79] = v * 18, 0), 'seconds');
    // its chores: doors it closes, lights it keeps burning, street lights it switches
    const spots = (from, title, note, what) => {
      const g2 = grid2(b, title); b.lastChild.insertAdjacentHTML('beforebegin', `<div class="note">${note}</div>`);
      const L = []; for (let i = from; i < from + 4; i++) if (d[i]) L.push(pos(d[i]));
      const save = () => { for (let i = 0; i < 4; i++) d[from + i] = L[i] ? L[i][0] + L[i][1] * 1024 : 0; };
      L.forEach((p, i) => {
        const a = document.createElement('div'); a.className = 'ipick';
        a.append(num(() => p[0], v => { p[0] = v; save(); }, 0, 1023), num(() => p[1], v => { p[1] = v; save(); }, 0, 1023));
        const mk = (t, f) => { const x = document.createElement('button'); x.className = 'sm'; x.textContent = t; x.onclick = f; a.append(x); };
        mk('Pick on map', () => pickSpot(`Click the ${what}`, t => { p[0] = t.x; p[1] = t.y; save(); }));
        mk('Go there', () => { centerOn(p[0], p[1]); });
        mk('Remove', () => { L.splice(i, 1); save(); tplRender(); });
        row(g2, `${what[0].toUpperCase() + what.slice(1)} ${i + 1}`, a);
      });
      if (L.length < 4) {
        const add = document.createElement('button'); add.className = 'btn sec'; add.textContent = `+ Add a ${what} (pick on map)`;
        add.onclick = () => pickSpot(`Click the ${what}`, t => { L.push([t.x, t.y]); save(); });
        b.append(add);
      }
    };
    spots(20, 'Doors it closes', 'Up to 4 doors. When a door is open and nobody stands next to it, it walks over and closes it. Pick the door tile itself.', 'door');
    spots(32, 'Lights it keeps burning', 'Up to 4 torches, candles or fire bowls. When one has gone out, it walks over and lights it again. Pick the light tile itself; the spot must keep holding a light (if it is removed or moved, pick it again).', 'light');
    const g4 = grid2(b, 'Street lights');
    row(g4, 'Switches on at night, off by day', ipick(() => d[41], v => d[41] = v, { none: 'none' }), 'Every item of this kind within 8 tiles of where it is (the Janitors do this with Street Light on their rounds).');
  },
  talk(b, c) {
    const g = grid2(b, 'What it says');
    b.insertAdjacentHTML('afterbegin', '<div class="note">Write <b>%s</b> where the player\'s name goes. Its own answers to what players say, and quest steps, are on the <b>Conversations</b> tab.</div>');
    CTEXT.forEach(([i, l, h]) => row(g, l, txt(() => c.text[i], v => c.text[i] = v, 159), h));
    row(g, 'Dying words chance', num(() => c.data[48], v => c.data[48] = v, 0, 100), '% chance it says its dying words.');
    const g2 = grid2(b, 'Knowledge (answers to players\' questions)');
    row(g2, 'Knows about', sel(AREAS, () => c.data[72], v => c.data[72] = v), 'Which part of the world it can tell players about (the game\'s built-in answers).');
    row(g2, 'How much it knows', num(() => c.data[68], v => c.data[68] = v, 0), 'Higher answers harder questions.');
    row(g2, 'Talkativity', num(() => c.data[71], v => c.data[71] = v, 0));
    const g3 = grid2(b, 'Quest: bring me an item');
    row(g3, 'Wants', ipick(() => c.data[49], v => c.data[49] = v, { none: 'nothing' }), 'When a player gives it this item, it thanks them and gives the rewards below.');
    row(g3, 'Teaches the skill', sel([[0, 'nothing'], ...SKILLS.map((s, i) => [i, s])], () => c.data[50], v => c.data[50] = v));
    row(g3, 'and gives experience', num(() => c.data[51], v => c.data[51] = v, 0), 'only together with a skill');
    row(g3, 'Gives back the item', ipick(() => c.data[66], v => c.data[66] = v, { none: 'nothing' }));
  },
  conv(b, c) {
    const T = TP.talk, E = T.entries, Q = T.quests, S = T.steps, isUse = TP.kind === 'use';
    if (isUse) b.insertAdjacentHTML('beforeend', `<div class="note">What happens when a player uses this item (a portal, door, lever, chest…). The first rule whose conditions fit the player is used,
      and it <b>replaces</b> what the item normally does, unless it has the action "then the item works as usual". If no rule fits, the item works as usual.
      Example for a portal: "quest 3 is at least 5 → send the player to the lair", then "always → tell: The portal is dark."
      Try it in the server console: <span class="mono">talkuse &lt;player&gt; ${TP.x} ${TP.y}</span>. The rules belong to the tile, so they stay if you replace the item there.</div>`);
    else b.insertAdjacentHTML('beforeend', `<div class="note">What happens when a player talks to it, hands it an item, or kills something for its quests.
      For each player the first line whose trigger and conditions fit is used, so put special cases above general ones.
      <b>%s</b> = the player's name, <b>{q2}</b> = how far they are in quest 2. Quests are numbered 1-255; every player starts each at step 0, and all NPCs share them, so a quest chain can lead from one NPC to the next.
      Try it without logging in, in the server console: <span class="mono">talktest ${TP.t} &lt;player&gt; &lt;what they say&gt;</span> · <span class="mono">talkkill &lt;player&gt; &lt;template&gt;</span> · <span class="mono">quest &lt;player&gt;</span>.</div>`);
    const qopts = (cur) => {   // the named quests, a few free numbers after them, and the one in use
      const named = Object.keys(Q).map(Number).filter(n => Q[n]), top = Math.max(0, ...named);
      const ns = new Set([...named, ...Array.from({ length: 5 }, (_, i) => top + 1 + i)].filter(n => n >= 1 && n <= 255));
      for (const e2 of E) { for (const x of e2.conds) if (x.n) ns.add(+x.n); for (const x of e2.acts) if (x.n) ns.add(+x.n); }
      return [...ns].sort((a, b2) => a - b2).map(n => [n, Q[n] ? `${n} · ${Q[n]}` : `${n} · (unnamed)`]);
    };
    const OPN = [['=', 'is'], ['!=', 'is not'], ['<', 'is below'], ['>', 'is above'], ['<=', 'is at most'], ['>=', 'is at least']];
    const selS = (opts, get, set) => { const s = document.createElement('select'); s.innerHTML = opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join(''); s.value = get(); s.onchange = () => set(s.value); return s; };
    const line = (items) => { const d = document.createElement('div'); d.className = 'ipick'; d.style.margin = '4px 0'; items.forEach(i => d.append(typeof i === 'string' ? document.createTextNode(i) : i)); return d; };
    const xb = (f) => { const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.onclick = () => { f(); tplRender(); }; return x; };
    const areaIn = (get, set) => { const i = txt(get, set, 60); i.setAttribute('list', 'areanames'); i.placeholder = 'part of an area name, e.g. Kwai'; i.style.width = '260px'; return i; };
    if (!$('#areanames')) { const dl = document.createElement('datalist'); dl.id = 'areanames'; dl.innerHTML = [...new Set(info.areas.map(a => a[4]))].sort().map(n => `<option value="${esc(n)}">`).join(''); document.body.append(dl); }
    const npcPick = (anchor, done) => {   // choose an NPC (fills its name)
      const p = $('#ipop'), r = anchor.getBoundingClientRect();
      p.style.display = 'flex'; p.style.left = Math.min(window.innerWidth - 350, r.left) + 'px'; p.style.top = Math.min(window.innerHeight - 390, r.bottom + 4) + 'px';
      const q = p.querySelector('input'), lst = p.querySelector('.lst'); q.value = ''; q.placeholder = 'Search an NPC by name or number';
      const fillL = () => {
        const s = q.value.trim().toLowerCase(), seen = new Set();
        const items = (pal.npcs || []).filter(t => (!s || t[1].toLowerCase().includes(s) || String(t[0]) === s) && !seen.has(t[1]) && seen.add(t[1])).slice(0, 80);
        lst.innerHTML = '';
        for (const t of items) {
          const e = document.createElement('div'); e.className = 'r'; e.append(thumb(t[2], 26));
          const a = document.createElement('span'); a.textContent = t[1]; e.append(a);
          const n2 = document.createElement('span'); n2.className = 'n'; n2.textContent = t[3]; e.append(n2);
          e.onmousedown = ev => { ev.preventDefault(); p.style.display = 'none'; done(t); };
          lst.append(e);
        }
      };
      q.oninput = fillL; fillL(); setTimeout(() => q.focus(), 0);
    };
    E.forEach((e, k) => {
      const card = document.createElement('div'); card.className = 'note'; card.style.cssText = 'margin:12px 0;color:var(--text)';
      const hd = document.createElement('div'); hd.className = 'ipick'; hd.innerHTML = `<b style="color:var(--gold2)">${k + 1}.</b>`;
      if (isUse) { e.when = 'use'; hd.insertAdjacentHTML('beforeend', '<span style="flex:1">When a player uses it</span>'); }
      else hd.append(selS([['say', 'When the player says'], ['near', 'When a player comes close'], ['give', 'When the player gives it'], ['money', 'When the player gives money'], ['kill', 'When the player kills']], () => e.when, v => { e.when = v; if (v === 'money' && !e.item) e.item = 100; tplRender(); }));
      if (e.when === 'say') { const w = txt(() => e.words, v => e.words = v, 200); w.placeholder = 'ring*   or   hello|hi'; w.style.flex = '1'; hd.append(w); }
      else if (e.when === 'kill') {
        const w = txt(() => e.words, v => e.words = v, 200); w.placeholder = 'NPC name (Spider*, Ghost|Skeleton) or #123,124'; w.style.flex = '1'; hd.append(w);
        const pk = document.createElement('button'); pk.className = 'sm'; pk.textContent = 'Pick NPC…'; pk.onclick = () => npcPick(pk, t => { e.words = e.words && !e.words.startsWith('#') ? e.words + '|' + t[1] : t[1]; tplRender(); }); hd.append(pk);
      }
      else if (e.when === 'money') { hd.append(' at least ', num(() => e.item || 1, v => e.item = v, 1), ' silver (100 = 1 gold)'); }
      else if (e.when === 'near') hd.insertAdjacentHTML('beforeend', '<span class="hint" style="flex:1">once per player, at most every 30 seconds</span>');
      else if (!isUse) hd.append(ipick(() => e.item, v => e.item = v));
      const sp = document.createElement('span'); sp.style.flex = e.when === 'give' ? '1' : '0'; hd.append(sp);
      const mk = (t, f, tip) => { const x = document.createElement('button'); x.className = 'sm'; x.textContent = t; x.title = tip || ''; x.onclick = () => { f(); tplRender(); }; hd.append(x); };
      if (k > 0) mk('↑', () => { [E[k - 1], E[k]] = [E[k], E[k - 1]]; }, 'Move up (checked earlier)');
      if (k < E.length - 1) mk('↓', () => { [E[k + 1], E[k]] = [E[k], E[k + 1]]; }, 'Move down');
      mk('Copy', () => E.splice(k + 1, 0, JSON.parse(JSON.stringify(e))), 'Duplicate this line');
      mk('By class', () => {    // three copies of this line, one for each class group, to give each its own reward
        const cp = CLASS_OPTS.slice(0, 3).map(([c]) => { const x = JSON.parse(JSON.stringify(e)); x.conds = x.conds.filter(q => q.type !== 'class'); x.conds.push({ type: 'class', not: false, c }); return x; });
        E.splice(k, 1, ...cp); toast('Three lines now, one for each class group: change what each one gives (teach skill / give an item).');
      }, 'Split this line into three, one for each class group (Templars, Mercenaries and Seyan\'Du, Harakim), to give each class its own reward');
      mk('Delete', () => { if (confirm('Delete this line?')) E.splice(k, 1); });
      card.append(hd);
      if (e.when === 'say') card.insertAdjacentHTML('beforeend', '<div class="hint">Every word must be in what they say. a|b = either word, ring* = ring, rings, ringmaster…</div>');
      if (e.when === 'near') card.insertAdjacentHTML('beforeend', '<div class="hint">Replaces its normal greeting when the conditions fit (Apply turns on "Greets players" for it). If no line fits, it says its normal greeting.</div>');
      if (e.when === 'money') card.insertAdjacentHTML('beforeend', '<div class="hint">Players hand money over by holding gold on the mouse and giving it to the NPC. With a line that fits, it keeps the money; otherwise it gives it back. Put bigger amounts above smaller ones.</div>');
      if (e.when === 'kill') card.insertAdjacentHTML('beforeend', '<div class="hint">Counts for the player who kills it (or whose companion does) and their group members who can see them, each only if the conditions fit them. Use a quest step as the condition so it only counts while that quest is active.</div>');
      const h = (t) => { const d = document.createElement('div'); d.className = 'lb'; d.style.cssText = 'margin-top:10px;color:var(--dim)'; d.textContent = t; card.append(d); };
      h('Only if');
      e.conds.forEach((cd, i) => {
        const ty = selS([['quest', 'quest step'], ['has', 'the player carries'], ['hasnot', 'the player does not carry'], ['rank', 'the player\'s rank'], ['skill', 'the player\'s skill'], ['gold', 'the player\'s money (silver)'], ['done', 'times the player did an item quest'], ['class', 'the player\'s class'], ['area', e.when === 'kill' ? 'it dies in the area' : 'the player is in the area']], () => cd.type,
          v => { e.conds[i] = v === 'quest' ? { type: v, n: 1, op: '=', v: 0 } : v === 'rank' ? { type: v, op: '<=', v: 1 } : v === 'skill' ? { type: v, n: 12, op: '>', v: 0 } : v === 'gold' ? { type: v, op: '>=', v: 100 } : v === 'done' ? { type: v, t: (TP && TP.kind === 'npc' ? +TP.t : 1), op: '>=', v: 1 } : v === 'class' ? { type: v, not: false, c: CLASS_OPTS[0][0] } : v === 'area' ? { type: v, s: '' } : { type: v, t: 0 }; tplRender(); });
        const parts = [ty];
        if (cd.type === 'quest') parts.push(sel(qopts(), () => cd.n, v => cd.n = v), selS(OPN, () => cd.op, v => cd.op = v), num(() => cd.v, v => cd.v = v, 0, 65535));
        else if (cd.type === 'rank') { parts.push(selS(OPN, () => cd.op, v => cd.op = v), sel(RANK_NAMES.map((n2, i2) => [i2, `${i2} · ${n2}`]), () => cd.v, v => cd.v = v)); }
        else if (cd.type === 'skill') parts.push(sel(SKILLS.map((s2, i2) => [i2, s2]), () => cd.n, v => cd.n = v), selS(OPN, () => cd.op, v => cd.op = v), num(() => cd.v, v => cd.v = v, 0, 255), '(0 = doesn\'t know it)');
        else if (cd.type === 'gold') parts.push(selS(OPN, () => cd.op, v => cd.op = v), num(() => cd.v, v => cd.v = v, 0));
        else if (cd.type === 'area') parts.push(areaIn(() => cd.s, v => cd.s = v));
        else if (cd.type === 'done') parts.push('item quest of template', num(() => cd.t, v => cd.t = v, 1, 65535), selS(OPN, () => cd.op, v => cd.op = v), num(() => cd.v, v => cd.v = v, 0, 255), 'times');
        else if (cd.type === 'class') parts.push(selS([['is', 'is'], ['not', 'is not']], () => cd.not ? 'not' : 'is', v => cd.not = v === 'not'), classChips(() => cd.c, v => { cd.c = v; tplRender(); }));
        else parts.push(ipick(() => cd.t, v => cd.t = v));
        parts.push(xb(() => e.conds.splice(i, 1)));
        card.append(line(parts));
      });
      if (!e.conds.length) card.insertAdjacentHTML('beforeend', '<div class="hint">always</div>');
      const ac = document.createElement('button'); ac.className = 'sm'; ac.textContent = '+ condition'; ac.onclick = () => { e.conds.push({ type: 'quest', n: 1, op: '=', v: 0 }); tplRender(); }; card.append(ac);
      h(e.when === 'kill' || isUse ? 'Message to the player (each line in turn)' : 'It answers aloud (each line is said in turn)');
      const ta = txt(() => e.answers.join('\n'), v => e.answers = v.split('\n'), 4000, true); ta.style.height = '64px'; card.append(ta);
      h('Then');
      e.acts.forEach((a, i) => {
        const ty = selS([['set', 'set quest step'], ['add', 'add to quest step'], ['item', 'give an item'], ['exp', 'give experience'], ['gold', 'give money (silver)'],
          ['luck', 'give luck'], ['skill', 'teach a skill'], ['take', 'take an item from the player'], ['keep', 'keep the item they gave'],
          ['takegold', 'take money from the player'], ['cast', 'cast a spell on the player'],
          ['tell', 'tell the player'], ['announce', 'announce to everyone'], ['teleport', 'send the player to'], ['pass', 'then the item works as usual']],
          () => a.type, v => { e.acts[i] = v === 'set' || v === 'add' ? { type: v, n: 1, v: 1 } : v === 'keep' || v === 'pass' ? { type: v } : v === 'tell' || v === 'announce' ? { type: v, s: '' } : v === 'teleport' ? { type: v, x: 512, y: 512 } : v === 'cast' ? { type: v, s: 'bless', v: 30 } : { type: v, v: 0 }; tplRender(); });
        const parts = [ty];
        if (a.type === 'set' || a.type === 'add') parts.push(sel(qopts(), () => a.n, v => a.n = v), a.type === 'set' ? ' to ' : ' + ', num(() => a.v, v => a.v = v, a.type === 'add' ? -65535 : 0, 65535));
        else if (a.type === 'item' || a.type === 'take') parts.push(ipick(() => a.v, v => a.v = v));
        else if (a.type === 'exp' || a.type === 'gold' || a.type === 'luck' || a.type === 'takegold') parts.push(num(() => a.v, v => a.v = v, a.type === 'luck' ? -1000 : 0), a.type === 'gold' || a.type === 'takegold' ? ' silver' : '');
        else if (a.type === 'cast') parts.push(selS([['bless', 'Bless'], ['protect', 'Protect'], ['enhance', 'Enhance Weapon'], ['mshield', 'Magic Shield'], ['light', 'Light'], ['heal', 'Heal']], () => a.s, v => a.s = v),
          ' power ', num(() => a.v, v => a.v = v, 1, 500), '(the game lowers it to what the player can take)');
        else if (a.type === 'skill') parts.push(sel(SKILLS.map((s2, i2) => [i2, s2]), () => a.v, v => a.v = v));
        else if (a.type === 'tell' || a.type === 'announce') { const t2 = txt(() => a.s, v => a.s = v, 300); t2.style.flex = '1'; t2.placeholder = a.type === 'announce' ? '%s has slain Argha the Thief!' : 'only the player sees this'; parts.push(t2); }
        else if (a.type === 'teleport') {
          parts.push(num(() => a.x, v => a.x = v, 1, 1022), num(() => a.y, v => a.y = v, 1, 1022));
          const pk = document.createElement('button'); pk.className = 'sm'; pk.textContent = 'Pick on map';
          pk.onclick = () => pickSpot('Click where the player should be sent', t => { a.x = t.x; a.y = t.y; }); parts.push(pk);
        }
        parts.push(xb(() => e.acts.splice(i, 1)));
        card.append(line(parts));
      });
      const aa = document.createElement('button'); aa.className = 'sm'; aa.textContent = '+ action'; aa.onclick = () => { e.acts.push({ type: 'set', n: 1, v: 1 }); tplRender(); }; card.append(aa);
      if (e.when === 'give' && !e.acts.some(a => a.type === 'keep')) card.insertAdjacentHTML('beforeend', '<div class="hint">It hands the item back unless "keep the item they gave" is among the actions.</div>');
      b.append(card);
    });
    const bar = document.createElement('div'); bar.className = 'ipick'; bar.style.gap = '10px';
    const add = document.createElement('button'); add.className = 'btn sec'; add.textContent = '+ Add a line';
    add.onclick = () => { E.push({ when: isUse ? 'use' : 'say', words: '', item: 0, conds: [], answers: [''], acts: [] }); tplRender(); };
    const kc = document.createElement('button'); kc.className = 'btn sec'; kc.textContent = '+ Kill counter…'; kc.title = '"Kill 5 spiders in Kwai Hall": makes the two lines that count the kills';
    bar.append(add); if (!isUse) bar.append(kc); b.append(bar);
    // the kill counter helper
    const kbox = document.createElement('div'); kbox.className = 'note'; kbox.style.display = 'none'; b.append(kbox);
    kc.onclick = () => {
      kbox.style.display = kbox.style.display === 'none' ? '' : 'none'; if (kbox.style.display === 'none') return;
      const K = { name: '', area: '', count: 5, quest: 1, step: 1, counter: 2, next: 2 };
      kbox.innerHTML = '<b style="color:var(--gold2)">Kill counter</b> · counts kills while a quest is at a step, then moves the quest on<div class="grid2" style="margin-top:8px"></div>';
      const g2 = kbox.querySelector('.grid2');
      const nm = txt(() => K.name, v => K.name = v, 200); nm.placeholder = 'Spider*  or  Ghost|Skeleton';
      const pk = document.createElement('button'); pk.className = 'sm'; pk.textContent = 'Pick NPC…'; pk.onclick = () => npcPick(pk, t => { K.name = K.name ? K.name + '|' + t[1] : t[1]; nm.value = K.name; });
      row(g2, 'Kill', line([nm, pk]));
      row(g2, 'In the area (optional)', areaIn(() => K.area, v => K.area = v));
      row(g2, 'How many', num(() => K.count, v => K.count = v, 1, 1000));
      row(g2, 'While quest', line([sel(qopts(), () => K.quest, v => K.quest = v), ' is at step ', num(() => K.step, v => K.step = v, 0, 65535)]));
      row(g2, 'Count them in quest', sel(qopts(), () => K.counter, v => K.counter = v), 'A quest number of its own, used only as the counter (shown with {q' + 'N} in messages).');
      row(g2, 'Then set the quest to step', num(() => K.next, v => K.next = v, 0, 65535), 'Reward the player when they come back: a line for that step.');
      const go = document.createElement('button'); go.className = 'btn pri'; go.textContent = 'Add the two lines';
      go.onclick = () => {
        if (!K.name.trim()) return toast('Which NPC should be killed?', true);
        if (K.counter === K.quest) return toast('The counter needs a quest number of its own.', true);
        const conds = [{ type: 'quest', n: K.quest, op: '=', v: K.step }]; if (K.area.trim()) conds.push({ type: 'area', s: K.area.trim() });
        const what = K.name.split('|')[0].replace('*', '');
        E.push({ when: 'kill', words: K.name, item: 0, conds: [...conds, { type: 'quest', n: K.counter, op: '>=', v: K.count - 1 }], answers: [`${what}: ${K.count}/${K.count}. Done! Return to ${c.name}.`],
          acts: [{ type: 'set', n: K.counter, v: K.count }, { type: 'set', n: K.quest, v: K.next }] });
        E.push({ when: 'kill', words: K.name, item: 0, conds: JSON.parse(JSON.stringify(conds)), answers: [`${what}: {q${K.counter}}/${K.count}`], acts: [{ type: 'add', n: K.counter, v: 1 }] });
        if (!Q[K.counter]) Q[K.counter] = (Q[K.quest] || 'Quest ' + K.quest) + ' (count)';
        tplRender(); toast('Added: the last kill (above) and the counting line (below). Press Apply to keep them.');
      };
      kbox.append(go);
    };
    // quest names and journal steps
    const h4 = document.createElement('h4'); h4.textContent = 'Quests (shared by all NPCs) · the player sees the step texts with #journal'; b.append(h4);
    const shown = new Set(Object.keys(Q).map(Number).filter(n => Q[n]).concat(Object.keys(S).map(Number).filter(n => S[n] && S[n].length)));
    shown.add(Math.max(0, ...shown) + 1);
    for (const i of [...shown].sort((a, b2) => a - b2)) {
      if (i < 1 || i > 255) continue;
      const box = document.createElement('div'); box.className = 'note'; box.style.margin = '6px 0';
      const nmI = txt(() => Q[i] || '', v => { if (v.trim()) Q[i] = v; else delete Q[i]; }, 59); nmI.placeholder = 'name, e.g. The lost ring'; nmI.style.flex = '1';
      box.append(line([`Quest ${i} `, nmI]));
      (S[i] || []).forEach((st, j) => {
        const tx = txt(() => st[1], v => st[1] = v, 300); tx.style.flex = '1'; tx.placeholder = 'what the journal says at this step';
        box.append(line(['  step ', num(() => st[0], v => st[0] = v, 0, 65535), tx, xb(() => S[i].splice(j, 1))]));
      });
      const as = document.createElement('button'); as.className = 'sm'; as.textContent = '+ journal step';
      as.onclick = () => { (S[i] = S[i] || []).push([(S[i] && S[i].length ? Math.max(...S[i].map(x => x[0])) : 0) + 1, '']); tplRender(); };
      box.append(as); b.append(box);
    }
  },
  adv(b, c) {
    b.insertAdjacentHTML('beforeend', '<div class="note">Every driver value of the template. The other tabs set the usual ones; these are for special NPCs (data 0-9 depend on the special driver).</div>');
    const g = document.createElement('div'); g.className = 'dgrid'; b.append(g);
    for (let i = 0; i < 100; i++) {
      if (i === 99) continue;
      const l = document.createElement('label'); l.innerHTML = `<span>${i} · ${esc(DATA_NAMES[i] || '')}</span>`;
      l.append(num(() => c.data[i], v => c.data[i] = v)); g.append(l);
    }
  },
};

// ---- item tabs
const ITEM_TABS = {
  general(b, c) {
    const g = grid2(b);
    row(g, 'Name', txt(() => c.name, v => { const same = c.reference === c.name.toLowerCase(); c.name = v; if (same) c.reference = v.toLowerCase(); }, 39));
    row(g, 'Reference', txt(() => c.reference, v => c.reference = v, 39), 'Used in sentences ("a pair of boots").');
    row(g, 'Description', txt(() => c.description, v => c.description = v, 199, true), 'What players read when they look at it.');
    for (const k of [0, 1]) {
      const sp = document.createElement('div'); sp.className = 'ipick'; const th = thumb(c.sprite[k], 48);
      sp.append(num(() => c.sprite[k], v => { c.sprite[k] = v; th.dataset.spr = v; paintThumb(th); }, 0, 65535), th);
      row(g, k ? 'Look when on/active' : 'Look', sp, k ? 'For doors, torches and the like (0 = same).' : '');
    }
    const val = document.createElement('div'); val.className = 'ipick';
    const vg = num(() => Math.floor(c.value / 100), v => c.value = v * 100 + c.value % 100, 0), vs = num(() => c.value % 100, v => c.value = Math.floor(c.value / 100) * 100 + v, 0, 99);
    const bd = document.createElement('table'); bd.className = 'vprice';
    const money = n => { const g = Math.floor(n / 100), sv = n % 100; return g ? g + 'g' + (sv ? ' ' + sv + 's' : '') : sv + 's'; };
    const paint = () => {      // svr_do.c barter(): a merchant sells for 4x the value and buys for 1/4, Bartering brings both to the value at 150
      const v = Math.max(0, Math.round(+vg.value || 0)) * 100 + Math.min(99, Math.max(0, Math.round(+vs.value || 0)));
      const sell = b => Math.max(v, v * 4 - Math.trunc(v * b / 50)), buy = b => Math.min(v, Math.trunc(v / 4) + Math.trunc(v * b / 200));
      bd.innerHTML = '<tr><th>Bartering</th><th>Player pays</th><th>Merchant pays</th></tr>' +
        [0, 50, 100, 150].map(b => `<tr><td>${b}${b === 150 ? '+' : ''}</td><td>${money(sell(b))}</td><td>${money(buy(b))}</td></tr>`).join('');
    };
    vg.addEventListener('input', paint); vs.addEventListener('input', paint); paint();
    val.append(vg, document.createTextNode(' gold '), vs, document.createTextNode(' silver'), bd);
    row(g, 'Value', val, 'The base price. Merchants sell for 4x and buy for a quarter; Bartering 150 brings both to the value. A merchant\'s own "Sells at / Pays" % (Merchants tab) changes it further; a stack counts each piece.');
    row(g, 'Min. rank to wear', num(() => c.min_rank, v => c.min_rank = v, 0, 127));
    row(g, 'Driver', num(() => c.driver, v => c.driver = v, 0, 255), 'The special code it runs when used (6 = portal, 1 = door, …). Its values are on Advanced.');
    for (const [title, fl] of ITEM_FLAGS) { const g2 = grid2(b, title); row(g2, '', chks(fl.map(([bt, l]) => chk(l, () => bit(c.flags, bt), on => c.flags = setBit(c.flags, bt, on))))); }
    const g3 = grid2(b, 'Worn on');
    row(g3, '', chks(PLACES.map(([v, l]) => chk(l, () => !!(c.placement & v), on => c.placement = on ? c.placement | v : c.placement & ~v))));
  },
  stats(b, c) {
    // a drink (used up when used, not worn): use_driver.c adds HP / End / Mana of the first column once, then, if it has a
    // duration, skill_driver.c spell_from_item() makes a spell of the second column (attributes, skills, armor, weapon,
    // max HP / End / Mana) for that long. The first column of attributes and skills does nothing for a drink.
    const drink = bit(c.flags, 21) && !c.placement;
    if (drink) {
      b.insertAdjacentHTML('beforeend', '<div class="note"><b>A drink</b> (used up when used, not worn). <b>Right away</b>: Hit points, Endurance and Mana there are given back once when it is drunk (999 = all of it; negative hurts). <b>While it lasts</b>: everything there (Hit points / Endurance / Mana: more maximum) is a spell on the player for the <b>Lasts</b> time below (0 = no spell, only the right-away part). The right-away column of attributes and skills does nothing for a drink. <b>Needed</b>: what the player must have <i>right now</i> (with his gear and spells) to drink it: a skill also has to be learned.</div>');
      const g = grid2(b), sec = document.createElement('span'); sec.className = 'hint'; sec.style.marginLeft = '8px';
      const show = () => { const t = c.duration / 18; sec.textContent = !c.duration ? 'no spell' : t < 60 ? Math.round(t) + ' seconds' : t < 3600 ? (t / 60).toFixed(t % 60 ? 1 : 0) + ' minutes' : (t / 3600).toFixed(1) + ' hours'; };
      const d = document.createElement('div'); d.className = 'ipick';
      const n = num(() => c.duration, v => { c.duration = v; show(); }, 0); n.addEventListener('input', () => { c.duration = Math.max(0, Math.round(+n.value || 0)); show(); });
      d.append(n, document.createTextNode(' ticks'), sec); show();
      row(g, 'Lasts', d, '18 ticks = 1 second: 1080 = 1 minute, 10800 = 10 minutes. Only one spell of the same kind at a time (Advanced: data 1).');
    } else b.insertAdjacentHTML('beforeend', '<div class="note"><b>When worn</b> adds to the player while worn (or a spell while it lasts), <b>When active</b> while it is turned on, <b>Needed</b> is what the player must have to wear or use it.</div>');
    const H = drink ? ['Right away', 'While it lasts', 'Needed'] : ['When worn', 'When active', 'Needed'];
    const cols = document.createElement('div'); cols.className = 'cols'; b.append(cols);
    const mk = () => { const t = document.createElement('table'); t.className = 'st'; t.innerHTML = `<tr><th></th><th>${H[0]}</th><th>${H[1]}</th><th>${H[2]}</th></tr>`; return t; };
    const put3 = (t, name, arr, base, lo, hi, inert) => { const r = t.insertRow(); r.insertCell().textContent = name; for (let k = 0; k < 3; k++) { const i = num(() => arr[base + k], v => arr[base + k] = v, lo, hi); if (k === 0 && inert && drink) { i.style.opacity = '.35'; i.title = 'Does nothing for a drink'; } r.insertCell().append(i); } };
    const t1 = mk();
    ATTRS.forEach((a, z) => put3(t1, a, c.attrib, z * 3, -128, 127, true));
    put3(t1, 'Hit points', c.hp, 0, -32768, 32767); put3(t1, 'Endurance', c.end, 0, -32768, 32767); put3(t1, 'Mana', c.mana, 0, -32768, 32767);
    const t3 = document.createElement('table'); t3.className = 'st'; t3.innerHTML = `<tr><th></th><th>${drink ? 'Right away' : 'Normal'}</th><th>${drink ? 'While it lasts' : 'Active'}</th></tr>`;
    const put2 = (name, arr, lo, hi) => { const r = t3.insertRow(); r.insertCell().textContent = name; for (let k = 0; k < 2; k++) { const i = num(() => arr[k], v => arr[k] = v, lo, hi); if (k === 0 && drink) { i.style.opacity = '.35'; i.title = 'Does nothing for a drink'; } r.insertCell().append(i); } };
    put2('Armor value', c.armor, -128, 127); put2('Weapon value', c.weapon, -128, 127); put2('Light', c.light, -32768, 32767); put2('Damage to attackers', c.gethit_dam, -128, 127);
    // MyV2 (Nov 27): speed bonuses, four signed nibbles in speedb (-8..+7 steps on the game's speed table, + = faster)
    const t4 = document.createElement('table'); t4.className = 'st'; t4.innerHTML = '<tr><th></th><th>Steps</th></tr>';
    if (!Array.isArray(c.speedb)) c.speedb = [0, 0, 0];
    const nibGet = k => { const v = (c.speedb[k >> 1] >> ((k & 1) * 4)) & 15; return v >= 8 ? v - 16 : v; };
    const nibSet = (k, v) => { v = Math.max(-8, Math.min(7, Math.round(+v || 0))) & 15; const sh = (k & 1) * 4; c.speedb[k >> 1] = (c.speedb[k >> 1] & ~(15 << sh) & 255) | (v << sh); };
    [['Speed (all)', 'Moving, attacking and casting'], ['Move speed', 'Walking, turning, picking up, using, giving'], ['Attack speed', 'Melee blows'], ['Cast speed', 'Spells and skills']].forEach(([name, tip], k) => {
      const r = t4.insertRow(); const l = r.insertCell(); l.textContent = name; l.title = tip; r.insertCell().append(num(() => nibGet(k), v => nibSet(k, v), -8, 7)); });
    const h = document.createElement('div'); h.innerHTML = '<h4>Attributes</h4>'; h.append(t1); h.insertAdjacentHTML('beforeend', '<h4>Armor, weapon, light</h4>'); h.append(t3);
    h.insertAdjacentHTML('beforeend', '<h4>Speed</h4><div class="hint">Steps on the speed table, + is faster. The speed mode (slow / normal / fast) is about 2 steps.</div>'); h.append(t4); cols.append(h);
    const t2 = mk(); SKILLS.forEach((s, z) => put3(t2, s, c.skill, z * 3, -128, 127, true));
    const h2 = document.createElement('div'); h2.innerHTML = '<h4>Skills</h4>'; h2.append(t2);
    const t5 = document.createElement('table'); t5.className = 'st'; t5.innerHTML = `<tr><th></th><th>${H[0]}</th><th>${H[1]}</th><th>Limit</th></tr>`;
    STATS.forEach(([name, max, tip], k) => {
      const r = t5.insertRow(); const l = r.insertCell(); l.textContent = name === 'Damage Bonus' ? name : name + ' %'; l.title = tip;
      if (k < STATN) for (let a = 0; a < 2; a++) {
        const i = num(() => c.skill[(STAT0 + k) * 3 + a], v => c.skill[(STAT0 + k) * 3 + a] = v, -128, 127); if (a === 0 && drink) { i.style.opacity = '.35'; i.title = 'Does nothing for a drink'; } r.insertCell().append(i);
      } else { const at = (STAT0 + k - STATN) * 3 + 2, d = r.insertCell(); d.colSpan = 2; d.append(num(() => c.skill[at], v => c.skill[at] = v, -128, 127)); d.title = 'the same worn and active'; }
      const m = r.insertCell(); m.textContent = max; m.className = 'hint'; m.title = 'the most a character can have from everything together';
    });
    h.insertAdjacentHTML('beforeend', '<h4>Bonus stats</h4><div class="hint">In percent. Hold the mouse over a name to see what it does. They show in the game, but fights, spells and potions don\'t use them yet.</div>'); h.append(t5);
    cols.append(h2);
  },
  adv(b, c) {
    const g = grid2(b);
    row(g, 'Lasts (inactive)', num(() => c.max_age[0], v => c.max_age[0] = v, 0), 'ticks before it decays (18 per second; 0 = forever)');
    row(g, 'Lasts (active)', num(() => c.max_age[1], v => c.max_age[1] = v, 0));
    row(g, 'Max damage', num(() => c.max_damage, v => c.max_damage = v, 0), 'how much it can take before it breaks (0 = never)');
    row(g, 'Duration', num(() => c.duration, v => c.duration = v, 0), 'of a spell or an effect');
    row(g, 'Cost', num(() => c.cost, v => c.cost = v, 0)); row(g, 'Power', num(() => c.power, v => c.power = v, 0));
    row(g, 'Changes the player\'s look', num(() => c.sprite_override, v => c.sprite_override = v, 0, 65535), 'sprite (potions, costumes)');
    row(g, 'Animation', (() => { const d = document.createElement('div'); d.className = 'ipick'; d.append(num(() => c.status[0], v => c.status[0] = v, 0, 255), num(() => c.status[1], v => c.status[1] = v, 0, 255)); return d; })(), '0/1 still, 16 = 4-frame loop …');
    const h = document.createElement('h4'); h.textContent = `Driver values (driver ${c.driver})`; b.append(h);
    const dg = document.createElement('div'); dg.className = 'dgrid'; b.append(dg);
    for (let i = 0; i < 10; i++) { const l = document.createElement('label'); l.innerHTML = `<span>data ${i}${c.driver === 6 && i < 2 ? (i ? ' · portal y' : ' · portal x') : ''}</span>`; l.append(num(() => c.data[i], v => c.data[i] = v)); dg.append(l); }
  },
};

// ---------------------------------------------------------------- the Items page: every item template
let IL = null;                                  // the list from /api/itemlist
const IV = { q: '', kind: 'take', sort: 'name', dir: 1, shown: 150, view: 'items' };
try { Object.assign(IV, JSON.parse(localStorage.getItem('myv2.items') || '{}'), { shown: 150 }); } catch (e) {}
function itemKind(r) {
  const f = r.flags;
  if (bit(f, 3)) return ['Money', 'other'];
  const ws = weaponSkill(f);
  if (ws >= 0) return ['Weapon · ' + SKILLS[ws], 'weapon'];
  const pl = PLACES.filter(([v]) => r.placement & v).map(([, l]) => l);
  if (r.placement & 4096) return ['Ring', 'jewel'];
  if (r.placement & 2) return ['Amulet', 'jewel'];
  if (bit(f, 8)) return ['Armor' + (pl.length ? ' · ' + pl.join(', ') : ''), 'armor'];
  if (pl.length) return ['Worn · ' + pl.join(', '), 'armor'];
  if (bit(f, 21)) return ['Used up when used', 'use'];
  if (bit(f, 2)) return ['Item', 'other'];
  return ['On the map (can\'t pick up)', 'map'];
}
const ITEM_KINDS = [['take', 'Everything players can pick up'], ['weapon', 'Weapons'], ['armor', 'Armor and worn things'], ['jewel', 'Rings and amulets'],
  ['use', 'Used up when used (potions…)'], ['quest', 'Quest items'], ['other', 'Other items'], ['map', 'On the map (doors, chests, lamps…)'], ['made', 'Made with the editor'], ['all', 'Everything']];
async function itemsLoad() {
  const el = $('#ip'); if (!IL) el.innerHTML = '<div class="empty">Loading…</div>';
  const r = await api('/api/itemlist');
  if (r.error) { el.innerHTML = ''; return toast(r.error, true); }
  IL = r; IL.forEach(x => { [x.kname, x.kind] = itemKind(x); });
  if (IV.view === 'recipes' && !RC) { const rr = await api('/api/recipes'); RC = (rr.recipes || []).map(x => ({ ...x })); RC0 = JSON.stringify(RC); }
  itemsRender();
}
function itemsSave() { try { localStorage.setItem('myv2.items', JSON.stringify({ kind: IV.kind, sort: IV.sort, dir: IV.dir, view: IV.view })); } catch (e) {} }
function itemsTop(el) {     // Items | Recipes
  const sw = document.createElement('div'); sw.className = 'seg md'; sw.style.cssText = 'margin:0 0 12px;width:260px';
  sw.innerHTML = `<button data-v="items" class="${IV.view === 'items' ? 'on' : ''}">Items</button><button data-v="recipes" class="${IV.view === 'recipes' ? 'on' : ''}">Recipes${rcDirty() ? ' •' : ''}</button>`;
  sw.querySelectorAll('button').forEach(b => b.onclick = async () => {
    if (IV.view === b.dataset.v) return;
    IV.view = b.dataset.v; itemsSave();
    if (IV.view === 'recipes' && !RC) { const rr = await api('/api/recipes'); RC = (rr.recipes || []).map(x => ({ ...x })); RC0 = JSON.stringify(RC); }
    itemsRender();
  });
  el.appendChild(sw);
}
function itemsRender() {
  const el = $('#ip'), ro = RO(); el.innerHTML = '';
  itemsTop(el);
  if (IV.view === 'recipes') return recipesRender(el);
  const box = document.createElement('div'); box.className = 'box'; el.appendChild(box);
  box.innerHTML = `<div class="qhd"><h3>Items · every item template</h3><button class="btn sec inew" ${ro ? 'disabled' : ''}>+ New item</button></div>
    <div class="hint">An item template is the base every copy of an item is made from. Click one to edit it: <b>Apply</b> changes the template and, if you leave the box ticked, the copies that already exist (on the map, with NPCs and with players), wherever they still have the template's old value (what a copy changed itself stays). <b>Copy</b> makes a new item from one (a stronger version, a new quest item). ${info.running ? (ro ? '<b style="color:var(--bad)">The game is running without live editing: editing is off.</b>' : 'Changes go into the running game at once.') : 'Then <b>Save to the game</b> on the Map page.'}</div>
    <div class="ifilt"><input type="search" class="iq" placeholder="Search a name or number"><select class="ik">${ITEM_KINDS.map(([k, l]) => `<option value="${k}" ${k === IV.kind ? 'selected' : ''}>${l}</option>`).join('')}</select><span class="hint ic" style="margin:0"></span></div>`;
  const q = box.querySelector('.iq'); q.value = IV.q;
  q.oninput = () => { IV.q = q.value; IV.shown = 150; fill(); };
  box.querySelector('.ik').onchange = e => { IV.kind = e.target.value; IV.shown = 150; itemsSave(); fill(); };
  box.querySelector('.inew').onclick = itemNew;
  const sc = document.createElement('div'); sc.className = 'qscroll'; box.appendChild(sc);
  const tb = document.createElement('table'); tb.className = 'qtab'; sc.appendChild(tb);
  const COLS = [['', ''], ['t', '#'], ['name', 'Name'], ['kname', 'Kind'], ['min_rank', 'Min. rank'], ['value', 'Value'], ['weapon', 'Weapon'], ['armor', 'Armor'], ['copies', 'Copies: map · NPCs · players'], ['', '']];
  tb.innerHTML = '<thead><tr>' + COLS.map(([k, l]) => `<th class="${k ? 'so' : ''} ${k && k === IV.sort ? 'by' : ''}" data-k="${k}">${l}${k && k === IV.sort ? (IV.dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('') + '</tr></thead>';
  tb.querySelectorAll('th.so').forEach(th => th.onclick = () => { const k = th.dataset.k; if (IV.sort === k) IV.dir = -IV.dir; else { IV.sort = k; IV.dir = ['name', 'kname', 't'].includes(k) ? 1 : -1; } itemsSave(); itemsRender(); });
  const body = document.createElement('tbody'); tb.appendChild(body);
  const more = document.createElement('div'); more.style.cssText = 'padding:10px 4px'; box.appendChild(more);
  function fill() {
    const s = IV.q.trim().toLowerCase();
    let l = IL.filter(r => {
      if (s && !(r.name.toLowerCase().includes(s) || String(r.t) === s)) return false;
      if (IV.kind === 'all') return true;
      if (IV.kind === 'take') return bit(r.flags, 2);
      if (IV.kind === 'quest') return r.quest;
      if (IV.kind === 'made') return r.made;
      return r.kind === IV.kind;
    });
    const key = IV.sort, val = r => key === 'copies' ? r.n[0] + r.n[1] + r.n[2] : r[key];
    l.sort((a, b) => { const x = val(a), y = val(b); return (typeof x === 'string' ? x.localeCompare(y) : x - y) * IV.dir || a.name.localeCompare(b.name) || a.t - b.t; });
    box.querySelector('.ic').textContent = `${l.length} item${l.length === 1 ? '' : 's'}`;
    body.innerHTML = '';
    for (const r of l.slice(0, IV.shown)) {
      const tr = document.createElement('tr'); tr.className = 'it';
      const td = cls => { const c = document.createElement('td'); if (cls) c.className = cls; tr.appendChild(c); return c; };
      td().append(thumb(r.sprite, 32));
      td('num').textContent = r.t;
      const nm = td(); nm.innerHTML = `<span></span>${r.quest ? ' <span class="qitag">(Quest)</span>' : ''}${r.made ? ' <span style="color:var(--dim2);font-size:11px">· new</span>' : ''}`; nm.firstChild.textContent = r.name || '(no name)';
      td('k').textContent = r.kname;
      td('r').textContent = r.min_rank ? RANK_NAMES[r.min_rank] || r.min_rank : '–';
      td('r').textContent = r.value ? (Math.floor(r.value / 100) ? Math.floor(r.value / 100) + 'g' : '') + (r.value % 100 ? ' ' + r.value % 100 + 's' : '') : '–';
      td('r').textContent = r.weapon || '–'; td('r').textContent = r.armor || '–';
      td('cp').textContent = `${r.n[0]} · ${r.n[1]} · ${r.n[2]}`;
      const a = td(); a.style.whiteSpace = 'nowrap';
      const cb = document.createElement('button'); cb.className = 'sm'; cb.textContent = 'Copy…'; cb.title = 'Make a new item from this one'; cb.disabled = ro;
      cb.onclick = e => { e.stopPropagation(); itemCopy(r); }; a.append(cb);
      tr.onclick = () => openTemplate('item', r.t);
      body.appendChild(tr);
    }
    more.innerHTML = '';
    if (l.length > IV.shown) { const b = document.createElement('button'); b.className = 'btn sec'; b.textContent = `Show more (${l.length - IV.shown} left)`; b.onclick = () => { IV.shown += 300; fill(); }; more.append(b); }
  }
  fill();
}
// ---- Recipes (recipe.c, .dat/recipes.dat): a player holds one item and uses another, and gets a new one
let RC = null, RC0 = '';
const rcDirty = () => RC && JSON.stringify(RC) !== RC0;
// what the game itself does (use_driver.c: driver 4 flasks, driver 14 the leather necklace); a recipe with the same two items replaces it
const RC_GAME = [[100, 18, 101], [100, 46, 102], [100, 141, 145], [100, 140, 144], [100, 142, 143], [100, 197, 219], [100, 198, 220], [100, 199, 218], [100, 294, 295],
  [143, 140, 147], [144, 142, 147], [147, 141, 148], [218, 197, 223], [218, 198, 221], [219, 198, 222], [219, 199, 223], [220, 197, 222], [220, 199, 221],
  [221, 197, 224], [222, 199, 224], [223, 198, 224], ...[207, 208, 209, 210, 211, 212, 213, 214, 215].map(t => [t, 206, t + 1]),
  // rings (build_ring, driver 24): a plain golden / silver ring used with a gem held; MyV2 topaz / amethyst / diamond only in gold
  ...[[339, 362], [340, 363], [341, 364], [342, 365], [343, 366], [344, 367], [345, 368], [346, 369], [347, 370], [487, 490], [488, 491], [489, 492]].map(([g, r]) => [337, g, r]),
  ...Array.from({ length: 12 }, (_, k) => [337, 1390 + k, 1378 + k]),
  ...[[339, 348], [340, 349], [341, 350], [342, 351], [343, 352], [344, 353], [345, 354], [346, 355], [347, 356]].map(([g, r]) => [338, g, r]),
  // the Amulet of the Sun (build_amulet, driver 32): its parts, either way round
  [471, 472, 476], [471, 473, 474], [472, 473, 475], [471, 475, 466], [472, 474, 466], [473, 476, 466]];
const tname = t => { const x = pal && pal.templates.find(r => r[0] === t); return x ? x[1] : 'template ' + t; };
function recipesRender(el) {
  const ro = RO(), box = document.createElement('div'); box.className = 'box'; el.appendChild(box);
  const dirty = rcDirty();
  box.innerHTML = `<div class="qhd"><h3>Recipes · players make items</h3><button class="btn sec rnew" ${ro ? 'disabled' : ''}>+ New recipe</button>
      <button class="btn sec rund" ${dirty ? '' : 'disabled'}>Undo changes</button><button class="btn pri rsave" ${dirty && !ro ? '' : 'disabled'}>Save</button></div>
    <div class="hint">A player holds <b>B</b> under the mouse cursor and uses <b>A</b> in his backpack (or the other way round, unless you untick it): both are used up (one of a stack) and he gets the <b>result</b>. Tick <b>Keep</b> for a tool that stays (a mortar, a knife). <b>Needs</b>: a skill or attribute the player must have at that value or more, counting his gear and spells (a skill also has to be learned). For a necklace that takes teeth one by one, make one recipe a step: <i>Necklace + Tooth → Necklace (1 tooth)</i>, <i>Necklace (1 tooth) + Tooth → Necklace (2 teeth)</i>…; an NPC can then ask for the finished one in a quest. Make new items for the steps on the Items list with <b>Copy…</b>. ${info.running ? (ro ? '<b style="color:var(--bad)">The game is running without live editing: saving is off.</b>' : 'Saving gives them to the running game at once.') : 'Saving writes them; the game reads them when it starts.'}</div>`;
  box.querySelector('.rnew').onclick = () => { RC.push({ a: 0, b: 0, res: 0, flags: 0, rank: 0, need: -1, needv: 0, text: '' }); itemsRender(); };
  box.querySelector('.rund').onclick = () => { if (confirm('Forget your changes to the recipes?')) { RC = JSON.parse(RC0); itemsRender(); } };
  box.querySelector('.rsave').onclick = async () => {
    const r = await api('/api/recipes', { recipes: RC });
    if (r.error) return toast(r.error, true);
    RC0 = JSON.stringify(RC); toast('Recipes ' + r.msg); itemsRender();
  };
  const sc = document.createElement('div'); sc.className = 'qscroll'; box.appendChild(sc);
  const tb = document.createElement('table'); tb.className = 'qtab'; sc.appendChild(tb);
  tb.innerHTML = '<thead><tr><th>A · used</th><th></th><th>B · held</th><th></th><th>Makes</th><th>Keep</th><th>Either way</th><th>Min. rank</th><th>Needs (current value)</th><th>Message (empty: "You made …")</th><th></th></tr></thead>';
  const body = document.createElement('tbody'); tb.appendChild(body);
  const key = (a, b) => a + ',' + b, used = {};
  RC.forEach((r, i) => { for (const k of [key(r.a, r.b)].concat(r.flags & 4 ? [] : [key(r.b, r.a)])) (used[k] = used[k] || []).push(i); });
  RC.forEach((r, i) => {
    const tr = document.createElement('tr');
    const td = () => { const c = document.createElement('td'); tr.appendChild(c); return c; };
    const set = k => v => { r[k] = v; itemsRender(); };
    td().append(qpick(() => r.a, set('a'), 'Pick item A'));
    td().textContent = '+';
    td().append(qpick(() => r.b, set('b'), 'Pick item B'));
    td().textContent = '→';
    td().append(qpick(() => r.res, set('res'), 'Pick the result'));
    const kp = td(); kp.style.whiteSpace = 'nowrap';
    for (const [bt, l] of [[1, 'A'], [2, 'B']]) { const c = chk(l, () => !!(r.flags & bt), on => { r.flags = on ? r.flags | bt : r.flags & ~bt; itemsRender(); }); c.style.marginRight = '8px'; c.title = 'Keep ' + l + ' (not used up)'; kp.append(c); }
    td().append(chk('', () => !(r.flags & 4), on => { r.flags = on ? r.flags & ~4 : r.flags | 4; itemsRender(); }));
    const rk = td(); const sl = document.createElement('select'); sl.innerHTML = '<option value="0">anyone</option>' + RANK_NAMES.map((n, k) => k ? `<option value="${k}">${n}</option>` : '').join('');
    sl.value = r.rank; sl.onchange = () => { r.rank = +sl.value; itemsRender(); }; rk.append(sl);
    const nd = td(); nd.style.whiteSpace = 'nowrap';
    const ns = document.createElement('select');
    ns.innerHTML = '<option value="-1">nothing</option><optgroup label="Skills">' + SKILLS.map((n, k) => `<option value="${k}">${esc(n)}</option>`).join('') + '</optgroup><optgroup label="Attributes">' + ATTRS.map((n, k) => `<option value="${100 + k}">${esc(n)}</option>`).join('') + '</optgroup>';
    if (r.need === undefined) r.need = -1;
    ns.value = r.need; ns.onchange = () => { r.need = +ns.value; if (r.need < 0) r.needv = 0; else if (!r.needv) r.needv = 10; itemsRender(); }; nd.append(ns);
    if (r.need >= 0) { const nv = num(() => r.needv || 0, v => { r.needv = v; itemsRender(); }, 1, 1000); nv.style.width = '64px'; nv.style.marginLeft = '4px'; nd.append(nv); }
    const tx = document.createElement('input'); tx.type = 'text'; tx.maxLength = 190; tx.value = r.text; tx.style.width = '100%'; tx.style.minWidth = '180px';
    tx.oninput = () => { r.text = tx.value; const sb = box.querySelector('.rsave'); sb.disabled = !rcDirty() || RO(); box.querySelector('.rund').disabled = !rcDirty(); }; td().append(tx);
    const x = document.createElement('button'); x.className = 'sm'; x.textContent = 'Delete'; x.onclick = () => { RC.splice(i, 1); itemsRender(); }; td().append(x);
    const clash = [key(r.a, r.b)].some(k => (used[k] || []).length > 1) || (!(r.flags & 4) && (used[key(r.b, r.a)] || []).length > 1);
    if (clash && r.a && r.b) { tr.classList.add('ch'); tr.title = 'Another recipe uses the same two items'; }
    if (r.a && r.b && RC_GAME.some(([a, b]) => (a === r.a && b === r.b) || (a === r.b && b === r.a))) tr.title = 'Replaces what the game itself does with these two';
    body.appendChild(tr);
  });
  if (!RC.length) body.innerHTML = '<tr><td colspan="11" class="hint" style="padding:12px 6px">No recipes yet. <b>+ New recipe</b> to make one.</td></tr>';
  // the game's own
  const gb = document.createElement('details'); gb.style.marginTop = '18px';
  gb.open = !!IV.gameOpen; gb.ontoggle = () => { IV.gameOpen = gb.open; };
  gb.innerHTML = `<summary class="hint" style="cursor:pointer">What the game itself already does (${RC_GAME.length}: flasks and flowers, the Leather Necklace and Lizard's Teeth, rings and gems, the Amulet of the Sun) · a recipe with the same two items replaces it</summary>`;
  const gt = document.createElement('table'); gt.className = 'qtab'; gt.style.marginTop = '6px';
  gt.innerHTML = '<thead><tr><th>Used</th><th>Held</th><th>Makes</th><th></th></tr></thead>';
  const gbd = document.createElement('tbody'); gt.append(gbd);
  for (const [a, b, res] of RC_GAME) {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td>${esc(tname(a))} <span class="hint">${a}</span></td><td>${esc(tname(b))} <span class="hint">${b}</span></td><td>${esc(tname(res))} <span class="hint">${res}</span></td><td></td>`;
    const c = document.createElement('button'); c.className = 'sm'; c.textContent = 'Make a recipe of it'; c.disabled = RO();
    c.onclick = () => { RC.push({ a, b, res, flags: a >= 471 && a <= 476 ? 0 : 4, rank: 0, need: -1, needv: 0, text: '' }); itemsRender(); };
    tr.lastChild.append(c); gbd.append(tr);
  }
  gb.append(gt); box.append(gb);
}
async function itemMade(r, name) {
  if (r.error || !r.made) return toast(r.error || (r.msgs || []).join('\n') || 'Could not make it.', true);
  if (pal) pal.templates = (await api('/api/palette')).templates || pal.templates;
  toast(`New item ${r.made[1]}: ${name}`); await itemsLoad(); openTemplate('item', r.made[1]);
}
async function itemNew() {
  if (RO()) return;
  const name = prompt('Name for the new item:', 'New item'); if (!name) return;
  itemMade(await api('/api/edit', { ops: [{ op: 'itempblank', name }], label: 'new item template ' + name }), name);
}
async function itemCopy(r) {
  if (RO()) return;
  const name = prompt(`A new item made from ${r.name} (${r.t}). Its name:`, r.name); if (!name) return;
  itemMade(await api('/api/edit', { ops: [{ op: 'itempnew', from: r.t, name }], label: 'new item template ' + name + ' (from ' + r.t + ')' }), name);
}

// ---------------------------------------------------------------- player characters
const PFLAGS = [[11, 'Staff'], [23, 'Imp (can impersonate monsters)'], [1, 'God'], [45, 'Greater god'], [0, 'Immortal'],
  [9, 'No shout'], [8, 'No tell'], [24, 'Muted until tomorrow'], [25, "Can't change description"], [40, 'Golden list'], [41, 'Black list'], [30, 'Hidden in #who']];
const fmtDate = t => t ? new Date(t * 1000).toLocaleString() : '–';
const fmtDur = ticks => { const s = Math.floor(ticks / 18), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return h ? `${h} h ${m} min` : `${m} min`; };
async function openPlayer(c) {
  if (tplDirty() && !(TP.kind === 'player' && TP.t === c) && !confirm('You have changes here you did not apply. Leave them?')) return;
  const r = await api('/api/pchar?c=' + c);
  if (r.error) return toast(r.error, true);
  TP = { kind: 'player', t: c, orig: JSON.parse(JSON.stringify(r)), cur: r, tab: TP && TP.kind === 'player' ? TP.tab : 'overview', hist: null };
  $('#tpl').classList.add('on'); $('#tpl').classList.remove('picking'); tplRender();
}
async function playerItem(op) {    // add or remove an item right away, keep the other unapplied changes
  await edit([op], (op.op === 'padditem' ? 'gave ' : 'took an item from ') + TP.cur.name);
  const r = await api('/api/pchar?c=' + TP.t);
  if (r.error) return toast(r.error, true);
  for (const k of ['items', 'item', 'worn', 'depot', 'citem']) { TP.cur[k] = r[k]; TP.orig[k] = JSON.parse(JSON.stringify(r[k])); }
  tplRender();
}
const PLAYER_TABS = {
  overview(b, c) {
    if (c.online) b.insertAdjacentHTML('beforeend', '<div class="note"><b style="color:var(--ok)">Online now.</b> Changes go into the game as soon as you apply them (the server works out their values again and updates their screen).</div>');
    const g = grid2(b);
    row(g, 'Name', document.createTextNode(c.name), 'Player names are not changed here.');
    row(g, 'Description', txt(() => c.description, v => c.description = v, 199, true));
    const ex = document.createElement('div'); ex.className = 'ipick';
    const rk = document.createElement('span'); rk.className = 'hint';
    const showRank = () => { let i = 0; for (const p of [50, 850, 4900, 17700, 48950, 113750, 233800, 438600, 766650, 1266650, 1998700, 3035500, 4463550, 6384350, 8915600, 12192400, 16368450, 21617250, 28133300, 36133300, 49014500, 63000600, 80977100]) if (c.points_tot >= p) i++; rk.textContent = ' → ' + ['Private', 'Private First Class', 'Lance Corporal', 'Corporal', 'Sergeant', 'Staff Sergeant', 'Master Sergeant', 'First Sergeant', 'Sergeant Major', 'Second Lieutenant', 'First Lieutenant', 'Captain', 'Major', 'Lieutenant Colonel', 'Colonel', 'Brigadier General', 'Major General', 'Lieutenant General', 'General', 'Field Marshal', 'Knight of Astonia', 'Baron of Astonia', 'Earl of Astonia', 'Warlord of Astonia'][i]; };
    const tot = num(() => c.points_tot, v => { c.points += v - c.points_tot; c.points_tot = v; showRank(); un.value = c.points; }, 0);
    tot.style.width = '130px'; ex.append(tot, rk); showRank();
    row(g, 'Experience (total)', ex, 'Sets the rank. Changing it changes the unspent experience by the same amount.');
    const un = num(() => c.points, v => c.points = v, 0); un.style.width = '130px';
    row(g, 'Unspent experience', un, 'What they can still spend on attributes and skills.');
    const money = (get, set) => { const d = document.createElement('div'); d.className = 'ipick'; d.append(num(() => Math.floor(get() / 100), v => set(v * 100 + get() % 100), 0), ' gold ', num(() => get() % 100, v => set(Math.floor(get() / 100) * 100 + v), 0, 99), ' silver'); return d; };
    row(g, 'Money carried', money(() => c.gold, v => c.gold = v));
    row(g, 'Bank', money(() => c.bank, v => c.bank = v), 'Pays the depot rent.');
    row(g, 'Luck', num(() => c.luck, v => c.luck = v, -100000, 100000));
    const tp = document.createElement('div'); tp.className = 'ipick';
    tp.append(num(() => c.temple_x, v => c.temple_x = v, 0, 1023), num(() => c.temple_y, v => c.temple_y = v, 0, 1023));
    const pk = document.createElement('button'); pk.className = 'sm'; pk.textContent = 'Pick on map'; pk.onclick = () => pickSpot('Click their new recall / respawn point', t => { c.temple_x = t.x; c.temple_y = t.y; }); tp.append(pk);
    row(g, 'Recall point (temple)', tp, 'Where #recall and dying take them.');
    const px = c.online ? c.x : c.tavern_x, py = c.online ? c.y : c.tavern_y;
    const ps = document.createElement('div'); ps.className = 'ipick'; ps.append(`${px}, ${py} `);
    const gt = document.createElement('button'); gt.className = 'sm'; gt.textContent = 'Show on map'; gt.onclick = () => { closeTemplate(); centerOn(px, py); selectTile(px, py); }; ps.append(gt);
    row(g, c.online ? 'Standing at' : 'Comes back at', ps, c.online ? '' : 'Where they appear when they log in next.');
    const qs = Object.entries(c.quests || {});
    const g2 = grid2(b, 'Quest steps');
    row(g2, '', document.createTextNode(qs.length ? qs.map(([n, v]) => `quest ${n} = ${v}`).join(' · ') : 'none'), 'Change them in the server console: quest ' + c.name + ' <n> <value>');
  },
  stats(b, c) {
    b.insertAdjacentHTML('beforeend', '<div class="note"><b>Value</b> is what they have; <b>Max</b> is the most their class can reach. Only skills their class can learn (Max above 0) are listed, plus any they have.</div>');
    const cols = document.createElement('div'); cols.className = 'cols'; b.append(cols);
    const mk = () => { const t = document.createElement('table'); t.className = 'st'; t.innerHTML = '<tr><th></th><th>Value</th><th>Max</th></tr>'; return t; };
    const put = (t, name, arr, i, step, hi) => { const r = t.insertRow(); r.insertCell().textContent = name; r.insertCell().append(num(() => arr[i], v => arr[i] = v, 0, hi)); r.insertCell().append(num(() => arr[i + 2], v => arr[i + 2] = v, 0, hi)); };
    const t1 = mk(); ATTRS.forEach((a, z) => put(t1, a, c.attrib, z * 6, 6, 255));
    put(t1, 'Hit points', c.hp, 0, 0, 65535); put(t1, 'Endurance', c.end, 0, 0, 65535); put(t1, 'Mana', c.mana, 0, 0, 65535);
    const h = document.createElement('div'); h.innerHTML = '<h4>Body</h4>'; h.append(t1); cols.append(h);
    const t2 = mk(); SKILLS.forEach((s2, z) => { if (c.skill[z * 6 + 2] || c.skill[z * 6]) put(t2, s2, c.skill, z * 6, 6, 255); });
    const h2 = document.createElement('div'); h2.innerHTML = '<h4>Skills</h4>'; h2.append(t2); cols.append(h2);
  },
  gear(b, c) { playerSlots(b, c, 'worn', 'Worn', WEAR); playerSlots(b, c, 'citem', 'In the hand (on the mouse)', ['Held']); playerSlots(b, c, 'item', 'Backpack', null, 40); },
  depot(b, c) { b.insertAdjacentHTML('beforeend', `<div class="note">Rent paid so far: ${Math.floor(c.depot_cost / 100)}G ${c.depot_cost % 100}S. Bank: ${Math.floor(c.bank / 100)}G ${c.bank % 100}S (on the Overview tab).</div>`); playerSlots(b, c, 'depot', 'Depot', null, 62); },
  history(b, c) {
    const g = grid2(b);
    row(g, 'Created', document.createTextNode(fmtDate(c.creation_date)));
    row(g, 'Last login', document.createTextNode(fmtDate(c.login_date)));
    row(g, 'Last logout', document.createTextNode(c.online ? 'online now' : fmtDate(c.logout_date)));
    row(g, 'Time played', document.createTextNode(fmtDur(c.total_online_time) + (c.online ? ` (this session ${fmtDur(c.current_online_time)})` : '')));
    row(g, 'Last address', document.createTextNode(c.ip || '–'));
    const box = document.createElement('div'); b.append(box);
    const show = () => {
      const H = TP.hist; box.innerHTML = '';
      if (!H) { box.innerHTML = '<div class="hint">Reading the server log…</div>'; return; }
      const f = document.createElement('div'); f.className = 'ipick'; f.style.margin = '14px 0 6px';
      const s = document.createElement('select'); s.innerHTML = '<option value="">everything</option><option value="session">logins and logouts</option><option value="kill">kills</option><option value="death">deaths</option><option value="other">other</option>';
      s.value = TP.histF || ''; s.onchange = () => { TP.histF = s.value; show(); };
      f.append(`From the server log: ${H.length} entr${H.length === 1 ? 'y' : 'ies'} · show `, s); box.append(f);
      const list = H.filter(e => !TP.histF || (TP.histF === 'session' ? e.kind === 'login' || e.kind === 'logout' : e.kind === TP.histF)).slice().reverse();
      const t = document.createElement('table'); t.className = 'st'; t.style.width = '100%';
      const col = { login: 'var(--ok)', logout: 'var(--dim)', kill: 'var(--gold2)', death: 'var(--bad)', other: 'var(--text)' };
      for (const e of list.slice(0, 400)) {
        const r = t.insertRow();
        r.insertCell().innerHTML = `<span class="mono" style="color:var(--dim)">${esc(e.t)}</span>`;
        const m = r.insertCell(); m.style.color = col[e.kind]; m.textContent = e.text;
        const w = r.insertCell(); w.innerHTML = `<span class="mono hint">${e.x},${e.y}</span>`; w.style.cursor = 'pointer'; w.title = 'Show on the map';
        w.onclick = () => { closeTemplate(); centerOn(e.x, e.y); };
      }
      if (!list.length) box.insertAdjacentHTML('beforeend', '<div class="hint">Nothing in the server log for this character (the log only covers what the server wrote since it was last cleared).</div>');
      box.append(t);
    };
    show();
    if (!TP.hist) api('/api/phist?c=' + c.c).then(h => { if (TP && TP.kind === 'player') { TP.hist = h; if (TP.tab === 'history') show(); } });
  },
  account(b, c) {
    const g = grid2(b);
    const pw = bit(c.flags, 42);
    const login = async (what, ask) => {
      if (!confirm(ask)) return;
      const r = await api('/api/playeraction', { act: what, c: c.c, name: c.name });
      if (r.error) return toast(r.error, true);
      if (r.moa) {
        const a = document.createElement('a');
        a.href = 'data:application/octet-stream;base64,' + r.moa; a.download = c.name + '.moa'; a.click();
        toast(`${c.name}.moa is in your Downloads folder. The older file stopped working.`);
      } else toast(r.msg);
      openPlayer(c.c);
    };
    const lb = document.createElement('button'); lb.className = 'btn sec'; lb.textContent = 'Reset login…';
    lb.onclick = () => login('login', `Make a new .moa file for ${c.name}?\n\nThe old .moa file stops working and the password is removed. The character itself stays as it is.\n\nThe new file is downloaded once. Send it only to the player it belongs to.`);
    row(g, 'Character file', lb, 'For a player who lost their .moa file, or if someone else got hold of it. In the launcher: Load, then Start. Anyone with the file can play the character unless it has a password.');
    if (pw) {
      const pb = document.createElement('button'); pb.className = 'btn sec'; pb.textContent = 'Remove password…';
      pb.onclick = () => login('nopass', `Remove the password of ${c.name}?\n\nThe .moa file keeps working and is then enough to log in.`);
      row(g, 'Password', pb, 'For a player who forgot it. They can set a new one in the launcher.');
    } else row(g, 'Password', document.createTextNode('none set'));
    row(g, 'Character number', document.createTextNode(c.c));
    const g2 = grid2(b, 'Rights and flags');
    row(g2, '', chks(PFLAGS.map(([bt, l]) => chk(l, () => bit(c.flags, bt), on => c.flags = setBit(c.flags, bt, on)))));
    // start over / delete (done by the running game; the character must be offline)
    const g3 = grid2(b, 'Start over or delete');
    const act = async (what, warn, done) => {
      if (c.online) return toast(`${c.name} is online: kick them first (Server page).`, true);
      const typed = prompt(warn + `\n\nType the name ${c.name} to confirm:`);
      if (typed === null) return;
      if (typed.trim() !== c.name) return toast('The name did not match: nothing was changed.', true);
      const r = await api('/api/playeraction', { act: what, c: c.c, name: c.name });
      if (r.error) return toast(r.error, true);
      toast(r.msg); done();
    };
    const rb = document.createElement('button'); rb.className = 'btn sec'; rb.textContent = 'Reset to a brand new character…';
    rb.onclick = () => act('reset', `Make ${c.name} a brand new character?\n\nKept: the name, the password and .moa file, the class (an arch class goes back to its base class), staff / imp / god rights.\nGone: experience, stats and skills, everything carried, worn and in the depot, the bank, gold, quests, area clears, prestige.`,
      () => openPlayer(c.c));
    row(g3, 'Reset', rb, 'Like a new character of its class, at the start, with the start gear. Only while the character is offline.');
    const db = document.createElement('button'); db.className = 'btn sec'; db.style.color = 'var(--bad, #e06c5a)'; db.textContent = 'Delete this character…';
    db.onclick = () => act('delete', `Delete ${c.name} from the server?\n\nA backup of the character and everything it has is kept (Players page: Deleted characters), so it can be brought back (under a new name if its name has been taken by then).`,
      () => { closeTemplate(); if (mode === 'players') leftUI(); });
    row(g3, 'Delete', db, 'The character and all its items are removed and the name is free again; a backup is kept. Only while the character is offline.');
  },
};
function playerSlots(b, c, where, title, names, count) {
  const g = grid2(b, title);
  const list = where === 'citem' ? [c.items.citem] : c.items[where];
  const n = names ? names.length : count;
  const free = list.findIndex(v => !v);
  for (let i = 0; i < n; i++) {
    const it = list[i];
    if (!it && !names && i !== free) continue;
    const d = document.createElement('div'); d.className = 'ipick';
    if (it) {
      d.append(thumb(it.sprite, 28));
      const nm = document.createElement('span'); nm.className = 'nm'; nm.textContent = it.name; nm.title = `item ${it.i} · template ${it.temp} · worth ${Math.floor(it.value / 100)}G ${it.value % 100}S${it.desc ? '\n' + it.desc : ''}`; d.append(nm);
      const e = document.createElement('button'); e.className = 'sm'; e.textContent = 'Template…'; e.onclick = () => openTemplate('item', it.temp); d.append(e);
      const x = document.createElement('button'); x.className = 'sm'; x.textContent = 'Remove';
      x.onclick = () => { if (confirm(`Take ${it.name} away from ${c.name}? (Ctrl+Z undoes it)`)) playerItem({ op: 'pdelitem', c: c.c, where, slot: i }); }; d.append(x);
    } else {
      const s = document.createElement('span'); s.className = 'nm none'; s.textContent = 'empty'; d.append(s);
      const ad = document.createElement('button'); ad.className = 'sm'; ad.textContent = '+ Give an item…';
      const PLW = WEAR_PL;
      ad.onclick = () => itemPopup(ad, t => playerItem({ op: 'padditem', c: c.c, where, slot: i, t }), where === 'worn' ? (t => (t[7] || 0) & PLW[i]) : (t => t[3])); d.append(ad);
    }
    row(g, names ? names[i] : (it ? 'Slot ' + (i + 1) : 'Add'), d);
  }
}

// ---------------------------------------------------------------- editing
function footprint(x, y) {
  const out = [], o = Math.floor((size - 1) / 2);
  for (let dy = 0; dy < size; dy++) for (let dx = 0; dx < size; dx++) out.push([x - o + dx, y - o + dy]);
  return out;
}
function opFor(x, y, alt) {
  const b = brush;
  if (isErase() || (alt && (b.kind === 'place' || b.kind === 'object' || b.kind === 'area' || b.kind === 'scatter' || b.kind === 'brick'))) return { op: 'erase', x, y };
  if (b.kind === 'flag') return { op: 'flag', x, y, bit: b.bit, mode: alt !== flagRemove ? 0 : 1 };
  if (b.kind === 'steps') return { op: 'steps', x, y, mode: alt ? 0 : 1 };     // Alt: take the flight away
  if (alt) return null;
  if (b.kind === 'floor') {     // a floor with variants: pick the variant here, so the map shows it at once (not after the save)
    const vs = b.set && pal && pal.sets && pal.sets[b.s];
    return vs && vs.length ? { op: 'floor', x, y, s: vs[Math.floor(Math.random() * vs.length)], set: false } : { op: 'floor', x, y, s: b.s, set: b.set };
  }
  if (b.kind === 'mix') return { op: 'floor', x, y, s: mixPick(b.items), set: false };
  if (b.kind === 'brick') {
    if (stroke && brickLast && Math.abs(x - brickLast[0]) + Math.abs(y - brickLast[1]) === 1) brickAxis = x === brickLast[0] ? 1 : 0;
    brickLast = [x, y];
    return { op: 'object', x, y, s: brickPick(x, y, b.set), block: 3 };
  }
  if (b.kind === 'scatter') return { op: 'area', x, y, floor: false, pr: scatterProfile(b) };
  if (b.kind === 'object') return { op: 'object', x, y, s: b.vars && b.vars.length ? b.vars[Math.floor(Math.random() * b.vars.length)] : b.s, block: b.block };
  if (b.kind === 'place') { const o = allVersions ? { op: 'place', x, y, t: b.t[0] } : { op: 'place', x, y, t: b.t[0], fresh: 1 }; if (b.clr) o.clr = b.clr; return o; }   // fresh: no lock, no destination carried over from wherever this template was used
  if (b.kind === 'area') return { op: 'area', x, y, a: b.name, floor: areaFloor };
  return null;
}
function label(alt) {
  if (isErase()) return 'erase';
  const b = brush;
  if (b.kind === 'flag') return (alt !== flagRemove ? 'cleared ' : 'set ') + FLAGS[b.bit];
  if (alt) return 'erase';
  if (b.kind === 'area') return 'area ' + b.name + (areaFloor ? '' : ' (pieces only)');
  if (b.kind === 'steps') return alt ? 'took steps away' : 'steps';
  if (b.kind === 'brick') return b.name;
  if (b.kind === 'scatter') return 'scatter ' + (b.name || b.items.map(i => i.name || scatterKey(i)).slice(0, 3).join('/'));
  return b.kind === 'floor' ? 'floor ' + b.s : b.kind === 'mix' ? (b.name ? 'mix ' + b.name : 'floor mix ' + b.items.map(i => i.s).join('/')) : b.kind === 'place' ? b.t[1] : 'object ' + b.s;
}
// new grounds: the soft grass edges around a painted tile, drawn at once as the editor will save them (_autoedge)
function wgAround(x0, y0) {
  const W = pal && pal.wg; if (!W) return;
  if (!W.plain) { W.plain = {}; W.edge = new Set(); W.grassSet = new Set(W.grass); for (const [n, g] of Object.entries(W.sets)) { g.plain.forEach(s => W.plain[s] = n); Object.values(g.edges).forEach(s => W.edge.add(s)); } }
  const fl = (x, y) => { const t = T(x, y); return t ? t.d.g[t.i] : 0; };
  for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
    const x = x0 + dx, y = y0 + dy, t = T(x, y); if (!t) continue;
    const cur = t.d.g[t.i]; if (!W.grassSet.has(cur) && !W.edge.has(cur)) continue;
    let nw = null;
    for (const name of W.order) {
      let m = 0; const is = (a, b) => W.plain[fl(x + a, y + b)] === name;
      [[1, 0], [0, 1], [-1, 0], [0, -1]].forEach(([a, b], k) => { if (is(a, b)) m |= 1 << k; });
      [[1, 1], [-1, 1], [-1, -1], [1, -1]].forEach(([a, b], k) => { if (is(a, b) && !(m & (1 << k)) && !(m & (1 << ((k + 1) % 4)))) m |= 16 << k; });
      if (m) { nw = W.sets[name].edges[m]; break; }
    }
    if (nw == null) { if (W.grassSet.has(cur)) continue; nw = W.grass[Math.floor(Math.random() * W.grass.length)]; }
    t.d.g[t.i] = nw;
  }
}
function preview(op) {
  const t = T(op.x, op.y);
  if (!t) return;
  const d = t.d, i = t.i;
  if (op.op === 'floor') { d.g[i] = op.s; wgAround(op.x, op.y); }
  else if (op.op === 'object') d.f[i] = op.s;
  else if (op.op === 'place') { if (brush.t && brush.t[6]) { if (!d.it[i]) { d.it[i] = brush.t[2]; d.f[i] = 0; } } else if (brush.t) d.f[i] = brush.t[2]; }
  else if (op.op === 'erase') { d.f[i] = 0; d.it[i] = 0; }
  else if (op.op === 'flag') { const b = 1 << op.bit; d.fl[i] = op.mode === 1 ? (d.fl[i] | b) : (d.fl[i] & ~b); }
  redraw();
}
async function edit(ops, lbl, reselect) {
  if (!ops.length) return;
  if (RO()) { toast('The game server is running and live editing is not available (the server needs "Update code & restart" once).', true); refetch(ops.filter(o => o.x !== undefined).map(o => [o.x, o.y])); return; }
  {   // a scatter brush: one click (or a small stroke) always puts something down - at least one piece expected per stroke
    const sc = ops.filter(o => o.op === 'area' && o.pr);
    if (sc.length) { const d = Math.max(sc[0].pr.dens || 0, 1 / sc.length); sc.forEach(o => { o.pr = { ...o.pr, dens: Math.min(1, d) }; }); }
  }
  const r = await api('/api/edit', { ops, label: lbl });
  if (r.error) toast(r.error, true);
  else if (r.msgs && r.msgs.length) toast([...new Set(r.msgs)].slice(0, 3).join('\n'), true);
  else if (ops.length && ops[0].op === 'area' && ops[0].pr && r.changed !== undefined && !r.undo_added && (r.undo ?? 0) === info.undo) toast('Nothing landed: a scatter brush only puts pieces on free ground - not on walls, objects, items, NPCs, blocked tiles or the black void' + (ops[0].pr.apart ? ', and with "Keep apart" not right next to another blocking piece' : '') + '.', true);
  else if (ops.length && ops[0].op === 'area' && r.changed !== undefined && !r.undo_added && (r.undo ?? 0) === info.undo) toast(ops[0].floor ? 'Nothing changed there.' : 'Nothing changed: with "Also lay the floor" off, the brush only adds pieces on free ground (not on the black void).', true);
  Object.assign(info, { dirty: r.dirty ?? info.dirty, undo: r.undo ?? info.undo, redo: r.redo ?? info.redo }); status();
  if (r.live && ops.some(o => o.op.startsWith('npc') || o.op.includes('temp'))) softReload();
  refetch(ops.filter(o => o.x !== undefined).flatMap(o => o.tx !== undefined ? [[o.x, o.y], [o.tx, o.ty]] : [[o.x, o.y]]));
  if (r.ok !== false && ops.some(o => o.op.startsWith('npc'))) api('/api/npcs').then(n => { if (Array.isArray(n) && pal) { pal.npcs = n; if (mode === 'map' && tab === 'npcs') leftUI(); } });
  if (selTile && (reselect || ops.some(o => o.x === selTile.x && o.y === selTile.y))) selectTile(selTile.x, selTile.y);
  if (mode === 'history') leftUI();
  if (ops.length === 1 && ops[0].op === 'place' && !r.error && !(r.msgs && r.msgs.length)) {
    const pt = pal.templates.find(t => t[0] === ops[0].t);
    if (pt && pt[4] === 75 && chestCopy && chestCopy.temp === pt[0]) placeChestCopy(ops[0].x, ops[0].y);
    else if (pt && pt[4] === 75) { selectTile(ops[0].x, ops[0].y); openChest(ops[0].x, ops[0].y); }
    else if (pt && pt[4] === 19 && ops[0].fresh) {      // a new lever: say what it works right away
      const x = ops[0].x, y = ops[0].y;
      selectTile(x, y).then(() => { destPick = { x, y, lever: 1 }; cv.style.cursor = 'cell';
        toast('Now click the door, gate or other thing this lever should work. (Esc: decide later in the tile panel)'); });
    }
    else if (pt && pt[4] === 42 && ops[0].fresh) { selectTile(ops[0].x, ops[0].y).then(() => toast('A new, empty chest: pick what it gives in the tile panel, then Save item.')); }
    else if (pt && pt[4] === 0 && ops[0].fresh && /^sign/i.test(pt[1])) {
      selectTile(ops[0].x, ops[0].y).then(() => { const d = document.querySelector('.ied .ds2'); if (d) d.focus(); toast('A new sign: write what it says (the description), then Save item.'); });
    }
    else if (pt && (pt[4] === 6 || pt[4] === 16) && ops[0].fresh) {      // a new portal / ladder: say where it leads right away
      const x = ops[0].x, y = ops[0].y, lad = pt[4] === 16;
      selectTile(x, y).then(() => { destPick = { x, y, rel: lad }; cv.style.cursor = 'cell';
        toast(`Now click the spot on the map where this ${lad ? 'ladder' : 'portal'} should lead. (Esc: decide later in the tile panel)`); });
    }
  }
}
async function undoRedo(w) {
  if (RO()) return;
  const r = await api('/api/' + w, {});
  if (r.error) return toast(r.error, true);
  if (r.note) toast(r.note);
  Object.assign(info, { dirty: r.dirty, undo: r.undo, redo: r.redo }); status();
  if (r.tiles && r.tiles.length) { refetch(r.tiles); toast((w === 'undo' ? 'Undone: ' : 'Redone: ') + r.tiles.length + ' tile(s)'); if (selTile) selectTile(selTile.x, selTile.y); }
  else if (r.done) { chunks.clear(); redraw(); toast(w === 'undo' ? 'Undone.' : 'Redone.'); if (selTile) selectTile(selTile.x, selTile.y); }
  if (mode === 'history') leftUI();
}
function fill(x, y, alt) {
  const s = T(x, y);
  if (!s) return;
  const byFloor = brush.kind === 'floor' && !isErase() && !alt;
  const g0 = s.d.g[s.i];
  const ok = (t) => {
    if (!t) return false;
    const g = t.d.g[t.i];
    if (byFloor) return g === g0;
    // a room: up to its walls and the edge of the void, and only indoors (or only outdoors) like where you clicked
    return g !== 1008 && !(t.d.fl[t.i] & 1) && ((t.d.fl[t.i] >>> 2) & 1) === in0;
  };
  const in0 = (s.d.fl[s.i] >>> 2) & 1;
  if (!ok(s)) return toast(byFloor ? 'Nothing to fill there.' : 'That tile is a wall: click inside a room.', true);
  const seen = new Set([x + ',' + y]), q = [[x, y]], ops = [];
  while (q.length) {
    const [cx, cy] = q.pop();
    const op = opFor(cx, cy, alt); if (op) ops.push(op);
    if (ops.length > 20000) return toast('That area is too big to fill (over 20000 tiles).', true);
    const here = T(cx, cy);
    if (!byFloor && here && here.d.it[here.i] && (cx !== x || cy !== y)) continue;   // a door or other item: filled, but the fill doesn't go past it
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const nx = cx + dx, ny = cy + dy, k = nx + ',' + ny;
      if (seen.has(k)) continue; seen.add(k);
      const t = T(nx, ny);
      if (!t) { if (nx >= 0 && ny >= 0 && nx < MAPX && ny < MAPX) return toast('Part of that area is not loaded yet: zoom out a little and try again.', true); continue; }
      if (ok(t) || (!byFloor && t.d.it[t.i] && t.d.g[t.i] !== 1008)) q.push([nx, ny]);
    }
  }
  ops.forEach(preview);
  edit(ops, label(alt) + ' (fill)');
}
async function pick(x, y) {
  const r = await api(`/api/tile?x=${x}&y=${y}`);
  if (r.item) {
    const t = pal.templates.find(t => t[0] === r.item.temp);
    if (t) { setBrush({ kind: 'place', t }); toast('Picked ' + t[1]); return; }
  }
  if (r.object) { setBrush({ kind: 'object', s: r.object, block: (r.flags.includes('move block') ? 1 : 0) | (r.flags.includes('sight block') ? 2 : 0) }); toast('Picked object ' + r.object); return; }
  setBrush({ kind: 'floor', s: r.floor, set: false }); toast('Picked floor ' + r.floor);
}

// ---------------------------------------------------------------- tools
// ---- Copy tool: drag to copy an area, click to paste it (top corner on the clicked tile)
let clip = null;     // {w, h, items, npcs, chests: [[dx, dy, chest], ...]}
async function copyArea(x0, y0, x1, y1) {
  const r = await api('/api/copy', { x0, y0, x1, y1 });
  if (r.error) return toast(r.error, true);
  clip = r; redrawTop();
  toast(`Copied ${r.w}×${r.h}` + (r.items ? ` with ${r.items} item${r.items > 1 ? 's' : ''}` : '') + (r.npcs ? ` (NPCs are not copied: ${r.npcs} ${r.npcs > 1 ? 'were' : 'was'} there)` : '') +
    '. Click where its top corner should go to paste; Shift+drag copies another area, Esc forgets it.');
}
function askChoice(question, opts) {     // a small dialog: [[value, label, hint], ...] -> the picked value, or null (Esc / Cancel)
  return new Promise(res => {
    const bg = document.createElement('div'); bg.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;display:flex;align-items:center;justify-content:center';
    const bx = document.createElement('div'); bx.style.cssText = 'background:var(--panel,#222);color:inherit;border:1px solid var(--line,#555);border-radius:8px;padding:14px;max-width:420px;display:flex;flex-direction:column;gap:8px';
    bx.append(Object.assign(document.createElement('div'), { textContent: question, style: 'font-weight:600' }));
    const done = v => { bg.remove(); document.removeEventListener('keydown', esc, true); res(v); };
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); done(null); } };
    for (const [v, lab, hint] of opts) {
      const b = document.createElement('button'); b.className = 'btn'; b.style.cssText = 'text-align:left;padding:8px 10px';
      b.append(Object.assign(document.createElement('div'), { textContent: lab, style: 'font-weight:600' }));
      if (hint) b.append(Object.assign(document.createElement('div'), { textContent: hint, className: 'hint', style: 'margin:2px 0 0' }));
      b.onclick = () => done(v); bx.append(b);
    }
    const cn = document.createElement('button'); cn.className = 'sm'; cn.textContent = 'Cancel'; cn.style.alignSelf = 'flex-end'; cn.onclick = () => done(null); bx.append(cn);
    bg.onclick = e => { if (e.target === bg) done(null); };
    bg.append(bx); document.body.append(bg); document.addEventListener('keydown', esc, true); bx.querySelector('button').focus();
  });
}
async function pasteAt(x, y) {
  if (RO()) return toast('The game server is running: editing is off.', true);
  const c = clip;
  let poles = 'new';
  if (c.poles) {      // exploration points: a new point of its own (the usual), or the same point as the original
    const a = await askChoice(`This paste has ${c.poles === 1 ? 'an exploration point' : c.poles + ' exploration points'}.`,
      [['new', c.poles === 1 ? 'A new point (its own number)' : 'New points (own numbers)', 'Players get experience for it as well as for the original.'],
       ['same', 'The same point as the original', 'One point in two places (say, behind two different choices): whoever found one of them gets nothing from the other.']]);
    if (!a) return;
    poles = a;
  }
  await edit([{ op: 'paste', x, y, poles }], `pasted ${c.w}×${c.h}`);
  const tl = [];
  for (let yy = y; yy < y + c.h + CH; yy += CH) for (let xx = x; xx < x + c.w + CH; xx += CH) tl.push([Math.min(xx, x + c.w - 1), Math.min(yy, y + c.h - 1)]);
  refetch(tl);
  for (const [dx, dy, ch] of c.chests || []) await api('/api/chest', { x: x + dx, y: y + dy, chest: ch });
  if (c.chests && c.chests.length) toast(`Pasted, with ${c.chests.length} chest${c.chests.length > 1 ? 's' : ''} keeping ${c.chests.length > 1 ? 'their' : 'its'} rewards (each its own chest, own timer). Click again for another copy.`);
}

function setTool(t) {
  tool = t;
  document.querySelectorAll('#toolgrp button').forEach(b => b.classList.toggle('on', b.dataset.t === t));
  $('#erasing').hidden = !isErase();
  cv.style.cursor = t === 'pan' ? 'grab' : t === 'select' ? 'default' : 'crosshair';
  redrawTop();
}
$('#toolgrp').innerHTML = TOOLS.map(([t, k, tip, path]) => `<button class="slot" data-t="${t}" title="${tip} (${k})"><svg viewBox="0 0 24 24">${path}</svg><i>${k}</i></button>`).join('');
document.querySelectorAll('#toolgrp button').forEach(b => b.onclick = () => setTool(b.dataset.t));
$('#erasing button').onclick = () => setTool('brush');
$('#size').onchange = e => { size = +e.target.value; $('#szbtn span').textContent = size; redrawTop(); };
$('#szbtn').onclick = () => stepSize(1);
$('#szbtn').oncontextmenu = e => { e.preventDefault(); stepSize(-1); };
function stepSize(d) {
  const o = [...$('#size').options].map(o => +o.value), i = Math.max(0, Math.min(o.length - 1, o.indexOf(size) + d));
  size = o[i]; $('#size').value = size; $('#szbtn span').textContent = size; redrawTop();
}

// ---------------------------------------------------------------- input
function resize() {
  const r = $('#view').getBoundingClientRect();
  W = cv.width = Math.floor(r.width); H = cv.height = Math.floor(r.height); redraw();
}
window.addEventListener('resize', resize);
cv.addEventListener('contextmenu', e => e.preventDefault());
function zoomAt(f, sx, sy) {
  if (sx === undefined) { sx = W / 2; sy = H / 2; }
  const px = (sx - W / 2) / zoom + cam.x, py = (sy - H / 2) / zoom + cam.y;
  zoom = Math.min(3, Math.max(.15, zoom * f));
  cam.x = px - (sx - W / 2) / zoom; cam.y = py - (sy - H / 2) / zoom;
  $('#zv').textContent = Math.round(zoom * 100) + '%';
  $('#zr').value = Math.round(Math.log(zoom / .15) / Math.log(20) * 100);
  redraw();
}
$('#zr').oninput = e => zoomAt(.15 * Math.pow(20, +e.target.value / 100) / zoom);
$('#zr').value = Math.round(Math.log(1 / .15) / Math.log(20) * 100);
$('#zin').onclick = () => zoomAt(1.25); $('#zout').onclick = () => zoomAt(1 / 1.25);
cv.addEventListener('wheel', e => {
  e.preventDefault();
  const r = cv.getBoundingClientRect();
  zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top);
}, { passive: false });
cv.addEventListener('mousedown', e => {
  $('#results').style.display = 'none';
  const r = cv.getBoundingClientRect(), sx = e.clientX - r.left, sy = e.clientY - r.top, t = screenToTile(sx, sy);
  if (e.button === 1 || e.button === 2 || (e.button === 0 && (spaceDown || tool === 'pan'))) { panning = { sx, sy, cx: cam.x, cy: cam.y }; cv.style.cursor = 'grabbing'; e.preventDefault(); return; }
  if (e.button !== 0) return;
  if (areaLearn) { rect = { a: t, b: t, learn: true }; redrawTop(); return; }
  if (rugLearn) { rect = { a: t, b: t, rug: true }; redrawTop(); return; }
  if (mode === 'map' && tab === 'waypoints' && WP && !destPick && !tplPick && !npcPick) { wpClick(t.x, t.y); return; }
  if (mode === 'map' && tab === 'zones' && Z && !destPick && !tplPick && !npcPick) {
    if (e.altKey && !zoneDraw) zoneAltClick(t.x, t.y); else { rect = { a: t, b: t, zone: true }; redrawTop(); }
    return;
  }
  if (destPick) { if (RO()) { destPick = null; return toast('The game server is running: editing is off.', true); } setDestination(t); return; }
  if (tplPick) { tplPicked(t); return; }
  if (npcPick) { if (RO()) { npcPick = null; return toast('The game server is running: editing is off.', true); } moveNpc(t); return; }
  if (tool === 'select') { selectTile(t.x, t.y); return; }
  if (tool === 'pick') { pick(t.x, t.y); return; }
  if (tool === 'copy') {
    if (clip && !e.shiftKey) { pasteAt(t.x, t.y); return; }
    rect = { a: t, b: t, copy: true }; redrawTop(); return;
  }
  if (RO()) { toast('The game server is running: editing is off.', true); return; }
  if (tool === 'chasmbox') { rect = { a: t, b: t, chasm: true }; redrawTop(); return; }
  if (brush.kind === 'npc' && !isErase()) {     // NPCs go one at a time
    if (e.altKey) edit([{ op: 'npcremove', x: t.x, y: t.y }], 'removed an NPC');
    else edit([{ op: 'npcplace', x: t.x, y: t.y, t: brush.t[0], dir: brush.dir || 4 }], `placed ${brush.t[1]} (facing ${FACEN[brush.dir || 4]})`);
    return;
  }
  if (brush.kind === 'rug' && !isErase() && !e.altKey) { if (tool === 'fill') return toast('A rug is laid with a rectangle: drag on the map.', true); rect = { a: t, b: t }; redrawTop(); return; }
  if (tool === 'fill') { fill(t.x, t.y, e.altKey); return; }
  if (tool === 'rect' || tool === 'erasebox' || e.shiftKey) { rect = { a: t, b: t, alt: e.altKey }; redrawTop(); return; }
  stroke = { ops: [], seen: new Set(), alt: e.altKey };
  paintAt(t);
});
function paintAt(t) {
  for (const [x, y] of footprint(t.x, t.y)) {
    const k = x + ',' + y;
    if (stroke.seen.has(k)) continue;
    stroke.seen.add(k);
    const op = opFor(x, y, stroke.alt);
    if (op) { stroke.ops.push(op); preview(op); }
  }
  if (!stroke.ops.length && brush.kind !== 'flag' && stroke.alt) toast('Alt with a floor does nothing: use the eraser for objects.', true);
}
window.addEventListener('mousemove', e => {
  const r = cv.getBoundingClientRect(), sx = e.clientX - r.left, sy = e.clientY - r.top;
  if (panning) { cam.x = panning.cx - (sx - panning.sx) / zoom; cam.y = panning.cy - (sy - panning.sy) / zoom; redraw(); return; }
  if (e.target !== cv && !stroke && !rect) { if (hover) { hover = null; redrawTop(); } return; }
  const t = screenToTile(sx, sy);
  if (!hover || hover.x !== t.x || hover.y !== t.y) {
    hover = t; redrawTop();
    const d = T(t.x, t.y);
    let s = `${t.x}, ${t.y}`;
    const z = info.areas.filter(a => a[0] <= t.x && t.x <= a[2] && a[1] <= t.y && t.y <= a[3]).map(a => a[4]);
    if (z.length) s += ' · ' + z[z.length - 1];
    if (d) { s += ` · floor ${d.d.g[d.i]}`; if (d.d.f[d.i]) s += ` · wall ${d.d.f[d.i]}`; if (d.d.it[d.i]) s += ' · item'; if (d.d.ch[d.i]) s += ' · NPC'; else if (d.d.pc && d.d.pc[d.i]) s += ' · NPC (spawns)'; }
    $('#coords').textContent = s;
  }
  if (rect) { rect.b = t; redrawTop(); return; }
  if (stroke) paintAt(t);
});
window.addEventListener('mouseup', () => {
  if (panning) { panning = null; setTool(tool); return; }
  if (rect) {
    const x0 = Math.min(rect.a.x, rect.b.x), x1 = Math.max(rect.a.x, rect.b.x), y0 = Math.min(rect.a.y, rect.b.y), y1 = Math.max(rect.a.y, rect.b.y), alt = rect.alt;
    if (rect.learn) { rect = null; redrawTop(); finishAreaLearn(x0, y0, x1, y1); return; }
    if (rect.rug) { rect = null; redrawTop(); finishRugLearn(x0, y0, x1, y1); return; }
    if (brush.kind === 'rug' && !alt && !isErase()) {
      rect = null;
      const R = rugByName(brush.name);
      if (!R) { redrawTop(); return toast('That rug is gone: pick another.', true); }
      if (x1 === x0 || y1 === y0) { redrawTop(); return toast('A rug needs at least 2 × 2 tiles.', true); }
      if ((x1 - x0 + 1) * (y1 - y0 + 1) > 40000) { redrawTop(); return toast('That rug is too big (at most 200×200 at once).', true); }
      const ops = rugOps(R, x0, y0, x1, y1); ops.forEach(preview);
      edit(ops, `rug ${R.name} (${x1 - x0 + 1}×${y1 - y0 + 1})`); return;
    }
    if (rect.zone) { rect = null; redrawTop(); zoneMouseUp(x0, y0, x1, y1); return; }
    if (rect.copy) { rect = null; redrawTop(); copyArea(x0, y0, x1, y1); return; }
    if (rect.chasm) {     // the chasm's walls worked out again for the whole box (the server does it: op chasmfix)
      rect = null; redrawTop();
      if ((x1 - x0 + 1) * (y1 - y0 + 1) > 40000) return toast('That area is too big (at most 200×200 at once).', true);
      edit([{ op: 'chasmfix', x: x0, y: y0, x1, y1 }], `chasm edges (${x1 - x0 + 1}×${y1 - y0 + 1})`).then(() => {
        const ts = []; for (let x = x0 - 2; x <= x1 + CH; x += CH) for (let y = y0 - 2; y <= y1 + CH; y += CH) ts.push([Math.min(x, x1), Math.min(y, y1)]);
        refetch(ts); });
      return;
    }
    rect = null;
    if ((x1 - x0 + 1) * (y1 - y0 + 1) > 40000) { toast('That area is too big (at most 200×200 at once).', true); redrawTop(); return; }
    const ops = [];
    brickAxis = y1 - y0 > x1 - x0 ? 1 : 0;
    if (brush.kind === 'brick' && !alt && !isErase()) for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const t = T(x, y); if (t) t.d.f[t.i] = 0; }     // the whole line new, not piece by piece
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const op = opFor(x, y, alt); if (op) { ops.push(op); preview(op); } }
    edit(ops, label(alt) + ` (${x1 - x0 + 1}×${y1 - y0 + 1})`); return;
  }
  if (stroke) {
    const s = stroke; stroke = null;
    const p = edit(s.ops, label(s.alt));
    // a portal: ask right away where it should lead
    if (!s.alt && brush.kind === 'place' && brush.t[4] === 6 && s.ops.length === 1 && s.ops[0].op === 'place') {
      const o = s.ops[0];
      p.then(() => { selectTile(o.x, o.y); destPick = { x: o.x, y: o.y }; cv.style.cursor = 'cell';
        toast('Portal placed. Now click where it should lead: here on the map, or press M and click on the world map. (Esc: decide later)'); });
    }
  }
});
window.addEventListener('keydown', e => {
  const k = e.key.toLowerCase();
  if (TP && k === 'escape') { if (tplPick) tplPicked(null); else if ($('#ipop').style.display === 'flex') $('#ipop').style.display = 'none'; else closeTemplate(); return; }
  if (TP && !tplPick) return;      // the template editor is open: its fields get the keys
  if ((e.ctrlKey || e.metaKey) && k === 'k') { e.preventDefault(); $('#q').focus(); $('#q').select(); return; }
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT' || e.target.tagName === 'TEXTAREA' || e.target.isContentEditable) {
    if (k === 'escape') e.target.blur();
    return;
  }
  if (e.ctrlKey || e.metaKey) {
    if (k === 'z' && !e.shiftKey) { e.preventDefault(); undoRedo('undo'); }
    else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); undoRedo('redo'); }
    else if (k === 's') { e.preventDefault(); save(); }
    return;
  }
  if (k === ' ') { spaceDown = true; cv.style.cursor = 'grab'; e.preventDefault(); return; }
  if (k === 'escape') { if (tool === 'copy' && clip) { clip = null; redrawTop(); toast('Copy forgotten: drag to copy another area.'); return; }
    if (zoneDraw) { zoneArm(false); rect = null; leftUI(); redrawTop(); toast('Stopped adding boxes.'); return; }
    if (wpPlace) { wpArm(0); leftUI(); toast('Cancelled.'); return; }
    if (rugLearn) { rugLearn = false; rect = null; setTool(tool); redrawTop(); toast('Cancelled.'); return; }
    if (areaLearn) { areaLearn = false; rect = null; setTool(tool); redrawTop(); toast('Cancelled.'); return; }
    if (destPick || npcPick) { destPick = npcPick = null; setTool(tool); toast('Cancelled.'); return; } toggleWorld(false); rect = null; selTile = null; redrawTop(); return; }
  const map = { v: 'select', b: 'brush', u: 'rect', f: 'fill', e: 'erase', r: 'erasebox', k: 'chasmbox', i: 'pick', h: 'pan', c: 'copy' };
  if (map[k]) return setTool(map[k]);
  if (k === '[') return stepSize(-1);
  if (k === ']') return stepSize(1);
  if (k === 'g') return flipShow('grid');
  if (k === 'w') return flipShow('see');
  if (k === 'l') return flipShow('light');
  if (k === 'm') return toggleWorld();
  if (k === 'n') { flipShow('npcnames'); try { localStorage.setItem('myv2.npcnames', show.npcnames ? '1' : '0'); } catch (e) {} return; }
  const step = 160 / zoom;
  if (k === 'arrowleft') { cam.x -= step; redraw(); } else if (k === 'arrowright') { cam.x += step; redraw(); }
  else if (k === 'arrowup') { cam.y -= step; redraw(); } else if (k === 'arrowdown') { cam.y += step; redraw(); }
});
window.addEventListener('keyup', e => { if (e.key === ' ' && spaceDown) { spaceDown = false; setTool(tool); } });
window.addEventListener('blur', () => { spaceDown = false; });

// ---------------------------------------------------------------- search
let sq = 0, sres = [], sact = 0;
$('#q').addEventListener('input', async () => {
  const q = $('#q').value, id = ++sq;
  if (!q.trim()) { $('#results').style.display = 'none'; return; }
  const r = await api('/api/search?q=' + encodeURIComponent(q));
  if (id !== sq) return;
  sres = r; sact = 0; results();
});
$('#q').addEventListener('keydown', e => {
  if (e.key === 'ArrowDown') { sact = Math.min(sres.length - 1, sact + 1); results(); e.preventDefault(); }
  else if (e.key === 'ArrowUp') { sact = Math.max(0, sact - 1); results(); e.preventDefault(); }
  else if (e.key === 'Enter' && sres[sact]) { choose(sres[sact]); }
  else if (e.key === 'Escape') { $('#results').style.display = 'none'; $('#q').blur(); }
});
$('#q').addEventListener('focus', () => { if (sres.length && $('#q').value.trim()) $('#results').style.display = 'block'; });
function results() {
  const box = $('#results'); box.innerHTML = '';
  if (!sres.length) { box.innerHTML = '<div class="r" style="cursor:default;color:var(--dim)">Nothing found.</div>'; box.style.display = 'block'; return; }
  sres.forEach((r, i) => {
    const el = document.createElement('div'); el.className = 'r' + (i === sact ? ' act' : '');
    el.innerHTML = `<span class="ty">${{ place: 'place', npc: 'NPC', player: 'player', item: 'item' }[r.type]}</span>`;
    if (r.sprite) el.appendChild(thumb(r.sprite, 30)); else { const s = document.createElement('span'); s.style.width = '30px'; el.appendChild(s); }
    const n = document.createElement('span'); n.textContent = r.name; el.appendChild(n);
    const sub = document.createElement('span'); sub.className = 'sub mono';
    sub.textContent = r.type === 'item' ? 'template ' + r.t + ' · use as brush' : `${r.x}, ${r.y}` + (r.type === 'player' ? (r.online ? ' · online' : ' · offline') : '');
    el.appendChild(sub);
    el.onmousedown = e => { e.preventDefault(); choose(r); };
    box.appendChild(el);
  });
  box.style.display = 'block';
  const a = box.querySelector('.act'); if (a) a.scrollIntoView({ block: 'nearest' });
}
function choose(r) {
  $('#results').style.display = 'none'; $('#q').blur();
  if (r.type === 'item') {
    const t = pal && pal.templates.find(t => t[0] === r.t);
    if (t) { setBrush({ kind: 'place', t }); mode = 'map'; tab = t[3] ? 'items' : cats(true).walls.includes(t) ? 'walls' : 'objects'; document.querySelectorAll('nav button').forEach(x => x.classList.toggle('on', x.dataset.m === 'map')); $('#lsearch').value = String(t[0]); leftUI(); toast('Brush: ' + t[1]); }
    return;
  }
  centerOn(r.x, r.y); selectTile(r.x, r.y);
}
document.addEventListener('mousedown', e => { if (!$('#search').contains(e.target)) $('#results').style.display = 'none'; });

// ---------------------------------------------------------------- saving and status
async function save() {
  if (info.running) return toast('Stop the game server first.', true);
  if (!info.dirty) return toast('Nothing to save.');
  const r = await api('/api/save', {});
  if (r.error) return toast(r.error, true);
  info.dirty = r.dirty; await refreshInfo(); toast(r.msg + (r.dirty === 0 ? '\nTip: ./server light recomputes the lighting (the Relight button below).' : ''), r.dirty !== 0);
  relightBtn(r.dirty === 0);
  if (mode === 'history') leftUI();
}
$('#save').onclick = save;
$('#discard').onclick = async () => {
  if (!info.dirty) return toast('Nothing to discard.');
  if (!confirm('Throw away all unsaved changes?')) return;
  const r = await api('/api/reload', {});
  chunks.clear(); redraw(); relightBtn(false); toast('Changes discarded.'); await refreshInfo(); if (selTile) selectTile(selTile.x, selTile.y);
};
$('#undosave').onclick = async () => {
  if (info.running) return toast('Stop the game server first.', true);
  if (info.dirty) return toast('Save or discard the current changes first.', true);
  if (!confirm('Put the world back as it was before the last save? (The newer files are replaced by that backup.)')) return;
  const r = await api('/api/restore', {});
  if (r.error) return toast(r.error, true);
  chunks.clear(); redraw(); toast(r.msg); relightBtn(false); await refreshInfo();
  if (mode === 'history') leftUI();
};
$('#tref').onclick = async () => {
  if (info.dirty && !confirm('Throw away the unsaved changes and load the world from disk again?')) return;
  const r = await api('/api/reload', {}); chunks.clear(); redraw(); toast(r.msg); refreshInfo();
};
function relightBtn(on) {
  let b = $('#relight');
  if (!on) { if (b) b.remove(); return; }
  if (b) return;
  b = document.createElement('button'); b.id = 'relight'; b.className = 'btn ghost'; b.textContent = 'Relight the world'; b.title = 'Recompute the lighting of the whole world (./server light)';
  b.onclick = async () => {
    if (!confirm('Recompute the lighting of the whole world? It takes a minute or two.')) return;
    toast('Relighting… a minute or two.');
    const r = await api('/api/relight', {});
    if (r.error) return toast(r.error, true);
    chunks.clear(); redraw(); toast(r.msg); b.remove(); refreshInfo();
  };
  $('#undosave').insertAdjacentElement('afterend', b);
}
function status() {
  const p = $('#pill');
  p.className = info.running ? 'up' : 'down';
  p.textContent = info.running ? `Server up · ${info.online} online${info.live ? ' · live editing' : ''}` : 'Server stopped · editing on';
  $('#banner').style.display = info.running ? 'block' : 'none';
  $('#view').classList.toggle('hasban', !!info.running);
  $('#banner').classList.toggle('live', !!info.live);
  $('#banner').textContent = info.live ? 'Live editing: every change goes straight into the running game, and players see it right away. Ctrl+Z undoes it.'
    : 'The game server is running: you can look around, but editing is off. (Live editing needs the newer server: "Update code & restart" on the Server page.)';
  const d = $('#dirty');
  d.textContent = info.running ? (info.live ? 'Live: nothing to save, changes are in the game' : 'View only while the server runs') : info.dirty ? `${info.dirty} unsaved change${info.dirty === 1 ? '' : 's'}` : 'No unsaved changes';
  d.classList.toggle('on', !!info.dirty);
  $('#save').disabled = info.running || !info.dirty;
  $('#discard').disabled = !info.dirty;
  $('#undo').disabled = RO() || !info.undo;
  $('#redo').disabled = RO() || !info.redo;
  $('#undosave').disabled = info.running || !!info.dirty || !info.backups;
}
async function refreshInfo() {
  const r = await api('/api/info');
  const first = !info.areas.length, gen = info.gen;
  Object.assign(info, r); status();
  if (gen && r.gen !== gen) { softReload(); if (selTile && !$('#tile').contains(document.activeElement)) selectTile(selTile.x, selTile.y); }
  if (r.minimap && !miniOk && !mini.src) { mini.onload = () => { miniOk = true; $('#mini').style.display = 'block'; redraw(); }; mini.src = '/minimap.png'; }
  if (first) redraw();
}

// ---------------------------------------------------------------- Quests page (rail: Quests)
// Item quests: NPCs that want an item and teach a skill / give an item (+ exp) - the #quest list, its order.
// Chain quests: the quest numbers of npctalk.dat (names, journal steps) and which NPCs use them.
let QV = null, QS = null, QSorig = '', QC = null, QCorig = '', QPuz = false, QOpen = new Set();
const qdata = r => [r.data[49], r.data[50], r.data[51], r.data[66], r.hint];
function qSort(list) {          // the order #quest uses: placed ones first, then skill teachers by exp, then item trades
  const key = r => r.order > 0 ? [0, r.order, 0] : [1, r.data[50] ? 0 : 1, r.data[50] ? r.data[51] : r.t];
  return list.sort((a, b) => { const x = key(a), y = key(b); return x[0] - y[0] || x[1] - y[1] || x[2] - y[2] || a.t - b.t; });
}
async function questsLoad() {
  const r = await api('/api/quests');
  if (r.error) return toast(r.error, true);
  QV = r;
  QS = r.simple.map(q => ({ ...q, listed: q.order >= 0, o: JSON.stringify(qdata(q)) }));
  // chain quests with a name, a giver and journal steps go in the same list (#quest shows the part a player is at)
  for (const c of r.chain) {
    if (!c.name || !c.giver || c.steps.length < 2) continue;
    const row = { chain: c.n, cname: c.name, t: -c.n, name: c.gname, sprite: c.sprite, x: c.x, y: c.y, where: c.where, giver: c.giver, parts: c.parts,
                  data: Array(100).fill(0), hint: '', order: c.corder, puzzle: false, count: 1, listed: c.corder >= 0,
                  rew: { ...qRewNone(), rmin: c.crank[0], rmax: c.crank[1] } };
    row.o = JSON.stringify(qdata(row)); QS.push(row);
  }
  qSort(QS);
  QS.forEach(q => { q.o0 = q.listed; q.r0 = JSON.stringify(q.rew); });
  QSorig = JSON.stringify(QS.map(q => [q.t, q.listed, q.rew]));
  QC = JSON.parse(JSON.stringify(r.chain)); QCorig = JSON.stringify(QC.map(c => [c.n, c.name, c.steps]));
  QA = JSON.parse(JSON.stringify(r.clears || [])); QAorig = JSON.stringify(QA); zoneNpcCache = {};
  QK = JSON.parse(JSON.stringify(r.kills || [])); QKorig = qkKey(); QK0 = JSON.stringify(QK);
  questsRender();
}
const qDirtyRows = () => (QS || []).filter(q => JSON.stringify(qdata(q)) !== q.o);
const qOrderDirty = () => QS && JSON.stringify(QS.map(q => [q.t, q.listed, q.rew])) !== QSorig;
const qChainDirty = () => QC && JSON.stringify(QC.map(c => [c.n, c.name, c.steps])) !== QCorig;
const qAnyDirty = () => !!QS && (qDirtyRows().length > 0 || qOrderDirty() || qChainDirty() || qaDirty() || qkDirty());
function gotoNpc(t, tabk) {     // the NPC editor works over the map page
  const b = document.querySelector('nav button[data-m="map"]'); if (b) b.click();
  openTemplate('npc', t);
  if (tabk) setTimeout(() => { if (TP && TP.t === t) { TP.tab = tabk; tplRender(); } }, 400);
}
function qSkillName(n) { return n ? (SKILLS[n] || 'skill ' + n) : ''; }
function questsRender() {
  const el = $('#qp'); el.innerHTML = '';
  if (!QS) { el.innerHTML = '<div class="empty">Loading…</div>'; return; }
  const ro = RO();
  // ---- item quests
  const box = document.createElement('div'); box.className = 'box qitems'; el.appendChild(box);
  const nd = qDirtyRows().length, od = qOrderDirty();
  box.innerHTML = `<div class="qhd"><h3>Item quests · the #quest list</h3>
      <button class="btn sec qnew">+ New quest</button>
      <button class="btn sec qund" ${nd || od ? '' : 'disabled'}>Undo changes</button>
      <button class="btn pri qsave" ${(nd || od) && !ro ? '' : 'disabled'}>Save${nd || od ? ' (' + (nd + (od ? 1 : 0)) + ')' : ''}</button></div>
    <div class="hint">An NPC that <b>wants</b> an item and, for it, <b>teaches a skill</b> and/or <b>gives an item</b>, <b>experience</b> and <b>gold</b>. <b>Times</b>: how often a player can do it, and a smaller reward after the first times. Players see this list with #quest, top to bottom in this order: move a quest with ▲ ▼; untick "Listed" to leave it out. "Says" is the hint #quest &lt;n&gt; shows. ${info.running ? (ro ? '<b style="color:var(--bad)">The game is running without live editing: saving is off.</b>' : 'Saving changes the running game at once (the NPCs respawn with their new reward).') : 'Saving puts the changes in the editor; then <b>Save to the game</b> on the Map page writes them (the order is written at once).'} Changed rows are highlighted.</div>`;
  box.querySelector('.qnew').onclick = questNew;
  box.querySelector('.qund').onclick = () => { if (confirm('Forget your changes to the item quests?')) questsLoad(); };
  box.querySelector('.qsave').onclick = questsSave;
  const sc = document.createElement('div'); sc.className = 'qscroll'; box.appendChild(sc);
  const tb = document.createElement('table'); tb.className = 'qtab'; sc.appendChild(tb);
  tb.innerHTML = '<thead><tr><th></th><th>#</th><th>NPC</th><th>Where</th><th>Wants</th><th>Teaches</th><th>Gives item</th><th>Exp</th><th>Gold</th><th>Settings</th><th>Says (#quest &lt;n&gt;)</th><th>Listed</th><th></th></tr></thead>';
  const body = document.createElement('tbody'); tb.appendChild(body);
  const main = QS.filter(q => !q.puzzle), puz = QS.filter(q => q.puzzle);
  let nr = 0;
  const rowFor = (q, i, list) => {
    const tr = document.createElement('tr');
    if (JSON.stringify(qdata(q)) !== q.o || q.listed !== q.o0 || JSON.stringify(q.rew) !== q.r0) tr.classList.add('ch');
    if (!q.listed || q.puzzle) tr.classList.add('off');
    const td = (cls) => { const c = document.createElement('td'); if (cls) c.className = cls; tr.appendChild(c); return c; };
    const mv = td('mv keep');
    if (!q.puzzle) {
      const up = document.createElement('button'); up.textContent = '▲'; up.title = 'Earlier in the list'; up.disabled = i === 0;
      const dn = document.createElement('button'); dn.textContent = '▼'; dn.title = 'Later in the list'; dn.disabled = i === list.length - 1;
      const sw = (a, b) => { const ia = QS.indexOf(list[a]), ib = QS.indexOf(list[b]); [QS[ia], QS[ib]] = [QS[ib], QS[ia]]; questsRender(); };
      up.onclick = () => sw(i, i - 1); dn.onclick = () => sw(i, i + 1);
      mv.append(up, ' ', dn);
    }
    const nc = td('num'), gives = q.data[50] || q.data[66] || q.data[51] || q.rew.gold || q.rew.st.some(x => x[1] || x[2] || x[3]);
    if (!q.puzzle && q.listed && gives) nc.textContent = ++nr;
    else if (!q.puzzle && q.listed) { nc.textContent = '–'; nc.title = qSpecial(q) ? '#quest leaves it out: its reward is built into the game (' + qSpecial(q) + ')' : '#quest leaves it out: it gives nothing'; }
    const who = td(); const w = document.createElement('div'); w.className = 'who'; w.appendChild(thumb(q.sprite || 0, 30, 30));
    const nmd = document.createElement('div'); nmd.innerHTML = '<a></a><div class="n"></div>'; nmd.firstChild.textContent = q.name; nmd.firstChild.title = 'Open this NPC in the NPC editor';
    nmd.firstChild.onclick = () => gotoNpc(q.t, 'talk');
    nmd.lastChild.textContent = q.extra_of ? `extra quest of template ${q.extra_of} · its own ${q.t}` : `template ${q.t}${q.count ? '' : ' · not in the world'}`; w.appendChild(nmd); who.appendChild(w);
    const special = qSpecial(q);
    if (special) { const sp = document.createElement('div'); sp.className = 'n'; sp.style.color = 'var(--gold2)'; sp.textContent = special; sp.title = 'Built into the game\'s code, not set here'; nmd.appendChild(sp); }
    const wh = td('where'); wh.textContent = (q.where || '–').replace(/^Aston, /, ''); if (/^Aston, /.test(q.where || '')) wh.title = q.where; if (q.x || q.y) { wh.style.cursor = 'pointer'; wh.title = 'Show it on the map'; wh.onclick = () => { const b = document.querySelector('nav button[data-m="map"]'); if (b) b.click(); setTimeout(() => { centerOn(q.x, q.y); selectTile(q.x, q.y); }, 50); }; }
    const re = () => questsRender();
    td().appendChild(qpick(() => q.data[49], v => { q.data[49] = v; re(); }, 'pick one!'));
    td().appendChild(sel([[0, '–'], ...SKILLS.map((s, k) => [k, s]).filter(x => x[0] > 0)], () => q.data[50], v => { q.data[50] = v; re(); }));
    { const gi = document.createElement('div'); gi.className = 'giv'; td().appendChild(gi); gi.appendChild(qpick(() => q.data[66], v => { q.data[66] = v; re(); }, 'nothing'));
      if (q.data[66] && !q.data[50]) { const nn = num(() => q.rew.n || 1, v => { q.rew.n = Math.max(1, Math.min(50, v || 1)); re(); }, 1, 50); nn.className = 'cnt'; nn.title = 'How many of the item it gives (the first reward)'; const x = document.createElement('span'); x.className = 'x'; x.textContent = '×'; gi.prepend(nn, x); } }
    const ex = num(() => q.data[51], v => { q.data[51] = v; re(); }, 0, 99999999); ex.className = 'exp'; td().appendChild(ex);
    td().appendChild(goldIn(() => q.rew.gold, v => { q.rew.gold = v; re(); }));
    const tb2 = document.createElement('button'); tb2.className = 'tm' + (QOpen.has(q.t) ? ' on' : ''); tb2.textContent = QOpen.has(q.t) ? 'Settings ▴' : 'Settings ▾';
    const tsum = document.createElement('div'); tsum.className = 'hint'; tsum.style.cssText = 'margin:3px 0 0;font-size:11px'; tsum.textContent = qTimes(q);
    tb2.title = 'How often a player can do it, and a different reward after the first times'; tb2.onclick = () => { QOpen.has(q.t) ? QOpen.delete(q.t) : QOpen.add(q.t); re(); };
    { const c3 = td(); c3.append(tb2, tsum); }
    const hi = document.createElement('input'); hi.type = 'text'; hi.className = 'hintin'; hi.maxLength = 159; hi.value = q.hint; hi.placeholder = '(nothing)';
    hi.title = '%s = the player\'s name; a text starting with # is a code, not shown'; hi.onchange = () => { q.hint = hi.value; re(); }; td('hintc').appendChild(hi);
    const ls = td('keep');
    if (!q.puzzle) { const c = document.createElement('input'); c.type = 'checkbox'; c.checked = q.listed; c.onchange = () => { q.listed = c.checked; re(); }; ls.appendChild(c); }
    else ls.innerHTML = '<span class="hint" title="Labyrinth and tower trades are puzzle steps: #quest never lists them">puzzle</span>';
    const rm = td('keep'); const x = document.createElement('button'); x.className = 'sm'; x.textContent = 'Remove'; x.title = 'Make this NPC an ordinary one again (wants nothing, gives nothing)';
    x.onclick = () => { if (!confirm(`Take the quest away from ${q.name}? (It will want nothing and give nothing.)`)) return; q.data[49] = q.data[50] = q.data[51] = q.data[66] = 0; q.rew = qRewNone(); re(); };
    rm.appendChild(x);
    if (!q.data[49]) tr.title = 'Wants nothing: saving takes the quest away from this NPC';
    return tr;
  };
  const chainRow = (q, i, list) => {
    const tr = document.createElement('tr'); tr.className = 'chainq';
    if (q.listed !== q.o0 || JSON.stringify(q.rew) !== q.r0) tr.classList.add('ch');
    if (!q.listed) tr.classList.add('off');
    const td = (cls) => { const c = document.createElement('td'); if (cls) c.className = cls; tr.appendChild(c); return c; };
    const mv = td('mv keep');
    const up = document.createElement('button'); up.textContent = '▲'; up.title = 'Earlier in the list'; up.disabled = i === 0;
    const dn = document.createElement('button'); dn.textContent = '▼'; dn.title = 'Later in the list'; dn.disabled = i === list.length - 1;
    const sw = (a, b) => { const ia = QS.indexOf(list[a]), ib = QS.indexOf(list[b]); [QS[ia], QS[ib]] = [QS[ib], QS[ia]]; questsRender(); };
    up.onclick = () => sw(i, i - 1); dn.onclick = () => sw(i, i + 1); mv.append(up, ' ', dn);
    const nc = td('num'); if (q.listed) nc.textContent = ++nr;
    const who = td(); const w = document.createElement('div'); w.className = 'who'; w.appendChild(thumb(q.sprite || 0, 30, 30));
    const nmd = document.createElement('div'); nmd.innerHTML = '<a></a><div class="n"></div>'; nmd.firstChild.textContent = q.name; nmd.firstChild.title = 'Open its Conversations';
    nmd.firstChild.onclick = () => gotoNpc(q.giver, 'conv'); nmd.lastChild.textContent = `chain quest ${q.chain} · template ${q.giver}`; w.appendChild(nmd); who.appendChild(w);
    const wh = td('where'); wh.textContent = (q.where || '–').replace(/^Aston, /, '');
    const parts = q.parts || [];
    const wants = td(); wants.colSpan = 2;
    wants.innerHTML = `<b style="color:var(--gold2)">${esc(q.cname)}</b> <span class="hint">· chain quest, ${parts.length} part${parts.length === 1 ? '' : 's'}</span>`;
    const gv = td(); gv.innerHTML = `<span class="hint">${parts.reduce((n, p) => n + p.items.length, 0)} item${parts.reduce((n, p) => n + p.items.length, 0) === 1 ? '' : 's'} over ${parts.length} parts</span>`;
    const ex = td(); ex.textContent = parts.reduce((n, p) => n + p.exp, 0).toLocaleString(); ex.title = 'All parts together';
    td().textContent = '–';
    const tm = td(); const b2 = document.createElement('button'); b2.className = 'tm' + (QOpen.has(q.t) ? ' on' : ''); b2.textContent = QOpen.has(q.t) ? 'Settings ▴' : 'Settings ▾';
    b2.onclick = () => { QOpen.has(q.t) ? QOpen.delete(q.t) : QOpen.add(q.t); questsRender(); };
    const sm = document.createElement('div'); sm.className = 'hint'; sm.style.cssText = 'margin:3px 0 0;font-size:11px'; sm.textContent = 'chain' + ((q.rew.rmin ?? -1) >= 0 ? ' · ' + RANK_SHORT[q.rew.rmin] + '+' : '');
    tm.append(b2, sm);
    const says = td('hintc'); says.innerHTML = '<span class="hint">#quest shows the journal line of the part a player is at</span>';
    const ls = td('keep'); const c = document.createElement('input'); c.type = 'checkbox'; c.checked = q.listed; c.onchange = () => { q.listed = c.checked; questsRender(); }; ls.appendChild(c);
    td('keep');
    return tr;
  };
  const add = (q, i, list) => { body.appendChild(q.chain ? chainRow(q, i, list) : rowFor(q, i, list)); if (QOpen.has(q.t)) body.appendChild(q.chain ? chainRep(q) : repRow(q)); };
  main.forEach((q, i) => add(q, i, main));
  if (puz.length) {
    const h = document.createElement('tr'); h.innerHTML = `<td colspan="13" class="keep" style="padding-top:14px;color:var(--dim2);font-size:12px"><button class="sm">${QPuz ? 'Hide' : 'Show'}</button> Labyrinth and tower trades · puzzle steps, never in #quest (${puz.length})</td>`; body.appendChild(h);
    h.querySelector('button').onclick = () => { QPuz = !QPuz; questsRender(); };
    if (QPuz) puz.forEach((q, i) => add(q, i, puz));
  }
  killsBox(el);
  // ---- chain quests
  const cb = document.createElement('div'); cb.className = 'box'; el.appendChild(cb);
  const cd = qChainDirty();
  cb.innerHTML = `<div class="qhd"><h3>Chain quests · #journal</h3>
      <button class="btn sec cnew">+ New chain quest</button>
      <button class="btn sec cund" ${cd ? '' : 'disabled'}>Undo changes</button>
      <button class="btn pri csave" ${cd ? '' : 'disabled'}>Save</button></div>
    <div class="hint">Quests made of steps with NPC conversations (each player has 255 quest numbers, all starting at 0). Here: each quest's <b>name</b> and the <b>journal text</b> players read with #journal from that step on. What moves a quest on lives in the NPCs' conversation lines: click an NPC to open its <b>Conversations</b>. Saving goes into the game at once.</div>`;
  cb.querySelector('.cnew').onclick = () => {
    let n = 1; while (QC.some(c => c.n === n)) n++;
    if (n > 255) return toast('All 255 quest numbers are in use.', true);
    QC.push({ n, name: '', steps: [[1, '']], refs: [] }); QC.sort((a, b) => a.n - b.n); questsRender();
    const d = [...document.querySelectorAll('#qp .qchain')].find(x => x.dataset.n == n); if (d) { d.scrollIntoView({ block: 'center' }); d.querySelector('.qch input').focus(); }
  };
  cb.querySelector('.cund').onclick = () => { if (confirm('Forget your changes to the chain quests?')) { QC = JSON.parse(JSON.stringify(QV.chain)); questsRender(); } };
  cb.querySelector('.csave').onclick = chainSave;
  if (!QC.length) cb.insertAdjacentHTML('beforeend', '<div class="empty">No chain quests yet.</div>');
  for (const c of QC) {
    const d = document.createElement('div'); d.className = 'qchain'; d.dataset.n = c.n; cb.appendChild(d);
    d.innerHTML = `<div class="qch"><span class="qn">Quest ${c.n}</span><input type="text" maxlength="60" placeholder="Name players see in #journal"><button class="sm add">+ Step</button><button class="sm del">Delete</button></div>
      <div class="steps"><span class="lb">From step</span><span class="lb">Journal text</span><span></span></div><div class="refs"></div>`;
    const ni = d.querySelector('.qch input'); ni.value = c.name; ni.onchange = () => { c.name = ni.value; questsRender(); };
    d.querySelector('.add').onclick = () => { const m = c.steps.reduce((a, s) => Math.max(a, +s[0]), 0); c.steps.push([m + 1, '']); questsRender(); };
    d.querySelector('.del').onclick = () => {
      if (c.refs.length && !confirm(`Quest ${c.n} is still used by ${c.refs.map(r => r.label).join(', ')}. Delete its name and journal texts anyway? (Their conversation lines stay.)`)) return;
      if (!c.refs.length && !confirm(`Delete quest ${c.n} (${c.name})?`)) return;
      QC.splice(QC.indexOf(c), 1); questsRender();
    };
    const st = d.querySelector('.steps');
    c.steps.forEach((s, k) => {
      const v = document.createElement('input'); v.type = 'number'; v.min = 0; v.value = s[0]; v.onchange = () => { s[0] = Math.max(0, +v.value || 0); questsRender(); };
      const t = document.createElement('input'); t.type = 'text'; t.maxLength = 300; t.value = s[1]; t.placeholder = 'What the journal says from this step on'; t.onchange = () => { s[1] = t.value; questsRender(); };
      const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.title = 'Remove this step text'; x.onclick = () => { c.steps.splice(k, 1); questsRender(); };
      st.append(v, t, x);
    });
    const rf = d.querySelector('.refs');
    if (!c.refs.length) rf.textContent = 'No NPC uses this quest yet: add lines to an NPC\'s Conversations (set / add to quest ' + c.n + ').';
    else {
      rf.append('Used by:');
      c.refs.forEach(r => {
        const b = document.createElement('button'); b.textContent = r.label; const sm = document.createElement('small'); sm.textContent = r.kinds.join(', '); b.appendChild(sm);
        if (typeof r.who === 'number') { b.title = 'Open its Conversations'; b.onclick = () => gotoNpc(r.who, 'conv'); }
        else { const [x, y] = String(r.who).slice(1).split(',').map(Number); b.title = 'Quest rules on the item at ' + x + ',' + y; b.onclick = () => { const nb = document.querySelector('nav button[data-m="map"]'); if (nb) nb.click(); setTimeout(() => { centerOn(x, y); selectTile(x, y); openTemplate('use', [x, y, r.label]); }, 50); }; }
        rf.appendChild(b);
      });
    }
  }
  clearsBox(el);
}
function goldIn(get, set) {         // gold in G (decimals = silver); kept in silver
  const i = document.createElement('input'); i.type = 'number'; i.min = 0; i.step = 1; i.className = 'gold'; i.value = get() ? get() / 100 : 0;
  i.title = 'Gold (1.5 = 1G 50S)'; i.onchange = () => { const v = Math.max(0, Math.round((+i.value || 0) * 100)); i.value = v / 100; set(v); }; return i;
}
const qRewNone = () => ({ lim: 0, first: 0, gold: 0, st: [], rmin: -1, rmax: -1, cls: [], n: 1 });
const qHasCls = r => Array.isArray(r.cls) && r.cls.length > 0;
const RANK_SHORT = ['Pvt', 'PFC', 'LCpl', 'Cpl', 'Sgt', 'SSgt', 'MSgt', 'FSgt', 'SgtM', '2Lt', '1Lt', 'Capt', 'Maj', 'LtCol', 'Col', 'BGen', 'MGen', 'LtGen', 'Gen', 'FM', 'Knight', 'Baron', 'Earl', 'Warlord'];
function qRankText(r) {
  const lo = r.rmin ?? -1, hi = r.rmax ?? -1, n = i => RANK_SHORT[i] || i;
  return lo >= 0 && hi >= 0 ? `rank ${n(lo)}–${n(hi)}` : lo >= 0 ? `rank ${n(lo)}+` : hi >= 0 ? `rank up to ${n(hi)}` : '';
}
function qTimes(q) {
  const rk = qRankText(q.rew);
  return qTimes0(q) + (rk ? ' · ' + rk : '') + (qHasCls(q.rew) ? ' · by class' : '');
}
function qTimes0(q) {
  if (q.data[50]) return 'once (skill)';
  const r = q.rew, n = r.first && r.st.length ? 1 + r.st.length : 1;
  return (r.lim === 1 ? 'once' : r.lim ? r.lim + ' times' : 'forever') + (n > 1 ? `, ${n} rewards` : '');
}
const qOrd = n => n + (n % 10 === 1 && n % 100 !== 11 ? 'st' : n % 10 === 2 && n % 100 !== 12 ? 'nd' : n % 10 === 3 && n % 100 !== 13 ? 'rd' : 'th');
function chainRep(q) {                // a chain quest's settings: its parts, who #quest lists it for, where its lines are
  const tr = document.createElement('tr'); tr.className = 'rep';
  const td = document.createElement('td'); td.colSpan = 13; tr.appendChild(td);
  const g = document.createElement('div'); g.className = 'qrep'; td.appendChild(g);
  const lb = t => { const l = document.createElement('div'); l.className = 'lb'; l.textContent = t; g.appendChild(l); return l; };
  const ln = () => { const r = document.createElement('div'); r.className = 'ln'; g.appendChild(r); return r; };
  const sp = t => { const e = document.createElement('span'); e.textContent = t; return e; };
  lb('A chain quest'); ln().innerHTML = `<span>Quest ${q.chain}, given by <b>${esc(q.name)}</b>. #quest lists one part at a time, the one a player is at (marked »), with that part's journal line.</span>`;
  (q.parts || []).forEach((p, k) => {
    lb(`Part ${k + 1}`);
    const r = ln(); r.style.flexDirection = 'column'; r.style.alignItems = 'flex-start';
    r.append(sp(p.text || '(no journal line)'));
    const w = document.createElement('div'); w.className = 'hint'; w.style.margin = 0;
    w.textContent = `Reward: ${p.items.length ? p.items.join(', ') : 'no item'}${p.exp ? ', ' + p.exp.toLocaleString() + ' exp' : ''}${p.rank >= 0 ? ' · from ' + RANK_NAMES[p.rank] + ' (its lines ask for it)' : ''}`;
    r.append(w);
  });
  lb('Which ranks #quest lists it for');
  const R = q.rew, opts = none => [[-1, none], ...RANK_NAMES.map((n, i) => [i, `${i} · ${n}`])];
  const rr = ln();
  rr.append(sp('from'), sel(opts('any rank'), () => R.rmin ?? -1, v => { R.rmin = v; if (R.rmax >= 0 && v > R.rmax) R.rmax = v; questsRender(); }),
    sp('up to'), sel(opts('no limit'), () => R.rmax ?? -1, v => { R.rmax = v; if (v >= 0 && R.rmin > v) R.rmin = v; questsRender(); }));
  lb('Its items, rewards and steps');
  const r3 = ln();
  const ob = document.createElement('button'); ob.className = 'btn sec'; ob.textContent = `Open ${q.name}'s Conversations`; ob.onclick = () => gotoNpc(q.giver, 'conv');
  r3.append(ob, sp(' · its name and journal lines are under Chain quests below'));
  return tr;
}
function repRow(q) {                  // the Times settings under a quest's row: how often, and the rewards turn-in by turn-in
  const tr = document.createElement('tr'); tr.className = 'rep';
  const td = document.createElement('td'); td.colSpan = 13; tr.appendChild(td);
  const re = () => questsRender(), R = q.rew;
  const g = document.createElement('div'); g.className = 'qrep'; td.appendChild(g);
  { // ranks: who may do it
    const l = document.createElement('div'); l.className = 'lb'; l.textContent = 'Which ranks may do it?'; g.appendChild(l);
    const r = document.createElement('div'); r.className = 'ln'; g.appendChild(r);
    const opts = none => [[-1, none], ...RANK_NAMES.map((n, i) => [i, `${i} · ${n}`])];
    const a = sel(opts('any rank'), () => R.rmin ?? -1, v => { R.rmin = v; if (R.rmax >= 0 && v > R.rmax) R.rmax = v; re(); });
    const b = sel(opts('no limit'), () => R.rmax ?? -1, v => { R.rmax = v; if (v >= 0 && R.rmin > v) R.rmin = v; re(); });
    const sp = t => { const e = document.createElement('span'); e.textContent = t; return e; };
    r.append(sp('from'), a, sp('up to'), b);
    if ((R.rmin ?? -1) >= 0 || (R.rmax ?? -1) >= 0) {
      const h = document.createElement('div'); h.className = 'hint'; h.style.gridColumn = '1 / -1'; h.style.margin = 0;
      h.textContent = 'Players of another rank are told it is not for them yet (or not for their rank) and get the item back; #quest leaves it out for them and shows the ranks in its details.';
      g.appendChild(h);
    }
  }
  { // rewards by class: the classes you pick get their own skill and / or item instead of the row's
    if (!Array.isArray(R.cls)) R.cls = [];
    const l = document.createElement('div'); l.className = 'lb'; l.textContent = 'Rewards by class'; g.appendChild(l);
    const r = document.createElement('div'); r.className = 'ln'; g.appendChild(r);
    if (!R.cls.length) r.appendChild(Object.assign(document.createElement('span'), { className: 'hint', textContent: 'every class gets the row\'s reward' }));
    R.cls.forEach((c, k) => {
      const l2 = document.createElement('div'); l2.className = 'lb'; l2.textContent = 'For'; g.appendChild(l2);
      const r2 = document.createElement('div'); r2.className = 'ln'; r2.style.flexWrap = 'wrap'; g.appendChild(r2);
      const sp = t => { const e = document.createElement('span'); e.textContent = t; return e; };
      if (!Array.isArray(c.s)) c.s = [c.s ?? -1];
      // the skills it teaches these classes: one, or several in turn (each turn-in teaches the next one they don't know yet)
      const sk = document.createElement('span'); sk.style.cssText = 'display:inline-flex;gap:4px;align-items:center;flex-wrap:wrap';
      c.s.forEach((v, j) => {
        if (j) sk.append(Object.assign(document.createElement('span'), { textContent: 'then' }));
        sk.append(sel(j ? SKILLS.map((n, i) => [i, n]).filter(([i]) => i > 0) : [[-1, 'the row\'s skill'], [0, 'no skill'], ...SKILLS.map((n, i) => [i, n]).filter(([i]) => i > 0)],
          () => v, x => { c.s[j] = x; if (j === 0 && x <= 0) c.s.length = 1; re(); }));
        if (j) { const xx = document.createElement('button'); xx.className = 'sm'; xx.textContent = '×'; xx.title = 'Remove this skill'; xx.onclick = () => { c.s.splice(j, 1); re(); }; sk.append(xx); }
      });
      if (c.s[0] > 0 && c.s.length < 4) { const ad2 = document.createElement('button'); ad2.className = 'sm'; ad2.textContent = '+ then…'; ad2.title = 'Another skill after this one: the next turn-in teaches it (e.g. Stun, then Immunity)';
        ad2.onclick = () => { c.s.push(c.s[c.s.length - 1]); re(); }; sk.append(ad2); }
      const it = c.i < 0 ? Object.assign(document.createElement('button'), { className: 'sm', textContent: 'the row\'s item', title: 'Click to give these classes their own item',
        onclick: () => { c.i = 0; re(); } }) : qpick(() => c.i, x => { c.i = x; re(); }, 'nothing');
      const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.title = 'Remove this class reward';
      x.onclick = () => { R.cls.splice(k, 1); re(); };
      r2.append(classChips(() => c.c, v => { c.c = v; re(); }), sp('teaches'), sk, sp('gives'), it);
      if (c.i >= 0) { const b = document.createElement('button'); b.className = 'sm'; b.textContent = 'row\'s item'; b.title = 'Give these classes the row\'s item again'; b.onclick = () => { c.i = -1; re(); }; r2.append(b); }
      r2.append(x);
    });
    const ad = document.createElement('button'); ad.className = 'sm'; ad.textContent = '+ Add a class reward';
    ad.title = 'Pick the classes, then what they learn and get instead of the row\'s reward';
    ad.onclick = () => { R.cls.push({ c: 'templar', s: [-1], i: -1 }); re(); };
    const l3 = document.createElement('div'); l3.className = 'lb'; g.appendChild(l3);
    const r3 = document.createElement('div'); r3.className = 'ln'; g.appendChild(r3); r3.appendChild(ad);
    if (R.cls.length) {
      const h = document.createElement('div'); h.className = 'hint'; h.style.gridColumn = '1 / -1'; h.style.margin = 0;
      h.textContent = 'Click the classes a reward is for (gold = picked). The first rule with the player\'s class counts; other classes get the row\'s reward. Its skill is taught instead of the row\'s (or none; with "then", each turn-in teaches the next skill they don\'t know yet and the NPC tells them to come back for it), its item given instead of the row\'s item (the first reward, and later steps that give the row\'s item). Exp, gold, times and ranks are the same for every class. #quest shows each player their own.';
      g.appendChild(h);
    }
  }
  if (q.data[50]) {
    const h = document.createElement('div'); h.className = 'hint'; h.style.gridColumn = '1 / -1'; h.style.margin = 0;
    h.textContent = 'A skill teacher: each player can do it once (a player who knows the skill already is turned away). Its exp and gold are given with the skill.';
    g.appendChild(h); return tr;
  }
  const mode = R.lim === 1 ? 'once' : R.lim ? 'n' : 'ever';
  const lb = t => { const l = document.createElement('div'); l.className = 'lb'; l.textContent = t; g.appendChild(l); return l; };
  const ln = () => { const r = document.createElement('div'); r.className = 'ln'; g.appendChild(r); return r; };
  lb('How often can a player do it?');
  const r1 = ln();
  const seg = document.createElement('div'); seg.className = 'seg';
  seg.innerHTML = `<button data-m="once" class="${mode === 'once' ? 'on' : ''}">Once</button><button data-m="n" class="${mode === 'n' ? 'on' : ''}">A number of times</button><button data-m="ever" class="${mode === 'ever' ? 'on' : ''}">Forever</button>`;
  seg.querySelectorAll('button').forEach(b => b.onclick = () => { R.lim = b.dataset.m === 'once' ? 1 : b.dataset.m === 'n' ? Math.max(2, R.lim || 3) : 0; re(); });
  r1.appendChild(seg);
  if (mode === 'n') { const n = num(() => R.lim, v => { R.lim = Math.max(2, v); re(); }, 2, 65000); r1.append(n, 'times per player'); }
  const note = t => { const h = document.createElement('div'); h.className = 'hint'; h.style.gridColumn = '1 / -1'; h.style.margin = 0; h.textContent = t; g.appendChild(h); };
  if (R.lim === 1) { note('After that the NPC says it doesn\'t need any more and hands the item back.'); return tr; }
  const on = R.first > 0 && R.st.length > 0;
  const l2 = lb(''); l2.appendChild(chk('Rewards change with each turn-in', () => on, v => {
    if (v) { R.first = 1; if (!R.st.length) R.st = [[0, q.data[66], 0, 0]]; } else { R.first = 0; R.st = []; } re(); }));
  const sp = t => { const e = document.createElement('span'); e.textContent = t; return e; };
  if (!on) { ln().textContent = 'Every time: the reward in the row above.'; }
  else {
    ln().textContent = 'Each row: the reward for those turn-ins. The last row is given from then on.';
    // turn-in ranges: the row above for the first R.first times, then each step for its times, the last one from then on
    let from = 1;
    const range = (a, n, last) => last ? `${qOrd(a)} time and after` : n === 1 ? `${qOrd(a)} time` : `${qOrd(a)} – ${qOrd(a + n - 1)} time`;
    lb(range(from, R.first, false));
    const r0 = ln(); r0.append(num(() => R.first, v => { R.first = Math.max(1, v); re(); }, 1, 65000), sp('time' + (R.first === 1 ? '' : 's') + ': the reward in the row above (' + ([q.data[66] && iname(q.data[66]), q.data[51] && q.data[51].toLocaleString() + ' exp', R.gold && (R.gold / 100) + 'G'].filter(Boolean).join(', ') || 'nothing') + ')'));
    from += R.first;
    R.st.forEach((st, k) => {
      const last = k === R.st.length - 1;
      lb(range(from, st[0] || 1, last));
      const r = ln();
      if (!last) r.append(num(() => st[0], v => { st[0] = Math.max(1, v); re(); }, 1, 65000), sp('time' + (st[0] === 1 ? '' : 's') + ':'));
      else r.append(sp(R.lim ? `until the ${qOrd(R.lim)}:` : 'every time:'));
      const ex = num(() => st[2], v => { st[2] = v; re(); }, 0, 99999999); ex.style.width = '86px';
      const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.title = 'Remove this step';
      x.onclick = () => { R.st.splice(k, 1); if (R.st.length) R.st[R.st.length - 1][0] = 0; else R.first = 0; re(); };
      r.append(sp('item'), qpick(() => st[1], v => { st[1] = v; re(); }, 'nothing'), sp('exp'), ex, sp('gold'), goldIn(() => st[3], v => { st[3] = v; re(); }), x);
      if (!last) from += st[0] || 1;
    });
    lb('');
    const ad = document.createElement('button'); ad.className = 'sm'; ad.textContent = '+ Add a step';
    ad.title = 'Another reward before the last one (e.g. 10,000 exp, then 7,500, then 5,000, then only the potion)';
    ad.onclick = () => { const L = R.st[R.st.length - 1]; R.st.splice(R.st.length - 1, 0, [1, L[1], L[2], L[3]]); if (R.st.length > 7) R.st.length = 7; re(); };
    const ar = ln(); ar.appendChild(ad); if (R.st.length >= 7) ad.disabled = true;
  }
  if (R.lim) note(`After ${R.lim} times the NPC says it doesn't need any more and hands the item back. #quest shows players how many times are left.`);
  return tr;
}
function qSpecial(q) {              // rewards built into the game's code (driver.c), shown so the row doesn't look empty
  if (q.t === 518 && q.data[49] === 740) return 'built in: +25 Stronghold points (spent by asking him POINTS / BUY …)';
  return '';
}
// ---- kill quests (Quests page, second box): "kill 5 Spiders" for a giver; players say QUEST to it, list with #kills
let QK = null, QKorig = '', QK0 = '[]', QKopen = new Set();
const KQF = ['id', 'giver', 'count', 'limit', 'exp', 'gold', 'item', 'skill', 'first', 'st', 'kill', 'zone', 'label', 'rmin', 'rmax', 'vmin', 'vmax', 'cls', 'tlimit', 'cool', 'txt', 'req', 'sets'];
const qkKey = () => JSON.stringify((QK || []).map(k => KQF.map(f => k[f])));
const qkDirty = () => QK && qkKey() !== QKorig;
const KQ_TXT = [['offer', 'Offers it', null], ['accept', 'Player says yes', 'Good. Come back to me when it is done, %s.'],
  ['busy', 'Not done yet', 'Come back when the task is done, %s.'], ['done', 'Hands it in', 'Well done, %s! Here is your reward.'],
  ['low', 'Rank too low', 'You should get stronger first, %s.'], ['high', 'Rank too high', 'You are a bit too strong for this task, %s.'],
  ['class', 'Wrong class', 'This task is not for one of your kind, %s.'], ['max', 'Done all times', 'I have no more tasks for you, %s.'],
  ['late', 'Ran out of time', 'You took too long, %s. Ask me again if you want to try once more.'],
  ['wait', 'Not again yet', 'Come back later, %s. I have nothing for you right now.'], ['full', 'Backpack full', 'Make room in your backpack first, %s, then come back.'],
  ['req', 'Requirements not met', '(says nothing: the quest stays hidden)']];
function kqNpcPick(anchor, done, title) {     // choose an NPC template (each placed NPC has its own)
  const p = $('#ipop'), r = anchor.getBoundingClientRect();
  p.style.display = 'flex'; p.style.left = Math.min(window.innerWidth - 350, r.left) + 'px'; p.style.top = Math.min(window.innerHeight - 390, r.bottom + 4) + 'px';
  const q = p.querySelector('input'), lst = p.querySelector('.lst'); q.value = ''; q.placeholder = title;
  const fillL = () => {
    const s = q.value.trim().toLowerCase();
    const rows = (pal.npcs || []).filter(t => !s || t[1].toLowerCase().includes(s) || String(t[0]) === s).slice(0, 80);
    lst.innerHTML = '';
    for (const t of rows) {
      const e = document.createElement('div'); e.className = 'r'; e.append(thumb(t[2], 26));
      const a = document.createElement('span'); a.textContent = t[1] + (t[4] ? '' : ' · not in the world'); e.append(a);
      const n2 = document.createElement('span'); n2.className = 'n'; n2.textContent = t[0]; e.append(n2);
      e.onmousedown = ev => { ev.preventDefault(); p.style.display = 'none'; done(t); };
      lst.append(e);
    }
  };
  q.oninput = fillL; fillL(); setTimeout(() => q.focus(), 0);
}
// what to kill: rules joined by |  ·  a name (* = anything), #templates, @enemy; !rule = never counts
const kqTok = k => k.kill.split('|').map(s => s.trim()).filter(Boolean);
function kqRule(t) {            // a rule -> {ex, kind, v, text}
  const ex = t.startsWith('!'); const s = ex ? t.slice(1).trim() : t; let kind, v;
  if (s === '@enemy') { kind = 'enemy'; v = ''; }
  else if (s.startsWith('#')) { kind = 'tpl'; v = s.slice(1); }
  else if (s.length > 2 && s.startsWith('*') && s.endsWith('*') && !s.slice(1, -1).includes('*')) { kind = 'has'; v = s.slice(1, -1); }
  else if (s.endsWith('*') && !s.slice(0, -1).includes('*')) { kind = 'starts'; v = s.slice(0, -1); }
  else if (s.includes('*')) { kind = 'glob'; v = s; }
  else { kind = 'is'; v = s; }
  const tn = n => { const x = (pal.npcs || []).find(r => r[0] === +n); return x ? `${x[1]} (${n})` : n; };
  const text = kind === 'enemy' ? 'any enemy' : kind === 'tpl' ? 'template ' + v.split(/[ ,#]+/).filter(Boolean).map(tn).join(', ')
    : kind === 'has' ? `name contains "${v}"` : kind === 'starts' ? `name starts with "${v}"` : kind === 'glob' ? `name like "${v}"` : `"${v}"`;
  return { ex, kind, v, text };
}
const kqMake = (kind, v) => { v = v.trim().toLowerCase(); return kind === 'enemy' ? '@enemy' : kind === 'tpl' ? '#' + v.replace(/^#/, '').replace(/\s+/g, '') : kind === 'has' ? `*${v}*` : kind === 'starts' ? v + '*' : v; };
function kqLabel(k) {           // what the counter says, as the game makes it
  if (k.label.trim()) return k.label.trim();
  const inc = kqTok(k).filter(t => !t.startsWith('!'));
  if (!inc.length) return 'enemies';
  const s = inc[0]; let w;
  if (s === '@enemy') return k.count > 1 ? 'enemies' : 'enemy';
  if (s.startsWith('#')) { const t = parseInt(s.slice(1)), x = (pal.npcs || []).find(r => r[0] === t); if (!x) return 'enemies'; w = x[1]; }
  else { w = s.replace(/\*/g, '').trim(); if (!w) return 'enemies'; w = w[0].toUpperCase() + w.slice(1); }
  return k.count > 1 && !/s$/i.test(w) ? w + 's' : w;      // as the game: "Spiders", not for 1 or a name ending in s
}
const kqMinText = m => !m ? '' : m < 60 ? m + ' min' : m < 1440 ? (m % 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : m / 60 + 'h') : (m % 1440 ? `${Math.floor(m / 1440)}d ${Math.floor(m % 1440 / 60)}h` : m / 1440 + 'd');
function kqMinutes(get, set) {   // a number and a unit (minutes / hours / days); 0 = none
  const d = document.createElement('div'); d.className = 'ipick';
  const m = get(), unit = m && m % 1440 === 0 ? 1440 : m && m % 60 === 0 ? 60 : 1;
  const n = document.createElement('input'); n.type = 'number'; n.min = 0; n.value = m / unit; n.style.width = '70px';
  const u = document.createElement('select'); u.innerHTML = '<option value="1">minutes</option><option value="60">hours</option><option value="1440">days</option>'; u.value = unit;
  const upd = () => set(Math.max(0, Math.round((+n.value || 0) * +u.value)));
  n.onchange = upd; u.onchange = upd; d.append(n, u); return d;
}
function killsBox(el) {
  const kb = document.createElement('div'); kb.className = 'box'; el.appendChild(kb);
  const d = qkDirty(), ro = RO();
  kb.innerHTML = `<div class="qhd"><h3>Kill quests · #kills</h3>
      <button class="btn sec knew">+ New kill quest</button>
      <button class="btn sec kund" ${d ? '' : 'disabled'}>Undo changes</button>
      <button class="btn pri ksave" ${d && !ro ? '' : 'disabled'}>Save</button></div>
    <div class="hint">"Kill 5 Spiders" for an NPC. A player says <b>QUEST</b> (or task, job, work) to the giver, or the giver offers it when it greets them; <b>YES</b> takes it. Then that player's kills count ("Spiders: 3/5"; the killer, a Ghost Companion's master, and group members who can see them), and coming back hands it in. A giver offers its quests one at a time, top to bottom. Players see them all with <b>#kills</b>. Every setting left empty means "no limit". Changing what to kill, how many, the zone, the monster ranks or the giver starts the players' progress on that quest again. Saving goes into the game at once.</div>`;
  kb.querySelector('.knew').onclick = () => {
    let id = 1; while (QK.some(k => k.id === id)) id++;
    if (id > 64) return toast('At most 64 kill quests.', true);
    kqNpcPick(kb.querySelector('.knew'), async t => {
      const g = await api('/api/kqgiver', { t: t[0] });
      QK.push({ id, giver: t[0], count: 5, limit: 1, exp: 0, gold: 0, item: 0, skill: 0, first: 0, st: [], kill: '', zone: '', label: '', rmin: -1, rmax: -1, vmin: -1, vmax: -1, cls: '', tlimit: 0, cool: 0, txt: {}, req: [], sets: [], g });
      QKopen.add(id); questsRender(); toast(`New kill quest for ${t[1]}: set what to kill and the reward, then Save.`);
    }, 'Who gives the quest? Name or template number');
  };
  kb.querySelector('.kund').onclick = () => { if (confirm('Forget your changes to the kill quests?')) { QK = JSON.parse(QK0); questsRender(); } };
  kb.querySelector('.ksave').onclick = async () => {
    const bad = QK.find(k => !kqTok(k).some(t => !t.startsWith('!'))); if (bad) return toast(`Kill quest ${QK.indexOf(bad) + 1} (${bad.g.name}): what should be killed?`, true);
    const r = await api('/api/killquests', { kills: QK.map(k => Object.fromEntries(KQF.map(f => [f, k[f]]))) });
    toast(r.error || 'Kill quests: ' + r.msg, !!r.error); if (!r.error) { QKorig = qkKey(); QK0 = JSON.stringify(QK); } questsRender();
  };
  if (!QK.length) kb.insertAdjacentHTML('beforeend', '<div class="empty">No kill quests yet: + New kill quest, then pick who gives it.</div>');
  const re = () => questsRender();
  const zones = [...new Set((info.areas || []).map(a => a[4]))].sort((a, b) => a.localeCompare(b));
  if (!$('#kqzones')) { const dl = document.createElement('datalist'); dl.id = 'kqzones'; dl.innerHTML = zones.map(n => `<option value="${esc(n)}">`).join(''); document.body.append(dl); }
  const rankOpts = none => [[-1, none], ...RANK_NAMES.map((n, i) => [i, `${i} · ${n}`])];
  const sp = t => Object.assign(document.createElement('span'), { textContent: t });
  QK.forEach((k, i) => {
    if (!k.txt) k.txt = {}; if (!Array.isArray(k.st)) k.st = [];
    const c = document.createElement('div'); c.className = 'qchain kq'; kb.appendChild(c);
    const hd = document.createElement('div'); hd.className = 'qch'; c.appendChild(hd);
    const qn = document.createElement('span'); qn.className = 'qn'; qn.textContent = 'Kill quest ' + (i + 1); hd.appendChild(qn);
    const gb = document.createElement('button'); gb.className = 'kgiver'; gb.title = 'Pick another giver';
    gb.append(thumb(k.g.sprite || 0, 26, 26)); gb.append(sp(`${k.g.name} · ${k.giver}`));
    gb.onclick = () => kqNpcPick(gb, async t => { k.giver = t[0]; k.g = await api('/api/kqgiver', { t: t[0] }); re(); }, 'Who gives the quest? Name or template number');
    hd.appendChild(gb);
    const wh = sp((k.g.where || '').replace(/^Aston, /, '') || (k.g.count ? '' : 'not in the world')); wh.className = 'hint'; wh.style.margin = '0'; hd.appendChild(wh);
    const sum = sp(`Kill ${k.count} ${kqLabel(k)}${k.zone ? ' in ' + k.zone : ''}`); sum.className = 'ksum'; hd.appendChild(sum);
    hd.appendChild(Object.assign(document.createElement('span'), { style: 'flex:1' }));
    const tg = document.createElement('button'); tg.className = 'sm'; tg.textContent = QKopen.has(k.id) ? 'Close' : 'Edit'; tg.onclick = () => { QKopen.has(k.id) ? QKopen.delete(k.id) : QKopen.add(k.id); re(); };
    const op = document.createElement('button'); op.className = 'sm'; op.textContent = 'Open NPC'; op.title = 'Open the giver in the NPC editor'; op.onclick = () => gotoNpc(k.giver, 'behave');
    const up = document.createElement('button'); up.className = 'sm'; up.textContent = '▲'; up.title = 'Earlier (a giver offers its quests top to bottom)'; up.disabled = i === 0;
    up.onclick = () => { [QK[i - 1], QK[i]] = [QK[i], QK[i - 1]]; re(); };
    const dn = document.createElement('button'); dn.className = 'sm'; dn.textContent = '▼'; dn.title = 'Later'; dn.disabled = i === QK.length - 1;
    dn.onclick = () => { [QK[i + 1], QK[i]] = [QK[i], QK[i + 1]]; re(); };
    const del = document.createElement('button'); del.className = 'sm'; del.textContent = 'Delete'; del.onclick = () => { if (confirm(`Delete kill quest ${i + 1} (${k.g.name})?`)) { QK.splice(i, 1); re(); } };
    hd.append(tg, op, up, dn, del);
    // the short summary line
    const rs = [k.skill && SKILLS[k.skill], k.exp && k.exp.toLocaleString() + ' exp', k.gold && k.gold / 100 + 'G', k.item && iname(k.item)].filter(Boolean).join(', ') || 'no reward';
    const lim = [k.limit === 1 ? 'once' : k.limit ? k.limit + ' times' : 'forever', k.first && k.st.length ? (1 + k.st.length) + ' rewards' : '',
      (k.rmin >= 0 || k.rmax >= 0) && qRankText({ rmin: k.rmin, rmax: k.rmax }), (k.vmin >= 0 || k.vmax >= 0) && 'monster ' + qRankText({ rmin: k.vmin, rmax: k.vmax }),
      k.cls && 'some classes', k.req && k.req.length && k.req.length + ' requirement' + (k.req.length === 1 ? '' : 's'), k.tlimit && kqMinText(k.tlimit) + ' to finish', k.cool && k.limit !== 1 && 'again after ' + kqMinText(k.cool)].filter(Boolean).join(' · ');
    const sl = document.createElement('div'); sl.className = 'hint'; sl.style.margin = '4px 0 0'; sl.textContent = `Reward: ${rs} · ${lim}`; c.appendChild(sl);
    if (!kqTok(k).some(t => !t.startsWith('!'))) { c.classList.add('need'); QKopen.add(k.id); }
    if (!QKopen.has(k.id)) return;
    const body = document.createElement('div'); body.className = 'kbody'; c.appendChild(body);
    const sec = (t, h) => { const s2 = document.createElement('div'); s2.className = 'ksec'; s2.innerHTML = `<h4>${t}</h4>` + (h ? `<div class="hint">${h}</div>` : ''); body.appendChild(s2); const g = document.createElement('div'); g.className = 'kgrid'; s2.appendChild(g); return g; };
    const fld = (g, label, inp, wide) => { const l = document.createElement('label'); if (wide) l.className = 'wide'; l.append(sp(label), inp); g.appendChild(l); return l; };
    // ---- what to kill
    const g1 = sec('What to kill', 'Every rule in the list counts; an "except" rule never counts. <b>name contains</b> "spider" also counts Weak Spider and Strong Spider; <b>name is</b> only that exact name. Pick a zone to see the NPCs living there and click the ones that count.');
    fld(g1, 'How many', num(() => k.count, v => { k.count = v; re(); }, 1, 60000));
    const zn = txt(() => k.zone, v => k.zone = v, 60); zn.placeholder = '(anywhere)'; zn.setAttribute('list', 'kqzones');
    zn.onchange = () => { const z = zones.find(x => x.toLowerCase() === zn.value.trim().toLowerCase()); k.zone = z || zn.value.trim(); if (k.zone && !z) toast('No zone called "' + k.zone + '": pick one from the list.', true); re(); };
    fld(g1, 'In the zone', zn);
    const lb = txt(() => k.label, v => k.label = v, 60); lb.placeholder = kqLabel(Object.assign({}, k, { label: '' })); lb.onchange = re; fld(g1, 'Counter calls them', lb);
    const vr = document.createElement('div'); vr.className = 'ipick';
    vr.append(sel(rankOpts('any'), () => k.vmin, v => { k.vmin = v; if (k.vmax >= 0 && v > k.vmax) k.vmax = v; re(); }), sp('to'), sel(rankOpts('any'), () => k.vmax, v => { k.vmax = v; if (v >= 0 && k.vmin > v) k.vmin = v; re(); }));
    fld(g1, 'Monster rank', vr).title = 'Only monsters of these ranks count (e.g. pentagram monsters of some ranks)';
    const rl = document.createElement('div'); rl.className = 'krules'; fld(g1, 'Counts', rl).classList.add('full');
    const toks = kqTok(k);
    const setToks = a => { k.kill = a.join('|'); re(); };
    if (!toks.length) rl.append(sp('nothing yet: add a rule below'));
    toks.forEach((t, j) => {
      const r = kqRule(t), ch = document.createElement('span'); ch.className = 'kchip' + (r.ex ? ' ex' : '');
      ch.textContent = (r.ex ? 'except ' : '') + r.text;
      const x = document.createElement('button'); x.textContent = '×'; x.title = 'Remove'; x.onclick = () => setToks(toks.filter((_, n) => n !== j)); ch.append(x); rl.append(ch);
    });
    const ad = document.createElement('div'); ad.className = 'ipick'; ad.style.flexWrap = 'wrap';
    const es = document.createElement('select'); es.innerHTML = '<option value="0">counts:</option><option value="1">except (never counts):</option>';
    const ms = document.createElement('select'); ms.innerHTML = '<option value="has">name contains</option><option value="is">name is</option><option value="starts">name starts with</option><option value="tpl">template numbers</option>';
    const vt = document.createElement('input'); vt.type = 'text'; vt.placeholder = 'spider'; vt.style.width = '150px';
    const ex = () => es.value === '1';
    const add = () => { if (!vt.value.trim()) return; setToks([...toks, (ex() ? '!' : '') + kqMake(ms.value, vt.value)]); };
    vt.onkeydown = e => { if (e.key === 'Enter') add(); };
    const ab = document.createElement('button'); ab.className = 'sm'; ab.textContent = '+ Add'; ab.onclick = add;
    const pk = document.createElement('button'); pk.className = 'sm'; pk.textContent = 'Pick NPC…'; pk.title = 'Add an NPC by its name';
    pk.onclick = () => kqNpcPick(pk, t => setToks([...toks, (ex() ? '!' : '') + kqMake('is', t[1])]), 'Which NPC? (its name counts)');
    const ae = document.createElement('button'); ae.className = 'sm'; ae.textContent = '+ Any enemy'; ae.title = 'Every NPC that is an enemy (with a zone: every enemy in that zone)';
    ae.onclick = () => { if (!toks.includes('@enemy')) setToks([...toks, '@enemy']); };
    ad.append(es, ms, vt, ab, pk, ae);
    const adl = document.createElement('label'); adl.className = 'full'; adl.append(sp('Add a rule'), ad); g1.appendChild(adl);
    const raw = txt(() => k.kill, v => k.kill = v, 300); raw.onchange = re; raw.title = 'The rules as the game reads them: joined by |; * = anything; #390,391 = templates; @enemy = any enemy; ! = except';
    fld(g1, 'As text (advanced)', raw).classList.add('full');
    if (k.zone) {     // the NPCs of the zone: click a name to count it (or not)
      const zl = document.createElement('div'); zl.className = 'kzone'; const zlab = document.createElement('label'); zlab.className = 'full';
      zlab.append(sp(`NPCs living in ${k.zone}: click a name to count it, again to stop (dim = not an enemy)`), zl); g1.appendChild(zlab);
      zl.textContent = 'Loading…';
      zoneNpcs(k.zone).then(list => {
        zl.textContent = '';
        const byName = {}; list.forEach(n => { (byName[n.name] = byName[n.name] || { n: 0, kind: n.kind, sprite: n.sprite }).n++; });
        const names = Object.keys(byName).sort((a, b) => (byName[a].kind !== 'enemy') - (byName[b].kind !== 'enemy') || a.localeCompare(b));
        if (!names.length) zl.textContent = 'No NPC spawns in this zone.';
        for (const nm of names) {
          const t2 = nm.toLowerCase(), on = toks.includes(t2), b = document.createElement('button'); b.type = 'button';
          b.className = 'kchip pick' + (on ? ' on' : '') + (byName[nm].kind !== 'enemy' ? ' fr' : '');
          b.append(thumb(byName[nm].sprite || 0, 20, 20), sp(`${nm} ×${byName[nm].n}`)); b.title = byName[nm].kind;
          b.onclick = ev => { ev.preventDefault(); setToks(on ? toks.filter(x => x !== t2) : [...toks, t2]); };
          zl.append(b);
        }
      });
    }
    // ---- who can take it
    const g2 = sec('Who can take it, and when');
    const pr = document.createElement('div'); pr.className = 'ipick';
    pr.append(sel(rankOpts('any'), () => k.rmin, v => { k.rmin = v; if (k.rmax >= 0 && v > k.rmax) k.rmax = v; re(); }), sp('to'), sel(rankOpts('any'), () => k.rmax, v => { k.rmax = v; if (v >= 0 && k.rmin > v) k.rmin = v; re(); }));
    fld(g2, 'Player rank', pr, true);
    const cw = document.createElement('div'); cw.className = 'ipick'; cw.style.flexWrap = 'wrap';
    cw.append(chk('Only some classes', () => !!k.cls, v => { k.cls = v ? CLASS_LIST.map(x => x[0]).join('|') : ''; re(); }));
    if (k.cls) cw.append(classChips(() => k.cls, v => { k.cls = v; re(); }));
    fld(g2, 'Classes', cw).classList.add('full');
    fld(g2, 'Time to finish (0 = no limit)', kqMinutes(() => k.tlimit, v => { k.tlimit = v; re(); }));
    if (k.limit !== 1) fld(g2, 'Wait before doing it again', kqMinutes(() => k.cool, v => { k.cool = v; re(); }));
    // ---- requirements: any "if" condition, like conversation lines (quest step, skill, carried item, money, area...)
    const OPN2 = [['=', 'is'], ['!=', 'is not'], ['<', 'is below'], ['>', 'is above'], ['<=', 'is at most'], ['>=', 'is at least']];
    const selS2 = (opts, get, set) => { const s3 = document.createElement('select'); s3.innerHTML = opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join(''); s3.value = get(); s3.onchange = () => set(s3.value); return s3; };
    const qOpts = cur => {      // the chain quests (names), a few free numbers after them, and the one in use
      const ns = new Set((QC || []).map(c2 => c2.n)); const top = Math.max(0, ...ns); for (let n = top + 1; n <= Math.min(255, top + 5); n++) ns.add(n); if (cur) ns.add(+cur);
      return [...ns].sort((a, b) => a - b).map(n => { const c2 = (QC || []).find(x => x.n === n); return [n, c2 && c2.name ? `${n} · ${c2.name}` : `${n} · (unnamed)`]; });
    };
    if (!Array.isArray(k.req)) k.req = []; if (!Array.isArray(k.sets)) k.sets = [];
    const rq = document.createElement('div'); rq.className = 'ksteps';
    k.req.forEach((cd, j) => {
      const r = document.createElement('div');
      const ty = selS2([['quest', 'quest step'], ['skill', 'skill'], ['has', 'carries the item'], ['hasnot', 'does not carry the item'], ['gold', 'money (silver)'], ['area', 'is in the area']], () => cd.type,
        v => { k.req[j] = v === 'quest' ? { type: v, n: (QC && QC[0] ? QC[0].n : 1), op: '>=', v: 1 } : v === 'skill' ? { type: v, n: 12, op: '>', v: 0 } : v === 'gold' ? { type: v, op: '>=', v: 100 } : v === 'done' ? { type: v, t: (TP && TP.kind === 'npc' ? +TP.t : 1), op: '>=', v: 1 } : v === 'area' ? { type: v, s: '' } : { type: v, t: 0 }; re(); });
      r.append(ty);
      if (cd.type === 'quest') r.append(sel(qOpts(cd.n), () => cd.n, v => { cd.n = v; re(); }), selS2(OPN2, () => cd.op, v => { cd.op = v; re(); }), num(() => cd.v, v => { cd.v = v; re(); }, 0, 65535));
      else if (cd.type === 'skill') r.append(sel(SKILLS.map((s2, n) => [n, s2]), () => cd.n, v => { cd.n = v; re(); }), selS2(OPN2, () => cd.op, v => { cd.op = v; re(); }), num(() => cd.v, v => { cd.v = v; re(); }, 0, 255), sp('(0 = doesn\'t know it)'));
      else if (cd.type === 'gold') r.append(selS2(OPN2, () => cd.op, v => { cd.op = v; re(); }), num(() => cd.v, v => { cd.v = v; re(); }, 0));
      else if (cd.type === 'area') { const ai = txt(() => cd.s, v => cd.s = v, 60); ai.placeholder = 'part of an area name'; ai.setAttribute('list', 'kqzones'); ai.onchange = re; r.append(ai); }
      else r.append(qpick(() => cd.t, v => { cd.t = v; re(); }, 'pick one!'));
      const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.title = 'Remove'; x.onclick = ev => { ev.preventDefault(); k.req.splice(j, 1); re(); }; r.append(x);
      rq.append(r);
    });
    const ra = document.createElement('button'); ra.className = 'sm'; ra.textContent = '+ Requirement';
    ra.onclick = ev => { ev.preventDefault(); k.req.push({ type: 'quest', n: (QC && QC[0] ? QC[0].n : 1), op: '>=', v: 1 }); re(); };
    const r8 = document.createElement('div'); r8.append(ra); if (!k.req.length) r8.append(sp('none: everyone (who fits the rank and class) can take it')); rq.append(r8);
    const rql = document.createElement('label'); rql.className = 'full'; rql.append(sp('Requirements (all must fit; until then the quest is hidden: not offered, not in #kills)'), rq); g2.appendChild(rql);
    // ---- rewards
    const g3 = sec('Rewards');
    const seg = document.createElement('div'); seg.className = 'seg'; const md = k.limit === 1 ? 'once' : k.limit ? 'n' : 'ever';
    seg.innerHTML = `<button data-m="once" class="${md === 'once' ? 'on' : ''}">Once</button><button data-m="n" class="${md === 'n' ? 'on' : ''}">A number of times</button><button data-m="ever" class="${md === 'ever' ? 'on' : ''}">Forever</button>`;
    seg.querySelectorAll('button').forEach(b => b.onclick = ev => { ev.preventDefault(); k.limit = b.dataset.m === 'once' ? 1 : b.dataset.m === 'n' ? Math.max(2, k.limit || 3) : 0; re(); });
    const tw = document.createElement('div'); tw.className = 'ipick'; tw.append(seg); if (md === 'n') tw.append(num(() => k.limit, v => { k.limit = Math.max(2, v); re(); }, 2, 60000), 'times');
    fld(g3, 'How often per player', tw, true);
    const steps = k.limit !== 1 && k.first > 0 && k.st.length > 0;
    const head = steps ? (k.first === 1 ? '1st time' : `1st – ${qOrd(k.first)} time`) : 'Every time';
    fld(g3, head + ': exp', num(() => k.exp, v => { k.exp = v; re(); }, 0, 99999999));
    fld(g3, 'Gold', goldIn(() => k.gold, v => { k.gold = v; re(); }));
    fld(g3, 'Item', qpick(() => k.item, v => { k.item = v; re(); }, 'nothing'));
    fld(g3, 'Teaches (with this reward)', sel([[0, '–'], ...SKILLS.map((s2, n) => [n, s2]).filter(x => x[0] > 0)], () => k.skill, v => { k.skill = v; re(); }));
    if (k.limit !== 1) {
      const cl = document.createElement('label'); cl.className = 'full';
      cl.append(chk('Rewards change with each turn-in (first time only, the first few times, the rest of the time…)', () => steps, v => { if (v) { k.first = 1; if (!k.st.length) k.st = [[0, k.item, Math.round(k.exp / 2), Math.round(k.gold / 2)]]; } else { k.first = 0; k.st = []; } re(); }));
      g3.appendChild(cl);
    }
    if (steps) {
      const tb = document.createElement('div'); tb.className = 'ksteps'; const tl = document.createElement('label'); tl.className = 'full'; tl.append(tb); g3.appendChild(tl);
      const r0 = document.createElement('div'); r0.append(sp('The reward above for the first'), num(() => k.first, v => { k.first = Math.max(1, v); re(); }, 1, 60000), sp('time' + (k.first === 1 ? '' : 's') + ', then:')); tb.append(r0);
      let from = k.first + 1;
      k.st.forEach((st, j) => {
        const last = j === k.st.length - 1, r = document.createElement('div');
        if (!last) r.append(sp(`from the ${qOrd(from)},`), num(() => st[0], v => { st[0] = Math.max(1, v); re(); }, 1, 60000), sp('time' + (st[0] === 1 ? '' : 's') + ':'));
        else r.append(sp(k.limit ? `from the ${qOrd(from)} to the ${qOrd(k.limit)}:` : `the ${qOrd(from)} time and every time after:`));
        const ex2 = num(() => st[2], v => { st[2] = v; re(); }, 0, 99999999); ex2.style.width = '90px';
        const x = document.createElement('button'); x.className = 'sm'; x.textContent = '×'; x.title = 'Remove this step';
        x.onclick = ev => { ev.preventDefault(); k.st.splice(j, 1); if (k.st.length) k.st[k.st.length - 1][0] = 0; else k.first = 0; re(); };
        r.append(sp('exp'), ex2, sp('gold'), goldIn(() => st[3], v => { st[3] = v; re(); }), sp('item'), qpick(() => st[1], v => { st[1] = v; re(); }, 'nothing'), x);
        tb.append(r); if (!last) from += st[0] || 1;
      });
      const ad2 = document.createElement('button'); ad2.className = 'sm'; ad2.textContent = '+ Add a step'; ad2.disabled = k.st.length >= 7;
      ad2.onclick = ev => { ev.preventDefault(); const L = k.st[k.st.length - 1]; k.st.splice(k.st.length - 1, 0, [1, L[1], L[2], L[3]]); re(); };
      const r9 = document.createElement('div'); r9.append(ad2); tb.append(r9);
    }
    { // handing it in moves a chain quest on
      const ss = document.createElement('div'); ss.className = 'ksteps';
      k.sets.forEach((x, j) => {
        const r = document.createElement('div');
        r.append(selS2([['set', 'set quest'], ['add', 'add to quest']], () => x.type, v => { x.type = v; re(); }), sel(qOpts(x.n), () => x.n, v => { x.n = v; re(); }),
          sp(x.type === 'set' ? 'to step' : 'the value'), num(() => x.v, v => { x.v = v; re(); }, -65535, 65535));
        const xb2 = document.createElement('button'); xb2.className = 'sm'; xb2.textContent = '×'; xb2.onclick = ev => { ev.preventDefault(); k.sets.splice(j, 1); re(); }; r.append(xb2);
        ss.append(r);
      });
      const sa = document.createElement('button'); sa.className = 'sm'; sa.textContent = '+ Quest step'; sa.disabled = k.sets.length >= 4;
      sa.onclick = ev => { ev.preventDefault(); k.sets.push({ type: 'set', n: (QC && QC[0] ? QC[0].n : 1), v: 1 }); re(); };
      const r9 = document.createElement('div'); r9.append(sa); if (!k.sets.length) r9.append(sp('none')); ss.append(r9);
      const sl2 = document.createElement('label'); sl2.className = 'full'; sl2.append(sp('When it is handed in, also (e.g. to go on with a chain quest)'), ss); g3.appendChild(sl2);
    }
    // ---- what the giver says
    const g4 = sec('What the giver says', '%s = the player\'s name. Empty: the text shown in grey. (Only the ones that can happen with these settings are listed.)');
    for (const [key, label, def] of KQ_TXT) {
      if (key === 'low' && k.rmin < 0 || key === 'high' && k.rmax < 0 || key === 'class' && !k.cls || key === 'late' && !k.tlimit || key === 'wait' && (!k.cool || k.limit === 1) || key === 'full' && !k.item && !k.st.some(s2 => s2[1]) || key === 'req' && !k.req.length) continue;
      const t = document.createElement('input'); t.type = 'text'; t.maxLength = 200; t.value = k.txt[key] || '';
      t.placeholder = def || `%s, I need someone to kill ${k.count} ${kqLabel(k)}${k.zone ? ' in ' + k.zone : ''}. Will you do it?`;
      t.onchange = () => { if (t.value.trim()) k.txt[key] = t.value; else delete k.txt[key]; re(); };
      fld(g4, label, t, true);
    }
    const ft = document.createElement('div'); ft.className = 'hint'; ft.style.margin = '6px 0 0'; body.appendChild(ft);
    if (!k.g.greets) ft.innerHTML = `<span style="color:#ffd36a">${esc(k.g.name)} doesn't greet players: they have to say QUEST to it. To have it offer the quest when they come close, Open NPC and tick "Greets players".</span>`;
    else ft.textContent = `${k.g.name} greets players, so it offers the quest when they come close.`;
  });
}
// ---- area clears (Quests page, third box): kill every chosen NPC of a zone for an experience bonus
let QA = null, QAorig = '', zoneNpcCache = {};
const qaDirty = () => QA && JSON.stringify(QA) !== QAorig;
async function zoneNpcs(zone) {
  if (!zoneNpcCache[zone]) zoneNpcCache[zone] = await api('/api/zonenpcs?zone=' + encodeURIComponent(zone));
  return zoneNpcCache[zone];
}
function clearsBox(el) {
  const cb = document.createElement('div'); cb.className = 'box'; el.appendChild(cb);
  const d = qaDirty();
  const zones = [...new Set((info.areas || []).map(a => a[4]))].sort((a, b) => a.localeCompare(b));
  cb.innerHTML = `<div class="qhd"><h3>Area clears · #areas</h3>
      <input type="text" class="anew" list="clearzones" placeholder="Search a zone to add…" style="min-width:240px">
      <datalist id="clearzones">${zones.map(z => `<option value="${esc(z)}">`).join('')}</datalist>
      <button class="btn sec aadd">+ Add area</button>
      <button class="btn sec arck" title="Look at the zones again: shows enemies that are now in an area's zone but not ticked, and ticked ones no longer there">Re-check zones</button>
      <button class="btn sec aund" ${d ? '' : 'disabled'}>Undo changes</button>
      <button class="btn pri asave" ${d ? '' : 'disabled'}>Save</button></div>
    <div class="hint">Kill every ticked NPC of a zone for an experience bonus. Players see "4 of 12 Skeletons in this area" with each new kill and their progress with #areas. A kill counts for the killer (a Ghost Companion's master) and their group members who are in the zone at that moment. Once per character; "again as Seyan'Du" allows a second time after becoming a Seyan'Du. Changing an area's NPC list starts everyone's progress there again. Saving goes into the game at once.</div>`;
  const add = async () => {
    const z = cb.querySelector('.anew').value.trim();
    const zone = zones.find(x => x.toLowerCase() === z.toLowerCase());
    if (!zone) return toast('Pick a zone from the list (type part of its name).', true);
    // Cody (Nov 20): a zone can have more than one clear (two sets of enemies, e.g. the Drowned Village's sailors and
    // Bog-men): a second one starts with the enemies the others don't tick yet; the game then says "Zone (label)"
    const others = QA.filter(c => c.zone.toLowerCase() === zone.toLowerCase());
    let id = 1; while (QA.some(c => c.id === id)) id++;
    if (id > 64) return toast('At most 64 area clears.', true);
    const list = await zoneNpcs(zone);
    const taken = new Set(others.flatMap(c => c.npcs));
    const en = list.filter(n => n.kind === 'enemy' && !taken.has(n.t));
    if (others.length && !en.length) return toast(zone + ': its other area clear already ticks every enemy there. Untick some there first.', true);
    const common = Object.entries(en.reduce((m, n) => (m[n.name] = (m[n.name] || 0) + 1, m), {})).sort((a, b) => b[1] - a[1])[0];
    QA.push({ id, zone, exp: 1000, seyan: 1, label: common ? common[0] + 's' : 'enemies', npcs: en.map(n => n.t) });
    questsRender();
    toast(`${zone}${others.length ? ' (another clear for it)' : ''}: ${en.length} enemies ticked of ${list.length} NPCs there${others.length ? ' (the ones the other clear does not have)' : ''}. Set the label and experience, then Save.`);
  };
  cb.querySelector('.aadd').onclick = add;
  cb.querySelector('.arck').onclick = () => { zoneNpcCache = {}; questsRender(); toast('Zones checked again: each area shows what changed. Tick, then Save.'); };
  cb.querySelector('.anew').onkeydown = e => { if (e.key === 'Enter') add(); };
  cb.querySelector('.aund').onclick = () => { if (confirm('Forget your changes to the area clears?')) { QA = JSON.parse(QAorig); questsRender(); } };
  cb.querySelector('.asave').onclick = async () => {
    const bad = QA.find(c => !c.npcs.length); if (bad) return toast(bad.zone + ' has no NPC ticked.', true);
    const r = await api('/api/clears', { clears: QA }); toast(r.error || 'Area clears: ' + r.msg, !!r.error); if (!r.error) QAorig = JSON.stringify(QA); questsRender();
  };
  if (zoneDirty || zoneDraftGet()) cb.insertAdjacentHTML('beforeend', `<div class="hint" style="padding:8px;margin:6px 0;border:1px solid #ffd36a;border-radius:6px;color:#ffd36a">Your zone changes are <b>not saved</b> yet${zoneDirty ? '' : ' (a draft is waiting in the Zones tab)'}: the area clears only see the saved zones. Go to Map → Zones, click <b>Save zones</b>, then come back and click <b>Re-check zones</b>.</div>`);
  if (!QA.length) cb.insertAdjacentHTML('beforeend', '<div class="empty">No area clears yet: search a zone above and Add it.</div>');
  // each area's average monster rank (its ticked NPCs); the list goes from the lowest to the highest
  const missing = QA.filter(c => !zoneNpcCache[c.zone]);
  if (missing.length) { Promise.all(missing.map(c => zoneNpcs(c.zone))).then(() => { if (mode === 'quests') questsRender(); }); }
  const avgRank = c => {
    const list = zoneNpcCache[c.zone]; if (!Array.isArray(list)) return -1;
    const ranks = list.filter(n => c.npcs.includes(n.t)).map(n => rankOf(n.pts || 0));
    return ranks.length ? Math.round(ranks.reduce((a, b) => a + b, 0) / ranks.length) : -1;
  };
  const shown = [...QA].sort((a, b) => avgRank(a) - avgRank(b) || a.zone.localeCompare(b.zone));
  for (const c of shown) {
    const d2 = document.createElement('div'); d2.className = 'qchain'; cb.appendChild(d2);
    d2.innerHTML = `<div class="qch"><span class="qn" style="min-width:0">${esc(c.zone)}</span><span class="hint" style="margin:0">counter says</span>
        <input type="text" class="al" maxlength="38" style="flex:none;width:150px;min-width:0" title="e.g. Skeletons: '4 of 12 Skeletons in this area'">
        <span class="hint" style="margin:0">exp</span><input type="number" class="ae" min="0" style="flex:none;width:100px;min-width:0"><span style="flex:1"></span>
        <label class="chk" title="A Seyan'Du may do it once more"><input type="checkbox" class="as"><span>again as Seyan'Du</span></label>
        <button class="sm aall">All enemies</button><button class="sm anone">None</button><button class="sm adel">Delete</button></div>
      <div class="arank" style="margin:8px 0 2px;display:flex;gap:10px;align-items:center;flex-wrap:wrap"></div>
      <div class="hint ac" style="margin:6px 0"></div><div class="anpcs" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:4px 10px"></div>`;
    const lab = d2.querySelector('.al'); lab.value = c.label; lab.onchange = () => { c.label = lab.value.trim(); questsRender(); };
    const ex = d2.querySelector('.ae'); ex.value = c.exp; ex.onchange = () => { c.exp = Math.max(0, Math.round(+ex.value || 0)); questsRender(); };
    const sy = d2.querySelector('.as'); sy.checked = !!c.seyan; sy.onchange = () => { c.seyan = sy.checked ? 1 : 0; questsRender(); };
    d2.querySelector('.adel').onclick = () => { if (confirm(`Delete the area clear for ${c.zone}?`)) { QA.splice(QA.indexOf(c), 1); questsRender(); } };
    const box = d2.querySelector('.anpcs'), cnt = d2.querySelector('.ac');
    { // average rank and a suggested reward: Small / Standard / Big quest share of that rank's climb by how many monsters
      const ar = avgRank(c), el2 = d2.querySelector('.arank');
      if (ar >= 0) {
        const climb = (RANK_PTS[ar] ?? RANK_PTS[RANK_PTS.length - 1] * 1.3) - (ar ? RANK_PTS[ar - 1] : 0);
        const n = c.npcs.length, [size, pct] = n <= 10 ? ['Small', 0.03] : n <= 25 ? ['Standard', 0.05] : ['Big', 0.07];
        const raw = climb * pct, mag = Math.pow(10, Math.max(0, Math.floor(Math.log10(raw)) - 1)), sug = Math.max(10, Math.round(raw / mag) * mag);
        el2.innerHTML = `<span>Average rank of monsters: <b style="color:var(--gold2)">${RANK_NAMES[ar] || ar}</b></span>
          <span class="hint" style="margin:0">Suggested reward: <b>${sug.toLocaleString()} exp</b> (${size}: ${Math.round(pct * 100)}% of a ${RANK_NAMES[ar] || ''}'s climb, ${n} monster${n === 1 ? '' : 's'})</span>`;
        if (c.exp !== sug) { const ub = document.createElement('button'); ub.className = 'sm'; ub.textContent = 'Use it'; ub.onclick = () => { c.exp = sug; questsRender(); }; el2.appendChild(ub); }
      } else el2.innerHTML = '<span class="hint" style="margin:0">Average rank of monsters: … (tick its monsters)</span>';
    }
    zoneNpcs(c.zone).then(list => {
      const known = new Set(list.map(n => n.t));
      const extra = c.npcs.filter(t => !known.has(t)).map(t => ({ t, name: 'template ' + t, x: 0, y: 0, sprite: 0, kind: 'not in this zone' }));
      const all = [...list, ...extra];
      d2.querySelector('.aall').onclick = () => { c.npcs = all.filter(n => n.kind === 'enemy').map(n => n.t); questsRender(); };
      d2.querySelector('.anone').onclick = () => { c.npcs = []; questsRender(); };
      cnt.textContent = `${c.npcs.length} of ${all.length} NPCs ticked · players see "1 of ${c.npcs.length} ${c.label || 'enemies'} in this area"`;
      const fresh = list.filter(n => n.kind === 'enemy' && !c.npcs.includes(n.t)), gone = extra.filter(n => c.npcs.includes(n.t));
      if (fresh.length || gone.length) {
        const w2 = document.createElement('div'); w2.style.cssText = 'margin:2px 0 6px;color:#ffd36a;display:flex;gap:8px;align-items:center;flex-wrap:wrap';
        if (fresh.length) { w2.insertAdjacentHTML('beforeend', `<span>${fresh.length} ${fresh.length === 1 ? 'enemy is' : 'enemies are'} in this zone but not ticked (${esc([...new Set(fresh.map(n => n.name))].slice(0, 6).join(', '))}).</span><button class="sm tf">Tick them</button>`); }
        if (gone.length) { w2.insertAdjacentHTML('beforeend', `<span>${gone.length} ticked ${gone.length === 1 ? 'NPC is' : 'NPCs are'} no longer in this zone.</span><button class="sm ug">Untick them</button>`); }
        const tf = w2.querySelector('.tf'); if (tf) tf.onclick = () => { fresh.forEach(n => { if (!c.npcs.includes(n.t)) c.npcs.push(n.t); }); questsRender(); };
        const ug = w2.querySelector('.ug'); if (ug) ug.onclick = () => { const g = new Set(gone.map(n => n.t)); c.npcs = c.npcs.filter(t => !g.has(t)); questsRender(); };
        cnt.after(w2);
      }
      for (const n of all) {
        const l = document.createElement('label'); l.className = 'chk'; l.style.cssText = 'display:flex;gap:6px;align-items:center';
        l.innerHTML = '<input type="checkbox"><span></span>';
        const th = thumb(n.sprite || 0, 22, 22); l.insertBefore(th, l.lastChild);
        l.lastChild.textContent = `${n.name} · ${n.t}${n.kind !== 'enemy' ? ' · ' + n.kind : ''}`;
        l.title = n.x || n.y ? `spawns at ${n.x}, ${n.y}` : '';
        const ck = l.firstChild; ck.checked = c.npcs.includes(n.t);
        ck.onchange = () => { if (ck.checked) { if (!c.npcs.includes(n.t)) c.npcs.push(n.t); } else c.npcs = c.npcs.filter(t => t !== n.t); questsRender(); };
        box.appendChild(l);
      }
      if (!all.length) box.innerHTML = '<div class="empty">No NPC spawns in this zone.</div>';
    });
  }
}
function qpick(get, set, none) {     // an item: its picture and name (click to pick), × to empty
  const d = document.createElement('div'); d.className = 'qpick';
  const b = document.createElement('button'); b.className = 'pb'; const th = thumb(0, 24, 24); const nm = document.createElement('span'); b.append(th, nm);
  const show = () => { const v = get(), x = v && pal.templates.find(r => r[0] === v); nm.textContent = v ? (x ? x[1] + qtag(v) : 'template ' + v + ' (empty!)') : none; b.classList.toggle('none', !v); b.title = v ? `item template ${v} · click to pick another` : 'Click to pick an item'; th.dataset.spr = x ? x[2] : 0; paintThumb(th); };
  b.onclick = () => itemPopup(b, v => { set(v); });
  const x = document.createElement('button'); x.className = 'x'; x.textContent = '×'; x.title = 'Empty'; x.onclick = () => set(0);
  d.append(b, x); show(); return d;
}
function questNew() {
  const p = $('#ipop'), anchor = $('#qp .qnew'), r = anchor.getBoundingClientRect();
  p.style.display = 'flex'; p.style.left = Math.min(window.innerWidth - 350, r.left) + 'px'; p.style.top = Math.min(window.innerHeight - 390, r.bottom + 4) + 'px';
  const q = p.querySelector('input'), lst = p.querySelector('.lst'); q.value = ''; q.placeholder = 'Which NPC gives the quest? Name or template number';
  const fill = () => {
    const s = q.value.trim().toLowerCase();
    const have = new Set(QS.map(x => x.t));
    const rows = (pal.npcs || []).filter(t => !s || t[1].toLowerCase().includes(s) || String(t[0]) === s).slice(0, 80);
    lst.innerHTML = '';
    for (const t of rows) {
      const e = document.createElement('div'); e.className = 'r'; e.append(thumb(t[2], 26));
      const a = document.createElement('span'); a.textContent = t[1] + (have.has(t[0]) ? ' · another quest' : ''); e.append(a);
      const b = document.createElement('span'); b.className = 'n'; b.textContent = t[0]; e.append(b);
      e.onmousedown = async ev => {
        ev.preventDefault(); p.style.display = 'none';
        let c = await api('/api/ctemp?t=' + t[0]), qt = t[0], extra = 0;
        if (c.error) return toast(c.error, true);
        if (have.has(t[0])) {        // it gives a quest already: its next quest lives in an unplaced copy of it (qalias), the NPC takes both items
          if (RO()) return toast('The game server is running and live editing is not available.', true);
          if (!confirm(`${c.name} already gives a quest. Add another one? (It is kept in a hidden copy of ${c.name}; ${c.name} takes either item.)`)) return;
          const r = await api('/api/edit', { ops: [{ op: 'ctempnew', from: t[0], name: c.name }], label: 'extra quest of ' + c.name });
          if (r.error || !r.made) return toast(r.error || (r.msgs || []).join('\n') || 'Could not make it.', true);
          qt = r.made[1]; extra = t[0];
          c = await api('/api/ctemp?t=' + qt);
          c.data[49] = 0; c.data[50] = 0; c.data[51] = 0; c.data[66] = 0; c.text[2] = '';
          await api('/api/edit', { ops: [{ op: 'ctempset', t: qt, fields: { data: c.data }, text: c.text, respawn: false }], label: 'extra quest of ' + c.name + ': empty to start' });
          await api('/api/questorder', { only: 'alias', alias: Object.assign({}, ...QS.filter(x => x.extra_of).map(x => ({ [x.t]: x.extra_of })), { [qt]: extra }) });
        }
        const row = { t: qt, extra_of: extra, name: c.name, sprite: t[2], x: c.x, y: c.y, where: '', data: c.data, hint: c.text[2] || '', order: 0, puzzle: false, count: c.count + c.pending, listed: true, o0: false, rew: qRewNone(), r0: JSON.stringify(qRewNone()) };
        row.o = JSON.stringify([0, 0, 0, 0, row.hint]);
        QS.push(row); questsRender(); toast(`${c.name} added at the end: pick what it wants and what it gives, then Save.`);
      };
      lst.append(e);
    }
    if (!rows.length) lst.innerHTML = '<div class="hint" style="padding:6px">Nothing matches (NPCs that already give a quest are in the list).</div>';
  };
  q.oninput = fill; fill(); setTimeout(() => q.focus(), 0);
}
async function questsSave() {
  if (RO()) return toast('The game server is running and live editing is not available.', true);
  const bad = QS.find(q => (q.data[50] || q.data[66] || q.data[51] || q.rew.gold) && !q.data[49]);
  if (bad) return toast(`${bad.name} gives something but wants nothing: pick what it wants (or Remove the quest).`, true);
  const none = qDirtyRows().find(q => q.data[49] && !q.data[50] && !q.data[66] && !q.data[51] && !q.rew.gold);
  if (none && !confirm(`${none.name} wants an item but gives nothing for it, so #quest won't list it. Save anyway?`)) return;
  const rows = qDirtyRows();
  if (rows.length) {
    const ops = rows.map(q => ({ op: 'ctempset', t: q.t, fields: { data: q.data }, text: [null, null, q.hint], respawn: true }));
    await edit(ops, `quests: ${rows.map(q => q.name).join(', ')}`.slice(0, 120));
  }
  // the order: every listed quest gets its place, unticked ones -1 (not listed)
  const order = {}; let k = 0;
  const corder = {}, crank = {};
  for (const q of QS) {
    if (q.chain) { corder[q.chain] = q.listed ? ++k : -1; crank[q.chain] = [q.rew.rmin ?? -1, q.rew.rmax ?? -1]; continue; }
    if (q.puzzle || !q.data[49]) continue; order[q.t] = q.listed ? ++k : -1;
  }
  const rewards = {}; for (const q of QS) if (q.rew.lim || q.rew.first || q.rew.gold || q.rew.st.length || (q.rew.n || 1) > 1 || (q.rew.rmin ?? -1) >= 0 || (q.rew.rmax ?? -1) >= 0 || qHasCls(q.rew)) rewards[q.t] = q.rew;
  const alias = {}; for (const q of QS) if (q.extra_of) alias[q.t] = q.extra_of;
  const r = await api('/api/questorder', { order, rewards, alias, corder, crank });
  toast((rows.length ? `${rows.length} quest${rows.length === 1 ? '' : 's'} changed${info.running ? '' : ' (Save to the game on the Map page writes them)'}. ` : '') + 'Order: ' + (r.msg || r.error || ''), !!r.error);
  await questsLoad();
}
async function chainSave() {
  const names = {}, steps = {};
  for (const c of QC) {
    if (c.name.trim()) names[c.n] = c.name.trim();
    const s = c.steps.filter(x => String(x[1]).trim()).map(x => [+x[0], String(x[1]).trim()]);
    if (s.length) steps[c.n] = s;
  }
  const r = await api('/api/talk', { quests: names, steps });
  toast(r.error || 'Chain quests: ' + r.msg, !!r.error);
  await questsLoad();
}

// ---------------------------------------------------------------- server page
let srvSt = null;
function fmtUp(s) { if (s == null) return '–'; const d = Math.floor(s / 86400), h = Math.floor(s / 3600) % 24, m = Math.floor(s / 60) % 60; return (d ? d + 'd ' : '') + (d || h ? h + 'h ' : '') + m + 'm'; }
async function srvRefresh() {
  if (mode !== 'server') return;
  const st = await api('/api/srv/status'); srvSt = st;
  $('#sdot').className = 'dotst' + (st.running ? ' up' : '');
  $('#sstate').textContent = st.running ? 'Running' : 'Stopped';
  $('#sfacts').innerHTML = st.running
    ? `<span>Players online <b>${st.online}</b></span><span>Up <b>${fmtUp(st.uptime)}</b></span>` + (st.port ? '' : '<span style="color:var(--gold2)">control port not answering: the running ./server is older than this feature (Update code &amp; restart)</span>')
    : '<span>Start it here; it keeps running when you close the editor. Its output goes to server.log.</span>';
  if (st.tls && (st.tls.warning || st.tls.days != null)) {
    const t = document.createElement('span');
    if (st.tls.warning) { t.style.color = 'var(--bad)'; t.textContent = st.tls.warning; }
    else t.textContent = `Encrypted connection on, certificate good for ${st.tls.days} days`;
    $('#sfacts').append(t);
  }
  const busy = st.job && !st.job.done;
  $('#sstart').disabled = st.running || busy; $('#srestart').disabled = !st.running || busy; $('#sstop').disabled = !st.running || busy;
  $('#supcode').disabled = busy; $('#supworld').disabled = busy; $('#ssend').disabled = busy; $('#sget').disabled = busy; $('#sgetw').disabled = st.running || busy;
  const jb = $('#sjob');
  if (st.job) { jb.style.display = 'block'; jb.textContent = `${st.job.name} · ${st.job.done ? (st.job.ok ? 'finished' : 'failed') : 'working…'}\n` + st.job.log.join('\n'); jb.scrollTop = jb.scrollHeight; }
  // players
  $('#pcount').textContent = st.running ? '· ' + st.players.length : '';
  const pl = $('#plist');
  if (!st.running) pl.innerHTML = '<div class="empty">The server is stopped.</div>';
  else if (!st.players.length) pl.innerHTML = '<div class="empty">Nobody online.</div>';
  else {
    pl.innerHTML = '<table class="pl"><tr><th>Name</th><th>Rank</th><th>Where</th><th></th><th></th></tr></table>';
    const t = pl.firstChild;
    for (const p of st.players) {
      const r = t.insertRow();
      r.insertCell().textContent = p.name + (p.role ? ` (${p.role})` : '');
      r.insertCell().textContent = p.rank;
      const w = r.insertCell(); w.className = 'w'; w.textContent = `${p.x}, ${p.y}` + (p.where ? ' · ' + p.where : '');
      const a = r.insertCell();
      for (const [lbl, fn] of [['Map', () => { document.querySelector('nav button[data-m=map]').click(); setTimeout(() => { centerOn(p.x, p.y); selectTile(p.x, p.y); }, 50); }],
        ['Tell', async () => { const m = prompt('Message to ' + p.name + ':'); if (m) runCmd('tell ' + p.name + ' ' + m); }],
        ['Gold', async () => { const m = prompt('How much gold for ' + p.name + '?', '10'); if (m && +m > 0) runCmd('gold ' + p.name + ' ' + (+m)); }],
        ['Exp', async () => { const m = prompt('How much experience for ' + p.name + '?', '1000'); if (m && +m > 0) runCmd('raise ' + p.name + ' ' + (+m)); }],
        ['Kick', async () => { if (confirm('Kick ' + p.name + '?')) runCmd('kick ' + p.name); }]]) {
        const b = document.createElement('button'); b.textContent = lbl; b.onclick = fn; a.appendChild(b);
      }
      r.insertCell().textContent = '';
    }
  }
  // Claude's requests
  const rq = $('#sreq');
  if (st.requests && st.requests.length) {
    rq.className = ''; rq.innerHTML = '';
    for (const e of st.requests.slice().reverse()) {
      const d = document.createElement('div'); d.className = 'req';
      d.innerHTML = '<span class="mono"></span> · <b></b> <span></span>';
      d.children[0].textContent = e.time; d.children[1].textContent = e.action + (e.cmd ? ': ' + e.cmd : ''); d.children[2].textContent = '— ' + e.result + (e.note ? ' · ' + e.note : '');
      rq.appendChild(d);
    }
  }
}
async function runCmd(cmd) {
  const o = $('#conout');
  o.textContent += '> ' + cmd + '\n';
  const r = await api('/api/srv/cmd', { cmd });
  o.textContent += (r.error ? r.error + '\n' : (r.output || '(no answer)\n'));
  o.scrollTop = o.scrollHeight;
  srvRefresh();
}
$('#scmdb').onclick = () => { const c = $('#scmd').value.trim(); if (c) { runCmd(c); $('#scmd').value = ''; } };
$('#scmd').addEventListener('keydown', e => { if (e.key === 'Enter') $('#scmdb').click(); });
$('#sannb').onclick = () => { const t = $('#sann').value.trim(); if (t) { runCmd('announce ' + t); $('#sann').value = ''; } };
$('#sann').addEventListener('keydown', e => { if (e.key === 'Enter') $('#sannb').click(); });
async function job(action, ask) {
  if (ask && !confirm(ask)) return;
  const r = await api('/api/srv/action', { action, warn: +$('#swarn').value });
  if (r.error) toast(r.error, true);
  srvRefresh();
}
$('#sstart').onclick = () => job('start');
$('#srestart').onclick = () => job('restart', 'Restart the game server? Players online are warned first (' + $('#swarn').selectedOptions[0].text + ').');
$('#sstop').onclick = () => job('stop', 'Stop the game server? Players online are warned first (' + $('#swarn').selectedOptions[0].text + ').');
$('#supcode').onclick = () => job('update-code', 'Stop the server, take the updated source (claude-sync.sh get), rebuild and start again?');
$('#supworld').onclick = () => job('update-world', 'Stop the server, take the world files from the Windows folder (claude-sync.sh get-world; a backup is made) and start again?');
$('#ssend').onclick = () => job('send', 'Copy the Ubuntu files to the Windows folder (claude-sync.sh send)?');
$('#sget').onclick = () => job('get', 'Take the changed source from Windows and rebuild (claude-sync.sh get)? The running server keeps going; the new build is used at the next restart.');
$('#sgetw').onclick = () => job('get-world', 'Take the world files from the Windows folder (claude-sync.sh get-world; a backup is made)?');
let logLines = [];
async function logRefresh(force) {
  if (mode !== 'server') return;
  if (!force && !$('#lfollow').checked) return;
  const r = await api('/api/srv/log?n=400'); logLines = r.log || []; logDraw();
}
function logDraw() {
  const f = $('#lfilter').value.toLowerCase(), b = $('#logbox');
  b.textContent = logLines.filter(l => !f || l.toLowerCase().includes(f)).join('\n') || '(server.log is empty)';
  if ($('#lfollow').checked) b.scrollTop = b.scrollHeight;
}
$('#lfilter').oninput = logDraw;
setInterval(srvRefresh, 3000);
setInterval(() => logRefresh(false), 3000);

// ---------------------------------------------------------------- start
(async function start() {
  resize();
  layersUI(); setTool('brush'); leftUI();
  await refreshInfo();
  pal = await api('/api/palette');
  await loadAreas(); await loadRugs();
  card(); leftUI();
  const m = location.hash.match(/(\d+),(\d+)/);
  if (m) centerOn(+m[1], +m[2]); else centerOn(512, 512);
  setInterval(refreshInfo, 4000);
  setInterval(() => { const c = screenToTile(W / 2, H / 2); history.replaceState(null, '', '#' + c.x + ',' + c.y); }, 1000);
  loop();
})();
</script>
</body>
</html>
'''

if __name__ == '__main__':
    main()
