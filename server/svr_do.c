/*************************************************************************

This file is part of 'Mercenaries of Astonia v2'
Copyright (c) 1997-2001 Daniel Brockhaus (joker@astonia.com)
All rights reserved.

**************************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <ctype.h>
#define _XOPEN_SOURCE
#define __USE_XOPEN
#include <unistd.h>
#include <math.h>

#include "server.h"

#define KILLERONLY

#define AREASIZE        12
#define SPIRALSIZE      ((2*AREASIZE+1)*(2*AREASIZE+1))

int do_is_ignore(int cn,int co,int flag);
void do_look_player_depot(int cn,char *cv);
void do_look_player_inventory(int cn,char *cv);
void do_look_player_equipment(int cn,char *cv);
void do_steal_player(int cn, char *cv, char *ci);

/* CS, 991113: Support for outwardly spiralling area with a single loop */
int areaspiral[SPIRALSIZE] = {0, 0};

/* This routine initializes areaspiral[] with a set of offsets from a given location
   that form a spiral starting from a central point, where the offset is 0. */
void initspiral() {
        int j, dist;
        int point = 0; // offset in array

        areaspiral[point] = 0;
        for (dist=1; dist<=AREASIZE; dist++) {
                                         areaspiral[++point] = -MAPX; // N
                for (j=2*dist-1; j; j--) areaspiral[++point] = -1;    // W
                for (j=2*dist; j; j--) areaspiral[++point]   = MAPX;  // S
                for (j=2*dist; j; j--) areaspiral[++point]   = 1;     // E
                for (j=2*dist; j; j--) areaspiral[++point]   = -MAPX; // N
        }
}


void do_area_log(int cn,int co,int xs,int ys,int font,char *format,...) // cn,co are the only ones NOT to get the message
{
        int x,y,cc,m;
        va_list args;
        char buf[1024];
        unsigned long long prof;

        prof=prof_start();

        va_start(args,format);
        vsprintf(buf,format,args);
        va_end(args);

        for (y=max(0,ys-12); y<min(MAPY,ys+13); y++) {
                m=y*MAPX;
                for (x=max(0,xs-12); x<min(MAPX,xs+13); x++) {
                        if ((cc=map[x+m].ch)!=0) {
                                if (cc!=cn && cc!=co) {
                                        if (!ch[cc].player && ch[cc].temp!=15) continue;
                                        do_log(cc,font,buf);
                                }
                        }
                }
        }
        prof_stop(2,prof);
}

/* CS, 991113: Respect invisibility in 'say'. */
void do_area_say1(int cn, int xs, int ys, char *msg)
{
        char msg_named[500], msg_invis[500];
        int invis = 0;
        int npcs[20], cnt = 0;
        int j, m, cc;
        unsigned long long prof;

        prof=prof_start();

        sprintf(msg_named, "%.30s: \"%.300s\"\n", ch[cn].name, msg);
        if (IS_INVISIBLE(cn)) {
                invis = 1;
                sprintf(msg_invis, "Somebody says: \"%.300s\"\n", msg);
        }
        if (areaspiral[1] == 0) initspiral();
        m = XY2M(xs,ys); // starting point
        for (j=0; j<SPIRALSIZE; j++) {
                m += areaspiral[j];
                if (m < 0 || m >= (MAPX*MAPY)) continue;
                cc = map[m].ch;
                if (!IS_SANECHAR(cc)) continue;
                if ((ch[cc].flags & (CF_PLAYER|CF_USURP))) {    // listener is a player
                        if (!invis || invis_level(cn) <= invis_level(cc)) {
                                do_log(cc, 3, msg_named); // talker visible to listener
                        } else {
                                do_log(cc, 3, msg_invis); // talker invis
                        }
                } else { // listener is NPC: Store in list for second pass
                        // DB: note: this should be changed for staff/god NPCs
                        if (!invis && cnt<ARRAYSIZE(npcs)) { // NPCs pretend not to hear invis people
                                if (j < 169) { // don't address mobs outside radius 6
                                        npcs[cnt++] = cc;
                                }
                        }
                }
        }
        for (j=0; j<cnt; j++)
                if (do_char_can_see(npcs[j],cn)) npc_hear(npcs[j],cn,msg);
               prof_stop(3,prof);
}

void do_area_sound(int cn,int co,int xs,int ys,int nr)
{
        int x,y,cc,s,m;
        int xvol,xpan;
        unsigned long long prof;

        prof=prof_start();
        for (y=max(0,ys-8); y<min(MAPY,ys+9); y++) {
                m=y*MAPX;
                for (x=max(0,xs-8); x<min(MAPX,xs+9); x++) {
                        if ((cc=map[x+m].ch)!=0) {
                                if (cc!=cn && cc!=co) {
                                        if (!ch[cc].player) continue;
                                        s=ys-y+xs-x;
                                        if (s<0) xpan=-500;
                                        else if (s>0) xpan=500;
                                        else xpan=0;

                                        s=((ys-y)*(ys-y)+(xs-x)*(xs-x))*30;

                                        xvol=-150-s;
                                        if (xvol<-5000) xvol=-5000;
                                        char_play_sound(cc,nr,xvol,xpan);
                                }
                        }
                }
        }
        prof_stop(4,prof);
}

void do_notify_char(int cn,int type,int dat1,int dat2,int dat3,int dat4)
{
        driver_msg(cn,type,dat1,dat2,dat3,dat4);
}

void do_area_notify(int cn,int co,int xs,int ys,int type,int dat1,int dat2,int dat3,int dat4)
{
        int x,y,cc,m;
        unsigned long long prof;

        prof=prof_start();

        for (y=max(0,ys-AREASIZE); y<min(MAPY,ys+AREASIZE+1); y++) {
                m=y*MAPX;
                for (x=max(0,xs-AREASIZE); x<min(MAPX,xs+AREASIZE+1); x++) {
                        if ((cc=map[x+m].ch)!=0) {
                                if (cc!=cn && cc!=co) {
                                        do_notify_char(cc,type,dat1,dat2,dat3,dat4);
                                }
                        }
                }
        }
        prof_stop(5,prof);
}

// use this one sparingly! It uses quite a bit of computation time!
/* This routine finds the 3 closest NPCs to the one doing the shouting,
   so that they can come to the shouter's rescue or something. */
void do_npc_shout(int cn,int type,int dat1,int dat2,int dat3,int dat4)
{
        int co,dist;
        int best[3]={99,99,99},bestn[3]={0,0,0};
        unsigned long long prof;

        prof=prof_start();
        if (ch[cn].data[52]==3) {

                for (co=1; co<MAXCHARS; co++) {
                        if (co!=cn && ch[co].used==USE_ACTIVE && !(ch[co].flags&CF_BODY)) {
                                if (ch[co].flags&(CF_PLAYER|CF_USURP)) continue;
                                if (ch[co].data[53]!=ch[cn].data[52]) continue;
                                dist=abs(ch[cn].x-ch[co].x)+abs(ch[cn].y-ch[co].y);
                                if (dist<best[0]) {
                                        best[2]=best[1]; best[1]=best[0];
                                        bestn[2]=bestn[1]; bestn[1]=bestn[0];
                                        best[0]=dist;
                                        bestn[0]=co;
                                } else if (dist<best[1]) {
                                        best[2]=best[1]; bestn[2]=bestn[1];
                                        best[1]=dist; bestn[1]=co;
                                } else if (dist<best[2]) {
                                        best[2]=dist; bestn[2]=co;
                                }
                        }
                }

                if (bestn[0]) do_notify_char(bestn[0],type,dat1,dat2,dat3,dat4);
                if (bestn[1]) do_notify_char(bestn[1],type,dat1,dat2,dat3,dat4);
                if (bestn[2]) do_notify_char(bestn[2],type,dat1,dat2,dat3,dat4);
        } else {
                for (co=1; co<MAXCHARS; co++) {
                        if (co!=cn && ch[co].used==USE_ACTIVE && !(ch[co].flags&CF_BODY)) {
                                if (ch[co].flags&(CF_PLAYER|CF_USURP)) continue;
                                if (ch[co].data[53]!=ch[cn].data[52]) continue;
                                do_notify_char(co,type,dat1,dat2,dat3,dat4);
                        }
                }
        }
        prof_stop(6,prof);
}

void do_log(int cn,int font,char *text)
{
        int n=0,len,nr;
        unsigned char buf[16];

        nr=ch[cn].player;
        if (nr<1 || nr>=MAXPLAYER) return;

        if (player[nr].usnr!=cn) {
                ch[cn].player=0;
                return;
        }

        len=strlen(text)-1;

        while (n<=len) {
                buf[0]=SV_LOG+font;
                memcpy(buf+1,text+n,15); // possible bug: n+15>textend !!!
                xsend(ch[cn].player,buf,16);

                n+=15;
        }
}

void do_char_log(int cn,int font,char *format,...)
{
        va_list args;
        char buf[1024];

        if (!ch[cn].player && ch[cn].temp!=15) return;

        va_start(args,format);
        vsprintf(buf,format,args);
        if (help_capture_cn && cn==help_capture_cn) help_capture_line(font,buf);	// a Help window page is built (help.c)
        else do_log(cn,font,buf);
        va_end(args);
}

void do_staff_log(int font,char *format,...)
{
        va_list args;
        char buf[1024];
        int n;

        va_start(args,format);
        vsprintf(buf,format,args);

        for (n=1; n<MAXCHARS; n++) {
                if (ch[n].player && (ch[n].flags&(CF_STAFF|CF_IMP|CF_USURP)) && !(ch[n].flags&CF_NOSTAFF))
                        do_log(n,font,buf);
        }
        va_end(args);
}

/* CS, 991113: #NOWHO and visibility levels */
/* A level conscious variant of do_staff_log() */
void do_admin_log(int source, char *format,...)
{
        va_list args;
        char buf[1024];
        int n;

        va_start(args,format);
        vsprintf(buf,format,args);

        for (n=1; n<MAXCHARS; n++) {
                /* various tests to exclude listeners (n) */
                if (!ch[n].player) continue; // not a player
                if (!(ch[n].flags & (CF_STAFF|CF_IMP|CF_USURP))) continue; // only to staffers and QMs
                if ((ch[source].flags & (CF_INVISIBLE|CF_NOWHO)) && // privacy wanted
                    invis_level(source) > invis_level(n)) continue; // and source outranks listener

                do_log(n, 2, buf);
        }
        va_end(args);
}

/* CS, 991205: Players see new arrivals */
/* Announcement to all players */
/* MyV2: what goes to Discord. Shouts (C) and system messages (S: announcements, server messages) are kept in a ring
 * the editor reads over the console ("feed <since>") and posts to the Discord channels. */
#define FEEDN 256
static struct { int seq; char kind; char text[240]; } feed[FEEDN];
static int feed_seq=0;

void discord_feed(char kind,char *format,...)
{
        va_list args; char buf[240]; int l;
        va_start(args,format); vsnprintf(buf,sizeof(buf),format,args); va_end(args);
        l=strlen(buf); while (l && (buf[l-1]=='\n' || buf[l-1]=='\r')) buf[--l]=0;
        if (!l) return;
        feed_seq++;
        feed[feed_seq%FEEDN].seq=feed_seq; feed[feed_seq%FEEDN].kind=kind;
        strcpy(feed[feed_seq%FEEDN].text,buf);
}

/* lines after seq since, for the console: calls put(seq,kind,text); returns the newest seq */
int discord_feed_read(int since,void (*put)(int,char,char*))
{
        int n;
        if (since<feed_seq-FEEDN+1) since=feed_seq-FEEDN;
        if (since<0) since=0;
        for (n=since+1; n<=feed_seq; n++) if (feed[n%FEEDN].seq==n) put(n,feed[n%FEEDN].kind,feed[n%FEEDN].text);
        return feed_seq;
}

void do_announce(int source, int author, char *format,...)
{
        va_list args;
        char buf_anon[1024];
        char buf_named[1024];
        int n;

        if (!*format) return;

        va_start(args,format);
        vsprintf(buf_anon,format,args);
        if (author) {
                sprintf(buf_named, "[%s] %s", ch[author].name, buf_anon);
        } else {
                strcpy(buf_named, buf_anon);
        }
        if (!source || !(ch[source].flags & (CF_INVISIBLE|CF_NOWHO))) discord_feed('S',"%s",author ? buf_named : buf_anon);     // MyV2

        for (n=1; n<MAXCHARS; n++) {
                /* various tests to exclude listeners (n) */
                if (!ch[n].player && ch[n].temp!=15) continue; // not a player
                if ((ch[source].flags & (CF_INVISIBLE|CF_NOWHO)) && // privacy wanted
                    invis_level(source) > invis_level(n)) continue; // and source outranks listener
                if ((source != 0) && (invis_level(source) <= invis_level(n))) {
                        do_log(n, 2, buf_named);
                } else {
                        do_log(n, 2, buf_anon);
                }
        }
        va_end(args);
}

void do_caution(int source, int author, char *format,...)
{
        va_list args;
        char buf_anon[1024];
        char buf_named[1024];
        int n;

        if (!*format) return;

        va_start(args,format);
        vsprintf(buf_anon,format,args);
        if (author) {
                sprintf(buf_named, "[%s] %s", ch[author].name, buf_anon);
        } else {
                strcpy(buf_named, buf_anon);
        }

        for (n=1; n<MAXCHARS; n++) {
                /* various tests to exclude listeners (n) */
                if (!ch[n].player && ch[n].temp!=15) continue; // not a player
                if ((ch[source].flags & (CF_INVISIBLE|CF_NOWHO)) && // privacy wanted
                    invis_level(source) > invis_level(n)) continue; // and source outranks listener
                if ((source != 0) && (invis_level(source) <= invis_level(n))) {
			do_log(n, 0, buf_named);
		} else {
			do_log(n, 0, buf_anon);
                }
        }
        va_end(args);
}

void do_imp_log(int font,char *format,...)
{
        va_list args;
        char buf[1024];
        int n;

        va_start(args,format);
        vsprintf(buf,format,args);

        for (n=1; n<MAXCHARS; n++) {
                if (ch[n].player && (ch[n].flags&(CF_IMP|CF_USURP)))
			do_log(n,font,buf);
        }
        va_end(args);
}

/* CS, 991204: Match on partial names */
int do_lookup_char(char *name)
{
        int n;
        char matchname[100];
        int len;
        int bestmatch = 0;
        int quality = 0; // 1 = npc 2 = inactive plr 3 = active plr

        len = strlen(name);
        if (len < 2) return 0;
        sprintf(matchname, "%-.90s", name);

        for (n=1; n<MAXCHARS; n++) {
                if (ch[n].used!=USE_ACTIVE && ch[n].used!=USE_NONACTIVE) continue;
                if (ch[n].flags&CF_BODY) continue;
                if (strncasecmp(ch[n].name, matchname, len)) continue;
                if (strlen(ch[n].name) == len) { // perfect match
                        bestmatch = n;
                        break;
                }
                if (ch[n].flags & (CF_PLAYER|CF_USURP)) {
                        if (ch[n].x != 0) { // active plr
                                if (quality < 3) {
                                        bestmatch = n;
                                        quality = 3;
                                }
                        } else { // inactive plr
                                if (quality < 2) {
                                        bestmatch = n;
                                        quality = 2;
                                }
                        }
                } else { // NPC
                        if (quality < 1) {
                                bestmatch = n;
                                quality = 1;
                        }
                }
        }
        return bestmatch;
}

/* look up a character by name.
   special case "self" returns the looker. */
int do_lookup_char_self(char *name, int cn)
{
        if (!strcasecmp(name, "self")) return cn;
        return do_lookup_char(name);
}

int do_is_ignore(int cn,int co,int flag)
{
        int n;

        if (!flag)
                for (n=30; n<40; n++)
                        if (ch[co].data[n]==cn) return 1;


        for (n=50; n<60; n++)
                if (ch[co].data[n]==cn) return 1;

        return 0;
}

void do_tell(int cn,char *con,char *text)
{
        int co;
        char buf[256];

        if (ch[cn].flags&CF_SHUTUP) {
                do_char_log(cn,0,"You try to speak, but you only produce a croaking sound.\n");
                return;
        }

        co=do_lookup_char(con);
        if (!co) {
                do_char_log(cn,0,"Unknown name: %s\n",con);
                return;
        }
        if (!(ch[co].flags&(CF_PLAYER)) || ch[co].used!=USE_ACTIVE || ((ch[co].flags&CF_INVISIBLE) && invis_level(cn)<invis_level(co)) ||
            (!(ch[cn].flags&CF_GOD) && ((ch[co].flags&CF_NOTELL) || do_is_ignore(cn,co,0)))) {
                do_char_log(cn,0,"%s is not listening\n",ch[co].name);
                return;
        }

        /* CS, 991127: Support for AFK <message> */
        if (ch[co].data[0]) {
                if (ch[co].text[0][0]) {
                        do_char_log(cn,0,"%s is away from keyboard; Message:\n",ch[co].name);
                        do_char_log(cn,3,"  \"%s\"\n", ch[co].text[0]);
                } else {
                        do_char_log(cn,0,"%s is away from keyboard.\n",ch[co].name);
                }
        }

        if (!text) {
                do_char_log(cn,0,"I understand that you want to tell %s something. But what?\n",ch[co].name);
                return;
        }

        if ((ch[cn].flags&CF_INVISIBLE) && invis_level(cn)>invis_level(co)) sprintf(buf,"Somebody tells you: \"%.200s\"\n",text);
        else sprintf(buf,"%s tells you: \"%.200s\"\n",ch[cn].name,text);
        do_char_log(co,3,"%s",buf);

	if (ch[co].flags&CF_CCP) ccp_tell(co,cn,text);

        do_char_log(cn,1,"Told %s: \"%.200s\"\n",ch[co].name,text);

        if (cn==co) do_char_log(cn,1,"Do you like talking to yourself?\n");

        if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"Told %s: \"%s\"",ch[co].name,text);
}

void do_notell(int cn)
{
        ch[cn].flags^=CF_NOTELL;

        if (ch[cn].flags&CF_NOTELL) do_char_log(cn,1,"You will no longer hear people #tell you something.\n");
        else do_char_log(cn,1,"You will hear if people #tell you something.\n");

        if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"Set notell to %s",(ch[cn].flags&CF_NOTELL) ? "on" : "off");
}

void do_noshout(int cn)
{
        ch[cn].flags^=CF_NOSHOUT;

        if (ch[cn].flags&CF_NOSHOUT) do_char_log(cn,1,"You will no longer hear people #shout.\n");
        else do_char_log(cn,1,"You will hear people #shout.\n");

        if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"Set noshout to %s",(ch[cn].flags&CF_NOSHOUT) ? "on" : "off");
}

void do_shout(int cn,char *text)
{
        char buf[256];
        int n;

        if (!text) {
                do_char_log(cn,0,"Shout. Yes. Shout it will be. But what do you want to shout?\n");
                return;
        }

        // MyV2: shouting costs no endurance
        if (ch[cn].flags&CF_SHUTUP) {
                do_char_log(cn,0,"You try to shout, but you only produce a croaking sound.\n");
                return;
        }

        if (ch[cn].flags&CF_INVISIBLE) sprintf(buf,"Somebody shouts: \"%.200s\"\n",text);
        else sprintf(buf,"%.30s shouts: \"%.200s\"\n",ch[cn].name,text);

        for (n=1; n<MAXCHARS; n++) {
                if (((ch[n].flags&(CF_PLAYER|CF_USURP)) || ch[n].temp==15) && ch[n].used==USE_ACTIVE && ((!(ch[n].flags&CF_NOSHOUT) && !do_is_ignore(cn,n,0)) || (ch[cn].flags&CF_GOD))) {
                        do_char_log(n,3,"%s",buf);
                        if (ch[n].flags&CF_CCP) ccp_shout(n,cn,text);
                }
        }

        if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"Shouts \"%s\"",text);
        if (ch[cn].flags&CF_PLAYER) discord_feed('C',"%.30s: %.200s",(ch[cn].flags&CF_INVISIBLE) ? "Somebody" : ch[cn].name,text);     // MyV2: to Discord #game-chat; invisible: no name, as in game
        else if (!(ch[cn].flags&(CF_PLAYER|CF_USURP))) discord_feed('S',"%.30s: %.200s",ch[cn].name,text);    // an NPC's shout (the guard's "Hear ye") to #system

}

void do_itell(int cn,char *text)
{
        int co;

        if (!text) {
                do_char_log(cn,0,"Imp-Tell. Yes. imp-tell it will be. But what do you want to tell the other imps?\n");
                return;
        }

        if (ch[cn].flags&CF_SHUTUP) {
                do_char_log(cn,0,"You try to imp-tell, but you only produce a croaking sound.\n");
                return;
        }

        if ((ch[cn].flags&CF_USURP) && IS_SANECHAR(co=ch[cn].data[97])) do_imp_log(2,"%.30s (%.30s) imp-tells: \"%.170s\"\n",ch[cn].name,ch[co].name,text);
        else do_imp_log(2,"%.30s imp-tells: \"%.200s\"\n",ch[cn].name,text);

        if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"imp-tells \"%s\"",text);

}

void do_stell(int cn,char *text)
{
        if (!text) {
                do_char_log(cn,0,"Staff-Tell. Yes. staff-tell it will be. But what do you want to tell the other staff members?\n");
                return;
        }

        if (ch[cn].flags&CF_SHUTUP) {
                do_char_log(cn,0,"You try to staff-tell, but you only produce a croaking sound.\n");
                return;
        }

        do_staff_log(2,"%.30s staff-tells: \"%.200s\"\n",ch[cn].name,text);

        if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"staff-tells \"%s\"",text);

}

void do_nostaff(int cn)
{
	    ch[cn].flags^=CF_NOSTAFF;

	    if (ch[cn].flags&CF_NOSTAFF) do_char_log(cn,1,"You will no longer hear people using #stell.\n");
	    else do_char_log(cn,1,"You will hear people using #stell.\n");

	    if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"Set nostaff to %s",(ch[cn].flags&CF_NOSTAFF) ? "on" : "off");
}

/* Group tell */
void do_gtell(int cn, char *text)
{
        int n, co, found=0;

        if (!text) {
                do_char_log(cn,0,"Group-Tell. Yes. group-tell it will be. But what do you want to tell the other group members?\n");
                return;
        }

        if (ch[cn].flags&CF_SHUTUP) {
                do_char_log(cn,0,"You try to group-tell, but you only produce a croaking sound.\n");
                return;
        }

        for (n=CHD_MINGROUP; n<=CHD_MAXGROUP; n++) {
                if ((co=ch[cn].data[n])) {
                        if (!isgroup(co, cn)) {
                                ch[cn].data[n] = 0;     // throw out defunct group member
                        } else {
                                do_char_log(co, 2, "%s group-tells: \"%s\"\n", ch[cn].name, text);
                                found = 1;
                        }
                }
        }
        if (found) {
                do_char_log(cn, 2, "Told the group: \"%s\"\n", text);
                if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"group-tells \"%s\"",text);
        } else {
                do_char_log(cn, 0, "You don't have a group to talk to!\n");
        }
}

/* a "#command   what it does" line within the Godot client's chat (48 characters: 288 pixels of 6-pixel letters,
 * MyV2 Nov 27): descriptions from column 23 as before when it fits, else right after the command, else indented under it */
static void help_line(int cn,int font,const char *line)
{
	char cmd[80],*desc;
	int n,pad;

	for (n=0; line[n] && n<79 && !(line[n]==' ' && line[n+1]==' '); n++) cmd[n]=line[n];
	cmd[n]=0;
	desc=(char*)line+n;
	while (*desc==' ') desc++;
	if (help_capture_cn==cn && help_rows) { const char *cells[2]={cmd,desc}; help_cells(font,2,cells); return; }	// the Help window
	pad=n<22 ? 22 : n;
	if (!*desc) do_char_log(cn,font,"%s\n",cmd);
	else if (pad+1+(int)strlen(desc)<=48) do_char_log(cn,font,"%-*s %s\n",pad,cmd,desc);
	else if (n+1+(int)strlen(desc)<=48) do_char_log(cn,font,"%s %s\n",cmd,desc);
	else { do_char_log(cn,font,"%s\n",cmd); do_char_log(cn,font,"    %s\n",desc); }
}

void do_help(int cn,char *topic)
{
	int impf=help_rows ? HELP_DIM : 3;	// the Help window: Imp commands grey, God commands and below blue

	//             "!        .         .         .         .        !"
	if (!help_rows) {	// the Help window (help.c) has its own headings
		do_char_log(cn,1,"The following commands are available:\n");
		do_char_log(cn,1," \n");
	}
	help_line(cn,1,"#afk <message>         away from keyboard.");
	help_line(cn,1,"#allow <player>        to access your grave.");
	help_line(cn,1,"#armor                 armor tiers and sets.");
	help_line(cn,1,"#belt                  all belts.");
	help_line(cn,1,"#bow                   you'll bow.");
	help_line(cn,1,"#burning               show/hide Burning Hits damage.");
	help_line(cn,1,"#exp                   experience and exp/hour.");
	help_line(cn,1,"#fightback             toggle auto-figtback.");
	help_line(cn,1,"#follow <player>|self  you'll follow player.");
	help_line(cn,1,"#gca                   GC attacks your Alt-selected enemy.");
	help_line(cn,1,"#gold <amount>         get X gold coins.");
	help_line(cn,1,"#silver <amount>       get X silver coins.");
	help_line(cn,1,"#group <player>        group with player.");
	help_line(cn,1,"#gtell <message        tell to your group.");
	help_line(cn,1,"#ignore <player>       ignore that player.");
	help_line(cn,1,"#iignore <player>      ignore normal talk too.");
	help_line(cn,1,"#lag <seconds>         lag control.");
	help_line(cn,1,"#hudfont smooth|classic  HUD text font.");
	help_line(cn,1,"#lowhp <hp>            red glow below <hp>.");
	help_line(cn,1,"#moddedarmor           tiered armor (Magic, Rare..).");
	help_line(cn,1,"#noshout               you won't hear shouts.");
	help_line(cn,1,"#played                time played, created.");
	help_line(cn,1,"#journal               your quests.");
	help_line(cn,1,"#areas                 areas to clear, and how far you are.");
	help_line(cn,1,"#kills                 kill quests, and how far you are.");
	help_line(cn,1,"#quest [n|p2|all]      quests, easiest first; n: details.");
	help_line(cn,1,"#repair                repair all worn gear.");
	help_line(cn,1,"#repairinv             repair backpack gear.");
	help_line(cn,1,"#rank                  your rank and the exp to the next.");
	help_line(cn,1,"#ranks                 every rank and the exp it needs.");
	help_line(cn,1,"#rings                 all rings and gems.");
	help_line(cn,1,"#notell                you won't hear tells.");
	help_line(cn,1,"#seen <player>         when last seen here?.");
	help_line(cn,1,"#shout <text>          to all players.");
	help_line(cn,1,"#skua                  leave purple.");
	help_line(cn,1,"#sort <order>          sort inventory.");
	help_line(cn,1,"#specialarmor          unique armor (Fire, Ice..).");
	help_line(cn,1,"#spellignore           don't attack if spelled.");
	help_line(cn,1,"#tell <player> <text>  tells player text.");
	help_line(cn,1,"#wave                  you'll wave.");
	help_line(cn,1,"#weapon                weapon lists (#sword..).");
	help_line(cn,1,"#who                   see who's online.");
	do_char_log(cn,1," \n");

	if (ch[cn].flags&(CF_POH_LEADER)) {
		help_line(cn,1,"#poh <player>          add player to POH.");
		help_line(cn,1,"#pol <player>          make plr POH leader.");
	}

	do_char_log(cn,1,"Most of the commands are toggles. That is, use the same command again to turn off the effect. You can replace the '#' with '/'.\n");
	do_char_log(cn,1," \n");

	if (ch[cn].flags&(CF_STAFF|CF_IMP|CF_USURP)) {
		do_char_log(cn,2,"Staff Commands:\n");
		do_char_log(cn,2," \n");
		help_line(cn,2,"#announce <message>    broadcast IMPORTANT msg.");
		help_line(cn,2,"#caution <text>        warn the population.");
		help_line(cn,2,"#info <player>         identify player.");
		help_line(cn,2,"#look <player>         look at player.");
		help_line(cn,2,"#stell <text>          tell all staff members.");
		do_char_log(cn,2," \n");
	}

	if (ch[cn].flags&(CF_IMP|CF_USURP)) {
		do_char_log(cn,impf,"Imp Commands:\n");
		do_char_log(cn,impf," \n");
		help_line(cn,impf,"#addban <player>       add plr to ban list.");
		help_line(cn,impf,"#delban <lineno>       del plr from ban list.");
		help_line(cn,impf,"#enemy <NPC><char>     make NPC fight char.");
		help_line(cn,impf,"#enter                 fake enter the game.");
		help_line(cn,impf,"#exit                  return from #USURP.");
		help_line(cn,impf,"#force <char><text>    make him act.");
		//help_line(cn,impf,"#gargoyle              turn self into a garg.");
		help_line(cn,impf,"#give <player>         give the item on your cursor.");
		help_line(cn,impf,"#goto <char>           go to char.");
		help_line(cn,impf,"#goto <x> <y>          goto x,y.");
		help_line(cn,impf,"#goto n|e|s|w <nnn>    goto <nnn> in dir.");
		//help_line(cn,impf,"#grolm                 turn self into a grolm.");
		help_line(cn,impf,"#itell <text>          tell all imps.");
		help_line(cn,impf,"#kick <player>         kick player out.");
		help_line(cn,impf,"#leave                 fake leave the game.");
		help_line(cn,impf,"#listban               show ban list.");
		help_line(cn,impf,"#look <player>         look at player.");
		help_line(cn,impf,"#luck <player> <val>   set players luck.");
		help_line(cn,impf,"#mark <player> <text>  mark a player with notes.");
		help_line(cn,impf,"#name <name> <N.Name>  change chars(npcs) names.");
		help_line(cn,impf,"#nodesc <player>       remove description.");
		help_line(cn,impf,"#nolist <player>       exempt from top 10.");
		help_line(cn,impf,"#nostaff               you won't hear #stell.");
		help_line(cn,impf,"#nowho <player>        not listed in who.");
		help_line(cn,impf,"#npclist <search>      display list of NPCs.");
		help_line(cn,impf,"#raise <player> <exp>  give player exps.");
		help_line(cn,impf,"#recall                go to your recall point.");
		help_line(cn,impf,"#respawn <temp-id>     make npcs id respawn.");
		help_line(cn,impf,"#shutup <player>       make unable to talk.");
		help_line(cn,impf,"#shrines <player>      all Kwai shrines, max sword.");
		help_line(cn,impf,"#slap <player>         slap in face.");
		help_line(cn,impf,"#sprite <player>       change a player's sprite.");
		help_line(cn,impf,"#temple                go to the Temple of Skua.");
		//help_line(cn,impf,"#summon <name> [<rank> [<which>]]");
		help_line(cn,impf,"#thrall <name> [<rank>] clone slave.");
		help_line(cn,impf,"#usurp <ID>            turn self into ID.");
		help_line(cn,impf,"#write [\"title\"] <text>  make a note with your text.");
		do_char_log(cn,impf," \n");
	}
	if (ch[cn].flags&(CF_GOD)) {
		do_char_log(cn,3,"God Commands:\n");
		do_char_log(cn,3," \n");
		help_line(cn,3,"#create <item template> creating items.");
		help_line(cn,3,"#godshop <category>     free shop of every item.");
		help_line(cn,3,"#setrecall <player> <x> <y>|here|default  recall point.");
		help_line(cn,3,"#ggold <player> <gold> [silver] give money.");
		help_line(cn,3,"#light                  recompute all lighting.");
		help_line(cn,3,"#lower <player> <exp>   take exp away.");
		help_line(cn,3,"#skill <player> <skill> <value>  set a skill.");
		help_line(cn,3,"#god <player>           make player a God.");
		help_line(cn,3,"#prestige <player> [n]  prestige level (+look).");
		help_line(cn,3,"#imp <player> <amount>  make player an Imp.");
		help_line(cn,3,"#perase <player>        total player erase.");
		help_line(cn,3,"#pol <player>           make player POH leader.");
		//help_line(cn,3,"#race <player> <temp>   new race for a player(avoid).");
		help_line(cn,3,"#send <player> <target>  teleport player to target.");
		help_line(cn,3,"#soullevel <level>      soulstone of that level.");
		help_line(cn,3,"#staff <player>         make a player staffer.");
		help_line(cn,3,"#summon <name> [<rank> [<which>]]");
		help_line(cn,3,"#tavern                 log off quickly.");
		help_line(cn,3,"#tier <1-3> <level> [f|m|c|u] [h|a]  tier helmet/armor.");
		help_line(cn,3,"#tile [x y]             what is on a tile (mouse).");
		help_line(cn,3,"#upstone <level>        upgrade stone of that level.");
		do_char_log(cn,3," \n");
	}

	if (ch[cn].flags&(CF_GREATERGOD)) {
		do_char_log(cn,3,"Greater God Commands:\n");
		do_char_log(cn,3," \n");
                help_line(cn,3,"#greatergod <player>    make player a G-God.");
                help_line(cn,3,"#lookinv <player>       look for items.");
		help_line(cn,3,"#lookdepot <player>     look for items.");
		help_line(cn,3,"#lookequip <player>     look for items.");
		help_line(cn,3,"#steal <player> <item>  Steal item from player.");

		do_char_log(cn,3," \n");
	}
}

void do_afk(int cn, char *msg)
{
        if (ch[cn].data[CHD_AFK]) {
                do_char_log(cn,1,"Back.\n");
                ch[cn].data[CHD_AFK]=0;
        } else {
                ch[cn].data[CHD_AFK]=1;
                if (msg != NULL) {
                        do_char_log(cn,1,"Away. Use #afk again to show you're back. Message:\n");
                        sprintf(ch[cn].text[0], "%-.48s", msg);
                        do_char_log(cn,3,"  \"%s\"\n", ch[cn].text[0]);
                } else {
                        do_char_log(cn,1,"Away. Use #afk again to show you're back.\n");
                        ch[cn].text[0][0] = '\0';
                }
        }
}

void do_mark(int cn,int co,char *msg)
{
        if (!IS_SANEPLAYER(co)) {
                do_char_log(cn,0,"That's not a player\n");
                return;
        }

        if (!msg) {
                do_char_log(cn,1,"Removed mark \"%s\" from %s\n",
                        ch[co].text[3],ch[co].name);
                ch[co].text[3][0]=0;
                return;
        } else {
                strncpy(ch[co].text[3],msg,159); ch[co].text[3][159]=0;
                do_char_log(cn,1,"Marked %s with \"%s\"\n",ch[co].name,ch[co].text[3]);
                return;
        }
}

void do_allow(int cn, int co)
{
        ch[cn].data[CHD_ALLOW] = co;
        if (co) {
                do_char_log(cn, 0, "%s is now allowed to access your grave.\n", ch[co].name);
        } else {
                do_char_log(cn, 0, "Nobody may now access your grave.\n");
        }
}

int isgroup(int cn,int co)
{
        int n;

        for (n=1; n<10; n++)
                if (ch[cn].data[n]==co) return 1;

        return 0;
}

void do_group(int cn,char *name)
{
        int n,co,tmp,allow;

        if (name[0]==0) {
                do_char_log(cn,1,"Your group consists of:\n");
                do_char_log(cn,1,"%-15.15s %d/%dH, %d/%dE, %d/%dM\n",
                        ch[cn].name,
                        (ch[cn].a_hp+500)/1000,
                        ch[cn].hp[5],
                        (ch[cn].a_end+500)/1000,
                        ch[cn].end[5],
                        (ch[cn].a_mana+500)/1000,
                        ch[cn].mana[5]);
                for (n=1; n<10; n++) {
                        if ((co=ch[cn].data[n])==0) continue;
                        if (isgroup(co,cn)) {
                                do_char_log(cn,1,"%-15.15s %d/%dH, %d/%dE, %d/%dM\n",
                                ch[co].name,
                                (ch[co].a_hp+500)/1000,
                                ch[co].hp[5],
                                (ch[co].a_end+500)/1000,
                                ch[co].end[5],
                                (ch[co].a_mana+500)/1000,
                                ch[co].mana[5]);
                        } else {
                                do_char_log(cn,1,"%-15.15s (not acknowledged)\n",
                                        ch[co].name);
                        }
                }
        } else {
                co=do_lookup_char(name);
                if (co==0) {
                        do_char_log(cn,0,"Sorry, I cannot find \"%s\".\n",name);
                        return;
                }
                if (co==cn) {
                        do_char_log(cn,0,"You're automatically part of your own group.\n");
                        return;
                }
                if (!(ch[co].flags&(CF_PLAYER))) {
                        do_char_log(cn,0,"Sorry, %s is not a player.\n",name);
                        return;
                }
                if (ch[co].used!=USE_ACTIVE || (IS_INVISIBLE(co) && (invis_level(cn) < invis_level(co)))) {
                        do_char_log(cn,0,"Sorry, %s seems not to be online.\n",name);
                        for (n=1; n<10; n++) {
                                if (ch[cn].data[n]==co) {
                                        do_char_log(cn,0,"Inactive player removed from your group.\n");
                                        ch[cn].data[n]=0;
                                }
                        }
                        return;
                }
                for (n=1; n<10; n++) {
                        if (ch[cn].data[n]==co) {
                                ch[cn].data[n]=0;
                                do_char_log(cn,1,"%s removed from your group.\n",ch[co].name);
                                do_char_log(co,0,"You are no longer part of %s's group.\n",ch[cn].name);
                                return;
                        }
                }

                switch(max(points2rank(ch[cn].points_tot),points2rank(ch[co].points_tot))) {
			case 21:	allow=4; break;
			case 22:	allow=5; break;
			case 23:	allow=6; break;
			default:	allow=3; break;
		}

                if (abs(tmp=rankdiff(cn,co))>allow) {
                        do_char_log(cn,0,"Sorry, you cannot group with %s; he is %d ranks %s you. Maximum distance is %d.\n",
                                ch[co].name,abs(tmp),tmp>0 ? "above" : "below",allow);
                        return;
                }


                for (n=1; n<10; n++) {
                        if (ch[cn].data[n]==0) {
                                ch[cn].data[n]=co;
                                do_char_log(cn,1,"%s added to your group.\n",ch[co].name);
                                do_char_log(co,0,"You are now part of %s's group.\n",ch[cn].name);

                                if (isgroup(co,cn)) {
                                        do_char_log(cn,1,"Two way group established.\n");
                                        do_char_log(co,1,"Two way group established.\n");
                                } else {
                                        do_char_log(co,0,"Use \"#group %s\" to add her/him to your group.\n",ch[cn].name);
                                }
                                return;
                        }
                }
                do_char_log(cn,0,"Sorry, I can only handle ten group members.\n");
        }
}

void do_ignore(int cn,char *name,int flag)
{
        int n,co,tmp;

        if (!flag) tmp=30; else tmp=50;

        if (name[0]==0) {
                do_char_log(cn,1,"Your ignore group consists of:\n");
                for (n=tmp; n<tmp+10; n++) {
                        if ((co=ch[cn].data[n])==0) continue;
                        do_char_log(cn,1,"%15.15s\n",
                        ch[co].name);
                }
        } else {
                co=do_lookup_char(name);
                if (co==0) {
                        do_char_log(cn,0,"Sorry, I cannot find \"%s\".\n",name);
                        return;
                }
                if (co==cn) {
                        do_char_log(cn,0,"Ignoring yourself won't do you much good.\n");
                        return;
                }
                for (n=tmp; n<tmp+10; n++) {
                        if (ch[cn].data[n]==co) {
                                ch[cn].data[n]=0;
                                do_char_log(cn,1,"%s removed from your ignore group.\n",ch[co].name);
                                return;
                        }
                }
		if (!(ch[co].flags&(CF_PLAYER))) {
                        do_char_log(cn,0,"Sorry, %s is not a player.\n",name);
                        return;
                }
                for (n=tmp; n<tmp+10; n++) {
                        if (ch[cn].data[n]==0) {
                                ch[cn].data[n]=co;
                                do_char_log(cn,1,"%s added to your ignore group.\n",ch[co].name);
                                return;
                        }
                }
                do_char_log(cn,0,"Sorry, I can only handle ten ignore group members.\n");
        }
}

void do_follow(int cn,char *name)
{
        int co;

        if (name[0]==0) {
                if ((co=ch[cn].data[10])!=0)
                        do_char_log(cn,1,"You're following %s; type '#follow self' to stop.\n",ch[co].name);
                else
                        do_char_log(cn,1,"You're not following anyone.\n");
                return;
        }
        co=do_lookup_char_self(name, cn);
        if (!co) {
                do_char_log(cn,0,"Sorry, I cannot find %s.\n",name);
                return;
        }
        if (co==cn) {
                do_char_log(cn,1,"Now following no one.\n");
                ch[cn].data[10]=0;
                ch[cn].goto_x=0;
                return;
        }
        /* CS, 991127: No #FOLLOW of invisible Imps */
        if (ch[co].flags&(CF_INVISIBLE|CF_NOWHO) &&
            invis_level(co) > invis_level(cn)) {
                do_char_log(cn,0,"Sorry, I cannot find %s.\n",name);
                return;
        }
        ch[cn].data[10]=co;
        do_char_log(cn,1,"Now following %s.\n",ch[co].name);
}

void do_burning(int cn)	// #burning: show / hide the Burning Hits total when a monster dies
{
        ch[cn].flags^=CF_NOBURNMSG;
        if (ch[cn].flags&CF_NOBURNMSG) do_char_log(cn,1,"Burning Hits damage will not be shown.\n");
        else do_char_log(cn,1,"Burning Hits damage will be shown when a monster dies (Fire set, 6 pieces).\n");
}

void do_fightback(int cn)
{
        if (ch[cn].data[11]) {
                ch[cn].data[11]=0;
                do_char_log(cn,1,"Auto-Fightback enabled.\n");
        } else {
                ch[cn].data[11]=1;
                do_char_log(cn,1,"Auto-Fightback disabled.\n");
        }
}

void do_deposit(int cn,int g,int s)
{
        int m, v;

        m=ch[cn].x+ch[cn].y*MAPX;
        if (!(map[m].flags&MF_BANK)) {
                do_char_log(cn,0,"Sorry, deposit works only in banks.\n");
                return;
        }
        v = 100 * g + s;
        // DB: very large numbers map to negative signed integers - so this might be confusing as well
        if (v < 0) {
                do_char_log(cn,0,"If you want to withdraw money, then say so!\n");
                return;
        }
        if (v>ch[cn].gold) {
                do_char_log(cn,0,"Sorry, you don't have that much money.\n");
                return;
        }
        ch[cn].gold-=v;
        ch[cn].data[13]+=v;

	do_update_char(cn);

        do_char_log(cn,1,"You deposited %dG %dS; your new balance is %dG %dS.\n",
                    v/100,v%100,ch[cn].data[13]/100,ch[cn].data[13]%100);
}

void do_withdraw(int cn,int g,int s)
{
        int m, v;

        m=ch[cn].x+ch[cn].y*MAPX;
        if (!(map[m].flags&MF_BANK)) {
                do_char_log(cn,0,"Sorry, withdraw works only in banks.\n");
                return;
        }
        v = 100*g + s;

        if (v < 0) {
                do_char_log(cn,0,"If you want to deposit money, then say so!\n");
                return;
        }
        if (v>ch[cn].data[13] || v<0) {
                do_char_log(cn,0,"Sorry, you don't have that much money in the bank.\n");
                return;
        }
        ch[cn].gold+=v;
        ch[cn].data[13]-=v;

	do_update_char(cn);

        do_char_log(cn,1,"You withdraw %dG %dS; your new balance is %dG %dS.\n",
                    v/100,v%100,ch[cn].data[13]/100,ch[cn].data[13]%100);
}

int get_depot_cost(int cn)
{
        int n,in,tmp=0;

        for (n=0; n<62; n++)
                if ((in=ch[cn].depot[n])!=0)
                        tmp+=do_depot_cost(in);

        return tmp;
}

void do_balance(int cn)
{
        int m,tmp;

        m=ch[cn].x+ch[cn].y*MAPX;
        if (!(map[m].flags&MF_BANK)) {
                do_char_log(cn,0,"Sorry, balance works only in banks.\n");
                return;
        }
        do_char_log(cn,1,"Your balance is %dG %dS.\n",ch[cn].data[13]/100,ch[cn].data[13]%100);

        tmp=get_depot_cost(cn);

        if (tmp)
                do_char_log(cn,1,"The rent for your depot is %dG %dS per Astonian day or %dG %dS per Earth day.\n",
                        tmp/100,tmp%100,(tmp*18)/100,(tmp*18)%100);

        if (ch[cn].depot_sold) {
                do_char_log(cn,1,"The bank sold %d items from your depot to cover the costs.\n",ch[cn].depot_sold);
                ch[cn].depot_sold=0;
        }

        if (ch[cn].depot_cost) {
                do_char_log(cn,1,"%dG %dS were deducted from your bank account as rent for your depot.\n",
                        ch[cn].depot_cost/100,ch[cn].depot_cost%100);
                ch[cn].depot_cost=0;
        }
}

static char *order=NULL;

int qsort_proc(const void *a,const void *b)
{
        int in,in2;
        char *o;

        in=*((int*)a);
        in2=*((int*)b);

        if (!in && !in2) return 0;

        if (in && !in2) return -1;
        if (!in && in2) return 1;

        for (o=order; *o; o++) {
                switch(*o) {
                        case 'w':       if ((it[in].flags&IF_WEAPON) && !(it[in2].flags&IF_WEAPON)) return -1;
                                        if (!(it[in].flags&IF_WEAPON) && (it[in2].flags&IF_WEAPON)) return 1;
                                        break;

                        case 'a':       if ((it[in].flags&IF_ARMOR) && !(it[in2].flags&IF_ARMOR)) return -1;
                                        if (!(it[in].flags&IF_ARMOR) && (it[in2].flags&IF_ARMOR)) return 1;
                                        break;

                        case 'p':       if ((it[in].flags&IF_USEDESTROY) && !(it[in2].flags&IF_USEDESTROY)) return -1;
                                        if (!(it[in].flags&IF_USEDESTROY) && (it[in2].flags&IF_USEDESTROY)) return 1;
                                        break;

                        case 'h':       if (it[in].hp[0]>it[in2].hp[0]) return -1;
                                        if (it[in].hp[0]<it[in2].hp[0]) return 1;
                                        break;

                        case 'e':       if (it[in].end[0]>it[in2].end[0]) return -1;
                                        if (it[in].end[0]<it[in2].end[0]) return 1;
                                        break;

                        case 'm':       if (it[in].mana[0]>it[in2].mana[0]) return -1;
                                        if (it[in].mana[0]<it[in2].mana[0]) return 1;
                                        break;

                        case 'v':       if (it[in].value>it[in2].value) return -1;
                                        if (it[in].value<it[in2].value) return 1;
                                        break;

                        default:        break;

                }
        }

        // fall back to sort by value
        if (it[in].value>it[in2].value) return -1;
        if (it[in].value<it[in2].value) return 1;

        if (it[in].temp>it[in2].temp) return 1;
        if (it[in].temp<it[in2].temp) return -1;

        return 0;
}

void do_sort(int cn,char *arg)
{
	if (IS_BUILDING(cn)) {
		do_char_log(cn,1,"Not in build-mode, dude.");
		return;
	}
	
        order=arg;

        {
                unsigned int all[INVSLOTS]; int n;
                for (n=0; n<INVSLOTS; n++) all[n]=INV(cn,n);
                qsort(all,INVSLOTS,sizeof(int),qsort_proc);
                for (n=0; n<INVSLOTS; n++) INV(cn,n)=all[n];
        }

	do_update_char(cn);

}

void do_depot(int cn)
{
        do_char_log(cn,1,"This is your bank depot. You can store up to 62 items here. But you have to pay a rent for each item.\n");
        do_look_depot(cn,cn);
}

void do_lag(int cn,int lag)
{
        if (lag==0) {
                do_char_log(cn,1,"Lag control turned off (was at %d).\n",ch[cn].data[19]/TICKS);
                ch[cn].data[19]=0;
                return;
        }
        if (lag>20 || lag<3) {
                do_char_log(cn,1,"Lag control needs a value between 3 and 20. Use 0 to turn it off.\n");
                return;
        }
        ch[cn].data[19]=lag*TICKS;
        do_char_log(cn,1,"Lag control will turn you to stone if lag exceeds %d seconds.\n",lag);
}

void do_god_give(int cn,int co)
{
        int in;

        in=ch[cn].citem;

        if (!in) {
                do_char_log(cn,0,"You have nothing under your mouse cursor!\n");
                return;
        }

        if (!god_give_char(in,co)) {
                do_char_log(cn,1,"god_give_char() returned error.\n");
                return;
        }
        do_char_log(cn,1,"%s given to %s.\n", it[in].name, ch[co].name);
	chlog(cn,"IMP: Gave %s (t=%d) to %s (%d)",it[in].name,in,ch[co].name,co);
        ch[cn].citem=0;
}

/* #silver <amount>: like #gold, in silver coins (100 = 1 gold), for small amounts */
void do_silver(int cn,int val)
{
        if (ch[cn].citem) {
                do_char_log(cn,0,"Please remove the item from your mouse cursor first.\n");
                return;
        }
        if (val<1) {
                do_char_log(cn,0,"That's not very much, is it?\n");
                return;
        }
        if (val>ch[cn].gold) {
                do_char_log(cn,0,"You don't have that much money!\n");
                return;
        }
        ch[cn].gold-=val;
        ch[cn].citem=0x80000000|val;
	do_update_char(cn);
}

void do_gold(int cn,int val)
{
        if (ch[cn].citem) {
                do_char_log(cn,0,"Please remove the item from your mouse cursor first.\n");
                return;
        }
        if (val<1) {
                do_char_log(cn,0,"That's not very much, is it?\n");
                return;
        }
        val*=100;
        if (val>ch[cn].gold || val<0) {
                do_char_log(cn,0,"You don't have that much gold!\n");
                return;
        }

        ch[cn].gold-=val;
        ch[cn].citem=0x80000000|val;

	do_update_char(cn);

        do_char_log(cn,1,"You take %dG from your purse.\n",val/100);
}

void do_emote(int cn,char *text)
{
        if (!text) return;

        if (strchr(text,'%')) return;

        if (ch[cn].flags&CF_SHUTUP) {
                do_char_log(cn,0,"You feel guilty.\n");
                chlog(cn,"emote: feels guilty (%s)",text);
	} else if (ch[cn].flags&CF_INVISIBLE) { // JC: 091200: added anonymous emote
                do_area_log(0,0,ch[cn].x,ch[cn].y,2,"Somebody %s.\n",text);
                chlog(cn,"emote(inv): %s",text);

        } else {
                do_area_log(0,0,ch[cn].x,ch[cn].y,2,"%s %s.\n",ch[cn].name,text);
                chlog(cn,"emote: %s",text);
        }
}

/*	added by SoulHunter 01.05.2000	*/
void do_create_note(int cn, char *text)
{
        int m, tmp=132;                         // empty parchment template = 132

        if (!text) return;                      // we wont create 'note' if we havent any text
        if (strlen(text) >= 199) return;        // we wont create it if text is larger
                                                // than size of description (200)

        chlog(cn, "created note: %s.", text);

        for (m=0; m<INVSLOTS; m++) { // looking for free space in inventory
                if (INV(cn,m)==0) {
                        tmp = god_create_item(tmp); // creating from template 132
                        if (tmp) { // successful
                                it[tmp].temp = 0;       // clear template
                                strcpy(&it[tmp].description[0], text); // copy new description
                                it[tmp].flags|=IF_NOEXPIRE;
                                it[tmp].carried=cn; // carried by <cn>
                                INV(cn,m)=tmp; // item is in inventory
                        }
			
			do_update_char(cn);
                        return;
                }
        }
        // failed to find free space
        do_char_log(cn,0,"You failed to create a note. Inventory is full!\n");
        return;
}
/* --SH end */

int dbatoi_self(int cn, char *text)
{
        if (!text) return cn;
        if (!*text) return cn;  // no text means self - easier to do here
        if (isdigit(*text)) return atoi(text);
        else return do_lookup_char_self(text, cn);
}

int dbatoi(char *text)
{
        if (!text) return 0;
        if (isdigit(*text)) return atoi(text);
        else return do_lookup_char(text);
}

void do_become_purple(int cn)
{
        if (globs->ticker-ch[cn].data[67]<TICKS*60 && !(ch[cn].kindred&KIN_PURPLE)) {
                do_char_log(cn,0," \n");
                do_char_log(cn,0,"You feel a god leave you. You feel alone. Scared. Unprotected.\n");
                do_char_log(cn,0," \n");
                do_char_log(cn,0,"Another presence enters your mind. You feel hate. Lust. Rage. A Purple Cloud engulfs you.\n");
                do_char_log(cn,0," \n");
                do_char_log(cn,0,"\"THE GOD OF THE PURPLE WELCOMES YOU, MORTAL! MAY YOU BE A GOOD SLAVE!\"\n");
                do_char_log(cn,0," \n");
                do_char_log(cn,2,"Player killing flag set. May you enjoy the killing.\n");
                do_char_log(cn,0," \n");
                ch[cn].kindred|=KIN_PURPLE;
                ch[cn].temple_x=PURPLE_RECALL_X;
                ch[cn].temple_y=PURPLE_RECALL_Y;

		do_update_char(cn);

		chlog(cn,"Converted to purple.");

                fx_add_effect(5,0,ch[cn].x,ch[cn].y,0);
        } else {
                do_char_log(cn,0,"Hmm. Nothing happened.\n");
        }
}

void do_stat(int cn)
{
       do_char_log(cn,2,"items: %d/%d\n",globs->item_cnt,MAXITEM);
       do_char_log(cn,2,"chars: %d/%d\n",globs->character_cnt,MAXCHARS);
       do_char_log(cn,2,"effes: %d/%d\n",globs->effect_cnt,MAXEFFECT);

       do_char_log(cn,2,"newmoon=%d\n",globs->newmoon);
       do_char_log(cn,2,"fullmoon=%d\n",globs->fullmoon);
       do_char_log(cn,2,"mdday=%d (%%28=%d)\n",globs->mdday,globs->mdday%28);

       do_char_log(cn,2,"mayhem=%s, looting=%s, close=%s, cap=%s, speedy=%s\n",
		globs->flags&GF_MAYHEM ? "yes" : "no",
		globs->flags&GF_LOOTING ? "yes" : "no",
		globs->flags&GF_CLOSEENEMY ? "yes" : "no",
		globs->flags&GF_CAP ? "yes" : "no",
		globs->flags&GF_SPEEDY ? "yes" : "no");
}

void do_enter(int cn)
{
        ch[cn].flags&=~(CF_NOWHO|CF_INVISIBLE);
        do_announce(cn, 0, "%s entered the game.\n", ch[cn].name);
}

void do_leave(int cn)
{
        do_announce(cn, 0, "%s left the game.\n", ch[cn].name);
        ch[cn].flags|=(CF_NOWHO|CF_INVISIBLE);
}

void do_npclist(int cn,char *name)
{
        int n,foundalive=0,foundtemp=0;

        if (!name) {
                do_char_log(cn,0,"Gimme a name to work with, dude!\n");
                return;
        }
        if (strlen(name)<3 || strlen(name)>35) {
                do_char_log(cn,0,"What kind of name is that, dude?\n");
                return;
        }

        for (n=1; n<MAXCHARS; n++) {
                if (!ch[n].used) continue;
                if (ch[n].flags&CF_PLAYER) continue;
                if (!strstr(ch[n].name,name)) continue;

                foundalive++;

                do_char_log(cn,1,"C%4d %-20.20s %.20s\n",
                        n,ch[n].name,ch[n].description);
        }
        for (n=1; n<MAXTCHARS; n++) {
                if (!ch_temp[n].used) continue;
                if (ch_temp[n].flags&CF_PLAYER) continue;
                if (!strstr(ch_temp[n].name,name)) continue;

                foundtemp++;

                do_char_log(cn,1,"T%4d %-20.20s %.20s\n",
                        n,ch_temp[n].name,ch_temp[n].description);
        }

        if (foundalive || foundtemp) do_char_log(cn,1," \n");
        do_char_log(cn,1,"%d characters, %d templates by that name\n",foundalive,foundtemp);
}

void do_respawn(int cn,int co)
{
        if (co<1 || co>=MAXTCHARS) {
                do_char_log(cn,0,"That template number is a bit strange, don't you think so, dude?\n");
                return;
        }
        globs->reset_char=co;
}

void do_list_net(int cn,int co)
{
    int n;

    do_char_log(cn,1,"%s is know to log on from the following addresses:\n",ch[co].name);

    for (n=80; n<90; n++)
	do_char_log(cn,1,"%d.%d.%d.%d\n",ch[co].data[n]&255,(ch[co].data[n]>>8)&255,(ch[co].data[n]>>16)&255,(ch[co].data[n]>>24)&255);
}

void do_list_all_flagged(int cn,unsigned long long flag)
{
    int n;

    for (n=1; n<MAXCHARS; n++) {
	if (!ch[n].used || !IS_PLAYER(n) || !(ch[n].flags&flag)) continue;
	do_char_log(cn,1,"%04d %s\n",n,ch[n].name);
    }
}

void do_make_soulstone(int cn,int cexp)
{
	int in,rank;

	in=god_create_item(1146);
        if (in) {
                rank=points2rank(cexp);
        	
        	sprintf(it[in].name,"Soulstone");
        	sprintf(it[in].reference,"soulstone");
        	sprintf(it[in].description,"Level %d soulstone, holding %d exp.",rank,cexp);
        	
        	it[in].data[0]=rank;
        	it[in].data[1]=cexp;
        	it[in].temp=0;
        	it[in].driver=68;
        	
        	god_give_char(in,cn);
        }
}

void do_become_skua(int cn)
{
        int days;

	if (!(ch[cn].kindred&KIN_PURPLE)) {
		do_char_log(cn,0,"Hmm. Nothing happened.\n");
		return;
	} else {
	        days = (globs->ticker - ch[cn].data[CHD_ATTACKTIME]) / (60 * TICKS) / 60 / 24;
		if (days < 30) {
			do_char_log(cn,0,"You have %u days of penance left.\n",30-days);
			return;
		}

                do_char_log(cn,0," \n");
                do_char_log(cn,0,"You feel the presence of a god again. You feel protected.  Your desire to kill subsides.\n");
                do_char_log(cn,0," \n");
                do_char_log(cn,0,"\"THE GOD SKUA WELCOMES YOU, MORTAL! YOUR BONDS OF SLAVERY ARE BROKEN!\"\n");
                do_char_log(cn,0," \n");
                do_char_log(cn,2,"Player killing flag cleared.\n");
                do_char_log(cn,0," \n");

		ch[cn].kindred&=~KIN_PURPLE;
		ch[cn].data[CHD_ATTACKTIME] = 0;
                ch[cn].data[CHD_ATTACKVICT] = 0;
		ch[cn].temple_x=512;
                ch[cn].temple_y=512;
                chlog(cn,"Converted to skua. (%u days elapsed)", days);
                fx_add_effect(5,0,ch[cn].x,ch[cn].y,0);
	}
}

/* ---- information commands: #armor #weapon #sword #dagger #twohand #axe
 *      #specialw #belt #specialarmor #moddedarmor #rings
 * The numbers are read from the item templates (it_temp), so the tables stay
 * correct if a template is changed. The chat is 64 characters wide.
 */
static char *info_attr[5]={"Braveness","Willpower","Intuition","Agility","Strength"};
static char *info_at2[5]={"BR","WI","IN","AG","ST"};

static void info_tier(int t,char *out)	// first word of the template name ("Bronze Sword" -> "Bronze")
{
	int n;
	for (n=0; it_temp[t].name[n] && it_temp[t].name[n]!=' ' && n<15; n++) out[n]=it_temp[t].name[n];
	out[n]=0;
}

static void info_n(char *out,int v);

static void info_num(char *out,int v)	// right aligned 3 wide, '.' for 0
{
	if (v) sprintf(out,"%3d",v);
	else strcpy(out,"  .");
}

/* MyV2 (Dec 8): the Help window's item cards (help.c kinds 5 and 6): the picture and the needs / gives lines of
 * template t, sent before its row's cells */
static void help_item_stats(int t)
{
	static char *pool[3]={"Hitpoints","Endurance","Mana"};
	char v[40],lab[80];
	int k,act=(it_temp[t].flags&IF_USEACTIVATE)!=0;
	int hem[3][3];

	for (k=0; k<3; k++) { hem[0][k]=it_temp[t].hp[k]; hem[1][k]=it_temp[t].end[k]; hem[2][k]=it_temp[t].mana[k]; }
	for (k=0; k<5; k++) if (it_temp[t].attrib[k][2]>1) { sprintf(v,"%d",it_temp[t].attrib[k][2]); help_stat(0,1,info_attr[k],v); }
	for (k=0; k<3; k++) if (hem[k][2]>1) { sprintf(v,"%d",hem[k][2]); help_stat(0,1,pool[k],v); }
	for (k=0; k<SKILLS; k++) if (it_temp[t].skill[k][2]>1 && skilltab[k].name[0]) { sprintf(v,"%d",it_temp[t].skill[k][2]); help_stat(0,1,skilltab[k].name,v); }
	if (it_temp[t].min_rank>0) help_stat(0,1,"Rank",rank_name[(int)it_temp[t].min_rank]);

	if (it_temp[t].weapon[0]) { sprintf(v,"%d",it_temp[t].weapon[0]); help_stat(1,2,"Weapon value",v); }
	if (it_temp[t].armor[0]) { sprintf(v,"%d",it_temp[t].armor[0]); help_stat(1,2,"Armor value",v); }
	for (k=0; k<5; k++) if (it_temp[t].attrib[k][0]) { sprintf(v,"%+d",it_temp[t].attrib[k][0]); help_stat(1,2,info_attr[k],v); }
	for (k=0; k<3; k++) if (hem[k][0]) { sprintf(v,"%+d",hem[k][0]); help_stat(1,2,pool[k],v); }
	for (k=0; k<SKILLS; k++) if (it_temp[t].skill[k][0] && skilltab[k].name[0]) { sprintf(v,"%+d",it_temp[t].skill[k][0]); help_stat(1,2,skilltab[k].name,v); }
	for (k=0; k<STATS; k++) if (IT_STAT(&it_temp[t],k,0)) { sprintf(v,STAT_PCT(k) ? "%+d%%" : "%+d",IT_STAT(&it_temp[t],k,0)); help_stat(1,2,stat_name[k],v); }
	if (it_temp[t].light[0]>0) { sprintf(v,"%d",it_temp[t].light[0]); help_stat(1,2,"Light",v); }
	if (!act) return;
	for (k=0; k<5; k++) if (it_temp[t].attrib[k][1]) { snprintf(lab,sizeof(lab),"%s while used",info_attr[k]); sprintf(v,"%+d",it_temp[t].attrib[k][1]); help_stat(1,3,lab,v); }
	for (k=0; k<MAXSKILL && k<50; k++) if (it_temp[t].skill[k][1] && skilltab[k].name[0]) { snprintf(lab,sizeof(lab),"%s while used",skilltab[k].name); sprintf(v,"%+d",it_temp[t].skill[k][1]); help_stat(1,3,lab,v); }
}

void help_item(int t)
{
	help_picture(0,it_temp[t].sprite[0],"","");
	help_item_stats(t);
}

/* the six pieces of a set (body armor template body), one a slot, same armor value, the lowest template number first:
 * "Bronze Helmet" ... (the same first word) or "Helmet of Fire" ... (the same " of ..." ending; the Ice set's sleeves
 * are "Gloves of Ice"). Sends their pictures and returns how many were found. */
static int help_armor_pieces(int body)
{
	static int place[6]={PL_HEAD,PL_CLOAK,PL_BODY,PL_ARMS,PL_LEGS,PL_FEET};
	static char *piece[6]={"Helmet","Cloak","Armor","Sleeves","Leggings","Boots"};
	char metal[16],v[16];
	const char *of=strstr(it_temp[body].name," of "),*name;
	int p,t,len,nlen,found,count=0;

	for (len=0; it_temp[body].name[len] && it_temp[body].name[len]!=' ' && len<15; len++) metal[len]=it_temp[body].name[len];
	metal[len]=0;
	sprintf(v,"AV %d",it_temp[body].armor[0]);
	for (p=0; p<6; p++) {
		found=place[p]==PL_BODY ? body : 0;
		for (t=1; !found && t<MAXTITEM; t++) {
			if (it_temp[t].used==USE_EMPTY || !(it_temp[t].placement&place[p]) || it_temp[t].armor[0]!=it_temp[body].armor[0]) continue;
			name=it_temp[t].name; nlen=strlen(name);
			if (of ? (nlen>(int)strlen(of) && !strcmp(name+nlen-strlen(of),of) && strstr(name," of ")==name+nlen-strlen(of))
			       : (!strncmp(name,metal,len) && name[len]==' ')) found=t;
		}
		if (found) { help_picture(p,it_temp[found].sprite[0],piece[p],v); count++; }
	}
	return count;
}

static void help_full_set(int body,int count)
{
	char label[40],v[16];
	sprintf(v,"AV %d",it_temp[body].armor[0]*count);
	snprintf(label,sizeof(label),"Full set, all %d pieces",count);
	help_stat(1,2,label,v);
}

/* an Armor page tier: its six pieces, what the tier needs and the full set's armor value */
static void help_armor_set(int body)
{
	char v[16];
	int count=help_armor_pieces(body);

	if (it_temp[body].attrib[AT_AGIL][2]>1) { sprintf(v,"%d",it_temp[body].attrib[AT_AGIL][2]); help_stat(0,1,"Agility",v); }
	if (it_temp[body].attrib[AT_STREN][2]>1) { sprintf(v,"%d",it_temp[body].attrib[AT_STREN][2]); help_stat(0,1,"Strength",v); }
	help_full_set(body,count);
}

void do_info_armor(int cn)
{
	static int tiers[]={42,53,59,65,71,982,76,95};	// body armor of each tier
	int n,t;
	char tier[16];

	if (!help_rows) {
		do_char_log(cn,1,"Now listing armor:\n");
		do_char_log(cn,1," \n");
		do_char_log(cn,1," Armor     |  Needs   | AV per | Full set\n");
		do_char_log(cn,1," Tier      | AGL  STR |  piece |   (x6)\n");
		do_char_log(cn,1,"-----------+----------+--------+---------\n");
	}
	for (n=0; n<(int)(sizeof(tiers)/sizeof(int)); n++) {
		t=tiers[n];
		if (it_temp[t].used==USE_EMPTY) continue;
		info_tier(t,tier);
		if (help_rows) {	// the Help window's Armor page (help.c)
			char ag[8],st[8],av[8],set[8]; const char *c[5]={tier,ag,st,av,set};
			info_n(ag,it_temp[t].attrib[AT_AGIL][2]); info_n(st,it_temp[t].attrib[AT_STREN][2]);
			sprintf(av,"%d",it_temp[t].armor[0]); sprintf(set,"%d",it_temp[t].armor[0]*6);
			help_armor_set(t);
			help_cells(1,5,c);
			continue;
		}
		do_char_log(cn,1," %-9s | %3d  %3d |   %3d  |   %3d\n",tier,
			it_temp[t].attrib[AT_AGIL][2],it_temp[t].attrib[AT_STREN][2],it_temp[t].armor[0],it_temp[t].armor[0]*6);
	}
	do_char_log(cn,1," \n");
	do_char_log(cn,2,"* Helmet, cloak, armor, sleeves, leggings and boots of a tier all give the same armor value.\n");
	if (help_rows) return;
	do_char_log(cn,1," \n");
	do_char_log(cn,2,"* #specialarmor lists unique armor (Fire, Ice, ...).\n");
	do_char_log(cn,2,"* #moddedarmor explains tiered armor (Magic, Rare, Epic, Legendary).\n");
}

static void info_weapon_table(int cn,char *what,char *skill,int sk,int *t,int cnt)
{
	int n;
	char tier[16];

	if (help_rows) {	// the Help window's Weapons page (help.c): a section of the one table
		char ag[8],st[8],sv[8],wv[8]; const char *c[5]={NULL,ag,st,sv,wv};
		do_char_log(cn,1,"%c%s:\n",toupper(what[0]),what+1);
		for (n=0; n<cnt; n++) {
			if (it_temp[t[n]].used==USE_EMPTY) continue;
			c[0]=it_temp[t[n]].name;
			info_n(ag,it_temp[t[n]].attrib[AT_AGIL][2]); info_n(st,it_temp[t[n]].attrib[AT_STREN][2]);
			info_n(sv,it_temp[t[n]].skill[sk][2]); sprintf(wv,"%d",it_temp[t[n]].weapon[0]);
			help_cells(1,5,c);
		}
		return;
	}
	do_char_log(cn,1,"Now listing %s:\n",what);
	do_char_log(cn,1," \n");
	do_char_log(cn,1," Weapon    |     Needs:          | Gives\n");
	do_char_log(cn,1," Tier      |  AGL   STR  %-6s | WV\n",skill);
	do_char_log(cn,1,"-----------+---------------------+------\n");
	for (n=0; n<cnt; n++) {
		if (it_temp[t[n]].used==USE_EMPTY) continue;
		info_tier(t[n],tier);
		do_char_log(cn,1," %-9s |  %3d   %3d  %4d   | %3d\n",tier,
			it_temp[t[n]].attrib[AT_AGIL][2],it_temp[t[n]].attrib[AT_STREN][2],
			it_temp[t[n]].skill[sk][2],it_temp[t[n]].weapon[0]);
	}
	do_char_log(cn,1," \n");
}

static void info_blessed(int cn)
{
	do_char_log(cn,2,"* Skua's, Purple One's, Kwai's and Gorn's versions need the same. Skua's and Purple One's give +5 WV and can be used once for their god's protection (more armor and resistance); Kwai's and Gorn's give +4 WV.\n");
}

static int info_swords[]={31,32,33,34,524},info_daggers[]={27,28,29,30,523},info_twohands[]={35,36,37,38,125};
static int info_greataxes[]={AXE2H_T_BRONZE,AXE2H_T_BRONZE+1,AXE2H_T_BRONZE+2,AXE2H_T_BRONZE+3,AXE2H_T_BRONZE+4},info_axes[]={501,158,502};

void do_info_sword(int cn)
{
	info_weapon_table(cn,"swords","Sword",SK_SWORD,info_swords,5);
	info_blessed(cn);
}

void do_info_dagger(int cn)
{
	info_weapon_table(cn,"daggers","Dagger",SK_DAGGER,info_daggers,5);
	info_blessed(cn);
}

void do_info_twohand(int cn)
{
	info_weapon_table(cn,"two-handed swords","2Hand",SK_TWOHAND,info_twohands,5);
	info_blessed(cn);
	{ int c=wp2h_chance(cn,0); do_char_log(cn,2,"* Two-handed swords take both hands: no shield. Parry: while you wield one, you parry some of the blows that would hit you, except from behind: %d%% to %d%%, more with Agility (you: %d.%d%%).\n",WP2H_MIN/10,WP2H_MAX/10,c/10,c%10); }
}

void do_info_greataxe(int cn)
{
	info_weapon_table(cn,"greataxes","GrAxe",SK_AXE2H,info_greataxes,5);
	{ int c=wp2h_chance(cn,1); do_char_log(cn,2,"* Greataxes take both hands: no shield. Critical hits: some of your hits do 2.5 times the damage, after armor: %d%% to %d%%, more with Strength (you: %d.%d%%).\n",WP2H_MIN/10,WP2H_MAX/10,c/10,c%10); }
}

void do_info_axe(int cn)
{
	info_weapon_table(cn,"axes","Axe",SK_AXE,info_axes,3);
}


// "needs" and "gives" text of a special item
static void info_needs(int t,char *out)
{
	static char *sn[7]={"Hand to Hand","Karate","Dagger","Sword","Axe","Staff","Two-Handed"};
	int n;
	char buf[60];

	out[0]=0;
	for (n=0; n<5; n++) if (it_temp[t].attrib[n][2]>1) { sprintf(buf,"%s%s %d",out[0] ? ", " : "",info_attr[n],it_temp[t].attrib[n][2]); strcat(out,buf); }
	for (n=0; n<7; n++) if (it_temp[t].skill[n][2]>1) { sprintf(buf,"%s%s %d",out[0] ? ", " : "",sn[n],it_temp[t].skill[n][2]); strcat(out,buf); }
	if (it_temp[t].skill[SK_AXE2H][2]>1) { sprintf(buf,"%sGreataxe %d",out[0] ? ", " : "",it_temp[t].skill[SK_AXE2H][2]); strcat(out,buf); }
	if (it_temp[t].min_rank>0) { sprintf(buf,"%srank %s",out[0] ? ", " : "",rank_name[(int)it_temp[t].min_rank]); strcat(out,buf); }
	if (!out[0]) strcpy(out,"nothing");
}

static void info_gives(int t,char *out)
{
	int n;
	char buf[60];

	out[0]=0;
	for (n=0; n<5; n++) if (it_temp[t].attrib[n][0]) { sprintf(buf,"%s%s %+d",out[0] ? ", " : "",info_attr[n],it_temp[t].attrib[n][0]); strcat(out,buf); }
	if (it_temp[t].hp[0]) { sprintf(buf,"%sHitpoints %+d",out[0] ? ", " : "",it_temp[t].hp[0]); strcat(out,buf); }
	if (it_temp[t].mana[0]) { sprintf(buf,"%sMana %+d",out[0] ? ", " : "",it_temp[t].mana[0]); strcat(out,buf); }
}

static void info_n(char *out,int v)	// requirement as text, '.' if there is none
{
	if (v>1) sprintf(out,"%d",v);
	else strcpy(out,".");
}

static int info_specials[]={116,129,136,442,503,813,167,1202,682};

// the weapon type and the skill a weapon uses
static int info_wtype(int tn,char *typ)
{
	if (it_temp[tn].skill[SK_HAND][2]>1) { strcpy(typ,"H2H"); return SK_HAND; }
	if ((it_temp[tn].flags&(IF_WP_AXE|IF_WP_TWOHAND))==(IF_WP_AXE|IF_WP_TWOHAND)) { strcpy(typ,"GrAxe"); return SK_AXE2H; }
	if (it_temp[tn].flags&IF_WP_TWOHAND) { strcpy(typ,"2Hand"); return SK_TWOHAND; }
	if (it_temp[tn].flags&IF_WP_STAFF) { strcpy(typ,"Staff"); return SK_STAFF; }
	if (it_temp[tn].flags&IF_WP_AXE) { strcpy(typ,"Axe"); return SK_AXE; }
	if (it_temp[tn].flags&IF_WP_DAGGER) { strcpy(typ,"Dagger"); return SK_DAGGER; }
	strcpy(typ,"Sword"); return SK_SWORD;
}

// what a special weapon needs besides Agility, Strength and its own skill, and what it gives
static void info_special_extra(int tn,int sk,char *buf)
{
	static char *sn[7]={"Hand to Hand","Karate","Dagger","Sword","Axe","Staff","Two-Handed"};
	char tmp[200];
	int k;

	buf[0]=0;
	for (k=0; k<5; k++) if (k!=AT_AGIL && k!=AT_STREN && it_temp[tn].attrib[k][2]>1) { sprintf(tmp,"%s%s %d",buf[0] ? ", " : "Also needs ",info_attr[k],it_temp[tn].attrib[k][2]); strcat(buf,tmp); }
	for (k=0; k<7; k++) if (k!=sk && it_temp[tn].skill[k][2]>1) { sprintf(tmp,"%s%s %d",buf[0] ? ", " : "Also needs ",sn[k],it_temp[tn].skill[k][2]); strcat(buf,tmp); }
	if (it_temp[tn].min_rank>0) { sprintf(tmp,"%srank %s",buf[0] ? ", " : "Also needs ",rank_name[(int)it_temp[tn].min_rank]); strcat(buf,tmp); }
	info_gives(tn,tmp);
	if (tmp[0]) { strcat(buf,buf[0] ? ". Gives " : "Gives "); strcat(buf,tmp); }
	if (tn==682) sprintf(buf,"Seyan'Du only. +4 WV for each of the %d shrines of Kwai visited",SEYAN_SHRINES);
}

static int info_god_weapon(int t);

void do_info_specialw(int cn)
{
	static int *t=info_specials;
	int n,sk,note=0,tn;
	char name[60],*p,typ[8],buf[300],mark[4],wv[12],ag[8],st[8],sv[8];
	char notes[9][320];

	if (help_rows) do_char_log(cn,1,"Weapons:\n");	// the Help window's Special items page (help.c)
	else {
		do_char_log(cn,1,"Now listing special weapons:\n");
		do_char_log(cn,1," \n");
		do_char_log(cn,1," Weapon            Type  AGL STR Skill    WV\n");	// 43 wide: the Godot chat (Nov 27)
		do_char_log(cn,1,"-------------------------------------------\n");
	}
	for (n=0; n<(int)(sizeof(info_specials)/sizeof(int)); n++) {
		tn=t[n];
		if (it_temp[tn].used==USE_EMPTY || (help_rows && info_god_weapon(tn))) continue;

		// short name
		strcpy(name,it_temp[tn].name);
		if (!strncmp(name,"The ",4)) memmove(name,name+4,strlen(name+4)+1);
		if ((p=strstr(name," Two-Handed Sword"))) strcpy(p," 2-Hander");
		if (!strcmp(name,"Sword of Seyan'Du")) strcpy(name,"Seyan'Du Sword");
		name[17]=0;

		sk=info_wtype(tn,typ);

		// what does not fit the grid goes into a numbered note under it
		info_special_extra(tn,sk,buf);
		mark[0]=0;
		if (buf[0] && note<9) { sprintf(notes[note],"%d) %s.",note+1,buf); note++; sprintf(mark,"%d",note); }

		if (tn==682) sprintf(wv,"%d-%d",it_temp[tn].weapon[0],it_temp[tn].weapon[0]+SEYAN_SHRINES*4);
		else sprintf(wv,"%d",it_temp[tn].weapon[0]);
		if (help_rows) {
			char needs[300],gives[200]; const char *c[5]={it_temp[tn].name,typ,needs,wv,gives};
			info_needs(tn,needs); info_gives(tn,gives);
			if (tn==682) sprintf(gives,"Seyan'Du only. +4 WV for each of the %d shrines of Kwai visited",SEYAN_SHRINES);
			help_item(tn);
			if (tn==682) help_stat(1,3,"Seyan'Du only: +4 WV a shrine of Kwai, up to",wv);
			help_cells(1,5,c);
			continue;
		}
		info_n(ag,it_temp[tn].attrib[AT_AGIL][2]);
		info_n(st,it_temp[tn].attrib[AT_STREN][2]);
		info_n(sv,it_temp[tn].skill[sk][2]);

		do_char_log(cn,1," %-16.16s%1s %-5s %3s %3s %4s %5s\n",name,mark,typ,ag,st,sv,wv);
	}
	if (help_rows) return;
	do_char_log(cn,1," \n");
	for (n=0; n<note; n++) do_char_log(cn,2,"%s\n",notes[n]);
}

/* a god's version of a weapon (Skua's, the Purple One's, Kwai's, Gorn's): the Weapons page lists them on their own
 * sub-tab (Cody, Dec 8: in among the others they are clutter). Returns the god (0-3), or -1. */
static char *info_gods[4]={"Skua","Purple One","Kwai","Gorn"};

static int info_god_of(int t)
{
	int k;

	if (t==682 || it_temp[t].used==USE_EMPTY || !(it_temp[t].placement&(PL_WEAPON|PL_TWOHAND)) || it_temp[t].weapon[0]<1) return -1;
	for (k=0; k<4; k++) if (strstr(it_temp[t].name,info_gods[k])) return k;
	return -1;
}

static int info_god_weapon(int t)
{
	return info_god_of(t)>=0;
}

#define HELP_GOD_WEAPONS	7	// the Weapons page's sub-tab of god weapons

/* Bronze, Steel, Golden, Crystal, Titanium, then anything else */
static int info_metal_rank(int t)
{
	static char *metals[5]={"Bronze","Steel","Golden","Crystal","Titanium"};
	int k;

	for (k=0; k<5; k++) if (strstr(it_temp[t].name,metals[k])) return k;
	return 5;
}

/* the God Weapons sub-tab (Cody, Dec 8: grouped by god): each god's heading saying what its weapons do, then its
 * weapons by type (as the sub-tabs) and metal */
static void help_god_weapons(void)
{
	static char *heads[4]={
		"Skua's weapons: +5 WV. Use one once for Skua's protection (more armor and resistance).",
		"Purple One's weapons: +5 WV. Use one once for the Purple One's protection (more armor and resistance).",
		"Kwai's weapons: +4 WV.",
		"Gorn's weapons: +4 WV."};
	static int sks[7]={SK_DAGGER,SK_SWORD,SK_TWOHAND,SK_AXE,SK_AXE2H,SK_STAFF,SK_HAND};
	char typ[8],ag[8],st[8],sv[8],wv[12];
	const char *cells[6]={NULL,typ,ag,st,sv,wv},*section[2]={NULL,""};
	int g,ty,metal,t,sk,any;

	for (g=0; g<4; g++) {
		for (any=0,t=1; !any && t<MAXTITEM; t++) any=info_god_of(t)==g;
		if (!any) continue;
		section[0]=heads[g];
		help_cells(1,2,section);	// a section row (help_capture_line makes only short "...:" lines into one)
		for (ty=0; ty<7; ty++) for (metal=0; metal<6; metal++) for (t=1; t<MAXTITEM; t++) {
			if (info_god_of(t)!=g || info_metal_rank(t)!=metal) continue;
			sk=info_wtype(t,typ);
			if (sk!=sks[ty]) continue;
			cells[0]=it_temp[t].name;
			info_n(ag,it_temp[t].attrib[AT_AGIL][2]); info_n(st,it_temp[t].attrib[AT_STREN][2]); info_n(sv,it_temp[t].skill[sk][2]);
			sprintf(wv,"%d",it_temp[t].weapon[0]);
			help_item(t);
			help_cells(2,6,cells);
		}
	}
}

/* MyV2: the Help window's Weapons page (help.c), one weapon type a page (its sub-tab): the tiers, then that type's
 * special weapons, then the notes; god weapons have a sub-tab of their own */
void help_weapons(int cn,int type)
{
	static int sks[7]={SK_DAGGER,SK_SWORD,SK_TWOHAND,SK_AXE,SK_AXE2H,SK_STAFF,SK_HAND};
	static int *lists[7]={info_daggers,info_swords,info_twohands,info_axes,info_greataxes,NULL,NULL};
	static int cnts[7]={5,5,5,3,5,0,0};
	int n,c,tn,shown=0;
	char typ[8],ag[8],st[8],sv[8],wv[12],extra[300];
	const char *cells[6]={NULL,ag,st,sv,wv,extra};

	static char *names[7]={"Daggers","Swords","Two-Handed Swords","Axes","Greataxes","Staffs","Hand to Hand"};
	int t;

	if (type<0 || type>HELP_GOD_WEAPONS) type=0;
	for (t=0; t<7; t++) {
		for (shown=cnts[t],n=0; !shown && n<(int)(sizeof(info_specials)/sizeof(int)); n++)
			if (it_temp[info_specials[n]].used!=USE_EMPTY && !info_god_weapon(info_specials[n]) && info_wtype(info_specials[n],typ)==sks[t]) shown=1;
		if (shown) help_subtab(t,names[t]);
	}
	for (shown=0,tn=1; !shown && tn<MAXTITEM; tn++) shown=info_god_weapon(tn);
	if (shown) help_subtab(HELP_GOD_WEAPONS,"God Weapons");
	if (type==HELP_GOD_WEAPONS) {
		help_heading(0,0,20,"Weapon"); help_heading(1,0,7,"Type"); help_heading(2,1,7,"Needs AGL"); help_heading(3,1,7,"Needs STR");
		help_heading(4,1,7,"Needs skill"); help_heading(5,1,6,"WV");
		help_god_weapons();
		do_char_log(cn,2,"* A god's weapon needs the same as the plain weapon.\n");
		return;
	}
	shown=0;
	for (n=0; n<cnts[type]; n++) {
		tn=lists[type][n];
		if (it_temp[tn].used==USE_EMPTY || info_god_weapon(tn)) continue;
		cells[0]=it_temp[tn].name;
		info_n(ag,it_temp[tn].attrib[AT_AGIL][2]); info_n(st,it_temp[tn].attrib[AT_STREN][2]);
		info_n(sv,it_temp[tn].skill[sks[type]][2]); sprintf(wv,"%d",it_temp[tn].weapon[0]); extra[0]=0;
		help_item(tn);
		help_cells(1,6,cells);
	}
	for (n=0; n<(int)(sizeof(info_specials)/sizeof(int)); n++) {
		tn=info_specials[n];
		if (it_temp[tn].used==USE_EMPTY || info_god_weapon(tn) || info_wtype(tn,typ)!=sks[type]) continue;
		if (!shown++ && cnts[type]) do_char_log(cn,1,"Special:\n");
		cells[0]=it_temp[tn].name;
		info_n(ag,it_temp[tn].attrib[AT_AGIL][2]); info_n(st,it_temp[tn].attrib[AT_STREN][2]); info_n(sv,it_temp[tn].skill[sks[type]][2]);
		if (tn==682) sprintf(wv,"%d-%d",it_temp[tn].weapon[0],it_temp[tn].weapon[0]+SEYAN_SHRINES*4);
		else sprintf(wv,"%d",it_temp[tn].weapon[0]);
		info_special_extra(tn,sks[type],extra);
		help_item(tn);
		if (tn==682) { sprintf(wv,"%d-%d",it_temp[tn].weapon[0],it_temp[tn].weapon[0]+SEYAN_SHRINES*4); help_stat(1,3,"Seyan'Du only: +4 WV a shrine of Kwai, up to",wv); }
		help_cells(2,6,cells);
	}
	do_char_log(cn,2,"* Weapon value (WV) only counts if your skill for that weapon type is high enough.\n");
	if (type<=2) info_blessed(cn);
	if (type==2) {
		c=wp2h_chance(cn,0);
		do_char_log(cn,2,"* Two-handed swords take both hands: no shield. Parry: while you wield one, you parry some of the blows that would hit you, except from behind: %d%% to %d%%, more with Agility (you: %d.%d%%).\n",WP2H_MIN/10,WP2H_MAX/10,c/10,c%10);
	}
	if (type==4) {
		c=wp2h_chance(cn,1);
		do_char_log(cn,2,"* Greataxes take both hands: no shield. Critical hits: some of your hits do 2.5 times the damage, after armor: %d%% to %d%%, more with Strength (you: %d.%d%%).\n",WP2H_MIN/10,WP2H_MAX/10,c/10,c%10);
	}
}

void do_info_weapon(int cn)
{
	do_char_log(cn,1,"Weapon information. Use one of these:\n");
	do_char_log(cn,1," \n");
	help_line(cn,1,"#dagger                lists daggers");
	help_line(cn,1,"#sword                 lists swords");
	help_line(cn,1,"#twohand               lists two-handed swords");
	help_line(cn,1,"#axe                   lists axes");
	help_line(cn,1,"#greataxe              lists greataxes");
	help_line(cn,1,"#specialw              lists special weapons");
	do_char_log(cn,1," \n");
	do_char_log(cn,2,"* Weapon value (WV) only counts if your skill for that weapon type is high enough.\n");
}

static int info_base_belts[]={1106,113,777,778,779,780,781,782,193};

// belts of the same name are told apart by their buckle (the sprite)
static const char *info_buckle(int spr)
{
	switch (spr) {
		case 16660: case 16662: return "Red";
		case 16663: case 16664: return "Gold";
		case 16665: case 16666: return "White";
		default: return NULL;
	}
}

void do_info_belt(int cn)
{
	static int *t=info_base_belts;
	int n,m,k,sk,dup;
	char name[24],a[5][4],h[3][4],need[30];

	if (!help_rows) {
		do_char_log(cn,1,"Now listing belts:\n");
		do_char_log(cn,1," \n");
		do_char_log(cn,1,"                     |    Gives:     |\n");	// 47 wide: the Godot chat (Nov 27)
		do_char_log(cn,1,"Belt           Needs | BR WI IN AG ST| HP EN MA\n");
		do_char_log(cn,1,"---------------------+---------------+---------\n");
	}
	for (n=0; n<(int)(sizeof(info_base_belts)/sizeof(int)); n++) {
		if (it_temp[t[n]].used==USE_EMPTY) continue;
		// "Leather Belt" twice: tell them apart
		for (dup=0,m=0; m<(int)(sizeof(info_base_belts)/sizeof(int)); m++) if (m!=n && !strcmp(it_temp[t[m]].name,it_temp[t[n]].name)) dup=(m<n) ? 2 : 1;
		if (dup) sprintf(name,"%.12s %c",it_temp[t[n]].name,dup==1 ? 'A' : 'B');
		else sprintf(name,"%.17s",it_temp[t[n]].name);
		for (k=0; k<5; k++) info_num(a[k],it_temp[t[n]].attrib[k][0]);
		info_num(h[0],it_temp[t[n]].hp[0]); info_num(h[1],it_temp[t[n]].end[0]); info_num(h[2],it_temp[t[n]].mana[0]);
		need[0]=0;
		for (k=0; k<5; k++) if (it_temp[t[n]].attrib[k][2]) sprintf(need,"%s %d",info_at2[k],it_temp[t[n]].attrib[k][2]);
		if (it_temp[t[n]].hp[2]) sprintf(need,"HP %d",it_temp[t[n]].hp[2]);
		if (help_rows) {	// the Help window's Belts page (help.c)
			char sks[40]=""; const char *c[11];
			for (sk=0,m=0,k=0; k<50; k++) if (it_temp[t[n]].skill[k][0]) { if (!sk) m=it_temp[t[n]].skill[k][0]; sk++; }
			if (sk) sprintf(sks,"%+d to %d spells and skills",m,sk);
			char full[80];
			if (dup && info_buckle(it_temp[t[n]].sprite[0])) sprintf(full,"%s With %s Buckle",it_temp[t[n]].name,info_buckle(it_temp[t[n]].sprite[0]));
			else strcpy(full,it_temp[t[n]].name);
			c[0]=full; c[1]=need[0] ? need+(need[0]==' ') : "-";
			for (k=0; k<5; k++) c[2+k]=strcmp(a[k],"  .") ? a[k]+strspn(a[k]," ") : "";
			for (k=0; k<3; k++) c[7+k]=strcmp(h[k],"  .") ? h[k]+strspn(h[k]," ") : "";
			c[10]=sks;
			help_item(t[n]);
			help_cells(1,11,c);
			continue;
		}
		if (!strcmp(name,"Belt of Hitpoints")) strcpy(name,"Belt of HP");
		do_char_log(cn,1,"%-14.14s %-6s|%s%s%s%s%s|%s%s%s\n",name,need[0] ? need : "-",a[0],a[1],a[2],a[3],a[4],h[0],h[1],h[2]);
		for (sk=0,m=0,k=0; k<50; k++) if (it_temp[t[n]].skill[k][0]) { if (!sk) m=it_temp[t[n]].skill[k][0]; sk++; }
		if (sk) do_char_log(cn,2,"   %s: %+d to %d spells and skills\n",name,m,sk);
	}
}

/* MyV2: the Help window's Belts and Amulets pages (help.c). Sub-tab 0: the game's own (a fixed list), 1: every other
 * belt / amulet in the item templates that gives something, so new ones show up by themselves. */
static int info_base_amulets[]={105,1105,107,115,191,192,207,208,209,210,211,212,213,214,215,216};

static void info_gives_all(int t,char *out);
static void info_armor_needs(int t,char *out);

static int info_in(int t,int *list,int cnt)
{
	int n;
	for (n=0; n<cnt; n++) if (list[n]==t) return 1;
	return 0;
}

static int info_gives_any(int t)
{
	int k;
	if (it_temp[t].hp[0] || it_temp[t].end[0] || it_temp[t].mana[0] || it_temp[t].armor[0]) return 1;
	for (k=0; k<5; k++) if (it_temp[t].attrib[k][0]) return 1;
	for (k=0; k<MAXSKILL && k<50; k++) if (it_temp[t].skill[k][0]) return 1;
	return 0;
}

static int info_has_special(int place,int *base,int cnt)
{
	int t;
	for (t=1; t<MAXTITEM; t++) if (it_temp[t].used!=USE_EMPTY && (it_temp[t].placement&place) && !info_in(t,base,cnt) && info_gives_any(t)) return 1;
	return 0;
}

// a row: name, what it needs (attributes, HP/EN/MA, rank), what it gives
static void info_item_row(int t,const char *name,const char *gives)
{
	char needs[120],all[420];
	const char *cells[3]={name,needs,all};
	info_armor_needs(t,needs);
	if (it_temp[t].min_rank>0) sprintf(needs+(strcmp(needs,"-") ? strlen(needs) : 0),"%s%s",strcmp(needs,"-") ? ", rank " : "rank ",rank_name[(int)it_temp[t].min_rank]);
	if (gives) strcpy(all,gives);
	else {
		info_gives_all(t,all);
		if (it_temp[t].armor[0]) sprintf(all+strlen(all),"%sArmor %+d",all[0] ? ", " : "",it_temp[t].armor[0]);
	}
	help_item(t);
	help_cells(1,3,cells);
}

/* an item as a small table of its own: a row of labels (Needs, then what it gives) over a row with its name and the
 * values; more than INFO_CARD_STATS bonuses go on to further pairs of rows */
#define INFO_CARD_STATS	6

static void info_card(int t)
{
	char lab[40][40],val[40][40],needs[120];
	const char *labels[INFO_CARD_STATS+2],*values[INFO_CARD_STATS+2];
	int n=0,k,at,first;

	for (k=0; k<5; k++) if (it_temp[t].attrib[k][0]) { strcpy(lab[n],info_attr[k]); sprintf(val[n++],"%+d",it_temp[t].attrib[k][0]); }
	if (it_temp[t].hp[0]) { strcpy(lab[n],"Hitpoints"); sprintf(val[n++],"%+d",it_temp[t].hp[0]); }
	if (it_temp[t].end[0]) { strcpy(lab[n],"Endurance"); sprintf(val[n++],"%+d",it_temp[t].end[0]); }
	if (it_temp[t].mana[0]) { strcpy(lab[n],"Mana"); sprintf(val[n++],"%+d",it_temp[t].mana[0]); }
	if (it_temp[t].armor[0]) { strcpy(lab[n],"Armor"); sprintf(val[n++],"%+d",it_temp[t].armor[0]); }
	for (k=0; k<MAXSKILL && k<50 && n<40; k++) if (it_temp[t].skill[k][0] && skilltab[k].name[0]) {
		snprintf(lab[n],sizeof(lab[n]),"%s",skilltab[k].name); sprintf(val[n++],"%+d",it_temp[t].skill[k][0]);
	}
	info_armor_needs(t,needs);
	if (it_temp[t].min_rank>0) sprintf(needs+(strcmp(needs,"-") ? strlen(needs) : 0),"%s%s",strcmp(needs,"-") ? ", " : "",rank_name[(int)it_temp[t].min_rank]);
	for (at=0,first=1; first || at<n; first=0) {
		labels[0]=""; values[0]=first ? it_temp[t].name : "";
		labels[1]=first ? "Needs" : ""; values[1]=first ? needs : "";
		for (k=0; k<INFO_CARD_STATS; k++,at++) { labels[2+k]=at<n ? lab[at] : ""; values[2+k]=at<n ? val[at] : ""; }
		help_cells(HELP_LABEL,INFO_CARD_STATS+2,labels);
		if (first) help_item(t);
		help_cells(1,INFO_CARD_STATS+2,values);
	}
}

static void info_special_rows(int place,int *base,int cnt)
{
	int t,k;
	help_heading(0,0,18,place==PL_BELT ? "Belt" : "Amulet"); help_heading(1,0,14,"");
	for (k=0; k<INFO_CARD_STATS; k++) help_heading(2+k,0,11,"");
	for (t=1; t<MAXTITEM; t++)
		if (it_temp[t].used!=USE_EMPTY && (it_temp[t].placement&place) && !info_in(t,base,cnt) && info_gives_any(t)) info_card(t);
}

void help_belts(int cn,int type)
{
	int cnt=sizeof(info_base_belts)/sizeof(int);
	help_subtab(0,"Base Belts");
	if (info_has_special(PL_BELT,info_base_belts,cnt)) help_subtab(1,"Special Belts");
	if (type!=1) {
		help_heading(0,0,20,"Belt"); help_heading(1,0,8,"Needs");
		help_heading(2,1,4,"BR"); help_heading(3,1,4,"WI"); help_heading(4,1,4,"IN"); help_heading(5,1,4,"AG"); help_heading(6,1,4,"ST");
		help_heading(7,1,4,"HP"); help_heading(8,1,4,"EN"); help_heading(9,1,4,"MA"); help_heading(10,0,20,"Skills");
		do_info_belt(cn);
		return;
	}
	info_special_rows(PL_BELT,info_base_belts,cnt);
}

// a run of amulets of one name that differ only in endurance (the Leather Necklaces): its range, for one row
static int info_endurance_run(int *list,int from,int to,int *lo,int *hi)
{
	int n,k,t;
	*lo=1<<30; *hi=-(1<<30);
	for (n=from; n<to; n++) {
		t=list[n];
		if (it_temp[t].used==USE_EMPTY || it_temp[t].hp[0] || it_temp[t].mana[0] || it_temp[t].armor[0]) return 0;
		for (k=0; k<5; k++) if (it_temp[t].attrib[k][0]) return 0;
		for (k=0; k<MAXSKILL && k<50; k++) if (it_temp[t].skill[k][0]) return 0;
		if (it_temp[t].end[0]) { *lo=min(*lo,it_temp[t].end[0]); *hi=max(*hi,it_temp[t].end[0]); }
	}
	return *hi>=*lo;
}

void help_amulets(int cn,int type)
{
	int cnt=sizeof(info_base_amulets)/sizeof(int),n,m,k,t,lo,hi;
	char gives[60];

	help_subtab(0,"Base Amulets");
	if (info_has_special(PL_NECK,info_base_amulets,cnt)) help_subtab(1,"Special Amulets");
	if (type==1) { info_special_rows(PL_NECK,info_base_amulets,cnt); return; }
	help_heading(0,0,16,"Amulet"); help_heading(1,0,12,"Needs"); help_heading(2,0,34,"Gives");
	for (n=0; n<cnt; n=m) {
		t=info_base_amulets[n];
		for (m=n+1; m<cnt && !strcmp(it_temp[info_base_amulets[m]].name,it_temp[t].name); m++) ;
		if (m-n>1 && info_endurance_run(info_base_amulets,n,m,&lo,&hi)) {
			sprintf(gives,"Endurance %+d to %+d",lo,hi);
			info_item_row(t,it_temp[t].name,gives);
			continue;
		}
		for (k=n; k<m; k++) if (it_temp[info_base_amulets[k]].used!=USE_EMPTY && info_gives_any(info_base_amulets[k]))
			info_item_row(info_base_amulets[k],it_temp[info_base_amulets[k]].name,NULL);
	}
}

// one numbered note with everything an item gives (attributes, hp/end/mana, skills)
static void info_gives_all(int t,char *out)
{
	int k,first=1;
	char tmp[60];

	out[0]=0;
	for (k=0; k<5; k++) if (it_temp[t].attrib[k][0]) { sprintf(tmp,"%s%s %+d",first ? "" : ", ",info_attr[k],it_temp[t].attrib[k][0]); strcat(out,tmp); first=0; }
	if (it_temp[t].hp[0]) { sprintf(tmp,"%sHitpoints %+d",first ? "" : ", ",it_temp[t].hp[0]); strcat(out,tmp); first=0; }
	if (it_temp[t].end[0]) { sprintf(tmp,"%sEndurance %+d",first ? "" : ", ",it_temp[t].end[0]); strcat(out,tmp); first=0; }
	if (it_temp[t].mana[0]) { sprintf(tmp,"%sMana %+d",first ? "" : ", ",it_temp[t].mana[0]); strcat(out,tmp); first=0; }
	// the weapon skills often come as a group
	for (k=0; k<7; k++) if (it_temp[t].skill[k][0]!=it_temp[t].skill[0][0] || !it_temp[t].skill[0][0]) break;
	if (k==7) { sprintf(tmp,"%sall weapon skills %+d",first ? "" : ", ",it_temp[t].skill[0][0]); strcat(out,tmp); first=0; k=7; }
	else k=0;
	for (; k<MAXSKILL && k<50; k++) if (it_temp[t].skill[k][0] && skilltab[k].name[0]) {
		sprintf(tmp,"%s%s %+d",first ? "" : ", ",skilltab[k].name,it_temp[t].skill[k][0]); strcat(out,tmp); first=0;
	}
}

static void info_armor_needs(int t,char *out)
{
	int k,all=1;
	char tmp[40];

	out[0]=0;
	for (k=1; k<5; k++) if (it_temp[t].attrib[k][2]!=it_temp[t].attrib[0][2]) all=0;
	if (all && it_temp[t].attrib[0][2]>1) sprintf(out,"all %d",it_temp[t].attrib[0][2]);
	else for (k=0; k<5; k++) if (it_temp[t].attrib[k][2]>1) { sprintf(tmp,"%s%s %d",out[0] ? " " : "",info_at2[k],it_temp[t].attrib[k][2]); strcat(out,tmp); }
	if (it_temp[t].hp[2] && it_temp[t].hp[2]==it_temp[t].end[2] && it_temp[t].hp[2]==it_temp[t].mana[2]) {
		sprintf(tmp,"%sHEM %d",out[0] ? ", " : "",it_temp[t].hp[2]); strcat(out,tmp);
	} else {
		if (it_temp[t].hp[2]) { sprintf(tmp,"%sHP %d",out[0] ? ", " : "",it_temp[t].hp[2]); strcat(out,tmp); }
		if (it_temp[t].end[2]) { sprintf(tmp,"%sEN %d",out[0] ? ", " : "",it_temp[t].end[2]); strcat(out,tmp); }
		if (it_temp[t].mana[2]) { sprintf(tmp,"%sMA %d",out[0] ? ", " : "",it_temp[t].mana[2]); strcat(out,tmp); }
	}
	if (!out[0]) strcpy(out,"-");
}

void do_info_specialarmor(int cn)
{
	// a set is listed once (its body armor), with the number of pieces
	static struct { int t; char *name; char *slot; } a[]={
		{624,"Fire set (6 pieces)","each"},
		{1273,"Ice set (6 pieces)","each"},
		{909,"Ice Gargoyle Cape","cloak"},
		{772,"Ti. Armor of Ankh","body"},
		{907,"Winged Boots","feet"},
		{263,"Helm of Shadows","head"},
		{169,"Grolm Crown","head"},
		{1243,"Cap of Math Genius","head"},
	};
	int n,note=0;
	char needs[80],gives[400],mark[4];
	char notes[8][420];

	if (help_rows) do_char_log(cn,1,"Armor:\n");	// the Help window's Special items page (help.c)
	else {
		do_char_log(cn,1,"Now listing special armor:\n");
		do_char_log(cn,1," \n");
		do_char_log(cn,1,"Armor                Slot  AV Needs\n");	// 48 wide: the Godot chat (Nov 27)
		do_char_log(cn,1,"------------------------------------------------\n");
	}
	for (n=0; n<(int)(sizeof(a)/sizeof(a[0])); n++) {
		if (it_temp[a[n].t].used==USE_EMPTY) continue;
		info_armor_needs(a[n].t,needs);
		info_gives_all(a[n].t,gives);
		if (help_rows) {
			char av[8]; const char *c[5]={strstr(a[n].name," set ") ? a[n].name : it_temp[a[n].t].name,a[n].slot,needs,av,gives};
			sprintf(av,"%d",it_temp[a[n].t].armor[0]);
			if (strstr(a[n].name," set ")) {	// a set: all six pieces' pictures, each piece's stats, the full set
				int count=help_armor_pieces(a[n].t);
				help_item_stats(a[n].t);
				help_full_set(a[n].t,count);
			} else help_item(a[n].t);
			help_cells(1,5,c);
			continue;
		}
		mark[0]=0;
		if (gives[0] && note<8) { sprintf(notes[note],"%d) %s: %s.",note+1,a[n].name,gives); note++; sprintf(mark,"%d",note); }
		do_char_log(cn,1,"%-19s%1s %-5s %2d %.18s\n",a[n].name,mark,a[n].slot,it_temp[a[n].t].armor[0],needs);
	}
	do_char_log(cn,1," \n");
	if (!help_rows) for (n=0; n<note; n++) do_char_log(cn,2,"%s\n",notes[n]);
	do_char_log(cn,2,"* Fire set bonus (melee): 4 pieces: Weapon Specialization, your weapon's special +%d%% (two-handed sword deflect, greataxe critical hits). 6 pieces: Burning Hits, your melee hits burn for %d%% extra damage.\n",SET_SPECIALTY/10,SET_BURN_PCT);
	do_char_log(cn,2,"* Ice set bonus (casters): 4 pieces: All Spells +%d. 6 pieces: Frost Armor, %d%% of the melee hits that land on you chill the attacker (Agility and Strength -%d for %d seconds) and hurt it with a little cold.\n",SET_SPELLS,SET_FROST_CHANCE,SET_FROST_ATTR,SET_FROST_TICKS/TICKS);
	do_char_log(cn,2,"* Needs: \"all 30\" = 30 in every attribute, HEM = Hitpoints, Endurance and Mana.\n");
}

// ring bonus as text: "WI +3", "all +2", "-" ; v = attrib[x][0] or [1]
static void info_ringbonus(int t,int act,char *out)
{
	int k,all=1,v;
	char tmp[20];

	out[0]=0;
	v=it_temp[t].attrib[0][act];
	for (k=1; k<5; k++) if (it_temp[t].attrib[k][act]!=v) all=0;
	if (all && v) { sprintf(out,"all %+d",v); return; }
	for (k=0; k<5; k++) if (it_temp[t].attrib[k][act]) { sprintf(tmp,"%s%s %+d",out[0] ? " " : "",info_at2[k],it_temp[t].attrib[k][act]); strcat(out,tmp); }
	if (!out[0]) strcpy(out,"-");
}

/* MyV2: #rank and #ranks. The experience each rank starts at (helper.c points2rank). */
static const int rank_start[24]={0,50,850,4900,17700,48950,113750,233800,438600,766650,1266650,1998700,3035500,4463550,
	6384350,8915600,12192400,16368450,21617250,28133300,36133300,49014500,63000600,80977100};

static char *commas(int v,char *buf)	// 1234567 -> "1,234,567"
{
	char t[16]; int l,i,o=0;
	sprintf(t,"%d",v); l=strlen(t);
	for (i=0; i<l; i++) { buf[o++]=t[i]; if (t[i]!='-' && (l-i-1)%3==0 && i<l-1) buf[o++]=','; }
	buf[o]=0; return buf;
}

/* the guard (a priest for purple players) shouts it to everyone, as for a new rank (CS, 991203); MyV2: also for arching */
void herald_shout(int cn,char *message)
{
        int n,temp=(ch[cn].kindred & KIN_PURPLE) ? CT_PRIEST : CT_LGUARD;
        for (n=1; n<MAXCHARS; n++) {
                if (ch[n].used!=USE_ACTIVE) continue;
                if (ch[n].flags&CF_BODY) continue;
                if (ch[n].temp == temp) break;
        }
        if (n<MAXCHARS) do_shout(n, message);
}

void do_rank(int cn)
{
	int r=points2rank(ch[cn].points_tot),pc; char a[16],b[16],c[16];
	do_char_log(cn,1,"You are %s %s, with %s experience.\n",strchr("AEIOU",rank_name[r][0]) ? "an" : "a",rank_name[r],commas(ch[cn].points_tot,a));
	if (r>=23) { do_char_log(cn,1,"That is the highest rank there is.\n"); return; }
	pc=(int)((double)(ch[cn].points_tot-rank_start[r])*100/(rank_start[r+1]-rank_start[r]));
	do_char_log(cn,1,"Next: %s at %s experience: %s more to go (%d%% of the way).\n",rank_name[r+1],commas(rank_start[r+1],b),
		commas(rank_start[r+1]-ch[cn].points_tot,c),max(0,min(99,pc)));
}

void do_ranks(int cn)
{
	int r,me=points2rank(ch[cn].points_tot); char a[16];
	if (help_rows) {	// the Help window's Ranks page (help.c)
		char num[8],name[40]; const char *cells[3];
		for (r=0; r<24; r++) {
			snprintf(num,sizeof(num),"%d",r+1); snprintf(name,sizeof(name),"%s%s",rank_name[r],r==me ? "  (you)" : "");
			cells[0]=num; cells[1]=name; cells[2]=commas(rank_start[r],a);
			help_cells(r==me ? 2 : 1,3,cells);
		}
		return;
	}
	do_char_log(cn,1,"The ranks and the experience they start at:\n");
	for (r=0; r<24; r++) do_char_log(cn,r==me ? 2 : 1,"%2d. %-20s %12s%s\n",r+1,rank_name[r],commas(rank_start[r],a),r==me ? "  <-" : "");
}

void do_info_rings(int cn)
{
	// plain ring + stone -> ring (see build_ring() in use_driver.c)
	static char *stone[6]={"Ruby","Emerald","Sapphire","Topaz","Amethyst","Diamond"};
	static char *size[4]={"Small","Medium","Big","Huge"};
	static int gold[6][4]={{362,363,364,490},{365,366,367,491},{368,369,370,492},
		{RING_NEW,RING_NEW+1,RING_NEW+2,RING_NEW+3},{RING_NEW+4,RING_NEW+5,RING_NEW+6,RING_NEW+7},{RING_NEW+8,RING_NEW+9,RING_NEW+10,RING_NEW+11}};
	static int silver[6][4]={{348,349,350,0},{351,352,353,0},{354,355,356,0},{0,0,0,0},{0,0,0,0},{0,0,0,0}};
	int s,z,tg,ts;
	char name[30],sv[30],gv[40],tmp[30],rank[8];

	if (help_rows) {	// the Help window's Rings page (help.c): a stone a row, a size a column
		static char *what[6]={"Willpower","Strength","all attributes","Agility","Intuition","Braveness"};
		char val[4][60],stones[80]="";
		const char *cells[6];
		int k,v,act,same[4],rk[4];

		for (z=0; z<4; z++) { same[z]=1; rk[z]=-1; }
		for (s=0; s<6; s++) for (z=0; z<4; z++) {
			tg=gold[s][z]; if (it_temp[tg].used==USE_EMPTY) continue;
			if (rk[z]==-1) rk[z]=it_temp[tg].min_rank; else if (rk[z]!=it_temp[tg].min_rank) same[z]=0;
		}
		for (s=0; s<6; s++) {
			cells[0]=stone[s]; cells[1]=what[s];
			for (z=0; z<4; z++) {
				tg=gold[s][z]; val[z][0]=0; cells[2+z]=val[z];
				if (it_temp[tg].used==USE_EMPTY) continue;
				for (v=0,act=0,k=0; k<5; k++) if (it_temp[tg].attrib[k][0]) { v=it_temp[tg].attrib[k][0]; act=it_temp[tg].attrib[k][1]; }
				sprintf(val[z],"%+d",v);
				if ((it_temp[tg].flags&IF_USEACTIVATE) && act) sprintf(val[z]+strlen(val[z])," (%+d)",act);
				if (!same[z] && it_temp[tg].min_rank>0) sprintf(val[z]+strlen(val[z]),", %s",rank_name[(int)it_temp[tg].min_rank]);
			}
			help_cells(1,6,cells);
			ts=silver[s][0];
			if (ts && it_temp[ts].used!=USE_EMPTY) { if (stones[0]) strcat(stones,", "); strcat(stones,stone[s]); }
		}
		cells[0]="Rank needed"; cells[1]="";
		for (z=0; z<4; z++) cells[2+z]=!same[z] ? "(above)" : rk[z]>0 ? rank_name[rk[z]] : "-";
		help_cells(HELP_DIM,6,cells);
		help_rows=0;
		if (stones[0]) do_char_log(cn,1,"Silver rings (%s; Small to Big) give the same bonus, but only while used (switched on), and they wear out while on.\n",stones);
		do_char_log(cn,1,"(+24): what a Huge golden ring gives while used. Golden rings work all the time.\n");
		do_char_log(cn,2,"* To make a ring, use a plain Silver or Golden Ring while holding the stone. Huge stones only fit golden rings.\n");
		help_rows=1;
		return;
	}

	if (!help_rows) {
		do_char_log(cn,1,"Now listing rings:\n");
		do_char_log(cn,1," \n");
		do_char_log(cn,1,"Stone           Rank Silver    Golden\n");	// 48 wide: the Godot chat (Nov 27)
		do_char_log(cn,1,"------------------------------------------------\n");
	}
	for (s=0; s<6; s++) {
		for (z=0; z<4; z++) {
			tg=gold[s][z]; ts=silver[s][z];
			if (it_temp[tg].used==USE_EMPTY) continue;
			sprintf(name,"%s %s",size[z],stone[s]);

			if (ts && it_temp[ts].used!=USE_EMPTY) { info_ringbonus(ts,1,tmp); sprintf(sv,"%s *",tmp); }
			else strcpy(sv,"-");

			info_ringbonus(tg,0,gv);
			if ((it_temp[tg].flags&IF_USEACTIVATE) && it_temp[tg].attrib[0][1]+it_temp[tg].attrib[1][1]+it_temp[tg].attrib[2][1]+it_temp[tg].attrib[3][1]+it_temp[tg].attrib[4][1]) {
				info_ringbonus(tg,1,tmp);
				strcat(gv," / "); strcat(gv,tmp); strcat(gv," *");
			}

			if (it_temp[tg].min_rank>0) {
				char *p=who_rank_name[(int)it_temp[tg].min_rank];
				while (*p==' ') p++;
				sprintf(rank,"%.5s",p);
				if (rank[strlen(rank)-1]==' ') rank[strlen(rank)-1]=0;
			} else strcpy(rank,"-");

			if (help_rows) { const char *c[4]={name,rank,sv,gv}; help_cells(1,4,c); }	// the Help window's Rings page (help.c)
			else do_char_log(cn,1,"%-15s %-4s %-9s %s\n",name,rank,sv,gv);
		}
		if (s<2) do_char_log(cn,1," \n");
	}
	do_char_log(cn,1," \n");
	if (it_temp[1201].used!=USE_EMPTY)
		do_char_log(cn,1,"The Ring of the Prophets (needs %s): +%d to 14 spells, +%d while used *.\n",
			rank_name[(int)it_temp[1201].min_rank],it_temp[1201].skill[SK_MSHIELD][0],it_temp[1201].skill[SK_MSHIELD][1]);
	do_char_log(cn,1," \n");
	do_char_log(cn,2,"* Only while the ring is used (switched on), and it wears out while on. Golden rings work all the time; the Huge ones give the second value while used.\n");
	do_char_log(cn,2,"* To make a ring, use a plain Silver or Golden Ring while holding the stone. Huge stones only fit golden rings.\n");
	do_char_log(cn,2,"* Cpl = Corporal, MSg = Master Sergeant, SgM = Sergeant Major.\n");
}

/* MyV2: the Help window's Rings page (help.c), one kind of ring a sub-tab: 0 attribute rings (the grid of
 * do_info_rings), 1 skill rings, 2 other rings. A sub-tab shows only when it has a ring. */
static int info_skill_rings[]={1201};
static int info_other_rings[]={0};

static int info_rings_used(int *t,int cnt)
{
	int n;
	for (n=0; n<cnt; n++) if (t[n] && it_temp[t[n]].used!=USE_EMPTY) return 1;
	return 0;
}

void help_rings(int cn,int type)
{
	static int *lists[3]={NULL,info_skill_rings,info_other_rings};
	static int cnts[3]={0,sizeof(info_skill_rings)/sizeof(int),sizeof(info_other_rings)/sizeof(int)};
	int n,k,tn,v,act,cnt;
	char rank[40],gives[420],used[40];
	const char *cells[4]={NULL,rank,gives,used};

	help_subtab(0,"Attribute Rings");
	if (info_rings_used(info_skill_rings,cnts[1])) help_subtab(1,"Skill Rings");
	if (info_rings_used(info_other_rings,cnts[2])) help_subtab(2,"Other");
	if (type<1 || type>2) {
		help_heading(0,0,8,"Stone"); help_heading(1,0,12,"Gives"); help_heading(2,0,10,"Small"); help_heading(3,0,11,"Medium");
		help_heading(4,0,11,"Big"); help_heading(5,0,20,"Huge");
		do_info_rings(cn);
		return;
	}
	help_heading(0,0,16,"Ring"); help_heading(1,0,12,"Needs"); help_heading(2,0,22,"Gives"); help_heading(3,0,12,"While used");
	for (n=0; n<cnts[type]; n++) {
		tn=lists[type][n];
		if (!tn || it_temp[tn].used==USE_EMPTY) continue;
		cells[0]=it_temp[tn].name;
		if (it_temp[tn].min_rank>0) sprintf(rank,"%s",rank_name[(int)it_temp[tn].min_rank]); else strcpy(rank,"-");
		for (v=0,act=0,cnt=0,k=0; k<MAXSKILL && k<50; k++) if (it_temp[tn].skill[k][0]) { if (!cnt) { v=it_temp[tn].skill[k][0]; act=it_temp[tn].skill[k][1]; } cnt++; }
		if (cnt>1) sprintf(gives,"%+d to %d spells and skills",v,cnt);
		else if (cnt) { for (k=0; !it_temp[tn].skill[k][0]; k++) ; sprintf(gives,"%s %+d",skilltab[k].name,v); }
		else info_gives_all(tn,gives);
		if ((it_temp[tn].flags&IF_USEACTIVATE) && act) sprintf(used,"%+d",act); else strcpy(used,"-");
		help_item(tn);
		help_cells(1,4,cells);
	}
	help_rows=0;
	do_char_log(cn,2,"* While used: what the ring gives while switched on. It wears out while on.\n");
	help_rows=1;
}

void do_info_moddedarmor(int cn)	// MyV2: tiered armor took the place of "of the Lion" style armor
{
	int rows=help_rows;

	help_rows=0;	// the Help window's Armor page: text under the tier table
	do_char_log(cn,1,"Tiered armor. Helmets and body armor can be found as:\n");
	do_char_log(cn,1,"   Magic (blue)       one bonus\n");
	do_char_log(cn,1,"   Rare (gold)        main attribute and 1-2 skills, twice as strong\n");
	do_char_log(cn,1,"   Epic (purple)      two attributes, 3 skills and a special effect, three times as strong\n");
	do_char_log(cn,1,"   Legendary (orange) unique items with fixed bonuses and effects, such as the Winged Boots\n");
	do_char_log(cn,2,"* Item level 1-20 = the rank needed to wear it. Its category (Fighter, Mercenary, Mage, Utility) decides the bonuses, plus hitpoints, endurance and mana.\n");
	do_char_log(cn,2,"* Epic effects: Regeneration, Clarity, Stamina, Thorns, Light, Warding, Lasting, Enlightened.\n");
	do_char_log(cn,2,"* Monsters drop them, Strong monsters much more often; treasure chests give Magic pieces.\n");
	do_char_log(cn,2,"* A soulstone on a plain helmet or armor makes it Magic; on a tiered piece of its level it rerolls the bonuses. Two soulstones in a Soul Crucible make an upgrade stone, which raises a piece one tier.\n");
	help_rows=rows;
}


/* ---- #exp, #played, #quest, #repair, #repairinv, #tile, #undo ------------ */

int sess_points[MAXCHARS];	// points_tot at login, set in svr_tick.c

static char *qol_num(int v,char *buf)	// 1234567 -> "1,234,567"
{
	char tmp[20];
	int n,l,o=0;

	sprintf(tmp,"%d",v<0 ? -v : v);
	l=strlen(tmp);
	if (v<0) buf[o++]='-';
	for (n=0; n<l; n++) {
		if (n && (l-n)%3==0) buf[o++]=',';
		buf[o++]=tmp[n];
	}
	buf[o]=0;
	return buf;
}

static char *qol_dur(unsigned int s,char *buf)	// seconds -> "2d 3h 14m"
{
	unsigned int d=s/86400,h=s/3600%24,m=s/60%60;

	if (d) sprintf(buf,"%ud %uh %um",d,h,m);
	else if (h) sprintf(buf,"%uh %um",h,m);
	else sprintf(buf,"%um %us",m,s%60);
	return buf;
}

void do_exp(int cn)
{
	int tot,sess,rank,next,lo,hi,mid;
	unsigned int ss,ts;
	char a[20],b[20],c[20];

	tot=ch[cn].points_tot;
	sess=tot-sess_points[cn];
	if (sess<0) sess=0;
	ss=time(NULL)-ch[cn].login_date; if (ss<1) ss=1;
	ts=ch[cn].total_online_time/TICKS; if (ts<1) ts=1;

	do_char_log(cn,1,"Experience:\n");
	do_char_log(cn,1," This session: %s in %s (%s per hour)\n",qol_num(sess,a),qol_dur(ss,b),qol_num((int)((long long)sess*3600/ss),c));
	do_char_log(cn,1," Total:        %s in %s (%s per hour)\n",qol_num(tot,a),qol_dur(ts,b),qol_num((int)((long long)tot*3600/ts),c));
	do_char_log(cn,1," Not spent yet: %s\n",qol_num(ch[cn].points,a));

	rank=points2rank(tot);
	if (rank<RANKS-1) {
		lo=tot; hi=0x7fffffff;	// first value with a higher rank
		while (lo<hi) { mid=lo+(hi-lo)/2; if (points2rank(mid)>rank) hi=mid; else lo=mid+1; }
		next=lo;
		if (points2rank(next)>rank)
			do_char_log(cn,2," Rank: %s. %s more to %s.\n",rank_name[rank],qol_num(next-tot,a),rank_name[points2rank(next)]);
		else do_char_log(cn,2," Rank: %s.\n",rank_name[rank]);
	} else do_char_log(cn,2," Rank: %s.\n",rank_name[rank]);
}

void do_played(int cn)
{
	char a[30],b[60];
	time_t t;
	struct tm *tm;
	int days;

	do_char_log(cn,1,"Time played:\n");
	do_char_log(cn,1," This session: %s\n",qol_dur(time(NULL)-ch[cn].login_date,a));
	do_char_log(cn,1," Total:        %s\n",qol_dur(ch[cn].total_online_time/TICKS,a));
	if (ch[cn].creation_date>0) {
		t=ch[cn].creation_date;
		tm=localtime(&t);
		strftime(b,sizeof(b),"%B %d, %Y",tm);
		days=(time(NULL)-ch[cn].creation_date)/86400;
		do_char_log(cn,2," Created %s (%d day%s ago).\n",b,days,days==1 ? "" : "s");
	}
}

/* skill a teacher gives this character (same rules as the teacher code in driver.c) */

/* #quest: the quests of Aston and beyond, easiest first (skill teachers by the experience they
 * give, then the item trades by the value of what they give). #quest <n>: one in detail, with the
 * giver's own words. #quest all: also skills this character knows or its class can't learn.
 * Labyrinth and tower trades are left out: they are puzzle steps, listing them would spoil them. */
struct qent { int t, skill, score, known, ord; };

static int quest_cmp(const void *a,const void *b)
{
	const struct qent *x=a,*y=b;
	if ((x->ord>0)!=(y->ord>0)) return x->ord>0 ? -1 : 1;		// the ones placed on the editor's Quests page first
	if (x->ord!=y->ord) return x->ord<y->ord ? -1 : 1;
	return x->score!=y->score ? (x->score<y->score ? -1 : 1) : x->t-y->t;
}

static int quest_build(int cn,struct qent *q,int max,int all)
{
	int n,nr,cnt=0;
	char *area;
	for (n=1; n<MAXTCHARS && cnt<max; n++) {
		if (ch_temp[n].used==USE_EMPTY || !ch_temp[n].data[49]) continue;
		if (talk_quest_order(n)<0) continue;		// left out on the Quests page
		{ int lo,hi; if (quest_rank_check(n,cn,&lo,&hi) && !all) continue; }	// not for this rank
		q[cnt].ord=talk_quest_order(n);
		if (quest_teach(n,cn)) {		// a skill teacher (for this class: class rewards)
			nr=quest_teach(n,cn);		// the next skill it teaches this class (class rewards: several in turn)
			if (nr<0 || nr>=50) continue;
			if (!ch[cn].skill[nr][2] && !all) continue;	// not for this class
			if (ch[cn].skill[nr][0] && !all) continue;	// learned already
			q[cnt].t=n; q[cnt].skill=nr; q[cnt].known=ch[cn].skill[nr][0]!=0; q[cnt].score=ch_temp[n].data[51];
			{ int lo,hi; if (quest_rank_check(n,cn,&lo,&hi)) q[cnt].known=1; }
			cnt++;
		} else {				// an item for an item, exp or gold (first times / later, how often: npctalk.c)
			int it1,ex1,g1,left,later;
			if (!quest_reward_now(n,cn,&it1,&ex1,&g1,&left,&later) && left!=0) continue;
			if (left==0 && !all) continue;		// done as often as it can be done
			area=get_area_m(ch_temp[quest_npc(n)].x,ch_temp[quest_npc(n)].y,1);	// (an extra quest: where its NPC is)
			if (strstr(area,"Labyrinth") || strstr(area,"Tower")) continue;
			q[cnt].t=n; q[cnt].skill=-1; q[cnt].known=left==0;
			{ int lo,hi; if (quest_rank_check(n,cn,&lo,&hi)) q[cnt].known=1; }
			q[cnt].score=1000000+(ch_temp[n].data[66]>0 && ch_temp[n].data[66]<MAXTITEM ? it_temp[ch_temp[n].data[66]].value/100 : 0);
			cnt++;
		}
	}
	// chain quests (npctalk.dat, the Quests page): one row for the part this character is at
	for (n=1; n<=255 && cnt<max; n++) {
		int lo,hi,rk,ci[8],ex,pa,ps,g,done;
		if (!chain_listed(n)) continue;
		done=quest_get(cn,n)>=chain_last(n);
		if (done && !all) continue;
		rk=chain_rank(n,cn,&lo,&hi);
		if (rk && !all) continue;
		g=chain_giver(n);
		area=get_area_m(ch_temp[g].x,ch_temp[g].y,1);
		if (strstr(area,"Labyrinth") || strstr(area,"Tower")) continue;
		chain_step(n,cn,ci,8,&ex,&lo,&pa,&ps);
		q[cnt].t=-n; q[cnt].skill=-1; q[cnt].known=done || rk; q[cnt].ord=chain_order(n); q[cnt].score=ex;
		cnt++;
	}
	qsort(q,cnt,sizeof(*q),quest_cmp);
	return cnt;
}

static void quest_words(int cn,char *s,char *out,int max)	// an NPC text with %s = the player's name
{
	char *d=out;
	for (; *s && d<out+max-40; s++) {
		if (s[0]=='%' && s[1]=='s') { strcpy(d,ch[cn].name); d+=strlen(d); s++; }
		else if (s[0]=='%') { *d++='%'; *d++='%'; }
		else *d++=*s;
	}
	*d=0;
}

#define QUEST_PAGE 10	// two chat lines each (Nov 27)

static void quest_reward_text(char *buf,int len,int item,int cnt,int exp,int gold)	// "Ruby, 500 exp and 10G 50S"; cnt: how many of the item
{
	char p[3][80],e[40];
	int k=0;
	if (item>0 && item<MAXTITEM) { if (cnt>1) snprintf(p[k++],80,"%d %s",cnt,it_temp[item].name); else snprintf(p[k++],80,"%s",it_temp[item].name); }
	if (exp>0) snprintf(p[k++],80,"%s exp",qol_num(exp,e));
	if (gold>0) { if (gold%100) snprintf(p[k++],80,"%dG %dS",gold/100,gold%100); else snprintf(p[k++],80,"%dG",gold/100); }
	if (k==0) buf[0]=0;
	else if (k==1) snprintf(buf,len,"%s",p[0]);
	else if (k==2) snprintf(buf,len,"%s and %s",p[0],p[1]);
	else snprintf(buf,len,"%s, %s and %s",p[0],p[1],p[2]);
}

static char *quest_place(int t,char *area)	// where the giver is, without the town for Aston's streets
{
	strncpy(area,get_area_street(ch_temp[quest_npc(t)].x,ch_temp[quest_npc(t)].y),99); area[99]=0;
	if (!strncmp(area,"Aston, ",7)) memmove(area,area+7,strlen(area+7)+1);
	return area;
}

/* #quest [p<page>]: the list, 15 a page, in columns (the chat is 64 fixed-width letters a line).
 * #quest <n>: quest n in detail. "all" with either: every quest, also learned and other classes'. */
void do_quest(int cn,char *a,char *b)
{
	static struct qent q[400];
	int n,cnt,all=0,pick=0,page=1,pages,t,i,chains=0;
	char area[100],rew[80],exp[40],buf[300],*w[2];

	w[0]=a; w[1]=b;
	for (i=0; i<2; i++) {
		if (!w[i] || !*w[i]) continue;
		if (!strcasecmp(w[i],"all")) all=1;
		else if (!strcasecmp(w[i],"page") && i==0 && b && isdigit(*b)) { page=atoi(b); break; }
		else if ((w[i][0]=='p' || w[i][0]=='P') && isdigit(w[i][1])) page=atoi(w[i]+1);
		else if (isdigit(*w[i])) pick=atoi(w[i]);
	}
	cnt=quest_build(cn,q,400,all);

	if (pick) {
		if (pick<1 || pick>cnt) { do_char_log(cn,0,"There is no quest %d. Type #quest%s for the list.\n",pick,all ? " all" : ""); return; }
		t=q[pick-1].t;
		if (t<0) {		// a chain quest: the part this character is at
			int n2=-t,g=chain_giver(n2),ci[8],ni,ex,lo,hi,pa,ps,k,j,c2,rk;
			const char *jt=chain_step_text(n2,cn);
			char rb[200];
			ni=chain_step(n2,cn,ci,8,&ex,&lo,&pa,&ps);
			strncpy(area,get_area_street(ch_temp[g].x,ch_temp[g].y),99); area[99]=0;
			if (!strncmp(area,"Aston, ",7)) memmove(area,area+7,strlen(area+7)+1);
			do_char_log(cn,1,"Quest %d of %d: %s (a chain quest, part %d of %d)\n",pick,cnt,chain_name(n2),pa ? pa : 1,ps ? ps : 1);
			do_char_log(cn,1,"  Where:  %s, %s\n",ch_temp[g].name,area[0] ? area : "?");
			if (jt) { quest_words(cn,(char*)jt,buf,sizeof(buf)); do_char_log(cn,1,"  Now:    %s\n",buf); }
			rb[0]=0;
			for (k=0; k<ni; k++) {		// each item once, with how many
				for (j=0; j<k; j++) if (ci[j]==ci[k]) break;
				if (j<k || ci[k]<=0 || ci[k]>=MAXTITEM) continue;
				for (c2=0,j=k; j<ni; j++) if (ci[j]==ci[k]) c2++;
				if (c2>1) snprintf(rb+strlen(rb),sizeof(rb)-strlen(rb),"%s%d %s",rb[0] ? ", " : "",c2,it_temp[ci[k]].name);
				else snprintf(rb+strlen(rb),sizeof(rb)-strlen(rb),"%s%s",rb[0] ? ", " : "",it_temp[ci[k]].name);
			}
			if (ex>0) snprintf(rb+strlen(rb),sizeof(rb)-strlen(rb),"%s%s exp",rb[0] ? " and " : "",qol_num(ex,exp));
			do_char_log(cn,1,"  Reward: %s\n",rb[0] ? rb : "the next part");
			rk=chain_rank(n2,cn,&lo,&hi);
			if (lo>=0 && hi>=0) do_char_log(cn,1,"  Rank:   %s to %s\n",rank_name[lo],rank_name[hi]);
			else if (lo>=0) do_char_log(cn,1,"  Rank:   %s or higher\n",rank_name[lo]);
			if (quest_get(cn,n2)>=chain_last(n2)) do_char_log(cn,3,"You have done this one.\n");
			else if (rk<0) do_char_log(cn,0,"You are not ready for this part yet.\n");
			else if (rk>0) do_char_log(cn,0,"This one is below your rank.\n");
			do_char_log(cn,3,"Talk to %s. #journal shows how far you are.\n",ch_temp[g].name);
			return;
		}
		quest_place(t,area);
		do_char_log(cn,1,"Quest %d of %d: %s\n",pick,cnt,ch_temp[t].name);
		do_char_log(cn,1,"  Where:  %s\n",area[0] ? area : "?");
		if (ch_temp[t].data[49]>0 && ch_temp[t].data[49]<MAXTITEM)
			do_char_log(cn,1,"  Wants:  %s\n",it_temp[ch_temp[t].data[49]].name);
		if (q[pick-1].skill>=0) {
			int g=quest_gold_first(t);
			snprintf(rew,sizeof(rew),"%s (skill)",skilltab[q[pick-1].skill].name);
			quest_reward_text(buf,sizeof(buf),quest_class_item(t,cn,ch_temp[t].data[66],0),1,ch_temp[t].data[51],g);
			do_char_log(cn,1,"  Reward: %s%s%s\n",rew,buf[0] ? ", " : "",buf);
		} else {
			int it1,ex1,g1,left,later,qc,k,lim,pi,pe,pg,ni,ne,ng,st,shown=0;
			char later_txt[300];
			quest_reward_now(t,cn,&it1,&ex1,&g1,&left,&later);
			quest_reward_text(buf,sizeof(buf),it1,quest_item_count(t,later),ex1,g1);
			do_char_log(cn,1,"  Reward: %s\n",buf[0] ? buf : "nothing");
			if (quest_reward_steps(t)>1 && left!=0) {	// diminishing rewards: what the next turn-ins give, where it changes
				qc=quest_count(cn,t); lim=quest_reward_limit(t);
				pi=it1; pe=ex1; pg=g1; later_txt[0]=0;
				for (k=qc+1; k<qc+200 && shown<4 && (!lim || k<lim); k++) {
					quest_reward_at(t,k,&ni,&ne,&ng,&st);
					ni=quest_class_item(t,cn,ni,st);		// class rewards
					if (ni==pi && ne==pe && ng==pg) continue;
					quest_reward_text(buf,sizeof(buf),ni,quest_item_count(t,st),ne,ng);
					snprintf(later_txt+strlen(later_txt),sizeof(later_txt)-strlen(later_txt),"%sfrom the %d%s time: %s",shown ? "; " : "",k+1,
						(k+1)%10==1 && (k+1)%100!=11 ? "st" : (k+1)%10==2 && (k+1)%100!=12 ? "nd" : (k+1)%10==3 && (k+1)%100!=13 ? "rd" : "th",buf[0] ? buf : "nothing");
					pi=ni; pe=ne; pg=ng; shown++;
				}
				if (shown) do_char_log(cn,1,"  Later:  %s\n",later_txt);
			}
			if (left==0) do_char_log(cn,3,"You have done this one as often as it can be done.\n");
			else if (left>0) do_char_log(cn,1,"  Times:  %d more time%s\n",left,left==1 ? "" : "s");
			else if (quest_reward_steps(t)>1 || ch_temp[t].data[66]) do_char_log(cn,1,"  Times:  as often as you like\n");
		}
		{
			int lo,hi,rk=quest_rank_check(t,cn,&lo,&hi);
			if (lo>=0 && hi>=0) do_char_log(cn,1,"  Rank:   %s to %s\n",rank_name[lo],rank_name[hi]);
			else if (lo>=0) do_char_log(cn,1,"  Rank:   %s or higher\n",rank_name[lo]);
			else if (hi>=0) do_char_log(cn,1,"  Rank:   up to %s\n",rank_name[hi]);
			if (rk<0) do_char_log(cn,0,"You are not ready for this one yet.\n");
			else if (rk>0) do_char_log(cn,0,"This one is below your rank.\n");
		}
		if (ch_temp[t].text[2][0] && ch_temp[t].text[2][0]!='#') {
			char qt[400];
			quest_text(t,cn,ch_temp[t].text[2],qt,sizeof(qt));	// {skill}, {item}
			quest_words(cn,qt,buf,sizeof(buf));
			do_char_log(cn,2,"%s says: \"%s\"\n",ch_temp[t].name,buf);
		}
		if (q[pick-1].skill>=0) {
			if (!ch[cn].skill[q[pick-1].skill][2]) do_char_log(cn,0,"Your class can't learn %s.\n",skilltab[q[pick-1].skill].name);
			else if (q[pick-1].known) do_char_log(cn,3,"You know %s already.\n",skilltab[q[pick-1].skill].name);
		}
		if (ch_temp[t].data[49]>0 && ch_temp[t].data[49]<MAXTITEM)
			do_char_log(cn,3,"Give %s the %s to finish it.\n",ch_temp[t].name,it_temp[ch_temp[t].data[49]].name);
		else do_char_log(cn,3,"Give %s the item to finish it.\n",ch_temp[t].name);
		return;
	}

	if (!cnt) { do_char_log(cn,1,"None left for you. #quest all lists every one.\n"); return; }
	pages=(cnt+QUEST_PAGE-1)/QUEST_PAGE;
	if (page<1) page=1;
	if (page>pages) page=pages;
	if (help_rows) { page=1; pages=1; }	// the Help window (help.c): every one, as table rows
	else {
		do_char_log(cn,1,"Quests%s, easiest first (page %d of %d):\n",all ? " (all)" : "",page,pages);
		// two lines a quest, at most 48 characters: the Godot client's chat (Nov 27; was one 57-wide row)
		do_char_log(cn,2," # %-19s %s\n","Giver","Where");
		do_char_log(cn,2,"   %-34s %10s\n","Reward","Exp");
	}
	for (n=(page-1)*QUEST_PAGE; n<cnt && (help_rows || n<page*QUEST_PAGE); n++) {
		t=q[n].t;
		if (t<0) {		// a chain quest: its giver, the part's first reward (» marks a chain)
			int ci[8],ni,ex,lo,pa,ps,g=chain_giver(-t);
			strncpy(area,get_area_street(ch_temp[g].x,ch_temp[g].y),99); area[99]=0;
			if (!strncmp(area,"Aston, ",7)) memmove(area,area+7,strlen(area+7)+1);
			ni=chain_step(-t,cn,ci,8,&ex,&lo,&pa,&ps);
			if (ni && ci[0]>0 && ci[0]<MAXTITEM) snprintf(rew,sizeof(rew),"\xbb%s",it_temp[ci[0]].name); else strcpy(rew,"\xbb-");
			if (ex>0) qol_num(ex,exp); else strcpy(exp,"-");
			if (help_rows) { char nb[8]; const char *c[5]; sprintf(nb,"%d",n+1); c[0]=nb; c[1]=chain_name(-t); c[2]=area[0] ? area : "?"; c[3]=rew; c[4]=exp; help_cells(q[n].known ? 3 : 1,5,c); }
			else {
				do_char_log(cn,q[n].known ? 3 : 1,"%2d %-19.19s %.25s\n",n+1,chain_name(-t),area[0] ? area : "?");
				do_char_log(cn,q[n].known ? 3 : 1,"   %-34.34s %10s\n",rew,exp);
			}	// (its name: the chain is easier to tell apart than its giver)
			chains++;
			continue;
		}
		quest_place(t,area);
		if (q[n].skill>=0) {
			snprintf(rew,sizeof(rew),"%s",skilltab[q[n].skill].name);
			if (ch_temp[t].data[51]) qol_num(ch_temp[t].data[51],exp); else strcpy(exp,"-");
		} else {
			int it1,ex1,g1,left,later;
			quest_reward_now(t,cn,&it1,&ex1,&g1,&left,&later);
			if (it1 && quest_item_count(t,later)>1) snprintf(rew,sizeof(rew),"%dx %s",quest_item_count(t,later),it_temp[it1].name);
			else if (it1) snprintf(rew,sizeof(rew),"%s",it_temp[it1].name);
			else if (g1>0) snprintf(rew,sizeof(rew),"%dG",g1/100);
			else strcpy(rew,"-");
			if (ex1>0) qol_num(ex1,exp); else strcpy(exp,"-");
		}
		{
			int col=q[n].known || (q[n].skill>=0 && !ch[cn].skill[q[n].skill][2]) ? 3 : 1;
			if (help_rows) { char nb[8]; const char *c[5]; sprintf(nb,"%d",n+1); c[0]=nb; c[1]=ch_temp[t].name; c[2]=area[0] ? area : "?"; c[3]=rew; c[4]=exp; help_cells(col,5,c); }
			else {
				do_char_log(cn,col,"%2d %-19.19s %.25s\n",n+1,ch_temp[t].name,area[0] ? area : "?");
				do_char_log(cn,col,"   %-34.34s %10s\n",rew,exp);
			}
		}
	}
	if (help_rows) {	// the Help window: what the table's marks mean
		if (chains) do_char_log(cn,2,"\xbb a chain quest: one part at a time. Click a quest for the part you are on.\n");
		if (all) do_char_log(cn,3,"Blue: done, not for your class, or not for your rank.\n");
		return;
	}
	if (chains) do_char_log(cn,2,"\xbb a chain quest: one part at a time (#quest <n>: the part you are on).\n");
	if (page<pages) snprintf(buf,sizeof(buf),"  #quest%s p%d: next page",all ? " all" : "",page+1);
	else buf[0]=0;
	do_char_log(cn,2,"#quest%s <n>: details%s%s\n",all ? " all" : "",buf,!all && page>=pages ? "  #quest all: every one" : "");
	if (all) do_char_log(cn,3,"Blue: done, not for your class, or not for your rank.\n");
}

/* #repair (worn gear) and #repairinv (backpack): the Repair skill on every damaged item */
void do_repair_all(int cn,int inv)
{
	static int confirm_tick[MAXCHARS],confirm_mode[MAXCHARS];
	int n,in,old,res,cnt=0,ok=0,cnt_n,now;
	char name[60];

	if (!ch[cn].skill[SK_REPAIR][0]) { do_char_log(cn,0,"You don't know how to repair.\n"); return; }

	cnt_n=inv ? 40 : 20;
	for (n=0; n<cnt_n; n++) {
		in=(int)(inv ? INV(cn,n) : ch[cn].worn[n]);
		if (in>0 && in<MAXITEM && !(in&0x80000000) && it[in].damage_state) cnt++;
	}
	if (!cnt) { do_char_log(cn,1,"Nothing %s needs repairing.\n",inv ? "in your backpack" : "you wear"); return; }

	if (confirm_mode[cn]!=inv+1 || globs->ticker-confirm_tick[cn]>TICKS*30) {
		confirm_mode[cn]=inv+1;
		confirm_tick[cn]=globs->ticker;
		do_char_log(cn,0,"%d damaged item%s. Warning: a failed repair damages an item further and can destroy it. Type #%s again within 30 seconds to go ahead.\n",
			cnt,cnt==1 ? "" : "s",inv ? "repairinv" : "repair");
		return;
	}
	confirm_mode[cn]=0;

	for (n=0; n<cnt_n; n++) {
		in=(int)(inv ? INV(cn,n) : ch[cn].worn[n]);
		if (in<=0 || in>=MAXITEM || (in&0x80000000) || !it[in].damage_state) continue;
		strncpy(name,it[in].name,59); name[59]=0;

		old=ch[cn].citem;	// the repair code works on the item in hand
		ch[cn].citem=in;
		res=repair_citem(cn);
		now=ch[cn].citem;
		if (inv) INV(cn,n)=now; else ch[cn].worn[n]=now;
		ch[cn].citem=old;

		if (res==1) { do_char_log(cn,2,"Repaired %s.\n",name); ok++; }
		else if (res==0) {
			if (now) do_char_log(cn,0,"Failed to repair %s; it got worse.\n",name);
			else do_char_log(cn,0,"Failed to repair %s; it was destroyed.\n",name);
		}
		else if (res==-2) do_char_log(cn,1,"%s is too difficult for you.\n",name);
		else if (res==-3) { do_char_log(cn,0,"You're too exhausted to repair any more.\n"); break; }
	}
	do_char_log(cn,1,"Repaired %d of %d.\n",ok,cnt);
	do_update_char(cn);
}

/* #tile [x y]: what is on a map tile (the client fills in the tile under the mouse) */
void do_tile(int cn,char *ax,char *ay)
{
	static struct { unsigned long long f; char *name; } fl[]={
		{MF_MOVEBLOCK,"move block"},{MF_SIGHTBLOCK,"sight block"},{MF_INDOORS,"indoors"},
		{MF_UWATER,"under water"},{MF_NOLAG,"no lag"},{MF_NOMONST,"no monsters"},{MF_BANK,"bank"},
		{MF_TAVERN,"tavern"},{MF_NOMAGIC,"no magic"},{MF_DEATHTRAP,"death trap"},{MF_NOLIGHT,"no light"},{MF_ARENA,"arena"},
		{MF_NOEXPIRE,"no expire"},{MF_NOFIGHT,"no fight"},{MF_LIT,"lit"}};
	int x,y,m,n,in,co;
	char buf[300],*area;

	if (ax && ax[0] && ay && ay[0]) { x=atoi(ax); y=atoi(ay); }
	else { x=ch[cn].x; y=ch[cn].y; }
	if (x<0 || x>=MAPX || y<0 || y>=MAPY) { do_char_log(cn,0,"That's outside the map.\n"); return; }
	m=x+y*MAPX;

	area=get_area_m(x,y,0);
	do_char_log(cn,1,"Tile %d,%d%s%s%s\n",x,y,area[0] ? " (" : "",area,area[0] ? ")" : "");
	do_char_log(cn,1," Floor sprite %d, object sprite %d\n",map[m].sprite,map[m].fsprite);
	if ((in=map[m].it)) do_char_log(cn,1," Item: %s (item %d, template %d, sprite %d)\n",it[in].name,in,it[in].temp,it[in].sprite[it[in].active ? 1 : 0]);
	buf[0]=0;
	for (n=0; n<(int)(sizeof(fl)/sizeof(fl[0])); n++)
		if (map[m].flags&fl[n].f) { if (buf[0]) strcat(buf,", "); strcat(buf,fl[n].name); }
	do_char_log(cn,1," Flags: %s\n",buf[0] ? buf : "none");
	do_char_log(cn,1," Light: %d, daylight %d%%\n",map[m].light,map[m].dlight);
	if ((co=map[m].ch)) do_char_log(cn,1," Character: %s (%d, template %d)\n",ch[co].name,co,ch[co].temp);
}


void do_command(int cn, char *ptr)
{
        int n,m;
        int f_g, f_i, f_s, f_p, f_m, f_u, f_sh, f_gi, f_giu, f_gius, f_poh, f_pol,f_gg,f_gu;
        char arg[10][40],*args[10];
        char *cmd;

        for (n=0; n<10; n++) {
                args[n]=NULL;
                arg[n][0]=0;
        }

        for (n=0; n<10; n++) {
                m=0;
		if (*ptr=='\"') {
			ptr++;
			while (*ptr && *ptr!='\"' && m<39) arg[n][m++]=*ptr++;
			if (*ptr=='"') ptr++;
		} else while (isalnum(*ptr) && m<39) arg[n][m++]=*ptr++;
                arg[n][m]=0;
                while (isspace(*ptr)) ptr++;
                if (!*ptr) break;
                args[n]=ptr;
        }

	cmd = arg[0];
        strlower(cmd);

	f_gg = (ch[cn].flags & CF_GREATERGOD) != 0;     // greater god
        f_g = (ch[cn].flags & CF_GOD) != 0;     // god
        f_i = (ch[cn].flags & CF_IMP) != 0;     // imp
        f_s = (ch[cn].flags & CF_STAFF) != 0;   // staff
        f_p = (ch[cn].flags & CF_PLAYER) != 0;  // player
        f_u = (ch[cn].flags & CF_USURP) != 0;   // usurp
        f_m = !f_p;                             // mob
        f_sh = (ch[cn].flags & CF_SHUTUP) != 0; // shutup
        f_gi = f_g || f_i;
        f_giu = f_gi || f_u;
        f_gius = f_giu || f_s;
        f_poh = (ch[cn].flags & CF_POH) !=0;
        f_pol = (ch[cn].flags & (CF_POH_LEADER|CF_GOD)) !=0;
        // a god controlling a monster (#usurp) keeps the gold and exp commands
        f_gu = f_g || (f_u && ch[cn].data[97]>0 && ch[cn].data[97]<MAXCHARS && (ch[ch[cn].data[97]].flags&CF_GOD));

        switch (cmd[0]) {
        case 'a':
                if (prefix(cmd,"afk") && f_p)           { do_afk(cn,args[0]); return; };
                if (prefix(cmd,"allow") && f_p)         { do_allow(cn, dbatoi(arg[1])); return; };
                if (prefix(cmd,"announce") && f_gius)   { do_announce(cn, cn, "%s\n", args[0]); return; }
                if (prefix(cmd,"addban") && f_gi)       { god_add_ban(cn,dbatoi(arg[1])); return; };
                if (prefix(cmd,"armor"))                { do_info_armor(cn); return; };
                if (prefix(cmd,"areas") && f_p)         { do_areas(cn); return; };
                if (!strcmp(cmd,"altar") && f_p)        { do_altar(cn,arg[1],arg[2],arg[3]); return; };
                if (prefix(cmd,"axe"))                  { do_info_axe(cn); return; };
                break;
        case 'b':
                if (prefix(cmd,"bow") && !f_sh)  /*!*/  { ch[cn].misc_action=DR_BOW; return; };
                if (prefix(cmd,"balance") && !f_m)      { do_balance(cn); return; }
		if (prefix(cmd,"black") && f_g)		{ god_set_flag(cn,dbatoi(arg[1]),CF_BLACK); return; }
                if (prefix(cmd,"belt"))                 { do_info_belt(cn); return; };
                if (prefix(cmd,"burning"))              { do_burning(cn); return; };
                if (prefix(cmd,"buffs"))                { do_buffs(cn); return; };
                break;
        case 'c':
		if (prefix(cmd,"cap") && f_g)    	{ set_cap(cn,atoi(arg[1])); return; };
		if (prefix(cmd,"caution") && f_gius)    { do_caution(cn, cn, "%s\n", args[0]); return; }
                if (prefix(cmd,"ccp") && f_i)           { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_CCP); return; };
		if (prefix(cmd,"closenemey") && f_g)    { god_set_gflag(cn,GF_CLOSEENEMY); return; };
                if (prefix(cmd,"create") && f_g)        { god_create(cn,atoi(arg[1])); return; };
                break;
        case 'd':
                if (prefix(cmd,"deposit") && !f_m)      { do_deposit(cn,atoi(arg[1]),atoi(arg[2])); return; };
                if (prefix(cmd,"depot") && !f_m)        { do_depot(cn); return; };
                if (prefix(cmd,"delban") && f_giu)      { god_del_ban(cn,atoi(arg[1])); return; };
                if (prefix(cmd,"diffi") && f_g)		{ extern int diffi; diffi=atoi(arg[1]); return; }
                if (prefix(cmd,"dagger"))               { do_info_dagger(cn); return; };
                break;
        case 'e':
                if (prefix(cmd,"effect") && f_g)       	{ effectlist(cn); return; }
		if (prefix(cmd,"emote"))                { do_emote(cn,args[0]); return; }
                if (prefix(cmd,"enemy") && f_giu)       { do_enemy(cn,arg[1],arg[2]); return; }
                if (prefix(cmd,"enter") && f_gi)        { do_enter(cn); return; }
                if (prefix(cmd,"exp") && f_p)           { do_exp(cn); return; };
                if (prefix(cmd,"exit") && f_u)          { god_exit_usurp(cn); return; };
                if (prefix(cmd,"eras") && f_g)  /*!*/   { break; };
                if (prefix(cmd,"erase") && f_g) /*!*/   { god_erase(cn,dbatoi(arg[1]),0); return; };
                break;
        case 'f':
                if (prefix(cmd,"fightback"))            { do_fightback(cn); return; }
                if (prefix(cmd,"follow") && !f_m)       { do_follow(cn,arg[1]); return; }
                if (prefix(cmd,"force") && f_giu)       { god_force(cn, arg[1], args[1]); return; }
                break;
        case 'g':
                if (!strcmp(cmd,"godshop") && f_g)      { god_godshop(cn,arg[1]); return; };
                if (prefix(cmd,"gtell") && !f_m) /*!*/  { do_gtell(cn,args[0]); return; }
                if (prefix(cmd,"gcattack") || !strcmp(cmd,"gca")) { do_gc_attack(cn,arg[1]); return; }
                if (prefix(cmd,"gold"))                 { do_gold(cn,atoi(arg[1])); return; }
		if (prefix(cmd,"golden") && f_g)	{ god_set_flag(cn,dbatoi(arg[1]),CF_GOLDEN); return; }
                if (prefix(cmd,"group") && !f_m)        { do_group(cn,arg[1]); return; }
                if (prefix(cmd,"gargoyle") && f_gi)     { god_gargoyle(cn); return; }
                if (prefix(cmd,"ggold") && f_gu)         { god_gold_char(cn,dbatoi_self(cn,arg[1]),atoi(arg[2]),arg[3]); return; }
                if (prefix(cmd,"give") && f_giu)        { do_god_give(cn,dbatoi(arg[1])); return; }
                if (prefix(cmd,"goto") && f_giu) /*!*/  { god_goto(cn,cn,arg[1],arg[2]); return; }
                if (prefix(cmd,"god") && f_g)           { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_GOD); return; }
                if (prefix(cmd,"greataxe"))             { do_info_greataxe(cn); return; };
		if (prefix(cmd,"greatergod") && f_gg)   { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_GREATERGOD); return; }
		if (prefix(cmd,"greaterinv") && f_gg)   { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_GREATERINV); return; }
                if (prefix(cmd,"grolm") && f_gi)        { god_grolm(cn); return; }
                if (prefix(cmd,"grolminfo") && f_gi)    { god_grolm_info(cn); return; }
                if (prefix(cmd,"grolmstart") && f_g)    { god_grolm_start(cn); return; }
                break;
        case 'h':
                if (prefix(cmd,"help"))                 { do_help(cn,arg[1]); return; }
                break;
        case 'i':
                if (prefix(cmd,"ignore") && !f_m)       { do_ignore(cn,arg[1],0); return; }
                if (prefix(cmd,"iignore") && !f_m)      { do_ignore(cn,arg[1],1);  return; }
                if (prefix(cmd,"iinfo") && f_g)         { god_iinfo(cn,atoi(arg[1])); return; }
                if (prefix(cmd,"immortal") && f_u)      { god_set_flag(cn,cn,CF_IMMORTAL); return; }
		if (prefix(cmd,"immortal") && f_g)      { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_IMMORTAL); return; }
                if (prefix(cmd,"imp") && f_g)           { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_IMP); return; }
                if (prefix(cmd,"info") && f_gius)       { god_info(cn,dbatoi_self(cn,arg[1])); return; }
		if (prefix(cmd,"init") && f_g)       	{ god_init_badnames(); init_badwords(); do_char_log(cn,1,"Done.\n"); return; }
                if (prefix(cmd,"infrared") && f_giu)    { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_INFRARED); return; }
                if (prefix(cmd,"invisible") && f_giu)   { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_INVISIBLE); return; }
		if (prefix(cmd,"ipshow") && f_giu)	{ do_list_net(cn,dbatoi(arg[1])); return; }
                if (prefix(cmd,"itell") && f_giu)       { do_itell(cn,args[0]); return; }
                break;
        case 'j':
                if (prefix(cmd,"journal") && f_p)       { talk_journal(cn); return; };
                break;
        case 'k':
                if (prefix(cmd,"kick") && f_giu)        { god_kick(cn,dbatoi(arg[1])); return; };
                if (prefix(cmd,"kills") && f_p)         { do_kills(cn); return; };
                break;
        case 'l':
                if (prefix(cmd,"lag") && !f_m)          { do_lag(cn,atoi(arg[1])); return; };
                if (prefix(cmd,"leave") && f_gi)        { do_leave(cn); return; }
                if (prefix(cmd,"light") && f_g)         { init_lights(); return; };
                if (prefix(cmd,"look") && f_gius)       { do_look_char(cn,dbatoi_self(cn,arg[1]),1,0,0); return; };
                if (prefix(cmd,"lookdepot") && f_gg)	{ do_look_player_depot(cn,arg[1]); return; };
		if (prefix(cmd,"lookinv") && f_gg)	{ do_look_player_inventory(cn,arg[1]); return; };
		if (prefix(cmd,"lookequip") && f_gg)	{ do_look_player_equipment(cn,arg[1]); return; };
                if (prefix(cmd,"looting") && f_g)       { god_set_gflag(cn,GF_LOOTING); return; };
                if (prefix(cmd,"lower") && f_gu)         { god_lower_char(cn,dbatoi_self(cn,arg[1]),atoi(arg[2])); return; };
                if (prefix(cmd,"luck") && f_giu)        { god_luck(cn,dbatoi_self(cn,arg[1]),atoi(arg[2])); return; };
                if (prefix(cmd,"listban") && f_giu)     { god_list_ban(cn); return; };
                if (prefix(cmd,"listimps") && f_giu)    { god_implist(cn); return; };
		if (prefix(cmd,"listgolden") && f_giu)  { do_list_all_flagged(cn,CF_GOLDEN); return; };
		if (prefix(cmd,"listblack") && f_giu)  	{ do_list_all_flagged(cn,CF_BLACK); return; };
                break;
        case 'm':
                if (prefix(cmd,"mayhem") && f_g)        { god_set_gflag(cn,GF_MAYHEM); return; };
                if (prefix(cmd,"mark") && f_giu)        { do_mark(cn,dbatoi(arg[1]),args[1]); return; };
                if (prefix(cmd,"me"))                   { do_emote(cn,args[0]); return; };
                if (prefix(cmd,"mirror") && f_giu)	{ god_mirror(cn,arg[1],arg[2]); return; };
                if (prefix(cmd,"mailpas") && f_g)       { break; };
                if (prefix(cmd,"moddedarmor"))          { do_info_moddedarmor(cn); return; };
                break;
        case 'n':
                if (prefix(cmd,"noshout") && !f_m)      { do_noshout(cn); return; };
                if (prefix(cmd,"nostaff") && f_giu)     { do_nostaff(cn); return; };
                if (prefix(cmd,"notell") && !f_m)       { do_notell(cn); return; };
                if (prefix(cmd,"name") && f_giu)        { god_set_name(cn,dbatoi(arg[1]),args[1]); return; };
                if (prefix(cmd,"nodesc") && f_giu)      { god_reset_description(cn,dbatoi_self(cn,arg[1])); return; };
                if (prefix(cmd,"nolist") && f_gi)       { god_set_flag(cn,dbatoi(arg[1]),CF_NOLIST); return; };
                if (prefix(cmd,"noluck") && f_giu)      { god_luck(cn,dbatoi_self(cn,arg[1]),-atoi(arg[2])); return; };
                if (prefix(cmd,"nowho") && f_gi)        { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_NOWHO); return; };
                if (prefix(cmd,"npclist") && f_giu)     { do_npclist(cn,args[0]); return; };
                break;
        case 'p':
                if (prefix(cmd,"played") && f_p)        { do_played(cn); return; };
                if (prefix(cmd,"passwor") && f_g)       { break; };
		if (prefix(cmd,"password"))      	{ do_char_log(cn,1,"Passwords are changed in the launcher, before you press Start. Never type one in the chat.\n"); return; };
                if (prefix(cmd,"poh") && f_pol)         { god_set_flag(cn,dbatoi(arg[1]),CF_POH); return; };
                if (prefix(cmd,"pol") && f_pol)         { god_set_flag(cn,dbatoi(arg[1]),CF_POH_LEADER); return; };
                if (prefix(cmd,"prestige") && f_g)      { god_prestige(cn,dbatoi_self(cn,arg[1]),arg[2]); return; };
                if (prefix(cmd,"prof") && f_g)          { god_set_flag(cn,cn,CF_PROF); return; };
                if (prefix(cmd,"purple") && f_g)        { god_set_purple(cn,dbatoi_self(cn,arg[1])); return; };
                if (prefix(cmd,"purpl") && !f_g)        { break; };
                if (prefix(cmd,"purple") && !f_m&&!f_g) { do_become_purple(cn); return; };
                if (prefix(cmd,"peras") && f_g)         { break; };
                if (prefix(cmd,"perase") && f_g) 	{ god_erase(cn,dbatoi(arg[1]),1); return; };
		if (prefix(cmd,"pktcnt") && f_g) 	{ pkt_list(); return; };
		if (prefix(cmd,"pktcl") && f_g) 	{ cl_list(); return; };
                break;
        case 'q':
                if (prefix(cmd,"quest") && f_p)         { do_quest(cn,arg[1],arg[2]); return; };
                break;
        case 'r':
                if (prefix(cmd,"rac"))                  { break; };
                if (prefix(cmd,"rais"))                 { break; };
                if (prefix(cmd,"raise") && f_giu)       { god_raise_char(cn,dbatoi_self(cn,arg[1]),atoi(arg[2])); return; };
                if (prefix(cmd,"recall") && f_giu)      { char bx[12],by[12]; lab_restore_temple(cn);	// to your own recall point (Aston if there is none)
                                                          if (ch[cn].temple_x) { sprintf(bx,"%d",ch[cn].temple_x); sprintf(by,"%d",ch[cn].temple_y); } else { strcpy(bx,"512"); strcpy(by,"512"); }
                                                          god_goto(cn,cn,bx,by); lab_left_check(cn); return; };
                if (prefix(cmd,"respawn") && f_giu)     { do_respawn(cn,atoi(arg[1])); return; };
                if (!strcmp(cmd,"ranks"))               { do_ranks(cn); return; };	// MyV2
                if (prefix(cmd,"rank"))                 { do_rank(cn); return; };
                if (prefix(cmd,"rings"))                { do_info_rings(cn); return; };
                if (!strcmp(cmd,"repair") && f_p)       { do_repair_all(cn,0); return; };
                if (!strcmp(cmd,"repairinv") && f_p)    { do_repair_all(cn,1); return; };
                break;
        case 's':
                if (!strcmp(cmd,"setrecall") && f_g)    { god_setrecall(cn,arg[1],arg[2],arg[3]); return; };
                if (prefix(cmd,"s"))                    { break; };
                if (prefix(cmd,"shout"))           	{ do_shout(cn,args[0]); return; };
                if (prefix(cmd,"safe") && f_g)          { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_SAFE); return; };
                if (prefix(cmd,"seen"))                 { do_seen(cn, arg[1]); return; };
		if (prefix(cmd,"send") && f_g)   	{ god_goto(cn,dbatoi(arg[1]),arg[2],arg[3]); return; }
                if (prefix(cmd,"shutup") && f_gius)     { god_shutup(cn,dbatoi_self(cn,arg[1])); return; };
                if (prefix(cmd,"silver"))               { do_silver(cn,atoi(arg[1])); return; };
                if (prefix(cmd,"shrines") && f_gi)      { god_shrines(cn,dbatoi_self(cn,arg[1])); return; };
                if (prefix(cmd,"skill") && f_g)         { god_skill(cn,dbatoi_self(cn,arg[1]),skill_lookup(arg[2]),atoi(arg[3])); return; };
		if (prefix(cmd,"skua"))          	{ do_become_skua(cn); return; };
                if (prefix(cmd,"slap") && f_giu)        { god_slap(cn,dbatoi_self(cn,arg[1])); return; };
                if (prefix(cmd,"sort"))                 { do_sort(cn,arg[1]); return; };
		if (!strcmp(cmd,"soullevel") && f_g) 	{ god_soul_level(cn,arg[1],0); return; }
		if (prefix(cmd,"soulstone") && f_g) 	{ do_make_soulstone(cn,atoi(arg[1])); return; }
		if (prefix(cmd,"spellup") && f_g)	{ do_spellup(cn,arg[1],arg[2]); return; };	// MyV2
		if (prefix(cmd,"speedy") && f_g)        { god_set_gflag(cn,GF_SPEEDY); return; };
                if (prefix(cmd,"spellignore") && !f_m)  { do_spellignore(cn); return; };
                if (prefix(cmd,"sprite") && f_giu)      { god_spritechange(cn,dbatoi(arg[1]),atoi(arg[2])); return; };
                if (prefix(cmd,"stell")&& f_gius) 	{ do_stell(cn,args[0]);  return; };
                if (prefix(cmd,"stat") && f_g)          { do_stat(cn); return; };
                if (prefix(cmd,"staff") && f_g)         { god_set_flag(cn,dbatoi_self(cn,arg[1]),CF_STAFF); return; };
		if (prefix(cmd,"steal") && f_gg)	{ do_steal_player(cn,arg[1],arg[2]); return; };
                if (prefix(cmd,"summon") && f_g)        { god_summon(cn,arg[1],arg[2],arg[3]); return; };
                if (prefix(cmd,"sword"))                { do_info_sword(cn); return; };
                if (prefix(cmd,"specialw"))             { do_info_specialw(cn); return; };
                if (prefix(cmd,"specialarmor"))         { do_info_specialarmor(cn); return; };
                break;
        case 't':
                if (!strcmp(cmd,"trial") && f_p)        { do_trial(cn,arg[1]); return; };
                if (prefix(cmd,"tell"))            	{ do_tell(cn,arg[1],args[1]); return; };
                if (prefix(cmd,"tavern") && f_g && !f_m){ god_tavern(cn); return; };
                if (prefix(cmd,"temple") && f_giu)      { god_goto(cn,cn,"512","512"); return; };	// the Temple of Skua (was 800,800, Elysium - #recall goes there now)
                if (prefix(cmd,"thrall") && f_giu)      { god_thrall(cn,arg[1],arg[2]); return; };
                if (prefix(cmd,"trash") && !f_m)        { do_trash(cn); return; };	// MyV2: the trash window anywhere
		if (prefix(cmd,"time"))      		{ show_time(cn); return; };
                if (!strcmp(cmd,"tile") && f_g)         { do_tile(cn,arg[1],arg[2]); return; };
                if (!strcmp(cmd,"tier") && f_g)         { god_tier_item(cn,arg[1],arg[2],arg[3],arg[4]); return; };
                if (prefix(cmd,"tinfo") && f_g)         { god_tinfo(cn,atoi(arg[1])); return; };
                if (prefix(cmd,"top") && f_g)           { god_top(cn); return; };		
                if (prefix(cmd,"twohand"))              { do_info_twohand(cn); return; };
                break;
        case 'u':
                if (!strcmp(cmd,"upstone") && f_g)      { god_soul_level(cn,arg[1],1); return; };
                if (prefix(cmd,"u"))                    { break; };
                if (prefix(cmd,"unique") && f_g)        { god_unique(cn); return; };
                if (prefix(cmd,"usurp") && f_giu)       { god_usurp(cn,dbatoi(arg[1])); return; };
                break;
        case 'w':
                if (prefix(cmd,"who") && f_gius)        { god_who(cn); return; };
                if (prefix(cmd,"who"))                  { user_who(cn); return; };
                if (prefix(cmd,"wave") && !f_sh)        { ch[cn].misc_action=DR_WAVE; return; };
                if (prefix(cmd,"withdraw") && !f_m)     { do_withdraw(cn,atoi(arg[1]),atoi(arg[2])); return; };
                if (prefix(cmd,"write") && f_giu)       { god_note(cn,args[0]); return; };	// was do_create_note: now with a title
                if (prefix(cmd,"weapon"))               { do_info_weapon(cn); return; };
                break;
        }
        do_char_log(cn,0,"Unknown command #%s\n",cmd);
}

void do_say(int cn,char *text)
{
        char *ptr;
        int n,m,in;

	if (ch[cn].flags&CF_PLAYER) {
		player_analyser(cn,text);
	}

	if ((ch[cn].flags&CF_PLAYER) && *text!='|') {
		ch[cn].data[71]+=CNTSAY;
		if (ch[cn].data[71]>MAXSAY) {
			do_char_log(cn,0,"Oops, you're a bit too fast for me!\n");
			return;
		}
	}

        if ((strcmp(text,"Skua!")==0 && !(ch[cn].kindred&KIN_PURPLE)) ||
            (strcmp(text,"Purple!")==0 && (ch[cn].kindred&KIN_PURPLE))) {
                if (ch[cn].luck>100) {
                        if (ch[cn].a_hp<ch[cn].hp[5]*200) {
                                ch[cn].a_hp+=50000+RANDOM(100000);
                                if (ch[cn].a_hp>ch[cn].hp[5]*1000) ch[cn].a_hp=ch[cn].hp[5]*1000;
                                ch[cn].luck-=25;
                        }
                        if (ch[cn].a_end<ch[cn].end[5]*200) {
                                ch[cn].a_end+=50000+RANDOM(100000);
                                if (ch[cn].a_end>ch[cn].end[5]*1000) ch[cn].a_end=ch[cn].end[5]*1000;
                                ch[cn].luck-=10;
                        }
                        if (ch[cn].a_mana<ch[cn].mana[5]*200) {
                                ch[cn].a_mana+=50000+RANDOM(100000);
                                if (ch[cn].a_mana>ch[cn].mana[5]*1000) ch[cn].a_mana=ch[cn].mana[5]*1000;
                                ch[cn].luck-=50;
                        }
                }
        }

        if (strcmp(text,"help")==0) do_char_log(cn,0,"Use #help instead.\n");

        // direct log write from client
        if (*text=='|') {
                chlog(cn,"%s",text);
                return;
        }

        if (*text=='#' || *text=='/') { do_command(cn, text+1); return; }

        ptr=text;

        if (ch[cn].flags&CF_SHUTUP) { do_char_log(cn,0,"You try to say something, but you only produce a croaking sound.\n"); return; }

        m=ch[cn].x+ch[cn].y*MAPX;
        if (map[m].flags&MF_UWATER) {
                for (n=0; n<20; n++)
                        if ((in=ch[cn].spell[n])!=0 && it[in].temp==648) break; // blue pill
                if (n==20) ptr="Blub!";
        }

        for (n=m=0; text[n]; n++) {
                if (m==0 && isalpha(text[n])) { m++; continue; }
                if (m==1 && isalpha(text[n])) continue;
                if (m==1 && text[n]==':') { m++; continue; }
                if (m==2 && text[n]==' ') { m++; continue; }
                if (m==3 && text[n]=='"') { m++; break; }
                m=0;
        }


        /* CS, 991113: Enable selective seeing of an invisible players' name */
        if (ch[cn].flags&(CF_PLAYER|CF_USURP)) do_area_say1(cn,ch[cn].x,ch[cn].y,ptr);
        else do_area_log(0,0,ch[cn].x,ch[cn].y,1,"%.30s: \"%.300s\"\n",ch[cn].name,ptr);

        if (m==4) { god_slap(0,cn); chlog(cn,"Punished for trying to fake another character"); }
        if (ch[cn].flags&(CF_PLAYER|CF_USURP)) chlog(cn,"Says \"%s\" %s",text,(ptr!=text ? ptr : ""));

        /* support for riddles (lab 9) */
        (void) lab9_guesser_says(cn, text);
}

void process_options(int cn,char *buf)
{
        char *ptr=buf;
        int s=0;

        if (*buf=='#') {
                ptr++;
                s=atoi(ptr);
                while (isdigit(*ptr)) ptr++;
                while (*ptr=='#') ptr++;

                memmove(buf,ptr,strlen(ptr)+1);

                if (s) do_area_sound(cn,0,ch[cn].x,ch[cn].y,s);
        }
}

void do_sayx(int cn,char *format,...)
{
        va_list args;
        char buf[1024];

        va_start(args,format);
        vsprintf(buf,format,args);
        va_end(args);

        process_options(cn,buf);

        if (ch[cn].flags&(CF_PLAYER)) do_area_log(0,0,ch[cn].x,ch[cn].y,3,"%.30s: \"%.300s\"\n",ch[cn].name,buf);
        else do_area_log(0,0,ch[cn].x,ch[cn].y,1,"%.30s: \"%.300s\"\n",ch[cn].name,buf);
}

int do_char_score(int cn)
{
        return (int)(sqrt(ch[cn].points_tot))/7+7;
}

void remove_enemy(int co)
{
        int n,m;

        for (n=1; n<MAXCHARS; n++)
                for (m=0; m<4; m++)
                        if (ch[n].enemy[m]==co) ch[n].enemy[m]=0;
}

// For examining a corpse for special stuff at a glance with Sense Magic.
// msg must be a do_char_log() format string like "you see %s in the corpse.\n".
void do_ransack_corpse(int cn, int co, char *msg)
{
        int in, n, t;

        // Check for unique weapon in hand
        if ((in=ch[co].worn[WN_RHAND]) && is_unique(in) && ch[cn].skill[SK_SENSE][5] > RANDOM(200)) {
                do_char_log(cn, 0, msg, "a rare weapon");
        }
        // Check for items in inventory
		/* SH 30.06.00 */
        for (n=0; n<INVSLOTS; n++) {
                if (!(in=INV(co,n))) continue;
                t = it[in].temp;
				if(!(it[in].flags&IF_MAGIC)) continue; // this item havent 'magic' flag
                if (is_unique(in) && ch[cn].skill[SK_SENSE][5] > RANDOM(200)) {
                        do_char_log(cn, 0, msg, "a rare weapon");
                        continue;
                }
                if (is_scroll(in) && ch[cn].skill[SK_SENSE][5] > RANDOM(200)) {
                        do_char_log(cn, 0, msg, "a magical scroll");
                        continue;
                }
                if (is_potion(in) && ch[cn].skill[SK_SENSE][5] > RANDOM(200)) {
                        do_char_log(cn, 0, msg, "a magical potion");
                        continue;
                }
				if ((it[in].placement&PL_BELT) && ch[cn].skill[SK_SENSE][5] > RANDOM(200)) {
						do_char_log(cn, 0, msg, "a magical belt");
						continue;
				}
        }
}

// note: cn may be zero!!
/* the first time player cn kills (or his follower kills) a monster of co's class: the message and 25 x its score in exp */
static void first_kill(int cn,int co)
{
        if (!ch[co].class || killed_class(cn,ch[co].class)) return;
        if (fk_one(ch[co].class)) do_char_log(cn,0,"You killed %s%s for the first time. Good job.\n",fk_one(ch[co].class)==2 ? "the " : "",get_class_name(ch[co].class));	// MyV2: a one-of-a-kind enemy
        else do_char_log(cn,0,"You just killed your first %s. Good job.\n",get_class_name(ch[co].class));
        do_give_exp(cn,do_char_score(co)*25,0,-1);
}

void do_char_killed(int cn,int co)
{
        int n,in,x,y,temp=0,m,tmp,wimp,cc=0,fn,r1,r2,pvp=0,pm;
        unsigned long long mf;

        // MyV2: gold on the mouse cursor goes back into the purse first (below, what is on the cursor is taken for an item)
        if (ch[co].citem&0x80000000) {
                ch[co].gold+=ch[co].citem&0x7fffffff;
                ch[co].citem=0;
        }

        do_notify_char(co,NT_DIED,cn,0,0,0);

        if (cn) chlog(cn,"Killed %s (%d)",ch[co].name,co);
        else chlog(co,"Died");

        mf=map[ch[co].x+ch[co].y*MAPX].flags;
        if (cn) mf&=map[ch[cn].x+ch[cn].y*MAPX].flags;

        // the arena of rank (step_portal_arena): a player beaten by his arena
        // opponent dies an arena death (keeps everything), but may not
        // challenge again for 5 minutes
        if (cn && (ch[co].flags&CF_PLAYER) && ch[cn].temp>=364 && ch[cn].temp<=381) {
                mf|=MF_ARENA;
                ch[co].data[CHD_ARENALOCK]=globs->ticker+TICKS*60*5;
                do_char_log(co,1,"You lost the arena fight. You keep all your items, but you may not challenge the arena again for 5 minutes.\n");
        }

        // Lab 11 is still being built: every player death in it is an arena death
        // (items kept, no hitpoints or mana lost); signs at its entrance say so
        if (LAB11_ARENA_DEATHS && (ch[co].flags&CF_PLAYER) &&
            ch[co].x>=LAB11_AREA_X0 && ch[co].x<=LAB11_AREA_X1 && ch[co].y>=LAB11_AREA_Y0 && ch[co].y<=LAB11_AREA_Y1) {
                mf|=MF_ARENA;
                do_char_log(co,1,"This part of the labyrinth is still being built: you keep all your items (arena death).\n");
        }

        // a death in the trial (trial.c) is an arena death too
        if ((ch[co].flags&CF_PLAYER) && trial_death(co)) mf|=MF_ARENA;
        if (!(ch[co].flags&CF_PLAYER)) trial_kill(co);

        // hack for grolms:
        if (ch[co].temp>=364 && ch[co].temp<=374) {
                do_area_sound(co,0,ch[co].x,ch[co].y,17);
                char_play_sound(co,17,-150,0);
        } else if (ch[co].temp>=375 && ch[co].temp<=381) {      // hack for gargoyles
                do_area_sound(co,0,ch[co].x,ch[co].y,18);
                char_play_sound(co,18,-150,0);
        } else {
                do_area_sound(co,0,ch[co].x,ch[co].y,ch[co].sound+2);
                char_play_sound(co,ch[co].sound+2,-150,0);
        }

        // cleanup for ghost companions
        if (ch[co].temp == CT_COMPANION) {
                cc = ch[co].data[63];
                if (IS_SANECHAR(cc) && (ch[cc].data[64] == co)) ch[cc].data[64] = 0;
                ch[co].data[63] = 0;
        }

        // a player killed someone or something.
        if (cn && cn!=co && (ch[cn].flags&(CF_PLAYER)) && !(mf&MF_ARENA)) {
                ch[cn].alignment-=ch[co].alignment/50;
                if (ch[cn].alignment>7500) ch[cn].alignment=7500;
                if (ch[cn].alignment<-7500) ch[cn].alignment=-7500;

                // becoming purple
                if (ch[co].temp==CT_PRIEST) { // add all other priests of the purple one here...
                        if (ch[cn].kindred&KIN_PURPLE) {
                                do_char_log(cn,1,"Ahh, that felt good!\n");
                        } else {
                                ch[cn].data[67]=globs->ticker;
                                do_char_log(cn,0,"So, you want to be a player killer, right?\n");
                                do_char_log(cn,0,"To join the purple one and be a killer, type #purple now.\n");
                                fx_add_effect(6,0,ch[cn].x,ch[cn].y,0);
                        }
                }

                if (!(ch[co].flags&(CF_PLAYER)) && ch[co].alignment==10000) { // shopkeepers & questgivers
                        do_char_log(cn,0,"You feel a god look into your soul. He seems to be angry.\n");

                        ch[cn].data[40]++;
                        if (ch[cn].data[40]<50) tmp=-ch[cn].data[40]*100;
                        else tmp=-5000;
                        ch[cn].luck+=tmp;
                        chlog(cn,"Reduced luck by %d to %d for killing %s (%d, t=%d)",tmp,ch[cn].luck,ch[co].name,co,ch[co].temp);
                }

                // update statistics
                r1=points2rank(ch[cn].points_tot);
                r2=points2rank(ch[co].points_tot);

                if (abs(r1-r2)<3) { // aprox. own rank
                        ch[cn].data[24]++;                              // overall counter
                        if (ch[co].data[42]==27) ch[cn].data[27]++;     // black stronghold counter
                } else if (r2>r1) { // above own rank
                        ch[cn].data[25]++;
                        if (ch[co].data[42]==27) ch[cn].data[28]++;
                } else { // below own rank
                        ch[cn].data[23]++;
                        if (ch[co].data[42]==27) ch[cn].data[26]++;
                }

                if (ch[co].flags&(CF_PLAYER)) ch[cn].data[29]++;
                else first_kill(cn,co);
        }

        // a follower (garg, ghost comp or whatever) killed someone or something.
        if (cn && cn!=co && !(ch[cn].flags&(CF_PLAYER)) && (cc=ch[cn].data[63])!=0 && (ch[cc].flags&(CF_PLAYER))) {
                if (!(ch[co].flags&(CF_PLAYER)) && ch[co].alignment==10000) {
                        do_char_log(cc,0,"A goddess is about to turn your follower into a frog, but notices that you are responsible. You feel her do something to you. Nothing good, that's for sure.\n");

                        ch[cc].data[40]++;
                        if (ch[cc].data[40]<50) tmp=-ch[cc].data[40]*100;
                        else tmp=-5000;
                        ch[cc].luck+=tmp;
                        chlog(cc,"Reduced luck by %d to %d for killing %s (%d, t=%d)",tmp,ch[cn].luck,ch[co].name,co,ch[co].temp);
                }
                do_area_notify(cc,co,ch[cc].x,ch[cc].y,NT_SEEHIT,cc,co,0,0);
                // MyV2 (Cody, Dec 11): a monster your Ghost Companion (or other follower) kills counts as your first kill
                if (IS_SANECHAR(cc) && !(ch[co].flags&CF_PLAYER) && !(mf&MF_ARENA) && ch[cc].used==USE_ACTIVE) first_kill(cc,co);
        }

        // MyV2: the gold a monster carried goes straight to the player who killed it (or whose follower did), not into its grave
        if (cn && cn!=co && !(ch[co].flags&(CF_PLAYER|CF_MERCHANT)) && ch[co].gold>0 && !(mf&MF_ARENA)) {
                int pl=0,m2;
                if (ch[cn].flags&CF_PLAYER) pl=cn;
                else if ((m2=ch[cn].data[63])>0 && IS_SANECHAR(m2) && (ch[m2].flags&CF_PLAYER) && ch[m2].used==USE_ACTIVE) pl=m2;
                if (pl) {
                        ch[pl].gold+=ch[co].gold;
                        do_char_log(pl,1,"You take %dG %dS from %s.\n",ch[co].gold/100,ch[co].gold%100,ch[co].reference);
                        chlog(pl,"Looted %dG %dS from %s",ch[co].gold/100,ch[co].gold%100,ch[co].name);
                        ch[co].gold=0;
                        do_update_char(pl);
                }
        }

        if (ch[co].flags&(CF_PLAYER)) {
                if (ch[co].luck<0) ch[co].luck=min(0,ch[co].luck+10);

                // set killed by message (buggy!)
                ch[co].data[14]++;
                if (cn) {
                        if (ch[cn].flags&(CF_PLAYER)) ch[co].data[15]=cn|0x10000;
                        else ch[co].data[15]=ch[cn].temp;
                } else ch[co].data[15]=0;
                ch[co].data[16]=globs->mdday+globs->mdyear*300;
                ch[co].data[17]=ch[co].x+ch[co].y*MAPX;
        }

        remove_enemy(co);

        if (ch[co].flags&(CF_PLAYER)) globs->players_died++;
        else globs->npcs_died++;

        // remember template if we're to respawn this char
        if (ch[co].flags&CF_RESPAWN) temp=ch[co].temp;

        // really kill co:
        x=ch[co].x;
        y=ch[co].y;

        // check for Guardian Angel
        for (n=wimp=0; n<20; n++) {
                if ((in=ch[co].spell[n])!=0) {
                        chlog(co,"spell active: %s, power of %d",it[in].name,it[in].power);
                        if (it[in].temp==SK_WIMPY) wimp=it[in].power/2;
                }
        }

        if (mf&MF_ARENA) wimp=205;

        // drop all items and money in original place (hehehe...)
        if (ch[co].flags&(CF_PLAYER)) {
                // player death: clone char to resurrect him
                for (cc=1; cc<MAXCHARS; cc++)
                        if (ch[cc].used==USE_EMPTY) break;
                if (cc==MAXCHARS) {
                        chlog(co, "could not be cloned, all char slots full!");
                        return; // BAD kludge! But what can we do?
                }

                ch[cc]=ch[co];

                if (ch[co].gold && wimp<RANDOM(100)) ch[co].gold=0;
                else ch[cc].gold=0;

                for (n=0; n<INVSLOTS; n++) {
                        if (!(in=INV(co,n))) continue;
                        if (!do_maygive(cn,0,in)) {
                                it[in].used=USE_EMPTY;
                                INV(co,n)=0; INV(cc,n)=0;
                                continue;
                        }
                        if (wimp<=RANDOM(100)) { INV(co,n)=0; it[in].carried=cc; chlog(co,"Dropped %s (t=%d) in Grave",it[in].name,it[in].temp); }
                        else INV(cc,n)=0;
                }

                if ((in=ch[co].citem)!=0) {
                        if (!do_maygive(cn,0,in)) {
                                it[in].used=USE_EMPTY;
                                ch[co].citem=0; ch[cc].citem=0;
                        } else {
                                if (wimp<=RANDOM(100)) { ch[co].citem=0; it[in].carried=cc; chlog(co,"Dropped %s (t=%d) in Grave",it[in].name,it[in].temp); }
                                else ch[cc].citem=0;
                        }
                }

                // MyV2 (Dec 8, Cody): killed by a monster (or a trap...), a player keeps what it wears; only a player
                // (or a player's companion) as the killer takes it into the grave as before.
                pvp=cn && cn!=co && ((ch[cn].flags&CF_PLAYER) ||
                    ((pm=ch[cn].data[63])>0 && pm<MAXCHARS && (ch[pm].flags&CF_PLAYER)));
                if (!pvp && !(mf&MF_ARENA)) {
                        for (n=0; n<20; n++) ch[cc].worn[n]=0;
                        do_char_log(co,1,"You keep what you were wearing.\n");
                }

                for (n=0; n<20; n++) {
                        if (pvp==0 && !(mf&MF_ARENA)) break;
                        if (!(in=ch[co].worn[n])) continue;
                        if (!do_maygive(cn,0,in)) {
                                it[in].used=USE_EMPTY;
                                ch[co].worn[n]=0; ch[cc].worn[n]=0;
                                continue;
                        }
                        if (wimp<=RANDOM(100)) { ch[co].worn[n]=0; it[in].carried=cc; chlog(co,"Dropped %s (t=%d) in Grave",it[in].name,it[in].temp); }
                        else ch[cc].worn[n]=0;
                }

                for (n=0; n<20; n++) {
                        if (!(in=ch[co].spell[n])) continue;
                        ch[co].spell[n]=ch[cc].spell[n]=0;
                        it[in].used=USE_EMPTY;  // destroy spells all the time
                }

                // move evidence (body) away
                if (ch[co].x==ch[co].temple_x && ch[co].y==ch[co].temple_y)
                        god_transfer_char(co,ch[co].temple_x+4,ch[co].temple_y+4);
                else god_transfer_char(co,ch[co].temple_x,ch[co].temple_y);

                ch[co].a_hp=10000;              // come alive! (10hp)
                ch[co].status=0;

                ch[co].attack_cn=0;
                ch[co].skill_nr=0;
                ch[co].goto_x=0;
                ch[co].use_nr=0;
                ch[co].misc_action=0;
                ch[co].stunned=0;
                ch[co].retry=0;
                ch[co].current_enemy=0;
                for (m=0; m<4; m++) ch[co].enemy[m]=0;
                plr_reset_status(co);

                if (!(ch[co].flags&CF_GOD) && !wimp) {
                        tmp=ch[co].hp[0]/10;
                        if (ch[co].hp[0]-tmp<50) tmp=ch[co].hp[0]-50;
                        if (tmp>0) {
                                do_char_log(co,0,"You lost %d hitpoints permanently.\n",tmp);
                                chlog(co,"Lost %d permanent hitpoints.",tmp);
                                while (tmp) {
                                        do_lower_hp(co);
                                        tmp--;
                                }
                        } else do_char_log(co,0,"You would have lost permanent hitpoints, but you're already at the minimum.\n");

                        tmp=ch[co].mana[0]/10;
                        if (ch[co].mana[0]-tmp<50) tmp=ch[co].mana[0]-50;
                        if (tmp>0) {
                                do_char_log(co,0,"You lost %d mana permanently.\n",tmp);
                                chlog(co,"Lost %d permanent mana.",tmp);
                                while (tmp) {
                                        do_lower_mana(co);
                                        tmp--;
                                }
                        } else do_char_log(co,0,"You would have lost permanent mana, but you're already at the minimum.\n");

                } else if (wimp && !(mf&MF_ARENA)) do_char_log(co,1,"Sometimes a Guardian Angel is really helpful...\n");

                do_update_char(co);

                plr_reset_status(cc);
                chlog(cc,"new player body");
                ch[cc].player=0;
                ch[cc].flags=CF_BODY;
                ch[cc].a_hp=0;
                ch[cc].data[CHD_CORPSEOWNER] = co;
                ch[cc].data[99]=1;
                ch[cc].data[98]=0;

                ch[cc].attack_cn=0;
                ch[cc].skill_nr=0;
                ch[cc].goto_x=0;
                ch[cc].use_nr=0;
                ch[cc].misc_action=0;
                ch[cc].stunned=0;
                ch[cc].retry=0;
                ch[cc].current_enemy=0;
                for (m=0; m<4; m++) ch[cc].enemy[m]=0;
                do_update_char(cc);
                co=cc;
                plr_map_set(co);
        } else if (!(ch[co].flags&CF_LABKEEPER)) {
                // NPC death
                plr_reset_status(co);
                if (ch[co].flags&CF_USURP) {
                        int nr,c2;

                        c2=ch[co].data[97];

                        if (IS_SANECHAR(c2)) {

                                nr=ch[co].player;

                                ch[c2].player=nr;
                                player[nr].usnr=c2;
                                ch[c2].flags&=~(CF_CCP);

                        } else player_exit(ch[co].player);
                }
                tier_kill_drop(cn,co);	// maybe a Magic / Rare / Epic helmet or armor
                soul_kill_drop(cn,co);	// maybe a soulstone (more often for low ranks)
                talk_custom_kill(cn,co);	// quests that count this kill (npctalk.dat)
                clear_kill(cn,co);		// area clears (npctalk.dat)
                kq_kill(cn,co);			// kill quests (npctalk.dat)
                chlog(co,"new npc body");
		if (ch[co].flags&CF_RESPAWN) ch[co].flags=CF_BODY|CF_RESPAWN;
                else ch[co].flags=CF_BODY;
                ch[co].a_hp=0;
#ifdef KILLERONLY
		if ((cc=ch[cn].data[63])!=0 && (ch[cc].flags&(CF_PLAYER))) ch[co].data[CHD_CORPSEOWNER]=cc;
		else if (ch[cn].flags&(CF_PLAYER)) ch[co].data[CHD_CORPSEOWNER]=cn;
		else ch[co].data[CHD_CORPSEOWNER]=0;
#else
		ch[co].data[CHD_CORPSEOWNER]=0;
#endif
                ch[co].data[99]=0;
                ch[co].data[98]=0;

                ch[co].attack_cn=0;
                ch[co].skill_nr=0;
                ch[co].goto_x=0;
                ch[co].use_nr=0;
                ch[co].misc_action=0;
                ch[co].stunned=0;
                ch[co].retry=0;
                ch[co].current_enemy=0;
                for (m=0; m<4; m++) ch[co].enemy[m]=0;

                for (n=0; n<20; n++) {
                        if (!(in=ch[co].spell[n])) continue;
                        ch[co].spell[n]=0;
                        it[in].used=USE_EMPTY;  // destroy spells all the time
                }
                // if killer is a player, check for special items in grave
                if (IS_SANEPLAYER(cn)) {
                        do_ransack_corpse(cn, co, "You notice %s tumble into the grave of your victim.\n");
                }
                do_update_char(co);
        } else {        // CF_LABKEEPER
                int z;

                plr_map_remove(co);

                god_destroy_items(co);
                ch[co].citem=0;
                ch[co].gold=0;
                for (z=0; z<INVSLOTS; z++) INV(co,z)=0;
                for (z=0; z<20; z++) ch[co].worn[z]=0;

                ch[co].used=USE_EMPTY;
                use_labtransfer2(cn,co);

		return;
        }
        // show death and tomb animations and schedule respawn
        fn=fx_add_effect(3,0,ch[co].x,ch[co].y,co);
        fx[fn].data[3]=cn;
}

int do_char_can_flee(int cn)
{
        int per=0,co,ste,m,chance;

        for (m=0; m<4; m++)
                if ((co=ch[cn].enemy[m])!=0 && ch[co].current_enemy!=cn)
                        ch[cn].enemy[m]=0;

        for (m=0; m<4; m++)
                if ((co=ch[cn].enemy[m])!=0 && ch[co].attack_cn!=cn)
                        ch[cn].enemy[m]=0;

        if (!ch[cn].enemy[0] &&
            !ch[cn].enemy[1] &&
            !ch[cn].enemy[2] &&
            !ch[cn].enemy[3]) return 1;

        if (ch[cn].escape_timer) return 0;

        for (m=0; m<4; m++)
                if ((co=ch[cn].enemy[m])!=0) per+=ch[co].skill[SK_PERCEPT][5];

        ste=ch[cn].skill[SK_STEALTH][5];

        chance=ste*15/per;
        if (chance<0) chance=0;
        if (chance>18) chance=18;

        if (RANDOM(20)<=chance) {
                do_char_log(cn,1,"You manage to escape!\n");
                for (m=0; m<4; m++) ch[cn].enemy[m]=0;
                remove_enemy(cn);
                return 1;
        }

        ch[cn].escape_timer=TICKS;
        do_char_log(cn,0,"You cannot escape!\n");

        return 0;
}

static void add_enemy(int cn,int co)
{
        if (ch[cn].enemy[0]!=co &&
            ch[cn].enemy[1]!=co &&
            ch[cn].enemy[2]!=co &&
            ch[cn].enemy[3]!=co) {
                if (!ch[cn].enemy[0]) ch[cn].enemy[0]=co;
                else if (!ch[cn].enemy[1]) ch[cn].enemy[1]=co;
                else if (!ch[cn].enemy[2]) ch[cn].enemy[2]=co;
                else if (!ch[cn].enemy[3]) ch[cn].enemy[3]=co;
        }
}

int get_fight_skill(int cn)
{
        int in;

        in=ch[cn].worn[WN_RHAND];
        if (!in) return max(ch[cn].skill[SK_KARATE][5],ch[cn].skill[SK_HAND][5]);

        if ((it[in].flags&(IF_WP_AXE|IF_WP_TWOHAND))==(IF_WP_AXE|IF_WP_TWOHAND)) return ch[cn].skill[SK_AXE2H][5];
        if (it[in].flags&IF_WP_SWORD) return ch[cn].skill[SK_SWORD][5];
        if (it[in].flags&IF_WP_DAGGER) return ch[cn].skill[SK_DAGGER][5];
        if (it[in].flags&IF_WP_AXE) return ch[cn].skill[SK_AXE][5];
        if (it[in].flags&IF_WP_STAFF) return ch[cn].skill[SK_STAFF][5];
        if (it[in].flags&IF_WP_TWOHAND) return ch[cn].skill[SK_TWOHAND][5];

        return max(ch[cn].skill[SK_KARATE][5],ch[cn].skill[SK_HAND][5]);

}

/* the skill number get_fight_skill() reads (bare hands: Hand to Hand or Karate, whichever is higher) */
int fight_skill_number(int cn)
{
        int in=ch[cn].worn[WN_RHAND];
        int bare=ch[cn].skill[SK_KARATE][5]>ch[cn].skill[SK_HAND][5] ? SK_KARATE : SK_HAND;

        if (!in) return bare;
        if ((it[in].flags&(IF_WP_AXE|IF_WP_TWOHAND))==(IF_WP_AXE|IF_WP_TWOHAND)) return SK_AXE2H;
        if (it[in].flags&IF_WP_SWORD) return SK_SWORD;
        if (it[in].flags&IF_WP_DAGGER) return SK_DAGGER;
        if (it[in].flags&IF_WP_AXE) return SK_AXE;
        if (it[in].flags&IF_WP_STAFF) return SK_STAFF;
        if (it[in].flags&IF_WP_TWOHAND) return SK_TWOHAND;
        return bare;
}

void do_give_exp(int cn,int p,int gflag,int rank)
{
        int n,c,co,s,master;

        if (p<0) { xlog("PANIC: do_give_exp got negative amount"); return; }

        if (gflag) {
                if (ch[cn].flags&(CF_PLAYER)) {
                        for (n=1,c=1; n<10; n++)
                                if ((co=ch[cn].data[n])!=0 && isgroup(co,cn) && do_char_can_see(cn,co)) c++;

                        for (n=1,s=0; n<10; n++) {
                                if ((co=ch[cn].data[n])!=0 && isgroup(co,cn) && do_char_can_see(cn,co)) {
                                        do_give_exp(co,p/c,0,rank);
                                        s+=p/c;
                                }
                        }
                        do_give_exp(cn,p-s,0,rank);
                } else { // we're an NPC
                        if ((co=ch[cn].data[63])!=0) { // we are the follower of someone
                                do_give_exp(cn,p,0,rank);
                                if ((master=ch[cn].data[63])>0 && master<MAXCHARS && ch[master].points_tot>ch[cn].points_tot)
	                		ch[cn].data[28]+=scale_exps2(master,rank,p);
	                	else
                        		ch[cn].data[28]+=scale_exps2(cn,rank,p);
                        }
                }
        } else {
                if (rank>=0 && rank<=24) {
	                if ((master=ch[cn].data[63])>0 && master<MAXCHARS && ch[master].points_tot>ch[cn].points_tot)
	                	p=scale_exps2(master,rank,p);
	                else
                        	p=scale_exps2(cn,rank,p);
                        p=tier_enlightened(cn,p);	// Epic effect Enlightened: more from kills (tier.c)
                }
                if (p) {
                        ch[cn].points+=p;
                        ch[cn].points_tot+=p;
                        do_char_log(cn,1,"You get %d experience points.\n",p);
                        do_notify_char(cn,NT_GOTEXP,p,0,0,0);
                        chlog(cn,"Gets %d EXP",p);
			do_update_char(cn);
                        do_check_new_level(cn);
                }
        }
}

// right now we know only four types: 0=normal, 1=blast, 2=holy water/staff of kill undead, 3=gethit
// returns actual damage done
// Fire set, 6 pieces: the Burning Hits damage a character did to its current victim (shown when the victim dies)
static int burn_victim[MAXCHARS],burn_total[MAXCHARS];

/* MyV2: what the next do_hurt() makes of the damage that gets through the armor, percent (critical hits); 100 again after it */
int hurt_pct=100;

int do_hurt(int cn,int co,int dam,int type)
{
        int tmp=0,n,in,rank=0,noexp=0,pct=hurt_pct;
        unsigned long long mf;

        hurt_pct=100;
        mf=map[ch[co].x+ch[co].y*MAPX].flags;
        if (cn) mf|=map[ch[cn].x+ch[cn].y*MAPX].flags;

        if (ch[co].flags&CF_BODY) return 0;

        if (ch[co].flags&(CF_PLAYER)) item_damage_armor(co,dam);

        if (!(ch[cn].flags&CF_PLAYER) && ch[cn].data[63]==co) noexp=1;

        // no exp for killing players
        if (ch[co].flags&CF_PLAYER) noexp=1;

        // no exp for killing ghosts
        if (ch[co].temp==CT_COMPANION && !(ch[co].flags&CF_THRALL)) noexp=1;

        for (n=0; n<20; n++) {
                if ((in=ch[co].spell[n])!=0) {
                        if (it[in].temp==SK_MSHIELD) {

                                tmp=it[in].active/1024+1;

                                tmp=(dam+tmp-ch[co].armor)*5;

                                if (tmp>0) {
                                        if (tmp>=it[in].active) {
                                                ch[co].spell[n]=0;
                                                it[in].used=0;
                                                do_update_char(co);
                                        } else {
                                                it[in].active-=tmp;
                                                it[in].armor[1]=it[in].active/1024+1;
                                                it[in].power=it[in].active/256;
                                                do_update_char(co);
                                        }
                                }
                        }
                }
        }

        if (type==0) {
                dam-=ch[co].armor;
                if (dam<0) dam=0;
                else dam*=250;
        } else if (type==3) {
                dam*=1000;
        } else {
                dam-=ch[co].armor;
                if (dam<0) dam=0;
                else dam*=750;
        }

        // MyV2: all of this counts after the armor, so it is worth the same against every armor
        if (pct!=100) dam=(long long)dam*pct/100;
        if (type==0 && cn) {
                dam=(long long)dam*(1000+ch_stat[cn][ST_DMGBONUS])/1000;        // Damage Bonus: 10 points are 1 %
                dam=(long long)dam*(1000-armor_mastery(co))/1000;
        }
        if (tier_char_effect(co,TE_ANKHPROT)) dam=dam*(100-ANKHPROT_PCT)/100;	// Ankh's Protection (Legendary effect)

        if (ch[co].flags&CF_IMMORTAL) dam=0;

        if (type!=3) {
                do_area_notify(cn,co,ch[cn].x,ch[cn].y,NT_SEEHIT,cn,co,0,0);
                do_notify_char(co,NT_GOTHIT,cn,dam/1000,0,0);
                do_notify_char(cn,NT_DIDHIT,co,dam/1000,0,0);
        }

        // Damage to attackers (thorns): every landed melee blow triggers it, also when the armor stopped all of the
        // damage (MyV2, Cody; the blows that do hurt trigger it further down, if the defender survives)
        if (dam<1 && type==0 && cn && ch[co].gethit_dam>0) do_hurt(co,cn,RANDOM(ch[co].gethit_dam)+1,3);

        if (dam<1) return 0;

        // give some EXPs to the attacker for a succesful blow:

        if (type!=2 && type!=3 && !noexp) {
                tmp=dam/4000;
                if (tmp>0 && cn) {
                        tmp=scale_exps(cn,co,tmp);
                        if (tmp>0) {
                                ch[cn].points+=tmp;
                                ch[cn].points_tot+=tmp;
                                do_check_new_level(cn);
                        }
                }
        }

        if (type!=1) {
                if (dam<10000) {
                        map[ch[co].x+ch[co].y*MAPX].flags|=MF_GFX_INJURED;
                        fx_add_effect(FX_INJURED,8,ch[co].x,ch[co].y,0);
                } else if (dam<30000) {
                        map[ch[co].x+ch[co].y*MAPX].flags|=MF_GFX_INJURED|MF_GFX_INJURED1;
                        fx_add_effect(FX_INJURED,8,ch[co].x,ch[co].y,0);
                } else if (dam<50000) {
                        map[ch[co].x+ch[co].y*MAPX].flags|=MF_GFX_INJURED|MF_GFX_INJURED2;
                        fx_add_effect(FX_INJURED,8,ch[co].x,ch[co].y,0);
                } else {
                        map[ch[co].x+ch[co].y*MAPX].flags|=MF_GFX_INJURED|MF_GFX_INJURED1|MF_GFX_INJURED2;
                        fx_add_effect(FX_INJURED,8,ch[co].x,ch[co].y,0);
                }
        }

        if (ch[co].a_hp-dam<500 && ch[co].luck>=100 && !(mf&MF_ARENA) && !trial_inside(co) && RANDOM(10000)<5000+ch[co].luck) {
                ch[co].a_hp=ch[co].hp[5]*500;
                ch[co].luck/=2;
                do_char_log(co,0,"A god reached down and saved you from the killing blow. You must have done the gods a favor sometime in the past!\n");
                do_area_log(co,0,ch[co].x,ch[co].y,0,"A god reached down and saved %s from the killing blow.\n",ch[co].reference);
                fx_add_effect(6,0,ch[co].x,ch[co].y,0);
                god_transfer_char(co,ch[co].temple_x,ch[co].temple_y);
                fx_add_effect(6,0,ch[co].x,ch[co].y,0);
                lab_left_check(co);

                chlog(co,"Saved by the Gods (new luck=%d)",ch[co].luck);
                ch[co].data[44]++;

                do_notify_char(cn,NT_DIDKILL,co,0,0,0);
                do_area_notify(cn,co,ch[cn].x,ch[cn].y,NT_SEEKILL,cn,co,0,0);

        } else ch[co].a_hp-=dam;

        if (ch[co].a_hp<8000 && ch[co].a_hp>=500)
                do_char_log(co,0,"You're almost dead... Give running a try!\n");

        if (ch[co].a_hp<500) {
                do_area_log(cn,co,ch[cn].x,ch[cn].y,0,"%s is dead!\n",ch[co].reference);
                do_char_log(cn,0,"You killed %s.\n",ch[co].reference);
                if (cn>0 && cn<MAXCHARS && burn_victim[cn]==co) {
                        if (burn_total[cn]>0 && (ch[cn].flags&CF_PLAYER) && !(ch[cn].flags&CF_NOBURNMSG))
                                do_char_log(cn,1,"Burning Hits damage inflicted: %d.\n",burn_total[cn]);
                        burn_victim[cn]=burn_total[cn]=0;
                }
                if (ch[cn].flags&CF_INVISIBLE) do_char_log(co,0,"Oh dear, that blow was fatal. Somebody killed you...\n");
                else do_char_log(co,0,"Oh dear, that blow was fatal. %s killed you...\n",ch[cn].name);
                do_notify_char(cn,NT_DIDKILL,co,0,0,0);
                do_area_notify(cn,co,ch[cn].x,ch[cn].y,NT_SEEKILL,cn,co,0,0);

                if (type!=2 && cn && !(mf&MF_ARENA) && !noexp) {
                        tmp=do_char_score(co);
                        rank=points2rank(ch[co].points_tot);

                        if (!ch[co].skill[SK_MEDIT][0]) {
                                for (n=0; n<20; n++) {
                                        if ((in=ch[co].spell[n])) {
                                                if (it[in].temp==SK_PROTECT || it[in].temp==SK_ENHANCE || it[in].temp==SK_BLESS)
                                                        tmp+=tmp/5;
                                        }
                                }
                        }

                }
                do_char_killed(cn,co);


                if (type!=2 && cn && cn!=co && !(mf&MF_ARENA) && !noexp) do_give_exp(cn,tmp,1,rank);

                ch[cn].cerrno=ERR_SUCCESS;
        } else {
                if (type==0 && cn && ch[co].gethit_dam>0) do_hurt(co,cn,RANDOM(ch[co].gethit_dam)+1,3);
        }

        return dam/1000;
}

/* chance of the two-handed specials for character cn, in tenths of a percent: the sword's deflect grows with
 * Agility, the axe's critical hit with Strength, fast at first and then flattening (WP2H_MIN..WP2H_MAX, data.h) */
int wp2h_chance(int cn,int axe)
{
        int a;
        if (!IS_SANECHAR(cn)) return WP2H_MIN;
        a=ch[cn].attrib[axe ? AT_STREN : AT_AGIL][5];
        if (a<0) a=0;
        return WP2H_MIN+(WP2H_MAX-WP2H_MIN)*a/(a+WP2H_K)+weapon_special_bonus(cn);
}

/* MyV2: the chances of cn's to dodge and to parry a blow that would hit, tenths of a percent. Dodge and Parry from gear
 * share AVOID_MAX (really_update_char); a two-handed sword's own parry (more with Agility) comes on top, to at most
 * AVOID_ALL. Parrying needs a weapon. */
void avoid_chance(int cn,int *dodge,int *parry)
{
        int in=ch[cn].worn[WN_RHAND];

        *dodge=ch_stat[cn][ST_DODGE]*10;
        *parry=(in && IS_SANEITEM(in)) ? ch_stat[cn][ST_PARRY]*10 : 0;
        if (wields_2h(cn,0)) *parry+=wp2h_chance(cn,0);
        *parry=min(*parry,AVOID_ALL-*dodge);
}

/* MyV2: shields. Only something for the left hand with a Block Chance is one (not torches, candles, spell books). Its own
 * chance counts in full, Block Chance from other gear comes on top (stat_max). A block stops BLOCK_BASE percent of what
 * gets through the armor, more with the Shield skill and Block Amount. */
int shield_of(int cn)
{
        int in=ch[cn].worn[WN_LHAND];
        return (in && IS_SANEITEM(in) && (it[in].placement&PL_SHIELD) && IT_STAT(&it[in],ST_BLOCK,0)>0) ? in : 0;
}
int block_chance(int cn)
{
        int in=shield_of(cn);
        return in ? IT_STAT(&it[in],ST_BLOCK,0)+ch_stat[cn][ST_BLOCK] : 0;
}
int block_amount(int cn)
{
        return BLOCK_BASE+(ch[cn].skill[SK_SHIELD][0] ? max(0,min(BLOCK_SKILL,ch[cn].skill[SK_SHIELD][5]/BLOCK_DIV)) : 0)+ch_stat[cn][ST_BLOCKAMT];
}

/* a critical hit's chance (tenths of a percent) and what it does (percent of the damage after armor) */
int crit_chance(int cn) { return ch_stat[cn][ST_CRIT]*10+(wields_2h(cn,1) ? wp2h_chance(cn,1) : 0); }
int crit_mult(int cn) { return (wields_2h(cn,1) ? CRIT_AXE2H : CRIT_BASE)+ch_stat[cn][ST_CRITDMG]; }

/* Accuracy: percent of cn's misses that hit after all, against a chance to hit in twentieths. Full at 12 (an equal),
 * less when outmatched */
int accuracy_saves(int cn,int chance) { return ch_stat[cn][ST_ACCURACY]*min(12,chance)/12; }

/* Fire / Ice sets: which set item template t belongs to (SET_FIRE, SET_ICE or 0) */
int set_of_temp(int t)
{
        if (t>=623 && t<=628) return SET_FIRE;
        if ((t>=1272 && t<=1276) || t==1407) return SET_ICE;
        return 0;
}

/* Fire / Ice sets: how many pieces of the set does cn wear (0-6) */
int set_pieces(int cn,int set)
{
        static int fire[]={623,624,625,626,627,628,0}, ice[]={1272,1273,1274,1275,1276,1407,0};
        int n,k,in,cnt=0,*t=(set==SET_FIRE ? fire : ice);

        if (!IS_SANECHAR(cn)) return 0;
        for (n=0; n<20; n++) {
                if (!(in=ch[cn].worn[n])) continue;
                for (k=0; t[k]; k++) if (it[in].temp==t[k]) { cnt++; break; }
        }
        return cnt;
}

/* extra chance for the wielded weapon's special (two-handed sword deflect, greataxe critical, and any weapon
 * special added later), tenths of a percent: the Fire set's 4-piece bonus */
int weapon_special_bonus(int cn)
{
        return set_pieces(cn,SET_FIRE)>=4 ? SET_SPECIALTY : 0;
}

/* Ice set, 6 pieces: the attacker cn of wearer co may get chilled (Agility / Strength down for a few seconds)
 * and takes a little cold damage. dam = the damage co took, in hitpoints (0 if the armor stopped it all). */
static void frost_armor(int co,int cn,int dam)
{
        int in,c,cold;

        if (!IS_SANECHAR(cn) || cn==co || (ch[cn].flags&(CF_IMMORTAL|CF_BODY))) return;

        if ((in=god_create_item(1))) {
                strcpy(it[in].name,"Chilled");
                it[in].flags|=IF_SPELL;
                it[in].attrib[AT_AGIL][1]=-SET_FROST_ATTR;
                it[in].attrib[AT_STREN][1]=-SET_FROST_ATTR;
                it[in].sprite[1]=89;
                it[in].duration=it[in].active=SET_FROST_TICKS;
                it[in].temp=SPELL_CHILL;
                it[in].power=SET_FROST_ATTR;
                if (add_spell(cn,in)) {
                        do_char_log(co,1,"Your armor of ice chills %s.\n",ch[cn].reference);
                        if (ch[cn].flags&CF_PLAYER) do_char_log(cn,0,"%s's armor of ice chills you.\n",ch[co].name);
                }
        }

        c=dam*SET_FROST_COLD_PCT;
        cold=c/100+(RANDOM(100)<c%100 ? 1 : 0);
        if (cold>0) do_hurt(co,cn,cold,3);
}

/* does player cn wield a two-handed axe (axe=1) or two-handed sword (axe=0)?
 * Only players get the weapon specials, so monsters stay as they were. */
int wields_2h(int cn,int axe)
{
        int in;
        unsigned long long f;

        if (!IS_SANECHAR(cn) || !(ch[cn].flags&CF_PLAYER)) return 0;
        in=ch[cn].worn[WN_RHAND];
        if (!in || !IS_SANEITEM(in)) return 0;
        f=it[in].flags;
        if (!(f&IF_WP_TWOHAND)) return 0;
        return axe ? (f&IF_WP_AXE)!=0 : !(f&IF_WP_AXE);
}

void do_attack(int cn,int co,int surround)
{
        int hit,dam=0,die,m,odam=0,tx,ty,crit=100,dodge,parry,block=0;
        int chance,s1,s2,bonus=0,diff;

        if (!may_attack_msg(cn,co,1)) {
                chlog(cn,"Prevented from attacking %s (%d)",ch[co].name,co);
                ch[cn].attack_cn=0;
                ch[cn].cerrno=ERR_FAILED;
                return;
        }

        if (ch[co].flags&CF_STONED) {
                ch[cn].attack_cn=0;
                ch[cn].cerrno=ERR_FAILED;
                return;
        }

        if (ch[cn].current_enemy!=co) {
                ch[cn].current_enemy=co; // reset current_enemy whenever char does something different !!!

                chlog(cn,"Attacks %s (%d)",ch[co].name,co);
        }

        add_enemy(co,cn);

        s1=get_fight_skill(cn);
        s2=get_fight_skill(co);

        if (globs->flags&GF_MAYHEM) {
                if (!(ch[cn].flags&CF_PLAYER)) s1+=10;
                if (!(ch[co].flags&CF_PLAYER)) s2+=10;
        }

        if (ch[cn].flags&(CF_PLAYER)) if (ch[cn].luck<0) s1+=ch[cn].luck/250-1;

        if (ch[co].flags&(CF_PLAYER)) if (ch[co].luck<0) s2+=ch[co].luck/250-1;

        if (!is_facing(co,cn)) s2-=10;
        if (is_back(co,cn)) s2-=10;

        if (ch[co].stunned || !ch[co].attack_cn) s2-=10;

        diff=s1-s2;

        if      (diff<-40) { chance=1; bonus=-16; }
        else if (diff<-36) { chance=2; bonus=-8; }
        else if (diff<-32) { chance=3; bonus=-4; }
        else if (diff<-28) { chance=4; bonus=-2; }
        else if (diff<-24) { chance=5; bonus=-1; }
        else if (diff<-20) chance=6;
        else if (diff<-16) chance=7;
        else if (diff<-12) chance=8;
        else if (diff< -8) chance=9;
        else if (diff< -4) chance=10;
        else if (diff<  0) chance=11;
        else if (diff== 0) chance=12;
        else if (diff<  4) chance=13;
        else if (diff<  8) chance=14;
        else if (diff< 12) chance=15;
        else if (diff< 16) { chance=16; bonus=1; }
        else if (diff< 20) { chance=17; bonus=2; }
        else if (diff< 24) { chance=18; bonus=3; }
        else if (diff< 28) { chance=19; bonus=4; }
        else if (diff< 32) { chance=19; bonus=5; }
        else if (diff< 36) { chance=19; bonus=10; }
        else if (diff< 40) { chance=19; bonus=15; }
        else { chance=19; bonus=20; }

        /* chance=get_fight_skill(cn)*12/get_fight_skill(co);

        if (chance<1) chance=1;
        if (chance>19) chance=19; */

        die=RANDOM(20)+1;
        if (die<=chance) hit=1;
        else hit=0;
        if (!hit && RANDOM(1200)<ch_stat[cn][ST_ACCURACY]*min(12,chance)) hit=1;        // Accuracy (accuracy_saves)

        // Dodge works from every side, Parry not from behind; a stunned character does neither
        if (hit && !ch[co].stunned) {
                avoid_chance(co,&dodge,&parry);
                if (is_back(co,cn)) parry=0;
                m=RANDOM(1000);
                if (m<dodge+parry) {
                        char *what=m<dodge ? "dodge" : "parry",*whats=m<dodge ? "dodges" : "parries";
                        hit=0;
                        do_char_log(co,1,"You %s %s's blow.\n",what,ch[cn].reference);
                        if (ch[cn].flags&CF_PLAYER) do_char_log(cn,1,"%s %s your blow.\n",ch[co].name,whats);
                } else if (!is_back(co,cn) && RANDOM(100)<block_chance(co)) {   // a shield stops part of the blow, not from behind
                        block=block_amount(co);
                        do_char_log(co,1,"You block %s's blow.\n",ch[cn].reference);
                        if (ch[cn].flags&CF_PLAYER) do_char_log(cn,1,"%s blocks your blow.\n",ch[co].name);
                }
        }

        if (hit) {
                dam=ch[cn].weapon+RANDOM(6)+1;
                if (ch[cn].attrib[AT_STREN][5]>3) dam+=RANDOM(ch[cn].attrib[AT_STREN][5]/2);
                if (die==2) dam+=RANDOM(6)+1;
                if (die==1) dam+=RANDOM(6)+RANDOM(6)+2;
                if (RANDOM(1000)<crit_chance(cn)) {             // after the armor, in do_hurt
                        crit=crit_mult(cn);
                        do_char_log(cn,1,"Critical hit!\n");
                }
                odam=dam;
                dam+=bonus;

                if (ch[cn].flags&(CF_PLAYER)) item_damage_weapon(cn,dam);

                tx=ch[co].x; ty=ch[co].y;
                hurt_pct=crit*(100-block)/100;
                dam=do_hurt(cn,co,dam,0);

                // Fire set, 6 pieces: the hit burns for an extra SET_BURN_PCT % (instant; not if the hit killed or moved co)
                // Ice set, 6 pieces: a landed melee hit may chill the attacker (also when the armor stopped the damage)
                if (set_pieces(co,SET_ICE)>=6 && ch[co].used!=USE_EMPTY && !(ch[co].flags&CF_BODY) && ch[co].x==tx && ch[co].y==ty
                    && RANDOM(100)<SET_FROST_CHANCE) frost_armor(co,cn,dam);

                if (dam>0 && set_pieces(cn,SET_FIRE)>=6 && ch[co].used!=USE_EMPTY && !(ch[co].flags&CF_BODY) && ch[co].x==tx && ch[co].y==ty) {
                        int b=dam*SET_BURN_PCT;
                        b=b/100+(RANDOM(100)<b%100 ? 1 : 0);
                        if (b>0) {
                                if (burn_victim[cn]!=co) { burn_victim[cn]=co; burn_total[cn]=0; }
                                burn_total[cn]+=b;
                                do_hurt(cn,co,b,3);
                        }
                }

                if (dam<1) {
                        do_area_sound(co,0,ch[co].x,ch[co].y,ch[cn].sound+3);
                        char_play_sound(co,ch[cn].sound+3,-150,0);
                } else {
                        do_area_sound(co,0,ch[co].x,ch[co].y,ch[cn].sound+4);
                        char_play_sound(co,ch[cn].sound+4,-150,0);
                }
                if (surround && ch[cn].skill[SK_SURROUND][0]) {
                        m=ch[cn].x+ch[cn].y*MAPX;
                        if ((co=map[m+1].ch)!=0 && ch[co].attack_cn==cn) {
                                if (ch[cn].skill[SK_SURROUND][5]+RANDOM(20)>get_fight_skill(co)) { hurt_pct=crit; do_hurt(cn,co,odam-odam/4,0); }
                        }
                        if ((co=map[m-1].ch)!=0 && ch[co].attack_cn==cn) {
                                if (ch[cn].skill[SK_SURROUND][5]+RANDOM(20)>get_fight_skill(co)) { hurt_pct=crit; do_hurt(cn,co,odam-odam/4,0); }
                        }
                        if ((co=map[m+MAPX].ch)!=0 && ch[co].attack_cn==cn) {
                                if (ch[cn].skill[SK_SURROUND][5]+RANDOM(20)>get_fight_skill(co)) { hurt_pct=crit; do_hurt(cn,co,odam-odam/4,0); }
                        }
                        if ((co=map[m-MAPX].ch)!=0 && ch[co].attack_cn==cn) {
                                if (ch[cn].skill[SK_SURROUND][5]+RANDOM(20)>get_fight_skill(co)) { hurt_pct=crit; do_hurt(cn,co,odam-odam/4,0); }
                        }
                }
        } else {
                do_area_sound(co,0,ch[co].x,ch[co].y,ch[cn].sound+5);
                char_play_sound(co,ch[cn].sound+5,-150,0);

                do_area_notify(cn,co,ch[cn].x,ch[cn].y,NT_SEEMISS,cn,co,0,0);
                do_notify_char(co,NT_GOTMISS,cn,0,0,0);
                do_notify_char(cn,NT_DIDMISS,co,0,0,0);
        }
}

int do_maygive(int cn,int co,int in)
{
	if (in<1 || in>=MAXITEM) return 1;
	
        if (it[in].temp==IT_LAGSCROLL) return 0; // lag scroll

        return 1;
}

void do_give(int cn,int co)
{
        int tmp,in;

        if (!ch[cn].citem) { ch[cn].cerrno=ERR_FAILED; return; }
        in=ch[cn].citem;

        ch[cn].cerrno=ERR_SUCCESS;

	do_update_char(cn);
	do_update_char(co);

        if (in&0x80000000) {
                tmp=in&0x7FFFFFFF;
                ch[co].gold+=tmp;
                do_char_log(cn,1,"You give the gold to %s.\n",ch[co].name);
                do_char_log(co,0,"You got %dG %dS from %s.\n",
                        tmp/100,tmp%100,ch[cn].name);
                if (ch[cn].flags&(CF_PLAYER)) chlog(cn,"Gives %s (%d) %dG %dS",ch[co].name,co,tmp/100,tmp%100);

                do_notify_char(co,NT_GIVE,cn,0,tmp,0);

                ch[cn].citem=0;

		do_update_char(cn);

                return;
        }

        if (!do_maygive(cn,co,in)) {
                do_char_log(cn,0,"You're not allowed to do that!\n");
                ch[cn].misc_action=DR_IDLE;
                return;
        }

        chlog(cn,"Gives %s (%d) to %s (%d)",it[in].name,in,ch[co].name,co);

        if (it[in].driver==31 && (ch[co].flags&CF_UNDEAD)) {
                if (ch[cn].flags&CF_NOMAGIC) {
                        do_char_log(cn,0,"It doesn't work! An evil aura is present.\n");
                        ch[cn].misc_action=DR_IDLE;
                        return;
                }
                do_hurt(cn,co,it[in].data[0],2);
                it[in].used=USE_EMPTY;
                ch[cn].citem=0;
                return;
        }

        if ((ch[co].flags&(CF_PLAYER)) && (it[in].flags&IF_SHOPDESTROY)) {
                do_char_log(cn,0,"Beware! The gods see what you're doing.\n");
        }

        if (ch[co].citem) {
                tmp=god_give_char(in,co);

                if (tmp) {
                        ch[cn].citem=0;
                        do_char_log(cn,1,"You give %s to %s.\n",
                                it[in].name,ch[co].name);
                } else {	// no room: nothing was given, so nobody is told of a gift
                        do_char_log(cn,0,"%s can't carry any more.\n",ch[co].name);
                        ch[cn].misc_action=DR_IDLE;
                        return;
                }
        } else {
                ch[cn].citem=0;
                ch[co].citem=in;
                it[in].carried=co;

		do_update_char(cn);

                do_char_log(cn,1,"You give %s to %s.\n",it[in].name,ch[co].name);
        }
        if (ch[cn].flags&(CF_PLAYER|CF_USURP)) ch[cn].misc_action=DR_IDLE;	// MyV2: what is handed back isn't given again
        do_notify_char(co,NT_GIVE,cn,in,0,0);
}

int invis_level(int cn)
{
	if (ch[cn].flags&CF_GREATERINV) return 15;
        if (ch[cn].flags&CF_GOD) return 10;
        if (ch[cn].flags&(CF_IMP|CF_USURP)) return 5;
        if (ch[cn].flags&CF_STAFF) return 2;
        return 1;
}

int do_char_can_see(int cn,int co)
{
        int d,d1,d2,light,rd;
        unsigned long long prof;

        if (cn==co) return 1;

        if (ch[co].used!=USE_ACTIVE) return 0;
        if ((ch[co].flags&CF_INVISIBLE) && invis_level(cn)<invis_level(co)) return 0;
        if (ch[co].flags&CF_BODY) return 0;

        prof=prof_start();

        // raw distance:
        d1=abs(ch[cn].x-ch[co].x);

        d2=abs(ch[cn].y-ch[co].y);

        rd=d=d1*d1+d2*d2;

        if (d>1000) { prof_stop(21,prof); return 0; } // save some time...

        // modify by perception and stealth:
        // merchants don't hide: their Stealth is ignored, so they can be seen as far as anyone with Stealth 0
        if (!(ch[co].flags&CF_MERCHANT)) {
                if (ch[co].mode==0) d=(d*(ch[co].skill[SK_STEALTH][5]+20))/20;
                else if (ch[co].mode==1) d=(d*(ch[co].skill[SK_STEALTH][5]+50))/50;
                else d=(d*(ch[co].skill[SK_STEALTH][5]+100))/100;
        }

        d-=ch[cn].skill[SK_PERCEPT][5]*2;

        // modify by light:
        if (!(ch[cn].flags&CF_INFRARED)) {
                light=max(map[ch[co].x+ch[co].y*MAPX].light,check_dlight(ch[co].x,ch[co].y));
                light=do_char_calc_light(cn,light);

                if (light==0) { prof_stop(21,prof); return 0; }
                if (light>64) light=64;
                d+=(64-light)*2;
        }

        if (rd<3 && d>70) d=70;
        if (d>200) { prof_stop(21,prof); return 0; }

        if (!can_see(cn,ch[cn].x,ch[cn].y,ch[co].x,ch[co].y,15)) { prof_stop(21,prof); return 0; }

        prof_stop(21,prof);

        if (d<1) return 1;

        return d;
}

int do_char_can_see_item(int cn,int in)
{
        int d,d1,d2,light,rd;
        unsigned long long prof;

        if (it[in].used!=USE_ACTIVE) return 0;

        // raw distance:
        d1=abs(ch[cn].x-it[in].x);

        d2=abs(ch[cn].y-it[in].y);

        rd=d=d1*d1+d2*d2;

        if (d>1000) return 0; // save some time...

        prof=prof_start();

        // modify by perception
        d+=50-ch[cn].skill[SK_PERCEPT][5]*2;

        // modify by light:
        if (!(ch[cn].flags&CF_INFRARED)) {
                light=max(map[it[in].x+it[in].y*MAPX].light,check_dlight(it[in].x,it[in].y));
                light=do_char_calc_light(cn,light);

                if (light==0) { prof_stop(22,prof); return 0; }
                if (light>64) light=64;
                d+=(64-light)*3;
        }

        if (it[in].flags&IF_HIDDEN) {
                d+=it[in].data[9];
        } else if (rd<3 && d>200) d=200;

        if (d>200) { prof_stop(22,prof); return 0; }

        if (!can_see(cn,ch[cn].x,ch[cn].y,it[in].x,it[in].y,15)) { prof_stop(22,prof); return 0; }

        prof_stop(22,prof);

        if (d<1) return 1;

        return d;
}


void do_update_char(int cn)
{
	ch[cn].flags|=(CF_UPDATE|CF_SAVEME);
}

void really_update_char(int cn)
{
        int n,m,oldlight,z,sublight=0,spd[4]={0,0,0,0};
        int hp=0,end=0,mana=0,weapon=0,armor=0,light=0,gethit=0,infra=0;
        int attrib[5];
        int skill[50],stat[STATS]={0};
        unsigned long long prof;
	
        prof=prof_start();

        ch[cn].flags&=~(CF_NOHPREG|CF_NOENDREG|CF_NOMANAREG);
        ch[cn].sprite_override=0;

        m=ch[cn].x+ch[cn].y*MAPX;

        if ((map[m].flags&MF_NOMAGIC) && !char_wears_item(cn,466) && !char_wears_item(cn,481)) {
                if (!(ch[cn].flags&CF_NOMAGIC)) {
                        ch[cn].flags|=CF_NOMAGIC;
                        remove_spells(cn);
                        do_char_log(cn,0,"You feel your magic fail.\n");
                }
        } else {
                if (ch[cn].flags&CF_NOMAGIC) {
                        ch[cn].flags&=~CF_NOMAGIC;
                        do_update_char(cn);
                        do_char_log(cn,0,"You feel your magic return.\n");
                }
        }

        oldlight=ch[cn].light;

        for (n=0; n<5; n++) {
                ch[cn].attrib[n][4]=0;
                attrib[n]=0;
        }

        ch[cn].hp[4]=0; hp=0;
        ch[cn].end[4]=0; end=0;
        ch[cn].mana[4]=0; mana=0;

        for (n=0; n<50; n++) {
                ch[cn].skill[n][4]=0;
                skill[n]=0;
        }

        ch[cn].armor=0; armor=0;
        ch[cn].weapon=0; weapon=0;
        ch[cn].gethit_dam=0; gethit=0;
        ch[cn].stunned=0;
        ch[cn].light=0; light=0;

        for (n=0; n<20; n++) {
                if (!ch[cn].worn[n]) continue;
                m=ch[cn].worn[n];

                if (!(ch[cn].flags&CF_NOMAGIC)) {

                        for (z=0; z<5; z++) {
                                if (it[m].active) attrib[z]+=it[m].attrib[z][1];
                                else attrib[z]+=it[m].attrib[z][0];
                        }

                        if (it[m].active) hp+=it[m].hp[1];
                        else hp+=it[m].hp[0];

                        if (it[m].active) end+=it[m].end[1];
                        else end+=it[m].end[0];

                        if (it[m].active) mana+=it[m].mana[1];
                        else mana+=it[m].mana[0];

                        for (z=0; z<50; z++) {
                                if (it[m].active) skill[z]+=it[m].skill[z][1];
                                else skill[z]+=it[m].skill[z][0];
                        }

                        for (z=0; z<4; z++) spd[z]+=IT_SPD(m,z);
                        for (z=0; z<STATS; z++) if (z!=ST_BLOCK || n!=WN_LHAND) stat[z]+=IT_STAT(&it[m],z,it[m].active);	// (a shield's own chance: block_chance)
                }

                if (it[m].active) {
                        armor+=it[m].armor[1];
                        gethit+=it[m].gethit_dam[1];
                        if (it[m].weapon[1]>weapon) weapon=it[m].weapon[1];
                        if (it[m].light[1]>light) light=it[m].light[1];
                        else if (it[m].light[1]<0) sublight-=it[m].light[1];
                } else {
                        armor+=it[m].armor[0];
                        gethit+=it[m].gethit_dam[0];
                        if (it[m].weapon[0]>weapon) weapon=it[m].weapon[0];
                        if (it[m].light[0]>light) light=it[m].light[0];
                        else if (it[m].light[0]<0) sublight-=it[m].light[0];
                }
        }

        // Ice set, 4 pieces: + to every spell skill
        if (!(ch[cn].flags&CF_NOMAGIC) && set_pieces(cn,SET_ICE)>=4)
                for (z=0; z<50; z++) if (skilltab[z].sortkey=='R') skill[z]+=SET_SPELLS;

        armor+=ch[cn].armor_bonus;
        weapon+=ch[cn].weapon_bonus;
        gethit+=ch[cn].gethit_bonus;
        gethit+=tier_thorns(cn);	// Epic effect Thorns, the best piece only (tier.c)
        light+=ch[cn].light_bonus;

        if (!(ch[cn].flags&CF_NOMAGIC)) {
                for (n=0; n<20; n++) {
                        if (!ch[cn].spell[n]) continue;
                        m=ch[cn].spell[n];

                        for (z=0; z<5; z++) attrib[z]+=it[m].attrib[z][1];

                        hp+=it[m].hp[1];
                        end+=it[m].end[1];
                        mana+=it[m].mana[1];

                        for (z=0; z<50; z++) skill[z]+=it[m].skill[z][1];

                        for (z=0; z<4; z++) spd[z]+=IT_SPD(m,z);
                        for (z=0; z<STATS; z++) stat[z]+=IT_STAT(&it[m],z,1);

                        armor+=it[m].armor[1];
                        weapon+=it[m].weapon[1];
                        if (it[m].light[1]>light) light=it[m].light[1];
                        else if (it[m].light[1]<0) sublight-=it[m].light[1];

                        if (it[m].temp==SK_STUN || it[m].temp==SK_WARCRY2) ch[cn].stunned=1;

                        if (it[m].hp[0]<0) ch[cn].flags|=CF_NOHPREG;
                        if (it[m].end[0]<0) ch[cn].flags|=CF_NOENDREG;
                        if (it[m].mana[0]<0) ch[cn].flags|=CF_NOMANAREG;

                        if (it[m].sprite_override) ch[cn].sprite_override=it[m].sprite_override;

                        if (it[m].temp==635) infra|=1;
                        if (it[m].temp==637) infra|=2;
                        if (it[m].temp==639) infra|=4;
                        if (it[m].temp==641) infra|=8;
                }
        }

        for (z=0; z<5; z++) {
                attrib[z]=(int)ch[cn].attrib[z][0]+(int)ch[cn].attrib[z][1]+attrib[z];
                if (attrib[z]<1) attrib[z]=1;
                if (attrib[z]>250) attrib[z]=250;
                ch[cn].attrib[z][5]=attrib[z];
        }

        hp=(int)ch[cn].hp[0]+(int)ch[cn].hp[1]+hp;
        if (hp<10) hp=10;
        if (hp>9999) hp=9999;	// was 999
        ch[cn].hp[5]=hp;

        end=(int)ch[cn].end[0]+(int)ch[cn].end[1]+end;
        if (end<10) end=10;
        if (end>9999) end=9999;	// was 999
        ch[cn].end[5]=end;

        mana=(int)ch[cn].mana[0]+(int)ch[cn].mana[1]+mana;
        if (mana<10) mana=10;
        if (mana>9999) mana=9999;	// was 999
        ch[cn].mana[5]=mana;

        if (ch[cn].flags&(CF_PLAYER)) {
                if (infra==15 && !(ch[cn].flags&CF_INFRARED)) {
                        ch[cn].flags|=CF_INFRARED;
                        do_char_log(cn,0,"You can see in the dark!\n");
                }
                if (infra!=15 && (ch[cn].flags&CF_INFRARED) && !(ch[cn].flags&CF_GOD)) {
                        ch[cn].flags&=~CF_INFRARED;
                        do_char_log(cn,0,"You can no longer see in the dark!\n");
                }
        }

        // Heal cost fix: the female Templar template had Heal at cost class 7, males 3
        if ((ch[cn].kindred&(KIN_TEMPLAR|KIN_ARCHTEMPLAR)) && ch[cn].skill[SK_HEAL][3]==7) ch[cn].skill[SK_HEAL][3]=3;

        // MyV2: Identify, Light and Recall are fixed at full strength for players who know them (learned, or known from
        // the start): base 250 (the most a skill can be), maximum 1 so they can't be raised and the client lists them in
        // red at the bottom like a Templar's Meditate
        if (ch[cn].flags&CF_PLAYER) {
                static const int fixed_full[]={SK_IDENT,SK_LIGHT,SK_RECALL};
                for (z=0; z<3; z++) if (ch[cn].skill[fixed_full[z]][0]) { ch[cn].skill[fixed_full[z]][0]=FIXED_SKILL_VALUE; ch[cn].skill[fixed_full[z]][2]=1; }
        }

        // Two-Handed Axe follows Two-Handed: same maximum and cost, known from the start
        if ((ch[cn].flags&CF_PLAYER) && ch[cn].skill[SK_TWOHAND][2]) {
                if (ch[cn].skill[SK_AXE2H][2]<ch[cn].skill[SK_TWOHAND][2]) ch[cn].skill[SK_AXE2H][2]=ch[cn].skill[SK_TWOHAND][2];
                ch[cn].skill[SK_AXE2H][3]=ch[cn].skill[SK_TWOHAND][3];
                if (ch[cn].skill[SK_TWOHAND][0] && !ch[cn].skill[SK_AXE2H][0]) ch[cn].skill[SK_AXE2H][0]=4;	// the class templates start Two-Handed at 4
        }

        // MyV2: maximum and cost by class. Armor Mastery: only Seyan'Du, Warriors and Arch-Templars (Cody, Dec 31).
        // Shield: the usual maximums for a fighting skill, 30 for the Harakim (Cody, Dec 31)
        if (ch[cn].flags&CF_PLAYER) {
                static const struct { int kin,am,amc,sh,shc; } mx[]={{KIN_ARCHTEMPLAR,120,3,120,3},{KIN_WARRIOR,105,5,105,5},{KIN_ARCHHARAKIM,0,0,30,7},{KIN_SORCERER,0,0,60,5},
                        {KIN_SEYAN_DU,90,6,90,6},{KIN_TEMPLAR,0,0,90,3},{KIN_HARAKIM,0,0,30,7},{KIN_MERCENARY,0,0,60,5}};
                for (n=0; n<8; n++) if (ch[cn].kindred&mx[n].kin) {
                        ch[cn].skill[SK_ARMORM][2]=mx[n].am; ch[cn].skill[SK_ARMORM][3]=mx[n].amc;
                        ch[cn].skill[SK_SHIELD][2]=mx[n].sh; ch[cn].skill[SK_SHIELD][3]=mx[n].shc;
                        break;
                }
        }

        // MyV2: the bonus stats, each held to its limit; Dodge and Parry share one
        for (z=0; z<STATS; z++) stat[z]=max(0,min(stat_max[z],stat[z]));
        if ((n=stat[ST_DODGE]+stat[ST_PARRY])>AVOID_MAX) {
                stat[ST_DODGE]=(stat[ST_DODGE]*AVOID_MAX+n/2)/n;
                stat[ST_PARRY]=AVOID_MAX-stat[ST_DODGE];
        }
        for (z=0; z<STATS; z++) ch_stat[cn][z]=stat[z];
        for (z=SKILLS; z<50; z++) ch[cn].skill[z][5]=0;

        for (z=0; z<SKILLS; z++) {
                skill[z]=(int)ch[cn].skill[z][0]+(int)ch[cn].skill[z][1]+skill[z];

                skill[z]+=      ((int)ch[cn].attrib[skilltab[z].attrib[0]][5]+
                                 (int)ch[cn].attrib[skilltab[z].attrib[1]][5]+
                                 (int)ch[cn].attrib[skilltab[z].attrib[2]][5])/5;

                if (skill[z]<1) skill[z]=1;
                if (skill[z]>250) skill[z]=250;
                ch[cn].skill[z][5]=skill[z];
        }

        if (armor<0) armor=0;
        if (armor>9999) armor=9999;	// was 250
        ch[cn].armor=armor;

        if (weapon<0) weapon=0;
        if (weapon>9999) weapon=9999;	// was 250
        ch[cn].weapon=weapon;

        if (gethit<0) gethit=0;
        if (gethit>250) gethit=250;
        ch[cn].gethit_dam=gethit;

        light-=sublight;
        if (light<0) light=0;
        if (light>250) light=250;
        if (map[ch[cn].x+ch[cn].y*MAPX].flags&MF_NOLIGHT) light=0;      // Lab 11's dark water
        ch[cn].light=light;

        /* MyV2 (Nov 27, Cody): Speed and three speeds from it. Speed = the speed mode (slow 12, normal 14, fast 16)
         * + race + Speed bonuses. Each speed adds two attributes / 50 and its own bonuses:
         *   attack (melee blows)                 Agility + Strength
         *   cast (spells and skills)             Agility + Intuition
         *   move (walking, turning, picking up,  Agility + the higher of Strength and Willpower, + MOVE_BUMP
         *         using, giving and the rest)
         * A speed of n points is speedtab row SPEEDROWS - n (0 fastest). Attacks and casts stop at SPEED_OLDFAST
         * (the game's old fastest); moves can go faster. ch_act_speed() in svr_act.c picks one per action. */
        n=10;
        if (ch[cn].mode==0) n=12;
        if (ch[cn].mode==1) n=14;       // normal
        if (ch[cn].mode==2) n=16;       // fast
        if (tier_char_effect(cn,TE_FLEETFOOT)) spd[SPD_MOVE]+=FLEETFOOT_STEPS;	// Fleet Foot (the best piece; doesn't stack)
        n+=ch[cn].speed_mod+spd[SPD_ALL];
        ch[cn].speed_stat=max(0,min(255,n));
        {
                int ag=ch[cn].attrib[AT_AGIL][5],st=ch[cn].attrib[AT_STREN][5],wi=ch[cn].attrib[AT_WILL][5],in=ch[cn].attrib[AT_INT][5],atk,cst,mov;

                atk=max(SPEED_OLDFAST,min(SPEEDROWS-1,SPEEDROWS-(n+(ag+st)/50+spd[SPD_ATTACK])));
                cst=max(SPEED_OLDFAST,min(SPEEDROWS-1,SPEEDROWS-(n+(ag+in)/50+spd[SPD_CAST])));
                mov=max(0,min(SPEEDROWS-1,SPEEDROWS-(n+(ag+max(st,wi))/50+MOVE_BUMP+spd[SPD_MOVE])));
                ch[cn].speed=atk;
                ch[cn].cast_delta=cst-atk;
                ch[cn].move_delta=mov-atk;
        }

        if (ch[cn].a_hp>ch[cn].hp[5]*1000) ch[cn].a_hp=ch[cn].hp[5]*1000;
        if (ch[cn].a_end>ch[cn].end[5]*1000) ch[cn].a_end=ch[cn].end[5]*1000;
        if (ch[cn].a_mana>ch[cn].mana[5]*1000) ch[cn].a_mana=ch[cn].mana[5]*1000;

        if (oldlight!=ch[cn].light && ch[cn].used==USE_ACTIVE &&
            ch[cn].x>0 && ch[cn].x<MAPX && ch[cn].y>0 && ch[cn].y<MAPY &&
            map[ch[cn].x+ch[cn].y*MAPX].ch==cn)
                do_add_light(ch[cn].x,ch[cn].y,ch[cn].light-oldlight);

       prof_stop(7,prof);
}

// note: this calculates ALL normal endurance/hp changes.
//       further, it is called ONLY from tick()
void do_regenerate(int cn)
{
        int n,in,nohp=0,noend=0,nomana=0,old,hp=0,end=0,mana=0,uwater=0,gothp=0;
        int moonmult=20;
        unsigned long long prof;

// !!!!!        if ((ch[cn].flags&CF_STONED) && !(ch[cn].flags&CF_PLAYER)) ch[cn].flags&=~CF_STONED;

        if (ch[cn].flags&CF_STONED) return;

        prof=prof_start();

        if (((globs->flags&GF_MAYHEM) || globs->newmoon) && (ch[cn].flags&(CF_PLAYER))) moonmult=10;
        if (globs->fullmoon && (ch[cn].flags&(CF_PLAYER))) moonmult=40;

        if (ch[cn].flags&CF_NOHPREG) nohp=1;
        if (ch[cn].flags&CF_NOENDREG) noend=1;
        if (ch[cn].flags&CF_NOMANAREG) nomana=1;

        if (map[ch[cn].x+ch[cn].y*MAPX].flags&MF_UWATER) uwater=1;
        if ((ch[cn].flags&CF_PLAYER) && (map[ch[cn].x+ch[cn].y*MAPX].flags&MF_NOLIGHT) && (globs->ticker%TICKS)==0) lab_glow_near(cn);  // keep nearby glows on while standing still

        if (!ch[cn].stunned) {

                switch(ch_base_status(ch[cn].status)) {
                        case    0:
                        case    1:
                        case    2:
                        case    3:
                        case    4:
                        case    5:
                        case    6:
                        case    7:      if (!noend) {
                                                end=1;

                                                ch[cn].a_end+=moonmult*4;

                                                if (!noend && ch[cn].skill[SK_REST][0]) {
                                                        ch[cn].a_end+=ch[cn].skill[SK_REST][5]*moonmult/30;
                                                }
                                        }

                                        if (!nohp) {
                                                hp=1;

                                                ch[cn].a_hp+=moonmult*2;
                                                gothp+=moonmult;

                                                if (ch[cn].skill[SK_REGEN][0]) {
                                                        ch[cn].a_hp+=ch[cn].skill[SK_REGEN][5]*moonmult/30;
                                                        gothp+=ch[cn].skill[SK_REGEN][5]*moonmult/30;
                                                }
                                        }

                                        if (!nomana && ch[cn].skill[SK_MEDIT][0]) {
                                                mana=1;
                                                ch[cn].a_mana+=moonmult;
                                                ch[cn].a_mana+=ch[cn].skill[SK_MEDIT][5]*moonmult/30;
                                        }
                                        break;

                        case    16:
                        case    24:
                        case    32:
                        case    40:
                        case    48:
                        case    60:
                        case    72:
                        case    84:
                        case    96:
                        case    100:
                        case    104:
                        case    108:
                        case    112:
                        case    116:
                        case    120:
                        case    124:
                        case    128:
                        case    132:
                        case    136:
                        case    140:
                        case    144:
                        case    148:
                        case    152:    if (ch[cn].mode==2) {
                                                ch[cn].a_end-=25;
                                        } else if (ch[cn].mode==0) {
                                                if (!noend) { ch[cn].a_end+=25; end=1; }
                                        }
                                        break;

                        case    160:
                        case    168:
                        case    176:
                        case    184:    if (ch[cn].status2==0 || ch[cn].status2==5 || ch[cn].status2==6) { // attack
                                                if (ch[cn].mode==1) {
                                                        ch[cn].a_end-=12;
                                                } else if (ch[cn].mode==2) {
                                                        ch[cn].a_end-=50;
                                                }
                                        } else { // misc
                                                if (ch[cn].mode==2) ch[cn].a_end-=25;
                                                else if (ch[cn].mode==0) {
                                                        if (!noend) { ch[cn].a_end+=25; end=1; }
                                                }
                                        }
                                        break;
                        default:        fprintf(stderr,"do_regenerate(): unknown ch_base_status %d.\n",ch_base_status(ch[cn].status));
                                        break;
                }
        }

        // Epic effects Regeneration / Clarity / Stamina (tier.c)
        if (ch[cn].flags&(CF_PLAYER|CF_USURP)) tier_regen(cn,ch_base_status(ch[cn].status)<=7,moonmult,nohp,noend,nomana);

        if (ch[cn].flags&CF_UNDEAD) {   // Lab 11's undead and the quest areas' (SLOW_UNDEAD_GROUP) regenerate less than the usual 650
                int reg=((ch[cn].temp>=LAB11_TEMPS_FROM && ch[cn].temp<=LAB11_TEMPS_TO) || (!(ch[cn].flags&CF_PLAYER) && SLOW_UNDEAD_GROUP(ch[cn].data[CHD_GROUP]))) ? LAB11_UNDEAD_REGEN : 650;
                ch[cn].a_hp+=reg; hp=1; gothp+=reg;
        }

        in=ch[cn].worn[WN_NECK];
        if (tier_char_effect(cn,TE_ANKHGRACE)) {	// Ankh's Grace (the Amulet of Ankh; was its template 768 only)
                if (ch[cn].skill[SK_REGEN][0]) ch[cn].a_hp+=ch[cn].skill[SK_REGEN][5]*moonmult/60;
                if (ch[cn].skill[SK_REST][0]) ch[cn].a_end+=ch[cn].skill[SK_REST][5]*moonmult/60;
                if (ch[cn].skill[SK_MEDIT][0]) ch[cn].a_mana+=ch[cn].skill[SK_MEDIT][5]*moonmult/60;
        }
        else if (in) {	// MyV2 (Nov 21, Cody): quest amulets that work like the Ankh at half its rate
                int m=(it[in].temp==2019) ? 1 : (it[in].temp==2086 || it[in].temp==2082) ? 7 : 0;	// Greyfang: hit points; the Still Mind, Shrike's Eye: all three
                if ((m&1) && ch[cn].skill[SK_REGEN][0]) ch[cn].a_hp+=ch[cn].skill[SK_REGEN][5]*moonmult/120;
                if ((m&2) && ch[cn].skill[SK_REST][0]) ch[cn].a_end+=ch[cn].skill[SK_REST][5]*moonmult/120;
                if ((m&4) && ch[cn].skill[SK_MEDIT][0]) ch[cn].a_mana+=ch[cn].skill[SK_MEDIT][5]*moonmult/120;
        }

        // force to sane values
        if (ch[cn].a_hp>ch[cn].hp[5]*1000) ch[cn].a_hp=ch[cn].hp[5]*1000;
        if (ch[cn].a_end>ch[cn].end[5]*1000) ch[cn].a_end=ch[cn].end[5]*1000;
        if (ch[cn].a_mana>ch[cn].mana[5]*1000) ch[cn].a_mana=ch[cn].mana[5]*1000;

        if (hp && ch[cn].a_hp<ch[cn].hp[5]*900) ch[cn].data[92]=TICKS*60;
        if (mana && ch[cn].a_mana<ch[cn].mana[5]*900) ch[cn].data[92]=TICKS*60;

        if (ch[cn].a_end<1500 && ch[cn].mode!=0) {
                ch[cn].mode=0;
                do_update_char(cn);
                do_char_log(cn,0,"You're exhausted.\n");
        }

        if (ch[cn].escape_timer>0) ch[cn].escape_timer--;

        // spell effects
        for (n=0; n<20; n++) {
                if ((in=ch[cn].spell[n])!=0) {
//                      ch[cn].data[92]=TICKS*60;
                        if (in > 0 && in < MAXITEM && (it[in].flags&IF_PERMSPELL)) {
                                if (it[in].hp[0]!=-1) ch[cn].a_hp+=it[in].hp[0];
                                if (it[in].end[0]!=-1) ch[cn].a_end+=it[in].end[0];
                                if (it[in].mana[0]!=-1) ch[cn].a_mana+=it[in].mana[0];
                                if (ch[cn].a_hp<500) {
                                        chlog(cn,"killed by spell: %s",it[in].name);
                                        do_char_log(cn,0,"The %s killed you!\n",it[in].name);
                                        do_area_log(cn,0,ch[cn].x,ch[cn].y,0,"The %s killed %s.\n",it[in].name,ch[cn].reference);
                                        do_char_killed(0,cn);
                                        return;
                                }
                                if (ch[cn].a_end<500) {
                                        ch[cn].a_end=500;
                                        it[in].active=0;
                                        chlog(cn,"%s ran out due to lack of endurance",it[in].name);
                                }
                                if (ch[cn].a_mana<500) {
                                        ch[cn].a_mana=500;
                                        it[in].active=0;
                                        chlog(cn,"%s ran out due to lack of mana",it[in].name);
                                }
                        } else {
                                if (in > 0 && in < MAXITEM) { it[in].active--; }
                                if (it[in].active==TICKS*30) {
                                        if (ch[cn].flags&(CF_PLAYER|CF_USURP)) {
                                                do_char_log(cn,0,"%s is about to run out.\n",it[in].name);
                                        } else {
                                                int co;

                                                if (ch[cn].temp==CT_COMPANION && (co=ch[cn].data[63]) &&
                                                    IS_SANEPLAYER(co) && (it[in].temp==SK_BLESS ||
                                                     it[in].temp==SK_PROTECT || it[in].temp==SK_ENHANCE)) {
                                                        do_sayx(cn,"My spell %s is running out, %s.",
                                                                it[in].name,ch[co].name);
                                                }
                                        }
                                }
                        }

                        if (it[in].temp==649) uwater=0;
                        // MyV2 (Nov 16): Potion of the Frozen Heart: fast hitpoint regeneration while it lasts
                        if (it[in].temp==SPT_FROZENHEART && !nohp && ch[cn].a_hp<ch[cn].hp[5]*1000) {
                                ch[cn].a_hp+=FROZEN_REGEN;
                                if (ch[cn].a_hp>ch[cn].hp[5]*1000) ch[cn].a_hp=ch[cn].hp[5]*1000;
                        }

                        if (it[in].temp==SK_MSHIELD) {
                                old=it[in].armor[1];
                                it[in].armor[1]=it[in].active/1024+1;
                                it[in].power=it[in].active/256;
                                if (old!=it[in].armor[1]) do_update_char(cn);
                        }

                        if (!it[in].active) {
                                if (it[in].temp==SK_RECALL && ch[cn].used==USE_ACTIVE) {
                                        int xo,yo;

                                        xo=ch[cn].x; yo=ch[cn].y;

                                        if (god_transfer_char(cn,it[in].data[0],it[in].data[1])) {
                                                if (!(ch[cn].flags&CF_INVISIBLE)) {
                                                        fx_add_effect(12,0,xo,yo,0);
                                                        fx_add_effect(12,0,ch[cn].x,ch[cn].y,0);
                                                }
                                        }
                                        lab_left_check(cn);
                                        ch[cn].status=0; ch[cn].attack_cn=0; ch[cn].skill_nr=0; ch[cn].goto_x=0;
                                        ch[cn].use_nr=0; ch[cn].misc_action=0;
                                        ch[cn].dir=(it[in].data[2]>=1 && it[in].data[2]<=8) ? it[in].data[2] : DX_DOWN;   // MyV2: a scroll may set the way to face

                                } else do_char_log(cn,0,"%s ran out.\n",it[in].name);
                                it[in].used=USE_EMPTY;
                                ch[cn].spell[n]=0;
                                do_update_char(cn);
                        }
                }
        }

        if (uwater && (ch[cn].flags&(CF_PLAYER))) {
                // MyV2 (Nov 16): Swimming. Each point cuts the loss of breath (and gives back the lost regeneration)
                // by 1/125: none left at Swimming 125 (SWIM_FULL). Without the skill: as before.
                int sw=ch[cn].skill[SK_SWIM][0] ? ch[cn].skill[SK_SWIM][5] : 0;
                if (sw>SWIM_FULL) sw=SWIM_FULL;
                if (sw<0) sw=0;
                ch[cn].a_hp-=(250+gothp)*(SWIM_FULL-sw)/SWIM_FULL;
                if (ch[cn].a_hp<500) do_char_killed(0,cn);
        }

        // item tear and wear
        if (ch[cn].used==USE_ACTIVE && (ch[cn].flags&(CF_PLAYER))) char_item_expire(cn);

        prof_stop(8,prof);
}

int attrib_needed(int v,int diff)
{
        return v*v*v*diff/20;
}

int hp_needed(int v,int diff)
{
        return v*diff;
}

int end_needed(int v,int diff)
{
        return v*diff/2;
}

int mana_needed(int v,int diff)
{
        return v*diff;
}

int skill_needed(int v,int diff)
{
        return max(v,v*v*v*diff/40);
}

int do_raise_attrib(int cn,int nr)
{
        int p,v;

        v=ch[cn].attrib[nr][0];

        if (!v || v>=ch[cn].attrib[nr][2]) return 0;

        p=attrib_needed(v,ch[cn].attrib[nr][3]);

        if (p>ch[cn].points) return 0;

        ch[cn].points-=p;
        ch[cn].attrib[nr][0]++;

	do_update_char(cn);
        return 1;
}

int do_raise_hp(int cn)
{
        int p,v;

        v=ch[cn].hp[0];

        if (!v || v>=ch[cn].hp[2]) return 0;

        p=hp_needed(v,ch[cn].hp[3]);
        if (p>ch[cn].points) return 0;

        ch[cn].points-=p;
        ch[cn].hp[0]++;

	do_update_char(cn);
        return 1;
}

int do_lower_hp(int cn)
{
        int p,v;

        if (ch[cn].hp[0]<11) return 0;

        ch[cn].hp[0]--;

        v=ch[cn].hp[0];

        p=hp_needed(v,ch[cn].hp[3]);

        ch[cn].points_tot-=p;

	do_update_char(cn);
        return 1;
}

int do_lower_mana(int cn)
{
        int p,v;

        if (ch[cn].mana[0]<11) return 0;

        ch[cn].mana[0]--;

        v=ch[cn].mana[0];

        p=mana_needed(v,ch[cn].mana[3]);

        ch[cn].points_tot-=p;

	do_update_char(cn);
        return 1;
}

int do_raise_end(int cn)
{
        int p,v;

        v=ch[cn].end[0];

        if (!v || v>=ch[cn].end[2]) return 0;

        p=end_needed(v,ch[cn].end[3]);
        if (p>ch[cn].points) return 0;

        ch[cn].points-=p;
        ch[cn].end[0]++;

	do_update_char(cn);
        return 1;
}

int do_raise_mana(int cn)
{
        int p,v;

        v=ch[cn].mana[0];

        if (!v || v>=ch[cn].mana[2]) return 0;

        p=mana_needed(v,ch[cn].mana[3]);
        if (p>ch[cn].points) return 0;

        ch[cn].points-=p;
        ch[cn].mana[0]++;

	do_update_char(cn);
        return 1;
}

int do_raise_skill(int cn,int nr)
{
        int p,v;

        v=ch[cn].skill[nr][0];

        if (!v || v>=ch[cn].skill[nr][2]) return 0;

        p=skill_needed(v,ch[cn].skill[nr][3]);

        if (p>ch[cn].points) return 0;

        ch[cn].points-=p;
        ch[cn].skill[nr][0]++;

	do_update_char(cn);
        return 1;
}

int do_item_value(int in)
{
        if (in<1 || in>=MAXITEM) return 0;
        return it[in].value*stack_count(in);		// MyV2: a stack sells (and is bought) whole
}


/* Door lock info for gods and builders (shift+right-click / look). */
static void look_door_info(int cn,int in)
{
        int key=it[in].data[0],pick=it[in].data[2];

        if (it[in].driver!=2 && it[in].driver!=20) return;

        if (!key) { do_char_log(cn,2,"Door: no lock.\n"); return; }

        do_char_log(cn,2,"Door: %s.\n",it[in].data[1] ? "locked" : (it[in].active ? "open" : "closed, not locked"));

        if (key==65500) do_char_log(cn,2,"Key: none, opened by a script only.\n");
        else if (key==65501 || key==65502) do_char_log(cn,2,"Key: Black Stronghold %s puzzle.\n",key==65501 ? "star" : "circle");
        else if (key>65500) do_char_log(cn,2,"Key: special (%d).\n",key);
        else if (key>0 && key<MAXTITEM) do_char_log(cn,2,"Key: %s (template %d)%s.\n",it_temp[key].name,key,it[in].data[3] ? ", used up" : "");
        else do_char_log(cn,2,"Key: template %d.\n",key);

        if (key>=65500) return;
        if (!pick) do_char_log(cn,2,"Lock Picking: cannot be picked.\n");
        else do_char_log(cn,2,"Lock Picking: %d needed (sure at %d), skill + lock pick bonus.\n",pick,pick+19);
}

void do_look_item(int cn,int in)
{
        int n,in2,flag=0,act;

        if (it[in].active) act=1;
        else act=0;

        for (n=0; n<INVSLOTS; n++)
                if (INV(cn,n)==in) { flag=1; break; }
        for (n=0; n<20 && !flag; n++)
                if (ch[cn].worn[n]==in) { flag=1; break; }
        if (!flag && !do_char_can_see_item(cn,in)) return;

        if (it[in].flags&IF_LOOKSPECIAL) look_driver(cn,in);
        else {
                do_char_log(cn,1,"%s\n",it[in].description);
                if (it[in].max_age[act] || it[in].max_damage) {
                        if (it[in].damage_state==0) do_char_log(cn,1,"It's in perfect condition.\n");
                        else if (it[in].damage_state==1) do_char_log(cn,1,"It's showing signs of age.\n");
                        else if (it[in].damage_state==2) do_char_log(cn,1,"It's fairly old.\n");
                        else if (it[in].damage_state==3) do_char_log(cn,1,"It is old.\n");
                        else if (it[in].damage_state==4) do_char_log(cn,0,"It is very old and battered.\n");
                }
                if (IS_BUILDING(cn)) {
                        do_char_log(cn,1,"Temp: %d, Sprite: %d,%d.\n",it[in].temp,it[in].sprite[0],it[in].sprite[1]);
                        do_char_log(cn,1,"In-Active Age %d of %d.\n",it[in].current_age[0],it[in].max_age[0]);
                        do_char_log(cn,1,"Active Age %d of %d.\n",it[in].current_age[1],it[in].max_age[1]);
                        do_char_log(cn,1,"Damage %d of %d.\n",it[in].current_damage,it[in].max_damage);
                        do_char_log(cn,1,"Active %d of %d.\n",it[in].active,it[in].duration);
                        do_char_log(cn,1,"Driver=%d [%d,%d,%d,%d,%d,%d,%d,%d,%d,%d].\n",
                                it[in].driver,it[in].data[0],it[in].data[1],it[in].data[2],it[in].data[3],it[in].data[4],
                                        it[in].data[5],it[in].data[6],it[in].data[7],it[in].data[8],it[in].data[9]);
                }

                if ((ch[cn].flags&CF_GOD) || IS_BUILDING(cn)) look_door_info(cn,in);

                if (ch[cn].flags&CF_GOD) {
                        do_char_log(cn,2,"ID=%d, Temp=%d, Value: %dG %dS.\n",in,it[in].temp,it[in].value/100,it[in].value%100);
                        do_char_log(cn,2,"active=%d, sprite=%d/%d\n",it[in].active,it[in].sprite[0],it[in].sprite[1]);
                        do_char_log(cn,2,"max_age=%d/%d, current_age=%d/%d\n",it[in].max_age[0],it[in].max_age[1],it[in].current_age[0],it[in].current_age[1]);
                        do_char_log(cn,2,"max_damage=%d, current_damage=%d\n",it[in].max_damage,it[in].current_damage);			
                }

                in2=ch[cn].citem;
                /* CS, 000208: Check for sane item */
                if (IS_SANEITEM(in2)) {
                        do_char_log(cn,1," \n");
                        do_char_log(cn,1,"You compare it with a %s:\n",it[in2].name);
                        if (it[in].weapon[0]>it[in2].weapon[0])
                                do_char_log(cn,1,"A %s is the better weapon.\n",it[in].name);
                        else if (it[in].weapon[0]<it[in2].weapon[0])
                                do_char_log(cn,1,"A %s is the better weapon.\n",it[in2].name);
                        else do_char_log(cn,1,"No difference as a weapon.\n");

                        if (it[in].armor[0]>it[in2].armor[0])
                                do_char_log(cn,1,"A %s is the better armor.\n",it[in].name);
                        else if (it[in].armor[0]<it[in2].armor[0])
                                do_char_log(cn,1,"A %s is the better armor.\n",it[in2].name);
                        else do_char_log(cn,1,"No difference as armor.\n");
                } else {
                        if (it[in].flags & IF_IDENTIFIED)
                                item_info(cn, in, 1);
                }
                // Remote scan of tombstones
                if (it[in].temp == IT_TOMBSTONE && it[in].data[0]) {

                        do_ransack_corpse(cn, it[in].data[0], "In the tombstone you notice %s!\n");
                }
		if (it[in].driver==57) {
			int percent;

			percent=min(100,100*(ch[cn].points_tot/10)/(it[in].data[4]+1));

			if (percent<50) do_char_log(cn,2,"You sense that it's too early in your career to touch this pole.\n");
			else if (percent<70) do_char_log(cn,2,"You sense that it's a bit early in your career to touch this pole.\n");			
		}
        }
}

int barter(int cn,int opr,int flag) // flag=1 merchant is selling, flag=0 merchant is buying
{
        int pr;

        if (flag) {
                pr=opr*4-(opr*ch[cn].skill[SK_BARTER][5])/50;
                if (pr<opr) pr=opr;
        } else {
                pr=opr/4+(opr*ch[cn].skill[SK_BARTER][5])/200;
                if (pr>opr) pr=opr;
        }

        return pr;
}

/* MyV2 (Nov 26): a grave's window, GRAVE_SLOTS wide: the backpack (0-59), the worn items (60-79), the held item (80)
 * and the gold (81). nr below GRAVE_SLOTS takes one, GRAVE_DESCRIBE and up describes it. */
static int grave_item(int co,int nr)
{
        if (nr<INVSLOTS) return INV(co,nr);
        if (nr<INVSLOTS+20) return ch[co].worn[nr-INVSLOTS];
        if (nr==GRAVE_HELD) return ch[co].citem;
        return 0;
}

static void do_grave_char(int cn,int co,int nr)
{
        int in;

        if (abs(ch[cn].x-ch[co].x)+abs(ch[cn].y-ch[co].y)>1) return;

        if (nr>=GRAVE_DESCRIBE && nr<GRAVE_DESCRIBE+GRAVE_SLOTS) {
                if ((in=grave_item(co,nr-GRAVE_DESCRIBE))!=0 && !(in&0x80000000)) {
                        do_char_log(cn,1,"%s:\n",it[in].name);
                        do_char_log(cn,1,"%s\n",it[in].description);
                }
        } else if (nr==GRAVE_GOLD) {
                if (ch[co].gold) {
                        ch[cn].gold+=ch[co].gold;
                        chlog(cn,"Took %dG %dS",ch[co].gold/100,ch[co].gold%100);
                        do_char_log(cn,1,"You took %dG %dS.\n",ch[co].gold/100,ch[co].gold%100);
                        ch[co].gold=0;
                }
        } else if (nr>=0 && nr<GRAVE_SLOTS) {
                if ((in=grave_item(co,nr))!=0 && !(in&0x80000000)) {
                        god_take_from_char(in,co);
                        if (god_give_char(in,cn)) {
                                chlog(cn,"Took %s",it[in].name);
                                do_char_log(cn,1,"You took a %s.\n",it[in].reference);
                        } else {	// back where it was (the grave's backpack may be full as well)
                                if (nr<INVSLOTS) INV(co,nr)=in;
                                else if (nr<INVSLOTS+20) ch[co].worn[nr-INVSLOTS]=in;
                                else ch[co].citem=in;
                                it[in].carried=co;
                                do_char_log(cn,0,"You cannot take the %s because your inventory is full.\n",it[in].reference);
                        }
                }
        }
        do_look_char(cn,co,0,0,1);
}

void do_shop_char(int cn,int co,int nr)
{
        int in,pr,in2,flag=0,tmp;

        if (co<=0 || co>=MAXCHARS) return;
        if (ch[co].flags&CF_BODY) { do_grave_char(cn,co,nr); return; }
        if (nr<0 || nr>=124) return;
        if (godshop_cat(co)) { godshop_take(cn,co,nr); return; }	// the gods' merchants (godshop.c)
        if (!(ch[co].flags&CF_MERCHANT) && !(ch[co].flags&CF_BODY)) return;
        if (!(ch[co].flags&CF_BODY) && !do_char_can_see(cn,co)) return;
        if ((ch[co].flags&CF_BODY) && abs(ch[cn].x-ch[co].x)+abs(ch[cn].y-ch[co].y)>1) return;

        // MyV2 merchants (merch.c): selling, buying, pages, seller's remorse
        if ((ch[co].flags&CF_MERCHANT) && ch[cn].citem) { merch_sell(cn,co); do_look_char(cn,co,0,0,1); return; }
        if ((ch[co].flags&CF_MERCHANT) && nr<40) { merch_take(cn,co,nr); do_look_char(cn,co,0,0,1); return; }
        if (ch[co].flags&CF_MERCHANT) merch_fill(cn,co);	// (looking at an item: nr 62+)

        if ((in=ch[cn].citem)!=0 && (ch[co].flags&CF_MERCHANT)) {
                if (in&0x80000000) {
                        do_char_log(cn,0,"You want to sell money? Weird!\n");
                        return;
                }

                in2=ch[co].data[0];
                if ((it[in].flags&IF_ARMOR) && (it_temp[in2].flags&IF_ARMOR)) flag=1;
                if ((it[in].flags&IF_WEAPON) && (it_temp[in2].flags&IF_WEAPON)) flag=1;
                if ((it[in].flags&IF_MAGIC) && (it_temp[in2].flags&IF_MAGIC)) flag=1;
                if ((it[in].flags&IF_MISC) && (it_temp[in2].flags&IF_MISC)) flag=1;
                if (!flag) {
                        do_char_log(cn,0,"%s doesn't buy those.\n",ch[co].name);
                        return;
                }
                pr=barter(cn,do_item_value(in),0);

                if (ch[co].gold<pr) {
                        do_char_log(cn,0,"%s cannot afford that.\n",ch[co].reference);
                        return;
                }
                ch[cn].citem=0;

                ch[cn].gold+=pr;

                if (set_of_temp(it[in].temp)) it[in].used=USE_EMPTY;	// Fire / Ice pieces: only the god shop sells them, so merchants don't keep them
                else god_give_char(in,co);
                chlog(cn,"Sold %s",it[in].name);
                do_char_log(cn,1,"You sold a %s for %dG %dS.\n",it[in].reference,pr/100,pr%100);

                tmp=it[in].temp;
                if (tmp>0 && tmp<MAXTITEM) it_temp[tmp].t_sold++;
        } else {
                if (nr<62) {
                        if (nr<40) {
                                if ((in=INV(co,nr))!=0) {
                                        if (ch[co].flags&CF_MERCHANT) {
                                                pr=barter(cn,do_item_value(in),1);
                                                if (ch[cn].gold<pr) {
                                                        do_char_log(cn,0,"You cannot afford that.\n");
                                                        return;
                                                }
                                        } else pr=0;
                                        god_take_from_char(in,co);
                                        if (god_give_char(in,cn)) {
                                                if (ch[co].flags&CF_MERCHANT) {

                                                        ch[cn].gold-=pr;

                                                        chlog(cn,"Bought %s",it[in].name);
                                                        do_char_log(cn,1,"You bought a %s for %dG %dS.\n",it[in].reference,pr/100,pr%100);

                                                        tmp=it[in].temp;
                                                        if (tmp>0 && tmp<MAXTITEM) it_temp[tmp].t_bought++;
                                                } else {
                                                        chlog(cn,"Took %s",it[in].name);
                                                        do_char_log(cn,1,"You took a %s.\n",it[in].reference);
                                                }
                                        } else {
                                                god_give_char(in,co);
                                                if (ch[co].flags&CF_MERCHANT)
                                                        do_char_log(cn,0,"You cannot buy the %s because your inventory is full.\n",it[in].reference);
                                                else
                                                        do_char_log(cn,0,"You cannot take the %s because your inventory is full.\n",it[in].reference);
                                        }
                                }
                        } else if (nr<60) {
                                if ((ch[co].flags&CF_BODY) && (in=ch[co].worn[nr-40])!=0) {
                                        god_take_from_char(in,co);
                                        if (god_give_char(in,cn)) {
                                                chlog(cn,"Took %s",it[in].name);
                                                do_char_log(cn,1,"You took a %s.\n",it[in].reference);
                                        } else {
                                                god_give_char(in,co);
                                                do_char_log(cn,0,"You cannot take the %s because your inventory is full.\n",it[in].reference);
                                        }
                                }
                        } else if (nr==60) {
                                if ((ch[co].flags&CF_BODY) && (in=ch[co].citem)!=0) {
                                        god_take_from_char(in,co);
                                        if (god_give_char(in,cn)) {
                                                chlog(cn,"Took %s",it[in].name);
                                                do_char_log(cn,1,"You took a %s.\n",it[in].reference);
                                        } else {
                                                god_give_char(in,co);
                                                do_char_log(cn,0,"You cannot take the %s because your inventory is full.\n",it[in].reference);
                                        }
                                }
                        } else {
                                if ((ch[co].flags&CF_BODY) && ch[co].gold) {
                                        ch[cn].gold+=ch[co].gold;
                                        chlog(cn,"Took %dG %dS",ch[co].gold/100,ch[co].gold%100);
                                        do_char_log(cn,1,"You took %dG %dS.\n",ch[co].gold/100,ch[co].gold%100);
                                        ch[co].gold=0;
                                }
                        }
                } else {
                        nr-=62;

                        if (nr<40) {
                                if ((in=INV(co,nr))!=0) {
                                        do_char_log(cn,1,"%s:\n",it[in].name);
                                        do_char_log(cn,1,"%s\n",it[in].description);
                                }
                        } else if (nr<61) {
                                if ((ch[co].flags&CF_BODY) && (in=ch[co].worn[nr-40])!=0) {
                                        do_char_log(cn,1,"%s:\n",it[in].name);
                                        do_char_log(cn,1,"%s\n",it[in].description);
                                }
                        } else {
                                if ((ch[co].flags&CF_BODY) && (in=ch[co].citem)!=0) {
                                        do_char_log(cn,1,"%s:\n",it[in].name);
                                        do_char_log(cn,1,"%s\n",it[in].description);
                                }
                        }
                }
        }
        do_look_char(cn,co,0,0,1);
}

int do_depot_cost(int in)
{
        int cost;

        cost=1;
        cost+=it[in].value/1600;
        cost+=(it[in].power*it[in].power*it[in].power)/16000;

        if (it[in].flags&IF_LABYDESTROY) cost+=20000;

        return cost;
}

int do_add_depot(int cn,int in)
{
        int n;

        for (n=0; n<62; n++)
                if (!ch[cn].depot[n]) break;

        if (n==62) return 0;

        ch[cn].depot[n]=in;
	do_update_char(cn);

        return 1;
}

void do_pay_depot(int cn)
{
        int c,in,n,lv,ln,tmp;

        while (1) {
                c=get_depot_cost(cn);

                if (c>ch[cn].data[13]) {
                        lv=99999999; ln=-1;
                        for (n=0; n<62; n++) {
                                if ((in=ch[cn].depot[n])!=0) {
                                        tmp=do_item_value(in);
                                        if (tmp<lv) { lv=tmp; ln=n; }
                                }
                        }
                        if (ln==-1) { chlog(cn,"PANIC: depot forced sale failed!"); return; }
                        ch[cn].data[13]+=lv/2;
                        in=ch[cn].depot[ln];
                        it[in].used=USE_EMPTY;
                        ch[cn].depot[ln]=0;
                        ch[cn].depot_sold++;
                        chlog(cn,"Bank sold %s for %dG %dS to pay for depot (slot %d)",
                                it[in].name,(lv/2)/100,(lv/2)%100,ln);
                } else {
                        ch[cn].data[13]-=c;
                        ch[cn].depot_cost+=c;
                        break;
                }
        }
}

void do_depot_char(int cn,int co,int nr)
{
        int in,pr=0;

        if (co<=0 || co>=MAXCHARS || nr<0 || nr>=124) return;
        if (cn!=co) return;

        if (!(map[ch[cn].x+ch[cn].y*MAPX].flags&MF_BANK) && !(ch[cn].flags&CF_GOD)) {
                do_char_log(cn,0,"You cannot access your depot outside a bank.\n");
                return;
        }

        if ((in=ch[cn].citem)!=0) {

                if (in&0x80000000) {
                        do_char_log(cn,0,"Use #deposit to put money in the bank!\n");
                        return;
                }

                if (!do_maygive(cn,0,in) || (it[in].flags&IF_NODEPOT)) {
                        do_char_log(cn,0,"You are not allowed to do that!\n");
                        return;
                }

                pr=do_depot_cost(in);

                if (do_add_depot(co,in)) {
                        ch[cn].citem=0;
                        do_char_log(cn,1,"You deposited %s. The rent is %dG %dS per Astonian day or %dG %dS per Earth day.\n",
                                it[in].reference,
                                pr/100, pr%100, (pr*18)/100, (pr*18)%100);
                        chlog(cn,"Deposited %s",it[in].name);
                }
        } else {
                if (nr<62) {
                        if ((in=ch[co].depot[nr])!=0) {
                                if (god_give_char(in,cn)) {
                                        ch[co].depot[nr]=0;
                                        do_char_log(cn,1,"You took the %s from your depot.\n",it[in].reference);
                                        chlog(cn,"Took %s from depot",it[in].name);
                                } else do_char_log(cn,0,"You cannot take the %s because your inventory is full.\n",it[in].reference);
                        }

                } else {
                        nr-=62;

                        if ((in=ch[co].depot[nr])!=0) {
                                do_char_log(cn,1,"%s:\n",it[in].name);
                                do_char_log(cn,1,"%s\n",it[in].description);
                        }
                }
        }
}

/* ---- the trash window (Nov 20, Cody): a trash can used with an empty hand, or #trash anywhere (Nov 25: every player,
 * for the Godot client's HUD trash can), opens a window
 * like the depot. Shift+click puts backpack items in it (the client sends 1000+slot), a click on one takes it back,
 * the Trash button (2000, the client asks twice) destroys them all, closing the window (3000) gives them back. While
 * waiting there an item stays the player's (carried, it[].x = TRASH_MARK): the item collector leaves it alone, and a
 * login after a crash returns it (trash_sweep). Gold can't go in. */
/* tier glow and item marks (stack counts, scroll charges) for a depot or trash window's 62 slots */
static void send_window_marks(int nr,unsigned int *items,int count)
{
	unsigned char tb[2+LOOK_SLOTS],mb[2+2*LOOK_SLOTS];
	int m;

	memset(tb,0,sizeof(tb)); tb[0]=SV_TIERS; tb[1]=1;
	memset(mb,0,sizeof(mb)); mb[0]=SV_ITEMMARKS; mb[1]=1;
	for (m=0; m<LOOK_SLOTS; m++) mb[3+m*2]=255;
	for (m=0; m<count && m<LOOK_SLOTS; m++) {
		if (!IS_SANEITEM(items[m]) || !it[items[m]].used) continue;
		tb[2+m]=tier_item_glow(items[m]);
		item_marks(items[m],mb+2+m*2,mb+3+m*2);
	}
	xsend(nr,tb,sizeof(tb));
	xsend(nr,mb,sizeof(mb));
}

static int trash[MAXCHARS][62];

static void trash_send(int cn)
{
	int n,m,in,spr,nr=ch[cn].player;
	char buf[16];

	buf[0]=SV_LOOK1;
	for (n=0; n<7; n++) *(unsigned short*)(buf+1+n*2)=35;
	*(unsigned char*)(buf+15)=0;
	xsend(nr,buf,16);

	buf[0]=SV_LOOK2;
	*(unsigned short*)(buf+1)=35;
	*(unsigned short*)(buf+13)=35;
	*(unsigned short*)(buf+3)=ch[cn].sprite;
	*(unsigned int*)(buf+5)=ch[cn].points_tot;
	*(unsigned int*)(buf+9)=ch[cn].hp[5];
	xsend(nr,buf,16);

	buf[0]=SV_LOOK3;
	*(unsigned short*)(buf+1)=ch[cn].end[5];
	*(unsigned short*)(buf+3)=(ch[cn].a_hp+500)/1000;
	*(unsigned short*)(buf+5)=(ch[cn].a_end+500)/1000;
	*(unsigned short*)(buf+7)=cn|0x4000;			// the trash window (the depot is |0x8000)
	*(unsigned short*)(buf+9)=(unsigned short)char_id(cn);
	*(unsigned short*)(buf+11)=ch[cn].mana[5];
	*(unsigned short*)(buf+13)=(ch[cn].a_mana+500)/1000;
	xsend(nr,buf,16);

	buf[0]=SV_LOOK4;
	*(unsigned short*)(buf+1)=35;
	*(unsigned short*)(buf+3)=35;
	*(unsigned short*)(buf+10)=35;
	*(unsigned short*)(buf+12)=35;
	*(unsigned short*)(buf+14)=35;
	*(unsigned char*)(buf+5)=1;
	*(unsigned int*)(buf+6)=0;
	xsend(nr,buf,16);

	buf[0]=SV_LOOK5;
	memset(buf+1,0,15); memcpy(buf+1,"Trash",5);
	xsend(nr,buf,16);

	for (n=0; n<62; n+=2) {
		buf[0]=SV_LOOK6;
		buf[1]=n;
		for (m=n; m<min(62,n+2); m++) {
			in=trash[cn][m];
			spr=(IS_SANEITEM(in) && it[in].used) ? it[in].sprite[0] : 0;
			*(unsigned short*)(buf+2+(m-n)*6)=spr;
			*(unsigned int*)(buf+4+(m-n)*6)=0;
		}
		xsend(nr,buf,16);
	}
	{
		unsigned int items[62];
		for (m=0; m<62; m++) items[m]=trash[cn][m];
		send_window_marks(nr,items,62);
	}
}

/* #buffs (Nov 25): the spells on the player, with their power and the time left; harmful ones in red */
void do_buffs(int cn)
{
	int n,in,left,shown=0,t;

	if (!IS_SANECHAR(cn)) return;
	for (n=0; n<20; n++) {
		if (!(in=ch[cn].spell[n]) || !IS_SANEITEM(in) || !it[in].used) continue;
		if (!shown++) do_char_log(cn,1,"Your spells:\n");
		left=it[in].active/TICKS; t=it[in].temp;
		do_char_log(cn,(t==SK_CURSE || t==SK_STUN || t==SK_WARCRY || t==SK_WARCRY2) ? 0 : 2," %-16s power %3d, %d:%02d left\n",
			it[in].name,it[in].power,left/60,left%60);
	}
	if (!shown) do_char_log(cn,1,"No spells are on you.\n");
}

int trash_item(int cn,int n)
{
	if (!IS_SANECHAR(cn) || n<0 || n>=62) return 0;
	return trash[cn][n];
}

/* everything in the trash window back to the backpack (what doesn't fit waits there) */
void trash_return(int cn)
{
	int n,in,left=0,back=0;
	if (!IS_SANECHAR(cn)) return;
	for (n=0; n<62; n++) {
		if (!(in=trash[cn][n])) continue;
		if (!IS_SANEITEM(in) || !it[in].used || it[in].carried!=cn || it[in].x!=TRASH_MARK) { trash[cn][n]=0; continue; }
		it[in].x=0;
		if (god_give_char(in,cn)) { trash[cn][n]=0; back++; }
		else { it[in].x=TRASH_MARK; left++; }
	}
	if (left) do_char_log(cn,0,"Your backpack is full: %d item%s still wait%s in the trash window.\n",left,left==1 ? "" : "s",left==1 ? "s" : "");
}

/* login: items marked for the trash but not in the window (the server stopped meanwhile) go back */
void trash_sweep(int cn)
{
	int in;
	if (!IS_SANECHAR(cn)) return;
	memset(trash[cn],0,sizeof(trash[cn]));
	for (in=1; in<MAXITEM; in++)
		if (it[in].used && it[in].carried==cn && it[in].x==TRASH_MARK) {
			it[in].x=0;
			if (!god_give_char(in,cn)) { it[in].x=TRASH_MARK; do_char_log(cn,0,"Your backpack is full: the %s waits in the trash window.\n",it[in].reference); }
		}
}

void do_trash(int cn)
{
	if (!IS_SANECHAR(cn) || !(ch[cn].flags&CF_PLAYER)) return;
	trash_send(cn);
	do_char_log(cn,1,"Shift+click items in your backpack to put them in the trash, click one in the window to take it back. The Trash button destroys them.\n");
}

// MyV2: /spellup <name> <power> - a god puts Bless, Protect and Enhance on an online player.
// The target's own cap still applies (the spell functions lower it); race and moon do not.
void do_spellup(int cn,char *name,char *pw)
{
	extern int spell_godcast;
	int co,power,ok=0;

	if (!name || !*name || !pw || !*pw) { do_char_log(cn,0,"Usage: /spellup <name> <power>\n"); return; }
	co=dbatoi(name);
	if (!IS_SANECHAR(co) || ch[co].used!=USE_ACTIVE || !(ch[co].flags&CF_PLAYER) || (ch[co].flags&CF_BODY)) {
		do_char_log(cn,0,"No player called %s is online.\n",name); return;
	}
	power=atoi(pw);
	if (power<1) power=1;
	if (power>999) power=999;

	spell_godcast=1;
	ok+=spell_bless(cn,co,power);
	ok+=spell_protect(cn,co,power);
	ok+=spell_enhance(cn,co,power);
	spell_godcast=0;

	if (co!=cn) do_char_log(co,1,"A god has blessed you.\n");
	do_char_log(cn,1,"Spellup on %s at power %d: %d of 3 spells took hold.\n",ch[co].name,power,ok);
	chlog(cn,"Spellup %s power %d",ch[co].name,power);
}

void do_trash_char(int cn,int n)
{
	int in,k,s,cnt=0;
	if (!IS_SANECHAR(cn) || !(ch[cn].flags&CF_PLAYER)) return;
	if (n==3000) { trash_return(cn); return; }		// the window was closed
	if (n>=0 && n<62) {					// take one back
		if ((in=trash[cn][n])!=0) {
			it[in].x=0;
			if (god_give_char(in,cn)) trash[cn][n]=0;
			else { it[in].x=TRASH_MARK; do_char_log(cn,0,"Your backpack is full.\n"); }
		}
	} else if (n>=62 && n<124) {				// look at one
		if (IS_SANEITEM(in=trash[cn][n-62]) && it[in].used) { do_char_log(cn,1,"%s:\n",it[in].name); do_char_log(cn,1,"%s\n",it[in].description); }
		return;
	} else if (n>=1000 && n<1000+INVSLOTS) {		// Shift+click in the backpack: into the trash
		s=n-1000;
		if (!(in=INV(cn,s))) return;
		for (k=0; k<62; k++) if (!trash[cn][k]) break;
		if (k==62) { do_char_log(cn,0,"The trash window is full.\n"); return; }
		INV(cn,s)=0;
		it[in].x=TRASH_MARK; it[in].y=0;
		trash[cn][k]=in;
		do_update_char(cn);
	} else if (n==2000) {					// the Trash button (asked twice by the client)
		for (k=0; k<62; k++) {
			if (!(in=trash[cn][k])) continue;
			trash[cn][k]=0;
			if (!IS_SANEITEM(in) || !it[in].used || it[in].carried!=cn || it[in].x!=TRASH_MARK) continue;
			chlog(cn,"Trashed %s (%d)",it[in].name,in);
			it[in].used=USE_EMPTY;
			cnt++;
		}
		if (cnt) do_char_log(cn,1,"You disposed of %d item%s.\n",cnt,cnt==1 ? "" : "s");
	} else return;
	trash_send(cn);
}

void do_look_char(int cn,int co,int godflag,int autoflag,int lootflag)
{
        int p,n,nr,hp_diff=0,end_diff=0,mana_diff=0,in,pr,spr,m;
        char buf[16],*killer;

        if (co<=0 || co>=MAXCHARS) return;

        if ((ch[co].flags&CF_BODY) && abs(ch[cn].x-ch[co].x)+abs(ch[cn].y-ch[co].y)>1) return;
	if ((ch[co].flags&CF_BODY) && !lootflag) return;

        if (godflag || (ch[co].flags&CF_BODY)) p=1;
        else p=do_char_can_see(cn,co);
        if (!p) return;

        // the gods' merchants show the page this viewer is on (godshop.c)
        if (godshop_cat(co) && !autoflag) godshop_fill(cn,co);

        // a merchant restocks whenever his shop is opened, not only after a trade
        // (do_shop_char already did it when lootflag is set)
        else if ((ch[co].flags&CF_MERCHANT) && !autoflag) merch_fill(cn,co);	// MyV2 merchants: this viewer's page (merch.c)
        if (!autoflag) merch_look(cn,co);	// dealing with another merchant now: the last one keeps what was sold to him

        if (!autoflag && !(ch[co].flags&CF_MERCHANT) && !(ch[co].flags&CF_BODY)) {
		if ((ch[cn].flags&CF_PLAYER) && !autoflag) {
			ch[cn].data[71]+=CNTSAY;
			if (ch[cn].data[71]>MAXSAY) {
				do_char_log(cn,0,"Oops, you're a bit too fast for me!\n");
				return;
			}
		}

                if (ch[co].description[0]) do_char_log(cn,1,"%s\n",ch[co].description);
                else do_char_log(cn,1,"You see %s.\n",ch[co].reference);

                if (IS_PLAYER(co) && ch[co].data[0]) {
                        if (ch[co].text[0][0]) {
                                do_char_log(cn,0,"%s is away from keyboard; Message:\n",ch[co].name);
                                do_char_log(cn,3,"  \"%s\"\n", ch[co].text[0]);
                        } else {
                                do_char_log(cn,0,"%s is away from keyboard.\n",ch[co].name);
                        }
                }

                if ((ch[co].flags&(CF_PLAYER)) && (ch[co].kindred&KIN_PURPLE))
                        do_char_log(cn,0,"%s is a follower of the Purple One.\n",ch[co].reference);

                if (!godflag && cn!=co && (ch[cn].flags&(CF_PLAYER)) && !(ch[cn].flags&CF_INVISIBLE)&& !(ch[cn].flags&CF_SHUTUP))
                	do_char_log(co,1,"%s looks at you.\n",ch[cn].name);

                if ((ch[co].flags&(CF_PLAYER)) && ch[co].data[14] && !(ch[co].flags&CF_GOD)) {
                        if (!ch[co].data[15]) killer="unknown causes";
                        else if (ch[co].data[15]>=MAXCHARS) killer=ch[ch[co].data[15]&0xffff].reference;
                        else killer=ch_temp[ch[co].data[15]].reference;

                        do_char_log(cn,1,"%s died %d times, the last time on the day %d of the year %d, killed by %s %s.\n",
                                ch[co].reference,
                                ch[co].data[14],
                                ch[co].data[16]%300,ch[co].data[16]/300,
                                killer,
                                get_area_m(ch[co].data[17]%MAPX,ch[co].data[17]/MAPX,1));
                }

                if ((ch[co].flags&(CF_PLAYER)) && ch[co].data[44] && !(ch[co].flags&CF_GOD)) {
                        do_char_log(cn,1,"%s was saved from death %d times.\n",
                                ch[co].reference,
                                ch[co].data[44]);
                }

                if ((ch[co].flags&(CF_PLAYER)) && (ch[co].flags&(CF_POH))) {
                        if (ch[co].flags&CF_POH_LEADER) {
                                do_char_log(cn,0,"%s is a Leader among the Purples of Honor.\n",ch[co].reference);
                        } else {
                                do_char_log(cn,0,"%s is a Purple of Honor.\n",ch[co].reference);
                        }
                }

                if (ch[co].text[3][0] && (ch[co].flags&CF_PLAYER)) {
                        do_char_log(cn,0,"%s\n",ch[co].text[3]);
                }
        }

        nr=ch[cn].player;

        buf[0]=SV_LOOK1;
        if (p<=75) {
                *(unsigned short*)(buf+1)=(ch[co].worn[0] ? it[ch[co].worn[0]].sprite[0] : 0);
                *(unsigned short*)(buf+3)=(ch[co].worn[2] ? it[ch[co].worn[2]].sprite[0] : 0);
                *(unsigned short*)(buf+5)=(ch[co].worn[3] ? it[ch[co].worn[3]].sprite[0] : 0);
                *(unsigned short*)(buf+7)=(ch[co].worn[5] ? it[ch[co].worn[5]].sprite[0] : 0);
                *(unsigned short*)(buf+9)=(ch[co].worn[6] ? it[ch[co].worn[6]].sprite[0] : 0);
                *(unsigned short*)(buf+11)=(ch[co].worn[7] ? it[ch[co].worn[7]].sprite[0] : 0);
                *(unsigned short*)(buf+13)=(ch[co].worn[8] ? it[ch[co].worn[8]].sprite[0] : 0);
                *(unsigned char*)(buf+15)=autoflag;
        } else {
                *(unsigned short*)(buf+1)=35;
                *(unsigned short*)(buf+3)=35;
                *(unsigned short*)(buf+5)=35;
                *(unsigned short*)(buf+7)=35;
                *(unsigned short*)(buf+9)=35;
                *(unsigned short*)(buf+11)=35;
                *(unsigned short*)(buf+13)=35;
                *(unsigned char*)(buf+15)=autoflag;
        }
        xsend(nr,buf,16);

        buf[0]=SV_LOOK2;

        if (p<=75) {
                *(unsigned short*)(buf+1)=(ch[co].worn[9] ? it[ch[co].worn[9]].sprite[0] : 0);
                *(unsigned short*)(buf+13)=(ch[co].worn[10] ? it[ch[co].worn[10]].sprite[0] : 0);
        } else {
                *(unsigned short*)(buf+1)=35;
                *(unsigned short*)(buf+13)=35;
        }

        *(unsigned short*)(buf+3)=ch[co].sprite;
        *(unsigned int*)(buf+5)=ch[co].points_tot;
        if (p>75) {
                hp_diff=ch[co].hp[5]/2-RANDOM(ch[co].hp[5]+1);
                end_diff=ch[co].end[5]/2-RANDOM(ch[co].end[5]+1);
                mana_diff=ch[co].mana[5]/2-RANDOM(ch[co].mana[5]+1);
        }
        *(unsigned int*)(buf+9)=ch[co].hp[5]+hp_diff;
        xsend(nr,buf,16);

        buf[0]=SV_LOOK3;
        *(unsigned short*)(buf+1)=ch[co].end[5]+end_diff;
        *(unsigned short*)(buf+3)=(ch[co].a_hp+500)/1000+hp_diff;
        *(unsigned short*)(buf+5)=(ch[co].a_end+500)/1000+end_diff;
        *(unsigned short*)(buf+7)=co;
        *(unsigned short*)(buf+9)=(unsigned short)char_id(co);
        *(unsigned short*)(buf+11)=ch[co].mana[5]+mana_diff;
        *(unsigned short*)(buf+13)=(ch[co].a_mana+500)/1000+mana_diff;

        xsend(nr,buf,16);

        buf[0]=SV_LOOK4;
        if (p<=75) {
                *(unsigned short*)(buf+1)=(ch[co].worn[1] ? it[ch[co].worn[1]].sprite[0] : 0);
                *(unsigned short*)(buf+3)=(ch[co].worn[4] ? it[ch[co].worn[4]].sprite[0] : 0);
                *(unsigned short*)(buf+10)=(ch[co].worn[11] ? it[ch[co].worn[11]].sprite[0] : 0);
                *(unsigned short*)(buf+12)=(ch[co].worn[12] ? it[ch[co].worn[12]].sprite[0] : 0);
                *(unsigned short*)(buf+14)=(ch[co].worn[13] ? it[ch[co].worn[13]].sprite[0] : 0);
        } else {
                *(unsigned short*)(buf+1)=35;
                *(unsigned short*)(buf+3)=35;
                *(unsigned short*)(buf+10)=35;
                *(unsigned short*)(buf+12)=35;
                *(unsigned short*)(buf+14)=35;
        }
        if ((ch[co].flags&(CF_MERCHANT|CF_BODY)) && !autoflag) {
                *(unsigned char*)(buf+5)=(ch[co].flags&CF_BODY) ? 1|LOOK_GRAVE : 1;
                if ((in=ch[cn].citem)!=0) {
                        if (ch[co].flags&CF_MERCHANT) {
                                pr=(in&0x80000000) ? 0 : merch_buy_price(cn,co,in);
                        } else pr=0;
                } else pr=0;
                *(unsigned int*)(buf+6)=pr;
        } else {
                *(unsigned char*)(buf+5)=0;
        }

        xsend(nr,buf,16);

        buf[0]=SV_LOOK5;
        for (n=0; n<15; n++) buf[n+1]=ch[co].name[n];
        xsend(nr,buf,16);

        if ((ch[co].flags&(CF_MERCHANT|CF_BODY)) && !autoflag) {
                int body=(ch[co].flags&CF_BODY)!=0, items=body ? INVSLOTS : 40, worn0=body ? INVSLOTS : 40;

                {	// item tiers of the shop / grave slots, for the glow (tier.c)
                        unsigned char tb[2+LOOK_SLOTS];
                        memset(tb,0,sizeof(tb)); tb[0]=SV_TIERS; tb[1]=1;
                        for (m=0; m<items; m++) tb[2+m]=tier_item_glow(INV(co,m));
                        if (body) {
                                for (m=0; m<20; m++) tb[2+worn0+m]=tier_item_glow(ch[co].worn[m]);
                                tb[2+GRAVE_HELD]=tier_item_glow(ch[co].citem);
                        }
                        xsend(nr,tb,sizeof(tb));
                }
                {	// item marks (spell scroll letter and charges) of the shop / grave slots (tier.c)
                        unsigned char mb[2+2*LOOK_SLOTS];
                        memset(mb,0,sizeof(mb)); mb[0]=SV_ITEMMARKS; mb[1]=1;
                        for (m=0; m<LOOK_SLOTS; m++) mb[3+m*2]=255;
                        for (m=0; m<items; m++) item_marks(INV(co,m),mb+2+m*2,mb+3+m*2);
                        if (body) {
                                for (m=0; m<20; m++) item_marks(ch[co].worn[m],mb+2+(worn0+m)*2,mb+3+(worn0+m)*2);
                                item_marks(ch[co].citem,mb+2+GRAVE_HELD*2,mb+3+GRAVE_HELD*2);
                        }
                        xsend(nr,mb,sizeof(mb));
                }
                for (n=0; n<items; n+=2) {
                        buf[0]=SV_LOOK6;
                        buf[1]=n;
                        for (m=n; m<min(items,n+2); m++) {
                                if ((in=INV(co,m))!=0) {
                                        spr=it[in].sprite[0];
                                        if (ch[co].flags&CF_MERCHANT) {
                                                pr=merch_sell_price(cn,co,in);
                                        } else pr=0;
                                } else { spr=pr=0; }
                                *(unsigned short*)(buf+2+(m-n)*6)=spr;
                                *(unsigned int*)(buf+4+(m-n)*6)=pr;
                        }
                        xsend(nr,buf,16);
                }

                for (n=0; n<20; n+=2) {
                        buf[0]=SV_LOOK6;
                        buf[1]=n+worn0;
                        for (m=n; m<min(20,n+2); m++) {
                                if ((in=ch[co].worn[m])!=0 && body) {
                                        spr=it[in].sprite[0];
                                        pr=0;
                                } else { spr=pr=0; }
                                *(unsigned short*)(buf+2+(m-n)*6)=spr;
                                *(unsigned int*)(buf+4+(m-n)*6)=pr;
                        }
                        xsend(nr,buf,16);
                }

                buf[0]=SV_LOOK6;
                buf[1]=worn0+20;
                if (IS_SANEITEM(in=ch[co].citem) && body) {
                        spr=it[in].sprite[0];
                        pr=0;
                } else { spr=pr=0; }
                *(unsigned short*)(buf+2+0*6)=spr;
                *(unsigned int*)(buf+4+0*6)=pr;

                if (ch[co].gold && body) {
                        if (ch[co].gold>999999) spr=121;
                        else if (ch[co].gold>99999) spr=120;
                        else if (ch[co].gold>9999) spr=41;
                        else if (ch[co].gold>999) spr=40;
                        else if (ch[co].gold>99) spr=39;
                        else if (ch[co].gold>9) spr=38;
                        else spr=37;
                        pr=0;
                } else { spr=pr=0; }
                *(unsigned short*)(buf+2+1*6)=spr;
                *(unsigned int*)(buf+4+1*6)=pr;
                xsend(nr,buf,16);
        }

        if ((ch[cn].flags&(CF_GOD|CF_IMP|CF_USURP)) && !autoflag && !(ch[co].flags&CF_MERCHANT) && !(ch[co].flags&CF_BODY) && !(ch[co].flags&CF_GOD)) {
                do_char_log(cn,3,"This is char %d, created from template %d, pos %d,%d\n",co,ch[co].temp,ch[co].x,ch[co].y);
		if (ch[co].flags&CF_GOLDEN) do_char_log(cn,3,"Golden List.\n");
		if (ch[co].flags&CF_BLACK) do_char_log(cn,3,"Black List.\n");
        }
}

void do_look_depot(int cn,int co)
{
        int n,nr,in,pr,spr,m;
        char buf[16];

        if (co<=0 || co>=MAXCHARS) return;
        if (cn!=co) return;

        if (!(map[ch[cn].x+ch[cn].y*MAPX].flags&MF_BANK) && !(ch[cn].flags&CF_GOD)) {
                do_char_log(cn,0,"You cannot access your depot outside a bank.\n");
                return;
        }

        nr=ch[cn].player;

        buf[0]=SV_LOOK1;
        *(unsigned short*)(buf+1)=35;
        *(unsigned short*)(buf+3)=35;
        *(unsigned short*)(buf+5)=35;
        *(unsigned short*)(buf+7)=35;
        *(unsigned short*)(buf+9)=35;
        *(unsigned short*)(buf+11)=35;
        *(unsigned short*)(buf+13)=35;
        *(unsigned char*)(buf+15)=0;
        xsend(nr,buf,16);

        buf[0]=SV_LOOK2;

        *(unsigned short*)(buf+1)=35;
        *(unsigned short*)(buf+13)=35;

        *(unsigned short*)(buf+3)=ch[co].sprite;
        *(unsigned int*)(buf+5)=ch[co].points_tot;

        *(unsigned int*)(buf+9)=ch[co].hp[5];
        xsend(nr,buf,16);

        buf[0]=SV_LOOK3;
        *(unsigned short*)(buf+1)=ch[co].end[5];
        *(unsigned short*)(buf+3)=(ch[co].a_hp+500)/1000;
        *(unsigned short*)(buf+5)=(ch[co].a_end+500)/1000;
        *(unsigned short*)(buf+7)=co|0x8000;
        *(unsigned short*)(buf+9)=(unsigned short)char_id(co);
        *(unsigned short*)(buf+11)=ch[co].mana[5];
        *(unsigned short*)(buf+13)=(ch[co].a_mana+500)/1000;

        xsend(nr,buf,16);

        buf[0]=SV_LOOK4;
        *(unsigned short*)(buf+1)=35;
        *(unsigned short*)(buf+3)=35;
        *(unsigned short*)(buf+10)=35;
        *(unsigned short*)(buf+12)=35;
        *(unsigned short*)(buf+14)=35;
        *(unsigned char*)(buf+5)=1;

        // CS, 000205: Check for sane item (not money)
        if (IS_SANEITEM(in=ch[cn].citem)) pr=TICKS*do_depot_cost(in);
        else pr=0;

        *(unsigned int*)(buf+6)=pr;
        xsend(nr,buf,16);

        buf[0]=SV_LOOK5;
        for (n=0; n<15; n++) buf[n+1]=ch[co].name[n];
        xsend(nr,buf,16);

        for (n=0; n<62; n+=2) {
                buf[0]=SV_LOOK6;
                buf[1]=n;
                for (m=n; m<min(62,n+2); m++) {
                        if ((in=ch[co].depot[m])!=0) {
                                spr=it[in].sprite[0];
                                pr=TICKS*do_depot_cost(in);
                        } else { spr=pr=0; }
                        *(unsigned short*)(buf+2+(m-n)*6)=spr;
                        *(unsigned int*)(buf+4+(m-n)*6)=pr;
                }
                xsend(nr,buf,16);
        }
        {
                unsigned int items[62];
                for (m=0; m<62; m++) items[m]=ch[co].depot[m];
                send_window_marks(nr,items,62);
        }
}

// DEBUG ADDED: JC 07/11/2001
void do_look_player_depot(int cn,char *cv)
{
        int in,m;
	int count = 0;

        int co = dbatoi(cv);
	if (!IS_SANECHAR(co)) {
		do_char_log(cn,0,"Bad character: %s!\n", cv);
		return;
	}
	do_char_log(cn,1,"Depot contents for : %s\n", ch[co].name);
	do_char_log(cn,1,"-----------------------------------\n");

	for(m=0; m<62; m++) {
		if ((in=ch[co].depot[m])!=0) {
			do_char_log(cn,1,"%6d: %s\n",in,it[in].name);
			count++;
		}
	}

	do_char_log(cn,1," \n");
        do_char_log(cn,1,"Total : %d items.\n",count);
}

void do_look_player_inventory(int cn,char *cv)
{
        int n,in;
        int count = 0;

        int co = dbatoi(cv);
        if (!IS_SANECHAR(co)) {
                do_char_log(cn,0,"Bad character: %s!\n", cv);
                return;
        }
        do_char_log(cn,1,"Inventory contents for : %s\n", ch[co].name);
        do_char_log(cn,1,"-----------------------------------\n");

        for (n=0; n<INVSLOTS; n++) {
               if ((in=INV(co,n))!=0) {
                        do_char_log(cn,1,"%6d: %s\n",in,it[in].name);
                        count++;
		}
	}

        do_char_log(cn,1," \n");
        do_char_log(cn,1,"Total : %d items.\n",count);
}

void do_look_player_equipment(int cn,char *cv)
{
        int n,in;
        int count = 0;

        int co = dbatoi(cv);
        if (!IS_SANECHAR(co)) {
                do_char_log(cn,0,"Bad character: %s!\n", cv);
                return;
        }
        do_char_log(cn,1,"Equipment for : %s\n", ch[co].name);
        do_char_log(cn,1,"-----------------------------------\n");

        for (n=0; n<20; n++) {
               if ((in=ch[co].worn[n])!=0) {
                        do_char_log(cn,1,"%6d: %s\n",in,it[in].name);
                        count++;
		}
	}

        do_char_log(cn,1," \n");
        do_char_log(cn,1,"Total : %d items.\n",count);
}


void do_steal_player(int cn, char *cv, char *ci)
{
	int n;
	int i_index = 0;
	char found_i = 0;
	char found_d = 0;
	char found_e = 0;

	int co = dbatoi(cv);
	int in = atoi(ci);

	if (!IS_SANECHAR(co)) {
		do_char_log(cn,0,"Bad character: %s!\n", cv);
		return;
	} else if (in == 0)
		return;

	//look through depot and inventory for this item
	for (n=0; n<INVSLOTS; n++) {
		if (in==INV(co,n)) {
			i_index = n;
			found_i = !(0);
			break;
		}
	}

	if (!found_i) {
		for (n=0; n<62; n++) {
			if (in==ch[co].depot[n]) {
				i_index = n;
				found_d = !(0);
				break;
			}
		}
	}

	if (!found_i && !found_d) {
		for (n=0; n<20; n++) {
			if (in==ch[co].worn[n]) {
				i_index = n;
				found_e = !(0);
				break;
			}
		}
	}

	if (found_i | found_d | found_e) {
		if (god_give_char(in,cn)) {
			if (found_i)
				INV(co,i_index)=0;
			else if (found_d)
				ch[co].depot[i_index]=0;
			else if (found_e)
				ch[co].worn[i_index]=0;
			
			do_char_log(cn,1,"You stole %s from %s.",it[in].reference, ch[co].name);
		} else do_char_log(cn,0,"You cannot take the %s because your inventory is full.\n",it[in].reference);
	} else
		do_char_log(cn,0,"Item not found.\n");
}

static inline void map_add_light(int x,int y,int v)
{
        register unsigned int m;
        // if (x<0 || x>=MAPX || y<0 || y>=MAPY || v==0) return;

        m=x+y*MAPX;

        map[m].light+=v;

        if (map[m].light<0) {
//              xlog("Error in light computations at %d,%d (+%d=%d).",x,y,v,map[m].light);
                map[m].light=0;
        }
}

void do_add_light(int xc,int yc,int stren)
{
        int x,y,xs,ys,xe,ye,v,d,flag;
        unsigned long long prof;

        prof=prof_start();

        map_add_light(xc,yc,stren);

        if (stren<0) { flag=1; stren=-stren; }
        else flag=0;

        xs=max(0,xc-LIGHTDIST);
        ys=max(0,yc-LIGHTDIST);
        xe=min(MAPX-1,xc+1+LIGHTDIST);
        ye=min(MAPY-1,yc+1+LIGHTDIST);

        for (y=ys; y<ye; y++) {
                for (x=xs; x<xe; x++) {
                        if (x==xc && y==yc) continue;
                        if ((xc-x)*(xc-x)+(yc-y)*(yc-y)>(LIGHTDIST*LIGHTDIST+1)) continue;
                        if ((v=can_see(0,xc,yc,x,y,LIGHTDIST))!=0) {
                                d=stren/(v*(abs(xc-x)+abs(yc-y)));
                                if (flag) map_add_light(x,y,-d);
                                else map_add_light(x,y,d);
                        }
                }
        }
        prof_stop(9,prof);
}

// will put citem into item[X], X being the first free slot.
// returns the slot number on success, -1 otherwise.
int do_store_item(int cn)
{
        int n;

        if (ch[cn].citem&0x80000000) return -1;

        for (n=0; n<INVSLOTS; n++)
                if (!INV(cn,n)) break;

        if (n==INVSLOTS) return -1;

        INV(cn,n)=ch[cn].citem;
        ch[cn].citem=0;

	do_update_char(cn);

        return n;

}

int do_swap_item(int cn,int n)
{
        int tmp,in,m;
        static char *at_text[5]={"not brave enough","not determined enough","not intuitive enough","not agile enough","not strong enough"};

        if (ch[cn].citem&0x80000000) return -1;

        if (n<0 || n>19) return -1; // sanity check

        tmp=ch[cn].citem;

        // check prerequisites:
        if (tmp) {
                if (it[tmp].driver==52 && it[tmp].data[0]!=cn) {
                        if (it[tmp].data[0]==0) {
                                char buf[300];

                                it[tmp].data[0]=cn;

                                sprintf(buf,"%s Engraved in it are the letters \"%s\".",
                                        it[tmp].description,ch[cn].name);
                                if (strlen(buf)<200) strcpy(it[tmp].description,buf);
                        } else {
                                do_char_log(cn,0,"The gods frown at your attempt to wear another ones %s.\n",it[tmp].reference);
                                return -1;
                        }
                }
                for (m=0; m<5; m++) {
                        if (it[tmp].attrib[m][2]>ch[cn].attrib[m][0]) {
                                do_char_log(cn,0,"You're %s to use that.\n",at_text[m]);
                                return -1;
                        }
                }
                for (m=0; m<SKILLS; m++) {
                        if (it[tmp].skill[m][2]>ch[cn].skill[m][0]) {
                                do_char_log(cn,0,"You don't know how to use that.\n");
                                return -1;
                        }
                        if (it[tmp].skill[m][2] && !ch[cn].skill[m][0]) {
                                do_char_log(cn,0,"You don't know how to use that.\n");
                                return -1;
                        }
                }
                if (it[tmp].hp[2]>ch[cn].hp[0]) {
                        do_char_log(cn,0,"You don't have enough life force to use that.\n");
                        return -1;
                }
                if (it[tmp].end[2]>ch[cn].end[0]) {
                        do_char_log(cn,0,"You don't have enough endurance to use that.\n");
                        return -1;
                }
                if (it[tmp].mana[2]>ch[cn].mana[0]) {
                        do_char_log(cn,0,"You don't have enough mana to use that.\n");
                        return -1;
                }

                if ((it[tmp].driver==18 && (ch[cn].kindred&KIN_PURPLE)) ||
                    (it[tmp].driver==39 && !(ch[cn].kindred&KIN_PURPLE)) ||
                    (it[tmp].driver==40 && !(ch[cn].kindred&KIN_SEYAN_DU))) {
                        do_char_log(cn,0,"Ouch. That hurt.\n");
                        return -1;
                }

                if (it[tmp].min_rank>points2rank(ch[cn].points_tot)) {
                	do_char_log(cn,0,"You're not experienced enough to use that.\n");
                	return -1;
                }


                // check for correct placement:
                switch(n) {
                        case    WN_HEAD:        if (!(it[tmp].placement&PL_HEAD)) return -1; else break;
                        case    WN_NECK:        if (!(it[tmp].placement&PL_NECK)) return -1; else break;
                        case    WN_BODY:        if (!(it[tmp].placement&PL_BODY)) return -1; else break;
                        case    WN_ARMS:        if (!(it[tmp].placement&PL_ARMS)) return -1; else break;
                        case    WN_BELT:        if (!(it[tmp].placement&PL_BELT)) return -1; else break;
                        case    WN_LEGS:        if (!(it[tmp].placement&PL_LEGS)) return -1; else break;
                        case    WN_FEET:        if (!(it[tmp].placement&PL_FEET)) return -1; else break;
                        case    WN_LHAND:       if (!(it[tmp].placement&PL_SHIELD)) return -1;
                                                if ((in=ch[cn].worn[WN_RHAND])!=0 && (it[in].placement&PL_TWOHAND)) return -1;
                                                break;
                        case    WN_RHAND:       if (!(it[tmp].placement&PL_WEAPON)) return -1;
                                                if ((it[tmp].placement&PL_TWOHAND) && ch[cn].worn[WN_LHAND]) return -1;
                                                break;
                        case    WN_CLOAK:       if (!(it[tmp].placement&PL_CLOAK)) return -1; else break;
                        case    WN_RRING:
                        case    WN_LRING:       if (!(it[tmp].placement&PL_RING)) return -1; else break;
                        default:                return -1;
                }
        }

        ch[cn].citem=ch[cn].worn[n];
        ch[cn].worn[n]=tmp;

        do_update_char(cn);

        return n;
}

/* replaced by may_attack_message()
int do_mayattack(int cn,int co)
{
        int m1,m2,f;

        if (!(ch[cn].flags&CF_PLAYER)) return 1;
        if (!(ch[co].flags&CF_PLAYER)) return 1;

        m1=ch[cn].x+ch[cn].y*MAPX;
        m2=ch[co].x+ch[co].y*MAPX;
        f=map[m1].flags&map[m2].flags;  // make sure we take only flags present on both player's location

        if (f&MF_ARENA) return 1;

        if ((ch[cn].kindred&KIN_PURPLE) && (ch[co].kindred&KIN_PURPLE)) return 1;

        return 0;
}
*/

/* Check if cn may attack co. if (msg), tell cn if not. */
int may_attack_msg(int cn, int co, int msg)
{
        int m1,m2;

        if (!IS_SANECHAR(cn) || !IS_SANECHAR(co)) return 1;

	// unsafe gods may attack anyone
        if ((ch[cn].flags&CF_GOD && !(ch[cn].flags&CF_SAFE))) {
                return 1;
        }

        // unsafe gods may be attacked by anyone!
        if ((ch[co].flags&CF_GOD && !(ch[co].flags&CF_SAFE))) {
                return 1;
        }

	// player GC? act as if he would try to attack the master of the GC instead
        if (IS_COMPANION(cn) && ch[cn].data[64]==0) {
                cn=ch[cn].data[63];
                if (!IS_SANECHAR(cn)) return 1; // um, lets him try to kill this GC - it's got bad values anway
        }

        // NPCs may attack anyone, anywhere
        if (!IS_PLAYER(cn)) return 1;

        // Check for NOFIGHT
        m1=XY2M(ch[cn].x,ch[cn].y);
        m2=XY2M(ch[co].x,ch[co].y);
        if ((map[m1].flags|map[m2].flags)&MF_NOFIGHT) {
                if (msg) do_char_log(cn, 0, "You can't attack anyone here!\n");
                return 0;
        }

        // player GC? act as if he would try to attack the master of the GC instead
        if (IS_COMPANION(co) && ch[co].data[64]==0) {
                co=ch[co].data[63];
                if (!IS_SANECHAR(co)) return 1; // um, lets him try to kill this GC - it's got bad values anway
        }

        // Check for plr-npc (OK)
        if (!IS_PLAYER(cn) || !IS_PLAYER(co)) return 1;

        // Both are players. Check for Arena (OK)
        if (map[m1].flags & map[m2].flags & MF_ARENA) return 1;

        // Check if aggressor is purple
        if (!IS_PURPLE(cn)) {
                if (msg) do_char_log(cn, 0, "You can't attack other players! You're not a follower of the Purple One.\n");
                return 0;
        }

        // Check if victim is purple
        if (!IS_PURPLE(co)) {
                if (msg) do_char_log(cn, 0, "You can't attack %s! %s's not a follower of the Purple One.\n",
                                     ch[co].name,
                                     IS_FEMALE(co) ? "She" : "He");
                return 0;
        }

        // See if the ranks match:
        /*if (points2rank(ch[cn].points_tot)<9 && points2rank(ch[co].points_tot)>=9) {
                if (msg) do_char_log(cn,0,"You're not allowed to attack %s. %s is an officer, but you are not.\n",
                        ch[co].name,
                        (ch[co].kindred&KIN_MALE) ? "He" : "She");
                return 0;
        }
        if (points2rank(ch[cn].points_tot)>=9 && points2rank(ch[co].points_tot)<9) {
                if (msg) do_char_log(cn,0,"You're not allowed to attack %s. You are an officer, but %s is not.\n",
                        ch[co].name,
                        (ch[co].kindred&KIN_MALE) ? "he" : "she");
                return 0;
        }
        if (points2rank(ch[cn].points_tot)<20 && points2rank(ch[co].points_tot)>=20) {
                if (msg) do_char_log(cn,0,"You're not allowed to attack %s. %s is of noble birth, but you are not.\n",
                        ch[co].name,
                        (ch[co].kindred&KIN_MALE) ? "He" : "She");
                return 0;
        }
        if (points2rank(ch[cn].points_tot)>=20 && points2rank(ch[co].points_tot)<20) {
                if (msg) do_char_log(cn,0,"You're not allowed to attack %s. You are of noble birth, but %s is not.\n",
                        ch[co].name,
                        (ch[co].kindred&KIN_MALE) ? "he" : "she");
                return 0;
        }
        if (points2rank(ch[cn].points_tot)<9 && abs(points2rank(ch[cn].points_tot)-points2rank(ch[co].points_tot))>3) {
                if (msg) do_char_log(cn,0,"You're not allowed to attack %s. The rank difference is too large.\n",ch[co].name);
                return 0;
        }
        if (points2rank(ch[cn].points_tot)<20 && abs(points2rank(ch[cn].points_tot)-points2rank(ch[co].points_tot))>5) {
                if (msg) do_char_log(cn,0,"You're not allowed to attack %s. The rank difference is too large.\n",ch[co].name);
                return 0;
        }*/

	if (abs(points2rank(ch[cn].points_tot)-points2rank(ch[co].points_tot))>3) {
                if (msg) do_char_log(cn,0,"You're not allowed to attack %s. The rank difference is too large.\n",ch[co].name);
                return 0;
        }

        return 1;
}

void do_check_new_level(int cn)
{
        int hp=0,end=0,mana=0,diff,rank;

        if (!IS_PLAYER(cn)) return;

        rank=points2rank(ch[cn].points_tot);

        if (ch[cn].data[45]<rank) {
                if (ch[cn].kindred&(KIN_TEMPLAR|KIN_ARCHTEMPLAR)) {
                        hp=15; end=10; mana=5;
                }
                if (ch[cn].kindred&(KIN_MERCENARY|KIN_SORCERER|KIN_WARRIOR|KIN_SEYAN_DU)) {
                        hp=10; end=10; mana=10;
                }
                if (ch[cn].kindred&(KIN_HARAKIM|KIN_ARCHHARAKIM)) {
                        hp=5; end=10; mana=15;
                }
                if (hp==0) return;

                diff=rank-ch[cn].data[45];
                ch[cn].data[45]=rank;

                if (diff==1) do_char_log(cn,0,"You rose a level! Congratulations! You received %d hitpoints, %d endurance and %d mana.\n",
                                hp*diff,end*diff,mana*diff);
                else do_char_log(cn,0,"You rose %d levels! Congratulations! You received %d hitpoints, %d endurance and %d mana.\n",
                                diff,hp*diff,end*diff,mana*diff);
                /* CS, 991203: Announce the player's new rank */
                {
                        char message[100];
                        sprintf(message, "Hear ye, hear ye! %s has attained the rank of %s!",
                                ch[cn].name, rank_name[rank]);
                        herald_shout(cn, message);
                }

                ch[cn].hp[1]=hp*rank;
                ch[cn].end[1]=end*rank;
                ch[cn].mana[1]=mana*rank;

                do_update_char(cn);
        }
}

/* CS, 991103: Tell when a certain player last logged on. */
void do_seen(int cn, char *cco)
{
        int co;
        time_t last_date, current_date;
        int days;
        char *when;
        char interval[50];

        if (!*cco) {
                do_char_log(cn, 0, "When was WHO last seen?\n");
                return;
        }

        // numeric only for deities
        if (isdigit(*cco) && ((ch[cn].flags & (CF_IMP|CF_GOD|CF_USURP)) == 0)) {
                co = 0;
        } else {
                co = dbatoi_self(cn, cco);
        }

        if (!co) {
                do_char_log(cn, 0, "I've never heard of %s.\n", cco);
                return;
        }

        if (!IS_PLAYER(co)) {
                do_char_log(cn, 0, "%s is not a player.\n", ch[co].name);
                return;
        }

        if (!(ch[cn].flags&CF_GOD) && (ch[co].flags&CF_GOD)) {
                do_char_log(cn,0,"No one knows when the gods where last seen.\n");
                return;
        }

        if (ch[cn].flags&(CF_IMP|CF_GOD)) {
                time_t last,now;
                struct tm tlast,tnow,*tmp;

                last=max(ch[co].login_date,ch[co].logout_date);
                now=time(NULL);

                tmp=localtime(&last); tlast=*tmp;
                tmp=localtime(&now); tnow=*tmp;

                do_char_log(cn,2,"%s was last seen on %04d-%02d-%02d %02d:%02d:%02d (time now: %04d-%02d-%02d %02d:%02d:%02d)\n",
                        ch[co].name,
                        tlast.tm_year+1900,
                        tlast.tm_mon+1,
                        tlast.tm_mday,
                        tlast.tm_hour,
                        tlast.tm_min,
                        tlast.tm_sec,
                        tnow.tm_year+1900,
                        tnow.tm_mon+1,
                        tnow.tm_mday,
                        tnow.tm_hour,
                        tnow.tm_min,
                        tnow.tm_sec);

                if (ch[co].used==USE_ACTIVE && !(ch[co].flags&CF_INVISIBLE)) do_char_log(cn,2,"PS: %s is online right now!\n",ch[co].name);


        } else {
                last_date = max(ch[co].login_date, ch[co].logout_date) / (24*3600);
                current_date = time(NULL) / (24*3600);
                days = current_date - last_date;
                switch (days) {
                        case 0: when = "earlier today"; break;
                        case 1: when = "yesterday"; break;
                        case 2: when = "the day before yesterday"; break;
                        default: sprintf(interval, "%d days ago", days);
                                when = interval; break;
                }
                do_char_log(cn, 1, "%s was last seen %s.\n", ch[co].name, when);
        }
}

/* CS, 991204: Do not fight back if spelled */
void do_spellignore(int cn)
{
        ch[cn].flags ^= CF_SPELLIGNORE;
        if (ch[cn].flags & CF_SPELLIGNORE) {
                do_char_log(cn, 1, "Now ignoring spell attacks.\n");
        } else {
                do_char_log(cn, 1, "Now reacting to spell attacks.\n");
        }
}


/* CS, 000209: Remember PvP attacks */
void remember_pvp(int cn, int co)
{
        int mf;
        mf = map[XY2M(ch[cn].x,ch[cn].y)].flags;
        if (mf & MF_ARENA) return; // Arena attacks don't count

        /* Substitute masters for companions, some sanity checks */
        if (!IS_SANEUSEDCHAR(cn)) return;
        if (IS_COMPANION(cn)) cn = ch[cn].data[CHD_MASTER];
        if (!IS_SANEPLAYER(cn)) return;
        if (!IS_PURPLE(cn)) return;

        if (!IS_SANEUSEDCHAR(co)) return;
        if (IS_COMPANION(co)) co = ch[co].data[CHD_MASTER];
        if (!IS_SANEPLAYER(co)) return;

        if (cn == co) return;

        ch[cn].data[CHD_ATTACKTIME] = globs->ticker;
        ch[cn].data[CHD_ATTACKVICT] = co;
}


/* MyV2: Armor Mastery, how much less of a blow gets through the armor, in tenths of a percent */
int armor_mastery(int cn)
{
        int z=max(0,ch[cn].skill[SK_ARMORM][5]-ARMORM_START),full=ARMORM_FULL-ARMORM_START;     // a gentle curve: the first points do the most
        return ch[cn].skill[SK_ARMORM][0] ? min(ARMORM_MAX*10,ARMORM_MAX*10*z*(full+ARMORM_BEND)/(full*(z+ARMORM_BEND))) : 0;
}

/* MyV2 (Nov 25, Cody): the numbers of the Godot client's top rows, Offenses and Defenses lists (SV_META; slots in
 * client.h, which must match the client's MyV2MetaStats.cs). Hundredths where the client shows decimals.
 * The spells' rows come from meta_spells() in skill_driver.c. */
void meta_stats(int cn,int *val,unsigned char *show)
{
        static int stat_rows[]={META_ACCURACY,META_SPELLPOWER,META_SPELLCRIT,META_SPELLLEN,META_ATTUNE,META_ARMORM,META_DODGE,
                META_PARRYC,META_BLOCK,META_BLOCKAMT,META_DMGBONUS,META_HEALING,META_POTPOWER,META_POTLEN};
        int n,in,str,extra,avg,hit,moonmult=20,ahp,aend,amana,hp=0,end=0,mana=0;

        memset(val,0,META_COUNT*sizeof(int));
        memset(show,0,META_COUNT);
        if (!IS_SANECHAR(cn)) return;

        hit=get_fight_skill(cn);
        if ((ch[cn].flags&CF_PLAYER) && ch[cn].luck<0) hit+=ch[cn].luck/250-1;

        str=ch[cn].attrib[AT_STREN][5];
        extra=str>3 ? str/2-1 : 0;                              // RANDOM(str/2) in do_attack

        val[META_SPEED]=step_rate(ch_attack_step(cn,1),8);     // attack speed: blows a second (8 frames to a blow)
        val[META_SPEEDSTEP]=ch_attack_step(cn,1)-SPEED_OLDFAST; // the planner's attack step, counted the old way
        val[META_MOVESPEED]=step_rate(ch_move_step(cn),8);      // straight steps a second
        val[META_CASTSPEED]=step_rate(ch_cast_step(cn),8);      // casts a second
        val[META_BASESPEED]=ch[cn].speed_stat;                  // the Speed stat
        val[META_WEAPONSKILL]=fight_skill_number(cn);
        val[META_WEAPON]=ch[cn].weapon;
        val[META_HIT]=hit;
        val[META_PARRY]=hit;
        val[META_MANACOST]=ch[cn].skill[SK_CONCEN][0] ? max(0,10000-ch[cn].skill[SK_CONCEN][5]*10000/300) : 10000;

        val[META_PASSIVE]=val[META_ACTIVE]=val[META_DPASSIVE]=META_HEADING;
        avg=ch[cn].weapon*100+350+extra*50+(35+70)*5/10;        // lucky hits: 5 % +1d6, 5 % +2d6
        n=crit_chance(cn);
        if (n) {
                val[META_CRIT]=n*10;
                val[META_CRITMULT]=crit_mult(cn);
                avg=avg*(1000+n*(val[META_CRITMULT]-100)/100)/1000;
        }
        avg=avg*(1000+ch_stat[cn][ST_DMGBONUS])/1000;
        val[META_DAMAVG]=avg;
        val[META_DPS]=avg*val[META_SPEED]/100;
        val[META_DAMMAX]=ch[cn].weapon+6+extra;
        val[META_DAMMIN]=ch[cn].weapon+1;
        val[META_STRBONUS]=extra;
        val[META_LUCKY1]=500;
        val[META_LUCKY2]=500;
        val[META_SURROUND]=ch[cn].skill[SK_SURROUND][0] ? ch[cn].skill[SK_SURROUND][5] : 0;

        val[META_ARMOR]=ch[cn].armor;
        val[META_THORNS]=ch[cn].gethit_dam;

        // standing still, as do_regenerate()
        if (((globs->flags&GF_MAYHEM) || globs->newmoon) && (ch[cn].flags&CF_PLAYER)) moonmult=10;
        if (globs->fullmoon && (ch[cn].flags&CF_PLAYER)) moonmult=40;
        if (!(ch[cn].flags&CF_NOHPREG)) hp=moonmult*2+(ch[cn].skill[SK_REGEN][0] ? ch[cn].skill[SK_REGEN][5]*moonmult/30 : 0);
        if (!(ch[cn].flags&CF_NOENDREG)) end=moonmult*4+(ch[cn].skill[SK_REST][0] ? ch[cn].skill[SK_REST][5]*moonmult/30 : 0);
        if (!(ch[cn].flags&CF_NOMANAREG) && ch[cn].skill[SK_MEDIT][0]) mana=moonmult+ch[cn].skill[SK_MEDIT][5]*moonmult/30;
        ahp=ch[cn].a_hp; aend=ch[cn].a_end; amana=ch[cn].a_mana;
        tier_regen(cn,1,moonmult,(ch[cn].flags&CF_NOHPREG)!=0,(ch[cn].flags&CF_NOENDREG)!=0,(ch[cn].flags&CF_NOMANAREG)!=0);
        hp+=ch[cn].a_hp-ahp; end+=ch[cn].a_end-aend; mana+=ch[cn].a_mana-amana;
        ch[cn].a_hp=ahp; ch[cn].a_end=aend; ch[cn].a_mana=amana;
        in=ch[cn].worn[WN_NECK];
        if (tier_char_effect(cn,TE_ANKHGRACE)) {
                if (ch[cn].skill[SK_REGEN][0]) hp+=ch[cn].skill[SK_REGEN][5]*moonmult/60;
                if (ch[cn].skill[SK_REST][0]) end+=ch[cn].skill[SK_REST][5]*moonmult/60;
                if (ch[cn].skill[SK_MEDIT][0]) mana+=ch[cn].skill[SK_MEDIT][5]*moonmult/60;
        } else if (in) {
                int m=(it[in].temp==2019) ? 1 : (it[in].temp==2086 || it[in].temp==2082) ? 7 : 0;
                if ((m&1) && ch[cn].skill[SK_REGEN][0]) hp+=ch[cn].skill[SK_REGEN][5]*moonmult/120;
                if ((m&2) && ch[cn].skill[SK_REST][0]) end+=ch[cn].skill[SK_REST][5]*moonmult/120;
                if ((m&4) && ch[cn].skill[SK_MEDIT][0]) mana+=ch[cn].skill[SK_MEDIT][5]*moonmult/120;
        }
        for (n=0; n<20; n++) {
                if ((in=ch[cn].spell[n])>0 && in<MAXITEM && (it[in].flags&IF_PERMSPELL)) {
                        if (it[in].hp[0]!=-1) hp+=it[in].hp[0];
                        if (it[in].end[0]!=-1) end+=it[in].end[0];
                        if (it[in].mana[0]!=-1) mana+=it[in].mana[0];
                }
        }
        val[META_HPREG]=hp*TICKS/10;                            // 1000 a point, per tick
        val[META_ENDREG]=end*TICKS/10;
        val[META_MANAREG]=mana*TICKS/10;
        // MyV2: the bonus stats and Armor Mastery
        val[META_ACCURACY]=ch_stat[cn][ST_ACCURACY];
        val[META_HITEQUAL]=60+40*accuracy_saves(cn,12)/100;     // an equal who fights back: 12 of 20
        val[META_SPELLPOWER]=ch_stat[cn][ST_SPELLPOWER];
        val[META_SPELLCRIT]=ch_stat[cn][ST_SPELLCRIT];
        val[META_SPELLLEN]=ch_stat[cn][ST_SPELLLEN];
        val[META_DMGBONUS]=ch_stat[cn][ST_DMGBONUS];
        val[META_ATTUNE]=ch_stat[cn][ST_ATTUNE];
        val[META_ARMORM]=armor_mastery(cn)*10;
        avoid_chance(cn,&val[META_DODGE],&val[META_PARRYC]);
        val[META_DODGE]/=10;
        val[META_PARRYC]*=10;
        val[META_BLOCK]=block_chance(cn);
        if (val[META_BLOCK]) val[META_BLOCKAMT]=block_amount(cn);
        val[META_HEALING]=ch_stat[cn][ST_HEALING];
        val[META_POTPOWER]=ch_stat[cn][ST_POTPOWER];
        val[META_POTLEN]=ch_stat[cn][ST_POTLEN];

        val[META_IMMUN]=ch[cn].skill[SK_IMMUN][0] ? ch[cn].skill[SK_IMMUN][5]/2 : 0;     // spell_immunity()
        val[META_RESIST]=ch[cn].skill[SK_RESIST][0] ? ch[cn].skill[SK_RESIST][5] : 0;

        for (n=0; n<=META_PARRY; n++) show[n]=1;
        for (n=META_PASSIVE; n<=META_STRBONUS; n++) show[n]=1;   // the two lucky hits: not listed (Cody, Dec 30), still rolled
        show[META_HITEQUAL]=1;
        show[META_CRIT]=show[META_CRITMULT]=val[META_CRIT]>0;
        for (n=0; n<(int)(sizeof(stat_rows)/sizeof(stat_rows[0])); n++) show[stat_rows[n]]=val[stat_rows[n]]>0;
        show[META_ATTUNE]=1;                                    // a top row: always there
        show[META_SURROUND]=val[META_SURROUND]>0;
        show[META_DPASSIVE]=show[META_ARMOR]=show[META_HPREG]=show[META_ENDREG]=1;
        show[META_MANAREG]=ch[cn].skill[SK_MEDIT][0]!=0 || mana!=0;
        show[META_IMMUN]=val[META_IMMUN]>0;
        show[META_RESIST]=val[META_RESIST]>0;
        show[META_THORNS]=val[META_THORNS]>0;
        show[META_MOVESPEED]=show[META_BASESPEED]=1;

        meta_spells(cn,val,show);
        show[META_CASTSPEED]=show[META_ACTIVE];                 // under Active Stats, with the spells
}
