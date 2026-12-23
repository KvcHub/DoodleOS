// Family on the web: sign in with the Doodle Account, see every child's computer, change anything. The letters are locked
// with each computer's own key (from the account's locked list), so the server only passes them along.
import { $, esc, api, signedIn, signInBox, signOut, ring, saveRing, ago } from '/account.js';
import { derivePairingKeys, sealJson, unsealJson, fromB64, toB64 } from '/crypto.js';

const DAYS = [['mon', 'Mon'], ['tue', 'Tue'], ['wed', 'Wed'], ['thu', 'Thu'], ['fri', 'Fri'], ['sat', 'Sat'], ['sun', 'Sun']];
const STEPS = [null, 0, 15, 30, 45, 60, 90, 120, 150, 180, 240, 300, 360, 480];
const LETTERS = 'ABCDEFGHJKMNPQRSTVWXYZ23456789';
const hm = m => m == null ? '' : m < 60 ? `${Math.round(m)} min` : `${Math.floor(m / 60)} h${Math.round(m % 60) ? ` ${Math.round(m % 60)} min` : ''}`;
const AWAKE = 16 * 60;
let R = null, kids = [], open = history.state?.box || null, code = '', said = '', timer = 0;

async function load() {
  R = await ring();
  const old = Object.fromEntries(kids.map(k => [k.box, k]));
  kids = await Promise.all(R.boxes.map(async b => {
    const k = old[b.box] || { box: b.box, key: fromB64(b.key), made: b.made, after: 0, state: null, at: 0 };
    try {
      const l = (await api('GET', `/box/${b.box}/child?after=${k.after}`)).letters;
      for (const x of l) {
        k.after = Math.max(k.after, x.n);
        try { const d = await unsealJson(k.key, 'child', x.data); if (d.at >= k.at) { k.at = d.at; k.state = d.state; } } catch {}
      }
    } catch (e) { if (/isn’t connected/.test(e.message)) k.gone = true; }
    return k;
  }));
}

const awake = k => Date.now() / 1000 - k.at < AWAKE;
const status = k => {
  const s = k.state, g = s.cfg;
  if (g.paused) return 'Paused';
  if (!g.on) return 'No limits';
  if (s.left == null) return `${hm(s.used) || '0 min'} today`;
  if (s.left <= 0) return s.why === 'bed' ? 'Bedtime' : 'Time’s up for today';
  return `${hm(s.left)} left today`;
};
const where = k => awake(k) ? `On now · ${esc(k.state.computer)}` : `Asleep or off · seen ${ago(k.at)}`;

async function send(k, d, ok) {
  said = 'Sending…'; draw();
  try {
    await api('POST', `/box/${k.box}/parent`, { data: await sealJson(k.key, 'parent', { at: Date.now() / 1000, ...d }) });
    said = ok || (awake(k) ? 'Done. It changes in a moment.' : 'Saved. It changes as soon as the computer wakes up.');
  } catch (e) { said = e.message; }
  draw();
}
function patch(k, p, ok) {
  const g = k.state.cfg;
  for (const [a, b] of Object.entries(p)) g[a] = typeof b === 'object' && b && !Array.isArray(b) ? { ...g[a], ...b } : b;
  return send(k, { do: 'set', patch: p }, ok);
}

async function addComputer() {
  said = 'Making a code…'; draw();
  try {
    const c = Array.from(crypto.getRandomValues(new Uint32Array(20)), n => LETTERS[n % LETTERS.length]).join('');
    const { channelId, rawKey } = await derivePairingKeys(c, 'doodle-family');
    await api('POST', '/box', { id: channelId });
    const r = await ring();
    r.boxes.push({ box: channelId, key: toB64(rawKey), made: Math.floor(Date.now() / 1000) });
    await saveRing(r);
    code = c.match(/.{4}/g).join('-'); said = '';
    await load();
  } catch (e) { said = e.message; }
  draw();
}

async function remove(k) {
  if (k.state && !confirm(`Take ${k.state.name}’s computer off your list? Its limits stay as they are.`)) return;
  try {
    await send(k, { do: 'leave' }, ' ');
    await api('DELETE', `/box/${k.box}`);
    const r = await ring();
    r.boxes = r.boxes.filter(b => b.box !== k.box); r.gone = [...new Set([...(r.gone || []), k.box])].slice(-200);
    await saveRing(r);
    open = null; history.replaceState(null, ''); said = 'Removed.'; await load();
  } catch (e) { said = e.message; }
  draw();
}

const sw = (k, on, label) => `<label class="sw"><input type="checkbox" data-k="${k}" ${on ? 'checked' : ''} aria-label="${esc(label)}"><i></i></label>`;
const row = (t, s, right = '') => `<div class="row"><div><b>${t}</b>${s ? `<small>${s}</small>` : ''}</div>${right}</div>`;

function listView() {
  const ready = kids.filter(k => k.state), waiting = kids.filter(k => !k.state && !k.gone && Date.now() / 1000 - k.made < 86400);
  const asks = ready.flatMap(k => (k.state.asks || []).filter(a => a.state === 'open').map(a => ({ k, a })));
  return `<div class="acct-head"><div><h1>Family</h1><p class="soft">Signed in as <b>${esc(signedIn().user)}</b></p></div><button class="btn ghost small" data-k="out">Sign out</button></div>` +
    (said ? `<p class="note">${esc(said)}</p>` : '') +
    (asks.length ? `<section class="acct-card"><h2>Waiting for you</h2>${asks.map(({ k, a }) => row(`${esc(k.state.name)} ${a.kind === 'time' ? 'asks for more time' : 'wants to open ' + esc(a.name || 'an app')}`, ago(a.at),
      `<span class="btns">${a.kind === 'time' ? [15, 30, 60].map(m => `<button class="btn ghost small" data-k="yes" data-box="${k.box}" data-id="${a.id}" data-m="${m}">+${hm(m)}</button>`).join('') : `<button class="btn sun small" data-k="yes" data-box="${k.box}" data-id="${a.id}" data-m="0">Allow</button>`}<button class="btn ghost small" data-k="no" data-box="${k.box}" data-id="${a.id}">No</button></span>`)).join('')}</section>` : '') +
    `<section class="kids">${ready.map(k => `<button class="kid" data-k="open" data-box="${k.box}"><span class="face">${esc(k.state.name[0].toUpperCase())}</span><span class="who"><b>${esc(k.state.name)}</b><small>${status(k)}</small><small class="${awake(k) ? 'on' : 'off'}">${where(k)}</small></span><i class="go" aria-hidden="true"></i></button>`).join('')}
      ${waiting.map(k => `<div class="kid wait"><span class="face">?</span><span class="who"><b>Waiting for a computer</b><small>Type the code on the child’s computer.</small></span><button class="btn ghost small" data-k="cancel" data-box="${k.box}">Cancel</button></div>`).join('')}
      <button class="kid add" data-k="add"><span class="face">+</span><span class="who"><b>Add a child’s computer</b><small>You get a code to type on it once.</small></span></button></section>` +
    (code ? `<section class="acct-card code-card"><h2>Type this on the child’s computer</h2><p class="big-code">${esc(code)}</p><p class="soft">On the child’s computer: <b>Settings › Family › This is a child’s computer</b>. It only needs it once.</p><button class="btn ghost small" data-k="done">Done</button></section>` : '');
}

function detail(k) {
  const s = k.state, g = s.cfg, ok = a => !g.blocked.includes(a.id) && (a.where === 'system' || !g.ask_new || g.allowed.includes(a.id));
  const day = ([d, n]) => `<label class="day"><span>${n}</span><select data-k="day" data-d="${d}">${[...new Set([...STEPS, g.daily[d]])].sort((a, b) => (a ?? -1) - (b ?? -1)).map(m => `<option value="${m ?? ''}" ${m === g.daily[d] ? 'selected' : ''}>${m == null ? 'No limit' : m === 0 ? 'Not at all' : hm(m)}</option>`).join('')}</select></label>`;
  return `<div class="acct-head"><div class="kid-top"><span class="face big">${esc(s.name[0].toUpperCase())}</span><div><h1>${esc(s.name)}</h1><p class="soft">${status(k)} · <span class="${awake(k) ? 'on' : 'off'}">${where(k)}</span></p></div></div></div>` +
    (said ? `<p class="note">${esc(said)}</p>` : '') +
    (!awake(k) ? `<p class="note soft">This computer is asleep or off. What you change here waits and happens when it wakes up.</p>` : '') +
    `<section class="acct-card quick">
      <button class="btn ${g.paused ? 'sun' : 'ghost'} big" data-k="pause">${g.paused ? 'Resume' : 'Pause now'}</button>
      ${[15, 30, 60].map(m => `<button class="btn ghost" data-k="more" data-m="${m}">+${hm(m)}</button>`).join('')}
    </section>
    <section class="acct-card"><h2>Send a message</h2><form class="inline" data-f="note"><input name="t" maxlength="200" placeholder="Dinner’s ready!" aria-label="Message"><button class="btn sun small">Send</button></form></section>
    <section class="acct-card"><h2>Screen time</h2>${row('Limits', 'Screen time, bedtime and apps', sw('on', g.on, 'Limits'))}
      ${g.on ? `<div class="days">${DAYS.map(day).join('')}</div><div class="btns"><button class="btn ghost small" data-k="same" data-n="5">Mon–Fri like Monday</button><button class="btn ghost small" data-k="same" data-n="7">Every day like Monday</button></div>` : ''}</section>
    ${g.on ? `<section class="acct-card"><h2>Bedtime</h2>${row('Lock at night', 'It warns 15, 5 and 1 minute before', sw('bed', g.bed.on, 'Bedtime'))}
      ${g.bed.on ? `<div class="row"><div><b>From</b></div><input type="time" data-k="from" value="${esc(g.bed.from)}"></div><div class="row"><div><b>To</b></div><input type="time" data-k="to" value="${esc(g.bed.to)}"></div>` : ''}</section>
    <section class="acct-card"><h2>Apps and websites</h2>${row('Block adult websites', 'For the whole computer', sw('filter', g.filter, 'Block adult websites'))}${row('New apps need my OK', 'You get asked here', sw('ask_new', g.ask_new, 'New apps need my OK'))}
      ${(s.apps || []).map(a => row(esc(a.name), a.where === 'own' ? 'Added by ' + esc(s.name) : '', `<label class="sw"><input type="checkbox" data-k="app" data-app="${esc(a.id)}" data-where="${a.where}" ${ok(a) ? 'checked' : ''} aria-label="${esc(a.name)}"><i></i></label>`)).join('') || '<p class="soft">Apps show up here after they’re used.</p>'}</section>` : ''}
    ${week(s)}
    <section class="acct-card">${row('Remove this computer', 'Its limits stay as they are', `<button class="btn ghost small" data-k="remove">Remove…</button>`)}</section>`;
}

function week(s) {
  const l = Object.entries(s.days || {});
  if (!l.length) return '';
  const top = Math.max(60, ...l.map(([, d]) => d.m));
  return `<section class="acct-card"><h2>The last days</h2><div class="week">${l.map(([d, x]) => `<span><em>${hm(x.m) || '0'}</em><i style="height:${Math.max(3, 80 * x.m / top)}px"></i><small>${new Date(d + 'T12:00').toLocaleDateString([], { weekday: 'short' })}</small></span>`).join('')}</div></section>`;
}

function draw() {
  const el = $('fam');
  if (!signedIn()) return signInBox(el, start, 'Sign in to see your family');
  const k = open && kids.find(x => x.box === open && x.state);
  $('back').textContent = k ? 'Family' : 'Back';
  el.innerHTML = k ? detail(k) : listView();
}

async function start() {
  $('fam').innerHTML = '<p class="soft center">Loading…</p>';
  try { await load(); } catch (e) { said = e.message; }
  draw();
  clearInterval(timer);
  timer = setInterval(async () => { if (document.hidden || !signedIn()) return; try { await load(); if (!document.activeElement || !document.activeElement.matches('input,select')) draw(); } catch {} }, 20000);
}

// Back goes from a child to the family, and from there to the account. The browser's own back button and swipe do the same.
$('back').onclick = e => { if (!open) return; e.preventDefault(); if (history.state?.box) history.back(); else { open = null; said = ''; draw(); } };
addEventListener('popstate', e => { open = e.state?.box || null; said = ''; draw(); scrollTo(0, 0); });
const cur = () => kids.find(x => x.box === open);
document.addEventListener('click', e => {
  const b = e.target.closest('button[data-k]');
  if (!b || !$('fam').contains(b)) return;
  const k = cur(), v = b.dataset;
  ({
    out: async () => { await signOut(); kids = []; draw(); },
    add: addComputer, done: () => { code = ''; draw(); },
    open: () => { open = v.box; said = ''; history.pushState({ box: open }, ''); draw(); scrollTo(0, 0); },
    yes: () => send(kids.find(x => x.box === v.box), { do: 'answer', id: v.id, yes: true, minutes: +v.m }, 'Sent: yes.'),
    no: () => send(kids.find(x => x.box === v.box), { do: 'answer', id: v.id, yes: false, minutes: 0 }, 'Sent: no.'),
    pause: () => patch(k, { paused: !k.state.cfg.paused }),
    more: () => send(k, { do: 'more', minutes: +v.m }),
    same: () => patch(k, { daily: Object.fromEntries(DAYS.slice(0, +v.n).map(([d]) => [d, k.state.cfg.daily.mon])) }),
    remove: () => remove(k),
    cancel: () => remove(kids.find(x => x.box === v.box)),
  })[v.k]?.();
});
document.addEventListener('change', e => {
  const t = e.target, k = cur();
  if (!t.dataset.k || !k) return;
  const g = k.state.cfg, v = t.type === 'checkbox' ? t.checked : t.value;
  ({
    on: () => patch(k, { on: v }), bed: () => patch(k, { bed: { on: v } }), filter: () => patch(k, { filter: v }), ask_new: () => patch(k, { ask_new: v }),
    from: () => v && patch(k, { bed: { from: v } }), to: () => v && patch(k, { bed: { to: v } }),
    day: () => patch(k, { daily: { [t.dataset.d]: v === '' ? null : +v } }),
    app: () => { const i = t.dataset.app, no = l => l.filter(x => x !== i); patch(k, v ? { blocked: no(g.blocked), allowed: t.dataset.where === 'own' ? [...no(g.allowed), i] : g.allowed } : { blocked: [...no(g.blocked), i], allowed: no(g.allowed) }); },
  })[t.dataset.k]?.();
});
document.addEventListener('submit', e => {
  const f = e.target.closest('form[data-f="note"]');
  if (!f) return;
  e.preventDefault();
  const t = f.t.value.trim();
  if (t) send(cur(), { do: 'note', text: t }, 'Message sent.').then(() => { f.t.value = ''; });
});

if (signedIn()) start(); else draw();
