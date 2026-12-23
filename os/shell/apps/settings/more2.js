// More settings panes of DoodleOS 2.0: what apps may use, crash reports and developer mode.
import { $, api, ic, esc, appIcon } from '../../ui/kit.js';
import { define } from './more.js';

// ---------------------------------------------------------------- App Permissions
const KIND = { store: 'From the App Store', doodle: 'Made for DoodleOS', program: 'Downloaded programs' };
const GLYPH = { camera: 'camera', microphone: 'mic', location: 'pin', files: 'folder', network: 'globe', devices: 'camera', mic: 'mic', background: 'clock', net: 'globe', docs: 'folder', notifications: 'bell', clipboard: 'clipboard', ai: 'ai' };
let openApp = null, only = '';
const short = a => a.items.filter(i => i.on).map(i => i.name.length > 26 ? null : i.name).filter(Boolean).slice(0, 4).join(', ');
define('appperms', {
  title: 'App Permissions', icon: 'lock', after: 'privacy', keys: 'app permissions camera microphone location files internet access revoke sandbox flatpak',
  load: () => api('sys/appperms'),
  draw: (d, { row, sw, group, seg }) => {
    const has = k => d.apps.filter(a => a.items.some(i => i.on && (i.kind === k || (k === 'camera' && i.kind === 'devices') || (k === 'microphone' && i.kind === 'mic') || (k === 'network' && i.kind === 'net') || (k === 'files' && i.kind === 'docs'))));
    const list = only ? has(only) : d.apps;
    const app = a => {
      const open = openApp === a.id;
      return `<div class="item"><span class="aico">${a.icon === 'application-x-executable' || !a.icon ? ic('window') : appIcon({ id: a.icon.endsWith('.desktop') ? a.icon : a.id + '.desktop', icon: a.icon, name: a.name }, 30)}</span><span class="lbl">${esc(a.name)}<small>${a.what ? esc(a.what) + ' · ' : ''}${esc(short(a)) || 'Nothing extra'}</small></span>
        <button class="btn ghost small" data-k="ap_open" data-v="${esc(a.id)}" aria-expanded="${open}">${open ? 'Done' : 'Change'}</button></div>` +
        (open ? a.items.map(i => row(`${ic(GLYPH[i.kind] || 'lock')} ${esc(i.name)}`, esc(i.text || ''), i.fixed ? '<span class="muted small">Only files you pick</span>' : sw('ap_set', i.on, `data-app="${esc(a.id)}" data-kind="${esc(i.kind)}"`))).join('') +
          (a.items.length ? '' : row('This app can’t reach anything of yours', 'It gets files only when you pick them')) +
          (a.changed ? `<div class="item"><span class="lbl muted small">Open apps notice a change the next time they start.</span><button class="btn" data-k="ap_reset" data-v="${esc(a.id)}">${a.kind === 'program' ? 'Ask again next time' : 'Put back how it was'}</button></div>` : '') : '');
    };
    return `<p class="muted" style="margin:-8px 4px 14px">What each app can reach without asking you every time. Switch off what it doesn’t need.</p>` +
      group('', `<div class="chips">${[['', 'All apps'], ['camera', 'Camera'], ['microphone', 'Microphone'], ['location', 'Location'], ['files', 'Files'], ['network', 'Internet']].map(([k, t]) => `<button class="btn${only === k ? ' primary' : ''}" data-k="ap_only" data-v="${k}" aria-pressed="${only === k}">${t}${k ? ` · ${has(k).length}` : ''}</button>`).join('')}</div>`) +
      Object.entries(KIND).map(([k, t]) => { const l = list.filter(a => a.kind === k); return l.length ? group(t, l.map(app).join('')) : ''; }).join('') +
      (list.length ? '' : group('', row(only ? 'No app can use this' : 'No apps yet', 'Apps from the App Store show up here'))) +
      (d.unsandboxed ? `<p class="muted small" style="margin:12px 4px">${d.unsandboxed} apps came with DoodleOS or were installed with apt. They are ordinary Linux programs without a sandbox, so there is nothing here to switch off.</p>` : '');
  },
  act: ({ sys, render, err, data }) => {
    const go = b => api('sys/appperms', b).then(r => { Object.assign(data(), r); render(); }).catch(e => { err(e); render(); });
    return { ap_open: id => { openApp = openApp === id ? null : id; render(); }, ap_only: k => { only = k || ''; render(); }, ap_set: (v, el) => go({ app: el.dataset.app, kind: el.dataset.kind, on: v }), ap_reset: id => go({ action: 'reset', app: id }) };
  },
});

// ---------------------------------------------------------------- Crash Reports
let openCrash = null;
define('crash', {
  title: 'Crash Reports', icon: 'bug', after: 'updates', keys: 'crash report problem send log bug feedback stopped',
  load: () => api('sys/crash'),
  draw: (d, { row, sw, group }) => `<p class="muted" style="margin:-8px 4px 14px">When an app stops by itself, DoodleOS writes down where. You see the whole report before it’s sent: your name, folders, addresses and keys are taken out.</p>` +
    (d.cloud ? group('', row('Always send', 'Sends every report without asking', sw('cr_always', d.always))) : '') +
    (d.crashes.length ? group('', d.crashes.map(c => {
      const open = openCrash === c.id;
      return row(`${esc(c.name)}`, `${new Date(c.at * 1000).toLocaleString([], { day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' })}${c.times > 1 ? ` · ${c.times} times` : ''}${c.sent ? ' · Sent, thank you' : ''}`,
        `<button class="btn ghost small" data-k="cr_open" data-v="${c.id}" aria-expanded="${open}">${open ? 'Close' : 'See the report'}</button><button class="btn ghost" data-k="cr_del" data-v="${c.id}" aria-label="Delete">${ic('trash')}</button>`) +
        (open ? `<div class="item col"><pre class="report">${esc(c.report)}</pre>${c.sent ? '' : `<input class="field" data-noenter id="cr-note" maxlength="500" placeholder="What were you doing? (if you like)"><div class="row" style="gap:8px;margin-top:8px"><button class="btn primary" data-k="cr_send" data-v="${c.id}">Send report</button><span class="muted small">${d.cloud ? 'Goes to the people who make DoodleOS. Nobody else can read it.' : 'Opens GitHub with the report filled in. Reports there are public.'}</span></div>`}</div>` : '');
    }).join('')) : group('', row('Nothing has crashed', 'That’s how it should be'))),
  act: ({ sys, render, err, data }) => ({
    cr_always: v => sys('crash', 'always', { on: v }), cr_open: id => { openCrash = openCrash === id ? null : id; render(); }, cr_del: id => sys('crash', 'delete', { id }),
    cr_send: id => api('sys/crash', { action: 'send', id, note: $('#cr-note')?.value || '' }).then(r => { if (r.open) api('act', { act: { type: 'web', url: r.open } }); Object.assign(data(), r); render(); }).catch(err),
  }),
  live: ['crash'],
});

// ---------------------------------------------------------------- Developer
define('developer', {
  title: 'Developer', icon: 'code', after: 'compat', keys: 'developer mode git python node npm sdk code programming tools compiler gcc',
  load: () => api('sys/developer'),
  draw: (d, { row, sw, group }) => { const run = d.job?.state === 'running'; return group('', row('Developer mode', run ? 'Getting the tools. This takes a few minutes; you can keep working.' : 'Installs Git, Python’s tools, Node and compilers. The Doodle SDK is always there.', run ? '<span class="spin"></span>' : sw('dv_on', d.on))) +
    (d.job?.state === 'error' ? `<p class="err">${esc(d.job.error)}</p>` : '') +
    group('What’s here', d.tools.map(t => row(esc(t.name), esc(t.text), t.version === null ? '<span class="muted small">Not installed</span>' : `<span class="muted">${esc(t.version) || 'Installed'}</span>`)).join('')) +
    group('Make an app for DoodleOS', row('Start with a template', 'Type this in the Terminal', '<span class="kbd">doodle-sdk new</span>') + row('The guide', 'From the first line to the App Store', '<button class="btn" data-k="dv_site">Open</button>')) +
    `<p class="muted small" style="margin:12px 4px">Switching it off removes only what this switch installed.</p>`; },
  act: ({ sys }) => ({ dv_on: v => sys('developer', '', { on: v }), dv_site: () => api('act', { act: { type: 'web', url: 'https://doodleos-dev.kvchub.com/' } }) }),
  live: ['job'],
});
