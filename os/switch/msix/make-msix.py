#!/usr/bin/env python3
"""Packs SwitchToDoodleOS.exe as an MSIX for the Microsoft Store (ready, not sent). Unsigned on purpose: the Store
signs what it publishes, so no certificate is needed (and none is bought).

    python3 msix/make-msix.py [OUT.msix]       reads msix/store.conf and dist/SwitchToDoodleOS.exe, dist/icon.png

An MSIX is a zip with three extra parts: AppxManifest.xml (what it is), AppxBlockMap.xml (a SHA-256 of every 64 KiB
of every file, so Windows can check it) and [Content_Types].xml. Files are stored as they are (like MakeAppx /nc), so
each block's hash is of the bytes in the zip. Mac only for the icons (sips)."""
import base64
import hashlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
BLOCK = 65536
conf = dict(l.split("=", 1) for l in (HERE / "store.conf").read_text().splitlines() if "=" in l and not l.startswith("#"))
out = Path(sys.argv[1]) if len(sys.argv) > 1 else DIST / "SwitchToDoodleOS.msix"
if any(v.startswith("PASTE") for v in conf.values()):
    print("note: msix/store.conf still has placeholders; this package is only for checking, not for the Store", file=sys.stderr)

DESC = "Copies your files, bookmarks and settings from this PC to your new DoodleOS computer. It only reads here and changes nothing."
MANIFEST = f'''<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities" IgnorableNamespaces="uap rescap">
  <Identity Name={quoteattr(conf["NAME"])} Publisher={quoteattr(conf["PUBLISHER"])} Version={quoteattr(conf["VERSION"])} ProcessorArchitecture="x64"/>
  <Properties>
    <DisplayName>SwitchToDoodleOS</DisplayName>
    <PublisherDisplayName>{escape(conf["PUBLISHER_NAME"])}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies><TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.26100.0"/></Dependencies>
  <Resources><Resource Language="en-us"/></Resources>
  <Applications>
    <Application Id="SwitchToDoodleOS" Executable="SwitchToDoodleOS.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="SwitchToDoodleOS" Description={quoteattr(DESC)} BackgroundColor="transparent"
        Square150x150Logo="Assets\\Square150x150Logo.png" Square44x44Logo="Assets\\Square44x44Logo.png"/>
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust"/>
    <Capability Name="internetClient"/>
    <Capability Name="privateNetworkClientServer"/>
  </Capabilities>
</Package>
'''
TYPES = '''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="exe" ContentType="application/x-msdownload"/><Default Extension="png" ContentType="image/png"/><Override PartName="/AppxManifest.xml" ContentType="application/vnd.ms-appx.manifest+xml"/><Override PartName="/AppxBlockMap.xml" ContentType="application/vnd.ms-appx.blockmap+xml"/></Types>'''

def icon(src, px, dst):
    subprocess.run(["sips", "-z", str(px), str(px), str(src), "--out", str(dst)], check=True, capture_output=True)
    return dst.read_bytes()

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    parts = [("SwitchToDoodleOS.exe", (DIST / "SwitchToDoodleOS.exe").read_bytes())]
    for name, px in (("Square44x44Logo", 44), ("Square44x44Logo.targetsize-44_altform-unplated", 44), ("Square150x150Logo", 150), ("StoreLogo", 50)):
        parts.append((f"Assets/{name}.png", icon(DIST / "icon.png", px, t / f"{name}.png")))
    parts.append(("AppxManifest.xml", MANIFEST.encode()))
    files = []
    for name, data in parts:
        blocks = "".join(f'<Block Hash="{base64.b64encode(hashlib.sha256(data[i:i + BLOCK]).digest()).decode()}"/>' for i in range(0, len(data), BLOCK))
        files.append(f'<File Name={quoteattr(name.replace("/", chr(92)))} Size="{len(data)}" LfhSize="{30 + len(name.encode())}">{blocks}</File>')
    blockmap = ('<?xml version="1.0" encoding="UTF-8"?>\n<BlockMap xmlns="http://schemas.microsoft.com/appx/2010/blockmap" HashMethod="http://www.w3.org/2001/04/xmlenc#sha256">'
                + "".join(files) + "</BlockMap>")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, data in parts + [("AppxBlockMap.xml", blockmap.encode()), ("[Content_Types].xml", TYPES.encode())]:
            zi = zipfile.ZipInfo(name, date_time=(2026, 12, 24, 0, 0, 0))
            zi.compress_type, zi.create_system, zi.external_attr = zipfile.ZIP_STORED, 0, 0
            z.writestr(zi, data)
    # Check what Windows will check: each local header is where the block map says, and its size is what it says
    raw = out.read_bytes()
    with zipfile.ZipFile(out) as z:
        for zi in z.infolist():
            assert raw[zi.header_offset:zi.header_offset + 4] == b"PK\x03\x04", zi.filename
            n, e = int.from_bytes(raw[zi.header_offset + 26:zi.header_offset + 28], "little"), int.from_bytes(raw[zi.header_offset + 28:zi.header_offset + 30], "little")
            assert e == 0 and n == len(zi.filename.encode()), zi.filename
            assert raw[zi.header_offset + 6:zi.header_offset + 8] == b"\0\0", f"{zi.filename}: data descriptor"
print(f"{out} ({out.stat().st_size // 1024} KB)")
