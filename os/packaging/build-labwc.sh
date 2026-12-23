#!/usr/bin/env bash
# Builds DoodleOS's window manager as doodleos-labwc_<version>_<arch>.deb: labwc 0.8.3 (GPL-2.0, the version in Debian 13)
# with our additions in session/labwc/: window animations, and trackpad gestures that follow the fingers.
# It installs to /usr/lib/doodle/labwc, next to Debian's own /usr/bin/labwc: session/root/usr/bin/doodle-session starts
# ours, and Debian's if ours can't start. The package carries the complete source, as the GPL asks.
#
# Run as root on Debian 13 of the architecture you want.   Usage: build-labwc.sh [OUTDIR]
set -euo pipefail
OS=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(realpath -m "${1:-$OS/out}")
ARCH=$(dpkg --print-architecture)
REF=0.8.3
TAR=labwc_$REF.orig.tar.gz
SUM=746be2ff2d0c0c0b795c97fa24c7058f75586685c88a1194c243b6a846f938a5
W=${LABWC_WORK:-/var/tmp/doodle-labwc-$ARCH}
mkdir -p "$OUT" "$W"

export DEBIAN_FRONTEND=noninteractive
apt-get install -y -q --no-install-recommends build-essential meson ninja-build pkgconf dpkg-dev curl ca-certificates python3 gettext cmake \
  libcairo2-dev libdrm-dev libglib2.0-dev libinput-dev libpango1.0-dev libpng-dev librsvg2-dev libsfdo-dev libwlroots-0.18-dev \
  libxkbcommon-dev libxml2-dev wayland-protocols libgtk-3-dev >/dev/null

if ! echo "$SUM  $W/$TAR" | sha256sum -c --status 2>/dev/null; then
  for u in "http://deb.debian.org/debian/pool/main/l/labwc/$TAR" "https://github.com/labwc/labwc/archive/refs/tags/$REF.tar.gz"; do
    curl -fsSL -m 120 "$u" -o "$W/$TAR" && echo "$SUM  $W/$TAR" | sha256sum -c --status && break || true
  done
  echo "$SUM  $W/$TAR" | sha256sum -c --status || { echo "couldn't get labwc $REF's source (or it isn't the one expected)" >&2; exit 1; }
fi
rm -rf "$W/src"; mkdir "$W/src"; tar -xzf "$W/$TAR" -C "$W/src" --strip-components=1
python3 "$OS/session/labwc/apply.py" "$W/src"
export CFLAGS="$(dpkg-buildflags --get CFLAGS) $(dpkg-buildflags --get CPPFLAGS)" LDFLAGS="$(dpkg-buildflags --get LDFLAGS)"
meson setup "$W/src/build" "$W/src" --buildtype=release --prefix=/usr -Dxwayland=enabled -Dman-pages=disabled >"$W/meson.log" || { tail -20 "$W/meson.log" >&2; exit 1; }
ninja -C "$W/src/build" >"$W/ninja.log" || { tail -30 "$W/ninja.log" >&2; exit 1; }

P=$W/pkg; rm -rf "$P"; mkdir -p "$P/DEBIAN" "$P/usr/lib/doodle" "$P/usr/share/doc/doodleos-labwc/source"
install -m755 "$W/src/build/labwc" "$P/usr/lib/doodle/labwc"
strip --strip-unneeded "$P/usr/lib/doodle/labwc"
# The lock screen's extra line ("Touch the fingerprint sensor"): a module for gtklock. It's here because this package is native.
read -ra cf <<<"$CFLAGS $(pkg-config --cflags gtk+-3.0 gmodule-export-2.0)"; read -ra lf <<<"$LDFLAGS"
"${CC:-cc}" -shared -fPIC -Wall "${cf[@]}" "$OS/session/lock-hint.c" "${lf[@]}" $(pkg-config --libs gtk+-3.0) -o "$P/usr/lib/doodle/lock-hint.so"
strip --strip-unneeded "$P/usr/lib/doodle/lock-hint.so"
install -m644 "$OS/session/lock-hint.c" "$P/usr/share/doc/doodleos-labwc/source/"
install -m644 "$W/$TAR" "$OS"/session/labwc/{anim.c,anim.h,apply.py} "$P/usr/share/doc/doodleos-labwc/source/"
cat > "$P/usr/share/doc/doodleos-labwc/copyright" <<'EOF'
This is labwc (https://github.com/labwc/labwc), changed for DoodleOS.
Copyright 2019-2025 Johan Malm and the labwc developers; parts copyright their authors, named in the files.
Changes (anim.c, anim.h and what apply.py puts in): copyright 2026 KVC899. 2026-12-14.

All of it, our changes too, is under the GNU General Public License, version 2, and not under the DoodleOS license:
/usr/share/common-licenses/GPL-2. There is no warranty. lock-hint.c is ours and under the MIT license, as it says itself.
The complete source is in /usr/share/doc/doodleos-labwc/source: labwc as it was published, and our changes
(python3 apply.py FOLDER puts them into the unpacked source).
EOF
mkdir -p "$W/shlibs/debian"; printf "Source: doodleos-labwc\n\nPackage: doodleos-labwc\nArchitecture: any\n" > "$W/shlibs/debian/control"
deps=$(cd "$W/shlibs" && dpkg-shlibdeps -O "$P/usr/lib/doodle/labwc" | sed -n 's/^shlibs:Depends=//p')
[ -n "$deps" ] || { echo "couldn't work out what labwc needs" >&2; exit 1; }
STAMP=${DOODLE_VERSION:-}; STAMP=${STAMP##*.}
cat > "$P/DEBIAN/control" <<EOF
Package: doodleos-labwc
Version: $REF.${STAMP:-$(date -u +%Y%m%d%H%M)}
Architecture: $ARCH
Maintainer: DoodleOS <packages@doodleos.invalid>
Section: x11
Priority: optional
Depends: xwayland, $deps
Homepage: https://labwc.github.io/
Description: the DoodleOS window manager
 labwc with window animations and trackpad gestures. The complete source is in
 /usr/share/doc/doodleos-labwc/source.
EOF
dpkg-deb --root-owner-group -Zxz --build "$P" "$OUT" | sed 's/^/  /'
