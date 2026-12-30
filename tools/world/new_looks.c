/* new_looks.c -- looks of their own for creatures of the Drowned Village, the Barrow Hills, the Ashen Fields and the Old Quarry (Dec 29).
 *
 *   gcc -I server -o new_looks tools/world/new_looks.c
 *   ./new_looks <.dat folder>            lists what would change
 *   ./new_looks <.dat folder> --write    writes it (the old files kept as <file>.bak-new-looks beside the folder)
 *
 * Run on a stopped game's world (stop-send, then update-world), never on a running server's files; after automatons.c.
 * Pictures (tools/sprites/creatures): deckhand 40903 for 9 of the 22 Drowned Sailors, Captain Morrow 40904, hooded wight 40905
 * for 6 of the 17 Barrow Wights, the Barrow Wight Scribe 40906, Barrow King Ulfgar 40902, Maud
 * 40907, Ashra 40911, the Flame Lord 40912, sledgehammers 40913 for 4 of
 * the 10 Quarry Golems, the Prime Golem 40914, a stag-skulled look 40908 for 5 of the 14 Bog-men. The plain sailor (50000) and
 * wight (52000) keep their numbers. 40900-40975 are shelf looks: one number each, pictures from 65536 on (SPRITE_MAP.md). Names stay; the two variations get a description of their own. Twice changes nothing.
 * The Flame Lord also loses CF_SIMPLE (the plain Flame's: one attack only), since his new look has all the moves. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gendefs.h"
#include "data.h"

#define LOOKS (int)(sizeof(looks)/sizeof(looks[0]))

static const struct look { int temp; const char *name; int old,sprite; const char *desc; } looks[]={
#define DECKHAND(t) { t,"Drowned Sailor",50000,40903,"A deckhand of the drowned village, grey-green and dripping, in a torn striped shirt. He still holds his boat hook." }
	DECKHAND(2160),DECKHAND(2162),DECKHAND(2165),DECKHAND(2167),DECKHAND(2169),DECKHAND(2172),DECKHAND(2175),DECKHAND(2177),DECKHAND(2180),
#define HOODED(t) { t,"Barrow Wight",52000,40905,"A pale, cold thing that was once a man, bound in grave-clothes to the crown. Two blue lights burn under the hood." }
	HOODED(2207),HOODED(2210),HOODED(2214),HOODED(2217),HOODED(2220),HOODED(2237),
#define ANTLERED(t) { t,"Bog-man",50500,40908,"A thing of peat and old bones with a drowned stag's skull for a head. It hits like a falling tree." }
	ANTLERED(2183),ANTLERED(2186),ANTLERED(2189),ANTLERED(2192),ANTLERED(2194),
	{ 2202,"Maud the Bog Witch",6096,40907,"An old woman in a cloak of wet reeds, a heron's skull under her hood. A straw doll hangs from her belt." },
	{ 2351,"Ashra the Cinder Witch",61000,40911,NULL },
#define SLEDGE(t) { t,"Quarry Golem",41000,40913,NULL }
	SLEDGE(2039),SLEDGE(2042),SLEDGE(2044),SLEDGE(2046),
	{ 2047,"Prime Golem",41000,40914,NULL },
	{ 2355,"Flame Lord",60000,40912,NULL },
	{ 2201,"Captain Morrow",50000,40904,NULL },
	{ 2238,"Barrow Wight Scribe",52000,40906,NULL },
	{ 2239,"Barrow King Ulfgar",19408,40902,NULL },
};

int main(int argc,char **argv)
{
	static const char *files[2]={"tchar.dat","char.dat"};
	int write_it=argc==3 && !strcmp(argv[2],"--write"),f,total=0;
	if (argc<2 || (argc>2 && !write_it)) { fprintf(stderr,"new_looks <.dat folder> [--write]\n"); return 1; }
	for (f=0; f<2; f++) {
		char path[512],bak[560]; FILE *fp; long len; struct character *c; int n,i,k,done=0;
		snprintf(path,sizeof(path),"%s/%s",argv[1],files[f]); snprintf(bak,sizeof(bak),"%s/../%s.bak-new-looks",argv[1],files[f]);
		if (!(fp=fopen(path,"rb"))) { perror(path); return 1; }
		fseek(fp,0,SEEK_END); len=ftell(fp); rewind(fp); n=len/sizeof(*c);
		if (len%sizeof(*c)) { fprintf(stderr,"%s: not whole records\n",path); return 1; }
		c=malloc(len); if (fread(c,1,len,fp)!=(size_t)len) { perror(path); return 1; } fclose(fp);
		if (write_it && !(fp=fopen(bak,"rb"))) {
			if (!(fp=fopen(bak,"wb")) || fwrite(c,1,len,fp)!=(size_t)len) { perror(bak); return 1; }
		}
		if (write_it) fclose(fp);
		for (i=1; i<n; i++) {
			if (c[i].used==USE_EMPTY || (c[i].flags&CF_PLAYER)) continue;
			for (k=0; k<LOOKS; k++) if (looks[k].temp==(f ? c[i].temp : i)) break;
			if (k==LOOKS) continue;
			if (strcmp(c[i].name,looks[k].name) || (c[i].sprite!=looks[k].old && c[i].sprite!=looks[k].sprite)) {
				fprintf(stderr,"%s %d is %s with picture %d, not what was expected: stopped\n",files[f],i,c[i].name,c[i].sprite); return 1;
			}
			if (c[i].sprite==looks[k].sprite) continue;
			c[i].sprite=looks[k].sprite; done++;
			if (looks[k].sprite==40912) c[i].flags&=~CF_SIMPLE;
			if (looks[k].desc) { memset(c[i].description,0,sizeof(c[i].description)); strncpy(c[i].description,looks[k].desc,sizeof(c[i].description)-1); }
		}
		printf("%-10s %d creatures\n",files[f],done); total+=done;
		if (write_it && done && (!(fp=fopen(path,"wb")) || fwrite(c,1,len,fp)!=(size_t)len || fclose(fp))) { perror(path); return 1; }
		free(c);
	}
	printf(!total ? "nothing to change\n" : write_it ? "written\n" : "look-only: nothing written\n");
	return 0;
}
