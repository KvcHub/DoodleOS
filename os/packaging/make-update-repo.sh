#!/usr/bin/env bash
# Builds the DoodleOS update source: a signed apt repository holding the newest DoodleOS packages from OUT.
# DoodleOS computers check it with Settings › Software Update and, once a day, by themselves.
#   make-update-repo.sh OUT REPO       GNUPGHOME must hold the release key (publish-updates.sh sets that up)
# Runs on Debian (needs apt-utils, gpg). REPO is replaced.
set -euo pipefail
OUT=$(realpath "$1"); REPO=$(realpath -m "$2")
SUITE=doodleos
# Installed computers get these; doodleos-live only belongs on the USB stick.
SPECS="doodleos-desktop:all doodleos-core:amd64 doodleos-core:arm64 doodleos-llama:amd64 doodleos-llama:arm64 doodleos-whisper:amd64 doodleos-whisper:arm64 doodleos-labwc:amd64 doodleos-labwc:arm64"

newest() {      # the newest build of package $1 for architecture $2
  local best="" bv="" f v
  for f in "$OUT/$1"_*_"$2".deb; do
    [ -e "$f" ] || continue
    v=$(dpkg-deb -f "$f" Version)
    if [ -z "$bv" ] || dpkg --compare-versions "$v" gt "$bv"; then best=$f; bv=$v; fi
  done
  printf '%s' "$best"
}

gpg --batch --list-secret-keys --with-colons 2>/dev/null | grep -q '^sec' || { echo "No release key in GNUPGHOME." >&2; exit 1; }
rm -rf "$REPO"; mkdir -p "$REPO/pool/main"
for s in $SPECS; do
  f=$(newest "${s%%:*}" "${s#*:}")
  [ -n "$f" ] || { echo "No ${s%%:*} package for ${s#*:} in $OUT: build it first (build/build-all.sh)." >&2; exit 1; }
  cp "$f" "$REPO/pool/main/"
  echo "  $(basename "$f")"
done

cd "$REPO"
for a in amd64 arm64; do
  d=dists/$SUITE/main/binary-$a
  mkdir -p "$d"
  apt-ftparchive --arch "$a" packages pool/main > "$d/Packages"     # includes the _all packages
  gzip -9nk "$d/Packages"
done
R=APT::FTPArchive::Release
apt-ftparchive -o $R::Origin=DoodleOS -o $R::Label=DoodleOS -o $R::Suite=$SUITE -o $R::Codename=$SUITE \
  -o "$R::Architectures=amd64 arm64" -o $R::Components=main -o "$R::Description=DoodleOS updates" \
  release "dists/$SUITE" > "$REPO/Release.new"
mv "$REPO/Release.new" "dists/$SUITE/Release"
gpg --batch --yes --clearsign -o "dists/$SUITE/InRelease" "dists/$SUITE/Release"
gpg --batch --yes --armor --detach-sign -o "dists/$SUITE/Release.gpg" "dists/$SUITE/Release"
gpg --batch --armor --export > doodleos-archive-keyring.asc
cat > index.html <<'HTML'
<!doctype html><meta charset="utf-8"><title>DoodleOS updates</title>
<p>This is where DoodleOS computers get their updates. Open Settings › Software Update on DoodleOS to install them.</p>
HTML
echo "Update source ready: $REPO"
