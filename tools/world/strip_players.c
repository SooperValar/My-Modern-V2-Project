/* strip_players: make a copy of the world for test servers with every player removed.
 *
 *   strip_players <source .dat folder> <empty output folder>
 *   strip_players --check <source .dat folder> <output folder>
 *
 * The copy keeps only what is known to be safe and leaves everything else out:
 *   - char.dat: only NPCs made from a template, with the template's name, not a player, a body or anyone's follower.
 *     Every other record is blanked. Kept NPCs forget who they were fighting and get the template's texts back.
 *   - item.dat: only template items that lie on the map or are held by a kept NPC, with the template's name and texts
 *     (signs and boards that list players get their original text back).
 *   - map.dat: characters and items that were removed are taken off their tiles.
 *   - effect.dat: an effect is dropped if any of its numbers is a removed character or item.
 *   - quest.dat, clears.dat, firstkill.dat, killquests.dat, questcount.dat, wpfound.dat: the 16-byte header only
 *     (the server reads a missing row as zeros).
 *   - Copied as they are: tchar.dat, titem.dat, global.dat (counters only), npctalk.dat, merchants.dat, recipes.dat,
 *     waypoints.dat, zones.dat. Any other file (chestlog.dat, backups, editor files) is left out.
 *
 * --check proves the result: no player-like records, and none of the players' names, descriptions, passwords or login
 * keys anywhere in the output. It prints counts only, never the values.
 *
 * Build: gcc -O2 -I server -o strip_players tools/world/strip_players.c
 */

#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <sys/stat.h>
#include "server.h"

static const char *side_files[] = {"quest.dat", "clears.dat", "firstkill.dat", "killquests.dat", "questcount.dat", "wpfound.dat"};
static const char *side_magic[] = {"MYV2QST2", "MYV2CLR1", "MYV2FK01", "MYV2KQ02", "MYV2QCN1", "MYV2WPF1"};
#define SIDE_COUNT 6
#define SIDE_HEADER 16

static const char *copied_files[] = {"tchar.dat", "titem.dat", "global.dat", "npctalk.dat", "merchants.dat",
                                     "recipes.dat", "waypoints.dat", "zones.dat"};
#define COPIED_COUNT 8

static void fail(const char *fmt, const char *arg)
{
	fprintf(stderr, "strip_players: ");
	fprintf(stderr, fmt, arg);
	fprintf(stderr, "\n");
	exit(1);
}

static void *read_file(const char *dir, const char *name, size_t *size_out, int required)
{
	char path[1024];
	snprintf(path, sizeof(path), "%s/%s", dir, name);
	FILE *file = fopen(path, "rb");
	if (!file) {
		if (required) fail("cannot open %s", path);
		*size_out = 0;
		return NULL;
	}
	fseek(file, 0, SEEK_END);
	long size = ftell(file);
	fseek(file, 0, SEEK_SET);
	void *buffer = malloc(size > 0 ? size : 1);
	if (!buffer || fread(buffer, 1, size, file) != (size_t)size) fail("cannot read %s", path);
	fclose(file);
	*size_out = size;
	return buffer;
}

static void write_file(const char *dir, const char *name, const void *data, size_t size)
{
	char path[1024];
	snprintf(path, sizeof(path), "%s/%s", dir, name);
	FILE *file = fopen(path, "wb");
	if (!file || fwrite(data, 1, size, file) != size || fclose(file)) fail("cannot write %s", path);
	chmod(path, 0600);
}

static struct character *chars;
static struct character *templates;
static struct item *items;
static struct item *item_templates;
static struct map *tiles;
static struct effect *effects;
static size_t char_count, template_count, item_count, item_template_count, tile_count, effect_count;

static void load_world(const char *dir)
{
	size_t size;
	chars = read_file(dir, "char.dat", &size, 1);
	if (size % sizeof(struct character)) fail("%s/char.dat has an unexpected size", dir);
	char_count = size / sizeof(struct character);
	templates = read_file(dir, "tchar.dat", &size, 1);
	if (size % sizeof(struct character)) fail("%s/tchar.dat has an unexpected size", dir);
	template_count = size / sizeof(struct character);
	item_templates = read_file(dir, "titem.dat", &size, 1);
	if (size % sizeof(struct item)) fail("%s/titem.dat has an unexpected size", dir);
	item_template_count = size / sizeof(struct item);
	items = read_file(dir, "item.dat", &size, 1);
	if (size % sizeof(struct item)) fail("%s/item.dat has an unexpected size", dir);
	item_count = size / sizeof(struct item);
	tiles = read_file(dir, "map.dat", &size, 1);
	if (size != sizeof(struct map) * MAPX * MAPY) fail("%s/map.dat has an unexpected size", dir);
	tile_count = MAPX * MAPY;
	effects = read_file(dir, "effect.dat", &size, 1);
	if (size % sizeof(struct effect)) fail("%s/effect.dat has an unexpected size", dir);
	effect_count = size / sizeof(struct effect);
}

static int is_player_like(const struct character *character)
{
	return character->used == USE_NONACTIVE || (character->flags & (CF_PLAYER | CF_BODY | CF_USURP)) ||
	       character->player || character->passwd[0] || character->data[CHD_MASTER] ||
	       character->data[CHD_CORPSEOWNER];
}

static int is_safe_npc(const struct character *character)
{
	if (character->used != USE_ACTIVE || is_player_like(character)) return 0;
	if (character->temp == 0 || character->temp >= template_count) return 0;
	const struct character *template = &templates[character->temp];
	return template->used != USE_EMPTY && !strncmp(character->name, template->name, sizeof(character->name));
}

static int holds_item(const struct character *character, unsigned int item_number)
{
	int slot;
	for (slot = 0; slot < 40; slot++) if (character->item[slot] == item_number) return 1;
	for (slot = 0; slot < 20; slot++) if (character->item2[slot] == item_number) return 1;
	for (slot = 0; slot < 20; slot++) if (character->worn[slot] == item_number) return 1;
	for (slot = 0; slot < 20; slot++) if (character->spell[slot] == item_number) return 1;
	return character->citem == item_number;
}

static int strip(const char *source, const char *target)
{
	size_t number, slot;
	struct stat info;
	if (stat(target, &info) || !S_ISDIR(info.st_mode)) fail("%s is not a folder", target);

	load_world(source);
	unsigned char *keep_char = calloc(char_count, 1);
	unsigned char *keep_item = calloc(item_count, 1);
	unsigned char *removed_char = calloc(char_count, 1);
	unsigned char *removed_item = calloc(item_count, 1);
	size_t kept_chars = 0, kept_items = 0, dropped_effects = 0;

	for (number = 1; number < char_count; number++) keep_char[number] = is_safe_npc(&chars[number]);

	for (number = 1; number < item_count; number++) {
		const struct item *item = &items[number];
		if (item->used == USE_EMPTY || item->temp == 0 || item->temp >= item_template_count) continue;
		if (item->carried == 0) {
			size_t tile = item->x + (size_t)item->y * MAPX;
			keep_item[number] = item->x && tile < tile_count && tiles[tile].it == number;
		} else if (item->carried < char_count && keep_char[item->carried]) {
			keep_item[number] = holds_item(&chars[item->carried], number);
		}
	}

	for (number = 1; number < char_count; number++) removed_char[number] = chars[number].used != USE_EMPTY && !keep_char[number];
	for (number = 1; number < item_count; number++) removed_item[number] = items[number].used != USE_EMPTY && !keep_item[number];

	for (number = 1; number < char_count; number++) {
		struct character *character = &chars[number];
		if (!keep_char[number]) {
			memset(character, 0, sizeof(*character));
			continue;
		}
		kept_chars++;
		for (slot = 0; slot < 40; slot++) if (!keep_item[character->item[slot]]) character->item[slot] = 0;
		for (slot = 0; slot < 20; slot++) if (!keep_item[character->item2[slot]]) character->item2[slot] = 0;
		for (slot = 0; slot < 20; slot++) if (!keep_item[character->worn[slot]]) character->worn[slot] = 0;
		for (slot = 0; slot < 20; slot++) if (!keep_item[character->spell[slot]]) character->spell[slot] = 0;
		if (!keep_item[character->citem]) character->citem = 0;
		memset(character->depot, 0, sizeof(character->depot));
		character->attack_cn = character->skill_target1 = character->skill_target2 = 0;
		character->current_enemy = 0;
		memset(character->enemy, 0, sizeof(character->enemy));
		character->data[CHD_ATTACKVICT] = character->data[CHD_ATTACKTIME] = 0;
		character->addr = 0;
		const struct character *template = &templates[character->temp];
		memcpy(character->reference, template->reference, sizeof(character->reference));
		memcpy(character->description, template->description, sizeof(character->description));
		memcpy(character->text, template->text, sizeof(character->text));
	}

	for (number = 1; number < item_count; number++) {
		struct item *item = &items[number];
		if (!keep_item[number]) {
			memset(item, 0, sizeof(*item));
			continue;
		}
		kept_items++;
		if (item->temp < item_template_count) {
			const struct item *template = &item_templates[item->temp];
			memcpy(item->name, template->name, sizeof(item->name));
			memcpy(item->reference, template->reference, sizeof(item->reference));
			memcpy(item->description, template->description, sizeof(item->description));
		}
	}

	for (number = 0; number < tile_count; number++) {
		if (tiles[number].ch >= char_count || !keep_char[tiles[number].ch]) tiles[number].ch = 0;
		if (tiles[number].to_ch >= char_count || !keep_char[tiles[number].to_ch]) tiles[number].to_ch = 0;
		if (tiles[number].it >= item_count || !keep_item[tiles[number].it]) tiles[number].it = 0;
	}

	for (number = 0; number < effect_count; number++) {
		struct effect *effect = &effects[number];
		if (!effect->used) continue;
		for (slot = 0; slot < 10; slot++) {
			unsigned int value = effect->data[slot];
			if ((value < char_count && removed_char[value]) || (value < item_count && removed_item[value])) break;
		}
		if (slot < 10) {
			memset(effect, 0, sizeof(*effect));
			dropped_effects++;
		}
	}

	write_file(target, "char.dat", chars, char_count * sizeof(struct character));
	write_file(target, "item.dat", items, item_count * sizeof(struct item));
	write_file(target, "map.dat", tiles, tile_count * sizeof(struct map));
	write_file(target, "effect.dat", effects, effect_count * sizeof(struct effect));

	for (number = 0; number < SIDE_COUNT; number++) {
		size_t size;
		unsigned char *data = read_file(source, side_files[number], &size, 0);
		unsigned char header[SIDE_HEADER];
		if (!data) continue;
		if (size < SIDE_HEADER || memcmp(data, side_magic[number], 8)) fail("%s has an unknown header", side_files[number]);
		memcpy(header, data, SIDE_HEADER);
		write_file(target, side_files[number], header, SIDE_HEADER);
		free(data);
	}

	for (number = 0; number < COPIED_COUNT; number++) {
		size_t size;
		void *data = read_file(source, copied_files[number], &size, 0);
		if (!data) continue;
		write_file(target, copied_files[number], data, size);
		free(data);
	}

	printf("characters kept %zu of %zu, items kept %zu, effects dropped %zu\n", kept_chars, char_count - 1, kept_items,
	       dropped_effects);
	return 0;
}

/* ---- --check */

struct identity { char text[LENDESC + 1]; int kind; };
enum { ID_NAME, ID_DESCRIPTION, ID_PASSWORD, ID_KEY };
static const char *kind_label[] = {"names", "descriptions", "passwords", "login keys"};

static struct identity *identities;
static size_t identity_count, identity_room;
static size_t short_passwords;

static void add_identity(const char *text, size_t length, int kind)
{
	if (identity_count == identity_room) {
		identity_room = identity_room ? identity_room * 2 : 1024;
		identities = realloc(identities, identity_room * sizeof(*identities));
	}
	memcpy(identities[identity_count].text, text, length);
	identities[identity_count].text[length] = 0;
	identities[identity_count].kind = kind;
	identity_count++;
}

static int is_player(const struct character *character)
{
	return character->used == USE_NONACTIVE || (character->flags & CF_PLAYER) || character->player || character->passwd[0];
}

static int matches_template_name(const char *name)
{
	size_t number;
	for (number = 1; number < template_count; number++)
		if (templates[number].used != USE_EMPTY && !strcasecmp(templates[number].name, name)) return 1;
	return 0;
}

static void collect_identities(void)
{
	size_t number;
	for (number = 1; number < char_count; number++) {
		const struct character *character = &chars[number];
		if (!is_player(character)) continue;
		size_t length = strnlen(character->name, sizeof(character->name));
		if (length >= 3) add_identity(character->name, length, ID_NAME);
		length = strnlen(character->description, sizeof(character->description));
		if (length >= 12) add_identity(character->description, length, ID_DESCRIPTION);
		length = strnlen(character->passwd, sizeof(character->passwd));
		if (length >= 4) add_identity(character->passwd, length, ID_PASSWORD);
		else if (length) short_passwords++;
		if (character->pass1 || character->pass2) {
			char key[8];
			memcpy(key, &character->pass1, 4);
			memcpy(key + 4, &character->pass2, 4);
			add_identity(key, 8, ID_KEY);
		}
	}
}

static int allowed_output_file(const char *name)
{
	size_t number;
	if (!strcmp(name, "char.dat") || !strcmp(name, "item.dat") || !strcmp(name, "map.dat") || !strcmp(name, "effect.dat")) return 1;
	for (number = 0; number < SIDE_COUNT; number++) if (!strcmp(name, side_files[number])) return 1;
	for (number = 0; number < COPIED_COUNT; number++) if (!strcmp(name, copied_files[number])) return 1;
	return 0;
}

static void *memmem_nocase(const unsigned char *haystack, size_t size, const char *needle, size_t length)
{
	size_t offset;
	if (length == 0 || size < length) return NULL;
	for (offset = 0; offset + length <= size; offset++) {
		if (tolower(haystack[offset]) != tolower((unsigned char)needle[0])) continue;
		if (!strncasecmp((const char *)haystack + offset, needle, length)) return (void *)(haystack + offset);
	}
	return NULL;
}

static int in_game_content(unsigned char **content, const size_t *content_size, const struct identity *identity)
{
	size_t number, length = strlen(identity->text);
	for (number = 0; number < COPIED_COUNT; number++) {
		if (!content[number]) continue;
		if (identity->kind == ID_NAME ? memmem_nocase(content[number], content_size[number], identity->text, length) != NULL
		                              : memmem(content[number], content_size[number], identity->text, length) != NULL) return 1;
	}
	return 0;
}

static int check(const char *source, const char *target)
{
	size_t number, slot, problems = 0;
	size_t hits[4] = {0}, common_hits[4] = {0}, expected_name_hits = 0;
	char command[1200];

	load_world(source);
	collect_identities();
	printf("players in the source: identities to look for: ");
	for (number = 0; number < 4; number++) {
		size_t count = 0;
		for (slot = 0; slot < identity_count; slot++) if (identities[slot].kind == (int)number) count++;
		printf("%s%zu %s", number ? ", " : "", count, kind_label[number]);
	}
	printf(" (%zu passwords shorter than 4 letters are checked through the records only)\n", short_passwords);

	snprintf(command, sizeof(command), "ls -A '%s'", target);
	FILE *listing = popen(command, "r");
	char line[512];
	while (listing && fgets(line, sizeof(line), listing)) {
		line[strcspn(line, "\n")] = 0;
		if (!allowed_output_file(line)) { printf("PROBLEM: file not on the safe list: %s\n", line); problems++; }
	}
	if (listing) pclose(listing);

	struct identity *source_identities = identities;
	size_t source_identity_count = identity_count;
	load_world(target);

	for (number = 1; number < char_count; number++) {
		const struct character *character = &chars[number];
		if (character->used == USE_EMPTY) continue;
		if (is_player_like(character) || !is_safe_npc(character)) { printf("PROBLEM: character %zu is not a plain NPC\n", number); problems++; continue; }
		if (memcmp(character->description, templates[character->temp].description, sizeof(character->description)) ||
		    memcmp(character->text, templates[character->temp].text, sizeof(character->text))) {
			printf("PROBLEM: character %zu has text of its own\n", number);
			problems++;
		}
		if (character->depot[0]) { printf("PROBLEM: character %zu has a depot\n", number); problems++; }
	}
	for (number = 1; number < item_count; number++) {
		const struct item *item = &items[number];
		if (item->used == USE_EMPTY) continue;
		if (item->temp >= item_template_count || memcmp(item->description, item_templates[item->temp].description, sizeof(item->description)) ||
		    memcmp(item->name, item_templates[item->temp].name, sizeof(item->name))) {
			printf("PROBLEM: item %zu has text of its own\n", number);
			problems++;
		}
		if (item->carried && (item->carried >= char_count || chars[item->carried].used != USE_ACTIVE)) {
			printf("PROBLEM: item %zu is held by a removed character\n", number);
			problems++;
		}
	}
	for (number = 0; number < SIDE_COUNT; number++) {
		size_t size;
		void *data = read_file(target, side_files[number], &size, 0);
		if (data && size != SIDE_HEADER) { printf("PROBLEM: %s holds more than its header\n", side_files[number]); problems++; }
		free(data);
	}

	unsigned char *content[COPIED_COUNT];
	size_t content_size[COPIED_COUNT];
	for (number = 0; number < COPIED_COUNT; number++) content[number] = read_file(target, copied_files[number], &content_size[number], 0);

	snprintf(command, sizeof(command), "ls -A '%s'", target);
	listing = popen(command, "r");
	while (listing && fgets(line, sizeof(line), listing)) {
		size_t size;
		line[strcspn(line, "\n")] = 0;
		unsigned char *data = read_file(target, line, &size, 1);
		size_t file_hits = 0;
		for (slot = 0; slot < source_identity_count; slot++) {
			const struct identity *identity = &source_identities[slot];
			size_t length = identity->kind == ID_KEY ? 8 : strlen(identity->text);
			int found = identity->kind == ID_NAME ? memmem_nocase(data, size, identity->text, length) != NULL
			                                      : memmem(data, size, identity->text, length) != NULL;
			if (!found) continue;
			if (identity->kind == ID_NAME && matches_template_name(identity->text)) { expected_name_hits++; continue; }
			if (identity->kind != ID_KEY && in_game_content(content, content_size, identity)) { common_hits[identity->kind]++; continue; }
			hits[identity->kind]++;
			file_hits++;
		}
		if (file_hits) printf("PROBLEM: %s contains %zu player identities\n", line, file_hits);
		problems += file_hits;
		free(data);
	}
	if (listing) pclose(listing);

	printf("found in the output: %zu names, %zu descriptions, %zu passwords, %zu login keys", hits[0], hits[1], hits[2], hits[3]);
	printf(" (%zu names skipped because an NPC template has the same name)\n", expected_name_hits);
	printf("also found, but only as ordinary words that are part of the game's own templates and texts: %zu names, %zu descriptions, %zu passwords\n",
	       common_hits[0], common_hits[1], common_hits[2]);
	printf(problems ? "RESULT: NOT CLEAN (%zu problems)\n" : "RESULT: clean%.0zu\n", problems);
	return problems ? 1 : 0;
}

int main(int argc, char **argv)
{
	if (argc == 4 && !strcmp(argv[1], "--check")) return check(argv[2], argv[3]);
	if (argc == 3) return strip(argv[1], argv[2]);
	fprintf(stderr, "usage: strip_players <source .dat folder> <empty output folder>\n"
	                "       strip_players --check <source .dat folder> <output folder>\n");
	return 2;
}
