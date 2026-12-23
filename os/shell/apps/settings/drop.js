// Settings › Doodle Drop: send a file or some text to any screen with a code, or receive one. A file only comes after a yes.
import { $, api, ic, esc, fmtBytes } from '../../ui/kit.js';
import { define } from './more.js';

let tab = 'send', note = '', code = '';
document.addEventListener('input', e => {
  if (e.target.id === 'dp-note') note = e.target.value;
  if (e.target.id === 'dp-code') code = e.target.value;
});
const tabs = cur => `<div class="seg" role="tablist" style="margin:0 0 14px">${[['send', 'Send'], ['recv', 'Receive']].map(([v, t]) => `<button data-k="dp_tab" data-v="${v}" role="tab" aria-pressed="${v === cur}" aria-selected="${v === cur}">${t}</button>`).join('')}</div>`;
const bar = p => `<span class="meter" style="margin:10px 0 4px"><i style="width:${p}%"></i></span>`;

define('drop', {
  title: 'Doodle Drop', icon: 'cloud', after: 'nearby',
  keys: 'doodle drop send receive file link qr code transfer share any device phone browser',
  load: () => api('sys/drop'),
  draw: (d, { row, group }) => {
    if (!d.cloud) return group('', row('Not ready yet', 'Doodle Drop needs the DoodleOS cloud.'));
    const a = d.active, err = d.error ? `<p class="err">${esc(d.error)}</p>` : '';
    if (a) tab = a.way === 'send' ? 'send' : 'recv';
    const file = a ? `<b>${esc(a.name || 'Connecting…')}</b>${a.size ? ` <span class="muted">${fmtBytes(a.size)}</span>` : ''}` : '';
    let body = '';

    if (tab === 'send') {
      if (!a) body = group('', `<div class="item" style="flex-direction:column;align-items:center;text-align:center;gap:4px;padding:22px 12px">
          <span class="heroic">${ic('file')}</span><b style="margin-top:8px">Send a file</b><small class="muted">To a computer, a phone or any browser.</small>
          <button class="btn primary" data-k="dp_pick" style="margin-top:12px">Choose a file…</button></div>
        <div class="item col"><label class="small muted" for="dp-note">Or send some text</label>
          <div class="row" style="gap:8px;margin-top:6px"><input class="field grow" id="dp-note" maxlength="4000" placeholder="A link or a note" value="${esc(note)}"><button class="btn" data-k="dp_note">Send</button></div></div>`);
      else if (a.status === 'waiting' || a.status === 'connected') body = group('', `<div class="item" style="flex-direction:column;align-items:center;text-align:center;gap:4px;padding:18px 12px">
          <p>${file}</p><p class="muted small" style="margin-top:6px">On the other device, open <b>${esc((d.page || '').replace(/^https?:\/\//, ''))}</b> and type this code. Or scan it.</p>
          <p class="code" style="font-size:26px;margin:10px 0">${esc(a.code)} &nbsp;${esc(a.secret)}</p>
          ${a.qr ? `<img class="qr" src="${esc(a.qr)}" alt="QR code">` : ''}
          <div class="row" style="gap:8px;margin-top:10px">${a.link ? `<button class="btn" data-k="dp_copy" data-v="${esc(a.link)}">${ic('clip')} Copy link</button>` : ''}<button class="btn" data-k="dp_stop">Cancel</button></div></div>`);
      else body = group('', `<div class="item col"><p>${file}</p>
          ${a.status === 'asking' ? '<p class="muted small" style="margin-top:6px">Waiting for them to say yes…</p>' : bar(a.pct) + `<p class="muted small">${a.status === 'finishing' ? 'Almost done…' : `Sending… ${a.pct}%`}</p>`}
          <div class="row" style="justify-content:flex-end;margin-top:8px"><button class="btn" data-k="dp_stop">Cancel</button></div></div>`);
    } else {
      if (!a) body = group('', `<div class="item col"><b style="display:block">Type the code</b><small class="muted" style="display:block">From the other device, like 482 913 KTRX-9PWM.</small>
          <div class="row" style="gap:8px;margin-top:10px"><input class="field grow" id="dp-code" placeholder="482 913 KTRX-9PWM" value="${esc(code)}" autocomplete="off" spellcheck="false" style="text-transform:uppercase"><button class="btn primary" data-k="dp_recv">Receive</button></div></div>`);
      else if (a.status === 'asking') body = group('', `<div class="item" style="flex-direction:column;align-items:center;text-align:center;gap:4px;padding:20px 12px">
          <span class="heroic">${ic('download')}</span><p style="margin-top:8px">${file}</p><p class="muted small">Save it in Downloads?</p>
          <div class="row" style="gap:8px;margin-top:12px"><button class="btn" data-k="dp_no">No</button><button class="btn primary" data-k="dp_yes">Save</button></div></div>`);
      else body = group('', `<div class="item col"><p>${a.status === 'connecting' ? '<span class="spin"></span> Connecting…' : file}</p>
          ${a.status === 'streaming' ? bar(a.pct) + `<p class="muted small">Receiving… ${a.pct}%</p>` : ''}
          <div class="row" style="justify-content:flex-end;margin-top:8px"><button class="btn" data-k="dp_stop">Cancel</button></div></div>`);
    }

    const mine = (d.history || []).filter(h => (h.way === 'recv') === (tab === 'recv'));
    const hist = mine.length ? group('Recent', mine.map(h => `<div class="item"><span class="sq">${ic(h.way === 'recv' ? 'download' : 'next')}</span>
        <span class="lbl"><b>${esc(h.name)}</b><small>${h.way === 'recv' ? (h.path ? 'In Downloads' : 'Text') : 'Sent'}${h.size && h.path ? ` · ${fmtBytes(h.size)}` : ''}</small>${h.note ? `<pre style="white-space:pre-wrap;margin:6px 0 0">${esc(h.note)}</pre>` : ''}</span>
        ${h.way === 'recv' && h.path ? `<button class="btn" data-k="dp_open" data-v="${esc(h.path)}">Open</button>` : ''}${h.way === 'recv' && h.note && !h.path ? `<button class="btn" data-k="dp_copy" data-v="${esc(h.note)}">${ic('clip')} Copy</button>` : ''}</div>`).join('')) : '';
    return tabs(tab) + err + body + hist;
  },
  act: ({ sys, err, show, render }) => ({
    dp_tab: v => { tab = v; render(true); },
    dp_pick: () => api('sys/drop', { action: 'send' }).then(show).catch(e => /No file picked/.test(e.message) || err(e)),
    dp_note: () => {
      const t = ($('#dp-note')?.value || '').trim();
      if (t) api('sys/drop', { action: 'send', note: t }).then(() => { note = ''; show(true); }).catch(err);
    },
    dp_recv: () => {
      code = $('#dp-code')?.value || '';
      api('sys/drop', { action: 'receive', code }).then(() => { code = ''; show(true); }).catch(err);
    },
    dp_yes: () => sys('drop', 'accept'),
    dp_no: () => sys('drop', 'decline'),
    dp_stop: () => sys('drop', 'stop'),
    dp_copy: t => navigator.clipboard?.writeText(t),
    dp_open: path => api('open', { path }).catch(err),
  }),
  live: ['drop'],
});
