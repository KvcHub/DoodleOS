// Settings panes added in DoodleOS 2.0. Each pane: where it sits, what it's found by, where its data comes from,
// how it's drawn (draw) and what its controls do (act). settings.js hands over its building blocks.
import { $, $$, api, on, ic, esc, fmtBytes, appIcon } from '../../ui/kit.js';

export const PANES = {};
export const define = (id, p) => { PANES[id] = p; };
const DAYS = [['mon', 'M'], ['tue', 'T'], ['wed', 'W'], ['thu', 'T'], ['fri', 'F'], ['sat', 'S'], ['sun', 'S']];
const mins = m => m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`;

// ---- an app picker that other panes share: ticks, with a search field
export function appPicker(k, apps, chosen) {
  return `<div class="picker" data-picker="${k}"><input class="field" placeholder="Find an app" data-filter aria-label="Find an app">
    <div class="plist">${apps.map(a => `<label>${appIcon(a, 24)}<span>${esc(a.name)}</span><input type="checkbox" data-k="${k}" data-app="${esc(a.id)}" ${chosen.includes(a.id) ? 'checked' : ''}></label>`).join('')}</div></div>`;
}
document.addEventListener('input', e => {
  if (!e.target.matches('[data-filter]')) return;
  const f = e.target.value.trim().toLowerCase();
  $$('label', e.target.parentElement).forEach(l => { l.hidden = !!f && !l.textContent.toLowerCase().includes(f); });
});
const picked = k => $$(`[data-picker="${k}"] input[type=checkbox]:checked`).map(i => i.dataset.app);

// ---------------------------------------------------------------- Focus
let openMode = null;
define('focus', {
  title: 'Focus', icon: 'moon', after: 'notifications', keys: 'do not disturb work gaming quiet schedule hide apps concentrate',
  load: async () => ({ ...await api('sys/focus'), apps: await api('apps?all=1').catch(() => []) }),
  draw: (d, { row, sw, group, sel }) => `<p class="muted" style="margin:-8px 4px 14px">While a focus mode is on, notifications wait and the apps you pick stay out of sight. What waited shows up when it ends.</p>` +
    d.modes.map(m => {
      const on_ = d.active === m.id, s = m.schedule, open = openMode === m.id;
      return group('', row(`${ic(m.icon)} ${esc(m.name)}`, on_ ? (d.until ? `On until ${new Date(d.until * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : 'On') : s?.on ? `${s.from} – ${s.to}` : 'Off',
        `<button class="btn ghost small" data-k="fm_open" data-v="${m.id}" aria-expanded="${open}">${open ? 'Done' : 'Edit'}</button>` + sw('fm_on', on_, `data-id="${m.id}"`)) +
        (open ? row('Name', '', `<input class="field sm" data-k="fm_name" value="${esc(m.name)}" maxlength="24">`) +
          row('Quiet notifications', 'They wait until the mode ends', sw('fm_quiet', m.quiet)) +
          row('On a schedule', '', sw('fm_sched', !!s?.on)) +
          (s?.on ? `<div class="item"><input class="field sm" style="min-width:0" type="time" data-k="fm_from" value="${s.from}" aria-label="From"> <span class="muted">to</span> <input class="field sm" style="min-width:0" type="time" data-k="fm_to" value="${s.to}" aria-label="To"><span class="lbl"></span>
            <span class="daypick">${DAYS.map(([k, t]) => `<button data-k="fm_day" data-v="${k}" aria-pressed="${s.days.includes(k)}" aria-label="${k}">${t}</button>`).join('')}</span></div>` : '') +
          `<details class="item col"><summary>Apps that may still notify you <span class="muted">${m.allow.length || ''}</span></summary>${appPicker('fm_allow', d.apps, m.allow)}</details>` +
          `<details class="item col"><summary>Apps to hide <span class="muted">${m.hide.length || ''}</span></summary>${appPicker('fm_hide', d.apps, m.hide)}</details>` +
          `<div class="item"><span class="lbl"></span><button class="btn ghost" data-k="fm_del" data-v="${m.id}">${ic('trash')} Delete this mode</button></div>` : ''));
    }).join('') + `<div class="row" style="margin-top:12px"><input class="field sm" id="fm-new" placeholder="New mode, like Reading" maxlength="24"><button class="btn primary" data-k="fm_add">Add</button></div>`,
  act: ({ sys, data, render, show }) => {
    const cur = () => data().modes.find(m => m.id === openMode);
    const save = v => api('sys/focus', { action: 'save', id: openMode, ...v }).then(r => { Object.assign(data(), r); render(); });
    const sched = v => ({ schedule: { on: true, from: '09:00', to: '17:00', days: ['mon', 'tue', 'wed', 'thu', 'fri'], ...(cur().schedule || {}), ...v } });
    return {
      fm_open: id => { openMode = openMode === id ? null : id; render(); },
      fm_on: (v, el) => api('sys/focus', { action: v ? 'on' : 'off', id: el.dataset.id }).then(r => { Object.assign(data(), r); render(); }),
      fm_name: v => save({ name: v }), fm_quiet: v => save({ quiet: v }), fm_sched: v => save(sched({ on: v })), fm_from: v => v && save(sched({ from: v })), fm_to: v => v && save(sched({ to: v })),
      fm_day: k => { const d = cur().schedule.days; save(sched({ days: d.includes(k) ? (d.length > 1 ? d.filter(x => x !== k) : d) : [...d, k] })); },
      fm_allow: () => api('sys/focus', { action: 'save', id: openMode, allow: picked('fm_allow') }).then(r => Object.assign(data(), r)),
      fm_hide: () => api('sys/focus', { action: 'save', id: openMode, hide: picked('fm_hide') }).then(r => Object.assign(data(), r)),
      fm_del: id => { if (confirm('Delete this focus mode?')) api('sys/focus', { action: 'remove', id }).then(() => { openMode = null; show(); }); },
      fm_add: () => { const name = $('#fm-new').value.trim(); if (name) api('sys/focus', { action: 'add', name }).then(r => { openMode = r.modes.at(-1).id; show(); }); },
    };
  },
  live: ['focus'],
});

// ---------------------------------------------------------------- Widgets
const KIND = { clock: ['clock', 'Clock'], weather: ['sun', 'Weather'], calendar: ['grid', 'Calendar'], notes: ['pen', 'Notes'], stats: ['bolt', 'Computer stats'], battery: ['battery', 'Battery'], phone: ['phone', 'Phone'] };
let found = null;
define('widgets', {
  title: 'Widgets', icon: 'grid', after: 'look', keys: 'weather calendar notes stats clock desktop celsius fahrenheit',
  load: () => { found = null; return api('widgets'); },
  draw: (d, { row, sw, group, seg }) => group('', row('Show widgets on the desktop', 'Drag them anywhere. Right-click the desktop to add one.', sw('wg_on', d.on))) +
    group('Add a widget', `<div class="chips">${d.kinds.map(k => `<button class="btn" data-k="wg_add" data-v="${k}">${ic(KIND[k]?.[0] || 'plus')} ${KIND[k]?.[1] || k}</button>`).join('')}</div>`) +
    (d.items.length ? group('On your desktop', d.items.map(i => row(`${ic(KIND[i.kind]?.[0] || 'grid')} ${KIND[i.kind]?.[1] || i.kind}`, i.kind === 'notes' ? esc((d.notes[i.id] || '').split('\n')[0].slice(0, 60)) : '', `<button class="btn ghost" data-k="wg_del" data-v="${i.id}" aria-label="Remove">${ic('trash')}</button>`)).join('')) : '') +
    group('Weather', row('Place', d.weather.place ? esc(d.weather.place.name) : 'Not chosen yet', `<input class="field sm" data-k="wg_find" id="wg-find" placeholder="City or town"><button class="btn" data-k="wg_search">Find</button>`) +
      (found ? (found.map((p, i) => row(esc(p.name), '', `<button class="btn" data-k="wg_place" data-v="${i}">Use</button>`)).join('') || row('No place by that name', '')) : '') +
      row('Temperature', '', seg('wg_unit', [['c', '°C'], ['f', '°F']], d.weather.unit))) +
    `<p class="muted small" style="margin:12px 4px">The weather comes from Open-Meteo. It only gets the rough position of the place you choose, nothing about you.</p>`,
  act: ({ data, render, err }) => {
    const go = b => api('widgets', b).then(r => { Object.assign(data(), r); render(); }).catch(err);
    const find = () => api('widgets/places?q=' + encodeURIComponent($('#wg-find').value)).then(r => { found = r; render(true); }).catch(err);
    return { wg_on: v => go({ action: 'on', on: v }), wg_add: k => go({ action: 'add', kind: k, x: 0.04 + 0.16 * (data().items.length % 5), y: 0.05 + 0.3 * Math.floor(data().items.length / 5) }), wg_del: id => go({ action: 'remove', id: +id }),
      wg_find: find, wg_search: find, wg_place: i => { const p = found[+i]; found = null; go({ action: 'place', place: p }); }, wg_unit: v => go({ action: 'unit', unit: v }) };
  },
  live: ['widgets'],
});

// ---------------------------------------------------------------- Windows & Workspaces
define('windows', {
  title: 'Windows & Workspaces', icon: 'window', after: 'dock', keys: 'tiling snap layouts workspaces virtual desktops gap edges super arrows',
  load: () => api('workspaces'),
  draw: (d, { row, sw, sel, rng, group }) => group('Snap windows', row('Snap when dragged to an edge', 'Drag a window to the side, the top or a corner', sw('tl_edges', d.edges)) +
      row('Space between snapped windows', '', rng('tl_gap', 0, 24, 4, d.gap)) +
      `<div class="item"><span class="lbl">Pick a layout<small>Press it, then a letter</small></span><span class="kbd">Super+Z</span></div>`) +
    group('Workspaces', row('How many', 'Separate desktops for separate things', sel('tl_n', [1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => [n, n === 1 ? 'Just one' : n]), d.workspaces.length || 4)) +
      d.workspaces.map(w => row(`Workspace ${w.n}`, '', `<input class="field sm" data-k="tl_name" data-n="${w.n}" maxlength="24" placeholder="${w.n}" value="${esc((String(w.name) === String(w.n) || w.name === `Workspace ${w.n}`) ? '' : w.name)}">`)).join('')) +
    group('Shortcuts', [['Left or right half', 'Super+← →'], ['Fill the screen', 'Super+↑'], ['Quarter of the screen', 'Super+Alt+arrows'], ['Next or previous workspace', 'Super+Ctrl+← →'], ['Take the window along', 'Super+Ctrl+Shift+← →'], ['Go to a workspace', 'Super+1 … 9'], ['See all workspaces', 'Super+Tab']]
      .map(([a, b]) => row(a, '', `<span class="kbd">${b}</span>`)).join('')),
  act: ({ data, show }) => {
    const set = v => api('settings/tiling', v).then(() => setTimeout(show, 400));
    return { tl_edges: v => set({ edges: v }), tl_gap: v => set({ gap: +v }), tl_n: v => set({ workspaces: +v }),
      tl_name: (v, el) => { const n = data().workspaces.map(w => (String(w.name) === String(w.n) || w.name === `Workspace ${w.n}`) ? '' : w.name); n[+el.dataset.n - 1] = v.trim(); set({ names: n }); } };
  },
});

// ---------------------------------------------------------------- Battery & Power (the top half; settings.js draws the rest)
function chart(h) {
  if (!h || h.length < 3) return '<p class="muted">The graph fills in while you use the computer on battery.</p>';
  const t1 = h.at(-1)[0], t0 = t1 - 86400, W = 620, HH = 120, x = t => (Math.max(t, t0) - t0) / 86400 * W, y = p => HH - p / 100 * HH;
  const pts = h.filter(p => p[0] >= t0), line = pts.map((p, i) => `${i && p[0] - pts[i - 1][0] < 5400 ? 'L' : 'M'}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join('');
  const charge = []; let s = null;
  pts.forEach((p, i) => { if (p[2] && s == null) s = p[0]; if ((!p[2] || i === pts.length - 1) && s != null) { charge.push([s, p[0]]); s = null; } });
  const lab = [0, 6, 12, 18, 24].map(k => `<text x="${k / 24 * W}" y="${HH + 16}" text-anchor="${k === 0 ? 'start' : k === 24 ? 'end' : 'middle'}">${k === 24 ? 'now' : new Date((t0 + k * 3600) * 1000).toLocaleTimeString([], { hour: 'numeric' })}</text>`).join('');
  return `<svg class="chart" viewBox="0 -6 ${W + 34} ${HH + 26}" role="img" aria-label="Battery level over the last 24 hours, now ${pts.at(-1)[1]}%">
    ${[0, 50, 100].map(p => `<line x1="0" x2="${W}" y1="${y(p)}" y2="${y(p)}" class="gl"/><text x="${W + 6}" y="${y(p) + 4}">${p}%</text>`).join('')}
    ${charge.map(([a, b]) => `<rect class="ch" x="${x(a)}" y="0" width="${Math.max(2, x(b) - x(a))}" height="${HH}"><title>Charging</title></rect>`).join('')}
    <path class="ln" d="${line}"/>${pts.map(p => `<rect class="hit" x="${x(p[0]) - 3}" y="0" width="6" height="${HH}"><title>${new Date(p[0] * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })} · ${p[1]}%${p[2] ? ' · charging' : ''}</title></rect>`).join('')}${lab}</svg>${charge.length ? '<div class="legend muted"><span><b class="chk"></b> Charging</span></div>' : ''}`;
}
export const powerTop = (d, { row, sw, sel, group }) => {
  const b = (d.batteries || [])[0], lp = d.low_power || {};
  const left = b?.minutes ? (b.status === 'Charging' ? ` · full in ${mins(b.minutes)}` : ` · about ${mins(b.minutes)} left`) : '';
  return (b ? group('', row(`${ic(b.status === 'Charging' ? 'plug' : 'battery')} ${b.pct}%`, `${esc(b.status === 'Discharging' ? 'On battery' : b.status)}${left}${b.watts ? ` · ${b.watts} W` : ''}`) + `<div class="item col">${chart(d.history)}</div>`) : '') +
    group('', row(`${ic('leaf')} Low-power mode`, 'Slower processor, dimmer screen, calm animations; big jobs wait', sw('lp_on', lp.on)) +
      (b ? row('Turn it on by itself', 'It goes off again when you plug in', sel('lp_at', [[0, 'Never'], [10, 'At 10%'], [20, 'At 20%'], [30, 'At 30%'], [40, 'At 40%']], lp.auto ? lp.at : 0)) : '') +
      (b && d.tune ? row('Tune for the battery by itself', d.tune === 'off' ? 'Off: full speed, also on battery' : `Parts you aren’t using sleep while it runs on battery. ${d.tune === 'battery' ? 'Saving now' : 'Full speed now: it’s plugged in'}`, sw('lp_tune', d.tune !== 'off')) : '')) +
    (d.usage?.length ? group('What used the battery, last 24 hours', d.usage.map(u => `<div class="item use"><span class="lbl">${esc(u.name)}</span><span class="meter"><i style="width:${u.pct}%"></i></span><b>${u.pct}%</b></div>`).join('')) : '') +
    (b ? group('Battery health', row('Holds', b.health == null ? '' : b.health >= 80 ? 'Healthy' : b.health >= 60 ? 'Worn: it empties faster than when it was new' : 'Very worn: think about a new battery', b.health == null ? 'This battery doesn’t say' : `${b.health}% of what it held when new`) +
      (b.cycles ? row('Full charges so far', '', String(b.cycles)) : '') +
      (b.limit != null ? row('Stop charging at 80%', 'Best if it’s plugged in most of the time: the battery lives longer', sw('lp_limit', b.limit <= 80)) : '')) : '');
};
export const powerAct = ({ sys }) => ({ lp_on: v => sys('power', 'low_power', { on: v }), lp_at: v => sys('power', 'low_power_auto', +v ? { auto: true, at: +v } : { auto: false }), lp_limit: v => sys('power', 'charge_limit', { value: v ? 80 : 100 }), lp_tune: v => sys('power', 'power_tune', { on: v }) });

// ---------------------------------------------------------------- File Search
const pct = j => j && j.total ? Math.round(100 * j.done / j.total) : 0;
export const dl = (j, size) => j ? `<span class="muted small">${j.state === 'error' ? esc(j.error) : j.state === 'verifying' ? 'Checking…' : pct(j) + '% of ' + fmtBytes(size)}</span>` : '';
define('files', {
  title: 'File Search', icon: 'search', after: 'storage', keys: 'contents index meaning find documents spotlight private folders',
  load: () => api('sys/files'),
  draw: (d, { row, sw, group }) => `<p class="muted" style="margin:-8px 4px 14px">Search (Super + Space) finds files by what’s written in them: text, PDF, Word, LibreOffice, Excel and PowerPoint.</p>` +
    group('', row('Search inside files', 'The words in your files, kept in one file only you can read', sw('fs_contents', d.contents)) +
      row('Search by meaning', d.model.installed ? 'Finds “apartment contract” when the file says “lease”, in many languages' : `Finds “apartment contract” when the file says “lease”. Downloads ${fmtBytes(d.model.size)}, once`, dl(d.model.job, d.model.size) + sw('fs_meaning', d.enabled, d.contents ? '' : 'disabled'))) +
    (d.contents ? group('', row(`${d.files.toLocaleString()} files can be searched`, d.running ? `${d.what === 'meaning' ? 'Working out what they’re about' : 'Reading'}: ${d.done} of ${d.total}` : d.enabled ? `${d.meaning.toLocaleString()} of them by meaning` : 'Up to date', d.running ? '<span class="spin"></span>' : '<button class="btn" data-k="fs_now">Look for new files</button>') +
      row('Start over', 'Throws the index away and reads everything again', '<button class="btn ghost" data-k="fs_forget">Rebuild</button>')) : '') +
    group('Never look in', (d.skip || []).map((s, i) => row(esc(s), '', `<button class="btn ghost" data-k="fs_unskip" data-v="${i}" aria-label="Remove">${ic('x')}</button>`)).join('') +
      `<div class="item"><input class="field" id="fs-skip" placeholder="A folder, like Documents/Private"><button class="btn" data-k="fs_skip">Add</button></div>`) +
    `<p class="muted small" style="margin:12px 4px">Everything happens on this computer. Reading waits while low-power mode is on.</p>`,
  act: ({ sys, data }) => ({ fs_contents: v => sys('files', 'set', { contents: v }), fs_meaning: v => sys('files', 'set', { enabled: v }), fs_now: () => sys('files', 'now'), fs_forget: () => sys('files', 'forget'),
    fs_skip: () => { const v = $('#fs-skip').value.trim(); if (v) sys('files', 'set', { skip: [...(data().skip || []), v] }); }, fs_unskip: i => sys('files', 'set', { skip: data().skip.filter((_, n) => n !== +i) }) }),
  live: ['filesearch'],
});

// ---------------------------------------------------------------- AI: what it may do, writing helper, voice
const SPEECH = [['auto', 'Any language'], ['en', 'English'], ['es', 'Spanish'], ['fr', 'French'], ['de', 'German'], ['pt', 'Portuguese'], ['it', 'Italian'], ['nl', 'Dutch'], ['pl', 'Polish'], ['tr', 'Turkish'], ['uk', 'Ukrainian'], ['ru', 'Russian'], ['ar', 'Arabic'], ['hi', 'Hindi'], ['zh', 'Chinese'], ['ja', 'Japanese'], ['ko', 'Korean'], ['vi', 'Vietnamese'], ['sv', 'Swedish']];
export const aiMore = (d, { row, sw, sel, group }) => {
  const a = d.actions || {}, v = d.voice || {}, w = d.writer || {};
  return (a.actions ? group('Doing things for you', row('Let the AI do things on this computer', 'Open apps, change settings, find and tidy files, set reminders', sw('ac_on', a.enabled)) +
      (a.enabled ? row('Do small things without asking', 'Volume, brightness, dark mode, timers. Anything bigger always asks first', sw('ac_small', a.small_free)) +
        `<details class="item col"><summary>Everything it can do</summary><div class="aclist">${a.actions.map(x => `<div><span>${esc(x.text)}</span><small>${x.asks ? (x.small ? 'small change' : 'always asks') : 'only looks'}</small></div>`).join('')}</div></details>` : '')) : '') +
    (v.models && v.engine ? group('Voice control', row('Voice control', 'Super + Shift + Space, then speak. The microphone is off the rest of the time', sw('vo_on', v.enabled)) +
      (v.enabled ? row('I speak', '', sel('vo_lang', SPEECH, v.language)) + v.models.map(m => row(`${esc(m.name)} ${m.installed ? '' : `<span class="muted">· ${fmtBytes(m.size)}</span>`}`, esc(m.text),
        m.job ? dl(m.job, m.size) : m.installed ? ((v.model || 'voice') === m.id ? '<span class="badge o">In use</span>' : `<button class="btn" data-k="vo_use" data-v="${m.id}">Use</button>`) : `<button class="btn" data-k="vo_use" data-v="${m.id}">Download</button>`)).join('') : '')) : '') +
    group('Writing helper', row('Select text and press Super + W', 'Fix, shorten, change the tone or translate it') +
      Object.entries(w.apps || {}).map(([k, x]) => row(esc(x.name), x.allow ? 'May read the text you select' : 'Not allowed', `<button class="btn" data-k="wr_flip" data-v="${esc(k)}">${x.allow ? 'Stop' : 'Allow'}</button><button class="btn ghost" data-k="wr_forget" data-v="${esc(k)}" aria-label="Ask again">${ic('x')}</button>`)).join(''));
};
export const aiAct = ({ err, show, data }) => ({
  ac_on: v => api('actions', { enabled: v }).then(() => show(true)), ac_small: v => api('actions', { small_free: v }),
  vo_on: v => api('voice/settings', { enabled: v }).then(() => show(true)), vo_lang: v => api('voice/settings', { language: v }), vo_use: v => api('voice/settings', { model: v }).then(() => show(true)).catch(err),
  wr_flip: k => api('writer/allow', { app: k, name: data().writer.apps[k].name, allow: !data().writer.apps[k].allow }).then(() => show(true)), wr_forget: k => api('writer/allow', { app: k, forget: true }).then(() => show(true)),
});

// ---------------------------------------------------------------- Check this computer (reached from About)
const MARK = { ok: ['check', 'Works'], warn: ['bell', 'Partly'], bad: ['x', 'Doesn’t work'], none: ['minus', 'Not there'] };
define('hardware', {
  title: 'Check This Computer', icon: 'check', after: 'about', keys: 'hardware compatibility drivers firmware works test report',
  load: () => api('hardware'),
  draw: (d, { row, group }) => {
    const bad = d.checks.filter(c => c.state === 'bad' || c.state === 'warn').length;
    return `<div class="group hero"><span class="lbl"><h2>${esc(d.model)}</h2><small class="muted">${esc(d.cpu)}</small></span><span class="badge ${bad ? '' : 'y'}">${bad ? `${bad} to look at` : 'Everything works'}</span></div>` +
      (bad ? `<div class="group"><div class="item"><span class="lbl">Something here doesn’t work?<small>Tell us, and we’ll try to make it work in an update. Your browser opens with the report filled in; nothing is sent until you press Submit there.</small></span><button class="btn primary" data-k="hw_problem">Report it…</button></div></div>` : '') +
      group('', d.checks.map(c => `<div class="item"><span class="st ${c.state}" title="${MARK[c.state][1]}">${ic(MARK[c.state][0])}</span><span class="lbl">${esc(c.name)}<small>${esc(c.text)}</small></span>${c.id === 'sound' && c.state !== 'none' ? '<button class="btn small" data-k="hw_sound">Play a sound</button>' : ''}${c.id === 'printer' ? '<button class="btn small" data-k="hw_print">Printers</button>' : ''}</div>`).join('')) +
      group('Help other people', `<div class="item col"><p>Send this list to the compatibility page, so people with the same computer know what works. It has no names, serial numbers or addresses in it. You see it before it’s sent.</p>
        <textarea class="field" id="hw-notes" rows="2" placeholder="Anything to add? (optional)"></textarea><details><summary>What it says</summary><pre>${esc(d.report)}</pre></details>
        <div class="row" style="margin-top:10px"><button class="btn primary" data-k="hw_send">Open the report…</button><button class="btn" data-k="hw_copy">Copy</button></div></div>`);
  },
  act: ({ data, err }) => ({ hw_sound: () => api('hardware/sound', {}), hw_print: () => { location.hash = '#printers'; }, hw_send: () => api('hardware/submit', { notes: $('#hw-notes').value }).catch(err), hw_problem: () => api('hardware/submit', { notes: $('#hw-notes').value, problem: true }).catch(err),
    hw_copy: (v, el) => navigator.clipboard.writeText(data().report).then(() => { el.textContent = 'Copied'; }).catch(err) }),
});

// ---------------------------------------------------------------- joining the app
export function install({ NAV, KEYWORDS, TITLES, P, HANDLERS, ui, ctx, pane, show }) {
  const todo = Object.entries(PANES);
  for (let n = 0; todo.length; n++) {
    const [id, p] = todo.shift();
    if (PANES[p.after] && todo.some(([x]) => x === p.after) && n < 500) { todo.push([id, p]); continue; }    // its neighbour isn't placed yet
    const sec = NAV.find(([, l]) => l.some(([x]) => x === p.after)) || NAV.at(-1);
    sec[1].splice(sec[1].findIndex(([x]) => x === p.after) + 1, 0, [id, p.title, p.icon]);
    KEYWORDS[id] = p.keys; TITLES[id] = p.title;
    P[id] = d => p.draw(d, ui); HANDLERS[id] = p.act(ctx);
    for (const ev of p.live || []) on(ev, () => pane() === id && show(true));
  }
}
