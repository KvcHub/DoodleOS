#!/bin/sh
# Pushes a DoodleOS update to every DoodleOS computer. Run it on the Mac after build/build-all.sh: it takes the
# newest DoodleOS packages from the build VM, signs them with the release key, and uploads them to the update
# source (a Cloudflare Worker serving static files, see release.conf). Computers then get the update from Settings › Software Update, or
# by themselves within a day, with a snapshot first so it can be undone.
#
#   packaging/publish-updates.sh --init     once: makes the release key. The secret half stays on this Mac in
#                                           ~/.config/doodleos-release (back it up with backup-release-key.sh: without it, no more updates);
#                                           the public half goes in packaging/doodleos-archive-keyring.asc and
#                                           ships in DoodleOS.
#   packaging/publish-updates.sh            sign and upload the newest build
#   packaging/publish-updates.sh --local D  sign into folder D only (for testing; uploads nothing)
# For tests: DOODLE_RELEASE_KEYS / DOODLE_RELEASE_PUB (other key files), DOODLE_UPDATES_FROM (packages folder in the VM).
set -eu
case ${1:-} in
  ''|--init) ;;
  --local) : "${2:?folder}" ;;
  -h|--help) sed -n '2,/^set -eu/{/^#/s/^# \{0,1\}//p;}' "$0"; exit 0 ;;
  *) echo "publish-updates: unknown option: $1 (nothing was published; see --help)" >&2; exit 1 ;;
esac
OS=$(cd "$(dirname "$0")/.." && pwd)
. "${DOODLE_RELEASE_CONF:-$OS/packaging/release.conf}"
KEYDIR=${DOODLE_RELEASE_KEYS:-$HOME/.config/doodleos-release}
PUB=${DOODLE_RELEASE_PUB:-$OS/packaging/doodleos-archive-keyring.asc}
VM=${DOODLE_BUILD_VM:-doodle-build}
die() { echo "publish-updates: $*" >&2; exit 1; }

VHOME=$(limactl shell "$VM" sh -c 'echo $HOME') || die "the build VM ($VM) isn't running: limactl start $VM"
VT=$VHOME/doodle/.release-tmp      # removed again at the end, key included

cleanup() { limactl shell "$VM" rm -rf "$VT" >/dev/null 2>&1 || true; }
trap cleanup EXIT INT TERM

if [ "${1:-}" = --init ]; then
  [ ! -e "$KEYDIR/secret-key.asc" ] || die "there is already a release key in $KEYDIR. Keep using it: computers only trust that one."
  limactl shell "$VM" sh -c "set -e; rm -rf '$VT'; mkdir -m700 -p '$VT/gnupg'; export GNUPGHOME='$VT/gnupg'
    gpg --batch --pinentry-mode loopback --passphrase '' --quick-gen-key 'DoodleOS updates' ed25519 sign never 2>/dev/null
    gpg --batch --armor --export-secret-keys > '$VT/secret-key.asc'; gpg --batch --armor --export > '$VT/public.asc'"
  mkdir -p "$KEYDIR"; chmod 700 "$KEYDIR"
  limactl copy "$VM:$VT/secret-key.asc" "$KEYDIR/secret-key.asc"; chmod 600 "$KEYDIR/secret-key.asc"
  limactl copy "$VM:$VT/public.asc" "$PUB"
  echo "Release key made. Secret: $KEYDIR/secret-key.asc (back it up: packaging/backup-release-key.sh). Public: $PUB"
  exit 0
fi

[ -s "$KEYDIR/secret-key.asc" ] || die "no release key yet: run $0 --init first."
[ -s "$PUB" ] || die "$PUB is missing: it must be the public half of the release key."
LOCAL=""
if [ "${1:-}" = --local ]; then
  LOCAL=${2:?"--local needs a folder"}
else
  [ -n "$UPDATES_URL" ] && [ -n "$CF_WORKER" ] || die "set UPDATES_URL and CF_WORKER in packaging/release.conf first."
fi

limactl shell "$VM" sh -c "rm -rf '$VT'; mkdir -m700 -p '$VT/gnupg'"
limactl copy "$KEYDIR/secret-key.asc" "$VM:$VT/secret-key.asc"
limactl copy "$OS/packaging/make-update-repo.sh" "$VM:$VT/make-update-repo.sh"
limactl shell "$VM" sh -c "set -e; export GNUPGHOME='$VT/gnupg'; gpg --batch --import '$VT/secret-key.asc' 2>/dev/null
  rm -f '$VT/secret-key.asc'; bash '$VT/make-update-repo.sh' '${DOODLE_UPDATES_FROM:-$VHOME/doodle/out}' '$VT/repo'"

DEST=${LOCAL:-$HOME/.cache/doodleos-update-repo}
rm -rf "$DEST"; mkdir -p "$(dirname "$DEST")"
limactl copy -r "$VM:$VT/repo" "$DEST"
# The repository must be signed by the key DoodleOS ships, or every computer would refuse it.
cmp -s "$DEST/doodleos-archive-keyring.asc" "$PUB" || die "the release key doesn't match $PUB; nothing was uploaded."

# Every package has to be at least as new as the one online, or some computers would never get this update.
ONLINE=$(mktemp -d); trap 'cleanup; rm -rf "$ONLINE"' EXIT INT TERM
for a in amd64 arm64; do
  f=dists/doodleos/main/binary-$a/Packages
  curl -fsS -m 60 "${UPDATES_URL%/}/$f" -o "$ONLINE/$a" 2>/dev/null || curl -fsS -m 60 --doh-url https://1.1.1.1/dns-query "${UPDATES_URL%/}/$f" -o "$ONLINE/$a" ||
    { [ -n "$LOCAL" ] && { echo "note: couldn't compare with what's online" >&2; continue; }; die "couldn't see what's online at $UPDATES_URL; nothing was uploaded."; }
  for p in doodleos-desktop doodleos-core doodleos-llama doodleos-whisper doodleos-labwc; do
    ver() { awk -v p="$p" '$1 == "Package:" { on = ($2 == p) } on && $1 == "Version:" { print $2; exit }' "$1"; }
    old=$(ver "$ONLINE/$a") new=$(ver "$DEST/$f")
    [ -z "$old" ] || limactl shell "$VM" dpkg --compare-versions "$new" ge "$old" || die "$p ($a) is $new, older than $old online: build it again. Nothing was uploaded."
  done
done

if [ -n "$LOCAL" ]; then
  echo "Signed update source in $DEST (not uploaded)."
  exit 0
fi
if [ "$(date -u +%Y%m%d%H%M)" -lt 202612232100 ]; then
  die "the 2.0 update is staged on the update source until 2026-12-23 21:00 UTC; uploading now would remove it. Use website/launch/stage.sh."
fi
# Static files only (no code runs): Cloudflare serves them on UPDATES_URL's host, which it sets up by itself.
HOST=$(printf '%s' "$UPDATES_URL" | sed -E 's#^https://##; s#/.*$##')
CFG=$(dirname "$DEST")/doodleos-updates-wrangler.json
cat > "$CFG" <<EOF
{
  "name": "$CF_WORKER",
  "compatibility_date": "2026-12-01",
  "assets": { "directory": "$DEST" },
  "routes": [ { "pattern": "$HOST", "custom_domain": true } ],
  "workers_dev": false
}
EOF
export WRANGLER_HIDE_BANNER=true
npx --yes wrangler deploy --config "$CFG"
echo "Published. DoodleOS computers will see it at $UPDATES_URL"
