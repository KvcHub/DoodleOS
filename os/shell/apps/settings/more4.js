// Settings panes of DoodleOS 2.0, second round: apps, starting up, the disk and how the computer is doing.
import { $, $$, api, on, ic, esc, fmtBytes, appIcon } from '../../ui/kit.js';
import { define } from './more.js';

const intro = t => `<p class="muted" style="margin:-8px 4px 14px">${t}</p>`;
const val = id => $('#' + id)?.value ?? '';
const face = a => `<span class="aico">${!a.icon || a.icon === 'application-x-executable' ? ic('window') : appIcon({ id: a.icon.endsWith('.desktop') ? a.icon : a.id?.endsWith('.desktop') ? a.id : (a.id || a.name) + '.desktop', icon: a.icon, name: a.name }, 30)}</span>`;

// ---------------------------------------------------------------- App Sandboxes
const BOX = { full: ['ok', 'In a box'], own: ['ok', 'Boxes its own pages'], some: ['warn', 'Held back a little'], none: ['none', 'No box'] };
const USES = { cam: ['camera', 'camera'], mic: ['mic', 'microphone'], screen: ['window', 'screen'], sound: ['vol', 'sound'] };
define('boxes', {
  title: 'App Sandboxes', icon: 'shield', after: 'appperms', keys: 'sandbox running apps isolated camera microphone internet stop task manager memory processor',
  load: () => api('sys/boxes'),
  draw: (d, { row, group }) => { const u = d.apps.filter(a => a.using.some(x => x !== 'sound'));
    return intro('What’s running now, how well it’s walled off from your files, and what it’s using at this moment.') +
      (u.length ? `<div class="note2">${u.map(a => `<b>${esc(a.name)}</b> is using your ${a.using.filter(x => x !== 'sound').map(x => USES[x]?.[1] || x).join(' and ')}.`).join(' ')}</div>` : '') +
      group('', d.apps.map(a => `<div class="item">${face(a)}<span class="lbl">${esc(a.name)} ${a.using.map(x => USES[x] ? `<span title="Using your ${USES[x][1]}">${ic(USES[x][0])}</span>` : '').join(' ')}<small>${esc(a.text)}<br>${fmtBytes(a.memory)} memory${a.cpu != null ? ` · ${a.cpu}% of a processor core` : ''}${a.online ? ` · ${a.online} connection${a.online > 1 ? 's' : ''} to the internet` : ''}</small></span>
        <span class="badge ${BOX[a.box][0] === 'ok' ? 'y' : ''}">${BOX[a.box][1]}</span>${a.main ? '' : `<button class="btn small" data-k="bx_stop" data-v="${esc(a.id)}">Stop</button>`}</div>`).join('') || row('Nothing is running', 'Open an app and it shows up here')) +
      `<p class="muted small" style="margin:12px 4px">Apps from the App Store always run in a box. What they may reach: <a href="#appperms">App Permissions</a>. Cut one off from the internet: <a href="#netapps">Internet per App</a>.</p>`; },
  act: ({ data, err, render }) => ({ bx_stop: (id, el) => { el.disabled = true; api('sys/boxes', { action: 'stop', id }).then(r => { Object.assign(data(), r); render();
    if (r.asking) err('It asks you something first. Look at its window.'); else if (r.apps.some(a => a.id === id) && confirm('It’s still running. Stop it the hard way? Anything not saved is lost.')) api('sys/boxes', { action: 'kill', id }).then(x => { Object.assign(data(), x); render(); }).catch(err); }).catch(err); } }),
});
setInterval(() => { if (location.hash === '#boxes' && !document.hidden && !$('#pane .btn:focus')) dispatchEvent(new CustomEvent('pane-refresh')); }, 4000);

// ---------------------------------------------------------------- Internet per App
let nfind = '';
define('netapps', {
  title: 'Internet per App', icon: 'globe', after: 'boxes', keys: 'firewall internet per app block offline network access allow',
  load: () => api('sys/netapps'),
  draw: (d, { row, sw, group }) => { const off = d.apps.filter(a => !a.on && !a.never).length;
    const list = k => d.apps.filter(a => (k === 'native') === (a.kind === 'native')).map(a => `<div class="item" data-name="${esc(a.name.toLowerCase())}">${face(a)}<span class="lbl">${esc(a.name)}${a.never ? '<small>Never asked for the internet, so it has none</small>' : a.running && a.kind === 'native' ? '<small>Open now: a change counts the next time it starts</small>' : ''}</span>${a.never ? '' : sw('na_set', a.on, `data-app="${esc(a.id)}"`)}</div>`).join('');
    const st = list('store'), na = list('native');
    return intro(`Switch an app off and it can’t reach the internet or your network at all. ${off ? `${off} app${off > 1 ? 's are' : ' is'} cut off now.` : 'Everything is allowed now.'}`) +
      `<input class="field" data-filter-items placeholder="Find an app" aria-label="Find an app" style="margin-bottom:12px" value="${esc(nfind)}">` +
      (st ? group('From the App Store', st) : '') + (na ? group('Came with DoodleOS or installed with apt', na) : '') + (d.apps.length ? '' : group('', row('No apps yet', ''))); },
  act: ({ data, render, err, show }) => ({ na_set: (v, el) => api('sys/netapps', { app: el.dataset.app, on: v }).then(r => { Object.assign(data(), r); render(); filterItems(); }).catch(e => { err(e); show(true); }) }),
});
const filterItems = () => $$('#pane [data-name]').forEach(x => { x.style.display = x.dataset.name.includes(nfind) ? '' : 'none'; });
document.addEventListener('input', e => { if (e.target.matches('[data-filter-items]')) { nfind = e.target.value.trim().toLowerCase(); filterItems(); } });
addEventListener('hashchange', () => { nfind = ''; });

// ---------------------------------------------------------------- Guest & Kiosk
let kk = null, kform = {};
define('guests', {
  title: 'Guest & Kiosk', icon: 'user', after: 'users', keys: 'guest account kiosk mode one app full screen visitor public library shop',
  load: () => api('sys/guests'),
  draw: (d, { row, sw, sel, seg, group }) => {
    if (d.am_guest) return group('', row('You’re using the guest account', 'Everything you do here is erased when you log out'));
    const k = d.kiosk, kind = kk || 'web';
    return group('Guest', row('Guest account', 'A visitor can log in without a password. Everything they did is erased when they log out, and they can’t see your files.', sw('gu_guest', d.guest)) +
        (d.guest ? row('Try it', 'Log out and choose “Guest” on the login screen') : '')) +
      (d.guest && d.children ? `<p class="muted small" style="margin:8px 4px 14px">There’s a child’s account on this computer. Screen time and app limits don’t count in the guest account, so you may want to leave it off.</p>` : '') +
      group('Kiosk', k ? row(`This computer is a kiosk`, `It starts straight into ${esc(k.kind === 'web' ? k.url : k.name || k.app)} and shows nothing else${k.reset ? `. After ${k.reset} minutes without anyone it starts over` : ''}`, '<button class="btn danger" data-k="gu_off">Stop being a kiosk</button>') + `<div class="item"><span class="lbl">Getting out<small>Press these together. You’re back at the login screen.</small></span><span class="kbd">${esc(d.keys)}</span></div>`
        : row('One app or website, nothing else', 'For a shop, a library or a screen on the wall. The computer starts straight into it.') +
          row('Show', '', seg('gu_kind', [['web', 'A website'], ['app', 'An app']], kind)) +
          (kind === 'web' ? row('Address', '', `<input class="field sm" id="gu-url" placeholder="example.com/menu" value="${esc(kform.url || '')}">`) : row('App', '', `<select class="field" id="gu-app">${d.apps.map(a => `<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('')}</select>`)) +
          row('Start over when nobody uses it', 'Closes everything and begins fresh for the next person', `<select class="field" id="gu-reset">${[[0, 'Never'], [1, 'After 1 minute'], [3, 'After 3 minutes'], [5, 'After 5 minutes'], [10, 'After 10 minutes'], [30, 'After 30 minutes']].map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select>`) +
          `<div class="item"><span class="lbl muted small">Remember how to get out: ${esc(d.keys)}. It takes you to the login screen, where you log in as usual.</span><button class="btn primary" data-k="gu_kiosk">Make it a kiosk…</button></div>`);
  },
  act: ({ sys, render }) => ({ gu_guest: v => sys('guests', 'guest', { on: v }), gu_kind: v => { kform.url = val('gu-url') || kform.url; kk = v; render(true); }, gu_off: () => sys('guests', 'kiosk-off'),
    gu_kiosk: () => { const b = (kk || 'web') === 'web' ? { kind: 'web', url: val('gu-url') } : { kind: 'app', app: val('gu-app') }; kform.url = b.url || kform.url;
      if (confirm('From the next start on, this computer shows only that.\n\nTo get out: Ctrl + Alt + Shift + Q. Go on?')) sys('guests', 'kiosk', { ...b, reset: +val('gu-reset') }); } }),
});

// ---------------------------------------------------------------- Start-up Apps
define('startup', {
  title: 'Start-up Apps', icon: 'bolt', after: 'defaults', keys: 'startup apps autostart login open by itself',
  load: () => api('sys/startup'),
  draw: (d, { row, sw, sel, group }) => group('Open when I log in', d.apps.map(a => `<div class="item">${face({ ...a, id: a.file })}<span class="lbl">${esc(a.name)}</span>${sw('st_set', a.on, `data-file="${esc(a.file)}"`)}${a.mine ? `<button class="btn ghost" data-k="st_del" data-v="${esc(a.file)}" aria-label="Remove ${esc(a.name)}">${ic('trash')}</button>` : ''}</div>`).join('') +
      `<div class="item"><span class="lbl">${d.apps.length ? 'Add another' : 'Nothing opens by itself yet'}<small>They open one after another, once the desktop is there</small></span>${sel('st_add', [['', 'Choose an app…'], ...d.more.map(a => [a.id, a.name])], '')}</div>`) +
    (d.system.length ? group('Helpers of the system', d.system.map(a => row(esc(a.name), '', sw('st_set', a.on, `data-file="${esc(a.file)}"`))).join('')) + '<p class="muted small" style="margin:8px 4px">Small programs other apps need. Leave them on unless you know what they do.</p>' : ''),
  act: ({ sys }) => ({ st_set: (v, el) => sys('startup', 'switch', { file: el.dataset.file, on: v }), st_add: id => id && sys('startup', 'add', { id }), st_del: f => sys('startup', 'remove', { file: f }) }),
});

// ---------------------------------------------------------------- Start-up Systems
define('boot', {
  title: 'Start-up Systems', icon: 'restart', after: 'startup', keys: 'dual boot windows linux start first boot order restart into macos menu uefi',
  load: () => api('sys/boot'),
  draw: (d, { row, seg, group }) => !d.available ? group('', row('This computer starts the old way', 'It has no UEFI, so the order is chosen in its own setup menu (often F2 or Del while it starts).')) :
    intro('Every system on this computer, and which one starts.') +
    group('Systems', d.systems.map(s => `<div class="item"><span class="sq2">${ic(s.kind === 'windows' ? 'window' : s.kind === 'doodleos' ? 'star' : 'disk')}</span><span class="lbl">${esc(s.name)}<small>${[s.here ? 'Running now' : '', s.id === d.first ? 'Starts by itself' : '', s.id === d.next ? 'Next start' : ''].filter(Boolean).join(' · ') || '&nbsp;'}</small></span>
      ${s.here ? '' : `<button class="btn small" data-k="bo_next" data-v="${s.id}" data-name="${esc(s.name)}">Restart into it</button>`}${s.id === d.first ? '' : `<button class="btn ghost small" data-k="bo_first" data-v="${s.id}">Always start this</button>`}</div>`).join('')) +
    group('Start-up menu', row('Show the menu', 'Choose a system, or undo an update, each time the computer starts', seg('bo_menu', [[0, 'Only with Esc'], [3, '3 seconds'], [8, '8 seconds']], [0, 3, 8].includes(d.menu) ? d.menu : 8))) +
    `<p class="muted small" style="margin:12px 4px">“Restart into it” counts once: after that the usual system starts again. Want Windows next to DoodleOS? The installer can make room for both.</p>`,
  act: ({ sys }) => ({ bo_first: id => sys('boot', 'first', { id }), bo_next: (id, el) => { if (confirm(`Restart into ${el.dataset.name} now? Save your work first.`)) sys('boot', 'next', { id, restart: true }); }, bo_menu: v => sys('boot', 'menu', { seconds: +v }) }),
});

// ---------------------------------------------------------------- Clean Up
let at = '', ticks = null;
define('cleaner', {
  title: 'Clean Up', icon: 'sparkle', after: 'storage', keys: 'clean up disk space big files cache junk free space cleaner trash',
  load: () => api('sys/cleaner').then(d => at ? api('cleaner?path=' + encodeURIComponent(at)).catch(() => { at = ''; return d; }) : d),
  draw: (d, { row, group }) => {
    const used = d.size - d.free, pc = Math.round(100 * used / d.size);
    ticks ||= new Set(['cache', 'flatcache', 'trash']);
    const sum = d.safe.filter(s => ticks.has(s.id)).reduce((n, s) => n + s.bytes, 0), max = Math.max(1, ...d.folder.items.map(i => i.bytes));
    const crumbs = [['', 'My files'], ...d.folder.path.split('/').filter(Boolean).map((p, i, a) => [a.slice(0, i + 1).join('/'), p])];
    return `<div class="group hero"><span class="lbl"><h2>${fmtBytes(d.free)} free</h2><small class="muted">${fmtBytes(used)} of ${fmtBytes(d.size)} used</small><span class="stack"><i style="width:${pc}%;background:${pc > 92 ? 'var(--danger)' : 'var(--y)'}"></i></span></span>${d.busy ? '<span class="spin"></span>' : '<button class="btn" data-k="cl_scan">Look again</button>'}</div>` +
      (!d.at ? group('', row('Adding up your files…', 'This takes a moment the first time')) :
      group('Safe to remove', (d.safe.map(s => `<label class="item"><input type="checkbox" class="tick" data-k="cl_tick" data-id="${s.id}" ${ticks.has(s.id) ? 'checked' : ''}><span class="lbl">${esc(s.name)}<small>${esc(s.text)}</small></span><span class="muted">${fmtBytes(s.bytes)}</span></label>`).join('') || row('Nothing to clean', 'There’s no junk worth mentioning')) +
        (d.safe.length ? `<div class="item"><span class="lbl"></span><button class="btn primary" data-k="cl_clear" ${d.safe.some(s => ticks.has(s.id)) && !d.busy ? '' : 'disabled'}>Remove ${fmtBytes(sum)}</button></div>` : '')) +
      group('What takes up space', `<div class="item crumbs">${crumbs.map(([p, t], i) => i === crumbs.length - 1 ? `<b>${esc(t)}</b>` : `<button class="btn ghost small" data-k="cl_go" data-v="${esc(p)}">${esc(t)}</button>›`).join(' ')}<span class="grow"></span><span class="muted">${fmtBytes(d.folder.total)}</span></div>` +
        (d.folder.items.map(i => `<div class="item"><span class="sq2">${ic(i.dir ? 'folder' : 'file')}</span><span class="lbl">${i.dir ? `<button class="filerow" data-k="cl_go" data-v="${esc(i.path)}">${esc(i.name)}</button>` : esc(i.name)}<span class="meter" style="margin-top:5px"><i style="width:${Math.max(1, 100 * i.bytes / max)}%"></i></span></span><span class="muted num">${fmtBytes(i.bytes)}</span>${i.hidden || i.path.startsWith('.') ? '<span style="width:40px"></span>' : `<button class="btn ghost" data-k="cl_del" data-v="${esc(i.path)}" aria-label="Move ${esc(i.name)} to the Trash">${ic('trash')}</button>`}</div>`).join('') || row('This folder is empty', '')) +
        (d.folder.more ? row(`${d.folder.more.count} smaller ones`, '', `<span class="muted">${fmtBytes(d.folder.more.bytes)}</span>`) : '')) +
      (d.big.length ? group('Biggest files', d.big.slice(0, 12).map(b => `<div class="item"><span class="lbl">${esc(b.name)}<small>${esc(b.path.split('/').slice(0, -1).join(' › ') || 'My files')} · last changed ${new Date(b.at * 1000).toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' })}</small></span><span class="muted num">${fmtBytes(b.bytes)}</span><button class="btn ghost" data-k="cl_del" data-v="${esc(b.path)}" aria-label="Move ${esc(b.name)} to the Trash">${ic('trash')}</button></div>`).join('')) : ''));
  },
  act: ({ sys, err, show, data, render }) => ({ cl_scan: () => sys('cleaner', 'scan', { at }), cl_tick: (v, el) => { v ? ticks.add(el.dataset.id) : ticks.delete(el.dataset.id); render(); },
    cl_go: p => { at = p || ''; show(true); }, cl_del: p => { if (confirm(`Move “${p.split('/').pop()}” to the Trash?`)) sys('cleaner', 'trash', { path: p, at }); },
    cl_clear: (_v, el) => { el.disabled = true; const what = data().safe.map(s => s.id).filter(i => ticks.has(i)); api('sys/cleaner', { action: 'clear', what, at }).then(() => show(true)).catch(e => { err(e); show(true); }); } }),
});
let told = 0;
on('model', () => { if (location.hash === '#access' && Date.now() - told > 900) { told = Date.now(); dispatchEvent(new CustomEvent('pane-refresh')); } });
on('sys', d => { if (['cleaner', 'fonts', 'memory'].includes(d.section) && location.hash === `#${d.section === 'memory' ? 'ai' : d.section}`) dispatchEvent(new CustomEvent('pane-refresh')); });

// ---------------------------------------------------------------- Disk Encryption
let cform = '', ckey = null, cdrive = null;
const pw = (id, ph) => `<input class="field" type="password" id="${id}" placeholder="${ph}" autocomplete="off" data-noenter>`;
define('crypt', {
  title: 'Disk Encryption', icon: 'key', after: 'cleaner', keys: 'encryption disk password recovery key usb stick encrypt luks lock drive',
  load: () => api('sys/crypt'),
  draw: (d, { row, group }) => {
    const busy = d.job?.state === 'running';
    return `<div class="group hero"><span class="heroic ${d.locked ? '' : 'none'}">${ic('lock')}</span><span class="lbl"><h2>${d.locked ? 'This disk is encrypted' : d.live ? 'DoodleOS isn’t installed yet' : 'This disk isn’t encrypted'}</h2><small class="muted">${d.locked ? 'Without your disk password nobody can read it, even if they take the disk out.' : d.live ? 'Choose “Encrypt the disk” in the installer.' : 'A disk can only be encrypted while DoodleOS is being installed. Make a backup first (Settings › Backup), install again with “Encrypt the disk”, then get your files back. You can encrypt USB sticks and other drives below right now.'}</small></span></div>` +
      (d.locked ? group('Disk password', row('Change it', 'What you type when the computer starts. It isn’t your login password.', '<button class="btn" data-k="cr_form" data-v="password">Change…</button>') +
          (cform === 'password' ? `<div class="item"><div class="form" style="flex:1">${pw('cr-old', 'Disk password now')}${pw('cr-new', 'New disk password (at least 8 characters)')}${pw('cr-again', 'New one again')}<button class="btn primary" data-k="cr_pw">Change the password</button></div></div>` : '') +
          row('Recovery key', d.recovery ? 'There is one. It opens the disk if you forget the password.' : 'A long number to keep on paper. It opens the disk if you forget the password.', `<button class="btn" data-k="cr_form" data-v="recovery">${d.recovery ? 'Make a new one…' : 'Make one…'}</button>${d.recovery ? '<button class="btn ghost" data-k="cr_form" data-v="off">Remove…</button>' : ''}`) +
          (cform === 'recovery' || cform === 'off' ? `<div class="item"><div class="form" style="flex:1">${pw('cr-old', 'Disk password')}<button class="btn primary" data-k="${cform === 'off' ? 'cr_off' : 'cr_rec'}">${cform === 'off' ? 'Remove the recovery key' : 'Make the key'}</button></div></div>` : '') +
          (ckey ? `<div class="item col"><p><b>Write this down and keep it away from the computer.</b> It’s shown only once.</p><div class="code">${esc(ckey)}</div><button class="btn" data-k="cr_done">I’ve written it down</button></div>` : '')) : '') +
      group('USB sticks and other drives', d.drives.map(x => row(`${ic('usb')} ${esc(x.label || x.name)}`, `${esc(x.name)} · ${fmtBytes(x.size)}${x.locked ? ' · encrypted' : ''}`, busy ? '<span class="spin"></span>' : `<button class="btn" data-k="cr_drive" data-v="${esc(x.id)}">${x.locked ? 'Erase and encrypt again…' : 'Encrypt…'}</button>`) +
        (cdrive === x.id && !busy ? `<div class="item"><div class="form" style="flex:1"><p class="err" style="margin:0">Everything on “${esc(x.label || x.name)}” is erased. Copy what you want to keep first.</p><input class="field" id="cr-name" maxlength="16" placeholder="Name of the drive" value="${esc(x.label || '')}" data-noenter>${pw('cr-dnew', 'Password (at least 8 characters)')}${pw('cr-dagain', 'Password again')}<button class="btn danger" data-k="cr_usb" data-v="${esc(x.id)}">Erase and encrypt</button></div></div>` : '')).join('') || row('No drive plugged in', 'Plug in a USB stick to encrypt it. DoodleOS and other Linux computers can open it with the password; Windows and Mac can’t.')) +
      (d.job?.state === 'error' ? `<p class="err">${esc(d.job.error)}</p>` : d.job?.state === 'done' ? '<p class="muted" style="margin:8px 4px">The drive is encrypted and ready to use.</p>' : '');
  },
  act: ({ err, render, data, show }) => {
    const run = b => api('sys/crypt', b).then(r => { cform = ''; ckey = r.key || null; Object.assign(data(), r); render(true); }).catch(err);
    return { cr_form: v => { cform = cform === v ? '' : v; ckey = null; render(true); $('#cr-old')?.focus(); }, cr_pw: () => run({ action: 'password', old: val('cr-old'), new: val('cr-new'), again: val('cr-again') }), cr_rec: () => run({ action: 'recovery', old: val('cr-old') }), cr_off: () => run({ action: 'recovery-off', old: val('cr-old') }),
      cr_done: () => { ckey = null; render(true); }, cr_drive: id => { cdrive = cdrive === id ? null : id; render(true); }, cr_usb: id => { const b = { action: 'usb', id, name: val('cr-name'), new: val('cr-dnew'), again: val('cr-dagain') }; api('sys/crypt', b).then(() => { cdrive = null; show(true); }).catch(err); } };
  },
  live: ['job'],
});

// ---------------------------------------------------------------- Health
const MARK = { ok: 'check', warn: 'bell', bad: 'x' };
define('health', {
  title: 'Health', icon: 'heart', after: 'about', keys: 'health check disk smart temperature battery problems status slow',
  load: () => api('sys/health'),
  draw: (d, { row, group }) => { const n = d.items.filter(i => i.state !== 'ok').length, up = d.uptime || 0, days = Math.floor(up / 86400), h = Math.floor(up / 3600);
    return `<div class="group hero"><span class="heroic ${d.worst}">${ic(d.worst === 'ok' ? 'check' : 'heart')}</span><span class="lbl"><h2>${n ? `${n} thing${n > 1 ? 's' : ''} to look at` : 'Your computer is fine'}</h2><small class="muted">On for ${days ? `${days} day${days > 1 ? 's' : ''}` : h ? `${h} hour${h > 1 ? 's' : ''}` : `${Math.max(1, Math.round(up / 60))} minutes`}${d.boot ? ` · started in ${Math.round(d.boot)} seconds` : ''}</small></span><button class="btn" data-k="he_again">Check again</button></div>` +
      group('', [...d.items].sort((a, b) => ['bad', 'warn', 'ok'].indexOf(a.state) - ['bad', 'warn', 'ok'].indexOf(b.state)).map(i => `<div class="item"><span class="st ${i.state}">${ic(MARK[i.state])}</span><span class="lbl">${esc(i.name)}<small>${esc(i.text)}</small></span>${i.pane && (i.state !== 'ok' || i.button) ? `<a class="btn small" href="#${esc(i.pane)}">${esc(i.button || 'Open')}</a>` : ''}</div>`).join('')) +
      `<p class="muted small" style="margin:12px 4px">DoodleOS looks by itself now and then, and tells you when a disk gets worse. Something doesn’t work at all? <a href="#hardware">Check every part of this computer</a>.</p>`; },
  act: ({ show }) => ({ he_again: () => show() }),
});

// ---------------------------------------------------------------- parts for older panes
/** Settings › Sound: how loud each app is. */
export const soundApps = (d, { row, sw, rng, group }) => group('Apps', (d.apps || []).map(a => `<div class="item">${face({ ...a, id: a.key })}<span class="lbl">${esc(a.name)}</span><button class="btn ghost" data-k="ap_mute" data-v="${esc(a.key)}" aria-pressed="${a.muted}" aria-label="${a.muted ? 'Turn the sound on' : 'Mute'}">${ic(a.muted ? 'mute' : 'vol')}</button>${rng('ap_vol:' + a.key, 0, 100, 1, Math.round(a.volume * 100))}</div>`).join('') || row('Nothing is playing', 'Apps show up here while they make a sound'));
/** Settings › AI: what it remembers about you. */
export const memoryPart = (m, { row, sw, group }) => !m?.notes ? '' : group('What the AI remembers', row('Remember things I tell it', 'Say “remember that…”. The notes stay on this computer, and only the AI here reads them.', sw('me_on', m.on)) +
  (m.on ? m.notes.map(n => `<div class="item"><input class="field" style="flex:1" data-k="me_edit" data-id="${n.id}" maxlength="300" value="${esc(n.text)}" aria-label="Note"><button class="btn ghost" data-k="me_del" data-v="${n.id}" aria-label="Forget this">${ic('trash')}</button></div>`).join('') +
    `<div class="item"><input class="field" style="flex:1" id="me-new" maxlength="300" placeholder="I’m vegetarian" aria-label="New note"><button class="btn" data-k="me_add">Add</button></div>` + (m.notes.length > 1 ? '<div class="item"><span class="lbl"></span><button class="btn ghost" data-k="me_clear">Forget everything</button></div>' : '') : ''));
export const memoryAct = ({ err, show }) => { const go = b => api('sys/memory', b).then(() => show(true)).catch(err);
  return { me_on: v => go({ action: 'switch', on: v }), me_edit: (v, el) => v.trim() ? go({ action: 'edit', id: el.dataset.id, text: v }) : go({ action: 'remove', id: el.dataset.id }), me_del: id => go({ action: 'remove', id }), me_add: () => val('me-new').trim() && go({ action: 'add', text: val('me-new') }), me_clear: () => confirm('Forget everything you told the AI?') && go({ action: 'clear' }) }; };
/** Settings › Accessibility: live captions and reading text from the screen. */
const CAP = [['auto', 'Find out by itself'], ['en', 'English'], ['es', 'Spanish'], ['fr', 'French'], ['de', 'German'], ['pt', 'Portuguese'], ['it', 'Italian'], ['nl', 'Dutch'], ['pl', 'Polish'], ['tr', 'Turkish'], ['uk', 'Ukrainian'], ['ru', 'Russian'], ['ar', 'Arabic'], ['hi', 'Hindi'], ['zh', 'Chinese'], ['ja', 'Japanese'], ['ko', 'Korean']];
export const accessMore = (d, { row, sw, sel, seg, group }) => { const c = d.captions, o = d.ocr;
  return (c ? group('Live captions', !c.engine ? row('Not installed', 'Get the newest update in Software Update') : !c.ready ? row('Words for everything you hear', `Needs a part that understands speech (${c.size_mb} MB, once). It works without the internet after that.`, c.job && c.job.state !== 'error' ? `<span class="muted small">${Math.round(100 * (c.job.done || 0) / (c.job.total || 1))}%</span>` : '<button class="btn" data-k="cc_get">Download</button>') + (c.job?.state === 'error' ? `<p class="err">${esc(c.job.error)}</p>` : '') :
      row('Show captions', c.error ? esc(c.error) : 'What’s said in films, calls and music, as text at the bottom of the screen. It’s written on this computer. Super + Shift + C', sw('cc_on', c.on)) + row('Listen to', '', seg('cc_source', [['computer', 'This computer'], ['mic', 'The microphone']], c.source)) +
      row('Language', '', sel('cc_lang', CAP, c.language)) + row('Translate to English', 'Speech in another language becomes English captions', sw('cc_tr', c.translate)) + row('Size', '', seg('cc_size', [['small', 'Small'], ['medium', 'Medium'], ['large', 'Large']], c.size))) : '') +
    (o ? group('Text in pictures', row('Copy text from anything on the screen', 'Draw a box around it and the words are copied', '<span class="kbd">Super + Shift + O</span>') +
      `<details class="item col"><summary>Languages it can read</summary><p class="muted small" style="margin:8px 0">Pick up to three. The first time, one is downloaded (a few MB) and needs your password.</p><div class="plist">${o.languages.map(l => `<label><span>${esc(l.name)}${l.installed ? '' : ' <small class="muted">not downloaded</small>'}</span><input type="checkbox" data-k="oc_lang" data-id="${l.id}" ${o.chosen.includes(l.id) ? 'checked' : ''}></label>`).join('')}</div></details>`) : ''); };
export const accessAct = ({ err, show }) => { const cap = b => api('captions', b).then(() => show(true)).catch(err);
  return { cc_get: () => api('voice/get', {}).then(() => show(true)).catch(err), cc_on: v => api('captions/toggle', { on: v }).then(() => show(true)).catch(e => { err(e); show(true); }), cc_source: v => cap({ source: v }), cc_lang: v => cap({ language: v }), cc_tr: v => cap({ translate: v }), cc_size: v => cap({ size: v }), oc_lang: (v, el) => { el.disabled = true; api('sys/ocr', { action: 'language', id: el.dataset.id, on: v }).then(() => show(true)).catch(e => { err(e); show(true); }); } }; };
