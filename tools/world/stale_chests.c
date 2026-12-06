/* stale_chests.c -- npctalk.dat "chest x y" blocks whose tile holds no chest (an item with driver 75).
 *
 *   gcc -I server -o stale_chests tools/world/stale_chests.c
 *   ./stale_chests <.dat folder>           lists them
 *   ./stale_chests <.dat folder> --write   writes npctalk.dat without them (the old one kept as npctalk.dat.bak)
 *
 * Run on a stopped game's world (stop-send, then update-world), never on a running server's files.
 * Dec 6: 14 such blocks (8 by the temple at 523-527,497-500, and 558-560,917-921, 570,786, 579,812, 588,758):
 * reward lines for chests that were never placed or were taken away.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gendefs.h"
#include "data.h"

static struct item *items;
static int nitems;

static int has_chest(int x, int y)
{
	for (int i = 0; i < nitems; i++)
		if (items[i].used && items[i].x == x && items[i].y == y && items[i].driver == 75) return 1;
	return 0;
}

int main(int argc, char **argv)
{
	char path[512], line[4096];
	int write = argc > 2 && !strcmp(argv[2], "--write"), x, y, dropping = 0, dropped = 0, kept = 0;

	if (argc < 2) { fprintf(stderr, "stale_chests <.dat folder> [--write]\n"); return 1; }
	snprintf(path, sizeof(path), "%s/item.dat", argv[1]);
	FILE *f = fopen(path, "rb");
	if (!f) { perror(path); return 1; }
	fseek(f, 0, SEEK_END);
	long size = ftell(f);
	fseek(f, 0, SEEK_SET);
	items = calloc(size / sizeof(struct item) + 1, sizeof(struct item));
	nitems = fread(items, sizeof(struct item), size / sizeof(struct item), f);
	fclose(f);

	snprintf(path, sizeof(path), "%s/npctalk.dat", argv[1]);
	FILE *in = fopen(path, "r");
	if (!in) { perror(path); return 1; }
	char tmp[600];
	snprintf(tmp, sizeof(tmp), "%s.new", path);
	FILE *out = write ? fopen(tmp, "w") : NULL;

	while (fgets(line, sizeof(line), in)) {
		if (sscanf(line, "chest %d %d", &x, &y) == 2) {
			if (has_chest(x, y)) { kept++; dropping = 0; }
			else { dropped++; dropping = 1; printf("no chest at %d,%d: block dropped\n", x, y); }
		}
		if (dropping) {
			if (!strncmp(line, "end", 3)) dropping = 2;	// drop the "end" too, and one blank line after it
			else if (dropping == 2) { dropping = 0; if (line[0] == '\n' || line[0] == '\r') continue; }
			if (dropping) continue;
		}
		if (out) fputs(line, out);
	}
	fclose(in);
	printf("%d chest blocks kept, %d dropped\n", kept, dropped);
	if (out) {
		fclose(out);
		char bak[600];
		snprintf(bak, sizeof(bak), "%s.bak", path);
		rename(path, bak);
		rename(tmp, path);
		printf("wrote %s (old: %s)\n", path, bak);
	}
	return 0;
}
