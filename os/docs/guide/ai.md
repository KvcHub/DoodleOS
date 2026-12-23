# The AI

The AI is optional and runs on your own computer. What you ask it, speak to it or let it read never leaves your computer, and it works without internet once the model is downloaded.

## Turn it on

1. Open **Settings › AI**.
2. Choose a model. The one marked **Recommended** fits your computer's memory.
3. Wait for the download. It carries on by itself after a restart or if the Wi-Fi drops, and DoodleOS checks the file before it uses it.

## The models

All of them are Liquid AI's LFM2 1.2B (for very small memory) or Google's Gemma 4 (Apache 2.0 license).

| Model | Download | Memory | Good for |
|:--|:--|:--|:--|
| LFM2 1.2B | 0.7 GB | 2 GB | Very small memory and Chromebooks. Text only, fastest |
| Gemma 4 E2B | 2.8 GB | 6 GB | Small computers. Fast |
| Gemma 4 E4B | 4.6 GB | 8 GB | Most computers |
| Gemma 4 12B | 7.0 GB | 16 GB | Better answers |
| Gemma 4 26B-A4B | 13.6 GB | 24 GB | Big-model quality that's still quick |
| Gemma 4 31B | 16.4 GB | 32 GB | The most capable. Needs a good graphics card to feel quick |

You can have several and switch between them with **Use**. The trash button deletes one and frees its space.

## Ask something, or ask it to do something

Press `Super + Space`, type your question or request and press Tab. After the answer, keep typing to ask a follow-up question.

* **Doing things from Spotlight:** you can ask in plain words to turn on dark mode, set a timer, open an app, find or tidy files, set a reminder or send a file with **Doodle Drop**. Anything that changes something on your computer shows a confirmation card first and waits for your yes. (In **Settings › AI**, you can optionally let small reversible changes — volume, brightness, dark mode and timers — happen right away.)
* **Waking and sleeping:** the first answer after a while takes a moment while the model wakes up. After a few quiet minutes it goes back to sleep and uses zero memory.

**The AI can be wrong.** Check important things, such as health, money and legal questions, with a source you trust.

## Voice control

Press `Super + Shift + Space` and say what you want — *"turn on dark mode"*, *"open Photos"*, *"set a timer for twelve minutes"* or a question for the AI. Speech recognition runs on your own computer without the internet (turn it on and pick your spoken language in **Settings › AI › Voice control**). Your microphone stays completely off except while you are speaking to it.

## Writing helper and clipboard tools

* **Writing helper (`Super + W`):** select text in any app and press `Super + W` to fix spelling and grammar, make it shorter, change the tone or translate it. You can see and change which apps the writing helper is allowed to read in **Settings › AI**.
* **Clipboard (`Super + V`):** every copied text in your clipboard history also has quick buttons to **summarize** it, **fix** its spelling or **translate** it.

## Jobs: tidy files, name scans and read receipts

Open **Jobs** (`Super + A` → *Jobs*) when you have a whole folder of files to sort out. Tell it in plain English what you want:

* *"Sort my Downloads by topic"*
* *"Name these scans after what's in them"*
* *"Make a table of my receipts"*

Jobs shows you **every single move or rename in a preview** before touching anything on disk, and **one click undoes the entire job** afterwards. Common chores in Jobs — tidying by file type, finding duplicate files and shrinking big pictures — also work without turning the AI on.

## Search inside files, by meaning and in Photos

* **File content and meaning search (**Settings › File Search**):** switch on **Search inside files** so Spotlight (`Super + Space`) finds documents and PDFs by the words written inside them. Switch on **Search by meaning** (a small multilingual model on your computer) so searching for *"apartment contract"* finds a document that only uses the word *"lease"*. Add any private folders under **Never look in** so they are never indexed. Indexing pauses automatically whenever low-power mode is on.
* **Photos content search:** open **Photos** and switch on search by content to find pictures by typing *"birthday cake"*, *"dog in snow"* or *"beach August 2025"* — all matched locally on your computer without sending a single photo online.

## Ask about your screen

Press `Super + Shift + A`, select a part of the screen and type your question. This needs **Settings › AI › Understand pictures and screenshots**, which downloads a small vision add-on alongside your chosen model.

## What the AI remembers

Say *"remember that I write dates as DD/MM/YYYY"* or *"remember my project folder is ~/Work/Atlas"* and the AI keeps that note for future answers. Open **Settings › AI › What the AI remembers** any time to read every note, delete individual items or switch memory off altogether.

## Plain words in the Terminal (`ask`)

Inside the **Terminal** (`Super + T`), type `ask` followed by what you want to do in everyday words:

```sh
ask which files here are the biggest
```

Your local AI explains what the command does in plain English, warns you in red if anything could delete or overwrite files, and places the command ready for you to inspect — **it never runs a command by itself**. (From scripts, `doodlectl command "what you want"` prints the suggested command.)

## Ask from your phone

With [Doodle Phone Connect](devices.md#your-phone-doodle-phone-connect), you can ask your computer's own AI from your iPhone or Android phone, at home and when you're out. Your question goes to your computer end-to-end encrypted, and the AI there answers it.

## AI in other apps

Apps can ask to use the same local AI. DoodleOS asks you the first time, and the app can't see your other conversations or memories. Your answers live in **Settings › Privacy & Security**, and **Settings › AI › Let apps use the AI** switches it off for all of them.

## Turn it off or remove it

* **Off:** **Settings › AI › Built-in AI**. Instant Spotlight search, maths, unit conversions and timers still work.
* **Gone:** delete the model with the trash button to get all its disk space right back.

## Options

| Option | What it does |
|:--|:--|
| Understand pictures and screenshots | Lets the AI look at a picture or screen clipping you give it |
| Free memory when idle after | How soon the model goes to sleep: 1, 2, 5 or 15 minutes |
| Let apps use the AI | Whether apps may ask at all |
| Remember things I tell it | Lets you view, delete or pause notes you asked the AI to remember |
| Let the AI do things on this computer | Allows Spotlight actions (with confirmation cards before changes) |
| Voice control | Offline speech commands on `Super + Shift + Space` |
