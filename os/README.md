# 🎄 DoodleOS: system code · Winter 2026 Holiday Edition

> ❄️ **Happy Holidays from DoodleOS!** Every piece of the desktop, native Rust security & boot core, on-device Gemma AI integration, and optional zero-storage cloud relay lives here in plain, readable code.

DoodleOS is Debian 13 with its own desktop on top. We write only the parts that make it different: the
desktop shell, the system apps, the on-device AI, the installer and the start-up pieces. Everything
else (kernel, drivers, apps) is Debian's, so it runs what any Linux computer runs.

* Website (downloads, install guide): https://doodleos.kvchub.com/ (source in `website/public/`)
* Developer site (App Check, Doodle Signature, SDK, AI API): https://doodleos-dev.kvchub.com/ (source in `website/dev/`)
* Optional zero-storage cloud & community App Store: https://doodleos-cloud.kvchub.com/ (source in `services/cloud/`)
* SwitchToDoodleOS helper (**Bring Your Things**): https://doodleos-switch.kvchub.com/ (source in `switch/`)
* Source code, for anybody to read: https://github.com/KvcHub/DoodleOS (`packaging/publish-github.sh source`)
* License: [DoodleOS Personal License](LICENSE): free for personal use, changing and sharing; nothing commercial; the name and
  artwork aren't included. `antivirus/`, the fonts and `session/protocols/` have their own
* Downloads: https://github.com/KvcHub/DoodleOS/releases (the ISOs, their checksums and the no-USB scripts)
* Installing: [docs/INSTALL.md](docs/INSTALL.md)
* Making apps, including a browser, and using the built-in AI: [docs/APPS.md](docs/APPS.md)
* New to coding? Make your first app, then change DoodleOS itself: [docs/CODING.md](docs/CODING.md)
* The DoodleOS SDK (`.doodle` apps, Doodle Signature): [docs/SDK.md](docs/SDK.md)

## What's where

```
os/
├── session/                  The desktop session
│   ├── bin/doodle-shell      Top bar, dock, wallpaper and overlays (Spotlight, Launchpad, Control Center,
│   │                         clipboard, dialogs): web pages in WebKitGTK on gtk4-layer-shell surfaces
│   ├── bin/doodle-app        Window for the system apps (Settings, App Store, Setup, Installer)
│   ├── bin/doodle-greeter    Login screen (greetd + cage)
│   ├── bin/doodle-windows    Open-window list for the dock and top bar (wlr-foreign-toplevel); also presses
│   │                         Ctrl+P and Ctrl+V for Super + P and the clipboard history (virtual-keyboard)
│   ├── bin/doodlectl         Keyboard shortcuts and scripts talk to the shell through this
│   ├── labwc/                Our additions to the window manager labwc (GPL-2.0): animations, trackpad gestures
│   └── root/                 Files installed as-is: labwc config, systemd units, themes, polkit policy,
│                             firewall, kernel hardening, "undo update" boot pieces
├── shell/                    The UI (HTML/JS/CSS, no framework)
│   ├── surfaces/             Bar, dock, background, overlay, widgets
│   ├── apps/                 Settings (59 panes), App Store (Flathub + .doodle publishing), Photos, PDF Editor,
│   │                         Jobs, Calendar, Passwords, Doodle Pad, Maps, Print & Scan, Older Versions,
│   │                         Bring Your Things, Phone, Notes, Music, Clock, Weather, Trim Video, Setup, Installer
│   ├── greeter/              Login screen page
│   └── ui/                   Shared kit: icons, styles, API client, live events
├── rust/                     The parts that guard the system, in Rust (doodleos-core package)
│   ├── runner/               doodlerunner: starts llama-server with the chosen model when asked, stops it
│   │                         when idle, walls it off with Landlock; API for the desktop and for apps
│   ├── admin/                doodle-admin: the only root helper (pkexec), a fixed list of actions
│   ├── open/                 doodle-open: opens any program (Linux, AppImage, Windows via Wine, Mac via
│   │                         Darling) in a bubblewrap sandbox, after the antivirus and App Check
│   ├── avd/                  doodle-avd: Doodle Antivirus (real-time watcher, scans, encrypted quarantine)
│   ├── splash/               boot-splash: flicker-free Plymouth-to-Wayland handoff & LUKS passphrase helper
│   ├── crypto/               doodle-crypto: native OpenSSL scrypt, PBKDF2-SHA256 & AES-256-GCM zero-storage crypto
│   └── common/               Shared: paths, JSON, sockets, ChaCha20 vault and secure erase
├── antivirus/                Doodle Antivirus engines, sandboxed with seccomp + Landlock
│   ├── doodle-avscan.c       ClamAV (libclamav, GPL-2.0) with its 3.6 million signatures
│   └── doodle-avheur.cpp     DoodleOS heuristics: disguised programs, macro and PDF exploits, droppers…
├── sdk/                      doodle-sdk (make, pack, notarize apps), doodle-run (installs and runs them),
│   │                         the app runtime and templates
│   ├── preview/              The browser preview: `doodle-sdk run` on Mac, Windows and other Linux systems
│   ├── install/              The one-line installers for those systems (served by the developer site)
│   └── build-wheel.py        Packs the SDK for them: one Python wheel for all three
├── services/
│   ├── doodled/              The desktop's brain (Python 3.12+, standard library only): settings, search,
│   │                         apps, windows, clipboard, permissions, App Check, App Store, models, actions,
│   │                         Focus, Nearby Share, Doodle Drop, Phone link, Remote Lock
│   ├── cloud/                Optional zero-storage Cloudflare Worker (run-local.sh starts it for testing):
│   │                         Doodle Drop, Remote Help, phones away from home, Remote Lock, Family, community App Store
│   ├── bio/                  Fingerprint and on-device face liveness unlock service
│   ├── family/               Parental screen-time, bedtime and app approval enforcement
│   ├── keeper/               Hourly Btrfs system restore points (Go Back) and Older Versions of files
│   ├── installer/            doodle-install: partitions, copies, sets up encryption and GRUB (runs as root)
│   └── notary/               The Doodle Signature server: scans apps sent by developers, signs clean ones
│       │                     (private: not in the public source, and nothing on a computer needs it)
│       ├── render/           Runs the notary on a small free host, 512 MB (YARA instead of ClamAV; make-render.sh
│       │                     builds it, publish.sh puts it online and refuses any paid plan)
│       ├── yara/             Builds the YARA rules it scans with, keeping only rule sets whose licenses allow it
│       └── hf-space/         Runs the notary as a Hugging Face Space (needs HF PRO; make-space.sh builds it; not deployed)
├── phone/                    Doodle Phone Connect: the page phones open in their browser (phone/web)
├── switch/                   SwitchToDoodleOS: moves files, photos, music, fonts & bookmarks from Windows/Mac/Linux
├── packaging/                Builds the .deb packages, the AI engine, icons, start-up screen; VM helpers
├── build/                    Builds the ISOs (live-build) for amd64 and arm64
├── install/                  Install without a USB stick: from Windows, from Linux
├── website/                  The websites (static files) and the script that publishes them: public/ is the
│                             main site, dev/ the developer site
├── docs/                     Install guide, app guide, SDK guide
└── tests/                    python3 -m unittest discover -s os/tests
    └── install/              pwsh -File os/tests/install/from-windows.tests.ps1: the Windows script's syntax,
                              5.1 compatibility and 14 situations with stand-ins for Windows' commands.
                              sdk-windows.tests.ps1 does the same for the SDK's Windows installer
```

## How it fits together

```
greetd ─► doodle-greeter (login) ─► doodle-session ─► labwc (Wayland compositor)
                                                        └─► doodle-session.target (systemd --user)
   doodled ◄──── HTTP + live events ───► doodle-shell (bar, dock, overlays)   doodle-app (Settings, Store…)
      │
      ├─► doodle-admin (pkexec)      system changes that need an administrator
      ├─► doodle-open                opens programs: antivirus ─► App Check ─► sandbox
      ├─► doodle-avd ─► doodle-avheur + doodle-avscan (ClamAV), each locked in its own sandbox
      ├─► doodle-windows             which windows are open
      ├─► flatpak / pkcon / nmcli / wpctl / bluetoothctl …
      └─► doodlerunner ─► llama-server (Vulkan GPU or CPU) + the Gemma 4 model you chose
                 ▲
     apps ───────┘  $XDG_RUNTIME_DIR/doodle-ai/socket (asks you once per app)
```

Simple things never touch the AI: math, units, timers, opening apps and settings are handled instantly
by `router.py`. The model loads only when something asks it a question, and unloads after a few idle minutes.

## Keyboard shortcuts of apps, and printing

* A `.doodle` app can have shortcuts of its own (`"shortcuts"` in `doodle.json`), and they work while it's closed.
  DoodleOS's own are never given away: `doodlepkg.py` holds that list and the syntax rules, and `doodle-sdk check`, `pack`,
  the notary and the installer all use it. A free one goes to the app that asks; when two apps want the same one, DoodleOS
  asks the person (`services/doodled/shortcuts.py`). Each has a switch in Settings › Keyboard.
* **Super + P** prints the window in front: `doodle-windows` presses Ctrl+P in it with a full US layout, because apps made
  with GTK 3 ignore shortcuts from a keyboard with only a few keys. CUPS finds printers on the network and over USB;
  Settings › Printers lists them. When there's only one, print windows start with it.
* `.doodle` apps print too (Super + P, Ctrl+P, `doodle.print()`, `window.print()`). `doodle-run` draws the page as a PDF and
  hands it to the desktop portal, which shows the print window and prints outside the app's sandbox. That's why an app
  without internet can use a network printer, and why its code never sees the printers.

## Security

* **Doodle Antivirus** watches Downloads, the Desktop, Documents and the places programs use to start by
  themselves. Anything harmful is sealed in quarantine (encrypted with its own key, so it can't run or be
  opened by mistake). From Settings › Virus Protection you can **Open Anyway** or **Erase for Good**: the
  key is destroyed, every byte is overwritten with random data, and the space is trimmed. ClamAV needs
  about 1 GB of memory, so it loads only while scanning. Every app is scanned when it's installed.
* **App Check**: apps from the App Store, apps with a Doodle Signature and apps from developers you
  trust open straight away. Anything else (an `.exe` from the web, a downloaded program) is scanned
  and then waits in Settings › Privacy & Security until you choose **Open Anyway**. Changing the file
  makes it ask again.
* **Doodle Signature** is free and optional: `doodle-sdk notarize` sends an app to the notary server,
  which scans it and signs it if it's clean. The signature travels inside the `.doodle` file and is
  checked offline; DoodleOS never phones home when you open an app. Signatures can be withdrawn with a
  signed list that comes with updates.
  The notary runs at https://doodle-notary.onrender.com on Render's free plan (512 MB of memory; it sleeps
  when unused, and `doodle-sdk` wakes it). It scans with DoodleOS's heuristics and 3,009 YARA rules from
  YARA-Forge, because ClamAV's signatures alone need about 1 GB. That covers fewer known viruses than ClamAV,
  so a Doodle Signature doesn't replace the scan on the computer: DoodleOS still checks every app with ClamAV
  when it's installed. With more memory, `NOTARY_ENGINES=heuristics,clamav,yara` uses all three.
  `services/notary/render/publish.sh` redeploys it; run it now and then, since that's what fetches the newest
  rules. It keeps the code in a private GitHub repository and stops if that repository is public or if Render
  would charge for anything (`tests/test_notary_deploy.py`). Its header lists what it needs once.
  `NOTARY_URL` in `packaging/release.conf` opens the notary everywhere: updates tell the SDK where to send
  apps and carry the notary's public key (`sdk/notary-keys/`), and the developer site says it's open. The
  build and the site refuse to go ahead if the key is missing or wrong.
* **Sandboxes everywhere**: programs from other systems run in bubblewrap with only what you allowed; the
  AI engine can't read your files or reach the internet; the virus engines can't run programs, open network
  connections or write outside a scratch folder.
* **The system itself**: a firewall that blocks unasked-for connections, kernel hardening, AppArmor,
  a new network address for each Wi-Fi network, disk encryption at install, and security fixes installed
  automatically after a snapshot, so a bad update can be undone from the start-up menu.

## Building

Everything builds on Debian 13. On a Mac, use the Lima VM `doodle-build` (Apple silicon builds the
amd64 parts through Rosetta):

```sh
packaging/sync-to-vm.sh                                     # copy the sources into the VM
limactl shell doodle-build -- sudo OUT=~/doodle/out bash ~/doodle/os/build/build-all.sh all
# → doodleos-2.0-amd64.iso, doodleos-2.0-arm64.iso (+ .sha256), and the .deb packages
```

Pieces on their own:

| Command | Makes |
|---|---|
| `packaging/build-core.sh OUT` | `doodleos-core` for this machine's architecture: the Rust programs and the antivirus engines |
| `packaging/build-debs.sh OUT` | `doodleos-desktop` (everything for the desktop), `doodleos-live` (installer, live session) |
| `packaging/build-llama.sh OUT` | `doodleos-llama` for this machine's architecture: llama.cpp b13099, Vulkan + every CPU generation |
| `build/build-iso.sh ARCH OUT` | the ISO, from those packages |

Trying the desktop in the VM without building an ISO: install `doodleos-desktop`, then
`packaging/vm-session.sh` runs a real session on a virtual screen, and `vm-session.sh shot FILE` takes a screenshot.
The UI alone also runs in a browser on a Mac or any Linux (requires Python 3.12+): `DOODLE_DEV=1 DOODLE_HOME=$PWD/try DOODLE_PORT=8642 python3
services/doodled/doodled.py`, then open http://127.0.0.1:8642/dev.html. [docs/CODING.md](docs/CODING.md) shows how to start.

## Pushing an update

DoodleOS computers check `https://doodleos-updates.kvchub.com/` (set in `packaging/release.conf`, built into
every ISO) for DoodleOS's own packages. Debian's updates and Flathub's apps come from their usual places. People
get updates from **Settings › Software Update**, or by themselves within a day when automatic updates are on;
either way a snapshot is taken first, so **Undo last update** can take it back.

To push one, on the Mac:

```sh
packaging/sync-to-vm.sh
limactl shell doodle-build -- sudo OUT=~/doodle/out bash ~/doodle/os/build/build-all.sh packages   # new versions, no ISOs
packaging/publish-updates.sh            # signs the newest packages and uploads them (Cloudflare, via wrangler)
```

Versions are `VERSION` from `packaging/release.conf` and the build time in UTC (`1.01.YYYYMMDDHHMM`), so a newer build
always wins; the script refuses a package that is older than the one online. After 1.01 come 1.02 … 1.09, 1.10 (never "1.1":
apt reads that as the same number as 1.01). The ISOs have their own number, `RELEASE`. The release key's secret
half is in `~/.config/doodleos-release` on the Mac: **back it up**. Computers only accept updates signed with
it, so without it no more updates can be pushed (only new installs from new ISOs).
`packaging/backup-release-key.sh` locks it with a passphrase into one small file for a USB stick (and checks the
backup opens); `--restore FILE` puts it back on a new Mac, `--check FILE` tests an old backup. The public half is
`packaging/doodleos-archive-keyring.asc`. `publish-updates.sh --local DIR` signs into a folder without uploading,
for testing.

## Publishing a release

New ISOs go on GitHub, as a release, and the website shows them. Both addresses are in `packaging/release.conf`. On the Mac,
after `build-all.sh`:

```sh
packaging/publish-github.sh source          # the source people can read: leaves out the notary's server and anything
                                 # private, and stops if something looks like a secret (publish-source.sh --local DIR to look)
packaging/publish-github.sh downloads DIR   # checks the ISOs in DIR and uploads them with their .sha256 and the no-USB
                                 # scripts as release v$RELEASE (both need ~/.config/doodleos-github/token)
website/publish-site.sh all      # fills the website's sizes and checksums from what is on GitHub, and publishes the
                                 # websites (each a Cloudflare Worker, via wrangler). One alone: publish-site.sh guides
packaging/publish-updates.sh     # so computers installed from older ISOs get the same packages
```

Before December 2026 the downloads and the source were on Hugging Face (`publish-downloads.sh`, `publish-source.sh`).
They aren't any more, so a copy of an install script from before the move needs replacing with the one on the website. When `RELEASE` changes, change
the address in `install/from-windows.ps1`, `install/from-linux.sh` and `DOWNLOADS_URL` too: it has the version in it.

The no-USB scripts download `doodleos-2.0-ARCH.iso` from GitHub by themselves and check it against its
`.sha256`. The website also serves them at `/install/from-windows.ps1` and `/install/from-linux.sh`, which is
what its install instructions use. `website/publish-site.sh --local DIR` builds them into `DIR/main`, `DIR/dev`
and `DIR/sites/NAME` to look at first.

Every part is a website of its own, so changing one can't break another: `main` (doodleos.kvchub.com), and at
doodleos-NAME.kvchub.com `dev`, `phone`, `academy`, `guides` (`docs/`), `blog`, `help`, `drop`, plus `switch`
(`website/switch`), `cloud` (the accounts, `services/cloud/deploy.sh`) and `updates` (`packaging/publish-updates.sh`).
`website/split.py` takes the built main site apart and gives each its own copy of what it uses; the old addresses
(`/docs/…`, `/blog/…`, `/phone/…`) lead to the new ones. The bar with a picture for each is in `website/sites.py`.
 The developer site shares the main site's styles, fonts and App Check demo; its
package explorer shows a real package (`website/dev/pkg.js`, made from the `ai` template with a throwaway key).

The SDK for Mac, Windows and other Linux systems is part of the developer site: `publish-site.sh` builds it and puts it in
`/sdk/` with its installers and checksum. Raise `SDK_VERSION` in `packaging/release.conf` when something in `sdk/` changes;
the script refuses to replace a version that's already online.

## Status

Tested on the arm64 ISO in QEMU (Apple-silicon Mac, HVF):
* the start-up menu on the stick, the live desktop, and the installer opening by itself;
* a full install that erases the disk, then the login screen, Setup, and the Gemma 4 E2B download
  (resumed after a log-out) and answers in Spotlight;
* an encrypted install: the disk password is asked on the DoodleOS start-up screen, then the login screen;
* "Undo last update" from Settings and from the start-up menu: system changes go back, files stay;
* Spotlight, Launchpad, Settings, the Dock and bar with the window list, automatic light/dark;
* on the installed system: AppArmor enforcing, the firewall, ClamAV's hourly updater, and Doodle Antivirus
  running for the signed-in person; nothing failed at start-up.

Earlier, in the build VM's real session: clipboard history, Control Center, notifications, the lock
screen, the App Store (Flathub) and the AI permission prompt for apps.

Security, in the arm64 live session in QEMU:
* the firewall, Doodle Antivirus, the AI runner and the desktop all running at start-up; ClamAV's definitions
  downloaded by themselves on first boot;
* a test virus (EICAR) and a program disguised as a PDF dropped into Downloads: sealed in quarantine within
  seconds, with a notification; Open Anyway puts the file back and it isn't caught again; Erase for Good
  leaves nothing behind;
* ClamAV loading on demand (about 6 seconds, about 1 GB) and unloading when idle;
* App Check: a downloaded `.exe` and an unsigned SDK app are stopped, then open after Open Anyway in
  Settings › Privacy & Security, followed by the sandbox permission sheet for the `.exe`;
* the SDK from the command line: new, check, keygen, pack, install (scanned first), run.

Setup works with no internet and without the AI: every step can be skipped or finished offline, "Not now"
on the AI step leaves the AI off (Spotlight, the clipboard and the tips then leave out the AI parts), and
Settings › AI adds a model later. Chromium is the browser and the default for web links.

The amd64 ISO in QEMU's x86 emulation (UEFI): the live desktop and Chromium, an install, then the login
screen, Setup opening, and unlocking the lock screen.

Secure Boot, on the amd64 ISO in QEMU with Debian's firmware and Microsoft's keys (enforcing): the stick
starts through Microsoft-signed shim and Debian-signed GRUB and kernel; the kernel runs locked down. With
Secure Boot on, GRUB only accepts the font built into it, so the start-up menu keeps its DoodleOS look in
that font instead of Inter; with Secure Boot off it uses Inter. The live desktop and installer then start
as usual. An install with Secure Boot on, then restarting from the disk: the firmware starts DoodleOS' own
entry (shim, then GRUB locked down), the menu (Esc) is in DoodleOS colours, and Linux reports Secure Boot
enabled and the kernel locked down; then the login screen.

Fixed along the way:
* Esc pressed more than once in the start-up menu led to GRUB's bare command line (the file grub-install puts
  on the EFI partition opens the menu one level down). `grub-esc-menu` opens it at the top level instead; the
  installer runs it, and apt runs it after updates, since a GRUB update writes that file again. Tested with
  Secure Boot on (amd64) and off (arm64): 14 and 25 presses of Esc leave the menu as it is; Advanced options
  and starting DoodleOS work as before. A fresh install writes the file this way, and when the old line was put
  back by hand, the next apt install changed it back.
* The live session (from the stick) locked its screen after 5 minutes and could go to sleep during an
  install. It no longer locks or sleeps there (the screen still turns off), and the installer holds off
  sleep until it finishes (a closed laptop lid too, where the system lets the session do that). Tested on the
  arm64 ISO: no lock or sleep timers in the live session; the install held sleep, idle and the lid switch,
  and let go when it was done.

DoodleOS's own updates (see "Pushing an update"), on an installed arm64 system in QEMU, from a test copy of the
update source: apt accepts the signature, Settings' update list shows the newer `doodleos-desktop`, and the
automatic updater installs it after taking a snapshot (so Undo last update works); nothing failed afterwards.
The real source is online at `https://doodleos-updates.kvchub.com/` (signed, served by Cloudflare). The live
session of the published arm64 ISO fetches it with the signature checked.

Downloads: both ISOs are on https://github.com/KvcHub/DoodleOS/releases. The SHA-256 that GitHub reports for each
matches its `.sha256`. The website (https://doodleos.kvchub.com/) links to them and serves the no-USB scripts;
its screenshots come from the live session (grim).

Installing without a USB stick, in QEMU (arm64):
* from Linux: `from-linux.sh` on an installed system, then **Install DoodleOS** from its start-up menu (the
  system's own entry stays the default); the installer runs from memory and replaced that system, with
  encryption on;
* from Windows: a disk laid out as `from-windows.ps1` leaves it (Windows' partitions, the DOODLEOS start-up
  partition with the script's changes, free space). The installer started from that partition, **Install
  alongside Windows** (encrypted) shared Windows' EFI partition, the start-up menu (in DoodleOS colours)
  lists Windows Boot Manager, then the disk password, the login screen and Setup; the DOODLEOS partition
  and its start-up entry were removed afterwards. An install alongside that stops part-way (tested by making
  formatting fail) takes away the partitions it added, so the disk is as it was.
* from Windows, on x86_64 with Secure Boot on (Microsoft's keys, enforcing): a disk with Windows' partitions and
  the DOODLEOS partition filled the way the script fills it (the ISO's files, then its start-up menu edits, run
  by PowerShell from the script's own lines) starts shim, the DoodleOS menu (2 seconds), the kernel (locked
  down by Secure Boot) and the live system from memory (`toram`), up to the installer.
* `from-windows.ps1` itself, in PowerShell 7.7 on Linux: no parse errors, nothing Windows PowerShell 5.1 can't
  read (no `??`, `?.`, `&&`, no PowerShell 7-only parameters, plain ASCII so a file without a BOM reads the
  same), and 14 runs with stand-ins for the Windows-only commands (`bcdedit`, `Resize-Partition`,
  `Mount-DiskImage`, BITS…) that record what it asks for: replacing Windows, keeping it (40 GB, BitLocker
  paused), ARM64, BITS turned off, a drive letter that comes late or not at all, a damaged download, reusing
  an earlier download, an image already on disk, too little free space, C: that can't shrink enough (checked
  before downloading), 4 GB of memory, an old BIOS PC, and not being administrator. These are
  `tests/install/from-windows.tests.ps1` (90 checks; PowerShell is in the build VM at ~/pwsh-7.7.1/bin/pwsh).

The SDK for other systems (1.0.0): installed with its one line, used from `new` to a Doodle Signature from the live
notary, updated and removed on a Mac (Apple's Python 3.9 and Homebrew's); installed and used on Debian 13, Ubuntu 22.04,
Fedora and Alpine (arm64 containers). The browser preview was driven in Chrome: both templates, saved data, reloading,
permission questions, errors, dark mode, large text. `tests/test_sdk_portable.py` keeps checking the package, the
preview's protections and the scripts.

Version 1.01, in a real session in the build VM (arm64): an app's shortcut pressed while it was not allowed yet, closed, open
and closed again; a second app wanting the same keys (the question, giving them away, and getting them back when that app
was removed); Super + P in Chromium, in GTK 4 and GTK 3 apps, on the empty desktop and in Settings; a page printed from
Chromium and from Text Editor on a pretend network printer (`ippeveprinter`) that DoodleOS found by itself.

Version 1.02, the same way: a dark `.doodle` app without internet access printed on white with Super + P, with
`doodle.print()` (2 copies arrived as 2) and with `window.print()`; cancelling, and an app that asks again and again (refused).

Version 1.03, in the finished ISO with simulated Wi-Fi routers: joining WPA2 and WPA3 networks, wrong passwords, saved networks, Wi-Fi off
and on, forgetting; a shared folder opened from a plain IP address; the names above the Dock at three sizes.

Version 1.05, on a system installed with the real installer (not the live session, which never asks for a password): an update from
Settings › Software Update with the password window, undoing it, no internet, cancelling the password; Wi-Fi; logging in automatically.

Still to do:
* The SDK on a real Windows PC. Its installer passed 37 checks in PowerShell 7.7 with stand-ins for Windows' parts, and
  the SDK itself (new, check, keygen, pack, notarize, preview) worked with Windows' own Python 3.13 in Wine.
* Printing on a real printer.
* Secure Boot on real PCs. On arm64 it is untested: QEMU's arm64 firmware here has no Secure Boot, and
  Debian's Secure Boot build of it stalls under the Mac's virtualization.
* The no-USB scripts on real Windows and Linux machines: the Windows-only commands (`bcdedit`, the partition
  resize, mounting the ISO) were only stood in for, and a real PC's own boot menu entry wasn't made by
  `bcdedit` in the test above (the firmware found the DOODLEOS partition itself).
* QEMU's virtio display shows small leftover blocks on screen in places; the picture inside the
  system is right (checked with grim), so this only affects how VMs show it.
