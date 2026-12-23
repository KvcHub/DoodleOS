#!/usr/bin/env bash
# SwitchToDoodleOS, the app people run on the computer they used before: one program for Windows, one for Linux, and the part of
# the Mac app that does the work (the rest is made on a Mac: switch/mac/build.sh). As root on Debian 13; any architecture builds all.
#   sudo packaging/build-switch.sh        → switch/dist/
set -euo pipefail
OS=$(cd "$(dirname "$0")/.." && pwd); D=$OS/switch/dist
V=$(. "$OS/packaging/release.conf"; echo "$VERSION"); W=$(mktemp -d); trap 'rm -r "$W"' EXIT
export DEBIAN_FRONTEND=noninteractive HOME=$W GOFLAGS=-mod=vendor CGO_ENABLED=0 GOTOOLCHAIN=local
apt-get install -y -q --no-install-recommends golang-go golang-golang-x-crypto-dev binutils-mingw-w64-x86-64 librsvg2-bin python3 >/dev/null
mkdir -p "$D"; cp -r "$OS/switch/app" "$W/app"; cd "$W/app"
X=vendor/golang.org/x/crypto; mkdir -p $X
cp -r /usr/share/gocode/src/golang.org/x/crypto/{scrypt,pbkdf2} $X/; find $X -name '*_test.go' -delete
printf '%s\n' '# golang.org/x/crypto v0.25.0' '## explicit' golang.org/x/crypto/pbkdf2 golang.org/x/crypto/scrypt > vendor/modules.txt
rsvg-convert -w 1024 "$OS/switch/icon.svg" -o "$D/icon.png"
# Windows: the icon, who made it, and that it needs no administrator
for s in 16 32 48 256; do rsvg-convert -w $s "$OS/switch/icon.svg" -o "$W/$s.png"; done
python3 - "$W" <<'PY'
import struct, sys
w = sys.argv[1]; pics = [(s, open(f"{w}/{s}.png", "rb").read()) for s in (16, 32, 48, 256)]; at = 6 + 16 * len(pics); head = b""
for s, b in pics:
    head += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(b), at); at += len(b)
open(f"{w}/icon.ico", "wb").write(struct.pack("<HHH", 0, 1, len(pics)) + head + b"".join(b for _, b in pics))
PY
cat > "$W/m.xml" <<'X'
<?xml version="1.0" encoding="UTF-8" standalone="yes"?><assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"><trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo><application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings><longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware></windowsSettings></application></assembly>
X
N=$(echo "$V" | tr . ,),0,0
cat > "$W/r.rc" <<X
1 ICON "$W/icon.ico"
1 24 "$W/m.xml"
1 VERSIONINFO FILEVERSION $N PRODUCTVERSION $N
{ BLOCK "StringFileInfo" { BLOCK "040904b0" { VALUE "FileDescription", "SwitchToDoodleOS" VALUE "ProductName", "SwitchToDoodleOS" VALUE "CompanyName", "DoodleOS" VALUE "FileVersion", "$V" VALUE "OriginalFilename", "SwitchToDoodleOS.exe" } }
  BLOCK "VarFileInfo" { VALUE "Translation", 0x409, 1200 } }
X
x86_64-w64-mingw32-windres -O coff -i "$W/r.rc" -o rsrc_windows_amd64.syso
go vet . && GOOS=windows GOARCH=amd64 go vet . && GOOS=darwin go vet .
L="-s -w -buildid= -X main.version=$V"
GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "$L -H=windowsgui" -o "$D/SwitchToDoodleOS.exe" .
for a in amd64 arm64; do GOOS=darwin GOARCH=$a go build -trimpath -ldflags "$L" -o "$D/helper-$a" .; done
T=$W/SwitchToDoodleOS; mkdir "$T"
GOOS=linux GOARCH=amd64 go build -trimpath -ldflags "$L" -o "$T/SwitchToDoodleOS" .
GOOS=linux GOARCH=arm64 go build -trimpath -ldflags "$L" -o "$T/SwitchToDoodleOS-arm64" .
printf '%s\n' 'Open "SwitchToDoodleOS". If your computer shows its contents instead: right-click, then "Run as a Program" or "Open in Terminal" and type ./SwitchToDoodleOS' 'For ARM computers (Raspberry Pi and others) use SwitchToDoodleOS-arm64.' > "$T/READ ME.txt"
tar -C "$W" --owner=0 --group=0 -czf "$D/SwitchToDoodleOS-linux.tar.gz" SwitchToDoodleOS
[ -e "$D/SwitchToDoodleOS-mac.zip" ] && [ ! "$D/SwitchToDoodleOS-mac.zip" -ot "$OS/switch/app/main.go" ] || echo "!! The Mac app is missing or older than the source: run switch/mac/build.sh on a Mac"
ls -l "$D"
