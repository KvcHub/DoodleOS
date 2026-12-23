#!/usr/bin/env bash
# Builds everything: the DoodleOS packages, the AI engine and core programs for each architecture, and the ISOs.
# Runs as root on Debian 13. On an ARM machine the amd64 parts are built in an amd64 chroot, which runs
# through Rosetta (Apple-silicon VMs) or qemu-user (anywhere else, slower).
#   sudo build/build-all.sh [arm64|amd64|all]        → out/doodleos-<release>-<arch>.iso
#   sudo build/build-all.sh engine amd64              only the AI and speech engine packages
#   sudo build/build-all.sh packages                  the packages for both architectures, no ISOs: enough for an update
#   KEEP_CORE=1 …                                     reuse core-program packages already in OUT
set -euo pipefail
WANT=${1:-all}
ENGINE_ONLY=; [ "$WANT" = engine ] && { ENGINE_ONLY=1; WANT=${2:?which architecture}; }
NO_ISO=; [ "$WANT" = packages ] && { NO_ISO=1; WANT=all; }
case $WANT in all|arm64|amd64) ;; *) echo "build-all.sh: unknown: $WANT (arm64, amd64, all, packages, or engine ARCH)" >&2; exit 1 ;; esac
OS=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:-$OS/out}
HOST=$(dpkg --print-architecture)
[ "$(id -u)" = 0 ] || { echo "run as root"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -q --no-install-recommends live-build debootstrap dpkg-dev rsync nodejs python3-pywayland python3-cairo \
  libwayland-dev pkgconf plymouth-themes fonts-inter grub-common >/dev/null
mkdir -p "$OUT"
# One version for every package. Each script asking the clock by itself went wrong: the amd64 chroot has another time zone,
# so its packages could look older than the ones people already have.
. "$OS/packaging/release.conf"
export DOODLE_VERSION=${DOODLE_VERSION:-$VERSION.$(date -u +%Y%m%d%H%M)}
echo "== DoodleOS $DOODLE_VERSION"

if [ -z "$ENGINE_ONLY" ]; then echo "== packages"; bash "$OS/packaging/build-debs.sh" "$OUT"; fi

arches=$([ "$WANT" = all ] && echo "arm64 amd64" || echo "$WANT")

# Rosetta needs /proc inside a chroot before anything runs there; see rosetta-chroot. debootstrap calls chroot
# with a fixed PATH, so the wrapper takes chroot's own place and the real one moves aside (dpkg keeps it there).
rm -f /usr/local/sbin/debootstrap /usr/local/sbin/chroot  # earlier approaches, retired
if [ -e /proc/sys/fs/binfmt_misc/rosetta ]; then
  dpkg-divert --local --rename --divert /usr/sbin/chroot.real --add /usr/sbin/chroot >/dev/null 2>&1
  install -m755 "$OS/build/rosetta-chroot" /usr/sbin/chroot
fi

# A Debian 13 chroot of another architecture, for building the AI engine there.
CHROOT=
foreign_chroot() {
  local a=$1 c=/var/tmp/doodle-chroot-$1
  if [ ! -x "$c/usr/bin/apt-get" ]; then
    echo "== making an $a build chroot (once)"
    if ! ls /proc/sys/fs/binfmt_misc/ | grep -qE "rosetta|qemu-x86_64|qemu-aarch64"; then
      apt-get install -y -q qemu-user-static binfmt-support >/dev/null
    fi
    unmount_chroot "$a"; rm -rf --one-file-system "$c"
    debootstrap --arch "$a" --variant=minbase trixie "$c" http://deb.debian.org/debian
  fi
  mountpoint -q "$c/proc" || mount -t proc proc "$c/proc"
  mountpoint -q "$c/dev" || mount --bind /dev "$c/dev"
  cp /etc/resolv.conf "$c/etc/resolv.conf"
  mkdir -p "$c/src" "$c/out"
  mountpoint -q "$c/src" || mount --bind "$OS" "$c/src"
  mountpoint -q "$c/out" || mount --bind "$OUT" "$c/out"
  CHROOT=$c
}
unmount_chroot() {
  local c=/var/tmp/doodle-chroot-$1 m
  for m in out src dev proc; do while mountpoint -q "$c/$m"; do umount -l "$c/$m"; done; done
}

for a in $arches; do
  for e in llama whisper labwc; do                            # the AI engine, the one that hears speech, the window manager
    ls "$OUT"/doodleos-${e}_*_"$a".deb >/dev/null 2>&1 && continue
    echo "== $e engine ($a)"
    if [ "$a" = "$HOST" ]; then
      bash "$OS/packaging/build-$e.sh" "$OUT"
    else
      foreign_chroot "$a"
      chroot "$CHROOT" /bin/bash -c "apt-get update -q >/dev/null && DOODLE_VERSION=$DOODLE_VERSION bash /src/packaging/build-$e.sh /out"
      unmount_chroot "$a"
    fi
  done
  [ -n "$ENGINE_ONLY" ] && continue
  if [ -n "${KEEP_CORE:-}" ] && ls "$OUT"/doodleos-core_*_"$a".deb >/dev/null 2>&1; then
    echo "== core programs ($a): kept (KEEP_CORE)"
  else
    echo "== core programs ($a)"
    rm -f "$OUT"/doodleos-core_*_"$a".deb
    if [ "$a" = "$HOST" ]; then
      bash "$OS/packaging/build-core.sh" "$OUT"
    else
      foreign_chroot "$a"
      chroot "$CHROOT" /bin/bash -c "apt-get update -q >/dev/null && DOODLE_VERSION=$DOODLE_VERSION bash /src/packaging/build-core.sh /out"
      unmount_chroot "$a"
    fi
  fi
  [ -n "$NO_ISO" ] && continue
  echo "== image ($a)"
  OUT="$OUT" bash "$OS/build/build-iso.sh" "$a" "$OUT"
done
ls -la "$OUT"/*.iso "$OUT"/*.deb 2>/dev/null || true      # `packages` makes no ISO, and that isn't a failure
