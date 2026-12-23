#!/usr/bin/env bash
# Builds the DoodleOS image (an ISO for a USB stick or a VM) for one architecture with Debian live-build.
# The image starts a live session you can try, and the installer puts DoodleOS on the computer.
#
#   amd64: UEFI PCs (Secure Boot stays on) and older BIOS PCs
#   arm64: UEFI ARM computers (Snapdragon laptops, Ampere, Apple-silicon VMs, Raspberry Pi with UEFI firmware)
#
# Run as root on Debian 13 (the build VM; build-all.sh runs everything). It needs the packages that
# packaging/build-debs.sh and packaging/build-llama.sh make, in DEBS (default: os/out).
#   sudo build/build-iso.sh amd64|arm64 [DEBS]      → out/doodleos-<release>-<arch>.iso
set -euo pipefail
ARCH=${1:-$(dpkg --print-architecture)}
HERE=$(cd "$(dirname "$0")" && pwd); OS=$(cd "$HERE/.." && pwd)
DEBS=$(realpath "${2:-$OS/out}")
OUT=$(realpath -m "${OUT:-$OS/out}")
REL=$(. "$OS/packaging/release.conf"; echo "$RELEASE")
W=${ISO_WORK:-/var/tmp/doodle-iso-$ARCH}
[ "$(id -u)" = 0 ] || { echo "run as root"; exit 1; }
command -v lb >/dev/null || apt-get install -y -q live-build debootstrap >/dev/null

case $ARCH in
  amd64) BOOTLOADERS=grub-efi,grub-pc ;;
  arm64) BOOTLOADERS=grub-efi ;;
  *) echo "unsupported architecture: $ARCH"; exit 1 ;;
esac
pick() { ls -t "$DEBS"/$1 2>/dev/null | head -n1; }
DESKTOP=$(pick 'doodleos-desktop_*_all.deb'); LIVE=$(pick 'doodleos-live_*_all.deb'); LLAMA=$(pick "doodleos-llama_*_$ARCH.deb")
CORE=$(pick "doodleos-core_*_$ARCH.deb"); WHISPER=$(pick "doodleos-whisper_*_$ARCH.deb"); LABWC=$(pick "doodleos-labwc_*_$ARCH.deb")
for f in "$DESKTOP" "$LIVE" "$LLAMA" "$CORE" "$WHISPER" "$LABWC"; do [ -n "$f" ] || { echo "missing packages in $DEBS (build-debs.sh, build-llama.sh, build-whisper.sh, build-labwc.sh, build-core.sh)"; exit 1; }; done

# Nothing may stay mounted inside the build folder (Rosetta builds leave /proc in the chroot)
unmount_all() { { findmnt -rn -o TARGET | grep "^$W/" || true; } | sort -r | while read -r m; do umount -l "$m" 2>/dev/null || true; done; }
trap unmount_all EXIT

# Fresh config each time; downloaded packages are kept between builds.
mkdir -p "$W"; cd "$W"; unmount_all
[ -d cache ] && mv cache /var/tmp/doodle-iso-cache-$ARCH.$$ || true
lb clean --purge >/dev/null 2>&1 || true
rm -rf --one-file-system "$W"/* "$W"/.build "$W"/.lock 2>/dev/null || true
[ -d /var/tmp/doodle-iso-cache-$ARCH.$$ ] && mv /var/tmp/doodle-iso-cache-$ARCH.$$ cache || true

# live-build keeps a copy of the bare system ("bootstrap") and needs it later (installer_chroot). In a Rosetta
# build, rosetta-chroot mounts /proc only while one command runs, so the copy never includes /proc; still,
# refuse to go on if anything is mounted in the chroot when the build starts.
STAGES=bootstrap
if [ -d chroot ] && findmnt -rno TARGET | grep -q "^$W/chroot/"; then
  echo "Something is still mounted inside $W/chroot; unmount it first." >&2; exit 1
fi

# The empty text screen is light too, as on an installed system
LIGHT=$(sed -n 's/^GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT \(.*\)"$/\1/p' "$OS/session/root/etc/default/grub.d/55-doodleos-light.cfg")
[ -n "$LIGHT" ] || { echo "55-doodleos-light.cfg isn't as expected"; exit 1; }
lb config \
  --mode debian --distribution trixie --architecture "$ARCH" \
  --archive-areas "main contrib non-free non-free-firmware" \
  --mirror-bootstrap http://deb.debian.org/debian --mirror-chroot http://deb.debian.org/debian \
  --mirror-binary http://deb.debian.org/debian --mirror-chroot-security http://security.debian.org/debian-security \
  --mirror-binary-security http://security.debian.org/debian-security \
  --security true --updates true --apt-recommends false \
  --apt-options "--yes -o Acquire::Retries=5 -o Acquire::Check-Date=false" \
  --linux-flavours "$ARCH" --bootloaders "$BOOTLOADERS" --uefi-secure-boot enable \
  --firmware-chroot true --firmware-binary false --debian-installer none --memtest none \
  --iso-volume "DoodleOS $REL" --iso-application "DoodleOS" --iso-publisher "DoodleOS" \
  --image-name "doodleos-$REL-$ARCH" --cache-packages true --cache-stages "$STAGES" \
  --bootappend-live "boot=live components console=tty0 plymouth.ignore-serial-consoles quiet splash loglevel=3 vt.global_cursor_default=0 $LIGHT username=doodle hostname=doodleos user-fullname=DoodleOS" \
  >/dev/null

# Our packages go in as a local repository, so apt resolves their dependencies. live-build writes that
# repository's Release file and reads it in the same second, and apt sometimes calls it "not valid yet":
# hence Check-Date=false above (build time only; the installed system keeps apt's normal checks).
mkdir -p config/packages.chroot
cp "$DESKTOP" "$LIVE" "$LLAMA" "$CORE" "$WHISPER" "$LABWC" config/packages.chroot/

# Everything else that's on the image. Recommends are off, so what apps need to work well is listed.
cat > config/package-lists/doodle.list.chroot <<EOF
doodleos-desktop
doodleos-live
doodleos-llama
doodleos-whisper
doodleos-labwc
doodleos-core

# Start-up: Secure Boot-signed GRUB, plus what the installer needs to set it up on the disk
$( [ "$ARCH" = amd64 ] && echo "grub-efi-amd64 grub-efi-amd64-signed grub-pc-bin shim-signed amd64-microcode intel-microcode" )
$( [ "$ARCH" = arm64 ] && echo "grub-efi-arm64 grub-efi-arm64-signed shim-signed" )
efibootmgr os-prober initramfs-tools zstd plymouth plymouth-themes

# Apps
nautilus gnome-text-editor loupe glycin-loaders showtime papers file-roller gnome-disk-utility gnome-calculator
foot chromium chromium-l10n gnome-snapshot baobab

# What apps quietly rely on: settings storage, secure web connections, icons, file access, passwords
dconf-gsettings-backend dconf-service glib-networking librsvg2-common gvfs gvfs-backends gvfs-fuse udisks2 upower
gnome-keyring libpam-gnome-keyring xdg-user-dirs xdg-desktop-portal ca-certificates shared-mime-info
gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-libav gstreamer1.0-pipewire pipewire-alsa
# Sound profiles: built-in speakers and mics on most laptops since 2019 (Intel SOF, Chromebooks) stay silent without alsa-ucm-conf
alsa-ucm-conf alsa-utils usbutils
avahi-daemon libnss-mdns cups cups-client cups-filters ipp-usb system-config-printer
# Screen reader and its voice; drives from other systems (backups, USB sticks)
orca speech-dispatcher speech-dispatcher-espeak-ng exfatprogs ntfs-3g dosfstools
unzip zip 7zip nano less bash-completion sudo locales console-setup keyboard-configuration tzdata curl

# Wi-Fi: NetworkManager can't join any network without wpasupplicant, and only recommends it (the 1.0 ISOs lacked it)
network-manager wpasupplicant

# Fonts for every language
fonts-inter fonts-noto-core fonts-noto-color-emoji fonts-noto-cjk

# Hardware: Wi-Fi, graphics and sound firmware
firmware-linux-free firmware-misc-nonfree firmware-amd-graphics firmware-iwlwifi firmware-realtek
firmware-atheros firmware-brcm80211 firmware-mediatek firmware-sof-signed wireless-regdb
EOF

mkdir -p config/hooks/normal config/includes.chroot/etc/default
cat > config/hooks/normal/9000-doodleos.hook.chroot <<'EOF'
#!/bin/sh
# Inside the image, at the end of the build.
set -e
# Quiet start-up with the DoodleOS name
plymouth-set-default-theme doodleos 2>/dev/null || plymouth-set-default-theme bgrt 2>/dev/null || true
# Documents, Downloads, Pictures… for every new account
xdg-user-dirs-update --force 2>/dev/null || true
# Nothing to clean up later
apt-get clean
rm -rf /var/lib/apt/lists/*_Packages.lz4 /tmp/* 2>/dev/null || true
EOF
chmod 755 config/hooks/normal/9000-doodleos.hook.chroot

# The start-up menu on the stick. live-build writes its own menu while making the image, so a binary hook
# (it runs after that, before the ISO is put together) replaces it with ours.
python3 "$OS/packaging/make-boot-theme.py" --grub config/doodle-grub
cat > config/hooks/normal/9100-doodleos-menu.hook.binary <<'EOF'
#!/usr/bin/env python3
"""Runs inside binary/: our menu entries, theme and timeout. The kernel gets a fixed name
(live/vmlinuz, live/initrd.img) so the install-without-a-USB-stick helpers can find it."""
import pathlib, re, shutil
REL = "@REL@"
g, live = pathlib.Path("boot/grub"), pathlib.Path("live")
cfg = (g / "grub.cfg").read_text()
m = re.search(r"^\s*linux\s+/live/vmlinuz\S*\s+(.*)$", cfg, re.M)
args = m.group(1).strip()
for pat, name in (("vmlinuz-*", "vmlinuz"), ("initrd.img-*", "initrd.img")):
    found = sorted(live.glob(pat))
    if len(found) == 1:
        found[0].rename(live / name)
plain = re.sub(r"\s*\b(quiet|splash)\b", "", args).strip()

def entry(title, a, opts=""):
    return f'menuentry "{title}" {opts}{{\n\tlinux\t/live/vmlinuz {a}\n\tinitrd\t/live/initrd.img\n}}\n'

(g / "grub.cfg").write_text(
    "source /boot/grub/config.cfg\n\n"
    + entry(f"Try or install DoodleOS {REL}", args, "--hotkey=t --id=doodleos ")
    # Everything copied into memory first: the disk it started from is then free to install onto
    + entry("Try or install DoodleOS (load into memory / RAM)", args.replace("boot=live", "boot=live toram", 1), "--hotkey=r ")
    + entry("Basic graphics mode", args + " nomodeset", "--hotkey=b ")
    + entry("Check this USB stick for errors", plain + " verify-checksums", "--hotkey=c ")
    + 'if [ "${grub_platform}" = "efi" ]; then\nmenuentry "Firmware settings" --hotkey=f {\n\tfwsetup\n}\nfi\n'
    + 'menuentry "Turn off" {\n\thalt\n}\n')

# No start-up beep, and no menu: the computer goes straight to the animation. Esc (or Shift) while starting opens the menu.
c = (g / "config.cfg").read_text()
c = re.sub(r"(?m)^\s*(insmod play|play .*)\n", "", c)
if not re.search(r"(?m)^set timeout=", c):
    c = re.sub(r"(?m)^set default=0$", "set default=0\nset gfxpayload=keep\nset timeout_style=hidden\nset timeout=1", c)
(g / "config.cfg").write_text(c)

# Our theme in place of Debian's picture
theme = g / "live-theme"
shutil.rmtree(theme, ignore_errors=True)
shutil.copytree("../config/doodle-grub", theme)
(g / "splash.png").unlink(missing_ok=True)
fonts = [f for f in (theme / "fonts.txt").read_text().split() if f]
load = "".join(f"\tloadfont /boot/grub/live-theme/{f}\n" for f in fonts)
# With Secure Boot on, GRUB reads only its own built-in font and refuses font files ("prohibited by secure
# boot policy"; it sets lockdown=y): then the theme is drawn in that font instead of Inter.
(g / "theme.cfg").write_text(
    "set color_normal=black/light-gray\nset menu_color_normal=black/light-gray\nset menu_color_highlight=black/yellow\n"
    "insmod png\ninsmod gfxterm_background\nbackground_color \"#F2F1E6\"\n"
    "background_image -m stretch /boot/grub/live-theme/splash.png\n"
    + (f'if [ "${{lockdown}}" != y ]; then\n{load}fi\n' if fonts else "")
    + "set theme=/boot/grub/live-theme/theme.txt\n")
EOF
sed -i "s/@REL@/$REL/" config/hooks/normal/9100-doodleos-menu.hook.binary
chmod 755 config/hooks/normal/9100-doodleos-menu.hook.binary

# The image's package lists include DoodleOS's update source (doodleos-desktop adds it), so the build needs
# https://doodleos-updates.kvchub.com/ to be reachable, like Debian's own servers.
lb build 2>&1 | tee build.log | grep -E "^(P:|E:)|error" || true
ISO=$(ls -t "$W"/*.iso 2>/dev/null | head -n1)
[ -n "$ISO" ] || { echo "build failed: see $W/build.log"; tail -40 build.log; exit 1; }
# What the computer can't do without, but which nothing else pulls in. An ISO without them isn't handed out.
for p in wpasupplicant network-manager wireless-regdb firmware-iwlwifi firmware-realtek firmware-mediatek firmware-atheros firmware-brcm80211; do
  grep -qE "^$p(:[a-z0-9]+)?[[:space:]]" binary/live/filesystem.packages || { echo "the ISO lacks $p: Wi-Fi wouldn't work"; exit 1; }
done
mkdir -p "$OUT"
mv "$ISO" "$OUT/doodleos-$REL-$ARCH.iso"
( cd "$OUT" && sha256sum "doodleos-$REL-$ARCH.iso" > "doodleos-$REL-$ARCH.iso.sha256" )
echo "$OUT/doodleos-$REL-$ARCH.iso"
