#!/bin/sh
# Downtime for the DoodleOS sites while 2.0 is being put in place. The sites themselves aren't changed: a small Worker
# (worker.js here) sits in front of them on routes and shows "DoodleOS 2.0 is almost here" with a countdown to browsers.
# Downloads, updates, the cloud API and DoodleOS computers pass straight through. It steps aside by itself at the launch
# moment (2026-12-23 21:00 UTC), and the launch Worker (website/launch/publisher) deletes it then.
#
#   sh os/website/launch/downtime/downtime.sh on       start: main, developer, Switch and cloud sites
#   sh os/website/launch/downtime/downtime.sh off      end: the real sites again within seconds
#   sh os/website/launch/downtime/downtime.sh status   which it is now, and the preview link
#
# The preview link (?peek=…) lets one browser see the real sites during downtime. Its key is in
# ~/.config/doodleos-launch/peek-key.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
W=${WRANGLER:-$HOME/.npm-global/bin/wrangler}
K=$HOME/.config/doodleos-launch; mkdir -p "$K"; chmod 700 "$K"
SITES="doodleos.kvchub.com doodleos-dev.kvchub.com doodleos-switch.kvchub.com doodleos-cloud.kvchub.com"
export WRANGLER_HIDE_BANNER=true WRANGLER_SEND_METRICS=false
cd "$HERE"

down() { curl -s -m 10 -o /dev/null -w '%{http_code}' -H 'accept: text/html' -H 'sec-fetch-mode: navigate' "https://$1/?d=$(date +%s)"; }
peek() { [ -s "$K/peek-key" ] && echo "https://doodleos.kvchub.com/?peek=$(cat "$K/peek-key")"; }
show() { for s in $SITES; do c=$(down "$s"); [ "$c" = 503 ] && w="downtime page" || w="real site ($c)"; printf '  %-30s %s\n' "$s" "$w"; done; }

case "${1:-status}" in
  on)
    [ "$(date -u +%Y%m%d%H%M)" -lt 202612232100 ] || { echo "The launch moment has passed: downtime would do nothing now." >&2; exit 1; }
    [ -s "$K/peek-key" ] || (umask 077; openssl rand -hex 12 > "$K/peek-key")
    S=$(mktemp); trap 'rm -f "$S"' EXIT; chmod 600 "$S"
    printf '{"PEEK_KEY":"%s"}\n' "$(cat "$K/peek-key")" > "$S"
    "$W" deploy --secrets-file "$S" > deploy.log 2>&1 || { cat deploy.log >&2; echo "Cloudflare refused it (above)." >&2; exit 1; }
    rm -rf .wrangler
    for i in 1 2 3 4 5 6 7 8 9 10 11 12; do [ "$(down doodleos.kvchub.com)" = 503 ] && break; sleep 5; done
    echo "Downtime is ON:"; show
    echo "To see the real sites in your own browser: $(peek)"
    echo "End it with: sh $0 off   (it also ends by itself at 01:00 Dubai, 24 December)";;
  off)
    if "$W" delete --force > deploy.log 2>&1 || grep -qi "not found\|does not exist\|10007" deploy.log; then :; else cat deploy.log >&2; exit 1; fi
    rm -rf .wrangler
    for i in 1 2 3 4 5 6 7 8 9 10 11 12; do [ "$(down doodleos.kvchub.com)" != 503 ] && break; sleep 5; done
    echo "Downtime is OFF:"; show;;
  status)
    show; if [ -s "$K/peek-key" ]; then echo "  Preview link during downtime: $(peek)"; fi;;
  *) sed -n 2,12p "$0"; exit 1;;
esac
