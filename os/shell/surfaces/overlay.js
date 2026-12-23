import { $, $$, api, on, host, ic, esc, appIcon, followLook } from '../ui/kit.js';
import { install as installTools } from './tools.js';
import { install as installTour } from './tour.js';
import { install as installExtras } from './extras.js';
import { install as installTalk, confirmCard, stepLine, refuseAll } from './talk.js';
followLook();

let mode = null;
const DIM = { spot: 'dim', clip: 'dim', dlg: 'dim', layouts: 'dim', spaces: 'dim', talk: 'dim', writer: 'dim', pal: 'dim', trans: 'dim', got: 'dim' };
const onClose = {};                      // panel id → what to do when it closes, however it closes
function open(id) {
  if (mode && mode !== id) { $('#' + mode).classList.remove('on'); onClose[mode]?.(); }
  else if (id === 'dlg' && mode === 'dlg') onClose.dlg?.();          // a new question over an old one: the old one wasn't answered
  $('#dockmenu').classList.remove('on');
  mode = id;
  $('#scrim').style.display = 'block';
  $('#scrim').className = DIM[id] || '';
  $('#' + id).classList.add('on');
  host({ type: 'overlay', show: true });
}
function close() {
  if (!mode) return;
  $('#' + mode).classList.remove('on');
  $('#dockmenu').classList.remove('on');
  onClose[mode]?.();
  mode = null;
  $('#scrim').style.display = 'none';
  host({ type: 'overlay', show: false });
}
const toggle = (id, fn) => a => (mode === id ? close() : fn(a));
$('#scrim').addEventListener('mousedown', close);
document.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); close(); } });
const toast = t => { const el = $('#toast'); el.textContent = t; el.style.display = 'block'; clearTimeout(toast.h); toast.h = setTimeout(() => el.style.display = 'none', 2600); };
on('toast', d => toast(d.text));

// Streams an AI answer (Server-Sent Events from doodled) into an element.
async function stream(body, el, done, opt = {}) {
  el.textContent = '';
  const extra = document.createElement('div'), out = document.createElement('span'), wait = document.createElement('span');
  wait.className = 'muted'; wait.textContent = 'Thinking…'; el.append(extra, out, wait);
  let text = '';
  try {
    const r = await fetch('/api/ai', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      wait.remove();
      if (j.error === 'no_model') {
        el.innerHTML = 'No AI model is installed yet. <button class="btn primary" data-getmodel style="margin-left:6px">Choose a model</button>';
        el.querySelector('[data-getmodel]').onclick = () => { api('act', { act: { type: 'settings', pane: 'ai' } }); close(); };
      } else el.textContent = j.error === 'ai_off' ? 'AI is turned off. You can turn it on in Settings › AI.' : (j.error || 'Something went wrong.');
      return done && done('');
    }
    const rd = r.body.getReader(), dec = new TextDecoder(); let buf = '';
    for (;;) {
      const { value, done: end } = await rd.read(); if (end) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n\n')) >= 0) {
        const line = buf.slice(0, i).replace(/^data: /, ''); buf = buf.slice(i + 2);
        let d; try { d = JSON.parse(line); } catch { continue; }
        if (d.t) { wait.remove(); text += d.t; out.textContent = text; el.scrollTop = el.scrollHeight; }
        if (d.state) wait.textContent = d.state === 'loading' ? 'Thinking…' : d.state;
        if (d.confirm) { wait.remove(); const c = confirmCard(d.confirm, extra); opt.onCard?.(c); }
        if (d.step) { stepLine(d.step, extra); if (!text) { wait.textContent = ''; el.append(wait); } }
        if (d.error) { wait.remove(); out.textContent = d.error; }
      }
    }
  } catch { wait.textContent = 'The AI service is not running.'; }
  wait.remove();
  done && done(text);
}

// ---------------------------------------------------------------- Spotlight
let RES = [], SEL = 0, history = [], image = null, seq = 0;
$('#qicon').innerHTML = ic('search');
$('#attx').innerHTML = ic('x');
$('#attx').onclick = () => { image = null; $('#att').style.display = 'none'; };
const aiOn = () => ST.ai?.enabled !== false;   // unknown counts as on; the server still refuses if it's off
function spotlight(arg) {
  open('spot'); history = []; RES = [];
  const aiHints = () => { $('#tabai').style.display = aiOn() || image ? '' : 'none'; if (!image) $('#q').placeholder = aiOn() ? 'Search apps, files and settings, or ask anything' : 'Search apps, files and settings'; };
  api('status').then(d => { ST = d; aiHints(); }).catch(() => {});
  $('#ans').style.display = 'none'; $('#res').innerHTML = '';
  image = (arg && arg.image) || null;
  $('#att').style.display = image ? 'flex' : 'none';
  const q = $('#q');
  q.value = (arg && arg.q) || '';
  q.placeholder = 'Ask about this screenshot…'; aiHints();
  setTimeout(() => q.focus(), 10);
  if (q.value) search();
}
async function search() {
  const q = $('#q').value, my = ++seq;
  if (history.length) return;                 // in a conversation, typing is a follow-up question
  $('#ans').style.display = 'none';
  if (!q.trim()) { RES = []; $('#res').innerHTML = ''; return; }
  if (image) { RES = [{ group: 'Ask AI', title: `Ask about the screenshot: “${q}”`, glyph: 'ai', act: { type: 'ai', q } }]; SEL = 0; return render(); }
  const r = await api('search?q=' + encodeURIComponent(q)).catch(() => []);
  if (my !== seq) return;
  RES = r; SEL = 0; render();
  clearTimeout(inside.h); if (q.trim().length > 2) inside.h = setTimeout(() => inside(q, my), 320);
  if (!RES.length && !aiOn()) $('#res').innerHTML = `<div class="grp">No matches</div>`;
}
// A moment later: files that have it inside, or are about it. They go above "Ask AI", without moving what's selected.
async function inside(q, my) {
  const hits = await api('search/inside?q=' + encodeURIComponent(q)).catch(() => []);
  if (my !== seq || history.length || !hits.length) return;
  const have = new Set(RES.map(r => r.act.path).filter(Boolean)), cur = RES[SEL];
  const add = hits.filter(h => !have.has(h.path)).slice(0, 4).map(h => ({ group: 'Inside your files', title: h.path.split('/').pop(), sub: h.text, glyph: 'file', act: { type: 'open', path: h.path } }));
  if (!add.length) return;
  let i = RES.findIndex(r => r.group === 'Ask AI' || r.group === 'Web'); if (i < 0) i = RES.length;
  RES.splice(i, 0, ...add); SEL = Math.max(0, RES.indexOf(cur)); render();
}
function render() {
  let g = '';
  $('#res').innerHTML = RES.map((r, i) => (r.group !== g ? `<div class="grp">${esc(g = r.group)}</div>` : '') +
    `<button class="it${i === SEL ? ' sel' : ''}" data-i="${i}" role="option">${r.app ? appIcon(r.app, 32) : `<span class="gl">${ic(r.glyph)}</span>`}` +
    `<span class="t"><b>${esc(r.title)}</b><small>${esc(r.sub || '')}</small></span><kbd>Enter</kbd></button>`).join('');
}
function pick(i) {
  if (!RES.length) return;
  SEL = (i + RES.length) % RES.length;
  $$('#res .it').forEach((b, j) => b.classList.toggle('sel', j === SEL));
  $('#res .it.sel')?.scrollIntoView({ block: 'nearest' });
}
let tmr;
$('#q').addEventListener('input', () => { clearTimeout(tmr); tmr = setTimeout(search, 70); });
$('#q').addEventListener('keydown', e => {
  const q = $('#q').value.trim();
  if (e.key === 'ArrowDown') { e.preventDefault(); pick(SEL + 1); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); pick(SEL - 1); }
  else if (e.key === 'Enter') { e.preventDefault(); if (history.length || !RES.length) { if (q && (aiOn() || image)) ask(q); } else run(RES[SEL]); }
  else if (e.key === 'Tab') { e.preventDefault(); if (q && (aiOn() || image)) ask(q); }
});
$('#res').addEventListener('click', e => { const b = e.target.closest('.it'); if (b) run(RES[+b.dataset.i]); });
async function run(r) {
  const t = r.act.type;
  if (t === 'ai') return ask(r.act.q);
  if (t === 'command') return api('palette/one?id=' + encodeURIComponent(r.act.id)).then(tools.command).catch(e => toast(e.message));
  try {
    const res = await api('act', { act: r.act });
    if (t === 'instant') {
      $('#res').innerHTML = ''; RES = [];
      const a = $('#ans'); a.style.display = 'block';
      a.innerHTML = `<div class="hd"><span class="badge">${ic('bolt')} Instant · no AI</span></div>`;
      a.append(res.text || 'Done.');
      return;
    }
    if (res.needs_permission) return permission(res);
    if (res.blocked) return appBlocked(res);
    close();
  } catch (e) { toast(e.message); }
}
function ask(q) {
  $('#res').innerHTML = ''; RES = [];
  const a = $('#ans'); a.style.display = 'block';
  a.innerHTML = `<div class="hd"><span class="badge y">${ic('ai')} AI · on this computer</span></div>`;
  for (let i = 0; i < history.length; i += 2) {        // earlier turns of this conversation
    const p = document.createElement('p'); p.className = 'muted'; p.style.margin = '0 0 4px'; p.textContent = '› ' + history[i].content;
    const r = document.createElement('p'); r.style.margin = '0 0 12px'; r.textContent = history[i + 1]?.content || '';
    a.append(p, r);
  }
  const qp = document.createElement('p'); qp.className = 'muted'; qp.style.margin = '0 0 4px'; qp.textContent = '› ' + q;
  const body = document.createElement('div'); a.append(qp, body);
  const prior = history.slice();
  history.push({ role: 'user', content: q });
  $('#q').value = ''; $('#q').placeholder = 'Ask a follow-up…';
  stream({ prompt: q, image, history: prior }, body, text => {
    history.push({ role: 'assistant', content: text });
    if (!text) return;
    const bar = document.createElement('div'); bar.className = 'row'; bar.style.marginTop = '10px';
    const cp = document.createElement('button'); cp.className = 'btn'; cp.innerHTML = `${ic('clip')} Copy`;
    cp.onclick = () => navigator.clipboard.writeText(text).then(() => toast('Copied'), () => toast('Couldn’t copy'));
    const hint = document.createElement('span'); hint.className = 'muted small'; hint.textContent = 'Type to ask a follow-up';
    bar.append(cp, hint); a.append(bar); a.scrollTop = a.scrollHeight;
    $('#q').focus();
  });
}

// ---------------------------------------------------------------- before something opens that can't be boxed in (Mac apps), or gets installed
function permission(p) {
  const mac = p.kind === 'mac', pack = p.kind === 'deb' || p.kind === 'flatpak';
  $('#dlg').innerHTML = `<span style="width:48px;height:48px;border-radius:14px;background:var(--cream);display:grid;place-items:center;color:#403A1B">${ic('window')}</span>
    <h2>${pack ? 'Install' : 'Open'} “${esc(p.name)}”?</h2>
    ${mac ? `<p>Mac apps can reach all your files and the internet. Open it only if you trust it.</p><p class="muted small" style="margin-top:6px">Most Mac apps with windows don’t work yet.</p>`
      : pack ? '<p class="muted">It’s an app package. It will be installed on this computer.</p>' : ''}
    <div class="acts2"><button class="btn" data-x="no">${pack ? 'Don’t install' : 'Don’t open'}</button><button class="btn primary" data-x="yes">${pack ? 'Install' : 'Open'}</button></div>`;
  open('dlg');
  $('#dlg [data-x=no]').focus();
  $('#dlg').onclick = async e => {
    const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return;
    close();
    if (x === 'yes') {
      const r = await api('open', { path: p.path, allow: [] }).catch(er => (toast(er.message), {}));
      if (r.blocked) appBlocked(r);
    }
  };
}

// ---------------------------------------------------------------- a program needs something right now (rust/open/src/guard.rs): one question, one thing
const APP_ASK = {
  net: ['globe', 'use the internet', ''],
  docs: ['folder', 'open your Documents folder', 'It could see and change everything in there.'],
  devices: ['camera', 'use the camera', ''],
  mic: ['mic', 'use the microphone', ''],
  x11: ['window', 'use older windows', 'Apps with older windows can see each other’s windows.'],
};
let asking = null;                                       // the question on the screen; closing it any other way means "not now"
function appPermission(p) {
  const [icon, what, note] = APP_ASK[p.perm] || ['shield', 'use ' + p.perm, ''];
  $('#dlg').innerHTML = `<span style="width:48px;height:48px;border-radius:14px;background:var(--cream);display:grid;place-items:center;color:#403A1B">${ic(icon)}</span>
    <h2>Let “${esc(p.name)}” ${esc(what)}?</h2>
    ${note ? `<p class="muted">${esc(note)}</p>` : ''}
    <div class="acts2"><button class="btn" data-x="no">Don’t allow</button><button class="btn primary" data-x="yes">Allow</button></div>`;
  open('dlg');
  const me = asking = { p, at: Date.now() };
  onClose.dlg = () => { onClose.dlg = null; notNow(); };
  $('#dlg [data-x=no]').focus();
  $('#dlg').onclick = e => {
    const x = e.target.closest('[data-x]')?.dataset.x;
    if (!x || asking !== me || Date.now() - me.at < 400) return;      // it came up under a click or a key meant for something else
    asking = null;
    close();
    api('open/app-answer', { key: p.key, perm: p.perm, allow: x === 'yes' }).catch(er => toast(er.message));
  };
}
function askGone(p) {                                    // the program was closed: so is its question
  if (asking && asking.p.key === p.key && asking.p.perm === p.perm) { asking = null; close(); }
}
function notNow() {
  if (!asking) return;
  const { p } = asking; asking = null;
  api('open/app-answer', { key: p.key, perm: p.perm, allow: null }).catch(() => {});
}

// ---------------------------------------------------------------- App Check and Doodle Antivirus stopped something
function appBlocked(p) {
  const threat = p.blocked === 'threat';
  if (p.blocked === 'missing') return toast(`“${p.name}” isn’t there any more`);
  $('#dlg').innerHTML = `<span style="width:48px;height:48px;border-radius:14px;background:${threat ? '#F3C9C2' : 'var(--cream)'};display:grid;place-items:center;color:#403A1B">${ic('shield')}</span>
    <h2>${threat ? `“${esc(p.name)}” wasn’t opened` : `“${esc(p.name)}” can’t be opened yet`}</h2>
    ${threat
      ? `<p>Doodle Antivirus found <b>${esc(p.threat || 'a threat')}</b> in it and moved it to quarantine, where it can’t do anything.</p>
         <p class="muted small">If you’re sure it’s safe, you can open it anyway from Settings › Virus Protection. Or erase it for good there.</p>`
      : `<p>DoodleOS can’t check who made this ${esc({ windows: 'Windows app', mac: 'Mac app', linux: 'program', appimage: 'AppImage' }[p.kind] || 'program')}. It was scanned and no malware was found.</p>
         ${p.suspicious ? `<p class="small"><b>Be careful:</b> ${esc(p.suspicious[0])}.</p>` : ''}
         <p class="muted small">If you trust where it came from, choose <b>Open Anyway</b> in Settings › Privacy &amp; Security.</p>`}
    <div class="acts2"><button class="btn" data-x="ok">OK</button><button class="btn primary" data-x="settings">Open Settings</button></div>`;
  open('dlg');
  $('#dlg [data-x=ok]').focus();
  $('#dlg').onclick = e => {
    const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return;
    close();
    if (x === 'settings') api('act', { act: { type: 'settings', pane: threat ? 'antivirus' : 'privacy' } }).catch(er => toast(er.message));
  };
}

// ---------------------------------------------------------------- an app asks to use the AI (first time only)
function aiPermission(p) {
  $('#dlg').innerHTML = `<span style="width:48px;height:48px;border-radius:14px;background:var(--y);display:grid;place-items:center;color:#403A1B">${ic('sparkle')}</span>
    <h2>Let “${esc(p.name)}” use the AI?</h2>
    ${p.purpose ? `<p>“${esc(p.purpose)}”</p>` : ''}
    <p class="muted">It can send text and pictures to the AI model on this computer and get answers back. Nothing leaves this computer, and it can’t see your other conversations.</p>
    <p class="muted small" style="margin-top:6px">Change this any time in Settings › Privacy.</p>
    <div class="acts2"><button class="btn" data-x="no">Don’t allow</button><button class="btn primary" data-x="yes">Allow</button></div>`;
  open('dlg');
  $('#dlg [data-x=yes]').focus();
  $('#dlg').onclick = e => {
    const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return;
    close();
    api('ai/app-answer', { app: p.app, name: p.name, allow: x === 'yes' }).catch(er => toast(er.message));
  };
}

// ---------------------------------------------------------------- an app made for DoodleOS asks for something (first time only)
const SDK_ASK = {
  camera: ['camera', 'use the camera', 'It sees what your camera sees while it’s open. The camera light shows when it’s on.'],
  microphone: ['mic', 'use the microphone', 'It hears what your microphone picks up while it’s open.'],
  notifications: ['bell', 'send you notifications', 'They appear in the corner and in the notification list. Do Not Disturb still silences them.'],
  clipboard: ['clip', 'see what you copy', 'It can read what you copied when it asks. DoodleOS shows a note each time it does.'],
};
function sdkPermission(p) {
  const [icon, what, note] = SDK_ASK[p.perm] || ['shield', 'use ' + p.perm, ''];
  $('#dlg').innerHTML = `<span style="width:48px;height:48px;border-radius:14px;background:var(--cream);display:grid;place-items:center;color:#403A1B">${ic(icon)}</span>
    <h2>Let “${esc(p.name)}” ${esc(what)}?</h2>
    ${p.purpose ? `<p>“${esc(p.purpose)}”</p>` : ''}
    <p class="muted">${esc(note)}</p>
    <p class="muted small" style="margin-top:6px">Change this any time in Settings › Privacy.</p>
    <div class="acts2"><button class="btn" data-x="no">Don’t allow</button><button class="btn primary" data-x="yes">Allow</button></div>`;
  open('dlg');
  $('#dlg [data-x=no]').focus();                         // the safe answer is the default
  $('#dlg').onclick = e => {
    const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return;
    close();
    api('sdk/answer', { app: p.app, perm: p.perm, allow: x === 'yes' }).catch(er => toast(er.message));
  };
}

// Two apps want the same keyboard shortcut: the person decides (services/doodled/shortcuts.py).
function appShortcut(p) {
  $('#dlg').innerHTML = `<span style="width:48px;height:48px;border-radius:14px;background:var(--cream);display:grid;place-items:center;color:#403A1B">${ic('keyboard')}</span>
    <h2>Let “${esc(p.name)}” use ${esc(p.keys)}?</h2>
    <p>It wants it for “${esc(p.title)}”. “${esc(p.has)}” uses it now, and would lose it.</p>
    <p class="muted small" style="margin-top:6px">Change this any time in Settings › Keyboard.</p>
    <div class="acts2"><button class="btn" data-x="no">Keep it for ${esc(p.has)}</button><button class="btn primary" data-x="yes">Give it to ${esc(p.name)}</button></div>`;
  open('dlg');
  $('#dlg [data-x=no]').focus();
  $('#dlg').onclick = e => {
    const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return;
    close();
    api('app-shortcut/answer', { app: p.app, id: p.id, allow: x === 'yes' }).catch(er => toast(er.message));
  };
}

// ---------------------------------------------------------------- Launchpad
let APPS = [], pinned = [];
async function loadApps() {
  APPS = await api('apps').catch(() => APPS);
  pinned = (await api('dock').catch(() => ({}))).pinned || pinned;
  if (mode === 'pad') drawPad();
}
on('apps', loadApps); on('dock', loadApps);
async function launchpad() {
  if (!APPS.length) await loadApps();
  open('pad'); $('#padq').value = ''; drawPad();
  setTimeout(() => $('#padq').focus(), 10);
}
function drawPad() {
  const f = $('#padq').value.trim().toLowerCase();
  const list = APPS.filter(a => !f || [a.name, a.keywords, a.generic].join(' ').toLowerCase().includes(f));
  $('#grid').innerHTML = list.map((a, i) => `<button class="app${f && !i ? ' sel' : ''}" data-id="${esc(a.id)}" role="listitem" title="${esc(a.comment || a.name)}">${appIcon(a, 72)}<span>${esc(a.name)}</span></button>`).join('')
    || '<p class="muted">No apps match.</p>';
}
$('#padq').addEventListener('input', drawPad);
$('#padq').addEventListener('keydown', e => { if (e.key === 'Enter') { const b = $('#grid .app'); if (b) { api('launch', { id: b.dataset.id }); close(); } } });
$('#grid').addEventListener('click', e => { const b = e.target.closest('.app'); if (b) { api('launch', { id: b.dataset.id }).catch(er => toast(er.message)); close(); } });
$('#pad').addEventListener('mousedown', e => { if (e.target === $('#pad') || e.target === $('#grid')) close(); });
$('#grid').addEventListener('contextmenu', e => {
  const b = e.target.closest('.app'); if (!b) return;
  e.preventDefault();
  const id = b.dataset.id, isPinned = pinned.includes(id), m = $('#dockmenu');
  m.innerHTML = `<button data-a="open">${ic('window')} Open</button><button data-a="pin">${ic('pin')} ${isPinned ? 'Remove from Dock' : 'Add to Dock'}</button>`;
  Object.assign(m.style, { left: e.clientX + 'px', top: e.clientY + 'px', bottom: 'auto' });
  m.classList.add('on');
  m.onclick = async ev => {
    const a = ev.target.closest('[data-a]')?.dataset.a; m.classList.remove('on');
    if (a === 'open') { api('launch', { id }); close(); }
    if (a === 'pin') { await api('dock', { id, pin: !isPinned }); loadApps(); }
  };
});

// ---------------------------------------------------------------- Clipboard history
let CLIP = [], CSEL = 0;
const ago = t => { const s = Date.now() / 1000 - t; return s < 60 ? 'just now' : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago` : `${Math.floor(s / 86400)} d ago`; };
async function clipboard() {
  [CLIP, ST] = await Promise.all([api('clipboard').catch(() => []), api('status').catch(() => ST)]); CSEL = 0;
  open('clip'); $('#clipq').value = ''; $('#clipai').style.display = 'none'; drawClip();
  setTimeout(() => $('#clipq').focus(), 10);
}
const clipView = () => { const f = $('#clipq').value.toLowerCase(); return CLIP.filter(c => !f || (c.text || '').toLowerCase().includes(f)); };
function drawClip() {
  const list = clipView();
  $('#cliplist').innerHTML = list.map((c, i) => `<div class="ce${i === CSEL ? ' sel' : ''}" data-id="${esc(c.id)}" role="option">
    <div class="tx">${c.kind === 'image' ? `<img src="/api/clipboard/image?id=${encodeURIComponent(c.id)}" alt="Copied image">` : esc(c.text.slice(0, 400))}<small>${c.pinned ? 'Pinned · ' : ''}${ago(c.at)}</small></div>
    <div class="acts">${c.kind === 'text' && aiOn() ? `<button class="mini" data-a="summarize" title="Summarize with AI">${ic('sparkle')}</button><button class="mini" data-a="fix" title="Fix spelling and grammar">${ic('check')}</button><button class="mini" data-a="translate" title="Translate to English">${ic('translate')}</button>` : ''}
    <button class="mini" data-a="pin" title="${c.pinned ? 'Unpin' : 'Pin'}">${ic('pin')}</button><button class="mini" data-a="del" title="Remove">${ic('trash')}</button></div></div>`).join('')
    || '<p class="muted" style="padding:20px;text-align:center">Things you copy will show up here.</p>';
}
async function useClip(c) { if (!c) return; close(); await api('clipboard/use', { id: c.id, paste: true }).catch(e => toast(e.message)); }
async function reloadClip() { CLIP = await api('clipboard').catch(() => CLIP); drawClip(); }
$('#clipq').addEventListener('input', () => { CSEL = 0; drawClip(); });
$('#clipq').addEventListener('keydown', async e => {
  const list = clipView(), cur = list[CSEL];
  if (e.key === 'ArrowDown') { e.preventDefault(); CSEL = Math.min(CSEL + 1, list.length - 1); drawClip(); $('#cliplist .ce.sel')?.scrollIntoView({ block: 'nearest' }); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); CSEL = Math.max(CSEL - 1, 0); drawClip(); $('#cliplist .ce.sel')?.scrollIntoView({ block: 'nearest' }); }
  else if (e.key === 'Enter') { e.preventDefault(); useClip(cur); }
  else if (e.key === 'Delete' && cur) { await api('clipboard/delete', { id: cur.id }); reloadClip(); }
  else if (e.key.toLowerCase() === 'p' && e.ctrlKey && cur) { e.preventDefault(); await api('clipboard/pin', { id: cur.id, on: !cur.pinned }); reloadClip(); }
});
$('#cliplist').addEventListener('click', async e => {
  const row = e.target.closest('.ce'); if (!row) return;
  const c = CLIP.find(x => x.id === row.dataset.id), a = e.target.closest('[data-a]')?.dataset.a;
  if (!a) return useClip(c);
  if (a === 'pin') await api('clipboard/pin', { id: c.id, on: !c.pinned });
  else if (a === 'del') await api('clipboard/delete', { id: c.id });
  else { const box = $('#clipai'); box.style.display = 'block'; return stream({ task: a, prompt: c.text, lang: 'English' }, box); }
  reloadClip();
});
$('#clipclear').onclick = async () => { await api('clipboard/delete', { all: true }); reloadClip(); };
on('clipboard', () => { if (mode === 'clip') reloadClip(); });

// ---------------------------------------------------------------- Control Center
let ST = {};
on('status', d => { if (d.status) ST = d.status; if (mode === 'cc') drawCC(); });
async function controlCenter() { ST = await api('status').catch(() => ST); open('cc'); drawCC(); }
const nightText = n => !n?.night_light ? 'Off' : n.night_when === 'always' ? 'All day' : n.night_when === 'sunset' ? 'Sunset to sunrise' : `${n.night_from} – ${n.night_to}`;
const isDark = () => { const t = document.documentElement.dataset.theme; return t === 'dark' || (!t && matchMedia('(prefers-color-scheme: dark)').matches); };
function drawCC() {
  const n = ST.net || {}, b = ST.battery, vol = Math.round((ST.volume || 0) * 100), br = ST.brightness, dark = isDark();
  const tile = (t, on, icon, title, sub) => `<button class="tl${on ? ' on' : ''}" data-t="${t}"><span class="ico">${ic(icon)}</span><span><b>${title}</b><small>${esc(sub)}</small></span></button>`;
  $('#cc').innerHTML = `<div class="tiles">
    ${tile('wifi', n.wifi_on, n.wifi_on ? 'wifi' : 'wifioff', 'Wi-Fi', n.name || (n.wifi_on ? 'Not connected' : 'Off'))}
    ${tile('bt', ST.bt, 'bt', 'Bluetooth', ST.bt ? 'On' : 'Off')}
    ${tile('dnd', ST.dnd, ST.dnd ? 'belloff' : 'bell', 'Do Not Disturb', ST.dnd ? 'On' : 'Off')}
    ${tile('focus', !!ST.focus, ST.focus ? ST.focus.icon : 'moon', 'Focus', ST.focus ? ST.focus.name : 'Off')}
    ${tile('dark', dark, 'moon', 'Dark mode', dark ? 'On' : 'Off')}
    ${tile('night', !!ST.night?.night_light, 'sun', 'Night Light', nightText(ST.night))}
    ${tile('ai', ST.ai?.enabled, 'ai', 'AI', ST.ai?.enabled ? (ST.ai.model || 'No model yet') : 'Off')}
    ${tile('shot', false, 'screenshot', 'Screenshot', 'Or record')}
    ${b ? tile('saver', ST.low_power, 'leaf', 'Low power', ST.low_power ? 'On' : 'Off') : ''}
    ${tile('near', false, 'wifi', 'Nearby Share', 'Send or get files')}
    ${tile('caps', false, 'file', 'Captions', 'For any sound')}
    ${tile('phone', !!ST.phone, 'phone', 'Phone', ST.phone ? ST.phone.name || 'Connected' : 'Not connected')}
    ${tile('help', !!ST.helping, 'help', 'Remote help', ST.helping ? 'On' : 'Get or give')}
  </div>
  <div id="ccfocus" class="sl hidden"></div>
  ${br != null ? `<div class="sl"><label>${ic('sun')} Display</label><input type="range" min="1" max="100" value="${br}" data-s="bright" style="--p:${br}%" aria-label="Brightness"></div>` : ''}
  <div class="sl"><label>${ic(ST.muted ? 'mute' : 'vol')} Sound</label><input type="range" min="0" max="100" value="${vol}" data-s="vol" style="--p:${vol}%" aria-label="Volume"></div>
  ${b ? `<p class="muted small row" style="margin:10px 4px 0;gap:6px">${ic(b.status === 'Charging' ? 'plug' : 'battery')} Battery ${b.pct}%${b.status === 'Charging' ? ', charging' : ''}</p>` : ''}
  <div class="ccfoot"><button class="btn" data-f="settings">${ic('gear')} Settings</button><button class="btn" data-f="lock" title="Lock" aria-label="Lock">${ic('lock')}</button><button class="btn" data-f="power" title="Power" aria-label="Power">${ic('power')}</button></div>`;
}
$('#cc').addEventListener('click', async e => {
  const t = e.target.closest('[data-t]')?.dataset.t, f = e.target.closest('[data-f]')?.dataset.f, n = ST.net || {};
  try {
    if (t === 'wifi') await api('sys/wifi', { action: 'toggle', on: !n.wifi_on });
    if (t === 'bt') await api('sys/bluetooth', { action: 'toggle', on: !ST.bt });
    if (t === 'dnd') await api('sys/notifications', { on: !ST.dnd });
    if (t === 'dark') await api('settings/look', { theme: isDark() ? 'light' : 'dark' });
    if (t === 'ai') await api('settings/ai', { enabled: !ST.ai?.enabled });
    if (t === 'saver') await api('sys/power', { action: 'low_power', on: !ST.low_power });
    if (t === 'focus') { if (ST.focus) await api('sys/focus', { action: 'off' }); else return CMDS['cc-focus'](); }
    if (t === 'night') return CMDS['cc-night'](ST.night || {});
    if (t === 'near') return CMDS.nearby();
    if (t === 'caps') { close(); return await api('captions/toggle', {}); }
    if (t === 'phone') { api('act', { act: ST.phone ? { type: 'app', name: 'phone' } : { type: 'settings', pane: 'phone' } }); return close(); }
    if (t === 'help') { api('act', { act: { type: 'settings', pane: 'help' } }); return close(); }
  } catch (er) { toast(er.message); }
  if (t === 'shot') return CMDS.capture();
  if (f === 'settings') { api('act', { act: { type: 'settings', pane: '' } }); return close(); }
  if (f === 'lock') { close(); return api('power', { action: 'lock' }); }
  if (f === 'power') return powerMenu();
  if (t) { ST = await api('status').catch(() => ST); drawCC(); }
});
$('#cc').addEventListener('input', e => {
  const s = e.target.dataset.s; if (!s) return;
  e.target.style.setProperty('--p', e.target.value + '%');
  clearTimeout(drawCC.t);
  drawCC.t = setTimeout(() => {
    if (s === 'vol') api('sys/sound', { action: 'volume', value: e.target.value / 100 });
    if (s === 'bright') api('sys/display', { action: 'brightness', value: +e.target.value });
  }, 40);
});

// ---------------------------------------------------------------- main menu, power, calendar, dock menu
function menu() {
  $('#menu').style.cssText = '';
  $('#menu').innerHTML = `<button data-m="about">${ic('info')} About This Computer</button><button data-m="settings">${ic('gear')} Settings…</button><button data-m="palette">${ic('apps')} Commands…</button><button data-m="store">${ic('apps')} App Store…</button><button data-m="tour">${ic('help')} Show Me Around</button><hr>
    <button data-m="sleep">${ic('sleep')} Sleep</button><button data-m="restart">${ic('restart')} Restart…</button><button data-m="shutdown">${ic('power')} Shut Down…</button><hr>
    <button data-m="lock">${ic('lock')} Lock Screen</button><button data-m="logout">${ic('logout')} Log Out…</button>`;
  open('menu');
}
function powerMenu() {
  $('#menu').style.cssText = 'left:auto;right:8px';
  $('#menu').innerHTML = `<button data-m="sleep">${ic('sleep')} Sleep</button><button data-m="restart">${ic('restart')} Restart…</button><button data-m="shutdown">${ic('power')} Shut Down…</button><button data-m="logout">${ic('logout')} Log Out…</button>`;
  open('menu');
}
$('#menu').addEventListener('click', e => {
  const m = e.target.closest('[data-m]')?.dataset.m; if (!m) return;
  if (m === 'about' || m === 'settings') { api('act', { act: { type: 'settings', pane: m === 'about' ? 'about' : '' } }); return close(); }
  if (m === 'store') { api('launch', { id: 'doodle-store.desktop' }).catch(er => toast(er.message)); return close(); }
  if (m === 'tour') return CMDS.tour();
  if (m === 'palette') return CMDS.palette();
  if (m === 'sleep' || m === 'lock') { close(); return api('power', { action: m }); }
  confirmPower(m);
});
function confirmPower(a) {
  const T = { restart: ['Restart now?', 'Restart'], shutdown: ['Shut down now?', 'Shut Down'], logout: ['Log out now?', 'Log Out'] }[a];
  if (!T) return;
  $('#dlg').innerHTML = `<h2>${T[0]}</h2><p class="muted">Apps will close. Save anything you’re working on first.</p>
    <div class="acts2"><button class="btn" data-x="no">Cancel</button><button class="btn primary" data-x="yes">${T[1]}</button></div>`;
  open('dlg'); $('#dlg [data-x=yes]').focus();
  $('#dlg').onclick = e => { const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return; close(); if (x === 'yes') api('power', { action: a }); };
}
let calMonth = new Date();
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
let EVS = [];
function calendar() { calMonth = new Date(); EVS = []; open('cal'); drawCal(); loadEvs(); }
async function loadEvs() {
  const y = calMonth.getFullYear(), m = calMonth.getMonth(), t = new Date();
  const a = new Date(Math.min(new Date(y, m, -6), t)), b = new Date(Math.max(new Date(y, m + 1, 14), +t + 7 * 864e5));
  EVS = (await api(`calendar?from=${iso(a)}&to=${iso(b)}`).catch(() => ({ events: [] }))).events; if (mode === 'cal') drawCal();
}
function drawCal() {
  const y = calMonth.getFullYear(), m = calMonth.getMonth(), first = new Date(y, m, 1), start = (first.getDay() + 6) % 7, today = new Date();
  const days = []; for (let i = -start; i < 42 - start; i++) days.push(new Date(y, m, 1 + i));
  $('#cal').innerHTML = `<div class="row"><b class="grow" style="font-family:var(--f-head);font-size:16px">${first.toLocaleDateString([], { month: 'long', year: 'numeric' })}</b>
    <button class="mini" data-c="-1" aria-label="Previous month">${ic('back')}</button><button class="mini" data-c="1" aria-label="Next month" style="transform:scaleX(-1)">${ic('back')}</button></div>
    <div class="g">${['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map(d => `<span class="d">${d}</span>`).join('')}
    ${days.map(d => `<span class="${d.toDateString() === today.toDateString() ? 'today' : ''}${d.getMonth() !== m ? ' out' : ''}${EVS.some(e => e.on <= iso(d) && e.off >= iso(d)) ? ' has' : ''}" data-d="${iso(d)}">${d.getDate()}</span>`).join('')}</div>
    <div class="evs">${[0, 1].map(n => { const d = new Date(+today + n * 864e5), l = EVS.filter(e => e.on <= iso(d) && e.off >= iso(d)); return l.length || !n ? `<small class="muted">${n ? 'Tomorrow' : 'Today, ' + d.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' })}</small>${l.map(e => `<div><i style="background:${esc(e.colour)}"></i><span class="grow">${esc(e.title)}</span><span class="muted">${esc(e.from || 'All day')}</span></div>`).join('') || '<div class="muted">Nothing planned</div>'}` : ''; }).join('')}</div>
    <button class="btn" data-open style="width:100%;margin-top:10px">Open Calendar</button>`;
}
$('#cal').addEventListener('click', e => { const c = e.target.closest('[data-c]'); if (c) { calMonth = new Date(calMonth.getFullYear(), calMonth.getMonth() + +c.dataset.c, 1); drawCal(); return loadEvs(); }
  const d = e.target.closest('[data-d]')?.dataset.d; if (d || e.target.closest('[data-open]')) { close(); api('act', { act: { type: 'app', name: 'calendar', page: d || '' } }).catch(er => toast(er.message)); } });
function dockMenu(arg) {
  const m = $('#dockmenu'), wins = arg.windows || [];
  m.innerHTML = wins.map(w => `<button data-w="${+w.id}">${ic('window')} ${esc(w.title || arg.name)}</button>`).join('') + (wins.length ? '<hr>' : '') +
    `<button data-a="new">${ic('plus')} ${wins.length ? 'New Window' : 'Open'}</button><button data-a="pin">${ic('pin')} ${arg.pinned ? 'Remove from Dock' : 'Keep in Dock'}</button>` +
    (wins.length ? `<hr><button data-a="quit">${ic('x')} Quit</button>` : '');
  if (mode && mode !== 'dockmenu') close();
  mode = 'dockmenu';
  $('#scrim').style.display = 'block'; $('#scrim').className = '';
  Object.assign(m.style, { left: Math.max(8, Math.min(innerWidth - 250, arg.x - 115)) + 'px', top: 'auto', bottom: '84px' });
  m.classList.add('on');
  host({ type: 'overlay', show: true });
  m.onclick = e => {
    const w = e.target.closest('[data-w]')?.dataset.w, a = e.target.closest('[data-a]')?.dataset.a;
    if (!w && !a) return;
    close();
    if (w) api('window', { action: 'activate', id: +w });
    if (a === 'new') api('launch', { id: arg.id });
    if (a === 'pin') api('dock', { id: arg.id, pin: !arg.pinned });
    if (a === 'quit') wins.forEach(x => api('window', { action: 'close', id: x.id }));
  };
}

// ---------------------------------------------------------------- commands from the dock, bar and shortcuts (doodlectl)
const CMDS = {
  spotlight: a => (mode === 'spot' && !a ? close() : spotlight(a)),
  launchpad: toggle('pad', launchpad), clipboard: toggle('clip', clipboard), 'control-center': toggle('cc', controlCenter),
  menu: toggle('menu', menu), calendar: toggle('cal', calendar), 'dock-menu': dockMenu, power: confirmPower, permission, 'app-blocked': appBlocked, 'ai-permission': aiPermission, 'app-permission': appPermission, 'app-permission-gone': askGone, 'sdk-permission': sdkPermission, 'app-shortcut': appShortcut, close,
};
CMDS.hide = close;
CMDS['swipe-down'] = () => (mode ? close() : api('shell', { cmd: 'show-desktop' }));      // three fingers down: away with what's open, or with the windows
onClose.spot = refuseAll;
const tools = { open, close, toast, stream, CMDS, onClose, mode: () => mode, aiOn, status: () => ST, isDark, drawCC };
installTools(tools); installTalk(tools); installTour(tools); installExtras(tools);
on('shell', d => CMDS[d.cmd] && CMDS[d.cmd](d.arg));
window.addEventListener('message', e => {                // only from our own pages (the dev preview frames them)
  if (e.origin !== location.origin) return;
  const d = e.data && e.data.doodleShell; if (d && Object.hasOwn(CMDS, d.cmd)) CMDS[d.cmd](d.arg);
});
loadApps();
host({ type: 'ready' });
