// Settings › Remote Lock: lock a misplaced laptop from any browser with a burn-on-delivery encrypted signal.
import { $, api, esc } from '../../ui/kit.js';
import { define } from './more.js';

define('remotelock', {
  title: 'Remote Lock', icon: 'key', after: 'bio',
  keys: 'remote lock lost stolen misplaced laptop find phone message emergency lock screen security',
  load: () => api('sys/remotelock'),
  draw: (d, { row, sw, group }) => {
    if (!d.cloud) return group('', row('Coming soon', 'Remote Lock opens together with the DoodleOS cloud'));
    const err = d.error ? `<p class="err">${esc(d.error)}</p>` : '';
    const page = (d.page || '').replace(/^https?:\/\//, '');

    const top = group('',
      row('Allow locking this computer remotely',
        d.on ? (d.listening ? 'On · ready' : 'On · ready once it’s online')
             : 'Save a 20-character emergency code on your phone so you can lock this laptop if you leave it behind',
        sw('rl_on', d.on)));

    const activeBanner = d.active ? group('Active lock-screen message',
      row(esc(d.message || 'Locked remotely'), 'Shown on the lock screen until unlocked with your password', '<button class="btn" data-k="rl_clear">Clear</button>')) : '';

    const setup = d.on ? group('Your emergency lock code',
      `<div class="item col">
        <div class="row" style="gap:14px;align-items:center">
          <div class="grow">
            <p class="small muted">Save this 20-character code in your phone’s password manager. To lock this computer from anywhere, open <b>${esc(page)}</b>:</p>
            <p class="code">${esc(d.code)}</p>
            <div class="row" style="gap:8px;margin-top:8px">
              <button class="btn" data-k="rl_copy" data-v="${esc(d.code)}">Copy code</button>
              <button class="btn" data-k="rl_rot">New code</button>
              <button class="btn ghost" data-k="rl_page">Open web page</button>
            </div>
          </div>
          ${d.qr ? `<img class="qr" src="${esc(d.qr)}" alt="QR code for Remote Lock page">` : ''}
        </div>
      </div>`) +
      group('Try it on this computer',
        `<div class="item"><input class="field grow" id="rl-msg" maxlength="160" placeholder="If found, please call…"><button class="btn" data-k="rl_test">Lock now with message</button></div>`) : '';

    return err + activeBanner + top + setup +
      `<p class="muted small" style="margin:12px 4px">How it stays private: DoodleOS Cloud never knows which computer is yours. Your code derives an anonymous channel and an <code>AES-256-GCM</code> key locally; the lock signal self-destructs upon delivery.</p>`;
  },
  act: ({ sys, err, data }) => ({
    rl_on: v => sys('remotelock', 'toggle', { on: v }),
    rl_rot: () => { if (confirm('Make a new emergency code? Any code you saved before will stop working.')) sys('remotelock', 'rotate'); },
    rl_clear: () => sys('remotelock', 'clear_banner'),
    rl_copy: code => navigator.clipboard?.writeText(code),
    rl_page: () => api('act', { act: { type: 'web', url: data().page } }).catch(err),
    rl_test: () => sys('remotelock', 'test', { message: $('#rl-msg')?.value || '' }),
  }),
  live: ['remotelock'],
});
