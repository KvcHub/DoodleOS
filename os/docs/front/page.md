<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="os/docs/front/hero-dark.png">
  <img src="os/docs/front/hero-light.png" alt="DoodleOS. Your computer, but brighter. The Spotlight search and the Virus Protection page in Settings." width="100%">
</picture>

<br>

[![Happy Holidays](https://img.shields.io/badge/%F0%9F%8E%84_Happy_Holidays-Winter_2026-1E5B3A?style=for-the-badge&labelColor=C83E2B)](%%SITE%%/)
[![Version %%VERSION%%](https://img.shields.io/badge/version-%%VERSION%%-F5E636?style=for-the-badge&labelColor=403A1B)](%%REPO%%/releases)
[![Intel, AMD and ARM64](https://img.shields.io/badge/runs_on-Intel_·_AMD_·_ARM64-F5E636?style=for-the-badge&labelColor=403A1B)](#-set-it-up)
[![Built on Debian 13](https://img.shields.io/badge/built_on-Debian_13-F5E636?style=for-the-badge&labelColor=403A1B&logo=debian&logoColor=FFF8A8)](https://www.debian.org)
[![SDK](https://img.shields.io/badge/SDK-Mac_·_Windows_·_Linux-F5E636?style=for-the-badge&labelColor=403A1B)](%%DEV%%/)
[![Free for personal use](https://img.shields.io/badge/free_for-personal_use-F5E636?style=for-the-badge&labelColor=403A1B)](LICENSE)

### [⬇️ Download](#%EF%B8%8F-download) &nbsp;·&nbsp; [🚀 Set it up](#-set-it-up) &nbsp;·&nbsp; [📸 See it](#-see-it) &nbsp;·&nbsp; [🛡️ Security](#%EF%B8%8F-how-it-keeps-you-safe) &nbsp;·&nbsp; [✨ Local AI](#-built-in-local-ai) &nbsp;·&nbsp; [⌨️ Shortcuts](#%EF%B8%8F-shortcuts) &nbsp;·&nbsp; [🧩 Code it](#-how-to-code-it) &nbsp;·&nbsp; [🌐 Website](%%SITE%%/) &nbsp;·&nbsp; [📝 Blog](%%SITE%%/blog/)

</div>

> 🎄 **Happy Holidays & Warm Winter Wishes from DoodleOS!** Unwrap a calmer, faster, zero-tracking computer for yourself or a family member's laptop — 100% free, with no account and no telemetry.

**DoodleOS is a complete operating system for your PC or laptop.** It has its own desktop, everyday apps, settings, App Store, phone link, installer and virus protection, on top of Debian 13.
No ads, no subscription and no required account. You can keep Windows next to it, bring your files and bookmarks straight over from Windows, Mac or Linux, and try everything from a USB stick before anything on your computer changes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="os/docs/front/cards-dark.png">
  <img src="os/docs/front/cards-light.png" alt="Find anything. Protected from day one. An AI that stays home. Thousands of apps. Updates you can undo. Make your own apps." width="100%">
</picture>

### At a glance: how DoodleOS compares

| What matters day to day | **DoodleOS %%VERSION%%** | Windows 11 | macOS | Ubuntu |
|:--|:--|:--|:--|:--|
| **Online account or telemetry required** | **Never** | Pushes Microsoft account | Optional Apple ID | None |
| **Install without a USB stick & move files over** | **Yes** (from Windows & Linux + **Bring Your Things**) | Upgrade only | Mac hardware only | Needs USB stick |
| **Phone link & zero-storage encrypted file drop** | **Built in** (iPhone and Android, no app needed, at home and away, & **Doodle Drop**) | Phone Link (cloud) | iPhone only (AirDrop) | Extra setup |
| **Kernel-level offline switch & privacy log per app** | **Built in** (**Internet per App** & **What Apps Did**) | Firewall rules only | Needs 3rd-party tool | Flatpak only |
| **100% on-device AI, voice control & file Jobs** | **Built in** (LFM2 1.2B + Gemma 4 + Whisper, off by default) | Cloud Copilot | Apple Silicon only | Manual setup |
| **Hourly system Go Back & one-click update undo** | **Settings & boot menu** (Btrfs snapshots + **Older Versions**) | System Restore | Needs Time Machine | Manual |
| **Built-in antivirus, Face/Touch Unlock & Remote Lock** | **ClamAV + heuristics, Touch & Face Unlock (liveness) & 20-char lock** | Defender + Windows Hello | XProtect + Touch ID | Not included |
| **Cost & source code** | **Free · readable on GitHub** | Paid & closed | Closed | Free & open |

## ⬇️ Download

| Your computer | Download | Check it |
|:--|:--|:--|
| 💻 **PC or laptop with Intel or AMD** (most computers) | [**doodleos-%%RELEASE%%-amd64.iso**](%%BASE%%/doodleos-%%RELEASE%%-amd64.iso) · 1.7 GB | [SHA-256](%%BASE%%/doodleos-%%RELEASE%%-amd64.iso.sha256) |
| 🍎 **ARM64 computer, or a virtual machine on an Apple-silicon Mac** | [**doodleos-%%RELEASE%%-arm64.iso**](%%BASE%%/doodleos-%%RELEASE%%-arm64.iso) · 1.7 GB | [SHA-256](%%BASE%%/doodleos-%%RELEASE%%-arm64.iso.sha256) |

**You need** a 64-bit computer that starts with UEFI, 4 GB of memory (8 GB for the AI) and 32 GB of disk space.
**[Will it work on my computer? Take the 20-second hardware check →](%%SITE%%/hardware)** Once installed, DoodleOS updates itself to the newest version, %%VERSION%%.

<details>
<summary><b>🔍 How to verify your ISO download (SHA-256)</b></summary>

Compare the hash printed by your system with the `.sha256` link in the table above:

```powershell
# Windows (PowerShell)
Get-FileHash .\doodleos-%%RELEASE%%-amd64.iso
```

```sh
# macOS
shasum -a 256 doodleos-%%RELEASE%%-arm64.iso

# Linux
sha256sum doodleos-%%RELEASE%%-amd64.iso
```

</details>

> [!TIP]
> On Windows or Linux you don't need to download anything here, and you don't need a USB stick. One line does it all: see below.

## 🚀 Set it up

**Pick your way:** [🪟 Windows](#-from-windows-no-usb-stick) · [🐧 Linux](#-from-linux-no-usb-stick) · [💾 USB stick](#-with-a-usb-stick-try-it-first) · [🍎 Mac](#-on-a-mac)

<img src="os/docs/front/steps-light.png" alt="1. Get it: run one line on Windows or Linux, or write a USB stick. 2. Restart. 3. Choose: keep your system next to it, or replace it. 4. Say hello: set up Wi-Fi, the look and the AI." width="100%">

> [!IMPORTANT]
> Back up your files first, as you should before any change to a disk. The installer changes nothing until you press **Install**.

### 🪟 From Windows (no USB stick)

1. Open the **Start menu**, type `PowerShell` and open it. Command Prompt works too.
2. Paste this line, press <kbd>Enter</kbd>, and choose **Yes** when Windows asks to allow changes:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -Command "cd ([IO.Path]::GetTempPath()); irm %%SITE%%/install/from-windows.ps1 -OutFile doodleos.ps1; .\doodleos.ps1"
   ```

3. Choose whether to **keep Windows** next to DoodleOS or replace it. The right version downloads and is checked.
4. **Restart.** The installer starts by itself.

**Needs** 6 GB of memory and about 9 GB free on C:, plus room for DoodleOS if you keep Windows.

**What it changes on Windows:** it takes 4.5 GB from C: for a small start-up partition, adds a one-time start-up entry, and pauses BitLocker for two restarts if it's on.

**Windows starts instead of the installer?** Your PC blocks other systems. In its firmware settings (often <kbd>F2</kbd> or <kbd>Del</kbd> at power-on), allow the *Microsoft third-party UEFI CA*, or turn Secure Boot off for the install.

### 🐧 From Linux (no USB stick)

1. Open a terminal and paste this:

   ```sh
   curl -fsSL %%SITE%%/install/from-linux.sh | sudo sh
   ```

2. **Restart** and choose **Install DoodleOS** in the start-up menu. If you don't choose it, your current system starts as usual.

**Works from** any Linux that starts with GRUB: Ubuntu, Debian, Fedora, Mint, Pop!_OS and most others. **Needs** 6 GB of memory and 4 GB of free space.

**Secure Boot:** with it on, this works from Debian and systems based on it. From Ubuntu, Fedora and others, turn it off for the install, or use a USB stick.

### 💾 With a USB stick (try it first)

1. [Download](#%EF%B8%8F-download) the version for your computer.
2. Write it to a USB stick of 8 GB or more with [balenaEtcher](https://etcher.balena.io), or with Rufus in **DD mode**. This erases the stick.
3. Start the computer from the stick. Most PCs show a start-up menu with <kbd>F12</kbd>, <kbd>F11</kbd>, <kbd>F9</kbd> or <kbd>Esc</kbd> at power-on.
4. Choose **Try or install DoodleOS** (or **Try or install DoodleOS (load into memory / RAM)**) and look around for as long as you like.
5. Ready? Open **Install DoodleOS** in the Dock.

### 🍎 On a Mac

* **Apple silicon (M1 and later):** run it in a virtual machine. [UTM](https://mac.getutm.app) is free: make a new virtual machine, choose **Virtualize**, then **Linux**, and pick the **arm64** ISO. Give it 4 GB of memory or more and a 32 GB disk. Running it directly on the Mac isn't ready yet.
* **Intel Macs:** use a USB stick with the **amd64** ISO, and hold <kbd>Option</kbd> at start-up.
* **Chromebooks (unlocked with MrChromebox):** stock Chromebooks lock out other systems, **but** an Intel or AMD Chromebook flashed with [MrChromebox UEFI firmware](https://docs.mrchromebox.tech/) boots the **amd64** ISO from a USB stick like a regular laptop (test audio and trackpad in the live session first).

### In the installer

| Choice | What it does |
|:--|:--|
| 🤝 **Install alongside** | Keeps your current system. It needs about 26 GB of free space. A menu at each start asks which one you want |
| 🧹 **Erase this disk** | Replaces **everything** on that disk with DoodleOS |
| 🔐 **Encrypt** | Keeps your files private if the computer is lost. You type a password when it starts |

It takes about ten minutes. After the restart, a short setup helps you with Wi-Fi, **Face & Touch Unlock** (automatically detecting your laptop's camera/fingerprint sensor — or guiding Mini PCs to plug in any USB webcam), the look and the AI.

### Your first five minutes

1. Press <kbd>Super</kbd> + <kbd>Space</kbd> to search or ask, or <kbd>Super</kbd> + <kbd>K</kbd> to see every command DoodleOS knows.
2. Moving from Windows, Mac or Linux? Open **Bring Your Things** to copy your files, photos, music, fonts and bookmarks over.
3. Open the **App Store** for your favorite apps (or **Settings › Gaming** for one-click Steam & Proton), and **Settings › Phone** to connect your iPhone or Android phone.
4. Open **Settings › Appearance** to pick light, dark or sunset-to-sunrise mode, an accent color, a theme or a wallpaper slideshow.

### 🛟 Something went wrong after an update or change?

DoodleOS saves a snapshot before each update, plus hourly restore points while you work. Your personal files are never touched when you go back.

* Open **Settings › Software Update › Undo last update** or **Settings › Go Back**, then restart; or
* if the computer won't start, press <kbd>Esc</kbd> a few times while it starts and choose **Undo last update** or **Go back an hour**.

📖 More detail is in the [install guide](os/docs/INSTALL.md).

## 📸 See it

<table>
<tr>
<td width="50%"><img src="os/website/public/img/spotlight.png" alt="Spotlight finding Wi-Fi settings"><br><b>🔎 Spotlight</b>: one shortcut finds everything</td>
<td width="50%"><img src="os/website/public/img/launchpad.png" alt="Launchpad with every app"><br><b>🚀 Launchpad</b>: every app in one place</td>
</tr>
<tr>
<td><img src="os/website/public/img/control.png" alt="Control Center"><br><b>🎛️ Control Center</b>: Wi-Fi, sound, dark mode and more</td>
<td><img src="os/website/public/img/settings-virus.png" alt="Virus Protection in Settings"><br><b>🛡️ Doodle Antivirus</b>: on from the start</td>
</tr>
<tr>
<td><img src="os/website/public/img/settings-ai.png" alt="AI models in Settings"><br><b>✨ Built-in AI</b>: pick a model, or don't use it</td>
<td><img src="os/website/public/img/settings-dark.png" alt="Settings in dark mode"><br><b>🌙 Dark mode</b>: by hand or automatic</td>
</tr>
</table>

<sub>Real screenshots of DoodleOS 1.0.</sub>

## ⌨️ Shortcuts

<kbd>Super</kbd> is the Windows key, or <kbd>⌘</kbd> on a Mac keyboard.

| Press | To | Press | To |
|:--|:--|:--|:--|
| <kbd>Super</kbd> + <kbd>Space</kbd> | 🔎 Search, calculate or ask Spotlight | <kbd>Super</kbd> + <kbd>K</kbd> | ⚡ Commands: everything in one list |
| <kbd>Super</kbd> + <kbd>A</kbd> | 🚀 See all apps (Launchpad) | <kbd>Super</kbd> + <kbd>Tab</kbd> | 🗂️ Workspaces (<kbd>Super</kbd> + <kbd>Z</kbd> for window layouts) |
| <kbd>Super</kbd> + <kbd>C</kbd> | 🎛️ Open Control Center | <kbd>Super</kbd> + <kbd>V</kbd> | 📋 Clipboard history (texts & pictures) |
| <kbd>Super</kbd> + <kbd>E</kbd> | 📁 Open Files (<kbd>Space</kbd> for Quick Look) | <kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>S</kbd> | 📷 Screenshot or screen recording |
| <kbd>Super</kbd> + <kbd>W</kbd> | ✍️ Writing helper for selected text | <kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>Space</kbd> | 🎙️ Offline voice control |
| <kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>O</kbd> | 🔤 Copy text out of any picture on screen | <kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>C</kbd> | 💬 Live captions on or off |
| <kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>A</kbd> | ✨ Ask the AI about the screen | <kbd>Super</kbd> + <kbd>P</kbd> | 🖨️ Print what's in front |
| <kbd>Super</kbd> + <kbd>T</kbd> | ⬛ Open a terminal (`ask` in plain words) | <kbd>Super</kbd> + <kbd>L</kbd> | 🔒 Lock the screen |

* **Everyday apps included:** **Photos** (with offline content search), **PDF Editor** (<kbd>Space</kbd> → *Edit* to sign, highlight and rearrange pages), **Jobs** (batch tidy, rename scans & receipt tables with preview + one-click undo), **Passwords** (with two-step codes & domain-checked autofill), **Calendar**, **Doodle Pad**, offline **Maps**, **Print & Scan** (searchable PDFs), **Older Versions** and **Bring Your Things**.
* **Cross-device without cloud lock-in:** **Doodle Phone Connect** (iPhone and Android with one QR code, nothing to install, at home and when you're out), **Doodle Drop** (live end-to-end encrypted file & note streaming to any browser anywhere with zero bytes stored in the cloud), **Nearby Share**, **One Mouse & Keyboard** and **Second Screen**.

## 🛡️ How it keeps you safe

Before a program opens for the first time, **App Check** looks at where it came from and what's inside:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="os/docs/front/check-dark.png">
  <img src="os/docs/front/check-light.png" alt="You open a program. If it isn't clean, it's locked away in quarantine. If it's clean and DoodleOS knows who made it, it opens in its own sandbox. If nobody knows who made it, it waits until you choose Open Anyway." width="100%">
</picture>

* **Two virus engines:** ClamAV's 3.6 million signatures, plus DoodleOS's own checks for disguised programs
* **Face Unlock, Touch Unlock & Remote Lock:** unlock in a glance with **Face Unlock** (on-device head-turn or IR liveness so photos can't unlock your PC — works on laptops and on Mini PCs with any USB webcam!) or in one touch with **Touch Unlock** (built-in or USB fingerprint sensors unlock the screen, approve app installs, and open **Passwords**), offered right during first-boot Setup and in **Settings › Fingerprint & Face**. Left your laptop behind? Lock it from any browser with a 20-character emergency code (**Settings › Remote Lock**).
* **See & cut off what apps touch:** live camera/mic indicator in the top bar, 7-day camera/mic/screen & network log in **What Apps Did**, and a per-app offline switch in **Internet per App**
* **Private by design:** App Check works offline, the AI answers on your own computer, and optional DoodleOS Cloud relays pass `AES-256-GCM` ciphertext straight through memory with zero storage
* **On from the start:** a firewall, Wayland keyboard isolation, AppArmor, hourly **Go Back** restore points and automatic security fixes
* **Yours to check:** the code is right here. [How it all fits together](os/README.md#how-it-fits-together)

**🪟 Windows programs & Steam games:** open an `.exe` or `.msi` and DoodleOS runs it with Wine in a sandbox (installed apps show up in Launchpad). For games, **Settings › Gaming** sets up **Steam**, Proton, an FPS overlay and compatibility checks in one click.

## ✨ Built-in Local AI

DoodleOS includes an **optional** local AI powered by **Liquid AI's LFM2 1.2B** (for 4 GB Chromebooks & low-RAM PCs) and **Google's open Gemma 4** models (Apache 2.0). Nothing is downloaded until you turn it on in **Settings › AI**, your prompts never leave your computer, and idle models unload from memory automatically so your RAM stays free.

| Model | Download | Memory needed | Best for |
|:--|--:|--:|:--|
| **LFM2 1.2B** | 0.7 GB | 2–4 GB RAM | Chromebooks & low-RAM laptops (text only, instant) |
| **Gemma 4 E2B** | 2.8 GB | 6 GB RAM | Fast Spotlight answers, actions, timers, spelling & grammar fixes |
| **Gemma 4 E4B** | 4.6 GB | 8 GB RAM | Everyday writing (<kbd>Super</kbd> + <kbd>W</kbd>), summarizing & screen Q&A (<kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>A</kbd>) |
| **Gemma 4 12B** | 7.0 GB | 16 GB RAM | Sharp writing, **Jobs** batch tasks, vision questions & Terminal `ask` |
| **Gemma 4 26B-A4B** | 13.6 GB | 24 GB RAM | Mixture-of-Experts speed on long documents and deeper reasoning |
| **Gemma 4 31B** | 16.4 GB | 32 GB+ RAM | Maximum on-device reasoning |

* **Do things from Spotlight & by voice:** ask <kbd>Super</kbd> + <kbd>Space</kbd> (or speak with <kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>Space</kbd>, offline) to change settings, set timers, find files by meaning or start a Doodle Drop — changes show a confirmation card first.
* **Writing helper, Jobs & Terminal `ask`:** press <kbd>Super</kbd> + <kbd>W</kbd> on selected text anywhere, use **Jobs** to sort Downloads or read receipts with one-click undo, or type `ask` in the Terminal (never runs a command by itself).
* **Ask from your phone & per-app consent:** query your home computer's own AI at home or when you're out with **Doodle Phone Connect**, and approve or block local AI access per app.

## 🧩 How to code it

**Never coded before? That's fine.** Make a real app in about 15 minutes. The [**beginner's guide**](os/docs/CODING.md) explains each step in plain words.

<table>
<tr>
<td width="50%" valign="top">

**1. Get the SDK.** DoodleOS already has it. On another computer, paste one line into a terminal:

```sh
# Mac and Linux
curl -fsSL %%DEV%%/sdk/install.sh | sh
```

```powershell
# Windows, in PowerShell
irm %%DEV%%/sdk/install.ps1 | iex
```

**2. Make an app and open it.** It updates each time you save:

```sh
doodle-sdk new todo
doodle-sdk run todo
```

**3. Write the code.** Open the `todo` folder in an editor, such as [VS Code](https://code.visualstudio.com), and paste in the three files below.

</td>
<td width="50%" valign="top">
<img src="os/docs/front/todo.png" alt="The finished to-do app with three things in it, one of them done">
<p align="center"><sub>The app you make</sub></p>
</td>
</tr>
</table>

<details>
<summary><b>📄 index.html</b>: what's on the page</summary>

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>My To-Do</title>
<link rel="stylesheet" href="/_doodle/ui.css">
<link rel="stylesheet" href="style.css">
<script type="module" src="app.js"></script>
</head>
<body>
<main>
  <h1>My To-Do</h1>
  <form id="form">
    <input class="field" id="text" placeholder="What do you need to do?">
    <button class="btn primary">Add</button>
  </form>
  <div class="group" id="list"></div>
</main>
</body>
</html>
```

</details>

<details>
<summary><b>🎨 style.css</b>: how it looks</summary>

```css
main { max-width: 520px; margin: 0 auto; padding: 32px 24px; }
form { display: flex; gap: 8px; margin: 20px 0; }
#text { flex: 1; }
.done { text-decoration: line-through; opacity: 0.5; }
#list { margin-top: 20px; }
#list input { accent-color: gold; }
```

</details>

<details>
<summary><b>🧠 app.js</b>: what it does</summary>

```js
import { $ } from '/_doodle/ui.js';

// 1. Get the list that was saved last time. The first time, it's empty.
const todos = await doodle.storage.get('todos', []);

// 2. Draw the list on the screen.
function draw() {
  $('#list').replaceChildren(...todos.map((todo, number) => {
    const row = document.createElement('label');
    row.className = 'item';

    const box = document.createElement('input');
    box.type = 'checkbox';
    box.checked = todo.done;
    box.onchange = () => { todo.done = box.checked; save(); };

    const words = document.createElement('span');
    words.className = todo.done ? 'lbl done' : 'lbl';
    words.textContent = todo.text;

    const remove = document.createElement('button');
    remove.className = 'btn';
    remove.textContent = 'Delete';
    remove.onclick = () => { todos.splice(number, 1); save(); };

    row.append(box, words, remove);
    return row;
  }));
}

// 3. Save the list, then draw it again.
function save() {
  doodle.storage.set('todos', todos);
  draw();
}

// 4. When someone presses Add, put the new thing in the list.
$('#form').onsubmit = event => {
  event.preventDefault();
  const text = $('#text').value.trim();
  if (!text) return;
  todos.push({ text, done: false });
  $('#text').value = '';
  save();
};

draw();
```

</details>

**4. Make it yours.** Change a word, a color or a button, save, and watch the app change. Then [add the AI](os/docs/CODING.md#5-add-the-ai) and [share it](os/docs/CODING.md#6-share-your-app) as one `.doodle` file — or publish it directly inside the DoodleOS **App Store** (`doodlectl publish`).
Your apps are yours, and you may sell them.

### Change DoodleOS itself

The desktop is made of web pages too, so you can work on it in a browser, on a Mac or Linux computer, without installing DoodleOS:

```sh
git clone %%REPO%%.git
cd DoodleOS
DOODLE_DEV=1 DOODLE_HOME="$PWD/try" DOODLE_PORT=8642 python3 os/services/doodled/doodled.py
```

Open <http://127.0.0.1:8642/dev.html>, change a file in [`os/shell`](os/shell), and reload the page. [Which file does what](os/docs/CODING.md#7-change-doodleos-itself)

📚 [Beginner's guide](os/docs/CODING.md) · [SDK guide](os/docs/SDK.md) · [Developer site](%%DEV%%/) · [Linux apps on DoodleOS](os/docs/APPS.md)

## 🔨 Build it yourself

On a computer or virtual machine with **Debian 13**:

```sh
git clone %%REPO%%.git
cd DoodleOS
sudo OUT="$HOME/doodle-out" bash os/build/build-all.sh amd64      # or arm64, or all
```

You get the ISO and its packages in `~/doodle-out`. The [developer README](os/README.md#building) explains each piece.

| Folder | What's inside |
|:--|:--|
| 🖥️ [`os/shell`](os/shell) and [`os/session`](os/session) | The desktop and built-in apps: bar, Dock, Spotlight, Settings, App Store, Photos, PDF Editor, Jobs, Passwords, Maps |
| 📱 [`os/phone`](os/phone) and [`os/switch`](os/switch) | **Doodle Phone Connect** (a web page on the phone) and **SwitchToDoodleOS** (**Bring Your Things**) |
| 🦀 [`os/rust`](os/rust) | The parts that guard and accelerate the system: sandbox, administrator helper, AI runner, seamless boot splash, zero-knowledge crypto |
| 🦠 [`os/antivirus`](os/antivirus) | The virus engines |
| 🧠 [`os/services`](os/services) | The desktop's brain, biometrics, Family limits, restore points, installer, and the `cloud` relay |
| 🧩 [`os/sdk`](os/sdk) | The SDK for making apps |
| 💿 [`os/build`](os/build) and [`os/packaging`](os/packaging) | Everything that builds the packages and the ISOs |
| 🌐 [`os/website`](os/website) | The websites and documentation builder |

**What isn't here:** the server that gives apps a Doodle Signature, and secret keys. DoodleOS works without that server and doesn't contact it when you open an app.

## 💬 Questions

<details><summary><b>Is it really free?</b></summary><br>Yes, for personal use. There are no ads, no subscription and no account.</details>
<details><summary><b>Can I keep Windows?</b></summary><br>Yes. Choose <b>Install alongside</b>. A menu at each start lets you pick DoodleOS or Windows.</details>
<details><summary><b>Do I have to use the AI?</b></summary><br>No. Nothing is downloaded until you pick a model, and you can delete it any time.</details>
<details><summary><b>What if I change my mind during the install?</b></summary><br>Nothing on your disks is erased until you press <b>Install</b>. Before that, just restart.</details>
<details><summary><b>Will it work on my computer?</b></summary><br>Most PCs from the last ten years should work, and Intel/AMD Chromebooks unlocked with MrChromebox UEFI firmware work too. The <a href="%%SITE%%/hardware">hardware page</a> has an interactive 20-second compatibility check and the full driver list. Start it from a USB stick to find out: you can try Wi-Fi, sound and graphics before you install anything.</details>

**Found a problem, or have an idea?** [Open an issue](%%REPO%%/issues). It helps to say which computer you have.

## 📖 Documentation

**[Read it on the website](%%SITE%%/docs/)**, with a search, or here:

| Use DoodleOS | Stay safe and fix things | Make apps |
|:--|:--|:--|
| [Install](os/docs/INSTALL.md) | [Security and privacy](os/docs/guide/security.md) | [Learn to code](os/docs/CODING.md) |
| [First steps](os/docs/guide/first-steps.md) | [Updates](os/docs/guide/updates.md) | [SDK guide](os/docs/SDK.md) |
| [The desktop](os/docs/guide/desktop.md) | [When something goes wrong](os/docs/guide/troubleshooting.md) | [doodle.json](os/docs/guide/manifest.md) |
| [Keyboard shortcuts](os/docs/guide/shortcuts.md) | [Terminal commands](os/docs/guide/terminal.md) | [window.doodle](os/docs/guide/api.md) |
| [Apps](os/docs/guide/apps.md) and [the AI](os/docs/guide/ai.md) | [Every setting](os/docs/guide/settings.md) | [Linux apps](os/docs/APPS.md) |
| [Devices and printing](os/docs/guide/devices.md) | [All DoodleOS websites](os/docs/guide/links.md) | [Build DoodleOS](os/docs/guide/build.md) |

**📝 From the [DoodleOS Blog](%%SITE%%/blog/):**
* **For Everyone:** [What's new in 1.03 & 1.04](%%SITE%%/blog/1-03-release.html) · [Switching without a USB stick](%%SITE%%/blog/switching-without-usb.html) · [How DoodleOS keeps you safe](%%SITE%%/blog/staying-safe.html) · [Private local AI](%%SITE%%/blog/local-ai.html) · [Updates you can undo](%%SITE%%/blog/updates-and-rollbacks.html)
* **For Developers:** [Inside the capability sandbox](%%SITE%%/blog/capability-sandbox.html) · [Your first SDK app](%%SITE%%/blog/first-sdk-app.html) · [Why WebKit + GTK4](%%SITE%%/blog/webkit-gtk4.html) · [Anatomy of `doodle.json`](%%SITE%%/blog/doodle-json-manifest.html) · [Talking to `window.doodle`](%%SITE%%/blog/window-doodle-api.html) · [Ed25519 signing & key continuity](%%SITE%%/blog/signing-and-notarizing.html)

## 📄 License

The [DoodleOS Personal License](LICENSE), in short:

| | |
|:-:|:--|
| ✅ | Use it, read it, change it and share it, for free, for personal use |
| ✅ | Sell the apps you make with the SDK |
| ❌ | Anything commercial with DoodleOS itself, unless we agreed to it in writing |
| ❌ | Using the DoodleOS name, logo, icons, wallpapers or other artwork for your own version |

So this is source you can read and build, but not "open source" in the official sense. Some parts have their own license: `os/antivirus` is GPL-2.0-or-later, the fonts are under the SIL Open Font License, and the files in `os/session/protocols` say theirs inside.

## 🆕 Changelog

%%NEWS%%

[See every change](os/docs/CHANGELOG.md)

<div align="center">
<br>
<a href="%%SITE%%/"><img src="os/website/public/img/logo.svg" width="72" alt="DoodleOS"></a>
<br><br>
<b>🎄 Ready for a brighter computer this holiday season? ❄️</b><br>
<a href="#-set-it-up">Set it up</a> · <a href="%%SITE%%/">doodleos.kvchub.com</a> · <a href="%%SITE%%/hardware">Hardware check</a> · <a href="%%SITE%%/blog/">Blog</a> · <a href="%%DEV%%/">Developers</a>
<br><br>
<sub>🎁 Happy Holidays &amp; Happy New Year from DoodleOS · Built with care on Debian 13</sub>
</div>
