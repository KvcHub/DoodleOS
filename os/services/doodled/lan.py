"""Finding other DoodleOS computers in the same network, with mDNS (avahi): the same way printers are found. The firewall lets
only these questions and answers in, so it works with the firewall on."""
import os
import re
import socket
import subprocess

import store

def name():
    return os.environ.get("DOODLE_NAME") or (socket.gethostname().split(".")[0] or "A computer")[:60]

def publish(kind, port, **txt):
    """Says "I'm here" until the process that comes back is stopped."""
    if store.DEV:
        return None
    try:
        return subprocess.Popen(["avahi-publish-service", "--no-fail", name(), f"_{kind}._tcp", str(port), *(f"{k}={v}" for k, v in txt.items())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return None

def _text(s):
    return re.sub(rb"\\(\d{3})", lambda m: bytes([int(m[1])]), s.encode()).decode("utf-8", "replace").replace("\\", "")

def browse(kind, wait=2.5):
    """[{"name", "address", "port", "txt": {…}}] of everybody else."""
    if store.DEV:
        return []
    try:
        r = subprocess.run(["timeout", str(wait), "avahi-browse", "-rpk", f"_{kind}._tcp"], capture_output=True, text=True, timeout=wait + 5, check=False).stdout
        own = {a for a in subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=5, check=False).stdout.split()}
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = {}
    for line in r.splitlines():
        f = line.split(";")
        if len(f) < 9 or f[0] != "=" or f[2] != "IPv4" or f[7] in own or f[7].startswith("127."):
            continue
        txt = dict(p.split("=", 1) for p in re.findall(r'"([^"]*)"', ";".join(f[9:])) if "=" in p)
        out[f[7]] = {"name": _text(f[3])[:60], "address": f[7], "port": int(f[8]) if f[8].isdigit() else 0, "txt": txt}
    return list(out.values())
