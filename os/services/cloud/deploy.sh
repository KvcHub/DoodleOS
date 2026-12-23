#!/bin/bash
# Puts the DoodleOS cloud online on Cloudflare's free plan. Run it only when the owner says so: it makes a public service.
#   ./deploy.sh            the first time: makes the database, the file store and the two secrets; later: a new version
# What it makes is remembered in ~/.config/doodleos-cloud (the admin key for cloud-admin.py is in there too: back it up).
# Nothing here needs a payment card, and a full free plan answers with errors instead of a bill.
# Afterwards set CLOUD_URL in packaging/release.conf and publish an update, so that DoodleOS computers know the address.
set -euo pipefail
cd "$(dirname "$0")"
HOST=${CLOUD_HOST:-doodleos-cloud.kvchub.com}
W=$(command -v wrangler || echo "$HOME/.npm-global/bin/wrangler")
export WRANGLER_SEND_METRICS=false
K=$HOME/.config/doodleos-cloud; mkdir -p "$K"; chmod 700 "$K"; umask 077
"$W" whoami >/dev/null || { echo "Sign in first: $W login" >&2; exit 1; }
printf 'This puts the DoodleOS cloud online at https://%s. Type yes to go on: ' "$HOST"; read -r a; [ "$a" = yes ] || exit 1

[ -s "$K/d1" ] || { "$W" d1 create doodleos-cloud | grep -oE '[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}' | head -1 > "$K/d1"; }
[ -s "$K/kv" ] || { "$W" kv namespace create FILES | grep -oE '\b[0-9a-f]{32}\b' | head -1 > "$K/kv"; }
[ -s "$K/d1" ] && [ -s "$K/kv" ] || { echo "The database or the file store couldn't be made." >&2; exit 1; }
# Once made, the pepper must never change: every password check depends on it.
[ -s "$K/secrets.json" ] || printf '{"PEPPER":"%s","ADMIN_KEY":"%s"}\n' "$(openssl rand -hex 16)" "$(openssl rand -hex 24)" > "$K/secrets.json"
python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ADMIN_KEY"])' "$K/secrets.json" > "$K/admin-key"

CFG=wrangler.online.toml; trap 'rm -f "$CFG"' EXIT
python3 - "$K" "$HOST" > "$CFG" <<'P'
import pathlib, sys
k, host = pathlib.Path(sys.argv[1]), sys.argv[2]
t = pathlib.Path("wrangler.toml").read_text()
t = t.replace('database_id = "local-until-deployed"', f'database_id = "{(k / "d1").read_text().strip()}"').replace('\nid = "local-until-deployed"', f'\nid = "{(k / "kv").read_text().strip()}"')
t = t.replace("workers_dev = true", f'workers_dev = false\nroutes = [{{ pattern = "{host}", custom_domain = true }}]')
assert "local-until-deployed" not in t
print(t)
P
"$W" d1 execute doodleos-cloud --remote --config "$CFG" --file schema.sql --yes
"$W" deploy --config "$CFG" --secrets-file "$K/secrets.json"
for _ in $(seq 20); do curl -fsS -m 10 "https://$HOST/" && break || sleep 6; done
echo; echo "Online. Manage it with: CLOUD=https://$HOST CLOUD_KEY=$K/admin-key ./cloud-admin.py queue"
