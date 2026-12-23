"""Settings › Start-up Systems: which system starts when there's more than one on this computer, and "just this once".

The computer's own list (UEFI) is the truth: Windows, DoodleOS and other Linux systems each have an entry there. doodle-admin
changes it, with the administrator's password."""
import os
import re
import subprocess

import store
import system

KIND = [("windows", "windows"), ("doodle", "doodleos"), ("debian", "doodleos"), ("ubuntu", "linux"), ("fedora", "linux"), ("arch", "linux"), ("mint", "linux"), ("opensuse", "linux"), ("grub", "linux"), ("linux", "linux"), ("mac", "mac")]
SKIP = re.compile(r"usb|cd|dvd|pxe|network|ipv[46]|http|setup|diagnostic|recovery|shell|firmware|floppy|^uiapp|^uefi\b.*(?:hdd|misc|nvme|ssd|sata|disk|ctrl)", re.I)

def parse(text):
    """What `efibootmgr` prints -> {"now", "next", "order", "entries": [{"id", "name", "kind", "on"}]}"""
    g = lambda k: (re.search(rf"^{k}: (.*)$", text, re.M) or [None, ""])[1].strip()
    out = {"now": g("BootCurrent"), "next": g("BootNext") or None, "order": [x for x in g("BootOrder").split(",") if x], "entries": []}
    for m in re.finditer(r"^Boot([0-9A-F]{4})(\*?) ([^\t\n]+)", text, re.M):
        name = re.sub(r"\s+(HD\(|PciRoot|VenHw|Vendor|ACPI|FvVol).*", "", m[3]).strip()
        out["entries"].append({"id": m[1], "name": name, "kind": next((k for w, k in KIND if (name.lower().startswith(w) if k == "doodleos" else w in name.lower())), "other"), "on": bool(m[2])})
    return out

def state(_q=None):
    if store.DEV:
        d = parse("BootCurrent: 0001\nTimeout: 1 seconds\nBootOrder: 0001,0000,2001\nBoot0000* Windows Boot Manager\tHD(1)\nBoot0001* DoodleOS\tHD(1)\nBoot2001* EFI USB Device\tRC\n")
    elif not os.path.isdir("/sys/firmware/efi"):
        return {"available": False, "systems": [], "menu": menu()}
    else:
        try:
            d = parse(subprocess.run(["efibootmgr"], capture_output=True, text=True, timeout=10, check=False).stdout)
        except (OSError, subprocess.TimeoutExpired):
            return {"available": False, "systems": [], "menu": menu()}
    rank = {i: n for n, i in enumerate(d["order"])}
    syst = [e for e in d["entries"] if e["id"] in rank and (e["kind"] != "other" or not SKIP.search(e["name"])) or e["id"] == d["now"]]
    syst.sort(key=lambda e: rank.get(e["id"], 99))
    first = next((i for i in d["order"] if any(e["id"] == i for e in syst)), None)
    return {"available": True, "now": d["now"], "next": d["next"], "first": first, "systems": [{**e, "here": e["id"] == d["now"]} for e in syst], "menu": menu()}

def menu():
    """How long DoodleOS's own start-up menu waits."""
    try:
        m = re.search(r"^GRUB_TIMEOUT=(\d+)", open("/etc/default/grub.d/60-doodleos-menu.cfg").read(), re.M)
        return int(m[1]) if m else 0
    except OSError:
        return 0

def act(a, b):
    i = str(b.get("id", ""))
    if a in ("first", "next") and (not re.fullmatch(r"[0-9A-F]{4}", i) or not any(e["id"] == i for e in state()["systems"])):
        raise ValueError("That system isn't there any more.")
    if not store.DEV:
        if a == "first":
            system.admin("boot-first", i)
        elif a == "next":
            system.admin("boot-next", i)
            if b.get("restart"):
                system.power_action("restart")
        elif a == "menu":
            system.admin("boot-menu", str(int(b.get("seconds", 0))))
        else:
            raise ValueError("unknown action")
    return state()

SECTION = {"boot": (state, act)}
