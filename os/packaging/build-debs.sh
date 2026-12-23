#!/usr/bin/env bash
# Builds the DoodleOS packages that are the same on every architecture (build-core.sh and build-llama.sh make the
# native ones):
#   doodleos-desktop  the desktop: shell, apps, services, session, login screen
#   doodleos-live     only on the USB stick: installer, live-session autologin. The installer removes it.
# Usage (on Debian 13): ./build-debs.sh [OUTDIR]     needs: dpkg-dev python3-pywayland python3-cairo libwayland-dev nodejs plymouth-themes fonts-inter
set -euo pipefail
cd "$(dirname "$0")"
OS=$(cd .. && pwd)
OUT=$(realpath -m "${1:-$OS/out}")
VERSION=${DOODLE_VERSION:-$(. "$OS/packaging/release.conf"; echo "$VERSION").$(date -u +%Y%m%d%H%M)}   # build-all.sh sets one for every package
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
mkdir -p "$OUT"

# ------------------------------------------------------------------ doodleos-desktop
D=$W/desktop
mkdir -p "$D/DEBIAN" "$D/usr/lib/doodle/doodled" "$D/usr/lib/doodle/protocols" "$D/usr/share/doodle" "$D/usr/bin" "$D/usr/share/icons/hicolor/scalable/apps"
cp -r "$OS/session/root/." "$D/"
mkdir -p "$D/usr/share/doodle/start" && install -m644 "$OS"/website/public/start/* "$D/usr/share/doodle/start/"   # Doodle Home, the browser's home page
install -m644 "$OS"/services/doodled/*.py "$OS/services/doodled/words.txt" "$D/usr/lib/doodle/doodled/"
install -m755 "$OS/services/doodled/doodled.py" "$D/usr/lib/doodle/doodled/doodled.py"
for b in doodle-shell doodle-app doodlectl doodle-windows doodle-reach doodle-greeter doodle-preview; do install -m755 "$OS/session/bin/$b" "$D/usr/bin/$b"; done
install -m755 "$OS/services/family/doodle-family" "$D/usr/lib/doodle/doodle-family"
install -m755 "$OS/services/keeper/doodle-keeper" "$D/usr/lib/doodle/doodle-keeper"
install -m755 "$OS"/services/bio/{doodle-bio,doodle-face,bio-check} "$D/usr/lib/doodle/"
# doodlerunner, doodle-admin, doodle-open and Doodle Antivirus are native programs: doodleos-core (build-core.sh)
# The SDK: apps made for DoodleOS (.doodle), their runtime, the developer tool and its templates
install -Dm644 "$OS/sdk/lib/doodlepkg.py" "$D/usr/lib/doodle/sdk/doodlepkg.py"
install -Dm755 "$OS/sdk/bin/doodle-run" "$D/usr/bin/doodle-run"
install -Dm755 "$OS/sdk/bin/doodle-sdk" "$D/usr/bin/doodle-sdk"
mkdir -p "$D/usr/share/doodle/sdk" "$D/usr/share/doodle/notary-keys.d" "$D/usr/share/doodle/trusted-developers.d" "$D/usr/share/doodle/apps"
cp -r "$OS/sdk/runtime" "$OS/sdk/templates" "$OS/sdk/preview" "$D/usr/share/doodle/sdk/"   # preview: doodle-sdk run --browser
rm -rf "$D/usr/share/doodle/sdk/preview/__pycache__"
install -Dm644 "$OS/docs/SDK.md" "$D/usr/share/doc/doodleos-sdk/SDK.md"
install -Dm644 "$OS/LICENSE" "$D/usr/share/doc/doodleos-desktop/copyright"
# Doodle Signature: the notary's public key(s), when there is a notary (doodle-notary keygen makes one)
for k in "$OS"/sdk/notary-keys/*.pub; do [ -e "$k" ] && install -m644 "$k" "$D/usr/share/doodle/notary-keys.d/"; done
# DoodleOS's own updates: the signed update source (packaging/publish-updates.sh), once release.conf gives it an
# address. Without one, computers still get Debian's updates and Flathub's, but not DoodleOS's.
UPDATES_URL=$(. "$OS/packaging/release.conf"; printf '%s' "${UPDATES_URL:-}")
if [ -n "$UPDATES_URL" ]; then
  [ -s "$OS/packaging/doodleos-archive-keyring.asc" ] || { echo "release.conf has UPDATES_URL but there's no release key (publish-updates.sh --init)" >&2; exit 1; }
  install -Dm644 "$OS/packaging/doodleos-archive-keyring.asc" "$D/usr/share/keyrings/doodleos-archive-keyring.asc"
  mkdir -p "$D/etc/apt/sources.list.d"
  printf 'Types: deb\nURIs: %s\nSuites: doodleos\nComponents: main\nSigned-By: /usr/share/keyrings/doodleos-archive-keyring.asc\n' \
    "$UPDATES_URL" > "$D/etc/apt/sources.list.d/doodleos.sources"
fi
mkdir -p "$D/etc/doodleos"
NOTARY_URL=$(. "$OS/packaging/release.conf"; printf '%s' "${NOTARY_URL:-}")
if [ -n "$NOTARY_URL" ]; then
  case $NOTARY_URL in https://?*) ;; *) echo "release.conf: NOTARY_URL has to start with https://" >&2; exit 1 ;; esac
  # without its public key, computers couldn't check any ticket the notary signs
  ls "$D"/usr/share/doodle/notary-keys.d/*.pub >/dev/null 2>&1 ||
    { echo "release.conf has NOTARY_URL but sdk/notary-keys/ has no public key (doodle-notary keygen makes it)" >&2; exit 1; }
fi
cat > "$D/etc/doodleos/notary.conf" <<NOTARY
# Where \`doodle-sdk notarize\` sends apps for a Doodle Signature (https://…). Empty: no notary yet.
url=$NOTARY_URL
NOTARY
CLOUD_URL=$(. "$OS/packaging/release.conf"; printf '%s' "${CLOUD_URL:-}")
case $CLOUD_URL in ""|https://?*) ;; *) echo "release.conf: CLOUD_URL has to start with https://" >&2; exit 1 ;; esac
cat > "$D/etc/doodleos/cloud.conf" <<CLOUD
# The DoodleOS cloud: App Store reviews, themes, parental controls from another computer, remote help. Empty: not open yet.
# Run your own (services/cloud in the source code): doodlectl cloud https://…
url=$CLOUD_URL
CLOUD
install -Dm644 /dev/stdin "$D/usr/share/mime/packages/doodleos-app.xml" <<'MIME'
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/x-doodle-app">
    <comment>DoodleOS app</comment>
    <sub-class-of type="application/zip"/>
    <generic-icon name="package-x-generic"/>
    <glob pattern="*.doodle" weight="80"/>
  </mime-type>
</mime-info>
MIME
install -Dm644 /dev/stdin "$D/usr/share/applications/org.doodleos.AppInstaller.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Install App
Comment=Install apps made for DoodleOS
Exec=doodle-run --install %f
Icon=package-x-generic
NoDisplay=true
MimeType=application/x-doodle-app;
DESKTOP
chmod 755 "$D"/usr/bin/* "$D/etc/xdg/labwc/autostart" "$D/etc/xdg/labwc/shutdown" "$D/usr/lib/doodle/auto-update-snapshot" "$D"/usr/lib/doodle/{ask,asker,camera,fresh-home,grub-esc-menu,kiosk-app,offline,startup-sound}
# The web UI (the installer belongs to the live package; dev.html is only for previews)
# SwitchToDoodleOS for the computer used before (packaging/build-switch.sh and switch/mac/build.sh make it). "Bring Your Things" hands it out.
for f in SwitchToDoodleOS.exe SwitchToDoodleOS-mac.zip SwitchToDoodleOS-linux.tar.gz; do
  if [ -e "$OS/switch/dist/$f" ]; then install -Dm644 "$OS/switch/dist/$f" "$D/usr/share/doodleos/switch/$f"; else echo "note: no switch/dist/$f, so people can't get that app from this computer"; fi
done
rsync -a --exclude dev.html --exclude dev.js --exclude apps/installer "$OS/shell/" "$D/usr/share/doodle/shell/"
# Python bindings for the window-list protocol (generated here, so the system doesn't need wayland-dev)
cp "$OS/session/protocols/"*.xml "$D/usr/lib/doodle/protocols/"
# The scanner writes "from ..wayland import WlOutput", so the bindings live in a package (doodleproto)
# whose "wayland" module is pywayland's own core protocol.
P=$D/usr/lib/doodle/protocols/doodleproto
python3 -m pywayland.scanner -i /usr/share/wayland/wayland.xml "$OS/session/protocols/"*.xml -o "$P"
mkdir -p "$P/wayland"; : > "$P/__init__.py"
echo 'from pywayland.protocol.wayland import *  # noqa: F401,F403' > "$P/wayland/__init__.py"
# Start-up screen (needs plymouth-themes on the build machine for the spinner pictures)
python3 "$OS/packaging/make-boot-theme.py" "$D/usr/share/plymouth/themes/doodleos"
# Start-up menu (GRUB) theme: the same one as on the USB stick (needs grub-common for grub-mkfont)
python3 "$OS/packaging/make-boot-theme.py" --grub "$D/usr/share/grub/themes/doodleos"
# Its fonts go in fonts/: grub-mkconfig loads every .pf2 next to theme.txt, which GRUB refuses while Secure
# Boot is on; /etc/grub.d/01_doodle-fonts loads them only when it's off.
mkdir -p "$D/usr/share/grub/themes/doodleos/fonts"
mv "$D/usr/share/grub/themes/doodleos/"*.pf2 "$D/usr/share/grub/themes/doodleos/fonts/" 2>/dev/null || true
rm -f "$D/usr/share/grub/themes/doodleos/fonts.txt"
# App icons from the same drawings the UI uses
node "$OS/packaging/export-icons.mjs" "$D/usr/share/icons/hicolor/scalable/apps" >/dev/null
# Default window-manager config from the default settings (each person's copy is rewritten by doodled)
DOODLE_HOME=$W/home python3 -c "
import sys; sys.path.insert(0, '$OS/services/doodled')
import session
open('$D/etc/xdg/labwc/rc.xml', 'w').write(session.rc_xml())
open('$D/etc/xdg/labwc/environment', 'w').write(session.environment())"
# The sound "Check this computer" plays: two soft notes.
mkdir -p "$D/usr/share/doodle/sounds"
python3 - "$D/usr/share/doodle/sounds/test.wav" <<'PY'
import math, struct, sys, wave
w = wave.open(sys.argv[1], "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); out = bytearray()
for i in range(int(44100 * 1.3)):
    t = i / 44100
    v = sum(math.sin(2 * math.pi * f * (t - s)) * min(1, (t - s) * 80) * math.exp(-3.5 * (t - s)) for f, s in ((523.25, 0), (783.99, 0.28)) if t >= s)
    out += struct.pack("<hh", *(int(9000 * v),) * 2)
w.writeframes(bytes(out)); w.close()
PY
find "$D" -name __pycache__ -prune -exec rm -rf {} + ; find "$D" -name '*.pyc' -delete
# What the system calls itself (About, boot menu). ID stays debian so apps and install scripts that
# check for Debian keep working; DoodleOS is the variant (the os-release way to say "based on").
REL=$(. "$OS/packaging/release.conf"; echo "$VERSION")
mkdir -p "$D/usr/lib"
cat > "$D/usr/lib/os-release" <<EOF
PRETTY_NAME="DoodleOS $REL"
NAME="DoodleOS"
VERSION_ID="$REL"
VERSION="$REL"
VERSION_CODENAME=trixie
ID=debian
VARIANT="DoodleOS"
VARIANT_ID=doodleos
LOGO=doodleos
BUILD_ID="$VERSION"
EOF

cat > "$D/DEBIAN/control" <<EOF
Package: doodleos-desktop
Version: $VERSION
Architecture: all
Maintainer: DoodleOS <packages@doodleos.invalid>
Section: x11
Priority: optional
Depends: doodleos-core (>= 2.0~), fwupd, wayvnc, novnc, ffmpeg, cups, cups-client, cups-filters, avahi-daemon, ipp-usb, system-config-printer, nftables, unattended-upgrades, apparmor, systemd-timesyncd, python3, python3-cryptography, python3-aiortc, gir1.2-soup-3.0, python3-gi, python3-gi-cairo, python3-cairo, python3-pywayland, python3-cffi-backend, gir1.2-gtk-4.0, gir1.2-webkit-6.0, gir1.2-adw-1,
 gir1.2-gtk4layershell-1.0, libgtk4-layer-shell0, labwc, doodleos-labwc, xwayland, greetd, cage, mako-notifier, gtklock, swayidle, wlopm, wlsunset,
 wl-clipboard, libxkbcommon0, grim, slurp, libnotify-bin, wlr-randr, brightnessctl, playerctl, fprintd, gir1.2-polkit-1.0, libpam-modules, pkexec, polkitd, xdg-desktop-portal-wlr,
 xdg-desktop-portal-gtk, network-manager, wpasupplicant, wireless-regdb, bluez, pipewire, pipewire-pulse, wireplumber, libspa-0.2-bluetooth, power-profiles-daemon,
 packagekit, packagekit-tools, flatpak, bubblewrap, btrfs-progs, fonts-inter, adwaita-icon-theme, dbus-user-session, libglib2.0-bin,
 heif-gdk-pixbuf, webp-pixbuf-loader, libavif-gdk-pixbuf, libgdk-pixbuf2.0-bin, heif-thumbnailer, ffmpegthumbnailer,
 desktop-file-utils, xdg-utils, systemd-zram-generator, plymouth, plymouth-themes, libgl1-mesa-dri, libegl-mesa0, libglx-mesa0, mesa-vulkan-drivers,
 wf-recorder, pulseaudio-utils, pipewire-bin, alsa-ucm-conf, alsa-utils, usbutils, pciutils, mesa-utils, udisks2, poppler-utils, python3-numpy, python3-pikepdf, python3-websockets, restic, efibootmgr, wtype, systemd-coredump, libgtk-4-media-gstreamer, gir1.2-gdkpixbuf-2.0,
 doodleos-whisper, orca, speech-dispatcher, speech-dispatcher-espeak-ng, exfatprogs, ntfs-3g, dosfstools,
 tesseract-ocr, tesseract-ocr-eng, tesseract-ocr-osd, sane-utils, sane-airscan, qrencode, avahi-utils, fontconfig, iproute2, cryptsetup-bin,
 gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, python3-gst-1.0, gir1.2-gst-plugins-base-1.0, python3-onnxruntime
Recommends: nautilus, gnome-text-editor, loupe, showtime, papers, file-roller, gnome-disk-utility, gnome-calculator, foot,
 chromium, chromium-l10n, gnome-snapshot, baobab, fonts-noto-core, fonts-noto-color-emoji, fonts-noto-cjk,
 gstreamer1.0-libav, firmware-linux-free
Description: DoodleOS desktop
 A calm, modern desktop with built-in on-device AI: top bar, dock, Spotlight search,
 Launchpad, clipboard history, Control Center, Settings, App Store and login screen.
EOF
cat > "$D/DEBIAN/preinst" <<'EOF'
#!/bin/sh
set -e
# greetd ships its own config.toml; keep it aside and use ours.
if [ "$1" = install ] || [ "$1" = upgrade ]; then
  dpkg-divert --package doodleos-desktop --add --rename --divert /etc/greetd/config.toml.greetd /etc/greetd/config.toml
  dpkg-divert --package doodleos-desktop --add --rename --divert /usr/lib/os-release.debian /usr/lib/os-release
fi
EOF
cat > "$D/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  gtk-update-icon-cache -q -f /usr/share/icons/hicolor 2>/dev/null || true
  # The tool that makes the images leaves its own plain file here, which says Debian. The normal link brings back our name.
  if [ -f /etc/os-release ] && [ ! -L /etc/os-release ] && grep -qx 'IMAGE_ID=live' /etc/os-release; then ln -sfn ../usr/lib/os-release /etc/os-release; fi
  update-mime-database /usr/share/mime 2>/dev/null || true
  # Security: the kernel settings now, the firewall at every start, security updates on their own (Settings
  # can switch the last two off; that choice is the person's, so the file is only written the first time).
  sysctl --system >/dev/null 2>&1 || true
  systemctl enable doodle-family.service doodle-startup-sound.service >/dev/null 2>&1 || true
  systemd-tmpfiles --create doodleos-sound.conf >/dev/null 2>&1 || true
  systemctl restart doodle-family.service >/dev/null 2>&1 || true
  # Restore points and older versions of files, every hour (services/keeper). Does nothing on the USB stick.
  systemctl enable doodle-keeper.timer doodle-goback.service doodle-reset.service >/dev/null 2>&1 || true
  systemctl restart doodle-keeper.timer >/dev/null 2>&1 || true
  # How much each app sends and receives (Settings > What Apps Did)
  systemctl enable doodle-count.service >/dev/null 2>&1 || true
  systemctl restart doodle-count.service >/dev/null 2>&1 || true
  # Fingerprint and face: an account that may use the camera and nothing else, the notes in /run, and the door
  systemd-sysusers doodleos-bio.conf >/dev/null 2>&1 || true
  systemd-tmpfiles --create doodleos-bio.conf >/dev/null 2>&1 || true
  systemctl enable doodle-bio.socket >/dev/null 2>&1 || true
  systemctl stop doodle-bio.service >/dev/null 2>&1 || true
  systemctl restart doodle-bio.socket >/dev/null 2>&1 || true
  systemctl enable doodle-firewall.service >/dev/null 2>&1 || true
  systemctl enable doodle-power-tune.service >/dev/null 2>&1 || true   # battery tuning (Settings › Battery & Power)
  systemctl enable doodle-chromebook-audio.service >/dev/null 2>&1 || true   # Chromebook sound; does nothing elsewhere
  /usr/lib/doodle/chromebook-audio >/dev/null 2>&1 || true
  systemctl start doodle-power-tune.service >/dev/null 2>&1 || true
  systemctl enable fwupd-refresh.timer >/dev/null 2>&1 || true   # the firmware list stays fresh (Settings › Software Update)
  # On already: the new rules now, not after the next restart
  if systemctl is-active -q doodle-firewall.service; then /usr/sbin/nft -f /etc/doodleos/firewall.nft >/dev/null 2>&1 || true; fi
  systemctl start doodle-firewall.service >/dev/null 2>&1 || true
  if [ ! -e /etc/apt/apt.conf.d/20doodleos-auto-upgrades ]; then
    printf '%s\n' '// Written by Settings › Privacy & Security (doodle-admin auto-updates on|off).' \
      '// Security fixes install by themselves, with a snapshot first so they can be undone.' \
      'APT::Periodic::Update-Package-Lists "1";' 'APT::Periodic::Unattended-Upgrade "1";' 'APT::Periodic::AutocleanInterval "7";' \
      > /etc/apt/apt.conf.d/20doodleos-auto-upgrades
  fi
  systemctl enable fstrim.timer >/dev/null 2>&1 || true   # SSDs erase freed blocks (helps "Erase for Good")
  update-desktop-database -q /usr/share/applications 2>/dev/null || true
  systemctl restart systemd-binfmt.service 2>/dev/null || true
  # The desktop that's running is still the old one: Settings › Software Update offers a restart. (Nothing restarts by itself.)
  if [ -n "$2" ] && [ -d /run/systemd/system ]; then
    touch /run/reboot-required
    grep -qxs doodleos-desktop /run/reboot-required.pkgs || echo doodleos-desktop >> /run/reboot-required.pkgs
  fi
  # The login screen replaces any other display manager.
  for dm in gdm3 lightdm sddm; do systemctl disable "$dm.service" 2>/dev/null || true; done
  systemctl enable greetd.service 2>/dev/null || true
  systemctl set-default graphical.target 2>/dev/null || true
  ln -sf /etc/systemd/system/greetd.service /etc/systemd/system/display-manager.service
  # Apps from Flathub (per person; this makes the system-wide remote known too)
  flatpak remote-add --system --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true
  # The greeter user needs to read the shell's files and the video/input devices
  for g in video render input; do getent group "$g" >/dev/null && adduser --quiet _greetd "$g" 2>/dev/null || true; done
  # Before 2.0 every account was in "input", which lets any program read what is typed, also by others
  if [ -n "$2" ] && dpkg --compare-versions "$2" lt 2.0; then
    for u in $(getent group input | cut -d: -f4 | tr , ' '); do
      [ "$(id -u "$u" 2>/dev/null || echo 0)" -ge 1000 ] && gpasswd -d "$u" input >/dev/null 2>&1 || true
    done
  fi
  # The start-up menu theme goes where GRUB can read it before an encrypted disk is unlocked
  if [ -d /boot/grub ] && [ -d /usr/share/grub/themes/doodleos ]; then
    mkdir -p /boot/grub/themes
    rm -rf /boot/grub/themes/doodleos.new
    cp -r /usr/share/grub/themes/doodleos /boot/grub/themes/doodleos.new
    rm -rf /boot/grub/themes/doodleos
    mv /boot/grub/themes/doodleos.new /boot/grub/themes/doodleos
  fi
  if [ -x /usr/sbin/update-grub ] && [ -e /boot/grub/grub.cfg ]; then update-grub >/dev/null 2>&1 || true; fi
fi
EOF
cat > "$D/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] || [ "$1" = purge ]; then
  rm -rf /boot/grub/themes/doodleos
  dpkg-divert --package doodleos-desktop --remove --rename --divert /etc/greetd/config.toml.greetd /etc/greetd/config.toml
  dpkg-divert --package doodleos-desktop --remove --rename --divert /usr/lib/os-release.debian /usr/lib/os-release
fi
EOF
echo "/etc/greetd/config.toml" > "$D/DEBIAN/conffiles"
( cd "$D"; find etc -type f | sed 's|^|/|' | grep -v '^/etc/greetd/config.toml$' >> DEBIAN/conffiles || true )
# "Undo last update": the early-boot part goes into the initramfs, the menu entry into grub.cfg
printf 'activate-noawait update-initramfs\n' > "$D/DEBIAN/triggers"
chmod 755 "$D/DEBIAN/preinst" "$D/DEBIAN/postinst" "$D/DEBIAN/postrm"
find "$D" \( -name '._*' -o -name .DS_Store -o -name __pycache__ \) -prune -exec rm -rf {} +   # a Mac's leftovers
dpkg-deb --root-owner-group -Zxz --build "$D" "$OUT/doodleos-desktop_${VERSION}_all.deb" >/dev/null

# ------------------------------------------------------------------ doodleos-live
L=$W/live
mkdir -p "$L/DEBIAN" "$L/usr/lib/doodle" "$L/usr/share/doodle/shell/apps" "$L/usr/share/applications" "$L/usr/lib/live/config"
install -m755 "$OS/services/installer/doodle-install" "$L/usr/lib/doodle/doodle-install"
# Which copy of the live system starts, and memory mode when it's on an internal disk (in the stick's initramfs)
install -Dm644 "$OS/services/installer/live-boot/9995-doodleos-medium" "$L/usr/lib/live/boot/9995-doodleos-medium"
# "DoodleOS installer" (install from Windows) starts the installer once, even where the firmware ignores BootNext
install -d "$L/usr/lib/systemd/system/multi-user.target.wants"
cat > "$L/usr/lib/systemd/system/doodle-boot-once.service" <<'EOF'
[Unit]
Description=Start the DoodleOS installer partition only once
ConditionPathIsDirectory=/sys/firmware/efi

[Service]
Type=oneshot
ExecStart=/usr/lib/doodle/doodle-install boot-once

[Install]
WantedBy=multi-user.target
EOF
ln -s ../doodle-boot-once.service "$L/usr/lib/systemd/system/multi-user.target.wants/doodle-boot-once.service"
cp -r "$OS/shell/apps/installer" "$L/usr/share/doodle/shell/apps/installer"
cat > "$L/usr/share/applications/doodle-installer.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Install DoodleOS
Comment=Put DoodleOS on this computer
Exec=doodle-app installer
Icon=doodle-installer
Categories=System;
StartupWMClass=org.doodleos.Installer
EOF
cat > "$L/usr/lib/live/config/1200-doodleos" <<'EOF'
#!/bin/sh
# Live session: log straight into the desktop, show the installer, let the installer run as root.
# The live user's name comes from the boot line (username=doodle); live-config's default is "user".
for x in $(cat /proc/cmdline); do case $x in username=*|live-config.username=*) LIVE_USERNAME=${x#*=} ;; esac; done
LIVE_USERNAME=${LIVE_USERNAME:-user}
if ! grep -q '^\[initial_session\]' /etc/greetd/config.toml; then
cat >> /etc/greetd/config.toml <<EOT

[initial_session]
command = "doodle-session"
user = "$LIVE_USERNAME"
EOT
fi
echo "$LIVE_USERNAME ALL=(root) NOPASSWD: /usr/lib/doodle/doodle-install" > /etc/sudoers.d/doodle-live
chmod 440 /etc/sudoers.d/doodle-live
# Pin the installer to the dock for the live session
# (both levels: a ~/.config made by root here would stop the desktop from saving anything else there)
install -d -o "$LIVE_USERNAME" -g "$LIVE_USERNAME" "/home/$LIVE_USERNAME/.config" "/home/$LIVE_USERNAME/.config/doodle" 2>/dev/null || true
[ -e "/home/$LIVE_USERNAME/.config/doodle/settings.json" ] || cat > "/home/$LIVE_USERNAME/.config/doodle/settings.json" <<EOT
{"dock": {"pinned": ["doodle-installer.desktop", "org.gnome.Nautilus.desktop", "chromium.desktop", "foot.desktop", "doodle-settings.desktop"]}, "setup_done": true}
EOT
chown "$LIVE_USERNAME:" "/home/$LIVE_USERNAME/.config/doodle/settings.json" 2>/dev/null || true
EOF
chmod 755 "$L/usr/lib/live/config/1200-doodleos"
cat > "$L/DEBIAN/control" <<EOF
Package: doodleos-live
Version: $VERSION
Architecture: all
Maintainer: DoodleOS <packages@doodleos.invalid>
Section: admin
Priority: optional
Depends: doodleos-desktop (= $VERSION), live-boot, live-config, live-config-systemd, user-setup, live-tools, iproute2, uuid-runtime,
 sudo, squashfs-tools, dosfstools, btrfs-progs, cryptsetup, cryptsetup-initramfs, gdisk, fdisk, parted, efibootmgr, os-prober
Description: DoodleOS live session and installer
 Runs DoodleOS from a USB stick and installs it. Removed by the installer.
EOF
# The initramfs is made again with 9995-doodleos-medium in it
echo "activate-noawait update-initramfs" > "$L/DEBIAN/triggers"
find "$L" \( -name '._*' -o -name .DS_Store -o -name __pycache__ \) -prune -exec rm -rf {} +   # a Mac's leftovers
dpkg-deb --root-owner-group -Zxz --build "$L" "$OUT/doodleos-live_${VERSION}_all.deb" >/dev/null
ls -la "$OUT"/*.deb
