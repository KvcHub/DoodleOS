// Widgets on the wallpaper, and the desktop's own menu (right-click). Only the first screen has widgets.
// Drag one anywhere; positions are kept as a share of the screen, so they fit when the resolution changes.
import { $, $$, api, on, ic, esc } from '../ui/kit.js';

const NAMES = { clock: ['clock', 'Clock'], weather: ['sun', 'Weather'], calendar: ['grid', 'Calendar'], notes: ['pen', 'Notes'], stats: ['bolt', 'Computer stats'], battery: ['battery', 'Battery'], phone: ['phone', 'Phone'] };
const W = { items: [], notes: {}, on: true };
let look = {}, status = {}, box, primary = false;

const wIcon = (c, day = true) => c == null ? 'sun' : c <= 1 ? (day ? 'sun' : 'moon') : c <= 3 ? 'cloud' : c <= 48 ? 'fog' : (c >= 71 && c <= 77) || c === 85 || c === 86 ? 'snow' : c >= 95 ? 'storm' : 'rain';
const time = () => new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', hour12: !look.clock_24h });

const DRAW = {
  clock: el => { const d = new Date(); el.innerHTML = `<div class="big">${esc(time())}</div><div class="muted">${d.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' })}</div>`; },
  calendar: el => {
    const t = new Date(), y = t.getFullYear(), m = t.getMonth(), start = (new Date(y, m, 1).getDay() + 6) % 7, n = Math.ceil((start + new Date(y, m + 1, 0).getDate()) / 7) * 7;
    el.innerHTML = `<b style="font:600 15px var(--f-head)">${t.toLocaleDateString([], { month: 'long', year: 'numeric' })}</b><div class="g">${['M', 'T', 'W', 'T', 'F', 'S', 'S'].map(d => `<span class="d">${d}</span>`).join('')}${Array.from({ length: n }, (_, i) => {
      const d = new Date(y, m, 1 + i - start); return `<span class="${d.toDateString() === t.toDateString() ? 't' : ''}${d.getMonth() !== m ? ' o' : ''}">${d.getDate()}</span>`; }).join('')}</div>`;
  },
  weather: async el => {
    const w = await api('widgets/weather').catch(() => ({ error: 'No weather right now.' }));
    if (w.place === null) { el.innerHTML = `<h4>Weather</h4><p style="margin:6px 0 10px">Where are you?</p><button class="btn small" data-set="widgets">Choose a place</button>`; return; }
    if (w.error) { el.innerHTML = `<h4>${esc(w.place || 'Weather')}</h4><p class="muted" style="margin-top:6px">${esc(w.error)}</p>`; return; }
    el.innerHTML = `<div class="top"><div><h4>${esc(String(w.place).split(',')[0])}</h4><div class="big">${w.now}°</div></div>${ic(wIcon(w.code, w.day))}</div><div>${esc(w.text)} <span class="muted">· ${w.high}° / ${w.low}°</span></div>
      <div class="days">${w.days.slice(0, 4).map(d => `<span><span class="muted">${new Date(d.day + 'T12:00').toLocaleDateString([], { weekday: 'short' })}</span>${ic(wIcon(d.code))}${d.high}°</span>`).join('')}</div>`;
  },
  notes: (el, it) => {
    const cur = $('textarea', el);
    if (cur) { if (document.activeElement !== cur) cur.value = W.notes[it.id] || ''; return; }
    el.innerHTML = '<h4>Note</h4><textarea placeholder="Write something…" aria-label="Note" spellcheck="false"></textarea>';
    const t = $('textarea', el); t.value = W.notes[it.id] || '';
    let h; t.oninput = () => { clearTimeout(h); h = setTimeout(() => { W.notes[it.id] = t.value; api('widgets', { action: 'note', id: it.id, text: t.value }).catch(() => {}); }, 500); };
  },
  stats: async el => {
    const s = await api('widgets/stats').catch(() => null); if (!s) return;
    const r = (n, v) => `<div class="st"><span>${n}</span><span class="meter"><i style="width:${v}%"></i></span><b>${v}%</b></div>`;
    el.innerHTML = `<h4>This computer${s.temp ? ` <span style="float:right">${s.temp} °C</span>` : ''}</h4>${r('Processor', s.cpu)}${r('Memory', s.memory)}${r('Disk', s.disk)}`;
  },
  battery: el => {
    const b = status.battery;
    el.innerHTML = b ? `<h4>Battery</h4><div class="big">${b.pct}%</div><div class="muted">${b.status === 'Charging' ? 'Charging' : status.low_power ? 'Low-power mode' : b.minutes ? `About ${Math.floor(b.minutes / 60)} h ${b.minutes % 60} min left` : 'On battery'}</div><div class="meter" style="margin-top:8px"><i style="width:${b.pct}%"></i></div>`
      : '<h4>Battery</h4><p class="muted" style="margin-top:6px">This computer has no battery.</p>';
  },
  phone: el => {
    const p = status.phone;
    el.innerHTML = p ? `<h4>${esc(p.name || 'Phone')}</h4><div class="big">${p.battery != null ? p.battery + '%' : '✓'}</div><div class="muted">${p.charging ? 'Charging' : 'Connected'}</div><div class="row" style="margin-top:10px;gap:6px"><button class="btn small" data-phone="ring">Ring</button><button class="btn small" data-phone="clipboard">Send clipboard</button></div>`
      : '<h4>Phone</h4><p class="muted" style="margin:6px 0 10px">Not connected.</p><button class="btn small" data-set="phone">Set it up</button>';
  },
};
const EVERY = { clock: 1000, stats: 3000, weather: 900000, calendar: 60000, battery: 30000, phone: 15000 };
const last = {};

function place(el, it) {
  const r = box.getBoundingClientRect();
  el.style.left = Math.max(8, Math.min(it.x * r.width, r.width - el.offsetWidth - 8)) + 'px';
  el.style.top = Math.max(0, Math.min(it.y * r.height, r.height - el.offsetHeight)) + 'px';
}
function draw(force) {
  if (!primary) return;
  const want = W.on ? W.items : [];
  $$('.wg', box).forEach(el => { if (!want.some(i => String(i.id) === el.dataset.id)) el.remove(); });
  for (const it of want) {
    let el = $(`.wg[data-id="${it.id}"]`, box);
    if (!el) {
      el = document.createElement('section'); el.className = 'wg ' + it.kind; el.dataset.id = it.id; el.setAttribute('aria-label', NAMES[it.kind]?.[1] || it.kind);
      el.innerHTML = `<div class="in"></div><button class="rm" aria-label="Remove this widget" title="Remove">${ic('x')}</button>`;
      box.append(el); last[it.id] = 0;
    }
    if (!DRAW[it.kind]) continue;
    const now = Date.now();
    if (force || now - (last[it.id] || 0) >= (EVERY[it.kind] || 1e12)) { last[it.id] = now; Promise.resolve(DRAW[it.kind]($('.in', el), it)).then(() => !el.classList.contains('drag') && place(el, it)); }
    else if (!el.classList.contains('drag')) place(el, it);
  }
}
async function load() { Object.assign(W, await api('widgets').catch(() => ({}))); draw(true); }

// ---- moving and the desktop menu
let drag = null;
function wire() {
  box.addEventListener('pointerdown', e => {
    const el = e.target.closest('.wg'); if (!el || e.button || e.target.closest('button,textarea')) return;
    drag = { el, dx: e.clientX - el.offsetLeft, dy: e.clientY - el.offsetTop, moved: false }; el.setPointerCapture(e.pointerId);
  });
  box.addEventListener('pointermove', e => {
    if (!drag) return;
    const r = box.getBoundingClientRect(), g = 12;       // lines up on an invisible grid
    const x = Math.round((e.clientX - drag.dx) / g) * g, y = Math.round((e.clientY - drag.dy) / g) * g;
    drag.moved = true; drag.el.classList.add('drag');
    drag.el.style.left = Math.max(8, Math.min(x, r.width - drag.el.offsetWidth - 8)) + 'px';
    drag.el.style.top = Math.max(0, Math.min(y, r.height - drag.el.offsetHeight)) + 'px';
  });
  box.addEventListener('pointerup', () => {
    if (!drag) return;
    const { el, moved } = drag; drag = null; el.classList.remove('drag');
    if (!moved) return;
    const r = box.getBoundingClientRect(), it = W.items.find(i => String(i.id) === el.dataset.id);
    if (it) { it.x = el.offsetLeft / r.width; it.y = el.offsetTop / r.height; api('widgets', { action: 'move', id: it.id, x: it.x, y: it.y }).catch(() => {}); }
  });
  box.addEventListener('click', e => {
    const rm = e.target.closest('.rm'), set = e.target.closest('[data-set]'), ph = e.target.closest('[data-phone]');
    if (rm) { const id = +rm.parentElement.dataset.id; if (W.notes[id] && !confirmNote(rm)) return; api('widgets', { action: 'remove', id }).catch(() => {}); }
    if (set) api('act', { act: { type: 'settings', pane: set.dataset.set } });
    if (ph) api('sys/phone', { action: ph.dataset.phone }).catch(() => {});
  });
}
// A note with words in it asks once: the first click turns the X into "Delete?".
function confirmNote(b) { if (b.dataset.sure) return true; b.dataset.sure = 1; b.style.cssText = 'width:auto;padding:0 9px;font-size:11px;border-radius:12px'; b.textContent = 'Delete?'; setTimeout(() => { delete b.dataset.sure; b.style.cssText = ''; b.innerHTML = ic('x'); }, 3000); return false; }

const menu = $('#wmenu');
document.addEventListener('contextmenu', e => {
  e.preventDefault();
  if (e.target.closest('textarea')) return;
  menu.innerHTML = `${primary ? `<small>Add a widget</small>${Object.entries(NAMES).map(([k, [i, t]]) => `<button data-add="${k}">${ic(i)} ${t}</button>`).join('')}<hr>` : ''}
    <button data-set="look">${ic('image')} Change wallpaper…</button><button data-set="display">${ic('display')} Display settings…</button>${primary ? `<button data-set="widgets">${ic('gear')} Widget settings…</button>` : ''}`;
  menu.classList.add('on');
  menu.style.left = Math.min(e.clientX, innerWidth - menu.offsetWidth - 8) + 'px'; menu.style.top = Math.min(e.clientY, innerHeight - menu.offsetHeight - 8) + 'px';
  menu.dataset.x = e.clientX; menu.dataset.y = e.clientY;
});
document.addEventListener('mousedown', e => { if (!e.target.closest('#wmenu')) menu.classList.remove('on'); });
addEventListener('blur', () => menu.classList.remove('on'));
document.addEventListener('keydown', e => { if (e.key === 'Escape') menu.classList.remove('on'); });
menu.addEventListener('click', e => {
  const a = e.target.closest('[data-add]'), s = e.target.closest('[data-set]'); if (!a && !s) return;
  menu.classList.remove('on');
  if (s) return api('act', { act: { type: 'settings', pane: s.dataset.set } });
  const r = box.getBoundingClientRect();
  api('widgets', { action: 'add', kind: a.dataset.add, x: (menu.dataset.x - r.x) / r.width, y: (menu.dataset.y - r.y) / r.height }).catch(() => {});
});

export function start(isPrimary) {
  primary = isPrimary; box = $('#widgets');
  if (!primary) return;
  wire();
  api('settings/look').then(l => { look = l; load(); }); on('look', d => { look = d.look; draw(true); });
  api('status').then(s => { status = s; draw(true); }).catch(() => {});
  on('status', d => { if (d.status) { status = d.status; for (const i of W.items) if (['battery', 'phone'].includes(i.kind)) last[i.id] = 0; draw(); } });
  on('widgets', load);
  setInterval(draw, 1000);
  addEventListener('resize', () => draw());
}
