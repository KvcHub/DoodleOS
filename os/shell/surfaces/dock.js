// The dock surface (moved out of dock.html so pages can run only DoodleOS's own script files).
import { $, $$, api, on, ic, esc, appIcon, tile, followLook, host } from '../ui/kit.js';
followLook();
let cfg = { pinned: [], size: 52 }, wins = [], apps = {}, came = [];

async function load() {
  (await api('apps').catch(() => [])).forEach(a => apps[a.id] = a);
  const d = await api('dock').catch(() => ({}));
  cfg = d; wins = d.windows || []; came = (await api('pickup').catch(() => ({}))).items || [];
  draw();
}
function items() {
  const running = [...new Set(wins.filter(w => !w.system).map(w => w.app || w.app_id))].filter(Boolean);
  const list = cfg.pinned.filter(id => apps[id]).map(id => ({ id, pinned: true }));
  running.filter(id => !cfg.pinned.includes(id)).forEach(id => list.push({ id, pinned: false }));
  return list;
}
function draw() {
  $('#dock').style.setProperty('--s', (cfg.size || 52) + 'px');
  $('#dock').classList.toggle('hide', !!cfg.autohide && !hovering);
  const list = items();
  $('#dock').innerHTML = list.map(it => {
    const a = apps[it.id] || { id: it.id, name: it.id, icon: it.id };
    const open = wins.some(w => (w.app || w.app_id) === it.id);
    return `<button class="d${open ? ' on' : ''}" data-id="${esc(it.id)}" data-pinned="${it.pinned}" aria-label="${esc(a.name)}">${appIcon(a, cfg.size || 52)}<span class="tip">${esc(a.name)}</span></button>`;
  }).join('') + came.slice(0, 1).map(c => `<button class="d came" data-came="${esc(c.id)}" aria-label="From ${esc(c.from)}: ${esc(c.title)}">${tile(c.kind === 'web' ? 'doodle-web' : 'doodle-file')}<i>${ic('phone')}</i><span class="tip">From ${esc(c.from)}: ${esc(c.title.length > 60 ? c.title.slice(0, 58) + '…' : c.title)}</span></button>`).join('') + `<span class="sep"></span><button class="d" data-id="launchpad" aria-label="All apps">${tile('doodle-launchpad')}<span class="tip">All apps</span></button>`;
  requestAnimationFrame(sendInput);
}
// Only the dock itself takes clicks; the rest of this strip lets clicks through to windows.
function sendInput() {
  const r = $('#dock').getBoundingClientRect(), p = $('#peek').getBoundingClientRect(), rects = [[r.x, r.y - 4, r.width, r.height + 12]];
  if (p.width) rects.push([p.x, p.y, p.width, r.y - p.y]);          // the card, and the way to it
  host({ type: 'input', rects });
}
addEventListener('resize', sendInput);
let hovering = false;
const come = () => { hovering = true; $('#dock').classList.remove('hide', 'left'); };
const leave = () => {
  if ($('#peek').matches(':hover')) return; peekSoon(null); hovering = false; $('#dock').classList.add('left'); if (cfg.autohide) $('#dock').classList.add('hide'); };
$('#dock').addEventListener('mouseenter', come);
$('#dock').addEventListener('mousemove', () => { if (!hovering) come(); });
$('#dock').addEventListener('mouseleave', leave);
window.doodlePointerLeft = () => { peekOff(); leave(); };          // from doodle-shell: the page itself isn't always told

// Resting on an open app shows its windows; resting on one of those brings it up for as long as the pointer stays there.
let peekAt = null, peekT = 0, showT = 0, peeked = false;
function peekSoon(id) { clearTimeout(peekT); if (id === peekAt) return; peekT = setTimeout(() => (id ? peekOn(id) : peekOff()), id && !peekAt ? 450 : 160); }
function peekOn(id) {
  const b = $(`#dock [data-id="${CSS.escape(id)}"]`), l = wins.filter(w => (w.app || w.app_id) === id && !w.system), p = $('#peek');
  if (!b || !l.length) return peekOff();
  unpeek(); peekAt = id;
  p.innerHTML = l.slice(0, 7).map(w => `<button class="pw" data-w="${+w.id}" role="menuitem"><span>${esc(w.title || apps[id]?.name || 'Window')}</span>${w.minimized ? '<small>hidden</small>' : ''}<b data-close title="Close" aria-label="Close">${ic('x')}</b></button>`).join('');
  p.classList.add('on'); $('#dock').classList.add('peeking');
  const r = b.getBoundingClientRect(), w = p.offsetWidth; p.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.x + r.width / 2 - w / 2)) + 'px';
  requestAnimationFrame(sendInput);
}
function unpeek(stay) { clearTimeout(showT); if (peeked) { peeked = false; api('window/peek', { stay: !!stay }).catch(() => {}); } }
function peekOff(stay) { clearTimeout(peekT); if (!peekAt) return; unpeek(stay); peekAt = null; $('#peek').classList.remove('on'); $('#dock').classList.remove('peeking'); requestAnimationFrame(sendInput); }
$('#dock').addEventListener('mouseover', e => { const b = e.target.closest('.d'); if (b) peekSoon(wins.some(w => (w.app || w.app_id) === b.dataset.id) ? b.dataset.id : null); });
$('#peek').addEventListener('mouseenter', () => clearTimeout(peekT));
$('#peek').addEventListener('mouseleave', () => { peekSoon(null); setTimeout(() => { if (!$('#dock').matches(':hover')) leave(); }, 30); });
$('#peek').addEventListener('mouseover', e => { const b = e.target.closest('.pw'); clearTimeout(showT); if (b) showT = setTimeout(() => { peeked = true; api('window/peek', { id: +b.dataset.w }).catch(() => {}); }, 420); });
$('#peek').addEventListener('click', e => {
  const b = e.target.closest('.pw'); if (!b) return; const id = +b.dataset.w;
  if (e.target.closest('[data-close]')) { unpeek(); b.remove(); if (!$('#peek .pw')) peekOff(); return api('window', { action: 'close', id }); }
  peekOff(true); api('window', { action: 'activate', id });
});

$('#dock').addEventListener('click', e => {
  const b = e.target.closest('.d'); if (!b) return; peekOff(true);
  if (b.dataset.came) return api('pickup', { action: 'open', id: b.dataset.came });
  const id = b.dataset.id;
  if (id === 'launchpad') return api('shell', { cmd: 'launchpad' });
  const mine = wins.filter(w => (w.app || w.app_id) === id);
  if (!mine.length) { b.classList.add('bounce'); setTimeout(() => b.classList.remove('bounce'), 1300); return api('launch', { id }); }
  const front = mine.find(w => w.activated && !w.minimized);
  if (front && mine.length === 1) return api('window', { action: 'minimize', id: front.id });
  const next = front ? mine[(mine.indexOf(front) + 1) % mine.length] : mine[mine.length - 1];
  api('window', { action: 'activate', id: next.id });
});
$('#dock').addEventListener('contextmenu', e => {
  const b = e.target.closest('.d'); if (!b || b.dataset.id === 'launchpad') return;
  e.preventDefault(); peekOff(); if (b.dataset.came) return api('pickup', { action: 'drop', id: b.dataset.came });
  const id = b.dataset.id, r = b.getBoundingClientRect();
  api('shell', { cmd: 'dock-menu', arg: { id, name: apps[id]?.name || id, pinned: b.dataset.pinned === 'true', x: r.x + r.width / 2,
    windows: wins.filter(w => (w.app || w.app_id) === id).map(w => ({ id: w.id, title: w.title })) } });
});
on('windows', d => { wins = d.windows || []; draw(); });
on('pickup', d => { came = d.items || []; draw(); }); setInterval(() => came.length && api('pickup').then(d => { came = d.items; draw(); }).catch(() => {}), 60000);
on('dock', load); on('apps', load);
on('settings', d => { if (d.section === 'dock') load(); });
load();
host({ type: 'ready' });

// The tour asks where things are. This surface sits at the bottom of the screen: heights count from there.
on('shell', d => {
  const el = $('#dock');
  if (d.cmd !== 'tour-ask' || el.classList.contains('hide')) return;
  const box = e => { const r = e.getBoundingClientRect(); return [r.x, r.y - innerHeight, r.width, r.height].map(Math.round); };
  api('shell', { cmd: 'tour-at', arg: { dock: box(el), all: box(el.querySelector('[data-id=launchpad]')) } }).catch(() => {});
});
