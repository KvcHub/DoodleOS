// Trim Video: keep the part you want of a recording (or any video in your folders). Saved as a new file next to
// it; the original stays. Opened from the "Recording saved" notification, or with "doodle-app trim /path".
import { $, api, esc, followLook, host } from '../../ui/kit.js';
followLook();
const v = $('#v'), tl = $('#tl');
let path = '', a = 0, b = 0, busy = false;
const fmt = s => { const m = Math.floor(s / 60), r = s - m * 60; return `${m}:${r < 10 ? '0' : ''}${r.toFixed(1)}`; };
const len = () => v.duration && isFinite(v.duration) ? v.duration : 0;
function draw() {
  const d = len() || 1, pa = 100 * a / d, pb = 100 * b / d;
  $('#keep').style.left = pa + '%'; $('#keep').style.width = (pb - pa) + '%';
  $('#a').style.left = pa + '%'; $('#b').style.left = pb + '%'; $('#at').style.left = 100 * v.currentTime / d + '%';
  $('#t').textContent = len() ? `Keeping ${fmt(a)} to ${fmt(b)} · ${fmt(b - a)} long` : 'Loading…';
  $('#a').setAttribute('aria-valuetext', fmt(a)); $('#b').setAttribute('aria-valuetext', fmt(b));
}
const set = (which, t) => { t = Math.max(0, Math.min(len(), t)); if (which === 'a') a = Math.min(t, b - 0.2); else b = Math.max(t, a + 0.2); v.currentTime = which === 'a' ? a : b; draw(); };
function open() {
  path = decodeURIComponent(location.hash.slice(1));
  if (!path.startsWith('/')) { pick(); return; }
  $('#name').textContent = path.split('/').pop();
  v.src = '/api/capture/video?path=' + encodeURIComponent(path);
  host({ type: 'ready', title: 'Trim ' + path.split('/').pop() });
}
async function pick() {
  host({ type: 'ready', title: 'Trim Video' });
  const r = await api('capture/recordings').catch(() => ({ items: [] }));
  $('#t').textContent = r.items.length ? 'Pick a recording to trim:' : 'No screen recordings yet. Record one with Super + Shift + R, or open a video from Files with “Trim Video”.';
  $('#name').innerHTML = r.items.map((x, i) => `<button class="btn ghost" data-i="${i}">${esc(x.name)}</button>`).join(' ');
  $('#name').onclick = e => { const b = e.target.closest('button'); if (b) { $('#name').onclick = null; location.hash = encodeURIComponent(r.items[+b.dataset.i].path); } };
}
v.addEventListener('loadedmetadata', () => { a = 0; b = len(); draw(); });
v.addEventListener('timeupdate', () => { if (!v.paused && v.currentTime >= b) { v.pause(); v.currentTime = a; } draw(); });
v.addEventListener('play', () => { if (v.currentTime < a || v.currentTime >= b - 0.05) v.currentTime = a; });
v.addEventListener('error', () => { $('#t').textContent = 'This video can’t be shown.'; });
for (const h of ['a', 'b']) {
  const el = $('#' + h);
  el.addEventListener('pointerdown', e => {
    el.setPointerCapture(e.pointerId);
    const move = ev => { const r = tl.getBoundingClientRect(); set(h, (ev.clientX - r.left) / r.width * len()); };
    el.onpointermove = move; el.onpointerup = () => { el.onpointermove = el.onpointerup = null; };
  });
  el.addEventListener('keydown', e => { const st = e.shiftKey ? 5 : 0.5; if (e.key === 'ArrowLeft') set(h, (h === 'a' ? a : b) - st); else if (e.key === 'ArrowRight') set(h, (h === 'a' ? a : b) + st); else return; e.preventDefault(); });
}
tl.addEventListener('pointerdown', e => { if (e.target === tl || e.target.id === 'keep') { const r = tl.getBoundingClientRect(); v.currentTime = (e.clientX - r.left) / r.width * len(); draw(); } });
$('#seta').onclick = () => set('a', v.currentTime);
$('#setb').onclick = () => set('b', v.currentTime);
async function save(gif) {
  if (busy || !len()) return;
  busy = true; const btn = $(gif ? '#gif' : '#save'), was = btn.textContent; btn.textContent = 'Saving…'; v.pause();
  try { const r = await api('capture/trim', { path, start: a, end: b, mute: $('#mute').checked, gif }); $('#name').textContent = 'Saved as ' + r.path.split('/').pop(); }
  catch (e) { $('#name').textContent = e.message; }
  finally { busy = false; btn.textContent = was; }
}
$('#save').onclick = () => save(false);
$('#gif').onclick = () => save(true);
addEventListener('keydown', e => { if (e.target === document.body && e.key === ' ') { e.preventDefault(); v.paused ? v.play() : v.pause(); } });
addEventListener('hashchange', () => location.hash.length > 1 && open());
open();
