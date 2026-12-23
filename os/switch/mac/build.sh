#!/usr/bin/env bash
# The Mac app, on a Mac with Xcode (or its command line tools). packaging/build-switch.sh makes its helper first, on Debian.
#   switch/mac/build.sh        → switch/dist/SwitchToDoodleOS-mac.zip
# With a "Developer ID Application" certificate on this Mac it's signed with it, and with NOTARY_PROFILE (made once with
# "xcrun notarytool store-credentials NAME") Apple checks it too ("notarized"): then it opens without a warning.
# Without them it's signed "ad hoc", and people have to allow it once in System Settings.
set -euo pipefail
cd "$(dirname "$0")"
D=../dist; V=$(. ../../packaging/release.conf; echo "$VERSION"); W=$(mktemp -d); A=$W/SwitchToDoodleOS.app
[ -e "$D/helper-arm64" ] || { echo "run packaging/build-switch.sh on Debian first"; exit 1; }
mkdir -p "$A/Contents/MacOS" "$A/Contents/Resources"
for a in arm64 x86_64; do swiftc -O -target $a-apple-macos12 main.swift -o "$W/$a"; done
lipo -create "$W/arm64" "$W/x86_64" -output "$A/Contents/MacOS/SwitchToDoodleOS"
lipo -create "$D/helper-arm64" "$D/helper-amd64" -output "$A/Contents/MacOS/helper"
sed "s/@VERSION@/$V/" Info.plist > "$A/Contents/Info.plist"
mkdir "$W/icon.iconset"
for s in 16 32 128 256 512; do
  sips -z $s $s "$D/icon.png" --out "$W/icon.iconset/icon_${s}x$s.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$D/icon.png" --out "$W/icon.iconset/icon_${s}x$s@2x.png" >/dev/null
done
iconutil -c icns "$W/icon.iconset" -o "$A/Contents/Resources/icon.icns"
ID=${SIGN_ID:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application: .*\)"$/\1/p' | head -n1)}
if [ -n "$ID" ]; then
  echo "signing as: $ID"
  codesign --force --options runtime --timestamp --sign "$ID" "$A/Contents/MacOS/helper"
  codesign --force --options runtime --timestamp --sign "$ID" "$A"
else
  echo "no Developer ID certificate: signing ad hoc"
  codesign --force --sign - "$A/Contents/MacOS/helper"
  codesign --force --sign - "$A"
fi
codesign --verify --deep --strict "$A"
rm -f "$D/SwitchToDoodleOS-mac.zip"
ditto -c -k --keepParent --norsrc "$A" "$D/SwitchToDoodleOS-mac.zip"
if [ -n "$ID" ] && [ -n "${NOTARY_PROFILE:-}" ]; then
  xcrun notarytool submit "$D/SwitchToDoodleOS-mac.zip" --keychain-profile "$NOTARY_PROFILE" --wait
  xcrun stapler staple "$A"                                          # the answer goes with the app, for Macs without internet
  rm -f "$D/SwitchToDoodleOS-mac.zip"
  ditto -c -k --keepParent --norsrc "$A" "$D/SwitchToDoodleOS-mac.zip"
  spctl --assess --type execute -vv "$A" 2>&1 | head -3
fi
rm -r "$W"
ls -l "$D/SwitchToDoodleOS-mac.zip"
