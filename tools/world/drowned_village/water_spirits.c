/* water_spirits.c -- the Flooded Chapel's Sea Golems become water spirits (Cody, Dec 29).
 *
 *   gcc -I server -o water_spirits tools/world/drowned_village/water_spirits.c
 *   ./water_spirits <.dat folder>            lists what would change
 *   ./water_spirits <.dat folder> --write    writes it (the old files kept as <file>.bak-water-spirits beside the folder)
 *
 * Run on a stopped game's world (stop-send, then update-world), never on a running server's files; after new_looks.c.
 * Templates 2195-2199 (picture 40909) and 2200, who has the silver net (40910), every NPC made from them, Joss's words, the
 * first kills' names and the area clear's label. Clears go by template number, so nobody loses anything. First kill 168
 * is shared with the original game's own Sea Golems, which keep it; the spirits get a first kill of their own (the next free
 * number in npctalk.dat). Twice changes nothing. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gendefs.h"
#include "data.h"

#define FIRST 2195
#define NET_BEARER 2200
#define SHARED_CLASS 168
#define SPIRIT_NAME "Water Spirit"
#define BEARER_NAME "Tide Sentinel"
#define GOLEM_SPRITE 51000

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
	snprintf(path,sizeof(path),"%s/%s",dir,file); snprintf(bak,sizeof(bak),"%s/../%s.bak-water-spirits",dir,file);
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

static int spirit_class;

/* the first-kill number that npctalk.dat gives the spirits, or the next free one */
static void find_class(void)
{
	int n,nr,last=0; char *text=load("npctalk.dat",0,&n),*p,name[80];
	for (p=text; p; p=strchr(p,'\n') ? strchr(p,'\n')+1 : NULL) {
		if (sscanf(p,"fk %d %79[^\r\n]",&nr,name)!=2) continue;
		if (nr>last) last=nr;
		if (!strcmp(name,SPIRIT_NAME)) spirit_class=nr;
	}
	if (!spirit_class) spirit_class=last+1;
	free(text);
}

static void people(const char *file,int is_template)
{
	int n,i,t,k,a=0,b=0; struct character *c=load(file,sizeof(*c),&n);
	for (i=1; i<n; i++) {
		if (c[i].used==USE_EMPTY || (c[i].flags&CF_PLAYER)) continue;
		t=is_template ? i : c[i].temp; k=0;
		if (t>=FIRST && t<=NET_BEARER) {
			int bearer=t==NET_BEARER,sprite=bearer ? 40910 : 40909;
			if (c[i].sprite!=GOLEM_SPRITE && c[i].sprite!=sprite) { fprintf(stderr,"%s %d is %s with picture %d: stopped\n",file,i,c[i].name,c[i].sprite); exit(1); }
			k+=put(c[i].name,sizeof(c[i].name),bearer ? BEARER_NAME : SPIRIT_NAME);
			k+=put(c[i].reference,sizeof(c[i].reference),bearer ? "the Tide Sentinel" : "the water spirit");
			k+=put(c[i].description,sizeof(c[i].description),bearer ?
				"A drowned knight's armour with nobody in it, only the sea. It holds a trident, and a net of silver thread is wound around its arm." :
				"A woman's shape made of nothing but water, her hair adrift, her eyes two cold lights. She came in with the tide and never left.");
			if (c[i].sprite!=sprite) { c[i].sprite=sprite; k++; }
		}
		if (t>=FIRST && t<NET_BEARER && c[i].class==SHARED_CLASS) { c[i].class=spirit_class; k++; }
		a+=k!=0;
		for (k=0; k<10; k++) b+=swap(c[i].text[k],sizeof(c[i].text[k]),"The Sea Golem in the drowned village's flooded chapel","The " BEARER_NAME " in the drowned village's flooded chapel");
	}
	printf("%-12s %d creatures, %d lines of speech\n",file,a,b); changed+=a+b;
	if (a+b) save(file,c,(size_t)n*sizeof(*c));
	free(c);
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
	static char new_line[160];
	const char *talk[][2]={{"\nfk 169 Sea Golem Sentinel\n",new_line},{"\nclearlabel 19 Sea Golems\n","\nclearlabel 19 " SPIRIT_NAME "s\n"},
		{"the Sea Golem in the drowned village's flooded chapel","the " BEARER_NAME " in the drowned village's flooded chapel"},{0,0}};
	write_it=argc==3 && !strcmp(argv[2],"--write");
	if (argc<2 || (argc>2 && !write_it)) { fprintf(stderr,"water_spirits <.dat folder> [--write]\n"); return 1; }
	dir=argv[1];
	find_class(); snprintf(new_line,sizeof(new_line),"\nfk 169 " BEARER_NAME "\nfk %d " SPIRIT_NAME "\n",spirit_class);
	people("tchar.dat",1); people("char.dat",0); lines("npctalk.dat",talk);
	printf(!changed ? "nothing to change\n" : write_it ? "written\n" : "look-only: nothing written\n");
	return 0;
}
