// Calendar: month and week, with reminders. The events are one file on this computer (doodled keeps it).
import { $, $$, api, on, ic, esc, followLook, host, upload } from '../../ui/kit.js';
followLook();
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const at = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const plus = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const FIRST = (() => { try { const l = new Intl.Locale(navigator.language); return ((l.getWeekInfo?.() || l.weekInfo).firstDay) % 7; } catch { return 1; } })();
const weekOf = d => plus(d, -((d.getDay() - FIRST + 7) % 7));
let mode = localStorage.getItem('cal-mode') || 'month', cur = new Date(), events = [], colours = [], open = null, h24 = false, gen = 0;
cur = plus(cur, 0);
const clock = t => h24 ? t : (([h, m]) => `${h % 12 || 12}${m ? ':' + String(m).padStart(2, '0') : ''} ${h < 12 ? 'am' : 'pm'}`)(t.split(':').map(Number));
const toast = t => { $('.toast')?.remove(); const d = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); document.body.append(d); setTimeout(() => d.remove(), 3500); };
$('#prev').innerHTML = ic('back'); $('#next').innerHTML = `<span style="display:flex;transform:scaleX(-1)">${ic('back')}</span>`;

const range = () => mode === 'month' ? (s => [s, plus(s, 41)])(weekOf(new Date(cur.getFullYear(), cur.getMonth(), 1))) : (s => [s, plus(s, 6)])(weekOf(cur));
async function load() {
  const me = ++gen, [a, b] = range(), q = $('#find').value.trim().toLowerCase();
  const r = await api(q ? `calendar?from=${iso(plus(new Date(), -365))}&to=${iso(plus(new Date(), 400))}` : `calendar?from=${iso(a)}&to=${iso(b)}`);
  if (me !== gen) return;
  events = r.events; colours = r.colours; q ? found(q) : draw();
}
function found(q) {
  const l = events.filter(e => `${e.title} ${e.where} ${e.note}`.toLowerCase().includes(q)).slice(0, 200);
  $('#title').textContent = `${l.length} found`;
  let day = '';
  $('#view').innerHTML = l.length ? `<div class="agenda">${l.map(e => { const h = e.on === day ? '' : `<h3>${at(day = e.on).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</h3>`; return h + chip(e, e.on, true); }).join('')}</div>` : `<div class="empty">${ic('search')}<h2>Nothing found</h2></div>`;
}
const chip = (e, day, long) => `<button class="ev ${e.from && e.on === e.off ? '' : 'whole'} ${e.on < day ? 'from' : ''} ${e.off > day && !long ? 'on' : ''}" style="--c:${e.colour}${long ? ';padding:6px 10px;margin-bottom:4px' : ''}" draggable="${e.repeat === 'none'}" data-id="${e.id}" data-on="${e.on}" title="${esc(e.title)}">${e.from && e.on === e.off ? '<i></i>' : ''}${e.from && e.on === day ? `<time>${clock(e.from)}</time>` : ''}<span>${esc(e.title)}${long && e.where ? ` · ${esc(e.where)}` : ''}</span></button>`;

function draw() {
  $$('#mode button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === mode));
  mode === 'month' ? month() : week();
}
function month() {
  const [a] = range(), now = iso(new Date());
  $('#title').textContent = cur.toLocaleDateString([], { month: 'long', year: 'numeric' });
  const days = Array.from({ length: 42 }, (_, i) => plus(a, i)), rows = days[35].getMonth() === cur.getMonth() ? 6 : 5;
  const room = Math.max(1, Math.floor(((innerHeight - 62 - 30) / rows - 34) / 21));
  $('#view').innerHTML = `<div class="heads">${days.slice(0, 7).map(d => `<span>${d.toLocaleDateString([], { weekday: 'short' })}</span>`).join('')}</div><div class="month">${days.slice(0, rows * 7).map(d => {
    const k = iso(d), l = events.filter(e => e.on <= k && e.off >= k).sort((x, y) => (y.off > y.on) - (x.off > x.on) || !!x.from - !!y.from || x.from.localeCompare(y.from)), show = l.length > room ? l.slice(0, room - 1) : l;
    return `<div class="day ${d.getMonth() !== cur.getMonth() ? 'out' : ''} ${k === now ? 'today' : ''}" data-day="${k}" tabindex="0" role="button" aria-label="${d.toLocaleDateString([], { day: 'numeric', month: 'long' })}, ${l.length} events"><b>${d.getDate()}</b>${show.map(e => chip(e, k)).join('')}${l.length > show.length ? `<button class="more" data-week="${k}">${l.length - show.length} more</button>` : ''}</div>`;
  }).join('')}</div>`;
}
const mins = t => { const [h, m] = t.split(':').map(Number); return h * 60 + m; };
function week() {
  const [a, b] = range(), now = new Date(), days = Array.from({ length: 7 }, (_, i) => plus(a, i));
  $('#title').textContent = a.getMonth() === b.getMonth() ? a.toLocaleDateString([], { month: 'long', year: 'numeric' }) : `${a.toLocaleDateString([], { month: 'short' })} – ${b.toLocaleDateString([], { month: 'short', year: 'numeric' })}`;
  const keep = $('.hours')?.scrollTop;
  const col = d => { const k = iso(d), l = events.filter(e => e.from && e.on === k && (e.off === k || e.off === iso(plus(d, 1)) && e.to && e.to <= e.from)).map(e => { const s = mins(e.from), t = e.off > k ? 1440 : Math.max(s + 30, e.to ? mins(e.to) : s + 60); return { e, s, t }; }).sort((x, y) => x.s - y.s || y.t - x.t);
    let group = [], end = -1; const flush = () => { const lanes = []; group.forEach(x => { let i = lanes.findIndex(t => t <= x.s); if (i < 0) i = lanes.length; lanes[i] = x.t; x.lane = i; }); group.forEach(x => { x.of = lanes.length; }); group = []; };
    l.forEach(x => { if (x.s >= end) { flush(); end = -1; } group.push(x); end = Math.max(end, x.t); }); flush();
    return `<div class="col7" data-day="${k}">${k === iso(now) ? `<div class="nowline" style="top:${(now.getHours() * 60 + now.getMinutes()) * .8}px"></div>` : ''}${l.map(x => `<button class="slot" data-id="${x.e.id}" data-on="${x.e.on}" style="--c:${x.e.colour};top:${x.s * .8}px;height:${(x.t - x.s) * .8 - 2}px;left:calc(${100 * x.lane / x.of}% + 2px);width:calc(${100 / x.of}% - 4px)"><b>${esc(x.e.title)}</b>${clock(x.e.from)}${x.e.where ? ' · ' + esc(x.e.where) : ''}</button>`).join('')}</div>`; };
  const inCol = e => e.from && (e.on === e.off || e.off === iso(plus(at(e.on), 1)) && e.to && e.to <= e.from);
  $('#view').innerHTML = `<div class="wk"><span></span>${days.map(d => `<div class="wh ${iso(d) === iso(now) ? 'today' : ''}">${d.toLocaleDateString([], { weekday: 'short' })}<b>${d.getDate()}</b></div>`).join('')}</div>
    <div class="wk alls"><span></span>${days.map(d => { const k = iso(d); return `<div data-day="${k}">${events.filter(e => !inCol(e) && e.on <= k && e.off >= k).map(e => chip(e, k)).join('')}</div>`; }).join('')}</div>
    <div class="hours"><div class="wk"><div class="lab">${Array.from({ length: 23 }, (_, i) => `<span style="top:${(i + 1) * 48}px">${clock(String(i + 1).padStart(2, '0') + ':00')}</span>`).join('')}</div>${days.map(col).join('')}</div></div>`;
  $('.hours').scrollTop = keep ?? 7.5 * 48;
}

// ---- adding and changing
const f = $('#form').elements;
function edit(e, day, from) {
  open = e;
  $('#dt').textContent = e ? 'Event' : 'New event'; $('#del').classList.toggle('hidden', !e); $('#err').textContent = '';
  const s = from || '';
  const v = e ? { ...e, day: e.on, last: e.off } : { title: '', day, last: day, from: s, to: s ? `${String((+s.slice(0, 2) + 1) % 24).padStart(2, '0')}${s.slice(2)}` : '', repeat: 'none', until: '', remind: s ? 15 : -1, where: '', note: '', colour: localStorage.getItem('cal-colour') || colours[0] };
  for (const k of ['title', 'day', 'last', 'from', 'to', 'repeat', 'remind', 'where', 'note']) f[k].value = v[k] ?? '';
  f.until.value = v.until || ''; f.whole.checked = !v.from; $('#cols').dataset.c = v.colour; paint(); shape();
  $('#dlg').showModal(); e ? $('#save').focus() : f.title.focus();
}
const paint = () => { $('#cols').innerHTML = colours.map(c => `<button type="button" style="background:${c}" data-c="${c}" aria-label="Colour" aria-pressed="${c === $('#cols').dataset.c}"></button>`).join(''); };
const shape = () => { const w = f.whole.checked; f.from.classList.toggle('hidden', w); f.to.classList.toggle('hidden', w); $('#untilrow').classList.toggle('hidden', f.repeat.value === 'none'); if (!w && !f.from.value) { const h = Math.min(22, new Date().getHours() + 1); f.from.value = `${String(h).padStart(2, '0')}:00`; f.to.value = `${String(h + 1).padStart(2, '0')}:00`; } };
f.whole.addEventListener('change', shape); f.repeat.addEventListener('change', shape);
let gap = 0; f.day.addEventListener('focus', () => { gap = Math.round((at(f.last.value || f.day.value) - at(f.day.value)) / 864e5) || 0; }); f.day.addEventListener('change', () => { if (f.day.value) f.last.value = iso(plus(at(f.day.value), Math.max(0, gap))); });
f.from.addEventListener('change', () => { if (f.from.value && f.day.value === f.last.value && (!f.to.value || f.to.value <= f.from.value)) f.to.value = `${String(Math.min(23, +f.from.value.slice(0, 2) + 1)).padStart(2, '0')}${f.from.value.slice(2)}`; });
$('#cols').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { $('#cols').dataset.c = b.dataset.c; paint(); } });
$('#cancel').onclick = () => $('#dlg').close();
const which = q => new Promise(ok => { const d = $('#ask'); $('#askq').textContent = q; d.showModal(); const done = v => { d.onclick = d.oncancel = null; d.close(); ok(v); }; d.onclick = e => { const b = e.target.closest('button'); if (b) done(b.dataset.v); }; d.oncancel = () => done(''); });
$('#form').addEventListener('submit', async e => {
  e.preventDefault();
  const b = { action: 'save', title: f.title.value, day: f.day.value, last: f.last.value, from: f.whole.checked ? '' : f.from.value, to: f.whole.checked ? '' : f.to.value, repeat: f.repeat.value, until: f.until.value || null, remind: +f.remind.value, where: f.where.value, note: f.note.value, colour: $('#cols').dataset.c };
  if (open) {
    b.id = open.id;
    if (open.repeat !== 'none') {
      const w = b.repeat !== open.repeat || b.until !== (open.until || null) ? 'all' : await which('Change which ones?');
      if (!w) return;
      if (w === 'one') b.only = open.on;
      else { const move = Math.round((at(b.day) - at(open.on)) / 864e5), len = Math.round((at(b.last) - at(b.day)) / 864e5); b.day = iso(plus(at(open.day), move)); b.last = iso(plus(at(b.day), len)); }   // the whole row moves along
    }
  }
  try { await api('calendar', b); localStorage.setItem('cal-colour', b.colour); $('#dlg').close(); load(); } catch (x) { $('#err').textContent = x.message; }
});
$('#del').onclick = async () => {
  const b = { action: 'remove', id: open.id };
  if (open.repeat !== 'none') { const w = await which('Delete which ones?'); if (!w) return; if (w === 'one') b.only = open.on; } else if (!confirm(`Delete “${open.title}”?`)) return;
  await api('calendar', b).catch(x => { $('#err').textContent = x.message; }); $('#dlg').close(); load();
};

// ---- the rest
$('#view').addEventListener('click', e => {
  const b = e.target.closest('[data-id]'); if (b) return edit(events.find(x => x.id === b.dataset.id && x.on === b.dataset.on));
  const w = e.target.closest('[data-week]'); if (w) { cur = at(w.dataset.week); mode = 'week'; return load(); }
  const c = e.target.closest('.col7'); if (c) { const y = Math.floor(e.offsetY / 24); return edit(null, c.dataset.day, `${String(Math.floor(y / 2)).padStart(2, '0')}:${y % 2 ? '30' : '00'}`); }
  const d = e.target.closest('[data-day]'); if (d) { edit(null, d.dataset.day); }
});
$('#view').addEventListener('keydown', e => { const d = e.target.closest('.day'); if (!d || e.target !== d) return; if (e.key === 'Enter') return edit(null, d.dataset.day); const n = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key]; if (n) { e.preventDefault(); const k = iso(plus(at(d.dataset.day), n)), t = $(`.day[data-day="${k}"]`); if (t) t.focus(); else { cur = at(k); load().then(() => $(`.day[data-day="${k}"]`)?.focus()); } } });
let drag = null;
$('#view').addEventListener('dragstart', e => { const b = e.target.closest('[data-id]'); if (b) { drag = events.find(x => x.id === b.dataset.id && x.on === b.dataset.on); e.dataTransfer.setData('text/plain', drag.title); e.dataTransfer.effectAllowed = 'move'; } });
$('#view').addEventListener('dragover', e => { const d = e.target.closest('[data-day]'); if (drag && d) { e.preventDefault(); $$('.drop').forEach(x => x !== d && x.classList.remove('drop')); d.classList.add('drop'); } });
$('#view').addEventListener('drop', e => { const d = e.target.closest('[data-day]'); if (!drag || !d) return; e.preventDefault(); const m = Math.round((at(d.dataset.day) - at(drag.on)) / 864e5); if (m) api('calendar', { action: 'save', id: drag.id, day: iso(plus(at(drag.day), m)), last: iso(plus(at(drag.last), m)) }).then(load).catch(x => toast(x.message)); drag = null; });
addEventListener('dragend', () => { drag = null; $$('.drop').forEach(x => x.classList.remove('drop')); });
const step = n => { cur = mode === 'month' ? new Date(cur.getFullYear(), cur.getMonth() + n, 1) : plus(cur, 7 * n); load(); };
$('#prev').onclick = () => step(-1); $('#next').onclick = () => step(1); $('#today').onclick = () => { cur = plus(new Date(), 0); load(); };
$('#mode').onclick = e => { const b = e.target.closest('button'); if (b) { mode = b.dataset.v; localStorage.setItem('cal-mode', mode); const n = new Date(); if (mode === 'week' && cur.getMonth() === n.getMonth() && cur.getFullYear() === n.getFullYear()) cur = plus(n, 0); load(); } };
$('#new').onclick = () => { const n = new Date(), inMonth = n.getMonth() === cur.getMonth() && n.getFullYear() === cur.getFullYear(); edit(null, iso(inMonth ? n : cur), `${String(Math.min(22, n.getHours() + 1)).padStart(2, '0')}:00`); };
$('#find').oninput = () => { clearTimeout(load.t); load.t = setTimeout(load, 200); };
$('#imp').onchange = async e => { const x = e.target.files[0]; e.target.value = ''; if (x) try { const r = await upload('calendar', x); toast(r.added ? `${r.added} event${r.added === 1 ? '' : 's'} added` : 'Nothing new in that file'); load(); } catch (y) { toast(y.message); } };
$('#exp').onclick = () => api('calendar', { action: 'export' }).then(() => toast('Saved in Documents as “DoodleOS calendar.ics”')).catch(x => toast(x.message));
addEventListener('keydown', e => { if ($('dialog[open]') || e.target.matches('input,textarea,select')) return; if (e.key === 'n' || e.key === 'N') { e.preventDefault(); $('#new').click(); } else if (e.key === 'PageUp') step(-1); else if (e.key === 'PageDown') step(1); else if (e.key === 't' || e.key === 'T') $('#today').click(); });
addEventListener('resize', () => { if (mode === 'month' && !$('#find').value) draw(); });
on('calendar', load);
async function page() { const h = decodeURIComponent(location.hash.slice(1)); history.replaceState(null, '', location.pathname); if (/^\d{4}-\d\d-\d\d$/.test(h)) cur = at(h); await load(); if (h === 'new') $('#new').click(); if (h[0] === '/' && confirm(`Add the events of “${h.split('/').pop()}” to your calendar?`)) api('calendar', { action: 'import-file', path: h }).then(r => { toast(r.added ? `${r.added} event${r.added === 1 ? '' : 's'} added` : 'Nothing new in that file'); load(); }).catch(x => toast(x.message)); }
addEventListener('hashchange', () => location.hash.length > 1 && page());
setInterval(() => { if (mode === 'week' && !$('dialog[open]') && !document.hidden) draw(); }, 60000);
api('settings/look').then(l => { h24 = l.clock_24h; }).catch(() => {}).then(page);
host({ type: 'ready', title: 'Calendar' });
