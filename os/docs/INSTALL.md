# Installing DoodleOS

DoodleOS should run on most computers from the last ten years:

* **PCs and laptops** with Intel or AMD processors (x86_64), with or without Secure Boot.
* **ARM64 computers** that start in the standard UEFI way: Snapdragon laptops, Ampere workstations, and
  virtual machines on Apple-silicon Macs (UTM, Parallels, VMware Fusion).

What's tested, what should work and what doesn't: https://doodleos.kvchub.com/hardware

You need 4 GB of memory (8 GB or more for the AI to feel quick) and 32 GB of disk space.

Downloads are on the website, https://doodleos.kvchub.com/, and on GitHub,
https://github.com/KvcHub/DoodleOS/releases: `doodleos-2.0-amd64.iso` for Intel and AMD PCs, `doodleos-2.0-arm64.iso`
for ARM64, each with its `.sha256` checksum.

There are three ways to install it. Each one starts the same installer, which asks a few questions and
changes nothing until you press **Install**.

## 1. From Windows, no USB stick

1. Open **PowerShell** (Start menu → type *PowerShell*). Command Prompt works too.
2. Run this, then choose **Yes** when Windows asks to allow changes:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -Command "cd ([IO.Path]::GetTempPath()); irm https://doodleos.kvchub.com/install/from-windows.ps1 -OutFile doodleos.ps1; .\doodleos.ps1"
   ```

   It downloads the right DoodleOS for the PC (x86_64 or ARM64) and checks it. Already downloaded the ISO?
   Add `-Image C:\Users\you\Downloads\doodleos-2.0-amd64.iso` after `.\doodleos.ps1`, before the closing quote.
3. Answer one question: keep Windows next to DoodleOS, or replace it.
4. Restart. The installer starts first by itself, and loads into memory so your disk is free to install onto.

What it changes on Windows:

* It takes 4.5 GB from C: for a small start-up partition named DOODLEOS, plus the room for DoodleOS if you
  keep Windows.
* It adds a one-time start-up entry.
* If BitLocker is on, it pauses BitLocker for two restarts so you aren't asked for the recovery key.

It needs about 9 GB free on C: (the download and the 4.5 GB start-up partition), plus the room for DoodleOS
if you keep Windows. It checks that before downloading anything. If it stops or you run it again later, it
reuses both the verified download and the DOODLEOS partition instead of making another.

Once DoodleOS is installed next to Windows, the installer removes the DOODLEOS partition and the start-up
entry again. To give those 4.5 GB back to Windows: *Disk Management* → right-click C: → *Extend Volume*.

If Windows starts again instead of the installer, your PC blocks other systems. In the firmware settings
(usually F2 or Del at power-on), allow the *Microsoft third-party UEFI CA*, or turn Secure Boot off for the install.

If you keep Windows, a menu at each start asks which system to use (and **Settings › Start-up Systems** lets you choose the default or restart into Windows once).

## 2. From Linux, no USB stick

Works from any Linux that uses GRUB as its boot loader (Ubuntu, Debian, Fedora, Mint, Pop!_OS and most others):

```sh
curl -fsSL https://doodleos.kvchub.com/install/from-linux.sh | sudo sh
```

It downloads the right DoodleOS for the computer and checks it (or use one you have:
`sudo sh from-linux.sh doodleos-2.0-amd64.iso`), puts the image on your disk and adds **Install DoodleOS** to the start-up menu. When you restart, the
menu shows for 10 seconds: choose **Install DoodleOS** there. If you don't, your current system starts as
usual. The installer runs from memory, so it can replace the current system.

With Secure Boot on, this works from Debian and systems based on it. From Ubuntu, Fedora and others,
turn Secure Boot off for the install (you can turn it back on afterwards), or use a USB stick.

## 3. From a USB stick

1. Write the ISO to a USB stick (8 GB or more) with [balenaEtcher](https://etcher.balena.io),
   Rufus (Windows, in *DD mode*) or `sudo dd if=doodleos-2.0-amd64.iso of=/dev/sdX bs=4M status=progress`.
2. Start the computer from the stick. Most PCs show a start-up menu with F12, F11, F9 or Esc at power-on.
3. Choose **Try or install DoodleOS** — or choose **Try or install DoodleOS (load into memory / RAM)** if your computer has 6 GB of memory or more and you want to unplug the USB stick or unlock every drive cleanly. The live desktop sets your time zone automatically; look around for as long as you like, and open **Install DoodleOS** in the Dock when you're ready.

## In the installer

* **Install alongside**: keeps your current system. It needs about 26 GB of free (unpartitioned) space,
  more if you want room for files. If there isn't enough, shrink Windows first in *Disk Management*, or
  use the Windows script above, which does it for you.
* **Erase this disk**: replaces everything on it.
* **Encrypt**: protects your files if the computer is lost. You type the password when it starts
  (your account password, unless you choose another). Once installed, you can print a paper recovery key in **Settings › Disk Encryption**.
* **Restart & unlock disk**: if an earlier install attempt left an installer copy on your internal drive and there wasn't enough memory to load into RAM automatically, press **Restart & unlock disk** when offered so the installer can unlock the drive.

Installing takes about 5 to 10 minutes. After the restart, Setup helps you connect Wi-Fi, restore from a DoodleOS USB backup if you have one, pick your look and optionally download an on-device AI model. Moving from Windows, a Mac or another Linux PC? Open **Bring Your Things** right after logging in (see [First steps](guide/first-steps.md#bring-your-things)).

## Other computers

* **Apple-silicon Macs (M1 and later)**: DoodleOS runs in a virtual machine (UTM is free; use the
  arm64 ISO). Running it directly on the Mac hardware needs the Asahi Linux boot chain; that's planned
  but not ready.
* **Intel Macs**: use the amd64 ISO from a USB stick (hold Option at start-up).
* **Raspberry Pi 4 and 5**: needs UEFI firmware on the SD card first
  ([pftf/RPi4](https://github.com/pftf/RPi4) or [worproject/rpi5-uefi](https://github.com/worproject/rpi5-uefi)),
  then the arm64 ISO from USB. A ready-made Pi image is planned.

## If an update or change goes wrong

DoodleOS saves a snapshot before each update, plus hourly restore points while you use it. To go back:

* **Settings › Software Update › Undo last update** (or **Settings › Go Back** to pick any earlier hour), then restart; or
* if the computer won't start: press **Esc** a few times (or hold **Shift**) while it starts, and choose
  **Undo last update** or **Go back an hour** in the menu.

Your personal files in your home folder are never touched by either.
