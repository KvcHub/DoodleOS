// Clock: alarms (they ring even with the app closed: doodled checks them), a timer, a stopwatch and world clocks.
import { $, api, esc, followLook, host, on } from '../../ui/kit.js';
followLook();
const D = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];
const two = n => String(n).padStart(2, '0');
const fmt = ms => { const s = Math.floor(ms / 1000), h = Math.floor(s / 3600); return (h ? h + ':' : '') + two(Math.floor(s / 60) % 60) + ':' + two(s % 60); };
let tab = 'alarms', tick = null;
const timer = { left: 0, end: 0, run: false }, watch = { base: 0, start: 0, run: false, laps: [] };
let zones = JSON.parse(localStorage.getItem('zones') || '["Europe/London","America/New_York","Asia/Tokyo"]');
const TABS = {
  async alarms() {
    const r = await api('alarms'), days = new Set();
    $('#m').innerHTML = `<div class="hero"><span id="hn"></span><small id="hd"></small></div><div class="row2"><input class="field" type="time" id="at" value="07:00" aria-label="Time" style="width:130px"><input class="field grow" id="lb" placeholder="Label (optional)" aria-label="Label"><div class="days">${D.map((d, i) => `<button data-d="${i}" aria-pressed="false" title="Every ${d}">${d}</button>`).join('')}</div><button class="btn primary" id="add">Add</button></div>
      ${r.alarms.map(a => `<div class="row2"><span class="t">${a.time}</span><span class="grow">${esc(a.label || 'Alarm')}<br><small class="muted">${a.days.length ? a.days.map(d => D[d]).join(' ') : 'Once'}</small></span><button class="btn small" data-tg="${a.id}">${a.on ? 'On' : 'Off'}</button><button class="btn small ghost" data-del="${a.id}" aria-label="Delete">✕</button></div>`).join('') || '<p class="muted">No alarms. They ring even when Clock is closed.</p>'}`;
    $('.days').onclick = e => { const b = e.target.closest('[data-d]'); if (!b) return; const d = +b.dataset.d; days.has(d) ? days.delete(d) : days.add(d); b.classList.toggle('on'); b.setAttribute('aria-pressed', days.has(d)); };
    $('#add').onclick = async () => { try { await api('alarms', { action: 'add', time: $('#at').value, label: $('#lb').value, days: [...days] }); TABS.alarms(); } catch (e) { alert(e.message); } };
    $('#m').onclick = async e => { const t = e.target.closest('[data-tg],[data-del]'); if (!t) return; await api('alarms', t.dataset.tg ? { action: 'toggle', id: t.dataset.tg } : { action: 'delete', id: t.dataset.del }); TABS.alarms(); };
  },
  timer() {
    const left = timer.run ? timer.end - Date.now() : timer.left;
    $('#m').innerHTML = `<div class="big" id="tv">${fmt(Math.max(0, left))}</div>${!timer.run && !timer.left ? `<div class="c" style="margin-bottom:14px"><input class="field min" id="mm" type="number" min="0" max="999" value="5" aria-label="Minutes"><span style="align-self:center">min</span><input class="field min" id="ss" type="number" min="0" max="59" value="0" aria-label="Seconds"><span style="align-self:center">s</span></div><div class="c">${[1, 3, 5, 10, 15, 30].map(m => `<button class="btn small" data-m="${m}">${m} min</button>`).join('')}</div>` : ''}
      <div class="c" style="margin-top:18px"><button class="btn primary" id="go">${timer.run ? 'Pause' : timer.left ? 'Go on' : 'Start'}</button>${timer.run || timer.left ? '<button class="btn" id="rs">Reset</button>' : ''}</div>`;
    const start = ms => { timer.end = Date.now() + ms; timer.run = true; timer.left = 0; TABS.timer(); };
    $('#m').onclick = e => { const m = e.target.closest('[data-m]'); if (m) start(+m.dataset.m * 60000); };
    $('#go').onclick = () => { if (timer.run) { timer.left = timer.end - Date.now(); timer.run = false; TABS.timer(); } else if (timer.left) start(timer.left); else { const ms = ((+$('#mm').value || 0) * 60 + (+$('#ss').value || 0)) * 1000; if (ms > 0) start(ms); } };
    if ($('#rs')) $('#rs').onclick = () => { timer.run = false; timer.left = 0; TABS.timer(); };
  },
  watch() {
    const now = watch.base + (watch.run ? Date.now() - watch.start : 0);
    $('#m').innerHTML = `<div class="big" id="wv">${fmt(now)}.${String(Math.floor(now / 100) % 10)}</div><div class="c"><button class="btn primary" id="go">${watch.run ? 'Stop' : now ? 'Go on' : 'Start'}</button><button class="btn" id="lap" ${watch.run || now ? '' : 'disabled'}>${watch.run ? 'Lap' : 'Reset'}</button></div>
      <div class="laps">${watch.laps.map((l, i) => `<div><span>Lap ${watch.laps.length - i}</span><span>${fmt(l)}.${Math.floor(l / 100) % 10}</span></div>`).join('')}</div>`;
    $('#go').onclick = () => { if (watch.run) { watch.base += Date.now() - watch.start; watch.run = false; } else { watch.start = Date.now(); watch.run = true; } TABS.watch(); };
    $('#lap').onclick = () => { if (watch.run) watch.laps.unshift(watch.base + Date.now() - watch.start); else { watch.base = 0; watch.laps = []; } TABS.watch(); };
  },
  world() {
    const all = Intl.supportedValuesOf ? Intl.supportedValuesOf('timeZone') : zones;
    const row = z => { const t = new Date().toLocaleTimeString([], { timeZone: z, hour: 'numeric', minute: '2-digit' }), d = new Date().toLocaleDateString([], { timeZone: z, weekday: 'short' }); return `<div class="row2"><span class="grow">${esc(z.split('/').pop().replace(/_/g, ' '))}<br><small class="muted">${esc(z)} · ${d}</small></span><span class="t">${t}</span><button class="btn small ghost" data-x="${esc(z)}" aria-label="Remove">✕</button></div>`; };
    $('#m').innerHTML = `<div class="row2"><input class="field grow" id="zq" list="zl" placeholder="Add a city, like Paris or Sydney" aria-label="Add a city"><datalist id="zl">${all.map(z => `<option value="${esc(z)}">`).join('')}</datalist><button class="btn primary" id="za">Add</button></div>${zones.map(row).join('')}`;
    $('#za').onclick = () => { const q = $('#zq').value.trim().toLowerCase().replace(/ /g, '_'), z = all.find(x => x.toLowerCase() === q) || all.find(x => x.toLowerCase().endsWith('/' + q)); if (z && !zones.includes(z)) { zones.push(z); localStorage.setItem('zones', JSON.stringify(zones)); TABS.world(); } else if (!z) alert('No such city in the list. Try a bigger city nearby.'); };
    $('#m').onclick = e => { const x = e.target.closest('[data-x]'); if (x) { zones = zones.filter(z => z !== x.dataset.x); localStorage.setItem('zones', JSON.stringify(zones)); TABS.world(); } };
  },
};
function show(t) { tab = t; document.querySelectorAll('nav button').forEach(b => b.classList.toggle('on', b.dataset.t === t)); $('#m').onclick = null; TABS[t](); }
$('nav').onclick = e => { const b = e.target.closest('[data-t]'); if (b) show(b.dataset.t); };
tick = setInterval(() => {
  if (timer.run && timer.end - Date.now() <= 0) { timer.run = false; timer.left = 0; api('clock/ring', { label: 'The timer is done.' }).catch(() => {}); if (tab === 'timer') TABS.timer(); }
  if ($('#hn')) { const d = new Date(); $('#hn').textContent = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); $('#hd').textContent = d.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' }); }
  if (tab === 'timer' && timer.run && $('#tv')) $('#tv').textContent = fmt(Math.max(0, timer.end - Date.now()));
  if (tab === 'watch' && watch.run && $('#wv')) { const n = watch.base + Date.now() - watch.start; $('#wv').textContent = fmt(n) + '.' + Math.floor(n / 100) % 10; }
}, 100);
setInterval(() => { if (tab === 'world' && document.activeElement?.id !== 'zq' && !$('#zq')?.value) TABS.world(); }, 30000);
on('clock', () => { if (tab === 'alarms') TABS.alarms(); });
show('alarms');
host({ type: 'ready', title: 'Clock' });
