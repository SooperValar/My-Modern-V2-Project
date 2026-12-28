#!/bin/bash
# Prepares this PC for encrypted logins. Changes nothing in the running game: the certificate and the stunnel settings
# only wait in ~/myv2-tls until switch_login.py turns them on. Safe to run again.
#   bash setup.sh          the real certificate
#   bash setup.sh --test   a practice certificate (Let's Encrypt's test service; the game does not accept it)
set -eu
umask 077
NAME=${MYV2_NAME:-myv2astonia.duckdns.org}
HOME_DIR=${MYV2_HOME:-$HOME}
TLS=$HOME_DIR/myv2-tls
DUCK=${MYV2_DUCK:-/mnt/c/Users/Cody/duckdns}
ACME_TAG=3.1.8
ACME_COMMIT=b97f768379c96213161ff2f8d2ae8a67dbf0411b
CA=letsencrypt
[ "${1:-}" = --test ] && CA=letsencrypt_test

say() { printf '\n== %s\n' "$*"; }
[ "$(id -u)" != 0 ] || [ -n "${MYV2_HOME:-}" ] || { echo "Run this as yourself, not with sudo."; exit 1; }

say "1. Programs (Ubuntu may ask for your password)"
missing=()
for p in stunnel4 libsodium-dev curl git openssl; do dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p"); done
if [ ${#missing[@]} -gt 0 ]; then sudo apt-get update -qq; sudo apt-get install -y "${missing[@]}"; else echo "already there"; fi

say "2. The certificate program (acme.sh $ACME_TAG)"
ACME=$HOME_DIR/.acme.sh/acme.sh
if [ ! -x "$ACME" ]; then
	t=$(mktemp -d)
	git clone -q --depth 1 --branch "$ACME_TAG" https://github.com/acmesh-official/acme.sh "$t/acme" 2>/dev/null ||
		git clone -q --depth 1 --branch "v$ACME_TAG" https://github.com/acmesh-official/acme.sh "$t/acme"
	[ "$(git -C "$t/acme" rev-parse HEAD)" = "$ACME_COMMIT" ] || { echo "This is not the acme.sh that was checked. Stopped."; exit 1; }
	(cd "$t/acme" && ./acme.sh --install --nocron --noprofile --home "$HOME_DIR/.acme.sh" >/dev/null)
	rm -rf "$t"
fi
echo "ready"

say "3. The DuckDNS token (it proves to Let's Encrypt that the name is yours)"
uuid='[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
found=$( { [ -d "$DUCK" ] && find "$DUCK" -maxdepth 1 -type f -size -200k -exec cat {} + | tr -d '\000' | grep -oE "$uuid" | sort -u; } || true)
if [ -n "$found" ] && [ "$(printf '%s\n' "$found" | wc -l)" = 1 ]; then
	DuckDNS_Token=$found; echo "found in your duckdns folder"
else
	read -rsp "Paste the token from duckdns.org (nothing shows): " DuckDNS_Token; echo
fi
export DuckDNS_Token

say "4. The certificate for $NAME (takes a minute or two)"
mkdir -p "$TLS"
rc=0
"$ACME" --home "$HOME_DIR/.acme.sh" --issue --server "$CA" --dns dns_duckdns -d "$NAME" --keylength ec-384 >"$TLS/setup.log" 2>&1 || rc=$?
# 2 = there is one already and it is still good
if [ $rc != 0 ] && [ $rc != 2 ]; then
	echo "No certificate. The last lines (without the token):"; tail -5 "$TLS/setup.log" | sed -E "s/$uuid/(token)/g"; exit 1
fi
"$ACME" --home "$HOME_DIR/.acme.sh" --install-cert --ecc -d "$NAME" --fullchain-file "$TLS/cert.pem" --key-file "$TLS/key.pem" >/dev/null
rm -f "$TLS/setup.log"
chmod 600 "$TLS/key.pem"
openssl x509 -in "$TLS/cert.pem" -noout -enddate | sed 's/notAfter=/good until /'

say "5. The stunnel settings (not switched on yet)"
if [ ! -e "$TLS/stunnel.conf" ]; then
	cat > "$TLS/stunnel.conf.ready" <<C
foreground = no
pid = $TLS/stunnel.pid
output = $TLS/stunnel.log
debug = 4
sslVersionMin = TLSv1.2
socket = l:TCP_NODELAY=1
socket = r:TCP_NODELAY=1
[myv2]
accept = 0.0.0.0:5555
connect = 127.0.0.1:5565
protocol = proxy
cert = $TLS/cert.pem
key = $TLS/key.pem
TIMEOUTclose = 0
C
fi
[ "$CA" = letsencrypt ] || { echo "This was the practice certificate. Run it again without --test, after: rm -r ~/.acme.sh/${NAME}_ecc"; exit 0; }
echo; echo "Done. Nothing in the game has changed yet."
