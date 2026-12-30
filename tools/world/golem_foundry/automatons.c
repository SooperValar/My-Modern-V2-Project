/* automatons.c -- the Golem Foundry's Iron Golems become Automatons (Cody, Dec 29), in three looks.
 *
 *   gcc -I server -o automatons tools/world/golem_foundry/automatons.c
 *   ./automatons <.dat folder>            lists what would change
 *   ./automatons <.dat folder> --write    writes it (the old files kept as <file>.bak-automatons beside the folder)
 *
 * With them (Cody: "names ok"): Golem Core -> Automaton Core (item, Brann's words), Golem Foundry -> Automaton Foundry
 * (zone and its area clear), Golem Forgemaster -> Forgemaster (the client shows 15 letters of a name).
 *
 * Run on a stopped game's world (stop-send, then update-world), never on a running server's files.
 * Templates 2293-2314 (pictures 55000; hammer 40900; unfinished, 40901, in the hall only) and every NPC made from them.
 * Kills, first kills and area clears go by number, so nobody loses anything. The Brass Colossus keeps its
 * name. Running it twice changes nothing. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gendefs.h"
#include "data.h"

#define FIRST 2293
#define LAST 2314
#define FORGEMASTER 2315
#define OLD_SPRITE 55000
#define HAMMER 40900
#define UNFINISHED 40901
#define CORE_SPRITE 44542

static const char look[LAST-FIRST+1]="phpphpphphppuhpuupuhpu";	/* 0-9 the yard, 10-21 the hall */
static int write_it,changed;
static const char *dir;

static void *load(const char *file,size_t size,int *count)
{
	char path[512]; FILE *f; long len; void *all;
	snprintf(path,sizeof(path),"%s/%s",dir,file);
	if (!(f=fopen(path,"rb"))) { perror(path); exit(1); }
	fseek(f,0,SEEK_END); len=ftell(f); rewind(f);
	if (size && len%size) { fprintf(stderr,"%s: not whole records\n",path); exit(1); }
	all=calloc(1,len+1);
	if (fread(all,1,len,f)!=(size_t)len) { perror(path); exit(1); }
	fclose(f); *count=size ? len/size : len;
	return all;
}

static void save(const char *file,const void *all,size_t len)
{
	char path[512],bak[560]; FILE *f;
	if (!write_it) return;
	snprintf(path,sizeof(path),"%s/%s",dir,file); snprintf(bak,sizeof(bak),"%s/../%s.bak-automatons",dir,file);
	if (!(f=fopen(bak,"rb"))) {					/* the first run's backup is the true one */
		int n; void *old=load(file,0,&n);
		if (!(f=fopen(bak,"wb")) || fwrite(old,1,n,f)!=(size_t)n) { perror(bak); exit(1); }
		free(old);
	}
	if (fclose(f)) { perror(bak); exit(1); }
	if (!(f=fopen(path,"wb")) || fwrite(all,1,len,f)!=len || fclose(f)) { perror(path); exit(1); }
}

static int put(char *to,size_t room,const char *text)
{
	if (strlen(text)>=room) { fprintf(stderr,"too long: %s\n",text); exit(1); }
	if (!strcmp(to,text)) return 0;
	memset(to,0,room); strcpy(to,text); return 1;
}

/* old -> new inside a fixed field */
static int swap(char *field,size_t room,const char *old,const char *new)
{
	char buf[1024],*p=strstr(field,old);
	if (!p) return 0;
	snprintf(buf,sizeof(buf),"%.*s%s%s",(int)(p-field),field,new,p+strlen(old));
	return put(field,room,buf);
}

static int dress(struct character *c,int t)
{
	static const char *desc[3]={
		"A clockwork man of dark iron and brass, a fire behind the door in its chest. It still tends the forges - and breaks whatever comes in.",
		"A clockwork man in copper plates, a smith's hammer in its fist. It beat iron here once. Now it beats whatever comes in.",
		"A clockwork man of rough black iron, never finished. One arm still glows from the mould. It left the casting floor all the same."};
	int k=look[t-FIRST]=='h' ? 1 : look[t-FIRST]=='u' ? 2 : 0,s=k==1 ? HAMMER : k==2 ? UNFINISHED : OLD_SPRITE,n=0;
	n+=put(c->name,sizeof(c->name),"Automaton");
	n+=put(c->reference,sizeof(c->reference),"the automaton");
	n+=put(c->description,sizeof(c->description),desc[k]);
	if (c->sprite!=s) { c->sprite=s; n++; }
	return n;
}

static void people(const char *file,int is_template)
{
	int n,i,t,k,a=0,b=0; struct character *c=load(file,sizeof(*c),&n);
	for (i=1; i<n; i++) {
		if (c[i].used==USE_EMPTY || (c[i].flags&CF_PLAYER)) continue;
		t=is_template ? i : c[i].temp;
		if (t>=FIRST && t<=LAST) {
			if (strcmp(c[i].name,"Iron Golem") && strcmp(c[i].name,"Automaton")) { fprintf(stderr,"%s %d is %s, not an Iron Golem: stopped\n",file,i,c[i].name); exit(1); }
			a+=dress(c+i,t)!=0;
		}
		if (t==FORGEMASTER) {
			if (strcmp(c[i].name,"Golem Forgemaster") && strcmp(c[i].name,"Forgemaster")) { fprintf(stderr,"%s %d is %s, not the Forgemaster: stopped\n",file,i,c[i].name); exit(1); }
			k=put(c[i].name,sizeof(c[i].name),"Forgemaster"); k+=put(c[i].reference,sizeof(c[i].reference),"the Forgemaster");
			k+=swap(c[i].description,sizeof(c[i].description),"an iron golem glowing","an automaton glowing"); a+=k!=0;
		}
		for (k=0; k<10; k++) b+=swap(c[i].text[k],sizeof(c[i].text[k]),"Golem Cores","Automaton Cores");
	}
	printf("%-12s %d creatures, %d lines of speech\n",file,a,b); changed+=a+b;
	if (a+b) save(file,c,(size_t)n*sizeof(*c));
	free(c);
}

static void things(const char *file)
{
	int n,i,a=0; struct item *it=load(file,sizeof(*it),&n);
	for (i=1; i<n; i++) {
		if (it[i].used==USE_EMPTY || strcmp(it[i].name,"Golem Core") || it[i].sprite[0]!=CORE_SPRITE) continue;
		put(it[i].name,sizeof(it[i].name),"Automaton Core"); put(it[i].reference,sizeof(it[i].reference),"automaton core");
		swap(it[i].description,sizeof(it[i].description),"a foundry golem","a foundry automaton"); a++;
	}
	printf("%-12s %d cores\n",file,a); changed+=a;
	if (a) save(file,it,(size_t)n*sizeof(*it));
	free(it);
}

static void lines(const char *file,const char *(*pair)[2])
{
	int n,a=0; char *text=load(file,0,&n);
	for (; (*pair)[0]; pair++) {
		char *p=strstr(text,(*pair)[0]),*new;
		if (!p) continue;
		new=malloc(strlen(text)+strlen((*pair)[1])+1);
		sprintf(new,"%.*s%s%s",(int)(p-text),text,(*pair)[1],p+strlen((*pair)[0]));
		free(text); text=new; a++;
	}
	printf("%-12s %d lines\n",file,a); changed+=a;
	if (a) save(file,text,strlen(text));
	free(text);
}

int main(int argc,char **argv)
{
	int i;
	const char *talk[][2]={{"\nfk 179 Iron Golem\n","\nfk 179 Automaton\n"},{"\nfk 180 Golem Forgemaster\n","\nfk 180 Forgemaster\n"},{"\nclearlabel 17 Iron Golems\n","\nclearlabel 17 Automatons\n"},{" 1 Golem Foundry\n"," 1 Automaton Foundry\n"},{0,0}};
	const char *zone[][2]={{" 1 Golem Foundry\n"," 1 Automaton Foundry\n"},{0,0}};
	for (i=2; i<argc; i++) {
		if (!strcmp(argv[i],"--write")) write_it=1; else argc=0;
	}
	if (argc<2) { fprintf(stderr,"automatons <.dat folder> [--write]\n"); return 1; }
	dir=argv[1];
	people("tchar.dat",1); people("char.dat",0); lines("npctalk.dat",talk); lines("zones.dat",zone);
	things("titem.dat"); things("item.dat");
	printf(!changed ? "nothing to change\n" : write_it ? "written\n" : "look-only: nothing written\n");
	return 0;
}
