// Settings › Remote Help: get help (a code, view only until you say yes) or give it (a web page, works from any computer).
import { api, ic, esc } from '../../ui/kit.js';
import { define } from './more.js';
define('help', {
  title: 'Remote Help', icon: 'help', after: 'sync', keys: 'remote help support assist share screen code control teamviewer anydesk family fix',
  load: () => api('sys/help'),
  draw: (d, { row, group }) => {
    if (!d.cloud) return group('', row('Coming soon', 'Remote help opens together with the DoodleOS cloud'));
    const err = d.error ? `<p class="err">${esc(d.error)}</p>` : '', page = d.page.replace(/^https?:\/\//, '');
    if (!d.on) return err + group('Get help', row('Show your screen to somebody you trust', 'You get a code to read out. They only see your screen until you allow more.', '<button class="btn primary" data-k="hp_start">Get help</button>')) +
      group('Help somebody', row('Open the helper’s page', `${esc(page)} works on any computer, with any browser`, '<button class="btn" data-k="hp_page">Open</button>')) +
      `<p class="muted small" style="margin:12px 4px">Nobody from DoodleOS, your bank or Microsoft ever calls and asks for a code. If somebody does, it’s a scam: hang up.</p>`;
    if (d.state === 'waiting') return group('', `<div class="item col"><p>Your helper opens <b>${esc(page)}</b> and types this:</p><p class="code">${esc(d.code)} &nbsp; ${esc(d.secret)}</p><div class="row"><span class="spin"></span><span class="muted small grow">Waiting for your helper. The code works for 15 minutes.</span><button class="btn" data-k="hp_stop">Stop</button></div></div>`);
    return group('', `<div class="item"><span class="sq">${ic('display')}</span><span class="lbl"><b>Your helper sees your screen</b><small>${d.control ? 'They can use your mouse and keyboard' : 'They can only look'}</small></span>${d.control ? '<button class="btn" data-k="hp_take">Only let them look</button>' : ''}<button class="btn danger" data-k="hp_stop">Stop</button></div>` +
      (d.asked ? `<div class="item"><span class="lbl"><b>They ask to use your mouse and keyboard</b><small>Only say yes to somebody you know and are talking to right now</small></span><button class="btn primary" data-k="hp_yes">Allow</button><button class="btn" data-k="hp_no">Not now</button></div>` : ''));
  },
  act: ({ sys, err, data }) => ({ hp_start: () => sys('help', 'start'), hp_stop: () => sys('help', 'stop'), hp_take: () => sys('help', 'take'), hp_yes: () => sys('help', 'allow', { yes: true }), hp_no: () => sys('help', 'allow', { yes: false }), hp_page: () => api('act', { act: { type: 'web', url: data().page } }).catch(err) }),
  live: ['help'],
});
