// Settings › Family: a parent sees and changes every limit, here or for a child's computer far away. A child sees the same numbers.
import { $, $$, api, ic, esc } from '../../ui/kit.js';
import { define } from './more.js';

const DAYS = [['mon', 'Monday'], ['tue', 'Tuesday'], ['wed', 'Wednesday'], ['thu', 'Thursday'], ['fri', 'Friday'], ['sat', 'Saturday'], ['sun', 'Sunday']];
const hm = m => m == null ? '' : m < 60 ? `${Math.round(m)} min` : `${Math.floor(m / 60)} h${Math.round(m % 60) ? ` ${Math.round(m % 60)} min` : ''}`;
const STEPS = [null, 0, 15, 30, 45, 60, 90, 120, 150, 180, 240, 300, 360, 480];
let open = '', code = '', connect = false, said = '', setup = 0, kid = '';
const idOf = c => c.box ? 'far:' + c.box : 'here:' + c.state.user;
const leftText = s => s.cfg.paused ? 'Paused by a parent' : !s.cfg.on ? 'No limits' : s.left == null ? `${hm(s.used) || '0 min'} today, no limit` : s.left <= 0 ? (s.why === 'bed' ? 'Bedtime' : 'Time’s up for today') : `${hm(s.left)} left today${s.why === 'bed' ? ' until bedtime' : ''}`;
const question = (a, c) => `<div class="item"><span class="sq">${ic(a.kind === 'time' ? 'clock' : 'apps')}</span><span class="lbl"><b>${esc(c.state.name)} ${a.kind === 'time' ? 'asks for more time' : `wants to use ${esc(a.name || 'an app')}`}</b><small>${new Date(a.at * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</small></span>${a.kind === 'time' ? [15, 30, 60].map(m => `<button class="btn" data-k="fa_yes" data-v="${idOf(c)}|${a.id}|${m}">+${hm(m)}</button>`).join('') : `<button class="btn primary" data-k="fa_yes" data-v="${idOf(c)}|${a.id}|0">Allow</button>`}<button class="btn ghost" data-k="fa_no" data-v="${idOf(c)}|${a.id}">No</button></div>`;
const week = s => { const l = Object.entries(s.days), top = Math.max(60, ...l.map(([, d]) => d.m)); return l.length ? `<div class="item"><div class="fweek" role="img" aria-label="${esc(l.map(([d, x]) => `${d}: ${hm(x.m)}`).join(', '))}">${l.map(([d, x]) => `<span><em>${hm(x.m)}</em><i style="height:${Math.max(3, 70 * x.m / top)}px"></i><small>${new Date(d + 'T12:00').toLocaleDateString([], { weekday: 'short' })}</small></span>`).join('')}</div></div>` : ''; };
const topApps = s => { const t = {}; for (const d of Object.values(s.days)) for (const a of d.apps) (t[a.id] ||= { ...a, m: 0 }).m += a.m; return Object.values(t).sort((a, b) => b.m - a.m).slice(0, 8); };

function detail(c, { row, sw, group }, page = '') {
  const s = c.state, g = s.cfg, id = idOf(c), ok = a => !g.blocked.includes(a.id) && (a.where === 'system' || !g.ask_new || g.allowed.includes(a.id)), use = Object.fromEntries(topApps(s).map(a => [a.id, a.m]));
  const web = (page || '').replace(/^https?:\/\//, '');
  const day = ([k, n]) => `<div class="item"><span class="lbl">${n}</span><select class="field" data-k="fa_day" data-d="${k}" aria-label="${n}">${[...new Set([...STEPS, g.daily[k]])].sort((a, b) => (a == null ? -1 : a) - (b == null ? -1 : b)).map(m => `<option value="${m ?? ''}" ${m === g.daily[k] ? 'selected' : ''}>${m == null ? 'No limit' : m === 0 ? 'Not at all' : hm(m)}</option>`).join('')}</select></div>`;
  return `<div class="row" style="margin:-6px 0 14px"><button class="btn" data-k="fa_back">${ic('back')} Back</button></div>` + (said ? `<p class="note2">${esc(said)}</p>` : '') +
    group('', `<div class="item"><span class="sq face">${esc(s.name[0].toUpperCase())}</span><span class="lbl"><b>${esc(s.name)}</b><small>${leftText(s)}${c.box ? ` · on ${esc(s.computer)}, ${c.seen ? `as of ${new Date(c.seen * 1000).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' })}` : ''}` : ''}</small></span>${sw('fa_on', g.on)}</div>` + (g.on ? `<div class="item"><span class="lbl">More time today</span>${[15, 30, 60].map(m => `<button class="btn" data-k="fa_more" data-v="${m}">+${hm(m)}</button>`).join('')}</div>` : '') +
      `<div class="item"><span class="lbl">${g.paused ? 'Paused' : 'Pause'}<small>${g.paused ? 'The screen stays locked until you resume' : 'Locks the screen right away'}</small></span><button class="btn ${g.paused ? 'primary' : ''}" data-k="fa_pause">${g.paused ? 'Resume' : 'Pause now'}</button></div>` +
      `<div class="item"><input class="field grow" id="fa-note" maxlength="200" placeholder="Send ${esc(s.name)} a message" aria-label="Message"><button class="btn" data-k="fa_note">Send</button></div>`) +
    (Object.keys(s.days).length ? group('The last days', week(s) + topApps(s).filter(a => a.m).map(a => row(esc(a.name), '', `<span class="muted small">${hm(a.m)}</span>`)).join('')) : '') +
    (g.on ? group('Screen time', `<div class="item"><span class="lbl">Same for</span><button class="btn small" data-k="fa_same" data-v="5">School days like Monday</button><button class="btn small" data-k="fa_same" data-v="7">Every day like Monday</button></div>` + DAYS.map(day).join('')) +
      group('Bedtime', row('Lock the screen at night', 'Says it 15, 5 and 1 minute before', sw('fa_bed', g.bed.on)) + (g.bed.on ? `<div class="item"><span class="lbl">From</span><input class="field sm" style="min-width:0" type="time" data-k="fa_from" value="${esc(g.bed.from)}" aria-label="From"><span class="muted">to</span><input class="field sm" style="min-width:0" type="time" data-k="fa_to" value="${esc(g.bed.to)}" aria-label="To"></div>` : '')) +
      group('Apps and websites', row('Block adult websites', 'For everyone on that computer', sw('fa_filter', g.filter)) + row('New apps need my OK', 'Also programs downloaded from the internet and Windows programs', sw('fa_new', g.ask_new)) + s.apps.map(a => `<div class="item"><span class="lbl">${esc(a.name)}<small>${a.where === 'own' ? 'Added by ' + esc(s.name) : ''}${use[a.id] ? `${a.where === 'own' ? ' · ' : ''}${hm(use[a.id])} this week` : ''}</small></span><input type="checkbox" class="switch" data-k="fa_app" data-app="${esc(a.id)}" data-where="${a.where}" ${ok(a) ? 'checked' : ''} aria-label="${esc(a.name)}"></div>`).join('') || row('No apps used yet', 'They show up here after the first use')) : group('', row('Limits are off', 'Turn them on to set screen time, bedtime and which apps are fine'))) +
    (c.box ? group('', row('Take this computer off the list', 'Its limits stay, and can be changed on that computer', `<button class="btn ghost" data-k="fa_forget" data-v="${esc(c.box)}">Remove…</button>`))
      : group('Change limits from another computer', s.remote ? row('A parent’s computer is connected', 'It sees what you see here and can change it', '<button class="btn ghost" data-k="fa_leave">Disconnect</button>')
        : connect ? `<div class="item col form"><p>Get a code from the parent: <b>Add a child’s computer</b> in Settings › Family${web ? ` or at <b>${esc(web)}</b>` : ''}.</p><input class="field code" id="fa-code" maxlength="26" placeholder="XXXX-XXXX-XXXX-XXXX-XXXX" autocomplete="off" spellcheck="false"><button class="btn primary" data-k="fa_connect">Connect</button></div>` : row('Connect a parent’s computer or phone', 'So you can answer questions from anywhere', '<button class="btn" data-k="fa_conn">Connect…</button>')));
}

function setupView(d, { group, row }) {
  const back = `<div class="row" style="margin:-6px 0 14px"><button class="btn" data-k="fa_sback">${ic('back')} Back</button></div>` + (said ? `<p class="note2">${esc(said)}</p>` : '');
  if (setup === 1) return back + group('Who uses this computer?', d.children.map(s => `<div class="item"><span class="sq face">${esc(s.name[0].toUpperCase())}</span><span class="lbl"><b>${esc(s.name)}</b></span><button class="btn" data-k="fa_who" data-v="${esc(s.user)}">Choose</button></div>`).join('') +
      `<div class="item col form" style="display:flex;flex-direction:column;gap:8px"><p><b>Someone new</b></p><input class="field" id="fa-nname" placeholder="Child’s name" autocomplete="off"><input class="field" id="fa-npw" type="password" placeholder="Password for them"><button class="btn primary" data-k="fa_mk">Make account</button></div>`) +
    `<p class="muted small" style="margin:12px 4px">Children’s accounts can’t change system settings.</p>`;
  const web = (d.page || '').replace(/^https?:\/\//, '');
  return back + group('Type the code from the parent', `<div class="item col form"><p>The parent gets it with <b>Add a child’s computer</b>${web ? ` at <b>${esc(web)}</b>` : ''} or in Settings › Family on their computer. You only type it once.</p>
      <input class="field code" id="fa-code" maxlength="26" placeholder="XXXX-XXXX-XXXX-XXXX-XXXX" autocomplete="off" spellcheck="false"><button class="btn primary" data-k="fa_link">Connect</button></div>`) +
    group('', row('No parent’s code?', 'Set the limits on this computer instead', '<button class="btn" data-k="fa_skip">Set here</button>'));
}

define('family', {
  title: 'Family', icon: 'family', after: 'users', keys: 'parental controls child kid children screen time limit bedtime app approval parent games',
  load: () => api('sys/family'),
  draw: (d, t) => {
    const { row, group } = t;
    if (d.mine) {
      const s = d.mine, g = s.cfg;
      if (!g?.on) return group('', row('No limits', 'Nobody has set limits for your account'));
      return group('', `<div class="item"><span class="sq">${ic('clock')}</span><span class="lbl"><b>${leftText(s)}</b><small>${hm(s.used) || 'Nothing'} used so far</small></span>${s.asks.some(a => a.kind === 'time' && a.state === 'open') ? '<span class="muted small">Asked. Wait for an answer.</span>' : '<button class="btn primary" data-k="fa_ask">Ask for more time</button>'}</div>`) +
        (Object.keys(s.days).length ? group('The last days', week(s)) : '') + group('What’s set for you', DAYS.map(([k, n]) => row(n, '', `<span class="muted small">${g.daily[k] == null ? 'No limit' : hm(g.daily[k]) || 'Not at all'}</span>`)).join('') + (g.bed.on ? row('Bedtime', '', `<span class="muted small">${esc(g.bed.from)} to ${esc(g.bed.to)}</span>`) : '') + (g.ask_new ? row('New apps', 'A parent has to agree before you can open them') : '')) +
        `<p class="muted small" style="margin:12px 4px">Your parents see how long you use each app. They can’t see what you write, read or look up.</p>`;
    }
    const all = [...d.children.map(s => ({ state: s })), ...d.far.filter(f => f.state)], cur = all.find(c => idOf(c) === open);
    if (setup) return setupView(d, t);
    if (cur) return detail(cur, t, d.page);
    if (!all.length && d.running && !code && !said) return group('', `<div class="item" style="flex-direction:column;align-items:center;text-align:center;gap:6px;padding:26px 12px"><span class="heroic">${ic('family')}</span><b style="font-size:17px;margin-top:6px">Family</b><p class="muted small">Screen time, bedtime and apps for your child.</p>
      <div class="row" style="gap:8px;margin-top:12px;flex-wrap:wrap;justify-content:center"><button class="btn primary" data-k="fa_setup">This is my child’s computer</button><button class="btn" data-k="fa_code">Add a child’s computer…</button></div></div>`) +
      (d.cloud && (d.page || '') ? `<p class="muted small" style="margin:12px 4px;text-align:center">Manage from any phone: sign in at ${esc(d.page.replace(/^https?:\/\//, ''))}</p>` : '');
    const asks = all.flatMap(c => c.state.asks.filter(a => a.state === 'open').map(a => question(a, c))).join('');
    const web = (d.page || '').replace(/^https?:\/\//, '');
    return (said ? `<p class="note2">${esc(said)}</p>` : '') + (asks ? group('Waiting for your answer', asks) : '') +
      group('Children', all.map(c => `<div class="item"><span class="sq face">${esc(c.state.name[0].toUpperCase())}</span><span class="lbl"><b>${esc(c.state.name)}</b><small>${leftText(c.state)}${c.box ? ` · on ${esc(c.state.computer)}` : ''}</small></span><button class="btn" data-k="fa_open" data-v="${esc(idOf(c))}">Open</button></div>`).join('') || (d.running ? '' : row('Family isn’t running on this computer', 'Restart it, then look again')) || row('No children’s accounts here', 'Make one in Settings › Users. Accounts of administrators can’t have limits.')) +
      group('Children’s computers', (code ? `<div class="item col"><p>On the child’s computer, open <b>Settings › Family › This is my child’s computer</b> and type:</p><p class="code">${esc(code)}</p><p class="muted small">It only needs it once. Works for a day.</p></div>`
        : !d.cloud ? row('Coming soon', 'Changing limits from far away needs the DoodleOS cloud, which isn’t open yet') : !d.user ? row('Sign in first', 'You need a Doodle Account for this (Settings › Doodle Account)') : row('Add a child’s computer', 'Manage it from here, wherever it is', '<button class="btn" data-k="fa_code">Add…</button>')) +
        row('This is my child’s computer', 'Connect it to a parent', '<button class="btn" data-k="fa_setup">Set up…</button>') +
        (d.cloud && web ? row('Manage from your phone', `Sign in at ${esc(web)}`, '<button class="btn" data-k="fa_web">Open</button>') : '')) +
      `<p class="muted small" style="margin:12px 4px">You see how long each app is used, not what’s written, read or looked up. Your child can see the same numbers.</p>`;
  },
  act: ({ err, render, data }) => {
    const all = () => [...data().children.map(s => ({ state: s })), ...data().far.filter(f => f.state)], who = id => id.startsWith('far:') ? { box: id.slice(4) } : { user: id.slice(5) }, cur = () => all().find(c => idOf(c) === open);
    const go = (action, b, id = open) => api('sys/family', { action, ...(id ? who(id) : {}), ...b }).then(r => { if (r.code) code = r.code; said = r.said || ''; Object.assign(data(), r); render(); return true; }).catch(e => { render(); err(e); return false; });
    const set = patch => go('set', { patch }), other = (id, yes, minutes) => { const [w, a] = id.split('|'); go('answer', { id: a, yes, minutes }, w); };
    return { fa_open: v => { open = v; said = ''; connect = false; render(); }, fa_back: () => { open = ''; said = ''; render(); }, fa_yes: v => other(v, true, +v.split('|')[2]), fa_no: v => other(v, false, 0), fa_on: v => set({ on: v }), fa_more: m => go('more', { minutes: +m }),
      fa_day: (v, el) => set({ daily: { [el.dataset.d]: v === '' ? null : +v } }), fa_same: n => set({ daily: Object.fromEntries(DAYS.slice(0, +n).map(([k]) => [k, cur().state.cfg.daily.mon])) }), fa_bed: v => set({ bed: { on: v } }), fa_from: v => v && set({ bed: { from: v } }), fa_to: v => v && set({ bed: { to: v } }), fa_new: v => set({ ask_new: v }),
      fa_app: (v, el) => { const g = cur().state.cfg, i = el.dataset.app, no = l => l.filter(x => x !== i); set(v ? { blocked: no(g.blocked), allowed: el.dataset.where === 'own' ? [...no(g.allowed), i] : g.allowed } : { blocked: [...no(g.blocked), i], allowed: no(g.allowed) }); },
      fa_code: () => go('code', {}, ''), fa_web: () => api('act', { act: { type: 'web', url: data().page } }).catch(err), fa_conn: () => { connect = true; render(); }, fa_connect: () => { const c = $('#fa-code').value; go('connect', { code: c }).then(() => { connect = false; }); }, fa_leave: () => confirm('Disconnect the parent’s computer? The limits stay.') && go('leave', {}), fa_forget: v => { if (confirm('Take this computer off the list?')) { open = ''; go('forget', { box: v }, ''); } }, fa_ask: () => go('ask', {}, ''),
      fa_pause: () => set({ paused: !cur().state.cfg.paused }), fa_filter: v => set({ filter: v }),
      fa_note: () => { const v = $('#fa-note').value.trim(); if (v) go('note', { text: v }).then(ok => { if (ok) { said = 'Message sent.'; render(); } }); },
      fa_setup: () => { setup = 1; said = ''; code = ''; render(); }, fa_sback: () => { setup = setup === 2 ? 1 : 0; said = ''; render(); },
      fa_who: v => { kid = v; setup = 2; said = ''; render(); },
      fa_mk: () => { const full = $('#fa-nname').value.trim(), pw = $('#fa-npw').value, name = full.toLowerCase().normalize('NFD').replace(/[^a-z0-9]/g, '').slice(0, 28) || 'child';
        if (!full) return err(new Error('Type the child’s name.'));
        api('sys/users', { action: 'add', name, full, password: pw, admin: false }).then(() => api('sys/family')).then(r => { Object.assign(data(), r); kid = name; setup = 2; said = ''; render(); }).catch(e => { render(); err(e); }); },
      fa_link: () => { const c = $('#fa-code').value; go('connect', { code: c }, 'here:' + kid).then(ok => { if (ok) { setup = 0; open = 'here:' + kid; said = 'Connected. The parent can manage this computer now.'; render(); } }); },
      fa_skip: () => go('set', { patch: { on: true } }, 'here:' + kid).then(ok => { if (ok) { setup = 0; open = 'here:' + kid; render(); } }) };
  },
  live: ['family'],
});
