#!/bin/bash
# Runs the DoodleOS cloud on this computer, for trying accounts, sync, the store, themes and remote help without putting
# anything online. Data stays in services/cloud/.wrangler. Other computers on your network can reach it at the address it prints.
#   ./run-local.sh                 only for this computer
#   ./run-local.sh --lan           also for other computers on your network, so use it at home, not in a café. It prints
#                                  what to type on the DoodleOS computer (doodlectl cloud http://ADDRESS:8790)
cd "$(dirname "$0")" || exit 1
PORT=${PORT:-8790}; IP=127.0.0.1; [ "$1" = --lan ] && IP=0.0.0.0
W=$(command -v wrangler || echo "$HOME/.npm-global/bin/wrangler")
[ -f .dev.vars ] || { umask 077; printf 'PEPPER=%s\nADMIN_KEY=%s\n' "$(openssl rand -hex 16)" "$(openssl rand -hex 24)" > .dev.vars; }
WRANGLER_SEND_METRICS=false CI=1 "$W" d1 execute doodleos-cloud --local --file schema.sql >/dev/null 2>&1 || { echo "The tables couldn't be made (wrangler d1 execute)"; exit 1; }
[ $IP = 0.0.0.0 ] && for a in $( (ipconfig getifaddr en0; ipconfig getifaddr en1; hostname -I) 2>/dev/null); do echo "On the DoodleOS computer: doodlectl cloud http://$a:$PORT"; done
WRANGLER_SEND_METRICS=false exec "$W" dev --local --ip $IP --port "$PORT" --var "CLOUD_OPEN:${CLOUD_OPEN:-1}"
