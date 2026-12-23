# Security and privacy

What protects you from the start, how fingerprint, face unlock and Remote Lock keep a laptop safe, how to see what apps do, and what DoodleOS sends over the internet.

## What's on by default

| Protection | What it does |
|:--|:--|
| Firewall | Blocks connections to your computer that nobody asked for |
| Doodle Antivirus | Checks new files the moment they arrive |
| App Check | Stops programs whose maker can't be checked, until you allow them |
| Sandboxes and keyboard isolation | Keep App Store apps, `.doodle` apps and programs from other systems away from your files and stop apps from reading what you type in other windows |
| Live camera & mic indicator | Shows an app's name in the top bar whenever it sees or hears you |
| Automatic security fixes | Install by themselves, after a copy of the system is saved |
| Hourly restore points & file versions | Let you roll back broken changes or recover overwritten files (**Go Back** and **Older Versions**) |
| AppArmor and a hardened kernel | Limit what system services can do, even if one is broken into |
| A new network address for each Wi-Fi | Makes it harder to follow you between networks |

**Disk encryption** is your choice when you install (and manageable in **Settings › Disk Encryption**). **Secure Boot** works on Intel and AMD PCs.

## Fingerprint and face

First-boot Setup automatically detects your computer's camera or fingerprint sensor and offers **Face Unlock** and **Touch Unlock** right away, and you can manage them any time in **Settings › Fingerprint & Face**:

* **Touch Unlock (fingerprint):** uses your laptop's built-in or USB fingerprint reader to unlock the screen, approve app installs and system changes, and open your **Passwords** vault in one touch.
* **Face Unlock:** uses an infrared camera (which works in the dark) or any standard webcam with an on-device liveness check — such as asking you to turn your head slightly — so a photograph can't unlock your computer.
* **Mini PCs and desktops:** if your computer doesn't have a built-in camera or sensor, plug in any standard USB webcam (or USB fingerprint reader), then go to **Settings › Fingerprint & Face › Set up…**.
* **Stays on this computer:** fingerprint and face data never leave your hardware. Your password always works, and DoodleOS always requires your password after a restart, for **Passwords** once after each boot, and whenever **Remote Lock** has been triggered.

## Remote Lock

Misplaced your laptop at a café, on a train or at school? Set up **Settings › Remote Lock** ahead of time and save its **20-character emergency code** in your phone's password manager:

1. From any phone or computer browser, open the lock page shown in **Settings › Remote Lock** (`doodleos-cloud.kvchub.com/lock/`).
2. Enter your 20-character code and an optional message for whoever finds the laptop (for example, a phone number to call).
3. As soon as your laptop touches the internet, it locks the screen immediately, mutes its speakers, turns off fingerprint and face unlock until your account password is typed, and displays your recovery message on the lock screen.

**Zero tracking:** DoodleOS Cloud never knows which computer is yours. Your emergency code derives both the anonymous mailbox ID and an `AES-256-GCM` key locally in the browser, and the encrypted lock signal self-destructs the moment your laptop receives it. Unlocking with your password clears the lock-screen message.

## Seeing and limiting what apps do

* **Top-bar indicator and What Apps Did:** while any app uses your camera or microphone, its name appears in the top bar. **Settings › What Apps Did** keeps a local 7-day log of which apps used your camera, microphone or screen and how much network data each app sent and received (with a **Forget…** button to clear the list).
* **App Permissions, App Sandboxes and Internet per App:** **Settings › App Permissions** switches off camera, microphone, location, files or internet per app; **Settings › App Sandboxes** shows every running app and how strongly it's isolated; and **Settings › Internet per App** blocks any App Store or system app from reaching the internet or your local network completely.

## Passwords

The built-in **Passwords** app keeps your logins, notes and two-step verification (TOTP) codes encrypted with one master password that only you know:

* It generates strong unique passwords when you sign up for sites.
* It fills logins into your browser **only** on the exact website domain they belong to, and **only** while Passwords is unlocked — never silently in the background while locked.

## Viruses

Doodle Antivirus uses two engines: ClamAV, with more than 3.6 million signatures, and DoodleOS's own checks, for example for a program that pretends to be a PDF. It watches Downloads, the Desktop, Documents and the places that programs use to start by themselves. It also scans each app when it's installed.

When it finds something, the file goes to **quarantine**. It's encrypted there, so it can't run or be opened by mistake. In **Settings › Virus Protection** you decide:

* **Erase for Good** destroys it completely. This is the right choice in almost every case.
* **Open Anyway** puts the file back and opens it. Only do this if you're sure it's a mistake.

**Scan now** checks your whole home folder, and you can keep working meanwhile. The list of known viruses downloads the first time you're online; until then, DoodleOS's own checks protect you.

## App Check

These open straight away:

* apps from the App Store
* `.doodle` apps with a **Doodle Signature**: a server scanned them and signed them
* apps from developers that you or your school or company trust

Everything else is scanned, and then waits in **Settings › Privacy & Security** until you choose **Open Anyway**. A Doodle Signature says that nothing harmful was found. It doesn't say that an app is good or honest.

## Encryption

Choose **Encrypt** when you install DoodleOS so nobody can read your files without your password, even if they take the disk out of the computer.

In **Settings › Disk Encryption** you can:

* **Change your disk password** (the password asked when the computer starts up, separate from your login password).
* **Create a paper recovery key:** a long number to write down and keep safe at home, which unlocks the disk if you ever forget the disk password. Without either the password or a recovery key, encrypted files can never be recovered.
* **Encrypt USB sticks and external drives** so lost thumb drives stay private too.

## Backups, Older Versions and Go Back

* **Older Versions** saves hourly snapshots of your files right on the disk so you can inspect changes or bring back an overwritten or deleted file (you can clear old versions any time in **Settings › Go Back** if you want the space back or want deleted files gone for good).
* **Settings › Go Back** rolls the whole system — apps, updates and system settings — back to an earlier hour while leaving your personal files untouched (and **Go back an hour** is right in the `Esc` boot menu if the computer won't start).
* **Settings › Backup** saves encrypted versioned backups to a USB drive automatically whenever you plug it in.

## Guests, Kiosk and Family

* **Guest account (**Settings › Guest & Kiosk**):** lets a visitor log in without a password. Everything they do is wiped clean the moment they log out, and they cannot see your files. (Note: if a child's account has screen-time limits on the computer, keep Guest off so they can't switch into Guest for unlimited time.)
* **Kiosk mode (**Settings › Guest & Kiosk**):** boots straight into a single website or app in full screen — great for a shop, library or wall display — and resets itself fresh whenever nobody uses it for a few minutes.
* **Family (**Settings › Family**):** sets daily screen-time budgets, night-time bedtimes and parent approval for new apps on a child's account. Parents see how long each app was used — never what their child writes, reads or looks up — and children can see their own rules clearly. Parents can also approve extra time or adjust bedtime from any phone browser, end-to-end encrypted.

## What DoodleOS sends

DoodleOS requires no account and has no advertising or telemetry in the system. These things use the internet:

| What | Where it goes |
|:--|:--|
| Checking for updates & firmware | DoodleOS's update server, Debian's servers, and LVFS (for hardware firmware) |
| The App Store | Flathub, and DoodleOS Cloud for community `.doodle` apps & themes |
| Virus definitions | ClamAV's servers |
| Downloading an AI, voice or search model, when you choose one | Hugging Face |
| The Windows translator or Developer tools, when you turn them on | Debian's servers |
| Weather widget, when placed on the desktop | Open-Meteo (only the rough town name you choose) |
| "Search the web" in Spotlight | Your browser, with DuckDuckGo |
| The clock | A time server |
| Crash or hardware reports *(only when you inspect the text and click Send)* | DoodleOS Cloud or GitHub Issues |
| Doodle Drop, Remote Help, your phone when you're out, Remote Lock, Family phone controls *(only when you turn one on)* | DoodleOS Cloud — end-to-end `AES-256-GCM` encrypted pass-through; zero bytes stored |

What you type in Spotlight, what you ask the AI, your voice commands, your file search index, what you copy and which apps you open stay on your computer. App signatures are checked offline.

**No cloud at all:** `doodlectl cloud off` turns every cloud feature off, and `doodlectl cloud default` turns them back on.

## Good habits

1. Get apps from the App Store when you can, and switch off internet access for offline apps in **Settings › Internet per App**.
2. Keep automatic security fixes on.
3. Plug in a USB drive for **Settings › Backup** — snapshots on the same disk (**Go Back** and **Older Versions**) don't save you if the computer itself is lost or broken.
4. Choose disk encryption on a laptop, print a recovery key in **Settings › Disk Encryption**, and save a **Remote Lock** code on your phone.
5. Be suspicious of an unexpected file asking for **Open Anyway** — and remember that nobody honest ever calls you out of the blue asking for a **Remote Help** code.

## Report a security problem

Please don't describe a serious hole in public first. Open [an issue on GitHub](https://github.com/KvcHub/DoodleOS/issues) that only says you found a security problem and where, without the details, so we can agree on a way to talk.
