"""The terminal's AI: say what you want in plain words, get the command for it. It only writes the command and says what it
does. Running it is always the person's own Enter, and commands that can destroy something come with a warning."""
import json
import os
import re
import urllib.request

import store

ASK = """You write one command for the bash terminal of DoodleOS (Debian 13, Linux). The person says what they want in plain words.
Answer with one JSON object and nothing else: {"command": "...", "does": "..."}
- command: one line that does it. Standard Debian tools only. Quote file names with spaces. Use sudo only when it's needed. Programs are installed with sudo apt install.
- does: one short sentence saying what the command does, in the language the person wrote in. English words get an English sentence.
- If it can't be done with a command, use an empty command and say why in does.
Examples:
which files here are the biggest -> {"command": "du -ah . | sort -rh | head -15", "does": "Lists the 15 biggest files and folders here, biggest first."}
find all pdfs I changed this week -> {"command": "find ~ -iname '*.pdf' -mtime -7", "does": "Finds PDFs in your home folder changed in the last 7 days."}
The current folder is %s and it contains: %s"""

# What a command can do that can't be taken back. Better one warning too many than one too few.
RISKY = [
    (r"\brm\b(?=.*\s-\w*[rf]|.*--(?:recursive|force))|\bfind\b.*\s-delete\b|\bfind\b.*-exec\s+rm\b", "It deletes files for good. They don't go to the Trash."),
    (r"\b(?:rm|shred|unlink|rmdir)\b", "It deletes files for good. They don't go to the Trash."),
    (r"\b(?:mkfs(?:\.\w+)?|wipefs|fdisk|sfdisk|parted|cryptsetup|blkdiscard)\b|\bdd\b.*\bof=|>\s*/dev/(?:sd|nvme|vd|mmcblk)", "It can erase a whole disk."),
    (r"\bch(?:mod|own)\b.*\s-\w*R", "It changes who may open many files at once."),
    (r"(?:curl|wget)\b.*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", "It runs a program straight from the internet."),
    (r"\bapt(?:-get)?\b.*\b(?:remove|purge|autoremove)\b|\bdpkg\b.*\s(?:-r|-P|--purge|--remove)\b", "It removes programs."),
    (r"\b(?:shutdown|reboot|poweroff|halt)\b", "It turns the computer off or restarts it."),
    (r"\b(?:kill|pkill|killall)\b", "It closes programs. Work that isn't saved is lost."),
    (r"\bsudo\b", "It runs with full rights over this computer."),
    (r"(?<![>&\d])>(?![>&])\s*(?!/dev/null)\S", "It replaces what's in a file, if that file exists."),
    (r"\bmv\b|\btruncate\b|\bsed\b.*\s-\w*i", "It changes files on your computer."),
]

def risks(cmd):
    """Plain-words warnings for a command, worst first."""
    out = []
    for rx, why in RISKY:
        if re.search(rx, cmd) and why not in out:
            out.append(why)
    return out[:2]

def parse(text):
    """The model's answer: the JSON it was asked for, or a command it put in a code block anyway."""
    t = text.strip()
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        try:
            d = json.loads(m.group(0))
            return one_line(str(d.get("command") or "")), " ".join(str(d.get("does") or "").split())[:300]
        except ValueError:
            pass
    m = re.search(r"```(?:\w+\n)?\s*(.+?)```", t, re.S)
    if m:
        return one_line(m.group(1)), ""
    return "", " ".join(t.split())[:300]

def one_line(cmd):
    """Several lines become one: a pasted line break would run the first half by itself. No control characters either."""
    parts = [l.strip() for l in cmd.replace("\\\n", " ").splitlines() if l.strip() and not l.strip().startswith("#")]
    return "".join(c for c in " && ".join(parts) if c.isprintable())[:2000]

def ask(b):
    words = str(b.get("text", "")).strip()[:600]
    if not words:
        raise ValueError("Say what you want to do, like: ask which files here are the biggest")
    a = store.get("ai")
    if not a["enabled"]:
        raise ValueError("AI is off. Turn it on in Settings › AI.")
    if store.DEV:
        cmd, does = "du -ah . | sort -rh | head -10", "Shows the ten biggest files and folders here."
    else:
        if not a["model"]:
            raise ValueError("There is no AI model yet. Get one in Settings › AI (it stays on this computer).")
        folder = str(b.get("folder") or store.HOME)[:300]
        try:
            names = sorted(n for n in os.listdir(folder) if not n.startswith("."))[:40]
        except OSError:
            names = []
        url, token = hooks["model"]()
        body = {"messages": [{"role": "system", "content": ASK % (folder, ", ".join(names)[:1200] or "nothing")}, {"role": "user", "content": words}],
                "stream": False, "temperature": 0.1, "max_tokens": 300, "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                cmd, does = parse(json.load(r)["choices"][0]["message"].get("content") or "")
        except OSError:
            raise ValueError("The AI isn’t ready right now. Wait a moment and try again.")
        except (KeyError, ValueError, IndexError):
            raise ValueError("The AI couldn’t suggest a command for that. Try saying it another way.")
    return {"command": cmd, "does": does, "risks": risks(cmd)}

hooks = {"model": lambda: ("", "")}
POST = {"terminal/ask": ask}
