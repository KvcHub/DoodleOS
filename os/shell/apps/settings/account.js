// Settings › Doodle Account: make one, sign in, the computers it's used on.
import { $, api, ic, esc } from '../../ui/kit.js';
import { define } from './more.js';

let mode = 'in', recovery = '', devices = null, form = {};
const field = (k, ph, type = 'text', extra = '') => `<input class="field" id="ac-${k}" type="${type}" placeholder="${ph}" value="${esc(type === 'password' ? '' : form[k] || '')}" ${extra} autocomplete="off" spellcheck="false" autocapitalize="none">`;
const when = t => new Date(t * 1000).toLocaleDateString([], { day: 'numeric', month: 'long' });

export const accountForm = (d, m) => m === 'new' ? `${field('user', 'User name, like sunny_fox')}${field('password', 'Password, at least 10 characters', 'password')}${field('again', 'The password again', 'password')}`
  : m === 'recover' ? `${field('user', 'User name')}${field('code', 'Recovery code')}${field('password', 'New password', 'password')}`
  : `${field('user', 'User name')}${field('password', 'Password', 'password')}`;
export async function submitAccount(m) {
  const v = k => $('#ac-' + k)?.value || '';
  form = { user: v('user'), code: v('code') };
  if (m === 'new' && v('password') !== v('again')) throw new Error('The two passwords aren’t the same.');
  const r = await api('sys/account', { action: { new: 'create', in: 'in', recover: 'recover' }[m], user: v('user'), password: v('password'), code: v('code') });
  form = {};
  return r;
}
export const recoveryCard = c => `<p>If you forget your password, this code is the only way back in. Nobody else has it, not even the people who make DoodleOS.</p><p class="code">${esc(c)}</p><p class="muted small">Write it down on paper, or keep it in a password manager.</p>`;

define('account', {
  title: 'Doodle Account', icon: 'user', after: 'bluetooth', keys: 'account sign in log in devices recovery code password reviews',
  load: async () => { const d = await api('sys/account'); devices = null; if (d.user) api('account/devices').then(r => { devices = r.devices; document.dispatchEvent(new Event('ac-devices')); }).catch(() => {}); return d; },
  draw: (d, { row, sw, group }) => {
    const web = (d.server || '').replace(/^https?:\/\//, '').replace(/\/$/, '');
    if (recovery) return group('Your recovery code', `<div class="item col">${recoveryCard(recovery)}<div class="row" style="gap:8px"><button class="btn" data-k="ac_copy">${ic('clip')} Copy</button><button class="btn primary" data-k="ac_kept">I’ve kept it</button></div></div>`);
    if (!d.cloud) return group('', row('Coming soon', 'A Doodle Account is for reviews, for publishing your own apps, for parental controls and for remote help. The service isn’t open yet. To make two computers the same, use Sync: it needs no account.'));
    if (!d.user) return `<p class="muted" style="margin:-8px 4px 14px">For reviews and publishing your own apps in the App Store, parental controls and remote help. To make two computers the same, use Sync: it needs no account.</p>` +
      group('', `<div class="item"><div class="chips">${[['in', 'Sign in'], ['new', 'Make an account'], ['recover', 'Forgot password']].map(([k, t]) => `<button class="btn${mode === k ? ' primary' : ''}" data-k="ac_mode" data-v="${k}" aria-pressed="${mode === k}">${t}</button>`).join('')}</div></div>
        <div class="item col form">${accountForm(d, mode)}<div class="row"><span class="muted small grow">${mode === 'new' ? 'No email address, no real name needed.' : mode === 'recover' ? 'Your other computers have to sign in again.' : ''}</span><button class="btn primary" data-k="ac_go">${{ in: 'Sign in', new: 'Make account', recover: 'Set new password' }[mode]}</button></div></div>`);
    return group('', `<div class="item"><span class="sq face">${esc(d.user[0].toUpperCase())}</span><span class="lbl"><b>${esc(d.user)}</b><small>Signed in</small></span><button class="btn ghost" data-k="ac_out">Sign out</button></div>`) + '<!--links-->' +
      (web ? group('', row('On the web', `Family, Find and lock, and more at ${esc(web)}`, '<button class="btn" data-k="ac_web">Open</button>')) : '') +
      (devices ? group('Signed in on', devices.map(x => row(esc(x.device) + (x.here ? ' (this computer)' : ''), `Last seen ${when(x.seen)}`, x.here ? '' : `<button class="btn ghost" data-k="ac_dev" data-v="${esc(x.id)}">Sign out</button>`)).join('')) : '') +
      group('Password', `<details class="item col"><summary>Change password</summary><div class="form">${field('old', 'Old password', 'password')}${field('newpw', 'New password', 'password')}<button class="btn primary" data-k="ac_pw">Change</button></div></details>
        <details class="item col"><summary>Delete account</summary><div class="form"><p class="muted small">Removes the account, your reviews and your themes. This can’t be undone.</p>${field('delpw', 'Password', 'password')}<button class="btn danger" data-k="ac_del">Delete my account</button></div></details>`);
  },
  act: ({ err, show, render, data }) => {
    document.addEventListener('ac-devices', () => location.hash === '#account' && !document.activeElement?.matches('input') && render());
    const go = (action, b = {}) => api('sys/account', { action, ...b }).then(r => { Object.assign(data(), r); render(); return r; }).catch(err);
    return { ac_mode: m => { form.user = $('#ac-user')?.value || ''; mode = m; render(); }, ac_go: () => submitAccount(mode).then(r => { recovery = r.recovery || ''; mode = 'in'; show(); }).catch(err),
      ac_web: () => api('act', { act: { type: 'web', url: data().server.replace(/\/$/, '') + '/' } }).catch(err),
      ac_copy: () => navigator.clipboard.writeText(recovery), ac_kept: () => { recovery = ''; show(); },
      ac_out: () => confirm('Sign out of this computer?') && go('out'),
      ac_dev: id => go('device_out', { id }).then(() => show()),
      ac_pw: () => go('password', { old: $('#ac-old').value, new: $('#ac-newpw').value }), ac_del: () => confirm('Delete your account for good?') && go('delete', { password: $('#ac-delpw').value }) };
  },
  live: ['account'],
});
