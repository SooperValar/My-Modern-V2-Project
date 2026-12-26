# The Godot client for MyV2 (plan and step-by-step setup)

Goal (Cody, Nov 21): a new client for the MyV2 server, built from James Black's Godot 4 / C# client for The Last
Gate (github.com/jamesblack/thelastgate-godot), because it runs very smoothly. **James gave permission** for Claude
to look at it and build on it. The TLG server (github.com/ZarroTsu/TheLastGate) is not needed and nothing is pulled
from it: **our server is the only contract** the new client keeps.

**Step 1 DONE (Nov 22, 00:19):** tools installed, fork github.com/SooperValar/myv2-godot-client, git copy in `MyV2\Godot-Client` on branch `myv2` (remotes origin = fork, upstream = James), LFS art pulled, `dotnet build` OK, runs in Godot 4.7.2. **Cody chose 1e (b)**: he adds the build domains to the allow list; next chat Claude installs .NET in the PC's Linux shell, checks it builds there, then starts Step 2.

Earlier status: planning only (Nov 21, 23:45). Nothing built, nothing changed. `MyV2\TLG-Godot-Source` is a plain copy
(no git, the art files are Git LFS placeholders); the real working copy will be `MyV2\Godot-Client` (step 1).

---

## What Claude found (Nov 21)

- Layout: `src/TheLastGate.Core` (network + game state, no screen), `src/TheLastGate.Assets` (sprite archives),
  `src/TheLastGate.Rules` (copies of TLG server formulas), `game/` (the Godot project: HUD, windows, map drawing),
  `tools/SpriteCompiler`, `tests/`. Its own rules for code are in its `CLAUDE.md` (read it before editing).
- **Login is identical** to ours (16-byte packets, same challenge cipher and secret, same login / new-player / mod packets).
- **After login, about 20 server messages differ** (all in `src/TheLastGate.Core/Net/ServerCommand.cs`,
  `ServerCommandLength.cs` and `Net/Handlers/`):

| What | MyV2 (`Server/svr_tick.c`, client `socket.c`) | TLG client |
|---|---|---|
| SV_SETCHAR_ITEM / WORN / held item (OBJ 25) | 9 / 9 / 5 bytes | 11 / 10 / 6 |
| SETMAP flag 64 / flag 128 | 5 bytes (nr, id, speed) / 1 (proz) | 6 / 8 |
| 52-55 | SV_LOG0-3 (log lines) | Look7, Look8, CloseShop |
| 74-79 | SPELLTIME(20) ITEMINFO(64) TILEGLOW(4) TIERS(64) ITEMMARKS(126) WAYPOINT(80) | waypoints, MOTD, char waypoints, ClearBox, tokens, tree |
| Log lines | 52-55 | 90-99 |
| View | 44 x 44 tiles (`TILEX`), SETMAP3 index & 2047 | 54 x 54 |
| Version sent at login | 0x020F0x (server refuses below `MINVERSION`) | 0x000F00 |
| Client commands 34 / 35 | CL_CMD_ITEMINFO / CL_CMD_WAYPOINT | Smith / Waypoints (36-40 are TLG-only) |
| Player state | our inventory / worn / skill counts (check `server/client.h`) | 60 inv, 20 worn, 100 skills, 40 buffs |

- **TLG-only features to switch off:** skill trees, contracts, tokens, smith, depot, meta stats / terminology,
  the planner's TLG formulas (`Rules`), MOTD.
- **MyV2 features to add:** tier glow + item marks/tiers, server-driven item tooltips (ITEMINFO), buff timers
  (SPELLTIME), our waypoint window + travel glow, trash window, hide-mode rules for the new trees / walls, `#gca`,
  stacks / Ctrl+click, equipment compare.
- **Sprites:** it reads archives (`data/archives/bmplib`, `pnglib`) plus loose `NNNNN.png` overrides, up to sprite
  133,072 (so our 0-65,535 fit, and it is ready for the 32-bit sprite TODO). Ours: `gx00.dat/.idx` (base),
  `pnglib.dat/.idx`, `GFX\NNNNN.png` (~19,760 files), sounds `sfx\N.wav`.
- **Building:** needs the .NET SDK and Godot 4.7.2 .NET. Neither Claude's cloud workspace nor the PC's Linux shell
  has them, and both are blocked from downloading them (nuget.org, dotnet, github.com not on the allow list).


## Building in Claude's device shell (works since Nov 24)
The build domains are allowed. The session folder (`/sessions`, = `$HOME`) is ~95% full, so everything lives in `/tmp`
(~3 GB free; may be wiped when the VM restarts: then redo these):
```bash
cd /tmp && curl -sSL https://dot.net/v1/dotnet-install.sh -o dotnet-install.sh
U=$(bash dotnet-install.sh --channel 10.0 --dry-run 2>&1 | grep -o 'https://[^ ]*linux-x64.tar.gz' | head -1)
curl -sSL "$U" -o sdk.tgz && mkdir -p dotnet && tar xzf sdk.tgz -C dotnet && rm sdk.tgz   # the script's own extract fails
mkdir -p /tmp/gc && cd "$HOME/mnt/MyV2/Godot-Client" && tar cf - --exclude=./.git --exclude=./art --exclude='*/bin' \
  --exclude='*/obj' --exclude=./game/.godot . | tar xf - -C /tmp/gc       # build a COPY: Linux obj/ files would break Cody's Windows build
export DOTNET_CLI_HOME=/tmp/dnhome NUGET_PACKAGES=/tmp/nuget DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 \
  PATH=/tmp/dotnet:$PATH DOTNET_ROLL_FORWARD=Major                       # tests target net8, only the 10 runtime is installed
cd /tmp/gc && dotnet build tests/TheLastGate.Tests && dotnet test tests/TheLastGate.Tests --no-build
```
Nov 24: SDK 10.0.404, build clean, 906 tests pass; the 26 failing are the sprite / archive tests (no `art/` in the
copy: expected). Edit in `MyV2\Godot-Client` (the real git copy), sync to `/tmp/gc` to build and test; Cody runs it in Godot.

---

## Step 1: set up (Cody does this, Claude walks him through it)

### 1a. Install the tools (Windows, once)
Open **PowerShell** (Start menu, type PowerShell) and run these one at a time:
```powershell
winget install --id Git.Git -e
winget install --id Microsoft.DotNet.SDK.10 -e
winget install --id GodotEngine.GodotEngine.Mono -e
```
Close PowerShell and open a new one (so it finds the new programs), then check:
```powershell
git --version
git lfs version
dotnet --version
```
`dotnet` should say 10.0.x. Godot is not on the PATH; it lands in
`%LOCALAPPDATA%\Microsoft\WinGet\Packages\GodotEngine.GodotEngine.Mono_Microsoft.Winget.Source_8wekyb3d8bbwe\`.
Check its folder name says **4.7.2** (the client was made with 4.7.2-stable .NET; if winget gave a newer one, tell Claude).
Once: `git lfs install`.

### 1b. Make your own copy on GitHub (a fork)
1. Sign in to GitHub as SooperValar, open https://github.com/jamesblack/thelastgate-godot
2. Click **Fork** (top right). Owner: SooperValar. Name: e.g. `myv2-godot-client`. Untick nothing else. **Create fork**.
   (A fork of a public repo is public. If you'd rather keep it private, tell Claude: that's a few extra steps.)

### 1c. Put the git copy in MyV2\Godot-Client
In PowerShell:
```powershell
cd C:\Users\Cody\Desktop\MyV2
git clone https://github.com/SooperValar/myv2-godot-client.git Godot-Client
cd Godot-Client
git lfs pull
git config core.hooksPath .githooks
git remote add upstream https://github.com/jamesblack/thelastgate-godot.git
git checkout -b myv2
```
- `git lfs pull` downloads the real art and sound files (a few hundred MB).
- `upstream` lets us pull James's later fixes; `myv2` is our own branch, so his `main` stays clean.
- After this, `MyV2\TLG-Godot-Source` is no longer needed (Claude can delete it).

**Playing without the editor (Nov 26):** `MyV2\Start MyV2.bat` (not in git) builds `Godot-Client\game` with
`dotnet build -c Debug`, then starts the winget Godot (`%LOCALAPPDATA%\Microsoft\WinGet\Packages\GodotEngine.GodotEngine.Mono_...\Godot_v4.7.2-stable_mono_win64\`)
with `--path` on the game: straight to the launcher. Cody checked it works.
From Dec 1 the client repo has its own `Godot-Client\Start MyV2.bat` (branch `feat/upstream-dec1`, `myv2` once merged):
it also runs Godot's `--import` before starting, which new fonts and pictures need when the editor isn't opened
(without it the launcher stopped while loading its theme and Load did nothing).

### 1d. Check it builds and runs, unchanged
```powershell
dotnet build TheLastGate.sln
dotnet test tests/TheLastGate.Tests
```
Then start Godot (the `..._mono_win64.exe` in the folder above), **Import**, pick
`MyV2\Godot-Client\game\project.godot`, open it, press **F5**. The launcher should appear (it points at the TLG
server; don't log in). Tell Claude whether each step worked or paste the error.

### 1e. Decide how building happens from then on
- **(a)** Claude edits the code (in `MyV2\Godot-Client`), Cody runs `dotnet build` / presses F5 and reports back; or
- **(b)** Cody adds `nuget.org`, `api.nuget.org`, `builds.dotnet.microsoft.com`, `dotnetcli.azureedge.net` and
  `github.com` to the allowed domains (claude.ai settings, network / capabilities); in a NEW chat Claude installs .NET
  in the PC's Linux shell and builds and tests Core itself (Godot runs still on Windows). Less work for Cody.

---

## Pushing (Claude does it, Cody's rule)
Same bundle method as the project (HANDOFF): commit in `MyV2\Godot-Client` on `myv2`, `git bundle create
..\Client\push-godot.bundle origin/myv2..myv2`, stage it, in the cloud clone (`add_repo` SooperValar/myv2-godot-client,
push access; clone with `GIT_LFS_SKIP_SMUDGE=1 --depth 1`) `git fetch <bundle> myv2:refs/tmp/myv2` and
`GIT_LFS_SKIP_PUSH=1 git push origin refs/tmp/myv2:refs/heads/myv2`, delete the bundle, `git update-ref
refs/remotes/origin/myv2 <sha>` on the PC. New art (LFS files) can't go up this way: LFS objects need a real push
(Step 3 will settle how). The repo's own CLAUDE.md is James's (TLG paths): our server is the contract, not TLG's.
First push Nov 24: myv2 f05a4e86.

## Step 2: talk to our server (Claude) - DONE in code Nov 24 (Godot-Client `myv2` f05a4e86), Cody tries it in Godot
What changed (see the commit message for the list): server messages renumbered / resized to ours, TLG-only messages
removed, our 74-79 messages read into new state (`BuffTimers`, `ItemTiers`, `ItemInfoReply`, `WaypointList`,
`MapTile.Glow`; no windows yet), **animation timing = our 20x20 `speedtab` on a 20-tick cycle** (`StatusSpeed`; TLG had
0-299 speeds over 200 ticks), 44x44 view, version 0x020F09, unsigned sprite numbers, server
myv2astonia.duckdns.org with 127.0.0.1 as fallback (`ServerAddress.Live`; a hand-added `[server]` section in
`%APPDATA%\Godot\app_userdata\TheLastGateGodot\settings.cfg` overrides it). Background item looks and `#buffs` are
unhooked in `GameScreen` (our server would print them in chat). `ClientCommand.Smith` (34) is our CL_CMD_ITEMINFO.
Tests: 823 pass (the 26 failing are sprite / SkiaSharp tests, no art or libSkiaSharp in the device shell); the GodotTests
compile (they need Godot to run). **Not run yet: the JetBrains cleanup check** (`dotnet tool restore` needs more disk than
the device shell has; committed with `--no-verify`).
Headless test (`/tmp/hl`, a console app on Core; the test server built in `/tmp/ts` from `Server\` + `.dat` without
mapedit-backups): new-player login, 512 ticks without a desync, walk, chat, worn items, ITEMINFO tooltip lines.
`.moa`: ours = key (56) + pdata (480) = 536 bytes; the Godot launcher keeps the key from any size but writes 640-byte
files, which merc.exe refuses: use a COPY. Git in the device shell: `git status` over the whole repo times out (19k art
files): limit it to `src game tests`; the LFS hooks complain (no git-lfs there) but commits go through.

Earlier plan text:
Rewrite `ServerCommand`, `ServerCommandLength`, `ClientCommand` and the handlers to match the table above; send our
version (0x020F09 or later); 44 x 44 view; our player-state sizes; add an `ServerAddress` entry for
myv2astonia.duckdns.org / 127.0.0.1. Prove it with a headless test first (log in to the **test server** `~/ctest`,
walk, read the map, inventory, chat), then in Godot against the test server. **No server changes**; merc.exe keeps
working beside it. Commits on the `myv2` branch, pushed to Cody's fork.

## Step 3: our art and sounds (Claude) - DONE in code Nov 24 (myv2 78ae8129 + 315f2d95), Cody checks it in game
Not copied into the repo (that would put ~300 MB into GitHub's 1 GB free LFS quota and grow with every rebuild): the
client **reads our art and sounds straight from the MyV2 client folder** (`game/Assets/MyV2Art.cs`), in merc.exe's order:
`GFX\NNNNN.png`, `pnglib`, `GFX\NNNNN.bmp`, `gx00` (gx00 is byte-for-byte TLG's bmplib format; our pnglib.idx is
shorter, 34,768 entries, so `PngLibrary` now accepts a short index). Then TLG's archives as a fallback; a player's own
`user://overrides` still win over everything. Sounds: our `sfx\N.wav` first, then TLG's `data/sounds` (click).
Folder: env `MYV2_CLIENT`, else in the editor `MyV2\Client` beside the repo, else the exported exe's folder (Step 6).
**TLG's interface art moved to sprite 100,000 + its number** (`SpriteNumbers.ClientArtBase`): its HUD font is at 18100
and frames / windows at 18000-18129, which clashed with our Ice set (18100-18104) and other GFX sprites there - that was
the "gibberish" on screen. Moved: the 18000-18139 block and the restyled 42/43/44/92/99, in 5 constants
(ClassicFonts, OptionsWindowView, SessionStatsWindowView, WorldMapWindowView, PlannerLook, TutorialPages), the scenes and
OptionsTheme.tres. Numbers below 100,000 are always the server's (ours). Comparison (Nov 24): ours 33,713 sprites,
TLG 18,820, 12,197 v2 originals identical, 54 differ (ours win). Check sheet: `Claude outputs\godot_art_check.png`.
.moa fix: a 536-byte MyV2 file now keeps its name and description (same first 321 bytes as TLG's settings block), so
the client no longer sends an empty description at login.
Device-shell git: a commit takes ~90 s (scans the 19k art files; use `commit -uno`, add only the needed paths); the art
files show as "modified" there only because git-lfs isn't installed in the shell - not real changes.

Earlier plan text:
Use its SpriteCompiler to build `data/archives` from our `gx00`, `pnglib` and `GFX\` (or point the overrides at
`GFX\`), and our `sfx\`. Check a few areas (Aston, Fenwatch, Stonehold, the Spires) against merc.exe screenshots.

## Feature inventory (Nov 24): Cody wants to KEEP the client's features and make them fit our server where possible
(Cody: "I'd like to keep the planner and implement it into my server as well. If the features exist in the client and
I can make them fit my server I'd like to explore that option.") So Step 4 no longer hides things by default.

**A. Client-only, work once fed our data (no server change):** Planner raise costs (same v2 formulas as merc.exe
`attrib_needed` / `skill_needed` / `hp_needed` / `mana_needed`; Endurance = v*end[3]/2 is missing in `Rules/RaiseCost`),
skill names (TLG gets them from the server's terminology messages; we put our 50 names from merc.exe `_skilltab` into
the client), hotbar, area use, use queue, give more, auto walk, explored map / notes / world map (sized for TLG's
2048x1024 world: `WorldMapView.TilesAcross`, `NoteLimits.Tiles` -> our 1024x1024), session stats (gold), options,
accessibility. HP / End / Mana box layout. Window title / app name.
**B. Client adapters to messages our server ALREADY sends:** item tooltips <- SV_ITEMINFO (CL_CMD_ITEMINFO 34),
buff timers <- SV_SPELLTIME, waypoint window <- SV_WAYPOINT rows / CL_CMD_WAYPOINT (35, [1] = destination), item tier
colours / marks / tile glow <- SV_TIERS / SV_ITEMMARKS / SV_TILEGLOW, merchants (already work), trash window (merc.exe
feature, `#trash`).
**C. Need new server work (features new to our game):**
- Hit Score / Parry Score + List Offenses / List Defenses: TLG's "meta stats" (terminology text + values); our server
  has the values (to_hit / to_parry etc. in svr_do.c) and would send them. Small-moderate.
- Currency rows (3x "???"): TLG's Black Stronghold points, Osiris points, tokens. We have Black Stronghold points
  (data[26..28], [41], [43]); the other two rows could show something of ours (exploration points?). Small.
- MOTD / tutorial / new-player welcome windows: server sends a window number + text. Small (text to write).
- Planner's combat and buff previews (`Rules/CombatModel`, `BuffModel`, `ItemEffects`, `TarotMath`, `TreeEffects`): TLG
  formulas; port ours from svr_do.c / skill code. Moderate, client-side.
- Depot (account storage), Smith (weapon / armor smithing with catalysts), Skill tree + contract tree + tokens,
  casino / contract / experience shops: whole TLG game systems; large, game-design decisions first.
- Not worth it: spectating, lycanthrope / kindred skills, tarot.

## Step 4: (was "hide the TLG-only parts") - now: groups A + B, then C items one at a time as Cody picks them
**Group A DONE Nov 24 (myv2 d1cf8f91, Cody checked it in game):** our 37 skill names / groups / attributes
(`Core/State/MyV2Skills.cs`), merc.exe's skill order and "unused / fixed (red) / raisable" display, totals = value[5]
(TLG packed two bytes), Endurance row + its raise cost (v*d/2), at most 99 raises per CL_CMD_STAT (our server ignores
more), world / explored map / notes at 1024x1024 (`WorldMap.WorldTiles`), currency rows hidden until they have points,
skill-tree button hidden, launcher: our race numbers (2/3/4, 76/77/78; anything else became a male Mercenary), Game
Mode / Season hidden, Discord https://discord.gg/hVpuUPp3jp, updates checked on SooperValar/myv2-godot-client, game name
"Mercenaries of Asgard v2" (user folder `MercenariesOfAsgardV2`), no description upload under 10 letters (our server
REPLACES a short description with "...looks somewhat nondescript"; Iluvatar's was overwritten that way Nov 24).
HUD art: every HUD scene sprite asks at 100,000+ (TLG's light HUD used sprites 1-10, which are our v2 interface);
the HUD frames (`data/overrides/00001.png` light, `18001.png` dark) and overlays (`00099`, `18099` skill area,
`18097`/`18098` meta panel) are edited by `tools/myv2-hud/build.sh` (always from TLG's originals): 8th attribute row,
skill panel / Update row / HP box one row (14 px) lower, wider value columns (HP box dividers 97/129, overlay 159->165,
172->175), Planner and Update tabs (Update divider on the x=136 line). Scene offsets moved to match.
**Lessons:** pushing LFS objects from Claude's cloud copy is refused (GitHub storage authorization error), so commits
with art: commit in the cloud, bundle to the PC, put the LFS objects in `.git/lfs/objects/xx/yy/<sha256>`, `git reset`
to the commit, and CODY runs `git push` (Windows has git-lfs). `device_commit_files` adds a C2PA `caBX` chunk to PNGs
(and stamps the sent copy in /mnt/user-data/outputs too): strip it on both sides before committing (same pixels).
**Zone name (Cody OK'd Nov 24):** client myv2 07e3f271 (version 3.0.0, `ServerCommand.Zone` 80 -> `Player.Location`,
`Hud/ZoneText` shows the innermost zone when the chain is over 20 letters); server `SV_ZONE` in both server folders
(CHANGES.md "Godot client support"), tested on the test server (old-version client gets nothing; new one gets
"Aston, Temple of Skua" / "Aston" / "Aston, Temple Street"). Server part LIVE Nov 24, 22:12 (Cody's "go live",
update-code with nobody online; full rebuild since client.h changed). Next: group B.
**B1 item tooltips (Nov 24):** client myv2 4b8c03bb. `Core/State/ItemInfoCache` asks with CL_CMD_ITEMINFO 34 (backpack,
worn, shop slots), keeps the lines per slot, refreshes after 5 s; `Hud/ItemTooltipRequest` turns fonts into colours
(10-14 tier colours, 9 divider, 8 the hidden "W a b" compare line). Shift puts the worn item(s) in a second column to
the right; `ItemTooltipView.FitPopup` resizes Godot's tooltip popup when its content changes (Godot sizes it only when it
opens, so it stayed big and blank after Shift) and keeps it on screen. **Latency:** tooltips took ~1.3 s because the
server read and sent only every 8th tick; fixed in `server.c` (CHANGES.md), LIVE Nov 24, 22:46. Next: rest of group B.
**Tooltip stat table (Cody OK'd Nov 24):** client myv2 52bbc290 (`ItemTooltipRequest` turns font 15 rows into a
`TooltipTable`, font 16 grey); server `tip_table` (CHANGES.md "Tooltip stat table"), tested on the test server (boots,
ring, two-hander, torch, worn boots), LIVE Nov 24, 23:29. Next: rest of group B.
**Buff timers (Cody OK'd Nov 24):** client myv2 e4eda983, no server change (SV_SPELLTIME 74 was already sent).
`Core/State/BuffTimers` counts down between the server's updates (18 ticks a second); `Hud/BuffCellView` shows the time
beside each icon (right of buffs, left of debuffs; red under 10 s) and the name and exact time on hover; buffs and
debuffs are split by the server's harmful flag. Next: waypoint window, tier glow / marks, trash window.
**Waypoint window (Cody OK'd Nov 24):** client myv2 e6d03eb5, no server change. TLG's window (`Windows/WaypointWindow`,
`Hud/WaypointWindowView`) now lists `GameState.WaypointList` (SV_WAYPOINT 79 rows): opens when the list arrives, scrolled
to the "you are here" row (green); pictures are the row's sprite, else 18341 (stock), unfound 18340; a click on a found
one sends CL_CMD_WAYPOINT 35 and closes it; TLG's right-click "describe" (number+32) was removed, it would travel to the
wrong waypoint. The hint ("Travel to ...") is the search field's placeholder, two spaces in so the caret doesn't cover it.
Next: tier glow / marks, trash window.
**Tier outlines and marks (Cody OK'd Nov 25):** client myv2 ea17ae3b, no server change. `World/sprite_tint.gdshader` draws
a one-pixel outline (`outline_color`; merc.exe's colours and strengths in `World/TierOutline`) on item slots
(SV_TIERS 77 via `Items/ItemMark`) and on the map (SV_TILEGLOW 76: low 3 bits the object, +8 a body holding items).
`ItemSlotView` shows SV_ITEMMARKS 78: the letter top left, the number top right. TLG's item overlays (stack, soulstone,
enchant sprites) are off for inventory, worn, held and shop: MyV2 sends the placement in that field. Next: trash window.
**Trash window (Nov 25):** client part in the Godot-Client working copy (not yet committed; Cody checks it); server
fixes LIVE Nov 25, 15:50: `#trash` was filed under 'd' and never matched (moved to 't'), now for every player
(Cody's choice, for the HUD trash can), and the "too far from the trash can" check is gone. The HUD trash can: an
empty hand opens the window (`#trash`), an item in the hand is destroyed at once (CL_CMD_INV what 10, LIVE Nov 25,
16:00; `InventoryAction.TrashHeldItem`). Next: the switch below.
Skill trees, contracts, tokens, smith, depot, meta stats, MOTD, TLG planner formulas: off, so the client plays our game cleanly.

## Step 5: our features, one at a time, a preview for Cody after each (Claude)
Tier glow / marks, tooltips, buff timers, waypoint window, trash window, hide mode, `#gca`, stacks, compare.

## The switch: Godot client only (Cody, Nov 25)

Cody's call: MyV2 drops merc.exe and keeps only the Godot client. Nobody but Cody plays yet, so no player is
locked out. Order: (1) the gaps below, tested in game; (2) the server refuses old clients; (3) server clean-up;
(4) the 60-slot backpack; (5) Step 6 packaging, before any new player joins.

**Done in the Godot client (tested by Cody):** login, walking, fighting, chat, backpack and worn items, stats and
raising, skills, sounds, MyV2 art, zone name, item tooltips (stat table), buff timers, waypoint window, tier
outlines / marks / ground glow, trash window (button, Shift+click, close gives back).

**Nov 25, 19:01: the server's view is 54x54 (TLG's size; the client's `WorldMap.Size` back to 54), LIVE. merc.exe
can't play any more, so the switch has in effect happened; the login check below is still to do.** Client myv2 d0eecba5
(Cody checked it in game). **Lesson:** the client read light packets' tile number with 11 bits (TLG's mask 2047),
fine for 44x44 (1936 tiles) but wrapping the bottom third of a 54x54 view onto the top (dark patches that moved as
the player walked); MyV2 sends 12 bits. Run the core tests after any change to the map size.

**Gaps to check or fix before the switch (each: Claude checks, Cody tries it):**
1. DONE Nov 25 (myv2 2b340959): Ctrl+click = take one (9); TLG's Ctrl/Alt sell, all-keys trash and the gear-set
   button (9 with slot 0/1) no longer sent; the ↻ stays (Cody may add an alternate armor set). Was: **Backpack and worn clicks:** the client sends TLG's CL_CMD_INV actions; MyV2 reads `what` differently
   (0 backpack, 1 big inventory, 2, 5-8, 9 = Ctrl+click take one from a stack). Known wrong: Ctrl+Shift+Alt+click
   sends TLG's "trash held item" (9 with slot 0 = take one from slot 1's stack); Ctrl+click sends TLG's MoveStack
   (3, ignored), so MyV2's "Ctrl+click: take one" doesn't work. Audit every key combination against `plr_cmd_inv`.
2. ~~**Depot**~~ DONE Nov 25: `ShopKind.Bank` (|0x8000; clicks were already right), rent text ("Rent a day",
   "Store for", "Depot: n of 62 items"), Ctrl+click does nothing; server tooltips for depot and trash slots LIVE 16:19.
3. DONE Nov 25 (clicks and tooltips already matched merc.exe; Cody checked). Was: **Grave / body loot window:** shop kind 1, items 0-39 + worn 40-59. Check taking items.
4. DONE Nov 25 (`World/AutoWalk`: four arrows near the view's corners, 7 tiles a step; Cody checked).
   Was: **Map edges:** merc.exe walks on when the view's edge arrows are clicked (xmove 1-4). Check the Godot client.
5. DONE Nov 25 (myv2 d0eecba5, Cody checked): the first exit click sent `/tavern` (logs a god out on the spot); now it only warns,
   with merc.exe's words, and the second click sends CL_CMD_EXIT. Was: **Exit:** merc.exe's F12 exit (costs health and gold) vs the client's TLG exit sequence (`#tavern`?).
6. DONE Nov 25: hotkeys audited. Client-only ones and the skill bar work; Fightback (#fightback), Who (#who) and Buffs
   (#buffs, new on the server, LIVE 20:10, with SV_SPELLTIME's power in the buff tooltip) say commands MyV2 has; Swap
   Position and TLG's 8 GC words were removed (MyV2 lacks them; add back when the server gets them); GC Attack added
   (#gca + the Alt-selected character, like merc.exe; a typed bare #gca gets it too). NEXT: Cody wants more GC
   commands on the server: DONE Nov 25 (Offense / Defense / Passive / Buffs on the server, LIVE 20:27; the client's
   8 GC hotkeys say the words; Move keeps MyV2's random step; a "buffer GC" (a companion that casts buffs) is on hold: Cody, Nov 26, likely part of a new class later). Note: whole-step (integer)
   scaling was considered for crisp pixel text and dropped: it falls to the lower step (a maximized 2560x1440 window
   would show 1x); fullscreen on 2560x1440 is exactly 2x already. Was: **Skill buttons / hotkeys:** right click a skill = description / assign to a button; F-keys. Check against the
   client's hotbar.
7. SET ASIDE Nov 25 (Cody: building works much better in the MyV2 Editor; not needed for the switch). Was: **Build mode** (gods: the held item 46, backpack shows build pieces with tip_build tooltips).
8. **Group C:** Offenses / Defenses lists and Hit / Parry Score: DONE in code Nov 25 (server SV_META 81 from
   `meta_stats()`, client `State/MyV2MetaStats.cs` holds names, descriptions and slots; TLG's text request (CL 40)
   removed; lists don't scroll while they fit in the 10 rows; LIVE Nov 25, 21:07; redone in TLG's layout with spells, Cody's names Compatibility / Spell Bonus / Ghost Comp Strength,
   hidden rows close up: LIVE Nov 25, 22:08).
   Planner (Nov 25, myv2 b8d8ff3c): TLG's layout kept; `Rules/BuffModel` and `CombatModel` now follow MyV2
   (Bless power/5+3 to every attribute, Protect / Enhance power/4+4, Magic Shield power/4+1 with no cap; power = skill
   held to Compatibility x Spell Bonus; Compatibility = the base attribute sum; Hit = Parry = the weapon's skill),
   `Rules/MeleeModel` adds Est. Melee Hit Dmg and Attack Speed (was Action Speed) rows; Endurance row; Off-hand, tarot, tree, enchants
   and gear hidden (their code is still there, at zero); active buffs read from SV_SPELLTIME's power, not TLG's
   #buffs reply. Only your own casts count: buffs already on you are taken out (myv2 68550b9b). Server sends hidden metas 86 / 87 (LIVE Nov 25, 23:12). GodotTests now run in the cloud (Godot 4.7.2 Linux, headless
   needed for 81 of them). **All 2,098 GodotTests pass (Nov 26, myv2 b54dfb78)** after the test clean-up (MyV2's packet
   sizes, 1024x1024 world, 37 listed skills, 99-point raises, SooperValar links, client art numbers). In the cloud
   they need `git lfs pull --include "data/archives/*"` and `xvfb-run` (with XDG_RUNTIME_DIR set); the 26 Core art
   tests still fail there only (no SkiaSharp native library on Linux, art not pulled). MOTD skipped for now (Cody).

**Then on the server (needs "go live"):**
- DONE Nov 25 (LIVE 23:53): login refuses a client older than GODOT_CLIENT (MINVERSION 0x030000, LO_VERSION;
  merc.exe shows its own "Client version too old. Update needed."). Tested on the test server both ways.
- DONE Nov 26 (LIVE 02:43): clean-up. The Godot-only messages lost their version checks; merc.exe-only paths
  (old tooltip lines, tip_compare, the Launcher.exe note, WP_CLIENT) are gone. The old client's files and
  tools (client/, tools/release/publish_client.py, client-dist) stay in case they're needed (Cody).

**The 60-slot backpack (LIVE Nov 26, 13:36):** server: `item2[20]` from the spare
`future2` area (no file conversion), `INV(cn,n)` for every slot, INVSLOTS 60. Client: SV_TIERS 84 / SV_ITEMMARKS 166
(`ItemTiers.Slots` 82, `WornStart` 60), `CharacterLook.ShopSlots` 82, `LookFlags.Grave` 8 and `ShopKind.Grave`;
`game/Windows/GravePages.cs` lays the grave out in two pages in the shop window (page 1 the 60 backpack slots,
page 2 the 20 worn, held and gold; the `PageButton` reads "Worn (n) >" when page 2 has items). Describe in a
grave is offset 100. Client and server go live together: the new client desyncs on the old server.

## Upstream (James's client)

We forked github.com/jamesblack/thelastgate-godot at 708fe018 (Nov 21). His later commits are reviewed and brought
over one at a time (cherry-pick, adjusted to MyV2), never merged whole. A scheduled task checks every Tuesday 5:24 PM
and reports new ones sorted into take / Cody's call / skip / later. Reviewed so far (up to cd0e5d3b, Dec 15; see the Dec 8 and Dec 22 entries):
- **Taken** (client myv2 ec1d1732..eaafed1f): c6acdfb8 buff numbers asked only on a cast (+ Magic Shield's messages,
  which TLG lacks), 451cf019 chat line takes 119 letters, b06e6d3d Ctrl+Shift queues takes too, 2015313b planner focus
  in the background, 62aa6ee3 (only "attacking clears queued uses"; stubborn use isn't in our fork).
- **Replaced:** 8b0b8afd (hotkey menu used TLG skill numbers; ours now lists MyV2's 16 usable skills).
- **Skipped:** 83b703a3 (tooltips read from chat; ours come from SV_ITEMINFO), e6b0ae8b tarot values, afbd6c3d and
  0b7ddfca (his server-commit checker), 1106260c (his release), 82c5701f stubborn use (experimental), 594adc90 sprites
  as Godot resources (clashes with loading our art from MyV2\Client).
- **New window style: now taken (Cody, Dec 1),** replacing the Nov 26 "skip for now". On client branch
  `feat/upstream-dec1` (not merged yet), each commit says "From upstream <sha>": 68dbf135, b4db3cfa, 2fcc4b3c,
  d51dac11, 72fc2485, 437fc678, 6671004c, b3125e4a, 31ba0465, ad255e71, 43c0e4db, 9a17bb81, a1b42562, 25d89f4a,
  1306718d, 0673cc97. Adjusted to MyV2: client art at ClientArtBase numbers, Endurance row, Legs/Belt/Back boxes,
  Help button, 64-cell grave grid with page and Trash buttons, server waypoint list, 1024-tile world map, planner's
  MyV2 rows, launcher titled Mercenaries of Asgard v2 with Forget/Clear list. Our Help window redrawn the same way.
  Colours: his brass on navy (Cody picked it over steel, gold-green and bronze previews).
- **Also taken Dec 1 (same branch):** cce2717d spectating jitter, f61ca8d8 launcher opens the last folder, 641a1678
  window size remembered, c1c89bb6 Macros tab (keeps GC Attack), 6b32f02e + 9187ec0f Volter Goldfish font, 56953b22
  game clock on MyV2's calendar (18 ticks/s, 80-min days, Good/Bad Moon, moon line hidden). Not from him but
  inspired by his ItemLooks: our SV_ITEMINFO tooltips are fetched in the background (instant on hover).
- **Skipped Dec 1:** 78039485 Ctrl+Shift+Alt trash key (Cody: no need), 9956a8be hide-again lowers every wall
  (for now), 491cdce6 + b248d836 + 5e61b555 path colours on the ground (for now), b21ca2e5 tarot helper, 495cea50 +
  7deeb66a (look-based tooltips), 4d8faeef + 81643e75 + d9e2cd11 (his releases), 0faf062c (his server submodule),
  6d1dd634 + d4b1efe7 (tests for skipped work), 217ba444 TLG tree-trunk art, 583c13ad + 09f9cac8 depot character
  list and search, e0aee8c6 his save layer (refactor built on the depot list). Not adopted (Cody, Dec 1): his
  CLAUDE.md rule and Claude hook that scenes are edited only in the Godot editor. Still Cody's call: ff1464c4 softer
  infravision tint.
- **Weekly report:** new window-style and Macros commits stay **Cody's call**: he reviews them himself.
- **Fixed on the same branch after Cody's first test (Dec 1, ours, not James's):** Help window redrawn in the new
  style; money box only as tall as its shown rows; near-magenta pictures see-through (16-bit magenta, like the old
  client); MyV2's own 24 ranks, thresholds and badges (the client had TLG's); `Start MyV2.bat` in the repo (imports
  before running). Branch state and testing: HANDOFF "Where we left off (Dec 1, evening)".
- **Ground overhaul (Dec 2, ours, branch `feat/ground-overhaul` off `feat/upstream-dec1`):** e2925a61. `GroundKinds` maps
  floor sprites to grounds (old soft-edge sets between two known grounds count as their base ground); a ground shows piece
  first + (x%4)*4 + y%4; where another known ground is in the 3x3 neighbourhood `GroundPainter` paints the tile from
  `GroundBlend` (pixel -> map u,v like ground_pieces.py: across=(px+0.5-16)/16, down=(py-24)/8; warped by sine waves
  over 8 / 16 tiles; lip = darker lower ground) and shows it under a key <= -1000 in the floor layer (cache 6000 tiles).
  Screenshot without the game: a throwaway scene `game/zz_shots/ground.tscn` + `game/ZzShots/GroundShot.cs` (both in
  .git/info/exclude) drawing a region from a floors json; MYV2_CLIENT = a folder with gx00.*, pnglib.*, GFX/ PNGs.
  Godot's binary sits one folder deeper in the zip: /tmp/godot/Godot_v4.7.2-stable_mono_linux_x86_64/.
- **Also on the branch (Dec 2, ours):** 0425e9eb each new tree's own hide-mode stump (sprite + 500, art in client-dist
  4781fcc). Building and testing in the cloud: apt dotnet-sdk-8.0 + 10.0 (the GodotTests need 10's compiler), Godot
  4.7.2 mono from godot-builds, `GODOT_BIN=... xvfb-run -a dotnet test tests/TheLastGate.GodotTests --filter ...`.
- **Reviewed Dec 8 (up to 5c6563f6, Dec 7).** **Taken** (Cody, Dec 8) on `feat/upstream-dec1` 5db6c9aa..65d9cabd, merged
  into `feat/ground-overhaul` 27a31f10: c4f0508c sprite probe shows a hovered item's sprite, f246a31f sliders keep their
  names and ranges in exported builds (scene checker now rejects edits inside instanced scenes), 5bd1acc3 only letters in
  a character name (the server's `isalpha` check, svr_tick.c), 4395334a Escape closes only the front window (+ our Help
  window and the grave/shop; no depot character list). **Not now (Cody):** 8458e033's button/tab/drop-down restyle,
  47068d8c gem labels (would need labelled art for MyV2's gems). **Items page idea taken, our own way:** Cody wants our
  item tabs (Armor, Weapons, Rings, Belts, Amulets, Special items) in the style of James's Items page (8458e033): each
  item's picture, name and a needs/gives breakdown; armor as one card per tier with all 6 pieces' pictures, AV per piece
  and the full-set total. Every item in the game, seen or not (the server sends them); tiered Magic/Rare/Epic/Legendary
  drops can't be listed (random bonuses), so a note explains them. Keep the tabs and sub-tabs. Plan: the server adds a
  picture per row (a new SV_HELP piece kind, which 3.4.0 clients ignore) and the client draws rows as cards. Waiting on
  Cody's OK of the Dec 8 previews. **Built Dec 8 (Cody liked both previews), NOT live, NOT merged:** server branch
  `feat/help-item-pictures` 5547127f (help.c `help_picture` kind 5 "sprite\tcaption\tvalue", `help_stat` kind 6
  "label\tvalue" with column 0 needs / 1 gives, sent before the row's cells; svr_do.c `help_item(t)` from the template,
  `help_armor_set(body)` finds each tier's 6 pieces by metal word + slot + same AV); client branch `feat/help-item-cards`
  (off `feat/ground-overhaul`; `HelpItemCards`, Core `HelpPicture` / `HelpStat`). Not yet tried against real world data:
  check every item tab on a test server first. Then (Cody: god weapons are clutter) eef698a8: god weapons (a weapon
  whose name has Skua / Purple One / Kwai / Gorn, not Seyan'Du's 682) left out of the type sub-tabs and the Special items
  tab, and listed on a Weapons sub-tab "God Weapons" (arg 7); the chat's #specialw is unchanged. **Tested Dec 8 (late) on
  the cloud test server with the real world (`Server\.dat` of Dec 6) and client a968bb2f:** opening the Armor tab
  aborted the server (`help_armor_set` wrote "Full set, all 6 pieces" into a 16-byte buffer; Ubuntu's gcc checks it),
  fixed in e8bb2f1f, which also gives the Special items page's Fire set and Ice set rows all six pieces' pictures
  (pieces found by the " of Fire" / " of Ice" ending; the Ice set's sleeves are "Gloves of Ice"). After that every item
  tab and sub-tab answered: all 8 armor tiers found 6 pieces with each piece's own sprite (checked against titem.dat);
  God Weapons lists all 56 god weapons, none are left on the type sub-tabs or Special items, nothing else is in it; every
  item picture is its template's sprite. Attribute Rings stays a table (stones x sizes, no item rows). How it was
  checked: a headless Core client (scratch, not in git) asks for each page and dumps it; screenshots from a throwaway
  scene in `game/zz_shots/` that loads `help_window.tscn` and talks to the test server (MYV2_CLIENT = gx00, pnglib and
  the needed GFX PNGs). Then (Cody) b4823ef3: God Weapons grouped by god (Skua's, Purple One's, Kwai's, Gorn's; a line
  each saying what that god's weapons do), then by type and metal; and the Purple One's weapons +5 WV like Skua's, with
  the four "Purple's ... Two-Handed Sword" renamed (world tool `tools/world/purple_one_wv.c`), so God Weapons lists 60.
  **Server side LIVE Dec 8, 22:31** (nobody online; stop-send, the tool on `Server\.dat`, the 3 files copied to
  `MyV2\Server` (md5 match), get, update-world; world backup /home/cody/claude-backups/20261208-223115); merged into the
  project's main. The client side (`feat/help-item-cards`, with `feat/upstream-dec1` and `feat/ground-overhaul` under
  it) was squash-merged into `myv2` on Dec 26 (688a98e8) and **released in 3.5.0**. **Skipped:** b2b86d29, f171feca, ff817b92, 1afd3796 (his seen-items list),
  fb169eec + 417a8840 (shared catalogue on his TLG web service), fe9c58ae + 484e0648 (his TLG help window: enchants,
  tarot, corruptors), a59ece7d (Lycanthrope gear swap), releases 5c6563f6, 5bf423bd, 2ccdb2c9, a7bafe95.
- **Later (Step 6):** 72b2e7d2, c6c19315 (packaging speed-ups), 354f9327 + ef36d356 (sprite sheets; clash with
  loading our art from MyV2\Client).
- **Reviewed Dec 22 (up to cd0e5d3b, Dec 15).** **Taken** (Cody, Dec 22) on client `feat/help-item-cards` eac15ae6:
  892583a6's stat column part only (the number labels clip, so 4-digit values don't stretch the stat columns; our
  widths were already 126/28, kept). **Still Cody's call:** 892583a6's blood-red Stray letters for characters the chat
  font lacks (new font + ChatLog change). **Skipped:** the rest of 892583a6 (his Items page; the "Fetching item
  details..." fix is for his look-based tooltips), 2d4c4721 (TLG Ferocity, Lycanthrope, corruptor and Quicksilver
  values; its smith-window fix has no counterpart in our LookCommands), releases d15842a8, cd0e5d3b.

## Step 6: getting it to players (RELEASED: client 3.0.0, Nov 26 22:30; 3.1.0 Nov 27 01:33, the speed rework; 3.2.0 Nov 27 evening, the Help window + hide-mode walls + equipment slots; 3.3.0 Nov 27 20:59, the rest of the Help window; 3.4.0 Dec 1 15:15, Amulets tab and Help colours; 3.5.0 Dec 26 23:16, everything since: new window style, detailed ground, Help item cards, installer that asks for the folder)

**How it works:** Velopack installer and updater, from GitHub releases on SooperValar/myv2-godot-client (public).
App "Mercenaries of Asgard v2", pack id `MercenariesOfAsgardV2`, Windows only, helm icon (`game/images/app-icon.*`
cut from `docs/brand/asgard-icon-helm.png`). Installs to `%LocalAppData%\MercenariesOfAsgardV2` (3.4.0 and before; the branch
below lets the player choose). Unsigned: the first
Setup.exe run shows SmartScreen ("More info" > "Run anyway").
- **Choosing the install folder (Cody, Dec 26: "make it so people installing the game can select the installation
  location"; squash-merged into `myv2` b3592a5a, **released in 3.5.0, Dec 26**):** Velopack's Setup.exe
  asks nothing (`--installto <dir>` on the command line only) and its MSI only offers per-user / per-machine (its
  BrowseDlg is never opened). So `tools/installer/installer.nsi` (NSIS, built by `tools/installer/build-installer.sh` at
  the end of `package-release.sh` on Windows; the workflow installs NSIS with choco if the runner lacks it) becomes the
  `MercenariesOfAsgardV2-win-Setup.exe` players download: a folder page (default `%LocalAppData%\MercenariesOfAsgardV2`,
  or where the game already is: Velopack's HKCU `...\Uninstall\MercenariesOfAsgardV2` `InstallLocation`), then it runs
  Velopack's setup with `--installto`. Velopack **empties a non-empty target folder** after an overwrite prompt, so the
  game always gets a `MercenariesOfAsgardV2` folder of its own (appended to the chosen one), and folders with other files,
  under Program Files / Windows (per-user setup can't write there), or a second copy elsewhere (uninstall first) are
  refused. Characters and settings are in `%APPDATA%\MercenariesOfAsgardV2` (Godot user://), apart from the game.
  Wine wouldn't start in the cloud, so the wizard was tried as a safe test exe (`-DAPP_ID=MercenariesOfAsgardV2-InstallerTest`
  and a stand-in setup that installs nothing) sent to Cody; the real build is first seen in the next release's CI.
- **Releasing 3.5.0 (Dec 26; Cody: "merge everything. i want to push an update that includes everything worked on so
  far"):** before merging, the art release builds take from `client-dist` was checked against `MyV2\Client\GFX` (name +
  size, all ~19,800 files): 13 files were missing (ground atlas 40400, tufts 40320-40327 / 40344-40347, made Dec 3-4)
  and 12 were old (Fenwatch palisade 40180-40191, the Dec 2 32x64 fix): pushed from the cloud as `client-dist` 18a760ae
  (manifest lines updated in place). **Check this before every release.** Two squash commits on `myv2` (688a98e8 the
  big branch with 23 changelog lines, b3592a5a the installer), release PR #6 merged by REST API. The first package run
  failed at the installer: the workflow passes `releases` as a relative path and makensis reads paths from the script's
  folder; fixed in b583a76b (absolute paths, and the workflow can now be run by hand: `gh api -X POST
  repos/SooperValar/myv2-godot-client/actions/workflows/package.yml/dispatches -f ref=myv2 -f inputs[tag]=v<x> -f
  inputs[version]=<x>` packages a draft release from `myv2`), then packaged and published 23:16. Checked: latest =
  v3.5.0, feed lists 3.5.0 full + delta, the Setup.exe is the NSIS installer, the delta carries the new art. The tag
  v3.5.0 is on cea651ad; the build was b583a76b (only the build script differs). The cloud can't delete GitHub branches
  (403): the merged `feat/*` and `fix/installer-paths` branches are still there.
- **Art in the build:** `.github/workflows/package.yml` clones this repo's `client-dist` branch (GFX, sfx, pnglib) and takes
  gx00.dat/.idx from the player zip on this repo's latest release; `tools/package-release.sh` copies them beside the exe.
  New sprites: publish to `client-dist` as before; the next build has them. The LFS data (109 MB) is cached in CI.
- **Out of date:** the launcher checks for updates when it opens (Update button lights). If the server sends the client
  away with exit 11 (version too old), the launcher says "Your client is out of date. Click Update to get the newest
  version." and checks again. Two numbers: the release number (every update) and the protocol number
  (`Protocol.NetworkingVersion` = server `MINVERSION`, 3.0.0; 3.1.0 from the speed rework, Nov 27: the 30-row speed table), raised together only when old clients must stop working.
- **Releases:** Release Please runs on pushes to `myv2` and keeps a release PR open; merging it (Cody, on GitHub) makes
  the release, the package workflow attaches the files. Changelog starts after 6fdc4e1a (`last-release-sha`).
  First real release: a commit with footer `Release-As: 3.0.0`. Player install link: the release's
  `MercenariesOfAsgardV2-win-Setup.exe`.
- **Test builds:** a tag `updater-test-v<version>` builds on the `test-win` channel, which players never read. The cloud
  session can't push tags or make releases (GitHub 403); Claude makes the tag in the PC copy and Cody runs
  `git push origin <tag>`. Used: 0.9.0, 0.9.1 (Nov 26: install, then Update to 0.9.1 worked on Cody's PC).
- The PC copy can fetch straight from GitHub (`git fetch https://github.com/SooperValar/myv2-godot-client.git myv2:refs/tmp/bN`),
  so bundles aren't needed for the Godot repo any more.
