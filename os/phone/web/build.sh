#!/bin/bash
# Puts the page together that phones open (doodleos.kvchub.com/phone).   ./build.sh OUT-FOLDER
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p "$1"; O=$(cd "$1"; pwd)
cp index.html web.js web.css qr.js manifest.webmanifest icon-*.png app.js app.css ../../services/cloud/public/crypto.js "$O/"
V=$(cat index.html web.js web.css qr.js ../../services/cloud/public/crypto.js manifest.webmanifest app.js app.css sw.js | (sha256sum 2>/dev/null || shasum -a 256) | cut -c1-12)
sed "s/VERSION/doodle-phone-$V/" sw.js > "$O/sw.js"
echo "$O: doodle-phone-$V"
