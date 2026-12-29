/*************************************************************************

This file is part of 'Mercenaries of Astonia v2'
Copyright (c) 1997-2001 Daniel Brockhaus (joker@astonia.com)
All rights reserved.

**************************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "server.h"
#include "driver.h"

void plr_map_remove(int cn)     // remove character from map
{
        int m,in;

        m=ch[cn].x+ch[cn].y*MAPX;

        map[m].ch=0;
        // MyV2: only his own claim: who died in the middle of a step freed the tile somebody else was walking to by then,
        // and two ended up on it, one of them unseen
        if (map[ch[cn].tox+ch[cn].toy*MAPX].to_ch==cn) map[ch[cn].tox+ch[cn].toy*MAPX].to_ch=0;

        if (ch[cn].light) {
                do_add_light(ch[cn].x,ch[cn].y,-ch[cn].light);
        }

        if (!(ch[cn].flags&CF_BODY)) {
                if ((in=map[m].it)!=0 && (it[in].flags&IF_STEPACTION)) {
                        step_driver_remove(cn,in);
                }
        }
}

int char_wears_item(int cn,int tmp)
{
        int in,n;

        for (n=0; n<20; n++)
                if ((in=ch[cn].worn[n])!=0 && it[in].temp==tmp) return 1;

        return 0;
}

void plr_map_set(int cn)        // set character to map and remove target character
{
        int m,in,ret,x,y;

        m=ch[cn].x+ch[cn].y*MAPX;

        // no-light ground: the character's own light goes out while on it, and comes back when leaving it
        if (map[m].flags&MF_NOLIGHT) {
                ch[cn].light=0;
                if ((ch[cn].flags&CF_PLAYER) && ch[cn].frx>0 && !(map[ch[cn].frx+ch[cn].fry*MAPX].flags&MF_NOLIGHT))
                        do_char_log(cn,0,"You feel your light being suppressed.\n");
                if (ch[cn].flags&CF_PLAYER) lab_glow_near(cn);
        } else if (ch[cn].frx>0 && (map[ch[cn].frx+ch[cn].fry*MAPX].flags&MF_NOLIGHT)) {
                do_update_char(cn);
                if (ch[cn].flags&CF_PLAYER) do_char_log(cn,1,"Your light returns.\n");
        }

        if (!(ch[cn].flags&CF_BODY)) {

                if ((in=map[m].it)!=0 && (it[in].flags&IF_STEPACTION)) {
                        ret=step_driver(cn,in);
                        if (ret==1) {
                                map[m].to_ch=0;

                                x=ch[cn].x+(ch[cn].x-ch[cn].frx);
                                y=ch[cn].y+(ch[cn].y-ch[cn].fry);
				
				if (!map[x+y*MAPX].ch) {
					ch[cn].x=x;
					ch[cn].y=y;

					map[ch[cn].x+ch[cn].y*MAPX].ch=cn;
	
					ch[cn].use_nr=0;
					ch[cn].skill_nr=0;
					ch[cn].attack_cn=0;
					ch[cn].goto_x=0;
					ch[cn].goto_y=0;
					ch[cn].misc_action=0;
	
					if (ch[cn].light) {
						do_add_light(ch[cn].x,ch[cn].y,ch[cn].light);
					}
					return;
				} else ret=-1;
                        }
			if (ret==-1) {
                                map[m].to_ch=0;

                                ch[cn].x=ch[cn].frx;
                                ch[cn].y=ch[cn].fry;
                                map[ch[cn].x+ch[cn].y*MAPX].ch=cn;

                                ch[cn].use_nr=0;
                                ch[cn].skill_nr=0;
                                ch[cn].attack_cn=0;
                                ch[cn].goto_x=0;
                                ch[cn].goto_y=0;
                                ch[cn].misc_action=0;

                                if (ch[cn].light) {
                                        do_add_light(ch[cn].x,ch[cn].y,ch[cn].light);
                                }
                                return;
                        }
                        /* CS, 991127: Support for step_teleport() */
                        if (ret==2) { // TELEPORT_SUCCESS
                                if (ch[cn].light) {
                                        do_add_light(ch[cn].x,ch[cn].y,ch[cn].light);
                                }
                                return;
                        }
                }

                if ((map[m].flags&MF_TAVERN) && (ch[cn].flags&(CF_PLAYER))) {
                        if (IS_BUILDING(cn)) {
                                god_build(cn,0);
                        }
                        ch[cn].tavern_x=ch[cn].x;
                        ch[cn].tavern_y=ch[cn].y;
                        chlog(cn,"Entered tavern");
                        plr_logout(cn,ch[cn].player,LO_TAVERN);
                        return;
                }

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
        }

        map[m].ch=cn;
        map[m].to_ch=0;

        if (!(ch[cn].flags&CF_BODY)) {

                if (ch[cn].light) {
                        do_add_light(ch[cn].x,ch[cn].y,ch[cn].light);
                }

                if (map[m].flags&MF_DEATHTRAP) {
                        do_char_log(cn,0,"You entered a Deathtrap. You are dead!\n");
                        chlog(cn,"entered a Deathtrap");
                        do_char_killed(0,cn);
                        return;
                }


        }
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
}

void plr_move_up(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].y--;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_move_down(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].y++;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_move_left(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].x--;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_move_right(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].x++;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_move_leftup(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].x--;
        ch[cn].y--;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_move_leftdown(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].x--;
        ch[cn].y++;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_move_rightup(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].x++;
        ch[cn].y--;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_move_rightdown(int cn)
{
        plr_map_remove(cn);
        ch[cn].frx=ch[cn].x;
        ch[cn].fry=ch[cn].y;
        ch[cn].x++;
        ch[cn].y++;
        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y;
        plr_map_set(cn);
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_up(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_UP;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_leftup(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_LEFTUP;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_leftdown(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_LEFTDOWN;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_down(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_DOWN;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_rightdown(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_RIGHTDOWN;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_rightup(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_RIGHTUP;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_left(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_LEFT;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_turn_right(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
        ch[cn].dir=DX_RIGHT;
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_attack(int cn,int surround)
{
        int co,x,y;

        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        x=ch[cn].x;
        y=ch[cn].y;

        switch(ch[cn].dir) {
                case DX_UP:     y--; break;
                case DX_DOWN:   y++; break;
                case DX_LEFT:   x--; break;
                case DX_RIGHT:  x++; break;
                default:        xlog("plr_attack (svr_act.c): unknown dir %d for char %d",ch[cn].dir,cn);
                                ch[cn].cerrno=ERR_FAILED;
                                return;
        }

        co=map[x+y*MAPX].ch;
        if (!co) co=map[x+y*MAPX].to_ch;
        if (!co) {
                co=ch[cn].attack_cn;
                if (ch[co].frx!=x || ch[co].fry!=y) co=0;
        }
        if (!co) {
                do_char_log(cn,2,"Your target moved away!\n");
                return;
        }

        if (ch[cn].attack_cn==co) do_attack(cn,co,surround);
}

void plr_give(int cn)
{
        int co,x,y;

        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        x=ch[cn].x;
        y=ch[cn].y;

        switch(ch[cn].dir) {
                case DX_UP:     y--; break;
                case DX_DOWN:   y++; break;
                case DX_LEFT:   x--; break;
                case DX_RIGHT:  x++; break;
                default:        xlog("plr_give (svr_act.c): Unknown dir %d for char %d",ch[cn].dir,cn);
                                ch[cn].cerrno=ERR_FAILED;
                                return;
        }

        co=map[x+y*MAPX].ch;
        if (!co) co=map[x+y*MAPX].to_ch;
        if (!co) {
                do_char_log(cn,2,"Your target moved away!\n");
                return;
        }

        do_give(cn,co);
}

void plr_pickup(int cn)
{
        int m,in,x,y,n;

        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        if (ch[cn].citem) { ch[cn].cerrno=ERR_FAILED; return; }

        if (ch[cn].dir==DX_UP && ch[cn].y>0) { m=ch[cn].x+ch[cn].y*MAPX-MAPX; x=ch[cn].x; y=ch[cn].y-1; }
        else if (ch[cn].dir==DX_DOWN && ch[cn].y<MAPY-1) { m=ch[cn].x+ch[cn].y*MAPX+MAPX; x=ch[cn].x; y=ch[cn].y+1; }
        else if (ch[cn].dir==DX_LEFT && ch[cn].x>0) { m=ch[cn].x+ch[cn].y*MAPX-1; x=ch[cn].x-1; y=ch[cn].y; }
        else if (ch[cn].dir==DX_RIGHT && ch[cn].x<MAPX-1) { m=ch[cn].x+ch[cn].y*MAPX+1; x=ch[cn].x+1; y=ch[cn].y; }
        else { ch[cn].cerrno=ERR_FAILED; return; }

        in=map[m].it;
        if (!in) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!(it[in].flags&IF_TAKE)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].cerrno=ERR_SUCCESS;
	do_update_char(cn);

        // support for money:
        if (it[in].flags&IF_MONEY) {
                ch[cn].gold+=it[in].value;

                do_char_log(cn,2,"You got %dG %dS\n",it[in].value/100,it[in].value%100);
                chlog(cn,"Took %dG %dS",it[in].value/100,it[in].value%100);

                map[m].it=0;

                it[in].used=USE_EMPTY;
                it[in].x=0;
                it[in].y=0;

                if (it[in].active) {
                        if (it[in].light[1])
                                do_add_light(x,y,-it[in].light[1]);
                } else {
                        if (it[in].light[0])
                                do_add_light(x,y,-it[in].light[0]);
                }
                return;
        }

        map[m].it=0;

        if (ch[cn].flags&(CF_PLAYER)) {
                for (n=0; n<INVSLOTS; n++) {
                        if (!INV(cn,n)) break;
                }
                if (n<INVSLOTS) INV(cn,n)=in;
                else ch[cn].citem=in;
                chlog(cn,"Took %s",it[in].name);
        } else ch[cn].citem=in;

        it[in].x=0;
        it[in].y=0;
        it[in].carried=cn;

        if (it[in].active) {
                if (it[in].light[1])
                        do_add_light(x,y,-it[in].light[1]);
        } else {
                if (it[in].light[0])
                        do_add_light(x,y,-it[in].light[0]);
        }
}

void plr_bow(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        do_char_log(cn,2,"You bow deeply.\n");
        do_area_log(cn,0,ch[cn].x,ch[cn].y,1,"%s bows deeply.\n",ch[cn].reference);
        chlog(cn,"Bows");
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_wave(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        do_char_log(cn,2,"You wave happily.\n");
        do_area_log(cn,0,ch[cn].x,ch[cn].y,1,"%s waves happily.\n",ch[cn].reference);
        chlog(cn,"Waves");
        ch[cn].cerrno=ERR_SUCCESS;
}

void plr_use(int cn)
{
        int m,in,x,y;

        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        if (ch[cn].dir==DX_UP && ch[cn].y>0) { m=ch[cn].x+ch[cn].y*MAPX-MAPX; x=ch[cn].x; y=ch[cn].y-1; }
        else if (ch[cn].dir==DX_DOWN && ch[cn].y<MAPY-1) { m=ch[cn].x+ch[cn].y*MAPX+MAPX; x=ch[cn].x; y=ch[cn].y+1; }
        else if (ch[cn].dir==DX_LEFT && ch[cn].x>0) { m=ch[cn].x+ch[cn].y*MAPX-1; x=ch[cn].x-1; y=ch[cn].y; }
        else if (ch[cn].dir==DX_RIGHT && ch[cn].x<MAPX-1) { m=ch[cn].x+ch[cn].y*MAPX+1; x=ch[cn].x+1; y=ch[cn].y; }
        else { ch[cn].cerrno=ERR_FAILED; return; }

        in=map[m].it;
        if (!in) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!(it[in].flags&(IF_USE|IF_USESPECIAL))) { ch[cn].cerrno=ERR_FAILED; return; }

        use_driver(cn,in,0);    // use_driver sets errno
}

void plr_skill(int cn)
{
        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        skill_driver(cn,ch[cn].skill_target2);  // skill_driver sets errno
}

void plr_drop(int cn)
{
        int m,in,x,y,tmp,money=0,in2;

        do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);

        in=ch[cn].citem;
        if (!in) return;

        if (ch[cn].dir==DX_UP && ch[cn].y>0) { m=ch[cn].x+ch[cn].y*MAPX-MAPX; x=ch[cn].x; y=ch[cn].y-1; }
        else if (ch[cn].dir==DX_DOWN && ch[cn].y<MAPY-1) { m=ch[cn].x+ch[cn].y*MAPX+MAPX; x=ch[cn].x; y=ch[cn].y+1; }
        else if (ch[cn].dir==DX_LEFT && ch[cn].x>0) { m=ch[cn].x+ch[cn].y*MAPX-1; x=ch[cn].x-1; y=ch[cn].y; }
        else if (ch[cn].dir==DX_RIGHT && ch[cn].x<MAPX-1) { m=ch[cn].x+ch[cn].y*MAPX+1; x=ch[cn].x+1; y=ch[cn].y; }
        else { ch[cn].cerrno=ERR_FAILED; return; }

        if ((in2=map[m].it)!=0 && (it[in2].flags&IF_STEPACTION)) {
                step_driver(cn,in2);
                ch[cn].cerrno=ERR_FAILED;
                return;
        }

        if (map[m].ch || map[m].to_ch || map[m].it || (map[m].flags&MF_MOVEBLOCK)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].citem=0;

        ch[cn].cerrno=ERR_SUCCESS;
	do_update_char(cn);

        if (in&0x80000000) {
                tmp=in&0x7FFFFFFF;
                in=god_create_item(1); // blank template
                if (!in) { ch[cn].cerrno=ERR_FAILED; return; }
                it[in].flags|=IF_TAKE|IF_LOOK|IF_MONEY;
                it[in].value=tmp;
                strcpy(it[in].reference, "some money");
                if (tmp>999999) {
                        strcpy(it[in].description, "A huge pile of gold coins");
                        it[in].sprite[0]=121;
                } else if (tmp>99999) {
                        strcpy(it[in].description, "A very large pile of gold coins");
                        it[in].sprite[0]=120;
                } else if (tmp>9999) {
                        strcpy(it[in].description, "A large pile of gold coins");
                        it[in].sprite[0]=41;
                } else if (tmp>999) {
                        strcpy(it[in].description, "A small pile of gold coins");
                        it[in].sprite[0]=40;
                } else if (tmp>99) {
                        strcpy(it[in].description, "Some gold coins");
                        it[in].sprite[0]=39;
                } else if (tmp>9) {
                        strcpy(it[in].description, "A pile of silver coins");
                        it[in].sprite[0]=38;
                } else if (tmp>2) {
                        strcpy(it[in].description, "A few silver coins");
                        it[in].sprite[0]=37;
                } else if (tmp==2) {
                        strcpy(it[in].description, "A couple of silver coins");
                        it[in].sprite[0]=37;
                } else if (tmp==1) {
                        strcpy(it[in].description, "A lonely silver coin");
                        it[in].sprite[0]=37;
                }
                money=1;

                chlog(cn,"Dropped %dG %dS",tmp/100,tmp%100);
        } else {
                if (!do_maygive(cn,0,in)) {
                        do_char_log(cn,0,"You are not allowed to do that!\n");
                        ch[cn].citem=in;
                        ch[cn].cerrno=ERR_FAILED;
                        return;
                }
                chlog(cn,"Dropped %s",it[in].name);
        }

        map[m].it=in;

        it[in].x=(short)x;
        it[in].y=(short)y;
        it[in].carried=0;

        if (it[in].active) {
                if (it[in].light[1])
                        do_add_light(x,y,it[in].light[1]);
        } else {
                if (it[in].light[0])
                        do_add_light(x,y,it[in].light[0]);
        }
}

void plr_misc(int cn)
{
        switch(ch[cn].status2) {
                case    0:      plr_attack(cn,0); break;
                case    1:      plr_pickup(cn); break;
                case    2:      plr_drop(cn); break;
                case    3:      plr_give(cn); break;
                case    4:      plr_use(cn); break;
                case    5:      plr_attack(cn,1); break;
                case    6:      plr_attack(cn,0); break;
                case    7:      plr_bow(cn); break;
                case    8:      plr_wave(cn); break;
                case    9:      plr_skill(cn); break;
                default:        xlog("plr_misc (svr_act.c): unknown status2 %d for char %d",ch[cn].status2,cn);
                                ch[cn].cerrno=ERR_FAILED;
                                break;
        }
}

int plr_check_target(int m)
{
        if (map[m].ch || map[m].to_ch) return 0;

        if (map[m].flags&MF_MOVEBLOCK) return 0;

        if (map[m].it && (it[map[m].it].flags&IF_MOVEBLOCK)) return 0;

        return 1;
}

int plr_set_target(int m,int cn)
{
        if (!plr_check_target(m)) return 0;

        map[m].to_ch=cn;

        return 1;
}


// -------------------
// interface functions
// -------------------

// Only these may be called from the outside!

void act_move_up(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].y<1) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_UP) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX-MAPX,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=16;

        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y-1;
}

void act_move_down(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].y>=MAPY-2) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_DOWN) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX+MAPX,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=24;

        ch[cn].tox=ch[cn].x;
        ch[cn].toy=ch[cn].y+1;
}

void act_move_left(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].x<1) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_LEFT) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX-1,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=32;

        ch[cn].tox=ch[cn].x-1;
        ch[cn].toy=ch[cn].y;
}

void act_move_right(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].x>=MAPX-2) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_RIGHT) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX+1,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=40;

        ch[cn].tox=ch[cn].x+1;
        ch[cn].toy=ch[cn].y;
}

void act_move_leftup(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].x<1) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].y<1) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_LEFTUP) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX-MAPX)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX-1)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX-MAPX-1,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=48;

        ch[cn].tox=ch[cn].x-1;
        ch[cn].toy=ch[cn].y-1;
}

void act_move_leftdown(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].x<1) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].y>=MAPY-2) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_LEFTDOWN) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX+MAPX)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX-1)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX+MAPX-1,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=60;

        ch[cn].tox=ch[cn].x-1;
        ch[cn].toy=ch[cn].y+1;
}

void act_move_rightup(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].x>=MAPX-2){ ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].y<1){ ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_RIGHTUP) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX-MAPX)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX+1)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX-MAPX+1,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=72;

        ch[cn].tox=ch[cn].x+1;
        ch[cn].toy=ch[cn].y-1;
}

void act_move_rightdown(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].x>=MAPX-2) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].y>=MAPY-2) { ch[cn].cerrno=ERR_FAILED; return; }
        if (ch[cn].dir!=DX_RIGHTDOWN) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!do_char_can_flee(cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX+MAPX)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_check_target(ch[cn].x+ch[cn].y*MAPX+1)) { ch[cn].cerrno=ERR_FAILED; return; }
        if (!plr_set_target(ch[cn].x+ch[cn].y*MAPX+MAPX+1,cn)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].status=84;

        ch[cn].tox=ch[cn].x+1;
        ch[cn].toy=ch[cn].y+1;
}

void act_turn_up(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_DOWN) act_turn_rightdown(cn);
        else if (ch[cn].dir==DX_LEFTDOWN) act_turn_left(cn);
        else if (ch[cn].dir==DX_RIGHTDOWN) act_turn_right(cn);
        else if (ch[cn].dir==DX_LEFT) act_turn_leftup(cn);
        else if (ch[cn].dir==DX_RIGHT) act_turn_rightup(cn);
        else if (ch[cn].dir==DX_LEFTUP) ch[cn].status=132;
        else ch[cn].status=148; // dir=DX_RIGHT and any possible insane value...
}

void act_turn_down(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_UP) act_turn_leftup(cn);
        else if (ch[cn].dir==DX_LEFTUP) act_turn_left(cn);
        else if (ch[cn].dir==DX_RIGHTUP) act_turn_right(cn);
        else if (ch[cn].dir==DX_LEFT) act_turn_leftdown(cn);
        else if (ch[cn].dir==DX_RIGHT) act_turn_rightdown(cn);
        else if (ch[cn].dir==DX_LEFTDOWN) ch[cn].status=140;
        else ch[cn].status=156; // dir=DX_RIGHT and any possible insane value...
}

void act_turn_left(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_RIGHT) act_turn_rightup(cn);
        else if (ch[cn].dir==DX_RIGHTUP) act_turn_up(cn);
        else if (ch[cn].dir==DX_RIGHTDOWN) act_turn_down(cn);
        else if (ch[cn].dir==DX_UP) act_turn_leftup(cn);
        else if (ch[cn].dir==DX_DOWN) act_turn_leftdown(cn);
        else if (ch[cn].dir==DX_LEFTUP) ch[cn].status=100;
        else ch[cn].status=116; // dir=DX_DOWN and any possible insane value...
}

void act_turn_right(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_LEFT) act_turn_leftdown(cn);
        else if (ch[cn].dir==DX_LEFTUP) act_turn_up(cn);
        else if (ch[cn].dir==DX_LEFTDOWN) act_turn_down(cn);
        else if (ch[cn].dir==DX_UP) act_turn_rightup(cn);
        else if (ch[cn].dir==DX_DOWN) act_turn_rightdown(cn);
        else if (ch[cn].dir==DX_RIGHTUP) ch[cn].status=108;
        else ch[cn].status=124; // dir=DX_DOWN and any possible insane value...
}

void act_turn_leftup(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_RIGHTDOWN) act_turn_down(cn);
        else if (ch[cn].dir==DX_DOWN) act_turn_leftdown(cn);
        else if (ch[cn].dir==DX_RIGHT) act_turn_rightup(cn);
        else if (ch[cn].dir==DX_RIGHTUP) act_turn_up(cn);
        else if (ch[cn].dir==DX_LEFTDOWN) act_turn_left(cn);
        else if (ch[cn].dir==DX_UP) ch[cn].status=96;
        else ch[cn].status=128; // dir=DX_LEFT and any possible insane value...
}

void act_turn_leftdown(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_RIGHTUP) act_turn_up(cn);
        else if (ch[cn].dir==DX_UP) act_turn_leftup(cn);
        else if (ch[cn].dir==DX_RIGHT) act_turn_rightdown(cn);
        else if (ch[cn].dir==DX_RIGHTDOWN) act_turn_down(cn);
        else if (ch[cn].dir==DX_LEFTUP) act_turn_left(cn);
        else if (ch[cn].dir==DX_DOWN) ch[cn].status=112;
        else ch[cn].status=136; // dir=DX_LEFT and any possible insane value...
}

void act_turn_rightup(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_LEFTDOWN) act_turn_down(cn);
        else if (ch[cn].dir==DX_DOWN) act_turn_rightdown(cn);
        else if (ch[cn].dir==DX_LEFT) act_turn_leftup(cn);
        else if (ch[cn].dir==DX_LEFTUP) act_turn_up(cn);
        else if (ch[cn].dir==DX_RIGHTDOWN) act_turn_right(cn);
        else if (ch[cn].dir==DX_UP) ch[cn].status=104;
        else ch[cn].status=144; // dir=DX_RIGHT and any possible insane value...
}

void act_turn_rightdown(int cn)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==DX_LEFTUP) act_turn_up(cn);
        else if (ch[cn].dir==DX_UP) act_turn_rightup(cn);
        else if (ch[cn].dir==DX_LEFT) act_turn_leftdown(cn);
        else if (ch[cn].dir==DX_LEFTDOWN) act_turn_down(cn);
        else if (ch[cn].dir==DX_RIGHTUP) act_turn_right(cn);
        else if (ch[cn].dir==DX_DOWN) ch[cn].status=120;
        else ch[cn].status=152; // dir=DX_LEFT and any possible insane value...
}

void act_turn(int cn,int dir)
{
        ch[cn].cerrno=ERR_NONE;

        if (ch[cn].dir==dir) { ch[cn].cerrno=ERR_SUCCESS; return; }

        switch(dir) {
                case DX_UP:             act_turn_up(cn); break;
                case DX_DOWN:           act_turn_down(cn); break;
                case DX_RIGHT:          act_turn_right(cn); break;
                case DX_LEFT:           act_turn_left(cn); break;
                case DX_LEFTUP:         act_turn_leftup(cn); break;
                case DX_LEFTDOWN:       act_turn_leftdown(cn); break;
                case DX_RIGHTUP:        act_turn_rightup(cn); break;
                case DX_RIGHTDOWN:      act_turn_rightdown(cn); break;
                default:        xlog("act_turn (svr_act.c): unknown dir %d for char %d",dir,cn);
                                ch[cn].cerrno=ERR_FAILED;
                                break;
        }
}

void act_attack(int cn)         // attack character in front of the character
{
        int v;

        ch[cn].cerrno=ERR_NONE;

        if (!(ch[cn].flags&CF_SIMPLE)) {
        	do {
                	v=RANDOM(3);
                } while (ch[cn].lastattack==v);
                ch[cn].lastattack=v;
                if (v) v+=4;
        } else v=0;

        switch(ch[cn].dir) {
                case    DX_UP:          if (ch[cn].y>0) { ch[cn].status=160; ch[cn].status2=v; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_DOWN:        if (ch[cn].y<MAPY-1) { ch[cn].status=168; ch[cn].status2=v; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_LEFT:        if (ch[cn].x>0) { ch[cn].status=176; ch[cn].status2=v; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_RIGHT:       if (ch[cn].y<MAPX-1) { ch[cn].status=184; ch[cn].status2=v; } else ch[cn].cerrno=ERR_FAILED; break;
                default:                ch[cn].cerrno=ERR_FAILED; break;
        }
}

void act_give(int cn)   // give current object to character in front of the character
{
        if ((ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].cerrno=ERR_NONE;

        switch(ch[cn].dir) {
                case    DX_UP:          if (ch[cn].y>0) { ch[cn].status=160; ch[cn].status2=3; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_DOWN:        if (ch[cn].y<MAPY-1) { ch[cn].status=168; ch[cn].status2=3; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_LEFT:        if (ch[cn].x>0) { ch[cn].status=176; ch[cn].status2=3; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_RIGHT:       if (ch[cn].y<MAPX-1) { ch[cn].status=184; ch[cn].status2=3; } else ch[cn].cerrno=ERR_FAILED; break;
                default:                ch[cn].cerrno=ERR_FAILED; break;
        }
}

void act_bow(int cn)
{
        if ((ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].cerrno=ERR_NONE;

        switch(ch[cn].dir) {
                case    DX_UP:          if (ch[cn].y>0) { ch[cn].status=160; ch[cn].status2=7; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_DOWN:        if (ch[cn].y<MAPY-1) { ch[cn].status=168; ch[cn].status2=7; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_LEFT:        if (ch[cn].x>0) { ch[cn].status=176; ch[cn].status2=7; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_RIGHT:       if (ch[cn].y<MAPX-1) { ch[cn].status=184; ch[cn].status2=7; } else ch[cn].cerrno=ERR_FAILED; break;
                default:                ch[cn].cerrno=ERR_FAILED; break;
        }
}

void act_wave(int cn)
{
        if ((ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].cerrno=ERR_NONE;

        switch(ch[cn].dir) {
                case    DX_UP:          if (ch[cn].y>0) { ch[cn].status=160; ch[cn].status2=8; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_DOWN:        if (ch[cn].y<MAPY-1) { ch[cn].status=168; ch[cn].status2=8; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_LEFT:        if (ch[cn].x>0) { ch[cn].status=176; ch[cn].status2=8; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_RIGHT:       if (ch[cn].y<MAPX-1) { ch[cn].status=184; ch[cn].status2=8; } else ch[cn].cerrno=ERR_FAILED; break;
                default:                ch[cn].cerrno=ERR_FAILED; break;
        }
}

void act_skill(int cn)
{
        if ((ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].cerrno=ERR_NONE;

        switch(ch[cn].dir) {
                case    DX_UP:          ch[cn].status=160; ch[cn].status2=9; return;
                case    DX_DOWN:        ch[cn].status=168; ch[cn].status2=9; return;
                case    DX_LEFT:        ch[cn].status=176; ch[cn].status2=9; return;
                case    DX_RIGHT:       ch[cn].status=184; ch[cn].status2=9; return;
        }
        ch[cn].cerrno=ERR_FAILED;
}

void act_pickup(int cn)         // get the object in front of the character
{
        if ((ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        ch[cn].cerrno=ERR_NONE;

        if (!do_char_can_flee(cn)  || (ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        switch(ch[cn].dir) {
                case    DX_UP:          if (ch[cn].y>0) { ch[cn].status=160; ch[cn].status2=1; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_DOWN:        if (ch[cn].y<MAPY-1) { ch[cn].status=168; ch[cn].status2=1; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_LEFT:        if (ch[cn].x>0) { ch[cn].status=176; ch[cn].status2=1; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_RIGHT:       if (ch[cn].y<MAPX-1) { ch[cn].status=184; ch[cn].status2=1; } else ch[cn].cerrno=ERR_FAILED; break;
                default:                ch[cn].cerrno=ERR_FAILED; break;
        }
}

void act_use(int cn)            // get the object in front of the character
{
        ch[cn].cerrno=ERR_NONE;

        if (!do_char_can_flee(cn) || (ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        switch(ch[cn].dir) {
                case    DX_UP:          if (ch[cn].y>0) { ch[cn].status=160; ch[cn].status2=4; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_DOWN:        if (ch[cn].y<MAPY-1) { ch[cn].status=168; ch[cn].status2=4; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_LEFT:        if (ch[cn].x>0) { ch[cn].status=176; ch[cn].status2=4; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_RIGHT:       if (ch[cn].y<MAPX-1) { ch[cn].status=184; ch[cn].status2=4; } else ch[cn].cerrno=ERR_FAILED; break;
                default:                ch[cn].cerrno=ERR_FAILED; break;
        }
}

void act_drop(int cn)           // drops the current object in front of the character
{
        ch[cn].cerrno=ERR_NONE;

        if (!do_char_can_flee(cn) || (ch[cn].flags&CF_SIMPLE)) { ch[cn].cerrno=ERR_FAILED; return; }

        switch(ch[cn].dir) {
                case    DX_UP:          if (ch[cn].y>0) { ch[cn].status=160; ch[cn].status2=2; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_DOWN:        if (ch[cn].y<MAPY-1) { ch[cn].status=168; ch[cn].status2=2; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_LEFT:        if (ch[cn].x>0) { ch[cn].status=176; ch[cn].status2=2; } else ch[cn].cerrno=ERR_FAILED; break;
                case    DX_RIGHT:       if (ch[cn].y<MAPX-1) { ch[cn].status=184; ch[cn].status2=2; } else ch[cn].cerrno=ERR_FAILED; break;
                default:                ch[cn].cerrno=ERR_FAILED; break;
        }
}

void act_idle(int cn)
{
        if ((globs->ticker&15)==(cn&15)) do_area_notify(cn,0,ch[cn].x,ch[cn].y,NT_SEE,cn,0,0,0);
}

// ------------------
// end of act library
// ------------------

void plr_reset_status(int cn)
{
        switch(ch[cn].dir) {
                case    DX_UP:          ch[cn].status=0; break;
                case    DX_DOWN:        ch[cn].status=1; break;
                case    DX_LEFT:        ch[cn].status=2; break;
                case    DX_RIGHT:       ch[cn].status=3; break;
                case    DX_LEFTUP:      ch[cn].status=4; break;
                case    DX_LEFTDOWN:    ch[cn].status=5; break;
                case    DX_RIGHTUP:     ch[cn].status=6; break;
                case    DX_RIGHTDOWN:   ch[cn].status=7; break;
                default:                xlog("plr_doact (svr_act.c): illegal value for dir: %d for char %d",ch[cn].dir,cn);
                                        ch[cn].dir=DX_UP;
                                        ch[cn].status=0;
                                        break;
        }
}


void plr_doact(int cn)
{
	unsigned long long prof;
	
        // put idle value in status in case driver does nothing...
        plr_reset_status(cn);

        if (group_active(cn)) {
        	prof=prof_start(); driver(cn); prof_stop(24,prof);
        }
}

/* MyV2 (Nov 27): rows 0-9 are faster than the game's old fastest (row 10): a 2 moves two frames on that tick
 * (plr_act). Each row is one frame per 20 ticks faster than the next. Only moves use rows 0-9 (really_update_char).
 * The Godot client has the same table (StatusSpeed.cs). */
unsigned char speedtab[SPEEDROWS][20]=
{
//  1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0
        {2,1,2,1,2,1,2,1,2,1,2,1,2,1,2,1,2,1,2,1},      //30 frames
        {2,1,2,1,2,1,2,1,2,1,1,2,1,2,1,2,1,2,1,1},      //29 frames
        {2,1,2,1,1,2,1,2,1,1,2,1,2,1,1,2,1,2,1,1},      //28 frames
        {2,1,2,1,1,2,1,1,2,1,1,2,1,1,2,1,1,2,1,1},      //27 frames
        {2,1,1,2,1,1,2,1,1,1,2,1,1,2,1,1,2,1,1,1},      //26 frames
        {2,1,1,1,2,1,1,1,2,1,1,1,2,1,1,1,2,1,1,1},      //25 frames
        {2,1,1,1,1,2,1,1,1,1,2,1,1,1,1,2,1,1,1,1},      //24 frames
        {2,1,1,1,1,1,2,1,1,1,1,1,1,2,1,1,1,1,1,1},      //23 frames
        {2,1,1,1,1,1,1,1,1,1,2,1,1,1,1,1,1,1,1,1},      //22 frames
        {2,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1},      //21 frames
        {1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1},      //20
        {1,1,1,1,1,1,1,1,1,0,1,1,1,1,1,1,1,1,1,1},      //19
        {1,1,1,1,1,0,1,1,1,1,1,1,1,1,0,1,1,1,1,1},      //18
        {1,1,1,0,1,1,1,1,1,0,1,1,1,1,1,1,0,1,1,1},      //17
        {1,1,0,1,1,1,1,0,1,1,1,1,0,1,1,1,1,0,1,1},      //16
        {1,1,0,1,1,1,0,1,1,1,0,1,1,1,0,1,1,1,0,1},      //15
        {1,0,1,1,0,1,1,1,0,1,1,0,1,1,0,1,1,0,1,1},      //14
        {1,0,1,1,0,1,1,0,1,1,0,1,1,0,1,1,0,1,1,0},      //13
        {0,1,1,0,1,1,0,1,0,1,1,0,1,1,0,1,0,1,0,1},      //12
        {0,1,0,1,0,1,0,1,1,0,1,0,1,0,1,0,1,1,0,1},      //11
        {1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0},      //10
        {1,0,1,0,1,0,1,0,0,1,0,1,0,1,0,1,0,0,1,0},      //9
        {1,0,0,1,0,0,1,0,1,0,0,1,0,0,1,0,1,0,1,0},      //8
        {0,1,0,0,1,0,0,1,0,0,1,0,0,1,0,0,1,0,0,1},      //7
        {0,1,0,0,1,0,0,0,1,0,0,1,0,0,1,0,0,1,0,0},      //6
        {0,0,1,0,0,0,1,0,0,0,1,0,0,0,1,0,0,0,1,0},      //5
        {0,0,1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1,0,0},      //4
        {0,0,0,1,0,0,0,0,0,1,0,0,0,0,0,0,1,0,0,0},      //3
        {0,0,0,0,0,1,0,0,0,0,0,0,0,0,1,0,0,0,0,0},      //2
        {0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0,0}       //1
};

/* MyV2 (Nov 27, Cody): move, attack and cast speed (really_update_char, svr_do.c). Rows of speedtab, 0 fastest. */
/* a player's Ghost Companion walks at its master's move speed while it isn't fighting (Cody, Nov 27) */
int ch_move_step(int cn)
{
        int co;

        if (ch[cn].temp==CT_COMPANION && !ch[cn].attack_cn && (co=ch[cn].data[63])>0 && co<MAXCHARS &&
            ch[co].used==USE_ACTIVE && (ch[co].flags&CF_PLAYER))
                return max(0,min(SPEEDROWS-1,ch[co].speed+ch[co].move_delta));
        return max(0,min(SPEEDROWS-1,ch[cn].speed+ch[cn].move_delta));
}

int ch_cast_step(int cn)
{
        return max(0,min(SPEEDROWS-1,ch[cn].speed+ch[cn].cast_delta));
}

/* melee: a two-handed axe makes blows AXE2H_SLOW steps slower */
int ch_attack_step(int cn,int melee)
{
        int s=ch[cn].speed,in;

        if (melee && (in=ch[cn].worn[WN_RHAND])!=0 && IS_SANEITEM(in) &&
            (it[in].flags&(IF_WP_AXE|IF_WP_TWOHAND))==(IF_WP_AXE|IF_WP_TWOHAND)) s+=AXE2H_SLOW;
        return max(0,min(SPEEDROWS-1,s));
}

/* actions a second at a speed row for an action of that many frames, hundredths */
int step_rate(int step,int frames)
{
        int n,cnt=0;

        step=max(0,min(SPEEDROWS-1,step));
        for (n=0; n<20; n++) cnt+=speedtab[step][n];
        return cnt*TICKS*100/(20*frames);
}

/* speed used for the current action: walking, turning, picking up, dropping, giving, using, bowing and waving at
 * move speed; blows (status2 0, 5, 6) at attack speed; spells and skills (9) at cast speed.
 * svr_tick.c sends the same value to the client so the animation matches. */
int ch_act_speed(int cn)
{
        int st=ch[cn].status,s2=ch[cn].status2;

        if (st>=160 && st<=191) {
                if (s2==0 || s2==5 || s2==6) return ch_attack_step(cn,1);
                if (s2==9) return ch_cast_step(cn);
        }
        return ch_move_step(cn);
}

/* how many frames of every 20 ticks a blow moves on (speedtab), for the Godot client's attack speed */
int attack_steps(int cn)
{
        int s=ch_attack_step(cn,1),n,cnt=0;

        for (n=0; n<20; n++) cnt+=speedtab[s][n];
        return cnt;
}

static inline int speedo(int n)
{
        return speedtab[ch_act_speed(n)][ctick];
}

/* MyV2 (Nov 27): the animation block a status is in (first frame, frames); 0 when it isn't one */
static int anim_block(int st,int *first)
{
        int f,len;

        if (st>=16 && st<=47) { f=16; len=8; }		// straight steps
        else if (st>=48 && st<=95) { f=48; len=12; }	// diagonal steps
        else if (st>=96 && st<=159) { f=96; len=4; }	// turns
        else if (st>=160 && st<=191) { f=160; len=8; }	// actions
        else return 0;
        *first=f+((st-f)/len)*len;
        return len;
}

static void plr_act_tick(int cn);

/* MyV2 (Nov 27): a tick that moves two frames (speedtab 2, moves faster than the old fastest): the first frame
 * here, the second by the case in plr_act_tick (which may finish the step). On the step's last frame the step is
 * done first and the next step then starts one frame in. Same as the Godot client's CharacterStatuses.MoveOn. */
void plr_act(int cn)
{
        int two,first,len,last=0;

        if (ch[cn].stunned || (ch[cn].flags&CF_STONED)) { plr_act_tick(cn); return; }
        two=speedtab[ch_act_speed(cn)][ctick]>1;
        if (two && (len=anim_block(ch[cn].status,&first))) {
                if (ch[cn].status<first+len-1) ch[cn].status++;
                else last=1;
        }
        plr_act_tick(cn);
        if (last && ch[cn].status>=16 && ch[cn].status<=159 && anim_block(ch[cn].status,&first) && ch[cn].status==first)
                ch[cn].status++;
}

static void plr_act_tick(int cn)
{
        if (ch[cn].stunned) { act_idle(cn); return; }
        if (ch[cn].flags&CF_STONED) { act_idle(cn); return; }

        switch(ch[cn].status) {
                // idle up
                case    0:              act_idle(cn); plr_doact(cn); return;
                // idle down
                case    1:              act_idle(cn); plr_doact(cn); return;
                // idle left
                case    2:              act_idle(cn); plr_doact(cn); return;
                // idle right
                case    3:              act_idle(cn); plr_doact(cn); return;
                // idle left-up
                case 4:                 act_idle(cn); plr_doact(cn); return;
                // idle left-down
                case 5:                 act_idle(cn); plr_doact(cn); return;
                // idle right-up
                case 6:                 act_idle(cn); plr_doact(cn); return;
                // idle right-down
                case 7:                 act_idle(cn); plr_doact(cn); return;

                // walk up
                case    16:
                case    17:
                case    18:
                case    19:
                case    20:
                case    21:
                case    22:     if (speedo(cn)) ch[cn].status++; return;
                case    23:     if (speedo(cn)) { ch[cn].status=16; plr_move_up(cn); plr_doact(cn); } return;

                // walk down
                case    24:
                case    25:
                case    26:
                case    27:
                case    28:
                case    29:
                case    30:     if (speedo(cn)) ch[cn].status++; return;
                case    31:     if (speedo(cn)) { ch[cn].status=24; plr_move_down(cn); plr_doact(cn); } return;

                // walk left
                case    32:
                case    33:
                case    34:
                case    35:
                case    36:
                case    37:
                case    38:     if (speedo(cn)) ch[cn].status++; return;
                case    39:     if (speedo(cn)) { ch[cn].status=32; plr_move_left(cn); plr_doact(cn); } return;

                // walk right
                case    40:
                case    41:
                case    42:
                case    43:
                case    44:
                case    45:
                case    46:     if (speedo(cn)) ch[cn].status++; return;
                case    47:     if (speedo(cn)) { ch[cn].status=40; plr_move_right(cn); plr_doact(cn); } return;

                // left+up:
                case    48:
                case    49:
                case    50:
                case    51:
                case    52:
                case    53:
                case    54:
                case    55:
                case    56:
                case    57:
                case    58:     if (speedo(cn)) ch[cn].status++; return;
                case    59:     if (speedo(cn)) { ch[cn].status=48; plr_move_leftup(cn); plr_doact(cn); } return;

                // left+down
                case    60:
                case    61:
                case    62:
                case    63:
                case    64:
                case    65:
                case    66:
                case    67:
                case    68:
                case    69:
                case    70:     if (speedo(cn)) ch[cn].status++; return;
                case    71:     if (speedo(cn)) { ch[cn].status=60; plr_move_leftdown(cn); plr_doact(cn); } return;

                // right+up
                case    72:
                case    73:
                case    74:
                case    75:
                case    76:
                case    77:
                case    78:
                case    79:
                case    80:
                case    81:
                case    82:     if (speedo(cn)) ch[cn].status++; return;
                case    83:     if (speedo(cn)) { ch[cn].status=72; plr_move_rightup(cn); plr_doact(cn); } return;

                // right+down
                case    84:
                case    85:
                case    86:
                case    87:
                case    88:
                case    89:
                case    90:
                case    91:
                case    92:
                case    93:
                case    94:     if (speedo(cn)) ch[cn].status++; return;
                case    95:     if (speedo(cn)) { ch[cn].status=84; plr_move_rightdown(cn); plr_doact(cn); } return;

                // turn up to left-up
                case    96:
                case    97:
                case    98:     if (speedo(cn)) ch[cn].status++; return;
                case    99:     if (speedo(cn)) { ch[cn].status=96; plr_turn_leftup(cn); plr_doact(cn); } return;

                // turn left-up to left
                case    100:
                case    101:
                case    102:    if (speedo(cn)) ch[cn].status++; return;
                case    103:    if (speedo(cn)) { ch[cn].status=96; plr_turn_left(cn); plr_doact(cn); } return;

                // turn up to right-up
                case    104:
                case    105:
                case    106:    if (speedo(cn)) ch[cn].status++; return;
                case    107:    if (speedo(cn)) { ch[cn].status=104; plr_turn_rightup(cn); plr_doact(cn); } return;

                // turn right-up to up
                case    108:
                case    109:
                case    110:    if (speedo(cn)) ch[cn].status++; return;
                case    111:    if (speedo(cn)) { ch[cn].status=108; plr_turn_right(cn); plr_doact(cn); } return;

                // turn down to left-down
                case    112:
                case    113:
                case    114:    if (speedo(cn)) ch[cn].status++; return;
                case    115:    if (speedo(cn)) { ch[cn].status=112; plr_turn_leftdown(cn); plr_doact(cn); } return;

                // turn left-down to down
                case    116:
                case    117:
                case    118:    if (speedo(cn)) ch[cn].status++; return;
                case    119:    if (speedo(cn)) { ch[cn].status=116; plr_turn_left(cn); plr_doact(cn); } return;

                // turn down to right-down
                case    120:
                case    121:
                case    122:    if (speedo(cn)) ch[cn].status++; return;
                case    123:    if (speedo(cn)) { ch[cn].status=120; plr_turn_rightdown(cn); plr_doact(cn); } return;

                // turn right-down to right
                case    124:
                case    125:
                case    126:    if (speedo(cn)) ch[cn].status++; return;
                case    127:    if (speedo(cn)) { ch[cn].status=124; plr_turn_right(cn); plr_doact(cn); } return;

                // turn left to left-up
                case    128:
                case    129:
                case    130:    if (speedo(cn)) ch[cn].status++; return;
                case    131:    if (speedo(cn)) { ch[cn].status=128; plr_turn_leftup(cn); plr_doact(cn); } return;

                // turn left-up to up
                case    132:
                case    133:
                case    134:    if (speedo(cn)) ch[cn].status++; return;
                case    135:    if (speedo(cn)) { ch[cn].status=132; plr_turn_up(cn); plr_doact(cn); } return;

                // turn left to left-down
                case    136:
                case    137:
                case    138:    if (speedo(cn)) ch[cn].status++; return;
                case    139:    if (speedo(cn)) { ch[cn].status=136; plr_turn_leftdown(cn); plr_doact(cn); } return;

                // turn left-down to down
                case    140:
                case    141:
                case    142:    if (speedo(cn)) ch[cn].status++; return;
                case    143:    if (speedo(cn)) { ch[cn].status=140; plr_turn_down(cn); plr_doact(cn); } return;

                // turn right to right-up
                case    144:
                case    145:
                case    146:    if (speedo(cn)) ch[cn].status++; return;
                case    147:    if (speedo(cn)) { ch[cn].status=144; plr_turn_rightup(cn); plr_doact(cn); } return;

                // turn right-up to right
                case    148:
                case    149:
                case    150:    if (speedo(cn)) ch[cn].status++; return;
                case    151:    if (speedo(cn)) { ch[cn].status=148; plr_turn_up(cn); plr_doact(cn); } return;

                // turn right to right-down
                case    152:
                case    153:
                case    154:    if (speedo(cn)) ch[cn].status++; return;
                case    155:    if (speedo(cn)) { ch[cn].status=152; plr_turn_rightdown(cn); plr_doact(cn); } return;

                // turn right-down to down
                case    156:
                case    157:
                case    158:    if (speedo(cn)) ch[cn].status++; return;
                case    159:    if (speedo(cn)) { ch[cn].status=156; plr_turn_down(cn); plr_doact(cn); } return;

                // misc up
                case    160:
                case    161:
                case    162:
                case    163:
                case    164:
                case    165:
                case    166:    if (speedo(cn)) ch[cn].status++; return;
                case    167:    if (speedo(cn)) { ch[cn].status=160; plr_misc(cn); plr_doact(cn); } return;

                // misc down
                case    168:
                case    169:
                case    170:
                case    171:
                case    172:
                case    173:
                case    174:    if (speedo(cn)) ch[cn].status++; return;
                case    175:    if (speedo(cn)) { ch[cn].status=168; plr_misc(cn); plr_doact(cn); } return;

                // misc left
                case    176:
                case    177:
                case    178:
                case    179:
                case    180:
                case    181:
                case    182:    if (speedo(cn)) ch[cn].status++; return;
                case    183:    if (speedo(cn)) { ch[cn].status=176; plr_misc(cn); plr_doact(cn); } return;

                // misc right
                case    184:
                case    185:
                case    186:
                case    187:
                case    188:
                case    189:
                case    190:    if (speedo(cn)) ch[cn].status++; return;
                case    191:    if (speedo(cn)) { ch[cn].status=184; plr_misc(cn); plr_doact(cn); } return;

                default:        xlog("plr_act (svr_act.c): Unknown character status %d for char %d",ch[cn].status,cn);
                                ch[cn].status=0;
                                return;

        }
        /* not reached */
}
