// Doodle Pad: draw and write by hand. A page is a list of strokes on paper without edges; pens with pressure write thicker and thinner.
import { $, api, ic, esc, followLook, host, upload } from '../../ui/kit.js';
followLook();
const g = d => `<svg class="ic" viewBox="0 0 24 24">${d}</svg>`;
const TOOLS = [['pen', 'Pen (P)', g('<path d="M4 20l1.2-4.6L16.6 4a1.6 1.6 0 0 1 2.3 0L20 5.1a1.6 1.6 0 0 1 0 2.3L8.600 18.800z"/><path d="M14.500 6.200l3.300 3.300"/>')], ['marker', 'Highlighter (H)', g('<path d="M8 15l-3 5h6l1.500-2"/><path d="M8 15l8.500-11 4.500 3.500L12.500 18z"/>')], ['eraser', 'Eraser (E)', g('<path d="M8.500 19.500L4 15a1.500 1.500 0 0 1 0-2l8.500-8.500a1.500 1.500 0 0 1 2 0L19.500 9.500a1.500 1.500 0 0 1 0 2l-8 8z"/><path d="M8.500 9L15 15.500M8.500 19.500H20"/>')],
  ['line', 'Straight line (L)', g('<path d="M5 19L19 5"/>')], ['arrow', 'Arrow (A)', g('<path d="M5 19L19 5M10 5h9v9"/>')], ['box', 'Rectangle (R)', g('<rect x="4.500" y="6" width="15" height="12" rx="1.500"/>')], ['oval', 'Circle (O)', g('<ellipse cx="12" cy="12" rx="8" ry="6.500"/>')], ['text', 'Text (T)', g('<path d="M5 7V5h14v2M12 5v14M9 19h6"/>')], ['hand', 'Move the paper (Space)', g('<path d="M12 3v18M3 12h18M12 3l-2.500 2.500M12 3l2.500 2.500M12 21l-2.500-2.500M12 21l2.500-2.500M3 12l2.500-2.500M3 12l2.500 2.500M21 12l-2.500-2.500M21 12l-2.500 2.500"/>')]];
const INK = ['#403A1B', '#1F5FBF', '#C8402F', '#2E8B57', '#F5E636'], SIZES = [2, 4, 8, 16];
let page = { id: null, name: 'Page', paper: 'plain', strokes: [] }, undo = [], redo = [], view = { x: 0, y: 0, z: 1 }, dirty = false, saving = null;
let tool = 'pen', colour = INK[0], size = 4, live = null, penSeen = 0, space = false;
const base = $('#base'), top = $('#live'), B = base.getContext('2d'), L = top.getContext('2d'), area = $('#area');
const toast = t => { $('.toast')?.remove(); const d = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); document.body.append(d); setTimeout(() => d.remove(), 3500); };

// ---- drawing
function fit() { const r = devicePixelRatio || 1, w = area.clientWidth, h = area.clientHeight; for (const c of [base, top]) { c.width = w * r; c.height = h * r; } draw(); }
const setup = (c, v = view) => { const r = devicePixelRatio || 1; c.setTransform(r * v.z, 0, 0, r * v.z, -v.x * v.z * r, -v.y * v.z * r); };
function clear(c) { c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, c.canvas.width, c.canvas.height); }
function paper(c, x0, y0, x1, y1, z) {
  const k = page.paper; if (k === 'plain') return;
  let s = k === 'lines' ? 40 : 30; while (s * z < 9) s *= 4;
  c.strokeStyle = '#C9D6E3'; c.fillStyle = '#B4BFCA'; c.lineWidth = 1 / z; c.beginPath();
  for (let y = Math.floor(y0 / s) * s; y < y1; y += s) { if (k === 'dots') for (let x = Math.floor(x0 / s) * s; x < x1; x += s) c.fillRect(x - .8, y - .8, 1.6, 1.6); else { c.moveTo(x0, y); c.lineTo(x1, y); } }
  if (k === 'grid') for (let x = Math.floor(x0 / s) * s; x < x1; x += s) { c.moveTo(x, y0); c.lineTo(x, y1); }
  c.stroke();
}
function stroke(c, s) {
  const p = s.p; c.lineCap = c.lineJoin = 'round'; c.strokeStyle = c.fillStyle = s.c; c.globalAlpha = s.t === 'marker' ? .38 : 1; c.globalCompositeOperation = s.t === 'marker' ? 'multiply' : 'source-over';
  if (s.t === 'text') { c.font = `${s.w * 5 + 8}px Inter, sans-serif`; c.textBaseline = 'top'; s.s.split('\n').forEach((l, i) => c.fillText(l, p[0], p[1] + i * (s.w * 5 + 8) * 1.25)); }
  else if (s.t === 'pen' || s.t === 'marker') {
    const w = s.t === 'marker' ? s.w * 3.5 : s.w;
    if (p.length <= 3) { c.beginPath(); c.arc(p[0], p[1], w * (s.t === 'marker' ? .5 : .25 + .5 * p[2]), 0, 7); c.fill(); }
    else if (s.t === 'marker' || s.flat) { c.lineWidth = w; c.beginPath(); c.moveTo(p[0], p[1]); for (let i = 3; i < p.length - 3; i += 3) c.quadraticCurveTo(p[i], p[i + 1], (p[i] + p[i + 3]) / 2, (p[i + 1] + p[i + 4]) / 2); c.lineTo(p.at(-3), p.at(-2)); c.stroke(); }
    else { let x = p[0], y = p[1]; for (let i = 3; i < p.length; i += 3) { const e = i + 3 >= p.length, mx = e ? p[i] : (p[i] + p[i + 3]) / 2, my = e ? p[i + 1] : (p[i + 1] + p[i + 4]) / 2; c.lineWidth = w * (.35 + 1.1 * p[i + 2]); c.beginPath(); c.moveTo(x, y); c.quadraticCurveTo(p[i], p[i + 1], mx, my); c.stroke(); x = mx; y = my; } }
  } else {
    const [a, b, , d, e] = p; c.lineWidth = s.w; c.beginPath();
    if (s.t === 'box') c.rect(Math.min(a, d), Math.min(b, e), Math.abs(d - a), Math.abs(e - b));
    else if (s.t === 'oval') c.ellipse((a + d) / 2, (b + e) / 2, Math.abs(d - a) / 2, Math.abs(e - b) / 2, 0, 0, 7);
    else { c.moveTo(a, b); c.lineTo(d, e); if (s.t === 'arrow') { const r = Math.atan2(e - b, d - a), h = 8 + s.w * 2.5; for (const q of [2.6, -2.6]) { c.moveTo(d, e); c.lineTo(d + h * Math.cos(r + q), e + h * Math.sin(r + q)); } } }
    c.stroke();
  }
  c.globalAlpha = 1; c.globalCompositeOperation = 'source-over';
}
function bounds(s) {
  if (s.b) return s.b;
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; const m = s.t === 'marker' ? s.w * 2 : s.t === 'arrow' ? 8 + s.w * 3 : s.w;
  for (let i = 0; i < s.p.length; i += 3) { x0 = Math.min(x0, s.p[i]); x1 = Math.max(x1, s.p[i]); y0 = Math.min(y0, s.p[i + 1]); y1 = Math.max(y1, s.p[i + 1]); }
  if (s.t === 'text') { const f = s.w * 5 + 8, l = s.s.split('\n'); B.save(); B.font = `${f}px Inter, sans-serif`; x1 = x0 + Math.max(...l.map(t => B.measureText(t).width)); B.restore(); y1 = y0 + l.length * f * 1.25; }
  Object.defineProperty(s, 'b', { value: [x0 - m, y0 - m, x1 + m, y1 + m], configurable: true });
  return s.b;
}
function draw() {
  clear(B); setup(B); const x1 = view.x + area.clientWidth / view.z, y1 = view.y + area.clientHeight / view.z;
  paper(B, view.x, view.y, x1, y1, view.z);
  for (const s of page.strokes) { const b = bounds(s); if (b[2] > view.x && b[0] < x1 && b[3] > view.y && b[1] < y1) stroke(B, s); }
  $('#zoom').textContent = Math.round(view.z * 100) + '%';
}
let wait = 0; const soon = () => { wait ||= requestAnimationFrame(() => { wait = 0; draw(); }); };
function drawLive() { clear(L); if (live && live.p) { setup(L); stroke(L, live); } }

// ---- changes, with undo
function change(next) { undo.push(page.strokes); if (undo.length > 200) undo.shift(); redo = []; page.strokes = next; touched(); }
function touched() { dirty = true; draw(); bar(); clearTimeout(touched.t); touched.t = setTimeout(save, 800); $('#state').textContent = ''; }
const back = () => { if (undo.length) { redo.push(page.strokes); page.strokes = undo.pop(); touched(); } }, forth = () => { if (redo.length) { undo.push(page.strokes); page.strokes = redo.pop(); touched(); } };
const all = () => page.strokes.reduce((a, s) => { const b = bounds(s); return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])]; }, [1e9, 1e9, -1e9, -1e9]);
function render(most, ratio) {     // the whole page as a picture
  let [x0, y0, x1, y1] = page.strokes.length ? all() : [0, 0, 800, 500]; const m = 30; x0 -= m; y0 -= m; x1 += m; y1 += m;
  if (ratio) { const w = Math.max(x1 - x0, (y1 - y0) * ratio, 400), h = w / ratio; x1 = x0 + w; y1 = y0 + h; }
  const z = Math.min(most / Math.max(x1 - x0, y1 - y0), ratio ? 1 : 2), c = document.createElement('canvas'); c.width = Math.max(1, (x1 - x0) * z); c.height = Math.max(1, (y1 - y0) * z);
  const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.setTransform(z, 0, 0, z, -x0 * z, -y0 * z); paper(x, x0, y0, x1, y1, z); page.strokes.forEach(s => stroke(x, s)); return c;
}
async function save() {
  clearTimeout(touched.t); if (!dirty) return saving; dirty = false;
  const mine = page, body = JSON.stringify({ id: page.id, name: page.name, paper: page.paper, strokes: page.strokes, thumb: render(240, 8 / 5).toDataURL('image/jpeg', .7) });
  saving = (async () => { await saving; try { const r = await upload('pad', new Blob([JSON.stringify({ ...JSON.parse(body), id: mine.id })]), 'page'); mine.id = r.id; if (page === mine) $('#state').textContent = 'Saved'; await list(); } catch (e) { dirty = true; $('#state').textContent = 'Not saved: ' + e.message; setTimeout(save, 4000); } })();
  return saving;
}

// ---- pointer: a pen draws, fingers draw until a pen was used, two fingers move and zoom
const fingers = new Map(); let pan = null, pinch = null;
const spot = e => { const r = area.getBoundingClientRect(); return [(e.clientX - r.left) / view.z + view.x, (e.clientY - r.top) / view.z + view.y]; };
const near = (s, x, y, r) => { const b = bounds(s); if (x < b[0] - r || x > b[2] + r || y < b[1] - r || y > b[3] + r) return false; if (s.t === 'text') return true;
  const p = s.p, seg = (a, c, d, e) => { const l = (d - a) ** 2 + (e - c) ** 2, t = l ? Math.max(0, Math.min(1, ((x - a) * (d - a) + (y - c) * (e - c)) / l)) : 0; return Math.hypot(x - a - t * (d - a), y - c - t * (e - c)) < r + s.w / 2; };
  if (s.t === 'box') { const [a, c, , d, e] = p; return seg(a, c, d, c) || seg(d, c, d, e) || seg(d, e, a, e) || seg(a, e, a, c); }
  if (s.t === 'oval') { const [a, c, , d, e] = p, u = Math.abs(d - a) / 2 || 1, v = Math.abs(e - c) / 2 || 1, k = Math.hypot((x - (a + d) / 2) / u, (y - (c + e) / 2) / v); return Math.abs(k - 1) * Math.min(u, v) < r + s.w; }
  if (p.length === 3) return Math.hypot(x - p[0], y - p[1]) < r + s.w; for (let i = 3; i < p.length; i += 3) if (seg(p[i - 3], p[i - 2], p[i], p[i + 1])) return true; return false; };
top.addEventListener('pointerdown', e => {
  if (writing) return endText();
  if (e.pointerType === 'pen') penSeen = Date.now();
  if (e.pointerType === 'touch') { fingers.set(e.pointerId, [e.clientX, e.clientY]); if (fingers.size === 2) { live = null; drawLive(); const [a, b] = [...fingers.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), m: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], v: { ...view } }; pan = null; return; } }
  top.setPointerCapture(e.pointerId); const [x, y] = spot(e);
  if (e.button === 1 || space || tool === 'hand' || (e.pointerType === 'touch' && penSeen)) { pan = { id: e.pointerId, x: e.clientX, y: e.clientY, v: { ...view } }; return; }
  if (e.button > 0 && e.button !== 5) return;
  const t = e.button === 5 || e.buttons & 32 ? 'eraser' : tool;           // the other end of the pen
  if (t === 'text') { e.preventDefault(); return text(x, y); }
  if (t === 'eraser') { live = { id: e.pointerId, erase: new Set() }; return rub(x, y); }
  const pr = e.pointerType === 'pen' ? e.pressure : .5;
  live = { t, c: colour, w: size, p: [x, y, pr], id: e.pointerId, pen: e.pointerType === 'pen' }; drawLive();
});
function rub(x, y) { const r = 8 / view.z; let hit = false; for (const s of page.strokes) if (!live.erase.has(s) && near(s, x, y, r)) { live.erase.add(s); hit = true; } if (hit) { const keep = page.strokes; page.strokes = keep.filter(s => !live.erase.has(s)); draw(); page.strokes = keep; } }
top.addEventListener('pointermove', e => {
  if (fingers.has(e.pointerId)) fingers.set(e.pointerId, [e.clientX, e.clientY]);
  if (pinch && fingers.size === 2) { const [a, b] = [...fingers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], r = area.getBoundingClientRect(), z = Math.max(.1, Math.min(8, pinch.v.z * d / pinch.d)); view.z = z; view.x = pinch.v.x + (pinch.m[0] - r.left) / pinch.v.z - (m[0] - r.left) / z; view.y = pinch.v.y + (pinch.m[1] - r.top) / pinch.v.z - (m[1] - r.top) / z; return soon(); }
  if (pan && pan.id === e.pointerId) { view.x = pan.v.x - (e.clientX - pan.x) / view.z; view.y = pan.v.y - (e.clientY - pan.y) / view.z; return soon(); }
  if (!live || live.id !== e.pointerId) return;
  const many = e.getCoalescedEvents?.() || []; for (const q of many.length ? many : [e]) {
    const [x, y] = spot(q); if (live.erase) { rub(x, y); continue; }
    const p = live.p;
    if (live.t === 'pen' || live.t === 'marker') { const l = p.length, d = Math.hypot(x - p[l - 3], y - p[l - 2]); if (d * view.z < 1.2) continue;
      const want = live.pen ? q.pressure : Math.max(.28, .62 - d * view.z / 90); p.push(x, y, p[l - 1] * .6 + want * .4); }        // without a pen, quick lines get thinner
    else { let X = x, Y = y; if (e.shiftKey) { const dx = x - p[0], dy = y - p[1]; if (live.t === 'box' || live.t === 'oval') { const m = Math.max(Math.abs(dx), Math.abs(dy)); X = p[0] + m * Math.sign(dx || 1); Y = p[1] + m * Math.sign(dy || 1); } else { const r = Math.round(Math.atan2(dy, dx) / (Math.PI / 12)) * Math.PI / 12, m = Math.hypot(dx, dy); X = p[0] + m * Math.cos(r); Y = p[1] + m * Math.sin(r); } } live.p = [p[0], p[1], .5, X, Y, .5]; }
  }
  drawLive();
});
const up = e => {
  fingers.delete(e.pointerId); if (fingers.size < 2) pinch = null; if (pan?.id === e.pointerId) pan = null;
  if (!live || live.id !== e.pointerId) return;
  const s = live; live = null; clear(L);
  if (s.erase) return s.erase.size ? change(page.strokes.filter(x => !s.erase.has(x))) : draw();
  if (s.t !== 'pen' && s.t !== 'marker' && (s.p.length < 6 || Math.hypot(s.p[3] - s.p[0], s.p[4] - s.p[1]) < 3)) return;
  if (e.type === 'pointercancel') return;
  change([...page.strokes, { t: s.t, c: s.c, w: s.w, p: s.p.map((v, i) => i % 3 === 2 ? +v.toFixed(2) : +v.toFixed(1)) }]);
};
top.addEventListener('pointerup', up); top.addEventListener('pointercancel', up);
area.addEventListener('wheel', e => { e.preventDefault(); if (e.ctrlKey) zoomAt(view.z * Math.exp(-e.deltaY / 200), e.clientX, e.clientY); else { view.x += (e.shiftKey ? e.deltaY : e.deltaX) / view.z; view.y += (e.shiftKey ? 0 : e.deltaY) / view.z; soon(); } }, { passive: false });
function zoomAt(z, cx, cy) { const r = area.getBoundingClientRect(), px = cx - r.left, py = cy - r.top; z = Math.max(.1, Math.min(8, z)); view.x += px / view.z - px / z; view.y += py / view.z - py / z; view.z = z; soon(); }

// ---- words typed with the keyboard
let writing = null;
function text(x, y) {
  const t = document.createElement('textarea'); writing = { t, x, y }; const f = size * 5 + 8;
  Object.assign(t.style, { left: (x - view.x) * view.z + 'px', top: (y - view.y) * view.z + 'px', fontSize: f * view.z + 'px', color: colour }); t.rows = 1; area.append(t); setTimeout(() => t.focus(), 0);
  const grow = () => { t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; t.style.width = 'auto'; t.style.width = t.scrollWidth + 20 + 'px'; }; t.oninput = grow; grow();
  t.onkeydown = e => { e.stopPropagation(); if (e.key === 'Escape') { t.value = ''; endText(); } }; t.onblur = endText;
}
function endText() { if (!writing) return; const { t, x, y } = writing; writing = null; const s = t.value.replace(/\s+$/, ''); t.remove(); if (s) change([...page.strokes, { t: 'text', c: colour, w: size, s, p: [+x.toFixed(1), +y.toFixed(1), .5] }]); }

// ---- tools
function bar() {
  $('#tools').innerHTML = TOOLS.map(([k, t, i]) => `<button data-t="${k}" title="${t}" aria-label="${t}" aria-pressed="${tool === k}">${i}</button>`).join('') + '<span class="sep"></span>' +
    INK.map(c => `<button class="c" data-c="${c}" aria-label="Ink" aria-pressed="${c === colour}"><i style="background:${c}"></i></button>`).join('') + `<label title="Another colour"><i${INK.includes(colour) ? '' : ` style="background:${colour};box-shadow:0 0 0 2px var(--ink)"`}></i><input type="color" id="any" value="${colour}" aria-label="Another colour"></label><span class="sep"></span>` +
    SIZES.map(s => `<button class="w" data-w="${s}" aria-label="Width ${s}" aria-pressed="${s === size}"><i style="width:${4 + s}px;height:${4 + s}px"></i></button>`).join('') + `<span class="sep"></span><button data-a="undo" title="Undo (Ctrl + Z)" aria-label="Undo" ${undo.length ? '' : 'disabled'}>${ic('back')}</button><button data-a="redo" title="Redo (Ctrl + Shift + Z)" aria-label="Redo" ${redo.length ? '' : 'disabled'} style="transform:scaleX(-1)">${ic('back')}</button>`;
  top.style.cursor = tool === 'hand' ? 'grab' : tool === 'text' ? 'text' : 'crosshair';
}
$('#tools').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; endText(); const d = b.dataset; if (d.t) tool = d.t; if (d.c) { colour = d.c; if (tool === 'eraser' || tool === 'hand') tool = 'pen'; } if (d.w) size = +d.w; if (d.a) return d.a === 'undo' ? back() : forth(); bar(); });
$('#tools').addEventListener('change', e => { if (e.target.id === 'any') { colour = e.target.value; bar(); } });
addEventListener('keydown', e => {
  if (e.target.matches('input,textarea,select')) return; const k = e.key.toLowerCase(), c = e.ctrlKey || e.metaKey;
  if (c && k === 'z') { e.preventDefault(); return e.shiftKey ? forth() : back(); } if (c && k === 'y') return forth(); if (c && k === 's') { e.preventDefault(); return save(); } if (c && '+=-0'.includes(k)) { e.preventDefault(); const r = area.getBoundingClientRect(); return k === '0' ? home() : zoomAt(view.z * (k === '-' ? .8 : 1.25), r.left + r.width / 2, r.top + r.height / 2); }
  if (c) return; if (k === ' ') { space = true; e.preventDefault(); return; } const t = { p: 'pen', h: 'marker', e: 'eraser', l: 'line', a: 'arrow', r: 'box', o: 'oval', t: 'text' }[k]; if (t) { tool = t; bar(); e.preventDefault(); } });
addEventListener('keyup', e => { if (e.key === ' ') space = false; });

// ---- pages
let pages = [];
async function list() { pages = (await api('pad')).pages; side(); }
const side = () => { $('#side').innerHTML = pages.map(p => `<button class="pg ${p.id === page.id ? 'on' : ''}" data-id="${p.id}"><span class="th" style="${p.thumb ? `background-image:url(${esc(p.thumb)})` : ''}"></span><b>${esc(p.name)}</b><small>${new Date(p.at * 1000).toLocaleDateString([], { day: 'numeric', month: 'short' })}</small></button>`).join('') + (page.id ? `<button class="btn ghost danger" id="del">Delete this page</button>` : ''); };
const home = () => { view = { x: -20, y: -20, z: 1 }; if (page.strokes.length) { const b = all(); view.x = b[0] - 40; view.y = b[1] - 40; } draw(); };
async function go(id) { endText(); await save(); page = id ? await api('pad/page?id=' + id) : { id: null, name: 'Page ' + (pages.length + 1), paper: page.paper, strokes: [] }; undo = []; redo = []; $('#name').value = page.name; $('#paper').value = page.paper; $('#state').textContent = ''; home(); bar(); side(); localStorage.setItem('pad-last', page.id || ''); }
$('#side').addEventListener('click', async e => { const p = e.target.closest('.pg'); if (p && p.dataset.id !== page.id) return go(p.dataset.id).catch(x => toast(x.message)); if (e.target.id === 'del' && confirm(`Delete “${page.name}”?`)) { dirty = false; pages = (await api('pad/remove', { id: page.id })).pages; page.id = null; go(pages[0]?.id).catch(x => toast(x.message)); } });
$('#pages').innerHTML = ic('apps'); $('#pages').onclick = () => { $('#side').classList.toggle('hidden'); fit(); };
$('#new').onclick = () => go(null); $('#name').onchange = e => { page.name = e.target.value.trim() || 'Page'; e.target.value = page.name; dirty = true; save(); }; $('#name').onkeydown = e => e.key === 'Enter' && e.target.blur(); $('#paper').onchange = e => { page.paper = e.target.value; touched(); };
$('#zoom').onclick = home;
$('#png').onclick = () => { endText(); if (!page.strokes.length) return toast('Draw something first'); render(4000).toBlob(b => upload('pad-picture', b, page.name).then(r => toast(`Saved in Pictures › Doodle Pad as “${r.name}”`)).catch(x => toast(x.message)), 'image/png'); };
addEventListener('resize', fit); document.addEventListener('visibilitychange', () => document.hidden && save()); addEventListener('pagehide', save); addEventListener('blur', save);
(async () => { bar(); await list().catch(() => {}); const want = location.hash.slice(1), last = localStorage.getItem('pad-last'); fit(); await go(want === 'new' ? null : pages.find(p => p.id === last)?.id || pages[0]?.id).catch(x => toast(x.message)); host({ type: 'ready', title: 'Doodle Pad' }); })();
addEventListener('hashchange', () => { if (location.hash === '#new') { history.replaceState(null, '', location.pathname); go(null); } });
