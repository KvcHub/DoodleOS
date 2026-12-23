#!/bin/sh
# Install DoodleOS on this computer from the Linux it runs now: no USB stick needed.
#
# It downloads the DoodleOS image to this disk, adds "Install DoodleOS" to the start-up menu and restarts
# into it. The installer then runs entirely from memory, so it can replace this system (or install next
# to it, if there's free space). Nothing changes on the disk until you confirm in the installer; until
# then you can restart back into this system.
#
#   curl -fsSL https://doodleos.kvchub.com/install/from-linux.sh | sudo sh
#   sudo sh from-linux.sh [image.iso | https://…/image.iso]     (without one, it downloads the right image)
#
# Needs: GRUB as the boot loader (most Linux systems), 6 GB of memory, 4 GB of free space.
# With Secure Boot on, this works from Debian and systems based on it; on others, turn Secure Boot off
# for the install (it can go back on afterwards) or use a USB stick.
set -eu

RELEASE=${DOODLE_RELEASE:-1.05}
# Where the images are published
BASE_URL=${DOODLE_BASE_URL:-https://github.com/KvcHub/DoodleOS/releases/download/v1.05}
say() { printf '\033[1m%s\033[0m\n' "$*"; }
die() { printf 'DoodleOS: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run it with sudo"
case $(uname -m) in
	x86_64) ARCH=amd64 ;; aarch64|arm64) ARCH=arm64 ;;
	*) die "DoodleOS runs on x86_64 and ARM64 computers; this one is $(uname -m)" ;;
esac
if [ -n "${1:-}" ]; then SRC=$1
elif [ -n "$BASE_URL" ]; then SRC=$BASE_URL/doodleos-$RELEASE-$ARCH.iso
else die "tell me where the DoodleOS image is: sudo sh from-linux.sh doodleos-$RELEASE-$ARCH.iso (or its https address)"
fi

# ---- can this computer do it?
mem_kb=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
[ "$mem_kb" -ge 5800000 ] || die "the installer runs from memory and needs 6 GB of it; this computer has $((mem_kb / 1024 / 1024)) GB. Use a USB stick instead."
MKCONFIG=$(command -v update-grub || command -v grub2-mkconfig || command -v grub-mkconfig || true)
[ -n "$MKCONFIG" ] && [ -d /etc/grub.d ] || die "this needs GRUB as the boot loader (systemd-boot and others aren't supported yet). Use a USB stick instead."
GRUBREBOOT=$(command -v grub-reboot || command -v grub2-reboot || true)
CFG=$(for f in /boot/grub/grub.cfg /boot/grub2/grub.cfg /boot/efi/EFI/*/grub.cfg; do [ -f "$f" ] && echo "$f" && break; done)
if [ -d /sys/firmware/efi ] && od -An -t u1 /sys/firmware/efi/efivars/SecureBoot-* 2>/dev/null | awk '{exit !($NF==1)}'; then
	if ! grep -qiE '^(ID|ID_LIKE)=.*debian' /etc/os-release; then
		die "Secure Boot is on, and this system's boot loader only starts its own kind of Linux. Turn Secure Boot off in the firmware settings for the install (you can turn it back on afterwards), or use a USB stick."
	fi
fi

# ---- where the image goes: somewhere GRUB can read (not inside an encrypted disk)
pick_dir() {
	for d in /doodleos /boot/doodleos; do
		parent=$(dirname "$d")
		src=$(findmnt -nvo SOURCE -T "$parent")
		fstype=$(findmnt -no FSTYPE -T "$parent")
		case $src in /dev/mapper/*|/dev/dm-*) continue ;; esac            # encrypted or LVM: GRUB may not see it
		case $fstype in ext2|ext3|ext4|btrfs|xfs|vfat) ;; *) continue ;; esac
		avail=$(df -Pk "$parent" | awk 'NR==2 {print $4}')
		[ "$avail" -gt 4200000 ] || continue
		echo "$d"; return 0
	done
	return 1
}
DIR=$(pick_dir) || die "there's no room GRUB can read: it needs 4 GB free on an unencrypted partition. Use a USB stick instead."
mkdir -p "$DIR"
ISO=$DIR/doodleos.iso

# ---- get the image
case $SRC in
	http://*|https://*)
		say "Downloading DoodleOS $RELEASE ($ARCH)…"
		if command -v curl >/dev/null; then
			curl -fL --progress-bar -o "$ISO.part" "$SRC" && curl -fsSL -o "$ISO.sha256" "$SRC.sha256" || die "the download failed"
		else
			wget -q --show-progress -O "$ISO.part" "$SRC" && wget -q -O "$ISO.sha256" "$SRC.sha256" || die "the download failed"
		fi
		want=$(cut -d' ' -f1 "$ISO.sha256"); got=$(sha256sum "$ISO.part" | cut -d' ' -f1)
		[ "$want" = "$got" ] || { rm -f "$ISO.part"; die "the download is damaged (checksum doesn't match); try again"; }
		mv "$ISO.part" "$ISO" ;;
	*)
		[ -f "$SRC" ] || die "no such file: $SRC"
		if [ "$(realpath "$SRC")" != "$(realpath -m "$ISO")" ]; then say "Copying the image…"; cp "$SRC" "$ISO"; fi ;;
esac

# ---- the start-up menu entry
# 42_ sorts after the system's own entries (10_linux … 41_custom), so the computer still starts this system by
# default; the installer starts only when chosen, or once by itself where GRUB can remember that (below).
ENTRY=/etc/grub.d/42_doodleos-install
rm -f /etc/grub.d/09_doodleos-install                                 # left by an older version of this script
UUID=$(findmnt -no UUID -T "$DIR")
REL=$( (command -v grub-mkrelpath >/dev/null && grub-mkrelpath "$ISO") || (command -v grub2-mkrelpath >/dev/null && grub2-mkrelpath "$ISO") || echo "$ISO")
cat > "$ENTRY" <<EOF
#!/bin/sh
# Added by the DoodleOS installer helper. Remove this file and $DIR to undo.
cat <<'MENU'
# Show the menu while the installer is on offer, even where it's normally hidden.
if [ "\${timeout_style}" = hidden ]; then set timeout_style=menu; set timeout=10; fi
if [ "\${timeout}" = 0 ]; then set timeout_style=menu; set timeout=10; fi
menuentry "Install DoodleOS" --class doodleos {
	insmod part_gpt
	insmod part_msdos
	insmod ext2
	insmod btrfs
	insmod xfs
	insmod fat
	insmod iso9660
	insmod loopback
	search --no-floppy --fs-uuid --set=root $UUID
	set iso="$REL"
	loopback loop \$iso
	echo "Starting the DoodleOS installer. Copying it into memory takes a minute…"
	linux (loop)/live/vmlinuz boot=live components console=tty0 plymouth.ignore-serial-consoles findiso=\$iso toram quiet splash loglevel=3 vt.global_cursor_default=0 username=doodle hostname=doodleos
	initrd (loop)/live/initrd.img
}
MENU
EOF
chmod 755 "$ENTRY"
say "Adding \"Install DoodleOS\" to the start-up menu…"
if [ "$(basename "$MKCONFIG")" = update-grub ]; then "$MKCONFIG" >/dev/null 2>&1; else "$MKCONFIG" -o "$CFG" >/dev/null 2>&1; fi

# Start it next time, once. GRUB can only remember that when its settings live on ext4 or FAT.
once=
envfs=$(findmnt -no FSTYPE -T "$(dirname "$CFG")" 2>/dev/null || true)
if [ -n "$GRUBREBOOT" ] && { [ "$envfs" = ext4 ] || [ "$envfs" = ext3 ] || [ "$envfs" = ext2 ] || [ "$envfs" = vfat ]; }; then
	"$GRUBREBOOT" "Install DoodleOS" && once=1
fi

echo
say "Ready."
if [ -n "$once" ]; then
	echo "When you restart, the DoodleOS installer starts by itself (just this once)."
else
	echo "When you restart, the start-up menu shows for 10 seconds: choose \"Install DoodleOS\" there."
	echo "(Otherwise this computer starts as usual.)"
fi
echo "Nothing on the disk changes until you confirm in the installer."
echo "To undo this: sudo rm -r $DIR $ENTRY && sudo $(basename "$MKCONFIG")"
printf 'Restart now? [y/N] '
{ read -r a </dev/tty; } 2>/dev/null || a=n
case $a in y|Y|yes) systemctl reboot ;; esac
