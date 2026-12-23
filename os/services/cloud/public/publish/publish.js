// The Developer page: shown once developer mode is on for the account. How your apps are doing (downloads, stars, reviews),
// their license, and sending a new app or version: the same upload as `doodle publish`. The browser reads the app's id and
// version from doodle.json inside the .doodle file (a zip), then sends the whole file. Every app is checked first (cloud-admin.py auto).
import { $, esc, api, signedIn, signInBox, signOut, ago } from '/account.js';

const MAX = 10 * 1024 * 1024;
const STATE = { pending: 'Waiting for review', ok: 'In the App Store', no: 'Not accepted', gone: 'Taken down' };
const NAMES = {
  'MIT': 'MIT: anyone can use and change it, and must keep your name',
  'Apache-2.0': 'Apache 2.0: like MIT, plus patent protection',
  'GPL-3.0-or-later': 'GPL 3: changed versions must stay open source',
  'MPL-2.0': 'MPL 2.0: changed files must stay open source',
  'BSD-3-Clause': 'BSD 3-Clause: like MIT',
  'Unlicense': 'Public domain: no rules at all',
  'All rights reserved': 'All rights reserved: only you can share or change it',
  'Custom': 'My own license',
};
const SHORT = l => l === 'Custom' ? 'Own license' : l === 'GPL-3.0-or-later' ? 'GPL 3' : l || 'No license yet';
const n = x => Number(x || 0).toLocaleString();
const stars = r => r == null ? 'No ratings yet' : `★ ${r}`;
const picker = (id, cur, terms) => `<div class="lic" data-lic="${id}">
  <label><span>License</span><select data-l><option value="">Choose a license…</option>${Object.entries(NAMES).map(([k, v]) => `<option value="${k}" ${k === cur ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></label>
  <textarea data-t rows="5" maxlength="4000" placeholder="Paste your license, or a link to it" ${cur === 'Custom' ? '' : 'hidden'}>${esc(terms || '')}</textarea>
  <small class="soft">People see this in the App Store. Not sure? MIT is the most common for free apps.</small></div>`;
const chosen = box => { const l = box.querySelector('[data-l]').value, t = box.querySelector('[data-t]').value.trim(); if (!l) throw new Error('Choose a license first.'); if (l === 'Custom' && t.length < 10) throw new Error('Paste your license, or a link to it.'); return { license: l, terms: l === 'Custom' ? t : '' }; };
let file = null, info = null, msg = '', dev = null, dash = null, edit = '';

async function manifest(buf) {                    // finds doodle.json in the zip without any library
  const v = new DataView(buf), u8 = new Uint8Array(buf);
  let e = -1;
  for (let i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 66000); i--) if (v.getUint32(i, true) === 0x06054b50) { e = i; break; }
  if (e < 0) throw new Error('That isn’t a .doodle file.');
  let at = v.getUint32(e + 16, true);
  const n = v.getUint16(e + 10, true);
  for (let k = 0; k < n; k++) {
    if (v.getUint32(at, true) !== 0x02014b50) break;
    const method = v.getUint16(at + 10, true), size = v.getUint32(at + 20, true), nl = v.getUint16(at + 28, true), xl = v.getUint16(at + 30, true), cl = v.getUint16(at + 32, true), off = v.getUint32(at + 42, true);
    const name = new TextDecoder().decode(u8.subarray(at + 46, at + 46 + nl));
    if (name === 'doodle.json') {
      const start = off + 30 + v.getUint16(off + 26, true) + v.getUint16(off + 28, true), data = u8.slice(start, start + size);
      const raw = method === 0 ? data : method === 8 ? new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()) : null;
      if (!raw) throw new Error('That .doodle file is packed in a way DoodleOS doesn’t know.');
      return JSON.parse(new TextDecoder().decode(raw));
    }
    at += 46 + nl + xl + cl;
  }
  throw new Error('There’s no doodle.json in that file. Make it with the DoodleOS SDK: doodle pack');
}

async function pick(f) {
  file = null; info = null; msg = '';
  if (!f) return draw();
  if (!/\.doodle$/i.test(f.name)) { msg = 'Choose a .doodle file. The DoodleOS SDK makes one: doodle pack'; return draw(); }
  if (f.size > MAX) { msg = 'Apps can be up to 10 MB.'; return draw(); }
  try {
    const m = await manifest(await f.arrayBuffer());
    if (!m.id || !m.version) throw new Error('doodle.json needs an "id" and a "version".');
    const names = await f.slice(Math.max(0, f.size - 66000)).text();
    if (!/META-INF\/SIGNATURE/.test(names)) throw new Error('This app isn’t signed. Pack it with the DoodleOS SDK: doodle pack');
    if (!/META-INF\/NOTARY\.sig/.test(names)) throw new Error('This app needs a Doodle Signature first (free): doodle-sdk notarize your-app.doodle, then choose the new file.');
    file = f; info = m;
  } catch (e) { msg = e.message; }
  draw();
}

function say(t) {                                   // a message without drawing again, so nothing typed is lost
  let p = $('pmsg');
  if (!p) { p = document.createElement('p'); p.className = 'note'; p.id = 'pmsg'; $('pub').querySelector('.acct-head').after(p); }
  p.textContent = t; p.scrollIntoView({ block: 'nearest' });
}

async function send() {
  let l; try { l = chosen($('newlic').querySelector('.lic')); } catch (e) { return say(e.message); }
  say('Sending…'); $('send').disabled = true;
  try {
    const q = new URLSearchParams({ license: l.license }); if (l.terms) q.set('terms', l.terms);
    const r = await fetch(`/v1/store/${encodeURIComponent(info.id)}/${encodeURIComponent(info.version)}?${q}`, { method: 'PUT', headers: { Authorization: 'Bearer ' + signedIn().token, 'Content-Type': 'application/octet-stream' }, body: file });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || `That didn’t work (${r.status}).`);
    msg = `Sent. ${info.name || info.id} ${info.version} is waiting for review. You’ll see the answer here.`; file = null; info = null;
  } catch (e) { $('send').disabled = false; return say(e.message); }
  draw();
}

async function draw(keep) {
  const el = $('pub');
  if (!signedIn()) return signInBox(el, draw, 'Sign in to see your apps');
  if (!keep || !dev) {
    try { dev = await api('GET', '/dev'); dash = dev.on ? await api('GET', '/dev/apps') : null; }
    catch (e) { el.innerHTML = `<p class="note">${esc(e.message)}</p>`; return; }
  }
  const head = `<div class="acct-head"><div><h1>Developer</h1><p class="soft">Signed in as <b>${esc(signedIn().user)}</b></p></div><button class="btn ghost small" id="out">Sign out</button></div>`;
  if (!dev.on) {
    el.innerHTML = head + `<section class="acct-card dev-off"><h2>Developer mode is off</h2><p class="soft">Turn it on to put apps in the App Store and see their downloads and reviews.</p><button class="btn sun" id="on">Turn on developer mode</button></section>`;
    $('out').onclick = async () => { await signOut(); draw(); };
    $('on').onclick = async () => { $('on').disabled = true; try { await api('POST', '/dev', { on: true }); } catch {} draw(); };
    return;
  }
  const apps = dash.apps, total = apps.reduce((t, a) => t + (a.downloads || 0), 0), voted = apps.filter(a => a.votes), waiting = dash.uploads.filter(u => u.state === 'pending').length;
  const avg = voted.length ? Math.round(10 * voted.reduce((t, a) => t + a.rating * a.votes, 0) / voted.reduce((t, a) => t + a.votes, 0)) / 10 : null;
  const lic = id => (apps.find(a => a.id === id) || dash.uploads.find(u => u.app === id) || {});
  const ids = [...new Set([...apps.map(a => a.id), ...dash.uploads.map(u => u.app)])];
  el.innerHTML = head + (msg ? `<p class="note" id="pmsg">${esc(msg)}</p>` : '') + `
    <div class="stats"><div><b>${n(total)}</b><small>Downloads</small></div><div><b>${avg == null ? '–' : '★ ' + avg}</b><small>Rating</small></div><div><b>${apps.filter(a => a.state === 'ok').length}</b><small>In the App Store</small></div><div><b>${waiting}</b><small>Waiting for review</small></div></div>
    <section class="acct-card" id="newlic"><h2>Send an app</h2>
      ${info ? `<div class="row"><div><b>${esc(info.name || info.id)} ${esc(info.version)}</b><small>${esc(info.id)} · ${(file.size / 1048576).toFixed(1)} MB</small></div><button class="btn ghost small" id="again">Other file</button></div>
        ${picker('new', lic(info.id).license || (NAMES[info.license] ? info.license : ''), lic(info.id).terms)}<div class="btns end"><button class="btn sun" id="send">Send for review</button></div>`
        : `<label class="drop-zone" id="zone"><input type="file" id="file" accept=".doodle" hidden><b>Choose your .doodle file</b><small>or drop it here · up to 10 MB</small></label>
           <p class="soft" style="font-size:14px;margin:12px 0 0">Make it with the DoodleOS SDK: <code>doodle pack</code>, then <code>doodle-sdk notarize</code> (free). It’s checked, then it shows up in the App Store, usually within about 20 minutes.</p>`}
    </section>
    ${ids.length ? `<section class="acct-card"><h2>Your apps</h2>${ids.map(id => {
      const a = apps.find(x => x.id === id), u = dash.uploads.find(x => x.app === id), L = lic(id);
      return `<div class="row app"><div><b>${esc(a ? a.name : id)} ${esc(a ? a.version : u.version)}</b><small>${a ? `${STATE[a.state] || esc(a.state)} · ${n(a.downloads)} download${a.downloads === 1 ? '' : 's'} · ${stars(a.rating)}${a.votes ? ` (${n(a.votes)})` : ''}` : STATE[u.state] || esc(u.state)} · ${esc(SHORT(L.license))}</small></div><button class="btn ghost small" data-edit="${esc(id)}">${edit === id ? 'Close' : 'License'}</button></div>
        ${edit === id ? `<div class="edit">${picker(id, L.license, L.terms)}<div class="btns end"><button class="btn sun small" data-save="${esc(id)}">Save</button></div></div>` : ''}`;
    }).join('')}</section>` : ''}
    ${dash.reviews.length ? `<section class="acct-card"><h2>Latest reviews</h2>${dash.reviews.map(r => `<div class="row"><div><b>${'★'.repeat(r.stars)}${'☆'.repeat(5 - r.stars)} ${esc(r.user)}</b><small>${esc((apps.find(a => a.id === r.app) || {}).name || r.app)} ${esc(r.version)} · ${ago(r.at)}</small>${r.body ? `<p class="said">${esc(r.body)}</p>` : ''}</div></div>`).join('')}</section>` : ''}
    ${dash.uploads.length ? `<section class="acct-card"><h2>History</h2>${dash.uploads.map(a => `<div class="row"><div><b>${esc(a.app)} ${esc(a.version)}</b><small>${STATE[a.state] || esc(a.state)}${a.note ? ': ' + esc(a.note) : ''} · ${ago(a.at)}</small></div></div>`).join('')}</section>` : ''}
    <p class="center"><button class="btn ghost small" id="off">Turn off developer mode</button></p>`;
  $('out').onclick = async () => { await signOut(); draw(); };
  $('off').onclick = async () => { if (!confirm('Turn off developer mode? Your apps stay in the App Store.')) return; await api('POST', '/dev', { on: false }).catch(() => {}); msg = ''; draw(); };
  el.querySelectorAll('.lic [data-l]').forEach(s => s.onchange = () => { s.closest('.lic').querySelector('[data-t]').hidden = s.value !== 'Custom'; });
  el.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => { edit = edit === b.dataset.edit ? '' : b.dataset.edit; msg = ''; draw(true); });
  el.querySelectorAll('[data-save]').forEach(b => b.onclick = async () => {
    try { const l = chosen(b.closest('.edit').querySelector('.lic')); b.disabled = true; await api('POST', '/dev/license', { app: b.dataset.save, ...l }); msg = 'License saved.'; edit = ''; draw(); }
    catch (e) { b.disabled = false; say(e.message); }
  });
  if ($('file')) {
    $('file').onchange = e => pick(e.target.files[0]);
    const z = $('zone');
    z.ondragover = e => { e.preventDefault(); z.classList.add('over'); };
    z.ondragleave = () => z.classList.remove('over');
    z.ondrop = e => { e.preventDefault(); pick(e.dataTransfer.files[0]); };
  }
  if ($('send')) { $('send').onclick = send; $('again').onclick = () => { file = null; info = null; msg = ''; draw(true); }; }
}
draw();
