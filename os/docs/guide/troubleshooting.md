# When something goes wrong

Find what you see, and try the steps in order.

## It doesn't start from the USB stick

1. Press the start-up menu key right after turning the computer on: often F12, F11, F9 or Esc.
2. Write the stick again. In Rufus, choose *DD mode*. Try another USB port, too.
3. Check that the download is complete: compare it with the [SHA-256](https://doodleos.kvchub.com/#download).
4. In the firmware settings (F2 or Del at power-on), allow the *Microsoft third-party UEFI CA*, or turn Secure Boot off.
5. DoodleOS needs UEFI. A very old PC that only has "Legacy" or "BIOS" mode can't start it.

## The installer says "No disk found"

If an earlier no-USB install attempt left a copy of the installer on your internal drive and the computer started from that disk instead of loading into memory, the disk is busy and can't be wiped yet:

* Press **Restart & unlock disk** right inside the installer — or restart from your USB stick and choose **Try or install DoodleOS (load into memory / RAM)** in the USB start-up menu. Once DoodleOS runs from memory, the internal disk is completely unlocked and ready to install onto.

## After the Windows helper, Windows just starts again

Your PC's firmware blocks other start-up entries. Allow the *Microsoft third-party UEFI CA* (or turn Secure Boot off for the install) in firmware settings (F2 or Del at power-on), then run the helper again — it reuses both the download and the partition it made.

## The installer says there isn't enough room

Installing next to another system needs about 26 GB of **unpartitioned** space. In Windows, open *Disk Management*, right-click C: and choose *Shrink Volume*. The [Windows helper](../INSTALL.md#1-from-windows-no-usb-stick) can do this for you.

## The screen stays black, or DoodleOS won't start

1. Wait a minute. The first start takes longer.
2. Try another cable or screen, and the computer's own graphics port if it has one.
3. Turn the computer on, press **Esc** a few times while it starts, and choose **[Undo last update](updates.md#undo-an-update)** or **[Go back an hour](updates.md#go-back-to-an-earlier-hour)** in the start-up menu. Neither touches your personal files.
4. NVIDIA cards are the most likely to have trouble. See the [hardware page](https://doodleos.kvchub.com/hardware).

## Wi-Fi doesn't work

**Did you install from the original 1.0 download?** Wi-Fi couldn't connect there; it was fixed in 1.03 and every newer ISO. Get online once with a network cable or Android USB tethering, then [update from the terminal](updates.md#updating-from-103-or-older).

1. Open **Settings › Wi-Fi**. Is it switched on? Some laptops also have a key or a switch for it.
2. Run **Settings › Check This Computer** to see whether your Wi-Fi chip was detected.
3. If it says *No Wi-Fi hardware found*, get online temporarily with a network cable or your phone's USB tethering, install all updates (and firmware updates) in **Settings › Software Update**, and restart.
4. Still nothing? Look up your Wi-Fi chip on the [hardware page](https://doodleos.kvchub.com/hardware). A small USB Wi-Fi adapter that works with Linux is a cheap way out.

**It joins, but there's no internet:** forget the network with the trash button and join again. On a hotel or airport network, open any website to get its sign-in page.

## No sound

Open **Settings › Sound**. Choose another output, check that *Mute* is off (both for the main output and for that specific app under **Apps**), and unplug headphones. A screen connected by HDMI often takes over the sound output.

## An app doesn't open, or can't reach the internet

* **"Can't be opened yet":** that's [App Check](apps.md#cant-be-opened-yet).
* **"Wasn't opened":** the antivirus found something in it. See [Viruses](security.md#viruses).
* **An app says it's offline while Wi-Fi works:** check **Settings › Internet per App** and **Settings › App Permissions** to see if internet access was switched off for that app.
* **Nothing happens with a Windows program:** find it in **Settings › App Permissions**, turn on *Older display system*, and open it again.
* **An App Store app crashes:** check **Settings › Software Update**, or view the crash details in **Settings › Crash Reports**.

## The computer is slow

1. An AI model that's too big uses a lot of memory. Choose a smaller one in **Settings › AI**, or turn the AI off.
2. Look in **Settings › Clean Up** and **Settings › Storage**. A nearly full disk makes everything slow.
3. Check **Settings › Health** for disk or temperature warnings.
4. On a laptop, check that **Low-power mode** isn't switched on in **Settings › Battery & Power**, and pick *Balanced* or *Performance*.

## The AI doesn't answer

| It says | Do this |
|:--|:--|
| No AI model is installed yet | Press **Choose a model** in **Settings › AI** |
| AI is turned off | Switch it on in **Settings › AI** |
| The AI service is not running | Wait a few seconds (the desktop reconnects automatically), or log out and back in |

## The lock screen says "Locked remotely"

Someone used your 20-character emergency code at **Remote Lock** (`doodleos-cloud.kvchub.com/lock/`). While remotely locked, sound is muted and fingerprint and face unlock are paused on purpose. Type your **account password** to unlock the computer and clear the recovery message (or press **Clear** in **Settings › Remote Lock**).

## I forgot my password

* **Fingerprint or face stopped working:** type your account password — your password always works, and is required after every restart.
* **Your login password:** another administrator on the computer can change it in **Settings › Users**.
* **The disk password** of an encrypted disk: use the **paper recovery key** you saved from **Settings › Disk Encryption**. Without either the disk password or the recovery key, an encrypted disk cannot be opened and you can only install again, which erases everything.

## The printer or scanner doesn't appear

Check that it's on, and on the same Wi-Fi (guest Wi-Fi networks often hide printers and phones from your computer). Then try a USB cable, open **Print & Scan** (`Settings › Printers › Print & Scan…`), or press **Add a printer**.

## A file is gone or was overwritten

1. Look in **Files › Trash**.
2. Open **Older Versions** (or right-click the file or folder in **Files › Scripts › Older versions**) — DoodleOS keeps hourly versions of your files, including deleted ones.
3. Plug in your backup drive and check **Settings › Backup › Look through your backups**.
4. Check **Settings › Virus Protection**, in case the antivirus sealed a suspicious file in quarantine.

## Remove DoodleOS

**You installed it next to Windows:**

1. Copy your files to another drive.
2. Start Windows and open *Disk Management*.
3. Delete the partitions that belong to DoodleOS. Be careful: deleting the wrong one erases Windows. If you aren't sure, ask somebody who knows.
4. Right-click C: and choose *Extend Volume*.

**It's the only system:** install another one from a USB stick, which replaces it.

## Ask for help

You can report hardware issues directly from **Settings › Check This Computer**, or app crashes from **Settings › Crash Reports** (nothing is sent until you read the report and click to submit).

Or [open an issue on GitHub](https://github.com/KvcHub/DoodleOS/issues) and say:

* what you did, what you expected and what happened;
* which computer you have (**Settings › About**);
* which version (see [Updates](updates.md#which-version-do-i-have)).

Issues on GitHub are public, so leave out passwords, recovery codes, email addresses and anything else private. A screenshot (`Super + Shift + S`) helps a lot.
