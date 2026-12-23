DoodleOS 2.0 is the biggest update yet: an AI that can do things for you, your phone and your other computers working together, a dozen new apps, and ways to undo almost anything. It's free, and it's built on Debian 13. [Website and install guide](%%SITE%%/)

**Already on DoodleOS?** You don't need anything from this page. 2.0 comes to your computer by itself, with a snapshot first so you can go back.

**Coming from Windows, a Mac or Linux?** [SwitchToDoodleOS](%%SWITCH%%/) brings your files, pictures, music, fonts and bookmarks along.

## What's new

* **The AI does things — even on 4 GB Chromebooks.** Ask Spotlight to turn on dark mode, set a timer or find a file; it shows a card and waits for your yes. **Jobs** handles whole tasks, like "sort my Downloads by topic", shows every change first and undoes it all in one click. Voice control and live captions work without the internet. New **LFM2 1.2B** (0.7 GB, text-only) is auto-recommended on 4 GB and 2-core computers so local AI feels instant everywhere.
* **Your phone, your computers, and zero-storage Doodle Cloud.** Doodle Phone Connect brings your iPhone or Android phone and your computer together with one QR code and nothing to install: files both ways, one clipboard, your phone as a trackpad, music, webcam and your computer's own AI, at home and when you're out. **Doodle Drop** streams files and notes live to any browser anywhere with end-to-end `ECDH + AES-256-GCM` encryption and zero bytes stored on the server ([doodleos-cloud.kvchub.com](https://doodleos-cloud.kvchub.com/)). **Sync** makes another computer the same as this one over your own network, and backups to a USB drive run by themselves.
* **New apps.** Photos (with search by what's in a picture, on your computer), PDF Editor, Calendar, Passwords, Maps that work offline, Doodle Pad, Print & Scan, Older Versions.
* **Undo for everything.** **Go Back** puts the whole computer back to an earlier hour and keeps your files. Older Versions keeps every file's past, hour by hour.
* **Your desktop, your way.** Seamless flicker-free DoodleOS logo boot straight to login or desktop, workspaces, window layouts, widgets, focus modes, trackpad gestures, smooth animations, themes with your own colour, and screenshots and recordings with a small editor.
* **Safe and tidy.** **Face Unlock & Touch Unlock** right in first-boot Setup and **Settings › Fingerprint & Face** (on-device head-turn/IR liveness on laptop cameras or any USB webcam plugged into a Mini PC, plus one-touch fingerprint unlock for login, installs and **Passwords**), **Emergency Remote Lock** (burn-on-delivery 20-character lock signal and return message for a misplaced laptop), **What Apps Did** (camera, microphone and internet use per app), a guest account, Family settings with browser screen-time controls, and the App Store open to every developer.
* **More screens, one mouse.** A tablet becomes a second screen in its browser, one mouse and keyboard works across two DoodleOS computers, and your phone can be the webcam.
* **Everyday care.** Passwords fills in logins in the browser, firmware updates come through Settings, recordings can be trimmed, and laptops last longer on battery.
* **Games.** Settings › Gaming installs Steam and tells you which of your games work.

Everything, with all the fixes: [the full list of changes](%%REPO%%/blob/main/os/docs/CHANGELOG.md).

## Downloads

* **doodleos-%%RELEASE%%-amd64.iso**: PCs and laptops with Intel or AMD processors
* **doodleos-%%RELEASE%%-arm64.iso**: ARM64 computers, and virtual machines on Apple-silicon Macs
* **from-windows.ps1** and **from-linux.sh**: install without a USB stick

**Something not working?** [Help and known issues](%%SITE%%/help), or [report it](%%REPO%%/issues/new/choose).

It needs a UEFI computer with 4 GB of memory and 32 GB of disk space. To check a download, compare it with its `.sha256` file (`Get-FileHash` on Windows, `shasum -a 256` on a Mac, `sha256sum` on Linux).

The "Source code" files that GitHub adds below hold DoodleOS's own source, under the [DoodleOS Personal License](%%REPO%%/blob/main/LICENSE). Debian's is at [sources.debian.org](https://sources.debian.org).
