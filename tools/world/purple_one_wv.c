/* purple_one_wv.c -- the Purple One's weapons give +5 WV over the plain weapon, like Skua's (they were +4).
 * Four of them were named "Purple's ... Two-Handed Sword" (Bronze, Golden, Crystal, Titanium; templates 582, 584-586):
 * they get "Purple One's" in their name and reference first, so they are found like the others.
 *
 *   gcc -I server -o purple_one_wv tools/world/purple_one_wv.c
 *   ./purple_one_wv <.dat folder>           lists what would change
 *   ./purple_one_wv <.dat folder> --write   writes titem.dat and item.dat (the old ones kept as *.bak)
 *
 * Run on a stopped game's world (stop-send, then update-world), never on a running server's files.
 * Skua's and the Purple One's weapons are a pair (the same protection when used: armor and Resistance +20), and the
 * Help window says both give +5; the templates gave the Purple One's +4. A template "Purple One's <weapon>" is raised
 * to the plain <weapon>'s WV + 5; every item made from it gets the same raise. Running it twice changes nothing.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gendefs.h"
#include "data.h"

#define PREFIX "Purple One's "
#define GOD_BONUS 5
#define MISSPELT "Purple's "

static struct item *load(const char *dir, const char *file, int *count)
{
	char path[512];
	snprintf(path, sizeof(path), "%s/%s", dir, file);
	FILE *f = fopen(path, "rb");
	if (!f) { perror(path); exit(1); }
	fseek(f, 0, SEEK_END);
	long size = ftell(f);
	fseek(f, 0, SEEK_SET);
	struct item *all = malloc(size);
	*count = fread(all, sizeof(struct item), size / sizeof(struct item), f);
	fclose(f);
	if ((long)*count * (long)sizeof(struct item) != size) { fprintf(stderr, "%s: size is not whole items\n", path); exit(1); }
	return all;
}

/* "Purple's X" -> "Purple One's X" in a 40-byte name or reference */
static int respell(char *text)
{
	char fixed[40];
	if (strncmp(text, MISSPELT, strlen(MISSPELT))) return 0;
	if (snprintf(fixed, sizeof(fixed), "%s%s", PREFIX, text + strlen(MISSPELT)) >= (int)sizeof(fixed)) return 0;
	strcpy(text, fixed);
	return 1;
}

static void save(const char *dir, const char *file, struct item *all, int count)
{
	char path[512], bak[520];
	snprintf(path, sizeof(path), "%s/%s", dir, file);
	snprintf(bak, sizeof(bak), "%s.bak", path);
	if (rename(path, bak)) { perror(bak); exit(1); }
	FILE *f = fopen(path, "wb");
	if (!f || fwrite(all, sizeof(struct item), count, f) != (size_t)count || fclose(f)) { perror(path); exit(1); }
}

int main(int argc, char **argv)
{
	int write = argc > 2 && !strcmp(argv[2], "--write"), ntemp, nitem, changed = 0, copies = 0, renamed = 0;
	static int raise[MAXTITEM];

	if (argc < 2) { fprintf(stderr, "purple_one_wv <.dat folder> [--write]\n"); return 1; }
	struct item *temp = load(argv[1], "titem.dat", &ntemp);
	struct item *item = load(argv[1], "item.dat", &nitem);

	for (int t = 1; t < ntemp && t < MAXTITEM; t++) {
		if (temp[t].used == USE_EMPTY || !temp[t].weapon[0]) continue;
		char was[40];
		strcpy(was, temp[t].name);
		if (respell(temp[t].name)) {
			respell(temp[t].reference);
			printf("%4d %s -> %s\n", t, was, temp[t].name);
			renamed++;
		}
	}
	for (int i = 1; i < nitem; i++)
		if (item[i].used != USE_EMPTY && item[i].weapon[0] && respell(item[i].name)) {
			respell(item[i].reference);
			printf("  item %d renamed to %s\n", i, item[i].name);
			copies++;
		}
	for (int t = 1; t < ntemp && t < MAXTITEM; t++) {
		if (temp[t].used == USE_EMPTY || strncmp(temp[t].name, PREFIX, strlen(PREFIX)) || !temp[t].weapon[0]) continue;
		const char *plain = temp[t].name + strlen(PREFIX);
		int base = 0;
		for (int b = 1; b < ntemp && !base; b++)
			if (temp[b].used != USE_EMPTY && temp[b].weapon[0] && !strcmp(temp[b].name, plain)) base = b;
		if (!base) { printf("%4d %s: no plain \"%s\", left alone\n", t, temp[t].name, plain); continue; }
		int want = temp[base].weapon[0] + GOD_BONUS;
		if (temp[t].weapon[0] == want) continue;
		raise[t] = want - temp[t].weapon[0];
		printf("%4d %-36s WV %2d -> %2d (plain %s %d)\n", t, temp[t].name, temp[t].weapon[0], want, plain,
		       temp[base].weapon[0]);
		temp[t].weapon[0] = want;
		changed++;
	}
	for (int i = 1; i < nitem; i++) {
		if (item[i].used == USE_EMPTY || item[i].temp >= MAXTITEM || !raise[item[i].temp]) continue;
		printf("  item %d %s (carried by %d, at %d,%d): WV %d -> %d\n", i, item[i].name, item[i].carried, item[i].x,
		       item[i].y, item[i].weapon[0], item[i].weapon[0] + raise[item[i].temp]);
		item[i].weapon[0] += raise[item[i].temp];
		copies++;
	}
	printf("%d renamed, %d templates raised, %d items in the world%s\n", renamed, changed, copies, write ? ", written" : " (nothing written; --write)");
	if (write && (changed || renamed)) {
		save(argv[1], "titem.dat", temp, ntemp);
		if (copies) save(argv[1], "item.dat", item, nitem);
	}
	return 0;
}
