# Hosting the server

How the MyV2 server is run for other players: Ubuntu in WSL on a Windows PC, reached through a home connection.

## Ports

| Port | What | Open to the internet? |
|---|---|---|
| 5555 | The game (`server.c` listens on every address) | Yes: forward this one only |
| 5556 | The control console (`console.c`, 127.0.0.1 only) | Never |
| 8080 / 8090-8099 | The MyV2 Editor (`--host 127.0.0.1`) | Never |

## Letting players reach it

1. The connection needs its own public address (no carrier-grade NAT): the router's WAN address must match what an
   "what is my IP" site shows.
2. Give the PC a fixed address on the home network (a DHCP reservation in the router) and forward TCP 5555 to it.
3. WSL: use mirrored networking (`%USERPROFILE%\.wslconfig`: `[wsl2]` / `networkingMode=mirrored`), so the server sees
   players' real addresses. Add an inbound Windows Firewall rule for TCP 5555 (`New-NetFirewallRule`) and a Hyper-V
   firewall rule for WSL (`New-NetFirewallHyperVRule`), both in an administrator PowerShell. With mirrored networking
   Ubuntu obeys Windows' reserved port ranges, which can include 8080; the editor then picks a free port itself.
4. A server name that follows the home address: a free dynamic DNS name, kept current by a scheduled task. The live
   server is **myv2astonia.duckdns.org**. The DNS token stays on the PC, never in this repo.
5. Check from outside: a port checker, then a real client on another network (a phone hotspot).

## Running it

- The editor (`tools/mapedit/mapedit.py`) starts, stops and restarts the game; `./server loop` restarts after a crash.
- **Start with Windows:** `tools/hosting/` has a scheduled-task script that starts the editor with `--start-server`
  after logon. Nothing runs after a reboot until someone logs on.
- **Backups:** while the editor runs it zips `.dat/*.dat` at 0, 6, 12 and 18 o'clock into a backup folder
  (`--backup-dir`): the last 8, 14 dailies and 8 weeklies.
  To encrypt them, install [age](https://age-encryption.org) (`sudo apt install age`) and run `mapedit.py
  --new-backup-key` once in the server folder: it shows the private key a single time (keep it off the PC) and saves
  only the public key, in `backup-public-key.txt`. Without that file backups are not encrypted, and `backup.log` says so.
  To restore, unpack with `mapedit.py --open-backup <backup> <new folder>` (it asks for the private key), stop the
  server and copy the files into `.dat`.
- **Safety:** run the server and editor as an ordinary user, never root. At most 5 connections from one address
  (`MAX_PER_ADDR`, `client.h`).
- **Logins:** players connect through stunnel (TLS, port 5555), which passes them to the game on 127.0.0.1:5565 with
  their real address (`protocol = proxy`). `tools/login-switch/setup.sh` gets the certificate (Let's Encrypt, DuckDNS)
  and writes `myv2-tls/`; the editor keeps stunnel running and the certificate renewed. Login keys (`.moa` files) and
  the optional passwords are kept only as hashes, in `.dat/auth.dat` (`auth.c`). The editor's Players page resets a lost
  login. `switch_login.py` moves an older server over once, and back. The server needs `libsodium-dev`.
- **Moderation:** `#kick`, `#shutup`, `#addban` / `#delban` / `#listban`, `#black` / `#listblack`, `#nowho`, and the
  editor's Players page (reset, delete, restore). Characters under an hour played and unseen for 30 days are deleted
  daily at 4 o'clock, with a backup (`god_cleanup_new`; `CLEANUP_DAYS` / `CLEANUP_PLAYED` in `data.h`).

## Discord links

The editor (`DiscordLink` in mapedit.py) connects the game and Discord. Each part is switched on by a file in the
server folder; a missing file turns that part off. These files hold secrets: never put them in git.

| File | What |
|---|---|
| `discord-webhook.txt` | #server-status: up / down / crash posts |
| `discord-chat-webhook.txt` | #game-chat: in-game shouts, under the player's name |
| `discord-system-webhook.txt` | #system: announcements, players entering and leaving, [Server] messages |
| `discord-board-webhook.txt` | #status: who is online (every minute) and rankings (every 10 minutes), edited in place |
| `discord-bot.txt` | Discord to game: line 1 a bot token, line 2 the #game-chat channel id. Messages there show in game as "[Discord] Name: text" (bad words refused, 200 characters) |

Each webhook comes from the channel's settings (Integrations > Webhooks). The bot needs a Discord application with
the **Message Content Intent**, invited with *View Channels* and *Read Message History*. The editor reads the channel
every 3 seconds and keeps its place in `control/discord-state.json`.

Game side (console): `feed <since>` (shouts and system messages, a ring of 256), `dshout <name> <text>`, `rankings`.
Gods, imps and invisible characters are left out of the board and the rankings.
