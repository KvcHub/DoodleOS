// Phone: the phone that's connected, on this computer (Doodle Phone Connect in its browser).
// Pages: #home, #notes, #messages, #photos, #files, #screen. Connecting a phone and the switches are in Settings › Phone.
import { $, $$, api, on, ic, esc, fmtBytes, followLook, host } from '../../ui/kit.js';
followLook();

const main = $('#main');
const PAGES = [['home', 'phone', 'Overview'], ['notes', 'bell', 'Notifications'], ['messages', 'user', 'Messages'], ['photos', 'image', 'Photos'], ['files', 'folder', 'Files'], ['screen', 'display', 'Screen']];
// An iPhone says what it can do, because Apple doesn't let apps do the rest. Android phones can do all of it.
const NEEDS = { notes: 'notifications', messages: 'sms.threads', photos: 'photos', files: 'files.list', screen: 'screen.start' };
const can = (p, k) => !p?.asks || !k || p.asks.includes(k);
let st = { phones: [], files: [], set: {} }, id = null, page = 'home', turn = 0;
let th = [], cur = null, msgs = [], draft = '', pics = [], dir = { path: '', items: [] }, live = 0, answering = null;

const P = () => st.phones.find(p => p.id === id) || st.phones.find(p => p.on) || st.phones[0];
const ask = (what, b = {}) => api('phone/ask', { what, id: P()?.id, ...b });
const act = (action, b = {}) => api('sys/phone', { action, id: P()?.id, ...b });
const toast = t => { $('.toast')?.remove(); const d = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); d.setAttribute('role', 'status'); document.body.append(d); setTimeout(() => d.remove(), 4500); };
const err = e => toast(e.message || String(e));
const when = t => { if (!t) return ''; const d = new Date(t * 1000), s = (Date.now() - d) / 1000; return s < 60 ? 'now' : s < 72000 && d.getDate() === new Date().getDate() ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : s < 6 * 86400 ? d.toLocaleDateString([], { weekday: 'short' }) : d.toLocaleDateString([], { day: 'numeric', month: 'short' }); };
const empty = (i, t, s, b = '') => `<div class="empty">${ic(i)}<h2>${t}</h2><p>${s}</p>${b}</div>`;
const spin = '<div class="empty"><span class="spin"></span></div>';

function side() {
  const p = P();
  $('#who').innerHTML = p ? `<div class="who"><span class="sq">${ic('phone')}</span><div style="min-width:0"><b>${esc(p.name)}</b><small>${p.on ? p.battery ? `${p.battery.charge}%${p.battery.charging ? ', charging' : ''}` : 'Connected' : 'Not here'}</small>${st.phones.length > 1 ? `<select class="field sm" id="which" aria-label="Phone">${st.phones.map(q => `<option value="${esc(q.id)}" ${q === p ? 'selected' : ''}>${esc(q.name)}</option>`).join('')}</select>` : ''}</div></div>` : '';
  $('#nav').innerHTML = PAGES.filter(([k]) => p ? can(p, NEEDS[k]) : k === 'home').map(([k, i, t]) => `<button data-p="${k}" ${k === page ? 'aria-current="page"' : ''} aria-label="${t}">${ic(i)}<span>${t}</span>${k === 'notes' && p?.notes.length ? `<i>${p.notes.length}</i>` : ''}</button>`).join('');
}

const file = f => `<div class="item"><span class="lbl"><b>${esc(f.name)}</b><small>${f.state === 'error' ? esc(f.error) : f.state === 'done' ? (f.way === 'in' ? 'Arrived' : 'On the phone') : f.state === 'waiting' ? 'Waiting…' : `${f.way === 'in' ? 'Arriving' : 'Sending'}, ${f.pct}%`}</small></span>${f.state === 'done' && f.way === 'in' ? `<button class="btn" data-open="${esc(f.path)}">Open</button>` : ''}</div>`;
const note = n => `<div class="item">${n.icon ? `<img src="/api/phone/icon?h=${esc(n.icon)}" alt="" width="32" height="32" style="border-radius:9px">` : `<span class="sq">${ic('bell')}</span>`}<span class="lbl"><b>${esc(n.title || n.app)}</b><small style="white-space:pre-wrap">${esc(n.text)}</small><small>${esc(n.app)} · ${when(n.at)}${n.answered ? ` · You: ${esc(n.answered.slice(0, 80))}` : ''}</small></span>
  ${n.actions.map(a => `<button class="btn ghost" data-do="${esc(n.id)}" data-name="${esc(a)}">${esc(a)}</button>`).join('')}${n.reply ? `<button class="btn" data-ans="${esc(n.id)}">${answering === n.id ? 'Cancel' : 'Answer'}</button>` : ''}${n.clear ? `<button class="btn icon" data-gone="${esc(n.id)}" aria-label="Dismiss on both" title="Dismiss on both">${ic('x')}</button>` : ''}</div>${answering === n.id ? `<div class="item"><input class="field grow" id="ans" maxlength="4000" placeholder="Your answer"><button class="btn primary" data-send="${esc(n.id)}">Send</button></div>` : ''}`;

const DRAW = {
  home: p => { const i = p.info || {}, f = st.files.filter(f => f.state !== 'error' || Date.now() / 1000 - f.at < 600);
    const facts = [i.network && ['Network', i.network + (i.wifi ? ` · ${i.wifi}` : '')], i.size && ['Storage', `${fmtBytes(i.free)} free of ${fmtBytes(i.size)}`], i.alarm && i.alarm * 1000 > Date.now() && ['Next alarm', new Date(i.alarm * 1000).toLocaleString([], { weekday: 'long', hour: 'numeric', minute: '2-digit' })]].filter(Boolean);
    return `<h1>${esc(p.name)}</h1><div class="do"><button data-a="send">${ic('file')}Send files</button><button data-a="clipboard">${ic('clip')}Send clipboard</button><button data-a="ring">${ic('bell')}Ring it</button>${can(p, 'photo.take') ? `<button data-a="snap">${ic('camera')}Take a photo</button>` : ''}${can(p, 'call.dial') ? `<button data-a="dial">${ic('phone')}Call a number</button>` : ''}${can(p, 'torch') ? `<button data-a="torch" aria-pressed="${!!i.torch}">${ic('sun')}Torch</button>` : ''}${can(p, 'quiet') ? `<button data-a="quiet" aria-pressed="${!!i.quiet}">${ic('moon')}Do not disturb</button>` : ''}</div>
      ${i.volume != null ? `<h2>Sound</h2><div class="group"><label class="item"><span class="lbl">The phone’s volume</span><input type="range" id="vol" min="0" max="100" value="${+i.volume}" style="--p:${+i.volume}%;width:220px"></label></div>` : ''}
      ${f.length ? `<h2>Files</h2><div class="group">${f.map(file).join('')}</div>` : ''}${facts.length ? `<h2>About it</h2><div class="group">${facts.map(([t, v]) => `<div class="item"><span class="lbl">${t}</span><span class="muted">${esc(v)}</span></div>`).join('')}</div>` : ''}`; },
  notes: p => !st.set.notifications ? empty('belloff', 'Notifications are off', 'Turn them on in Settings › Phone.') : p.notes.length ? `<div class="row" style="margin-bottom:14px"><h1 class="grow">Notifications</h1><button class="btn" data-gone="">Dismiss all</button></div><div class="group">${p.notes.map(note).join('')}</div>` : empty('bell', 'All quiet', 'What arrives on the phone shows up here.'),
  messages: () => `<div class="msgs"><div class="tl"><button class="btn" style="width:100%;margin-bottom:8px" data-new>New message</button>${th.map(t => `<button class="t" data-t="${esc(t.id)}" aria-current="${cur?.id === t.id}"><b><span>${esc(t.name || t.number)}</span><small>${when(t.at)}</small></b><small class="${t.unread ? 'new' : ''}">${esc(t.text)}</small></button>`).join('') || '<p class="muted small" style="padding:10px">No messages.</p>'}</div>
    <div class="conv">${cur ? `<header>${cur.id ? `<b class="grow">${esc(cur.name || cur.number)}</b><small class="muted">${esc(cur.name ? cur.number : '')}</small>${cur.number ? `<button class="btn icon" data-dial="${esc(cur.number)}" aria-label="Call" title="Call">${ic('phone')}</button>` : ''}` : `<input class="field grow" id="to" placeholder="Name or number" value="${esc(cur.number || '')}" list="people" autocomplete="off"><datalist id="people"></datalist>`}</header><div class="bubbles">${msgs.map(m => `<div class="bub${m.me ? ' me' : ''}">${esc(m.text)}<small>${when(m.at)}</small></div>`).join('')}</div><div class="write"><textarea class="field" id="txt" rows="1" maxlength="2000" placeholder="Text message" aria-label="Text message">${esc(draft)}</textarea><button class="btn primary" data-go>Send</button></div>` : empty('user', 'Text messages', 'Pick one on the left. They’re sent by your phone, from your number.')}</div></div>`,
  photos: () => `<h1>Photos</h1>${pics.length ? `<div class="ph">${pics.map(x => `<button data-photo="${esc(x.id)}" title="${esc(x.name)}" aria-label="Copy ${esc(x.name)} here">${x.thumb ? `<img src="data:image/jpeg;base64,${x.thumb}" alt="">` : ''}${x.video ? '<span>Video</span>' : ''}</button>`).join('')}</div><p style="text-align:center;margin:18px"><button class="btn" data-more>Older photos</button></p>` : empty('image', 'No photos', 'The newest photos on the phone show up here.')}`,
  files: () => `<h1>Files</h1><div class="crumb">${dir.up != null ? `<button class="btn" data-dir="${esc(dir.up)}">${ic('back')} Back</button>` : ''}<b>${esc(dir.path || 'The phone’s folders')}</b></div>${dir.items.length ? `<div class="group">${dir.items.map(f => `<div class="item"><span class="sq">${ic(f.folder ? 'folder' : 'file')}</span><span class="lbl">${esc(f.name)}<small>${f.folder ? '' : fmtBytes(f.size)}${f.at ? `${f.folder ? '' : ' · '}${when(f.at)}` : ''}</small></span>${f.folder ? `<button class="btn" data-dir="${esc(f.path)}">Open</button>` : `<button class="btn" data-get="${esc(f.path)}">Copy here</button>`}</div>`).join('')}</div>` : '<p class="muted">Nothing in here.</p>'}`,
  screen: p => `<div class="row"><h1 class="grow">Screen</h1>${p.screen ? '<button class="btn" data-mir="0">Stop</button>' : '<button class="btn primary" data-mir="1">Show the phone’s screen</button>'}</div><div class="mir">${p.screen ? '<img id="pic" alt="The phone’s screen">' : empty('display', 'See the phone here', 'The phone asks you first, each time. To look only: you use it on the phone itself.')}</div>`,
};
function draw() {
  const p = P(); side();
  if (!p || !p.on) { main.innerHTML = p ? empty('phone', `${esc(p.name)} isn’t here`, st.set.on ? 'Open Doodle Connect on the phone, and it connects by itself.' : 'The phone link is switched off.', '<button class="btn" data-set>Phone settings</button>') : empty('phone', 'Connect your phone', 'Files, clipboard, music, a trackpad and your AI. You only scan one code.', '<button class="btn primary" data-set>Connect a phone</button>'); return; }
  const a = document.activeElement?.id, v = a === 'ans' || a === 'to' ? document.activeElement.value : null, y = main.scrollTop, b = $('.bubbles'), low = !b || b.scrollHeight - b.scrollTop - b.clientHeight < 60, by = b?.scrollTop;
  main.innerHTML = DRAW[page](p); main.scrollTop = y;
  if (a && $('#' + a)) { const e = $('#' + a); if (v != null) e.value = v; e.focus(); if (e.setSelectionRange && e.type !== 'range') e.setSelectionRange(e.value.length, e.value.length); }
  const c = $('.bubbles'); if (c) c.scrollTop = low ? c.scrollHeight : by;
  if (page === 'screen' && p.screen) look(p.id);
}
// Pictures come one after the other: the next one is asked for when the last one is there.
async function look(i) {
  const me = ++live; let n = 0;
  while (me === live && page === 'screen' && P()?.screen) {
    const r = await fetch(`/api/phone/frame?id=${encodeURIComponent(i)}&n=${n}`).catch(() => null);
    if (me !== live) return;
    if (!r?.ok) { await new Promise(f => setTimeout(f, 300)); continue; }
    n = +(r.headers.get('X-Number') || n + 1);
    const u = URL.createObjectURL(await r.blob()), im = $('#pic'); if (!im) return URL.revokeObjectURL(u);
    await new Promise(f => { im.onload = im.onerror = f; im.src = u; }); URL.revokeObjectURL(u);
  }
}
async function open(k) {
  if (!can(P(), NEEDS[k])) k = 'home';
  page = k; const me = ++turn; live++; answering = null;
  history.replaceState(null, '', '#' + k);
  if (!P()?.on) return draw();
  const load = { messages: async () => { th = (await ask('threads')).threads; }, photos: async () => { pics = (await ask('photos')).photos; }, files: async () => { dir = await ask('folder', { path: dir.path }); } }[k];
  if (load) { side(); main.innerHTML = spin; try { await load(); } catch (e) { if (me === turn) main.innerHTML = empty('info', 'That didn’t work', esc(e.message), `<button class="btn" data-p="${k}">Try again</button>`); return; } }
  if (me === turn) draw();
}
async function talk(t) { cur = t; msgs = []; draft = ''; draw(); if (t.id) { const m = (await ask('messages', { thread: t.id })).messages; if (cur === t) { msgs = m; t.unread = 0; draw(); } } $(t.id ? '#txt' : '#to')?.focus(); }
async function sendText() {
  const text = $('#txt').value.trim(); let to = cur.number;
  if (!cur.id) { const v = $('#to').value.trim(); to = people.find(c => c.name === v || `${c.name} (${c.number})` === v)?.number || v; }
  if (!text) return;
  await ask('text', { to, text });
  draft = ''; msgs = [...msgs, { me: true, text, at: Date.now() / 1000 }];
  th = (await ask('threads').catch(() => ({ threads: th }))).threads;
  cur = th.find(t => t.id === cur.id || (!cur.id && t.number.replace(/\D/g, '').endsWith(to.replace(/\D/g, '').slice(-8)))) || { ...cur, number: to }; draw();
}
let people = [];
const dial = to => { if (to && confirm(`Call ${to} with the phone?`)) ask('call', { how: 'dial', to }).then(() => toast('Calling. Pick up the phone to talk.')).catch(err); };

document.addEventListener('click', e => {
  const b = e.target.closest('button'), d = b?.dataset; if (!d) return;
  const i = P()?.info || {};
  if (b.id === 'set' || 'set' in d) return api('act', { act: { type: 'settings', pane: 'phone' } }).catch(err);
  if (d.p) return open(d.p);
  if (d.a) return ({ send: () => act('send').catch(e => /No file picked/.test(e.message) || err(e)), clipboard: () => act('clipboard').then(() => toast('It’s on the phone’s clipboard.')).catch(err), ring: () => act('ring').catch(err), snap: () => ask('snap').then(() => toast('Take the photo with the phone. It lands in Downloads.')).catch(err),
    dial: () => dial(prompt('Which number?')), torch: () => ask('switch', { key: 'torch', value: !i.torch }).catch(err), quiet: () => ask('switch', { key: 'quiet', value: !i.quiet }).catch(err) })[d.a]();
  if (d.open) return api('open', { path: d.open }).catch(err);
  if (d.ans) { answering = answering === d.ans ? null : d.ans; draw(); return $('#ans')?.focus(); }
  if (d.send) { const text = $('#ans').value; answering = null; return act('reply', { note: d.send, text }).catch(err); }
  if (d.do) return act('do', { note: d.do, name: d.name }).catch(err);
  if ('gone' in d) return act('dismiss', d.gone ? { note: d.gone } : {}).catch(err);
  if ('new' in d) return talk({ id: '', number: '' });
  if (d.t) return talk(th.find(t => t.id === d.t)).catch(err);
  if ('go' in d) { b.disabled = true; return sendText().catch(x => { err(x); b.disabled = false; }); }
  if (d.dial) return dial(d.dial);
  if (d.photo) { b.classList.add('ok'); return ask('get', { photo: d.photo }).catch(x => { b.classList.remove('ok'); err(x); }); }
  if ('more' in d) { b.disabled = true; return ask('photos', { before: pics.at(-1).at }).then(r => { const s = new Set(pics.map(x => x.id)), l = r.photos.filter(x => !s.has(x.id)); pics = [...pics, ...l]; draw(); if (!l.length) toast('Those are all of them.'); }).catch(err); }
  if (d.dir != null) return ask('folder', { path: d.dir }).then(r => { dir = r; draw(); main.scrollTop = 0; }).catch(err);
  if (d.get) return ask('get', { path: d.get }).then(() => toast('It’s on its way to Downloads.')).catch(err);
  if (d.mir) { b.disabled = true; if (d.mir === '1') toast('Say yes on the phone.'); return ask('mirror', { on: d.mir === '1' }).catch(err).finally(() => { b.disabled = false; }); }
});
document.addEventListener('keydown', e => { if (e.isComposing || e.key !== 'Enter' || e.shiftKey) return; if (e.target.id === 'txt') { e.preventDefault(); $('[data-go]').click(); } if (e.target.id === 'ans') $('[data-send]').click(); });
let pt;
document.addEventListener('input', e => {
  if (e.target.id === 'txt') draft = e.target.value;
  if (e.target.id === 'vol') e.target.style.setProperty('--p', e.target.value + '%');
  if (e.target.id === 'to') { clearTimeout(pt); const q = e.target.value.trim(); pt = setTimeout(() => q.length > 1 && ask('contacts', { q }).then(r => { people = r.contacts; const l = $('#people'); if (l) l.innerHTML = people.map(c => `<option value="${esc(`${c.name} (${c.number})`)}">`).join(''); }).catch(() => {}), 250); }
});
document.addEventListener('change', e => { if (e.target.id === 'vol') ask('switch', { key: 'volume', value: +e.target.value }).catch(err); if (e.target.id === 'which') { id = e.target.value; th = []; cur = null; pics = []; dir = { path: '', items: [] }; open(page); } });

on('phone', d => { const was = P()?.on; st = d.phone; if (P()?.on !== was) open(page); else if (['home', 'notes'].includes(page)) draw(); else { side(); if (page === 'screen' && !!P()?.screen !== !!$('#pic')) draw(); } });
on('phone-sms', d => { if (page !== 'messages' || d.id !== P()?.id) return; ask('threads').then(r => { th = r.threads; const t = cur && th.find(t => t.id === cur.id); if (t) { cur = t; if (t.id === d.thread || !d.thread) return ask('messages', { thread: t.id }).then(m => { msgs = m.messages; draw(); }); } draw(); }).catch(() => {}); });
addEventListener('hashchange', () => { const h = location.hash.slice(1); if (PAGES.some(([k]) => k === h) && h !== page) open(h); });
api('sys/phone').then(s => { st = s; const h = location.hash.slice(1); open(PAGES.some(([k]) => k === h) ? h : 'home'); }).catch(e => { main.innerHTML = empty('info', 'That didn’t work', esc(e.message)); });
host({ type: 'ready', title: 'Phone' });
