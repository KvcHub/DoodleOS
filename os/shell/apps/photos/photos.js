// Photos: the grid by month, albums, one picture large, and small edits.
import { $, $$, api, on, ic, esc, fmtBytes, followLook, host, upload } from '../../ui/kit.js';
import { FRESH, same, shape, colors, cut, whole, auto } from './edit.js';
followLook();
const ID = 0, PATH = 1, W = 2, H = 3, T = 4, KIND = 5, FAV = 6, EDIT = 7, V = 8;
let D = null, album = '', q = '', sel = new Set(), last = -1, at = -1, ed = null, slide = 0, info = null;
const L = () => D?.items || [], th = x => `/api/photos/thumb?id=${x[ID]}&v=${x[V]}`, big = x => `/api/photos/full?id=${x[ID]}&v=${x[V]}`;
const toast = t => { $('.toast')?.remove(); const x = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); document.body.append(x); setTimeout(() => x.remove(), 4000); };
const act = (action, ids, more = {}) => api('photos', { action, ids: [...ids], ...more }).catch(e => { toast(e.message); throw e; });
const name = x => x[PATH].split('/').pop(), month = t => new Date(t * 1000).toLocaleDateString([], { month: 'long', year: 'numeric' });
const plural = (n, a) => `${n.toLocaleString()} ${a}${n === 1 ? '' : 's'}`;

async function load(keep) {
  const was = L()[at]?.[ID]; try { D = await api('photos?' + new URLSearchParams({ album, q })); } catch (e) { $('#view').innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  sel = new Set([...sel].filter(i => L().some(x => x[ID] === i))); drawSide(); draw(keep);
  if (at >= 0 && !ed) { const i = L().findIndex(x => x[ID] === was); if (i < 0 && !L().length) close(); else show(i < 0 ? Math.min(at, L().length - 1) : i); }
}
function drawSide() {
  const b = (id, icon, n, c, drop) => `<button class="s ${album === id ? 'on' : ''}" data-al="${esc(id)}" ${drop ? 'data-drop' : ''}>${ic(icon)}<span>${esc(n)}</span><small>${c || ''}</small></button>`, s = D.state;
  $('#side').innerHTML = b('', 'image', 'All photos', D.all) + b('favs', 'heart', 'Favorites', D.favs) + b('videos', 'play', 'Videos', D.videos) + `<h3>Albums<button class="btn ghost small" data-a="new" title="New album">+</button></h3>` + (D.albums.map(a => b(a.id, 'apps', a.name, a.n, 1)).join('') || '<p class="muted small" style="margin:0 10px">Pick some pictures and put them together here.</p>') +
    (D.dirs.length ? '<h3>Folders</h3>' + D.dirs.map(d => b(d.id, 'disk', d.name, d.n)).join('') : '') + `<div id="prog">${s.running && s.total ? `${s.what === 'know' ? 'Learning what’s in them' : 'Looking at new pictures'}: ${s.done} of ${s.total}` : ''}${D.smart && D.model.installed && !s.running ? 'Search also finds what’s in the pictures. <button class="btn ghost small" data-a="unsmart">Switch off</button>' : ''}</div>`;
}
const title = () => q ? `“${q}”` : album === 'favs' ? 'Favorites' : album === 'videos' ? 'Videos' : album.startsWith('dir:') ? album.split('/').pop() : D.albums.find(a => a.id === album)?.name || 'Photos';
const seen = new IntersectionObserver(l => l.forEach(({ target: g, isIntersecting: y }) => { if (y && !g.firstChild) fill(g); else if (!y && g.firstChild && g.childElementCount > 150) g.replaceChildren(); }), { rootMargin: '900px' });
function cell(x, i) { return `<button class="p${sel.has(x[ID]) ? ' sel' : ''}" data-i="${i}" draggable="true" aria-label="${esc(name(x))}"><img loading="lazy" decoding="async" alt="" src="${th(x)}"><span class="ck">${ic('check')}</span><span class="b">${x[FAV] ? ic('heart') : ''}${x[KIND] === 'v' ? ic('play') : ''}</span></button>`; }
function fill(g) { const a = +g.dataset.a, b = +g.dataset.b; g.innerHTML = L().slice(a, b).map((x, i) => cell(x, a + i)).join(''); }
function draw(keep) {
  const v = $('#view'), top = v.scrollTop, l = L(), own = D.albums.some(a => a.id === album); seen.disconnect();
  $('#title').textContent = title(); $('#count').innerHTML = esc(plural(l.length, 'item')) + (own ? ' <button class="btn ghost small" data-a="rename">Rename</button><button class="btn ghost small" data-a="drop">Delete album…</button>' : '');
  const offer = q && !D.smart ? `<div class="group" style="margin:16px 0"><div class="item"><span class="lbl">Find pictures by what’s in them<small>“Dog on the beach”, “birthday cake”. It downloads ${fmtBytes(D.model.size)} once and then works without the internet. Nothing you search or have leaves this computer.</small></span><button class="btn primary" data-a="smart">Switch on</button></div></div>` :
    q && D.model.job ? `<p class="muted" style="margin:16px 2px">${D.model.job.state === 'error' ? `The download didn’t work: ${esc(D.model.job.error || '')} <button class="btn small" data-a="smart">Try again</button>` : `Getting ready to find pictures by what’s in them: ${Math.round(100 * D.model.job.done / D.model.job.total)}%`}</p>` : '';
  const parts = []; if (D.sorted === 'fit' || own) l.length && parts.push(['', 0, l.length]); else for (let i = 0; i < l.length;) { const m = month(l[i][T]); let j = i; while (j < l.length && month(l[j][T]) === m) j++; parts.push([m, i, j]); i = j; }
  v.innerHTML = offer + (parts.map(([m, a, b]) => `${m ? `<h2 class="mon">${m}<small>${b - a}</small></h2>` : '<div style="height:14px"></div>'}<div class="g" data-a="${a}" data-b="${b}"></div>`).join('') ||
    `<div class="empty">${ic('image')}<h2>${q ? 'Nothing found' : album ? 'Empty' : 'No pictures yet'}</h2><p class="muted">${q ? 'Try another word, a month like “August 2025”, or part of the name.' : album === 'favs' ? 'Press the heart on a picture you like.' : own ? 'Pick pictures and choose “Add to album”, or drag them here.' : 'Put pictures into the Pictures folder, or send them over from your phone.'}</p></div>`);
  size(); $$('.g', v).forEach(g => seen.observe(g)); if (keep) v.scrollTop = top; pickbar();
}
function size() { const s = +$('#size').value, w = $('#view').clientWidth - 36, n = Math.max(1, Math.floor((w + 4) / (s + 4))), c = (w - 4 * (n - 1)) / n; document.body.style.setProperty('--s', s + 'px'); $$('.g').forEach(g => { g.style.minHeight = Math.ceil((g.dataset.b - g.dataset.a) / n) * (c + 4) - 4 + 'px'; }); }
$('#size').value = localStorage.photoSize || 150; $('#size').oninput = e => { localStorage.photoSize = e.target.value; size(); }; addEventListener('resize', () => D && size());

// ---- picking several
function pickbar() {
  $('#pickbar')?.remove(); $('#view').classList.toggle('picking', sel.size > 0); if (!sel.size || at >= 0) return;
  const own = D.albums.some(a => a.id === album), fav = L().filter(x => sel.has(x[ID])).every(x => x[FAV]);
  document.body.insertAdjacentHTML('beforeend', `<div id="pickbar"><b>${sel.size} picked</b><button class="btn small" data-a="add">Add to album…</button>${own ? '<button class="btn small" data-a="out">Take out of album</button>' : ''}<button class="btn small" data-a="fav" data-v="${fav ? '' : 1}">${ic('heart')} ${fav ? 'Not a favorite' : 'Favorite'}</button><button class="btn small" data-a="trash">${ic('trash')} Trash</button><button class="btn ghost small" data-a="none">Done</button></div>`);
}
function pick(i, range) { const l = L(); if (range && last >= 0) for (let k = Math.min(i, last); k <= Math.max(i, last); k++) sel.add(l[k][ID]); else sel.has(l[i][ID]) ? sel.delete(l[i][ID]) : sel.add(l[i][ID]); last = i; $$('.p').forEach(p => p.classList.toggle('sel', sel.has(l[p.dataset.i][ID]))); pickbar(); }
function ask(h, html, yes, go) { const d = $('#dlg'); d.innerHTML = `<form method="dialog"><h2>${h}</h2>${html}<div class="foot"><span class="grow"></span><button class="btn" type="button">Cancel</button><button class="btn primary" value="y">${yes}</button></div></form>`; d.onclose = () => d.returnValue === 'y' && go(d); d.returnValue = ''; $('[type=button]', d).onclick = () => d.close(''); d.showModal(); $('[autofocus],input:not([type=radio])', d)?.focus(); }
const album_ = ids => ask('Add to an album', `<div class="form">${D.albums.map((a, i) => `<label style="grid-template-columns:20px 1fr"><input type="radio" name="al" value="${a.id}" ${i ? '' : 'checked autofocus'}> ${esc(a.name)}</label>`).join('')}<label style="grid-template-columns:20px 1fr"><input type="radio" name="al" value="" ${D.albums.length ? '' : 'checked'}> <input class="field" id="an" placeholder="New album" maxlength="60"></label></div>`, 'Add', d => {
  const a = $('[name=al]:checked', d)?.value, n = $('#an', d).value.trim(); (n || !a ? act('album-new', ids, { name: n }) : act('album-add', ids, { album: a })).then(() => { sel.clear(); toast('Added'); load(1); }).catch(() => {}); });
async function trash(ids) { await act('trash', ids); toast(ids.length > 1 ? `${ids.length} pictures are in the Trash` : 'It’s in the Trash'); sel.clear(); await load(1); }

// ---- one picture
function close() { at = -1; ed = null; info = null; clearInterval(slide); slide = 0; $('#see')?.remove(); $('#title').focus?.(); pickbar(); }
function show(i) {
  const x = L()[i]; if (!x) return close(); at = i; ed = null; let s = $('#see'); if (!s) { s = document.createElement('div'); s.id = 'see'; s.setAttribute('role', 'dialog'); document.body.append(s); } $('#pickbar')?.remove();
  const vid = x[KIND] === 'v', bt = (a, icon, t, on) => `<button class="btn icon" data-a="${a}" title="${t}" aria-label="${t}" ${on != null ? `aria-pressed="${!!on}"` : ''}>${ic(icon)}</button>`;
  s.innerHTML = `<div class="top">${bt('close', 'back', 'Back (Esc)')}<div class="t"><b>${new Date(x[T] * 1000).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</b><small>${new Date(x[T] * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })} · ${at + 1} of ${L().length}</small></div>${bt('fav1', 'heart', 'Favorite (F)', x[FAV])}${bt('info', 'info', 'About it (I)', info)}${bt('slide', 'play', 'Slideshow', slide)}${vid ? '' : `<button class="btn" data-a="edit">Edit</button>`}${bt('more', 'more', 'More')}${bt('trash1', 'trash', 'Put in the Trash (Delete)')}</div>
    <div style="flex:1;min-height:0;display:flex"><div id="stage" style="flex:1"><img alt="${esc(name(x))}" src="${th(x)}">${vid ? `<button class="play" data-a="open" aria-label="Play">${ic('play')}</button>` : ''}${at ? `<button class="nav" style="left:0" data-a="prev" aria-label="The one before">${ic('back')}</button>` : ''}${at < L().length - 1 ? `<button class="nav" style="right:0" data-a="next" aria-label="The next one"><span style="display:inline-block;transform:scaleX(-1)">${ic('back')}</span></button>` : ''}</div></div>`;
  if (!vid) { const im = new Image(), me = $('#stage>img'); im.onload = () => { if (L()[at]?.[ID] === x[ID] && me.isConnected) { me.src = im.src; if (im.naturalWidth < innerWidth / 2 && im.naturalHeight < innerHeight / 2) me.style.objectFit = 'scale-down'; } }; im.src = big(x); }
  const n = L()[i + 1]; if (n && n[KIND] !== 'v') setTimeout(() => { if (at === i) new Image().src = big(n); }, 400);
  if (info) about(x); zoom();
}
async function about(x) { const d = await api('photos/info?id=' + x[ID]).catch(() => null); $('#inf')?.remove(); if (d && L()[at] === x && info) $('#stage').insertAdjacentHTML('beforeend', `<div id="inf"><b>${esc(d.name)}</b><br>${x[W]} × ${x[H]} · ${fmtBytes(d.size)}${d.camera ? `<br>${esc(d.camera)}` : ''}<br><span class="muted">In ${esc(d.folder)}${d.albums.length ? `<br>Albums: ${d.albums.map(esc).join(', ')}` : ''}${x[EDIT] ? '<br>Edited. The original is kept.' : ''}</span></div>`); }
function zoom() {
  const s = $('#stage'), im = $('#stage>img'); if (!im) return; let z = 1, X = 0, Y = 0, d = null; const put = () => { im.style.transform = z > 1 ? `translate(${X}px,${Y}px) scale(${z})` : ''; im.style.cursor = z > 1 ? 'grab' : ''; };
  const to = (n, e) => { const r = s.getBoundingClientRect(), cx = e.clientX - r.left - r.width / 2, cy = e.clientY - r.top - r.height / 2; n = Math.max(1, Math.min(8, n)); X = cx - (cx - X) * n / z; Y = cy - (cy - Y) * n / z; z = n; if (z === 1) X = Y = 0; put(); };
  s.onwheel = e => { e.preventDefault(); if (e.ctrlKey || z > 1 || Math.abs(e.deltaY) > 30) to(z * Math.exp(-e.deltaY / 300), e); }; im.ondblclick = e => to(z > 1 ? 1 : 2.5, e); im.draggable = false;
  im.onpointerdown = e => { if (z > 1) { d = [e.clientX - X, e.clientY - Y]; im.setPointerCapture(e.pointerId); im.style.transition = 'none'; } }; im.onpointermove = e => { if (d) { X = e.clientX - d[0]; Y = e.clientY - d[1]; put(); } }; im.onpointerup = () => { d = null; im.style.transition = ''; };
}
function more(b) {
  const x = L()[at], m = $('#menu'); if (m) return m.remove(); const own = D.albums.some(a => a.id === album), r = b.getBoundingClientRect();
  const l = [['album1', 'Add to album…'], own && ['out1', 'Take out of this album'], x[KIND] !== 'v' && ['wall', 'Use as wallpaper'], ['open', x[KIND] === 'v' ? 'Play it' : 'Open in another app'], ['where', 'Show in Files'], x[EDIT] && ['revert', 'Back to the original…']].filter(Boolean);
  $('#see').insertAdjacentHTML('beforeend', `<div id="menu" style="position:absolute;z-index:50;top:${r.bottom + 6}px;right:${innerWidth - r.right}px;background:var(--win);border:1px solid var(--line);border-radius:14px;padding:6px;display:flex;flex-direction:column;min-width:200px">${l.map(([a, t]) => `<button class="btn ghost" style="justify-content:flex-start;background:none" data-a="${a}">${t}</button>`).join('')}</div>`);
}

// ---- editing
async function edit() {
  const x = L()[at], im = new Image(); clearInterval(slide); slide = 0; im.src = big(x); try { await im.decode(); } catch { return toast('This picture can’t be edited.'); }
  if (L()[at] !== x) return; ed = { x, im, e: FRESH(), mode: 'light', ratio: 0, busy: false }; const s = $('#see'), R = (k, t) => `<label><span>${t}<b data-o="${k}">0</b></span><input type="range" min="-100" max="100" value="0" data-e="${k}"></label>`;
  s.innerHTML = `<div class="top"><button class="btn" data-a="noedit">Cancel</button><div class="t"><div class="seg" role="group"><button data-m="light" aria-pressed="true">Light and color</button><button data-m="crop" aria-pressed="false">Crop and turn</button></div></div><button class="btn" data-a="fresh">Start over</button><button class="btn primary" data-a="save">Save</button></div>
    <div style="flex:1;min-height:0;display:flex"><div id="stage" style="flex:1"></div><div id="ed">
      <div data-p="light" style="display:contents"><button class="btn" data-a="auto">${ic('sparkle')} Make it better</button>${R('light', 'Light')}${R('contrast', 'Contrast')}${R('color', 'Color')}${R('warm', 'Warmth')}<button class="btn" data-a="bw" aria-pressed="false">Black and white</button><button class="btn" data-a="before">Hold to see before</button></div>
      <div data-p="crop" style="display:none"><div class="r"><button class="btn" data-a="left">Turn left</button><button class="btn" data-a="right">Turn right</button><button class="btn" data-a="flip">Mirror</button></div><label><span>Straighten<b data-o="tilt">0</b></span><input type="range" min="-15" max="15" step="0.5" value="0" data-e="tilt"></label><span class="muted small">Shape</span><div class="r">${[[0, 'Free'], [-1, 'As it is'], [1, 'Square'], [4 / 3, '4:3'], [3 / 2, '3:2'], [16 / 9, '16:9'], [3 / 4, '3:4'], [9 / 16, '9:16']].map(([r, t]) => `<button class="btn small" data-r="${r}" aria-pressed="${!r}">${t}</button>`).join('')}</div></div>
      <p class="muted small" style="margin:auto 0 0">The original is kept. You can go back to it any time.</p></div></div>`; paint();
}
function paint(plain) {
  if (!ed) return; const st = $('#stage'), r = st.getBoundingClientRect(), crop = ed.mode === 'crop', e = plain ? FRESH() : ed.e, pad = crop ? 50 : 24, dpr = devicePixelRatio || 1;
  let c = shape(ed.im, e, 1600); if (!crop) c = cut(c, e.crop); const k = Math.min((r.width - pad) / c.width, (r.height - pad) / c.height); colors(c, e); c.style.width = c.width * k + 'px'; c.style.height = c.height * k + 'px';
  st.replaceChildren(c); if (crop) { const b = document.createElement('div'), w = c.width * k, h = c.height * k, [x, y, cw, ch] = e.crop; b.className = 'crop'; b.innerHTML = ['nw', 'ne', 'sw', 'se'].map(i => `<i data-h="${i}"></i>`).join(''); b.style.cssText = `left:${(r.width - w) / 2 + x * w}px;top:${(r.height - h) / 2 + y * h}px;width:${cw * w}px;height:${ch * h}px`; st.append(b); drag(b, w, h); }
  $$('[data-o]').forEach(o => { o.textContent = ed.e[o.dataset.o] || 0; }); $$('[data-e]').forEach(i => { i.value = ed.e[i.dataset.e]; }); $('[data-a=bw]').setAttribute('aria-pressed', ed.e.bw); void dpr;
}
const real = () => { const c = ed.im, s = ed.e.turn % 2; return s ? c.naturalHeight / c.naturalWidth : c.naturalWidth / c.naturalHeight; };       // width : height of the picture as it lies now
function fit(ratio) { const a = real(), r = ratio === -1 ? a : ratio; ed.ratio = ratio; if (r) { const w = Math.min(1, r / a), h = Math.min(1, a / r); ed.e.crop = [(1 - w) / 2, (1 - h) / 2, w, h]; } }
function drag(b, w, h) {
  b.onpointerdown = ev => {
    const hd = ev.target.dataset.h, [x, y, cw, ch] = ed.e.crop, X = ev.clientX, Y = ev.clientY, lim = (v, a, z) => Math.max(a, Math.min(z, v)), m = .04, r = ed.ratio === -1 ? real() : ed.ratio; b.setPointerCapture(ev.pointerId);
    b.onpointermove = e => {
      const dx = (e.clientX - X) / w, dy = (e.clientY - Y) / h; let n;
      if (!hd) n = [lim(x + dx, 0, 1 - cw), lim(y + dy, 0, 1 - ch), cw, ch];
      else { const L_ = hd[1] === 'w', U = hd[0] === 'n', fx = L_ ? x + cw : x, fy = U ? y + ch : y; let nw = lim(L_ ? cw - dx : cw + dx, m, L_ ? fx : 1 - fx), nh = lim(U ? ch - dy : ch + dy, m, U ? fy : 1 - fy); if (r) { const k = real() / r; nh = nw * k; const mh = U ? fy : 1 - fy; if (nh > mh) { nh = mh; nw = nh / k; } } n = [L_ ? fx - nw : fx, U ? fy - nh : fy, nw, nh]; }
      ed.e.crop = n; const pr = $('#stage').getBoundingClientRect(); b.style.cssText = `left:${(pr.width - w) / 2 + n[0] * w}px;top:${(pr.height - h) / 2 + n[1] * h}px;width:${n[2] * w}px;height:${n[3] * h}px`;
    };
    b.onpointerup = () => { b.onpointermove = null; };
  };
}
async function save() {
  if (ed.busy) return; if (same(ed.e, FRESH())) return show(at); ed.busy = true; const b = $('[data-a=save]'); b.disabled = true; b.innerHTML = '<span class="spin"></span>'; await new Promise(r => setTimeout(r, 30));
  const { x } = ed, png = /\.png$/i.test(x[PATH]), c = whole(ed.im, ed.e), blob = await new Promise(r => c.toBlob(r, png ? 'image/png' : 'image/jpeg', .93));
  try { const u = await fetch(`/api/upload/photo?id=${x[ID]}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: blob }), r = await u.json(); if (!u.ok) throw Error(r.error); ed = null; await load(1); const i = L().findIndex(y => y[ID] === r.id); show(i < 0 ? at : i); toast(r.path === x[PATH] ? 'Saved. The original is kept.' : `Saved next to it as ${r.path.split('/').pop()}`); }
  catch (e) { toast(e.message); if (ed) { ed.busy = false; b.disabled = false; b.textContent = 'Save'; } }
}

// ---- what the buttons do
const A = {
  close, prev: () => show(at - 1), next: () => show(at + 1), edit, save, noedit: () => show(at), more,
  none: () => { sel.clear(); $$('.p.sel').forEach(p => p.classList.remove('sel')); pickbar(); }, trash: () => trash([...sel]), trash1: () => trash([L()[at][ID]]),
  add: () => album_([...sel]), album1: () => album_([L()[at][ID]]), out: () => act('album-out', sel, { album }).then(() => { sel.clear(); load(1); }), out1: () => act('album-out', [L()[at][ID]], { album }).then(() => load(1)),
  fav: b => act('fav', sel, { on: !!b.dataset.v }).then(() => { sel.clear(); load(1); }), fav1: () => { const x = L()[at]; act('fav', [x[ID]], { on: !x[FAV] }).then(() => { x[FAV] = x[FAV] ? 0 : 1; show(at); load(1); }); },
  info: () => { info = !info; $('#inf')?.remove(); $('[data-a=info]').setAttribute('aria-pressed', info); if (info) about(L()[at]); },
  slide: () => { if (slide) { clearInterval(slide); slide = 0; return show(at); } slide = setInterval(() => show(at < L().length - 1 ? at + 1 : 0), 4000); show(at); },
  wall: () => act('wallpaper', [L()[at][ID]]).then(() => toast('It’s your wallpaper now')), open: () => act('open', [L()[at][ID]]), where: () => act('show', [L()[at][ID]]),
  revert: () => ask('Back to the original?', '<p>Your edits of this picture are gone then.</p>', 'Back to the original', () => act('revert', [L()[at][ID]]).then(() => load(1))),
  new: () => ask('New album', '<input class="field" id="an" placeholder="Name" maxlength="60" style="width:100%">', 'Make it', d => act('album-new', sel, { name: $('#an', d).value }).then(r => { album = r.album; sel.clear(); load(); })),
  rename: () => ask('Rename the album', `<input class="field" id="an" maxlength="60" style="width:100%" value="${esc(title())}">`, 'Rename', d => act('album-name', [], { album, name: $('#an', d).value }).then(() => load(1))),
  drop: () => ask('Delete this album?', '<p>The pictures in it stay.</p>', 'Delete album', () => act('album-delete', [], { album }).then(() => { album = ''; load(); })),
  smart: () => act('smart', [], { on: true }).then(() => load(1)),
  unsmart: () => act('smart', [], { on: false }).then(() => load(1)),
  auto: () => { Object.assign(ed.e, auto(ed.im)); paint(); }, bw: () => { ed.e.bw = !ed.e.bw; paint(); }, fresh: () => { ed.e = FRESH(); ed.ratio = 0; $$('[data-r]').forEach(b => b.setAttribute('aria-pressed', b.dataset.r === '0')); paint(); },
  left: () => turn(3), right: () => turn(1), flip: () => { ed.e.flip = !ed.e.flip; ed.e.crop[0] = 1 - ed.e.crop[0] - ed.e.crop[2]; paint(); }, before: () => {},
};
function turn(n) { const e = ed.e, [x, y, w, h] = e.crop; e.turn = (e.turn + n) % 4; e.crop = n === 1 ? [1 - y - h, x, h, w] : [y, 1 - x - w, h, w]; if (ed.ratio > 0) fit(ed.ratio); paint(); }
document.addEventListener('click', e => {
  const b = e.target.closest('button'), m = $('#menu'); if (m && !e.target.closest('[data-a=more]')) m.remove(); if (!b || b.closest('dialog')) return; const s = b.dataset;
  if (s.a) A[s.a]?.(b); else if (s.al != null) { album = s.al; q = $('#find').value = ''; sel.clear(); load(); } else if (s.m) { ed.mode = s.m; $$('[data-m]').forEach(x => x.setAttribute('aria-pressed', x === b)); $$('[data-p]').forEach(p => { p.style.display = p.dataset.p === s.m ? 'contents' : 'none'; }); paint(); }
  else if (s.r != null) { fit(+s.r); $$('[data-r]').forEach(x => x.setAttribute('aria-pressed', x === b)); paint(); } else if (s.i != null) { const i = +s.i; if (e.target.closest('.ck') || e.ctrlKey || e.shiftKey || sel.size) pick(i, e.shiftKey); else show(i); }
});
document.addEventListener('pointerdown', e => { if (e.target.closest('[data-a=before]')) { paint(true); addEventListener('pointerup', () => paint(), { once: true }); } });
let pq = 0; document.addEventListener('input', e => { const k = e.target.dataset?.e; if (k && ed) { ed.e[k] = +e.target.value; cancelAnimationFrame(pq); pq = requestAnimationFrame(() => paint()); } });
let ft = 0; $('#find').oninput = () => { clearTimeout(ft); ft = setTimeout(() => { q = $('#find').value.trim(); load(); }, 350); };
document.addEventListener('keydown', e => {
  if ($('#dlg').open || e.target.matches('input:not([type=range])')) return; const k = e.key;
  if (ed) { if (k === 'Escape') show(at); else if (k === 'Enter') save(); return; }
  if (at >= 0) { const f = { Escape: close, ArrowLeft: () => at && show(at - 1), ArrowRight: () => at < L().length - 1 && show(at + 1), ' ': () => A.slide(), Delete: A.trash1, f: A.fav1, i: A.info, e: () => L()[at][KIND] !== 'v' && edit() }[k]; if (f) { e.preventDefault(); f(); } return; }
  if (k === 'Escape' && sel.size) A.none(); else if (k === 'Delete' && sel.size) trash([...sel]); else if (k === 'a' && e.ctrlKey) { e.preventDefault(); L().forEach(x => sel.add(x[ID])); $$('.p').forEach(p => p.classList.add('sel')); pickbar(); } else if ((k === 'f' && e.ctrlKey) || k === '/') { e.preventDefault(); $('#find').focus(); }
  else if (k.startsWith('Arrow') && document.activeElement?.matches('.p')) { const c = document.activeElement, n = getComputedStyle(c.parentElement).gridTemplateColumns.split(' ').length, t = $(`.p[data-i="${+c.dataset.i + { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -n, ArrowDown: n }[k]}"]`); if (t) { e.preventDefault(); t.focus(); } }
});
document.addEventListener('dragstart', e => { const p = e.target.closest?.('.p'); if (p) { const x = L()[p.dataset.i][ID]; e.dataTransfer.setData('text/x-photos', JSON.stringify(sel.has(x) ? [...sel] : [x])); } });
document.addEventListener('dragover', e => { const s = e.target.closest?.('[data-drop]'); $$('.drop').forEach(x => x.classList.remove('drop')); if (s) { e.preventDefault(); s.classList.add('drop'); } });
document.addEventListener('drop', e => { const s = e.target.closest?.('[data-drop]'), d = e.dataTransfer.getData('text/x-photos'); $$('.drop').forEach(x => x.classList.remove('drop')); if (s && d) { e.preventDefault(); act('album-add', JSON.parse(d), { album: s.dataset.al }).then(() => { toast('Added'); load(1); }); } });
let lt = 0; const later = ms => { clearTimeout(lt); lt = setTimeout(() => !ed && load(1), ms); };
on('photos', d => { if (D) { D.state = d.state; drawSide(); } if (!d.state.running || (d.state.what === 'look' && d.state.done % 48 === 0)) later(300); }); on('photos-book', () => at < 0 && later(200)); on('model', d => d.id === 'photos' && q && later(600));
load(); api('photos', { action: 'rescan' }).catch(() => {}); host({ type: 'ready', title: 'Photos' }); void upload;
