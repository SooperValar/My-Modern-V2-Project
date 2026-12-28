/* MyV2: login keys and passwords.
 *
 * .dat/auth.dat: a 16-byte header, then one 256-byte record a character number.
 *  - The login key (the .moa file) is 256 random bits; only its SHA-256 is kept.
 *  - A password is the player's choice (Cody, Dec 27): without one the key alone lets in. It is kept as an Argon2id
 *    hash (libsodium's crypto_pwhash_str); none = empty.
 *  - A character without a record can't log in: the editor's reset gives it a new key and no password.
 * Argon2id is slow on purpose, so one worker thread does it and the game goes on meanwhile. The thread touches nothing
 * but its own job. The key is checked first (fast): a stranger without the .moa file never gets as far as Argon2id. */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <signal.h>
#include <dirent.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sodium.h>

#include "server.h"
#include "auth.h"

#define AUTH_FILE	DATDIR"/auth.dat"
#define AUTH_MAGIC	"MYV2AUT1"
#define AUTH_HEAD	16
#define AUTH_SIZE	(AUTH_HEAD+(size_t)MAXCHARS*sizeof(struct authrec))

#define AF_USED		1

struct authrec {
	unsigned int flags;
	unsigned char key[crypto_hash_sha256_BYTES];
	char pw[crypto_pwhash_STRBYTES];
	unsigned char spare[256-4-crypto_hash_sha256_BYTES-crypto_pwhash_STRBYTES];
};

static unsigned char *authmap;
#define REC(cn) ((struct authrec *)(authmap+AUTH_HEAD)+(cn))

/* ---- the file ---- */

int auth_load(void)
{
	int handle;
	struct stat st;

	if (sizeof(struct authrec)!=256 || sodium_init()<0) return -1;
	handle=open(AUTH_FILE,O_RDWR|O_CREAT,0600);
	if (handle==-1) return -1;
	if (fstat(handle,&st)) { close(handle); return -1; }
	if (st.st_size!=0 && st.st_size!=(off_t)AUTH_SIZE) { xlog("auth.dat has the wrong size"); close(handle); return -1; }
	if (st.st_size==0 && (pwrite(handle,AUTH_MAGIC,8,0)!=8 || ftruncate(handle,AUTH_SIZE))) { close(handle); return -1; }
	fchmod(handle,0600);
	authmap=mmap(NULL,AUTH_SIZE,PROT_READ|PROT_WRITE,MAP_SHARED,handle,0);
	close(handle);
	if (authmap==(void*)-1) { authmap=NULL; return -1; }
	if (memcmp(authmap,AUTH_MAGIC,8)) { xlog("auth.dat is damaged"); return -1; }
	return 0;
}

static void auth_sync(void)
{
	if (msync(authmap,AUTH_SIZE,MS_SYNC)) xlog("ERROR: msync(auth) %s",strerror(errno));
}

void auth_unload(void)
{
	if (!authmap) return;
	auth_sync();
	munmap(authmap,AUTH_SIZE);
	authmap=NULL;
}

int auth_has(int cn)
{
	return cn>0 && cn<MAXCHARS && (REC(cn)->flags&AF_USED);
}

void auth_clear(int cn)		// a slot gets a new owner, or its character is deleted
{
	if (cn<1 || cn>=MAXCHARS || !authmap || !REC(cn)->flags) return;
	memset(REC(cn),0,sizeof(struct authrec));
	auth_sync();
}

static void auth_store(int cn,unsigned char *key,char *pwhash)	// pwhash NULL = no password
{
	struct authrec *r=REC(cn);

	if (key) crypto_hash_sha256(r->key,key,AUTH_KEYLEN);
	memset(r->pw,0,sizeof(r->pw));
	if (pwhash) memcpy(r->pw,pwhash,sizeof(r->pw));
	r->flags=AF_USED;
	memset(ch[cn].passwd,0,sizeof(ch[cn].passwd));
	if (r->pw[0]) ch[cn].flags|=CF_PASSWD; else ch[cn].flags&=~CF_PASSWD;
	auth_sync();
}

/* ---- waiting after wrong tries: 1, 2, 4 ... 60 seconds, for one address and one character together, so nobody can
 * keep the real player out from somewhere else ---- */

#define WAITS		1024
#define WAIT_MAX	60
#define WAIT_FORGET	900	// seconds without a wrong try
#define MS		1000LL

static struct wait { unsigned int addr; int cn,fails; long long last; } waits[WAITS];

static long long now_ms(void)	// whole seconds would cut a wait short by up to one; a changed clock must not matter
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC,&t);
	return t.tv_sec*MS+t.tv_nsec/1000000;
}

static struct wait *wait_find(unsigned int addr,int cn)
{
	int n;
	long long now=now_ms();

	for (n=0; n<WAITS; n++)
		if (waits[n].fails && waits[n].addr==addr && waits[n].cn==cn) {
			if (now-waits[n].last>WAIT_FORGET*MS) waits[n].fails=0;
			return waits[n].fails ? &waits[n] : NULL;
		}
	return NULL;
}

static int wait_left(unsigned int addr,int cn)
{
	struct wait *w=wait_find(addr,cn);
	int len;
	long long left;

	if (!w) return 0;
	len=w->fails>6 ? WAIT_MAX : 1<<(w->fails-1);
	left=w->last+len*MS-now_ms();
	return left>0 ? (left+MS-1)/MS : 0;	// rounded up
}

static int wait_wrong(unsigned int addr,int cn)	// returns the seconds to wait now
{
	struct wait *w=wait_find(addr,cn);
	int n;

	if (!w) {
		for (w=&waits[0],n=0; n<WAITS; n++) {
			if (!waits[n].fails) { w=&waits[n]; break; }
			if (waits[n].last<w->last) w=&waits[n];
		}
		w->addr=addr; w->cn=cn; w->fails=0;
	}
	if (w->fails<100) w->fails++;
	w->last=now_ms();
	return wait_left(addr,cn);
}

/* ---- the worker thread ---- */

#define JOBS		16

#define JS_FREE		0
#define JS_WAITING	1	// for the worker
#define JS_DONE		2	// for auth_poll()

#define JR_OK		0
#define JR_WRONG	1
#define JR_ERROR	2

struct job {
	int state,order;
	int nr,conn,cn,new;
	unsigned int addr;
	int remove;				// the player wants no password any more
	int result;
	char pw[AUTH_PWMAX+1],newpw[AUTH_PWMAX+1];
	unsigned char key[crypto_hash_sha256_BYTES];	// the character's record when the job began
	char stored[crypto_pwhash_STRBYTES];	// what is checked against, "" = it has no password
	char made[crypto_pwhash_STRBYTES];	// the hash to store, "" = none
};

static struct job jobs[JOBS];
static int job_order;
static pthread_mutex_t job_lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t job_ready=PTHREAD_COND_INITIALIZER;

static int make_hash(char *out,const char *pw)
{
	return crypto_pwhash_str(out,pw,strlen(pw),crypto_pwhash_OPSLIMIT_INTERACTIVE,crypto_pwhash_MEMLIMIT_INTERACTIVE);
}

static void job_run(struct job *j)
{
	const char *hash=NULL;

	j->result=JR_OK;
	if (j->new) hash=j->pw;
	else {
		if (j->stored[0] && crypto_pwhash_str_verify(j->stored,j->pw,strlen(j->pw))) { j->result=JR_WRONG; return; }
		if (j->newpw[0]) hash=j->newpw;
	}
	if (hash && make_hash(j->made,hash)) j->result=JR_ERROR;
}

static void *auth_worker(void *dummy)
{
	int n,best;
	struct job j;

	for (;;) {
		pthread_mutex_lock(&job_lock);
		for (;;) {
			for (best=-1,n=0; n<JOBS; n++)
				if (jobs[n].state==JS_WAITING && (best==-1 || jobs[n].order-jobs[best].order<0)) best=n;
			if (best!=-1) break;
			pthread_cond_wait(&job_ready,&job_lock);
		}
		j=jobs[best];
		pthread_mutex_unlock(&job_lock);

		job_run(&j);

		pthread_mutex_lock(&job_lock);
		sodium_memzero(j.pw,sizeof(j.pw)); sodium_memzero(j.newpw,sizeof(j.newpw));
		j.state=JS_DONE;
		jobs[best]=j;
		pthread_mutex_unlock(&job_lock);
		sodium_memzero(&j,sizeof(j));
	}
	return NULL;
}

void auth_start(void)
{
	pthread_t t;
	sigset_t all,old;

	sigfillset(&all);		// signals stay with the game's own thread
	pthread_sigmask(SIG_BLOCK,&all,&old);
	if (pthread_create(&t,NULL,auth_worker,NULL)) { xlog("no login thread"); exit(1); }
	pthread_sigmask(SIG_SETMASK,&old,NULL);
	pthread_detach(t);
}

/* ---- logging in ---- */

static void auth_refuse(int nr,int reason,int secs)
{
	sodium_memzero(player[nr].authbuf,sizeof(player[nr].authbuf));
	player[nr].auth=AUTH_REFUSED;
	player[nr].exit_info=secs;
	plr_logout(0,nr,reason);
}

void auth_player_reset(int nr)	// a new connection in this place
{
	static int conn=0;

	player[nr].conn=++conn;		// a job for the connection before it is thrown away
	player[nr].auth=AUTH_REFUSED;
	player[nr].auth_parts=0;
	player[nr].auth_new[0]=0;
	player[nr].exit_info=0;
	sodium_memzero(player[nr].authbuf,sizeof(player[nr].authbuf));
}

void auth_packet(int nr)
{
	int part=player[nr].inbuf[1];

	if (player[nr].state==ST_CONNECT && part<AUTH_PARTS) {
		memcpy(player[nr].authbuf+part*14,player[nr].inbuf+2,14);
		player[nr].auth_parts|=1<<part;
	}
	sodium_memzero(player[nr].inbuf,16);
}

/* plr_login / plr_newlogin ask this first. 1 = go on; 0 = not (yet): the worker is busy with it or it was refused */
int auth_login(int nr,int new)
{
	unsigned char *b=player[nr].authbuf,hash[crypto_hash_sha256_BYTES];
	int n,free=-1,cn=player[nr].usnr,pwlen=b[1],newlen=b[2],left,remove=0;
	struct job *j;

	if (player[nr].auth==AUTH_OK) return 1;
	if (player[nr].auth==AUTH_CHECKING) return 0;
	if (newlen==AUTH_NOPASS) { remove=!new; newlen=0; }

	if (player[nr].auth_parts!=(1<<AUTH_PARTS)-1 || b[0]!=1 || pwlen>AUTH_PWMAX || newlen>AUTH_PWMAX
	    || memchr(b+35,0,pwlen) || memchr(b+99,0,newlen)) {
		plog(nr,"Login denied (no login data)");
		auth_refuse(nr,LO_PARAMS,0);
		return 0;
	}
	if (new ? (pwlen && pwlen<AUTH_PWMIN) : (newlen && newlen<AUTH_PWMIN)) {
		plog(nr,"Login denied (password too short)");
		auth_refuse(nr,LO_PWLENGTH,0);
		return 0;
	}
	if (new) {
		cn=0;
		if (!pwlen) { player[nr].auth=AUTH_OK; goto done; }	// no password
	} else {
		if ((left=wait_left(player[nr].addr,cn))) {
			plog(nr,"Login as %d denied (has to wait %d seconds)",cn,left);
			auth_refuse(nr,LO_WAIT,left);
			return 0;
		}
		crypto_hash_sha256(hash,b+3,AUTH_KEYLEN);
		if (!auth_has(cn) || ch[cn].used==USE_EMPTY || !(ch[cn].flags&CF_PLAYER) || sodium_memcmp(hash,REC(cn)->key,sizeof(hash))) {
			plog(nr,"Login as %d denied (key)",cn);
			auth_refuse(nr,LO_PASSWORD,wait_wrong(player[nr].addr,cn));
			return 0;
		}
		if (!REC(cn)->pw[0] && !newlen) { player[nr].auth=AUTH_OK; goto done; }	// it has no password: the key is enough
	}

	pthread_mutex_lock(&job_lock);
	for (n=0; n<JOBS; n++) {
		if (jobs[n].state==JS_FREE) { if (free==-1) free=n; continue; }
		// one try at a time for an address and character, or several at once would get around the wait
		if (!new && jobs[n].cn==cn && jobs[n].addr==player[nr].addr) break;
	}
	if (n<JOBS || free==-1) {
		pthread_mutex_unlock(&job_lock);
		plog(nr,"Login denied (%s)",n<JOBS ? "another try is being checked" : "too many logins at once");
		auth_refuse(nr,LO_WAIT,2);
		return 0;
	}
	j=&jobs[free];
	memset(j,0,sizeof(*j));
	j->nr=nr; j->conn=player[nr].conn; j->addr=player[nr].addr; j->cn=cn; j->new=new;
	memcpy(j->pw,b+35,pwlen); memcpy(j->newpw,b+99,newlen);
	if (!new) { memcpy(j->key,REC(cn)->key,sizeof(j->key)); memcpy(j->stored,REC(cn)->pw,sizeof(j->stored)); j->remove=remove; }
	j->order=++job_order;
	j->state=JS_WAITING;
	pthread_cond_signal(&job_ready);
	pthread_mutex_unlock(&job_lock);

	player[nr].auth=AUTH_CHECKING;
done:
	sodium_memzero(player[nr].authbuf,sizeof(player[nr].authbuf));
	return player[nr].auth==AUTH_OK;
}

static void auth_done(struct job *j)
{
	int nr=j->nr,cn=j->cn;

	// a wrong try counts even if its connection is gone already, or hanging up early would get around the wait
	if (!player[nr].sock || player[nr].conn!=j->conn || player[nr].auth!=AUTH_CHECKING) {
		if (!j->new && j->result==JR_WRONG) wait_wrong(j->addr,cn);
		return;
	}
	if (!j->new && (!auth_has(cn) || memcmp(REC(cn)->key,j->key,sizeof(j->key)) || memcmp(REC(cn)->pw,j->stored,sizeof(j->stored)))) {	// reset or deleted meanwhile
		plog(nr,"Login as %d denied (changed while checking)",cn);
		auth_refuse(nr,LO_PASSWORD,0);
		return;
	}
	switch (j->result) {
		case JR_OK:
			if (j->new) memcpy(player[nr].auth_new,j->made,sizeof(j->made));
			else if (j->made[0]) {
				auth_store(cn,NULL,j->made);
				plog(nr,"%s (%d) has a new password",ch[cn].name,cn);
			} else if (j->remove) {
				auth_store(cn,NULL,NULL);
				plog(nr,"%s (%d) has no password any more",ch[cn].name,cn);
			}
			player[nr].auth=AUTH_OK;
			return;
		case JR_WRONG:
			plog(nr,"Login as %s denied (password)",ch[cn].name);
			auth_refuse(nr,LO_PASSWORD,wait_wrong(player[nr].addr,cn));
			return;
		default:
			plog(nr,"Login failed: no memory to check the password");
			auth_refuse(nr,LO_FAILURE,0);
	}
}

void auth_poll(void)		// once a tick: what the worker has finished
{
	int n;
	struct job j;

	for (n=0; n<JOBS; n++) {
		pthread_mutex_lock(&job_lock);
		if (jobs[n].state!=JS_DONE) { pthread_mutex_unlock(&job_lock); continue; }
		j=jobs[n];
		sodium_memzero(&jobs[n],sizeof(jobs[n]));
		pthread_mutex_unlock(&job_lock);
		auth_done(&j);
		sodium_memzero(&j,sizeof(j));
	}
}

void auth_new_player(int nr,int cn)	// a character was just created: its key, sent to the client this one time
{
	unsigned char key[AUTH_KEYLEN+10],buf[16];
	int n;

	memset(key,0,sizeof(key));
	randombytes_buf(key,AUTH_KEYLEN);
	auth_store(cn,key,player[nr].auth_new[0] ? player[nr].auth_new : NULL);
	for (n=0; n<3; n++) {
		buf[0]=SV_KEY; buf[1]=n;
		memcpy(buf+2,key+n*14,14);
		csend(nr,buf,16);
	}
	sodium_memzero(key,sizeof(key)); sodium_memzero(buf,sizeof(buf));
	sodium_memzero(player[nr].auth_new,sizeof(player[nr].auth_new));
}

/* the editor's reset: a new key (hex, 65 bytes) and no password for an existing character. Its old .moa is dead. */
int auth_reset(int cn,char *key)
{
	unsigned char k[AUTH_KEYLEN];

	if (cn<1 || cn>=MAXCHARS || ch[cn].used==USE_EMPTY || !(ch[cn].flags&CF_PLAYER)) return 0;
	randombytes_buf(k,sizeof(k));
	auth_store(cn,k,NULL);
	sodium_bin2hex(key,65,k,sizeof(k));
	sodium_memzero(k,sizeof(k));
	xlog("AUTHRESET: %s (%d) has a new key and no password",ch[cn].name,cn);
	return 1;
}

int auth_nopass(int cn)		// a player forgot the password: the .moa alone lets in again
{
	unsigned char hash[crypto_hash_sha256_BYTES];

	if (!auth_has(cn) || ch[cn].used==USE_EMPTY || !(ch[cn].flags&CF_PLAYER)) return 0;
	memcpy(hash,REC(cn)->key,sizeof(hash));
	auth_store(cn,NULL,NULL);
	xlog("AUTHNOPASS: %s (%d) has no password any more",ch[cn].name,cn);
	return !memcmp(hash,REC(cn)->key,sizeof(hash));
}

/* "server authswitch", once, with the game stopped: every character loses its old key and plain-text password, in
 * char.dat and in the backups of deleted characters. Nobody can log in until the editor resets the character. */
int auth_switch(void)
{
	int cn,cnt=0,files=0,bad=0;
	DIR *d;
	struct dirent *e;
	struct character c;
	char fn[600],magic[8];
	FILE *f;

	for (cn=1; cn<MAXCHARS; cn++) {
		if (ch[cn].used==USE_EMPTY) continue;		// deleted slots: refused by the server, overwritten when reused
		if (ch[cn].flags&CF_PLAYER) cnt++;
		ch[cn].pass1=randombytes_random()&0x3fffffff;	// these two only tell characters apart now (char_id)
		ch[cn].pass2=randombytes_random()&0x3fffffff;
		memset(ch[cn].passwd,0,sizeof(ch[cn].passwd));
		ch[cn].flags&=~CF_PASSWD;
	}
	memset(authmap+AUTH_HEAD,0,AUTH_SIZE-AUTH_HEAD);
	auth_sync();

	if ((d=opendir(DATDIR"/mapedit-backups/deleted"))) {
		while ((e=readdir(d))) {
			if (!strstr(e->d_name,".chr")) continue;
			snprintf(fn,sizeof(fn),DATDIR"/mapedit-backups/deleted/%s",e->d_name);
			if (!(f=fopen(fn,"r+b"))) { bad++; continue; }
			if (fread(magic,8,1,f)!=1 || memcmp(magic,"MYV2CHR1",8) || fread(&c,sizeof(c),1,f)!=1) bad++;
			else {
				c.pass1=randombytes_random()&0x3fffffff; c.pass2=randombytes_random()&0x3fffffff;
				memset(c.passwd,0,sizeof(c.passwd));
				c.flags&=~CF_PASSWD;
				if (fseek(f,8,SEEK_SET) || fwrite(&c,sizeof(c),1,f)!=1) bad++; else files++;
			}
			if (fclose(f)) bad++;
		}
		closedir(d);
	}
	printf("authswitch: %d player characters locked, %d backups of deleted characters cleaned, %d problems\n",cnt,files,bad);
	return bad;
}
