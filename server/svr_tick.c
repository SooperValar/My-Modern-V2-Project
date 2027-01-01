/*************************************************************************

This file is part of 'Mercenaries of Astonia v2'
Copyright (c) 1997-2001 Daniel Brockhaus (joker@astonia.com)
All rights reserved.

**************************************************************************/

#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <ctype.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#ifdef ONLINE
#include <crypt.h>
#endif

#define TMIDDLEX (TILEX/2)
#define TMIDDLEY (TILEY/2)

#include "server.h"
#include "auth.h"

int ctick=0;

static char intro_msg1[]={"Welcome to Mercenaries of Asgard v2, my friend!\n"};

static char intro_msg2[]={"May your visit here be... interesting.\n"};

static char intro_msg3[]={"\n"};
static char intro_msg4[]={"Use #help (or /help) to get a listing of the text commands.\n"};
//static char intro_msg4[]={"WARNING: Lag scrolls will only work if used not later than four minutes after lagging out!\n"};

static inline unsigned int _mcmp(unsigned char *a,unsigned char *b,unsigned int len)
{
	// align a
	while (len>0 && ((int)(a)&3)) {
		if (*a!=*b) return 1;
		a++; b++; len--;
	}
	// compare as much as possible with 32 bit cmds
	while (len>3) {
		if (*(unsigned int *)a!=*(unsigned int *)b) return 1;
		a+=4; b+=4; len-=4;
	}
	// compare remaining 0-3 bytes
	while (len>0) {
		if (*a!=*b) return 1;
		a++; b++; len--;
	}
	return 0;
}

// some magic to avoid a lot of casts
static inline unsigned int mcmp(void *a,void *b,unsigned int len)
{
	return _mcmp(a,b,len);
}

static inline void *_fdiff(unsigned char *a,unsigned char *b,unsigned int len)
{
	// align a
	while (len>0 && ((int)(a)&3)) {
		if (*a!=*b) return a;
		a++; b++; len--;
	}
	// compare as much as possible with 32 bit cmds
	while (len>3) {
		if (*(unsigned int *)a!=*(unsigned int *)b) {
			while (*a==*b) { a++; b++; }
			return a;
		}
		a+=4; b+=4; len-=4;
	}
	// compare remaining 0-3 bytes
	while (len>0) {
		if (*a!=*b) return a;
		a++; b++; len--;
	}
	return 0;
}

// some magic to avoid a lot of casts
static inline void *fdiff(void *a,void *b,unsigned int len)
{
	return _fdiff(a,b,len);
}

static inline unsigned int _mcpy(unsigned char *a,unsigned char *b,unsigned int len)
{
	// align a
	while (len>0 && ((int)(a)&3)) {
		*a=*b;
		a++; b++; len--;
	}
	// compare as much as possible with 32 bit cmds
	while (len>3) {
		*(unsigned int *)a=*(unsigned int *)b;
		a+=4; b+=4; len-=4;
	}
	// compare remaining 0-3 bytes
	while (len>0) {
		*a=*b;
		a++; b++; len--;
	}
	return 0;
}

// some magic to avoid a lot of casts
static inline unsigned int mcpy(void *a,void *b,unsigned int len)
{
	return _mcpy(a,b,len);
}


static char secret[256]={"\
Ifhjf64hH8sa,-#39ddj843tvxcv0434dvsdc40G#34Trefc349534Y5#34trecerr943\
5#erZt#eA534#5erFtw#Trwec,9345mwrxm gerte-534lMIZDN(/dn8sfn8&DBDB/D&s\
8efnsd897)DDzD'D'D''Dofs,t0943-rg-gdfg-gdf.t,e95.34u.5retfrh.wretv.56\
9v4#asf.59m(D)/ND/DDLD;gd+dsa,fw9r,x  OD(98snfsfa"};

unsigned int xcrypt(unsigned int val)
{
        unsigned int res=0;

        res+=(unsigned int)(secret[ val     &255]);
        res+=(unsigned int)(secret[(val>>8 )&255])<<8;
        res+=(unsigned int)(secret[(val>>16)&255])<<16;
        res+=(unsigned int)(secret[(val>>24)&255])<<24;

        res^=0x5a7ce52e;

        return res;
}

void send_mod(int nr)
{
	int n;
	unsigned char buf[16];
	extern char mod[];

	for (n=0; n<8; n++) {
		buf[0]=SV_MOD1+n;
		memcpy(buf+1,mod+n*15,15);
		csend(nr,buf,16);
	}
}

void plr_challenge_newlogin(int nr)
{
        unsigned char buf[16];
        int tmp;

        tmp=RANDOM(0x3fffffff);
        if (tmp==0) tmp=42;

        player[nr].challenge=tmp;
        player[nr].state=ST_NEW_CHALLENGE;
        player[nr].lasttick=globs->ticker;

        buf[0]=SV_CHALLENGE;
        *(unsigned int *)(buf+1)=tmp;

        csend(nr,buf,16);

	send_mod(nr);
}

void plr_challenge_login(int nr)
{
        unsigned char buf[16];
        int tmp,cn;

	plog(nr,"challenge_login");

        tmp=RANDOM(0x3fffffff);
        if (tmp==0) tmp=42;

        player[nr].challenge=tmp;
        player[nr].state=ST_LOGIN_CHALLENGE;
        player[nr].lasttick=globs->ticker;

        buf[0]=SV_CHALLENGE;
        *(unsigned int *)(buf+1)=tmp;

        csend(nr,buf,16);

        cn=*(unsigned int*)(player[nr].inbuf+1);
        if (cn<1 || cn>=MAXCHARS){
		plog(nr,"sent wrong cn %d in challenge login",cn);
                plr_logout(0,nr,LO_CHALLENGE);
                return;
        }
        player[nr].usnr=cn;

	send_mod(nr);
}

void plr_challenge(int nr)
{
        unsigned int tmp;
	
        tmp=*(unsigned int*)(player[nr].inbuf+1);
        player[nr].version=*(unsigned int*)(player[nr].inbuf+5);
        player[nr].race=*(unsigned int*)(player[nr].inbuf+9);

        if (tmp!=xcrypt(player[nr].challenge)) {
                plog(nr,"Challenge failed");
                plr_logout(player[nr].usnr,nr,LO_CHALLENGE);
                return;
        }
        switch(player[nr].state) {
                case ST_NEW_CHALLENGE:          player[nr].state=ST_NEWLOGIN; player[nr].lasttick=globs->ticker; break;
                case ST_LOGIN_CHALLENGE:        player[nr].state=ST_LOGIN; player[nr].lasttick=globs->ticker; break;
                case ST_CHALLENGE:              player[nr].state=ST_NORMAL; player[nr].lasttick=globs->ticker; player[nr].ltick=0; break;
                default:                        plog(nr,"Challenge reply at unexpected state");
        }

        plog(nr,"Challenge ok");
}

void plr_perf_report(int nr)
{
        int ticksize,_idle,skip; //,cn;
//      float kbps;

        ticksize=*(unsigned short*)(player[nr].inbuf+1);
        skip=*(unsigned short*)(player[nr].inbuf+3);
        _idle=*(unsigned short*)(player[nr].inbuf+5);
//      kbps=*(float *)(player[nr].inbuf+7);

        player[nr].lasttick=globs->ticker;      // update timeout

//      plog(nr,"ticksize=%3d, %2d%% skip, %2d%% idle, %2.2fkBps",
//              ticksize,skip,_idle,kbps);

/*      cn=player[nr].usnr;
        if (cn) {
                chlog(cn,"HP=%d/%d End=%d/%d, Mana=%d/%d, Exp=%d/%d, TS=%d, SK=%d%% ID=%d%%",
                        ch[cn].a_hp/1000,ch[cn].hp[5],
                        ch[cn].a_end/1000,ch[cn].end[5],
                        ch[cn].a_mana/1000,ch[cn].mana[5],
                        ch[cn].points,ch[cn].points_tot,
                        ticksize,skip,_idle);
        }*/
}

void plr_unique(int nr)
{
    char buf[16];

    player[nr].unique=*(unsigned long long*)(player[nr].inbuf+1);
    plog(nr,"received unique %llX",player[nr].unique);

    if (!player[nr].unique) {
	globs->unique++;
	player[nr].unique=globs->unique;

	buf[0]=SV_UNIQUE;
	*(unsigned long long*)(buf+1)=player[nr].unique;
	xsend(nr,buf,9);

	plog(nr,"sent unique %llX",player[nr].unique);
    }
}

void plr_cmd_move(int nr)
{
        int x,y;
        int cn;

        x=*(unsigned short*)(player[nr].inbuf+1);
        y=*(unsigned short*)(player[nr].inbuf+3);

        cn=player[nr].usnr;

        ch[cn].attack_cn=0;
        ch[cn].goto_x=x;
        ch[cn].goto_y=y;
        ch[cn].misc_action=0;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;
}

void plr_cmd_reset(int nr)
{
        int cn;

        cn=player[nr].usnr;

        ch[cn].use_nr=0;
        ch[cn].skill_nr=0;
        ch[cn].attack_cn=0;
        ch[cn].goto_x=0;
        ch[cn].goto_y=0;
        ch[cn].misc_action=0;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;
}

void plr_cmd_turn(int nr)
{
        int x,y;
        int cn;

        x=*(unsigned short*)(player[nr].inbuf+1);
        y=*(unsigned short*)(player[nr].inbuf+3);

        cn=player[nr].usnr;

        if (IS_BUILDING(cn) && x>=0 && x<MAPX && y>=0 && y<MAPY) {	// (MyV2: only on the map)
                do_char_log(cn,3,"x=%d, y=%d, m=%d,light=%d, indoors=%lld, dlight=%d.\n",
                        x,y,x+y*MAPX,map[x+y*MAPX].light,map[x+y*MAPX].flags&MF_INDOORS,map[x+y*MAPX].dlight);

                do_char_log(cn,3,"ch=%d, to_ch=%d, it=%d.\n",
                        map[x+y*MAPX].ch,map[x+y*MAPX].to_ch,map[x+y*MAPX].it);
                do_char_log(cn,3,"flags=%04X %04X\n",
                            (unsigned int) (map[x+y*MAPX].flags>>32),
                            (unsigned int) (map[x+y*MAPX].flags&0xFFFF));

               	do_char_log(cn,3,"sprite=%d, fsprite=%d\n",
               		map[x+y*MAPX].sprite,map[x+y*MAPX].fsprite);
        }


        ch[cn].attack_cn=0;
        ch[cn].goto_x=0;
        ch[cn].misc_action=DR_TURN;
        ch[cn].misc_target1=x;
        ch[cn].misc_target2=y;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;
}

// inventory manipulation... moves citem from/to item or worn - will be done at once
void plr_cmd_inv(int nr)
{
        int what,n,tmp,cn,in,co;

        cn=player[nr].usnr;

        what=*(unsigned int*)(player[nr].inbuf+1);
        n=*(unsigned int*)(player[nr].inbuf+5);
        co=*(unsigned int*)(player[nr].inbuf+9);
        if (co<1 || co>=MAXCHARS) co=0;

        if (what==0) { // normal inventory
                if (n<0 || n>=INVSLOTS) return;        // sanity check
                if (ch[cn].stunned) return;

                tmp=INV(cn,n);

		if (IS_SANEITEM(tmp) && it[tmp].temp == IT_LAGSCROLL) return;

		do_update_char(cn);
                if (ch[cn].citem&0x80000000) {
                        tmp=ch[cn].citem&0x7fffffff;
                        if (tmp>0) ch[cn].gold+=tmp;
                        ch[cn].citem=0;
                        return;
                } else if (ch[cn].citem && tmp && !IS_BUILDING(cn) && stack_same(tmp,ch[cn].citem)) {
                        // MyV2: the stack / scroll in the hand goes onto the matching one (what doesn't fit stays in the hand)
                        if (stack_merge(tmp,ch[cn].citem)) ch[cn].citem=0;
                        else if (STACKS(stack_kind(tmp)) && stack_count(tmp)>=STACK_MAX) do_char_log(cn,0,"That stack is full (%d).\n",STACK_MAX);
                        do_update_char(cn);
                        return;
                } else {
                        if (!IS_BUILDING(cn))
                                INV(cn,n)=ch[cn].citem;
                        else {
                                ch[cn].misc_action=DR_SINGLEBUILD;
                                do_char_log(cn,3,"Single mode\n");
                        }
                }
                ch[cn].citem=tmp;
                return;
        }
        if (what==10) { // MyV2 (Godot client, Nov 25): the HUD trash can destroys the item in the hand
                in=ch[cn].citem;
                if (!in || ch[cn].stunned) return;
                if (in&0x80000000) { do_char_log(cn,0,"Gold can't go in the trash.\n"); return; }
                ch[cn].citem=0;
                if (IS_SANEITEM(in) && it[in].used) {
                        do_char_log(cn,1,"You disposed of the %s.\n",it[in].reference);
                        chlog(cn,"Trashed %s (%d) from the hand",it[in].name,in);
                        it[in].used=USE_EMPTY;
                }
                do_update_char(cn);
                return;
        }
        if (what==9) { // MyV2: Ctrl+click on the backpack: one from a stack into the hand (or onto the stack in the hand)
                int hand=ch[cn].citem,one;
                if (n<0 || n>=INVSLOTS || ch[cn].stunned) return;
                if (!(in=INV(cn,n))) return;
                if (!STACKS(stack_kind(in))) return;
                if (!hand) {
                        if (stack_count(in)<2) { ch[cn].citem=in; INV(cn,n)=0; }
                        else if ((one=stack_split(in,1))) { ch[cn].citem=one; it[one].carried=cn; }
                } else if (!(hand&0x80000000) && stack_same(hand,in)) {
                        if (stack_count(hand)>=STACK_MAX) { do_char_log(cn,0,"The stack in your hand is full (%d).\n",STACK_MAX); return; }
                        IT_STACK(hand)=stack_count(hand)+1; it[hand].flags|=IF_UPDATE;
                        if (!stack_use_one(in)) { it[in].used=USE_EMPTY; INV(cn,n)=0; }
                }
                do_update_char(cn);
                return;
        }
        if (what==1) { // big inventory
                if (ch[cn].stunned) return;

                do_swap_item(cn,n);
                return;
        }
        if (what==2) {
                if (ch[cn].stunned) return;

                if (ch[cn].citem) return;
                if (n>ch[cn].gold) return;
                if (n<=0) return;
                ch[cn].citem=0x80000000|n;
                ch[cn].gold-=n;

		do_update_char(cn);
                return;
        }
        if (what==5) {
                if (n<0 || n>19 || IS_BUILDING(cn)) return; // sanity check
                ch[cn].use_nr=n;
                ch[cn].skill_target1=co;
                return;
        }
        if (what==6) {
                if (n<0 || n>=INVSLOTS || IS_BUILDING(cn)) return; // sanity check
                ch[cn].use_nr=n+20;
                ch[cn].skill_target1=co;
                return;
        }
        if (what==7) {
                if (n<0 || n>19 || IS_BUILDING(cn)) return; // sanity check
                if ((in=ch[cn].worn[n])!=0) do_look_item(cn,in);
                return;
        }
        if (what==8) {
                if (n<0 || n>=INVSLOTS || IS_BUILDING(cn)) return; // sanity check
                if ((in=INV(cn,n))!=0) do_look_item(cn,in);
                return;
        }
        plog(nr,"Unknown CMD-INV-what %d",what);
}

void plr_cmd_inv_look(int nr)
{
        int n,cn,in;

        cn=player[nr].usnr;

        n=*(unsigned short*)(player[nr].inbuf+1);

        if (n<0 || n>=INVSLOTS) return;        // sanity check
        if (IS_BUILDING(cn)) {
                ch[cn].citem=INV(cn,n);
                do_char_log(cn,3,"Area mode\n");
                ch[cn].misc_action=DR_AREABUILD1;
                return;
        }
        if ((in=INV(cn,n))!=0) do_look_item(cn,in);
}

void plr_cmd_mode(int nr)       // speed change, done at once
{
        int cn,mode;
        static char *speedname[3]={"Slow","Normal","Fast"};

        cn=player[nr].usnr;

        mode=*(unsigned short*)(player[nr].inbuf+1);
        if (mode<0 || mode>2) return;

        ch[cn].mode=(unsigned char)mode;

        do_update_char(cn);

        plog(nr,"Speed mode: %d (%s)",mode,speedname[mode]);
}

void plr_cmd_drop(int nr)
{
        int x,y,xs,ys,xe,ye;
        int cn;

        x=*(unsigned short*)(player[nr].inbuf+1);
        y=*(unsigned short*)(player[nr].inbuf+3);

        cn=player[nr].usnr;

        if (IS_BUILDING(cn)) {
                if (ch[cn].misc_action==DR_AREABUILD2) {

                        do_char_log(cn,3,"Areaend: %d,%d\n",x,y);
                        xs=x;
                        ys=y;
                        xe=ch[cn].misc_target1;
                        ye=ch[cn].misc_target2;
                        if (xs>xe) { x=xe; xe=xs; xs=x; }
                        if (ys>ye) { y=ye; ye=ys; ys=y; }
                        do_char_log(cn,3,"Area: %d,%d - %d,%d\n",
                                xs,ys,xe,ye);

                        build_undo_begin(cn);
                        for (x=xs; x<=xe; x++)
                                for (y=ys; y<=ye; y++)
                                        build_drop(x,y,ch[cn].citem);

                        ch[cn].misc_action=DR_AREABUILD1;
                } else if (ch[cn].misc_action==DR_AREABUILD1) {
                        ch[cn].misc_action=DR_AREABUILD2;
                        ch[cn].misc_target1=x;
                        ch[cn].misc_target2=y;
                        do_char_log(cn,3,"Areastart: %d,%d\n",x,y);
                } else if (ch[cn].misc_action==DR_SINGLEBUILD) {
                        build_undo_begin(cn);
                        build_drop(x,y,ch[cn].citem);
                }
                return;
        }

        ch[cn].attack_cn=0;
        ch[cn].goto_x=0;
        ch[cn].misc_action=DR_DROP;
        ch[cn].misc_target1=x;
        ch[cn].misc_target2=y;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;
}

void plr_cmd_give(int nr)
{
        int cn,co;

        co=*(unsigned int*)(player[nr].inbuf+1);

        if (co<0 || co>=MAXCHARS) return;

        cn=player[nr].usnr;

        ch[cn].attack_cn=0;
        ch[cn].goto_x=0;
        ch[cn].misc_action=DR_GIVE;
        ch[cn].misc_target1=co;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;
}

void plr_cmd_pickup(int nr)
{
        int x,y;
        int cn;

        x=*(unsigned short*)(player[nr].inbuf+1);
        y=*(unsigned short*)(player[nr].inbuf+3);

        cn=player[nr].usnr;

        if (IS_BUILDING(cn)) {
                if (build_clear_click(cn,x,y)) return;	// a #clear corner
                build_undo_begin(cn);
                build_remove(x,y);
                return;
        }

        ch[cn].attack_cn=0;
        ch[cn].goto_x=0;
        ch[cn].misc_action=DR_PICKUP;
        ch[cn].misc_target1=x;
        ch[cn].misc_target2=y;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;
}

void plr_cmd_use(int nr)
{
        int x,y;
        int cn;

        cn=player[nr].usnr;

        x=*(unsigned short*)(player[nr].inbuf+1);
        y=*(unsigned short*)(player[nr].inbuf+3);

        ch[cn].attack_cn=0;
        ch[cn].goto_x=0;
        ch[cn].misc_action=DR_USE;
        ch[cn].misc_target1=x;
        ch[cn].misc_target2=y;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;
}

void plr_cmd_attack(int nr)
{
        int cn,co;

        co=*(unsigned int*)(player[nr].inbuf+1);
        if (co<0 || co>=MAXCHARS) return;

        cn=player[nr].usnr;

        ch[cn].attack_cn=co;
        ch[cn].goto_x=0;
        ch[cn].misc_action=0;
        ch[cn].cerrno=0;
        ch[cn].data[12]=globs->ticker;

        plog(nr,"Trying to attack %s (%d)",ch[co].name,co);
        remember_pvp(cn,co);
}

void plr_cmd_look(int nr,int autoflag)
{
        int cn,co;

        co=*(unsigned short*)(player[nr].inbuf+1);

        cn=player[nr].usnr;

        if (co&0x8000) do_look_depot(cn,co&0x7fff);
        else do_look_char(cn,co,0,autoflag,0);
}

extern char *at_name[];
int barter(int cn,int opr,int flag);
int do_item_value(int in);

/* ---- item tooltips ---------------------------------------------------------
 * The client asks about one item (backpack slot, worn slot or a slot in the
 * shop / grave it has open) and gets the lines of a small info window back:
 * SV_ITEMINFO packets of 64 bytes: where, slot, line, font, 60 chars of text;
 * line 255 ends the list.
 */
static int tip_div=0;	// a divider is wanted before the next line

static void tip_sep(void) { tip_div=1; }

static void tip_line(int nr,int where,int slot,int *line,int font,char *format,...)
{
	unsigned char buf[64];
	va_list args;
	char tmp[200];

	if (*line>=63) return;	// the client keeps 64 lines
	if (tip_div && *line) {	// font 9, no text: the client draws a thin line
		memset(buf,0,64);
		buf[0]=SV_ITEMINFO; buf[1]=where; buf[2]=slot; buf[3]=*line; buf[4]=9;
		xsend(nr,buf,64);
		(*line)++;
	}
	tip_div=0;
	va_start(args,format);
	vsnprintf(tmp,sizeof(tmp),format,args);
	va_end(args);

	memset(buf,0,64);
	buf[0]=SV_ITEMINFO; buf[1]=where; buf[2]=slot; buf[3]=*line; buf[4]=font;
	strncpy((char*)buf+5,tmp,58);
	xsend(nr,buf,64);
	(*line)++;
}

static char *tip_money(int v,char *buf)
{
	if (v<100) sprintf(buf,"%dS",v);
	else if (v%100) sprintf(buf,"%dG %dS",v/100,v%100);
	else sprintf(buf,"%dG",v/100);
	return buf;
}

/* build mode: the backpack holds build pieces, not items - zone flags
 * (0x40000000|flag), floor sprites (0x20000000|sprite) or item templates */
static void tip_build(int nr,int cn,int slot,int *line)
{
	static struct { unsigned long long f; char *name; char *what; } fl[]={
		{MF_MOVEBLOCK,"Move block","Nobody can walk onto the tile."},{MF_SIGHTBLOCK,"Sight block","Nobody can see through the tile."},
		{MF_INDOORS,"Indoors","No daylight or weather."},{MF_UWATER,"Under water","Breath runs out here."},
		{MF_NOLAG,"No lag","Lagging players are not kept here."},{MF_NOMONST,"No monsters","Monsters will not step here."},
		{MF_BANK,"Bank","Players can use their depot here."},{MF_TAVERN,"Tavern","Players can log out safely here."},
		{MF_NOMAGIC,"No magic","Spells cannot be cast here."},{MF_DEATHTRAP,"Death trap","Stepping here kills."},
		{MF_ARENA,"Arena","Deaths here are arena deaths."},{MF_NOEXPIRE,"No expire","Items lying here never decay."},
		{MF_NOFIGHT,"No fight","Nobody can attack here."},{MF_LIT,"Lit","Always fully lit, day and night."},{MF_NOLIGHT,"No light","Own lights do not shine here."}};
	unsigned int v=INV(cn,slot);
	int n,t;
	char buf[80],*s,*d;

	tip_div=0;
	if (!v) return;
	if (v&0x40000000) {
		unsigned long long f=v&0x3fffffff;
		for (n=0; n<(int)(sizeof(fl)/sizeof(fl[0])); n++) if (fl[n].f==f) break;
		tip_line(nr,0,slot,line,1,"Zone flag: %s",n<(int)(sizeof(fl)/sizeof(fl[0])) ? fl[n].name : "?");
		tip_sep();
		if (n<(int)(sizeof(fl)/sizeof(fl[0]))) tip_line(nr,0,slot,line,2,"%s",fl[n].what);
		tip_line(nr,0,slot,line,1,"Drop it on a tile to switch it");
		tip_line(nr,0,slot,line,1,"on or off there.");
		return;
	}
	if (v&0x20000000) {
		tip_line(nr,0,slot,line,1,"Floor tile");
		tip_sep();
		tip_line(nr,0,slot,line,2,"Sprite %d",v&0x1fffffff);
		tip_line(nr,0,slot,line,1,"Right-click on the map to lay it.");
		return;
	}
	t=(int)v;
	if (t<1 || t>=MAXTITEM || it_temp[t].used==USE_EMPTY) return;
	tip_line(nr,0,slot,line,1,"%s",it_temp[t].name);
	tip_sep();
	tip_line(nr,0,slot,line,2,"Template %d, sprite %d",t,it_temp[t].sprite[0]);
	if ((it_temp[t].flags&IF_MOVEBLOCK) && (it_temp[t].flags&IF_SIGHTBLOCK)) tip_line(nr,0,slot,line,2,"Blocks walking and sight");
	else if (it_temp[t].flags&IF_MOVEBLOCK) tip_line(nr,0,slot,line,2,"Blocks walking");
	else if (it_temp[t].flags&IF_SIGHTBLOCK) tip_line(nr,0,slot,line,2,"Blocks sight");
	if (it_temp[t].light[0]>0) tip_line(nr,0,slot,line,2,"%+5d Light",it_temp[t].light[0]);
	if (it_temp[t].driver) tip_line(nr,0,slot,line,2,"Driver %d%s",it_temp[t].driver,(it_temp[t].flags&IF_USE) ? ", can be used" : "");
	tip_sep();
	s=it_temp[t].description;
	for (n=0; n<3 && *s; n++) {
		while (*s==' ') s++;
		d=buf;
		while (*s && d-buf<36) *d++=*s++;
		if (*s && *s!=' ') { char *sp=d; while (sp>buf && sp[-1]!=' ') sp--; if (sp>buf+10) { s-=d-sp; d=sp; } }
		*d=0;
		if (n==2 && *s) strcpy(d>buf+33 ? buf+33 : d,"...");
		if (buf[0]) tip_line(nr,0,slot,line,1,"%s",buf);
	}
}

/* ---- equipment compare: what wearing this item would change ---------------
 * stats as one vector: WV, AV, 5 attributes, hp/end/mana, the skills, the bonus stats */
#define CMP_N	(10+SKILLS+STATS)	// (MyV2: the bonus stats after the skills)
static void cmp_vec(int in,int *v,int add)
{
	int act,n;
	if (!in || in>=MAXITEM || it[in].used==USE_EMPTY) return;
	act=it[in].active ? 1 : 0;
	v[0]+=add*it[in].weapon[act];
	v[1]+=add*it[in].armor[act];
	for (n=0; n<5; n++) v[2+n]+=add*it[in].attrib[n][act];
	v[7]+=add*it[in].hp[act]; v[8]+=add*it[in].end[act]; v[9]+=add*it[in].mana[act];
	for (n=0; n<SKILLS; n++) v[10+n]+=add*it[in].skill[n][act];
	for (n=0; n<STATS; n++) v[10+SKILLS+n]+=add*IT_STAT(&it[in],n,act);
}

static void cmp_name(int in,char *buf)
{
	if (in && in<MAXITEM && it[in].used!=USE_EMPTY) { strncpy(buf,it[in].name,30); buf[30]=0; }
	else strcpy(buf,"nothing");
}

/* ---- the Godot client's tooltip (client version 3.0.0 and up): the item's stats as a table -------
 * one font 15 line per row, cells split by tabs, each cell starting with its colour letter
 * (r red, y yellow, g green, b blue, t teal, w white, d grey, o orange, p pink); the first row is the header.
 * Font 16 is a grey line. merc.exe never gets either. Rows use the compare vector's order:
 * WV, AV, 5 attributes, hp/end/mana, the skills, the bonus stats (k), and Light (k=-1) after AV */
#define TIP_TABLE	15
#define TIP_DIM		16

static int tip_val(int in,int k,int a)
{
	if (k==-1) return a<2 ? it[in].light[a] : 0;
	if (k==0) return a<2 ? it[in].weapon[a] : 0;
	if (k==1) return a<2 ? it[in].armor[a] : 0;
	if (k<7) return it[in].attrib[k-2][a];
	if (k==7) return it[in].hp[a];
	if (k==8) return it[in].end[a];
	if (k==9) return it[in].mana[a];
	if (k>=10+SKILLS) return a<2 ? IT_STAT(&it[in],k-10-SKILLS,a) : 0;
	return it[in].skill[k-10][a];
}

static int tip_need(int in,int k)
{
	int v;
	if (k<2) return 0;
	v=tip_val(in,k,2);
	if (k<7 && v<=1) return 0;	// attributes of 1 are no requirement
	return v;
}

static int tip_has(int cn,int k)
{
	if (k<7) return ch[cn].attrib[k-2][0];
	if (k==7) return ch[cn].hp[0];
	if (k==8) return ch[cn].end[0];
	if (k==9) return ch[cn].mana[0];
	return ch[cn].skill[k-10][0];
}

static char *tip_stat(int k)
{
	static char *vn[10]={"Weapon Value","Armor Value",0,0,0,0,0,"Hitpoints","Endurance","Mana"};
	if (k==-1) return "Light";
	if (k>=2 && k<7) return at_name[k-2];
	if (k>=10+SKILLS) return stat_name[k-10-SKILLS];
	if (k>=10) return skilltab[k-10].name;
	return vn[k];
}

static int tip_pct(int k) { return k>=10+SKILLS && STAT_PCT(k-10-SKILLS); }

/* MyV2 (Dec 31, Cody): the colours say what a stat is about: orange damage, blue staying alive, pink magic, green healing,
 * regeneration and potions, yellow speed, white the rest. The client's Offenses / Defenses lists use the same. */
static char skill_colour(int sk)
{
	switch(sk) {
		case SK_SURROUND: case SK_WARCRY:			return 'o';
		case SK_RESIST: case SK_IMMUN: case SK_ARMORM: case SK_SHIELD:		return 'b';
		case SK_REGEN: case SK_REST: case SK_MEDIT:		return 'g';
		case SK_CONCEN: case SK_SENSE:				return 'p';
	}
	if (skilltab[sk].sortkey=='C') return 'o';
	if (skilltab[sk].sortkey=='R') return 'p';
	return 'w';
}

static char tip_colour(int k)
{
	static char *sc="ooobbppppgggbbo";	// ST_*
	if (k==0) return 'o';
	if (k==1) return 'b';
	if (k<10) return 'w';
	if (k<10+SKILLS) return skill_colour(k-10);
	return sc[k-10-SKILLS];
}

static void tip_cell(char *row,char colour,char *text)
{
	int l=strlen(row);
	if (l>=60) return;
	if (l) row[l++]='\t';
	if (*text) row[l++]=colour;
	snprintf(row+l,64-l,"%s",text);
}

static void tip_num(char *row,int v,char plus,int pct)
{
	char b[16];
	if (!v) { tip_cell(row,0,""); return; }
	sprintf(b,pct ? "%+d%%" : "%+d",v);
	tip_cell(row,v>0 ? plus : 'r',b);
}

/* the worn slots each compare column stands for (-1: none); returns the number of columns,
 * -1 when a two-handed weapon blocks the item (a shield) */
static int tip_cmp_columns(int cn,int in,int cols[2][2])
{
	int pl=it[in].placement,w=-1,rh=ch[cn].worn[WN_RHAND];
	cols[0][0]=cols[0][1]=cols[1][0]=cols[1][1]=-1;
	if (!pl) return 0;
	if (pl&PL_RING) { cols[0][0]=WN_LRING; cols[1][0]=WN_RRING; return 2; }
	if (pl&PL_TWOHAND) { cols[0][0]=WN_RHAND; cols[0][1]=WN_LHAND; return 1; }
	if (pl&PL_SHIELD && rh && (it[rh].placement&PL_TWOHAND)) return -1;
	if (pl&PL_HEAD) w=WN_HEAD; else if (pl&PL_NECK) w=WN_NECK; else if (pl&PL_BODY) w=WN_BODY;
	else if (pl&PL_ARMS) w=WN_ARMS; else if (pl&PL_BELT) w=WN_BELT; else if (pl&PL_LEGS) w=WN_LEGS;
	else if (pl&PL_FEET) w=WN_FEET; else if (pl&PL_WEAPON) w=WN_RHAND; else if (pl&PL_SHIELD) w=WN_LHAND;
	else if (pl&PL_CLOAK) w=WN_CLOAK;
	if (w<0) return 0;
	cols[0][0]=w;
	return 1;
}

static void tip_table(int nr,int where,int slot,int *line,int cn,int in,int act)
{
	int cols[2][2],ncmp=0,c,k,j,a,ok,need=0,useact,v[2][CMP_N],worn,shown;
	char row[80],cap[80],n1[40],n2[40];

	useact=(it[in].flags&IF_USEACTIVATE) ? 1 : 0;
	a=useact ? 0 : act;
	if (where!=1) ncmp=tip_cmp_columns(cn,in,cols);
	memset(v,0,sizeof(v));
	for (c=0; c<ncmp; c++) {
		cmp_vec(in,v[c],1);
		for (j=0; j<2; j++) if (cols[c][j]>=0) cmp_vec(ch[cn].worn[cols[c][j]],v[c],-1);
	}
	for (k=2; k<CMP_N; k++) if (tip_need(in,k)) need=1;

	row[0]=0;
	tip_cell(row,'d',"Stat"); tip_cell(row,'d',"Bonus");
	if (useact) tip_cell(row,'d',"Active");
	if (ncmp==2) { tip_cell(row,'d',"vs L"); tip_cell(row,'d',"vs R"); }
	else if (ncmp==1) tip_cell(row,'d',"vs worn");
	if (need) tip_cell(row,'d',"Needs");
	tip_line(nr,where,slot,line,TIP_TABLE,"%s",row);

	for (j=0; j<=CMP_N; j++) {
		k=j<2 ? j : (j==2 ? -1 : j-1);	// Light after AV
		shown=tip_val(in,k,a) || (useact && tip_val(in,k,1)) || tip_need(in,k);
		for (c=0; c<ncmp && k>=0; c++) if (v[c][k]) shown=1;
		if (!shown) continue;
		row[0]=0;
		tip_cell(row,tip_colour(k),tip_stat(k));
		tip_num(row,tip_val(in,k,a),'g',tip_pct(k));
		if (useact) tip_num(row,tip_val(in,k,1),'t',tip_pct(k));
		for (c=0; c<ncmp; c++) tip_num(row,k>=0 ? v[c][k] : 0,'g',tip_pct(k));
		if (need) {
			if (tip_need(in,k)) {
				ok=tip_has(cn,k)>=tip_need(in,k) && (k<10 || tip_has(cn,k));
				sprintf(n1,"%d",tip_need(in,k));
				tip_cell(row,ok ? 'y' : 'r',n1);
			} else tip_cell(row,0,"");
		}
		tip_line(nr,where,slot,line,TIP_TABLE,"%s",row);
	}

	if (ncmp<0) {
		cmp_name(ch[cn].worn[WN_RHAND],n1);
		tip_line(nr,where,slot,line,0,"Can't be used with your %s.",n1);
	} else if (ncmp==2) {
		cmp_name(ch[cn].worn[WN_LRING],n1); cmp_name(ch[cn].worn[WN_RRING],n2);
		if (ch[cn].worn[WN_LRING]) tip_line(nr,where,slot,line,TIP_DIM,"vs L: your %s",n1);
		else tip_line(nr,where,slot,line,TIP_DIM,"vs L: no ring worn");
		if (ch[cn].worn[WN_RRING]) tip_line(nr,where,slot,line,TIP_DIM,"vs R: your %s",n2);
		else tip_line(nr,where,slot,line,TIP_DIM,"vs R: no ring worn");
	} else if (ncmp==1) {
		worn=0; cap[0]=0;
		for (j=0; j<2; j++) if (cols[0][j]>=0 && ch[cn].worn[cols[0][j]]) {
			cmp_name(ch[cn].worn[cols[0][j]],n1);
			if (worn++) strcat(cap," and ");
			strcat(cap,n1);
		}
		if (worn) tip_line(nr,where,slot,line,TIP_DIM,"vs worn: your %s",cap);
		else tip_line(nr,where,slot,line,TIP_DIM,"vs worn: nothing worn there");
	}
	// which worn slots the client shows beside it (Shift)
	if (ncmp==2) tip_line(nr,where,slot,line,8,"W %d %d",WN_LRING,WN_RRING);
	else if (ncmp==1) {
		row[0]=0;
		for (j=0; j<2; j++) if (cols[0][j]>=0 && ch[cn].worn[cols[0][j]]) sprintf(row+strlen(row)," %d",cols[0][j]);
		if (row[0]) tip_line(nr,where,slot,line,8,"W%s",row);
	}
}

/* the description, wrapped at about 36 characters, at most 6 lines (notes can be long) */
static void tip_desc(int nr,int where,int slot,int *line,int in)
{
	char buf[80],*s,*d;
	int n;

	s=it[in].description;
	for (n=0; n<6 && *s; n++) {
		while (*s==' ') s++;
		d=buf;
		while (*s && d-buf<36) *d++=*s++;
		if (*s && *s!=' ') {	// back up to the last space
			char *sp=d; while (sp>buf && sp[-1]!=' ') sp--;
			if (sp>buf+10) { s-=d-sp; d=sp; }
		}
		*d=0;
		if (n==5 && *s) strcpy(d>buf+33 ? buf+33 : d,"...");
		if (buf[0]) tip_line(nr,where,slot,line,1,"%s",buf);
	}
}

/* ---- MyV2 (Dec 31, Cody): what an attribute, hitpoints / endurance / mana or a skill gives right now, for the client's
 * hover box over its name. Asked for like an item, with where=3 and slot = 0-4 attributes, 5-7 pools, 8 and up skills. */
#define TIP_WHITE	10
static void si_row(int nr,int slot,int *line,char colour,char *what,char *format,...)
{
	va_list args;
	char v[60],row[80];
	va_start(args,format); vsnprintf(v,sizeof(v),format,args); va_end(args);
	row[0]=0; tip_cell(row,colour,what); tip_cell(row,colour,v);
	tip_line(nr,3,slot,line,TIP_TABLE,"%s",row);
}

static void si_head(int nr,int slot,int *line)
{
	tip_sep();
	tip_line(nr,3,slot,line,TIP_TABLE,"dGives you now\t");
}

/* a text of any length, cut into lines the client can hold */
static void si_text(int nr,int slot,int *line,int font,char *s)
{
	char buf[60]; int n;
	while (*s) {
		while (*s==' ') s++;
		n=strlen(s);
		if (n>44) { for (n=44; n>10 && s[n]!=' '; n--) ; if (n==10) n=44; }
		memcpy(buf,s,n); buf[n]=0; s+=n;
		if (buf[0]) tip_line(nr,3,slot,line,font,"%s",buf);
	}
}

#define HUND(v)	(v)/100,abs(v)%100
/* what a spell costs, after Concentrate (skill_driver.c: the numbers given to spellcost()) */
static void si_cost(int nr,int cn,int slot,int *line,int cost)
{
	if (ch[cn].skill[SK_CONCEN][0]) cost-=cost*ch[cn].skill[SK_CONCEN][5]/300;
	si_row(nr,slot,line,'p',"Costs","%d mana",max(1,cost));
}
static void stat_info(int nr,int cn,int slot,int *line)
{
	static char *adesc[5]={"Courage. It feeds many skills.","The power of your mind over magic.","Your feeling for magic.","How quick and nimble you are.","How hard you hit."};
	static char *pdesc[3]={"How much you can take before you die.","Fast mode, fighting and some skills use it up.","Spells use it up."};
	int val[META_COUNT],n,k,v,base,moon=20,st=ch[cn].attrib[AT_STREN][5],wi=ch[cn].attrib[AT_WILL][5],ghost=ch[cn].skill[SK_GHOST][0]!=0;
	unsigned char show[META_COUNT];
	char buf[600];

	tip_div=0;
	meta_stats(cn,val,show);
	if (((globs->flags&GF_MAYHEM) || globs->newmoon)) moon=10;
	if (globs->fullmoon) moon=40;

	if (slot<5) {
		v=ch[cn].attrib[slot][5];
		tip_line(nr,3,slot,line,TIP_WHITE,"%s  %d",at_name[slot],v);
		tip_sep(); si_text(nr,slot,line,1,adesc[slot]);
		si_head(nr,slot,line);
		if (slot==AT_STREN) si_row(nr,slot,line,'o',"Strength Bonus","0 to %d",val[META_STRBONUS]);
		if (slot==AT_STREN || slot==AT_AGIL) si_row(nr,slot,line,'y',"Attack Speed","%d.%02d/s",HUND(val[META_SPEED]));
		if (slot==AT_AGIL || slot==AT_INT) si_row(nr,slot,line,'y',"Cast Speed","%d.%02d/s",HUND(val[META_CASTSPEED]));
		if (slot==AT_AGIL || (slot==AT_STREN && st>=wi) || (slot==AT_WILL && wi>st)) si_row(nr,slot,line,'y',"Move Speed","%d.%02d/s",HUND(val[META_MOVESPEED]));
		if (slot==AT_STREN && wields_2h(cn,1)) { k=wp2h_chance(cn,1); si_row(nr,slot,line,'o',"Greataxe crits","%d.%d%%",k/10,k%10); }
		if (slot==AT_AGIL && wields_2h(cn,0)) { k=wp2h_chance(cn,0); si_row(nr,slot,line,'b',"Sword parries","%d.%d%%",k/10,k%10); }
		if (slot==AT_INT && ghost) si_row(nr,slot,line,'p',"Ghost Companion","+%d.%d%% strength",v/10,v%10);
		if (slot==AT_WILL && ghost) si_row(nr,slot,line,'p',"Ghost Companion","+%d hitpoints",GC_HP_PER_WIL*v);
		si_row(nr,slot,line,'p',"Spell Capacity","%d of %d",ch[cn].attrib[slot][0],val[META_COMPAT]);
		strcpy(buf,"");
		for (n=0; n<SKILLS; n++) {
			if (!ch[cn].skill[n][0] || !skilltab[n].name[0] || ch[cn].skill[n][2]<=1) continue;
			for (k=0; k<3 && skilltab[n].attrib[k]!=slot; k++) ;
			if (k<3 && strlen(buf)<sizeof(buf)-60) { strcat(buf,buf[0] ? ", " : "Raises: "); strcat(buf,skilltab[n].name); }
		}
		tip_sep();
		if (buf[0]) si_text(nr,slot,line,TIP_DIM,buf);
		base=ch[cn].attrib[slot][0]+ch[cn].attrib[slot][1];
		sprintf(buf,"Base %d, gear and spells %+d",base,v-base);
		si_text(nr,slot,line,TIP_DIM,buf);
		return;
	}
	if (slot<8) {
		static char *pn[3]={"Hitpoints","Endurance","Mana"};
		unsigned short *p=slot==5 ? ch[cn].hp : slot==6 ? ch[cn].end : ch[cn].mana;
		int reg=val[slot==5 ? META_HPREG : slot==6 ? META_ENDREG : META_MANAREG];
		tip_line(nr,3,slot,line,TIP_WHITE,"%s  %d",pn[slot-5],p[5]);
		tip_sep(); si_text(nr,slot,line,1,pdesc[slot-5]);
		si_head(nr,slot,line);
		si_row(nr,slot,line,'g',"Back while standing","%d.%02d/s",HUND(reg));
		tip_sep();
		sprintf(buf,"Base %d, gear and spells %+d",p[0]+p[1],p[5]-p[0]-p[1]);
		si_text(nr,slot,line,TIP_DIM,buf);
		return;
	}
	k=slot-8;
	if (k>=SKILLS || !skilltab[k].name[0]) return;
	v=ch[cn].skill[k][5];
	tip_line(nr,3,slot,line,TIP_WHITE,"%s  %d",skilltab[k].name,v);
	tip_sep(); si_text(nr,slot,line,1,skilltab[k].desc);
	if (ch[cn].skill[k][0]) switch(k) {
		case SK_CONCEN:	si_head(nr,slot,line); n=min(100,v*100/300); si_row(nr,slot,line,'p',"Mana cost","-%d%%",n); break;
		case SK_REGEN:	case SK_REST: case SK_MEDIT:
				n=(v*moon/30)*TICKS/10;		// do_regenerate(): a tick, thousandths
				si_head(nr,slot,line); si_row(nr,slot,line,'g',"From this skill","+%d.%02d/s",HUND(n));
				n=val[k==SK_REGEN ? META_HPREG : k==SK_REST ? META_ENDREG : META_MANAREG];
				si_row(nr,slot,line,'g',"All together","%d.%02d/s",HUND(n));
				si_text(nr,slot,line,TIP_DIM,"while standing still"); break;
		case SK_IMMUN:	si_head(nr,slot,line); si_row(nr,slot,line,'b',"Harmful spells","-%d power",v/2); break;
		case SK_RESIST:	si_head(nr,slot,line); si_row(nr,slot,line,'b',"To resist a spell","%d",v); si_text(nr,slot,line,TIP_DIM,"against the caster's skill"); break;
		case SK_ARMORM:	si_head(nr,slot,line); si_row(nr,slot,line,'b',"Damage through armor","-%d.%d%%",armor_mastery(cn)/10,armor_mastery(cn)%10); break;
		case SK_SHIELD:	si_head(nr,slot,line); si_row(nr,slot,line,'b',"A block stops","%d%% of a blow",block_amount(cn)); if (shield_of(cn)) si_row(nr,slot,line,'b',"Block Chance","%d%%",block_chance(cn)); else si_text(nr,slot,line,TIP_DIM,"with a shield in the left hand"); break;
		case SK_SURROUND: si_head(nr,slot,line); si_row(nr,slot,line,'o',"Around you","75%% of your hit"); si_text(nr,slot,line,TIP_DIM,"when this skill + 1-20 beats their weapon skill"); break;
		case SK_BLESS:	si_head(nr,slot,line); si_row(nr,slot,line,'p',"On yourself","+%d attributes",val[META_BLESS]); si_cost(nr,cn,slot,line,35); break;
		case SK_ENHANCE: si_head(nr,slot,line); si_row(nr,slot,line,'p',"On yourself","+%d Weapon Value",val[META_ENHANCE]); si_cost(nr,cn,slot,line,15); break;
		case SK_PROTECT: si_head(nr,slot,line); si_row(nr,slot,line,'p',"On yourself","+%d Armor Value",val[META_PROTECT]); si_cost(nr,cn,slot,line,15); break;
		case SK_MSHIELD: si_head(nr,slot,line); si_row(nr,slot,line,'p',"Shield","+%d Armor Value",val[META_MSHIELD]);
				si_row(nr,slot,line,'p',"Lasts","%d seconds",val[META_MSHIELDTIME]/100); si_cost(nr,cn,slot,line,25); break;
		case SK_HEAL:	si_head(nr,slot,line); si_row(nr,slot,line,'p',"Heals","%d hitpoints",val[META_HEAL]); si_cost(nr,cn,slot,line,25); break;
		case SK_CURSE:	si_head(nr,slot,line); si_row(nr,slot,line,'p',"On an enemy","%d attributes",val[META_CURSE]); si_cost(nr,cn,slot,line,35); si_text(nr,slot,line,TIP_DIM,"before its Immunity"); break;
		case SK_STUN:	si_head(nr,slot,line); si_row(nr,slot,line,'p',"Holds","%d.%d seconds",val[META_STUNTIME]/100,val[META_STUNTIME]%100/10); si_cost(nr,cn,slot,line,20); si_text(nr,slot,line,TIP_DIM,"before its Immunity"); break;
		case SK_BLAST:	si_head(nr,slot,line); si_row(nr,slot,line,'p',"Damage","%d",val[META_BLAST]); si_row(nr,slot,line,'p',"Costs","%d mana",val[META_BLASTCOST]);
				si_text(nr,slot,line,TIP_DIM,"before its Immunity and armor"); break;
		case SK_GHOST:	si_head(nr,slot,line); si_row(nr,slot,line,'p',"Strength","%d",val[META_GHOST]); si_cost(nr,cn,slot,line,45); break;
		case SK_LIGHT:	si_head(nr,slot,line); si_cost(nr,cn,slot,line,5); break;
		case SK_RECALL:	si_head(nr,slot,line); si_cost(nr,cn,slot,line,15); break;
		case SK_IDENT: case SK_DISPEL: si_head(nr,slot,line); si_cost(nr,cn,slot,line,25); break;
		case SK_BARTER:	si_head(nr,slot,line); n=max(100,400-v*2); si_row(nr,slot,line,'w',"You pay","%d.%02d x the value",HUND(n));
				n=min(100,25+v/2); si_row(nr,slot,line,'w',"You get","%d.%02d x the value",HUND(n)); break;
		default:	if (skilltab[k].sortkey=='C' && k==val[META_WEAPONSKILL]) {
					si_head(nr,slot,line); si_row(nr,slot,line,'o',"Hit Score","%d",val[META_HIT]); si_row(nr,slot,line,'b',"Parry Score","%d",val[META_PARRY]);
				}
				break;
	}
	tip_sep();
	if (ch[cn].skill[k][2]>1 || !(ch[cn].flags&CF_PLAYER)) {
		int at=(ch[cn].attrib[skilltab[k].attrib[0]][5]+ch[cn].attrib[skilltab[k].attrib[1]][5]+ch[cn].attrib[skilltab[k].attrib[2]][5])/5;
		strcpy(buf,"Raised by: ");
		for (n=0; n<3; n++) {
			if (n && (skilltab[k].attrib[n]==skilltab[k].attrib[n-1] || skilltab[k].attrib[n]==skilltab[k].attrib[0])) continue;
			if (n) strcat(buf,", ");
			strcat(buf,at_name[skilltab[k].attrib[n]]);
		}
		si_text(nr,slot,line,TIP_DIM,buf);
		base=ch[cn].skill[k][0]+ch[cn].skill[k][1];
		sprintf(buf,"Base %d, attributes %+d, gear and spells %+d",base,at,v-base-at);
		si_text(nr,slot,line,TIP_DIM,buf);
	}
}

void plr_cmd_iteminfo(int nr)
{
	int cn,co,where,slot,in=0,line=0,n,act,ok,first,flag;
	unsigned char end[64];
	char b2[40];

	cn=player[nr].usnr;
	where=player[nr].inbuf[1];
	slot=*(unsigned short*)(player[nr].inbuf+2);
	co=*(unsigned int*)(player[nr].inbuf+4);
	if (cn<1 || cn>=MAXCHARS) return;

	if (where==0 && slot<INVSLOTS) in=INV(cn,slot);
	else if (where==1 && slot<20) in=ch[cn].worn[slot];
	else if (where==2 && (co&0x8000) && (co&0x7fff)==cn && slot<62) in=ch[cn].depot[slot];	// your own depot window
	else if (where==2 && (co&0x4000) && !(co&0x8000) && (co&0x3fff)==cn && slot<62) in=trash_item(cn,slot);	// the trash window
	else if (where==2 && co>0 && co<MAXCHARS && (ch[co].flags&(CF_MERCHANT|CF_BODY))) {
		if ((ch[co].flags&CF_BODY) && abs(ch[cn].x-ch[co].x)+abs(ch[cn].y-ch[co].y)>1) in=0;
		else if (!(ch[co].flags&CF_BODY) && !do_char_can_see(cn,co) && !(godshop_cat(co) && (ch[cn].flags&CF_GOD))) in=0;	// #godshop: from afar
		else if (ch[co].flags&CF_BODY) { if (slot<INVSLOTS) in=INV(co,slot); else if (slot<INVSLOTS+20) in=ch[co].worn[slot-INVSLOTS]; else if (slot==GRAVE_HELD) in=ch[co].citem; }
		else if (slot<40) { merch_fill(cn,co); in=INV(co,slot); }
	}
	if (in&0x80000000) in=0;
	if (where==3 && slot<8+SKILLS) stat_info(nr,cn,slot,&line);
	if (where==0 && slot<40 && IS_BUILDING(cn)) { tip_build(nr,cn,slot,&line); in=0; }	// build pieces, not items

	if (in>0 && in<MAXITEM && it[in].used!=USE_EMPTY) {
		act=it[in].active ? 1 : 0;
		tip_div=0;
		tip_line(nr,where,slot,&line,tier_font(in),"%s",tier_name(in));
		if (stack_count(in)>1) tip_line(nr,where,slot,&line,1,"A stack of %d (Ctrl+click: take one)",stack_count(in));
		else if (STACKS(stack_kind(in))) tip_line(nr,where,slot,&line,1,"Stacks up to %d",STACK_MAX);
		if (IT_TIER(in)) { char t1[80],t2[80]; tier_tip_lines(in,t1,t2); tip_line(nr,where,slot,&line,1,"%s",t1); }
		tip_sep(); tip_desc(nr,where,slot,&line,in);
		tip_sep();

		if ((it[in].flags&IF_NEEDIDENT) && !(it[in].flags&IF_IDENTIFIED)) {
			tip_line(nr,where,slot,&line,0,"Unidentified. Cast Identify on it");
			tip_line(nr,where,slot,&line,0,"to learn its powers.");
		} else {
			tip_table(nr,where,slot,&line,cn,in,act);
			if ((it[in].flags&(IF_WP_TWOHAND|IF_WP_AXE))==(IF_WP_TWOHAND|IF_WP_AXE)) { int c=wp2h_chance(player[nr].usnr,1); tip_line(nr,where,slot,&line,3,"Critical hits: %d.%d%% of your",c/10,c%10); tip_line(nr,where,slot,&line,3,"hits do 2.5 times the damage"); }
			else if (it[in].flags&IF_WP_TWOHAND) { int c=wp2h_chance(player[nr].usnr,0); tip_line(nr,where,slot,&line,3,"Parries %d.%d%% of blows",c/10,c%10); tip_line(nr,where,slot,&line,3,"(more with Agility)"); }
			if ((it[in].flags&IF_WP_STAFF) && (it[in].placement&(PL_WEAPON|PL_TWOHAND))) { tip_line(nr,where,slot,&line,3,"Harakim: Ghost Companion +%d%%",GC_STAFF_HARAKIM-100); tip_line(nr,where,slot,&line,3,"(Arch-Harakim +%d%%)",GC_STAFF_ARCH-100); }
			if (it[in].gethit_dam[act]) tip_line(nr,where,slot,&line,2," 1-%d Damage to attackers",it[in].gethit_dam[act]);	// do_hurt: RANDOM(d)+1
			{	// MyV2 (Nov 27): speed bonuses, in speed-table steps
				static char *sn[4]={"Speed","Move Speed","Attack Speed","Cast Speed"}; int k,v;
				for (k=0; k<4; k++) if ((v=IT_SPD(in,k))) tip_line(nr,where,slot,&line,v>0 ? 2 : 0," %s %+d",sn[k],v);
			}
			tip_sep();
			tip_sep();
			{	// Fire / Ice set bonus: how many the player wears, and the bonuses (green when they apply)
				int t=it[in].temp,set=0,w;
				if ((t>=623 && t<=628)) set=SET_FIRE;
				else if ((t>=1272 && t<=1276) || t==1407) set=SET_ICE;
				if (set) {
					w=set_pieces(player[nr].usnr,set);
					tip_sep();
					tip_line(nr,where,slot,&line,1,"%s set: %d of 6 worn",set==SET_FIRE ? "Fire" : "Ice",w);
					if (set==SET_FIRE) {
						tip_line(nr,where,slot,&line,w>=4 ? 2 : 1,"4: Weapon Specialization +%d%%",SET_SPECIALTY/10);
						tip_line(nr,where,slot,&line,w>=6 ? 2 : 1,"6: Burning Hits (%d%% Damage)",SET_BURN_PCT);
					} else {
						tip_line(nr,where,slot,&line,w>=4 ? 2 : 1,"4: All Spells +%d",SET_SPELLS);
						tip_line(nr,where,slot,&line,w>=6 ? 2 : 1,"6: Frost Armor (%d%% Chill)",SET_FROST_CHANCE);
					}
				}
			}
			{	// what came from the altar of a trial
				char bl[3][60]; int k,cnt=bonus_tip(in,bl);
				if (cnt) tip_sep();
				for (k=0; k<cnt; k++) tip_line(nr,where,slot,&line,k || it[in].driver==80 ? 2 : 1,"%s",bl[k]);
			}
			if (IT_TIER(in) && IT_TEFFECT(in)) {	// the Epic effect: its name in purple, then what it does
				char el[4][60]; int k,cnt=tier_tip_effect(in,el);
				if (cnt) tip_sep();
				for (k=0; k<cnt; k++) tip_line(nr,where,slot,&line,k ? 2 : 13,"%s",el[k]);
			}
			tip_sep();
		}

		// requirements, red when not met (base values, like wearing it checks)
		tip_sep();
		first=1;
		if (it[in].min_rank>0) {
			if (first) { tip_line(nr,where,slot,&line,1,"Needs:"); first=0; }
			ok=points2rank(ch[cn].points_tot)>=it[in].min_rank;
			tip_line(nr,where,slot,&line,ok ? 1 : 0," %-14s %s%s","Rank",rank_name[(int)it[in].min_rank],ok ? "" : " (too low)");
		}
		if (it[in].driver==40) tip_line(nr,where,slot,&line,(ch[cn].kindred&KIN_SEYAN_DU) ? 1 : 0," Seyan'Du only");
		if (it[in].driver==39) tip_line(nr,where,slot,&line,(ch[cn].kindred&KIN_PURPLE) ? 1 : 0," Followers of the Purple One only");
		if (it[in].driver==18) tip_line(nr,where,slot,&line,(ch[cn].kindred&KIN_PURPLE) ? 0 : 1," Not for followers of the Purple One");

		// condition and value
		tip_sep();
		if (it[in].max_age[act] || it[in].max_damage) {
			static char *cond[5]={"Condition: perfect","Condition: signs of age","Condition: fairly old","Condition: old","Condition: very old and battered"};
			n=it[in].damage_state; if (n<0) n=0; if (n>4) n=4;
			tip_line(nr,where,slot,&line,n>=3 ? 0 : 1,"%s",cond[n]);
		}

		// value: the price here depends on Bartering
		if (where==2 && co>0 && co<MAXCHARS && (ch[co].flags&CF_MERCHANT)) {
			tip_line(nr,where,slot,&line,3,"Price: %s",tip_money(merch_sell_price(cn,co,in),b2));
			if (merch_remorse(cn,in)) tip_line(nr,where,slot,&line,2,"You sold it: buy it back for that");
		} else {
			if (it[in].value>0) tip_line(nr,where,slot,&line,3,"Base value: %s",tip_money(it[in].value,b2));
			if (co>0 && co<MAXCHARS && (ch[co].flags&CF_MERCHANT) && do_char_can_see(cn,co)) {
				flag=merch_buys(co,in);
				if (flag) tip_line(nr,where,slot,&line,3,"%s pays: %s",ch[co].name,tip_money(merch_buy_price(cn,co,in),b2));
				else tip_line(nr,where,slot,&line,3,"%s doesn't buy these.",ch[co].name);
			}
		}
	}

	memset(end,0,64);
	end[0]=SV_ITEMINFO; end[1]=where; end[2]=slot; end[3]=255; end[4]=line;
	xsend(nr,end,64);
}

void plr_cmd_shop(int nr)
{
        int cn,co,n;

        co=*(unsigned short*)(player[nr].inbuf+1);

        n=*(unsigned short*)(player[nr].inbuf+3);

        cn=player[nr].usnr;

        if (co&0x8000) { trash_return(cn); do_depot_char(cn,co&0x7fff,n); }
        else if (co&0x4000) do_trash_char(cn,n);		// MyV2: the trash window (svr_do.c)
        else { trash_return(cn); do_shop_char(cn,co,n); }
}

void plr_cmd_look_item(int nr)
{
        int cn,in,x,y;

        x=*(unsigned short*)(player[nr].inbuf+1);
        y=*(unsigned short*)(player[nr].inbuf+3);

        if (x<0 || x>=MAPX || y<0 || y>=MAPY) return;

        in=map[x+y*MAPX].it;

        cn=player[nr].usnr;

        do_look_item(cn,in);
}

void plr_cmd_stat(int nr)
{
        int n,v,cn;

        cn=player[nr].usnr;

        n=*(unsigned short*)(player[nr].inbuf+1);
        v=*(unsigned short*)(player[nr].inbuf+3);

        if (n<0 || n>=8+MAXSKILL) return;	// MyV2: was 107, past the skill table
        if (v<0 || v>99) return;        // sanity checks

        if (n<5) while (v--) do_raise_attrib(cn,n);
        else if (n==5) while (v--) do_raise_hp(cn);
        else if (n==6) while (v--) do_raise_end(cn);
        else if (n==7) while (v--) do_raise_mana(cn);
        else while (v--) do_raise_skill(cn,n-8);

        do_update_char(cn);
}

void plr_cmd_skill(int nr)
{
        int n,cn,co;

        cn=player[nr].usnr;

        n=*(unsigned int*)(player[nr].inbuf+1);
        co=*(unsigned int*)(player[nr].inbuf+5);

        if (n<0 || n>=MAXSKILL) return;        // sanity checks (MyV2: was 99)
        if (co<0 || co>=MAXCHARS) return;
        if (!ch[cn].skill[n][0]) return;

        ch[cn].skill_nr=n;
        ch[cn].skill_target1=co;
}

void plr_cmd_input1(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n]=player[nr].inbuf[n+1];
}

void plr_cmd_input2(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n+15]=player[nr].inbuf[n+1];
}

void plr_cmd_input3(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n+30]=player[nr].inbuf[n+1];
}

void plr_cmd_input4(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n+45]=player[nr].inbuf[n+1];
}

void plr_cmd_input5(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n+60]=player[nr].inbuf[n+1];
}

void plr_cmd_input6(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n+75]=player[nr].inbuf[n+1];
}

void plr_cmd_input7(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n+90]=player[nr].inbuf[n+1];
}

void plr_cmd_input8(int nr)
{
        int n;

        for (n=0; n<15; n++)
                player[nr].input[n+105]=player[nr].inbuf[n+1];

        player[nr].input[105+14]=0;

        do_say(player[nr].usnr,player[nr].input);
}

void plr_cmd_setuser(int nr)
{
        int n,cn,pos,flag,named=0;
        char *reason = NULL;
		char *race_name;

        cn=player[nr].usnr;

        pos=player[nr].inbuf[2];
        if (pos<0 || pos>65) return;

        switch(player[nr].inbuf[1]) {
                case    0:
                        for (n=0; n<13; n++)
                                ch[cn].text[0][n+pos]=player[nr].inbuf[n+3];
                        ch[cn].text[0][78]=0;	// MyV2: the client sends at most 78 letters: always a proper end
                        break;
                case    1:
                        for (n=0; n<13; n++)
                                ch[cn].text[1][n+pos]=player[nr].inbuf[n+3];
                        ch[cn].text[1][78]=0;	// MyV2: the client sends at most 78 letters: always a proper end
                        break;
                case    2:
                        for (n=0; n<13; n++)
                                ch[cn].text[2][n+pos]=player[nr].inbuf[n+3];
                        ch[cn].text[2][78]=0;	// MyV2: the client sends at most 78 letters: always a proper end
                        if (pos!=65) break;
                        if (strlen(ch[cn].text[0])>3 &&
                            strlen(ch[cn].text[0])<38 &&
                                (ch[cn].flags&CF_NEWUSER)) {

                                flag=0;

                                for (n=0; ch[cn].text[0][n]; n++) {
                                        if (!isalpha(ch[cn].text[0][n])) { flag=1; break; }
                                        ch[cn].text[0][n]=tolower(ch[cn].text[0][n]);
                                }
                                if (flag==1) {
                                        reason = "contains non-letters. Please choose a more normal-looking name.";
                                }

                                // check for bad names here when the string is all lowercase
                                if (god_is_badname(ch[cn].text[0])) flag=3;

                                ch[cn].text[0][0]=toupper(ch[cn].text[0][0]);

                                /* CS, 991030: Reserve "Self" for self-reference. */
                                if (!strcmp(ch[cn].text[0],"Self")) flag = 2;
                                for (n=1; !flag && n<MAXCHARS; n++)
                                        if (ch[n].used!=USE_EMPTY && strcmp(ch[cn].text[0],ch[n].name)==0) { flag=2; break; }
                                /* CS, 000301: Check for names of mobs in templates */
                                for (n=1; !flag && n<MAXTCHARS; n++)
                                        if (!strcmp(ch[cn].text[0],ch_temp[n].name)) { flag=2; break; }
                                if (flag==2) {
                                        reason = "is already in use. Please try to choose another name.";
                                }
                                if (flag==3) {
                                        reason = "is deemed inapropriate. Please try to choose another name.";
                                }

                                if (flag) {
                                        do_char_log(cn,0,"The name \"%s\" you have chosen for your character %s\n",
                                                    ch[cn].text[0], reason);
                                } else {
                                        strcpy(ch[cn].name,ch[cn].text[0]);
                                        strcpy(ch[cn].reference,ch[cn].text[0]);
                                        ch[cn].flags&=~CF_NEWUSER;
                                        named=1;
                                }
                            }
                          // MyV2: no description typed: a character that has one keeps it; a new name gets the plain one, without a complaint
                          if (!ch[cn].text[1][0] && !named && ch[cn].description[0]) {
                                  do_char_log(cn,1,"Account data received.\n");
                                  plog(nr,"Account data received");
                                  do_update_char(cn);
                                  break;
                          }
                          strcpy(ch[cn].description,ch[cn].text[1]);
                          if (strlen(ch[cn].description)>77) strcat(ch[cn].description,ch[cn].text[2]);
                          reason = NULL;
                          if (strlen(ch[cn].description)<10) {
                                  reason = "is too short";
                          } else if (strstr(ch[cn].description,ch[cn].name)==NULL) {
                                  reason = "does not contain your name";
                          } else if (strchr(ch[cn].description,'\"')) {
                                  reason = "contains a double quote";
                          } else if (ch[cn].flags&CF_NODESC) {
                                  reason = "was blocked because you have been known to enter inappropriate descriptions";
                          }
                          if (reason != NULL) {
				if (ch[cn].kindred&KIN_TEMPLAR) race_name = "a Templar";
				else if (ch[cn].kindred&KIN_HARAKIM) race_name = "a Harakim";
				else if (ch[cn].kindred&KIN_MERCENARY) race_name = "a Mercenary";
				else if (ch[cn].kindred&KIN_SEYAN_DU) race_name = "a Seyan'Du";
				else if (ch[cn].kindred&KIN_ARCHHARAKIM) race_name = "an Arch Harakim";
				else if (ch[cn].kindred&KIN_ARCHTEMPLAR) race_name = "an Arch Templar";
				else if (ch[cn].kindred&KIN_WARRIOR) race_name = "a Warrior";
				else if (ch[cn].kindred&KIN_SORCERER) race_name = "a Sorcerer";
				else race_name = "a strange figure";
                                if (ch[cn].text[1][0]) do_char_log(cn,0,"The description you entered for your character %s, so it has been rejected.\n", reason);
				sprintf(ch[cn].description,"%s is %s. %s looks somewhat nondescript.", ch[cn].name, race_name, HE_SHE_CAPITAL(cn));
                          }

                          do_char_log(cn,1,"Account data received.\n");
                          plog(nr,"Account data received");
			  do_update_char(cn);
                        break;
                default:
                        plog(nr,"Unknown setuser subtype %d",player[nr].inbuf[1]);
                        break;
        }
}

void plr_idle(int nr)
{
	if (globs->ticker-player[nr].lasttick>TICKS*60) {
                plog(nr,"Idle too long (protocol level)");
                plr_logout(player[nr].usnr,nr,LO_IDLE);
        }
        if (player[nr].state==ST_EXIT) return;

        if (globs->ticker-player[nr].lasttick2>TICKS*60*15) {
                plog(nr,"Idle too long (player level)");
                plr_logout(player[nr].usnr,nr,LO_IDLE);
        }
}

void plr_cmd_exit(int nr)
{
        plog(nr,"Pressed F12");
        plr_logout(player[nr].usnr,nr,LO_EXIT);
}

void plr_cmd_ctick(int nr)
{
        player[nr].rtick=*(unsigned int*)(player[nr].inbuf+1);
	player[nr].lasttick=globs->ticker;
}

static unsigned int clcmd[256];

void cl_list(void)
{
	int n,m=0,tot=0;

	for (n=0; n<256; n++) {
		tot+=clcmd[n];
		if (clcmd[n]>m) m=clcmd[n];
	}

	for (n=0; n<256; n++) {		
		if (clcmd[n]>m/16)
			xlog("cl type %2d: %5d (%.2f%%)",n,clcmd[n],100.0/tot*clcmd[n]);
	}
}

// dispatch command.
void plr_cmd(int nr)
{
        int cn;

	clcmd[player[nr].inbuf[0]]++;

        switch(player[nr].inbuf[0]) {
            case CL_NEWLOGIN:       	if (player[nr].state==ST_CONNECT) plr_challenge_newlogin(nr); break;
            case CL_CHALLENGE:      	plr_challenge(nr); break;
	    case CL_LOGIN:          	if (player[nr].state==ST_CONNECT) plr_challenge_login(nr); break;	// only once: the character can't change after its password was checked
	    case CL_CMD_UNIQUE:		plr_unique(nr); return;
	    case CL_PASSWD:		memset(player[nr].inbuf,0,16); return;
	    case CL_AUTH:		auth_packet(nr); return;
        }
        if (player[nr].state!=ST_NORMAL) return;

        if (player[nr].inbuf[0]!=CL_CMD_AUTOLOOK &&
            player[nr].inbuf[0]!=CL_PERF_REPORT &&
            player[nr].inbuf[0]!=CL_CMD_CTICK)
                player[nr].lasttick2=globs->ticker;

        switch(player[nr].inbuf[0]) {
                case CL_PERF_REPORT:    plr_perf_report(nr); return;
                case CL_CMD_LOOK:       plr_cmd_look(nr,0); return;
                case CL_CMD_AUTOLOOK:   plr_cmd_look(nr,1); return;
                case CL_CMD_SETUSER:    plr_cmd_setuser(nr); return;
                case CL_CMD_STAT:       plr_cmd_stat(nr); return;
                case CL_CMD_INPUT1:     plr_cmd_input1(nr); return;
                case CL_CMD_INPUT2:     plr_cmd_input2(nr); return;
                case CL_CMD_INPUT3:     plr_cmd_input3(nr); return;
                case CL_CMD_INPUT4:     plr_cmd_input4(nr); return;
                case CL_CMD_INPUT5:     plr_cmd_input5(nr); return;
                case CL_CMD_INPUT6:     plr_cmd_input6(nr); return;
                case CL_CMD_INPUT7:     plr_cmd_input7(nr); return;
                case CL_CMD_INPUT8:     plr_cmd_input8(nr); return;
                case CL_CMD_CTICK:      plr_cmd_ctick(nr); return;
        }

        cn=player[nr].usnr;
        if (ch[cn].stunned) {
                do_char_log(cn,2,"You have been stunned. You cannot move.\n");
        }

        switch(player[nr].inbuf[0]) {
                case CL_CMD_LOOK_ITEM:  plr_cmd_look_item(nr); return;
                case CL_CMD_GIVE:       plr_cmd_give(nr); return;
                case CL_CMD_TURN:       plr_cmd_turn(nr); return;
                case CL_CMD_DROP:       plr_cmd_drop(nr); return;
                case CL_CMD_PICKUP:     plr_cmd_pickup(nr); return;
                case CL_CMD_ATTACK:     plr_cmd_attack(nr); return;
                case CL_CMD_MODE:       plr_cmd_mode(nr); return;
                case CL_CMD_MOVE:       plr_cmd_move(nr); return;
                case CL_CMD_RESET:      plr_cmd_reset(nr); return;
                case CL_CMD_SKILL:      plr_cmd_skill(nr); return;
                case CL_CMD_INV_LOOK:   plr_cmd_inv_look(nr); return;
                case CL_CMD_USE:        plr_cmd_use(nr); return;
                case CL_CMD_INV:        plr_cmd_inv(nr); return;
                case CL_CMD_EXIT:       plr_cmd_exit(nr); return;
                case CL_CMD_HELP:       plr_cmd_help(nr); return;	// MyV2: the Help window (help.c)
        }

        if (ch[cn].stunned) return;

        switch(player[nr].inbuf[0]) {

                case CL_CMD_SHOP:       plr_cmd_shop(nr); break;
                case CL_CMD_ITEMINFO:   plr_cmd_iteminfo(nr); break;
                case CL_CMD_WAYPOINT:   plr_cmd_waypoint(nr); break;
                default:                plog(nr,"Unknown CL: %d",player[nr].inbuf[0]); break;
        }
}

void char_add_net(int cn,unsigned int net)
{
    int n,m;

    for (n=80; n<89; n++)
        if ((ch[cn].data[n]&0x00ffffff)==(net&0x00ffffff)) break;	

    for (m=n; m>80; m--)
	ch[cn].data[m]=ch[cn].data[m-1];

    ch[cn].data[80]=net;
}

void plr_newlogin(int nr)
{
        int cn,temp,tmp;
        unsigned char buf[16];

        if (player[nr].version<MINVERSION) {
                plog(nr,"Client too old (%X). Logout demanded",player[nr].version);
                plr_logout(0,nr,LO_VERSION);
                return;
        }
        if (god_is_banned(player[nr].addr)) {
                plog(nr,"Banned, sent away");
                plr_logout(0,nr,LO_KICKED);
                return;
        }
        if (!auth_login(nr,1)) return;	// a password if the player wants one (auth.c)
	if ((tmp=cap(0,nr))) {
		plog(nr,"Reached player cap, returned queue place %d, prio=%d",tmp,player[nr].prio);
		
		buf[0]=SV_CAP;
		*(unsigned int*)(buf+1)=tmp;
		*(unsigned int*)(buf+5)=player[nr].prio;
		csend(nr,buf,16);

		player[nr].state=ST_NEWCAP;
		player[nr].lasttick=globs->ticker;
		player[nr].lasttick2=globs->ticker;
		return;
	}
        temp=player[nr].race;
        if (temp!=2 && temp!=3 && temp!=4 && temp!=76 && temp!=77 && temp!=78) temp=2;

        cn=god_create_char(temp,1);
        ch[cn].player=nr;

        ch[cn].temple_x=ch[cn].tavern_x=HOME_MERCENARY_X;
        ch[cn].temple_y=ch[cn].tavern_y=HOME_MERCENARY_Y;

        ch[cn].points=0;
        ch[cn].points_tot=0;
        ch[cn].luck=205;

        globs->players_created++;

        if (!god_drop_char_fuzzy_large(cn,ch[cn].temple_x,ch[cn].temple_y,ch[cn].temple_x,ch[cn].temple_y))
                if (!god_drop_char_fuzzy_large(cn,ch[cn].temple_x+3,ch[cn].temple_y,ch[cn].temple_x,ch[cn].temple_y))
                        if (!god_drop_char_fuzzy_large(cn,ch[cn].temple_x,ch[cn].temple_y+3,ch[cn].temple_x,ch[cn].temple_y)) {
                                plog(nr,"plr_newlogin(): could not drop new character");
                                plr_logout(cn,nr,LO_NOROOM);
                                ch[cn].used=0;
                                return;
                        }

        ch[cn].creation_date=time(NULL);
        ch[cn].login_date=time(NULL);
        ch[cn].flags|=CF_NEWUSER|CF_PLAYER;
        ch[cn].addr=player[nr].addr;
	char_add_net(cn,ch[cn].addr);
        ch[cn].mode=1;
        do_update_char(cn);

        player[nr].usnr=cn;
        auth_new_player(nr,cn);

        buf[0]=SV_NEWPLAYER;
        *(unsigned int*)(buf+1)=cn;
        *(unsigned int*)(buf+5)=0;	// was the key: SV_KEY now
        *(unsigned int*)(buf+9)=0;
        *(unsigned char*)(buf+13)=VERSION&255;
        *(unsigned char*)(buf+14)=(VERSION>>8)&255;
        *(unsigned char*)(buf+15)=VERSION>>16;
        csend(nr,buf,16);

        player[nr].state=ST_NORMAL;
        player[nr].lasttick=globs->ticker;
        player[nr].ltick=0;
        player[nr].ticker_started=1;

        buf[0]=SV_TICK;
        *(unsigned char*)(buf+1)=(unsigned char)ctick;
        xsend(nr,buf,2);

        plog(nr,"Created new character");

        do_char_log(cn,1,intro_msg1);
        do_char_log(cn,1," \n");
        do_char_log(cn,1,intro_msg2);
        do_char_log(cn,1," \n");
        do_char_log(cn,1,intro_msg3);
        do_char_log(cn,1," \n");
        do_char_log(cn,1,intro_msg4);
        do_char_log(cn,1," \n");

        // do_staff_log(2,"New player %s entered the game!\n",ch[cn].name);
        do_announce(cn, 0, "A new player has entered the game.\n", ch[cn].name);	
}


/* put a logging-in character down on or near x,y (that spot, then 3 tiles east, then 3 south, as before); never on bare
 * map (floor 1008, the empty void outside every area) */
static int login_drop(int cn,int x,int y)
{
        if (!SANEXY(x,y) || map[x+y*MAPX].sprite==1008) return 0;
        if (god_drop_char_fuzzy_large(cn,x,y,x,y)) return 1;
        if (god_drop_char_fuzzy_large(cn,x+3,y,x,y)) return 1;
        if (god_drop_char_fuzzy_large(cn,x,y+3,x,y)) return 1;
        return 0;
}

void plr_login(int nr)
{
        int cn,tmp,in,n;
        unsigned char buf[16];

        if (player[nr].version<MINVERSION) {
                plog(nr,"Client too old (%X). Logout demanded",player[nr].version);
                plr_logout(0,nr,LO_VERSION);
                return;
        }

        cn=player[nr].usnr;

        if (cn<=0 || cn>=MAXCHARS) {
                plog(nr,"Login as %d denied (illegal cn)",cn);
                plr_logout(0,nr,LO_PARAMS);
                return;
        }

        if (!auth_login(nr,0)) return;	// key and password (auth.c)

	if (ch[cn].used==USE_EMPTY) {
                plog(nr,"Login as %s denied (deleted)",ch[cn].name);
                plr_logout(0,nr,LO_PASSWORD);
		return;
        }

	if (ch[cn].used!=USE_NONACTIVE && !(ch[cn].flags&CF_CCP)) {
                plog(nr,"Login as %s who is already active",ch[cn].name);
                plr_logout(cn,ch[cn].player,LO_IDLE);
        }

        if (ch[cn].flags&CF_KICKED) {
                plog(nr,"Login as %s denied (kicked)",ch[cn].name);
                plr_logout(0,nr,LO_KICKED);
                return;
        }

	if (!(ch[cn].flags&(CF_GOLDEN|CF_GOD)) && god_is_banned(player[nr].addr)) {
                chlog(cn,"Banned, sent away");
                plr_logout(0,nr,LO_KICKED);
                return;
        }

        if ((tmp=cap(cn,nr))) {
		chlog(cn,"Reached player cap, returned queue place %d, prio=%d",tmp,player[nr].prio);
		
		buf[0]=SV_CAP;
		*(unsigned int*)(buf+1)=tmp;
		*(unsigned int*)(buf+5)=player[nr].prio;
		csend(nr,buf,16);

		player[nr].state=ST_CAP;
		player[nr].lasttick=globs->ticker;
		player[nr].lasttick2=globs->ticker;
		return;
	}

        ch[cn].player=nr;

        if (!(ch[cn].flags&CF_CCP) && (ch[cn].flags&CF_GOD)) ch[cn].flags|=CF_INVISIBLE;

        player[nr].state=ST_NORMAL;
        player[nr].lasttick=globs->ticker;
        player[nr].ltick=0;
        player[nr].ticker_started=1;

        buf[0]=SV_LOGIN_OK;
        *(unsigned int*)(buf+1)=VERSION;
        csend(nr,buf,16);

        buf[0]=SV_TICK;
        *(unsigned char*)(buf+1)=(unsigned char)ctick;
        xsend(nr,buf,2);

	ch[cn].used=USE_ACTIVE;
        ch[cn].login_date=time(NULL);
        ch[cn].addr=player[nr].addr;
	char_add_net(cn,ch[cn].addr);
        ch[cn].current_online_time=0;
        sess_points[cn]=ch[cn].points_tot;	// for #exp

        player[nr].cpl.mode = -1; // "impossible" client default will force change

        if (!(ch[cn].flags&CF_CCP)) {
                /* Cody (Nov 19): if the place he logged out in is gone (built over, blocked, or bare map since an area
                 * moved), he wakes up at his temple instead of not getting in at all */
                if (!login_drop(cn,ch[cn].tavern_x,ch[cn].tavern_y)) {
                        if ((ch[cn].temple_x!=ch[cn].tavern_x || ch[cn].temple_y!=ch[cn].tavern_y) && login_drop(cn,ch[cn].temple_x,ch[cn].temple_y)) {
                                chlog(cn,"Login: %d,%d is gone, put at the temple %d,%d",ch[cn].tavern_x,ch[cn].tavern_y,ch[cn].temple_x,ch[cn].temple_y);
                                do_char_log(cn,1,"The place where you left the world is no longer there. You wake up in your temple.\n");
                        } else {
                                plog(nr,"plr_login(): could not drop new character");
                                plr_logout(cn,nr,LO_NOROOM);
                                return;
                        }
                }
        }

	for (n=0; n<20; n++) {
		if ((in=ch[cn].spell[n])) {
                        if (it[in].temp==SK_RECALL) {
				it[in].used=0;
				ch[cn].spell[n]=0;
				chlog(cn,"CHEATER: removed active teleport");
			}
		}
	}

        god_recall_default(cn);		// gods and imps: Elysium unless they have their own point
        do_update_char(cn);
        ch[cn].tavern_x=ch[cn].temple_x;
        ch[cn].tavern_y=ch[cn].temple_y;

        plog(nr,"Login successful");

        do_char_log(cn,1,intro_msg1);
        do_char_log(cn,1," \n");
        do_char_log(cn,1,intro_msg2);
        do_char_log(cn,1," \n");
        do_char_log(cn,1,intro_msg3);
        do_char_log(cn,1," \n");
        do_char_log(cn,1,intro_msg4);
        do_char_log(cn,1," \n");

        if (!(ch[cn].flags&CF_CCP) && (ch[cn].flags&CF_GOD)) do_char_log(cn,0,"Remember, you are invisible!\n");

        do_announce(cn, 0, "%s entered the game.\n", ch[cn].name);
        trash_sweep(cn);		// items left in the trash window (a crash): back to the backpack
	altar_forget(cn);
	trial_login(cn);
}

void plr_logout(int cn,int nr,int reason)
{
        int n,in,co;
        unsigned char buf[16];

        if (nr<0 || nr>=MAXPLAYER) nr=0;

        if (cn>0 && cn<MAXCHARS && (ch[cn].player==nr || nr==0) && (ch[cn].flags&CF_USURP)) {
                ch[cn].flags&=~(CF_CCP|CF_USURP|CF_STAFF|CF_IMMORTAL|CF_GOD|CF_CREATOR);
                co=ch[cn].data[97];
                plr_logout(co,0,LO_SHUTDOWN);
        }

        if (cn>0 && cn<MAXCHARS && (ch[cn].player==nr || nr==0) && (ch[cn].flags&(CF_PLAYER))) trash_return(cn);	// MyV2: the trash window's items go back
        if (cn>0 && cn<MAXCHARS && (ch[cn].player==nr || nr==0) && (ch[cn].flags&(CF_PLAYER)) && !(ch[cn].flags&CF_CCP)) {

                if (reason==LO_EXIT) {
                        chlog(cn,"Punished for leaving the game by means of F12");

                        do_char_log(cn,0," \n");
                        do_char_log(cn,0,"You are being punished for leaving the game without entering a tavern:\n");
                        do_char_log(cn,0," \n");
                        do_char_log(cn,0,"You have been hit by a demon. You lost %d HP.\n",ch[cn].hp[5]*8/10);
                        ch[cn].a_hp-=ch[cn].hp[5]*800;
                        if (ch[cn].a_hp<500) {
                                do_char_log(cn,0,"The demon killed you.\n");
                                do_char_log(cn,0," \n");
                                do_char_killed(0,cn);
                        } else {
                                do_char_log(cn,0," \n");
                                if (ch[cn].gold/10>0) do_char_log(cn,0,"A demon grabs your purse and removes %dG, %dS.\n",(ch[cn].gold/10)/100,(ch[cn].gold/10)%100);
                                ch[cn].gold-=ch[cn].gold/10;
                                if ((in=ch[cn].citem) && (in&0x80000000)) {
                                	do_char_log(cn,0,"The demon also takes the money in your hand.\n");
                                	ch[cn].citem=0;
                                }
                        }
                        do_area_log(cn,0,ch[cn].x,ch[cn].y,2,"%s left the game without saying goodbye and was punished by the gods.\n",ch[cn].name);
                }

                if (map[ch[cn].x+ch[cn].y*MAPX].ch==cn) {
                        map[ch[cn].x+ch[cn].y*MAPX].ch=0;
                        if (ch[cn].light) do_add_light(ch[cn].x,ch[cn].y,-ch[cn].light);
                }
                if (map[ch[cn].tox+ch[cn].toy*MAPX].to_ch==cn) map[ch[cn].tox+ch[cn].toy*MAPX].to_ch=0;
                remove_enemy(cn);

                if (reason==LO_IDLE || reason==LO_SHUTDOWN || reason==0) { // give lag scroll to player
                        if (abs(ch[cn].x-ch[cn].temple_x)+abs(ch[cn].y-ch[cn].temple_y)>10 && !(map[ch[cn].x+ch[cn].y*MAPX].flags&MF_NOLAG)) {
                                in=god_create_item(IT_LAGSCROLL);
                                it[in].data[0]=ch[cn].x;
                                it[in].data[1]=ch[cn].y;
				it[in].data[2]=globs->ticker;
                                if (in) god_give_char(in,cn);
                        }
                }

                ch[cn].x=ch[cn].y=ch[cn].tox=ch[cn].toy=ch[cn].frx=ch[cn].fry=0;

                ch[cn].player=0;
                ch[cn].status=0;
                ch[cn].status2=0;
                ch[cn].dir=1;
                ch[cn].escape_timer=0;
                for (n=0; n<4; n++) ch[cn].enemy[n]=0;
                ch[cn].attack_cn=0;
                ch[cn].skill_nr=0;
                ch[cn].goto_x=0;
                ch[cn].use_nr=0;
                ch[cn].misc_action=0;
                ch[cn].stunned=0;
                ch[cn].retry=0;
                for (n=0; n<13; n++) { // reset afk, group and follow
                        if (n==11) continue; // leave fightback set
                        ch[cn].data[n]=0;
                }
                ch[cn].data[96]=0;

                ch[cn].used=USE_NONACTIVE;
                ch[cn].logout_date=time(NULL);

		ch[cn].flags|=CF_SAVEME;

                if (IS_BUILDING(cn)) god_build(cn,0);

                do_announce(cn, 0, "%s left the game.\n", ch[cn].name);
        }

        if (nr && reason && reason!=LO_USURP) {
                buf[0]=SV_EXIT;
                *(unsigned int*)(buf+1)=reason;
                *(unsigned int*)(buf+5)=player[nr].exit_info;
                memset(buf+9,0,7);
                if (player[nr].state==ST_NORMAL) xsend(nr,buf,16);
		else csend(nr,buf,16);

                player_exit(nr);
        }
}

void plr_state(int nr)
{
        if (globs->ticker-player[nr].lasttick>TICKS*15 && player[nr].state==ST_EXIT) {
                close(player[nr].sock);
                plog(nr,"Connection closed (ST_EXIT)");
                player[nr].sock=0;
		deflateEnd(&player[nr].zs);
        }

        if (globs->ticker-player[nr].lasttick>TICKS*60) {
                plog(nr,"Idle timeout");
                plr_logout(0,nr,LO_IDLE);
        }

        switch(player[nr].state) {
                case    ST_NEWLOGIN:            plr_newlogin(nr); break;
		case    ST_LOGIN:               plr_login(nr); break;

		case 	ST_NEWCAP:		if (globs->ticker-player[nr].lasttick>TICKS*10) player[nr].state=ST_NEWLOGIN; break;
		case 	ST_CAP:		        if (globs->ticker-player[nr].lasttick>TICKS*10) player[nr].state=ST_LOGIN; break;

                case    ST_NEW_CHALLENGE:
                case    ST_LOGIN_CHALLENGE:
                case    ST_CONNECT:             break;
                case    ST_PROXY:               break;
                case    ST_EXIT:                break;

                default:                        plog(nr,"UNKNOWN ST: %d",player[nr].state); break;
        }
}

void inline plr_change_stat(int nr,unsigned char *a,unsigned char *b,unsigned char code,unsigned char n)
{
        unsigned char buf[16];

        //if (a[0]!=b[0] || a[1]!=b[1] || a[2]!=b[2] || a[3]!=b[3] || a[4]!=b[4] || a[5]!=b[5]) {
        if (*(unsigned int*)a!=*(unsigned int*)b ||
            *(unsigned short*)(a+4)!=*(unsigned short*)(b+4)) {
                buf[0]=code;
                buf[1]=n;

                buf[2]=b[0];
                buf[3]=b[1];
                buf[4]=b[2];
                buf[5]=b[3];
                buf[6]=b[4];
                buf[7]=b[5];

                xsend(nr,buf,8);
                mcpy(a,b,6);
        }
}

void inline plr_change_power(int nr,unsigned short *a,unsigned short *b,unsigned char code)
{
        unsigned char buf[16];

        if (mcmp(a,b,12)) {
                buf[0]=code;
                *(unsigned short*)(buf+1)=b[0];
                *(unsigned short*)(buf+3)=b[1];
                *(unsigned short*)(buf+5)=b[2];
                *(unsigned short*)(buf+7)=b[3];
                *(unsigned short*)(buf+9)=b[4];
                *(unsigned short*)(buf+11)=b[5];

                xsend(nr,buf,13);
                mcpy(a,b,12);
        }
}

inline int ch_base_status(int n)
{
        if (n<4) return n;

        if (n<16) return n;     // unassigned!!

        if (n<24) return 16;    // walk up
        if (n<32) return 24;    // walk down
        if (n<40) return 32;    // walk left
        if (n<48) return 40;    // walk right

        if (n<60) return 48;    // walk left+up
        if (n<72) return 60;    // walk left+down
        if (n<84) return 72;    // walk right+up
        if (n<96) return 84;    // walk right+down

        if (n<100) return 96;
        if (n<104) return 100;  // turn up to left
        if (n<108) return 104;  // turn up to right
        if (n<112) return 108;
        if (n<116) return 112;
        if (n<120) return 116;  // turn down to left
        if (n<124) return 120;
        if (n<128) return 124;  // turn down to right
        if (n<132) return 128;
        if (n<136) return 132;  // turn left to up
        if (n<140) return 136;
        if (n<144) return 140;  // turn left to down
        if (n<148) return 144;
        if (n<152) return 148;  // turn right to up
        if (n<156) return 152;
        if (n<160) return 160;  // turn right to down
        if (n<164) return 160;

        if (n<168) return 160;  // attack up
        if (n<176) return 168;  // attack down
        if (n<184) return 176;  // attack left
        if (n<192) return 184;  // attack right

        if (n<200) return 192;  // misc up
        if (n<208) return 200;  // misc down
        if (n<216) return 208;  // misc left
        if (n<224) return 216;  // misc right

        // remainder is unassigned

        return n;
}

static inline int it_base_status(int n)
{
        if (n==0) return 0;
        if (n==1) return 1;

        if (n<6) return 2;
        if (n<8) return 6;
        if (n<16) return 8;
        if (n<21) return 16;

        return n;
}

int cl_light_26(int n,int dosend,struct cmap *cmap,struct cmap *smap)
{
	char buf[16],p;
	int m,l=0;

	if (!dosend) {	
		for (m=n; m<n+27 && m<TILEX*TILEY; m++) {
			if (cmap[m].light!=smap[m].light) l++;
		}
		return 50*l/16;
	} else {

		buf[0]=SV_SETMAP3;
                *(unsigned short*)(buf+1)=(unsigned short)(n|((unsigned short)(smap[n].light)<<12));
		cmap[n].light=smap[n].light;

		for (m=n+2,p=3; m<min(n+26+2,TILEX*TILEY); m+=2,p++) {
			*(unsigned char*)(buf+p)=smap[m].light|(smap[m-1].light<<4);
			cmap[m].light=smap[m].light;
			cmap[m-1].light=smap[m-1].light;
		}
		xsend(dosend,buf,16);
		return 1;
	}
}
int cl_light_one(int n,int dosend,struct cmap *cmap,struct cmap *smap)
{
	char buf[16];

	if (!dosend) {	
		return 50*1/3;
	} else {

		buf[0]=SV_SETMAP4;
                *(unsigned short*)(buf+1)=(unsigned short)(n|((unsigned short)(smap[n].light)<<12));
		cmap[n].light=smap[n].light;
		xsend(dosend,buf,3);
		return 1;
	}
}
int cl_light_three(int n,int dosend,struct cmap *cmap,struct cmap *smap)
{
	char buf[16],p;
	int m,l=0;

	if (!dosend) {	
		for (m=n; m<n+3 && m<TILEX*TILEY; m++) {
			if (cmap[m].light!=smap[m].light) l++;
		}
		return 50*l/4;
	} else {

		buf[0]=SV_SETMAP5;
                *(unsigned short*)(buf+1)=(unsigned short)(n|((unsigned short)(smap[n].light)<<12));
		cmap[n].light=smap[n].light;

		for (m=n+2,p=3; m<min(n+2+2,TILEX*TILEY); m+=2,p++) {
			*(unsigned char*)(buf+p)=smap[m].light|(smap[m-1].light<<4);
			cmap[m].light=smap[m].light;
			cmap[m-1].light=smap[m-1].light;
		}
		xsend(dosend,buf,4);
		return 1;
	}
	return 0;
}
int cl_light_seven(int n,int dosend,struct cmap *cmap,struct cmap *smap)
{
	char buf[16],p;
	int m,l=0;

	if (!dosend) {	
		for (m=n; m<n+7 && m<TILEX*TILEY; m++) {
			if (cmap[m].light!=smap[m].light) l++;
		}
		return 50*l/6;
	} else {

		buf[0]=SV_SETMAP6;
                *(unsigned short*)(buf+1)=(unsigned short)(n|((unsigned short)(smap[n].light)<<12));
		cmap[n].light=smap[n].light;

		for (m=n+2,p=3; m<min(n+6+2,TILEX*TILEY); m+=2,p++) {
			*(unsigned char*)(buf+p)=smap[m].light|(smap[m-1].light<<4);
			cmap[m].light=smap[m].light;
			cmap[m-1].light=smap[m-1].light;
		}
		xsend(dosend,buf,6);
		return 1;
	}
}

// check for any changed values in player data and send them to the client
void plr_change(int nr)
{
        int cn,n,in,p,lastn=-1;
        struct cplayer *cpl;
        struct cmap *cmap;
        struct cmap *smap;
        unsigned char buf[256];

        cn=player[nr].usnr;
        cpl=&player[nr].cpl;
        cmap=player[nr].cmap;
        smap=player[nr].smap;

	if ((ch[cn].flags&CF_UPDATE) || (cn&15)==(globs->ticker&15)) {
                // cplayer - stats
		if (strcmp(cpl->name,ch[cn].name)) {
			buf[0]=SV_SETCHAR_NAME1;
			mcpy(buf+1,ch[cn].name,15);
			xsend(nr,buf,16);
			buf[0]=SV_SETCHAR_NAME2;
			mcpy(buf+1,ch[cn].name+15,15);
			xsend(nr,buf,16);
			buf[0]=SV_SETCHAR_NAME3;
			mcpy(buf+1,ch[cn].name+30,10);
			*(unsigned int*)(buf+11)=ch[cn].temp;
			xsend(nr,buf,16);
			mcpy(cpl->name,ch[cn].name,40);
		}
		if (cpl->mode!=ch[cn].mode) {
			buf[0]=SV_SETCHAR_MODE;
			buf[1]=ch[cn].mode;
			xsend(nr,buf,2);
	
			cpl->mode=ch[cn].mode;
		}
		for (n=0; n<5; n++) plr_change_stat(nr,cpl->attrib[n],ch[cn].attrib[n],SV_SETCHAR_ATTRIB,n);

		plr_change_power(nr,cpl->hp,ch[cn].hp,SV_SETCHAR_HP);
		plr_change_power(nr,cpl->end,ch[cn].end,SV_SETCHAR_ENDUR);
		plr_change_power(nr,cpl->mana,ch[cn].mana,SV_SETCHAR_MANA);
	
		for (n=0; n<50; n++) plr_change_stat(nr,cpl->skill[n],ch[cn].skill[n],SV_SETCHAR_SKILL,n);

		for (n=0; n<INVSLOTS; n++) {
                if (cpl->item[n]!=(in=INV(cn,n)) || (!IS_BUILDING(cn) && it[in].flags&IF_UPDATE)) {
                        buf[0]=SV_SETCHAR_ITEM;
                        *(unsigned int*)(buf+1)=n;
                        if (in) {
                                if (IS_BUILDING(cn)) {
                                        if (in&0x40000000) {
                                                switch(in&0xfffffff) {
                                                        case    MF_MOVEBLOCK:   *(short int*)(buf+5)=47; break;
                                                        case    MF_SIGHTBLOCK:  *(short int*)(buf+5)=83; break;
                                                        case    MF_INDOORS:     *(short int*)(buf+5)=48; break;
                                                        case    MF_UWATER:      *(short int*)(buf+5)=50; break;
                                                        case    MF_NOMONST:     *(short int*)(buf+5)=51; break;
                                                        case    MF_BANK:        *(short int*)(buf+5)=52; break;
                                                        case    MF_TAVERN:      *(short int*)(buf+5)=53; break;
                                                        case    MF_NOMAGIC:     *(short int*)(buf+5)=54; break;
                                                        case    MF_DEATHTRAP:   *(short int*)(buf+5)=74; break;
                                                        case    MF_ARENA:       *(short int*)(buf+5)=78; break;
                                                        case    MF_NOEXPIRE:    *(short int*)(buf+5)=81; break;
                                                        case    MF_NOLAG:       *(short int*)(buf+5)=49; break;
                                                        case    MF_LIT:         *(short int*)(buf+5)=18232; break;
                                                        default:                *(short int*)(buf+5)=0; break;
                                                }
                                                *(short int*)(buf+7)=0;
                                        } else if (in&0x20000000) {
                                                *(short int*)(buf+5)=in&0xfffffff;
                                                *(short int*)(buf+7)=0;
                                        } else {
                                                *(unsigned short*)(buf+5)=it_temp[in].sprite[0];
                                                *(short int*)(buf+7)=0;
                                        }
                                } else {
                                        if (it[in].active) *(unsigned short*)(buf+5)=it[in].sprite[1];
                                        else  *(unsigned short*)(buf+5)=it[in].sprite[0];
                                        *(short int*)(buf+7)=it[in].placement;

                                        it[in].flags&=~IF_UPDATE;
                                }
                        } else {
                                *(short int*)(buf+5)=0;
                                *(short int*)(buf+7)=0;
                        }
                        xsend(nr,buf,9);

                        cpl->item[n]=in;

			}
		}
	
		for (n=0; n<20; n++) {
			if (cpl->worn[n]!=(in=ch[cn].worn[n]) || (it[in].flags&IF_UPDATE)) {
				buf[0]=SV_SETCHAR_WORN;
				*(unsigned int*)(buf+1)=n;
				if (in) {
					if (it[in].active) *(unsigned short*)(buf+5)=it[in].sprite[1];
					else *(unsigned short*)(buf+5)=it[in].sprite[0];
					*(short int*)(buf+7)=it[in].placement;
				} else {
					*(short int*)(buf+5)=0;
					*(short int*)(buf+7)=0;
				}
				xsend(nr,buf,9);
	
				cpl->worn[n]=in;
				it[in].flags&=~IF_UPDATE;
			}
		}
	
		{	// item tiers of the backpack and worn items, for the glow (tier.c)
			unsigned char tb[2+LOOK_SLOTS]; int k,diff=0;
			memset(tb,0,sizeof(tb)); tb[0]=SV_TIERS; tb[1]=0;
			for (k=0; k<INVSLOTS; k++) tb[2+k]=tier_item_glow(INV(cn,k));
			for (k=0; k<20; k++) tb[2+INVSLOTS+k]=tier_item_glow(ch[cn].worn[k]);
			for (k=0; k<INVSLOTS+20; k++) if (tb[2+k]!=cpl->tiers[k]) { diff=1; cpl->tiers[k]=tb[2+k]; }
			if (diff) xsend(nr,tb,sizeof(tb));
		}
		{	// item marks (spell scroll letter and charges) of the backpack and worn items (tier.c)
			unsigned char mb[2+2*LOOK_SLOTS]; int k,diff=0;
			memset(mb,0,sizeof(mb)); mb[0]=SV_ITEMMARKS; mb[1]=0;
			for (k=0; k<LOOK_SLOTS; k++) mb[3+k*2]=255;
			for (k=0; k<INVSLOTS; k++) item_marks(INV(cn,k),mb+2+k*2,mb+3+k*2);
			for (k=0; k<20; k++) item_marks(ch[cn].worn[k],mb+2+(INVSLOTS+k)*2,mb+3+(INVSLOTS+k)*2);
			for (k=0; k<2*(INVSLOTS+20); k++) if (mb[2+k]!=cpl->marks[k]) { diff=1; cpl->marks[k]=mb[2+k]; }
			if (diff) xsend(nr,mb,sizeof(mb));
		}
		{	// the zone's name, for the bar above the Godot client's minimap
			unsigned char zb[41];
			char *z=get_area_m(ch[cn].x,ch[cn].y,0);
			if (strncmp(z,cpl->zone,40)) {
				memset(zb,0,sizeof(zb)); zb[0]=SV_ZONE; strncpy((char*)zb+1,z,40);
				strncpy(cpl->zone,z,40); cpl->zone[40]=0;
				xsend(nr,zb,41);
			}
		}
		{	// the numbers of the Godot client's Offenses / Defenses lists
			int mv[META_COUNT]; unsigned char ms[META_COUNT],mb[7]; int k;
			meta_stats(cn,mv,ms);
			for (k=0; k<META_COUNT; k++) {
				if (mv[k]==cpl->meta[k] && ms[k]==cpl->meta_show[k]) continue;
				cpl->meta[k]=mv[k]; cpl->meta_show[k]=ms[k];
				mb[0]=SV_META; mb[1]=k; *(int*)(mb+2)=mv[k]; mb[6]=ms[k];
				xsend(nr,mb,7);
			}
		}

		for (n=0; n<20; n++) {
			if (cpl->spell[n]!=(in=ch[cn].spell[n]) ||
			    (cpl->active[n]!=it[in].active*16/max(1,it[in].duration)) || (it[in].flags&IF_UPDATE)) {
				buf[0]=SV_SETCHAR_SPELL;
				*(unsigned int*)(buf+1)=n;
				if (in) {
					*(unsigned short*)(buf+5)=it[in].sprite[1];
					*(short int*)(buf+7)=it[in].active*16/max(1,it[in].duration);
					cpl->spell[n]=in;
					cpl->active[n]=(it[in].active*16/max(1,it[in].duration));
					it[in].flags&=~IF_UPDATE;
				} else {
					*(short int*)(buf+5)=0;
					*(short int*)(buf+7)=0;
					cpl->spell[n]=0;
					cpl->active[n]=0;
				}
				xsend(nr,buf,9);

				// time left, for the client's buff timers
				buf[0]=SV_SPELLTIME;
				buf[1]=(unsigned char)n;
				memset(buf+2,0,22);
				if (in) {
					int left=it[in].active/TICKS, t=it[in].temp;
					*(unsigned short*)(buf+2)=(unsigned short)min(65535,max(0,left));
					buf[4]=(t==SK_CURSE || t==SK_STUN || t==SK_WARCRY || t==SK_WARCRY2) ? 1 : 0;
					strncpy((char*)buf+5,it[in].name,15);
					*(unsigned short*)(buf+20)=(unsigned short)min(65535,max(0,it[in].power));
				}
				xsend(nr,buf,24);
			}
		}
	
		if (cpl->citem!=(in=ch[cn].citem) || (!IS_BUILDING(cn) && !(in&0x80000000) && it[in].flags&IF_UPDATE)) {
			buf[0]=SV_SETCHAR_OBJ;
			if (in&0x80000000) {
				if ((in&0x7fffffff)>999999) *(short int*)(buf+1)=121;
				else if ((in&0x7fffffff)>99999) *(short int*)(buf+1)=120;
				else if ((in&0x7fffffff)>9999) *(short int*)(buf+1)=41;
				else if ((in&0x7fffffff)>999) *(short int*)(buf+1)=40;
				else if ((in&0x7fffffff)>99) *(short int*)(buf+1)=39;
				else if ((in&0x7fffffff)>9) *(short int*)(buf+1)=38;
				else *(short int*)(buf+1)=37;
				*(short int*)(buf+3)=0;
			} else if (in) {
				if (IS_BUILDING(cn)) {
					*(short int*)(buf+1)=46;
					*(short int*)(buf+3)=0;
				} else {
					if (it[in].active) *(unsigned short*)(buf+1)=it[in].sprite[1];
					else *(unsigned short*)(buf+1)=it[in].sprite[0];
					*(short int*)(buf+3)=it[in].placement;
	
					it[in].flags&=~IF_UPDATE;
				}
			} else {
				*(short int*)(buf+1)=0;
				*(short int*)(buf+3)=0;
			}
			xsend(nr,buf,5);
	
			cpl->citem=in;
		}
	}

        if (cpl->a_hp!=(ch[cn].a_hp+500)/1000) {
		buf[0]=SV_SETCHAR_AHP;
                *(unsigned short*)(buf+1)=(unsigned short)((ch[cn].a_hp+500)/1000);
                xsend(nr,buf,3);

                cpl->a_hp=(ch[cn].a_hp+500)/1000;
	}

	if (cpl->a_end!=(ch[cn].a_end+500)/1000) {
		buf[0]=SV_SETCHAR_AEND;
                *(unsigned short*)(buf+1)=(unsigned short)((ch[cn].a_end+500)/1000);
                xsend(nr,buf,3);

                cpl->a_end=(ch[cn].a_end+500)/1000;
	}

        if (cpl->a_mana!=(ch[cn].a_mana+500)/1000) {
		buf[0]=SV_SETCHAR_AMANA;
                *(unsigned short*)(buf+1)=(unsigned short)((ch[cn].a_mana+500)/1000);
                xsend(nr,buf,3);

                cpl->a_mana=(ch[cn].a_mana+500)/1000;
	}

        if (cpl->dir!=ch[cn].dir) {
                buf[0]=SV_SETCHAR_DIR;
                *(unsigned char*)(buf+1)=ch[cn].dir;
                xsend(nr,buf,2);

                cpl->dir=ch[cn].dir;
        }

        if (cpl->points!=ch[cn].points ||
            cpl->points_tot!=ch[cn].points_tot ||
            cpl->kindred!=ch[cn].kindred) {
                buf[0]=SV_SETCHAR_PTS;
                *(unsigned int*)(buf+1)=ch[cn].points;
                *(unsigned int*)(buf+5)=ch[cn].points_tot;
                *(unsigned int*)(buf+9)=ch[cn].kindred;
                xsend(nr,buf,13);

                cpl->points=ch[cn].points;
                cpl->points_tot=ch[cn].points_tot;
                cpl->kindred=ch[cn].kindred;
        }

        if (cpl->gold!=ch[cn].gold || cpl->armor!=ch[cn].armor || cpl->weapon!=ch[cn].weapon) {
                buf[0]=SV_SETCHAR_GOLD;
                *(unsigned int*)(buf+1)=ch[cn].gold;
                *(unsigned int*)(buf+5)=ch[cn].armor;
                *(unsigned int*)(buf+9)=ch[cn].weapon;
                xsend(nr,buf,13);

                cpl->gold=ch[cn].gold;
                cpl->weapon=ch[cn].weapon;
                cpl->armor=ch[cn].armor;
        }

        if ((ch[cn].flags&CF_GOD) && (globs->ticker&31)==0) {
                buf[0]=SV_LOAD;
                *(unsigned int*)(buf+1)=globs->load;
                xsend(nr,buf,5);
        }

        // cplayer - map

        if (cpl->x!=ch[cn].x || cpl->y!=ch[cn].y) {
                if (cpl->x==ch[cn].x-1 && cpl->y==ch[cn].y) {
                        buf[0]=SV_SCROLL_RIGHT;
                        xsend(nr,buf,1);

                        memmove(cmap,cmap+1,sizeof(struct cmap)*(TILEX*TILEY-1));
                } else if (cpl->x==ch[cn].x+1 && cpl->y==ch[cn].y) {
                        buf[0]=SV_SCROLL_LEFT;
                        xsend(nr,buf,1);

                        memmove(cmap+1,cmap,sizeof(struct cmap)*(TILEX*TILEY-1));
                } else if (cpl->x==ch[cn].x && cpl->y==ch[cn].y-1) {
                        buf[0]=SV_SCROLL_DOWN;
                        xsend(nr,buf,1);

                        memmove(cmap,cmap+TILEX,sizeof(struct cmap)*(TILEX*TILEY-TILEX));
                } else if (cpl->x==ch[cn].x && cpl->y==ch[cn].y+1) {
                        buf[0]=SV_SCROLL_UP;
                        xsend(nr,buf,1);

                        memmove(cmap+TILEX,cmap,sizeof(struct cmap)*(TILEX*TILEY-TILEX));
                } else if (cpl->x==ch[cn].x+1 && cpl->y==ch[cn].y+1) {
                        buf[0]=SV_SCROLL_LEFTUP;
                        xsend(nr,buf,1);

                        memmove(cmap+TILEX+1,cmap,sizeof(struct cmap)*(TILEX*TILEY-TILEX-1));
                } else if (cpl->x==ch[cn].x+1 && cpl->y==ch[cn].y-1) {
                        buf[0]=SV_SCROLL_LEFTDOWN;
                        xsend(nr,buf,1);

                        memmove(cmap,cmap+TILEX-1,sizeof(struct cmap)*(TILEX*TILEY-TILEX+1));
                } else if (cpl->x==ch[cn].x-1 && cpl->y==ch[cn].y+1) {
                        buf[0]=SV_SCROLL_RIGHTUP;
                        xsend(nr,buf,1);

                        memmove(cmap+TILEX-1,cmap,sizeof(struct cmap)*(TILEX*TILEY-TILEX+1));
                } else if (cpl->x==ch[cn].x-1 && cpl->y==ch[cn].y-1) {
                        buf[0]=SV_SCROLL_RIGHTDOWN;
                        xsend(nr,buf,1);

                        memmove(cmap,cmap+TILEX+1,sizeof(struct cmap)*(TILEX*TILEY-TILEX-1));
                }

                cpl->x=ch[cn].x;
                cpl->y=ch[cn].y;

		buf[0]=SV_SETORIGIN;
		*(short*)(buf+1)=ch[cn].x-TMIDDLEX; //smap[0].x;
		*(short*)(buf+3)=ch[cn].y-TMIDDLEY; //smap[0].y;
		xsend(nr,buf,5);
        }

	// light as special case which sends multiple tiles at once
        for (n=0; n<TILEX*TILEY; n++) {
                if (cmap[n].light!=smap[n].light) {
			int bp=0,l,bl=0,pe;
                        static int (*lfunc[])(int,int,struct cmap*,struct cmap*)=
				{cl_light_one,cl_light_three,cl_light_seven,cl_light_26};

			for (l=0; l<sizeof(lfunc)/sizeof(int*); l++) {
				pe=lfunc[l](n,0,cmap,smap);
				if (pe>=bp) { bp=pe; bl=l; }
			}

			lfunc[bl](n,nr,cmap,smap);
                }
	}

	// everything else
	//for (n=0; n<TILEX*TILEY; n++) {
        // 	if (!fdiff(&cmap[n],&smap[n],sizeof(struct cmap))) continue;

	n=0;
	while (1) {
		unsigned char *tmp;

		tmp=fdiff(cmap+n,smap+n,sizeof(struct cmap)*(TILEX*TILEY-n));	// find address of first difference
		if (!tmp) break;						// no difference found? then we're done

		// calculate index of difference found
		n=(tmp-(unsigned char*)(cmap+n))/sizeof(struct cmap)+n;

	//for (f=0; (n=player[nr].changed_field[f])!=-1; f++) {	
                if (n>lastn && n-lastn<127) {
			buf[0]=SV_SETMAP|(n-lastn);
                        buf[1]=0; p=2;
		} else {
			buf[0]=SV_SETMAP;
			buf[1]=0;
			*(unsigned short*)(buf+2)=(short)n;
			p=4;
		}

                if (cmap[n].ba_sprite!=smap[n].ba_sprite) {
			buf[1]|=1;
			*(unsigned short*)(buf+p)=smap[n].ba_sprite; p+=2;
			
		}
                if (cmap[n].flags!=smap[n].flags) {
			buf[1]|=2;
			*(unsigned int*)(buf+p)=smap[n].flags; p+=4;
		}
                if (cmap[n].flags2!=smap[n].flags2) {
			buf[1]|=4;
			*(unsigned int*)(buf+p)=smap[n].flags2; p+=4;
		}
                if (cmap[n].it_sprite!=smap[n].it_sprite) {
			buf[1]|=8;
                        *(unsigned short*)(buf+p)=smap[n].it_sprite; p+=2;
		}
                if (cmap[n].it_status!=smap[n].it_status && it_base_status(cmap[n].it_status)!=it_base_status(smap[n].it_status)) {
			buf[1]|=16;
                        *(unsigned char*)(buf+p)=smap[n].it_status; p+=1;
                }
                if (cmap[n].ch_sprite!=smap[n].ch_sprite ||
                    (cmap[n].ch_status!=smap[n].ch_status && ch_base_status(cmap[n].ch_status)!=ch_base_status(smap[n].ch_status)) ||
		    cmap[n].ch_status2!=smap[n].ch_status2) {
			buf[1]|=32;
			*(unsigned short*)(buf+p)=smap[n].ch_sprite; p+=2;
			*(unsigned char*)(buf+p)=smap[n].ch_status; p+=1;
			*(unsigned char*)(buf+p)=smap[n].ch_status2; p+=1;
		}
                if (cmap[n].ch_speed!=smap[n].ch_speed ||
                    cmap[n].ch_nr!=smap[n].ch_nr ||
                    cmap[n].ch_id!=smap[n].ch_id) {
			buf[1]|=64;
			*(unsigned short*)(buf+p)=smap[n].ch_nr; p+=2;
                        *(unsigned short*)(buf+p)=smap[n].ch_id; p+=2;
			*(unsigned char*)(buf+p)=smap[n].ch_speed; p+=1;
		}

                if (cmap[n].ch_proz!=smap[n].ch_proz) {
			buf[1]|=128;
                        *(unsigned char*)(buf+p)=smap[n].ch_proz; p+=1;
                }
		
		if (buf[1]) { // we found a change (no change found can happen since it_status & ch_status are not transmitted all the time)
			xsend(nr,buf,p);	
			lastn=n;
		}
		if (cmap[n].glow!=smap[n].glow) {	// item tier / grave glow (tier.c)
			unsigned char gb[4];
			gb[0]=SV_TILEGLOW; *(unsigned short*)(gb+1)=(unsigned short)n; gb[3]=smap[n].glow;
			xsend(nr,gb,4);
		}
                mcpy(&cmap[n],&smap[n],sizeof(struct cmap));

		n++;				// done with this field
		if (n>=TILEX*TILEY) break;	// finished?
        }

        if (ch[cn].attack_cn!=cpl->attack_cn ||
            ch[cn].goto_x!=cpl->goto_x ||
            ch[cn].goto_y!=cpl->goto_y ||
            ch[cn].misc_action!=cpl->misc_action ||
            ch[cn].misc_target1!=cpl->misc_target1 ||
            ch[cn].misc_target2!=cpl->misc_target2) {
                buf[0]=SV_SETTARGET;
                cpl->attack_cn=*(unsigned short*)(buf+1)=ch[cn].attack_cn;
                cpl->goto_x=*(unsigned short*)(buf+3)=ch[cn].goto_x;
                cpl->goto_y=*(unsigned short*)(buf+5)=ch[cn].goto_y;
                cpl->misc_action=*(unsigned short*)(buf+7)=ch[cn].misc_action;
                cpl->misc_target1=*(unsigned short*)(buf+9)=ch[cn].misc_target1;
                cpl->misc_target2=*(unsigned short*)(buf+11)=ch[cn].misc_target2;
                xsend(nr,buf,13);
        }
}

void char_play_sound(int cn,int sound,int vol,int pan)
{
        unsigned char buf[16];
        int nr;

        nr=ch[cn].player;

        if (!nr) return;

        buf[0]=SV_PLAYSOUND;
        *(int*)(buf+1)=sound;
        *(int*)(buf+5)=vol;
        *(int*)(buf+9)=pan;

        xsend(nr,buf,13);
}

inline int do_char_calc_light(int cn,int light)
{
        int val;

        if (light==0 && ch[cn].skill[SK_PERCEPT][5]>150) light=1;

        val=light*min(ch[cn].skill[SK_PERCEPT][5],10)/10;

        if (val>255) val=255;

        if ((ch[cn].flags&CF_INFRARED) && val<5) val=5;

        return val;
}

inline int check_dlight(int x,int y)
{
        int m;

        m=x+y*MAPX;

        if (map[m].flags&MF_LIT) return 255;	// lit tile: full light, day and night
        if (!(map[m].flags&MF_INDOORS)) return globs->dlight;

        return (globs->dlight*map[m].dlight)/256;
}

inline int check_dlightm(int m)
{
        if (map[m].flags&MF_LIT) return 255;
        if (!(map[m].flags&MF_INDOORS)) return globs->dlight;

        return (globs->dlight*map[m].dlight)/256;
}

static void inline empty_field(struct cmap *smap,int n)
{
	smap[n].glow=0;
	smap[n].ba_sprite=SPR_EMPTY;
        smap[n].flags=0;
        smap[n].flags2=0;
        smap[n].light=0;

        smap[n].ch_sprite=0;
        smap[n].ch_status=0;
        smap[n].ch_status2=0;
        smap[n].ch_speed=0;
        smap[n].ch_nr=0;
        smap[n].ch_id=0;
        smap[n].ch_proz=0;

        smap[n].it_sprite=0;
        smap[n].it_status=0;
}

/* static int inline tmp_vis(int x,int y)
{
        int in;

        if (map[x+y*MAPX].flags&MF_SIGHTBLOCK) return 0;
        if ((in=map[x+y*MAPX].it) && (it[in].flags&IF_SIGHTBLOCK)) return 0;
        if (map[x+y*MAPX].ch) return 0;

        return 1;
}

static int tmp_see(int frx,int fry,int tox,int toy)
{
        long long fx,fy,tx,ty,x,y;
        long long dx,dy,panic=0;
        //long long visi=16384;

        x=fx=(((long long)(frx))<<16)+32768; y=fy=(((long long)(fry))<<16)+32768;
        tx=(((long long)(tox))<<16)+32768; ty=(((long long)(toy))<<16)+32768;

        dx=tox-frx;
        dy=toy-fry;

        if (!dx && !dy) return 65536;

        if (abs(dx)>abs(dy)) { dy*=65536; dy/=abs(dx); if (dx>0) dx=65536; else dx=-65536; }
        else { dx*=65536; dx/=abs(dy); if (dy>0) dy=65536; else dy=-65536; }

        while (1) {
                x+=dx; y+=dy;
                if ((x>>16)==(tx>>16) && (y>>16)==(ty>>16)) return 65536; //return visi;
                //if (!tmp_vis(x>>16,y>>16)) visi-=abs(32768-(x&0xffff))+abs(32768-(y&0xffff));
                //if (visi<0) return 0;

                if (!tmp_vis(x>>16,y>>16)) return 0;

                if (panic++>25) {
                        xlog("f=%d,%d t=%d,%d (%d,%d) d=%d,%d",(int)(fx>>16),(int)(fy>>16),(int)(tx>>16),(int)(ty>>16),(int)(x>>16),(int)(y>>16),(int)dx,(int)dy);
                        return 1;
                }
        }
}


static int tmp_see1(int frx,int fry,int tox,int toy)
{
        long long fx,fy,tx,ty,x,y;
        long long dx,dy,panic=0;

        x=fx=(((long long)(frx))<<16)+60000; y=fy=(((long long)(fry))<<16)+60000;
        tx=(((long long)(tox))<<16)+60000; ty=(((long long)(toy))<<16)+60000;

        dx=tox-frx;
        dy=toy-fry;

        if (!dx && !dy) return 1;

        if (abs(dx)>abs(dy)) { dy*=65536; dy/=abs(dx); if (dx>0) dx=65536; else dx=-65536; }
        else { dx*=65536; dx/=abs(dy); if (dy>0) dy=65536; else dy=-65536; }

        while (1) {
                x+=dx; y+=dy;
                if ((x>>16)==(tx>>16) && (y>>16)==(ty>>16)) return 1;
                if (!tmp_vis(x>>16,y>>16)) return 0;

                if (panic++>25) {
                        xlog("f=%d,%d t=%d,%d (%d,%d) d=%d,%d",(int)(fx>>16),(int)(fy>>16),(int)(tx>>16),(int)(ty>>16),(int)(x>>16),(int)(y>>16),(int)dx,(int)dy);
                        return 1;
                }
        }
}

static int tmp_see2(int frx,int fry,int tox,int toy)
{
        long long fx,fy,tx,ty,x,y;
        long long dx,dy,panic=0;

        x=fx=(((long long)(frx))<<16)+5000; y=fy=(((long long)(fry))<<16)+5000;
        tx=(((long long)(tox))<<16)+5000; ty=(((long long)(toy))<<16)+5000;

        dx=tox-frx;
        dy=toy-fry;

        if (!dx && !dy) return 1;

        if (abs(dx)>abs(dy)) { dy*=65536; dy/=abs(dx); if (dx>0) dx=65536; else dx=-65536; }
        else { dx*=65536; dx/=abs(dy); if (dy>0) dy=65536; else dy=-65536; }

        while (1) {
                x+=dx; y+=dy;
                if ((x>>16)==(tx>>16) && (y>>16)==(ty>>16)) return 1;
                if (!tmp_vis(x>>16,y>>16)) return 0;

                if (panic++>25) {
                        xlog("f=%d,%d t=%d,%d (%d,%d) d=%d,%d",(int)(fx>>16),(int)(fy>>16),(int)(tx>>16),(int)(ty>>16),(int)(x>>16),(int)(y>>16),(int)dx,(int)dy);
                        return 1;
                }
        }
}*/

#define YSCUT	2	//3
#define YECUT	2	//1
#define XSCUT	2	//2
#define XECUT	2	//2

void plr_getmap_complete(int nr)
{
        int cn,co,light,tmp,visible,infra=0;
        int x,y,n,m;
        int ys,ye,xs,xe;
        unsigned char do_all=0;
        struct cmap *smap;

        cn=player[nr].usnr;
        smap=player[nr].smap;

        ys=ch[cn].y-(TILEY/2)+YSCUT;
        ye=ch[cn].y+(TILEY/2)-YECUT;
        xs=ch[cn].x-(TILEX/2)+XSCUT;
        xe=ch[cn].x+(TILEX/2)-XECUT;

        // trigger recomputation of visibility map
        can_see(cn,ch[cn].x,ch[cn].y,ch[cn].x+1,ch[cn].y+1,VIS_PLR_RADIUS);

	// check if visibility changed
        if (player[nr].vx!=see[cn].x || player[nr].vy!=see[cn].y || mcmp(player[nr].visi,see[cn].vis,VIS_W*VIS_W)) {
            	mcpy(player[nr].visi,see[cn].vis,VIS_W*VIS_W);
            	player[nr].vx=see[cn].x;
            	player[nr].vy=see[cn].y;
            	do_all=1;
        }

	if (IS_BUILDING(cn)) do_all=1;

        for (n=YSCUT*TILEX+XSCUT,m=xs+ys*MAPX,y=ys; y<ye; y++,m+=MAPX-TILEX+XSCUT+XECUT,n+=XSCUT+XECUT) {
                for (x=xs; x<xe; x++,n++,m++) {
			// MyV2 (Dec 6): the 54-tile view reaches 27 tiles from the player, past the edge of the world near its
			// borders (the Thieves Basement starts at 20,20): map[m] there lies outside the map (a crash). Black.
			if (x<0 || y<0 || x>=MAPX || y>=MAPY) { bzero(&smap[n],sizeof(smap[n])); continue; }

                        if (do_all || map[m].it || map[m].ch || mcmp(&player[nr].xmap[n],&map[m],sizeof(struct map))) {	// any change on map data?
                                mcpy(&player[nr].xmap[n],&map[m],sizeof(struct map)); 		// remember changed values
			} else continue;

			//player[nr].changed_field[p++]=n;

                        // field outside of map? then display empty one.
			if (x<0 || y<0 || x>=MAPX || y>=MAPY) { empty_field(smap,n); continue; }

			// calculate light
			tmp=check_dlightm(m);

			light=max(map[m].light,tmp);
			light=do_char_calc_light(cn,light);
			if (light<=5 && (ch[cn].flags&CF_INFRARED)) infra=1; else infra=0;

			// everybody sees himself
			if (light==0 && map[m].ch==cn) light=1;

			// no light, nothing visible
			if (light==0) { empty_field(smap,n); continue; }

			// --- Begin of Flags -----
			smap[n].flags=0;

			if (map[m].flags&(MF_GFX_INJURED|
					  MF_GFX_INJURED1|
					  MF_GFX_INJURED2|
					  MF_GFX_DEATH|
					  MF_GFX_TOMB|
					  MF_GFX_EMAGIC|
					  MF_GFX_GMAGIC|
					  MF_GFX_CMAGIC|
					  MF_UWATER)) {
				if (map[m].flags&MF_GFX_INJURED) smap[n].flags|=INJURED;
				if (map[m].flags&MF_GFX_INJURED1) smap[n].flags|=INJURED1;
				if (map[m].flags&MF_GFX_INJURED2) smap[n].flags|=INJURED2;

				if (map[m].flags&MF_GFX_DEATH)  smap[n].flags|=(map[m].flags&MF_GFX_DEATH)>>23;
				if (map[m].flags&MF_GFX_TOMB)   smap[n].flags|=(map[m].flags&MF_GFX_TOMB)>>23;
				if (map[m].flags&MF_GFX_EMAGIC) smap[n].flags|=(map[m].flags&MF_GFX_EMAGIC)>>23;
				if (map[m].flags&MF_GFX_GMAGIC) smap[n].flags|=(map[m].flags&MF_GFX_GMAGIC)>>23;
				if (map[m].flags&MF_GFX_CMAGIC) smap[n].flags|=(map[m].flags&MF_GFX_CMAGIC)>>23;

				if (map[m].flags&MF_UWATER) smap[n].flags|=UWATER;
			}

			if (infra) smap[n].flags|=INFRARED;

			if (IS_BUILDING(cn)) { smap[n].flags2=(unsigned int)map[m].flags; } else smap[n].flags2=0;

			tmp=(x-ch[cn].x+VIS_C)+(y-ch[cn].y+VIS_C)*VIS_W;

			if (see[cn].vis[tmp+0+0] ||
			    see[cn].vis[tmp+0+VIS_W] ||
			    see[cn].vis[tmp+0-VIS_W] ||
			    see[cn].vis[tmp+1+0] ||
			    see[cn].vis[tmp+1+VIS_W] ||
			    see[cn].vis[tmp+1-VIS_W] ||
			    see[cn].vis[tmp-1+0] ||
			    see[cn].vis[tmp-1+VIS_W] ||
			    see[cn].vis[tmp-1-VIS_W]) visible=1;
			else visible=0;

			if (!visible) smap[n].flags|=INVIS;

			// --- End of Flags ----- - more flags set in character part further down
			
			// --- Begin of Light -----
			if (light>64) smap[n].light=0;
			else if (light>52) smap[n].light=1;
			else if (light>40) smap[n].light=2;
			else if (light>32) smap[n].light=3;
			else if (light>28) smap[n].light=4;
			else if (light>24) smap[n].light=5;
			else if (light>20) smap[n].light=6;
			else if (light>16) smap[n].light=7;
			else if (light>14) smap[n].light=8;
			else if (light>12) smap[n].light=9;
			else if (light>10) smap[n].light=10;
			else if (light>8) smap[n].light=11;
			else if (light>6) smap[n].light=12;
			else if (light>4) smap[n].light=13;
			else if (light>2) smap[n].light=14;
			else smap[n].light=15;
			// --- End of Flags -----

			// --- Begin of ba_sprite  -----
			smap[n].ba_sprite=map[m].sprite;
			// --- End of ba_sprite -----

			// --- Begin of Character ----- - also sets flags
			if (visible && (co=map[m].ch)!=0 && (tmp=do_char_can_see(cn,co))!=0) {
				if (!ch[co].sprite_override) smap[n].ch_sprite=ch[co].sprite;
				else smap[n].ch_sprite=ch[co].sprite_override;
				smap[n].ch_status=ch[co].status;
				smap[n].ch_status2=ch[co].status2;
				smap[n].ch_speed=ch_act_speed(co);
				smap[n].ch_nr=co;
				smap[n].ch_id=(unsigned short)char_id(co);
				if (tmp<=75 && ch[co].hp[5]>0) smap[n].ch_proz=((ch[co].a_hp+5)/10)/ch[co].hp[5];
				else smap[n].ch_proz=0;
				smap[n].flags|=ISCHAR;
				if (ch[co].stunned) smap[n].flags|=STUNNED;
				if (ch[co].flags&CF_STONED) smap[n].flags|=STUNNED|STONED;
			} else {
				smap[n].ch_sprite=0;
				smap[n].ch_status=0;
				smap[n].ch_status2=0;
				smap[n].ch_speed=0;
				smap[n].ch_nr=0;
				smap[n].ch_id=0;
				smap[n].ch_proz=0;
			}
			// --- End of Character -----

			// --- Begin of Item -----
			if (map[m].fsprite) {
				smap[n].it_sprite=map[m].fsprite;
				smap[n].it_status=0;
			} else if ((co=map[m].it)!=0 && (!(it[co].flags&(IF_TAKE|IF_HIDDEN)) || (visible && do_char_can_see_item(cn,co)))) {
				if (it[co].active) {
					smap[n].it_sprite=it[co].sprite[1];
					smap[n].it_status=it[co].status[1];
				} else {
					smap[n].it_sprite=it[co].sprite[0];
					smap[n].it_status=it[co].status[0];
				}
				if (it[co].driver==76 && !it[co].temp) smap[n].it_sprite=wp_item_sprite(cn,co);	// a waypoint's circle: lit for those who found it
				if ((it[co].flags&IF_LOOK) || (it[co].flags&IF_LOOKSPECIAL))
					smap[n].flags|=ISITEM;
				if (!(it[co].flags&IF_TAKE) && it[co].flags&(IF_USE|IF_USESPECIAL)) smap[n].flags|=ISUSABLE;
			} else {
				smap[n].it_sprite=0;
				smap[n].it_status=0;
			}
			smap[n].glow=tier_tile_glow((smap[n].it_sprite && !map[m].fsprite) ? map[m].it : 0,smap[n].ch_nr);
			// --- Begin of Item -----
                }
        }
	//player[nr].changed_field[p++]=-1;

        player[nr].vx=see[cn].x;
        player[nr].vy=see[cn].y;
}

#define YSCUTF	(YSCUT+3)	//3
#define YECUTF	(YECUT)		//1
#define XSCUTF	(XSCUT)		//2
#define XECUTF	(XECUT+3)	//2

void plr_getmap_fast(int nr)
{
        int cn,co,light,tmp,visible,infra=0;
        int x,y,n,m;
        int ys,ye,xs,xe;
        unsigned char do_all=0;
        struct cmap *smap;

        cn=player[nr].usnr;
        smap=player[nr].smap;

        ys=ch[cn].y-(TILEY/2)+YSCUTF;
        ye=ch[cn].y+(TILEY/2)-YECUTF;
        xs=ch[cn].x-(TILEX/2)+XSCUTF;
        xe=ch[cn].x+(TILEX/2)-XECUTF;

        // trigger recomputation of visibility map
        can_see(cn,ch[cn].x,ch[cn].y,ch[cn].x+1,ch[cn].y+1,VIS_PLR_RADIUS);

	// check if visibility changed
        if (player[nr].vx!=see[cn].x || player[nr].vy!=see[cn].y || mcmp(player[nr].visi,see[cn].vis,VIS_W*VIS_W)) {
            	mcpy(player[nr].visi,see[cn].vis,VIS_W*VIS_W);
            	player[nr].vx=see[cn].x;
            	player[nr].vy=see[cn].y;
            	do_all=1;
        }

	if (IS_BUILDING(cn)) do_all=1;

        for (n=YSCUTF*TILEX+XSCUTF,m=xs+ys*MAPX,y=ys; y<ye; y++,m+=MAPX-TILEX+XSCUTF+XECUTF,n+=XSCUTF+XECUTF) {
                for (x=xs; x<xe; x++,n++,m++) {
			// MyV2 (Dec 6): the 54-tile view reaches 27 tiles from the player, past the edge of the world near its
			// borders (the Thieves Basement starts at 20,20): map[m] there lies outside the map (a crash). Black.
			if (x<0 || y<0 || x>=MAPX || y>=MAPY) { bzero(&smap[n],sizeof(smap[n])); continue; }

                        if (do_all || map[m].it || map[m].ch || mcmp(&player[nr].xmap[n],&map[m],sizeof(struct map))) {	// any change on map data?
                                mcpy(&player[nr].xmap[n],&map[m],sizeof(struct map)); 		// remember changed values
			} else continue;

                        // field outside of map? then display empty one.
			if (x<0 || y<0 || x>=MAPX || y>=MAPY) { empty_field(smap,n); continue; }

			// calculate light
			tmp=check_dlightm(m);

			light=max(map[m].light,tmp);
			light=do_char_calc_light(cn,light);
			if (light<=5 && (ch[cn].flags&CF_INFRARED)) infra=1; else infra=0;

			// everybody sees himself
			if (light==0 && map[m].ch==cn) light=1;

			// no light, nothing visible
			if (light==0) { empty_field(smap,n); continue; }

			// Flags
			smap[n].flags=0;
			smap[n].flags2=0;

			if (map[m].flags&(MF_GFX_INJURED|
					  MF_GFX_INJURED1|
					  MF_GFX_INJURED2|
					  MF_GFX_DEATH|
					  MF_GFX_TOMB|
					  MF_GFX_EMAGIC|
					  MF_GFX_GMAGIC|
					  MF_GFX_CMAGIC)) {
				if (map[m].flags&MF_GFX_INJURED) smap[n].flags|=INJURED;
				if (map[m].flags&MF_GFX_INJURED1) smap[n].flags|=INJURED1;
				if (map[m].flags&MF_GFX_INJURED2) smap[n].flags|=INJURED2;

				if (map[m].flags&MF_GFX_DEATH)  smap[n].flags|=(map[m].flags&MF_GFX_DEATH)>>23;
				if (map[m].flags&MF_GFX_TOMB)   smap[n].flags|=(map[m].flags&MF_GFX_TOMB)>>23;
				if (map[m].flags&MF_GFX_EMAGIC) smap[n].flags|=(map[m].flags&MF_GFX_EMAGIC)>>23;
				if (map[m].flags&MF_GFX_GMAGIC) smap[n].flags|=(map[m].flags&MF_GFX_GMAGIC)>>23;
				if (map[m].flags&MF_GFX_CMAGIC) smap[n].flags|=(map[m].flags&MF_GFX_CMAGIC)>>23;
			}

			if (map[m].flags&MF_UWATER) smap[n].flags|=UWATER;

			if (infra) smap[n].flags|=INFRARED;

			if (IS_BUILDING(cn)) { smap[n].flags2=(unsigned int)map[m].flags; }

			tmp=(x-ch[cn].x+VIS_C)+(y-ch[cn].y+VIS_C)*VIS_W;

			if (see[cn].vis[tmp+0+0] ||
			    see[cn].vis[tmp+0+VIS_W] ||
			    see[cn].vis[tmp+0-VIS_W] ||
			    see[cn].vis[tmp+1+0] ||
			    see[cn].vis[tmp+1+VIS_W] ||
			    see[cn].vis[tmp+1-VIS_W] ||
			    see[cn].vis[tmp-1+0] ||
			    see[cn].vis[tmp-1+VIS_W] ||
			    see[cn].vis[tmp-1-VIS_W]) visible=1;
			else visible=0;

			if (!visible)smap[n].flags|=INVIS;
			
			if (light>64) smap[n].light=0;
			else if (light>52) smap[n].light=1;
			else if (light>40) smap[n].light=2;
			else if (light>32) smap[n].light=3;
			else if (light>28) smap[n].light=4;
			else if (light>24) smap[n].light=5;
			else if (light>20) smap[n].light=6;
			else if (light>16) smap[n].light=7;
			else if (light>14) smap[n].light=8;
			else if (light>12) smap[n].light=9;
			else if (light>10) smap[n].light=10;
			else if (light>8) smap[n].light=11;
			else if (light>6) smap[n].light=12;
			else if (light>4) smap[n].light=13;
			else if (light>2) smap[n].light=14;
			else smap[n].light=15;

			// background
			smap[n].ba_sprite=map[m].sprite;

			// character
			if (visible && (co=map[m].ch)!=0 && (tmp=do_char_can_see(cn,co))!=0) {
				if (!ch[co].sprite_override) smap[n].ch_sprite=ch[co].sprite;
				else smap[n].ch_sprite=ch[co].sprite_override;
				smap[n].ch_status=ch[co].status;
				smap[n].ch_status2=ch[co].status2;
				smap[n].ch_speed=ch_act_speed(co);
				smap[n].ch_nr=co;
				smap[n].ch_id=(unsigned short)char_id(co);
				if (tmp<=75 && ch[co].hp[5]>0) smap[n].ch_proz=((ch[co].a_hp+5)/10)/ch[co].hp[5];
				else smap[n].ch_proz=0;
				smap[n].flags|=ISCHAR;
				if (ch[co].stunned) smap[n].flags|=STUNNED;
				if (ch[co].flags&CF_STONED) smap[n].flags|=STUNNED|STONED;
			} else {
				smap[n].ch_sprite=0;
				smap[n].ch_status=0;
				smap[n].ch_status2=0;
				smap[n].ch_speed=0;
				smap[n].ch_nr=0;
				smap[n].ch_id=0;
				smap[n].ch_proz=0;
			}

			// item
			if (map[m].fsprite) {
				smap[n].it_sprite=map[m].fsprite;
				smap[n].it_status=0;
			} else if ((co=map[m].it)!=0 && (!(it[co].flags&(IF_TAKE|IF_HIDDEN)) || (visible && do_char_can_see_item(cn,co)))) {
				if (it[co].active) {
					smap[n].it_sprite=it[co].sprite[1];
					smap[n].it_status=it[co].status[1];
				} else {
					smap[n].it_sprite=it[co].sprite[0];
					smap[n].it_status=it[co].status[0];
				}
				if (it[co].driver==76 && !it[co].temp) smap[n].it_sprite=wp_item_sprite(cn,co);	// a waypoint's circle: lit for those who found it
				if ((it[co].flags&IF_LOOK) || (it[co].flags&IF_LOOKSPECIAL))
					smap[n].flags|=ISITEM;
				if (!(it[co].flags&IF_TAKE) && it[co].flags&(IF_USE|IF_USESPECIAL)) smap[n].flags|=ISUSABLE;
			} else {
				smap[n].it_sprite=0;
				smap[n].it_status=0;

			}
			smap[n].glow=tier_tile_glow((smap[n].it_sprite && !map[m].fsprite) ? map[m].it : 0,smap[n].ch_nr);
                }
        }
        player[nr].vx=see[cn].x;
        player[nr].vy=see[cn].y;
}

void plr_clear_map(void)
{
	int n;

	for (n=1; n<MAXPLAYER; n++) {
		bzero(player[n].smap,sizeof(player[n].smap));
		player[n].vx=0;	// force do_all in plr_getmap
	}
}

void plr_getmap(int nr)
{
	static int mode=0;

	if (globs->load_avg>8000 && mode==0 && (globs->flags&GF_SPEEDY)) { mode=1; plr_clear_map(); do_announce(0,0,"Entered speed savings mode. Display will be imperfect.\n"); }
	if ((!(globs->flags&GF_SPEEDY) || globs->load_avg<6500) && mode!=0) { mode=0; do_announce(0,0,"Left speed savings mode.\n"); }

	if (mode==0) plr_getmap_complete(nr);
	else plr_getmap_fast(nr);	
}

void stone_gc(int cn,int mode)
{
	int co;
	
	if (!(ch[cn].flags&CF_PLAYER)) return;
	if (!(co=ch[cn].data[64])) return;
	if (!IS_ACTIVECHAR(co)) return;
	if (ch[co].data[63]!=cn) return;
	if (mode) ch[co].flags|=CF_STONED;
	else ch[co].flags&=~CF_STONED;
}

void plr_tick(int nr)
{
        int cn;

        player[nr].ltick++;

        if (player[nr].state==ST_NORMAL) {
                cn=player[nr].usnr;

                if (cn && ch[cn].data[19] && (ch[cn].flags&CF_PLAYER)) {
                        if (player[nr].ltick>player[nr].rtick+ch[cn].data[19] && !(ch[cn].flags&CF_STONED)) {
                                chlog(cn,"Turned to stone due to lag (%.2fs)",(player[nr].ltick-player[nr].rtick)/18.0);
                                ch[cn].flags|=CF_STONED;
                                stone_gc(cn,1);
                        } else if (player[nr].ltick<player[nr].rtick+ch[cn].data[19]-TICKS && (ch[cn].flags&CF_STONED)) {
                                chlog(cn,"Unstoned, lag is gone");
                                ch[cn].flags&=~CF_STONED;
                                stone_gc(cn,0);
                        }
                }
        }
}

int check_valid(int cn)
{
        int n,in;

        if (ch[cn].x<1 || ch[cn].y<1 || ch[cn].x>MAPX-2 || ch[cn].y>MAPY-2) {
                chlog(cn,"Killed character %s (%d) for invalid data",ch[cn].name,cn);
                do_char_killed(0,cn);
                return 0;
        }

        n=ch[cn].x+ch[cn].y*MAPX;
        if (map[n].ch!=cn) {
                chlog(cn,"Not on map (%d)!",map[n].ch);
                if (map[n].ch) { chlog(cn,"drop=%d",god_drop_char_fuzzy_large(cn,900,900,900,900)); }
                else map[n].ch=cn;
        }

        if (IS_BUILDING(cn)) return 1;

        for (n=0; n<INVSLOTS; n++) {
                if ((in=INV(cn,n))!=0) {
                        if (it[in].carried!=cn || it[in].used!=USE_ACTIVE) {
                                xlog("Reset item %d (%s,%d) from char %d (%s)",
                                        in,it[in].name,it[in].used,cn,ch[cn].name);
                                INV(cn,n)=0;
                        }
                }
        }

        for (n=0; n<62; n++) {
                if ((in=ch[cn].depot[n])!=0) {
                        if (it[in].carried!=cn || it[in].used!=USE_ACTIVE) {
                                xlog("Reset depot item %d (%s,%d) from char %d (%s)",
                                        in,it[in].name,it[in].used,cn,ch[cn].name);
                                ch[cn].depot[n]=0;
                        }
                }
        }

        for (n=0; n<20; n++) {
                if ((in=ch[cn].worn[n])!=0) {
                        if (it[in].carried!=cn || it[in].used!=USE_ACTIVE) {
                                xlog("Reset worn item %d (%s,%d) from char %d (%s)",
                                        in,it[in].name,it[in].used,cn,ch[cn].name);
                                ch[cn].worn[n]=0;
                        }
                }
                if ((in=ch[cn].spell[n])!=0) {
                        if (it[in].carried!=cn || it[in].used!=USE_ACTIVE) {
                                xlog("Reset spell item %d (%s,%d,%d) from char %d (%s)",
                                        in,it[in].name,it[in].carried,it[in].used,cn,ch[cn].name);
                                ch[cn].spell[n]=0;
                        }
                }
        }

        if ((ch[cn].flags&CF_STONED) && !(ch[cn].flags&CF_PLAYER)) {
        	int co;
        	
        	if (!(co=ch[cn].data[63]) || !IS_ACTIVECHAR(co)) {
       			ch[cn].flags&=~CF_STONED;
       			chlog(cn,"oops, stoned removed");
       		}
        }

        return 1;
}

void check_expire(int cn)
{
	int erase=0,t,week=60*60*24*7,day=60*60*24;

	t=time(NULL);
	if (ch[cn].flags&CF_GOD) return;	// never expire gods
	
	if (ch[cn].points_tot==0) {
		if (ch[cn].login_date+3*day<t) erase=1;
	} else if (ch[cn].points_tot<10000) {
		if (ch[cn].login_date+1*week<t) erase=1;
	} else if (ch[cn].points_tot<100000) {
		if (ch[cn].login_date+2*week<t) erase=1;
	} else if (ch[cn].points_tot<1000000) {
		if (ch[cn].login_date+4*week<t) erase=1;
	} else {
		if (ch[cn].login_date+6*week<t) erase=1;
	}
	if (erase) {
		xlog("erased player %s, %d exp",ch[cn].name,ch[cn].points_tot);
		god_destroy_items(cn);
		ch[cn].used=USE_EMPTY;
	}
}

inline int group_active(int cn)
{
        if ((ch[cn].flags&(CF_PLAYER|CF_USURP|CF_NOSLEEP)) && ch[cn].used==USE_ACTIVE) return 1;

        if (ch[cn].data[92]) return 1;

        return 0;
}

char *strnchr(char *ptr,char c,int len)
{
        while (len) {
                if (*ptr==c) return ptr;
                ptr++;
                len--;
        }
        return NULL;
}

static long cl=0;
static int cltick=0;
static int wakeup=1;

void tick(void)
{
        int n,cnt,hour,awake,body,online=0,plon;
        unsigned long long prof;
        time_t t;
        struct tm *tm;

        prof_tick();

        t=time(NULL);
        tm=localtime(&t);
        hour=tm->tm_hour;

        globs->ticker++;
        globs->uptime++;

        globs->uptime_per_hour[hour]++;

	if ((globs->ticker&31)==0) pop_save_char(globs->ticker%MAXCHARS);
	if (globs->ticker%TICKS==0) trial_tick();
	if ((globs->ticker&1023)==0) tick_cleanup(hour);	// MyV2: abandoned new characters, once a day

        // send tick to players
        for (n=1; n<MAXPLAYER; n++) {
                if (!player[n].sock) continue;
                if (player[n].state!=ST_NORMAL && player[n].state!=ST_EXIT) continue;
                plr_tick(n);
                if (player[n].state==ST_NORMAL) online++;
        }

        if (online>globs->max_online) globs->max_online=online;
        if (online>globs->max_online_per_hour[hour]) globs->max_online_per_hour[hour]=online;

        // check for player commands and translate to character commands, also does timeout checking
        for (n=1; n<MAXPLAYER; n++) {
                if (!player[n].sock) continue;
                if (player[n].state==ST_PROXY) { plr_idle(n); continue; }
                while (player[n].in_len>=16) {
                        plr_cmd(n);
                        player[n].in_len-=16;
                        memmove(player[n].inbuf,player[n].inbuf+16,240);
                }
                plr_idle(n);
        }

        auth_poll();	// passwords the worker thread has checked

        // do login stuff
        for (n=1; n<MAXPLAYER; n++) {
                if (!player[n].sock) continue;
                if (player[n].state==ST_NORMAL) continue;
                plr_state(n);
        }

        // send changes to players
        for (n=1; n<MAXPLAYER; n++) {
                if (!player[n].sock) continue;
                if (player[n].state!=ST_NORMAL) continue;
//#define SPEEDTEST
#ifdef SPEEDTEST
		{
			int zz;

			for (zz=0; zz<80; zz++) {
				prof=prof_start(); plr_getmap(n); prof_stop(10,prof);
				prof=prof_start(); plr_change(n); prof_stop(11,prof);
			}
		}
#else
		prof=prof_start(); plr_getmap(n); prof_stop(10,prof);
		prof=prof_start(); plr_change(n); prof_stop(11,prof);
#endif
        }


        // let characters act
        cnt=awake=body=plon=0;

        if ((globs->ticker&63)==0) {
                if (wakeup>=MAXCHARS) wakeup=1;
                ch[wakeup++].data[92]=TICKS*60;
        }

        for (n=1; n<MAXCHARS; n++) {
        	if (ch[n].used==USE_EMPTY) continue;
        	cnt++;

		if (ch[n].flags&CF_UPDATE) {
			really_update_char(n);
			ch[n].flags&=~CF_UPDATE;
		}

        	if (ch[n].used==USE_NONACTIVE && (n&1023)==(globs->ticker&1023)) {
                	check_expire(n);
                }
                if (ch[n].flags&CF_BODY) {
                	if (!(ch[n].flags&CF_PLAYER) && ch[n].data[98]++>TICKS*60*30) {
                		chlog(n,"removing lost body");
                		god_destroy_items(n);
                		ch[n].used=USE_EMPTY;
                		continue;
                	}
                	body++;
                	continue;
                }

                if (ch[n].data[92]>0) ch[n].data[92]--; // reduce single awake
                if (ch[n].status<8 && !group_active(n)) continue;

                awake++;

                if (ch[n].used==USE_ACTIVE) {
                        if ((n&1023)==(globs->ticker&1023) && !check_valid(n)) continue;
                        ch[n].current_online_time++;
                        ch[n].total_online_time++;
                        if (ch[n].flags&(CF_PLAYER|CF_USURP)) {
                                globs->total_online_time++;
                                globs->online_per_hour[hour]++;
				if ((ch[n].flags&CF_PLAYER) && ch[n].data[71]>0) ch[n].data[71]--;
				if ((ch[n].flags&CF_PLAYER) && ch[n].data[72]>0) ch[n].data[72]--;
				if ((ch[n].flags&CF_PLAYER) && !(ch[n].flags&CF_INVISIBLE)) plon++;
                        }
                        prof=prof_start(); plr_act(n); prof_stop(12,prof);
                }
                do_regenerate(n);
        }
        globs->character_cnt=cnt;
        globs->awake=awake;
        globs->body=body;
	globs->players_online=plon;

        prof=prof_start(); pop_tick(); prof_stop(13,prof);
        prof=prof_start(); effect_tick(); prof_stop(14,prof);
        prof=prof_start(); item_tick(); prof_stop(15,prof);

        // do global updates like time of day, weather etc.
        prof=prof_start(); global_tick(); prof_stop(26,prof);

        ctick++;
        if (ctick>19) ctick=0;

        cltick++;
        if (cltick>17) {
                cltick=0;
                n=clock()/(CLOCKS_PER_SEC/100);
                if (cl && n>cl) {
			globs->load=n-cl;
			globs->load_avg=(int)((globs->load_avg*0.0099+globs->load*0.01)*100);
		}
                cl=n;
        }
}

void player_exit(int nr)
{
        int cn;

        player[nr].state=ST_EXIT;
        player[nr].lasttick=globs->ticker;

        cn=player[nr].usnr;
        if (cn && cn>0 && cn<MAXCHARS && ch[cn].player==nr) ch[cn].player=0;
}

