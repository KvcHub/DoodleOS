// Passwords: an encrypted vault on this computer. doodled keeps it locked; a password only comes here when you ask to see it.
import { $, $$, api, on, ic, esc, followLook, host } from '../../ui/kit.js';
followLook();
let d = {}, cur = null, shown = null, find = '', filter = 'all', codes = {}, codesAt = 0;
const toast = t => { $('.toast')?.remove(); const x = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); document.body.append(x); setTimeout(() => x.remove(), 3500); };
const post = b => api('passwords', b);
const eye = '<svg class="ic" viewBox="0 0 24 24"><path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const bars = n => `<div class="st" aria-label="${['Very weak', 'Weak', 'Fair', 'Strong', 'Very strong'][n]}">${[1, 2, 3, 4].map(i => `<i class="${i <= Math.max(1, n) ? 'f' + Math.max(1, n) : ''}"></i>`).join('')}</div>`;
const SAY = ['Very easy to guess', 'Easy to guess', 'Fair', 'Strong', 'Very strong'];
const site = u => u.replace(/^https?:\/\/(www\.)?/, '').split('/')[0];
const bad = e => !e.empty && (e.strength < 2 || e.reused);

async function load() { d = await api('passwords'); draw(); }
function draw() {
  if (!d.unlocked) { cur = null; shown = null; return gate(); }
  const es = d.entries, n = es.filter(bad).length;
  if (!$('#find')) $('#bar').innerHTML = `<input class="field" id="find" placeholder="Find" aria-label="Find a password" value="${esc(find)}"><div class="seg" id="filter" role="group"></div><span class="grow"></span><button class="btn" id="more">Import & more…</button><button class="btn icon" id="lock" title="Lock now" aria-label="Lock now">${ic('lock')}</button><button class="btn primary" id="new">New</button>`;
  $('#filter').innerHTML = [['all', 'All'], ['code', 'With codes'], ['bad', `To improve${n ? ` · ${n}` : ''}`]].map(([v, t]) => `<button data-v="${v}" aria-pressed="${filter === v}">${t}</button>`).join('');
  if (!$('#list')) $('#main').innerHTML = '<div id="list" role="listbox"></div><div id="one"></div>';
  const q = find.toLowerCase(), l = es.filter(e => (filter === 'all' || (filter === 'code' ? e.totp : bad(e))) && `${e.name} ${e.user} ${e.url} ${e.notes}`.toLowerCase().includes(q));
  $('#list').innerHTML = l.map(e => `<button data-id="${e.id}" class="${cur === e.id ? 'on' : ''}" role="option" aria-selected="${cur === e.id}"><span class="let">${esc((e.name[0] || '?').toUpperCase())}</span><span class="l"><b>${esc(e.name)}</b><small>${esc(e.user || site(e.url))}</small></span>${e.fav ? ic('star') : ''}${bad(e) && filter !== 'bad' ? '<span class="badge" title="Easy to guess or used twice">!</span>' : ''}</button>`).join('') || `<p class="muted" style="padding:16px;text-align:center">${es.length ? 'Nothing found' : 'No passwords yet'}</p>`;
  one();
}
function one() {
  const e = d.entries.find(x => x.id === cur);
  if (!e) { $('#one').innerHTML = `<div class="empty">${ic('key')}<h2>${d.entries.length ? 'Choose one on the left' : 'Your vault is empty'}</h2><p>${d.entries.length ? 'Copied passwords leave the clipboard after 30 seconds and never get into its history.' : 'Add your first password, or bring them along from your browser or another app.'}</p>${d.entries.length ? '' : '<div class="row"><button class="btn" data-a="import">Import…</button><button class="btn primary" data-a="new">New password</button></div>'}</div>`; return; }
  const s = shown?.id === e.id ? shown : null;
  const f = (label, v, btns, cls = '') => `<div class="f"><span class="lbl"><small>${label}</small><span class="v ${cls}">${v}</span></span>${btns}</div>`;
  const copy = w => `<button class="btn icon ghost" data-copy="${w}" title="Copy" aria-label="Copy">${ic('clip')}</button>`;
  $('#one').innerHTML = `<div class="row" style="margin-bottom:16px;gap:14px"><span class="let big">${esc((e.name[0] || '?').toUpperCase())}</span><span class="grow"><h2>${esc(e.name)}</h2><small class="muted">Changed ${new Date(e.at * 1000).toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' })}</small></span><button class="btn icon ghost" data-a="fav" aria-pressed="${e.fav}" title="Favourite" aria-label="Favourite">${ic('star')}</button><button class="btn" data-a="edit">Change</button></div>` +
    (e.reused ? '<div class="warn">You use this password in more than one place. If one of them is broken into, the other is open too.</div>' : !e.empty && e.strength < 2 ? '<div class="warn">This password is easy to guess. Make a new one with “Change”, then “Make a strong one”.</div>' : '') +
    `<div class="group">${e.user ? f('User name', esc(e.user), copy('user')) : ''}${e.empty ? '' : f('Password', s ? esc(s.password) : '••••••••••••', `<button class="btn icon ghost" data-a="eye" aria-label="${s ? 'Hide' : 'Show'}" title="${s ? 'Hide' : 'Show'}" aria-pressed="${!!s}">${eye}</button>${copy('password')}`, 'mono') + `<div class="f" style="min-height:0"><span class="lbl"><small>${SAY[e.strength]}</small>${bars(e.strength)}</span></div>`}
     ${e.totp ? f('Code', '<span class="code" id="code">······</span>', `<span class="ring" id="ring"></span>${copy('code')}`) : ''}${e.url ? f('Website', esc(site(e.url)), '<button class="btn" data-a="open">Open</button>') : ''}${e.notes ? f('Notes', esc(e.notes).replace(/\n/g, '<br>'), '') : ''}</div>` +
    (s?.before?.length ? `<div class="gtitle">Passwords you had before</div><div class="group">${s.before.map(b => `<div class="f"><span class="lbl"><small>until ${new Date(b.until * 1000).toLocaleDateString()}</small><span class="v mono">${esc(b.password)}</span></span></div>`).join('')}</div>` : '');
  tick(true);
}
async function tick(now) {
  const e = d.entries?.find(x => x.id === cur); if (!e?.totp || document.hidden) return;
  const t = Date.now() / 1000; let c = codes[cur];
  if (!c || t >= c.until) { try { codes = {}; for (const [k, v] of Object.entries((await api('passwords/codes')).codes)) codes[k] = { ...v, until: Date.now() / 1000 + v.left }; } catch { return; } c = codes[cur]; }
  if (!c || !$('#code')) return;
  $('#code').textContent = c.code.replace(/^(\d{3})(\d{3})$/, '$1 $2'); $('#ring').style.setProperty('--p', Math.max(0, 100 * (c.until - Date.now() / 1000) / 30) + '%');
}
setInterval(tick, 1000);

// ---- locked
function gate(msg = '') {
  $('#bar').innerHTML = ''; $('#bar').classList.add('hidden');
  $('#main').innerHTML = `<div class="gate"><span class="let big">${ic('key')}</span>${d.exists ? `<h2>Passwords is locked</h2><form><input class="field" type="password" id="pw" placeholder="Master password" aria-label="Master password" autocomplete="off"><button class="btn primary big">Unlock</button></form>${d.finger ? '<p class="muted" id="fing">Or touch the fingerprint sensor</p>' : ''}`
    : `<h2>Keep all your passwords in one place</h2><p class="muted">They’re encrypted on this computer with one master password. Remember it well: without it nobody can open them, not even you. Three or four words that don’t belong together are good.</p><form><input class="field" type="password" id="pw" placeholder="Choose a master password" autocomplete="off"><input class="field" type="password" id="pw2" placeholder="Again" autocomplete="off"><button class="btn primary big">Start</button></form>`}<p class="err" id="err">${esc(msg)}</p></div>`;
  $('#pw').focus(); finger();
  $('.gate form').onsubmit = async e => {
    e.preventDefault(); const b = $('.gate button'), pw = $('#pw').value; if ($('#pw2') && $('#pw2').value !== pw) return void ($('#err').textContent = 'The two aren’t the same.');
    b.disabled = true; b.innerHTML = '<span class="spin"></span>';
    try { d = await post({ action: d.exists ? 'unlock' : 'create', password: pw }); $('#bar').classList.remove('hidden'); $('#main').innerHTML = ''; draw(); after(); } catch (x) { gate(x.message); }
  };
}

let looking = false;
async function finger() {                                         // waits for as long as the vault is locked and this window is open
  if (!d.finger || looking || document.hidden) return; looking = true;
  try { const r = await post({ action: 'finger' }); if (r.unlocked && !d.unlocked) { d = r; $('#bar').classList.remove('hidden'); $('#main').innerHTML = ''; draw(); after(); } } catch (x) { if ($('#fing')) $('#fing').textContent = x.message; }
  looking = false;
}
on('bio-vault', m => { if ($('#fing') && m.text) $('#fing').textContent = m.text; });
document.addEventListener('visibilitychange', () => { if (!d.unlocked) finger(); });

// ---- windows on top
const dlg = $('#dlg');
function win(html, submit) { dlg.innerHTML = `<form class="form" method="dialog">${html}<p class="err" id="derr"></p></form>`; if (!dlg.open) dlg.showModal(); const f = $('form', dlg); f.onsubmit = async e => { e.preventDefault(); try { await submit(f.elements, e.submitter); } catch (x) { $('#derr').textContent = x.message; } }; $$('[data-x]', dlg).forEach(b => { b.onclick = () => dlg.close(); }); return f; }
dlg.addEventListener('close', () => { dlg.innerHTML = ''; });
const foot = (ok, left = '') => `<div class="foot">${left}<span class="grow"></span><button type="button" class="btn ghost" data-x>Cancel</button><button class="btn primary">${ok}</button></div>`;
async function edit(e) {
  const s = e && !e.empty ? await post({ action: 'reveal', id: e.id }) : { password: '' };
  const f = win(`<h2>${e ? 'Change' : 'New password'}</h2><label><span>Name</span><input class="field" name="name" maxlength="120" value="${esc(e?.name || '')}" placeholder="Email" autocomplete="off"></label><label><span>Website</span><input class="field" name="url" maxlength="500" value="${esc(e?.url || '')}" placeholder="example.com" autocomplete="off"></label><label><span>User name</span><input class="field" name="user" maxlength="200" value="${esc(e?.user || '')}" autocomplete="off"></label>
    <label><span>Password</span><div class="two"><input class="field mono" type="password" name="password" maxlength="500" value="${esc(s.password)}" autocomplete="off"><button type="button" class="btn icon" id="peek" aria-label="Show">${eye}</button></div></label><label><span></span><div><button type="button" class="btn" id="gen">Make a strong one</button> <select class="field" id="kind" style="width:auto;display:inline-block"><option value="letters">Letters and signs</option><option value="plain">Letters and digits</option><option value="words">Words</option></select><div id="how"></div></div></label>
    <label><span>Codes</span><input class="field" name="totp" placeholder="${e?.totp ? 'Set up. Paste a new key to replace it' : 'Key for 6-digit codes (if the site has them)'}" autocomplete="off"></label><label><span>Notes</span><textarea class="field" name="notes" rows="2" maxlength="5000">${esc(e?.notes || '')}</textarea></label>${foot('Save', e ? '<button type="button" class="btn danger" id="rm">Delete</button>' : '')}`,
  async x => { const b = { action: 'save', name: x.name.value, url: x.url.value.trim(), user: x.user.value, password: x.password.value, notes: x.notes.value }; if (b.url && !/^https?:\/\//.test(b.url)) b.url = 'https://' + b.url; if (x.totp.value.trim()) b.totp = x.totp.value.trim(); if (e) b.id = e.id; const r = await post(b); d = r; cur = r.saved; shown = null; codes = {}; dlg.close(); draw(); });
  const pw = f.elements.password, show = v => { pw.type = v ? 'text' : 'password'; $('#peek').setAttribute('aria-pressed', v); };
  $('#peek').onclick = () => show(pw.type === 'password');
  $('#gen').onclick = async () => { const k = $('#kind').value, r = await api('passwords/generate', { words: k === 'words', symbols: k !== 'plain', length: 20 }); pw.value = r.password; show(true); $('#how').innerHTML = bars(r.strength); };
  if (e) $('#rm').onclick = async () => { if (confirm(`Delete “${e.name}”? It can’t be brought back.`)) { d = await post({ action: 'remove', id: e.id }); cur = null; dlg.close(); draw(); } };
  (e ? pw : f.elements.name).focus();
}
function more() {
  win(`<h2>Import & more</h2><div class="group"><div class="item"><span class="lbl">Bring passwords along<small>A CSV file from Chrome, Firefox, Safari, Bitwarden, 1Password or KeePass. Delete the file afterwards.</small></span><label class="btn">Choose…<input type="file" accept=".csv,text/csv" id="csv" hidden></label></div>
    <div class="item"><span class="lbl">Lock by itself<small>It also locks with the screen. Chromium can fill in logins only while it’s open.</small></span><select class="field" id="after" style="width:auto">${[[0, 'When I close Passwords'], [1, 'After 1 minute'], [5, 'After 5 minutes'], [15, 'After 15 minutes'], [60, 'After 1 hour']].map(([v, t]) => `<option value="${v}" ${d.lock_after === v ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
    <div class="item"><span class="lbl">Master password</span><button type="button" class="btn" id="master">Change…</button></div><div class="item"><span class="lbl">Save a copy as CSV<small>The file isn’t protected: anyone who finds it can read it</small></span><button type="button" class="btn" id="export">Export…</button></div>
    <div class="item"><span class="lbl">Delete the vault</span><button type="button" class="btn danger" id="erase">Delete…</button></div></div><p class="muted small">Settings › Backup copies the vault too, still locked.</p><div class="foot"><span class="grow"></span><button type="button" class="btn" data-x>Done</button></div>`, () => {});
  $('#csv').onchange = async e => { const f = e.target.files[0]; if (f) try { const r = await post({ action: 'import', text: await f.text() }); d = r; dlg.close(); draw(); toast(`${r.added} added${r.same ? `, ${r.same} were there already` : ''}. Now delete “${f.name}”.`); } catch (x) { $('#derr').textContent = x.message; } };
  $('#after').onchange = e => post({ action: 'settings', lock_after: +e.target.value }).then(r => { d = r; });
  $('#master').onclick = () => win(`<h2>Change the master password</h2><label><span>Now</span><input class="field" type="password" name="old"></label><label><span>New</span><input class="field" type="password" name="pw"></label><label><span>Again</span><input class="field" type="password" name="pw2"></label>${foot('Change')}`, async x => { if (x.pw.value !== x.pw2.value) throw new Error('The two new ones aren’t the same.'); d = await post({ action: 'master', old: x.old.value, password: x.pw.value }); dlg.close(); toast('Your master password is changed'); });
  $('#export').onclick = () => win(`<h2>Export everything</h2><p class="muted">The file goes to Downloads and shows every password in plain text. Delete it when you’re done.</p><label><span>Master password</span><input class="field" type="password" name="pw"></label>${foot('Export')}`, async x => { await post({ action: 'export', password: x.pw.value }); dlg.close(); toast('Saved in Downloads as “Passwords.csv”'); });
  $('#erase').onclick = () => win(`<h2>Delete every password?</h2><p class="muted">The whole vault is deleted. There is no way back.</p><label><span>Type DELETE</span><input class="field" name="w" autocomplete="off"></label>${foot('Delete the vault')}`, async x => { if (x.w.value.trim() !== 'DELETE') throw new Error('Type DELETE in capital letters.'); d = await post({ action: 'erase' }); dlg.close(); draw(); });
}

// ---- clicks and keys
const copied = async (what, id = cur) => { const r = await post({ action: 'copy', id, what }); toast(`Copied. It’s cleared in ${r.clear} seconds.`); };
document.addEventListener('click', async e => {
  const t = e.target.closest('button'); if (!t || dlg.contains(t)) return; const e1 = d.entries?.find(x => x.id === cur);
  try {
    if (t.dataset.id) { cur = t.dataset.id; shown = null; draw(); } else if (t.dataset.copy) await copied(t.dataset.copy);
    else if (t.id === 'new' || t.dataset.a === 'new') edit(null); else if (t.id === 'more' || t.dataset.a === 'import') more(); else if (t.id === 'lock') { d = await post({ action: 'lock' }); draw(); }
    else if (t.parentElement.id === 'filter') { filter = t.dataset.v; draw(); } else if (t.dataset.a === 'edit') await edit(e1);
    else if (t.dataset.a === 'eye') { shown = shown ? null : { id: cur, ...await post({ action: 'reveal', id: cur }) }; one(); clearTimeout(one.t); one.t = setTimeout(() => { if (shown) { shown = null; if (d.unlocked) one(); } }, 60000); }
    else if (t.dataset.a === 'open') await api('act', { act: { type: 'web', url: e1.url.replace(/^http:/, 'https:') } }); else if (t.dataset.a === 'fav') { d = await post({ action: 'save', id: cur, fav: !e1.fav }); draw(); }
  } catch (x) { toast(x.message); if (/lock/i.test(x.message)) load(); }
});
document.addEventListener('input', e => { if (e.target.id === 'find') { find = e.target.value; draw(); } });
addEventListener('keydown', e => {
  if (dlg.open || !d.unlocked) return; const c = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (c && k === 'f') { e.preventDefault(); $('#find').select(); } else if (c && k === 'n') { e.preventDefault(); edit(null); } else if (c && k === 'l') { e.preventDefault(); $('#lock').click(); } else if (c && k === 'c' && cur && !String(getSelection())) copied(e.shiftKey ? 'user' : 'password').catch(x => toast(x.message));
  else if (k === 'arrowdown' || k === 'arrowup') { const l = $$('#list button'), i = l.findIndex(b => b.dataset.id === cur), n = l[Math.max(0, Math.min(l.length - 1, i + (k === 'arrowdown' ? 1 : -1)))]; if (n) { e.preventDefault(); n.click(); $(`#list [data-id="${n.dataset.id}"]`).scrollIntoView({ block: 'nearest' }); } }
});
on('passwords', () => { if (!dlg.open) load(); else api('passwords').then(x => { if (!x.unlocked) { dlg.close(); d = x; draw(); } }); });
const after = () => { if (location.hash === '#new') { history.replaceState(null, '', location.pathname); edit(null); } };
addEventListener('hashchange', () => d.unlocked && after());
load().then(() => d.unlocked && after()).catch(x => gate(x.message)); host({ type: 'ready', title: 'Passwords' });
