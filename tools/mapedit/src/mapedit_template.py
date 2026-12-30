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


PAGE = r'''@@PAGE@@'''

if __name__ == '__main__':
    main()
