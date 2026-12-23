// Settings › Reset: DoodleOS like new. Keep the files, or erase everything. It happens at the next restart (services/keeper).
import { $, api, on, ic, esc } from '../../ui/kit.js';
import { define } from './more.js';

let pick = null;
const few = l => l.length > 4 ? `${l.slice(0, 4).map(esc).join(', ')} and ${l.length - 4} more` : l.map(esc).join(', ');

define('reset', {
  title: 'Reset', icon: 'sparkle', after: 'goback', keys: 'reset factory reset erase wipe start over fresh clean reinstall like new sell give away',
  load: () => api('sys/reset'),
  draw: (d, { row, group }) => {
    if (!d.works) return group('', row('Not on this computer', 'This works on DoodleOS installed on a disk.'));
    if (d.planned || d.job?.state === 'done') return `<div class="group hero"><span class="heroic">${ic('sparkle')}</span><span class="lbl"><h2>Ready to reset</h2><small class="muted">It happens when the computer restarts.</small></span>
      <button class="btn" data-k="rs_cancel">Cancel</button><button class="btn primary" data-k="reboot">Restart now</button></div>`;
    const busy = d.job?.state === 'running';
    const choice = (k, icon, title, sub) => `<label class="item" style="cursor:pointer"><span class="sq2">${ic(icon)}</span><span class="lbl">${title}<small>${sub}</small></span>
      <input type="radio" class="tick" name="rs" data-k="rs_pick" value="${k}" ${pick === k ? 'checked' : ''} ${busy ? 'disabled' : ''}></label>`;
    const sheet = !pick ? '' : `<div class="group"><div class="biosheet" style="padding:16px 10px">` + (pick === 'keep'
      ? `<b>Keep my files</b><span class="muted small">${d.apps.length ? `Apps that go: ${few(d.apps)}.` : 'Apps you added go.'} Settings start fresh.${d.goback ? ' You can undo it in Go Back.' : ''}</span>`
      : `<b>Remove everything</b><span class="muted small">Files, apps and settings are erased${d.others.length ? `, and the accounts of ${few(d.others)}` : ''}. This can’t be undone.</span>
         <label class="row" style="gap:10px"><input type="checkbox" class="tick" id="rs-sure" data-k="rs_sure"> I saved what I want to keep</label>`) +
      `<div class="row">${busy ? '<span class="spin"></span>' : `<button class="btn" data-k="rs_pick" data-v="">Cancel</button><button class="btn ${pick === 'erase' ? 'danger' : 'primary'}" data-k="rs_go" ${pick === 'erase' ? 'disabled id="rs-go"' : ''}>${pick === 'erase' ? 'Erase everything' : 'Reset'}</button>`}</div></div></div>`;
    return '<p class="muted" style="margin:-8px 4px 14px">Make DoodleOS like new.</p>' +
      (d.job?.state === 'error' ? `<p class="err">${esc(d.job.error)}</p>` : '') +
      `<div class="group" role="radiogroup" aria-label="What happens to your files">${choice('keep', 'folder', 'Keep my files', 'Removes apps and resets settings.')}${choice('erase', 'trash', 'Remove everything', 'For a fresh start, or before giving it away.')}</div>` + sheet +
      (d.admin ? '' : '<p class="muted small" style="margin:12px 4px">An administrator’s password is needed.</p>');
  },
  act: ({ render, err, data }) => ({
    rs_pick: v => { pick = v || null; render(true); },
    rs_sure: () => { const b = $('#rs-go'); if (b) b.disabled = !$('#rs-sure').checked; },
    rs_go: () => { api('sys/reset', { action: 'go', mode: pick }).then(r => { Object.assign(data(), r); render(true); }).catch(err); },
    rs_cancel: () => { pick = null; api('sys/reset', { action: 'cancel' }).then(r => { Object.assign(data(), r); render(true); }).catch(err); },
    reboot: () => api('power', { action: 'restart' }).catch(err),
  }),
});
on('job', j => { if (j.name === 'reset' && location.hash === '#reset') dispatchEvent(new CustomEvent('pane-refresh')); });
