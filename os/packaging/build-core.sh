#!/usr/bin/env bash
# Builds DoodleOS's native programs as doodleos-core_<version>_<arch>.deb:
#   Rust  doodlerunner (AI service), doodle-admin (the one root helper), doodle-open (program sandbox),
#         doodle-avd (Doodle Antivirus), boot-splash (seamless logo handoff), doodle-crypto (E2EE cloud crypto)
#   C     doodle-avscan (ClamAV's engine)          C++  doodle-avheur (DoodleOS's own detection rules)
# Rust crates come from Debian's packages (librust-*-dev), so the build is offline and reproducible.
# Run as root on Debian 13 of the architecture wanted (build-all.sh uses an amd64 chroot for amd64).
#   build-core.sh [OUTDIR]          CORE_NO_TESTS=1 to skip the tests
set -euo pipefail
OS=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(realpath -m "${1:-$OS/out}")
ARCH=$(dpkg --print-architecture)
VERSION=${DOODLE_VERSION:-$(. "$OS/packaging/release.conf"; echo "$VERSION").$(date -u +%Y%m%d%H%M)}   # build-all.sh sets one for every package
W=${CORE_WORK:-/var/tmp/doodle-core-$ARCH}
mkdir -p "$OUT" "$W"

export DEBIAN_FRONTEND=noninteractive
if [ "$(id -u)" = 0 ]; then
  apt-get install -y -q --no-install-recommends build-essential pkgconf dpkg-dev cargo rustc librust-libc-dev \
    librust-serde-json-dev librust-sha2-dev libssl-dev libclamav-dev zlib1g-dev python3 >/dev/null
fi

# Cargo, offline, from /usr/share/cargo/registry (where Debian's librust-*-dev packages put the crates)
export CARGO_HOME=$W/cargo-home CARGO_TARGET_DIR=$W/target
mkdir -p "$CARGO_HOME"
cat > "$CARGO_HOME/config.toml" <<'EOF'
[source.crates-io]
replace-with = "debian"
[source.debian]
directory = "/usr/share/cargo/registry"
[net]
offline = true
EOF
cp -r "$OS/rust" "$W/rust.src.$$" && rm -rf "$W/rust" && mv "$W/rust.src.$$" "$W/rust"
rm -f "$W/rust/Cargo.lock"
( cd "$W/rust" && cargo build --release -q )
rm -rf "$W/antivirus" && cp -r "$OS/antivirus" "$W/antivirus"
make -s -C "$W/antivirus" clean all CC=cc CXX=c++ >/dev/null
if [ -z "${CORE_NO_TESTS:-}" ]; then
  ( cd "$W/rust" && cargo test --release -q 2>&1 | grep -E "^test result|FAILED|panicked" )
  # Under Rosetta or qemu-user the engines' seccomp filter (native system calls only) stops them, as it should.
  if "$W/antivirus/doodle-avheur" /dev/null >/dev/null 2>&1; then
    DOODLE_AVHEUR="$W/antivirus/doodle-avheur" DOODLE_AVSCAN="$W/antivirus/doodle-avscan" DOODLE_AVD="$CARGO_TARGET_DIR/release/doodle-avd" \
      python3 -m unittest discover -s "$OS/tests" -p test_antivirus.py 2>&1 | tail -1
  else
    echo "antivirus engine tests skipped: emulated build (the sandbox allows only native system calls)"
  fi
fi

P=$W/pkg; rm -rf "$P"; mkdir -p "$P/DEBIAN" "$P/usr/lib/doodle" "$P/usr/bin" "$P/usr/lib/systemd/user"
R=$CARGO_TARGET_DIR/release
install -m755 "$R/doodlerunner" "$R/doodle-admin" "$R/doodle-avd" "$R/boot-splash" "$R/doodle-crypto" "$P/usr/lib/doodle/"
install -m755 "$R/doodle-open" "$P/usr/bin/doodle-open"
install -m755 "$W/antivirus/doodle-avscan" "$W/antivirus/doodle-avheur" "$P/usr/lib/doodle/"
cat > "$P/usr/lib/systemd/user/doodle-avd.service" <<'EOF'
[Unit]
Description=Doodle Antivirus (checks new files; the ClamAV engine loads only when there is something to check)
PartOf=graphical-session.target doodle-session.target
After=doodled.service

[Service]
ExecStart=/usr/lib/doodle/doodle-avd
Nice=10
IOSchedulingClass=idle
Restart=on-failure
RestartSec=2
# The daemon itself only reads, moves files into quarantine and talks to the session.
NoNewPrivileges=yes
LockPersonality=yes
RestrictRealtime=yes
SystemCallArchitectures=native
MemoryHigh=1800M

[Install]
WantedBy=doodle-session.target
EOF
DOC=$P/usr/share/doc/doodleos-core; mkdir -p "$DOC"
cat > "$DOC/copyright" <<'EOF'
DoodleOS core programs. Their license is the DoodleOS Personal License: /usr/share/doc/doodleos-desktop/copyright,
or https://github.com/KvcHub/DoodleOS/blob/main/LICENSE
The virus scanners are the exception.
doodle-avscan links to libclamav (ClamAV, © Cisco Systems, Inc. and contributors), licensed GPL-2.0; doodle-avscan
and doodle-avheur are therefore distributed under GPL-2.0-or-later. Their source is in DoodleOS's os/antivirus.
ClamAV signatures are downloaded by freshclam from the ClamAV project and are not part of this package.
EOF
SIZE=$(du -sk "$P" | cut -f1)
cat > "$P/DEBIAN/control" <<EOF
Package: doodleos-core
Version: $VERSION
Architecture: $ARCH
Maintainer: DoodleOS <packages@doodleos.invalid>
Section: admin
Priority: optional
Installed-Size: $SIZE
Depends: libc6 (>= 2.36), libgcc-s1, libstdc++6 (>= 12), libssl3t64 (>= 3.0.0), zlib1g, libclamav12 (>= 1.4), clamav-freshclam, bubblewrap, passt, nftables, libasound2-plugins, libnotify-bin, pkexec
Breaks: doodleos-desktop (<< 2.0.202612180000)
Replaces: doodleos-desktop (<< 2.0.202612180000)
Description: DoodleOS core programs (Rust, C, C++)
 The on-device AI service, the administrator helper, the sandbox that runs programs from other
 systems, and Doodle Antivirus (real-time protection with ClamAV and DoodleOS's own detection).
EOF
cat > "$P/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  systemctl --global enable doodle-avd.service >/dev/null 2>&1 || true
  # Definitions download in the background; real-time protection uses DoodleOS's own rules until they arrive.
  systemctl enable clamav-freshclam.service >/dev/null 2>&1 || true
  # The updater service checks every hour. Debian also starts a one-off update at boot and once a day, which
  # only fights it for the lock and leaves a failed unit behind: masked, so package upgrades can't bring it back.
  systemctl disable clamav-freshclam-once.service clamav-freshclam-once.timer >/dev/null 2>&1 || true
  systemctl mask clamav-freshclam-once.service clamav-freshclam-once.timer >/dev/null 2>&1 || true
fi
EOF
chmod 755 "$P/DEBIAN/postinst"
cat > "$P/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] || [ "$1" = purge ]; then
  systemctl unmask clamav-freshclam-once.service clamav-freshclam-once.timer >/dev/null 2>&1 || true
fi
EOF
chmod 755 "$P/DEBIAN/postrm"
dpkg-deb --root-owner-group -Zxz --build "$P" "$OUT/doodleos-core_${VERSION}_$ARCH.deb" >/dev/null
echo "$OUT/doodleos-core_${VERSION}_$ARCH.deb"
