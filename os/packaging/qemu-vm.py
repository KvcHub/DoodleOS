#!/usr/bin/env python3
"""Test DoodleOS images in QEMU on a Mac or Linux, and drive them like a person would.

  qemu-vm.py start ARCH [ISO]     start a VM (arm64: fast on Apple silicon; amd64: emulated, slower).
                                  With ISO it starts from the image; without, from its disk.
  qemu-vm.py shot FILE.png        screenshot
  qemu-vm.py click X Y            click at screen pixel X,Y (right: rclick, double: dclick)
  qemu-vm.py type TEXT            type text           qemu-vm.py key ret | ctrl-alt-t | shift-tab …
  qemu-vm.py stop                 power off            qemu-vm.py status
  qemu-vm.py serial TEXT          type TEXT + Enter on the serial console (e.g. a disk password asked there)

Options (environment): VM_DIR (default ~/.cache/doodle-vm), VM_MEM (6144), VM_CPUS (4), VM_DISK_GB (40),
VM_SECURE=1 (amd64: Secure Boot firmware), VM_FRESH=1 (new empty disk and firmware settings), VM_VNC=:5,
VM_ISO_AS=usb (the image as a USB stick instead of a DVD),
VM_WINDOW=cocoa,zoom-to-fit=off (a window to use it by hand, on a Mac; closing it switches the machine off).
VM_FW_CODE / VM_FW_VARS: other firmware, and the settings file a new VM starts from. QEMU's own Secure Boot
firmware has no keys, so nothing is checked; to check start-up the way a PC does (Microsoft's keys, Secure
Boot on), use Debian's: VM_SECURE=1 VM_FW_CODE=.../OVMF_CODE_4M.secboot.fd VM_FW_VARS=.../OVMF_VARS_4M.ms.fd
(from the "ovmf" package, which installs on any architecture); on arm64, AAVMF_CODE.ms.fd and
AAVMF_VARS.ms.fd from "qemu-efi-aarch64".
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

DIR = Path(os.environ.get("VM_DIR", Path.home() / ".cache" / "doodle-vm"))
QMP = DIR / "qmp.sock"

def firmware_dir():
    for d in ("/opt/homebrew/share/qemu", "/usr/local/share/qemu", "/usr/share/qemu", "/usr/share/OVMF", "/usr/share/AAVMF"):
        if Path(d).is_dir():
            return Path(d)
    sys.exit("QEMU's UEFI firmware (edk2) wasn't found")

def start(arch, iso=None):
    DIR.mkdir(parents=True, exist_ok=True)
    fw = firmware_dir()
    disk, vars_ = DIR / f"disk-{arch}.qcow2", DIR / f"vars-{arch}.fd"
    if os.environ.get("VM_FRESH") == "1":
        disk.unlink(missing_ok=True)
        vars_.unlink(missing_ok=True)
    if not disk.exists():
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", str(disk), os.environ.get("VM_DISK_GB", "40") + "G"], check=True)
    mem, cpus = os.environ.get("VM_MEM", "6144"), os.environ.get("VM_CPUS", "4")
    apple = sys.platform == "darwin" and os.uname().machine == "arm64"
    if arch == "arm64":
        code = Path(os.environ.get("VM_FW_CODE") or fw / "edk2-aarch64-code.fd")
        if not vars_.exists() and os.environ.get("VM_FW_VARS"):
            shutil.copy(os.environ["VM_FW_VARS"], vars_)
        elif not vars_.exists():
            with open(vars_, "wb") as f:
                f.truncate(64 * 1024 * 1024)
        cmd = ["qemu-system-aarch64", "-M", "virt", "-accel", "hvf" if apple else "tcg", "-cpu", "host" if apple else "max",
               "-device", "virtio-gpu-pci,xres=1440,yres=900"]
    else:
        secure = os.environ.get("VM_SECURE") == "1"
        code = Path(os.environ.get("VM_FW_CODE") or fw / ("edk2-x86_64-secure-code.fd" if secure else "edk2-x86_64-code.fd"))
        if not vars_.exists():
            shutil.copy(os.environ.get("VM_FW_VARS") or fw / "edk2-i386-vars.fd", vars_)
        cmd = ["qemu-system-x86_64", "-M", "q35" + (",smm=on" if secure else ""), "-accel", "tcg,thread=multi", "-cpu", "max",
               "-device", "virtio-vga"]
        if secure:
            cmd += ["-global", "driver=cfi.pflash01,property=secure,value=on"]
    cmd += ["-m", mem, "-smp", cpus,
            "-drive", f"if=pflash,format=raw,readonly=on,file={code}", "-drive", f"if=pflash,format=raw,file={vars_}",
            "-drive", f"if=none,id=d0,file={disk},format=qcow2", "-device", "nvme,drive=d0,serial=DOODLE0001,bootindex=1",
            "-device", "qemu-xhci", "-device", "usb-kbd", "-device", "usb-tablet",
            # VM_FWD=18230-1823,…: ports of this computer that lead to the machine's
            "-netdev", "user,id=n0" + "".join(f",hostfwd=tcp:127.0.0.1:{f.replace('-', '-:')}" for f in os.environ.get("VM_FWD", "").split(",") if f), "-device", "virtio-net-pci,netdev=n0",
            # VM_AUDIO=file.wav: a sound card, and what it plays goes into this file
            "-device", "virtio-rng-pci", "-audiodev", f"wav,id=snd,path={os.environ['VM_AUDIO']}" if os.environ.get("VM_AUDIO") else "none,id=snd",
            *(["-device", "intel-hda", "-device", "hda-output,audiodev=snd"] if os.environ.get("VM_AUDIO") else []),
            "-qmp", f"unix:{QMP},server,nowait", "-display", os.environ.get("VM_WINDOW") or "none",
            # serial port: logged to serial.log, and writable through serial.sock (qemu-vm.py serial TEXT)
            "-chardev", f"socket,id=ser0,path={DIR / 'serial.sock'},server=on,wait=off,logfile={DIR / 'serial.log'}",
            "-serial", "chardev:ser0"]
    if os.environ.get("VM_CABLE"):       # VM_CABLE=listen:4100 in one machine and connect:4100 in another: a network cable between the two
        how, port = os.environ["VM_CABLE"].split(":")
        cmd += ["-netdev", f"socket,id=n1,{how}=127.0.0.1:{port}", "-device", f"virtio-net-pci,netdev=n1,mac=52:54:00:aa:00:0{1 if how == 'listen' else 2}"]
        if os.environ.get("VM_ALONE"):   # …and nothing else
            i = cmd.index("user,id=n0") - 1
            del cmd[i:i + 4]
    if os.environ.get("VM_VNC"):
        cmd += ["-vnc", os.environ["VM_VNC"]]
    if iso and os.environ.get("VM_ISO_AS") == "usb":     # the image as a USB stick that says it isn't removable (like many do)
        cmd += ["-drive", f"if=none,id=us,file={Path(iso).resolve()},format=raw,readonly=on",
                "-device", "usb-storage,drive=us,removable=off,bootindex=0"]
    elif iso:
        cmd += ["-drive", f"if=none,id=cd,file={Path(iso).resolve()},format=raw,readonly=on,media=cdrom",
                "-device", "virtio-scsi-pci", "-device", "scsi-cd,drive=cd,bootindex=0"]
    QMP.unlink(missing_ok=True)
    log = open(DIR / "qemu.log", "w")
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    (DIR / "pid").write_text(str(p.pid))
    for _ in range(100):
        if QMP.exists():
            print(f"started ({arch}), pid {p.pid}")
            return
        if p.poll() is not None:
            sys.exit("QEMU stopped: " + (DIR / "qemu.log").read_text()[-800:])
        time.sleep(0.1)
    sys.exit("QEMU didn't open its control socket")

class Q:
    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(str(QMP))
        self.f = self.s.makefile("rwb")
        self._read()
        self.do("qmp_capabilities")

    def _read(self):
        while True:
            msg = json.loads(self.f.readline())
            if "event" not in msg:
                return msg

    def do(self, cmd, **args):
        self.f.write(json.dumps({"execute": cmd, **({"arguments": args} if args else {})}).encode() + b"\n")
        self.f.flush()
        r = self._read()
        if "error" in r:
            sys.exit(f"{cmd}: {r['error'].get('desc')}")
        return r.get("return")

SIZE_FILE = DIR / "screen"

def shot(path):
    path = str(Path(path).resolve())
    Q().do("screendump", filename=path, format="png")
    with open(path, "rb") as f:                       # remember the screen size for clicks
        head = f.read(24)
    w, h = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    SIZE_FILE.write_text(f"{w} {h}")
    print(f"{path} ({w}x{h})")

def click(x, y, button="left", times=1):
    w, h = map(int, SIZE_FILE.read_text().split()) if SIZE_FILE.exists() else (1280, 800)
    q = Q()
    q.do("input-send-event", events=[{"type": "abs", "data": {"axis": "x", "value": int(x * 32767 / (w - 1))}},
                                     {"type": "abs", "data": {"axis": "y", "value": int(y * 32767 / (h - 1))}}])
    time.sleep(0.05)
    for _ in range(times):
        for down in (True, False):
            q.do("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": button}}])
            time.sleep(0.04)

KEYS = {" ": "spc", "\n": "ret", "\t": "tab", "-": "minus", "=": "equal", ".": "dot", ",": "comma", "/": "slash",
        ";": "semicolon", "'": "apostrophe", "[": "bracket_left", "]": "bracket_right", "\\": "backslash", "`": "grave_accent"}
SHIFTED = {"!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0",
           "_": "minus", "+": "equal", ":": "semicolon", '"': "apostrophe", "?": "slash", "<": "comma", ">": "dot",
           "{": "bracket_left", "}": "bracket_right", "|": "backslash", "~": "grave_accent"}

def keys(combo):
    names = [{"ctrl": "ctrl", "alt": "alt", "shift": "shift", "super": "meta_l", "enter": "ret", "esc": "esc"}.get(k, k)
             for k in combo.split("-")]
    Q().do("send-key", keys=[{"type": "qcode", "data": k} for k in names])

def type_text(text):
    q = Q()
    for ch in text:
        if ch.isalpha() and ch.isupper():
            ks = ["shift", ch.lower()]
        elif ch in SHIFTED:
            ks = ["shift", KEYS.get(SHIFTED[ch], SHIFTED[ch])]
        else:
            ks = [KEYS.get(ch, ch)]
        q.do("send-key", keys=[{"type": "qcode", "data": k} for k in ks])
        time.sleep(0.03)

def main(a):
    if not a:
        sys.exit(__doc__)
    c = a[0]
    if c == "start":
        start(a[1], a[2] if len(a) > 2 else None)
    elif c == "shot":
        shot(a[1])
    elif c in ("click", "rclick", "dclick"):
        click(int(a[1]), int(a[2]), "right" if c == "rclick" else "left", 2 if c == "dclick" else 1)
    elif c == "type":
        type_text(" ".join(a[1:]))
    elif c == "key":
        keys(a[1])
    elif c == "stop":
        try:
            Q().do("quit")
        except (OSError, SystemExit):
            pass
    elif c == "serial":
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(DIR / "serial.sock"))
        s.sendall((" ".join(a[1:]) + "\r").encode())
        time.sleep(0.3)
        s.close()
    elif c == "status":
        try:
            print(Q().do("query-status"))
        except OSError:
            print("not running")
    else:
        sys.exit(__doc__)

if __name__ == "__main__":
    main(sys.argv[1:])
