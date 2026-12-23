# Terminal commands

Nothing on DoodleOS needs the terminal, but it's there whenever you want it: `Super + T`.

**Copy and paste:** select text and it's copied. `Ctrl + V` pastes (so does `Ctrl + Shift + V`). `Ctrl + C` doesn't copy here: in a terminal it stops the command that's running.

## ask: plain words in the Terminal

If you turned on the [on-device AI](ai.md), you don't have to memorize Linux flags. Type `ask` followed by what you want in plain words:

```sh
ask which files here are the biggest
```

The AI explains what the command will do, highlights any risks in red, and puts the command on your line so you can check or edit it. **It never runs a command by itself.**

## doodlectl: control the desktop

| Command | What it does |
|:--|:--|
| `doodlectl spotlight` | Opens search. Also `launchpad`, `clipboard`, `control-center`, `menu`, `tour` and `show-desktop` |
| `doodlectl palette` | Opens **Commands** (`Super + K`): everything DoodleOS can do in one list |
| `doodlectl notifications` | Opens the notification history (`Super + N`). `emoji` opens the emoji and symbol picker (`Super + .`) |
| `doodlectl snap` | Shows window layouts (`Super + Z`). `workspaces` opens the workspaces view (`Super + Tab`), and `small` pins a small window on top (`Super + Shift + P`) |
| `doodlectl focus Work` | Turns on a Focus mode by name, or `doodlectl focus off` to end it |
| `doodlectl capture` | Opens the screenshot and screen-recording toolbar (`Super + Shift + S`) |
| `doodlectl record` | Starts or stops a screen recording (`Super + Shift + R`) |
| `doodlectl screenshot area` | Takes a screenshot and prints where it was saved. `screen` captures the whole screen |
| `doodlectl ask-screen` | Select a part of the screen and ask the AI about it (`Super + Shift + A`) |
| `doodlectl ask "Why is the sky blue?"` | Asks your local AI and streams the answer in the terminal |
| `doodlectl command "find big zip files"` | Prints a suggested terminal command and warnings without running it |
| `doodlectl writer` | Opens the writing helper for the selected text (`Super + W`). `translate` translates the selection (`Super + Shift + T`) |
| `doodlectl read-text` | Draw a box to copy text from any picture on screen (`Super + Shift + O`) |
| `doodlectl captions` | Turns live captions on or off (`Super + Shift + C`) |
| `doodlectl voice` | Listens for an offline voice command (`Super + Shift + Space`) |
| `doodlectl reader` | Turns the screen reader on or off (`Super + Alt + S`) |
| `doodlectl nearby` | Opens Nearby Share to send files to another DoodleOS computer on your Wi-Fi |
| `doodlectl drop send FILE` | Streams a file live with **Doodle Drop** (zero cloud storage) and prints the one-time code and `#` link. Also `note "text"`, `receive CODE [KEY]`, `stop` and `status` |
| `doodlectl phone send FILE` | Sends one or more files to your linked phone |
| `doodlectl publish FILE.doodle` | Submits a signed `.doodle` app to the App Store (needs a Doodle Account) |
| `doodlectl cloud off` | Turns off everything that uses DoodleOS Cloud; `doodlectl cloud default` turns it back on |
| `doodlectl open FILE` | Opens a file, with the same antivirus and App Check protections as a double-click |
| `doodlectl open-default browser` | Opens your default browser. Also `files` and `terminal` |
| `doodlectl print` | Prints the window in front (`Super + P`) |
| `doodlectl volume up` | Changes speaker volume (`up`, `down` or `mute`). `mic-mute` toggles the microphone, and `brightness up` or `down` adjusts the screen |
| `doodlectl status` | Network, battery, sound and AI status, as JSON |

## doodle-sdk: make apps

| Command | What it does |
|:--|:--|
| `doodle-sdk new FOLDER` | Makes a new app. `--template ai` starts with AI. Also `--name`, `--id` and `--developer` |
| `doodle-sdk run FOLDER` | Opens the app, and reloads when you save. `--browser` uses the preview |
| `doodle-sdk check FOLDER` | Looks for mistakes |
| `doodle-sdk keygen` | Makes your developer key, once |
| `doodle-sdk pack FOLDER` | Makes the signed `.doodle` file. `-o FILE` chooses where |
| `doodle-sdk info FILE` | Shows who signed a package and what it may use |
| `doodle-sdk notarize FILE` | Asks for a Doodle Signature |
| `doodle-sdk install FILE` | Installs an app on this computer (DoodleOS only) |
| `doodle-sdk list` | Lists installed `.doodle` apps (DoodleOS only) |
| `doodle-sdk remove ID` | Removes one (DoodleOS only) |

`doodle-sdk COMMAND --help` lists all options.

## Debian's commands

DoodleOS is Debian 13, so what you read about Debian 13 mostly works here too.

| Command | What it does |
|:--|:--|
| `sudo apt update` and `sudo apt upgrade` | Updates the system, without the snapshot that Settings saves first |
| `sudo apt install NAME` | Installs a Debian package |
| `flatpak list` | Lists the apps from the App Store |
| `flatpak install flathub ID` | Installs one |
| `journalctl -b -p err` | Shows errors since the last start |
| `uname -r` | Shows the Linux version |

**Careful:** `sudo` can change or break anything. Don't paste a command that you don't understand.
