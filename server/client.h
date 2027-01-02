/*************************************************************************

This file is part of 'Mercenaries of Astonia v2'
Copyright (c) 1997-2001 Daniel Brockhaus (joker@astonia.com)
All rights reserved.

**************************************************************************/

#include <zlib.h>

#define TILEX			54	// the Godot client's view (was 44 for merc.exe)
#define TILEY			54

#define INJURED		(1u<<0)
#define INJURED1	(1u<<1)
#define INJURED2	(1u<<2)
#define STONED		(1u<<3)
#define INFRARED	(1u<<4)
#define UWATER		(1u<<5)

#define ISUSABLE	(1u<<7)
#define ISITEM		(1u<<8)
#define ISCHAR		(1u<<9)
#define INVIS		(1<<10)
#define STUNNED		(1<<11)
#define TOMB                    ((1u<<12)|(1u<<13)|(1u<<14)|(1u<<15)|(1u<<16))
#define TOMB1                   (1u<<12)
#define DEATH                   ((1u<<17)|(1u<<18)|(1u<<19)|(1u<<20)|(1u<<21))
#define DEATH1                  (1u<<17)
#define EMAGIC                  ((1U<<22)|(1U<<23)|(1U<<24))
#define EMAGIC1                 (1U<<22)
#define GMAGIC                  ((1U<<25)|(1U<<26)|(1U<<27))
#define GMAGIC1                 (1U<<25)
#define CMAGIC                  ((1U<<28)|(1U<<29)|(1U<<30))
#define CMAGIC1                 (1U<<28

struct cmap
{
	// for background
	unsigned short ba_sprite;	// background image (MyV2: unsigned, sprites up to 65535)
	unsigned char light;
	unsigned int flags;
	unsigned int flags2;

	// for character
	unsigned short ch_sprite;	// basic sprite of character
	unsigned char ch_status2;
	unsigned char ch_status;  	// what the character is doing, animation-wise
	unsigned char ch_speed;		// speed of animation
	unsigned short ch_nr;
	unsigned short ch_id;
	unsigned char ch_proz;		// health in percent

	// for item
	unsigned short it_sprite;		// basic sprite of item
	unsigned char it_status;  	// for items with animation (burning torches etc)

	unsigned char glow;		// item tiers: 1-4 the item's tier, 5 a grave holding items; +8: the character is a body holding items (SV_TILEGLOW)
} __attribute__ ((packed));

/* MyV2 (Nov 26): a look at a merchant or grave. A merchant's window: 40 stock, 60 the held item's price;
 * a grave's (LOOK_GRAVE in SV_LOOK4's flags): the backpack, the worn items, GRAVE_HELD and GRAVE_GOLD. */
#define LOOK_SLOTS		82
#define LOOK_GRAVE		8
#define GRAVE_HELD		(INVSLOTS+20)
#define GRAVE_GOLD		(INVSLOTS+21)
#define GRAVE_SLOTS		(INVSLOTS+22)
#define GRAVE_DESCRIBE		100

#define META_COUNT		89	// meta stats of the Godot client (SV_META)
#define META_HEADING		65535	// a heading row's value: the client shows no number
// top rows (always shown)
#define META_COMPAT		0	// spellpower(): caps Bless / Protect / Enhance cast on you
#define META_SPELLBONUS		1	// spell_race_mod() of 1, hundredths
#define META_MANACOST		2	// Concentrate, percent, hundredths
#define META_SPEED		3	// steps, blows or casts a second, hundredths
#define META_WEAPON		4
#define META_HIT		5
#define META_PARRY		6
// Offenses (7-47)
#define META_PASSIVE		7
#define META_DAMAVG		8	// hundredths
#define META_DPS		9	// hundredths
#define META_DAMMAX		10
#define META_DAMMIN		11
#define META_STRBONUS		12
#define META_LUCKY1		13	// percent, hundredths
#define META_LUCKY2		14
#define META_CRIT		15	// percent, hundredths
#define META_CRITMULT		16	// percent
#define META_SURROUND		17
#define META_ACTIVE		18
#define META_BLESS		19
#define META_ENHANCE		20
#define META_PROTECT		21
#define META_MSHIELD		22
#define META_MSHIELDTIME	23	// seconds, hundredths
#define META_HEAL		24
#define META_CURSE		25
#define META_STUNTIME		26	// seconds, hundredths
#define META_BLAST		27
#define META_BLASTCOST		28
#define META_GHOST		29
// Defenses (48-88)
#define META_ACCURACY		32	// MyV2 (Dec 31): the bonus stats, percent
#define META_HITEQUAL		31	// percent, against an equal who fights back
#define META_SPELLPOWER		33
#define META_SPELLCRIT		34
#define META_SPELLLEN		35
#define META_DMGBONUS		36	// a score: 10 = 1 %
#define META_ATTUNE		47	// the client's 8th top row

#define META_DPASSIVE		48
#define META_ARMOR		49
#define META_HPREG		50	// per second standing, hundredths
#define META_ENDREG		51
#define META_MANAREG		52
#define META_IMMUN		53
#define META_RESIST		54
#define META_DEFLECT		55	// not sent any more: part of META_PARRYC
#define META_THORNS		56
#define META_MOVESPEED		57	// MyV2 (Nov 27): steps a second, hundredths
#define META_ARMORM		59	// Armor Mastery, percent, hundredths
#define META_DODGE		60
#define META_PARRYC		61	// the chance, hundredths, a two-handed sword's own included (META_PARRY is the score)
#define META_BLOCK		62
#define META_BLOCKAMT		63
#define META_HEALING		64
#define META_POTPOWER		65
#define META_POTLEN		66
#define META_BASESPEED		58	// the Speed stat (speed mode + race + Speed bonuses), a plain number
#define META_CASTSPEED		30	// casts a second, hundredths (after the spells' rows)
// never shown: the Godot client's planner reads them
#define META_SPEEDSTEP		86	// the attack speed's speedtab row, counted the old way (0..19) for the planner
#define META_WEAPONSKILL	87	// the skill number get_fight_skill() reads

struct cplayer
{
	// informative stuff
	char name[40];

	int mode;		// 0 = slow, 1 = medium, 2 = fast

	// character stats
	// [0]=bare value, 0=unknown
	// [1]=preset modifier, is race/npc dependend
	// [2]=race specific maximum
	// [3]=race specific difficulty to raise (0=not raisable, 1=easy ... 10=hard)
	// [4]=dynamic modifier, depends on equipment and spells
	// [5]=total value

	unsigned char attrib[5][6];

	unsigned short hp[6];
	unsigned short end[6];
	unsigned short mana[6];

	unsigned char skill[100][6];

	// temporary attributes
	int a_hp;
	int a_end;
	int a_mana;

	int points;
	int points_tot;
	int kindred;

	// posessions
	int gold;

	// items carried
	int item[INVSLOTS];
	int item_p[INVSLOTS];

	// items worn
	int worn[20];
	unsigned char tiers[INVSLOTS+20];	// item tiers of the backpack and worn[] sent last (SV_TIERS)
	unsigned char marks[2*(INVSLOTS+20)];	// item marks of the backpack and worn[] sent last (SV_ITEMMARKS)
	char zone[41];			// zone name sent last (SV_ZONE, Godot client only)
	int meta[META_COUNT];		// meta stats sent last (SV_META, Godot client only)
	unsigned char meta_show[META_COUNT];
	int worn_p[20];

	int spell[20];
	char active[20];

	int weapon;
	int armor;

	int citem,citem_p;

	int attack_cn;
	int goto_x,goto_y;
	int misc_action,misc_target1,misc_target2;
	int dir;

	// server only:
	int x,y;
};


// client message types (unsigned char):

#define CL_EMPTY			0
#define CL_NEWLOGIN			1
#define CL_LOGIN			2
#define CL_CHALLENGE			3
#define CL_PERF_REPORT			4
#define CL_CMD_MOVE			5
#define CL_CMD_PICKUP			6
#define CL_CMD_ATTACK			7
#define CL_CMD_MODE			8
#define CL_CMD_INV			9
#define CL_CMD_STAT			10
#define CL_CMD_DROP			11
#define CL_CMD_GIVE			12
#define CL_CMD_LOOK			13
#define CL_CMD_INPUT1			14
#define CL_CMD_INPUT2			15
#define CL_CMD_INV_LOOK			16
#define CL_CMD_LOOK_ITEM		17
#define CL_CMD_USE			18
#define CL_CMD_SETUSER			19
#define CL_CMD_TURN			20
#define CL_CMD_AUTOLOOK			21
#define CL_CMD_INPUT3			22
#define CL_CMD_INPUT4			23
#define CL_CMD_RESET			24
#define CL_CMD_SHOP			25
#define CL_CMD_SKILL			26
#define CL_CMD_INPUT5			27
#define CL_CMD_INPUT6			28
#define CL_CMD_INPUT7			29
#define CL_CMD_INPUT8			30
#define CL_CMD_EXIT			31
#define CL_CMD_UNIQUE			32
#define CL_PASSWD			33	// old clients: ignored
#define CL_AUTH				42	// login key and password in 12 parts (auth.h)
#define CL_CMD_ITEMINFO			34	// where, slot, shop char: ask for an item tooltip
#define CL_CMD_WAYPOINT			35	// waypoint number: travel there (waypoint.c)
#define CL_CMD_HELP			41	// page (short), arg (int): a page of the Godot client's Help window (help.c)
#define HELP_COMMANDS			1
#define HELP_QUESTS			2
#define HELP_QUEST			3
#define HELP_AREAS			4
#define HELP_KILLS			5
#define HELP_RANKS			6
#define HELP_WHO			7
#define HELP_ARMOR			8
#define HELP_WEAPONS			9
#define HELP_RINGS			10
#define HELP_BELTS			11
#define HELP_SPECIAL			12
#define HELP_AMULETS			13
#define HELP_DIM			10	// a Help window font: grey (fonts 0-9 are the chat's)
#define HELP_LABEL			11	// a Help window font: a row of labels, drawn like the column headings

#define CL_CMD_CTICK			255

// server message types (unsigned char):

#define SV_EMPTY		0
#define SV_CHALLENGE		1
#define SV_NEWPLAYER		2
#define SV_SETCHAR_NAME1	3
#define SV_SETCHAR_NAME2	4
#define SV_SETCHAR_NAME3	5
#define SV_SETCHAR_MODE		6

#define SV_SETCHAR_ATTRIB	7
#define SV_SETCHAR_SKILL	8

#define SV_SETCHAR_HP		12
#define SV_SETCHAR_ENDUR	13
#define SV_SETCHAR_MANA		14

#define SV_SETCHAR_AHP		20
#define SV_SETCHAR_PTS		21
#define SV_SETCHAR_GOLD		22
#define SV_SETCHAR_ITEM		23
#define SV_SETCHAR_WORN		24
#define SV_SETCHAR_OBJ		25

#define SV_TICK			27

#define SV_LOOK1		29
#define SV_SCROLL_RIGHT		30
#define SV_SCROLL_LEFT		31
#define SV_SCROLL_UP		32
#define SV_SCROLL_DOWN		33
#define SV_LOGIN_OK		34
#define SV_SCROLL_RIGHTUP	35
#define SV_SCROLL_RIGHTDOWN	36
#define SV_SCROLL_LEFTUP	37
#define SV_SCROLL_LEFTDOWN	38
#define SV_LOOK2		39
#define SV_LOOK3		40
#define SV_LOOK4		41
#define SV_SETTARGET		42
#define SV_SETMAP2		43
#define SV_SETORIGIN		44
#define SV_SETMAP3		45
#define SV_SETCHAR_SPELL	46
#define SV_PLAYSOUND		47
#define SV_EXIT			48
#define SV_MSG			49
#define SV_LOOK5		50
#define SV_LOOK6		51

#define SV_LOG			52
#define SV_LOG0			52
#define SV_LOG1			53
#define SV_LOG2			54
#define SV_LOG3			55

#define SV_LOAD			56
#define SV_CAP			57

#define SV_MOD1			58
#define SV_MOD2			59
#define SV_MOD3			60
#define SV_MOD4			61
#define SV_MOD5			62
#define SV_MOD6			63
#define SV_MOD7			64
#define SV_MOD8			65
#define SV_SETMAP4		66
#define SV_SETMAP5		67
#define SV_SETMAP6		68
#define SV_SETCHAR_AEND		69
#define SV_SETCHAR_AMANA	70
#define SV_SETCHAR_DIR		71
#define SV_UNIQUE		72
#define SV_IGNORE		73
#define SV_SPELLTIME		74	// slot, seconds left, flags, name (15), power: 24 bytes (was 20 before the power, Nov 25)
#define SV_ITEMINFO		75	// one line of an item tooltip: 64 bytes
#define SV_TILEGLOW		76	// map tile n (short), glow: 4 bytes
#define SV_TIERS		77	// kind (0 backpack 0-59 + worn 60-79, 1 shop/grave slots), LOOK_SLOTS tiers: 84 bytes
#define SV_ITEMMARKS		78	// kind (as SV_TIERS), LOOK_SLOTS x (letter, number; 255 = no number): 166 bytes
#define SV_WAYPOINT		79	// a row of the waypoint travel window (waypoint.c): 80 bytes
#define SV_ZONE			80	// the name of the zone the player is in (get_area_m), 40 bytes NUL-padded: 41 bytes
#define SV_HELP			82	// a piece of a Help window page (help.c): 64 bytes
#define SV_KEY			83	// a new character's login key in 3 parts, before SV_NEWPLAYER: part number, 14 bytes
#define SV_ALTAR		84	// a line of the altar's window (altar.c): kind (AL_*), number, group or flag, sprite (short), 58 letters: 64 bytes. Clients from ALTAR_CLIENT on
#define SV_FORGETMAP		85	// forget this box of the explored map: x, y, width, height (shorts): 9 bytes. Clients from ALTAR_CLIENT on
#define ALTAR_CLIENT		0x030300
enum { AL_BEGIN=0, AL_NOTE, AL_CHOICE, AL_ABOUT, AL_ITEM, AL_ITEMNOTE, AL_SLOT, AL_END, AL_CLOSE, AL_INFO, AL_FOOT };	// AL_BEGIN with a number: the shrine's window (challenges; a choice with a sprite number is on)
#define SV_META			81	// meta stat n (byte), value (int), show (byte): 7 bytes. The numbers of the Godot client's Offenses / Defenses lists; the client holds the names

#define SV_SETMAP		128	// 128-255 are used !!!

#define LO_CHALLENGE		1
#define LO_IDLE			2
#define LO_NOROOM		3
#define LO_PARAMS		4
#define LO_NONACTIVE		5
#define LO_PASSWORD		6
#define LO_SLOW			7
#define LO_FAILURE		8
#define LO_SHUTDOWN		9
#define LO_TAVERN		10
#define LO_VERSION		11
#define LO_EXIT			12
#define LO_USURP		13
#define LO_KICKED		14
#define LO_WAIT			15	// after wrong passwords; the second number of SV_EXIT is the seconds left
#define LO_PWLENGTH		16

#define SPR_INVISIBLE		0
#define SPR_GENERIC_INT		1
#define SPR_FONT		2
#define SPR_INV_INT		3
#define SPR_BLOCK_INV		4
#define SPR_MAGIC_INT		5
#define SPR_LOOK_INT		6

#define SPR_RANK0		10
#define SPR_RANK1		11
#define SPR_RANK2		12
#define SPR_RANK3		13
#define SPR_RANK4		14
#define SPR_RANK5		15
#define SPR_RANK6		16
#define SPR_RANK7		17
#define SPR_RANK8		18
#define SPR_RANK9		19
#define SPR_RANK10		20
#define SPR_RANK11		21
#define SPR_RANK12		22
#define SPR_RANK13		23
#define SPR_RANK14		24
#define SPR_RANK15		25
#define SPR_RANK16		26
#define SPR_RANK17		27
#define SPR_RANK18		28
#define SPR_RANK19		29
#define SPR_RANK20		30

#define SPR_COIN5		36
#define SPR_COIN2		37
#define SPR_COIN1		38
#define SPR_COIN3		39
#define SPR_COIN4		40

#define SPR_FONT_SMALL		701

#define SPR_EMPTY		999

#define SPR_TUNDRA_GROUND	1001
#define SPR_DESERT_GROUND	1002
#define SPR_HELMET		1003
#define SPR_BODY_ARMOR 		1004
#define SPR_LEG_ARMOR		1005
#define SPR_SWORD		1006
#define SPR_DAGGER		1007
#define SPR_GROUND1		1008
#define SPR_KEY			1009
#define SPR_STONE_GROUND1	1010
#define SPR_TORCH1		1011
#define SPR_LIZARD_POOL		1012
#define SPR_WOOD_GROUND		1013
#define SPR_CLOAK		1014
#define SPR_BELT		1015
#define SPR_AMULET		1016
#define SPR_BOOTS		1017
#define SPR_ARM_ARMOR		1018
#define SPR_TEMPLAR_POOL	1019

#define SPR_TORCH2		1026

#define SPR_TAVERN_GROUND	1034
#define SPR_GOLD_CLOAK		1035
#define SPR_ARM_GOLD_ARMOR	1036
#define SPR_STEEL_BOOTS		1037
#define SPR_GOLD_BOOTS		1038
#define SPR_LEG_GOLD_ARMOR	1039
#define SPR_BODY_GOLD_ARMOR	1040
#define SPR_GOLD_HELMET		1041
#define SPR_STEEL_CLOAK		1042
#define SPR_GOLD_SWORD		1043
#define SPR_LIGHT_GREEN		1044

#define SPR_STONE_GROUND2	1052
#define SPR_LEATHER_LEGGINGS	1053
#define SPR_LEATHER_SLEEVES	1054
#define SPR_BODY_LEATHER_ARMOR	1055
#define SPR_LEATHER_HELMET	1056
#define SPR_LEATHER_CLOAK	1057
#define SPR_CLUB		1058

#define SPR_LIGHT_GREEN2	1060
#define SPR_LIGHT_GREEN3	1068

#define SPR_WALL		1200
#define SPR_MOUNTAIN_WALL	1202
#define SPR_HIGH_MOUNTAIN	1204
#define SPR_MEDIUM_MOUNTAIN	1206
#define SPR_LOW_MOUNTAIN	1208
#define SPR_STONE_WALL		1210

#define SPR_TEMPLAR		2000
#define SPR_LIZARD		(SPR_TEMPLAR+1024)
#define SPR_HARAKIM		(SPR_LIZARD+1024)
#define SPR_MERCENARY		(SPR_HARAKIM+1024)

struct player
{
	int sock;
	unsigned int addr;
	int version;
	int race;

	unsigned char inbuf[256];	// all incoming packets have 16 bytes
	int in_len;
	unsigned char *tbuf;
	unsigned char *obuf;
	int iptr,optr,tptr;

	unsigned int challenge;
	unsigned int state;
	unsigned int lasttick,lasttick2;
	unsigned int usnr;
	unsigned int ltick,rtick;

	int prio;

	struct cplayer cpl;
	struct cmap cmap[TILEX*TILEY];
	struct cmap smap[TILEX*TILEY];
	
	// copy of map for comparision
	struct map xmap[TILEX*TILEY];
	
	// copy of visibility map for comparision
	int vx,vy;
	char visi[VIS_W*VIS_W];
	
	char input[128];

	// for compression
        struct z_stream_s zs;
        
        int ticker_started;

	unsigned long long unique;

	// auth.c
	int conn,auth,auth_parts,exit_info;
	unsigned char authbuf[168];
	char auth_new[128];		// a new character's password hash, until it is created

	int changed_field[TILEX*TILEY];	// IDs of changed fields

	int gs_page;			// godshop.c: the page this player is on in a gods' shop
	int merch_co,merch_page;	// merch.c: the merchant this player deals with, and his page there
};

#define MAXPLAYER		250
#define GAMEPORT		5565	// MyV2: on this machine only; stunnel listens on 5555 and passes players on (server.c proxy_line)
#define MAX_PER_ADDR		5	// MyV2: connections from one internet address at once (server.c new_player)

#define ST_PROXY		13	// waiting for stunnel's line with the player's real address
#define ST_CONNECT		0
#define ST_NEW_CHALLENGE	1
#define ST_LOGIN_CHALLENGE	2
#define ST_NEWLOGIN		3
#define ST_LOGIN		4
#define ST_NEWCAP		5
#define ST_CAP			6

#define ST_NORMAL		10
#define ST_CHALLENGE		11

#define ST_EXIT			12

extern struct player player[];

