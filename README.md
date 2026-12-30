# MyV2: Mercenaries of Asgard v2

**Mercenaries of Asgard v2** is a revival of *Mercenaries of Astonia v2*, the 2000s Windows MMORPG: the original
server made to run as a modern 64-bit Linux program, a new client, and a lot of new content. The world is still
Astonia.

> Based on the Mercenaries of Astonia engine by Daniel Brockhaus.
> See [`server/LICENSE`](server/LICENSE): free to use and modify, credit required, no commercial use.

## Playing

Download the installer:
[MercenariesOfAsgardV2-win-Setup.exe](https://github.com/SooperValar/myv2-godot-client/releases/latest/download/MercenariesOfAsgardV2-win-Setup.exe)
(Windows). The game updates itself from the launcher. It connects to `myv2astonia.duckdns.org`.

## What's in here

| Folder | What it is |
|---|---|
| `server/` | The game server (C, Linux / WSL) |
| `tools/mapedit/` | The MyV2 Editor: a map, NPC, item, quest and player editor in the browser that can edit the running game live |
| `tools/world/` | Tools and specs that change the world data (areas, items, monsters, quests) |
| `tools/sprites/` | Scripts that make new sprites (ground, walls, trees, monsters, item pictures) |
| `tools/release/` | Publishing the game's art to the `client-dist` branch, which client builds use |
| `tools/hosting/` | Starting the server with Windows |
| [`CHANGES.md`](CHANGES.md) | Everything that is different from the original game, by topic |
| [`docs/`](docs/) | The client, hosting, item tiers, sprite numbers, world links and zones |

The client lives in its own repo: [SooperValar/myv2-godot-client](https://github.com/SooperValar/myv2-godot-client)
(Godot 4, C#), described in [`docs/GODOT_CLIENT.md`](docs/GODOT_CLIENT.md).

## Highlights

- **Server:** 64-bit fixes, a 54 x 54 tile view, a 60-slot backpack, walking, attack and cast speeds, waypoints, item
  tiers from Common to Legendary with soulstone upgrades, server-sent item tooltips and Help window, a live-reloadable
  zone list, and a control port for the editor.
- **Content:** new areas and quests from town up through Fenwatch and Stonehold, Labs 10 and 11, kill quests, area
  clears, bounties, chests, merchants, new monsters and items.
- **Client:** smooth Godot rendering, detailed ground, the Help window with item cards, buff timers, the planner, and
  an installer that keeps itself up to date.

[`CHANGES.md`](CHANGES.md) has the full list.

## Building and running the server

```
cd server
make server
./server
```

The game data (`.dat/`: `map.dat`, `item.dat`, `char.dat` and the rest) is not in this repository.

The editor runs as one file: `python3 tools/mapedit/mapedit.py` (see `--help` for the data, client and port options).
Its source is in `tools/mapedit/src/`; `pack.py` builds `mapedit.py` from it.

Hosting for other players: [`docs/HOSTING.md`](docs/HOSTING.md).

The server refuses clients older than `MINVERSION` (`server/gendefs.h`), currently 3.1.0.

## Credits

- Original game and engine: **Daniel Brockhaus** (Mercenaries of Astonia, Intent Software)
- The Godot client is built on **James Black**'s client for The Last Gate, with his permission
- Many creatures and the monk statues are drawn with Sprite Studio from [openMerc](https://github.com/dylanyaga/openMerc) by **Dylan
  Yaga**, based on the Mercenaries of Astonia engine by [Daniel Brockhaus](https://brockhaus.org)
- MyV2: Cody (SooperValar), with Claude
