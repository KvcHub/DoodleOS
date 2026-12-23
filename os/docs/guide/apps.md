# Apps

Where to get apps, how to play Steam games or publish your own `.doodle` app, what DoodleOS does with programs from other places, and how to control what every app can reach.

## The App Store

The App Store has thousands of Linux apps from [Flathub](https://flathub.org), alongside `.doodle` apps published directly by DoodleOS developers. Every one of them runs in a sandbox. Search or browse, press the button to get an app, and it appears in `Super + A`.

* **Ratings and reviews:** if you sign in with a free optional **Doodle Account** (**Settings › Doodle Account** — no email address needed), you can rate and review apps in the App Store.
* **To remove an app,** open the App Store, choose **Installed** and press **Remove**. Its settings and files stay, in case you get it again. **Updates** come through **Settings › Software Update**.
* **Settings › Storage › Remove unused app parts** (or **Settings › Clean Up**) clears what removed apps left behind.

## Publish an app to the App Store

Made your own `.doodle` app with the SDK? You can put it directly in the App Store for everyone on DoodleOS to find, install, rate and review:

1. Create or sign in to your **Doodle Account** in **Settings › Doodle Account**.
2. Pack your signed app (`doodle-sdk pack`).
3. Open the **App Store**, go to **Publish an app** and pick your `.doodle` file — or run `doodlectl publish your-app.doodle` in the Terminal.

Once reviewed, your app appears in the same search and category lists as every other app in the App Store, and installed copies receive updates through **Settings › Software Update**.

## Which file for which program?

| File | What it is | What happens when you open it |
|:--|:--|:--|
| `.doodle` | An app made for DoodleOS | Shows who made it and what it may use, and then installs |
| `.flatpakref`, `.flatpak` | A Flatpak app | Asks, then installs |
| `.deb` | A package for Debian | Asks, then installs. Choose one for **Debian 13** |
| `.AppImage`, a Linux program | Runs without installing | Scanned, waits for **Open Anyway**, then runs in a sandbox |
| `.exe`, `.msi` | A Windows program or installer | The same, and runs through Wine. Installed programs appear in Launchpad |
| `.app` | A Mac program | Experimental: most Mac apps with windows don't work |

If there's a choice, take the app from the App Store.

## "Can't be opened yet"

DoodleOS stops a program when it can't check who made it. This is **App Check**. If you trust where the program came from:

1. Open **Settings › Privacy & Security**.
2. Find the program under **App Check**.
3. Press **Open Anyway**.

DoodleOS remembers your answer for exactly that file, and asks again if the file changes. For a `.doodle` app, updates from the same developer open too.

## Windows programs

Open the `.exe` or `.msi`. The first time, DoodleOS downloads the Windows translator (Wine). The program opens straight away in a sandbox, with a private folder of its own.

**It asks when it needs something.** The first time a program tries to use the internet, open your Documents folder, or use the camera or the microphone, it waits and DoodleOS asks you. Choose **Allow** and it carries on. Choose **Don't allow** and it runs without. You're asked once for each thing.

Programs installed by a Windows setup wizard automatically appear in **All apps** (`Super + A`) so you can launch or pin them to the Dock like any native app.

Change your answers in **Settings › App Permissions**; a change counts the next time the program opens. Press **Ask again next time** there to be asked again. If a program shows no window, turn on **Older display system** for it. **Settings › Windows & Mac Apps** can download Wine in advance, remove it, or make programs ask again every time they open.

**Not every program works.** Programs that need their own low-level Windows drivers usually don't. Look in the App Store first, because many well-known programs have a Linux version.

## Games

Open **Settings › Gaming** to set up PC gaming in one click:

* **One-click Steam & Proton:** installs Steam together with Proton (Valve's translator for Windows games) and the performance overlay in one go on Intel and AMD PCs.
* **Game compatibility check:** lists your installed Steam games and tells you straight away which ones run smoothly and which ones block Linux with kernel anti-cheat (such as Fortnite or Valorant — for those, use cloud gaming in the browser, or **Restart into Windows** on a dual-boot PC, which boots Windows once and starts DoodleOS again next time).
* **Performance overlay:** shows frames per second, temperature and memory in the corner of Steam games (`Right Shift + F12` hides or shows it).
* **Full speed & Gaming Focus:** automatically switches your processor to performance mode, pauses file indexing and background backups while you play, and turns on the **Gaming** Focus mode so notifications wait until you quit the game.

## Controlling what apps can reach

Four pages in **Settings** let you see and limit what every app on your computer can do:

* **Settings › App Permissions:** filter all your App Store apps, `.doodle` apps and allowed Windows programs by **Camera**, **Microphone**, **Location**, **Files** or **Internet**, and switch off anything an app doesn't need.
* **Settings › App Sandboxes:** shows every app running right now, how well it's walled off from your files, what it's using at this moment, and a button to stop it cleanly.
* **Settings › Internet per App:** a per-app network switch. Turn any App Store or system app off and it can't reach the internet or your home network at all.
* **Settings › What Apps Did:** shows which apps used your camera, microphone or screen over the last week, and how much data each app sent and received. Whenever an app is actively seeing or hearing you, its name also shines in the top bar.

## Apps made for DoodleOS

A `.doodle` file is one app in one signed file. Before it installs, you see:

* **who made it**, and whether DoodleOS can check that;
* **what it can use**, with the developer's reason for each thing;
* **what it says it collects** about you;
* **its keyboard shortcuts**, if it has any.

An app that doesn't ask for the internet can't use it at all. You can switch each permission off later in **Settings › App Permissions** or **Settings › Privacy & Security**, and each shortcut in **Settings › Keyboard**.

Want to make one? [Learn to code](../CODING.md) starts from zero, and **Settings › Developer** installs Git, Python's tools, Node and compilers with one switch.

## Default apps

**Settings › Default Apps** decides what opens web links, email, folders, text files, pictures, videos, music and PDFs, and **Settings › Start-up Apps** controls what opens by itself when you log in.
