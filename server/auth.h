/* MyV2: login keys and passwords (auth.c). Kept in .dat/auth.dat, hashed; char.dat holds neither. */
#define AUTH_PWMIN	8
#define AUTH_PWMAX	64
#define AUTH_KEYLEN	32

/* what the client sends before CL_LOGIN / CL_NEWLOGIN, in AUTH_PARTS packets of CL_AUTH, part number, 14 bytes:
 * format (1), password length, new password length, key (32), password (64), new password (64), padding */
#define AUTH_PARTS	12
#define AUTH_BLOB	(AUTH_PARTS*14)

#define AUTH_REFUSED	0	// player.auth: nothing checked yet
#define AUTH_CHECKING	1	// a job of the worker thread is running
#define AUTH_OK		2

int auth_load(void);
void auth_unload(void);
void auth_start(void);
void auth_packet(int nr);
int auth_login(int nr,int new);
void auth_poll(void);
void auth_new_player(int nr,int cn);
void auth_player_reset(int nr);
void auth_clear(int cn);
int auth_has(int cn);
int auth_reset(int cn,char *pass,char *key);
int auth_switch(void);
