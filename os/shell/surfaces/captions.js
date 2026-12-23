// Live captions: a strip above the Dock. Clicks go through it, except on its close button.
import { $, api, on, host, ic, esc, followLook } from '../ui/kit.js';
followLook();
$('#x').innerHTML = ic('x');
let shown = null;
function show(yes) {
  $('#cap').classList.toggle('on', yes);
  if (yes !== shown) host({ type: 'show', show: shown = yes });
  requestAnimationFrame(() => { const r = $('#x').getBoundingClientRect(); host({ type: 'input', rects: r.width ? [[r.x, r.y, r.width, r.height]] : [[0, 0, 1, 1]] }); });
}
async function look() { const c = await api('captions').catch(() => ({})); $('#cap').className = `${c.size || 'medium'}${c.on ? ' on' : ''}`; if (c.on && !$('#txt').textContent) draw({ on: true }); if (!c.on) show(false); return c; }
function draw(d) {
  const l = d.lines || [], p = d.partial || '';
  $('#txt').innerHTML = l.length || p ? l.slice(-2).map((t, i, a) => `<div class="${p || i < a.length - 1 ? 'old' : ''}">${esc(t)}</div>`).join('') + (p ? `<div class="now">${esc(p)}</div>` : '') : '<span class="wait">Listening for words…</span>';
  show(!!d.on);
}
on('captions', d => { if ('lines' in d || !d.on) draw(d); else look(); });
$('#x').onclick = () => api('captions/toggle', { on: false }).catch(() => {});
look();
host({ type: 'ready' });
