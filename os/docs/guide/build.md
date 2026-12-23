# Build DoodleOS

For people who want to change DoodleOS itself or make their own version of it.

## Try the desktop without building anything

You need Git and Python 3.12 or newer, on a Mac or Linux:

```sh
git clone https://github.com/KvcHub/DoodleOS.git
cd DoodleOS
DOODLE_DEV=1 DOODLE_HOME="$PWD/try" DOODLE_PORT=8642 python3 os/services/doodled/doodled.py
```

Open <http://127.0.0.1:8642/dev.html>. Change a file in `os/shell`, and reload. The [beginner's guide](../CODING.md#7-change-doodleos-itself) says which file does what.

## Build an ISO

You need Debian 13, on a real computer or in a virtual machine, with about 40 GB of free space.

```sh
git clone https://github.com/KvcHub/DoodleOS.git
cd DoodleOS
sudo OUT="$HOME/doodle-out" bash os/build/build-all.sh amd64
```

Use `arm64` for ARM computers, or `packages` for only the packages. The result is in `~/doodle-out`. Try it in a virtual machine before you put it on a computer.

## The pieces

| Folder | What it is | Language |
|:--|:--|:--|
| `os/shell` | Everything you see: bar, Dock, Spotlight, Settings, App Store, Photos, PDF Editor, Jobs, Calendar, Passwords, Doodle Pad, Maps, Print & Scan, Setup, installer | HTML, CSS, JavaScript |
| `os/session` | The programs that put it on the screen, `doodlectl`, window manager additions and system files | Python, C, shell |
| `os/services/doodled` | The desktop's brain: search, settings, apps, clipboard, actions, Focus, Nearby Share, Doodle Drop, Phone link | Python |
| `os/services/cloud` | Optional zero-storage Cloudflare Worker for Doodle Drop, Remote Help, phones that are away from home, Remote Lock, Family and community App Store | JavaScript |
| `os/services/bio`, `os/services/family`, `os/services/keeper` | Fingerprint & face liveness unlock, parental screen-time limits, and hourly restore points / Older Versions | Python |
| `os/services/installer` | Partitions, copies and sets up the disk | Python |
| `os/phone` | **Doodle Phone Connect**, the page phones open in their browser | HTML/JS |
| `os/switch` | **SwitchToDoodleOS** helper for moving files, photos, music, fonts and bookmarks from Windows, Mac or Linux | Python, HTML/JS |
| `os/rust/admin` | The only part that runs as administrator, with a fixed list of actions | Rust |
| `os/rust/open` | Opens programs in a sandbox | Rust |
| `os/rust/avd`, `os/antivirus` | The antivirus | Rust, C, C++ |
| `os/rust/runner` | Starts and stops the AI | Rust |
| `os/sdk` | `doodle-sdk`, and what runs `.doodle` apps | Python, JavaScript |
| `os/install` | Installing from Windows and from Linux | PowerShell, shell |
| `os/website` | The websites, with this documentation | HTML, CSS, JavaScript, Python |

The [developer README](../../README.md#how-it-fits-together) has a drawing of how they work together, and what was tested.

## Test your change

```sh
python3 -m unittest discover -s os/tests
```

Some tests need Debian or DoodleOS. Elsewhere they're skipped, or fail.

## Send a change

1. [Open an issue](https://github.com/KvcHub/DoodleOS/issues) first and say what you'd like to change, so nobody does work for nothing.
2. Keep it small: one thing at a time.
3. Run the tests, and say how you tried it.

## What you may do

The [DoodleOS Personal License](../../LICENSE) lets you change it and share your version for free, for personal use. Give it its own name, logo and artwork. Nothing commercial, unless you have written permission. The antivirus part is GPL-2.0-or-later.

Two things aren't in the source: the server that gives apps a Doodle Signature, and the secret keys. Your own version works without them, though it can't push signed updates to other people's DoodleOS computers.
