"""What's new: after an update that brought something, one window shows it. Once, and never on a new installation."""
import subprocess
import time
from pathlib import Path

import guests
import store

# version -> [(icon, title, words, what "Try it" does: {"shell"|"app"|"pane": …})]
NEWS = {
    "2.0": [
        ("download", "Bring your things", "Copies files, pictures and bookmarks from your old Windows PC, Mac or Linux computer. Over Wi-Fi, a cable or a USB drive.", {"app": "doodle-mover"}),
        ("lock", "Fingerprint and face", "Log in and unlock with a touch, or with a look if there's no sensor. It all stays on this computer.", {"pane": "bio"}),
        ("restart", "Go back an hour", "Something broke? Put the computer back to an earlier hour. Your files stay.", {"pane": "goback"}),
        ("clock", "Older versions of files", "Every hour is kept. See what changed and bring back what you deleted.", {"app": "doodle-versions"}),
        ("camera", "What apps did", "Which app used the camera or the microphone this week, and how much it sent.", {"pane": "today"}),
        ("image", "Photos", "Your pictures by month, with albums and edits you can take back. Finds \"birthday cake\" without the internet.", {"app": "doodle-photos"}),
        ("pen", "Sign and edit PDFs", "Press Space on a PDF, then Edit: sign, highlight, fill in forms, join and sort pages.", {"app": "doodle-pdf"}),
        ("file", ".tar.gz made easy", "Double-click a .tar.gz to see what's inside first, then take the files out safely in one click. To make one, right-click files › Scripts › Compress to a .tar.gz file.", {"app": "doodle-archive"}),
        ("phone", "Pick up where you left off", "The page or document in front of you is on your phone too, under Open here. Share a page from the phone and it waits in the Dock.", {"pane": "phone"}),
        ("check", "Jobs", "Tidy up Downloads, name scans after what's in them, make a table of receipts. You see the plan first and can undo it.", {"app": "doodle-jobs"}),
        ("apps", "Commands", "Super + K finds everything DoodleOS can do. Type a word, press Enter.", {"shell": "palette"}),
        ("window", "Windows that arrange themselves", "Put one window on the left, and the others offer themselves for the right. Corners and rules are yours to set.", {"pane": "rules"}),
        ("bell", "Notifications you missed", "Super + N shows the last week. While somebody sees your screen, new ones wait.", {"shell": "notifications"}),
        ("clock", "Calendar", "Your days with repeats and reminders, on this computer. Files from Google and Apple open too.", {"app": "doodle-calendar"}),
        ("key", "Passwords", "Locked with one password that only you know. Makes strong ones and shows codes for two-step sign-ins.", {"app": "doodle-passwords"}),
        ("pen", "Doodle Pad", "Draw and write by hand, and save it as a picture.", {"app": "doodle-pad"}),
        ("globe", "Maps without the internet", "Save your town once, then find streets and places anywhere.", {"app": "doodle-maps"}),
        ("translate", "Read, translate, caption", "Copy text out of any picture, translate what you selected, and get captions for every video.", {"pane": "access"}),
        ("camera", "A better camera", "Blur the room behind you, or use your phone as the camera.", {"pane": "camera"}),
        ("phone", "Nearby Share", "Send files to another DoodleOS computer in the room. No cable, no account.", {"pane": "nearby"}),
        ("cloud", "Doodle Drop", "Stream a file or note to any phone or computer anywhere with a one-time link or QR code. Nothing is stored in the cloud.", {"pane": "drop"}),
        ("key", "Remote Lock", "Left your laptop behind? Lock it from any browser with your emergency code and show a return message on the lock screen.", {"pane": "remotelock"}),
        ("shield", "Health and clean-up", "One page says if everything is alright, another finds what takes up your space.", {"pane": "health"}),
        ("user", "Guests", "Lend your computer for a minute. When they log out, everything of theirs is gone.", {"pane": "guests"}),
    ],
}

def version():
    if store.DEV:
        return "2.0"
    try:
        for l in Path("/etc/os-release").read_text().splitlines():
            if l.startswith("VERSION_ID="):
                return l.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return ""

def state(_q=None):
    v = version()
    have = next((k for k in sorted(NEWS, reverse=True) if v == k or v.startswith(k + ".")), None)
    return {"version": v, "news": [dict(zip(("icon", "title", "text", "go"), n)) for n in NEWS.get(have or "", [])]}

def seen(_b=None):
    store.update("whatsnew", {"seen": version()})

def at_login():
    """After the update, when the desktop has settled. Somebody who just installed it gets the tour instead."""
    time.sleep(12)
    if store.DEV or Path("/run/live/medium").is_dir() or guests.me_guest() or not store.get("setup_done") or store.get("whatsnew")["seen"] == version() or not version():
        return
    n = state()["news"]
    seen()
    if n:
        subprocess.Popen(["doodle-app", "whatsnew"], start_new_session=True)

GET = {"whatsnew": state}
POST = {"whatsnew/seen": seen}
