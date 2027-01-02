/*************************************************************************

MyV2: what a passed trial gives (Jan 1, 2027) - one bonus out of three, put on an item or taken as a rune, at the Altar of Souls.

The offers of a player who has passed a trial stand in .dat/trialbonus.dat from the moment the boss dies until he has chosen: nothing is
lost when he leaves, loses the connection or the server stops. What he hasn't chosen at the altar waits for him at the shrine, as a rune.

An item (everything worn but helmets and body armor, which have the soulstones) holds up to BONUS_MAX bonuses. The first always works, the
second and a replacement only by chance (more stars, more chance); a failure costs the new bonus and nothing else. An item remembers its
bonuses in data[6] and data[7] (no worn item uses them): statistic + 1, size, level, and the rank it needed by itself + 1. It needs at least
the rank of its highest bonus.

The window is the client's (SV_ALTAR, from version ALTAR_CLIENT on; older ones get text); it answers with the command "#altar".

**************************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

#include "server.h"

#define BONUS_FILE	".dat/trialbonus.dat"
#define BONUS_MAX	2		// on one item
#define BONUS_SECOND	50		// percent: a second one works
#define BONUS_REPLACE	75		// percent: one in place of another works
#define BONUS_STAR	5		// percent more for each star
#define BONUS_SIZE	50		// percent of the size on magic gear, without stars
#define BONUS_SIZESTAR	5		// ... and for each star
#define BONUS_KIND	2		// from so many stars on he picks the kind himself
#define BONUS_PURPLE	125		// percent: the purple pole
#define BONUS_RUNES	12		// runes the window shows
#define RUNE_DRIVER	80
#define KIND_ID		200		// the kinds of bonuses in the window: 200 and up (runes: 100 and up)

#define ENC(s,size,lv)	(((s)+1)|((size)<<8)|((lv)<<16))
#define ENC_STAT(e)	((int)((e)&255)-1)
#define ENC_SIZE(e)	((int)(((e)>>8)&255))
#define ENC_LEVEL(e)	((int)(((e)>>16)&255))
#define SLOT(in,k)	(it[in].data[6+(k)])
#define SLOT_BONUS(in,k) (SLOT(in,k)&0xffffff)

enum { G_FIGHT=0, G_DEFENSE, G_MAGIC, G_HEALING, GROUPS };
static const signed char group_stats[GROUPS][6]={
	{ ST_ACCURACY,ST_CRIT,ST_CRITDMG,ST_DMGBONUS,-1 },
	{ ST_DODGE,ST_PARRY,ST_BLOCK,ST_BLOCKAMT,-1 },
	{ ST_SPELLPOWER,ST_SPELLLEN,ST_SPELLCRIT,ST_ATTUNE,-1 },
	{ ST_HEALING,ST_POTPOWER,ST_POTLEN,-1 }};

static const char *what[STATS]={	// in the window's second line
	[ST_ACCURACY]="You miss less often.",[ST_CRIT]="You land more critical hits.",[ST_CRITDMG]="Your critical hits do more damage.",
	[ST_DODGE]="You avoid more blows, from any side.",[ST_PARRY]="You parry more blows, but not from behind.",
	[ST_SPELLCRIT]="Blast and Heal more often do half as much again.",[ST_SPELLPOWER]="Your spells are stronger.",
	[ST_SPELLLEN]="Your helpful spells last longer.",[ST_ATTUNE]="Helpful spells on you are stronger.",
	[ST_HEALING]="Heal and healing potions give you more.",[ST_POTPOWER]="Potions work stronger on you.",[ST_POTLEN]="Potions work longer on you.",
	[ST_BLOCK]="Your shield blocks more often. Shields only.",[ST_BLOCKAMT]="Your shield stops more. Shields only.",[ST_DMGBONUS]="More damage, after armor (10 = 1%)."};

static const char *kind_name[GROUPS]={"Fighting","Defense","Magic","Healing and potions"};
static const char *kind_about[GROUPS]={"Accuracy, critical hits, damage.","Dodge, parry, shields.","Spells: stronger, longer, critical.","Healing received, stronger and longer potions."};

static struct waiting { int cn,date,level,stars,purple,kind; unsigned int offer[3]; } waiting[128];	// kind: he still has to pick it, there are no offers yet
static int loaded=0;

static struct { char at; short x,y; int hand,packs,stars; } open_[MAXCHARS];	// at: 0 closed, 1 the altar, 2 the shrine (runes only)

static void bonus_load(void)
{
	FILE *fp;
	if (loaded) return;
	loaded=1; memset(waiting,0,sizeof(waiting));
	if ((fp=fopen(BONUS_FILE,"rb"))) { if (fread(waiting,sizeof(waiting),1,fp)!=1) memset(waiting,0,sizeof(waiting)); fclose(fp); }
}

static void bonus_save(void)
{
	FILE *fp=fopen(BONUS_FILE,"wb");
	if (!fp || fwrite(waiting,sizeof(waiting),1,fp)!=1) xlog("altar: cannot write %s",BONUS_FILE);
	if (fp) fclose(fp);
}

static struct waiting *waits_for(int cn)
{
	int n;
	bonus_load();
	for (n=0; n<(int)(sizeof(waiting)/sizeof(waiting[0])); n++) if (waiting[n].cn==cn && waiting[n].date==ch[cn].creation_date) return &waiting[n];
	return 0;
}

int bonus_waiting(int cn) { return waits_for(cn)!=0; }

int stat_group(int s)
{
	int g,k;
	for (g=0; g<GROUPS; g++) for (k=0; group_stats[g][k]>=0; k++) if (group_stats[g][k]==s) return g;
	return 0;
}

static void bonus_text(char *buf,unsigned int e)
{
	int s=ENC_STAT(e);
	sprintf(buf,STAT_PCT(s) ? "%s +%d%%" : "%s +%d",stat_name[s],ENC_SIZE(e));
}

static int bonus_size(int s,int level,int stars,int purple)
{
	int v=stat_size(s,level)*100;
	v=v*(BONUS_SIZE+BONUS_SIZESTAR*stars)/100;
	if (purple) v=v*BONUS_PURPLE/100;
	return max(1,min(100,(v+50)/100));
}

static void roll_offers(struct waiting *w,int group)	// group: 0-3, or -1 for any
{
	int n,k,s,t,picked[3];
	for (k=0; k<3; k++) {
		for (t=0; t<500; t++) {
			if (group>=0) { for (n=0; group_stats[group][n]>=0; n++) ; s=group_stats[group][RANDOM(n)]; }
			else s=RANDOM(STATS);
			for (n=0; n<k; n++) if (picked[n]==s) break;
			if (n<k) continue;
			if (group<0 && (s==ST_BLOCKAMT || s==ST_BLOCK)) { for (n=0; n<k; n++) if (picked[n]==ST_BLOCK || picked[n]==ST_BLOCKAMT) break; if (n<k) continue; }	// one for shields is enough
			break;
		}
		picked[k]=s; w->offer[k]=ENC(s,bonus_size(s,w->level,w->stars,w->purple),w->level);
	}
	w->kind=0;
	bonus_save();
}

/* the boss is dead: three offers for this player, or first the choice of their kind */
void bonus_offer(int cn,int level,int stars,int purple)
{
	struct waiting *w=waits_for(cn);
	int n;

	if (!w) {
		for (n=0; n<(int)(sizeof(waiting)/sizeof(waiting[0])); n++) if (!waiting[n].cn || ch[waiting[n].cn].creation_date!=waiting[n].date || ch[waiting[n].cn].used==USE_EMPTY) break;
		if (n==(int)(sizeof(waiting)/sizeof(waiting[0]))) { xlog("altar: no room for the offers of %s",ch[cn].name); return; }
		w=&waiting[n];
	}
	memset(w,0,sizeof(*w));
	w->cn=cn; w->date=ch[cn].creation_date; w->level=max(1,min(20,level)); w->stars=stars; w->purple=purple;
	if (stars>=BONUS_KIND) { w->kind=1; bonus_save(); } else roll_offers(w,-1);
}

/* ---- items */
static int can_hold(int in)	// may a bonus go on it?
{
	if (!IS_SANEITEM(in) || it[in].used==USE_EMPTY) return 0;
	if (!(it[in].placement&(PL_NECK|PL_ARMS|PL_BELT|PL_LEGS|PL_FEET|PL_WEAPON|PL_SHIELD|PL_CLOAK|PL_RING))) return 0;
	if (it[in].placement&(PL_HEAD|PL_BODY)) return 0;
	if ((it[in].placement&(PL_WEAPON|PL_SHIELD))==(PL_WEAPON|PL_SHIELD)) return 0;			// torches, candles
	if (it[in].driver==73 || it[in].driver==68 || it[in].driver==RUNE_DRIVER || (it[in].flags&IF_LABYDESTROY)) return 0;
	return 1;
}

static int is_shield(int in) { return (it[in].placement&PL_SHIELD) && it_temp[it[in].temp].used && IT_STAT(&it_temp[it[in].temp],ST_BLOCK,0)>0; }

static int held(int in)		// how many bonuses it has
{
	int k,n=0;
	for (k=0; k<BONUS_MAX; k++) n+=SLOT_BONUS(in,k)!=0;
	return n;
}

static int own_rank(int in)	// the rank it needed before any bonus
{
	int k;
	for (k=0; k<BONUS_MAX; k++) if (SLOT(in,k)>>24) return (int)(SLOT(in,k)>>24)-1;
	return max(0,it[in].min_rank);
}

static int needs_rank(int in,int slot,unsigned int e)	// ... and with e in that place
{
	int k,r=max(own_rank(in),ENC_LEVEL(e));
	for (k=0; k<BONUS_MAX; k++) if (k!=slot && SLOT_BONUS(in,k)) r=max(r,ENC_LEVEL(SLOT(in,k)));
	return r;
}

static void put_on(int in,int slot,unsigned int e)
{
	int r=own_rank(in),need=needs_rank(in,slot,e),s;
	if (SLOT_BONUS(in,slot)) { s=ENC_STAT(SLOT(in,slot)); IT_STAT(&it[in],s,0)-=ENC_SIZE(SLOT(in,slot)); }
	IT_STAT(&it[in],ENC_STAT(e),0)+=ENC_SIZE(e);
	SLOT(in,slot)=(e&0xffffff)|((unsigned int)(r+1)<<24);
	it[in].min_rank=need;
	it[in].flags|=IF_UPDATE|IF_IDENTIFIED;
}

/* the item has been made new from its template (a reset): its bonuses go on again, and the rank it needs by itself is the template's */
void bonus_again(int in,unsigned int b1,unsigned int b2)
{
	unsigned int b[BONUS_MAX]={b1&0xffffff,b2&0xffffff};
	int k;
	if (!can_hold(in)) return;
	for (k=0; k<BONUS_MAX; k++) SLOT(in,k)=0;
	for (k=0; k<BONUS_MAX; k++) if (b[k] && ENC_STAT(b[k])>=0 && ENC_STAT(b[k])<STATS) put_on(in,k,b[k]);
}

/* the tooltip's lines about them: the number of lines */
int bonus_tip(int in,char lines[BONUS_MAX+1][60])
{
	int k,n=0,c;
	if (it[in].driver==RUNE_DRIVER) {
		sprintf(lines[0],"Level %d. The item you put it on can then",ENC_LEVEL(it[in].data[0])); sprintf(lines[1],"only be worn by %s and up.",rank_name[ENC_LEVEL(it[in].data[0])]);
		return 2;
	}
	if (!can_hold(in) || !(c=held(in))) return 0;
	sprintf(lines[n++],"From the trial (%d of %d):",c,BONUS_MAX);
	for (k=0; k<BONUS_MAX; k++) if (SLOT_BONUS(in,k)) { lines[n][0]=' '; bonus_text(lines[n++]+1,SLOT(in,k)); }
	return n;
}

static int make_rune(int cn,unsigned int e)
{
	extern int trial_rune_template(void);
	int in=trial_rune_template();
	char buf[60];
	if (!in || !(in=god_create_item(in))) return 0;
	bonus_text(buf,e);
	it[in].data[0]=e; it[in].sprite[0]+=stat_group(ENC_STAT(e));
	snprintf(it[in].name,40,"Rune: %.33s",buf); snprintf(it[in].reference,40,"rune of %.30s",stat_name[ENC_STAT(e)]);
	snprintf(it[in].description,200,"A rune of level %d that holds a bonus: %s. It can be put on an item at the altar at the end of a trial.",ENC_LEVEL(e),buf);
	if (!god_give_char(in,cn)) { it[in].used=USE_EMPTY; return 0; }
	return in;
}

int use_rune(int cn,int in)
{
	if (cn) do_char_log(cn,1,"The rune is cold. It only wakes at the altar at the end of a trial.\n");
	return 0;
}

/* ---- the window */
int altar_client(int cn)		// can his client show it?
{
	int nr=ch[cn].player;
	return nr>0 && nr<MAXPLAYER && player[nr].usnr==cn && player[nr].version>=ALTAR_CLIENT;
}

void altar_line(int cn,int type,int id,int group,int sprite,char *format,...)
{
	unsigned char b[64];
	char buf[200];
	va_list args;
	va_start(args,format); vsnprintf(buf,sizeof(buf),format,args); va_end(args);
	if (altar_client(cn)) {
		memset(b,0,sizeof(b)); b[0]=SV_ALTAR; b[1]=type; b[2]=id; b[3]=group; *(unsigned short*)(b+4)=(unsigned short)sprite;
		strncpy((char*)b+6,buf,57);
		xsend(ch[cn].player,b,64);
		return;
	}
	if (!buf[0]) return;
	switch (type) {
		case AL_CHOICE: do_char_log(cn,1,"  %d: %s\n",id,buf); break;
		case AL_SLOT:   do_char_log(cn,1,"     %s\n",buf); break;
		default:        do_char_log(cn,1,"%s\n",buf); break;
	}
}

static int chance(int base,int stars) { return min(100,base+BONUS_STAR*stars); }

static int pack_sum(int cn)	// changes when a rune comes or goes
{
	int n,in,s=0;
	for (n=0; n<INVSLOTS; n++) if ((in=INV(cn,n)) && it[in].driver==RUNE_DRIVER) s=s*31+n*7+in;
	return s;
}

static void show(int cn)
{
	struct waiting *w=waits_for(cn);
	int n,k,in,runes=0,stars=open_[cn].stars,shrine=open_[cn].at==2;
	char buf[60],b2[60];

	altar_line(cn,AL_BEGIN,0,0,0,shrine ? "The shrine has kept your choice" : "Altar of Souls");
	if (w && w->kind) {			// one thing at a time: first the kind
		altar_line(cn,AL_NOTE,0,0,0,"You have passed the trial. Which kind of bonus?");
		for (k=0; k<GROUPS; k++) { altar_line(cn,AL_CHOICE,KIND_ID+k,k,0,"%s",kind_name[k]); altar_line(cn,AL_ABOUT,KIND_ID+k,0,0,"%s",kind_about[k]); }
		altar_line(cn,AL_ITEMNOTE,0,0,0,"You will get three of this kind to choose from.");
		altar_line(cn,AL_SLOT,0,0,0,"Show me three of these");
		altar_line(cn,AL_END,1,shrine,0,"");
		if (!altar_client(cn)) do_char_log(cn,1,"Type #altar <number> item.\n");
		return;
	}
	if (w) altar_line(cn,AL_NOTE,0,0,0,shrine ? "Choose one bonus. Here you can only take it as a rune." : "You have passed the trial. Choose one bonus.");
	else altar_line(cn,AL_NOTE,0,0,0,"Your runes. Hold an item to put one of them on it.");
	if (w) for (k=0; k<3; k++) {
		bonus_text(buf,w->offer[k]); altar_line(cn,AL_CHOICE,k+1,stat_group(ENC_STAT(w->offer[k])),0,"%s",buf);
		altar_line(cn,AL_ABOUT,k+1,0,0,"%s",what[ENC_STAT(w->offer[k])]);
	}
	if (!shrine) for (n=0; n<INVSLOTS && runes<BONUS_RUNES; n++) if ((in=INV(cn,n)) && it[in].driver==RUNE_DRIVER) {
		bonus_text(buf,it[in].data[0]); altar_line(cn,AL_CHOICE,100+n,stat_group(ENC_STAT(it[in].data[0])),0,"Rune: %s (level %d)",buf,ENC_LEVEL(it[in].data[0]));
		altar_line(cn,AL_ABOUT,100+n,0,0,"%s",what[ENC_STAT(it[in].data[0])]); runes++;
	}
	in=ch[cn].citem;
	if (!shrine && in && !(in&0x80000000) && IS_SANEITEM(in)) {
		if (!can_hold(in)) {
			altar_line(cn,AL_ITEM,0,0,it[in].sprite[0],"%s",it[in].name); altar_line(cn,AL_ITEMNOTE,0,0,0,(it[in].placement&(PL_HEAD|PL_BODY)) ? "Helmets and body armor take soulstones instead." : "No bonus can go on this.");
		} else {
			n=held(in); altar_line(cn,AL_ITEM,1,0,it[in].sprite[0],"%s",it[in].name);
			k=w ? w->level : 0;
			if (n && k>it[in].min_rank) altar_line(cn,AL_ITEMNOTE,0,k>points2rank(ch[cn].points_tot),0,"Then only %s and up can wear it.",rank_name[k]);
			else if (n) altar_line(cn,AL_ITEMNOTE,0,0,0,"It holds %d of %d bonuses.",n,BONUS_MAX);
			else if (k>own_rank(in)) altar_line(cn,AL_ITEMNOTE,0,k>points2rank(ch[cn].points_tot),0,"Then only %s and up can wear it.",rank_name[k]);
			else altar_line(cn,AL_ITEMNOTE,0,0,0,"No bonus yet.");
			if (n<BONUS_MAX) altar_line(cn,AL_SLOT,0,0,0,n ? "Add it as the second bonus (%d%% chance)" : "Add it (always works)",chance(BONUS_SECOND,stars));
			if (n) for (k=0; k<BONUS_MAX; k++) if (SLOT_BONUS(in,k)) { bonus_text(b2,SLOT(in,k)); altar_line(cn,AL_SLOT,k+1,0,0,"Replace %s (%d%% chance)",b2,chance(BONUS_REPLACE,stars)); }
		}
	} else if (!shrine) altar_line(cn,AL_ITEMNOTE,0,0,0,"Hold an item to put the bonus on it.");
	altar_line(cn,AL_END,w!=0,shrine,0,"");
	if (!altar_client(cn)) do_char_log(cn,1,shrine ? "Type #altar <number> rune.\n" : "Type #altar <number> rune, or hold an item and type #altar <number> item (and 1 or 2: the bonus to replace).\n");
}

static void shut(int cn)
{
	if (!open_[cn].at) return;
	open_[cn].at=0;
	if (altar_client(cn)) altar_line(cn,AL_CLOSE,0,0,0,"");
}

/* at: 1 the altar, 2 the shrine. 0: there is nothing for him here */
int altar_show(int cn,int at,int x,int y,int stars)
{
	if (!waits_for(cn) && (at==2 || !pack_sum(cn))) return 0;
	open_[cn].at=at; open_[cn].x=x; open_[cn].y=y; open_[cn].stars=stars; open_[cn].hand=ch[cn].citem; open_[cn].packs=pack_sum(cn);
	show(cn);
	return 1;
}

/* once a second: another item in the hand, or he has walked away */
void altar_tick(void)
{
	int nr,cn;
	for (nr=1; nr<MAXPLAYER; nr++) {
		if (!player[nr].sock || player[nr].state!=ST_NORMAL) continue;
		cn=player[nr].usnr;
		if (!IS_SANECHAR(cn) || !open_[cn].at) continue;
		if (abs(ch[cn].x-open_[cn].x)>2 || abs(ch[cn].y-open_[cn].y)>2) { shut(cn); continue; }
		if (altar_client(cn) && (open_[cn].hand!=(int)ch[cn].citem || open_[cn].packs!=pack_sum(cn))) { open_[cn].hand=ch[cn].citem; open_[cn].packs=pack_sum(cn); show(cn); }
	}
}

void altar_forget(int cn) { open_[cn].at=0; }	// at login

/* #altar <choice> item|rune [bonus to replace], #altar close */
void do_altar(int cn,char *a1,char *a2,char *a3)
{
	struct waiting *w=waits_for(cn);
	int id=atoi(a1),rune=!strcasecmp(a2,"rune"),item=!strcasecmp(a2,"item"),slot=atoi(a3)-1,in2=0,in,k,n,pc,old=0;
	unsigned int e;
	char buf[60],b2[60];

	if (!strcasecmp(a1,"close")) { open_[cn].at=0; return; }
	if (!open_[cn].at || abs(ch[cn].x-open_[cn].x)>2 || abs(ch[cn].y-open_[cn].y)>2) { do_char_log(cn,0,"You have to touch the altar at the end of a trial first.\n"); return; }
	if (!rune && !item) { show(cn); return; }
	if (w && w->kind) {			// the kind first; it stays what he picks
		if (id>=KIND_ID && id<KIND_ID+GROUPS) { chlog(cn,"Altar: picks the kind %s",kind_name[id-KIND_ID]); roll_offers(w,id-KIND_ID); }
		else do_char_log(cn,0,"Pick the kind of bonus first.\n");
		show(cn); return;
	}
	if (id>=1 && id<=3 && w) e=w->offer[id-1];
	else if (id>=100 && id<100+INVSLOTS && open_[cn].at==1 && (in2=INV(cn,id-100)) && it[in2].driver==RUNE_DRIVER) e=it[in2].data[0];
	else { do_char_log(cn,0,"There is no such bonus.\n"); show(cn); return; }
	if (ENC_STAT(e)<0 || ENC_STAT(e)>=STATS) return;
	bonus_text(buf,e);

	if (rune) {
		if (in2) { do_char_log(cn,1,"It is a rune already.\n"); return; }
		if (!make_rune(cn,e)) { do_char_log(cn,0,"Your backpack is full. Make room first.\n"); return; }
		w->cn=0; bonus_save();
		do_char_log(cn,1,"The bonus hardens to a rune: %s.\n",buf);
		chlog(cn,"Altar: takes the rune %s (level %d)",buf,ENC_LEVEL(e));
		if (open_[cn].at==2 || !pack_sum(cn)) shut(cn); else show(cn);
		return;
	}
	if (open_[cn].at!=1) { do_char_log(cn,0,"Here you can only take it as a rune.\n"); return; }
	in=ch[cn].citem;
	if (!in || (in&0x80000000) || !can_hold(in)) { do_char_log(cn,0,"Hold the item that the bonus shall go on. Helmets and body armor take soulstones instead.\n"); return; }
	if ((ENC_STAT(e)==ST_BLOCK || ENC_STAT(e)==ST_BLOCKAMT) && !is_shield(in)) { do_char_log(cn,0,"That bonus only goes on shields.\n"); return; }
	n=held(in);
	for (k=0; k<BONUS_MAX; k++) if (SLOT_BONUS(in,k) && ENC_STAT(SLOT(in,k))==ENC_STAT(e)) break;
	if (k<BONUS_MAX) {			// the same kind twice: only in its place
		if (slot!=k) { do_char_log(cn,0,"The %s has %s already. Choose to replace that one.\n",it[in].reference,stat_name[ENC_STAT(e)]); return; }
	}
	if (slot>=0) {
		if (slot>=BONUS_MAX || !SLOT_BONUS(in,slot)) { do_char_log(cn,0,"There is no such bonus on it.\n"); return; }
		old=1; pc=chance(BONUS_REPLACE,open_[cn].stars);
	} else {
		if (n>=BONUS_MAX) { do_char_log(cn,0,"It holds %d bonuses already. Choose which one to replace.\n",BONUS_MAX); return; }
		for (slot=0; SLOT_BONUS(in,slot); slot++) ;
		pc=n ? chance(BONUS_SECOND,open_[cn].stars) : 100;
	}
	// from here on the bonus is used up
	if (in2) { INV(cn,id-100)=0; it[in2].used=USE_EMPTY; } else { w->cn=0; bonus_save(); }
	if (RANDOM(100)>=pc) {
		do_char_log(cn,0,"The altar flares up and dies down. The bonus is lost, but your %s is unharmed.\n",it[in].reference);
		chlog(cn,"Altar: %s on %s failed (%d%%)",buf,it[in].name,pc);
		fx_add_effect(6,0,ch[cn].x,ch[cn].y,0);
	} else {
		if (old) bonus_text(b2,SLOT(in,slot));
		put_on(in,slot,e);
		if (old) do_char_log(cn,1,"The altar glows. Your %s now has %s instead of %s.\n",it[in].reference,buf,b2);
		else do_char_log(cn,1,"The altar glows. Your %s now has %s.\n",it[in].reference,buf);
		chlog(cn,"Altar: %s (level %d) on %s%s%s (%d%%)",buf,ENC_LEVEL(e),it[in].name,old ? " in place of " : "",old ? b2 : "",pc);
		fx_add_effect(7,0,ch[cn].x,ch[cn].y,0);
	}
	do_update_char(cn);
	open_[cn].packs=pack_sum(cn);
	if (!waits_for(cn) && !pack_sum(cn)) shut(cn); else show(cn);
}
