// DoodleOS UI kit: talks to doodled (the system service) and to the native host window.
// Every surface and built-in app imports this file.

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const fmtBytes = b => { if (b == null) return ''; const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; while (b >= 1000 && i < 4) { b /= 1000; i++ } return `${b.toFixed(b < 10 && i ? 1 : 0)} ${u[i]}` };

// ---- system service API ----
let reauthing = false;
export async function api(path, body) {
  const r = await fetch('/api/' + path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const t = await r.text(); let j; try { j = t ? JSON.parse(t) : {} } catch { j = { error: t } }
  if (r.status === 403 && !reauthing) { reauthing = true; host({ type: 'reauth', path: location.pathname + location.search + location.hash }); }  // doodled restarted: the window fetches a fresh session
  if (!r.ok) { const e = new Error(j.error || r.statusText); e.status = r.status; e.data = j; throw e }
  return j;
}

/** Sends a file to doodled as it is (kinds: fonts, calendar, pad, pad-picture). */
export async function upload(kind, file, name = file.name || 'file') {
  const r = await fetch(`/api/upload/${kind}?name=${encodeURIComponent(name)}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
  const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || r.statusText); return j;
}

// ---- clicks that land while the page redraws itself ----
// Pages rebuild their HTML when live data arrives (a scan, a job, the sound level…). If that happens between pressing
// and releasing the mouse, the button that was pressed is gone, and WebKit sends the click to the container instead,
// so nothing happens ("the button didn't work"). Then the same button, freshly drawn under the pointer, is clicked.
// Only when the click really got lost, never for a drag, and never when the press itself removed the button.
if (typeof document !== 'undefined' && typeof addEventListener === 'function') {   // not when tools load this file in Node
  const ACTIONABLE = 'button, a[href], [role="button"], [role="switch"], [role="tab"], [role="menuitem"], [role="option"], [data-k], input[type="checkbox"], input[type="radio"], label, summary';
  const sameAs = el => [el.tagName, el.id, el.className, el.getAttribute('data-k'), el.getAttribute('data-v'), el.getAttribute('data-id'), el.getAttribute('data-a'),
    el.getAttribute('href'), el.getAttribute('aria-label'), el.getAttribute('name'), el.getAttribute('value'), (el.textContent || '').trim().slice(0, 120)].join('\u0001');
  let pressed = null;
  addEventListener('pointerdown', e => {
    pressed = null;
    if (e.button !== 0 || !e.isPrimary || !(e.target instanceof Element)) return;
    const el = e.target.closest(ACTIONABLE);
    if (!el) return;
    const p = pressed = { el, sig: sameAs(el), x: e.clientX, y: e.clientY };
    setTimeout(() => { if (pressed === p && !el.isConnected) pressed = null; }, 0);   // the press itself changed the page: that's on purpose
  }, true);
  addEventListener('pointerup', e => {
    const p = pressed; pressed = null;
    if (!p || p.el.isConnected || e.button !== 0 || Math.hypot(e.clientX - p.x, e.clientY - p.y) > 8) return;
    const now = document.elementFromPoint(e.clientX, e.clientY)?.closest(ACTIONABLE);
    if (!now || now === p.el || now.disabled || now.getAttribute('aria-disabled') === 'true' || sameAs(now) !== p.sig) return;
    let got = false;
    const seen = c => { if (c.isTrusted && c.target instanceof Element && c.target.closest(ACTIONABLE)) got = true; };
    addEventListener('click', seen, true);
    setTimeout(() => { removeEventListener('click', seen, true); if (!got && now.isConnected) now.click(); }, 0);
  }, true);
}

// ---- live events from doodled (Server-Sent Events) ----
export const SHOT = (() => { try { return /[?&]shot=/.test(location.search + window.top.location.search); } catch { return false; } })();
if (SHOT) document.documentElement.classList.add('shot');
const handlers = {};
let es;
export function on(type, fn) {
  (handlers[type] ||= []).push(fn);
  if (SHOT) return;   // screenshot previews: no live connection (headless Chrome would wait for it forever)
  if (es) return;
  const deliver = raw => {
    let d; try { d = JSON.parse(raw) } catch { return }
    if (d.type === '_lost') return void api('ping').catch(() => {});   // a 403 here renews the session (see api)
    if (d.type === '_again' && /^\/surfaces\/(bar|dock|background)/.test(location.pathname)) return location.reload();   // things were missed
    if (d.type[0] === '_') return void (there = true);
    (handlers[d.type] || []).forEach(f => f(d)); (handlers['*'] || []).forEach(f => f(d));
  };
  let there = false;
  const own = () => {
    es = new EventSource('/api/events');
    es.onmessage = m => deliver(m.data);
    es.onerror = () => es.readyState === EventSource.CLOSED && deliver('{"type":"_lost"}');
  };
  try {                                   // shared with the other pages of this process: one connection in total
    const w = es = new SharedWorker(new URL('./events-worker.js', import.meta.url));
    w.port.onmessage = m => deliver(m.data);
    w.port.start();
    addEventListener('pagehide', () => w.port.postMessage('bye'));
    setTimeout(() => { if (!there) { w.port.postMessage('bye'); w.port.onmessage = null; own(); } }, 8000);   // it never started
  } catch { own(); }
}

// ---- native host (GTK + WebKit window) ----
// The host injects window.webkit.messageHandlers.doodle. In a normal browser (development) we fall back to postMessage.
export function host(msg) {
  try { window.webkit.messageHandlers.doodle.postMessage(JSON.stringify(msg)); return true } catch { }
  if (window.parent !== window) window.parent.postMessage({ doodleHost: msg }, '*');
  return false;
}
/** Enter in a field presses the button that belongs to it: the yellow one nearby, or the only one. Fields that save by
    themselves (data-k) and filters are left alone. */
export function enterPresses(root, within = '') {
  root.addEventListener('keydown', e => {
    const i = e.target;
    if (e.key !== 'Enter' || e.isComposing || e.defaultPrevented || !i.matches?.('input.field:not([data-k]):not([data-filter]):not([data-noenter])') || (within && !i.closest(within))) return;
    for (let b = i.closest('.pw,.item,.form,.group'); b && root.contains(b); b = b.parentElement?.closest('.pw,.item,.form,.group')) {
      const all = [...b.querySelectorAll('button.btn:not(.icon):not([disabled])')], yes = all.filter(x => x.classList.contains('primary'));
      const go = yes.length === 1 ? yes[0] : all.length === 1 && !all[0].classList.contains('danger') ? all[0] : null;
      if (go) { e.preventDefault(); return go.click(); }
      if (all.length) return;
    }
  });
}
export const isDev = () => !window.webkit?.messageHandlers?.doodle;

// ---- appearance: follows Settings live ----
export async function applyLook(s) {
  const r = document.documentElement;
  const a = s || await api('settings/look').catch(() => ({}));
  if (a.theme === 'light' || a.theme === 'dark') r.dataset.theme = a.theme; else r.removeAttribute('data-theme');
  r.dataset.text = a.text_size || 'normal';
  r.dataset.contrast = a.high_contrast ? 'high' : 'normal';
  r.dataset.motion = a.reduce_motion || a.light ? 'reduce' : 'normal';
  r.dataset.light = a.light ? 'yes' : 'no';
  if (typeof a.dark === 'boolean') host({ type: 'look', dark: a.dark });      // the window's own title bar
  const c = /^#[0-9a-f]{6}$/i.test(a.accent || '') && a.accent.toUpperCase() !== '#F5E636' ? a.accent : '';
  c ? r.style.setProperty('--y', c) : r.style.removeProperty('--y');
  c ? r.style.setProperty('--cream', `color-mix(in srgb, ${c} 45%, #fff)`) : r.style.removeProperty('--cream');
  return a;
}
export function followLook() { applyLook(); on('look', d => applyLook(d.look)) }

// ---- icons: 24px line glyphs ----
const P = {
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
  wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.3a9.5 9.5 0 0 1 13 0M8.6 15.6a5 5 0 0 1 6.8 0"/><circle cx="12" cy="19" r="1.2" fill="currentColor"/>',
  wifioff: '<path d="M3 3l18 18M8.6 15.6a5 5 0 0 1 6.8 0M5.5 12.3a9.5 9.5 0 0 1 4-2.2M2.5 9a14 14 0 0 1 5-3M13.5 6.6a14 14 0 0 1 8 2.4"/>',
  bt: '<path d="M7 7l10 10-5 4V3l5 4L7 17"/>',
  vol: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>',
  mute: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4zM16 9.5l5 5M21 9.5l-5 5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
  bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0"/>',
  belloff: '<path d="M3 3l18 18M6 16V11a6 6 0 0 1 .7-2.8M9 5.7A6 6 0 0 1 18 11v4M4.5 18H17M10 20.5a2 2 0 0 0 4 0"/>',
  battery: '<rect x="2.5" y="7" width="17" height="10" rx="2.5"/><path d="M21.5 10.5v3"/>',
  plug: '<path d="M9 3v5M15 3v5M6.5 8h11v3a5.5 5.5 0 0 1-11 0zM12 16.5V21"/>',
  grid: '<rect x="4" y="4" width="6" height="6" rx="1.5"/><rect x="14" y="4" width="6" height="6" rx="1.5"/><rect x="4" y="14" width="6" height="6" rx="1.5"/><rect x="14" y="14" width="6" height="6" rx="1.5"/>',
  clip: '<rect x="6" y="4.5" width="12" height="16" rx="2.5"/><path d="M9.5 4.5V3.5h5v1M9.5 10h5M9.5 14h5"/>',
  power: '<path d="M12 3v8M7 6.3a7.5 7.5 0 1 0 10 0"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
  restart: '<path d="M20 12a8 8 0 1 1-2.4-5.7M20 4v4.5h-4.5"/>',
  sleep: '<path d="M14 4h6l-6 7h6M4 13h5l-5 6h5"/>',
  logout: '<path d="M14 4h4.5a1.5 1.5 0 0 1 1.5 1.5v13a1.5 1.5 0 0 1-1.5 1.5H14M10 16l-4-4 4-4M6 12h10"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>', check: '<path d="M5 12.5l4.5 4.5L19 7"/>', plus: '<path d="M12 5v14M5 12h14"/>', code: '<path d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5M13.5 4.5l-3 15"/>', usb: '<path d="M12 21V5M9 7.5L12 3l3 4.5M12 17l-5-3v-3M12 14l5-2.5V9"/><circle cx="7" cy="9.5" r="1.5"/><path d="M15.5 6.5h3V9h-3z"/>', minus: '<path d="M5 12h14"/>',
  pin: '<path d="M9 4h6l-1 5 3 3H7l3-3zM12 12v8"/>', trash: '<path d="M4.5 7h15M9 7V4.5h6V7M6.5 7l1 13h9l1-13"/>',
  sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M18.5 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"/>',
  bolt: '<path d="M13 2.5L5 13.5h6l-1 8 8-11h-6z"/>', calc: '<rect x="5" y="3" width="14" height="18" rx="2.5"/><path d="M8.5 7h7M8.5 11.5h1M12 11.5h0M15.5 11.5h0M8.5 15.5h1M15.5 15.5h0"/>',
  file: '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/>', folder: '<path d="M3 6.5h6l2 2h10v10.5H3z"/>', image: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><circle cx="9" cy="10" r="1.8"/><path d="M4 18l5.5-5 4 3.5L17 13l4 4"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
  display: '<rect x="3" y="4" width="18" height="12.5" rx="2"/><path d="M8.5 20.5h7M12 16.5v4"/>',
  keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6.5 10h1M10 10h1M13.5 10h1M17 10h.5M7 14h10"/>',
  mouse: '<rect x="6.5" y="3" width="11" height="18" rx="5.5"/><path d="M12 7v3"/>',
  user: '<circle cx="12" cy="8.5" r="4"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/>',
  shield: '<path d="M12 3l7.5 3v5.5c0 4.5-3.2 8-7.5 9.5-4.3-1.5-7.5-5-7.5-9.5V6z"/>',
  bug: '<path d="M9 7.5a3 3 0 0 1 6 0"/><rect x="7" y="7.5" width="10" height="12" rx="5"/><path d="M12 11v8.5M3.5 13H7M17 13h3.5M5 7.5l2.2 1.8M19 7.5l-2.2 1.8M5 19l2.4-2M19 19l-2.4-2"/>',
  disk: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M7 15h.01M11 15h6"/>',
  download: '<path d="M12 3.5v11M7.5 10l4.5 4.5 4.5-4.5M4.5 19.5h15"/>', update: '<path d="M4 12a8 8 0 0 1 14-5.3L20 9M20 4v5h-5M20 12a8 8 0 0 1-14 5.3L4 15M4 20v-5h5"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>', globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.8 3.5 5.6 3.5 8.5s-1 5.7-3.5 8.5c-2.5-2.8-3.5-5.6-3.5-8.5s1-5.7 3.5-8.5z"/>',
  access: '<circle cx="12" cy="4.5" r="1.8"/><path d="M5 8.5l7 1.5 7-1.5M12 10v4.5l-3 6M12 14.5l3 6"/>',
  apps: '<rect x="4" y="4" width="7" height="7" rx="2"/><rect x="13" y="4" width="7" height="7" rx="2"/><rect x="4" y="13" width="7" height="7" rx="2"/><path d="M16.5 13.5v6M13.5 16.5h6"/>',
  window: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M3 8.5h18"/>', printer: '<path d="M7 9V3.5h10V9M7 17H4.5V9h15v8H17M7 14h10v6.5H7z"/>',
  more: '<path d="M6 12v.01M12 12v.01M18 12v.01" stroke-width="3"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.5v.01"/>', play: '<path d="M8 5.5v13l10.5-6.5z"/>', pause: '<path d="M8 5v14M16 5v14"/>',
  next: '<path d="M6 5.5v13l9-6.5zM18 5v14"/>', prev: '<path d="M18 5.5v13l-9-6.5zM6 5v14"/>', mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/>',
  camera: '<path d="M3.5 7.5h4l2-2.5h5l2 2.5h4v12h-17z"/><circle cx="12" cy="13" r="3.5"/>', screenshot: '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/>',
  ai: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>', back: '<path d="M15 5l-7 7 7 7"/>', dots: '<circle cx="5.5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18.5" cy="12" r="1.3"/>',
  game: '<path d="M7.5 7.5h9a5 5 0 0 1 4.9 6l-.7 3.4a2.2 2.2 0 0 1-3.9.8L15 15.5H9l-1.8 2.2a2.2 2.2 0 0 1-3.9-.8L2.6 13.5a5 5 0 0 1 4.9-6z"/><path d="M8 10v3M6.5 11.5h3M15.5 10.5v.01M17 12.5v.01"/>',
  record: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3.6" fill="currentColor"/>', stop: '<rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="currentColor"/>',
  area: '<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4" stroke-dasharray="3 2.4"/>', phone: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
  cloud: '<path d="M7 18.5a4.5 4.5 0 0 1-.6-8.96 6 6 0 0 1 11.5 1.2A3.9 3.9 0 0 1 17.5 18.5z"/>', heart: '<path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.2 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z"/>',
  star: '<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z"/>', leaf: '<path d="M5 19C5 9 11 5 20 5c0 9-4 15-12 14M5 19c2-5 5-8 9-9.5"/>',
  key: '<circle cx="8" cy="15.5" r="4"/><path d="M11 12.5L19.5 4M16 7.5l2.5 2.5M13.5 10l1.8 1.8"/>', family: '<circle cx="8" cy="7.5" r="3"/><circle cx="17" cy="10.5" r="2.2"/><path d="M2.5 19.5a5.5 5.5 0 0 1 11 0M13.5 19.5a3.7 3.7 0 0 1 7.2 0"/>',
  help: '<circle cx="12" cy="12" r="8.5"/><path d="M9.5 9.7a2.6 2.6 0 1 1 3.7 2.4c-.8.4-1.2.9-1.2 1.8M12 16.6v.01"/>', pen: '<path d="M4 20l1-4.5L16.5 4l3.5 3.5L8.5 19z"/><path d="M14 6.5L17.5 10"/>',
  rain: '<path d="M7 14.5a4 4 0 0 1-.5-7.95 5.4 5.4 0 0 1 10.3 1.1A3.5 3.5 0 0 1 17 14.5zM8.5 17.5l-1 3M12.5 17.5l-1 3M16.5 17.5l-1 3"/>', snow: '<path d="M7 13.5a4 4 0 0 1-.5-7.95 5.4 5.4 0 0 1 10.3 1.1A3.5 3.5 0 0 1 17 13.5zM8 17.5v.01M12 17.5v.01M16 17.5v.01M10 20.5v.01M14 20.5v.01"/>',
  storm: '<path d="M7 14a4 4 0 0 1-.5-7.95 5.4 5.4 0 0 1 10.3 1.1A3.5 3.5 0 0 1 17 14M13 11.5l-3 5h3.5l-2.5 4.5"/>', fog: '<path d="M7 12.5a4 4 0 0 1-.5-7.95 5.4 5.4 0 0 1 10.3 1.1A3.5 3.5 0 0 1 17 12.5M4 16h16M7 19.5h10"/>',
  translate: '<path d="M3.5 5.5h10M8.5 3.5v2M5.5 5.5c.8 3.5 3.5 6.5 7 8M11.5 5.5c-.8 3.5-3.5 6.5-7 8M13 20.5l4-9.5 4 9.5M14.3 17.5h5.4"/>',
};
export const ic = (n, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${P[n] || P.dots}</svg>`;

// Built-in app tiles (rounded squares in the palette). Third-party apps use their own icon files.
const T = (f, g) => `<svg viewBox="0 0 48 48" aria-hidden="true"><rect x="2" y="2" width="44" height="44" rx="13" fill="${f}"/>${g}</svg>`;
const L = c => `fill="none" stroke="${c}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"`;
const O = '#403A1B', Y = '#F5E636', C = '#FFF8A8';
export const TILES = {
  'doodle-settings': T(C, `<circle cx="24" cy="24" r="7" ${L(O)}/><path d="M24 12v4M24 32v4M12 24h4M32 24h4M15.5 15.5l2.8 2.8M29.7 29.7l2.8 2.8M32.5 15.5l-2.8 2.8M18.3 29.7l-2.8 2.8" ${L(O)}/>`),
  'doodle-assistant': T(Y, `<circle cx="19.5" cy="22" r="2.2" fill="${O}"/><circle cx="28.5" cy="22" r="2.2" fill="${O}"/><path d="M20 29q4 3.5 8 0" ${L(O)}/>`),
  'doodle-launchpad': T(O, `<rect x="14" y="14" width="8" height="8" rx="2" fill="${Y}"/><rect x="26" y="14" width="8" height="8" rx="2" fill="${C}"/><rect x="14" y="26" width="8" height="8" rx="2" fill="${C}"/><rect x="26" y="26" width="8" height="8" rx="2" fill="${Y}"/>`),
  'doodle-files': T(Y, `<path d="M12 16h8l3 3h13v14H12z" fill="${C}" stroke="${O}" stroke-width="2.4" stroke-linejoin="round"/>`),
  'doodle-terminal': T(O, `<path d="M15 19l5 5-5 5M24 30h9" ${L(Y)}/>`),
  'doodle-store': T(Y, `<path d="M14 19h20l-2 15H16z" ${L(O)}/><path d="M19 19a5 5 0 0 1 10 0" ${L(O)}/>`),
  'doodle-installer': T(O, `<path d="M24 12v15M18 21l6 6 6-6M14 34h20" ${L(Y)}/>`),
  'doodle-preview': T(C, `<path d="M10 24s5-8.5 14-8.5S38 24 38 24s-5 8.5-14 8.5S10 24 10 24z" ${L(O)}/><circle cx="24" cy="24" r="3.6" fill="${O}"/>`),
  'doodle-calendar': T(C, `<rect x="13" y="14" width="22" height="21" rx="4" ${L(O)}/><path d="M13 21h22M19 11.500v5M29 11.500v5" ${L(O)}/><circle cx="24" cy="28" r="2.8" fill="${O}"/>`),
  'doodle-pad': T(Y, `<path d="M13 33c4-9 7 1 11-5s5-3 5-1" ${L(O)}/><path d="M25 22l8.5-9.5 3 2.700L28 24.500l-4 1z" fill="${C}" stroke="${O}" stroke-width="2.2" stroke-linejoin="round"/>`),
  'doodle-passwords': T(O, `<circle cx="19" cy="28" r="6" ${L(Y)}/><path d="M23.5 23.500L34 13M30 17l3.5 3.5" ${L(Y)}/>`),
  'doodle-phone': T(Y, `<rect x="16" y="11" width="16" height="26" rx="4" fill="${C}" stroke="${O}" stroke-width="2.6"/><path d="M22 33h4" ${L(O)}/><path d="M20.500 22.500q3.500-3.500 7 0M23 25.700q1-1 2 0" ${L(O)}/>`),
  'doodle-maps': T(C, `<path d="M24 35s9-8.2 9-14.500a9 9 0 0 0-18 0C15 26.8 24 35 24 35z" fill="${Y}" stroke="${O}" stroke-width="2.6" stroke-linejoin="round"/><circle cx="24" cy="20.5" r="3.2" fill="${O}"/>`),
  'doodle-scanner': T(Y, `<path d="M16 20v-7h16v7M14 20h20a2 2 0 0 1 2 2v8h-5M17 30h-5v-8a2 2 0 0 1 2-2" ${L(O)}/><rect x="17" y="26" width="14" height="9.5" rx="1" fill="${C}" stroke="${O}" stroke-width="2.6" stroke-linejoin="round"/>`),
  'doodle-mover': T(C, `<rect x="10" y="14" width="12" height="16" rx="3" ${L(O)}/><rect x="27" y="18" width="12" height="16" rx="3" fill="${Y}" stroke="${O}" stroke-width="2.6"/><path d="M17 36h6M20.500 33.500L23 36l-2.500 2.500M26 12h6" ${L(O)}/>`),
  'doodle-versions': T(C, `<path d="M14 24a10.500 10.500 0 1 0 3.300-7.600" ${L(O)}/><path d="M17 11v6h6" ${L(O)}/><path d="M24.500 18.500V25l4.500 2.600" ${L(O)}/><circle cx="24.500" cy="25" r="2.200" fill="${Y}" stroke="${O}" stroke-width="1.800"/>`),
  'doodle-trim': T(Y, `<rect x="11" y="15" width="26" height="18" rx="4" fill="${C}" stroke="${O}" stroke-width="2.6"/><path d="M18 15v18M30 15v18" ${L(O)}/><path d="M22.500 21.500l4 2.500-4 2.500z" fill="${O}"/>`),
  'doodle-photos': T(C, `<rect x="12" y="14" width="24" height="20" rx="4" fill="${Y}" stroke="${O}" stroke-width="2.6"/><path d="M13 31l7-7 5 5 4-4 6.500 6" ${L(O)}/><circle cx="29.500" cy="20" r="2.200" fill="${O}"/>`),
  'doodle-archive': T(Y, `<rect x="12" y="17" width="24" height="18" rx="3" fill="${C}" stroke="${O}" stroke-width="2.6"/><path d="M14 17l3-5h14l3 5" fill="${C}" stroke="${O}" stroke-width="2.6" stroke-linejoin="round"/><path d="M24 21v8M20.500 25.500L24 29l3.500-3.500" ${L(O)}/>`),
  'doodle-pdf': T(C, `<path d="M15 11h12l7 7v19H15z" fill="${Y}" stroke="${O}" stroke-width="2.6" stroke-linejoin="round"/><path d="M27 11v7h7" ${L(O)}/><path d="M19 31c2-6 4-6 4-2.500s2 3 3.500 0 2.500-1.500 3.500.500" ${L(O)}/>`),
  'doodle-web': T(C, `<circle cx="24" cy="24" r="11" fill="${Y}" stroke="${O}" stroke-width="2.6"/><path d="M13 24h22M24 13c-6 6-6 16 0 22M24 13c6 6 6 16 0 22" ${L(O)}/>`),
  'doodle-file': T(C, `<path d="M15 11h12l7 7v19H15z" fill="${Y}" stroke="${O}" stroke-width="2.6" stroke-linejoin="round"/><path d="M27 11v7h7M19.500 24.500h9M19.500 30h9" ${L(O)}/>`),
  'doodle-jobs': T(Y, `<rect x="13" y="12" width="22" height="24" rx="4" fill="${C}" stroke="${O}" stroke-width="2.6"/><path d="M17.500 19.500l1.700 1.700 3-3.400M17.500 28.500l1.700 1.700 3-3.400M26 20h4.500M26 29h4.500" ${L(O)}/>`),
  'doodle-whatsnew': T(Y, `<path d="M24 12l2.8 8.200L35 23l-8.2 2.800L24 34l-2.8-8.200L13 23l8.2-2.800z" fill="${C}" stroke="${O}" stroke-width="2.4" stroke-linejoin="round"/>`),
  'doodle-notes': T(Y, `<rect x="14" y="11" width="20" height="26" rx="4" fill="${C}" stroke="${O}" stroke-width="2.6"/><path d="M19 19h10M19 24.500h10M19 30h6" ${L(O)}/>`),
  'doodle-clock': T(C, `<circle cx="24" cy="24" r="11.500" fill="${Y}" stroke="${O}" stroke-width="2.6"/><path d="M24 17v7l4.500 3" ${L(O)}/>`),
  'doodle-weather': T(C, `<circle cx="20" cy="20" r="6" fill="${Y}" stroke="${O}" stroke-width="2.4"/><path d="M18 34h13a5 5 0 0 0 0-10 7 7 0 0 0-13 2 4 4 0 0 0 0 8z" fill="${C}" stroke="${O}" stroke-width="2.4" stroke-linejoin="round"/>`),
  'doodle-music': T(Y, `<path d="M21 31V15l12-3v16" ${L(O)}/><circle cx="18" cy="31" r="3.500" fill="${C}" stroke="${O}" stroke-width="2.4"/><circle cx="30" cy="28" r="3.500" fill="${C}" stroke="${O}" stroke-width="2.4"/>`),
  'doodle-setup': T(Y, `<path d="M16 25l6 6 10-13" ${L(O)}/>`),
};
export const tile = id => TILES[id] || null;

// App icon element: built-in tile, or the icon file doodled resolves from the icon theme.
export function appIcon(app, size = 48) {
  const t = tile(app.id?.replace(/\.desktop$/, ''));
  if (t) return `<span class="appic" style="width:${size}px;height:${size}px;display:inline-block">${t}</span>`;
  return `<img class="appic" style="width:${size}px;height:${size}px" src="/api/icon?name=${encodeURIComponent(app.icon || 'application-x-executable')}&size=${size * 2}" alt="" loading="lazy">`;  // doodled always answers with an image (a generic one if the name is unknown)
}

// The colours DoodleOS comes in (Settings › Appearance and the welcome app).
export const ACCENTS = [['#F5E636', 'Sunny'], ['#FFC46B', 'Apricot'], ['#FFB0A1', 'Coral'], ['#F7B3D2', 'Blossom'], ['#CDBBFF', 'Lilac'], ['#A9CCFF', 'Sky'], ['#9BE3D8', 'Lagoon'], ['#B9E38D', 'Meadow'], ['#E3DCC8', 'Sand']];
