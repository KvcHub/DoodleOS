// Settings › Phone: connecting a phone with one QR code (its browser opens Doodle Phone Connect), and what the two share.
import { $, api, ic, esc } from '../../ui/kit.js';
import { define } from './more.js';

const ago = t => { const s = Date.now() / 1000 - t; return s < 60 ? 'now' : s < 3600 ? `${Math.floor(s / 60)} min ago` : new Date(t * 1000).toLocaleString([], s < 72000 ? { hour: 'numeric', minute: '2-digit' } : { weekday: 'short', hour: 'numeric', minute: '2-digit' }); };
let answering = null, typed = '', cmds = null;
const file = f => `<div class="item"><span class="sq">${ic(f.way === 'in' ? 'download' : 'file')}</span><span class="lbl"><b>${esc(f.name)}</b><small>${f.state === 'error' ? esc(f.error) : f.state === 'done' ? (f.way === 'in' ? 'In Downloads' : 'On the phone') : f.state === 'waiting' ? 'Waiting…' : `${f.way === 'in' ? 'Arriving' : 'Sending'}, ${f.pct}%`}</small>${f.state === 'running' ? `<span class="meter" style="margin-top:6px"><i style="width:${f.pct}%"></i></span>` : ''}</span>${f.state === 'done' && f.way === 'in' ? `<button class="btn" data-k="ph_open" data-v="${esc(f.path)}">Open</button>` : ''}</div>`;
const note = (p, n) => `<div class="item">${n.icon ? `<img class="aico" src="/api/phone/icon?h=${n.icon}" alt="" width="30" height="30" style="border-radius:8px">` : `<span class="sq">${ic('bell')}</span>`}<span class="lbl"><b>${esc(n.title || n.app)}</b><small>${esc(n.text.slice(0, 220))}</small><small class="muted">${esc(n.app)} · ${ago(n.at)}${n.answered ? ` · You: ${esc(n.answered.slice(0, 60))}` : ''}</small></span>
  ${n.reply ? `<button class="btn" data-k="ph_write" data-v="${esc(n.id)}">${answering === n.id ? 'Cancel' : 'Answer'}</button>` : n.actions.slice(0, 1).map(a => `<button class="btn ghost" data-k="ph_do" data-v="${esc(n.id)}" data-name="${esc(a)}">${esc(a)}</button>`).join('')}${n.clear ? `<button class="btn icon" data-k="ph_gone" data-v="${esc(n.id)}" aria-label="Dismiss on both" title="Dismiss on both">${ic('x')}</button>` : ''}</div>` +
  (answering === n.id ? `<div class="item"><input class="field grow" id="ph-text" maxlength="4000" placeholder="Your answer" value="${esc(typed)}"><button class="btn primary" data-k="ph_reply" data-v="${esc(n.id)}">Send</button></div>` : '');

define('phone', {
  title: 'Phone', icon: 'phone', after: 'bluetooth', keys: 'phone android iphone doodle connect link qr code scan clipboard send files ring find commands away home trackpad remote',
  load: async () => {
    cmds = (await api('phone/commands').catch(() => ({ commands: [] }))).commands;
    return api('sys/phone');
  },
  draw: (d, { row, sw, group }) => {
    const err = d.error ? `<p class="err">${esc(d.error)}</p>` : '', p = d.phones[0];
    const v = d.invite, add = () => err + group('', v ? `<div class="item col" style="display:grid;justify-items:center;text-align:center;gap:14px;padding:30px 24px">
        <h2 style="margin:0">Scan this with your phone</h2><p class="muted" style="margin:0;max-width:380px">Open the phone’s camera and point it here. The phone shows you the rest.</p>
        ${v.qr ? `<img src="${esc(v.qr)}" alt="QR code for the phone" width="220" height="220" style="background:#fff;border-radius:22px;padding:12px">` : ''}
        ${v.error ? `<p class="err">${esc(v.error)}</p>` : v.code ? `<p class="muted" style="margin:0">Can’t scan? Open <b>${esc(v.page)}</b> on the phone and type:</p><p class="code" style="margin:0;font-size:20px;padding-inline:26px">${esc(v.code)}</p>` : ''}</div>` : '<div class="item">Connect this computer to a network first.</div>') +
      (v && !v.code ? group('', d.found.map(f => f.ask ? `<div class="item col"><p>${f.ask.who === 'them' ? `<b>${esc(f.name)}</b> wants to connect. Does it show these letters?` : `Now accept on <b>${esc(f.name)}</b>, if it shows the same letters:`}</p><p class="code">${esc(f.ask.key)}</p><div class="row"><span class="grow"></span>${f.ask.who === 'them' ? `<button class="btn" data-k="ph_no" data-v="${esc(f.id)}">No</button><button class="btn primary" data-k="ph_yes" data-v="${esc(f.id)}">Yes, connect</button>` : `<button class="btn" data-k="ph_no" data-v="${esc(f.id)}">Cancel</button>`}</div></div>`
        : row(`${ic('phone')} ${esc(f.name)}`, 'In your network', `<button class="btn primary" data-k="ph_pair" data-v="${esc(f.id)}">Connect</button>`)).join('') || '<div class="item muted"><span class="spin"></span> Waiting for the phone…</div>') : '') +
      `<div class="row" style="margin:14px 4px"><button class="btn" data-k="ph_done">Cancel</button></div>`;
    if (d.adding) return add();
    if (!p) return err + group('', row('Connect your phone', 'Send files both ways, share the clipboard, use the phone as a trackpad, and ask your computer’s AI', '<button class="btn primary" data-k="ph_add">Connect a phone</button>')) + '<p class="muted small" style="margin:12px 4px">iPhone or Android. Nothing to install and no account.</p>';
    const files = d.files.filter(f => f.state !== 'error' || Date.now() / 1000 - f.at < 600);
    return err + d.phones.map(q => group('', `<div class="item"><span class="sq">${ic('phone')}</span><span class="lbl"><b>${esc(q.name)}</b><small>${q.on ? `Connected${q.far ? ', from somewhere else' : ''}${q.battery ? ` · Battery ${q.battery.charge}%${q.battery.charging ? ', charging' : ''}` : ''}` : d.set.on ? 'Not open right now' : 'Switched off'}</small></span>${q.on || q.push && d.set.on ? `<button class="btn" data-k="ph_send" data-v="${esc(q.id)}">Send files</button><button class="btn" data-k="ph_ring" data-v="${esc(q.id)}">Ring it</button>` : ''}</div>`)).join('') +
      (files.length ? group('Files', files.map(file).join('')) : '') +
      d.phones.filter(q => q.on && q.os === 'android' && d.set.notifications).map(q => group(`On ${esc(q.name)}`, q.notes.map(n => note(q, n)).join('') || row('No notifications', ''))).join('') +
      group('What they share', row('Phone link', '', sw('ph_set', d.set.on, 'data-key="on"')) + [['clipboard', 'Clipboard', 'Copy on one, paste on the other. Passwords stay here'], ['files', 'Files and links', 'What the phone sends lands in Downloads'], ['input', 'Trackpad and keyboard', 'Not while the screen is locked'], ['media', 'Music and video', 'Pause and skip from the phone'], ['control', 'Volume, lock, sleep and screenshots', 'And the commands below'], ['ai', 'Ask this computer’s AI', 'It only answers. It can’t change anything'], ['browse', 'Open your files on the phone', 'Not while the screen is locked'], ['pickup', 'Pick up where you left off', 'The phone offers the page or document that’s open here'], ['away', 'Also when you’re out', 'Through the DoodleOS cloud, which can’t read it']].map(([k, t, s]) => row(t, s, sw('ph_set', d.set[k], `data-key="${k}" ${d.set.on ? '' : 'disabled'}`))).join('')) +
      (d.set.control ? group('Commands the phone can start', (cmds || []).map((c, n) => `<div class="item"><span class="lbl">${esc(c.name)}<small>${esc(c.run)}</small></span><button class="btn ghost" data-k="ph_cdel" data-v="${n}">Delete</button></div>`).join('') + `<div class="item"><input class="field sm" id="ph-cn" maxlength="40" placeholder="Name" aria-label="Name"><input class="field grow" id="ph-cr" maxlength="500" placeholder="What it runs, like: systemctl suspend" aria-label="What it runs"><button class="btn" data-k="ph_cadd">Add</button></div>`) : '') +
      group('Phones', d.phones.map(q => row(esc(q.name), '', `<button class="btn" data-k="ph_forget" data-v="${esc(q.id)}">Remove</button>`)).join('') + row('Another phone', '', '<button class="btn" data-k="ph_add">Connect a phone</button>'));
  },
  act: ({ sys, render, err, data, show }) => {
    const go = (a, b) => sys('phone', a, b), of = n => data().phones.find(p => p.notes.some(x => x.id === n))?.id;
    const reply = () => { const n = answering, text = $('#ph-text').value; answering = null; typed = ''; go('reply', { id: of(n), note: n, text }); };
    const keep = l => api('phone/commands', { commands: l }).then(r => { cmds = r.commands; render(true); }).catch(err);
    return { ph_window: () => api('act', { act: { type: 'app', name: 'phone' } }).catch(err), ph_cadd: () => keep([...cmds, { name: $('#ph-cn').value, run: $('#ph-cr').value }]), ph_cdel: n => keep(cmds.filter((_, i) => i !== +n)), ph_add: () => go('add'), ph_done: () => go('done'), ph_pair: id => go('pair', { id }), ph_yes: id => go('answer', { id, yes: true }), ph_no: id => go('answer', { id, yes: false }),
      ph_forget: id => go('forget', { id }), ph_ring: id => go('ring', { id }), ph_send: id => api('sys/phone', { action: 'send', id }).then(show).catch(e => /No file picked/.test(e.message) || err(e)), ph_set: (v, el) => go('set', { key: el.dataset.key, on: v }),
      ph_write: n => { answering = answering === n ? null : n; typed = ''; render(true); $('#ph-text')?.focus(); }, ph_reply: reply, ph_gone: n => go('dismiss', { id: of(n), note: n }), ph_do: (n, el) => go('do', { id: of(n), note: n, name: el.dataset.name }),
      ph_open: path => api('open', { path }).catch(err) };
  },
  live: ['phone'],
});
