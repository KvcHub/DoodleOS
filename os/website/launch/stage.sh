#!/bin/sh
# Stages the DoodleOS 2.0 launch: everything goes online now and stays hidden until 2026-12-23 21:00 UTC (24 December,
# 00:00 in UTC+3). Then it all switches at the same second, with nothing left to upload. Run it again whenever 2.0
# changes: each run replaces what was staged before.
#
#   website/launch/stage.sh [PART…]      PARTs: switch site updates github (default: all four, in that order)
#   DRY=1 website/launch/stage.sh …      build everything into $STAGE and upload nothing
#
#   switch   doodleos-switch.kvchub.com: "coming December 24" now, SwitchToDoodleOS's page and downloads at the moment
#   site     doodleos.kvchub.com and the developer site, as 2.0: the film instead of the teaser, the 2.0 downloads, the 2.0
#            changelog; and the parts that become websites of their own (website/split.py: doodleos-phone, -academy,
#            -guides, -blog, -help, -drop), which say "Opens December 24" until then. launch/worker.js switches them.
#   updates  the 2.0 packages on doodleos-updates.kvchub.com: every DoodleOS computer gets 2.0 at the moment
#   github   the source at refs/staging/2.0 and the ISOs in a hidden draft release v2.0; the Worker in
#            website/launch/publisher moves main and publishes the release at the moment
#
# Takes: the ISOs in $ISO_DIR (default: the project's 2.0 folder; .sha256 files are made if missing), the packages of the
# final 2.0 build in the build VM ($VM_OUT, default ~/d20/out: build20.sh with FINAL=1), the film's web copy in
# 2.0/teaser/web, SwitchToDoodleOS from switch/dist. The live sites' own copies (~/.cache/doodleos-site, -dev and
# doodleos-update-repo) stay underneath, unchanged, until the moment.
set -eu
OS=$(cd "$(dirname "$0")/../.." && pwd)
TOP=$(dirname "$OS")
export DOODLE_RELEASE_CONF=$OS/packaging/release-2.0.conf
. "$DOODLE_RELEASE_CONF"
STAGE=${STAGE:-$HOME/.cache/doodleos-stage}
ISO_DIR=${ISO_DIR:-$TOP/2.0}
FILM=${FILM:-$TOP/2.0/teaser/web}
DRY=${DRY:-}
WRANGLER=${WRANGLER:-$HOME/.npm-global/bin/wrangler}
die() { echo "stage: $*" >&2; exit 1; }
say() { printf '\n== %s\n' "$*"; }
[ "$(date -u +%Y%m%d%H%M)" -lt 202612232100 ] || die "the launch moment has passed: publish as usual now (see website/launch/README.md)."
[ "$RELEASE" = 2.0 ] || die "$DOODLE_RELEASE_CONF isn't for 2.0"
mkdir -p "$STAGE"

deploy() {   # deploy WORKER HOST BASE LAUNCH OUT [--plain]
  python3 "$OS/website/launch/build.py" --name "$1" --host "$2" ${6:-} "$3" "$4" "$5"
  if [ -n "$DRY" ]; then echo "(DRY: $1 not uploaded)"; return; fi
  (cd "$5" && WRANGLER_HIDE_BANNER=true "$WRANGLER" deploy -c wrangler.json > deploy.log 2>&1) ||
    { sed 's/\x1b\[[0-9;]*m//g' "$5/deploy.log" >&2; die "Cloudflare refused $1 (above)"; }
  grep -E "Deployed|Version ID" "$5/deploy.log"
}
size() { awk -v b="$(wc -c < "$1")" 'BEGIN { printf "%.1f MB", b / 1e6 }'; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }

part_switch() {
  say "SwitchToDoodleOS's site"
  S=$STAGE/switch D=$OS/switch/dist P=$OS/website/public
  rm -rf "$S"; mkdir -p "$S/site/fonts" "$S/launch/dl"
  for f in SwitchToDoodleOS.exe SwitchToDoodleOS-mac.zip SwitchToDoodleOS-linux.tar.gz icon.png; do [ -s "$D/$f" ] || die "switch/dist/$f is missing"; done
  for d in site launch; do      # until the moment: the page and styles as they are online now ($HOME/.cache/doodleos-switch, if it's there)
    mkdir -p "$S/$d/fonts"
    cp "$OS/website/switch/site/style.css" "$OS/website/switch/site/switch.js" "$P/js/doodle.js" "$P/favicon.svg" "$P/robots.txt" "$P/img/logo.svg" "$D/icon.png" "$S/$d/"
    cp "$P/fonts/Outfit.woff2" "$P/fonts/Inter.woff2" "$P/fonts/OFL-Outfit.txt" "$P/fonts/OFL-Inter.txt" "$S/$d/fonts/"
  done
  cat > "$S/site/_headers" <<'EOF'
/*
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Strict-Transport-Security: max-age=31536000

/dl/*
  Content-Disposition: attachment
  Cache-Control: public, max-age=300
/_launch/dl/*
  Content-Disposition: attachment
  Cache-Control: public, max-age=300
EOF
  cat > "$S/site/404.html" <<EOF
<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Not found · SwitchToDoodleOS</title><link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="/style.css"></head>
<body><div class="festive-bar" role="region" aria-label="Holiday greeting"><span class="festive-bar-in"><span class="festive-pill"><svg class="hd xmas" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.6 1.7)" d="M12.1 2.7q2.42 3.65 4.7 5.8-1.13 .25-2.4 .4 2.36 2.15 4.3 4.5-1.18 .74-2.7 .5 1.39 2.24 4.3 3.9-8.18 .43-16.5 .1 2.88-2.04 4.4-4.1-1.37 .03-2.7-.4 2.7-1.6 4.3-4.6-1.41 .08-2.4-.4 3.16-2.12 4.7-5.7z"/><path d="M12.1 2.7q2.42 3.65 4.7 5.8-1.13 .25-2.4 .4 2.36 2.15 4.3 4.5-1.18 .74-2.7 .5 1.39 2.24 4.3 3.9-8.18 .43-16.5 .1 2.88-2.04 4.4-4.1-1.37 .03-2.7-.4 2.7-1.6 4.3-4.6-1.41 .08-2.4-.4 3.16-2.12 4.7-5.7zM10.9 18.3q.29 1.77-.1 3.1 1.09 .12 2.5 0-.05-1.78 0-3.2"/></svg> Happy Holidays</span><span>SwitchToDoodleOS · Part of DoodleOS</span></span></div><main class="hero wrap"><img class="icon" src="/icon.png" alt="" width="112" height="112"><h1>Nothing here.</h1>
<p class="lead">This address doesn't lead anywhere.</p><div class="get"><a class="btn sun" href="/">SwitchToDoodleOS</a><a class="btn ghost" href="${SITE_URL%/}/">DoodleOS</a></div></main></body></html>
EOF
  fill() {
    sed -e "s|%%SITE%%|${SITE_URL%/}|g" -e "s|%%SWITCH%%|${SWITCH_URL%/}|g" -e "s|%%REPO%%|https://github.com/$GITHUB_REPO|g" \
        -e "s|%%SIZE_EXE%%|$(size "$D/SwitchToDoodleOS.exe")|g" -e "s|%%SHA_EXE%%|$(sha "$D/SwitchToDoodleOS.exe")|g" \
        -e "s|%%SIZE_MAC%%|$(size "$D/SwitchToDoodleOS-mac.zip")|g" -e "s|%%SHA_MAC%%|$(sha "$D/SwitchToDoodleOS-mac.zip")|g" \
        -e "s|%%SIZE_LINUX%%|$(size "$D/SwitchToDoodleOS-linux.tar.gz")|g" -e "s|%%SHA_LINUX%%|$(sha "$D/SwitchToDoodleOS-linux.tar.gz")|g" "$1" > "$2"
    ! grep -n '%%[A-Z_]*%%' "$2" >&2 || die "a placeholder in $1 wasn't filled in"
  }
  fill "$OS/website/switch/site/soon.html" "$S/site/index.html"
  fill "$OS/website/switch/site/index.html" "$S/launch/index.html"
  cp "$S/site/404.html" "$S/site/_headers" "$S/launch/"
  [ ! -d "$HOME/.cache/doodleos-switch" ] || cp -R "$HOME/.cache/doodleos-switch/." "$S/site/"
  cp "$D/SwitchToDoodleOS.exe" "$D/SwitchToDoodleOS-mac.zip" "$D/SwitchToDoodleOS-linux.tar.gz" "$S/launch/dl/"
  host=${SWITCH_URL#https://}; host=${host%%/*}
  deploy doodleos-switch "$host" "$S/site" "$S/launch" "$S/out"
}

changelog() {   # the 2.0 notes (2.0/CHANGELOG-2.0.md) go into docs/CHANGELOG.md, dated, in place of any older copy
  python3 - "$TOP/2.0/CHANGELOG-2.0.md" "$OS/docs/CHANGELOG.md" <<'PY'
import re, sys
from pathlib import Path
new, log = Path(sys.argv[1]).read_text(encoding="utf-8").strip(), Path(sys.argv[2])
new = re.sub(r"^\*Date:.*\*$", "24 December 2026", new, count=1, flags=re.M)
assert new.startswith("## DoodleOS 2.0\n"), "CHANGELOG-2.0.md should start with ## DoodleOS 2.0"
text = log.read_text(encoding="utf-8")
text = re.sub(r"^## DoodleOS 2\.0\n.*?(?=^## )", "", text, flags=re.S | re.M)       # the copy from an earlier run
i = text.index("\n## DoodleOS ") + 1
log.write_text(text[:i] + new + "\n\n" + text[i:], encoding="utf-8")
PY
}

part_site() {
  say "The main site and the developer site, as 2.0"
  isos
  changelog
  V=$STAGE/v2
  rm -rf "$V"
  FILM=$FILM DOODLE_ISO_DIR=$ISO_DIR DOODLE_LAUNCHED=1 "$OS/website/publish-site.sh" --local "$V"
  [ -d "$HOME/.cache/doodleos-site" ] && [ -d "$HOME/.cache/doodleos-dev" ] || die "the live sites' copies are missing"
  E=; [ ! -d "$HOME/.cache/doodleos-early" ] || E="--early $HOME/.cache/doodleos-early"     # the teaser, from its premiere on
  # until the moment, /academy/ is a countdown (the Academy itself is part of the 2.0 site above)
  mkdir -p "$HOME/.cache/doodleos-site/academy" && cp "$OS/website/launch/academy-soon/"* "$HOME/.cache/doodleos-site/academy/"
  deploy doodleos-site doodleos.kvchub.com "$HOME/.cache/doodleos-site" "$V/main" "$HOME/.cache/doodleos-site-out" "$E"
  deploy doodleos-dev doodleos-dev.kvchub.com "$HOME/.cache/doodleos-dev" "$V/dev" "$HOME/.cache/doodleos-dev-out"
  # The websites of their own (split.py). Until the moment, their addresses only say "Opens December 24"; they go online
  # now so that their security certificates are ready.
  for d in "$V"/sites/*/; do
    n=$(basename "$d"); B=$V/soon/$n; mkdir -p "$B/fonts"
    cp "$OS/website/launch/soon-site/"* "$OS/website/public/favicon.svg" "$d/_headers" "$B/"
    cp "$B/index.html" "$B/404.html"; cp "$OS/website/public/fonts/Outfit.woff2" "$B/fonts/"
    deploy "doodleos-$n" "doodleos-$n.kvchub.com" "$B" "$d" "$HOME/.cache/doodleos-$n-out"
  done
}

part_updates() {
  say "The 2.0 update"
  VHOME=$(limactl shell doodle-build sh -c 'echo $HOME')
  R=$STAGE/repo
  DOODLE_UPDATES_FROM=${VM_OUT:-$VHOME/d20/out} "$OS/packaging/publish-updates.sh" --local "$R"
  v=$(awk '$1 == "Package:" { on = ($2 == "doodleos-desktop") } on && $1 == "Version:" { print $2; exit }' "$R/dists/doodleos/main/binary-amd64/Packages")
  case $v in 2.0*) echo "doodleos-desktop $v" ;; *) die "the packages are $v, not 2.0: build with build20.sh first" ;; esac
  [ -d "$HOME/.cache/doodleos-update-repo" ] || die "the live update source's copy (~/.cache/doodleos-update-repo) is missing"
  deploy doodleos-updates doodleos-updates.kvchub.com "$HOME/.cache/doodleos-update-repo" "$R" "$HOME/.cache/doodleos-updates-out" --plain
}

isos() {
  for a in amd64 arm64; do
    iso=doodleos-$RELEASE-$a.iso
    [ -s "$ISO_DIR/$iso" ] || die "$ISO_DIR/$iso is missing"
    if [ ! -s "$ISO_DIR/$iso.sha256" ] || [ "$ISO_DIR/$iso" -nt "$ISO_DIR/$iso.sha256" ]; then
      echo "checksum of ${iso}…"; (cd "$ISO_DIR" && shasum -a 256 "$iso" > "$iso.sha256")
    fi
  done
}

part_github() {
  say "GitHub: the source at refs/staging/2.0, the ISOs in a hidden draft"
  isos
  changelog
  if [ -n "$DRY" ]; then "$OS/packaging/publish-source.sh" --local "$STAGE/source" | tail -1; echo "(DRY: nothing sent to GitHub)"; return; fi
  python3 "$OS/packaging/github-release.py" canwrite "$GITHUB_REPO"
  DOODLE_STAGE_REF=refs/staging/2.0 MESSAGE="DoodleOS 2.0

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>" "$OS/packaging/publish-github.sh" source
  DOODLE_DRAFT=1 DOODLE_RELEASE_NOTES=$OS/packaging/release-notes-2.0.md "$OS/packaging/publish-github.sh" downloads "$ISO_DIR"
  # the Worker that publishes at the moment gets the same token (it changes nothing before then)
  tr -d '[:space:]' < "${DOODLE_GITHUB_TOKEN_FILE:-$HOME/.config/doodleos-github/token}" |
    (cd "$OS/website/launch/publisher" && "$WRANGLER" secret put GITHUB_TOKEN >/dev/null 2>&1) || die "couldn't give the token to the Worker doodleos-launch"
  rm -rf "$OS/website/launch/publisher/.wrangler"
  echo "The Worker doodleos-launch has the token."
}

[ $# -gt 0 ] || set -- switch site updates github
for p in "$@"; do
  case $p in switch|site|updates|github) "part_$p" ;; *) die "unknown part: $p (switch, site, updates or github)" ;; esac
done
# what the sites become a minute after the moment, without this Mac (settle.sh upload)
if [ -z "$DRY" ]; then
  case " $* " in *" site "*|*" switch "*|*" updates "*)
    if [ -s "$HOME/.config/doodleos-launch/cf-token" ]; then say "The plain 2.0 sites, for a minute after the moment"; sh "$OS/website/launch/settle.sh" upload
    else echo "WARNING: no Cloudflare token in ~/.config/doodleos-launch/cf-token: the sites settle only if this Mac runs settle.sh" >&2; fi ;;
  esac
fi
say "Staged: $*. It all goes live on 2026-12-23 at 21:00 UTC."
