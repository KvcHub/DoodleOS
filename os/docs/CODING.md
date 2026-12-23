# Learn to code for DoodleOS

You don't need to know how to code to start here. First you make a real app, a to-do list, in about 15 minutes. After that you
change DoodleOS itself.

* [1. Get ready](#1-get-ready)
* [2. Make your first app](#2-make-your-first-app)
* [3. What the code means](#3-what-the-code-means)
* [4. Change it](#4-change-it)
* [5. Add the AI](#5-add-the-ai)
* [6. Share your app](#6-share-your-app)
* [7. Change DoodleOS itself](#7-change-doodleos-itself)
* [When something doesn't work](#when-something-doesnt-work)

![The finished app: a to-do list with three things in it, one of them done](front/todo.png)

## 1. Get ready

You need two things, and both are free:

1. **A place to write code.** [Visual Studio Code](https://code.visualstudio.com) is a good one. On DoodleOS, **Text Editor** works too.
2. **The DoodleOS SDK**, which runs and packs your app. DoodleOS already has it. On another computer, open a terminal
   (**Terminal** on a Mac or Linux, **PowerShell** on Windows) and paste one line:

   **Mac and Linux:**

   ```sh
   curl -fsSL https://doodleos-dev.kvchub.com/sdk/install.sh | sh
   ```

   **Windows:**

   ```powershell
   irm https://doodleos-dev.kvchub.com/sdk/install.ps1 | iex
   ```

   Then close the terminal and open a new one. Type `doodle-sdk --version` to check that it worked.

## 2. Make your first app

**Make the app.** In the terminal:

```sh
doodle-sdk new todo
doodle-sdk run todo
```

The first line makes a folder named `todo` with a small app in it. The second line opens the app. **Leave it running**: each time
you save a file, the app updates by itself.

**Open the `todo` folder in your editor.** You'll change three files. In each one, delete everything that's there, paste this
and save.

**`index.html`** is what's on the page:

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

**`style.css`** is how it looks:

```css
main { max-width: 520px; margin: 0 auto; padding: 32px 24px; }
form { display: flex; gap: 8px; margin: 20px 0; }
#text { flex: 1; }
.done { text-decoration: line-through; opacity: 0.5; }
#list { margin-top: 20px; }
#list input { accent-color: gold; }
```

**`app.js`** is what it does:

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

**Look at the app.** Type something and press **Add**. Tick it off. Close the app and open it again: your list is still there.
You made an app! 🎉

## 3. What the code means

An app is a folder of text files:

| File | What it is | Think of it as |
|:--|:--|:--|
| `doodle.json` | The app's name, version and what it may use | Its ID card |
| `index.html` | The things on the page: titles, boxes, buttons | The bones |
| `style.css` | Sizes, spacing and colors | The clothes |
| `app.js` | What happens when someone does something | The brain |
| `icon.svg` | The picture people see in Launchpad | Its face |

Five ideas are enough to read `app.js`:

* **`const text = …`** gives something a name, so you can use it later.
* **`todos`** is a **list**. Each thing in it has a `text`, and a `done` that's `true` or `false`.
* **`function save() { … }`** is a set of steps with a name. Writing `save()` does the steps.
* **`$('#list')`** finds the thing on the page with `id="list"`.
* **`doodle`** is everything DoodleOS can do for your app. `doodle.storage.set` saves, and `doodle.storage.get` reads it back.
  `await` means "wait until that's done".

## 4. Change it

This is how everybody learns: change one small thing, save, and look. Try these in order.

1. **Another title.** In `index.html`, change `<h1>My To-Do</h1>` to anything you like.
2. **A color.** At the end of `style.css`, add:

   ```css
   h1 { color: tomato; }
   ```

3. **Newest first.** In `app.js`, change `todos.push(` to `todos.unshift(`. New things now go to the top.
4. **How many are left.** In `app.js`, add this as the last line inside `function draw() { … }`, just before its final `}`:

   ```js
   doodle.window.setTitle(`${todos.filter(todo => !todo.done).length} left to do`);
   ```

5. **Your name.** In `doodle.json`, change `"name"` and `"developer"`.

Broke it? Press <kbd>Ctrl</kbd> + <kbd>Z</kbd> (<kbd>⌘</kbd> + <kbd>Z</kbd> on a Mac) in your editor until it works again. You can't damage your computer:
the app runs walled off from everything else.

## 5. Add the AI

DoodleOS has an AI that runs on the computer itself. Let it break a big job into small steps.

1. In `doodle.json`, change `"permissions": {},` to this. People see your sentence when the app asks:

   ```json
   "permissions": { "ai": "Turn a big job into small steps" },
   ```

2. In `index.html`, add a button under the `<form>…</form>`:

   ```html
   <button class="btn" id="steps">✨ Break it into steps</button>
   ```

3. In `app.js`, add this at the very end:

   ```js
   $('#steps').onclick = async () => {
     const job = $('#text').value.trim();
     if (!job) return;
     const answer = await doodle.ai.ask(`Break this into 3 short steps, one on each line, and nothing else: ${job}`);
     for (const line of answer.split('\n')) {
       if (line.trim()) todos.push({ text: line.trim(), done: false });
     }
     save();
   };
   ```

Type a job, such as `Clean my room`, and press the new button. On DoodleOS the real AI answers, once a model is installed in **Settings › AI**.
On other computers the preview gives a sample answer, so you can still see that it works.

**What else can an app do?** Open and save files, print, send notifications, use the clipboard and have its own keyboard shortcuts.
Each one is a line or two in the [SDK guide](SDK.md#the-api-windowdoodle).

## 6. Share your app

```sh
doodle-sdk check todo
doodle-sdk keygen
doodle-sdk pack todo
```

* **`check`** looks for mistakes.
* **`keygen`** makes your own key, which proves the app is yours. You do this once.
* **`pack`** makes one file that people can open.

Before you share it, give the app an `"id"` of its own in `doodle.json`, such as `"com.yourname.Todo"`. It can't change later.
You get a file that ends in `.doodle`. Send it to anybody with DoodleOS: they open it and choose to install it.

Copy the folder `~/.config/doodle/developer` to a USB stick. It's your key, and without it you can't update your app.
Your apps are yours, and you may sell them.

## 7. Change DoodleOS itself

DoodleOS's desktop is made the same way: HTML, CSS and JavaScript, with Python behind it. You can try it in a browser on a Mac
or Linux computer, without installing DoodleOS.

**Get the code and start it.** You need [Git](https://git-scm.com) and [Python](https://www.python.org/downloads/) 3.11 or newer:

```sh
git clone https://github.com/KvcHub/DoodleOS.git
cd DoodleOS
DOODLE_DEV=1 DOODLE_HOME="$PWD/try" DOODLE_PORT=8642 python3 os/services/doodled/doodled.py
```

Now open <http://127.0.0.1:8642/dev.html> in your browser. That's the desktop, with a pretend computer behind it: the Wi-Fi
networks and the apps aren't real, so you can press everything. To stop it, press <kbd>Ctrl</kbd> + <kbd>C</kbd> in the terminal.

**Change something.** Open `os/shell/surfaces/background.html`, `bar.js` or another file from this table, change it, save and
reload the browser:

| To change | Open | Language |
|:--|:--|:--|
| The top bar | `os/shell/surfaces/bar.html` and `bar.js` | HTML, JavaScript |
| The Dock | `os/shell/surfaces/dock.html` and `dock.js` | HTML, JavaScript |
| Spotlight, Launchpad, Control Center | `os/shell/surfaces/overlay.html` and `overlay.js` | HTML, JavaScript |
| Colors, buttons and text everywhere | `os/shell/ui/kit.css` | CSS |
| Settings, App Store, Setup, Installer | `os/shell/apps/` | HTML, JavaScript |
| What Spotlight answers by itself | `os/services/doodled/router.py` | Python |
| Keyboard shortcuts | `os/services/doodled/session.py` | Python |
| The sandbox and the antivirus | `os/rust/` and `os/antivirus/` | Rust, C, C++ |

If you change a Python file, stop the program and start it again.

**Check that nothing broke:**

```sh
python3 -m unittest discover -s os/tests
```

Some tests need tools that only DoodleOS or Debian has. They're skipped, or fail, on other systems.

**Make your own DoodleOS.** [Building](../README.md#building) says how to turn the code into an ISO that you can install, on
Debian 13. The [license](../LICENSE) lets you change it and share it for free. Give your version a name and look of its own.

**Where to go next:** [how DoodleOS fits together](../README.md#how-it-fits-together).

## When something doesn't work

| What you see | What to do |
|:--|:--|
| `doodle-sdk: command not found` | Close the terminal, open a new one and try again. Still not there? Run the install line from step 1 again |
| The app is empty or doesn't react | Run `doodle-sdk check todo`. It names the file and what's wrong. Often a `}`, `)` or quote mark is missing |
| `hasn't asked for "ai"` | Add the permission to `doodle.json` (step 5) |
| My `onclick="…"` in the HTML does nothing | DoodleOS blocks code inside HTML, for safety. Put it in `app.js`, like the buttons above |
| `doodle.json` stops working | Every line except the last one in a `{ … }` needs a comma at the end |

Still stuck? [Open an issue](https://github.com/KvcHub/DoodleOS/issues), paste your code and say what you expected. No question is too simple.

**To learn more:** MDN's free lessons for [HTML](https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Structuring_content),
[CSS](https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Styling_basics) and
[JavaScript](https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Scripting). Everything in them works in DoodleOS apps.
