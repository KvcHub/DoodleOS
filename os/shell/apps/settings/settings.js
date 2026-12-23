import { $, $$, api, on, ic, esc, fmtBytes, appIcon, followLook, host, ACCENTS, enterPresses } from '../../ui/kit.js';
import { PANES, install, powerTop, powerAct, aiMore, aiAct } from './more.js';
import './more2.js';
import './more3.js';
import { soundApps, memoryPart, memoryAct, accessMore, accessAct } from './more4.js';
import './account.js';
import './backup.js';
import './sync.js';
import './gaming.js';
import './family.js';
import './bio.js';
import './goback.js';
import './reset.js';
import './today.js';
import './phone.js';
import './help.js';
import './drop.js';
import './remotelock.js';
import { asData } from '../store/themes.js';
followLook();
enterPresses($('#pane'));

// ---------------------------------------------------------------- navigation
const NAV = [
  ['Connections', [['wifi', 'Wi-Fi', 'wifi'], ['bluetooth', 'Bluetooth', 'bt']]],
  ['Personal', [['look', 'Appearance', 'sun'], ['dock', 'Dock & Bar', 'apps'], ['notifications', 'Notifications', 'bell'], ['ai', 'AI', 'ai']]],
  ['Device', [['display', 'Displays', 'display'], ['sound', 'Sound', 'vol'], ['power', 'Battery & Power', 'battery'], ['input', 'Mouse & Trackpad', 'mouse'], ['keyboard', 'Keyboard', 'keyboard'], ['printers', 'Printers', 'printer']]],
  ['System', [['time', 'Date & Time', 'clock'], ['region', 'Language & Region', 'globe'], ['users', 'Users', 'user'], ['privacy', 'Privacy & Security', 'shield'],
    ['antivirus', 'Virus Protection', 'bug'], ['compat', 'Windows & Mac Apps', 'window'], ['defaults', 'Default Apps', 'apps'], ['storage', 'Storage', 'disk'], ['updates', 'Software Update', 'update'], ['access', 'Accessibility', 'access'], ['about', 'About', 'info']]],
];
const KEYWORDS = { wifi: 'network internet vpn ethernet hotspot', bluetooth: 'headphones pair devices', look: 'dark light theme wallpaper', dock: 'pinned autohide size',
  notifications: 'do not disturb', ai: 'gemma model download assistant', display: 'resolution scale brightness night light monitor', sound: 'volume speakers microphone',
  power: 'battery sleep lock energy', input: 'touchpad scroll tap pointer', keyboard: 'layout shortcuts hotkeys apps repeat', printers: 'print paper test page scanner super p', time: 'clock timezone', region: 'language locale',
  users: 'accounts password admin', privacy: 'permissions sandbox clipboard camera microphone notifications apps security app check open anyway blocked gatekeeper signature',
  antivirus: 'virus malware quarantine scan threat clamav protection defender security erase', compat: 'wine exe app games steam', defaults: 'browser mail open with', storage: 'disk space clean',
  updates: 'upgrade security', access: 'contrast motion zoom text size', about: 'name version hardware' };
const TITLES = Object.fromEntries(NAV.flatMap(([, l]) => l.map(([id, t]) => [id, t])));

// Like a Mac: the account at the top, short groups without titles, and the pages people rarely need inside General,
// Privacy & Security and the others, each with a way back. Search still finds every page.
const LAYOUT = [
  ['family'],
  ['wifi', 'bluetooth', 'phone', 'drop'],
  ['notifications', 'focus', 'sound'],
  ['general', 'look', 'access', 'ai', 'privacy'],
  ['dock', 'windows', 'display', 'widgets'],
  ['power', 'bio', 'users'],
  ['keyboard', 'input', 'printers', 'camera', 'gaming'],
];
const SUB = {
  account: ['sync', 'remotelock', 'help'],
  general: [['about', 'updates', 'storage'], ['time', 'region', 'defaults', 'startup', 'boot'], ['backup', 'goback', 'reset'], ['compat', 'nearby', 'screen2', 'reach', 'files', 'smart', 'fonts'], ['hardware', 'health', 'crash', 'developer']],
  privacy: ['antivirus', 'appperms', 'boxes', 'netapps', 'today', 'crypt'],
  look: ['slideshow'], windows: ['rules'], storage: ['cleaner'], users: ['guests'],
};
const SUBTOP = new Set(['account', 'privacy', 'general']);
TITLES.general = 'General';
const PARENT = {};
const flat = l => l.flat(2);
function layout() {                     // every page that has no place yet goes to the end of General
  const placed = new Set([...flat(LAYOUT), 'account', ...Object.values(SUB).flatMap(flat)]);
  const rest = Object.keys(TITLES).filter(id => !placed.has(id));
  if (rest.length) SUB.general.push(rest);
  for (const [p, l] of Object.entries(SUB)) for (const id of flat(l)) if (!flat(LAYOUT).includes(id) && id !== p) PARENT[id] ??= p;
}
const ICONS = () => Object.fromEntries(NAV.flatMap(([, l]) => l.map(([id, , i]) => [id, i])));
const top = id => { while (PARENT[id]) id = PARENT[id]; return id; };
function head(id) {
  const p = PARENT[id];
  return (p ? `<a class="backto" href="#${p}">${ic('back')} ${esc(TITLES[p])}</a>` : '') + `<h1>${TITLES[id]}</h1>`;
}
function links(id) {
  const l = SUB[id];
  if (!l) return '';
  const icons = ICONS(), groups = Array.isArray(l[0]) ? l : [l];
  return groups.map(g => g.filter(x => TITLES[x]).map(x => `<a class="item link" href="#${x}"><span class="sq">${ic(icons[x] || 'gear')}</span><span class="lbl">${esc(TITLES[x])}</span><span class="chev" aria-hidden="true"></span></a>`).join('')).filter(Boolean).map(h => `<div class="group">${h}</div>`).join('');
}
let me = null;
const meLoad = () => api('sys/account').then(d => { me = d; drawNav(); }).catch(() => {});
function drawNav() {
  const f = $('#find').value.trim().toLowerCase(), cur = location.hash.slice(1) || 'wifi', on = top(cur), icons = ICONS();
  const item = id => TITLES[id] ? `<a href="#${id}" class="${id === on ? 'on' : ''}"><span class="sq">${ic(icons[id] || (id === 'general' ? 'gear' : 'gear'))}</span>${TITLES[id]}</a>` : '';
  if (f) {
    const hits = Object.keys(TITLES).filter(id => id !== 'general' && (TITLES[id].toLowerCase().includes(f) || (KEYWORDS[id] || '').includes(f)));
    $('#navlist').innerHTML = hits.map(item).join('') || '<p class="muted small" style="padding:8px 12px">Nothing found</p>';
    return;
  }
  const who = me?.user ? esc(me.user) : 'Sign in';
  $('#navlist').innerHTML = `<a href="#account" class="acct ${on === 'account' ? 'on' : ''}"><span class="face">${me?.user ? esc(me.user[0].toUpperCase()) : ic('user')}</span><span><b>${who}</b><small>Doodle Account</small></span></a>` +
    LAYOUT.map(l => `<div class="gap"></div>` + l.map(item).join('')).join('');
}
$('#find').addEventListener('input', drawNav);
$('#find').addEventListener('keydown', e => { if (e.key === 'Enter') { const a = $('#navlist a'); if (a) location.hash = a.getAttribute('href'); } });
addEventListener('hashchange', () => { drawNav(); show(); $('main').scrollTop = 0; });

// ---------------------------------------------------------------- tiny building blocks
const row = (label, sub, ctl = '') => `<div class="item"><span class="lbl">${label}${sub ? `<small>${sub}</small>` : ''}</span>${ctl}</div>`;
const sw = (k, on, extra = '') => `<input type="checkbox" class="switch" data-k="${k}" ${on ? 'checked' : ''} ${extra} aria-label="${k}">`;
const sel = (k, opts, cur) => `<select class="field" data-k="${k}">${opts.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(cur) ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
const rng = (k, min, max, step, v) => { const p = ((v - min) / (max - min)) * 100; return `<input type="range" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${v}" style="--p:${p}%">`; };
const seg = (k, opts, cur) => `<div class="seg" role="group">${opts.map(([v, t]) => `<button data-k="${k}" data-v="${esc(v)}" aria-pressed="${String(v) === String(cur)}">${esc(t)}</button>`).join('')}</div>`;
const group = (title, inner) => (title ? `<div class="gtitle">${title}</div>` : '') + `<div class="group">${inner}</div>`;
const bars = s => `<span class="bars" aria-label="Signal ${s}%">${[20, 45, 70, 90].map((t, i) => `<i class="${s >= t ? 'f' : ''}" style="height:${4 + i * 3}px"></i>`).join('')}</span>`;
const ago = t => { if (!t) return ''; const s = Date.now() / 1000 - t; return s < 90 ? 'just now' : s < 3600 ? `${Math.round(s / 60)} minutes ago` : s < 86400 ? `${Math.round(s / 3600)} hours ago` : new Date(t * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }); };
const PROG = { windows: 'Windows app', mac: 'Mac app', linux: 'Linux app', appimage: 'Linux app', doodle: 'App made for DoodleOS', restored: 'Program from quarantine' };
const MIN = [[1, '1 minute'], [2, '2 minutes'], [5, '5 minutes'], [10, '10 minutes'], [15, '15 minutes'], [30, '30 minutes'], [60, '1 hour'], [0, 'Never']];

let H = {}, data = {}, busy = false;
const pane = () => location.hash.slice(1) || 'wifi';
function err(e) { const p = $('#pane .err') || Object.assign(document.createElement('p'), { className: 'err' }); p.textContent = e.message || String(e); $('#pane').append(p); setTimeout(() => p.remove(), 6000); }
async function sys(sec, action, extra = {}) { const id = pane(); try { const d = await api('sys/' + sec, { action, ...extra }); if (pane() === id) { data = d; render(true); } } catch (e) { err(e); } }

async function show(quiet) {
  const id = pane();
  if (quiet === true && busy) return;
  if (!TITLES[id]) { location.hash = '#wifi'; return; }
  document.title = TITLES[id] + ' · Settings';
  const src = { look: 'settings/look', dock: 'settings/dock', keyboard: 'sys/region' }[id] || 'sys/' + id;
  if (quiet !== true) $('#pane').innerHTML = `${head(id)}<div class="row muted"><span class="spin"></span> ${id === 'hardware' ? 'Looking at every part…' : 'Loading…'}</div>`;
  try { const d = id === 'general' ? {} : PANES[id] ? await PANES[id].load() : await api(src); if (pane() !== id) return; data = d; } catch (e) { data = {}; $('#pane').innerHTML = head(id); return err(e); }
  if (id === 'keyboard') Object.assign(data, await api('sys/shortcuts').catch(() => ({})));
  if (id === 'ai') { const [actions, voice, writer] = await Promise.all(['actions', 'voice', 'settings/writer'].map(x => api(x).catch(() => ({})))); Object.assign(data, { actions, voice, writer, memory: await api('sys/memory').catch(() => null) }); }
  if (id === 'access') { const [captions, ocr] = await Promise.all(['captions', 'sys/ocr'].map(x => api(x).catch(() => null))); Object.assign(data, { captions, ocr }); }
  if (id === 'notifications') data.seen = [...new Set(((await api('notifications').catch(() => ({}))).items || []).map(n => n.app))].filter(a => a && !(data.history_skip || []).includes(a)).sort();
  if (id === 'updates') data.doodle = (await api('dstore/updates').catch(() => ({}))).apps || [];
  if (id === 'dock') data.apps = await api('apps').catch(() => []);
  if (pane() === id) render(true);    // a newer pane may have been chosen meanwhile
}
let pressing = false, held = null;
function render(fresh) {
  const id = pane();
  if (busy && !fresh) return;        // a live refresh waits while someone types into the pane
  // …and while a button is held down: redrawn now, the button would be gone before it's let go and the click lost
  if (pressing) { held = held === null ? !!fresh : held || !!fresh; return; }
  const y = $('main').scrollTop;
  const body = P[id] ? P[id](data) : '', mid = body.includes('<!--links-->');
  $('#pane').innerHTML = head(id) + (SUBTOP.has(id) && !mid ? links(id) : '') + (mid ? body.replace('<!--links-->', links(id)) : body) + (SUBTOP.has(id) || id === 'general' || mid ? '' : links(id));
  $('main').scrollTop = y;
  H = HANDLERS[id] || {};
}
// One delegated listener per kind of control; each pane maps data-k keys to what they do.
const fire = (k, v, el) => { const f = H[k] || H['*']; if (f) f(v, el, k); };
$('#pane').addEventListener('change', e => { const el = e.target, k = el.dataset.k; if (!k) return; fire(k, el.type === 'checkbox' ? el.checked : el.value, el); });
$('#pane').addEventListener('input', e => { const el = e.target; if (el.type === 'range') { el.style.setProperty('--p', ((el.value - el.min) / (el.max - el.min)) * 100 + '%'); if (H[el.dataset.k + ':live']) H[el.dataset.k + ':live'](el.value, el); } });
$('#pane').addEventListener('click', e => { const el = e.target.closest('button[data-k]'); if (!el) return; fire(el.dataset.k, el.dataset.v, el); });
let pressT; $('#pane').addEventListener('pointerdown', e => { if (e.button !== 0) return; pressing = true; clearTimeout(pressT); pressT = setTimeout(letGo, 4000); }, true);   // never stuck if the release goes missing
const letGo = () => { if (!pressing) return; pressing = false; const f = held; held = null; if (f !== null) setTimeout(() => render(f), 0); };   // after the click
addEventListener('pointerup', letGo, true); addEventListener('pointercancel', letGo, true); addEventListener('blur', letGo);

// ---------------------------------------------------------------- panes
// "Undo last update": goes back to the snapshot taken before the newest update. Files in Home stay as they are.
function undoGroup(d) {
  const u = d.undo, j = d.undo_job;
  if (!u) return '';
  const when = new Date(u.when * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
  if (j?.state === 'done') return group('Undo last update', row('Restart to finish going back', `Your computer will start as it was on ${esc(when)}.`, '<button class="btn primary" data-k="reboot">Restart</button>'));
  return group('Undo last update', row('Go back to before the last update', `Puts the system back the way it was on ${esc(when)}. Your files and settings in Home stay as they are. ` +
      'If the computer won’t start after an update, press Esc a few times while it starts and choose “Undo last update”.',
    j?.state === 'running' ? '<span class="spin"></span>' : `<button class="btn" data-k="undo" data-v="${esc(u.name)}">Undo…</button>`) +
    (j?.state === 'error' ? `<p class="err">${esc(j.error)}</p>` : ''));
}

const ui = { row, sw, sel, rng, seg, group };
const P = {
  wifi: d => {
    if (!d.available) return group('', row('No Wi-Fi hardware found', 'Wired connections still work automatically.')) + wired(d) + shares();
    lookAgain(d);
    const nets = d.networks || [];
    return group('', row(`${ic('wifi')} Wi-Fi`, d.on ? (d.online ? 'Connected to the internet' : 'Not connected') : 'Off', sw('wifi_on', d.on))) +
      (d.on ? group(`Networks <button class="btn ghost small" data-k="scan" style="float:right;min-height:22px;padding:0 8px">Refresh</button>`,
        nets.map((n, i) => `<div class="item net"><span class="lbl">${esc(n.ssid)}${n.connected ? '<small>Connected</small>' : n.saved ? '<small>Saved</small>' : ''}</span>${n.secure ? ic('lock') : ''}${bars(n.signal)}
          ${n.connected ? `<button class="btn" data-k="disconnect" data-v="${esc(n.ssid)}">Disconnect</button>` : `<button class="btn" data-k="join" data-v="${i}">Join</button>`}
          ${n.saved ? `<button class="btn ghost" data-k="forget" data-v="${esc(n.ssid)}" title="Forget this network">${ic('trash')}</button>` : ''}</div>
          <div class="pw" id="pw${i}"><input class="field" type="password" placeholder="Password" data-pw="${i}" aria-label="Password for ${esc(n.ssid)}"><button class="btn primary" data-k="connect" data-v="${i}">Join</button></div>`).join('')
        || row('Looking for networks…', '')) +
        group('', `<div class="item"><span class="lbl">Other network…<small>Join a hidden network by name</small></span></div><div class="pw on"><input class="field" id="hid" placeholder="Network name"><input class="field" type="password" id="hidpw" placeholder="Password"><button class="btn" data-k="hidden">Join</button></div>`) : '') + wired(d) + shares();
  },
  bluetooth: d => !d.available ? group('', row('No Bluetooth hardware found', '')) :
    group('', row(`${ic('bt')} Bluetooth`, d.on ? 'On' : 'Off', sw('bt_on', d.on))) +
    (d.on ? group(`Devices <button class="btn ghost small" data-k="bt_scan" style="float:right;min-height:22px;padding:0 8px">${d.scanning ? 'Searching…' : 'Search for devices'}</button>`,
      (d.devices || []).map(x => `<div class="item"><span class="lbl">${esc(x.name)}<small>${x.connected ? 'Connected' : x.paired ? 'Paired' : 'Available'}${x.battery != null ? ` · Battery ${x.battery}%` : ''}</small></span>
        ${x.connected ? `<button class="btn" data-k="bt_disconnect" data-v="${x.mac}">Disconnect</button>` : `<button class="btn${x.paired ? '' : ' primary'}" data-k="bt_connect" data-v="${x.mac}">${x.paired ? 'Connect' : 'Pair'}</button>`}
        ${x.paired ? `<button class="btn ghost" data-k="bt_forget" data-v="${x.mac}" title="Forget">${ic('trash')}</button>` : ''}</div>`).join('') || row('No devices yet', 'Put your device in pairing mode, then search.')) : ''),
  sound: d => group('Output', row('Play sound through', '', sel('out', d.outputs.map(o => [o.id, o.name]), d.outputs.find(o => o.default)?.id)) +
      row('Volume', '', `${rng('vol', 0, 100, 1, Math.round(d.volume * 100))}`) + row('Mute', '', sw('mute', d.muted)) + row('Start-up sound', 'Plays with the logo, as loud as you left the sound. Silent if it’s muted.', sw('startsound', d.startup !== false))) +
    group('Input', row('Microphone', '', sel('in', d.inputs.map(o => [o.id, o.name]), d.inputs.find(o => o.default)?.id)) +
      row('Input volume', '', rng('invol', 0, 100, 1, Math.round(d.in_volume * 100))) + row('Mute microphone', '', sw('inmute', d.in_muted))) + soundApps(d, ui),
  display: d => (d.brightness != null ? group('', row(`${ic('sun')} Brightness`, '', rng('bright', 1, 100, 1, d.brightness))) : '') +
    (d.outputs || []).map(o => group(esc(o.label),
      row('Resolution', '', sel('mode:' + o.name, o.modes.map(m => [`${m.w}x${m.h}@${m.hz}`, `${m.w} × ${m.h}, ${Math.round(m.hz)} Hz${m.preferred ? ' (recommended)' : ''}`]), (m => m && `${m.w}x${m.h}@${m.hz}`)(o.modes.find(m => m.current)))) +
      row('Size of text and apps', 'Bigger is easier to read', seg('scale:' + o.name, [[1, '100%'], [1.25, '125%'], [1.5, '150%'], [1.75, '175%'], [2, '200%']], o.scale)) +
      row('Rotation', '', sel('rot:' + o.name, [['normal', 'Standard'], ['90', '90°'], ['180', '180°'], ['270', '270°']], o.transform)) +
      ((d.outputs.length > 1) ? row('Use this display', '', sw('en:' + o.name, o.enabled)) : ''))).join('') +
    group('Night Light', row('Night Light', 'Warmer colours in the evening are easier on your eyes', sw('night', d.night_light)) +
      row('When', d.night_when === 'sunset' && !d.sunset ? 'Choose a place for the weather first (Settings › Widgets)' : d.night_when === 'sunset' ? 'Worked out on this computer from your time zone or weather place' : '', sel('nwhen', [['sunset', 'Sunset to sunrise'], ['fixed', 'At set times'], ['always', 'All day']], d.night_when)) +
      (d.night_when === 'fixed' ? `<div class="item"><span class="lbl">From</span><input class="field sm" style="min-width:0" type="time" data-k="nfrom" value="${esc(d.night_from)}" aria-label="From"><span class="muted">to</span><input class="field sm" style="min-width:0" type="time" data-k="nto" value="${esc(d.night_to)}" aria-label="To"></div>` : '') +
      row('Warmth', '', rng('temp', 2500, 6000, 100, 8500 - d.night_temp))) +
    group('Colour tone', row('All day', 'How the whole screen looks outside of night hours', seg('tone', [[5200, 'Warmer'], [6500, 'Standard'], [7600, 'Cooler']], d.tone))),
  look: d => group('Appearance', row('Style', '', seg('theme', [['light', 'Light'], ['dark', 'Dark'], ['auto', 'Auto']], d.theme)) +
      (d.theme === 'auto' ? row('Dark', d.dark_when === 'sun' ? 'Follows the sun where you are (your weather place, or your time zone)' : '', sel('dark_when', [['sun', 'Sunset to sunrise'], ['fixed', 'At set times']], d.dark_when || 'fixed')) +
      (d.dark_when === 'sun' ? '' : `<div class="item"><span class="lbl">From</span><input class="field sm" style="min-width:0" type="time" data-k="dark_from" value="${esc(d.dark_from || '19:00')}" aria-label="From"><span class="muted">to</span><input class="field sm" style="min-width:0" type="time" data-k="dark_to" value="${esc(d.dark_to || '07:00')}" aria-label="To"></div>`) : '')) +
    group('Colour', `<div class="item"><div class="accents" role="group" aria-label="Colour">${ACCENTS.map(([c, n]) => `<button data-k="accent" data-v="${c}" style="background:${c}" class="${d.accent === c ? 'on' : ''}" title="${n}" aria-label="${n}" aria-pressed="${d.accent === c}"></button>`).join('')}<label title="Your own colour" class="${ACCENTS.some(a => a[0] === d.accent) ? '' : 'on'}"><input type="color" data-k="accent" value="${esc(d.accent)}" aria-label="Your own colour"></label></div></div>` + row('Themes', 'Colours, wallpapers and icons made by others', '<button class="btn" data-k="themes">Open</button>')) +
    group('Wallpaper', `<div class="wp">${[['glow', 'Sunny glow'], ['sunrise', 'Sunrise'], ['dots', 'Dots'], ['plain', 'Plain']].map(([v, t]) =>
      `<button data-k="wallpaper" data-v="${v}" class="${d.wallpaper === v ? 'on' : ''}" title="${t}" aria-label="${t}"><span style="${WP[v]}"></span></button>`).join('')}</div>` + row('Your own picture', d.wallpaper.startsWith('/') ? esc(d.wallpaper.split('/').pop()) : 'PNG, JPEG or WebP', '<button class="btn" data-k="wp_own">Choose…</button><input type="file" id="wpfile" data-k="wp_file" accept="image/png,image/jpeg,image/webp" hidden>')) +
    group('Effects', row('Windows and shadows', d.effects === 'auto' && d.light ? esc(d.light_why) + ' So DoodleOS keeps it light and quick.' : 'Automatic turns soft movement and shadows off on old computers', seg('effects', [['auto', 'Automatic'], ['full', 'Full'], ['light', 'Light']], d.effects || 'auto'))) +
    group('Text', row('Text size', '', seg('text_size', [['normal', 'Default'], ['large', 'Large']], d.text_size))),
  dock: d => group('Dock', row('Icon size', '', rng('dsize', 40, 72, 2, d.size)) + row('Hide the Dock automatically', 'It slides up when you move the pointer to the bottom', sw('autohide', d.autohide))) +
    group('Kept in the Dock', (d.pinned || []).map((id, i) => { const a = (d.apps || []).find(x => x.id === id) || { id, name: id }; return `<div class="item">${appIcon(a, 28)}<span class="lbl">${esc(a.name)}</span>
      <button class="btn ghost" data-k="up" data-v="${i}" ${i ? '' : 'disabled'} aria-label="Move up">↑</button><button class="btn ghost" data-k="unpin" data-v="${esc(id)}" aria-label="Remove">${ic('x')}</button></div>`; }).join('') ||
      row('Nothing pinned', 'Right-click an app in All apps to add it.')),
  notifications: d => group('', row(`${ic('belloff')} Do Not Disturb`, 'Notifications stay quiet until you turn this off', sw('dnd', d.dnd)) +
      row('Quiet while others see my screen', 'In calls where you share the screen, and while you record it', sw('nq', d.quiet_sharing !== false))) +
    group('History', row('Keep what came in', 'The bell in the top bar, or Super + N. It stays on this computer', sw('nh', d.history !== false)) +
      (d.history === false ? '' : (d.history_skip || []).map(a => row(esc(a), 'Isn’t kept', `<button class="btn ghost" data-k="nkeep" data-v="${esc(a)}">Keep again</button>`)).join('') + ((d.seen || []).length ? `<div class="item"><span class="lbl">Don’t keep the ones from</span>${sel('nskip', [['', 'Choose an app…'], ...d.seen.map(a => [a, a])], '')}</div>` : ''))),
  ai: d => {
    const st = d.status || {}, free = d.free_bytes;
    const none = !d.models.some(m => m.installed);
    return (none ? `<div class="group" style="background:var(--cream);color:#403A1B;border:0"><div class="item">${ic('download')}<span class="lbl"><b>Add the AI whenever you like</b><small style="color:#403A1B">It’s optional. Download a model below to turn it on: ${esc(d.models.find(m => m.id === d.recommended)?.name || 'the recommended one')} is the best fit for this computer. You can switch or delete it any time.</small></span></div></div>` : '') +
      group('', row(`${ic('ai')} Built-in AI`, d.enabled ? `On. ${st.loaded ? 'The model is running now.' : 'The model sleeps when not in use, so it takes no memory.'}` : 'Off. Simple commands still work.', sw('ai_on', d.enabled))) +
      group(`Models <span class="muted" style="font-weight:400"> · this computer has ${d.ram_gb} GB of memory${free != null ? `, ${fmtBytes(free)} free disk` : ''}</span>`,
        d.models.map(m => {
          const j = m.job, dl = j && (j.state === 'downloading' || j.state === 'verifying');
          const pct = j && j.total ? Math.round(100 * j.done / j.total) : 0;
          return `<div class="item model"><span class="lbl"><b>${m.name}</b> ${m.id === d.recommended ? '<span class="badge y">Recommended</span>' : ''} ${m.active ? '<span class="badge o">In use</span>' : ''}
            <small>${m.desc} ${fmtBytes(m.size)} download · ${m.speed}${!m.fits ? ' · <b>may be slow on this computer</b>' : ''}</small>
            ${dl ? `<div class="meter" style="margin-top:8px"><i style="width:${pct}%"></i></div><small>${j.state === 'verifying' ? 'Checking the download…' : `${pct}% · ${fmtBytes(j.done)} of ${fmtBytes(j.total)}`}</small>` : ''}
            ${j && j.state === 'error' ? `<small style="color:var(--danger)">${esc(j.error)}</small>` : ''}</span>
            ${dl ? `<button class="btn" data-k="m_cancel" data-v="${m.id}">Cancel</button>` : m.installed ? `${m.active ? '' : `<button class="btn primary" data-k="m_use" data-v="${m.id}">Use</button>`}<button class="btn ghost" data-k="m_delete" data-v="${m.id}" title="Delete">${ic('trash')}</button>` : `<button class="btn" data-k="m_get" data-v="${m.id}">${ic('download')} Download</button>`}</div>`;
        }).join('')) +
      group('Options', row('Understand pictures and screenshots', 'Downloads a small extra part with each model', sw('vision', d.vision)) +
        row('Free memory when idle after', '', sel('idle', [[60, '1 minute'], [120, '2 minutes'], [300, '5 minutes'], [900, '15 minutes']], d.idle_unload)) +
        row('Let apps use the AI', 'Apps can ask the on-device model for help, never a cloud service', sw('apps_ai', d.apps_may_use_ai))) +
      memoryPart(d.memory, ui) + aiMore(d, ui) +
      `<p class="muted small" style="margin:12px 4px">Everything runs on this computer. Nothing you ask is sent anywhere. Models are Liquid AI’s LFM2 1.2B (text only) and Google’s Gemma 4 (Apache 2.0 license).</p>`;
  },
  power: d => {
    return powerTop(d, ui) +
      (d.profiles && d.profiles.length ? group('Power mode', row('Mode', 'Balanced suits most people', seg('profile', d.profiles.map(p => [p, { 'power-saver': 'Battery saver', balanced: 'Balanced', performance: 'Performance' }[p] || p]), d.profile))) : '') +
      group('Screen and sleep', row('Lock the screen after', '', sel('lock_after_min', MIN, d.lock_after_min)) + row('Turn the screen off after', '', sel('screen_off_min', MIN, d.screen_off_min)) +
        row('Sleep after', '', sel('sleep_after_min', MIN, d.sleep_after_min)) + row('Lock when going to sleep', '', sw('lock_on_sleep', d.lock_on_sleep)));
  },
  input: d => group('Trackpad', row('Natural scrolling', 'Content moves the way your fingers move', sw('natural_scroll', d.natural_scroll)) + row('Tap to click', '', sw('tap_to_click', d.tap_to_click)) + row('Gestures', 'Three fingers sideways: the next workspace. Up: all workspaces. Down: the desktop. Pinch with four: all apps', sw('gestures', d.gestures))) +
    group('Pointer', row('Pointer speed', '', rng('pointer_speed', -1, 1, 0.1, d.pointer_speed))),
  keyboard: d => group('Typing', row('Keyboard layout', '', sel('layout', (d.layouts || []).map(l => [l.id, l.name]), d.layout))) +
    (d.app_shortcuts?.length ? group('Shortcuts of your apps', d.app_shortcuts.map(s => row(esc(s.title), esc(s.name) + (s.why ? ' · ' + esc(s.why) : ''),
      `<span class="kbd">${esc(s.keys)}</span>` + sw('appkey', s.on, `data-app="${esc(s.app)}" data-id="${esc(s.id)}"`))).join('')) : '') +
    group('Keyboard shortcuts', (d.shortcuts || []).map(s => row(esc(s.what), '', `<span class="kbd">${esc(s.keys)}</span>`)).join('')),
  time: d => group('', row('Set time automatically', d.synced ? 'Synced with the internet' : '', sw('ntp', d.ntp)) +
      row('Time zone', '', sel('tz', d.zones.map(z => [z, z.replace(/_/g, ' ')]), d.timezone)) +
      row('24-hour clock', '', sw('clock_24h', d.clock_24h)) + row('Show seconds in the bar', '', sw('show_seconds', d.show_seconds))),
  region: d => group('', row('Language', 'Used by apps and the system. Takes effect at your next login.', sel('lang', (d.available || []).map(l => [l, langName(l)]), d.language))),
  users: d => group('People on this computer', d.users.map(u => `<div class="item"><span class="sq" style="width:34px;height:34px;border-radius:50%;background:var(--cream);color:#403A1B;display:grid;place-items:center">${ic('user')}</span>
      <span class="lbl">${esc(u.full)}${u.me ? ' (you)' : ''}<small>${esc(u.name)} · ${u.admin ? 'Administrator' : 'Standard'}</small></span>
      <button class="btn" data-k="pwd" data-v="${esc(u.name)}">Change password</button>${u.me ? '' : `<button class="btn ghost" data-k="udel" data-v="${esc(u.name)}" title="Remove">${ic('trash')}</button>`}</div>
      <div class="pw" id="pw-${esc(u.name)}"><input class="field" type="password" placeholder="New password" data-np="${esc(u.name)}"><button class="btn primary" data-k="pwdset" data-v="${esc(u.name)}">Save</button></div>`).join('')) +
    group('Add a person', `<div class="item" style="flex-wrap:wrap;gap:8px"><input class="field" id="nu-full" placeholder="Full name" style="flex:1 1 160px"><input class="field" id="nu-name" placeholder="Username" style="flex:1 1 120px">
      <input class="field" type="password" id="nu-pw" placeholder="Password" style="flex:1 1 140px"></div>${row('Administrator', 'Can change system settings and install apps', sw('nu_admin', false))}
      <div class="item"><span class="grow"></span><button class="btn primary" data-k="uadd">Add person</button></div>`),
  privacy: d => security(d.security || {}) + appCheck(d.app_check || {}) + group('Apps made for DoodleOS', (d.sdk_apps || []).map(a =>
      `<div class="item"><span class="lbl">${esc(a.name)}<small>${esc(a.developer)} · ${a.verified ? 'Verified developer' : 'Unverified developer'}${a.offline ? ' · Offline: it can’t use the internet' : ''}</small></span>
        <button class="btn" data-k="sdkreset" data-v="${esc(a.app)}" title="Forget your answers; it asks again">Reset</button></div>` +
      a.perms.map(p => row(esc(p.text), esc(p.purpose) + (p.state === 'prompt' ? ' · Asks the first time' : '') + (p.name === 'network' ? ' · Changes apply the next time it opens' : ''),
        p.name === 'files' ? '<span class="muted small">Only files you pick</span>' : sw('sdkperm', p.state === 'granted', `data-app="${esc(a.app)}" data-perm="${esc(p.name)}"`))).join('')).join('')
      || row('None yet', 'Apps made for DoodleOS show what they can use here, and you can switch any of it off.')) +
    group('Downloaded programs', (d.perms || []).map(p => row(`${esc(p.name)}`, `${{ windows: 'Windows app', mac: 'Mac app' }[p.kind] || 'Program'} · can use: ${p.allow.length ? p.allow.map(a => ({ net: 'internet', docs: 'Documents', devices: 'camera', mic: 'microphone', x11: 'older display system' }[a])).join(', ') : 'nothing extra'}`,
      `<button class="btn" data-k="revoke" data-v="${esc(p.key)}">Reset</button>`)).join('') || row('None yet', 'Programs you download ask when they need something. Your answers show up here.')) +
    group('Apps that asked to use the AI', (d.ai_apps || []).map(a => row(esc(a.name), a.allow ? 'Allowed' : 'Not allowed',
      `<button class="btn" data-k="ai_reset" data-v="${esc(a.app)}">Reset</button>`)).join('') || row('None yet', 'Apps ask the first time they want to use the AI on this computer.')) +
    group('Clipboard history', row('Remember what I copy', 'Kept only on this computer. Press Super+V to see it.', sw('clip_on', d.clipboard.enabled)) +
      row('Skip passwords', 'Ignore things password managers mark as secret', sw('clip_secret', d.clipboard.ignore_secrets)) +
      row('Forget after', '', sel('clip_forget', [[0, 'Never (pinned items stay)'], [1, '1 hour'], [24, '1 day'], [168, '1 week']], d.clipboard.forget_after_hours))),
  compat: d => group('Windows apps (.exe)', row(`${ic('window')} Windows translator`, d.wine ? 'Installed. Open any .exe to run it.' : 'Downloads the first time you open a Windows app. You can get it now too.',
      d.job?.state === 'running' ? '<span class="spin"></span>' : `<button class="btn" data-k="${d.wine ? 'remove_wine' : 'install_wine'}">${d.wine ? 'Remove' : 'Get it now'}</button>`) +
      row('Games', 'Steam, which games work, and the overlay have their own page: Gaming')) +
    group('Mac apps (.app)', row('Mac translator', d.darling ? 'Installed (experimental)' : 'Experimental and not included: most Mac apps with windows can’t run yet. Look for the Linux or web version of the app instead.')) +
    group('Safety', row('Ask every time', 'Downloaded programs forget your answers when you close them, and ask again next time', sw('ask_every', d.ask_every_time))),
  printers: d => group('Your printers', d.printers.length ? d.printers.map(p => row(`${ic('printer')} ${esc(p.name)}`, (p.added ? 'Added on this computer' : 'Found by itself, ready to use') + (p.chosen && d.printers.length > 1 ? ' · print windows start with this one' : ''),
      (p.chosen || d.printers.length < 2 ? '' : `<button class="btn" data-k="pr_choose" data-v="${esc(p.id)}">Use this one</button>`) + `<button class="btn" data-k="pr_test" data-v="${esc(p.id)}">Print a test page</button>`)).join('')
      : row('No printers found yet', 'Turn the printer on and connect it to the same Wi-Fi, or plug it in with a USB cable. Most printers show up here by themselves within a minute.')) +
    (d.jobs.length ? group('Waiting to print', d.jobs.map(j => row(esc(j.printer), 'Page ' + esc(j.id.split('-').pop()), `<button class="btn" data-k="pr_cancel" data-v="${esc(j.id)}">Cancel</button>`)).join('')) : '') +
    group('', row('Scan, or set up a printer step by step', 'Scans paper into a PDF or a picture', '<button class="btn primary" data-k="pr_wizard">Print & Scan…</button>') + row('Print what you’re looking at', 'Press Super + P in a web page, picture or document.') +
      row('Older printers', 'A printer that doesn’t show up may need to be added by hand.', d.manager ? '<button class="btn" data-k="pr_manage">Add a printer</button>' : '<a class="btn" href="#updates">Get the update</a>')),
  defaults: d => group('', Object.entries({ browser: 'Web browser', mail: 'Email', files: 'Files', text: 'Text files', images: 'Pictures', video: 'Videos', music: 'Music', pdf: 'PDFs' }).map(([k, t]) =>
    row(t, '', (d.choices[k] || []).length ? sel('def:' + k, d.choices[k].map(a => [a.id, a.name]), d.current[k]) : '<span class="muted small">No apps installed for this</span>')).join('')),
  storage: d => d.disks.map(x => {
    const parts = (d.breakdown || []).filter(b => b.bytes > 0), colors = ['#F5E636', '#D4A72C', '#9DB35A', '#FFF8A8', '#C08A5B', '#8FA6B8'];
    return group(esc(x.mount === '/' ? 'This computer' : x.mount), `<div class="item" style="display:block"><b>${fmtBytes(x.free)} free</b> <span class="muted">of ${fmtBytes(x.size)}</span>
      <div class="stack">${parts.map((b, i) => `<i style="width:${100 * b.bytes / x.size}%;background:${colors[i % 6]}" title="${esc(b.name)}"></i>`).join('')}<i style="width:${Math.max(0, 100 * x.used / x.size - parts.reduce((s, b) => s + 100 * b.bytes / x.size, 0))}%;background:color-mix(in srgb,var(--ink) 28%,transparent)" title="System and other"></i></div>
      <div class="legend">${parts.map((b, i) => `<span><b style="background:${colors[i % 6]}"></b>${esc(b.name)} ${fmtBytes(b.bytes)}</span>`).join('')}<span><b style="background:color-mix(in srgb,var(--ink) 28%,transparent)"></b>System and other</span></div></div>`);
  }).join('') + group('Free up space', row('See what uses space', '', `<button class="btn" data-k="du">${d.scanning ? 'Scanning…' : 'Scan'}</button>`) + row('Empty the Trash', '', '<button class="btn" data-k="trash">Empty</button>') +
    row('Clear app caches', 'Apps rebuild these when needed', '<button class="btn" data-k="cache">Clear</button>') + row('Remove unused app parts', 'Leftovers from apps you removed', '<button class="btn" data-k="unused">Remove</button>')),
  updates: d => { const j = d.job, r = j?.result, ins = d.install;
    if (d.live) return group('', row(`${ic('update')} Install DoodleOS first`, 'You’re trying DoodleOS without installing it. Once it’s on this computer, updates appear here.'));
    return group('', row(`${ic('update')} DoodleOS and your apps`, j?.state === 'running' ? 'Checking for updates…' : r ? (r.count ? `${r.count} update${r.count > 1 ? 's' : ''} available` : 'Everything is up to date') : j?.state === 'error' ? 'Couldn’t check for updates' : 'Check to see if updates are available',
      j?.state === 'running' || ins?.state === 'running' ? '<span class="spin"></span>' : r?.count ? '<button class="btn primary" data-k="install">Update now</button>' : '<button class="btn" data-k="check">Check now</button>')) +
      (j?.state === 'error' ? `<p class="err">${esc(j.error)}</p>` : '') +
      (r?.count ? group('What’s new', [...r.system.map(u => row(esc(u.name), `${esc(u.version)}${u.kind === 'security' ? ' · security fix' : ''}`)), ...r.apps.map(a => row(esc(a), 'App update'))].join('')) : '') +
      (ins?.state === 'running' ? `<p class="muted" style="margin:12px 4px">Installing. Keep the computer on. A snapshot is saved first, so this update can be undone if something goes wrong.</p>` : '') +
      (ins?.state === 'done' && ins.result?.reboot ? group('', row('Restart to finish updating', '', '<button class="btn primary" data-k="reboot">Restart</button>')) : '') +
      (ins?.state === 'error' ? `<p class="err">${esc(ins.error)}</p>` : '') +
      fwGroup(d) + (d.doodle?.length ? group('App updates', d.doodle.map(a => row(esc(a.name), `${esc(a.from)} → ${esc(a.to)}`, a.busy ? '<span class="spin"></span>' : `<button class="btn" data-k="dupdate" data-v="${esc(a.id)}">Update</button>`)).join('')) : '') + undoGroup(d);
  },
  access: d => group('Seeing', row('Larger text', '', sw('large', d.text_size === 'large')) + row('Increase contrast', '', sw('high_contrast', d.high_contrast)) +
      row('Zoom', 'Magnifies the whole screen; it follows the mouse', `<span class="kbd">Super + plus</span> <span class="kbd">Super + minus</span>`) +
      row('Mouse pointer', 'Open apps change the next time they start', seg('cursor', [[24, 'Normal'], [32, 'Large'], [48, 'Larger'], [64, 'Huge']], d.cursor))) +
    group('Hearing the screen', row('Screen reader', d.reader_there ? 'Reads out windows, buttons and text as you move through them. Super + Alt + S turns it on or off from anywhere' : 'Orca isn’t installed', sw('reader', d.reader, d.reader_there ? '' : 'disabled'))) +
    group('Without the keyboard or mouse', row('Voice control', 'Say what to do', `<span class="kbd">Super + Shift + Space</span>`)) + group('Motion', row('Reduce motion', 'Turns off animations', sw('reduce_motion', d.reduce_motion))) + accessMore(d, ui),
  antivirus,
  about: d => `<div class="group hero"><span class="big" style="display:grid;place-items:center;width:64px;height:64px;border-radius:18px;background:var(--y);color:#403A1B">${ic('display', 'big')}</span>
      <span class="lbl"><h2>${esc(d.name)}</h2><small class="muted">${esc(d.os)}</small></span></div>` +
    group('', row('Computer name', 'Shown to other devices on your network', `<input class="field sm" id="hostname" value="${esc(d.name)}"><button class="btn" data-k="rename">Rename</button>`) +
      row('Model', '', esc(d.model || '—')) + row('Processor', '', `${esc(d.cpu)} · ${d.cores} cores`) + row('Memory', '', fmtBytes(d.memory)) +
      (d.gpu ? row('Graphics', '', esc(d.gpu)) : '') + row('Architecture', '', esc(d.arch)) + row('Kernel', '', esc(d.kernel)) +
      row('Does everything work?', 'Checks every part of this computer', '<button class="btn" data-k="hw">Check this computer</button>')),
};
function fwGroup(d) {
  const f = d.firmware || {}, j = d.fw_job;
  if (!f.there) return '';
  const busy = j?.state === 'running';
  return group('Firmware', (f.updates || []).map(u => row(esc(u.name), `${esc(u.version)} → ${esc(u.to)}${u.text ? ' · ' + esc(u.text) : ''}`, busy ? '<span class="spin"></span>' : `<button class="btn" data-k="fw_update" data-v="${esc(u.id)}">Update</button>`)).join('') +
    row(f.updates?.length ? 'From the makers of your hardware' : 'Firmware is up to date', `${(f.devices || []).length} part${(f.devices || []).length === 1 ? '' : 's'} of this computer can get firmware updates`, `<button class="btn ghost" data-k="fw_check">Look again</button>`) +
    (j?.state === 'error' ? `<p class="err">${esc(j.error)}</p>` : '') +
    (f.restart || (j?.state === 'done' && /restart|reboot/i.test(j.result || '')) ? row('Restart to put the new firmware in', 'Keep it plugged in while it restarts', '<button class="btn primary" data-k="reboot">Restart</button>') : ''));
}
function security(x) {
  if (!Object.keys(x).length) return '';
  const st = (good, text) => `<span class="small" style="font-weight:600;color:${good ? 'inherit' : 'var(--danger)'}">${text}</span>`;
  const sb = { on: ['Only trusted start-up software can run', 'On', 1], off: ['Off in your computer’s firmware settings', 'Off', 0],
    legacy: ['This computer starts in legacy (BIOS) mode', 'Not available', 1], unsupported: ['This computer’s firmware doesn’t offer it', 'Not available', 1],
    unknown: ['DoodleOS couldn’t read it from the firmware', 'Unknown', 1] }[x.secure_boot] || ['', '', 1];
  return group('Security', row('Firewall', 'Blocks connections to this computer that nobody asked for. Your own connections aren’t affected.', sw('sec_firewall', x.firewall)) +
    row('Install security fixes automatically', 'With a snapshot first, so an update can be undone from the start-up menu', sw('sec_auto', x.auto_updates)) +
    row('Virus protection', x.antivirus ? 'Doodle Antivirus is on' : 'Doodle Antivirus isn’t running', `<a class="btn" href="#antivirus">${x.antivirus ? 'Open' : 'Fix'}</a>`) +
    row('Disk encryption', x.encrypted ? 'Your files can’t be read without your password, even if the disk is taken out'
      : x.live ? 'Choose it when you install DoodleOS, to protect a lost or stolen computer' : 'Not encrypted. Choose encryption when you install DoodleOS to protect a lost or stolen computer.',
      st(x.encrypted || x.live, x.encrypted ? 'On' : x.live ? 'When installing' : 'Off')) +
    row('Secure Boot', sb[0], st(sb[2], sb[1])) +
    row('App sandbox', 'Apps and programs from other systems run walled off from your files and from each other', st(x.sandbox, x.sandbox ? 'On' : 'Missing')) +
    row('AppArmor', x.apparmor === 'live' ? 'Turns on once DoodleOS is installed' : 'The kernel limits what system services may do, even if one is broken into',
      st(x.apparmor, x.apparmor === 'live' ? 'After installing' : x.apparmor ? 'On' : 'Off')));
}
function appCheck(ac) {
  const blocked = ac.blocked || [], allowed = ac.allowed || [];
  return group('App Check', row(`${ic('shield')} Opens straight away`, 'Apps from the App Store, apps with a Doodle Signature (checked by DoodleOS) and apps from verified developers. Anything else waits here until you allow it.') +
    blocked.map(b => `<div class="item"><span class="lbl">“${esc(b.name)}” was blocked<small>${esc(PROG[b.kind] || 'Program')} · ${ago(b.at)}${b.gone ? ' · the file isn’t there any more' : ' · DoodleOS can’t check who made it'}</small></span>
      <button class="btn primary" data-k="ac_open" data-v="${esc(b.key)}" data-name="${esc(b.name)}" ${b.gone ? 'disabled' : ''}>Open Anyway</button>
      <button class="btn ghost" data-k="ac_forget" data-v="${esc(b.key)}" title="Remove from this list" aria-label="Remove">${ic('x')}</button></div>`).join('')) +
    (allowed.length ? group('Opened anyway', allowed.map(a => row(esc(a.name), `${esc(PROG[a.kind] || 'Program')} · allowed ${ago(a.allowed_at || a.at)}. ${a.key.startsWith('app:') ? 'Updates from the same developer open too.' : 'Changing the file makes it ask again.'}`,
      `<button class="btn" data-k="ac_forget" data-v="${esc(a.key)}">Stop allowing</button>`)).join('')) : '');
}
function antivirus(d) {
  const e = d.engine || {}, c = e.clamav || {}, s = d.scan || {}, q = d.quarantine || [];
  const ok = d.running && d.realtime && !q.length;
  const head = !d.running ? ['Doodle Antivirus isn’t running', 'Restart your computer to turn it back on.'] : !d.realtime ? ['Real-time protection is off', 'New files aren’t checked as they arrive. Programs are still checked before they open.']
    : q.length ? [`${q.length} item${q.length > 1 ? 's' : ''} in quarantine`, 'They’re sealed and can’t run. Decide below what happens to them.'] : ['Your computer is protected', 'New downloads, files on your Desktop and anything that starts when you log in are checked the moment they arrive.'];
  const defs = e.definitions_at ? `Updated ${ago(e.definitions_at)}` : 'They download the first time you’re online, and then your files are checked again. Until then DoodleOS’s own detection protects you.';
  const engines = `DoodleOS heuristics${c.engine ? ` · ${esc(c.engine)}${c.signatures ? ` (${Number(c.signatures).toLocaleString()} signatures)` : ''}` : ' · ClamAV'}`;
  const last = d.last_scan;
  return `<div class="group hero"><span class="big" style="display:grid;place-items:center;width:64px;height:64px;border-radius:18px;background:${ok ? 'var(--y)' : '#F3C9C2'};color:#403A1B">${ic('shield', 'big')}</span>
      <span class="lbl"><h2>${head[0]}</h2><small class="muted">${head[1]}</small></span></div>` +
    group('Protection', row('Real-time protection', 'Checks files the moment they arrive', sw('av_rt', d.realtime, d.running ? '' : 'disabled')) +
      row('Engines', engines + (e.busy ? ' · checking a file' : e.loaded ? ' · ready' : ' · loads when needed, to save memory')) +
      row('Virus definitions', defs + (e.clamav_error && !c.engine ? ` · ${esc(e.clamav_error)}` : ''), d.updating ? '<span class="spin"></span>' : '<button class="btn" data-k="av_update">Update now</button>')) +
    group('Scan', s.running
      ? `<div class="item" style="display:block"><div class="row"><b>Scanning your files…</b><span class="grow"></span><button class="btn" data-k="av_cancel">Stop</button></div>
         <div class="stack" style="height:8px"><i style="width:${s.total ? (100 * s.done / s.total).toFixed(1) : 0}%;background:var(--y)"></i></div>
         <small class="muted">${s.total ? `${s.done.toLocaleString()} of ${s.total.toLocaleString()} files${s.current ? ` · ${esc(s.current)}` : ''}` : 'Finding your files…'}${s.found ? ` · ${s.found} found` : ''}</small></div>`
      : row('Scan my files', last ? `Last scan ${ago(last.at)}: ${last.files.toLocaleString()} files, ${last.found ? `${last.found} threat${last.found > 1 ? 's' : ''} moved to quarantine` : 'nothing found'}${last.finished ? '' : ' (stopped early)'}` : 'Checks everything in your home folder. You can keep working while it runs.',
        `<button class="btn primary" data-k="av_scan" ${d.running ? '' : 'disabled'}>Scan now</button>`)) +
    group('Quarantine', q.map(x => `<div class="item"><span class="lbl">${esc(x.name)}<small>${esc(x.threat)} · found by ${esc(x.engine)} ${ago(x.at)}<br>Was in ${esc(String(x.path).replace(/\/[^/]*$/, '') || '/')}</small></span>
      <button class="btn" data-k="av_restore" data-v="${esc(x.id)}" data-name="${esc(x.name)}">Open Anyway</button>
      <button class="btn danger" data-k="av_erase" data-v="${esc(x.id)}" data-name="${esc(x.name)}">Erase for Good</button></div>`).join('')
      || row('Nothing in quarantine', 'Threats are sealed here, encrypted so they can’t run or be opened, until you decide.')) +
    ((d.events || []).length ? group('Recent activity', d.events.slice(0, 8).map(v => row(esc({ quarantined: 'Moved to quarantine', found: 'Found', suspicious: 'Looked suspicious', restored: 'Opened anyway', erased: 'Erased for good' }[v.kind] || v.kind) + ': ' + esc(String(v.path).split('/').pop()),
      `${esc(v.name || '')} · ${ago(v.at)}`)).join('')) : '');
}
// The list is empty for a moment after Wi-Fi starts: keep looking until something shows up.
let looking = 0;
function lookAgain(d) {
  clearTimeout(looking);
  if (d.on && !(d.networks || []).length) looking = setTimeout(async () => { if (pane() !== 'wifi') return; if (busy || document.hidden) return lookAgain(d); const n = await api('sys/wifi', { action: 'scan' }).catch(() => null); if (n && pane() === 'wifi') { data = n; render(); } }, 1500);
}
// Files only accepts full addresses such as smb://192.168.1.20; here a plain IP address or name is enough.
const shares = () => group('Shared folders', `<div class="item"><span class="lbl">Open a shared folder<small>On a Windows PC, a Mac or a NAS. Type its IP address or name, and it opens in Files.</small></span></div>
  <div class="pw on"><input class="field" id="share" placeholder="192.168.1.20" aria-label="Address of the other computer">${sel('share_kind', [['smb', 'Windows, Mac or NAS'], ['sftp', 'SSH (SFTP)'], ['ftp', 'FTP']], 'smb')}<button class="btn" data-k="share_open">Connect</button></div>`);
const wired = d => (d.connections || []).length ? group('Other connections', d.connections.map(c => row(`${esc(c.name)}`, `${c.type} · ${esc(c.device || '')}`)).join('')) : '';
const WP = { glow: 'background:radial-gradient(70% 70% at 85% 10%,color-mix(in srgb,var(--y) 67%,transparent),transparent 62%),radial-gradient(60% 60% at 5% 100%,var(--cream),transparent 60%),#F2F1E6',
  sunrise: 'background:linear-gradient(170deg,var(--cream),#F2F1E6 55%)', dots: 'background:radial-gradient(circle at 1px 1px,rgba(64,58,27,.18) 1.2px,transparent 0) 0 0/10px 10px,#F2F1E6', plain: 'background:#F2F1E6' };
function langName(l) { try { const c = l.split('.')[0].replace('_', '-'); return new Intl.DisplayNames([c], { type: 'language' }).of(c) + ` (${c})`; } catch { return l; } }

// ---------------------------------------------------------------- what each control does
const look = v => api('settings/look', v).then(x => { data = x; render(); });
const setPower = (k, v) => sys('power', 'settings', { [k]: +v || (v === true || v === false ? v : 0) });
const HANDLERS = {
  wifi: {
    wifi_on: v => sys('wifi', 'toggle', { on: v }), scan: () => sys('wifi', 'scan'),
    join: i => { const n = data.networks[+i]; if (!n.secure || n.saved) return sys('wifi', 'connect', { ssid: n.ssid }); $('#pw' + i).classList.add('on'); $(`[data-pw="${i}"]`).focus(); },
    connect: i => sys('wifi', 'connect', { ssid: data.networks[+i].ssid, password: $(`[data-pw="${i}"]`).value }),
    disconnect: s => sys('wifi', 'disconnect', { ssid: s }), forget: s => sys('wifi', 'forget', { ssid: s }),
    hidden: () => sys('wifi', 'connect', { ssid: $('#hid').value, password: $('#hidpw').value, hidden: true }),
    share_kind: () => {}, share_open: () => api('sys/wifi', { action: 'open_share', address: $('#share').value, kind: $('[data-k="share_kind"]').value }).catch(err),
  },
  bluetooth: { bt_on: v => sys('bluetooth', 'toggle', { on: v }), bt_scan: () => { sys('bluetooth', 'scan'); setTimeout(show, 13000); },
    bt_connect: m => sys('bluetooth', 'connect', { mac: m }), bt_disconnect: m => sys('bluetooth', 'disconnect', { mac: m }), bt_forget: m => sys('bluetooth', 'forget', { mac: m }) },
  sound: { out: v => sys('sound', 'default', { id: +v }), in: v => sys('sound', 'default', { id: +v }), mute: v => sys('sound', 'mute', { on: v }), startsound: v => sys('sound', 'startup', { on: v }), inmute: v => sys('sound', 'mute', { on: v, input: true }),
    vol: v => sys('sound', 'volume', { value: v / 100 }), invol: v => sys('sound', 'volume', { value: v / 100, input: true }),
    ap_mute: k => { const a = data.apps.find(x => x.key === k); if (a) sys('sound', 'app_mute', { ids: a.ids, on: !a.muted }); },
    '*': (v, el, k) => { const a = k.startsWith('ap_vol:') && data.apps.find(x => x.key === k.slice(7)); if (a) sys('sound', 'app_volume', { ids: a.ids, value: v / 100 }); } },
  display: {
    bright: v => api('sys/display', { action: 'brightness', value: +v }), 'bright:live': v => { clearTimeout(HANDLERS.t); HANDLERS.t = setTimeout(() => api('sys/display', { action: 'brightness', value: +v }), 50); },
    night: v => sys('display', 'night_light', { night_light: v }), temp: v => sys('display', 'night_light', { night_temp: 8500 - v }), nwhen: v => sys('display', 'night_light', { night_when: v }), tone: v => sys('display', 'night_light', { tone: +v }),
    nfrom: v => v && sys('display', 'night_light', { night_from: v }), nto: v => v && sys('display', 'night_light', { night_to: v }),
    '*': (v, el, k) => { const [what, name] = k.split(':'); if (!name) return;
      const arg = { mode: { mode: v }, scale: { scale: +v }, rot: { transform: v }, en: { enabled: v } }[what];
      if (arg) sys('display', 'apply', { name, ...arg }); },
  },
  look: { dark_when: v => look({ dark_when: v }), dark_from: v => v && look({ dark_from: v }), dark_to: v => v && look({ dark_to: v }), theme: v => look({ theme: v }), wallpaper: v => look({ wallpaper: v }), text_size: v => look({ text_size: v }), effects: v => look({ effects: v }), accent: v => look({ accent: v.toUpperCase() }).catch(e => { render(); err(e); }), themes: () => api('act', { act: { type: 'store', id: 'themes' } }),
    wp_own: () => $('#wpfile').click(), wp_file: (_v, el) => { const f = el.files[0]; if (f) asData(f).then(x => api('themes/picture', { data: x })).then(show).catch(err); } },
  access: { ...accessAct({ err, show }), cursor: v => sys('access', '', { cursor: +v }), reader: v => sys('access', '', { reader: v }), ...Object.fromEntries([['large', v => ({ text_size: v ? 'large' : 'normal' })], ['high_contrast', v => ({ high_contrast: v })], ['reduce_motion', v => ({ reduce_motion: v })]].map(([k, f]) => [k, v => api('settings/look', f(v)).then(() => show(true)).catch(err)])) },
  dock: {
    dsize: v => api('dock', { size: +v }).then(show), autohide: v => api('dock', { autohide: v }).then(show),
    unpin: id => api('dock', { id, pin: false }).then(show),
    up: i => { const p = data.pinned.slice(); i = +i; [p[i - 1], p[i]] = [p[i], p[i - 1]]; api('dock', { pinned: p }).then(show); },
  },
  notifications: { dnd: v => sys('notifications', '', { on: v }), nq: v => sys('notifications', 'set', { quiet_sharing: v }), nh: v => sys('notifications', 'set', { history: v }),
    nskip: a => a && sys('notifications', 'set', { history_skip: [...new Set([...(data.history_skip || []), a])] }), nkeep: a => sys('notifications', 'set', { history_skip: (data.history_skip || []).filter(x => x !== a) }) },
  ai: {
    ...aiAct({ err, show, data: () => data }), ...memoryAct({ err, show }),
    ai_on: v => api('settings/ai', { enabled: v }).then(show), vision: v => api('settings/ai', { vision: v }), idle: v => api('settings/ai', { idle_unload: +v }),
    apps_ai: v => api('settings/ai', { apps_may_use_ai: v }),
    // Getting a model means wanting the AI: it turns on too (it was off if Setup skipped it).
    m_get: id => (data.enabled ? Promise.resolve() : api('settings/ai', { enabled: true })).then(() => api('models', { action: 'download', id })).then(show).catch(err),
    m_cancel: id => api('models', { action: 'cancel', id }),
    m_use: id => api('models', { action: 'choose', id }).then(show).catch(err),
    m_delete: id => { if (confirm('Delete this model? You can download it again later.')) api('models', { action: 'delete', id }).then(show); },
  },
  power: { ...powerAct({ sys }), profile: v => sys('power', 'profile', { value: v }), '*': (v, el, k) => setPower(k, el.type === 'checkbox' ? v : +v) },
  input: { '*': (v, el, k) => sys('input', '', { [k]: el.type === 'checkbox' ? v : +v }) },
  keyboard: { layout: v => api('sys/region', { action: 'layout', value: v }).then(show).catch(err),
    appkey: (v, el) => api('app-shortcut/switch', { app: el.dataset.app, id: el.dataset.id, on: v }).then(show).catch(e => { err(e); show(); }) },
  time: { ntp: v => sys('time', 'ntp', { on: v }), tz: v => sys('time', 'timezone', { value: v }), clock_24h: v => sys('time', 'clock', { clock_24h: v }), show_seconds: v => sys('time', 'clock', { show_seconds: v }) },
  region: { lang: v => sys('region', 'language', { value: v }) },
  users: {
    pwd: n => { $('#pw-' + CSS.escape(n)).classList.toggle('on'); },
    pwdset: n => sys('users', 'password', { name: n, password: $(`[data-np="${CSS.escape(n)}"]`).value }),
    udel: n => { if (confirm(`Remove ${n}? Their files will be deleted.`)) sys('users', 'delete', { name: n }); },
    uadd: () => sys('users', 'add', { full: $('#nu-full').value, name: $('#nu-name').value.trim(), password: $('#nu-pw').value, admin: $('[data-k=nu_admin]').checked }),
    nu_admin: () => {},
  },
  privacy: {
    sec_firewall: v => api('sys/privacy', { security: 'firewall', on: v }).then(d => { data = d; render(); }).catch(e => { err(e); show(); }),
    sec_auto: v => api('sys/privacy', { security: 'auto_updates', on: v }).then(d => { data = d; render(); }).catch(e => { err(e); show(); }),
    ac_open: (key, el) => {
      const after = key.startsWith('app:') ? 'From now on it opens without asking, and so do its updates from the same developer.'
        : 'From now on this exact file opens without asking; if it changes, you’ll be asked again.';
      if (confirm(`Open “${el.dataset.name}”?\n\nDoodleOS can’t check who made it. Open it only if you trust where it came from. ${after}`)) api('sys/privacy', { app_check_open: key }).then(d => { data = d; render(); }).catch(err);
    },
    ac_forget: key => api('sys/privacy', { app_check_forget: key }).then(d => { data = d; render(); }).catch(err),
    sdkperm: (v, el) => api('sys/privacy', { sdk_app: el.dataset.app, perm: el.dataset.perm, allow: v }).then(show).catch(err),
    sdkreset: who => api('sys/privacy', { sdk_reset: who }).then(show).catch(err),
    revoke: key => api('sys/privacy', { key }).then(show), ai_reset: app => api('sys/privacy', { ai_app: app }).then(show), clip_on: v => api('settings/clipboard', { enabled: v }), clip_secret: v => api('settings/clipboard', { ignore_secrets: v }),
    clip_forget: v => api('settings/clipboard', { forget_after_hours: +v }) },
  antivirus: {
    av_rt: v => sys('antivirus', 'realtime', { on: v }), av_scan: () => sys('antivirus', 'scan'), av_cancel: () => sys('antivirus', 'cancel'),
    av_update: () => sys('antivirus', 'update'),
    av_restore: (id, el) => { if (confirm(`Open “${el.dataset.name}” anyway?\n\nDoodle Antivirus found a threat in it. It goes back where it was, opens, and won’t be stopped again. Only do this if you’re sure it’s safe.`)) sys('antivirus', 'restore', { id }); },
    av_erase: (id, el) => { if (confirm(`Erase “${el.dataset.name}” for good?\n\nEvery byte and its key are overwritten, so it can’t be recovered.`)) sys('antivirus', 'erase', { id }); },
  },
  compat: { install_wine: () => sys('compat', 'install_wine'), remove_wine: () => sys('compat', 'remove_wine'), ask_every: v => sys('compat', 'settings', { ask_every_time: v }) },
  printers: { pr_wizard: () => api('act', { act: { type: 'app', name: 'scanner', page: '' } }).catch(err), pr_choose: id => sys('printers', 'choose', { id }), pr_test: id => sys('printers', 'test', { id }), pr_cancel: id => sys('printers', 'cancel', { id }), pr_manage: () => sys('printers', 'manage') },
  defaults: { '*': (v, el, k) => k.startsWith('def:') && sys('defaults', '', { kind: k.slice(4), app: v }) },
  storage: { du: () => sys('storage', 'scan'), trash: () => sys('storage', 'empty_trash'), cache: () => sys('storage', 'clear_cache'), unused: () => sys('storage', 'unused_apps') },
  updates: { fw_check: () => sys('updates', 'fw_check'), fw_update: id => { if (confirm('Update this firmware? Keep the computer plugged in and don’t turn it off. Some firmware is put in at the next restart.')) sys('updates', 'fw_update', { id }); },
    dupdate: id => { data.doodle.find(a => a.id === id).busy = true; render(); api('dstore/install', { id }).catch(err); }, check: () => sys('updates', 'check'), install: () => sys('updates', 'install'), reboot: () => api('power', { action: 'restart' }),
    undo: name => { if (confirm('Go back to before the last update? Apps and system changes since then are undone; your files stay. You’ll restart afterwards.')) sys('updates', 'undo', { name }); } },
  about: { hw: () => { location.hash = '#hardware'; }, rename: () => sys('about', 'rename', { value: $('#hostname').value }) },
};

// ---------------------------------------------------------------- live updates
on('model', d => { if (pane() === 'ai' && data.voice?.models) { const v = data.voice.models.find(x => x.id === d.id); if (v) { v.job = d.job; if (d.job?.state === 'done') show(true); else render(); return; } }
  if (pane() !== 'ai') return; const m = data.models?.find(x => x.id === d.id); if (m) { m.job = d.job; render(); } });
on('models', () => pane() === 'ai' && show(true));
on('dstore', d => pane() === 'updates' && ['done', 'error'].includes(d.job?.state) && show(true));
on('job', () => ['bluetooth', 'storage', 'updates', 'compat'].includes(pane()) && show(true));   // quietly: no "Loading…" under the pointer
on('sys', d => { if (d.section === 'antivirus' && pane() === 'antivirus') show(true); });
// Doodle Antivirus and App Check work in the background, so their panes keep up by themselves:
// every second while a scan runs, every few seconds otherwise, redrawn only when something changed.
const LIVE = { antivirus: d => [d.running, d.realtime, d.updating, d.scan, d.engine?.loaded, d.engine?.busy, d.engine?.definitions_at, d.quarantine?.map(x => x.id), d.events?.[0]?.at],
  privacy: d => [d.app_check, d.security] };
let liveTick = 0;
setInterval(() => {
  const id = pane(), sig = LIVE[id];
  if (!sig || busy || document.hidden || (!data.scan?.running && ++liveTick % 4)) return;
  api(`sys/${id}`).then(d => { if (pane() === id && JSON.stringify(sig(d)) !== JSON.stringify(sig(data))) { data = d; render(); } }).catch(() => {});
}, 1000);
on('settings', d => { if ((d.section === 'dock' && pane() === 'dock') || (d.section === 'look' && ['look', 'access'].includes(pane()))) show(true); });
// Typing into a field shouldn't be interrupted by a live refresh.
document.addEventListener('focusin', e => { busy = e.target.matches('#pane input.field, #pane textarea'); });
document.addEventListener('focusout', () => { busy = false; });
install({ NAV, KEYWORDS, TITLES, P, HANDLERS, ui, pane, show, ctx: { sys, err, render, show, data: () => data } });
layout(); meLoad(); on('account', meLoad);
addEventListener('pane-refresh', () => show(true));
on('captions', d => pane() === 'access' && 'on' in d && !d.text && d.on !== data.captions?.on && show(true));
setInterval(() => { if (pane() === 'sound' && !busy && !document.hidden && !$('#pane input[type=range]:active')) api('sys/sound').then(d => { if (pane() === 'sound' && JSON.stringify(d) !== JSON.stringify(data)) { data = d; render(); } }).catch(() => {}); }, 2000);
drawNav(); show();
host({ type: 'ready', title: 'Settings' });
