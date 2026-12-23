#!/bin/sh
# After the 2.0 moment: makes 2.0 the plain state of every site, so it no longer goes through the launch Worker.
#
# Until then, every request for something that changes at the moment runs worker.js, and Cloudflare's free plan allows
# 100,000 Worker runs a day for the whole account. Plain files have no such limit. So shortly after the moment this
# takes exactly what stage.sh staged (the deploy folders in ~/.cache), puts the /_early/ and /_launch/ files in their
# places and deploys each site again as plain files. Nothing is rebuilt and nothing new goes online.
#
#   settle.sh              all sites (site, dev, switch, updates and the ones in OWN); a site already settled is skipped
#   settle.sh pause        the stop switch: doodleos-updates serves the 1.05 update source again, so no more computers
#                          take 2.0 (the ones that have it keep it). Then fix, restage the packages, and:
#   settle.sh resume       doodleos-updates serves 2.0 again
#   settle.sh upload       the same plain sites as Cloudflare versions that are NOT live, and tells the Worker
#                          doodleos-launch which ones: at 21:01 UTC on 23 December it makes them live by itself, so this Mac
#                          can be off. stage.sh runs this after every staging. Needs a Cloudflare API token (Account ·
#                          Workers Scripts · Edit) in ~/.config/doodleos-launch/cf-token.
#   settle.sh install      copies this into ~/.cache/doodleos-settle and has this Mac run it at 21:05 UTC on 23 December
#                          (macOS won't let a timed job read the Desktop), with tries again later that night
#   DRY=1 settle.sh …      builds everything and uploads nothing (also before the moment)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
HOME_DIR=$HOME/.cache/doodleos-settle
STAGE=${STAGE:-$HOME/.cache/doodleos-stage}
WRANGLER=${WRANGLER:-$HOME/.npm-global/bin/wrangler}
DRY=${DRY:-}
PATH=/usr/local/bin:/opt/homebrew/bin:$PATH; export PATH
say() { printf '%s  %s\n' "$(date -u +%H:%M:%SZ)" "$*"; }
die() { say "settle: $*" >&2; exit 1; }
after() { [ "$(date -u +%Y%m%d%H%M)" -ge 202612232100 ]; }
mkdir -p "$HOME_DIR"
OWN="phone academy guides blog help drop"      # the parts with a website of their own (split.py): doodleos-NAME.kvchub.com

deploy() {   # deploy NAME HOST DIR [--plain]: DIR as plain files, no gates
  out=$HOME_DIR/out-$1
  python3 "$HERE/build.py" --name "$1" --host "$2" ${4:-} "$3" "$out" || { say "$1: couldn't build"; return 1; }
  first=$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["assets"]["run_worker_first"]))' "$out/wrangler.json")
  say "$1: the Worker still answers for $first patterns (the empty gates and videos)"
  if [ -n "$DRY" ]; then say "(DRY: $1 not uploaded)"; return; fi
  (cd "$out" && WRANGLER_HIDE_BANNER=true "$WRANGLER" deploy -c wrangler.json > deploy.log 2>&1) ||
    { sed 's/\x1b\[[0-9;]*m//g' "$out/deploy.log" >&2; say "Cloudflare refused $1 (above)"; return 1; }
  grep -E "Deployed|Version ID" "$out/deploy.log" | sed 's/^/   /'
}

merged() {   # merged NAME STAGED_OUT: the staged site with /_early/ then /_launch/ laid over it (the later moment wins)
  m=$HOME_DIR/merged-$1
  [ -d "$2/site" ] || return 1
  rm -rf "$m"; cp -R "$2/site" "$m"
  for g in _early _launch; do [ ! -d "$m/$g" ] || rsync -a "$m/$g/" "$m/"; done
  rm -rf "$m/_early" "$m/_launch" "$m/_v"
  # what moved to a website of its own (split.py): the old copy goes, its address leads to the new one
  if [ -f "$m/_redirects" ]; then
    sed -n 's|^/\([a-z-]*\)/\* .*|\1|p; s|^/\([a-z-]*\.html\) .*|\1|p' "$m/_redirects" | while read -r d; do rm -rf "${m:?}/$d"; done
  fi
  echo "$m"
}

live() {   # live NAME: the one version of the Worker NAME that is live now (empty if unknown or split)
  (cd "$HOME_DIR" && WRANGLER_HIDE_BANNER=true "$WRANGLER" deployments status --name "$1" --json 2>/dev/null |
    python3 -c 'import json,sys; v=json.load(sys.stdin)["versions"]; print(v[0]["version_id"] if len(v)==1 else "")' 2>/dev/null) || true
}
planned() {   # planned NAME from|to: from plan.json (settle.sh upload): live when staged, and the plain version for after
  python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], {}).get(sys.argv[3], ""))' "$HOME_DIR/plan.json" "$1" "$2" 2>/dev/null || true
}

settle() {   # settle NAME HOST STAGED_OUT [--plain]
  [ -z "$DRY" ] && [ -f "$HOME_DIR/done-$1" ] && { say "$1: settled already"; return; }
  # The same rule as the Worker doodleos-launch: only a site still exactly as staging left it is switched. One the Worker
  # switched already, or that was changed by hand since (a fix published after the moment, settle.sh pause), is left alone,
  # so a late try of this backup never puts the staged copy back over a fix. settle.sh resume overrides it (force=1).
  if [ -z "$DRY" ] && [ -z "${force:-}" ] && [ -s "$HOME_DIR/plan.json" ]; then
    l=$(live "$1"); to=$(planned "$1" to); from=$(planned "$1" from)
    if [ -z "$l" ]; then say "$1: couldn't read which version is live; left as it is for now (it works through its Worker meanwhile)"; return 1; fi
    if [ "$l" = "$to" ]; then say "$1: switched by the Worker doodleos-launch already"; date -u > "$HOME_DIR/done-$1"; return; fi
    if [ -n "$from" ] && [ "$l" != "$from" ]; then say "$1: changed since staging (${l%%-*}), left as it is"; return; fi
  fi
  m=$(merged "$1" "$3") && [ -d "$m" ] || { say "$1: $3/site is missing (stage first)"; return 1; }
  deploy "$1" "$2" "$m" ${4:-} || return 1
  [ -n "$DRY" ] || date -u > "$HOME_DIR/done-$1"
}

case ${1:-all} in
  all)
    after || [ -n "$DRY" ] || { say "not yet: the moment is 2026-12-23 21:00 UTC"; exit 0; }
    [ ! -f "$HOME_DIR/paused" ] || say "updates are paused: leaving doodleos-updates as it is (settle.sh resume)"
    fail=0
    settle doodleos-site doodleos.kvchub.com "$HOME/.cache/doodleos-site-out" || fail=1
    settle doodleos-dev doodleos-dev.kvchub.com "$HOME/.cache/doodleos-dev-out" || fail=1
    settle doodleos-switch doodleos-switch.kvchub.com "$STAGE/switch/out" || fail=1
    for n in $OWN; do settle "doodleos-$n" "doodleos-$n.kvchub.com" "$HOME/.cache/doodleos-$n-out" || fail=1; done
    [ -f "$HOME_DIR/paused" ] || settle doodleos-updates doodleos-updates.kvchub.com "$HOME/.cache/doodleos-updates-out" --plain || fail=1
    [ $fail = 0 ] || die "something didn't settle (above); the next try runs it again"
    say "all settled" ;;
  pause)
    [ -d "$HOME/.cache/doodleos-update-repo/dists" ] || die "the 1.05 update source (~/.cache/doodleos-update-repo) is missing"
    say "pausing updates: doodleos-updates serves 1.05 again"
    deploy doodleos-updates doodleos-updates.kvchub.com "$HOME/.cache/doodleos-update-repo" --plain || die "not paused (above)"
    [ -n "$DRY" ] || { date -u > "$HOME_DIR/paused"; rm -f "$HOME_DIR/done-doodleos-updates"; }
    say "paused. Computers that have 2.0 keep it; the others stay on 1.05 until: settle.sh resume" ;;
  resume)
    after || [ -n "$DRY" ] || die "before the moment, restage instead: website/launch/stage.sh updates"
    rm -f "$HOME_DIR/paused" "$HOME_DIR/done-doodleos-updates"
    force=1   # puts the staged 2.0 back as it was staged: only when nothing had to be fixed (a fix goes out with publish-updates.sh)
    settle doodleos-updates doodleos-updates.kvchub.com "$HOME/.cache/doodleos-updates-out" --plain || die "not resumed (above)"
    say "resumed: doodleos-updates serves 2.0" ;;
  upload)
    TOKEN=$HOME/.config/doodleos-launch/cf-token
    [ -s "$TOKEN" ] || die "no Cloudflare API token in $TOKEN (Account · Workers Scripts · Edit)"
    plan=$HOME_DIR/plan.json; echo '{}' > "$plan"
    own=; for n in $OWN; do own="$own
doodleos-$n doodleos-$n.kvchub.com $HOME/.cache/doodleos-$n-out"; done
    IFS_WAS=$IFS; IFS='
'
    for w in $own "doodleos-site doodleos.kvchub.com $HOME/.cache/doodleos-site-out" "doodleos-dev doodleos-dev.kvchub.com $HOME/.cache/doodleos-dev-out" \
             "doodleos-switch doodleos-switch.kvchub.com $STAGE/switch/out" "doodleos-updates doodleos-updates.kvchub.com $HOME/.cache/doodleos-updates-out --plain"; do
      IFS=$IFS_WAS; set -- $w
      m=$(merged "$1" "$3") && [ -d "$m" ] || die "$1: $3/site is missing (stage first)"
      out=$HOME_DIR/out-$1
      python3 "$HERE/build.py" --name "$1" --host "$2" ${4:-} "$m" "$out" >/dev/null || die "$1: couldn't build"
      live=$(cd "$HOME_DIR" && WRANGLER_HIDE_BANNER=true "$WRANGLER" deployments status --name "$1" --json 2>/dev/null |
        python3 -c 'import json,sys; v=json.load(sys.stdin)["versions"]; print(v[0]["version_id"] if len(v)==1 else "")') || true
      [ -n "$live" ] || die "$1: couldn't read which version is live"
      if [ -n "$DRY" ]; then say "$1: live $live (DRY: plain version not uploaded)"; continue; fi
      (cd "$out" && WRANGLER_HIDE_BANNER=true "$WRANGLER" versions upload -c wrangler.json --message "2.0 settled (plain files)" > upload.log 2>&1) ||
        { sed 's/\x1b\[[0-9;]*m//g' "$out/upload.log" >&2; die "Cloudflare refused the version of $1 (above)"; }
      to=$(sed -n 's/.*Worker Version ID: *\([0-9a-f-]\{36\}\).*/\1/p' "$out/upload.log" | head -1)
      [ -n "$to" ] || { cat "$out/upload.log" >&2; die "$1: no version id in Cloudflare's answer"; }
      python3 - "$plan" "$1" "$live" "$to" <<'PY'
import json, sys
p, name, frm, to = sys.argv[1:]
d = json.load(open(p)); d[name] = {"from": frm, "to": to}; json.dump(d, open(p, "w"))
PY
      say "$1: live $live, at the moment $to"
    done
    [ -n "$DRY" ] && exit 0
    acct=$(cd "$HOME_DIR" && WRANGLER_HIDE_BANNER=true "$WRANGLER" whoami 2>/dev/null | sed -n 's/.*│ *\([0-9a-f]\{32\}\) *│.*/\1/p' | head -1)
    [ -n "$acct" ] || die "couldn't read the Cloudflare account id"
    P=$HERE/publisher; [ -f "$P/worker.js" ] || P=$(dirname "$HERE")/publisher
    [ -f "$P/worker.js" ] || P=$HOME/Desktop/DoodleOS/os/website/launch/publisher
    for s in SETTLE CF_ACCOUNT CF_TOKEN; do
      case $s in SETTLE) cat "$plan" ;; CF_ACCOUNT) printf %s "$acct" ;; CF_TOKEN) tr -d '[:space:]' < "$TOKEN" ;; esac |
        (cd "$P" && WRANGLER_HIDE_BANNER=true "$WRANGLER" secret put "$s" >/dev/null 2>&1) || die "couldn't give $s to the Worker doodleos-launch"
    done
    rm -rf "$P/.wrangler"
    say "the Worker doodleos-launch makes these live at 21:01 UTC on 23 December, with this Mac off" ;;
  install)
    B=$HOME_DIR/bin; mkdir -p "$B"
    cp "$HERE/settle.sh" "$HERE/build.py" "$HERE/worker.js" "$B/"
    P=$HOME/Library/LaunchAgents/com.kvchub.doodleos-settle.plist
    # 21:05 UTC is this Mac's local time on 23/24 December; then tries again (each skips what is done)
    times=$(for z in 2105 2130 2230 0100 0600; do
      d=23; [ "$z" -ge 2100 ] || d=24
      l=$(TZ=UTC0 date -j -f %Y%m%d%H%M "202612$d$z" +%s | xargs -I{} date -r {} +"%d %H %M")
      set -- $l
      printf '<dict><key>Month</key><integer>12</integer><key>Day</key><integer>%d</integer><key>Hour</key><integer>%d</integer><key>Minute</key><integer>%d</integer></dict>' "${1#0}" "${2#0}" "${3#0}"
    done)
    cat > "$P" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.kvchub.doodleos-settle</string>
<key>ProgramArguments</key><array><string>/bin/sh</string><string>$B/settle.sh</string></array>
<key>StandardOutPath</key><string>$HOME_DIR/log</string><key>StandardErrorPath</key><string>$HOME_DIR/log</string>
<key>StartCalendarInterval</key><array>$times</array>
</dict></plist>
EOF
    plutil -lint "$P" >/dev/null
    launchctl bootout "gui/$(id -u)/com.kvchub.doodleos-settle" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$P"
    say "installed: $P (log: $HOME_DIR/log). Keep this Mac on, awake and online that night." ;;
  *) die "unknown: $1 (all, pause, resume, upload or install)" ;;
esac
