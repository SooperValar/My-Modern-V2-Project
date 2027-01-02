/*************************************************************************

MyV2: the trial (Dec 31) - a place that is put together anew each time.

Room designs, 15 x 15 tiles with an opening in the middle of each side, stand in a closed-off workshop on the map and can be drawn in the
editor. A trial is a 5 x 5 grid of such rooms in one of the "slots": trial_build() draws a random route of 9-12 rooms from the start to the
boss and 3-4 wrong turns, picks a design for each, turns or mirrors it, closes the openings that lead nowhere and copies it all into the slot.
Designs and slots: .dat/trial.dat ("slot <x> <y>", "design <x> <y> <kind> <name>"; tools/world/trial/build_rooms.py).
The designs are a plain cave; each theme dresses it up in its own look ("look <theme> <part> <numbers>", tools/world/trial/make_looks.py).

**************************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

#include "server.h"

#define TR_FILE		".dat/trial.dat"
#define TR_N		5		// rooms a side
#define TR_S		15		// tiles a side of a room
#define TR_W		(TR_N*TR_S)
#define TR_MID		7		// the openings: TR_MID-1 .. TR_MID+1 of each side
#define TR_SLOTS	4
#define TR_DESIGNS	64
#define TR_CELLS	(TR_N*TR_N)
#define TR_VOID		1008		// the black floor of empty space

enum { TK_NONE=0, TK_START, TK_HALL, TK_ROOM, TK_END, TK_VAULT, TK_BOSS, TK_KINDS };
static const char *kind_name[TK_KINDS]={"","start","hall","room","end","vault","boss"};

static struct { int x,y; } slot[TR_SLOTS];
static struct { int x,y,kind; char name[32]; } design[TR_DESIGNS];
static int slots=0,designs=0;
static int harder=0;			// the challenges (TC_*) of the trial that is being built and filled
#define TR_BOWLS	25		// percent of the fires that burn in the darkness

enum { TR_COMMON=0, TR_SECOND, TR_GUARD, TR_BOSSROLE, TR_ROLES };
#define TR_THEMES	16
#define TR_CHEST	25		// percent: a chest in a wrong turn (the vault always has one)
#define TR_MOBGROUP	41		// the monsters' group (data[CHD_GROUP]), see also SLOW_UNDEAD_GROUP
static const char *role_name[TR_ROLES]={"common","second","guard","boss"};
static struct { char name[16]; int t[TR_ROLES]; } theme[TR_THEMES];
static int themes=0;

/* what a theme looks like; only the plain cave of a design is changed, anything else that is drawn there stays as it is */
enum { LK_FLOOR=0, LK_AISLE, LK_WALL, LK_WEB, LK_WEAVE, LK_PILLAR, LK_RUBBLE, LK_LIGHT, LK_FLAT, LK_NORTH, LK_EAST, LK_CORNER, LK_STAND, LK_RUG, LK_BONES, LK_DOOR, LK_PARTS };
static const char *look_name[LK_PARTS]={"floor","aisle","wall","web","weave","pillar","rubble","light","flat","north","east","corner","stand","rug","bones","door"};
#define LK_MAX		12
static struct { int n[LK_PARTS],v[LK_PARTS][LK_MAX]; } look[TR_THEMES];
#define TR_FLOOR	402		// the plain cave: its floor, its rock
#define TR_ROCK		124
#define TR_BONES	2021		// the template "Pile of Bones"
#define TR_WEBBED	30		// percent of the walls that have webs, where the theme has any
#define TR_HANGS	24		// percent of the spots along a wall where something hangs, or stands
#define TR_LIES		4		// percent of the floor with something lying on it

enum { TT_NONE=0, TT_GREEN, TT_BLUE, TT_PURPLE, TT_ALTAR, TT_PORTAL, TT_CHEST, TT_RUNE, TT_KINDS };	// data[0] of the things in the boss hall (driver 79)
static const char *thing_name[TT_KINDS]={"","green","blue","purple","altar","portal","chest","rune"};
static int thing[TT_KINDS];

static const int DX4[4]={1,0,-1,0},DY4[4]={0,1,0,-1};

/* a random number of its own, so that a seed always gives the same trial */
static unsigned int tr_seed;
static int tr_rand(int n)
{
	tr_seed=tr_seed*1103515245u+12345u;
	return (int)((tr_seed>>16)%(unsigned int)n);
}

int trial_load(void)
{
	char buf[200],kind[16],name[32];
	FILE *fp;
	int x,y,k;

	slots=designs=themes=0; memset(theme,0,sizeof(theme)); memset(thing,0,sizeof(thing)); memset(look,0,sizeof(look));
	if (!(fp=fopen(TR_FILE,"r"))) return 0;
	while (fgets(buf,sizeof(buf),fp)) {
		name[0]=0;
		if (sscanf(buf,"slot %d %d",&x,&y)==2) {
			if (slots>=TR_SLOTS || x<2 || y<2 || x+TR_W>MAPX-2 || y+TR_W>MAPY-2) { xlog("trial.dat: bad slot %d,%d",x,y); continue; }
			slot[slots].x=x; slot[slots++].y=y;
		} else if (sscanf(buf,"design %d %d %15s %31[^\r\n]",&x,&y,kind,name)>=3) {
			for (k=1; k<TK_KINDS && strcmp(kind,kind_name[k]); k++) ;
			if (k==TK_KINDS || designs>=TR_DESIGNS || x<2 || y<2 || x+TR_S>MAPX-2 || y+TR_S>MAPY-2) { xlog("trial.dat: bad design %d,%d %s",x,y,kind); continue; }
			design[designs].x=x; design[designs].y=y; design[designs].kind=k;
			strcpy(design[designs++].name,name);
		} else if (sscanf(buf,"thing %15s %d",kind,&x)==2) {
			for (k=1; k<TT_KINDS && strcmp(kind,thing_name[k]); k++) ;
			if (k<TT_KINDS && x>0 && x<MAXTITEM && it_temp[x].used) thing[k]=x; else xlog("trial.dat: bad thing %s %d",kind,x);
		} else if (sscanf(buf,"monster %15s %15s %d",name,kind,&x)==3) {
			for (k=0; k<TR_ROLES && strcmp(kind,role_name[k]); k++) ;
			for (y=0; y<themes && strcmp(theme[y].name,name); y++) ;
			if (k==TR_ROLES || y==TR_THEMES || x<1 || x>=MAXTCHARS || !ch_temp[x].used) { xlog("trial.dat: bad monster %s %s %d",name,kind,x); continue; }
			if (y==themes) strcpy(theme[themes++].name,name);
			theme[y].t[k]=x;
		} else if (sscanf(buf,"look %15s %15s %n",name,kind,&x)==2) {
			char *c=buf+x;
			for (k=0; k<LK_PARTS && strcmp(kind,look_name[k]); k++) ;
			for (y=0; y<themes && strcmp(theme[y].name,name); y++) ;
			if (k==LK_PARTS || y==TR_THEMES) { xlog("trial.dat: bad look %s %s",name,kind); continue; }
			if (y==themes) strcpy(theme[themes++].name,name);
			while (look[y].n[k]<LK_MAX && sscanf(c,"%d%n",&look[y].v[k][look[y].n[k]],&x)==1) { look[y].n[k]++; c+=x; }
			if (k==LK_RUG && look[y].n[k]<9) { xlog("trial.dat: the rug of %s needs 8 pieces for its edge and one or more for its middle",name); look[y].n[k]=0; }
		}
	}
	fclose(fp);
	return designs;
}

/* ---- the plan: which cells, which rooms */
struct plan {
	int n,ends;			// rooms on the route, wrong turns
	int kind[TR_CELLS];
	int link[TR_CELLS];		// bit d: an opening to the neighbour in direction d
	int design[TR_CELLS],turn[TR_CELLS];
	int cell[TR_CELLS];		// the route in order, then the wrong turns, then the boss room's second half
	int all;			// how many that are
	int hall;			// monsters in the boss hall, the boss too
};

static int neighbour(int c,int d)
{
	int x=c%TR_N+DX4[d],y=c/TR_N+DY4[d];
	if (x<0 || y<0 || x>=TR_N || y>=TR_N) return -1;
	return x+y*TR_N;
}

static void plan_link(struct plan *p,int a,int d)
{
	int b=neighbour(a,d);
	if (b<0) return;
	p->link[a]|=1<<d;
	p->link[b]|=1<<((d+2)%4);
}

static int plan_try(struct plan *p)
{
	int want=9+tr_rand(4),ends=3+tr_rand(2),c,d,n,k,t,opt[4],half;

	memset(p,0,sizeof(*p));
	c=tr_rand(TR_N)*TR_N;					// the start is on one side of the grid ...
	p->kind[c]=TK_START; p->cell[p->n++]=c;
	while (p->n<want) {
		for (d=k=0; d<4; d++) if ((n=neighbour(c,d))>=0 && !p->kind[n]) opt[k++]=d;
		if (!k) return 0;
		d=opt[tr_rand(k)]; plan_link(p,c,d); c=neighbour(c,d);
		p->kind[c]=p->n==want-1 ? TK_BOSS : (tr_rand(100)<42 ? TK_HALL : TK_ROOM);
		p->cell[p->n++]=c;
	}
	if (c%TR_N<2) return 0;					// ... and the boss isn't right beside it
	for (d=k=0; d<4; d++) if ((n=neighbour(c,d))>=0 && !p->kind[n]) opt[k++]=d;
	if (!k) return 0;					// the boss room is two cells big
	d=opt[tr_rand(k)]; plan_link(p,c,d); half=neighbour(c,d); p->kind[half]=TK_BOSS;
	for (t=0; t<100 && p->ends<ends; t++) {
		c=p->cell[1+tr_rand(p->n-2)]; d=tr_rand(4);
		if ((n=neighbour(c,d))<0 || p->kind[n]) continue;
		plan_link(p,c,d); p->kind[n]=p->ends ? TK_END : TK_VAULT;
		p->cell[p->n+p->ends++]=n;
	}
	p->cell[p->all=p->n+p->ends]=half; p->all++;
	return p->ends>=3;
}

static int plan_rooms(struct plan *p)
{
	int i,k,c,n,best,used[TR_DESIGNS],opt[TR_DESIGNS];

	memset(used,0,sizeof(used));
	for (i=0; i<p->all; i++) {			// of the designs of that kind one of the least used so far
		c=p->cell[i];
		for (n=0,best=999; n<designs; n++) if (design[n].kind==p->kind[c] && used[n]<best) best=used[n];
		for (n=k=0; n<designs; n++) if (design[n].kind==p->kind[c] && used[n]==best) opt[k++]=n;
		if (!k) return 0;
		p->design[c]=opt[tr_rand(k)]; used[p->design[c]]++;
		p->turn[c]=tr_rand(8);
	}
	return 1;
}

/* ---- the tiles */
#define BLOCKED(m)	((map[m].flags&(MF_MOVEBLOCK|MF_SIGHTBLOCK))==(MF_MOVEBLOCK|MF_SIGHTBLOCK))

static int walkable(int m)
{
	return !(map[m].flags&MF_MOVEBLOCK) && !(map[m].it && (it[map[m].it].flags&IF_MOVEBLOCK));
}

static int from[TR_W*TR_W];		// the workshop tile each tile is copied from; 0: empty space
static char solid[TR_W*TR_W];		// rock
static int first_tile;			// where the players arrive
static struct plan tp;			// the plan of the trial built last

/* where tile x,y of a room turned by t (bit 0: mirrored, bits 1-2: quarter turns) stands in its design */
static int turned(int x,int y,int t)
{
	int h;
	if (t&1) x=TR_S-1-x;
	for (t>>=1; t; t--) { h=x; x=y; y=TR_S-1-h; }
	return x+y*MAPX;
}

static void lay_room(struct plan *p,int c)
{
	int x,y,d,i,j,a,o=(c%TR_N)*TR_S+(c/TR_N)*TR_S*TR_W,base=design[p->design[c]].x+design[p->design[c]].y*MAPX,rock=base;

	if (p->kind[c]==TK_BOSS) {				// turned so that its wide side is where the other half is
		for (d=0; d<4; d++) if ((p->link[c]&(1<<d)) && p->kind[neighbour(c,d)]==TK_BOSS) break;
		for (j=0; j<8; j++,p->turn[c]=(p->turn[c]+1)%8)
			if (d<4 && !BLOCKED(base+turned(DX4[d] ? (DX4[d]>0 ? TR_S-1 : 0) : TR_MID-4,DY4[d] ? (DY4[d]>0 ? TR_S-1 : 0) : TR_MID-4,p->turn[c]))) break;
	}

	for (y=0; y<TR_S; y++) for (x=0; x<TR_S; x++) {
		i=o+x+y*TR_W;
		from[i]=base+turned(x,y,p->turn[c]);
		solid[i]=BLOCKED(from[i]);
	}
	for (d=0; d<4; d++) {					// close the openings that lead nowhere, as far in as the way stays narrow
		if (p->link[c]&(1<<d)) continue;
		for (j=0; j<TR_MID-1; j++) {
#define AT(k)	(o+(DX4[d] ? (DX4[d]>0 ? TR_S-1-j : j)+(k)*TR_W : (k)+(DY4[d]>0 ? TR_S-1-j : j)*TR_W))
			if (!solid[AT(TR_MID-2)] || !solid[AT(TR_MID+2)]) break;
			for (a=TR_MID-1; a<=TR_MID+1; a++) { from[AT(a)]=rock; solid[AT(a)]=1; }
#undef AT
		}
	}
}

static void slot_clear(int s)
{
	int x,y,m,in;
	for (y=slot[s].y; y<slot[s].y+TR_W; y++) for (x=slot[s].x; x<slot[s].x+TR_W; x++) {
		m=x+y*MAPX;
		if ((in=map[m].it)) { map[m].it=0; it[in].used=USE_EMPTY; }
		map[m].sprite=TR_VOID; map[m].fsprite=0; map[m].light=0; map[m].dlight=0;
		map[m].flags=MF_MOVEBLOCK|MF_SIGHTBLOCK|MF_INDOORS;
	}
}

/* walks the finished trial from tile a: how many tiles can be reached, and the steps to tile b */
static int walk(int a,int b,int *steps)
{
	static int q[TR_W*TR_W],dist[TR_W*TR_W];
	int r=0,w=0,i,n,d;
	memset(dist,-1,sizeof(dist)); q[w++]=a; dist[a]=0;
	while (r<w) {
		i=q[r++];
		for (d=0; d<4; d++) {
			if ((d==0 && i%TR_W==TR_W-1) || (d==2 && i%TR_W==0)) continue;
			n=i+DX4[d]+DY4[d]*TR_W;
			if (n<0 || n>=TR_W*TR_W || dist[n]>=0 || !from[n] || solid[n] || !walkable(from[n])) continue;
			dist[n]=dist[i]+1; q[w++]=n;
		}
	}
	*steps=dist[b];
	return w;
}

static int middle(int c)	// the walkable tile nearest to the middle of room c
{
	int o=(c%TR_N)*TR_S+(c/TR_N)*TR_S*TR_W,x,y,best=-1,bd=9999,d,i;
	for (y=0; y<TR_S; y++) for (x=0; x<TR_S; x++) {
		i=o+x+y*TR_W; d=abs(x-TR_MID)+abs(y-TR_MID);
		if (d<bd && from[i] && !solid[i] && walkable(from[i])) { bd=d; best=i; }
	}
	return best;
}

/* ---- the looks */
#define HAS(p)	(look[th].n[p]>0)
#define PICK(p)	(look[th].v[p][tr_rand(look[th].n[p])])
#define INSIDE(x,y) ((x)>=0 && (y)>=0 && (x)<TR_W && (y)<TR_W)

static int solid_at(int x,int y) { return !INSIDE(x,y) || !from[x+y*TR_W] || solid[x+y*TR_W]; }

/* before the trial is copied: a small block of rock that stands alone becomes one pillar */
static void look_pillars(int th)
{
	static char seen[TR_W*TR_W];
	int i,k,n,o,x,y,dx,dy,j,q[8],plain=0;

	if (!HAS(LK_PILLAR)) return;
	for (i=0; i<TR_W*TR_W && !plain; i++) if (from[i] && !solid[i] && map[from[i]].sprite==TR_FLOOR && !map[from[i]].fsprite && !map[from[i]].it && !(map[from[i]].flags&MF_MOVEBLOCK)) plain=from[i];
	if (!plain) return;
	memset(seen,0,sizeof(seen));
	for (i=0; i<TR_W*TR_W; i++) {
		if (!solid[i] || seen[i] || !from[i] || map[from[i]].fsprite!=TR_ROCK) continue;
		q[0]=i; seen[i]=1;
		for (n=1,k=0; k<n && n<=4; k++) for (dy=-1; dy<=1; dy++) for (dx=-1; dx<=1; dx++) {
			x=q[k]%TR_W+dx; y=q[k]/TR_W+dy; j=x+y*TR_W;
			if (!INSIDE(x,y)) n=9;
			else if (solid[j]) {
				for (o=0; o<n && q[o]!=j; o++) ;
				if (o==n) { if (n<5 && !seen[j]) { q[n++]=j; seen[j]=1; } else n=9; }	// seen before: part of a big one
			}
			if (n>5) dx=dy=2;
		}
		if (n>4) continue;
		for (k=1; k<n; k++) { from[q[k]]=plain; solid[q[k]]=0; }
		solid[q[0]]=2;					// 2: a pillar
	}
}

/* the floor and walls of tile i, which has just been copied to m */
static void look_tile(int th,int i,int m)
{
	int x=i%TR_W,y=i/TR_W,c=x/TR_S+y/TR_S*TR_N,rx=x%TR_S-TR_MID,ry=y%TR_S-TR_MID,d;

	if (map[m].sprite==TR_FLOOR && HAS(LK_FLOOR)) {
		map[m].sprite=PICK(LK_FLOOR);
		if (HAS(LK_AISLE)) {				// the way from opening to opening
			d=abs(rx)<=1 && abs(ry)<=1 ? -1 : abs(ry)<=1 ? (rx>0 ? 0 : 2) : abs(rx)<=1 ? (ry>0 ? 1 : 3) : 4;
			if (d<0 || (d<4 && (tp.link[c]&(1<<d)))) map[m].sprite=PICK(LK_AISLE);
		}
	}
	if (map[m].fsprite==TR_ROCK) {
		if (solid[i]==2) map[m].fsprite=PICK(LK_PILLAR);
		else if (HAS(LK_WEAVE)) map[m].fsprite=look[th].v[LK_WEAVE][(x+y)%look[th].n[LK_WEAVE]];	// stones that take turns along a wall
		else if (HAS(LK_WEB) && tr_rand(100)<TR_WEBBED) map[m].fsprite=PICK(LK_WEB);
		else if (HAS(LK_WALL)) map[m].fsprite=PICK(LK_WALL);
	} else if (map[m].fsprite && !solid[i] && (map[m].flags&MF_MOVEBLOCK) && HAS(LK_RUBBLE)) map[m].fsprite=PICK(LK_RUBBLE);
}

/* an empty floor tile, x,y in the trial */
static int bare(int s,int x,int y)
{
	int m=slot[s].x+x+(slot[s].y+y)*MAPX;
	return !solid_at(x,y) && !map[m].it && !map[m].fsprite && !(map[m].flags&(MF_MOVEBLOCK|MF_SIGHTBLOCK));
}

static int hung(int s,int x,int y)		// something is on that floor tile already
{
	return !solid_at(x,y) && map[slot[s].x+x+(slot[s].y+y)*MAPX].fsprite;
}

/* when everything stands: the rugs, and what hangs on the walls, stands by them and lies about */
static void look_things(int s,int th)
{
	int i,c,x,y,dx,dy,r,m,ok,hx,hy,a=tp.cell[tp.n-1],b=tp.cell[tp.all-1];

	hx=((a%TR_N+b%TR_N)*TR_S+2*TR_MID)/2; hy=((a/TR_N+b/TR_N)*TR_S+2*TR_MID)/2;	// the middle of the boss hall stays free
#define TILE(a,b)	map[slot[s].x+(a)+(slot[s].y+(b))*MAPX]
	if (HAS(LK_RUG)) for (i=0; i<=tp.all; i++) {
		if (i<tp.all && tp.kind[tp.cell[i]]==TK_BOSS) continue;
		if (i<tp.all) { c=tp.cell[i]; x=c%TR_N*TR_S+TR_MID; y=c/TR_N*TR_S+TR_MID; if (tp.kind[c]==TK_HALL) continue; }
		else { x=hx; y=hy; }
		for (r=3; r>=2; r--) {				// 7 x 7, or 5 x 5
			for (ok=1,dy=-r; dy<=r; dy++) for (dx=-r; dx<=r; dx++) if (!bare(s,x+dx,y+dy)) ok=0;
			if (ok) break;
		}
		if (r<2) continue;
		for (dy=-r; dy<=r; dy++) for (dx=-r; dx<=r; dx++) {	// the pieces: nw n ne w e sw s se, then the middle (n: small x, w: small y)
			int *v=look[th].v[LK_RUG],e=dx==-r ? (dy==-r ? 0 : dy==r ? 2 : 1) : dx==r ? (dy==-r ? 5 : dy==r ? 7 : 6) : dy==-r ? 3 : dy==r ? 4 : 8;
			TILE(x+dx,y+dy).sprite=v[e<8 ? e : 8+tr_rand(look[th].n[LK_RUG]-8)];
		}
	}
	for (y=1; y<TR_W-1; y++) for (x=1; x<TR_W-1; x++) {
		int n,e;
		if (!bare(s,x,y)) continue;
		m=slot[s].x+x+(slot[s].y+y)*MAPX;
		n=solid_at(x-1,y) && solid[x-1+y*TR_W]==1; e=solid_at(x,y+1) && solid[x+(y+1)*TR_W]==1;	// the two walls whose inner side can be seen
		if (n && e) { if (HAS(LK_CORNER) && tr_rand(100)<60) map[m].fsprite=PICK(LK_CORNER); continue; }
		if (n && HAS(LK_STAND) && tr_rand(100)<TR_HANGS) {	// it blocks: only by a straight wall, with room to walk round it
			for (ok=1,dy=-1; dy<=1; dy++) { if (solid[x-1+(y+dy)*TR_W]!=1) ok=0; if (!bare(s,x+1,y+dy)) ok=0; }
			if (ok) { map[m].fsprite=PICK(LK_STAND); map[m].flags|=MF_MOVEBLOCK; continue; }
		}
		if (n && HAS(LK_NORTH) && !hung(s,x,y-1) && !hung(s,x,y-2) && !hung(s,x-1,y-1) && tr_rand(100)<TR_HANGS) { map[m].fsprite=PICK(LK_NORTH); continue; }
		if (e && HAS(LK_EAST) && !hung(s,x-1,y) && !hung(s,x-2,y) && !hung(s,x-1,y-1) && tr_rand(100)<TR_HANGS) { map[m].fsprite=PICK(LK_EAST); continue; }
		if (tr_rand(100)>=TR_LIES || abs(x-hx)+abs(y-hy)<=5) continue;
		if (HAS(LK_FLAT)) map[m].fsprite=PICK(LK_FLAT);
	}
#undef TILE
}

/* builds trial number seed in slot s in the look of theme th; out (if given) gets a report. 1: built, 0: couldn't */
int trial_build(int s,int seed,int th,void (*out)(char *format,...))
{
	int i,c,x,y,m,in,t,a,b,near,fl=0,got,steps,dx,dy;

	if (!designs) trial_load();
	if (s<0 || s>=slots || !designs) return 0;
	for (y=slot[s].y; y<slot[s].y+TR_W; y++) for (x=slot[s].x; x<slot[s].x+TR_W; x++) if (map[x+y*MAPX].ch || map[x+y*MAPX].to_ch) return 0;	// not empty yet
	tr_seed=(unsigned int)seed*2654435761u+1;
	for (t=0; t<2000; t++) if (plan_try(&tp)) break;
	if (t==2000 || !plan_rooms(&tp)) return 0;

	memset(from,0,sizeof(from)); memset(solid,1,sizeof(solid));
	for (i=0; i<tp.all; i++) lay_room(&tp,tp.cell[i]);
	if (th<0 || th>=themes) th=TR_THEMES-1;			// (has no look)
	look_pillars(th);
	for (i=0; i<TR_W*TR_W; i++) {				// rock nobody can see from a floor is empty space
		if (!solid[i]) { fl+=walkable(from[i]); continue; }
		for (near=0,dy=-1; dy<=1; dy++) for (dx=-1; dx<=1; dx++) {
			x=i%TR_W+dx; y=i/TR_W+dy;
			if (x>=0 && y>=0 && x<TR_W && y<TR_W && !solid[x+y*TR_W]) near=1;
		}
		if (!near) from[i]=0;
	}
	first_tile=a=middle(tp.cell[0]); b=middle(tp.cell[tp.n-1]);
	if (a<0 || b<0) return 0;
	got=walk(a,b,&steps);
	if (steps<0) { xlog("trial %d: no way to the boss",seed); return 0; }

	slot_clear(s);
	for (i=0; i<TR_W*TR_W; i++) if (from[i]) {
		m=slot[s].x+i%TR_W+(slot[s].y+i/TR_W)*MAPX;
		map[m].sprite=map[from[i]].sprite; map[m].fsprite=map[from[i]].fsprite;
		map[m].flags=(map[from[i]].flags&0x7fff)|MF_INDOORS|MF_NOLAG;		// no lag scrolls: trial_login brings players back
		look_tile(th,i,m);
	}
	for (i=1; i<MAXCHARS; i++) see[i].x=see[i].y=0;		// forget what could be seen here before
	reset_go(slot[s].x+TR_W/2,slot[s].y+TR_W/2);
	for (i=0; i<TR_W*TR_W; i++) if (from[i] && !solid[i] && (in=map[from[i]].it)) {
		if ((harder&4) && it_temp[it[in].temp].light[0]>0 && RANDOM(100)>=TR_BOWLS) continue;	// darkness: most of the fires are out
		if (it[in].temp==TR_BONES && HAS(LK_FLOOR) && !HAS(LK_BONES)) continue;	// bones only where they belong
		if (!(c=god_create_item(it_temp[it[in].temp].light[0]>0 && HAS(LK_LIGHT) ? PICK(LK_LIGHT) : it[in].temp))) continue;
		it[c].active=it[in].active;
		if (!god_drop_item(c,slot[s].x+i%TR_W,slot[s].y+i/TR_W)) it[c].used=USE_EMPTY;
	}
	look_things(s,th);
	if (out) {
		out("trial %d in slot %d: %d rooms to the boss, %d wrong turns, %d floor tiles, %d of them reachable, %d steps to the boss, start %d,%d, boss %d,%d, vault %d,%d\n",seed,s,tp.n,tp.ends,fl,got,steps,
			slot[s].x+a%TR_W,slot[s].y+a/TR_W,slot[s].x+b%TR_W,slot[s].y+b/TR_W,slot[s].x+middle(tp.cell[tp.n])%TR_W,slot[s].y+middle(tp.cell[tp.n])/TR_W);
		for (i=0; i<tp.n+tp.ends; i++) out("%s%s%s",i==tp.n ? " | wrong turns: " : (i ? " - " : "  "),design[tp.design[tp.cell[i]]].name,i==tp.n+tp.ends-1 ? "\n" : "");
	}
	return 1;
}

/* ======================================================================
 * The monsters
 *
 * Each trial has one theme. A monster's template only gives its looks and manners; how strong it is comes from what is normal for monsters of
 * the leader's soulstone's level (norm[]: the middle of the game's own monsters of each rank, smoothed), times its role; levels 12-20 then tuned
 * with simulated players of four classes in gear of their rank, Jan 2: a plain trial is passed by nearly everybody of that rank, in 10-20 minutes). More players: more
 * hitpoints, nothing else.
 * ====================================================================== */
#define TR_HP_PLAYER	60		// percent more hitpoints for each player after the first

static const struct { short hp,av,wv,skill; } norm[24]={
	{ 30, 1, 3, 8},{ 45, 4, 4, 10},{ 60, 6, 8, 15},{ 80,12,12, 21},{ 95,16,16, 27},{120,18,17, 36},{150,22,18, 48},{185,24,20, 57},
	{220,26,24, 65},{260,29,28, 74},{310,32,32, 85},{370,36,36,100},{440,37,37,110},{450,38,39,114},{500,39,42,119},{570,41,45,125},
	{660,43,49,132},{780,46,57,141},{900,48,63,149},{980,50,66,155},{1050,53,70,161},{1090,55,73,168},{1130,57,77,177},{1170,60,80,190}};

static const struct { short hp,av,wv,skill; } role[TR_ROLES]={{100,100,100,100},{90,95,104,102},{140,104,104,104},{320,106,106,107}};

/* the skill's value without what the attributes add, so that it ends up at total percent of the level's fighting skill */
static int trial_skill(int level,int a,int total)
{
	return max(1,min(250,norm[level].skill*total/100-a*3/5));
}

#define TR_STRONG_HP	130		// percent, with stronger monsters
#define TR_STRONG_WV	112
#define TR_STRONG_AV	108
#define TR_STRONG_SKILL	105

static int spawn(int th,int ro,int level,int players,int x,int y)
{
	extern void really_update_char(int cn);
	int cn,n,a,caster=!strcmp(theme[th].name,"order") && (ro==TR_SECOND || ro==TR_BOSSROLE),hp;

	if (!theme[th].t[ro] || !(cn=pop_create_char(theme[th].t[ro],0))) return 0;
	a=10+level*37/10;
	for (n=0; n<5; n++) { ch[cn].attrib[n][0]=a; ch[cn].attrib[n][1]=0; }
	for (n=0; n<50; n++) ch[cn].skill[n][0]=ch[cn].skill[n][1]=0;
	hp=norm[level].hp*role[ro].hp/100;
	if (caster) hp=hp*65/100;
	ch[cn].hp[0]=min(9000,hp*(100+TR_HP_PLAYER*(players-1))/100); ch[cn].hp[1]=0;
	ch[cn].end[0]=300; ch[cn].mana[0]=caster ? 300+level*70 : 20; ch[cn].end[1]=ch[cn].mana[1]=0;
	ch[cn].armor_bonus=min(250,norm[level].av*role[ro].av/100*(caster ? 75 : 100)/100);
	ch[cn].weapon_bonus=min(250,norm[level].wv*role[ro].wv/100*(caster ? 70 : 100)/100);
	ch[cn].gethit_dam=ch[cn].gethit_bonus=0;
	ch[cn].skill[SK_HAND][0]=trial_skill(level,a,role[ro].skill*(caster ? 88 : 100)/100);
	ch[cn].skill[SK_RESIST][0]=trial_skill(level,a,ro>=TR_GUARD ? 90 : 80);
	ch[cn].skill[SK_PERCEPT][0]=max(1,level*3);
	ch[cn].skill[SK_REGEN][0]=ch[cn].skill[SK_REST][0]=10;
	if (caster) {
		ch[cn].skill[SK_BLAST][0]=ch[cn].skill[SK_CURSE][0]=ch[cn].skill[SK_MSHIELD][0]=ch[cn].skill[SK_BLESS][0]=trial_skill(level,a,70);
		ch[cn].skill[SK_MEDIT][0]=level*4;
	} else if (!strcmp(theme[th].name,"dead") && ro!=TR_COMMON) ch[cn].skill[SK_CURSE][0]=trial_skill(level,a,60);
	if (ro==TR_BOSSROLE && !caster) ch[cn].skill[SK_SURROUND][0]=trial_skill(level,a,80);
	if (!strcmp(theme[th].name,"guardians")) {		// stone: more armor, less health
		ch[cn].armor_bonus=min(250,ch[cn].armor_bonus+2+level/5); ch[cn].hp[0]=ch[cn].hp[0]*88/100;
	}
	if (harder&1) {
		ch[cn].hp[0]=min(9999,ch[cn].hp[0]*TR_STRONG_HP/100);
		ch[cn].armor_bonus=min(250,ch[cn].armor_bonus*TR_STRONG_AV/100); ch[cn].weapon_bonus=min(250,ch[cn].weapon_bonus*TR_STRONG_WV/100);
		for (n=0; n<50; n++) if (ch[cn].skill[n][0] && n!=SK_PERCEPT && n!=SK_REGEN && n!=SK_REST && n!=SK_MEDIT) ch[cn].skill[n][0]=min(250,(ch[cn].skill[n][0]+a*3/5)*TR_STRONG_SKILL/100-a*3/5);
	}
	ch[cn].points=0; ch[cn].points_tot=rank_points(level);
	really_update_char(cn);
	ch[cn].a_hp=ch[cn].hp[5]*1000; ch[cn].a_end=ch[cn].end[5]*1000; ch[cn].a_mana=ch[cn].mana[5]*1000;
	if (!god_drop_char(cn,x,y)) { god_destroy_items(cn); ch[cn].used=USE_EMPTY; return 0; }
	ch[cn].data[29]=x+y*MAPX; ch[cn].data[30]=ch[cn].dir=1+tr_rand(4);	// where it stands and goes back to
	do_update_char(cn);
	return cn;
}

static int free_spot(int s,int c,int *x,int *y,int (*put)[2],int puts,int apart,int alone)	// a random free tile of room c, away from the others
{
	int t,i,k,m,o=(c%TR_N)*TR_S+(c/TR_N)*TR_S*TR_W,rx,ry,sees;
	for (t=0; t<300; t++) {
		rx=2+tr_rand(TR_S-4); ry=2+tr_rand(TR_S-4); i=o+rx+ry*TR_W;
		if (!from[i] || solid[i]) continue;
		*x=slot[s].x+i%TR_W; *y=slot[s].y+i/TR_W; m=*x+*y*MAPX;
		if (!walkable(m) || map[m].it || map[m].ch || map[m].to_ch) continue;
		for (k=0; k<puts; k++) if (max(abs(put[k][0]-*x),abs(put[k][1]-*y))<(t<150 ? apart : 2)) break;
		if (k<puts) continue;
		if (alone) {				// a player should have one or two on him at a time: not in sight of two others
			for (k=sees=0; k<puts; k++) if (max(abs(put[k][0]-*x),abs(put[k][1]-*y))<=14 && can_see(0,*x,*y,put[k][0],put[k][1],15)) sees++;
			if (sees>((harder&2) ? 2 : 1)) continue;	// ... or three, with the challenge "more monsters"
		}
		return 1;
	}
	return 0;
}

/* fills the trial built last (slot s) with monsters; returns the boss, and how many they are in *cnt */
static int populate_trial(int s,int th,int level,int players,int *cnt)
{
	int put[80][2],puts=0,i,j,k,n,c,x,y,kind,ro,boss=0,a,b;

	level=max(1,min(23,level));
	a=tp.cell[tp.n-1]; b=tp.cell[tp.all-1];			// the boss: where the two halves of his room meet
	x=slot[s].x+((a%TR_N+b%TR_N)*TR_S+2*TR_MID)/2; y=slot[s].y+((a/TR_N+b/TR_N)*TR_S+2*TR_MID)/2;
	boss=spawn(th,TR_BOSSROLE,level,players,x,y);
	tp.hall=0;
	if (boss) { put[puts][0]=x; put[puts++][1]=y; tp.hall++; }
	for (j=0; j<2; j++) for (i=1; i<tp.all; i++) {		// the vault and the boss room first
		c=tp.cell[i]; kind=tp.kind[c];
		if ((kind==TK_VAULT || kind==TK_BOSS)!=(j==0)) continue;
		n=kind==TK_HALL ? 1+tr_rand(2) : kind==TK_ROOM ? 2+tr_rand(2) : kind==TK_END ? 1+tr_rand(2) : kind==TK_VAULT ? 3 : 1;
		if ((harder&2) && kind!=TK_BOSS) n++;
		for (k=0; k<n && puts<80; k++) {
			ro=kind==TK_VAULT || kind==TK_BOSS ? TR_GUARD : (k==0 || tr_rand(100)<55) ? TR_COMMON : TR_SECOND;
			if (!free_spot(s,c,&x,&y,put,puts,(harder&2) ? 3 : 4,kind!=TK_VAULT && kind!=TK_BOSS)) continue;
			if (spawn(th,ro,level,players,x,y)) { put[puts][0]=x; put[puts++][1]=y; tp.hall+=kind==TK_BOSS; }
		}
	}
	for (i=1,n=0; i<tp.all; i++) {					// the chests: always in the vault, sometimes at the end of another wrong turn
		c=tp.cell[i]; kind=tp.kind[c];
		if (kind!=TK_VAULT && (kind!=TK_END || tr_rand(100)>=TR_CHEST)) continue;
		if (!thing[TT_CHEST] || !free_spot(s,c,&x,&y,put,puts,2,0) || !(k=god_create_item(thing[TT_CHEST]))) continue;
		it[k].data[1]=kind==TK_VAULT; it[k].data[2]=n++;
		if (!god_drop_item(k,x,y)) it[k].used=USE_EMPTY;
	}
	*cnt=puts;
	return boss;
}

/* ======================================================================
 * Runs: the shrine, the soulstones, groups, deaths
 *
 * A player offers a soulstone at the shrine (use_trial_shrine) and becomes the leader; the members of his group (both sides accepted, #group)
 * have TR_GATHER seconds to offer theirs. Then the trial is built and all of them go in together; nobody can join later. The stone is used up;
 * whoever dies (an arena death: everything kept) or leaves is out, the others go on. Who loses the connection has TR_AWAY seconds to come back.
 *
 * Every stone offered is written down in .dat/trialstones.dat until it is really used up (death, leaving, the end): after a crash or a
 * restart its owner gets it back.
 * ====================================================================== */
#define TR_TEAM		5		// players in a trial
#define TR_GATHER	60		// seconds to offer a stone after the leader
#define TR_AWAY		180		// seconds to come back after losing the connection
#define TR_MAXTIME	(90*60)		// seconds a trial lasts at most
#define TR_LEAVE	600		// seconds for the rewards after the end
#define TR_DOOR		75		// percent of the monsters outside that have to die before the boss hall opens
#define TR_DOORSPRITE	36040		// the stone that seals it (4 variants)
#define TR_LABS		11		// parts of the labyrinth to be solved first
#define TR_NEAR		15		// how near the shrine everybody has to be when it starts
#define TR_STONES	".dat/trialstones.dat"
#define TR_STONEMAX	64
#define TR_PURPLE	50		// the pole's chances in 1000, and what each star adds (the rest is green)
#define TR_BLUE		200
#define TR_PURPLESTAR	15
#define TR_BLUESTAR	40
#define TR_EXP		20		// the pole's experience in 1000 of what the level's rank needs, and what each star adds
#define TR_EXPSTAR	8
#define TR_QUICK	(20*60)		// seconds to the boss's death with the time limit ...
#define TR_GLOOM	4		// what is left of the light in the darkness, so that one sees who stands next to him
#define TR_QUICKMORE	(5*60)		// ... and with more monsters, too

/* the challenges, one star each; the leader picks them at the shrine */
enum { TC_STRONG=1, TC_MORE=2, TC_DARK=4, TC_DRY=8, TC_QUICK=16 };
#define TR_PICKS	5
static const struct { char *name,*about; } pick[TR_PICKS]={
	{"Stronger monsters","They hit harder and last longer."},
	{"More monsters","About half as many again."},
	{"Darkness","Your own light does not shine in there."},
	{"No potions","You can't use any, and those you drank wear off."},
	{"Time limit","The boss has to die within 20 minutes."}};

enum { TS_FREE=0, TS_GATHER, TS_RUN, TS_WON };
enum { TM_IN=1, TM_OUT };

struct member {
	int cn,date;			// date: the character's creation_date (a slot can be used again)
	int state,x,y,away;		// away: ticker when he lost the connection, 0 = here
	int level,exp;			// his soulstone
	int touched,opened;		// the pole; the chests (bits)
	int seen;			// the window for the challenges is open
};
static struct run {
	int state,n,until,started,seed;	// until: ticker
	int sx,sy;			// the shrine
	int boss,theme,level,mobs;
	int outside,dead,need,door[3],open[3];	// monsters outside the boss hall, how many are dead, when it opens; its tiles, and the workshop tiles they come from
	int pole,stars,picks;		// TT_GREEN ..; the challenges (TC_*), and how many they are
	int hx,hy,hdx,hdy;		// the middle of the boss hall, and which way it is long
	struct member m[TR_TEAM];
} run[TR_SLOTS];

static struct stone { int cn,date,level,exp; } stone[TR_STONEMAX];
static int runs_ready=0;

static void stones_save(void)
{
	FILE *fp=fopen(TR_STONES,"wb");
	if (!fp || fwrite(stone,sizeof(stone),1,fp)!=1) xlog("trial: cannot write %s",TR_STONES);
	if (fp) fclose(fp);
}

static int stone_keep(int cn,int level,int exp)
{
	int n;
	for (n=0; n<TR_STONEMAX; n++) if (!stone[n].cn) break;
	if (n==TR_STONEMAX) return 0;
	stone[n].cn=cn; stone[n].date=ch[cn].creation_date; stone[n].level=level; stone[n].exp=exp;
	stones_save();
	return 1;
}

static int stone_find(int cn,int date)
{
	int n;
	for (n=0; n<TR_STONEMAX; n++) if (stone[n].cn==cn && stone[n].date==date) return n;
	return -1;
}

static void stone_gone(struct member *m)		// used up
{
	int n=stone_find(m->cn,m->date);
	if (n>=0) { stone[n].cn=0; stones_save(); }
}

static struct run *run_of(int cn,struct member **m);
static void windows_shut(struct run *r);

static int here(struct member *m)			// online, and still the same character
{
	return ch[m->cn].used==USE_ACTIVE && (ch[m->cn].flags&CF_PLAYER) && ch[m->cn].creation_date==m->date && ch[m->cn].x>0;
}

/* gives the player his stone back; it stays written down until he has room for it */
static void stone_return(int cn)
{
	int n,in;
	while ((n=stone_find(cn,ch[cn].creation_date))>=0) {
		if (!(in=tier_make_soulstone(stone[n].level,stone[n].exp))) return;
		if (!god_give_char(in,cn)) { it[in].used=USE_EMPTY; return; }
		do_char_log(cn,1,"Your level %d soulstone is back in your backpack.\n",it[in].data[0]);
		chlog(cn,"Trial: soulstone (level %d) given back",it[in].data[0]);
		stone[n].cn=0; stones_save();
	}
}

/* the same, unless a trial still holds it */
static void stone_back(int cn)
{
	int s,k;
	for (s=0; s<slots; s++) if (run[s].state!=TS_FREE)
		for (k=0; k<run[s].n; k++) if (run[s].m[k].cn==cn && run[s].m[k].state==TM_IN) return;
	stone_return(cn);
}

static int in_slot(int s,int x,int y)
{
	return x>=slot[s].x && y>=slot[s].y && x<slot[s].x+TR_W && y<slot[s].y+TR_W;
}

static void tell(struct run *r,int but,int font,char *format,...)
{
	char buf[200];
	va_list args;
	int k;
	va_start(args,format); vsnprintf(buf,sizeof(buf),format,args); va_end(args);
	for (k=0; k<r->n; k++) if (r->m[k].state==TM_IN && r->m[k].cn!=but && here(&r->m[k])) do_char_log(r->m[k].cn,font,"%s",buf);
}

static void send_off(struct run *r,int cn)		// back to the shrine
{
	fx_add_effect(6,0,ch[cn].x,ch[cn].y,0);
	if (!r || !r->sx || !god_transfer_char(cn,r->sx,r->sy+1)) god_transfer_char(cn,ch[cn].temple_x,ch[cn].temple_y);
	fx_add_effect(6,0,ch[cn].x,ch[cn].y,0);
}

/* everybody and everything out of a slot: players to the shrine (or their temple), the rest is gone */
static void slot_empty(int s)
{
	int cn;
	for (cn=1; cn<MAXCHARS; cn++) {
		if (ch[cn].used==USE_EMPTY || !in_slot(s,ch[cn].x,ch[cn].y)) continue;
		if ((ch[cn].flags&(CF_PLAYER|CF_USURP)) && !(ch[cn].flags&CF_BODY)) { if (ch[cn].used==USE_ACTIVE) send_off(&run[s],cn); continue; }
		plr_map_remove(cn); remove_enemy(cn); fx_forget_body(cn);
		god_destroy_items(cn);
		ch[cn].used=USE_EMPTY;
	}
	slot_clear(s);
}

static void run_end(int s)
{
	xlog("Trial in place %d ends",s);
	slot_empty(s);
	memset(&run[s],0,sizeof(run[s]));
}

static void runs_start(void)				// after a server start: no run is left, whatever stands in the slots goes
{
	FILE *fp;
	int s;
	runs_ready=1;
	if (!designs) trial_load();
	memset(run,0,sizeof(run)); memset(stone,0,sizeof(stone));
	if ((fp=fopen(TR_STONES,"rb"))) {
		if (fread(stone,sizeof(stone),1,fp)!=1) memset(stone,0,sizeof(stone));
		fclose(fp);
	}
	for (s=0; s<slots; s++) slot_empty(s);
}

/* lights and sight round a changed tile */
static void sight_reset(int x,int y)
{
	int n;
	for (n=1; n<MAXCHARS; n++) see[n].x=see[n].y=0;
	reset_go(x,y);
}

/* seals the boss hall of the trial built last, or opens it */
static void door_close(int s)
{
	struct run *r=&run[s];
	int a=tp.cell[tp.n-1],b=tp.cell[tp.n-2],d,k,i,o=(a%TR_N)*TR_S+(a/TR_N)*TR_S*TR_W,x,y;
	for (d=0; d<4; d++) if (neighbour(a,d)==b) break;
	for (k=0; k<3; k++) {
		i=o+(DX4[d] ? (DX4[d]>0 ? TR_S-1 : 0)+(TR_MID-1+k)*TR_W : TR_MID-1+k+(DY4[d]>0 ? TR_S-1 : 0)*TR_W);
		x=slot[s].x+i%TR_W; y=slot[s].y+i/TR_W;
		if (k==0) remove_lights(x,y);
		r->door[k]=x+y*MAPX; r->open[k]=from[i];
		map[x+y*MAPX].fsprite=themes && look[r->theme].n[LK_DOOR] ? look[r->theme].v[LK_DOOR][RANDOM(look[r->theme].n[LK_DOOR])] : TR_DOORSPRITE+RANDOM(4); map[x+y*MAPX].flags|=MF_MOVEBLOCK|MF_SIGHTBLOCK;
	}
	sight_reset(r->door[0]%MAPX,r->door[0]/MAPX); add_lights(r->door[0]%MAPX,r->door[0]/MAPX);
}

static void door_open(struct run *r)
{
	int k,x=r->door[0]%MAPX,y=r->door[0]/MAPX;
	if (!r->door[0]) return;
	remove_lights(x,y);
	for (k=0; k<3; k++) {
		map[r->door[k]].fsprite=map[r->open[k]].fsprite;
		map[r->door[k]].flags&=~(MF_MOVEBLOCK|MF_SIGHTBLOCK);
		fx_add_effect(6,0,r->door[k]%MAPX,r->door[k]/MAPX,0);
	}
	sight_reset(x,y); add_lights(x,y);
	r->door[0]=0;
	tell(r,0,0,"Stone grinds on stone. Somewhere below, the last hall stands open.\n");
}

static void run_cancel(int s,char *why)			// before it began: everybody gets the stone back
{
	struct member m[TR_TEAM];
	int k,n=run[s].n;
	tell(&run[s],0,0,"%s\n",why);
	windows_shut(&run[s]);
	memcpy(m,run[s].m,sizeof(m));
	memset(&run[s],0,sizeof(run[s]));
	for (k=0; k<n; k++) if (here(&m[k])) stone_back(m[k].cn);
}

/* his client forgets what it has seen in this place: the last trial's rooms */
static void forget_map(int cn,int s)
{
	unsigned char b[9];
	int nr=ch[cn].player;
	if (nr<1 || nr>=MAXPLAYER || player[nr].usnr!=cn || player[nr].version<ALTAR_CLIENT) return;
	b[0]=SV_FORGETMAP; *(unsigned short*)(b+1)=slot[s].x-1; *(unsigned short*)(b+3)=slot[s].y-1; *(unsigned short*)(b+5)=TR_W+2; *(unsigned short*)(b+7)=TR_W+2;
	xsend(nr,b,9);
}

/* no potions: what he has drunk before wears off */
static void potions_fade(int cn)
{
	int n,in,k=0;
	for (n=0; n<20; n++) if ((in=ch[cn].spell[n]) && it[in].data[9]==SPT_DRUNK) { ch[cn].spell[n]=0; it[in].used=USE_EMPTY; k++; }
	if (k) { do_update_char(cn); do_char_log(cn,0,"The potions you drank wear off.\n"); }
}

int trial_dry(int cn)					// he can't use potions where he is
{
	struct member *m;
	struct run *r;
	return cn && (ch[cn].flags&CF_PLAYER) && (r=run_of(cn,&m)) && r->state==TS_RUN && (r->picks&TC_DRY);
}

static void run_begin(int s)
{
	struct run *r=&run[s];
	struct member gone[TR_TEAM];
	int k,n,g=0,c,x,y;

	windows_shut(r);
	for (k=n=0; k<r->n; k++) {			// only who is still at the shrine
		if (here(&r->m[k]) && abs(ch[r->m[k].cn].x-r->sx)<=TR_NEAR && abs(ch[r->m[k].cn].y-r->sy)<=TR_NEAR) r->m[n++]=r->m[k];
		else gone[g++]=r->m[k];
	}
	r->n=n;
	for (k=0; k<g; k++) if (here(&gone[k])) { do_char_log(gone[k].cn,0,"You were too far from the shrine. The trial began without you.\n"); stone_back(gone[k].cn); }
	if (!n) { memset(r,0,sizeof(*r)); return; }
	r->seed=(globs->ticker^(RANDOM(0x7fff)<<15)^RANDOM(0x7fff))&0x7fffffff;
	slot_empty(s);
	harder=r->picks;
	r->theme=themes ? r->seed%themes : 0;
	if (!trial_build(s,r->seed,r->theme,0)) {
		harder=0;
		xlog("ERROR: trial %d could not be built in place %d",r->seed,s);
		run_cancel(s,"The shrine falls silent. Nothing happens.");
		return;
	}
	c=first_tile; x=slot[s].x+c%TR_W; y=slot[s].y+c/TR_W;
	if (themes) {
		r->level=r->m[0].level;
		r->boss=populate_trial(s,r->theme,r->level,n,&r->mobs);
		r->hx=ch[r->boss].x; r->hy=ch[r->boss].y;
		r->hdx=tp.cell[tp.n-1]/TR_N==tp.cell[tp.all-1]/TR_N; r->hdy=!r->hdx;
		if (!r->boss) xlog("ERROR: trial %d has no boss",r->seed);
		r->outside=r->mobs-tp.hall; r->need=(r->outside*TR_DOOR+99)/100;
		if (r->need>0) door_close(s);
	}
	harder=0;
	if (r->picks&TC_DARK) for (k=0; k<TR_W*TR_W; k++) if (from[k]) {
		map[slot[s].x+k%TR_W+(slot[s].y+k/TR_W)*MAPX].flags|=MF_NOLIGHT;
		map[slot[s].x+k%TR_W+(slot[s].y+k/TR_W)*MAPX].light+=TR_GLOOM;
	}
	r->state=TS_RUN; r->started=globs->ticker; r->until=globs->ticker+TICKS*((r->picks&TC_QUICK) ? TR_QUICK+((r->picks&TC_MORE) ? TR_QUICKMORE : 0) : TR_MAXTIME);
	xlog("Trial %d begins in place %d, %d players, level %d, %s, %d monsters, %d stars (%d)",r->seed,s,n,r->level,themes ? theme[r->theme].name : "empty",r->mobs,r->stars,r->picks);
	for (k=0; k<n; k++) {
		c=r->m[k].cn;
		r->m[k].state=TM_IN; r->m[k].away=0;
		forget_map(c,s);
		fx_add_effect(6,0,ch[c].x,ch[c].y,0);
		god_transfer_char(c,x,y);
		fx_add_effect(6,0,ch[c].x,ch[c].y,0);
		r->m[k].x=ch[c].x; r->m[k].y=ch[c].y;
		do_char_log(c,1,"The ground opens beneath you. You stand deep under the temple.\n");
		if (!in_slot(s,ch[c].x,ch[c].y)) {	// no room there: he keeps his stone
			r->m[k].state=TM_OUT; do_char_log(c,0,"The shrine throws you back.\n"); stone_back(c);
		}
		if (r->m[k].state==TM_IN && (r->picks&TC_DRY)) potions_fade(c);
		if (r->m[k].state==TM_IN && (r->picks&TC_QUICK)) do_char_log(c,0,"You have %d minutes to kill the one who waits in the last hall.\n",(r->until-globs->ticker)/TICKS/60);
		if (r->door[0]) do_char_log(c,1,"The last hall is sealed until %d of the %d who guard the way are dead.\n",r->need,r->outside);
		chlog(c,"Enters trial %d (place %d) with a level %d soulstone",r->seed,s,r->m[k].level);
	}
}

static int partners(int cn)				// members of his group who are online and not in a trial, without him
{
	struct member *m;
	int n,co,k=0;
	for (n=1; n<10; n++) if ((co=ch[cn].data[n])>0 && co<MAXCHARS && ch[co].used==USE_ACTIVE && (ch[co].flags&CF_PLAYER) && isgroup(co,cn) && !run_of(co,&m)) k++;
	return k;
}

static void picks_text(struct run *r,char *buf)		// "2 stars: Darkness, No potions"
{
	int n,k=0;
	if (!r->stars) { strcpy(buf,"no challenges"); return; }
	buf+=sprintf(buf,"%d star%s: ",r->stars,r->stars==1 ? "" : "s");
	for (n=0; n<TR_PICKS; n++) if (r->picks&(1<<n)) buf+=sprintf(buf,"%s%s",k++ ? ", " : "",pick[n].name);
}

static int pole_exp(struct run *r,struct member *m);

static char *commas(int n)
{
	static char b[4][20];
	static int k=0;
	k=(k+1)&3;
	if (n>=1000000) sprintf(b[k],"%d,%03d,%03d",n/1000000,n/1000%1000,n%1000);
	else if (n>=1000) sprintf(b[k],"%d,%03d",n/1000,n%1000);
	else sprintf(b[k],"%d",n);
	return b[k];
}

static void window_foot(struct run *r,int k)		// who is there, and the seconds
{
	char buf[200];
	int n,cn=r->m[k].cn,l=0;
	if (r->n==1) strcpy(buf,partners(cn) ? "Nobody else has offered a stone yet" : "You go alone");
	else for (strcpy(buf,"With you: "),l=10,n=0; n<r->n; n++) if (n!=k) l+=sprintf(buf+l,"%s%s (%d)",l>10 ? ", " : "",ch[r->m[n].cn].name,r->m[n].level);
	altar_line(cn,AL_FOOT,max(0,min(255,(r->until-globs->ticker)/TICKS)),0,0,"%s",buf);
	altar_line(cn,AL_END,1,0,0,"%s","");
}

static void window_show(struct run *r,int k)		// the window for the challenges, for member k; only the leader can change them
{
	int n,cn=r->m[k].cn,stars=r->stars,now,bare;
	if (!altar_client(cn)) return;
	r->m[k].seen=1;
	now=pole_exp(r,&r->m[k]); r->stars=0; bare=pole_exp(r,&r->m[k]); r->stars=stars;
	altar_line(cn,AL_BEGIN,1,0,0,"The Trial");
	altar_line(cn,AL_NOTE,0,0,0,"Your level %d soulstone lies on the shrine.",r->m[k].level);
	if (k) altar_line(cn,AL_NOTE,0,0,0,"%s picks the challenges. Walk away to get it back.",ch[r->m[0].cn].name);
	else altar_line(cn,AL_NOTE,0,0,0,"Choose challenges. Each gives one star.");
	for (n=0; n<TR_PICKS; n++) { altar_line(cn,AL_CHOICE,n+1,0,(r->picks>>n)&1,"%s",pick[n].name); altar_line(cn,AL_ABOUT,n+1,0,0,"%s",pick[n].about); }
	if (stars) altar_line(cn,AL_INFO,0,0,0,"Reward with %d star%s:",stars,stars==1 ? "" : "s"); else altar_line(cn,AL_INFO,0,0,0,"Reward without stars:");
	if (stars) altar_line(cn,AL_INFO,0,0,0,"Pole: %s exp (%s without stars)",commas(now),commas(bare)); else altar_line(cn,AL_INFO,0,0,0,"Pole: %s exp",commas(now));
	if (stars) altar_line(cn,AL_INFO,0,0,0,"Bonuses %d%% stronger, the second works in %d%%",stars*10,50+5*stars); else altar_line(cn,AL_INFO,0,0,0,"One bonus of three for your gear");
	if (stars>=2) altar_line(cn,AL_INFO,0,0,0,"Each of you picks the kind of bonus");
	if (!k) altar_line(cn,AL_SLOT,0,0,0,"Begin the trial");
	window_foot(r,k);
}

static void windows_show(struct run *r)			// again for everybody who has it open
{
	int k;
	for (k=0; k<r->n; k++) if (r->m[k].seen && here(&r->m[k])) window_show(r,k);
}

static void windows_shut(struct run *r)
{
	int k;
	for (k=0; k<r->n; k++) if (r->m[k].seen) { if (here(&r->m[k]) && altar_client(r->m[k].cn)) altar_line(r->m[k].cn,AL_CLOSE,0,0,0,"%s",""); r->m[k].seen=0; }
}

static void picks_show(struct run *r,int cn)
{
	int n;
	if (altar_client(cn)) { window_show(r,0); return; }
	do_char_log(cn,1,"Challenges, one star each. More stars, more reward; from two on each of you picks the kind of bonus.\n");
	for (n=0; n<TR_PICKS; n++) do_char_log(cn,(r->picks&(1<<n)) ? 2 : 1," %s %d: %s. %s\n",(r->picks&(1<<n)) ? "*" : "-",n+1,pick[n].name,pick[n].about);
	do_char_log(cn,1,"Type #trial <number> to add or remove one, and #trial begin (or touch the shrine with an empty hand) to begin. It begins by itself in %d seconds.\n",max(1,(r->until-globs->ticker)/TICKS));
}

/* #trial, #trial <number>, #trial begin: the leader at the shrine */
void do_trial(int cn,char *what)
{
	struct run *r=0;
	char buf[200];
	int s,k,n=atoi(what);

	if (!runs_ready) runs_start();
	for (s=0; s<slots && !r; s++) if (run[s].state==TS_GATHER) for (k=0; k<run[s].n; k++) if (run[s].m[k].cn==cn && run[s].m[k].date==ch[cn].creation_date) { r=&run[s]; break; }
	if (!r) { do_char_log(cn,1,"Offer a soulstone at the shrine first.\n"); return; }
	if (!strcasecmp(what,"close")) { r->m[k].seen=0; return; }
	if (k) { picks_text(r,buf); do_char_log(cn,1,"%s picks the challenges. Now: %s.\n",ch[r->m[0].cn].name,buf); return; }
	if (abs(ch[cn].x-r->sx)>TR_NEAR || abs(ch[cn].y-r->sy)>TR_NEAR) { do_char_log(cn,0,"You are too far from the shrine.\n"); return; }
	if (!strcasecmp(what,"begin")) { run_begin(r-run); return; }
	if (n>=1 && n<=TR_PICKS) {
		r->picks^=1<<(n-1);
		for (r->stars=k=0; k<TR_PICKS; k++) r->stars+=(r->picks>>k)&1;
		picks_text(r,buf);
		tell(r,cn,1,"%s has changed the challenges: %s. Who doesn't want that walks away from the shrine and gets his stone back.\n",ch[cn].name,buf);
		for (k=1; k<r->n; k++) if (r->m[k].seen) window_show(r,k);
	}
	picks_show(r,cn);
}

int use_trial_shrine(int cn,int in)
{
	int s,k,free_=-1,in2,level,exp;
	struct run *r;
	struct member *m;
	char buf[200];

	if (!cn || !(ch[cn].flags&CF_PLAYER)) return 0;
	if (!runs_ready) runs_start();
	stone_back(cn);
	if (altar_show(cn,2,it[in].x,it[in].y,0)) { do_char_log(cn,1,"The shrine has kept your choice from your last trial. Take it first.\n"); return 1; }
	in2=ch[cn].citem;

	for (s=0; s<slots; s++) for (k=0; k<run[s].n; k++) if (run[s].m[k].cn==cn && run[s].m[k].date==ch[cn].creation_date && run[s].state==TS_GATHER) {
		r=&run[s];				// he has offered his stone already
		if (altar_client(cn)) { window_show(r,k); return 1; }
		if (k==0 && !in2) { run_begin(s); return 1; }
		if (k==0) picks_show(r,cn);
		else do_char_log(cn,1,"Your stone lies on the shrine. The trial begins when %s is ready, or in %d seconds.\n",ch[r->m[0].cn].name,max(1,(r->until-globs->ticker)/TICKS));
		return 1;
	}
	if (ch[cn].data[20]<TR_LABS && !(ch[cn].flags&CF_GOD)) {
		do_char_log(cn,1,"The shrine stays cold under your hand. Only those who have solved all %d parts of the Labyrinth are let into the trial.\n",TR_LABS);
		return 0;
	}
	if (!in2 || (in2&0x80000000) || it[in2].driver!=68) {
		do_char_log(cn,1,"A voice whispers: \"A soul for a trial.\" Offer a soulstone: hold it and touch the shrine.\n");
		do_char_log(cn,1,"The stronger the stone, the harder the trial. Each of your group (#group, %d at most) needs a stone.\n",TR_TEAM);
		return 0;
	}
	level=it[in2].data[0]; exp=it[in2].data[1];

	for (s=0; s<slots; s++) {			// somebody of his group has begun?
		r=&run[s];
		if (r->state==TS_FREE) { if (free_<0) free_=s; continue; }
		if (r->state==TS_GATHER && here(&r->m[0]) && isgroup(r->m[0].cn,cn) && isgroup(cn,r->m[0].cn)) {
			if (r->n>=TR_TEAM) { do_char_log(cn,0,"%d stones lie on the shrine already. There is no room for another.\n",TR_TEAM); return 0; }
			free_=s; break;
		}
	}
	if (free_<0) { do_char_log(cn,0,"All the trials are taken. Come back in a while.\n"); return 0; }
	r=&run[free_];
	if (!stone_keep(cn,level,exp)) { do_char_log(cn,0,"The shrine can't take another stone right now.\n"); return 0; }
	ch[cn].citem=0; it[in2].used=USE_EMPTY;
	do_update_char(cn);
	k=r->n++;
	memset(&r->m[k],0,sizeof(r->m[k]));
	r->m[k].cn=cn; r->m[k].date=ch[cn].creation_date; r->m[k].state=TM_IN; r->m[k].level=level; r->m[k].exp=exp;
	chlog(cn,"Offers a level %d soulstone for a trial",level);
	if (k==0) {
		r->state=TS_GATHER; r->until=globs->ticker+TICKS*TR_GATHER; r->sx=it[in].x; r->sy=it[in].y;
		do_char_log(cn,1,"You lay your level %d soulstone on the shrine.\n",level);
		if (partners(cn)) do_char_log(cn,1,"Your group has %d seconds to offer theirs.\n",TR_GATHER);
		picks_show(r,cn);
		for (s=1; s<10; s++) if ((k=ch[cn].data[s])>0 && k<MAXCHARS && ch[k].used==USE_ACTIVE && isgroup(k,cn) && !run_of(k,&m))
			do_char_log(k,1,"%s offers a level %d soulstone for a trial. You have %d seconds to offer yours at the same shrine.\n",ch[cn].name,level,TR_GATHER);
		return 1;
	}
	do_char_log(cn,1,"You lay your level %d soulstone beside %s's.\n",level,ch[r->m[0].cn].name);
	tell(r,cn,1,"%s has offered a level %d soulstone (%d of you now).\n",ch[cn].name,level,r->n);
	picks_text(r,buf); do_char_log(cn,1,"The challenges: %s. %s can still change them.\n",buf,ch[r->m[0].cn].name);
	if (r->n>=TR_TEAM || r->n>partners(r->m[0].cn)) do_char_log(r->m[0].cn,1,"Everybody has offered a stone. Begin when you are ready.\n");
	window_show(r,k); windows_show(r);
	return 1;
}

static struct run *run_of(int cn,struct member **m)	// the running trial he is in
{
	int s,k;
	for (s=0; s<slots; s++) if (run[s].state==TS_RUN || run[s].state==TS_WON)
		for (k=0; k<run[s].n; k++) if (run[s].m[k].cn==cn && run[s].m[k].date==ch[cn].creation_date && run[s].m[k].state==TM_IN) { *m=&run[s].m[k]; return &run[s]; }
	return 0;
}

/* a player dies (do_char_killed): 1 if he was in a trial - then it is an arena death and the trial is over for him */
int trial_death(int cn)
{
	struct member *m;
	struct run *r=run_of(cn,&m);
	int k,left=0;
	if (!r || !in_slot(r-run,ch[cn].x,ch[cn].y)) return 0;
	m->state=TM_OUT;
	if (r->state==TS_RUN) stone_gone(m);
	for (k=0; k<r->n; k++) left+=r->m[k].state==TM_IN;
	if (r->state==TS_RUN) do_char_log(cn,0,"The trial is over for you. You keep all your items, but your soulstone is gone.\n");
	else do_char_log(cn,0,"The trial is over for you, but you had passed it. What you have not taken waits for you at the shrine.\n");
	if (left) tell(r,cn,0,"%s has fallen. %d of you left.\n",ch[cn].name,left);
	chlog(cn,"Dies in trial %d",r->seed);
	return 1;
}

/* a player has logged in: back into his trial if it still waits for him; otherwise a stone that wasn't used up comes back */
void trial_login(int cn)
{
	struct member *m;
	struct run *r;
	if (!runs_ready) runs_start();
	if ((r=run_of(cn,&m))) {
		if (god_transfer_char(cn,m->x,m->y) && in_slot(r-run,ch[cn].x,ch[cn].y)) {
			m->away=0;
			do_char_log(cn,1,"You are back in the trial.\n");
			tell(r,cn,1,"%s is back.\n",ch[cn].name);
			return;
		}
		m->state=TM_OUT;
	}
	stone_back(cn);
}

/* something rises in the boss hall, as near as it can to x,y */
static int rise(int kind,int x,int y)
{
	int d,dx,dy,in,m;
	if (!thing[kind] || !(in=god_create_item(thing[kind]))) return 0;
	for (d=0; d<8; d++) for (dy=-d; dy<=d; dy++) for (dx=-d; dx<=d; dx++) {
		if (max(abs(dx),abs(dy))!=d) continue;
		m=x+dx+(y+dy)*MAPX;
		if (!walkable(m) || map[m].it || map[m].ch || map[m].to_ch || !god_drop_item(in,x+dx,y+dy)) continue;
		fx_add_effect(6,0,x+dx,y+dy,0);
		return in;
	}
	it[in].used=USE_EMPTY;
	return 0;
}

/* the boss is dead: nobody is sent away. The pole, the altar and the portal rise; everybody has TR_LEAVE seconds. */
static void run_won(int s)
{
	static const char *color[]={"","green","blue","purple"};
	struct run *r=&run[s];
	int k,x=r->hx,y=r->hy,z=RANDOM(1000);
	r->state=TS_WON; r->until=globs->ticker+TICKS*TR_LEAVE;
	r->pole=z<TR_PURPLE+r->stars*TR_PURPLESTAR ? TT_PURPLE : z<TR_PURPLE+TR_BLUE+r->stars*(TR_PURPLESTAR+TR_BLUESTAR) ? TT_BLUE : TT_GREEN;
	if (r->pole==TT_GREEN) for (k=0; k<r->n; k++) if (r->m[k].state==TM_IN) stone_gone(&r->m[k]);	// else they come back: at the pole, or when he has left
	for (k=0; k<r->n; k++) if (r->m[k].state==TM_IN) bonus_offer(r->m[k].cn,min(r->m[k].level,r->m[0].level),r->stars,r->pole==TT_PURPLE);
	rise(r->pole,x,y); rise(TT_ALTAR,x+(r->hdx ? 4*r->hdx : 0),y+(r->hdy ? 4*r->hdy : 0)); rise(TT_PORTAL,x-4*r->hdx,y-4*r->hdy);
	tell(r,0,1,"You have passed the trial! What still stood here falls to dust. A %s pole rises from the ground, and beside it an altar and a portal. Take your time: it all stands for %d minutes.\n",color[r->pole],TR_LEAVE/60);
	xlog("Trial %d passed, %s pole",r->seed,color[r->pole]);
}

/* the experience of the pole: a part of what the rank of the reward's level needs */
static int pole_exp(struct run *r,struct member *m)
{
	int lv=max(1,min(22,min(m->level,r->m[0].level)));
	if (lv==20) lv=max(20,min(22,points2rank(ch[m->cn].points_tot)));	// soulstones end at level 20, ranks do not
	return (rank_points(lv+1)-rank_points(lv))/1000*(TR_EXP+r->stars*TR_EXPSTAR);
}

int trial_rune_template(void) { if (!designs) trial_load(); return thing[TT_RUNE]; }

/* a chest at the end of a wrong turn (data[1]: the vault's, data[2]: its number): each player finds something of his own in it, once */
static int open_chest(int cn,int in)
{
	struct member *m;
	struct run *r=run_of(cn,&m);
	int in2,lv,vault=it[in].data[1];
	char *name;

	if (!r) { do_char_log(cn,1,"It is locked.\n"); return 0; }
	if (m->opened&(1<<it[in].data[2])) { do_char_log(cn,1,"You have taken what was in it for you.\n"); return 0; }
	lv=max(1,min(20,min(m->level,r->m[0].level)));
	if (vault) in2=RANDOM(100)<65 ? tier_chest_reward((1<<TIER_RARE)|(1<<TIER_EPIC),0,0,max(1,lv-1),lv) : tier_make_soulstone(max(1,lv-RANDOM(2)),0);
	else in2=RANDOM(2) ? tier_chest_reward((1<<TIER_MAGIC)|(1<<TIER_RARE),0,0,max(1,lv-2),lv) : tier_make_soulstone(max(1,lv-1-RANDOM(2)),0);
	if (!in2) { xlog("trial: an empty chest"); return 0; }
	if (!god_give_char(in2,cn)) { it[in2].used=USE_EMPTY; do_char_log(cn,0,"Your backpack is full. Make room first.\n"); return 0; }
	m->opened|=1<<it[in].data[2];
	name=IT_TIER(in2) ? tier_name(in2) : it[in2].description;
	do_char_log(cn,1,"You open the chest and find: %s%s\n",name,IT_TIER(in2) ? "." : "");
	chlog(cn,"Trial %d: %schest, %s",r->seed,vault ? "vault " : "",name);
	return 1;
}

int use_trial_thing(int cn,int in)
{
	struct member *m;
	struct run *r;
	int e,n;

	if (!cn || !(ch[cn].flags&CF_PLAYER)) return 0;
	if (it[in].data[0]==TT_CHEST) return open_chest(cn,in);
	if (!(r=run_of(cn,&m)) || r->state!=TS_WON) { do_char_log(cn,1,"Nothing happens.\n"); return 0; }
	switch (it[in].data[0]) {
		case TT_GREEN: case TT_BLUE: case TT_PURPLE:
			if (m->touched) { do_char_log(cn,1,"You have touched it already. It gives only once.\n"); return 0; }
			m->touched=1; e=pole_exp(r,m);
			do_char_log(cn,0,"The %s grows warm under your hand.\n",it[in].reference);
			chlog(cn,"Trial %d: touches the pole (%d), %d exp",r->seed,r->pole,e);
			do_give_exp(cn,e,0,-1);
			if (r->pole!=TT_GREEN && (n=stone_find(cn,m->date))>=0) {
				do_char_log(cn,1,"Your soulstone was not taken.\n");
				stone_return(cn);
			}
			return 1;
		case TT_ALTAR:
			if (!altar_show(cn,1,it[in].x,it[in].y,r->stars)) { do_char_log(cn,1,"The altar is silent. You have chosen your bonus, and you carry no rune.\n"); return 0; }
			return 1;
		case TT_PORTAL:
			m->state=TM_OUT;
			send_off(r,cn);
			stone_back(cn);
			return 1;
	}
	return 0;
}

/* somebody who isn't a player dies (do_char_killed): was it a trial's boss, or one of those who guard the way? */
void trial_kill(int co)
{
	struct run *r;
	int s;
	for (s=0; s<slots; s++) {
		r=&run[s];
		if (r->state!=TS_RUN || ch[co].data[CHD_GROUP]!=TR_MOBGROUP || !in_slot(s,ch[co].x,ch[co].y)) continue;
		if (r->boss==co) { r->boss=0; run_won(s); return; }
		if (!r->door[0]) return;
		r->dead++;
		if (r->dead>=r->need) door_open(r);
		else tell(r,0,2,"%d of %d until the last hall opens.\n",r->dead,r->need);
		return;
	}
}

/* the gods don't pull a player out of a trial (do_hurt: the lucky rescue) */
int trial_inside(int cn)
{
	struct member *m;
	return (ch[cn].flags&CF_PLAYER) && run_of(cn,&m)!=0;
}

/* the boss's servants fall with him (a second later, outside the fight's own code): nobody is attacked while he chooses his reward */
static void servants_fall(int s)
{
	int k;
	for (k=1; k<MAXCHARS; k++) {
		if (ch[k].used!=USE_ACTIVE || (ch[k].flags&(CF_PLAYER|CF_USURP|CF_BODY)) || ch[k].data[CHD_GROUP]!=TR_MOBGROUP || !in_slot(s,ch[k].x,ch[k].y)) continue;
		fx_add_effect(6,0,ch[k].x,ch[k].y,0);
		plr_map_remove(k); remove_enemy(k); god_destroy_items(k); ch[k].used=USE_EMPTY;
	}
}

/* once a second (tick) */
void trial_tick(void)
{
	struct run *r;
	struct member *m;
	int s,k,cn,in;

	if (!runs_ready) runs_start();
	altar_tick();
	for (s=0; s<slots; s++) {
		r=&run[s];
		if (r->state==TS_FREE) continue;
		if (r->state==TS_GATHER) {
			if (!here(&r->m[0])) run_cancel(s,"The one who began is gone. The shrine gives the stones back.");
			else if (globs->ticker>=r->until) run_begin(s);
			else for (k=0; k<r->n; k++) if (r->m[k].seen && here(&r->m[k])) window_foot(r,k);
			continue;
		}
		if (r->state==TS_WON) servants_fall(s);
		for (k=in=0; k<r->n; k++) {
			m=&r->m[k]; cn=m->cn;
			if (m->state!=TM_IN) continue;
			if (!here(m)) {
				if (!m->away) { m->away=globs->ticker; tell(r,cn,0,"%s has lost the connection (%d minutes to come back).\n",ch[cn].name,TR_AWAY/60); }
				if (globs->ticker-m->away>TICKS*TR_AWAY || ch[cn].creation_date!=m->date || ch[cn].used==USE_EMPTY) {
					m->state=TM_OUT; stone_gone(m); tell(r,cn,0,"%s doesn't come back.\n",ch[cn].name); continue;
				}
			} else if (!in_slot(s,ch[cn].x,ch[cn].y)) {
				m->state=TM_OUT;
				if (r->state==TS_WON) stone_back(cn);
				if (r->state==TS_RUN) { stone_gone(m); do_char_log(cn,0,"You have left the trial. There is no way back in, and your soulstone is gone.\n"); tell(r,cn,0,"%s has left the trial.\n",ch[cn].name); }
				continue;
			} else { m->away=0; m->x=ch[cn].x; m->y=ch[cn].y; }
			in++;
		}
		if (!in) { run_end(s); continue; }
		if (r->state==TS_WON && (r->until-globs->ticker)/TICKS==60) tell(r,0,0,"One minute left. Then the trial closes and you return to the shrine.\n");
		if (r->state==TS_RUN && ((k=(r->until-globs->ticker)/TICKS)==600 || k==300 || k==60)) tell(r,0,0,"%d minute%s left.\n",k/60,k==60 ? "" : "s");
		if (globs->ticker>=r->until) {
			if (r->state==TS_WON) for (k=0; k<r->n; k++) if (r->m[k].state==TM_IN && here(&r->m[k])) { r->m[k].state=TM_OUT; send_off(r,r->m[k].cn); stone_back(r->m[k].cn); }
			if (r->state==TS_RUN) { tell(r,0,0,"Your time is up. The trial closes.\n"); for (k=0; k<r->n; k++) if (r->m[k].state==TM_IN) stone_gone(&r->m[k]); }
			run_end(s);
		}
	}
}

/* the console's "trials": what is going on; "trials won <place>" as if the boss were dead (tests) */
void trial_status(void (*out)(char *format,...),char *what,int s)
{
	static const char *st[]={"free","waiting for the group","running","passed"};
	int k,n;
	if (!runs_ready) runs_start();
	if (!strcmp(what,"won") && s>=0 && s<slots && run[s].state==TS_RUN) run_won(s);
	for (s=0; s<slots; s++) {
		out("  place %d (%d,%d): %s",s,slot[s].x,slot[s].y,st[run[s].state]);
		if (run[s].state!=TS_FREE) out(", %d s left",(run[s].until-globs->ticker)/TICKS);
		for (k=0; k<run[s].n; k++) out("; %s (stone %d)%s%s",ch[run[s].m[k].cn].name,run[s].m[k].level,run[s].m[k].state==TM_OUT ? " out" : "",run[s].m[k].state==TM_IN && run[s].m[k].away ? " away" : "");
		if (run[s].state>=TS_RUN) out("; level %d, %s, %d monsters, hall %s (%d of %d dead)",run[s].level,themes ? theme[run[s].theme].name : "-",run[s].mobs,run[s].door[0] ? "sealed" : "open",run[s].dead,run[s].need);
		out("\n");
	}
	for (k=n=0; k<TR_STONEMAX; k++) n+=stone[k].cn!=0;
	out("  %d stones written down\n",n);
}
