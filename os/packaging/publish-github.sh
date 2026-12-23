#!/bin/sh
# Puts DoodleOS on GitHub, in the public repository GITHUB_REPO from release.conf. Run it on the Mac.
#
#   packaging/publish-github.sh source         the source code, as one commit (what publish-source.sh picks and checks)
#   packaging/publish-github.sh downloads DIR  the ISOs and .sha256 files in DIR and the no-USB scripts, as release v$RELEASE
#
# For a timed launch: DOODLE_STAGE_REF=refs/staging/2.0 pushes the source there instead of main, DOODLE_DRAFT=1 keeps the
# release a hidden draft, DOODLE_RELEASE_NOTES=FILE uses those notes. website/launch/stage.sh sets all three.
#
# Needs ~/.config/doodleos-github/token: a fine-grained token for that one repository, with Contents: Read and write.
set -eu
OS=$(cd "$(dirname "$0")/.." && pwd)
. "${DOODLE_RELEASE_CONF:-$OS/packaging/release.conf}"
die() { echo "publish-github: $*" >&2; exit 1; }
gh() { python3 "$OS/packaging/github-release.py" "$@"; }
[ -n "${GITHUB_REPO:-}" ] || die "set GITHUB_REPO in packaging/release.conf first."
# Only a run that got to the end counts as a success: the Mac's sh forgets the failure when it stops on an unset variable.
W=$(mktemp -d); OK=; trap 'rm -rf "$W"; [ -n "$OK" ] || exit 1' EXIT; trap 'exit 130' INT TERM HUP

case ${1:-} in
source)
  gh check "$GITHUB_REPO"
  "$OS/packaging/publish-source.sh" --local "$W/src" | sed -n 1p
  # GitHub has a front page of its own (docs/front: page.md, and art.html that its pictures are drawn from)
  sed -e "s|%%RELEASE%%|$RELEASE|g" -e "s|%%VERSION%%|$VERSION|g" -e "s|%%SITE%%|${SITE_URL%/}|g" -e "s|%%DEV%%|${DEV_SITE_URL%/}|g" \
      -e "s|%%BASE%%|${DOWNLOADS_URL%/}|g" -e "s|%%REPO%%|https://github.com/$GITHUB_REPO|g" "$OS/docs/front/page.md" > "$W/src/README.md"
  # the three newest versions from docs/CHANGELOG.md, at the bottom of the page
  python3 - "$OS/docs/CHANGELOG.md" "$W/src/README.md" <<'PY'
import re, sys
from pathlib import Path
log, page = Path(sys.argv[1]).read_text(encoding="utf-8"), Path(sys.argv[2])
news = re.findall(r"^## DoodleOS [\d.]+\n.*?(?=^## |\Z)", log, re.S | re.M)[:3]
page.write_text(page.read_text(encoding="utf-8").replace("%%NEWS%%", re.sub("^## ", "### ", "".join(news), flags=re.M).strip()), encoding="utf-8")
PY
  ! grep -n '%%[A-Z_]*%%' "$W/src/README.md" >&2 || die "a placeholder in docs/front/page.md wasn't filled in"
  # No personal git settings: the commits carry no name or e-mail of yours. The token goes in through the environment, unseen by `ps`.
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0
  export GIT_AUTHOR_NAME=DoodleOS GIT_AUTHOR_EMAIL=noreply@doodleos.invalid GIT_COMMITTER_NAME=DoodleOS GIT_COMMITTER_EMAIL=noreply@doodleos.invalid
  T=${DOODLE_GITHUB_TOKEN_FILE:-$HOME/.config/doodleos-github/token}
  export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.https://github.com/.extraHeader
  GIT_CONFIG_VALUE_0="Authorization: Basic $( { printf 'x-access-token:'; tr -d '[:space:]' < "$T"; } | base64 | tr -d '\n')"; export GIT_CONFIG_VALUE_0
  git clone -q "${GITHUB_GIT_URL:-https://github.com/$GITHUB_REPO.git}" "$W/repo" 2>"$W/err" || { cat "$W/err" >&2; die "can't open $GITHUB_REPO"; }
  cd "$W/repo"
  if git rev-parse -q --verify origin/main >/dev/null; then git checkout -q -B main origin/main; fi      # whatever its default branch is
  if [ ! -e os/packaging/release.conf ]; then       # only ever touch a repository that's empty, freshly made, or ours
    other=$(git ls-files | grep -vE '^(README(\.md)?|LICENSE(\.[a-z]+)?|\.gitignore)$' || true)
    [ -z "$other" ] || die "$GITHUB_REPO holds something else, so nothing was changed"
  fi
  git ls-files -z | xargs -0 rm -f
  cp -R "$W/src/." .
  git add -A
  if git diff --cached --quiet 2>/dev/null && git rev-parse -q --verify HEAD >/dev/null; then echo "The source on GitHub is up to date."; OK=1; exit 0; fi
  git commit -q -m "${MESSAGE:-DoodleOS $VERSION}"
  if [ -n "${DOODLE_STAGE_REF:-}" ]; then              # hidden: main moves to it at the launch (website/launch/publisher)
    git push -q -f origin "HEAD:$DOODLE_STAGE_REF"
    echo "Staged at $DOODLE_STAGE_REF: $(git rev-parse HEAD) (on top of main $(git rev-parse HEAD~1 2>/dev/null || echo -))"
  else
    git push -q origin HEAD:refs/heads/main
    echo "Published: https://github.com/$GITHUB_REPO"
  fi ;;
downloads)
  DIR=$(cd "${2:?folder with the ISOs}" && pwd)
  set --
  for a in amd64 arm64; do
    iso=doodleos-$RELEASE-$a.iso
    [ -s "$DIR/$iso" ] && [ -s "$DIR/$iso.sha256" ] || die "$DIR needs $iso and $iso.sha256"
    echo "Checking ${iso}…"
    (cd "$DIR" && shasum -a 256 -c "$iso.sha256" >/dev/null) || die "$iso doesn't match $iso.sha256"
    set -- "$@" "$DIR/$iso" "$DIR/$iso.sha256"
  done
  if [ -n "${DOODLE_RELEASE_NOTES:-}" ]; then          # notes written for this release, e.g. packaging/release-notes-2.0.md
    sed -e "s|%%RELEASE%%|$RELEASE|g" -e "s|%%SITE%%|${SITE_URL%/}|g" -e "s|%%SWITCH%%|${SWITCH_URL%/}|g" \
        -e "s|%%REPO%%|https://github.com/$GITHUB_REPO|g" "$DOODLE_RELEASE_NOTES" > "$W/notes.md"
    ! grep -n '%%[A-Z_]*%%' "$W/notes.md" >&2 || die "a placeholder in $DOODLE_RELEASE_NOTES wasn't filled in"
  else
  cat > "$W/notes.md" <<EOF
DoodleOS is a friendly desktop operating system built on Debian 13. [Website and install guide](${SITE_URL%/}/)

* **doodleos-$RELEASE-amd64.iso**: PCs and laptops with Intel or AMD processors
* **doodleos-$RELEASE-arm64.iso**: ARM64 computers, and virtual machines on Apple-silicon Macs
* **from-windows.ps1** and **from-linux.sh**: install without a USB stick

It needs a UEFI computer with 4 GB of memory and 32 GB of disk space. Once installed, it updates itself to the newest version, $VERSION.

To check a download, compare it with its \`.sha256\` file (\`Get-FileHash\` on Windows, \`shasum -a 256\` on a Mac, \`sha256sum\` on Linux).
The "Source code" files that GitHub adds below hold DoodleOS's own source. Debian's is at [sources.debian.org](https://sources.debian.org).
EOF
  fi
  gh release "$GITHUB_REPO" "v$RELEASE" "DoodleOS $RELEASE" "$W/notes.md" "$@" "$OS/install/from-windows.ps1" "$OS/install/from-linux.sh" ;;
-h|--help|'') sed -n '2,/^set -eu/{/^#/s/^# \{0,1\}//p;}' "$0" ;;
*) die "unknown command: $1 (see --help)" ;;
esac
OK=1
