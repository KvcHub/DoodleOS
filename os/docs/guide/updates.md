# Updates

How DoodleOS and your computer's firmware stay up to date, and how to undo an update or go back an hour if anything ever breaks.

## Get the newest version

Open **Settings › Software Update** and press **Check now**. If there's something new, press **Update now**. The same page updates DoodleOS, Debian, apps from the App Store (both Flathub and `.doodle` apps) and supported hardware firmware. If you're asked to restart, the update finishes then.

**Security fixes and DoodleOS's own updates also install by themselves**, usually within a day. You can switch this off in **Settings › Privacy & Security**.

What changed in each version is in the [changelog](../CHANGELOG.md).

## Firmware updates

Many laptops, docks and SSDs receive official firmware fixes from their makers through the Linux Vendor Firmware Service (LVFS). When your hardware supports it, **Settings › Software Update** lists available firmware updates right under **Firmware**. Keep your laptop plugged into power while it restarts to put new firmware in.

## Undo an update

Before each update, DoodleOS saves a snapshot of the system.

**If the computer starts:**

1. Open **Settings › Software Update**.
2. Under **Undo last update**, press **Undo…**.
3. Restart.

**If it doesn't start:**

1. Turn it on and press **Esc** a few times, or hold **Shift**.
2. Choose **Undo last update** in the menu.

Your files and settings in your home folder stay as they are. Apps and system changes since the update are undone.

## Go back to an earlier hour

Even when you haven't just installed an update — say an app or system change made a mess — **Settings › Go Back** keeps hourly restore points of the whole system (hourly for a day, then daily, then weekly).

* **From the desktop:** open **Settings › Go Back**, pick an earlier hour or day, and restart. Your personal files stay untouched, and if you change your mind you can undo going back too.
* **If the computer doesn't start any more:** turn it on, press **Esc** a few times while it starts, and choose **Go back an hour** in the start-up menu.

(To bring back an earlier version of a single document or a deleted file instead of the whole system, open **Older Versions** or right-click the file in **Files › Scripts › Older versions**.)

## Updating from 1.03 or older

In versions 1.0 to 1.03, **Update now** stopped with *Failed to obtain authentication*. Those computers still update by themselves, usually within a day of being online. To do it right away, open a [terminal](terminal.md) and type this, then your password:

```sh
sudo apt update && sudo apt full-upgrade
```

Restart when it's done. From 1.05 onwards, **Update now** in Settings works directly.

## Which version do I have?

Open **Settings › About**, or run this in a [terminal](terminal.md):

```sh
dpkg-query -W doodleos-desktop
```

It prints something like `2.00.202612240000`: the version, and when it was built.

## How it stays safe

Updates are signed. Your computer refuses an update that wasn't signed with DoodleOS's key, even if somebody took over the server or the network. The address is `https://doodleos-updates.kvchub.com/`.

## Do I need to download a new ISO?

No. An installed DoodleOS computer gets every update — including major ones — automatically or through **Settings › Software Update**. The ISO is only for installing on a new computer.
