// The bar surface (moved out of bar.html so pages can run only DoodleOS's own script files).
import { $, api, on, ic, esc, followLook, host } from '../ui/kit.js';
followLook();
$('#logo').innerHTML = '<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M8 30c-3-13 5-24 17-24s21 10 17 23c-2.5 8.5-9 12-17 12S10 38 8 30z" fill="#F5E636"/><circle cx="19" cy="24" r="2.6" fill="#403A1B"/><circle cx="30" cy="24" r="2.6" fill="#403A1B"/><path d="M20.5 31q4.5 3.5 9 0" stroke="#403A1B" stroke-width="2.6" fill="none" stroke-linecap="round"/></svg>';
$('#clipb').innerHTML = ic('clip'); $('#search').innerHTML = ic('search'); $('#bell').innerHTML = ic('bell');
const bell = n => { $('#bell').classList.toggle('new', n > 0); $('#bell').title = n ? `${n} new notification${n > 1 ? 's' : ''} (Super+N)` : 'Notifications (Super+N)'; };
api('notifications/unseen').then(d => bell(d.unseen)).catch(() => {}); on('notifications', d => bell(d.unseen));
document.addEventListener('click', e => { const b = e.target.closest('[data-cmd]'); if (b) api('shell', { cmd: b.dataset.cmd }); });

let look = {}, apps = {};
const tick = () => {
  const d = new Date();
  const t = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', ...(look.show_seconds ? { second: '2-digit' } : {}), hour12: !look.clock_24h });
  $('#clock').textContent = `${d.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })}  ${t}`;
};
api('settings/look').then(l => { look = l; tick(); }); on('look', d => { look = d.look; tick(); });
setInterval(tick, 1000); tick();

function drawStatus(s) {
  const n = s.net || {}, b = s.battery;
  let h = '';
  if (s.bt) h += ic('bt');
  h += ic(n.type === 'ethernet' ? 'globe' : n.wifi_on && n.name ? 'wifi' : 'wifioff');
  h += ic(s.muted || !s.volume ? 'mute' : 'vol');
  $('#bell').innerHTML = ic(s.dnd ? 'belloff' : 'bell');
  if (s.phone) h += ic('phone');
  if (b) h += `<span class="row${s.low_power ? ' saver' : ''}" style="gap:4px">${ic(b.status === 'Charging' ? 'plug' : s.low_power ? 'leaf' : 'battery')}<span class="pct">${b.pct}%</span></span>`;
  $('#status').innerHTML = h;
  $('#focus').classList.toggle('hidden', !s.focus);
  if (s.focus) { $('#focus').innerHTML = `${ic(s.focus.icon)}<span class="small">${esc(s.focus.name)}</span>`; $('#focus').title = `${s.focus.name} focus is on`; }
  $('#helping').classList.toggle('hidden', !s.helping);
  if (s.helping) $('#helping').textContent = s.helping === 'control' ? 'Helper has control · Stop' : 'Sharing screen · Stop';
  if (!!s.recording !== !!recSince) api('capture').then(drawRec).catch(() => {});
  const ai = s.ai || {};
  $('#ai').className = 'ai' + (ai.loaded ? ' loaded' : '');
  $('#aitxt').textContent = !ai.enabled ? 'AI off' : ai.loaded ? 'AI' : '';
  $('#ai').parentElement.title = !ai.enabled ? 'AI is off' : ai.loaded ? `${ai.model} is running` : ai.model ? `${ai.model} is asleep (uses no memory)` : 'No AI model installed';
}
api('status').then(drawStatus).catch(() => {}); on('status', d => d.status && drawStatus(d.status));

// A red button with the time while the screen is being recorded.
let recSince = null;
function drawRec(c) { recSince = c.recording ? c.since || Date.now() / 1000 : null; $('#rec').classList.toggle('hidden', !recSince); tickRec(); }
function tickRec() {
  if (!recSince) return;
  const t = Math.max(0, Math.floor(Date.now() / 1000 - recSince));
  $('#rec').innerHTML = `${ic('stop')} ${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;
}
setInterval(tickRec, 1000);
on('capture', drawRec);
$('#helping').onclick = () => api('sys/help', { action: 'stop' }).catch(() => {});
$('#rec').onclick = () => api('capture/stop', {}).catch(() => {});

// An app sees or hears you, or sees the screen: its name and what it is, for as long as it lasts. A click shows the whole day.
const USES = { cam: ['camera', 'camera'], mic: ['mic', 'microphone'], screen: ['window', 'screen'] };
function drawUsing(l) {
  const b = $('#using'), k = ['cam', 'mic', 'screen'].filter(x => l.some(a => a.kinds.includes(x))); b.classList.toggle('hidden', !l.length); if (!l.length) return;
  b.innerHTML = k.map(x => ic(USES[x][0])).join('') + `<span class="small">${esc(l.length > 1 ? `${l.length} apps` : l[0].name.slice(0, 18))}</span>`;
  b.title = l.map(a => `${a.name} is using your ${a.kinds.map(x => USES[x][1]).join(' and ')}`).join('\n');
}
api('using').then(d => drawUsing(d.using)).catch(() => {}); on('using', d => drawUsing(d.using));
$('#using').onclick = () => api('act', { act: { type: 'settings', pane: 'today' } }).catch(() => {});

// Workspaces: a number each; a dot when windows are there. Hidden when there's only one.
let spaces = [], wsWins = [];
function drawSpaces() {
  $('#ws').classList.toggle('hidden', spaces.length < 2);
  $('#ws').innerHTML = spaces.map(w => `<button data-n="${w.n}" class="${w.active ? 'on' : ''}${wsWins.some(x => x.ws === w.n && !x.system) ? ' has' : ''}" title="${esc(w.name)}" aria-label="${esc(w.name)}" aria-pressed="${w.active}">${w.n}</button>`).join('');
}
$('#ws').addEventListener('click', e => { const b = e.target.closest('[data-n]'); if (b) api('workspace', { n: +b.dataset.n }); });
api('workspaces').then(d => { spaces = d.workspaces; wsWins = d.windows; drawSpaces(); }).catch(() => {});
on('workspaces', d => { spaces = d.workspaces; drawSpaces(); });
on('windows', d => { wsWins = d.windows || []; drawSpaces(); });

// The name of the app in front, like the menu bar on a Mac.
async function loadApps() { (await api('apps').catch(() => [])).forEach(a => apps[a.id] = a.name); }
function drawApp(wins) {
  const w = (wins || []).find(x => x.activated && !x.minimized);
  $('#app').textContent = w ? (w.label || apps[w.app] || w.app_id || w.title || 'App') : 'Desktop';
}
loadApps().then(() => api('dock').then(d => drawApp(d.windows)));
on('apps', loadApps); on('windows', d => drawApp(d.windows));
host({ type: 'ready' });

// The tour asks where things are.
on('shell', d => {
  if (d.cmd !== 'tour-ask') return;
  const at = {};
  for (const id of ['logo', 'ws', 'search', 'clipb', 'status']) { const r = $('#' + id).getBoundingClientRect(); if (r.width) at[id] = [r.x, r.y, r.width, r.height].map(Math.round); }
  api('shell', { cmd: 'tour-at', arg: at }).catch(() => {});
});
