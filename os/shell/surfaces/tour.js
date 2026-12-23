// The welcome tour: points at the real things on the screen, one after the other. The bar and the Dock are surfaces of their
// own, so they're asked where their parts are ("tour-ask") and answer with "tour-at".
import { $, api, esc } from '../ui/kit.js';
const STEPS = [
  ['logo', 'The DoodleOS menu', 'Settings, the App Store, sleep and shut down are in here.'],
  ['ws', 'Workspaces', 'Separate desktops for separate things.', ['Super', 'Ctrl', '→']],
  ['search', 'Search and ask', 'Finds apps, files and settings, does quick maths, and asks the AI if you have one.', ['Super', 'Space']],
  ['clipb', 'What you copied', 'Everything from before is still there.', ['Super', 'V']],
  ['status', 'Control Center', 'Wi-Fi, sound, brightness, Focus, screenshots and your phone.'],
  ['dock', 'The Dock', 'Your favourite apps. Right-click one to take it out.'],
  ['all', 'All your apps', 'Right-click an app there to keep it in the Dock.', ['Super', 'A']],
  [null, 'One last thing', 'Drag a window to the edge of the screen and it fills that half. Or pick a layout for it:', ['Super', 'Z']],
];
export function install(T) {
  let at = 0, where = {}, l = STEPS;
  const pad = 6;
  function draw() {
    const [id, title, text, keys] = l[at], W = innerWidth, H = innerHeight, q = where[id], r = q && [q[0], q[1] < 0 ? H + q[1] : q[1], q[2], q[3]];
    const hole = $('#tour .hole'), card = $('#tour .tcard');
    Object.assign(hole.style, r ? { left: r[0] - pad + 'px', top: r[1] - pad + 'px', width: r[2] + 2 * pad + 'px', height: r[3] + 2 * pad + 'px' } : { left: W / 2 + 'px', top: H / 2 + 'px', width: 0, height: 0 });
    card.innerHTML = `<h2>${esc(title)}</h2><p>${esc(text)}</p>${keys ? `<p class="keys">${keys.map(k => `<kbd>${esc(k)}</kbd>`).join(' ')}</p>` : ''}
      <div class="row" style="gap:8px"><span class="muted small grow">${at + 1} of ${l.length}</span>${at ? '<button class="btn ghost" data-t="-1">Back</button>' : '<button class="btn ghost" data-t="x">Skip</button>'}<button class="btn primary" data-t="1">${at === l.length - 1 ? 'Start using my computer' : 'Next'}</button></div>`;
    const w = card.offsetWidth, h = card.offsetHeight;
    const x = r ? Math.max(14, Math.min(W - w - 14, r[0] + r[2] / 2 - w / 2)) : (W - w) / 2, y = !r ? (H - h) / 2 : r[1] + r[3] / 2 < H / 2 ? r[1] + r[3] + 20 : r[1] - h - 20;
    Object.assign(card.style, { left: x + 'px', top: y + 'px' });
    card.querySelector('.primary').focus();
  }
  const go = d => { if (d === 'x' || at + +d >= l.length) return T.close(); at = Math.max(0, at + +d); draw(); };
  $('#tour').addEventListener('click', e => { const b = e.target.closest('[data-t]'); if (b) go(b.dataset.t); });
  $('#tour').addEventListener('keydown', e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) go(d); });
  T.CMDS['tour-at'] = a => { if (a && typeof a === 'object') where = { ...where, ...a }; };
  addEventListener('resize', () => T.mode() === 'tour' && draw());      // the surface gets its size only when it's shown
  T.CMDS.tour = () => {
    at = 0; where = {}; T.close();
    api('shell', { cmd: 'tour-ask' }).catch(() => {});
    setTimeout(() => { l = STEPS.filter(([id]) => !id || where[id]); T.open('tour'); draw(); }, 500);
  };
}
