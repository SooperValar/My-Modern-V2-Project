# Handoff: how this project fits together

Read this first in a new chat. It says where everything is, how each part is changed and put
live, Cody's standing rules, and what is still open. The full list of what was changed is in
`CHANGES.md`; the open items and design ideas in `docs/TODO.md` (by category) and `docs/HOSTING.md`.

**Starting a new chat:** Cody can paste:
> Read `docs/HANDOFF.md` in my project (Client\Claude outputs\My-Modern-V2-Project) first ("Where we left off" in "Open items"), then `docs/TODO.md`, and `docs/GODOT_CLIENT.md` for client work. Then: <the task>.

---

## The project

Mercenaries of Astonia v2 (2000-2001), restored and modernized by Cody ("MyV2"):
a modern Windows client, a 64-bit Linux server, new content (Labs 10 and 11, tiered armor,
two-handed axes, quests, chests...), and the MyV2 Editor (a map / NPC / quest / player editor
in the browser that can edit the running game live).

## Where things are (Cody's PC, Windows)

| What | Where |
|---|---|
| Live game server (runs here) | Ubuntu in WSL, home folder `/home/cody` (`~`): `./server`, sources, `.dat/` (world data) |
| Windows copy of the server source (Claude edits this) | `C:\Users\Cody\Desktop\MyV2\Server` (= `$HOME/mnt/MyV2/Server` in Claude's device shell when Cody adds the whole `MyV2` folder, which is the easy way: one "Add folder" covers Server, Client and the project; `$HOME/mnt/Server` if he adds it alone) |
| Client (what players use, since Nov 26) | The **Godot client**, installed by `MercenariesOfAsgardV2-win-Setup.exe` from github.com/SooperValar/myv2-godot-client releases (updates itself). Source: `C:\Users\Cody\Desktop\MyV2\Godot-Client` (branch `myv2`), see `docs/GODOT_CLIENT.md` |
| Art the client reads | `C:\Users\Cody\Desktop\MyV2\Client` (`GFX\`, `sfx\`, `gx00.*`, `pnglib.*`; published to this repo's `client-dist` branch, which the release builds use). The old `merc.exe` / `Launcher.exe` there are retired (the server refuses them) but kept |
| Git project (GitHub, public) | `C:\Users\Cody\Desktop\MyV2\Client\Claude outputs\My-Modern-V2-Project` = github.com/SooperValar/My-Modern-V2-Project |
| Bot (headless player, Dec 4) | `C:\Users\Cody\Desktop\MyV2\Bot` = github.com/SooperValar/myv2-bot (**private**: it builds on James Black's Core, which has no license file). Uses `Godot-Client\src\TheLastGate.Core` in place. Read its README, CLAUDE.md and docs/TESTING.md |
| Player download | github.com/SooperValar/myv2-godot-client/releases/latest/download/MercenariesOfAsgardV2-win-Setup.exe (Discord #welcome links it) |

Project layout: `server/` (server source, the same files as the Windows Server folder),
`client/` (client source; `client/launcher/` the launcher; `client/package/README.txt` the player
readme), `tools/mapedit/` (the editor), `tools/release/` (publishing client updates),
`tools/sprites/` (sprite scripts and art), `tools/world/` (one-off world data tools),
`docs/` (TODO, HOSTING, ITEM_TIERS, this file).

Note: the real client source is the project's `client/` folder (the old copies in `Client` were moved out Nov 7).

## Cody's standing rules

- Always end with clear **"▶ Do this now"** steps.
- **Delete old files on your own** (Cody, Nov 17): superseded previews, scratch files, stale git locks. At the start of a
  session ask once for delete permission on the `MyV2` folder (`device_request_delete_permission`), then `rm` instead of
  moving files aside (git's `.lock` / `tmp_obj_*` leftovers included). Don't ask Cody to delete things.
- **Keep the hand-off documents current as we go** (this file, `docs/TODO.md`, `CHANGES.md`): Cody starts a new chat
  only about once a week, so every session should leave them complete enough for a cold start.
- `CHANGES.md` describes the game as it is now, in the section where a thing belongs (player features, Editor,
  Server console, Data changes, Tools), not as a diary: when something changes, update the old lines too. Use today's
  names everywhere (Greataxe, Intuition, Ice Gargoyle Cape); an original game item that was renamed gets "(Previously: Ice Cloak)".
- Keep `CHANGES.md` up to date with every change; commit every change (in the project folder).
  **Claude pushes itself** (since Nov 26 the simple way): clone both repos in the cloud (`SooperValar/My-Modern-V2-Project`
  main, `SooperValar/myv2-godot-client` myv2), commit and `git push` there, then bring the PC copy up to date in the
  device shell: `git fetch -q https://github.com/SooperValar/<repo>.git <branch>:refs/tmp/x && S=$(git rev-parse refs/tmp/x)`,
  then for the project `git reset -q --hard $S`; for the Godot repo `P=$(git diff --name-only HEAD $S); git reset -q $S;
  git checkout -- $P` (its art is LFS and the PC shell has no git-lfs, so never `--hard` there; the checkout is
  essential or the working files stay old), then `git update-ref refs/remotes/origin/<branch> $S; git update-ref -d refs/tmp/x`.
  Use `S=$(git rev-parse ...)`, never a typed sha. Remove a stale `.git/index.lock` if no git is running. Commits end
  with the Co-Authored-By / Claude-Session lines. Don't commit or push while Cody might be. Once a repo is attached with `add_repo` (Cody's OK),
  the cloud can edit and merge PRs through the REST API (`gh api -X PATCH .../pulls/N -F body=@file`, `gh api -X PUT
  .../pulls/N/merge -f merge_method=merge`; GraphQL / `gh pr` is blocked) - that is how 3.1.0 was released. Tags: not tried
  since; before, Claude made the tag in the PC copy and Cody ran `git push origin <tag>`.
- **Server source is changed in BOTH places and kept identical**: the Windows Server folder and
  the project's `server/`. Never copy a whole file over the other blindly; edit, then copy the
  edited file across and check they match (md5).
- **NOW (Nov 19 on): nothing goes live without Cody's explicit "go live"**, and stop-send / update-code only when
  `"online": 0` (ask him to log out). Plan first, show previews, wait for his OK before building. The older rule below is replaced.
- (Old) **Restarts and code updates are pre-approved (Cody, Nov 14):** the server has no regular players and is almost
  always empty, so stop / restart / update-code / update-world whenever the work needs it, without asking first.
  Still check `who` first and use `"warn":30` if anyone is online. (Was: ask before every stop and wait for "go".)
- **Client releases come in chunks** (Cody, Nov 27): a release takes a while, so gather fixes and finish a feature
  (e.g. all Help window tabs) before asking for "push the client" / "release". Commit as usual meanwhile.
- New sprites get **new numbers**; never replace the game's own sprites (fixing one of Claude's
  own in place is OK).
- Directions follow the minimap: north = smaller x, west = smaller y. On screen: larger x is
  down-right (south), larger y is up-right (east).
- Keep the world minimap and zone maps current when the map changes.
- Don't paste artifact URLs.
- Editing the live game's data directly from a browser tab (POST `/api/edit` via a browser tool)
  was refused by the safety system: don't; ask Cody to do such edits in the editor himself.
  This is only about the browser route: Claude DOES change live world data (templates, NPCs, npctalk.dat, zones...)
  through the control files and world tools (stop-send / tools / update-world), (stops are pre-approved, see above).

## Running and updating the server

- Cody starts Ubuntu, then the editor: `python3 /mnt/c/Users/Cody/Desktop/MyV2/Server/mapedit.py`.
  It opens at **http://localhost:8090** (8080 is reserved by Windows since WSL mirrored
  networking; the editor picks the first free port of 8080, 8090-8099 by itself).
- The editor's **Server** page starts / stops / restarts the game (`./server loop` restarts after
  a crash; output to `server.log`).
- **Claude controls it through files**: write `{"id":"<unique>","action":"<action>"}` into
  `Server\control\requests\<id>.json`; the answer appears in `Server\control\responses\`.
  Actions: `status`, `console` (+`"cmd"`), `log`, `start`, `stop`, `restart`,
  `update-code` (+`"warn":30`), `update-world`, `send`, `stop-send`, `get`, `get-world`,
  `reload-editor`. `control\status.json` is kept current.
- **Server code update**: edit the source in both places, then
  `{"action":"update-code","warn":30}`: warns players, stops, `claude-sync.sh get` (copies the
  changed Windows source into Ubuntu with a backup in `~/claude-backups/`, then `make`), starts.
- Console commands (control port 127.0.0.1:5556, or the editor's console): `who`, `status`,
  `announce`, `tell`, `kick`, `raise`, `lower`, `gold`, `quest`, `talkreload`, `talktest`,
  `talkkill`, `talkuse`, `talknear`, `talkmoney`, `zonereload`, `zone <x> <y>`, `chesttest <player> <x> <y> [real]`, `kqkill <player> <NPC template>`, `kills <player>`, `kqtime <player> <minutes>`, `edpatch`, `wear <player> <template>|off`, `fighttest <player> <NPC template> <rounds> [back|kill]` (test server only), `merchreload`, `shop <player> <merchant template> [buy|sell|page|leave]`, `recipereload`, `recipetest <player> <used slot> <held slot>`.
- **Test server** (for trying server changes without touching the live game): in Claude's device
  shell, `~/ctest` holds a copy of the server source and data. Copy the changed files there,
  `make server` (a full build may need two runs within the 3-minute limit). **Always check port
  5556 is free first** (`ss -ltn | grep 5556`) so the live server is never hit. Start it with
  `(./server > out.txt 2>&1 &)`, talk to it on 5556, kill it at the end (`pkill -f "^./server"`).
  Background processes die when the shell call ends.

## Changing the world data (item / NPC templates, merchant stock)

The live world is in Ubuntu (`~/.dat`); `Server\.dat` on Windows is only a copy (may be old). For a template change:
1. `{"action":"stop-send"}` (the game stops; pre-approved) - the current world is copied to `Server\.dat`.
2. In Claude's device shell: build `tools/world/build_lab.c` (`gcc -I server`) and run it on `$HOME/mnt/Server/.dat`
   with the spec (`tools/world/*.txt`).
3. `{"action":"get"}` if the code changed too (rebuild, no start), then `{"action":"update-world"}` (takes the world from
   Windows, starts the game), then `{"action":"reload-editor"}`.
New sprites: write them to `Client\GFX` (new numbers), then `tools/release/publish_client.py`; Cody pushes `client-dist`.

More world tools (Nov 10, all in `tools/world/`, build with `gcc -I server`, run on `$HOME/mnt/Server/.dat` with the game
stopped via `stop-send`, then `update-world` and `reload-editor`):
- `town_apply.c`: copy changed tiles and their items from one place to another (spec: `offset`, `tile`, `tiledata`,
  `itemdata`); `town_rearrange/` has the Nov 10 specs.
- `mapflags.c`: set / clear map flag bits on a list of tiles. **`struct map` is 28 bytes** (sprite, fsprite, ch, to_ch,
  it, dlight, light, flags u64): never write map.dat with a hand-made record layout (a 24-byte numpy dtype once
  scrambled it; caught and restored with `send`).
- `npcdata.c`: `chd <temp> <i> <value>` / `cht <temp> <i> <text>` set data / text of a template AND its living NPCs.
- `npc_lights.c`: lists every NPC's light duties (data 32-35) and whether a light is still on each spot.
- After changing indoors flags or lights, run `./server light` on a copy of the .dat (test server folder `~/ctest`)
  and copy map.dat back.
- NPC data that holds map spots: 10-18 patrol, 20-23 doors it closes, 29 resting spot, 32-35 lights it keeps burning,
  41 street light kind it switches. The editor's NPC page "Patrol & chores" tab sets them.
- Placing a template with the editor's NPC brush makes a NEW template per placed NPC (the copies get the next free
  numbers, e.g. Garrett 2008 -> placed as 2012): anything keyed by template number (merchants.dat) must use the
  placed one.
- Zones: `.dat/zones.dat` can be written while the game is stopped (send, edit, get-world, reload-editor); the editor
  holds them in memory, so reload it, and ask Cody first whether he has unsaved editor changes.

## The MyV2 Editor

- Runs as one file, `mapedit.py` (in the Server folder; a copy in `tools/mapedit/`).
- **Its source is two files** in `tools/mapedit/src/`: `mapedit_template.py` (the program, with the
  marker `@@PAGE@@`) and `mapedit.html` (the web page). Edit those, run
  `python3 tools/mapedit/src/pack.py`, copy the resulting `tools/mapedit/mapedit.py` to the Server
  folder, send `{"action":"reload-editor"}`, and Cody presses F5.
- Test it before deploying: run it on a copy of the data (`--dat <folder> --port <n>`) and use
  Playwright (installed in Claude's cloud workspace) for the page.
- Live editing: while the game runs, edits go into it as patch files (`edpatch`, checked against
  what the server has, all or nothing). With the server stopped, "Save to the game" writes the files.
- **Quests page** reward rules live in `npctalk.dat` too: `qreward` / `qstage` (gold, times, rewards per turn-in),
  `qrank` (lowest / highest rank); per-player counts in `.dat/questcount.dat`. Console `questgive <player> <template>`
  tests a hand-in. **Area clears** (Quests page, `#areas`): `clear` / `clearlabel` / `clearnpc` lines in `npctalk.dat`,
  progress in `.dat/clears.dat`, console `cleartest`. **Rugs** (Floors tab): `.dat/mapedit-rugs.json`; the Red and Blue rug are built in.
- **Kill quests** (Quests page, second box; Nov 11): `kq*` lines in `npctalk.dat` (listed at the top of `npctalk.c`),
  progress in `.dat/killquests.dat`, players `#kills`, say QUEST / YES to the giver; console `kqkill`, `kills`, `kqtime`.
- **Quests page** (rail: Quests): every item quest (`#quest`: wants / teaches / gives / exp / hint / order) and chain quest
  (`#journal`: names, journal steps, which NPCs use them) on one page. The `#quest` order is kept in `npctalk.dat` as
  `order <template> <place>` (-1 = not listed).
- **Zones** (zone names) are kept in `.dat/zones.dat` (`x1 y1 x2 y2 flag name`, one box a line; boxes with the same
  name are one zone), drawn in the editor's Zones tab; the game reloads them live (`zonereload`). Without the file the
  server uses the built-in table in `area.c`. `tools/world/worldzones.py` draws `docs/world_zones.png/.md` from it.
- Area brushes are kept in `.dat/mapedit-areas.json`; NPC dialogue, quests and chests in
  `.dat/npctalk.dat` (`quest.dat`, `chestlog.dat` beside it).

## The client and the launcher

**Since Nov 26 players use the Godot client** (`docs/GODOT_CLIENT.md`); this section is about the old C client
(`merc.exe`), which the server now refuses. Its files and tools stay in case they're needed. Publishing art to
`client-dist` (below) still matters: the Godot release builds take GFX / sfx / pnglib from there.

- Source: `client/` (Visual Studio C, GDI). **Claude builds `merc.exe` itself with the BuildKit**:
  `Client\BuildKit\myv2-buildkit.tar.gz` (Microsoft's Windows SDK / MSVC files + `build_client.sh`; read
  `Client\BuildKit\README.txt` first). **Private: never add it to git, never publish it, never copy it into the
  project folder** (Microsoft's files may not be redistributed). Build in the cloud workspace (the PC's Linux shell has
  no compiler, and the cloud can't download the SDK): stage the tarball and every file of the project's `client\`,
  `tar xzf`, `apt-get install -y clang lld llvm` if missing, **`ln -sfn <unpacked>/myv2-buildkit/sdk /home/claude/sdk`**
  (the kit's lowercase header names are links into /home/claude/sdk; without it: "windows.h not found"),
  `bash myv2-buildkit/build_client.sh <source folder>`,
  then SendUserFile the merc.exe and commit it by fileUuid to `Client\merc_new.exe`; Cody swaps it in with the
  game closed. On Windows, `client\build.bat` (Visual Studio "Desktop development with C++") does the same.
- The client reads `client.ini`: `[server] host=` / `port=` (built-in default
  `myv2astonia.duckdns.org`, 5555; `-h` / `-p` on the command line win: `play.bat` uses
  `-h 127.0.0.1`), `[display]`, `[window_v2]`, `[update] base=` / `off=1` (launcher).
- **Launcher.exe** (`client/launcher/`, build with `build_launcher.bat` on Windows): reads
  `manifest.txt` from the `client-dist` branch on GitHub, downloads what changed (SHA-256),
  updates itself, starts `merc.exe`. Never touches `merc.dat`, `client.ini`, `*.moa`.
- **Publishing a client update** (new `merc.exe`, sprites, sounds, the readme):
  `python3 tools/release/publish_client.py <Client folder> <project folder> "<version>"`, then
  Cody runs `git push origin client-dist`. Players get it at their next launcher start (GitHub's
  cache: a few minutes). `gx00.dat/.idx` are "base" files that only come with the zip.
- The server refuses clients older than `MINVERSION` (`server/gendefs.h`); raise it with the
  client's `VERSION` only when a change must be in place before playing.
- New sprites are just PNGs in the client's `GFX\` folder (`NNNNN.png`); publish them.

## Hosting (done, see docs/HOSTING.md)

- AT&T gateway (192.168.1.254): the PC is fixed at 192.168.1.197; TCP 5555 forwarded
  ("Astonia"). Never forward 5556 (console) or 8080/8090 (editor); they only listen on 127.0.0.1.
- WSL mirrored networking (`%USERPROFILE%\.wslconfig`), Windows Firewall rules "Astonia server
  5555" and the Hyper-V rule "AstoniaWSL".
- Server name **myv2astonia.duckdns.org**, kept current by the Windows scheduled task
  "DuckDNS myv2astonia" (`%USERPROFILE%\duckdns\`; the token stays there, never in the project).
- Tested from outside (laptop on a phone hotspot) and the launcher's update path (version 1 -> 2).

## Sprite numbers (Nov 12)
Taken since (Nov 15-19): 37400-37527 chasm ground (Spires); 62000 / 62500 / 63000 / 63500 Spires gargoyles (next 64000); item pictures 44551-44555 (next 44556); bell 38463-38464, bell frame 38465-38466 (next object 38467); 43000-44001 wolves (3D, own shadow); 44500-44541 heads and quest items (next 44542); 38300-38307 lizard eggs (world objects); 48000-48025 wall
decorations; 50000+ recoloured monsters (Drowned Sailor 50000, Bog-man 50500, Sea Golem 51000, Barrow Wight 52000, Broodmother 53000, Lizard Hatchling 54000; next 55000). Check
`Client\GFX` before taking a number.

Client 2.15.06 shows sprites 0-65,535 (before: up to 34,767). Free for new sprites: 34,192 and up. Not free: the gaps
after each character's 448 frames (appearance tiers, `install_variant.py`, `LOOKTIER_STEP`). Plan for new world sprites
(TODO "World sprites"): ground 35000+ (marsh grounds 35700-35995), water 35500+, walls / brick / stone 36000+, floors 37000+, trees / plants /
cactus 38000+, cobwebbed versions 39000+; more blocks above 40000 when needed. Every ground / floor kind in 4+ variants.
New sprites above 34,767 need client 2.15.06 or later: raise `MINVERSION` when the first ones go into the world.

## Known quirks

- `server/lab9.c` and `lab9.h` differ from the Windows Server copies only in line endings (CRLF there, LF in git since
  the original import); an md5 check flags them, `diff --strip-trailing-cr` shows they match. Not a real difference.

- **Deleting files in Cody's folders** needs his approval (a permission prompt), and the approval
  has dropped by itself during a session. Git then can't remove its own lock files: after a commit,
  move any `.git/*.lock` and `.git/objects/maintenance.lock` aside (e.g. to `.git/stale-...`) so
  the next git command works; Cody can delete the `stale-*` files later.
- When committing a file to Cody's PC, use the `fileUuid` from sending it first; committing by a
  staged path once sent an old copy.
- `merc.exe` can't be replaced while the game is open.
- **Sounds** (`Client\sfx\N.wav`): the client reads them raw after a 44-byte header, 8-bit stereo 22050 Hz. A wav sent to Cody's PC
  through the chat (SendUserFile + commit) arrives with extra chunks added (a `LIST` before the data, a `C2PA` block after it),
  which the game would play as noise: rewrite it on the PC with Python's `wave` module (read the frames, write a plain file) and
  check its size is 44 + the data.

## Open items (details in docs/TODO.md and docs/HOSTING.md)

**Bot (Dec 4-5, late):** Cody wants a bot for testing MyV2 (regression runs, load tests), pents, scripted quests
(quests are "get item at x/y, give to NPC at x/y", no talking), companions later, and later The Last Gate (ZarroTsu's
server; rules only "don't be a jerk"/"use common sense") while Cody is at the keyboard. Repo `SooperValar/myv2-bot`
(private), PC copy `MyV2\Bot`; the PC shell can't fetch the private repo, so PC copies are synced from a git bundle
(cloud `git bundle create`, device_commit_files, `git pull --ff-only <bundle> main`). **Pent mode works** (e06adb4,
tested on a test server, docs/TESTING.md there): plans long routes itself (`data/myv2/walk.bin.gz` from map.dat;
the server's pathfinding only reaches ~50 tiles), fights the guardians, activates pentagrams it may use (all 257
in `data/myv2/pents.txt`), danger ladder (potion <40%, Recall <25% - nobody starts with Recall -, else walk to the
temple). Cody's choices: pents before quests; Recall is the way out. **Waypoint travel works** (ab67bf5): walks to the
nearest waypoint, travels to the one nearest the goal (Town Market -> Grolm Pents: at the pents in 23 s), finds
unfound ones on the way; pent mode keeps to pentagrams at its rank (`max-level`). Spoken-to only counts players
(#who each minute). Waypoint travel destroying lag / tavern scrolls (is_nolab_item) is intended (Cody, Dec 5).
**Looting works** (`loot` command, Looter): only graves that glow (tier.c body_has_items: something special),
uses the grave, takes only the special things via CL_CMD_SHOP on the body's number (carried/held items, and worn
ones only when tiered/enchanted/soulstone); gold is auto-looted on a kill (Cody, Dec 5). On The Last Gate (#autoloot on)
every grave still has to be opened - the search is what loots it - then closed: `LootStyle.OpenOnly` (bot 578e8e5,
untested until the TLG adapter exists; that adapter must mark every tombstone as IsGrave). Not used in pent mode (Cody: pents don't need it). **Quest mode built** (Dec 5, 3 AM; bot
docs/QUESTS.md has the plans, Cody's notes - Magic Maze, Sword of Stealth via Damor's Strength Potion, needs-Cody
items - and the test status). Cody (Dec 5): everyone starts with the Light spell (the bot
casts it); Thieves House II's door takes a held lock pick; the Haunted Castle has several steps incl. a hidden wall
and 2 keys (parked until written down). **9 town quests work end to end** (Dec 5 evening: Jamil, Inga, Sirjan,
Jefferson, Ingrid, Steven, Nasir, Gunther, Cirrus); Cody's maps in bot docs/maps. Open: Serena (Damor's shop won't
open - asked Cody), the Magic Maze route (Nasir was handed a carried potion), the needs-Cody drop quests. Status:
bot docs/QUESTS.md. Then: regression runs (first: the
npc_quaff_potion fix), The Last Gate adapter.

**Where we left off (Dec 2, evening) - read this first.** Cody's Dec 2 list (issues + ideas) and what came of it:
- **LIVE Dec 2, 19:09** (stop-send, `tools/world/fixes_dec2/fix_dec2.py --write` on Server/.dat, get-world, get, start;
  backups /home/cody/claude-backups/20261202-190932 (world) and 20261202-190934 (source)): 79 passive monster templates
  (+78 world copies) now attack (CHANGES "Monsters built passive now attack"); Fenwatch's 220 palisade tiles no longer
  block sight (the game drew black behind the fence); Ghost Companion opens locked doors its master has the key to.
  Cody checks in game. Not tried on a test server first (the door change compiled; the world fix was dry-run).
- **Fenwatch palisade drawn one tile off (Dec 2, 20:10, fixed in the art):** clients place a sprite by whole 32-px steps
  (`ys/32`; Godot `SpriteOffset`), so the 32x48 palisade pieces were drawn 16 px low = one tile diagonally from the tiles
  that block (the editor aligns by the bottom and looked right). 40180-40191 padded to 32x64, corner pictures swapped
  (40184<->40186, 40188<->40190 and their +1 copies); backups in the device shell ~/s/fencebak (session only). Only
  sprites 40000-40007 (128x80, not on the map) are still not multiples of 32. **New art must be multiples of 32 high.**
  In `Client\GFX` (Cody's local client sees it); published to the PC's client-dist a2f6739 (with the 80 ground pieces)
  but NOT pushed: the cloud push was refused by the permission check; push it once Cody approves the ground pieces.
- **Ground overhaul look notes (Dec 2):** Cody: edges "a little too curvy" -> warp halved (client 685a9f9b; a third was
  shown as the straighter option); a haze while walking (not standing) = single-pixel grain shimmering under the glide
  -> calmer grain in ground_pieces.py (04f7407), regenerated in `Client\GFX`. The PC's unpushed client-dist a2f6739 has
  the first pieces: publish again before pushing (publish_client_inc picks up the changed sizes).
  The haze stayed with the calmer grain (Cody: "only when walking"): next suspect was a hitch per step, painting each
  new edge tile took ~1.4 ms on the main thread -> warp table + byte-buffer painting, ~0.11 ms a tile (client a6a6a450).
  Still hazy after that. Real cause (Cody asked "is it anti aliasing?"): WorldView draws the world at a whole-number
  scale (ceil of window/1280x720) and shrinks it to the window with NEAREST sampling (e.g. 0.75 at 1920x1080), which
  drops a different pixel row set each frame while gliding. Now LINEAR unless window = drawn size exactly (a53bb5cb).
  Cody (Dec 2, 20:59): "completely fixed". Ground look approved so far: soft grain, half-curvy edges.
- **feat/upstream-dec1 997ac65f:** hud_view.tscn still listed the skipped depot character list (error at every start);
  removed, merged into feat/ground-overhaul (91aad101).
- **Ground overhaul, Dec 3 night (Cody: "move along to next step and keep going, publish when its all done"):**
  Options switch (f7d61c47), wall shade (4bbeb70a), sixteen more natural grounds (d7e75207), all on
  feat/ground-overhaul, pushed, PC synced, atlas 40400 regenerated in `Client\GFX`. Details: TODO "Ground overhaul".
  Later the same night: the dark edge outline dropped (ae59b6c1, Cody: "looks great"), then all 29 editor grounds with
  their edge sets and wall shade on built floors (0a319bd3), and the editor's map draws the same ground (project
  47673e72, deployed to `Server\mapedit.py`, editor reloaded). Nothing published or merged yet (Cody: publish when
  it's all done).
- **GPU ground double-image flicker (Dec 3): fixed** in client ece1bfe2 (feat/ground-overhaul, pushed, PC synced).
  The bake SubViewport was a sibling of the world canvas, so Godot drew it after the canvas that shows it: every step
  showed the old ground for one frame. Now a child of the canvas (drawn first). Proved in a headless test: sibling 29/29
  frames late, child 0/29. Cody (Dec 3, 21:59): "its gone and seems to be running good".
- **Hide-mode stumps (Cody: "look great")**: 36 stumps 38600-38663 in `Client\GFX`, published (client-dist 4781fcc,
  pushed); client code on `feat/upstream-dec1` 0425e9eb (MapSpriteRules tests pass). Ships with that branch's release.
- **Dire Wolves Den clear: works.** Tulkas (slot 2825) is at 16/20 (read at the 19:08 stop); not yet killed inside the
  Den: 2086 (424,553), 2088 (429,554), 2090 (428,550), 2130 (424,559), all alive on open ground in the Den's middle.
  Reading clears.dat by hand: rows start after a **16-byte** header (QHDR 16, npctalk.c), 728 bytes a row (stamp at 0,
  mask[65] at 8, fl[65] at 528, hash[65] at 594); a first reading with a 32-byte header found "no progress" (wrong).
- **On hold (Cody):** empty graves decaying faster (plan: jump to the last crumbling stage once looted; side effect:
  faster respawns). Sea Golems "in Fenwatch" turned out to be the passive-monster issue (Cody: covered by 1).
- The Labyrinth's Grolm Gorge grolms (templates 112-149) are passive in the original game data: left alone.

**Earlier: where we left off (Dec 1, evening).** The Godot client has a big NOT-YET-MERGED branch that Cody
is testing, and one server fix waits to go live.
- **Godot client branch `feat/upstream-dec1`** (github.com/SooperValar/myv2-godot-client, pushed, 30 commits on top
  of `myv2` 3.4.0; NOT merged, NOT released). What's in it (details: GODOT_CLIENT.md "Upstream", Dec 1 entries):
  - James's new window style for everything (procedural frames drawn by a shader instead of the classic sprites):
    HUD, shop / grave / trash, depot, smith, waypoints, skill tree, text windows, world map, planner, options, session
    stats, launcher; plus his window fixes. MyV2 kept: client art at ClientArtBase (+100000), Endurance row, Legs /
    Belt / Back boxes, Help button, 64-cell grave grid with page + Trash buttons, server waypoint list, 1024-tile map,
    planner's MyV2 rows, launcher titled "Mercenaries of Asgard v2" with Forget selected / Clear list, no game mode /
    season. Colours: his brass on navy (Cody chose it over steel / gold-green / bronze; the colours are 7 uniforms at
    the top of `game/Procedural/procedural.gdshader`).
  - Our Help window redrawn in the new style (shared tabs with `SharedPage`, procedural DataTable with `LeftAligned`
    columns, `WrapsCells`, `CellGap`; old HelpTable and OptionsTheme deleted).
  - Also: Macros tab (keeps GC Attack), Volter Goldfish font, game clock beside the minimap on MyV2's calendar (18
    ticks/s, 80-min days, Good / Bad Moon with MyV2's effects, the server's moon line hidden after the clock's own
    `#time`), window size remembered, spectate jitter fix, launcher opens the last folder, item tooltips fetched in the
    background (instant on hover), money box only as tall as its shown rows, near-magenta (16-bit magenta) is
    see-through like the old client, **MyV2's own 24 ranks** (thresholds from server `points2rank`, client names,
    badge = 10 + min(20, rank); the client had TLG's 25 ranks with Marquess before).
  - New `Godot-Client\Start MyV2.bat` (in the repo): builds, runs Godot `--headless --import`, then the launcher.
    Needed because new fonts / pictures must be imported before running without the editor (without it the launcher
    stopped at its theme and Load did nothing). Cody now uses this one; the old `MyV2\Start MyV2.bat` can go.
  - Tests: all 2,765 GodotTests pass (cloud, xvfb); Core's 26 SkiaSharp art tests fail in the cloud only.
  - **Cody is testing** (checklist given in chat: launcher, HUD, tooltips, clock, Help, shop, grave, trash, depot,
    waypoints, smith, skill tree, map, planner, options / Macros / fonts). Found so far and fixed: money box, pink item
    background, ranks. **Next:** fix whatever else he finds; when he says "merge it", squash-merge into `myv2`
    (committing-and-merging skill, player-facing lines) and then release when he says "release" (release-notes skill).
  - Left out on purpose: his depot character list + search, his save layer (e0aee8c6), Experimental tab (stubborn
    use), Ctrl+Shift+Alt trash key, hide-again walls, path colours, tarot helper. Not adopted (Cody): his CLAUDE.md
    rule + Claude hook that scenes may only be edited in the Godot editor. New window-style / Macros commits from James
    stay Cody's call in the Tuesday report (he wants to review them).
  - To test the branch on the PC: in `C:\Users\Cody\Desktop\MyV2\Godot-Client`: `git fetch origin`,
    `git switch feat/upstream-dec1`, `git lfs pull`, then `Start MyV2.bat`; `git pull` for later fixes;
    `git switch myv2` goes back. Godot's log: `%APPDATA%\MercenariesOfAsgardV2\logs\godot.log`.
- **Server fix LIVE (Dec 1, 21:59, project 49ba37d5):** NPCs no longer spam "The <npc> uses a ." when hit
  (`npc_quaff_potion`, driver.c, checked `n==40` after the 60-slot search). Copied to `MyV2\Server` (md5 match),
  update-code with nobody online (backup /home/cody/claude-backups/20261201-215931). Cody checks in game.
- **Server fix LIVE (Dec 1, 22:33):** `npc_item_value` (driver.c ~1419) looped `n<50` over `it[in].attrib[n]`
  (5 rows); now 5 attributes + 50 skills. Both server folders match; update-code with nobody online (backup
  /home/cody/claude-backups/20261201-223301). NPCs may now pick different gear.
- **Git (Dec 1, 22:26):** Cody wants Claude to do all git work. `add_repo` for both repos went through once Cody asked
  for it in chat; at the start of a session add them (push access), clone in the cloud, push, then sync the PC copies.
- **Cloud work this session (Dec 1):** the cloud container had no bridge to the PC. Set up for Godot work: .NET 8 and
  10 SDKs (apt: dotnet-sdk-8.0, dotnet-sdk-10.0; 10 is needed for the JetBrains cleanup tool), Godot 4.7.2 mono for
  Linux from github.com/godotengine/godot-builds releases (unzip in /tmp), `xvfb-run` (apt xvfb) so GodotTests and
  screenshots run, `git lfs pull` in the Godot repo. Screenshots: a throwaway scene in `game/zz_shots/` (C# helpers in
  `game/ZzShots/`), both in `.git/info/exclude`, run with `xvfb-run Godot --path game res://zz_shots/<x>.tscn`. Pushing
  the Godot repo (including its LFS fonts) worked from the cloud this time.

**Earlier: where we left off (Nov 26, 22:45).** Everything is live, released and pushed (project main, Godot client
myv2 / release v3.0.0).
- **Nov 27, 01:34: the speed rework is LIVE** (CHANGES.md "Speed, move speed, attack speed and cast speed"; TODO
  "Walking speed"): Speed + attack / cast / move speeds, 10 faster speed-table rows for moves, move +2, item speed
  bonuses (editor Items page -> Stats -> Speed). Godot client **3.1.0 released** (Nov 27, 01:33; protocol 3.1.0, the
  server turns 3.0 clients away). Cody: formulas use total (modified) attributes on purpose. Next: Cody plays, then
  items / abilities with speed bonuses and number tweaks.
- **Nov 27, 17:30: chat tables at most 48 wide - LIVE** (CHANGES.md "Chat tables fit the Godot chat"): the Godot
  chat's text is 288 px of 6-px letters = 48 characters (not 44: the first try split tables into two lines and looked
  bad). `#quest` two lines a quest; `help_line()` (old column-23 look) for `#help` / `#weapon`; one line an item in
  `#belt`, `#rings`, `#specialarmor`. **New chat tables: keep them within 48 characters.**
- **Nov 27, 18:23: Help window step 1 + the hide-mode wall fix - LIVE, client 3.2.0 RELEASED** (CHANGES.md "Help
  window", "Help window pages", "Hide mode in the Godot client"; TODO "Help window"). Server: new `help.c` (CL_CMD_HELP 41
  / SV_HELP 82). Client myv2: ab48aede (walls), 0add278f (GodotTests fixed for the 3.1 speed rows: all 2156 pass),
  bc280c99 (Help window), b64a4e00 (Help button art, pushed with GitHub Desktop); release PR #3 merged -> v3.2.0
  (also carries the equipment-slot fix). Next: Help steps 2 and 3. Testing: a test server in the device shell
  (/tmp/spd, port 5555) and a headless Core client (/tmp/hl) that dumps the pages.
  **Nov 27, 19:10, after 3.2.0 (committed in the cloud clone, NOT pushed):** myv2 01bdc88c (Help window tabs in a tab
  strip inside the frame, like Options; Cody: "the top of the help window doesn't seem finished") and 80970bba (belts
  centred in the Belt box: belt sprites 16660-16666 draw on the bottom rows of their 32 px, so the slot's
  `CentresItemHeight` lifts the item to the middle). Held until the Help window is finished (Cody: release in chunks).
  **Nov 27, 20:36: Help window steps 2-3 LIVE, client 3.3.0 RELEASED** (CHANGES.md "Help window", "Help window
  pages"): Area Quests, Kill quests, Ranks, Who, Armor (with tiered armor), Weapons (sub-tab per type, specials under
  their type), Rings (Attribute / Skill sub-tabs, grid by stone), Belts, Special items; the tab strip fix and belt
  centring. Sub-tabs and column widths come from the server (help.c kind 4, heading row = width in tenths), so new
  sub-tabs / layouts are server-only; a new top-level tab needs the client. The live npctalk.dat has no kill quests yet.
  **Nov 27, 21:40, Cody's 3.3 review (live Dec 1, client 3.4.0):** God commands and below blue, Imp grey; Seyan'Du WV
  15-103 (22 shrines); Belts = Base / Special sub-tabs (buckle colours: 16660/16662 red, 16663/16664 gold, 16665/16666
  white); new Amulets tab (client myv2 91ad43e6, page 13); Fists of Heaven under Hand to Hand; "Two-Handed Swords".
  Server parts work with 3.3 clients (sub-tabs, belts, H2H, Seyan); the Amulets tab and the blue need the next client.
  Then (21:55): base belts named "Golden Belt With Red Buckle"; Special Belts / Amulets as one small table per item
  (label row + value row, myv2 999579d8); templates 113 / 1106 ("Belt" both) to be renamed Gold Belt (Haunted Castle
  quest item) / Green Belt (chest reward) with `tools/world/belts/name_belts.py` (2 templates + 1 item; at go live:
  stop-send, run on Server/.dat, get). Their pictures are fine in MyV2's own art (gx00): a preview built from the Godot
  repo's archives alone shows TLG's sprites for MyV2's numbers, so check item art with MYV2_CLIENT set to MyV2's Client.
  **Dec 1, 15:15: client 3.4.0 RELEASED** (Amulets tab, God commands blue / Imp grey, label rows; myv2 4418685f,
  f427017c). **Dec 1, 15:18: the server side is LIVE** (stop-send, `tools/world/belts/name_belts.py` on Server/.dat:
  2 templates + 1 item, get, update-world, reload-editor; backup /home/cody/claude-backups/20261201-151819): Belts /
  Amulets sub-tabs and cards, Gold Belt / Green Belt, buckle names, Hand to Hand, Seyan'Du 15-103, "Two-Handed
  Swords". The Help window is complete and live; Cody checks it in game.
  **Syncing the PC's Godot-Client copy:** the device shell's `git reset` / writing files over tracked ones was refused
  by the safety check this time; use GitHub Desktop's Fetch / Pull origin (computer use) instead, which also gets LFS.
- **Nov 27, 16:15: Godot client equipment slots as MyV2 uses them** (myv2 70a5367c code + 85151b1e frame art; released in 3.2.0): Back in TLG's old Card box, Belt in the old Back box, Legs in
  the old Belt box; slot 5 is `WornSlot.Legs` (was Charm, same value 64); the unused SecondCharm slot hidden; hotbar
  "*Legs"; frame art `data/overrides/00001.png`, `18001.png` made by `tools/myv2-hud/slots.py`.
  **LFS files can't be pushed from Claude's cloud shell** ("LFS: Authorization error" to github-cloud.s3.amazonaws.com).
  The way that works: computer use on Cody's PC with **GitHub Desktop** (granted at full tier; the repo is added there,
  LFS initialised): tick only the files, commit, Push origin. Terminals are click-only under computer use.
  Cody's PC copy still shows `tools/myv2-hud/columns.py`, `extend.py`, `tabs.py` as deleted (from before Nov 27, left alone).
- **Nov 27, 15:40: Amulet of Ankh (Ankh's Grace) and Titanium Armor of Ankh (Ankh's Protection, 10% less damage)
  are LIVE Legendaries** (CHANGES.md "Legendary items"; `tools/world/legendary/ankh_amulet.py`, `ankh_armor.py` on
  Server\.dat; backup /home/cody/claude-backups/20261127-154024). Legendaries so far: Winged Boots, the two Ankh items.
  Cody checks the tooltips in game.
- **Nov 27, 14:38: Winged Boots are the first Legendary - LIVE** (CHANGES.md "Legendary items"): item level 13, the
  effect Fleet Foot (move speed +3, `TE_FLEETFOOT`, never rolled), Agi +14, Stealth +10, Perception +8, End +65, HP +35,
  AV 6. Done with stop-send, `tools/world/legendary/winged_boots.py` on Server\.dat (template + 2 copies), get,
  update-world (backup /home/cody/claude-backups/20261127-143754). Cody checks the tooltip in game.
- **Nov 27, 01:56: Ghost Companion follows at its master's move speed (not fighting) - LIVE** (CHANGES.md speed
  section). Server-only. **Waiting on Cody:** in-game test of the speed rework, the companion and a speed item in the
  editor (Items page -> Stats -> Speed; not yet saved in the running editor by anyone).
- **Nov 26, 23:18: soulstone levels fixed and LIVE** (TODO "Soulstone levels too low"): stone level = enemy rank
  -1..0 (Strong 0..+1), drops never rarer than armor's 1 in 100. Cody checks drops in game. (Cloud push needs the repo in the
  session's sources first: if `git push` gets a 403 from the git proxy, call `add_repo` (owner SooperValar, push) and push again.)
- **The Godot client is THE client.** 3.0.0 released Nov 26 (Velopack installer + Update button; GitHub Actions on the
  fork builds it from `myv2` with MyV2's art; Release Please keeps a release PR open: Cody says "release", Claude writes
  player notes (`release-notes` skill in the Godot repo), Cody pastes them into the PR description and merges). Details:
  `docs/GODOT_CLIENT.md` "Step 6". Discord #welcome (Cody's own post) points to the installer; Claude edited it through
  Claude in Chrome with Cody signed in (Discord's API is blocked from Claude's shells).
- **Live on the server Nov 26:** 60-slot backpack (13:36) and stack counts in the depot / trash windows (15:21).
  Protocol 3.0.0 (`MINVERSION`); raise it together with `Protocol.NetworkingVersion` only for changes old clients can't handle.
- **Client work Nov 26 (in 3.0.0):** upstream picks from James's client (list in GODOT_CLIENT.md "Upstream"), GC
  commands on the hotkey buttons, a MyV2 hotkey skill menu, removing / clearing previous characters in the launcher,
  the out-of-date message, the helm app icon. James's new window style: skipped for now (Cody).
- **Scheduled task:** every Tuesday 5:24 PM (cloud) lists James's new upstream commits sorted take / Cody's call / skip
  / later; Cody says which to bring over.
- **Open, Cody decides what's next:** alternate armor set (an ↻ swap), the Editor and tools/world showing backpack
  slots 40-59 (`item2`), deleting the two test releases (Cody: GitHub releases page, then
  `git push origin --delete updater-test-v0.9.0 updater-test-v0.9.1`). Buffer GC on hold (likely part of a new class).
  MOTD / tutorial windows skipped for now. Older open items: TODO.md.
- **Cloud environment (rebuild per session if needed):** .NET 10 SDK (+ 8 runtime) and Godot 4.7.2 mono in /tmp,
  `xvfb-run` for GodotTests, `git lfs pull --include "data/archives/*"` in the Godot repo. The 26 Core art tests fail in
  the cloud only (no SkiaSharp native library). A test server: build the project's `server/` in /tmp and run it on
  copies of the .dat (never the live data). Network for Bash may be off: then no installs.

**60-slot backpack notes:** slots 40-59 are `item2` in the old `future2` space, so the .dat files keep their layout
(backup myv2-20261126-1335 taken just before it went live). Cody has no `gh` on his PC.

**History (Nov 21-24): how the Godot client started.** **New (Nov 21, 23:45): a Godot client for MyV2** - Cody wants a new client built from James Black's Godot client for The Last Gate (James gave permission). **Planning only so far; read `docs/GODOT_CLIENT.md`** (findings, the protocol differences, and Step 1, the setup Cody does with Claude walking him through it). Step 1 is DONE (Nov 22, `MyV2\Godot-Client`, branch `myv2`); Cody chose building option (b). Nov 24: .NET builds in the device shell (/tmp), **Step 2 done in code** (branch `myv2` f05a4e86, tested headless on a test server); Cody tries it in Godot with a copy of his .moa. Step 3 (our art + sounds, read from MyV2\\Client) done in code Nov 24 (myv2 315f2d95). Next: Step 4 (hide the TLG-only parts). Group A (hide TLG-only parts, HUD fitted) done (myv2 d1cf8f91); zone name live; B1 item tooltips done (myv2 4b8c03bb) and the server now handles the network every tick (live Nov 24, 22:46). Next: rest of group B (buff timers, waypoint window, tier glow/marks, trash window).

**Earlier: where we left off (Nov 21, 22:30).** Everything below is live and pushed (GitHub main 4c5e4b0):
- Nov 20-21 work (CHANGES.md from "Sprite numbers" on): chasm fixes; sea cliffs / low banks / stone canal water and
  low + 2-square grass ledges with automatic blocking (editor `drops` palette, chasm brush + box tool K, "Chasm and water
  pieces" box); steps brush (sprites 37532-37567); low blocks for hide mode (client 2.15.08); band C retune and several
  area clears per zone (Drowned Sailors / Bog-men); first kills for every enemy type (classes 128+ in `.dat/firstkill.dat`,
  tiers, "You killed X for the first time"); trash window + `#trash` (gods / imps only - Tulkas is neither; client
  2.15.09); 16 quest rewards at Rare strength (Cody's bonus table; Still Mind and Rat-Catcher's Ring kept; three amulets
  regen at half the Ankh's rate); Lab 9 statements re-checked and fixed; `#spellup <name> <power>` (gods).
- Waiting on Cody: in-game feedback on the trash window, named first kills, the quest rewards and `#spellup`.
- Next (Cody decides): band E (Last Bastion, QUEST_BUILD), 32-bit sprites (TODO top, "wait for the right time"),
  statues for all classes, ledge styles beyond grass, the thin seam on wide steps.
- Lessons this week: `World.save()` only writes files in `W.touched` (mark direct buffer edits); `.dat/zones.dat` is
  the live zone table (area.c's built-in table is only the fallback, and differs - e.g. Steven's House); run
  `device_commit_files` deliveries under a new name and check md5; the BuildKit stays private and is deleted from the
  cloud after each build.


**Nov 13, evening:** new doors live (templates 1440-1456, Seyan'Du Door other facing 1456); the server with unsigned
item sprites is live too. World sprites so far (all in `Client\GFX`, NOT published yet): grounds + desert 35000-35549,
walls 36000-36077, doors 36500-36581, floors 37000-37067, cacti 38000-38006, trees 38100-38167, cobwebs 39000-39421 (all published; door templates 1460-1484 live, tools/world/cobweb_doors.txt) and snow ground 35400-35499 + 35600-35649 (published Nov 14), arches 36400-36409 (v2 + smooth; saved copies in tools/sprites/art/arches_v2, arches_light; published Nov 14) (CHANGES.md "New ground (world sprites)").
PUBLISHED Nov 14 (latest): client-dist 4544755 (2.15.06 + arches, trees, snow, cobwebs I + II; Cody pushes `client-dist`). Before: 03db219 (arches). Before: Nov 13 late: client-dist 185dc94 (client 2.15.06 + 511 world sprites; Cody pushes `client-dist`);
`MINVERSION` and `CLIENT_LATEST` 0x020F06 in both server folders (live after the next update-code).

**Nov 13:** new ground with soft edges (path, dusty path, clear water; sprites 35000+ in `Client\GFX`, editor Floors tab,
auto edges; CHANGES.md "New ground"). Cody plays with client 2.15.06 via `play.bat` (Launcher.exe would put the published
2.15.05 back). Publishing waits until the world sprites are further along.

**Nov 12, late:** client 2.15.06 (sprite numbers up to 65,535) built: `Client\merc_new.exe`, NOT published (Cody publishes
everything together with the new world sprites, before players get the game). Server side (unsigned item sprites) in
both server folders, live since Nov 13 (with the doors). World sprites:
first mock-up only (TODO "World sprites").

**Nov 12: waypoints are done and live** (tested by Cody; client 2.15.05 published and pushed, client-dist 0633098;
travel sound and `CLIENT_LATEST` 0x020F05 live since the evening update). Cody has five waypoints. The travel sound is the whoosh Cody picked (republished Nov 12, late); glow and the old Clan Pentagram stay as they are. Pieces: server `waypoint.c`, client travel window +
night glow (`WP_GLOW` in `hud.h`), editor Waypoints tab (the game lays the circles itself from `.dat/waypoints.dat`;
pictures by pasted screenshot), sprites 18300-18341 + 18401.. (pictures), `sfx\19.wav` (synthesized in Python, Claude
can't hear it). Console: `wpreload`, `wplist`, `wpfound`, `wpuse`. Details: TODO.md "Waypoints", CHANGES.md "Waypoints".
A test server can be built in Claude's device shell (`~/ctest`, gcc is there); it is gone with each new session.
Claude's own request for the Server / Client folders was refused automatically: Cody adds the `MyV2` folder with
"Add folder". `Client\merc_2.15.04.exe` is the client before waypoints.

**Nov 11:** kill quests built (Quests page box, server `npctalk.c` "kill quests", `#kills`); see CHANGES.md "Kill quests".
Cody makes the first ones and tries them.

**Restarts (Nov 15, after two slips):** a restart is pre-approved only while nobody is online: gate it in the same command, `grep -q '"online": 0' status.json && echo '{...stop-send...}' > requests/x.json`, and if someone is on (often Cody testing), ask first.

**Settled by Cody (Nov 16), don't raise again:** the exp / reward balance suggestions (Old Greyfang, Thieves Basement, Lizard Temple, Dungeon of Doors) are done; Azrael stays unticked in the Haunted Castle area clear on purpose (not a normal monster, not reached the normal way).

**Nov 16, later:** editor Items page (every item template; edits reach carried copies), drinks' Stats tab, Value price table, and **recipes** (server/recipe.c, `.dat/recipes.dat`, Items page -> Recipes; live). Test server for this session was `~/sb` (Iluvatar got test items there only).

**One chat from Nov 17 on** (Cody): the world-building (Fable) chat and the editor / sprites chat are merged into this
project's next session. What the second chat did Nov 15-17 (all live, CHANGES.md has the details):
- **Editor**: the **Items** page (every item template: search, kind filter, sort, Copy..., + New item; template edits reach
  copies on the map, with NPCs and with players), **Items -> Recipes** (`server/recipe.c`, `.dat/recipes.dat`: A used +
  B held -> result; keep A/B, either way, min rank, needs a skill/attribute; the game's 69 built-in combinations - flasks
  and flowers, Lizard's Teeth, rings and gems, the Amulet of the Sun - are recipes now), drinks' own Stats tab (Right
  away / While it lasts / Lasts), the Value price table, and the **Facing** row (S/W/N/E) for placed shrines and wall
  decorations. Console: `recipereload`, `recipetest`, `usetest`. Drinks check their Needed column.
- **Discord** (editor's DiscordLink): bots post only in #announcements (system webhook: shouts, login/out, [Server],
  up/down), #info (board webhook: who's online, rankings) and #game-chat (chat webhook + bot, plain text); everything
  else as code blocks. #updates is Cody's own; #commits is GitHub's own webhook. Community / Feedback: no bots.
- **Rat-Catcher's cellar**: Mirela (2141, house 525,468; hole 528,465 lands at 888,25 in Underground I), Young Ratlings
  2138-2139, Ratling Broodmother 2140 (not aggressive until a ratling is hit), Broodmother's Tail 2022 -> Rat-Catcher's
  Ring 2023. Tools: `tools/world/rat_cellar/`.
- **Sprites**: quest item pictures 44510-44523 (`tools/sprites/item_icon.py` + `objmodel.py`: glTF or OBJ, RPG Pack
  models in `MyV2\3d Models\`), wall decorations 48000-48025 for all four walls (backs for N/E: items are drawn even
  with hide walls) and turned shrines (temple statue drawn by Cody; `tools/sprites/wall_decor*.py`), templates 2033-2050.
- Open from that chat (Cody decides): the Seyan'Du shrine's turned tops are generated (Cody may redraw them like the
  temple's); signs could get a readable west version (mirroring flips their text); the window walls face one way only;
  TODO: Alchemy skill, change many items at once, a bigger world only if the towns don't fit.

**Nov 17, 21:53: the Golem Foundry is LIVE** (CHANGES.md "Golem Foundry"; client-dist 7404065, Cody pushes). Next in band D:
the Ashen Fields (Varo), then the Gargoyle Spires (Rhea; the Spires add Gargoyle Horns to Brann's bounty), the Monastery last.
Open: molten iron / crucibles / furnaces give no light (only the fire bowls do) - offered Cody hidden light sources.

**Nov 19, 20:54: the Monastery (42 north) and the Spires (18 north) were MOVED live** (relocate_band_d.py; CHANGES.md):
the Spires now have 26+ tiles of drop round every reachable tile except Bastion Road (Cody's rule). Their build_ /
place_ scripts still describe the old places - don't re-run them without adding the shift. Poles moved with them.

**Exploration poles:** the Gargoyle Spires' and the Monastery's are placed (Cody, Nov 19 19:14 / 19:16). Band D's poles are all in.

**Nov 19, 18:05: the Monastery of the Still Hand is LIVE - band D is complete** (CHANGES.md; client-dist 8fa9b5b, Cody pushes).
Next band E (Last Bastion and its areas, QUEST_BUILD) - and the TODO's new first item (recall to each town's temple).
Lessons: (1) `device_commit_files` does not reliably replace a file that already exists on Cody's PC - check its md5
there before running; edit existing files in place with the device shell. (2) Cody wants no whole-figure recolours of
humans: `unarmed_robes.py` (weapon out, clothes only) and `statues.py` are the tools.

**Nov 19, 07:20: the Gargoyle Spires are LIVE** (CHANGES.md "Gargoyle Spires"; client-dist 9c67f2c, Cody pushes). Band D: only
the Monastery is left (new monk sprites). Lessons: (1) the live server was one build behind (Nov 18's `if done` in npctalk.c
was never compiled live): after starting, `talkreload` should say just "NPC dialogue loaded: N entries" - "(some lines were
not understood)" means the live program and the source disagree; `update-code` fixed it. (2) publish_client.py copies and
hashes all ~14,000 client files and no longer finishes within the device shell's 3 minutes; `tools/release/publish_client_inc.py`
adds only new / changed files to client-dist (same manifest) and (Nov 19, 21:00) updates the player zip the same way - no
Ubuntu step needed any more. (3) Claude's first stop-send this session was
refused by the safety system; it went through after Cody said "go live". (4) A zone with flag 1 gets "the" in front:
"Shrike's Eyrie" is flag 0; "Ashra's Hollow" still reads "in the Ashra's Hollow" (fix: flag 0).

**Nov 18, 22:45 (for the next chat):** the old chat's device shell broke (Claude deleted its own `~/tmp` while freeing a
full scratch disk: never delete `~/tmp`; free space with `~/fw`, `~/scratch`, `~/ctest/.dat/mapedit-backups` instead).
Still to do once a shell works: commit `tools/world/worldmap.py` (the minimap fix, CHANGES.md "Minimap redraw without
Pillow") and the CHANGES / HANDOFF notes, unless Cody already did. Next area: the Gargoyle Spires (Rhea).

**Nov 18, 22:07: the Ashen Fields are LIVE** (CHANGES.md "Ashen Fields"): an ash-canyon maze SW of Stonehold, Ashra and
the Flame Lord, Varo's two quests; client-dist e9281d8 (Cody pushes). Next: the Gargoyle Spires (Rhea) when Cody says go,
the Monastery last. Cody places the Ashen Fields' exploration pole himself (Colonel area: 50,000 by the pole table).

**Nov 18: Golem Foundry LIVE; quest text pass done.** Foundry (CHANGES.md "Golem Foundry"); exploration-pole table final
(QUEST_BUILD 9c, 34 vanilla poles raised); every quest greeting says what and where (159-char limit, arealib asserts);
"what next" lines via the new `if done` condition; the Sea Hag (template 2318, sprites 58000+, 427,927 facing west) now
holds Maud's herb pouch (live; client-dist 2882854, Cody pushes).
Lessons: the editor lists GFX sprites only when it starts, so after new sprites send `reload-editor`. A monster that is dead
in Server\.dat (waiting on a respawn) has no character for the editor to show; a gated stop-send brings the live one back. Next: the Ashen Fields when Cody says go.

**Nov 17, 19:55: Stonehold is LIVE** - snowy grass (sprites 36100-36287, client-dist b73a33d, Cody pushes), the townspeople,
Selwyn's rotating shop, ten gate guards, waypoint 7; the editor knows snowy grass. Snowy pines live too (20:11). Selwyn: priced by level + tier more than metal
(merch.c rot_value, sell 200), Steel / Emerald / Crystal / Titanium only (live 20:35). Selwyn's prices final for now (Cody, 20:41: Rare x4, Epic x9 in rot_value). Next: the Golem Foundry - plan in QUEST_BUILD 9b, waiting for Cody's answers.

**Later Nov 17:** bounty items stack and are handed in a whole stack (live; CHANGES.md "Bounty items stack"). Cody's 11 new hatchery eggs checked (all work); three Hatchery archmages -> knights (live). Stonehold's
people + the rotating trader are built and tested on the test server but **not live**: `tools/world/stonehold/place_stonehold.py`
(made.json = the template numbers from the test run, 2274-2289, waypoint 7) and `merch.c` "rotate" (in both server folders and in the
live build since the stacking update, unused until the merchants.dat line goes in). Waiting for Cody's OK on the preview `fenwatch_preview\stonehold_people.png` and on a price
markup for Selwyn. Going live: stop-send, run place_stonehold.py on Server\.dat, `get` (rebuild), update-world.

**Where we left off (Nov 17, evening): Stonehold's ground is live** (the pass from the Hatcheries and the cliff town,
CHANGES.md "Stonehold"). Also today: bounty gold lowered to 1/200 of the exp (Cody); the Soulstone Mine idea (TODO). Next:
Stonehold's people, the ten gate guards, the rotating Rare / Epic trader (new merch.c code) and waypoint 7 - plan in
QUEST_BUILD.md section 9; show Cody before it goes live.

**Where we left off (Nov 17, afternoon): the Lizard Hatcheries are complete and live - band C is done.** Marsh + two
caves, usable lizard eggs (server item driver 77: a Lizard Egg for Corwin's pseudo-bounty, or 1 in 5 a Lizard Hatchling
attacks), lizards, the Broodmother and the Hatchery Archmage, quests on Aldous / Rook / Corwin (CHANGES.md "Lizard
Hatcheries"; client-dist c71f5d4 published locally, Cody pushes). Karate was taken out again (Cody: no use yet). Next:
**Stonehold** (band D hub) and its areas, following the quest plan (QUEST_BUILD.md section 9). Cody hasn't played the
Drowned Village, the Barrow Hills or the Hatcheries yet.

**Where we left off (Nov 17, noon): the Barrow Hills are complete and live** (terrain with two medium tombs, Barrow
Skeletons, pale Barrow Wights 52000+, the Scribe, King Ulfgar, Aldous's and Petra's quests; items 2051-2054, pictures
44533-44535; client-dist 0161385 published locally, Cody pushes). Server: undead in monster groups 34 / 35 heal like
Lab 11's (`SLOW_UNDEAD_GROUP`), and Fable's Good Moon / Frozen Heart code is **now live** (tested first); its Karate part was taken out again (Cody: no use yet).
Next: the **Lizard Hatcheries** (`docs/QUEST_BUILD.md` section 8). Cody hasn't played the Barrow Hills or the Drowned
Village yet.

**Where we left off (Nov 17, morning): the quest plan (new areas) continues in `docs/QUEST_BUILD.md`** - read it before any world-building work: state, Cody's rules, the approved space plan and route, numbers in use, tools (`tools/world/arealib.py`, `deploy.sh`, `render_region.py`), the unfinished code, and the next two areas step by step. Fable's session ran out mid-way (its Good Moon / Frozen Heart code went live Nov 17, after testing; Karate taken out). Live (Nov 17): wall decorations for all four walls + turned shrines (CHANGES.md), templates 2033-2050, editor Facing row; client-dist published locally (Cody pushes).

**Where we left off (Nov 16, 22:35): the Drowned Village is complete and live** (monsters, items 2024-2032, quests on Joss / Ilse / Corwin, Swimming in the server code; client-dist published locally, Cody pushes). Next: the Barrow Hills (plan in TODO.md; and TODO "Space and routes": where every planned area goes, `docs/world_space_plan.png`; the route to Stonehold is proposed through the Lizard Hatcheries, south, not the Barrow Hills; Cody's OK pending), then the Lizard Hatcheries with the Elixir of the Good Moon. Recoloured monsters now go to 50000 and up (Drowned Sailor 50000, Bog-man 50500, Sea Golem 51000; next free 52000). Cody edits Fenwatch live in the editor: before any stop, the gate on `"online": 0` as always; after `reload-editor` he may have to press the editor's round "Load the world again from disk" button (the editor does not restart while it has unsaved changes, and F5 alone then shows the old world). Sprite range 48000-49999 is another session's.

**Before that (Nov 16, late night): Fenwatch has its people** (15 NPCs, three merchants, waypoint 6; the border to the Wolfwood is blended; client-dist 18969bd, Cody pushes). Next: the Drowned Village (plan in TODO.md), with Swimming and the Draught of Clear Water. Two lessons: an NPC can't be put on a tavern tile (`god_drop_char` refuses MF_TAVERN; the log says "Could not drop char N": check the `log` action after every start), and placed NPCs are templates the server spawns at start, so a preview render of the .dat doesn't show them.

**Before that (Nov 16, night): Fenwatch's terrain is live** (CHANGES.md "Fenwatch"; plan and what comes next in TODO.md "The quest plan"). Town x 424-476 / y 770-834, marsh x 406-494 / y 732-852, the Fen Road from the Wolfwood road's end (449,728). Built with `tools/world/fenwatch/build_fenwatch.py` (marsh sprites: `tools/sprites/world_marsh.py`, grounds 35700-35995, reeds 38200-38207; published as client-dist 4aaea69, Cody pushes). Next: the town's NPCs, merchants and waypoint, then the Drowned Village. This session's way of working: previews are rendered with `tools/world/render_region.py` on a copy of `Server\.dat` in the device shell (`~/fw`), copied to `Client\Claude outputs\fenwatch_preview\` (a new file name each time), staged and sent to Cody; the test server is built in `~/ctest` (copy `*.c *.h *.S Makefile`, `mkdir .obj`, `make -j4 server` two or three runs) and `./server light > file` relights a copy of the .dat after a build (redirect its output: it is huge), then map.dat is copied back before `update-world`.

**Where we left off (Nov 16):** quest items have their own pictures (44510-44521, live, client-dist 39aab4b published locally; Cody pushes `client-dist`). Item pipeline: `tools/sprites/item_icon.py <model.gltf|.obj> <out.png>` (32x32 at the game camera; `--glass/--liquid` for bottles, `--recol Mat=rrggbb`, `--roll`). Models: `MyV2\3d Models\` Fantasy Props (glTF), RPG Pack 1/2 (OBJ/FBX, flat colours: the better match for the game's item look).

**Where we left off (Nov 15, wolf):** the first **3D-rendered monster** is live and published (client 2.15.07, pushed): the Grey Wolf, sprites 43000-43447, one test wolf (template 2057) at 532,624. Pipeline: Quaternius "Ultimate Animated Animal Pack" (CC0 glTF, `MyV2\3d Models\`; also fox, husky, deer, stag, bull, horse...) -> `tools/sprites/make_creature.py <model> <base> <out>` (uses glrender.py; no Blender) -> PNGs into `Client\GFX` -> publish. Sprites 43000-49999 are kept for these: they carry their own shadow (32%) and the client skips its flipped shadow there. A new creature copied from a "simple" monster needs CF_SIMPLE cleared. Delivery lesson: device_commit_files to a path already written earlier can leave the OLD file; give each delivery a new file name and check md5 on the device. The first Wolfwood was taken out again (Cody didn't like it): Cody builds the area himself, then Claude spreads the NPCs (Grey / Dire Wolves, Greyfang, Edda; see TODO).

**Where we left off (Nov 15, later):** Cody has set up the Bandit Hollow and Old Quarry quests the way he likes them. Bandit Hollow's three are now **item quests** (town-quest kind, #quest 20-22, the Quests page's Item quests; `qcount` lets one give several of its item) and the Old Quarry is **one chain quest** (quest 4, Brann's Conversations); `tools/world/quest_fix/to_item_quests.py` did the switch, but Cody has since edited them in the editor: the live `.dat` is the truth, not the scripts. Editor work this day: one cell per picture in the palettes, save buttons in the top bar, Show & flags as a round view button, keys always shown, the right panel for what is selected. Next: the next area of the quest plan (TODO.md "The quest plan": Wolfwood) when Cody says.

**Where we left off (Nov 15):** the **Old Quarry** is built and live too (CHANGES.md "Old Quarry"; `tools/world/old_quarry/`), with the first recoloured monsters (`tools/sprites/recolor_creature.py`). Before that (Nov 14, late): the **quest plan** is done ("Quest Map and Plan" doc + "Quest Planner" sheet on claude.ai; TODO.md "The quest plan") and its first area, **Bandit Hollow**, is built and live (CHANGES.md "Bandit Hollow"; `tools/world/bandit_hollow/`: build_hollow.py drives the MyV2 Editor's World class headless on a stopped .dat - floors, objects, doors, items, new item/NPC templates, NPC spawns - and talk.py writes the npctalk.dat lines; `~/bh/render.py` in Claude's device shell draws an iso preview of a map region from the real sprites). Next: Wolfwood / Old Quarry when Cody says.

**Where we left off (Nov 10, late):** the **town rearrangement is done** (CHANGES.md "Aston rearranged" and the lines after it; leftovers in TODO.md "Town rearrangement"; pictures in `MyV2\Town pictures (Nov 10)\`). The game is running. Next in `docs/TODO.md` "Up next": **soulstone levels too low (major)**, then Discord, speed, town NPC doors, logout at shutdown, resizable window. TODO.md is one design + to-do document by category (merged Nov 10 with Cody's `MyV2\Design Document.txt`; old numbers kept as "(was #n)"); if Cody adds ideas to `Design Document.txt`, fold them in. Still waiting on Cody: the Windows restart test of start-with-Windows (Discord #server-status shows if the server came back by itself). Discord server set up Nov 7 (layout in HOSTING.md); the editor posts server up / down through `Server\discord-webhook.txt` (secret, never in git). Git note: in a new session ask for delete permission on the project folder (device_request_delete_permission), else git leaves `.lock` files and Cody's push fails; clear stale `.git/*.lock`, `gc.pid` after commits.

**Tested by Cody in game (Nov 4-5), all good:** potion stacks, the Fire/Ice set bonuses, Burning Hits (+ `#burning`), Frost Armor, the
sets in the god shop, the Ice Gargoyle Cape and the Cloak of Ice names, thorns on every landed blow, the 2.15.02 client
(Ctrl+click, scroll charges, Greataxe name, Ice set pictures), Weapon Specialization in `#twohand` / `#greataxe`, set
pieces sold to merchants being destroyed, the three old Fire chests' new loot, the HP/End/Mana 50 requirement, the quests
page / `#quest` and the area clears. **Client 2.15.02 published Nov 5** (client-dist 08bdabd) and `CLIENT_LATEST` raised to
0x020F02. `#axe2h` renamed `#greataxe` (Nov 5).

**Tidy-up (Nov 7):** outdated files in `Client` and `Server` moved to `_old (safe to delete)` in each (old merc_*.exe, old zips, stale client source copies, lpng/zlib/original_borland; Server: *.pre* / *.orig copies, one-off add_* scripts, the .dat_before_* world snapshots). Cody deletes them. Cody's own `Client\client.ini` has `[server] host=127.0.0.1` so Launcher.exe works on the hosting PC (the router can't loop back to the public address); never publish client.ini.

**Name (Nov 7):** the game is called **Mercenaries of Asgard v2** (client 2.15.04 window title / save dialog / file properties, launcher title, README, login welcome line). The world stays Astonia (Aston, rank names). The address stays myv2astonia.duckdns.org; internal names (MyV2, MyV2 Editor, folders) stay. Client 2.15.04 + the new Launcher.exe PUBLISHED Nov 7 (client-dist 5060ae6), `CLIENT_LATEST` 0x020F04; new player zip `Client\For Players\Mercenaries-of-Asgard-v2.zip` (publish_client.py rebuilds it every publish) (folder "Mercenaries of Asgard v2", 22 MB; the old MyV2-Astonia.zip can go).

**Hosting (Nov 6):** backups every 6 hours live (`D:\MyV2 Backups`); start with Windows set up (task "MyV2 Server"), Cody tests it with a restart later: after it, check the game and editor came up (status.json). Section 4 done except: the restart test of start-with-Windows, step 3 (test server, skipped for now) and step 7 (a place for players, e.g. Discord).

**Client 2.15.03 published Nov 6** (client-dist 0212ff4: `#gca` with the Alt-selected enemy, names drawn over the map, the table / bar scroll sprites); `CLIENT_LATEST` 0x020F03.

**Readable tables (Nov 5, live):** templates 1409-1416 (tables / bar with a scroll, sprites 18290-18297 in `Client\GFX`, not yet in a published client). Cody places them and writes each Description.

**Zones (Nov 5):** Cody's earlier zone edits were lost: the live server never had a `.dat/zones.dat` (no backups either), so they were never saved (Zones tab edits lived only in the page until **Save zones**). Now the editor keeps a browser draft and offers to restore it, and warns before leaving with unsaved changes. Done Nov 5: Cody redrew and saved them (`.dat/zones.dat` now exists) and updated the area clears with **Re-check zones**.

**Where we left off (Nov 4):** live: the rebalance, area clears, stacking (TODO 14), the Cloak of Ice (template 1407). Fire set = melee / Ice set = casters (`tools/world/fire_ice_sets.txt` + `refresh_items`): with 4- and 6-piece set bonuses, now non-unique rare late-game drops (god shop has them, merchants destroy sold pieces), HP/End/Mana need 50, Fire 1-3 / Ice 1-2 damage to attackers; old Ice Cloak renamed Ice Gargoyle Cape: all LIVE since Nov 4 (TODO 19; Cody checks tooltips / #specialarmor in game). The Ice Gargoyle Cape 909 (was "Ice Cloak"; egg trade, temporary, unique) keeps its stats: don't change them. Client: `Client\merc.exe` is 2.15.02, published (earlier builds kept as `merc_2.15.01.exe` and `merc_old.exe`). After publishing a client, raise `CLIENT_LATEST` in `server/gendefs.h` to its version (players on older clients are then told on login to use Launcher.exe), and `MINVERSION` only if old clients can no longer play. Waiting for Cody at home: the summoner's
staff and waypoints (TODO 13, pictures in `docs/ref`). Cody is going through the quests and area clears. The DuckDNS
PowerShell window: switched to a hidden launcher; check with Cody that it stopped.

- **#quest** (IN PROGRESS, not final; live since the zones update; built and committed): the look is approved (column table, 15 a page); still open: the order
  and rewards; maybe a separate difficulty number per quest
  giver. `#journal` maybe only for temporary / seasonal quests.
- **Hosting section 4**: done (Nov 6-7) except the test server (skipped for now) and the restart test; see HOSTING.md.
- **Lab shrine keys**: done (Nov 6, scrolls from the Seyan'Du Lord, TODO 8).
- Ice set sprites: done; item tiers part 5 (Legendaries); prestige rewards.
- Name chosen: Mercenaries of Asgard v2 (Nov 7).
- Chests: only the game's two facings (south 220/221, west 222/223); north/east sprites were tried
  three ways and dropped.
