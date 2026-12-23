// Older Versions: a file as it was, or a folder with what's gone from it. The address after # is the path.
import { $, api, ic, esc, fmtBytes, followLook, host } from '../../ui/kit.js';
followLook();
let path = '', d = null, cur = null, show = 'then', folder = null;
const home = p => p.replace(/^\/home\/[^/]+/, '');
const day = t => { const x = new Date(t * 1000), n = new Date(), y = new Date(n - 864e5); return x.toDateString() === n.toDateString() ? 'Today' : x.toDateString() === y.toDateString() ? 'Yesterday' : x.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long', ...(x.getFullYear() === n.getFullYear() ? {} : { year: 'numeric' }) }); };
const hour = t => new Date(t * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
const toast = t => { $('.toast')?.remove(); const x = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); document.body.append(x); setTimeout(() => x.remove(), 4500); };
const q = o => '?' + new URLSearchParams(o);
const days = (l, at, item) => { let last = ''; return l.map(x => { const n = day(at(x)); const h = n === last ? '' : `<h3>${n}</h3>`; last = n; return h + item(x); }).join(''); };
const none = (t, s) => `<div class="none">${ic('clock')}<h2>${t}</h2><p class="muted">${s}</p></div>`;

async function load(p) {
  path = p || ''; cur = null; show = 'then';
  try { d = await api('versions' + q({ path })); } catch (e) { $('#crumb').innerHTML = ''; $('#side').innerHTML = ''; return void ($('#view').innerHTML = none('Nothing to show', esc(e.message))); }
  path = d.path; const bits = home(path).split('/').filter(Boolean), base = path.slice(0, path.length - home(path).length);
  $('#crumb').innerHTML = [['', 'My files'], ...bits.map((b, i) => ['/' + bits.slice(0, i + 1).join('/'), b])].map(([r, n], i, a) => i === a.length - 1 ? `<b>${esc(n)}</b>` : `<button data-go="${esc(base + r)}">${esc(n)}</button>›`).join(' ');
  if (d.dir || path === base) return openFolder();
  folder = null;
  $('#side').innerHTML = (d.there ? `<h3>Now</h3><button data-t="0"><span>${hour(d.now.at)}<small>${day(d.now.at)} · ${fmtBytes(d.now.size)}</small></span></button>` : '') + days(d.versions, v => v.at, v => `<button data-t="${v.t}"><span>${hour(v.at)}<small>${fmtBytes(v.size)}</small></span></button>`);
  if (!d.versions.length) { $('#how').innerHTML = ''; return void ($('#view').innerHTML = none(d.first ? 'No other version yet' : 'Nothing is kept yet', !d.on ? 'Keeping older versions is switched off in Settings › Go Back.' : d.first ? `DoodleOS looks once an hour. Since ${(w => /^(Today|Yesterday)$/.test(w) ? w.toLowerCase() : w)(day(d.first))} at ${hour(d.first)} this file didn’t change.` : 'DoodleOS keeps a version of your files every hour. The first one comes a few minutes after the computer starts.')); }
  pick(d.versions[0].t);
}
async function pick(t) {
  cur = +t; [...document.querySelectorAll('#side button')].forEach(b => b.classList.toggle('on', +b.dataset.t === cur));
  const v = d.versions.find(x => x.t === cur), text = d.kind === 'text';
  $('#how').innerHTML = v && text && d.there ? [['then', 'As it was'], ['diff', 'What’s different']].map(([k, n]) => `<button data-v="${k}" aria-pressed="${show === k}">${n}</button>`).join('') : '';
  $('#view').innerHTML = `<div class="acts"><h2 style="flex:1;min-width:0;overflow-wrap:anywhere">${esc(d.name)}</h2>${!v ? '<span class="muted">This is the one you have now</span>' : d.there ? '<button class="btn" data-a="copy">Bring back as a copy</button><button class="btn primary" data-a="replace">Use this one again</button>' : '<button class="btn primary" data-a="copy">Bring it back</button>'}</div>
    <div class="pre ${d.kind === 'picture' ? 'pic' : ''}" id="pre"><span class="spin"></span></div>${v ? '<div class="acts"><span class="muted small" style="flex:1">With “Use this one again”, the file you have now goes to the Trash.</span><button class="btn ghost small" data-a="forget">Forget all older versions…</button></div>' : ''}`;
  if (!d.there) $('.acts .muted.small')?.replaceChildren('This file isn’t there any more.');
  const was = cur, src = x => '/api/versions/file' + q({ path, t: x }), box = $('#pre');
  if (d.kind === 'picture') { const i = new Image(); i.alt = `${d.name}, as it was`; i.onload = () => cur === was && box.replaceChildren(i); i.onerror = () => { box.textContent = 'This picture can’t be shown.'; }; i.src = src(cur); return; }
  const get = async x => { const r = await fetch(src(x)); if (!r.ok) throw Error((await r.json().catch(() => ({}))).error || 'It can’t be shown.'); return r.text(); };
  try { const a = await get(cur); if (cur !== was) return; if (show === 'then' || !v || !d.there) box.textContent = a || '(empty)'; else diff(a, await get(0), box); }
  catch (e) { if (cur === was) box.textContent = e.message; }
}
// Line by line: the usual longest-common-subsequence, after cutting off what's the same at both ends
function diff(a, b, box) {
  const A = a.split('\n'), B = b.split('\n'); let s = 0, e = 0;
  while (s < A.length && s < B.length && A[s] === B[s]) s++;
  while (e < A.length - s && e < B.length - s && A[A.length - 1 - e] === B[B.length - 1 - e]) e++;
  const x = A.slice(s, A.length - e), y = B.slice(s, B.length - e), out = [];
  if (x.length * y.length > 4e6) { x.forEach(l => out.push(['del', l])); y.forEach(l => out.push(['add', l])); }
  else {
    const w = y.length + 1, T = new Uint32Array((x.length + 1) * w);
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) T[i * w + j] = x[i] === y[j] ? T[(i + 1) * w + j + 1] + 1 : Math.max(T[(i + 1) * w + j], T[i * w + j + 1]);
    let i = 0, j = 0; while (i < x.length || j < y.length) { if (i < x.length && j < y.length && x[i] === y[j]) { out.push(['', x[i++]]); j++; } else if (j >= y.length || (i < x.length && T[(i + 1) * w + j] >= T[i * w + j + 1])) out.push(['del', x[i++]]); else out.push(['add', y[j++]]); }
  }
  const line = ([c, l]) => Object.assign(document.createElement('div'), { className: c, textContent: (c === 'del' ? '− ' : c === 'add' ? '+ ' : '  ') + l });
  box.replaceChildren(...(s > 3 ? [['', `… ${s - 3} lines the same`]] : []).map(line), ...A.slice(Math.max(0, s - 3), s).map(l => line(['', l])), ...out.map(line), ...A.slice(A.length - e, A.length - e + 3).map(l => line(['', l])));
  box.insertAdjacentHTML('afterbegin', '<div class="muted small" style="margin-bottom:8px">− was in the older one · + came since</div>');
}

// ---- a folder
async function openFolder(t) {
  try { folder = await api('versions/folder' + q({ path, t: t || folder?.t || 0 })); } catch (e) { return void ($('#view').innerHTML = none('Nothing to show', esc(e.message))); }
  $('#how').innerHTML = '';
  if (!folder.times.length) { $('#side').innerHTML = ''; return void ($('#view').innerHTML = none('Nothing is kept yet', folder.on ? 'DoodleOS keeps a version of your files every hour. The first one comes a few minutes after the computer starts.' : 'Keeping older versions is switched off in Settings › Go Back.')); }
  $('#side').innerHTML = days([...folder.times].reverse(), x => x, x => `<button data-f="${x}" class="${x === folder.t ? 'on' : ''}">${hour(x)}</button>`);
  const n = folder.items.filter(i => i.state === 'gone').length, c = folder.items.filter(i => i.state === 'changed').length, S = { gone: 'Not here any more', changed: 'Different now', same: '' };
  $('#view').innerHTML = `<div class="acts"><h2 style="flex:1">${esc(day(folder.t))}, ${hour(folder.t)}</h2>${folder.was_there && path !== path.slice(0, path.length - home(path).length) ? '<button class="btn" data-a="folder">Bring the whole folder back as a copy</button>' : ''}</div>
    <p class="muted" style="margin:0">${!folder.was_there ? 'This folder didn’t exist then.' : n || c ? [n ? `${n} ${n > 1 ? 'things are' : 'thing is'} not here any more` : '', c ? `${c} ${c > 1 ? 'files are' : 'file is'} different now` : ''].filter(Boolean).join(', ') + '.' : 'Nothing is missing or different here. Look inside the folders, or pick another time.'}</p><div>` +
    folder.items.map(i => `<div class="f ${i.state}"><span class="sq2">${ic(i.dir ? 'disk' : 'file')}</span><span class="lbl"><button class="name" data-go="${esc(path + '/' + i.name)}">${esc(i.name)}</button><small>${[S[i.state], i.dir ? 'Folder' : fmtBytes(i.size), new Date(i.at * 1000).toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' })].filter(Boolean).join(' · ')}</small></span>${i.state === 'gone' ? `<button class="btn small primary" data-back="${esc(path + '/' + i.name)}">Bring back</button>` : i.state === 'changed' ? `<button class="btn small" data-go="${esc(path + '/' + i.name)}">Versions</button>` : ''}</div>`).join('') + '</div>';
}
async function back(p, t, how, el) {
  el.disabled = true;
  try { const r = await api('versions', { action: 'back', path: p, t, how }); toast(r.replaced ? 'Done. The other one is in the Trash.' : `It’s back: ${r.name}`); folder ? openFolder() : load(path); }
  catch (e) { toast(e.message); el.disabled = false; }
}
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const s = b.dataset;
  if (s.go != null) location.hash = encodeURI(s.go).replace(/#/g, '%23').replace(/\?/g, '%3F');
  else if (s.t != null) pick(s.t); else if (s.f) openFolder(+s.f); else if (s.v) { show = s.v; pick(cur); }
  else if (s.back) back(s.back, folder.t, 'copy', b);
  else if (s.a === 'folder') back(path, folder.t, 'copy', b);
  else if (s.a === 'copy' || s.a === 'replace') back(path, cur, s.a, b);
  else if (s.a === 'forget' && confirm(`Forget all older versions of “${d.name}”?\n\nThe file you have now stays. The older ones can’t be brought back.`)) api('versions', { action: 'forget', path }).then(() => load(path)).catch(x => toast(x.message));
});
const go = () => { let p = location.hash.slice(1); try { p = decodeURIComponent(p); } catch { /* a % that's part of the name */ } load(p); };
addEventListener('hashchange', () => { folder = null; go(); }); go(); host({ type: 'ready', title: 'Older Versions' });
