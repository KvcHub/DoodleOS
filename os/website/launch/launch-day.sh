#!/bin/sh
# Launch day in three commands. 2.0 itself opens at 2026-12-23 21:00 UTC (01:00 in Dubai) by itself, whatever happens here.
#
#   sh os/website/launch/launch-day.sh start      downtime on: visitors see "DoodleOS 2.0 is almost here" with a countdown
#   sh os/website/launch/launch-day.sh publish    puts the Academy and the intro in, then uploads the final sites and the
#                                                 source; everything stays hidden until the moment
#   sh os/website/launch/launch-day.sh stop       downtime off: the normal sites again (2.0 still waits for the moment)
#   sh os/website/launch/launch-day.sh check      what's online now
#
# Without "stop", downtime ends by itself at the moment and visitors land straight on 2.0.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd); OS=$(cd "$HERE/../.." && pwd); TOP=$(dirname "$OS")
L=$HOME/.config/doodleos-launch
say() { printf '\n== %s\n' "$*"; }
die() { echo "launch-day: $*" >&2; exit 1; }
early() { [ "$(date -u +%Y%m%d%H%M)" -lt "$1" ]; }
# iCloud can move the project's files off this Mac when its disk is almost full: bring them back before anything reads them
away() { find "$OS" "$TOP/2.0" "$TOP/promo" -type f -flags +dataless ! -name '*.backup' ! -path '*/__pycache__/*' ! -path '*/.wrangler/*' "$@"; }
fetch() {
  n=$(away | wc -l | tr -d ' '); [ "$n" != 0 ] || return 0
  say "Getting $n files back from iCloud"
  away -print0 | xargs -0 -n 1 -P 24 sh -c 'cat "$0" > /dev/null' || true
  [ -z "$(away)" ] || die "some files are still only in iCloud. Is the internet on? Then run this again. Nothing was uploaded."
}
code() { curl -s -m 15 -o /dev/null -w '%{http_code}' "$1"; }

check() {
  bad=0
  say "Sites (as a visitor)"; sh "$HERE/downtime/downtime.sh" status
  if early 202612232100; then
    say "2.0 is still hidden"
    for u in https://doodleos.kvchub.com/_launch/ https://doodleos.kvchub.com/_launch/index.html https://doodleos-switch.kvchub.com/_launch/dl/SwitchToDoodleOS.exe; do
      c=$(code "$u"); [ "$c" = 404 ] && echo "  hidden   $u" || { echo "  PROBLEM  $u answers $c"; bad=1; }; done
    say "The new addresses only say \"Opens December 24\""
    for n in phone academy guides blog help drop; do
      u=https://doodleos-$n.kvchub.com
      if curl -s -m 15 "$u/" | grep -q '<h1>Opens December 24</h1>' && [ "$(code "$u/_launch/index.html")" = 404 ]; then echo "  waiting  $u"; else echo "  PROBLEM  $u"; bad=1; fi
    done
  fi
  if [ -s "$L/status-url" ]; then
    say "Launch status"
    curl -s -m 60 "$(cat "$L/status-url")" | python3 -c '
import sys,re,html
t=sys.stdin.read(); rows=re.findall(r"<b>(.*?)</b><small>(.*?)</small></span><i>(.*?)</i>",t)
for n,_,w in rows: print(f"  {w:8} {html.unescape(n)}")
sys.exit(0 if rows and not any(w=="Problem" for *_,w in rows) else 1)' || bad=1
  fi
  [ "$bad" = 0 ] && printf '\nAll good.\n' || { printf '\nSomething above needs a look.\n'; return 1; }
}

case "${1:-}" in
  start) sh "$HERE/downtime/downtime.sh" on ;;
  stop) sh "$HERE/downtime/downtime.sh" off ;;
  check) check ;;
  publish)
    early 202612232030 || die "too close to the moment (after 20:30 UTC, 00:30 in Dubai). What was uploaded before goes live."
    for f in "$TOP/2.0/doodleos-2.0-amd64.iso" "$TOP/2.0/doodleos-2.0-arm64.iso" "$TOP/2.0/academy/v" "$L/cf-token"; do [ -e "$f" ] || die "$f is missing"; done
    fetch
    say "Academy and intro"; sh "$TOP/promo/site-extras/apply.sh"
    # site first: it builds and checks every page before it uploads anything, and stops if something is wrong
    sh "$HERE/stage.sh" site switch github
    check ;;
  *) sed -n 2,11p "$0"; exit 1 ;;
esac
