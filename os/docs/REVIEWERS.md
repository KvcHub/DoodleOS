# DoodleOS 2.0 — Reviewer & Creator Kit

Quick, accurate reference for YouTubers, journalists, and reviewers covering **DoodleOS 2.0** (releasing **December 24, 2026**).

---

## One-line summary

**DoodleOS 2.0** is a free, lightweight desktop OS built on **Debian 13** with Spotlight (`Super + Space`), optional 100% on-device AI (`LFM2 1.2B` for 4 GB Chromebooks up to `Gemma 4 31B`), Windows dual-boot with no USB stick, Face & Touch Unlock, Btrfs snapshots (**Go Back**), and a zero-storage phone/file bridge (**Doodle Cloud**).

---

## Key specs

| Item | Detail |
|:--|:--|
| Base | Debian 13 (Trixie), Wayland (`labwc`) |
| Architectures | `amd64` (Intel/AMD UEFI & BIOS) and `arm64` (UEFI ARM, Apple Silicon VMs) |
| ISO size | ~1.8 GB (`doodleos-2.0-amd64.iso` / `doodleos-2.0-arm64.iso`) |
| Minimum requirements | UEFI PC, **4 GB RAM**, **32 GB disk** (Secure Boot supported) |
| Privacy & accounts | Zero telemetry, zero required account, firewall on by default |
| Undo / safety | Hourly Btrfs snapshots (**Go Back**) + **Older Versions** per file |

---

## Standout features worth showing on camera

### 1. Install from Windows — no USB stick (supports dual-boot)
Run `from-windows.ps1` in PowerShell on Windows 10/11 (auto-elevates to Administrator):
```powershell
powershell -ExecutionPolicy Bypass -File from-windows.ps1
```
- **Camera-ready progress:** 5-step counter (`[1/5]`–`[5/5]`), live download progress bar, MB/s speed, SHA-256 verification timer, and ETA.
- **Dual-boot friendly:** Prompts `Keep Windows next to DoodleOS? [y/N]` and reserves your chosen GB (default `64 GB`, minimum `30 GB`), pauses BitLocker automatically for 2 restarts, and boots straight from RAM so you can choose **Install alongside Windows**.
- **Optional flags:** `-KeepWindows -RoomGB 80` or `-Image C:\path\to\doodleos-2.0-amd64.iso`.

### 2. Optional 100% on-device AI (including 4 GB Chromebooks)
Nothing is downloaded unless you turn it on in **Settings › AI**, and models auto-unload when idle to free RAM.
- **LFM2 1.2B** (`0.7 GB`, **2–4 GB RAM**, text-only) — auto-recommended on 4 GB Chromebooks and `≤ 2`-core machines for fast responses.
- **Gemma 4 E2B → 31B** (`2.8 GB`–`16.4 GB`, Apache 2.0) — Spotlight actions, **Jobs** (preview + one-click undo file sorting), writing helper (`Super + W`), and screen Q&A (`Super + Shift + A`).

### 3. Face Unlock & Touch Unlock (honest security breakdown)
Runs 100% locally in an isolated `_doodle-face` account with 4 ONNX models (`YuNet` + `SFace` + two `MiniFASNet` anti-spoofing models):
- **No photos stored** — only 128-number embeddings in root-only storage (`0600`).
- **Anti-spoofing:** On standard RGB webcams, requires 3+ matching frames, dual MiniFASNet photo/screen checks, **and** a random left/right head turn with continuous tracking. IR cameras skip the screen-spoof prompt.
- **Scoped safely:** Password is always required after a reboot (unlocks keyring), after 5 failed tries, for `sudo`/Polkit admin prompts, and for **Passwords**.
- **Hardware-adaptive Setup:** Detects laptop sensors automatically, or tells Mini PC/desktop users to plug in a USB webcam.

### 4. Zero-storage Doodle Phone Connect & Doodle Drop
- One QR code, then a web page on the phone's Home Screen: iPhone or Android, no app and no account. Straight between the two devices in the same Wi-Fi, end-to-end encrypted through the cloud when you're out.
- **Doodle Drop** streams files/notes end-to-end encrypted (`ECDH + AES-256-GCM`) with zero bytes stored on the server (`doodleos-cloud.kvchub.com`).
- **Emergency Remote Lock** sends a burn-on-delivery lock signal and return message to a misplaced laptop.

### 5. App Store & Sandboxing
- Built-in Flathub support + native DoodleOS apps.
- 4-layer **App Check** capability sandbox + **What Apps Did** dashboard (camera, mic, and network activity per app).

---

## Handy keyboard shortcuts for demos

| Shortcut | Action |
|:--|:--|
| `Super + Space` | Spotlight search & local AI |
| `Super + Shift + Space` | Offline voice control |
| `Super + Shift + A` | Ask AI about part of the screen |
| `Super + W` | Writing helper (fix/rewrite/translate) |
| `Super + V` | Clipboard history with AI quick buttons |
| `Super + T` | Terminal (with plain-English `ask`) |
| `Super + A` | All apps / Launchpad |

---

## Official links

- Website: <https://doodleos.kvchub.com/>
- SwitchToDoodleOS: <https://doodleos-switch.kvchub.com/>
- Doodle Cloud: <https://doodleos-cloud.kvchub.com/>
- Developer Docs: <https://doodleos-dev.kvchub.com/>
- GitHub: <https://github.com/KvcHub/DoodleOS>
