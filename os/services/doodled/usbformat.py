"""Erases a USB drive and locks it with a password (LUKS), through udisks like every disk tool. A program of its own: it needs
GLib, which doodled doesn't load.   usage: usbformat.py /org/freedesktop/UDisks2/block_devices/sdb NAME   (the password on stdin)"""
import re
import sys

from gi.repository import Gio, GLib

path, name = sys.argv[1], sys.argv[2]
key = sys.stdin.readline().rstrip("\n")
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
def call(obj, iface, method, args, reply=None):
    return bus.call_sync("org.freedesktop.UDisks2", obj, iface, method, args, reply, Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, 600_000, None)
def let_go():
    """Unmounts and locks what is on the drive now. (udisks can do that too, "tear-down", but then it asks for the administrator's password.)"""
    u = "org.freedesktop.UDisks2"
    every = call("/org/freedesktop/UDisks2", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", None).unpack()[0]
    mine = [p for p, i in every.items() if p == path or i.get(u + ".Partition", {}).get("Table") == path]
    inner = {p: i[u + ".Block"]["CryptoBackingDevice"] for p, i in every.items() if i.get(u + ".Block", {}).get("CryptoBackingDevice") in mine}
    for p in [*inner, *mine]:
        if every[p].get(u + ".Filesystem", {}).get("MountPoints"):
            call(p, u + ".Filesystem", "Unmount", GLib.Variant("(a{sv})", ({},)))
    for p in set(inner.values()):
        call(p, u + ".Encrypted", "Lock", GLib.Variant("(a{sv})", ({},)))
try:
    let_go()
    o = {"update-partition-type": GLib.Variant("b", True)}
    if key:
        o |= {"encrypt.passphrase": GLib.Variant("s", key), "encrypt.type": GLib.Variant("s", "luks2")}
    call(path, "org.freedesktop.UDisks2.Block", "Format", GLib.Variant("(sa{sv})", ("gpt", {})))
    size = call(path, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", ("org.freedesktop.UDisks2.Block", "Size")), GLib.VariantType("(v)")).unpack()[0]
    part = call(path, "org.freedesktop.UDisks2.PartitionTable", "CreatePartitionAndFormat",
                GLib.Variant("(ttssa{sv}sa{sv})", (1048576, size - 2 * 1048576, "", "", {}, "ext4" if key else "exfat", o | {"label": GLib.Variant("s", name), "take-ownership": GLib.Variant("b", True)})), GLib.VariantType("(o)"))
    print(part.unpack()[0])
except GLib.Error as e:
    sys.exit(re.sub(r"^GDBus\.Error:[\w.]+: ", "", e.message or str(e)))
