// Maps without the internet. Draws the saved vector tiles on one canvas; searches the names saved with them.
import { $, $$, api, on, ic, esc, fmtBytes, followLook, host } from '../../ui/kit.js';
import { decode } from './tiles.js';
followLook();
const cv = $('#map'), C = cv.getContext('2d'), S = 512;
let st = { areas: [], job: {}, top: 15 }, v = { x: .5, y: .35, z: 1.5 }, pin = null, spots = [], W = 0, H = 0;
const toast = t => { $('.toast')?.remove(); const d = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); document.body.append(d); setTimeout(() => d.remove(), 4000); };
const to = (lat, lon) => { const s = Math.sin(lat * Math.PI / 180); return [(lon + 180) / 360, .5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)]; };
const from = (x, y) => [Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180 / Math.PI, x * 360 - 180];

// ---- tiles: what's needed, what's there
const have = new Map(); let loading = 0; const queue = [];
function tile(z, x, y) {
  const k = `${z}/${x}/${y}`; let t = have.get(k); if (t) { t.used = performance.now(); return t; }
  t = { z, x, y, used: performance.now(), data: null, state: 'wait' }; have.set(k, t); queue.push(t); pump();
  if (have.size > 260) [...have.entries()].filter(([, a]) => a.state !== 'wait').sort((a, b) => a[1].used - b[1].used).slice(0, 80).forEach(([a]) => have.delete(a));
  return t;
}
function pump() {
  while (loading < 6 && queue.length) {
    const t = queue.pop(); loading++;
    fetch(`/api/maps/tile?z=${t.z}&x=${t.x}&y=${t.y}`).then(r => r.ok ? r.arrayBuffer() : Promise.reject(new Error())).then(b => { t.data = b.byteLength ? decode(b) : null; t.state = b.byteLength ? 'ok' : 'none'; }).catch(() => { t.state = 'none'; }).finally(() => { loading--; soon(); pump(); });
  }
}
const COLOR = {
  light: { sea: '#BFDCE8', earth: '#F6F3E7', water: '#BFDCE8', green: '#D3E6B8', field: '#ECEBD0', sand: '#F3E6BF', ice: '#F4FAFC', care: '#F6DEDB', learn: '#F1EACB', work: '#E7E3DA', walk: '#EDEADF', runway: '#DAD6CC', pitch: '#C2DDA4', town: '#EEEBDF', house: '#E2DCCB', edge: '#D1C9B2', casing: '#CFC6A8', highway: '#F2BE4E', major: '#FBE36A', minor: '#FFFFFF', path: '#B9AE8C', rail: '#A39C88', border: '#8F7F52', text: '#403A1B', halo: 'rgba(250,248,240,.92)', poi: '#6B6339', wtext: '#3D6C82' },
  dark: { sea: '#17262E', earth: '#25220F', water: '#17262E', green: '#2B3318', field: '#2B2813', sand: '#3A331B', ice: '#39423F', care: '#3A2721', learn: '#34301A', work: '#2F2B1C', walk: '#2E2A17', runway: '#3A3626', pitch: '#33401D', town: '#2A2713', house: '#38331C', edge: '#48421F', casing: '#1A1809', highway: '#A67C1E', major: '#7D7123', minor: '#4B4526', path: '#6A623B', rail: '#6E674C', border: '#A89A62', text: '#F2F1E6', halo: 'rgba(28,26,12,.9)', poi: '#CFC79C', wtext: '#8DBBD0' },
};
const dark = () => { const t = document.documentElement.dataset.theme; return t ? t === 'dark' : matchMedia('(prefers-color-scheme:dark)').matches; };
const wide = (a, z, ...stops) => { for (let i = 1; i < stops.length; i++) if (z <= stops[i][0]) { const [z0, w0] = stops[i - 1], [z1, w1] = stops[i]; return z <= z0 ? w0 : w0 * (w1 / w0) ** ((z - z0) / (z1 - z0)); } return stops.at(-1)[1]; };
const WIDE = { highway: z => wide(0, z, [4, .6], [10, 2], [14, 6], [17, 20], [19, 46]), major: z => wide(0, z, [7, .5], [11, 1.6], [14, 5], [17, 17], [19, 40]), minor: z => wide(0, z, [11, .4], [13, 1.2], [15, 4], [17, 13], [19, 32]), path: z => wide(0, z, [13, .6], [16, 1.4], [19, 4]) };

let wait = 0; const soon = () => { wait ||= requestAnimationFrame(() => { wait = 0; draw(); }); };
function size() { const r = devicePixelRatio || 1; W = innerWidth; H = innerHeight; cv.width = W * r; cv.height = H * r; soon(); }
function draw() {
  const r = devicePixelRatio || 1, k = COLOR[dark() ? 'dark' : 'light'], z = v.z, w = S * 2 ** z, ox = W / 2 - v.x * w, oy = H / 2 - v.y * w, tz = Math.max(0, Math.min(st.top, Math.floor(z + .25))), n = 2 ** tz;
  C.setTransform(r, 0, 0, r, 0, 0); C.fillStyle = k.sea; C.fillRect(0, 0, W, H);
  const use = new Map(); let miss = 0, seen = 0;
  for (let x = Math.floor(-ox / w * n); x <= Math.floor((W - ox) / w * n); x++) for (let y = Math.max(0, Math.floor(-oy / w * n)); y <= Math.min(n - 1, Math.floor((H - oy) / w * n)); y++) {
    const turn = Math.floor(x / n), X = x - turn * n; seen++; let a = tz, b = X, c = y, first = true;
    for (; a >= 0; a--, b >>= 1, c >>= 1) { const t = first || a <= 5 || a === tz - 1 ? tile(a, b, c) : have.get(`${a}/${b}/${c}`) || { state: 'none' }; if (first && t.state === 'none') miss++; if (t.state !== 'wait') first = false; if (t.state === 'ok') { use.set(`${a}/${b}/${c}/${turn}`, [t, turn]); break; } }
  }
  const groups = {}; for (const u of use.values()) (groups[u[0].z] ||= []).push(u);
  for (const gz of Object.keys(groups).map(Number).sort((a, b) => a - b)) {
    const l = groups[gz], s = w / 2 ** gz, cut = Object.keys(groups).length > 1;      // beside coarser tiles, each one stays inside its own square
    const each = (name, f) => { for (const [t, turn] of l) { const p = t.data.paths[name]; if (!p) continue; C.setTransform(r * s, 0, 0, r * s, r * (ox + (t.x + turn * 2 ** gz) * s), r * (oy + t.y * s)); if (cut) { C.save(); C.beginPath(); C.rect(0, 0, 1, 1); C.clip(); } f(p); if (cut) C.restore(); } };
    const fill = (name, c) => { C.fillStyle = c; each(name, p => C.fill(p)); }, line = (name, c, px, dash = []) => { C.strokeStyle = c; C.lineWidth = px / s; C.setLineDash(dash.map(d => d / s)); each(name, p => C.stroke(p)); C.setLineDash([]); };
    C.lineJoin = 'round'; C.lineCap = 'butt';
    fill('earth', k.earth); for (const q of ['town', 'field', 'sand', 'ice', 'green', 'care', 'learn', 'work', 'walk', 'pitch', 'runway']) fill(q, k[q]);
    fill('water', k.water); line('stream', k.water, wide(0, z, [11, .5], [17, 3])); line('river', k.water, wide(0, z, [8, .8], [17, 6]));
    if (z > 13.5) { fill('house', k.house); if (z > 15.5) line('house', k.edge, .8); }
    const detail = gz > 5 || z < 7;
    if (detail) {
      if (z > 12.5) line('path', k.path, WIDE.path(z), z > 14 ? [4, 3] : []); line('ferry', k.wtext, 1, [5, 4]);
      C.lineCap = 'round'; line('tunnel', k.casing, WIDE.minor(z) + 1); line('tunnel', k.earth, WIDE.minor(z) - .6);
      const roads = ['minor', 'major', 'highway']; if (z > 11.5) for (const q of roads) line(q, k.casing, WIDE[q](z) + (z > 14 ? 1.8 : 1)); for (const q of roads) line(q, q === 'minor' && z < 13 && !dark() ? k.casing : k[q], WIDE[q](z)); C.lineCap = 'butt';
      line('rail', k.rail, wide(0, z, [9, .5], [17, 2.4])); if (z > 14) line('rail', k.earth, wide(0, z, [14, .6], [17, 1.6]), [6, 6]);
    }
    line('border2', k.border, .7, [3, 3]); line('border', k.border, wide(0, z, [2, .8], [8, 2]));
  }
  C.setTransform(r, 0, 0, r, 0, 0); words(groups, k, z, w, ox, oy);
  if (pin) { const [x, y] = [pin.x * w + ox, pin.y * w + oy]; C.fillStyle = '#403A1B'; C.strokeStyle = '#F5E636'; C.lineWidth = 2.5; C.beginPath(); C.moveTo(x, y); C.bezierCurveTo(x - 4, y - 12, x - 13, y - 15, x - 13, y - 25); C.arc(x, y - 25, 13, Math.PI, 0); C.bezierCurveTo(x + 13, y - 15, x + 4, y - 12, x, y); C.fill(); C.stroke(); C.fillStyle = '#F5E636'; C.beginPath(); C.arc(x, y - 25, 4.5, 0, 7); C.fill(); }
  // the ruler, and a word when there's no map here
  const m = 40075016 * Math.cos(from(v.x, v.y)[0] * Math.PI / 180) / w, want = m * 110, p10 = 10 ** Math.floor(Math.log10(want)), step = [5, 2, 1].map(q => q * p10).find(q => q <= want); $('#scale span').textContent = step >= 1000 ? step / 1000 + ' km' : step + ' m'; $('#scale i').style.width = step / m + 'px';
  const none = st.areas.length && z > 7 && miss > seen * .6; $('#hint').classList.toggle('hidden', !none); if (none) $('#hint').innerHTML = `This part isn’t saved. <button class="btn small" id="gethere" style="min-height:26px">Get it</button>`;
}
// ---- names: the important ones first, and never on top of each other
const FONT = { country: [13, 700], region: [12, 600], locality: [12, 600], macrohood: [12, 500], neighbourhood: [11.5, 500] };
function words(groups, k, z, w, ox, oy) {
  const taken = [], all = [], gz = Math.max(...Object.keys(groups).map(Number)); spots = []; if (!isFinite(gz)) return;
  const free = b => { if (taken.some(t => b[0] < t[2] && b[2] > t[0] && b[1] < t[3] && b[3] > t[1])) return false; taken.push(b); return true; };
  for (const g of Object.keys(groups)) for (const [t, turn] of groups[g]) for (const l of t.data.labels) { if (+g !== gz && l.layer !== 'places') continue; if (l.layer === 'pois' && (z < 14.5 || l.min > z + 1)) continue; const x = (t.x + turn * 2 ** t.z + l.x) / 2 ** t.z * w + ox, y = (t.y + l.y) / 2 ** t.z * w + oy; if (x < -60 || y < -20 || x > W + 60 || y > H + 20) continue; if (l.kind === 'country' && z > 8) continue; if (l.kind === 'neighbourhood' && z < 12) continue; all.push({ l, x, y, p: l.layer === 'places' ? (l.kind === 'country' ? 0 : l.kind === 'region' ? 1.5 : l.kind === 'locality' ? 1 - l.rank / 20 : 3) : l.layer === 'pois' ? 5 + l.min / 20 : 2 }); }
  all.sort((a, b) => a.p - b.p); C.textAlign = 'center'; C.textBaseline = 'middle'; C.lineJoin = 'round';
  const seen = new Set(); let count = 0;
  const put = (t, x, y, c) => { C.strokeStyle = k.halo; C.lineWidth = 3.5; C.strokeText(t, x, y); C.fillStyle = c; C.fillText(t, x, y); };
  const road = []; if (z > 12.5) for (const [t, turn] of groups[gz] || []) for (const q of t.data.roads) road.push([t, turn, q]);
  for (const a of all) {
    if (count > 220) break; const { l, x, y } = a, poi = l.layer === 'pois', key = l.name + l.layer; if (seen.has(key + Math.round(x / 150) + Math.round(y / 60))) continue;
    const big = l.kind === 'locality' ? Math.min(20, 11 + l.rank * .6 + Math.max(0, z - 9) * .6) : 0, [fs, fw] = poi ? [11, 500] : l.layer === 'water' || l.layer === 'earth' ? [12, 500] : FONT[l.kind] || [12, 500], px = big || fs; C.font = `${l.layer === 'water' ? 'italic ' : ''}${fw} ${px}px Inter, sans-serif`;
    const name = l.name.length > 34 ? l.name.slice(0, 32) + '…' : l.name, tw = C.measureText(name).width / 2, dy = poi ? 11 : 0; if (!free([x - tw - 3, y - (poi ? 5 : px / 2) - 2, x + tw + 3, y + dy + px / 2 + 2])) continue;
    seen.add(key + Math.round(x / 150) + Math.round(y / 60)); count++; if (poi) { C.fillStyle = k.poi; C.beginPath(); C.arc(x, y, 3.2, 0, 7); C.fill(); } put(name, x, y + dy, poi ? k.poi : l.layer === 'water' ? k.wtext : k.text);
    spots.push({ ...l, sx: x, sy: y + dy / 2, hw: tw + 4, hh: px / 2 + dy / 2 + 4, wx: (x - ox) / w, wy: (y - oy) / w });
  }
  for (const [t, turn, q] of road) {                                    // street names lie along their street
    if (count > 320) break; if (q.k === 'minor' && z < 14.5 || q.k === 'path' && z < 16) continue; const s = w / 2 ** t.z, X = ox + (t.x + turn * 2 ** t.z) * s, Y = oy + t.y * s; C.font = `500 ${q.k === 'minor' || q.k === 'path' ? 11 : 12}px Inter, sans-serif`; const tw = C.measureText(q.name).width;
    let best = null; for (let i = 0; i < q.s.length - 1; i++) { let j = i + 1, len = 0; const [ax, ay] = q.s[i]; for (; j < q.s.length; j++) { const [bx, by] = q.s[j]; len += Math.hypot(bx - q.s[j - 1][0], by - q.s[j - 1][1]) * s; const d = Math.hypot(bx - ax, by - ay) * s; if (d < len * .985) break; if (d > tw + 10 && (!best || d > best.d)) best = { d, ax, ay, bx, by }; } }
    if (!best) continue; const x = (best.ax + best.bx) / 2 * s + X, y = (best.ay + best.by) / 2 * s + Y; if (x < 0 || y < 0 || x > W || y > H) continue; const key = q.name + Math.round(x / 260) + Math.round(y / 200); if (seen.has(key)) continue;
    let r = Math.atan2(best.by - best.ay, best.bx - best.ax); if (r > Math.PI / 2) r -= Math.PI; if (r < -Math.PI / 2) r += Math.PI; const bw = Math.abs(Math.cos(r)) * tw / 2 + 7, bh = Math.abs(Math.sin(r)) * tw / 2 + 7; if (!free([x - bw, y - bh, x + bw, y + bh])) continue;
    seen.add(key); count++; C.save(); C.translate(x, y); C.rotate(r); put(q.name, 0, 0, k.text); C.restore();
  }
}

// ---- moving around
const clampView = () => { v.z = Math.max(.6, Math.min(19, v.z)); v.y = Math.max(0, Math.min(1, v.y)); v.x -= Math.floor(v.x); };
function zoom(z, px = W / 2, py = H / 2) { const w = S * 2 ** v.z, gx = v.x + (px - W / 2) / w, gy = v.y + (py - H / 2) / w; v.z = Math.max(.6, Math.min(19, z)); const w2 = S * 2 ** v.z; v.x = gx - (px - W / 2) / w2; v.y = gy - (py - H / 2) / w2; clampView(); soon(); remember(); }
let fly = 0;
function go(lat, lon, z, quick) { const [x, y] = to(lat, lon), a = { ...v }, t0 = performance.now(), b = { x, y, z: z ?? Math.max(v.z, 14) }; cancelAnimationFrame(fly); const far = Math.hypot(x - a.x, y - a.y) * S * 2 ** Math.min(a.z, b.z) > 2500; if (quick || far || document.documentElement.dataset.motion === 'reduce') { v = b; clampView(); remember(); return soon(); } const f = t => { const q = Math.min(1, (t - t0) / 450), e = q * (2 - q); v = { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, z: a.z + (b.z - a.z) * e }; soon(); if (q < 1) fly = requestAnimationFrame(f); else remember(); }; fly = requestAnimationFrame(f); }
const remember = () => { clearTimeout(remember.t); remember.t = setTimeout(() => localStorage.setItem('map-view', JSON.stringify(v)), 400); };
const ptr = new Map(); let moved = 0, pinch = null;
cv.addEventListener('pointerdown', e => { cv.setPointerCapture(e.pointerId); cancelAnimationFrame(fly); ptr.set(e.pointerId, [e.clientX, e.clientY]); moved = 0; if (ptr.size === 2) { const [a, b] = [...ptr.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: v.z }; } });
cv.addEventListener('pointermove', e => { const o = ptr.get(e.pointerId); if (!o) { cv.style.cursor = spot(e) ? 'pointer' : 'grab'; return; } const dx = e.clientX - o[0], dy = e.clientY - o[1]; moved += Math.abs(dx) + Math.abs(dy); ptr.set(e.pointerId, [e.clientX, e.clientY]); const w = S * 2 ** v.z; v.x -= dx / w / ptr.size; v.y -= dy / w / ptr.size; clampView(); if (pinch && ptr.size === 2) { const [a, b] = [...ptr.values()]; zoom(pinch.z + Math.log2(Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d), (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); } soon(); remember(); });
const spot = e => spots.find(s => Math.abs(e.clientX - s.sx) < s.hw && Math.abs(e.clientY - s.sy) < s.hh);
const lift = e => { ptr.delete(e.pointerId); if (ptr.size < 2) pinch = null; if (e.type === 'pointerup' && moved < 6 && e.button === 0) { const s = spot(e); if (s) { pin = { x: s.wx, y: s.wy }; const [lat, lon] = from(s.wx, s.wy); card(s.name, s.kind.replace(/_/g, ' '), lat, lon); } else { pin = null; $('#card').classList.add('hidden'); } $('#hits').innerHTML = ''; soon(); } };
cv.addEventListener('pointerup', lift); cv.addEventListener('pointercancel', lift);
cv.addEventListener('wheel', e => { e.preventDefault(); zoom(v.z - e.deltaY * (e.ctrlKey ? .012 : .0035) * (e.deltaMode ? 16 : 1), e.clientX, e.clientY); }, { passive: false });
cv.addEventListener('dblclick', e => zoom(Math.round(v.z) + 1, e.clientX, e.clientY));
cv.addEventListener('contextmenu', e => { e.preventDefault(); const w = S * 2 ** v.z, x = v.x + (e.clientX - W / 2) / w, y = v.y + (e.clientY - H / 2) / w, [lat, lon] = from(x, y); pin = { x, y }; card('Marked place', '', lat, lon); soon(); });
cv.addEventListener('keydown', e => { const w = S * 2 ** v.z, m = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (m) { v.x += m[0] * 100 / w; v.y += m[1] * 100 / w; clampView(); soon(); remember(); e.preventDefault(); } else if (e.key === '+' || e.key === '=') zoom(v.z + .5); else if (e.key === '-') zoom(v.z - .5); });
$('#in').innerHTML = ic('plus'); $('#out').innerHTML = ic('minus'); $('#in').onclick = () => zoom(v.z + 1); $('#out').onclick = () => zoom(v.z - 1);
function card(name, kind, lat, lon) { const c = $('#card'); c.classList.remove('hidden'); c.innerHTML = `<div class="row"><span class="grow"><h3>${esc(name)}</h3><small>${esc(kind)}</small></span><button class="btn icon ghost" id="cx" aria-label="Close">${ic('x')}</button></div><p class="v muted" style="margin:6px 0 10px">${lat.toFixed(5)}, ${lon.toFixed(5)}</p><button class="btn" id="cc">Copy the position</button>`; $('#cx').onclick = () => { c.classList.add('hidden'); pin = null; soon(); }; $('#cc').onclick = () => navigator.clipboard.writeText(`${lat.toFixed(5)}, ${lon.toFixed(5)}`).then(() => toast('Copied')).catch(() => {}); }

// ---- finding
let turn = 0, hits = [];
$('#q').addEventListener('input', async () => { const q = $('#q').value.trim(), me = ++turn; if (q.length < 2) { $('#hits').innerHTML = ''; return; } const [lat, lon] = from(v.x, v.y), r = await api(`maps/search?q=${encodeURIComponent(q)}&lat=${lat}&lon=${lon}`).catch(() => ({ hits: [] })); if (me !== turn) return; hits = r.hits;
  $('#hits').innerHTML = hits.map((h, i) => `<button data-i="${i}">${ic('pin')}<span class="l">${esc(h.name)}<small>${esc(h.kind)}${h.km != null ? ` · ${h.km} km` : ''}</small></span></button>`).join('') || `<p class="muted small" style="padding:10px">Not in your saved maps. <button class="btn small" data-far style="min-height:26px">Look on the internet</button></p>`; });
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === 'ArrowDown') { e.preventDefault(); const b = $('#hits button'); if (b) e.key === 'Enter' ? b.click() : b.focus(); } if (e.key === 'Escape') { $('#q').value = ''; $('#hits').innerHTML = ''; } });
$('#hits').addEventListener('keydown', e => { const l = $$('#hits button'), i = l.indexOf(document.activeElement), n = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (n) { e.preventDefault(); (l[i + n] || $('#q')).focus(); } });
$('#hits').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; if ('far' in b.dataset) { const q = $('#q').value; $('#hits').innerHTML = ''; panel(true); $('#town').value = q; return towns(q); } const h = hits[+b.dataset.i]; [pin] = [(([x, y]) => ({ x, y }))(to(h.lat, h.lon))]; card(h.name, h.kind, h.lat, h.lon); $('#hits').innerHTML = ''; go(h.lat, h.lon, /country/.test(h.kind) ? 5 : /locality|region/.test(h.kind) ? 12 : 16); });

// ---- saved maps
let add = null;
const panel = show => { $('#areas').classList.toggle('hidden', !show); if (show) areas(); };
const work = j => j.name ? `<div class="item" style="display:block;padding:10px 0"><div class="row"><span class="lbl grow">${esc(j.name)}<small class="muted" style="display:block;font-size:12px">${esc(j.step || 'Starting…')} · ${fmtBytes(j.done)} of ${fmtBytes(j.total)}</small></span><button class="btn" data-a="stop">Stop</button></div><div class="meter" style="margin-top:8px"><i style="width:${j.total ? 100 * j.done / j.total : 0}%"></i></div></div>` : '';
function areas() {
  $('#areas').innerHTML = `<div class="row"><h2 class="grow">My maps</h2><button class="btn icon ghost" data-a="close" aria-label="Close">${ic('x')}</button></div>` + (st.areas.map(a => `<div class="item" style="padding:6px 0"><span class="lbl"><button data-a="go" data-id="${a.id}" style="font-weight:500;text-align:left">${esc(a.name)}</button><small>${a.km} km around · ${fmtBytes(a.size)} · map of ${esc(a.made)}</small></span><button class="btn icon ghost" data-a="del" data-id="${a.id}" aria-label="Delete">${ic('trash')}</button></div>`).join('') || '<p class="muted" style="margin:8px 0">Save a town once, and its streets and places work without the internet from then on.</p>' + (st.start?.name && !st.job.name ? `<button class="btn primary" data-a="home" style="margin-bottom:8px">Save the map around ${esc(st.start.name.split(',')[0])}</button>` : '')) + `<div id="work">${work(st.job)}</div>` + (st.job.error ? `<p class="err">${esc(st.job.error)}</p>` : '') +
    (st.job.name ? '' : `<div class="gtitle">Add a map</div><div class="row"><input class="field" id="town" placeholder="Town or village" aria-label="Town or village" autocomplete="off"><button class="btn" data-a="find">Find</button></div><div id="towns"></div>${st.areas.length ? '<button class="btn ghost" data-a="here" style="margin-top:6px">Or save what I’m looking at</button>' : ''}<div id="plan"></div>`);
  if (add) plan();
}
async function towns(q) { if (q.trim().length < 2) return; $('#towns').innerHTML = '<p class="muted small" style="padding:8px"><span class="spin" style="display:inline-block"></span></p>'; try { const l = (await api('widgets/places?q=' + encodeURIComponent(q.trim()))), r = l.places || l; $('#towns').innerHTML = r.length ? r.map((p, i) => `<button class="item" data-a="pick" data-i="${i}" style="padding:6px 8px;min-height:0;border-radius:10px;border:0">${esc(p.name)}</button>`).join('') : '<p class="muted small" style="padding:8px">No such place. Check the spelling.</p>'; towns.l = r; } catch (e) { $('#towns').innerHTML = `<p class="err" style="padding:0 8px">${esc(e.message)}</p>`; } }
let planTurn = 0;
async function plan() {
  const me = ++planTurn, box = $('#plan'); if (!box) return;
  box.innerHTML = `<div class="gtitle">${esc(add.name)}</div><div class="seg" role="group">${[5, 10, 25, 50].map(k => `<button data-a="km" data-v="${k}" aria-pressed="${k === add.km}">${k} km</button>`).join('')}</div><p class="muted small" id="size" style="margin:8px 2px"><span class="spin" style="display:inline-block;width:12px;height:12px"></span> Finding out how big it is…</p><button class="btn primary" data-a="get" id="get" disabled style="width:100%">Save this map</button>`;
  try { const r = await api('maps/plan', add); if (me !== planTurn || !$('#size')) return; $('#size').textContent = r.tiles ? `${fmtBytes(r.size)} to download. Everything up to ${add.km} km around.` : 'You have all of this already.'; $('#get').disabled = false; } catch (e) { if (me === planTurn && $('#size')) { $('#size').className = 'err'; $('#size').textContent = e.message; } }
}
$('#areas').addEventListener('click', async e => {
  const b = e.target.closest('[data-a]'); if (!b) return; const a = b.dataset.a;
  if (a === 'close') { add = null; panel(false); } if (a === 'stop') api('maps/cancel', {}); if (a === 'find') towns($('#town').value);
  if (a === 'go') { const x = st.areas.find(q => q.id === +b.dataset.id); go(x.lat, x.lon, 12.5); } if (a === 'km') { add.km = +b.dataset.v; plan(); }
  if (a === 'home') { add = { name: st.start.name.split(',')[0], lat: st.start.lat, lon: st.start.lon, km: 10 }; plan(); }
  if (a === 'pick') { const p = towns.l[+b.dataset.i]; add = { name: p.name.split(',')[0], lat: p.lat, lon: p.lon, km: 10 }; $('#towns').innerHTML = ''; plan(); }
  if (a === 'here') { const [lat, lon] = from(v.x, v.y); add = { name: 'Around ' + (spots.find(s => s.layer === 'places' && s.kind === 'locality')?.name || `${lat.toFixed(2)}, ${lon.toFixed(2)}`), lat, lon, km: 10 }; plan(); }
  if (a === 'del') { const x = st.areas.find(q => q.id === +b.dataset.id); if (confirm(`Delete the map of ${x.name}? You can get it again later.`)) { b.disabled = true; try { st = await api('maps/remove', { id: x.id }); have.clear(); areas(); soon(); } catch (y) { toast(y.message); } } }
  if (a === 'get') { b.disabled = true; try { st = await api('maps/add', {}); const p = add; add = null; go(p.lat, p.lon, 12.5, true); areas(); } catch (y) { toast(y.message); b.disabled = false; } }
});
$('#areas').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.id === 'town') towns(e.target.value); });
$('#hint').addEventListener('click', e => { if (e.target.id === 'gethere') { panel(true); $('[data-a="here"]')?.click(); } });
$('#open').onclick = () => panel($('#areas').classList.contains('hidden'));
on('maps', async d => { if (d.world) { have.clear(); soon(); } const was = st.job.name; st.job = d.job; if (was && !d.job.name) { st = await api('maps'); have.clear(); soon(); if (!st.job.error) toast('The map is saved'); if (!$('#areas').classList.contains('hidden')) areas(); } else if ($('#work') && was) $('#work').innerHTML = work(d.job); else if (!$('#areas').classList.contains('hidden')) areas(); });
on('look', () => setTimeout(soon, 50)); addEventListener('resize', size);
(async () => {
  st = await api('maps'); size(); try { const s = JSON.parse(localStorage.getItem('map-view')); if (s && isFinite(s.x + s.y + s.z)) v = s; else throw 0; } catch { const a = st.areas[0] || st.start; if (a) go(a.lat, a.lon, st.areas.length ? 12.5 : 5, true); }
  soon(); if (!st.areas.length) { panel(true); api('maps/world', {}).catch(() => {}); } host({ type: 'ready', title: 'Maps' });
})();
