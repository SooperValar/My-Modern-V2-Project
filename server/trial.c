/*************************************************************************

MyV2: the trial (Dec 31) - a place that is put together anew each time.

Room designs, 15 x 15 tiles with an opening in the middle of each side, stand in a closed-off workshop on the map and can be drawn in the
editor. A trial is a 5 x 5 grid of such rooms in one of the "slots": trial_build() draws a random route of 9-12 rooms from the start to the
boss and 3-4 wrong turns, picks a design for each, turns or mirrors it, closes the openings that lead nowhere and copies it all into the slot.
Designs and slots: .dat/trial.dat ("slot <x> <y>", "design <x> <y> <kind> <name>"; tools/world/trial/build_rooms.py).

**************************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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

	slots=designs=0;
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
	int cell[TR_CELLS];		// the route in order, then the wrong turns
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
	int want=9+tr_rand(4),ends=3+tr_rand(2),c,d,n,k,t,opt[4];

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
	for (t=0; t<100 && p->ends<ends; t++) {
		c=p->cell[1+tr_rand(p->n-2)]; d=tr_rand(4);
		if ((n=neighbour(c,d))<0 || p->kind[n]) continue;
		plan_link(p,c,d); p->kind[n]=p->ends ? TK_END : TK_VAULT;
		p->cell[p->n+p->ends++]=n;
	}
	return p->ends>=3;
}

static int plan_rooms(struct plan *p)
{
	int i,k,c,n,best,used[TR_DESIGNS],opt[TR_DESIGNS];

	memset(used,0,sizeof(used));
	for (i=0; i<p->n+p->ends; i++) {			// of the designs of that kind one of the least used so far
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

/* builds trial number seed in slot s; out (if given) gets a report. 1: built, 0: couldn't */
int trial_build(int s,int seed,void (*out)(char *format,...))
{
	struct plan p;
	int i,c,x,y,m,in,t,a,b,near,fl=0,got,steps,dx,dy;

	if (!designs) trial_load();
	if (s<0 || s>=slots || !designs) return 0;
	for (y=slot[s].y; y<slot[s].y+TR_W; y++) for (x=slot[s].x; x<slot[s].x+TR_W; x++) if (map[x+y*MAPX].ch || map[x+y*MAPX].to_ch) return 0;	// not empty yet
	tr_seed=(unsigned int)seed*2654435761u+1;
	for (t=0; t<2000; t++) if (plan_try(&p)) break;
	if (t==2000 || !plan_rooms(&p)) return 0;

	memset(from,0,sizeof(from)); memset(solid,1,sizeof(solid));
	for (i=0; i<p.n+p.ends; i++) lay_room(&p,p.cell[i]);
	for (i=0; i<TR_W*TR_W; i++) {				// rock nobody can see from a floor is empty space
		if (!solid[i]) { fl+=walkable(from[i]); continue; }
		for (near=0,dy=-1; dy<=1; dy++) for (dx=-1; dx<=1; dx++) {
			x=i%TR_W+dx; y=i/TR_W+dy;
			if (x>=0 && y>=0 && x<TR_W && y<TR_W && !solid[x+y*TR_W]) near=1;
		}
		if (!near) from[i]=0;
	}
	a=middle(p.cell[0]); b=middle(p.cell[p.n-1]);
	if (a<0 || b<0) return 0;
	got=walk(a,b,&steps);
	if (steps<0) { xlog("trial %d: no way to the boss",seed); return 0; }

	slot_clear(s);
	for (i=0; i<TR_W*TR_W; i++) if (from[i]) {
		m=slot[s].x+i%TR_W+(slot[s].y+i/TR_W)*MAPX;
		map[m].sprite=map[from[i]].sprite; map[m].fsprite=map[from[i]].fsprite;
		map[m].flags=(map[from[i]].flags&0x7fff)|MF_INDOORS;
	}
	for (i=1; i<MAXCHARS; i++) see[i].x=see[i].y=0;		// forget what could be seen here before
	reset_go(slot[s].x+TR_W/2,slot[s].y+TR_W/2);
	for (i=0; i<TR_W*TR_W; i++) if (from[i] && !solid[i] && (in=map[from[i]].it)) {
		if (!(c=god_create_item(it[in].temp))) continue;
		it[c].active=it[in].active;
		if (!god_drop_item(c,slot[s].x+i%TR_W,slot[s].y+i/TR_W)) it[c].used=USE_EMPTY;
	}
	if (out) {
		out("trial %d in slot %d: %d rooms to the boss, %d wrong turns, %d floor tiles, %d of them reachable, %d steps to the boss, start %d,%d, boss %d,%d, vault %d,%d\n",seed,s,p.n,p.ends,fl,got,steps,
			slot[s].x+a%TR_W,slot[s].y+a/TR_W,slot[s].x+b%TR_W,slot[s].y+b/TR_W,slot[s].x+middle(p.cell[p.n])%TR_W,slot[s].y+middle(p.cell[p.n])/TR_W);
		for (i=0; i<p.n+p.ends; i++) out("%s%s%s",i==p.n ? " | wrong turns: " : (i ? " - " : "  "),design[p.design[p.cell[i]]].name,i==p.n+p.ends-1 ? "\n" : "");
	}
	return 1;
}
