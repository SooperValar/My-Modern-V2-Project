# The Godot client

Players use a Godot 4 .NET (C#) client: [SooperValar/myv2-godot-client](https://github.com/SooperValar/myv2-godot-client),
branch `myv2`. It is a fork of James Black's client for The Last Gate
([jamesblack/thelastgate-godot](https://github.com/jamesblack/thelastgate-godot)), built on with his permission. The
MyV2 server in this repo is the only contract it keeps; nothing comes from The Last Gate's server.

The old Windows client (`merc.exe`) is retired: the server refuses it.

## Layout

| Folder | Holds |
|---|---|
| `src/TheLastGate.Core` | Network and game state, no screen: everything a headless client needs |
| `src/TheLastGate.Assets` | Sprite archive formats |
| `src/TheLastGate.Rules` | Copies of server formulas the server doesn't send (planner raise costs, buff powers), changed to MyV2's |
| `game/` | The Godot project: HUD, windows, map drawing |
| `tests/` | xUnit tests (Core) and GdUnit4 tests (`game/`) |

The repo's own `CLAUDE.md` has its code rules.

## How it differs from The Last Gate's client

**Protocol** (`Core/Net/ServerCommand.cs`, `ServerCommandLength.cs`, `Net/Handlers/`): login is the same 16-byte
handshake as v2. After login the server messages follow this repo's `server/svr_tick.c` and `server/client.h`:

- Item, worn and held-item sizes, SETMAP flags, and the log lines (52-55) as MyV2 sends them.
- MyV2's own messages: SPELLTIME 74 (buff timers), ITEMINFO 75 (item tooltips), TILEGLOW 76, TIERS 77 and ITEMMARKS 78
  (tier outlines and marks), WAYPOINT 79, ZONE 80, META 81 / 86 / 87 (hit and parry scores, offense and defense
  lists), and the Help window's pages.
- Client commands 34 / 35 are CL_CMD_ITEMINFO / CL_CMD_WAYPOINT.
- 54 x 54 view; light packets carry a 12-bit tile number.
- 60 backpack slots plus 20 worn; a grave shows them over two pages.
- Animation timing uses MyV2's speed table.
- The client sends its version at login. The server refuses anything older than `MINVERSION` (`server/gendefs.h`),
  which matches the client's `Protocol.NetworkingVersion`. Raise both together only when old clients must stop.

**Game:** MyV2's 37 skills, attributes and 24 ranks; the 1024 x 1024 world map; Endurance in the stats and the planner;
the planner's formulas follow MyV2. The Last Gate's skill trees, contracts, tokens, smith, MOTD and depot character
list are switched off.

**MyV2 features:** server-sent item tooltips with a stat table and Shift to compare with worn items; buff timers;
waypoint window; tier outlines, marks and ground glow; trash window; Help window (commands, quests, ranks, item cards);
zone name; game clock on MyV2's calendar; Ghost Companion commands; detailed ground (Options > Miscellaneous).

## Art and sound

The game's art isn't in the client repo. Release builds take it from this repo's `client-dist` branch (`GFX/`, `sfx/`,
`pnglib`) plus `gx00.dat/.idx`, and the client reads it in this order: `GFX/NNNNN.png`, `pnglib`, `GFX/NNNNN.bmp`,
`gx00`. A player's own `user://overrides` win over all of it.

- Without an exported build, the folder comes from the `MYV2_CLIENT` environment variable.
- The Last Gate's interface art sits at sprite 100,000 + its number (`SpriteNumbers.ClientArtBase`), so it never
  clashes with the server's sprites. Numbers below 100,000 are always the server's.
- New sprites: add them to `client-dist` (`tools/release/publish_client.py`); the next build has them. Before every
  release, check `client-dist` holds every sprite the world uses.

## Building and testing

Needs the .NET SDK (8 and 10) and Godot 4.7.2 .NET.

```
dotnet build TheLastGate.sln
dotnet test tests/TheLastGate.Tests
dotnet test tests/TheLastGate.GodotTests     # GODOT_BIN = the Godot console executable
```

`Start MyV2.bat` (in the client repo) builds the game, runs Godot's import step and starts the launcher, for playing
without the editor. On Linux the GodotTests run headless with `xvfb-run`; Core's SkiaSharp art tests need the
native library and fail without it.

## Releases

- **Installer and updates:** Velopack, from GitHub releases on the client repo. App id `MercenariesOfAsgardV2`,
  Windows. Players download `MercenariesOfAsgardV2-win-Setup.exe`, an NSIS installer (`tools/installer/`) that asks for
  the install folder and then runs Velopack's setup with `--installto`. The game always gets a
  `MercenariesOfAsgardV2` folder of its own; folders that need administrator rights or already hold other files are
  refused. Characters and settings live in `%APPDATA%\MercenariesOfAsgardV2`, apart from the game. The build is
  unsigned, so the first run shows a SmartScreen warning ("More info" > "Run anyway").
- **Updating:** the launcher checks for updates when it opens. If the server turns a client away as too old, the
  launcher asks the player to click Update.
- **Making a release:** Release Please keeps a release PR open on `myv2`. Merging it tags the release, and
  `.github/workflows/package.yml` builds and attaches the files. The workflow can also be started by hand for a tag.
- **Test builds:** a tag `updater-test-v<version>` builds on the `test-win` channel, which players never read.

## Upstream

The fork started at James's 708fe018 (Nov 2026). His later commits are reviewed one at a time and brought over
adjusted to MyV2 (each says "From upstream <sha>"), never merged whole. Taken so far include his procedural window
style, the Macros tab, the Volter Goldfish font, the game clock, spectating and window-size fixes, Escape closing only
the front window, and letter-only character names. Left out: anything built on The Last Gate's own systems (tarot,
corruptors, his items catalogue and web service, depot character list, look-based tooltips), sprites as Godot
resources (MyV2 loads its art from files), and his release and server-submodule commits.
