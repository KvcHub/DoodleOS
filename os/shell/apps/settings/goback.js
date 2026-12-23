// Settings › Go Back: the whole computer as it was at an earlier hour. Files stay.
import { $, api, on, ic, esc, fmtBytes } from '../../ui/kit.js';
import { define } from './more.js';

let open = null, all = false;
const day = t => { const x = new Date(t * 1000), n = new Date(), y = new Date(n - 864e5); return x.toDateString() === n.toDateString() ? 'Today' : x.toDateString() === y.toDateString() ? 'Yesterday' : x.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' }); };
const hour = t => new Date(t * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
const few = l => l.length > 3 ? `${l.slice(0, 3).map(esc).join(', ')} and ${l.length - 3} more` : l.map(esc).join(', ');
const changed = s => [s.new.length ? `You got ${few(s.new)}` : '', s.gone.length ? `You removed ${few(s.gone)}` : '', s.updated ? `${s.updated} part${s.updated > 1 ? 's' : ''} of the system changed` : ''].filter(Boolean).join('. ') || 'No apps or updates since then';

define('goback', {
  title: 'Go Back', icon: 'restart', after: 'backup', keys: 'undo restore point time machine snapshot earlier hour ago system restore older versions rollback broken',
  load: () => api('sys/goback'),
  draw: (d, { row, sw, group }) => {
    if (!d.works) return group('', row('Not on this computer', 'Going back needs a DoodleOS that was installed with its own installer. On the USB stick nothing is kept.'));
    if (d.job?.state === 'done') return `<div class="group hero"><span class="heroic">${ic('restart')}</span><span class="lbl"><h2>Ready to go back</h2><small class="muted">It happens while the computer restarts.</small></span><button class="btn primary" data-k="reboot">Restart now</button></div>`;
    const busy = d.job?.state === 'running'; let last = ''; const ps = all ? d.points : d.points.slice(0, 12);
    return '<p class="muted" style="margin:-8px 4px 14px">Something broke, or an app made a mess? Put the whole computer back to how it was at an earlier hour. <b>Your files stay as they are now.</b></p>' +
      (d.done ? `<div class="note2">This computer went back to ${(w => /^(Today|Yesterday)$/.test(w) ? w.toLowerCase() : w)(day(d.done.to))}, ${hour(d.done.to)}. ${d.done.was ? `<button class="btn small" data-k="gb_open" data-v="${d.done.was}" style="margin-left:8px">Undo that…</button>` : ''}</div>` : '') +
      (d.job?.state === 'error' ? `<p class="err">${esc(d.job.error)}</p>` : '') +
      (!d.points.length ? group('', row(d.on ? 'Nothing to go back to yet' : 'Switched off', d.on ? 'The first restore point comes a few minutes after the computer starts, then one every hour.' : 'Switch it on below.')) :
        ps.map(p => { const n = day(p.t), h = n === last ? '' : `${last ? '</div>' : ''}<div class="gtitle">${n}</div><div class="group">`; last = n;
          return h + `<div class="item"><span class="sq2">${ic('clock')}</span><span class="lbl">${hour(p.t)}<small>${changed(p.since)}</small></span>${open === p.t ? '' : `<button class="btn small" data-k="gb_open" data-v="${p.t}" ${busy ? 'disabled' : ''}>Go back…</button>`}</div>` +
            (open === p.t ? `<div class="item"><div class="biosheet" style="width:100%;padding:14px 8px"><b>Back to ${/^(Today|Yesterday)$/.test(n) ? n.toLowerCase() : n}, ${hour(p.t)}?</b><span class="muted small">Apps, updates and system settings will be as they were then. Pictures, documents, mail and everything else you made stay. Afterwards you can undo it.${p.since.accounts.length ? ` <br><b>The account ${p.since.accounts.map(esc).join(', ')} is newer, so it can’t log in afterwards. Its files stay.</b>` : ''}</span>
              <label class="row" style="gap:10px"><input type="checkbox" class="tick" id="gb-mine" checked> My settings too (look, Dock, how my apps are set up)</label>
              <div class="row">${busy ? '<span class="spin"></span>' : `<button class="btn" data-k="gb_open" data-v="">Cancel</button><button class="btn primary" data-k="gb_go" data-v="${p.t}">Go back</button>`}</div></div></div>` : ''); }).join('') + '</div>' +
        (!all && d.points.length > 12 ? `<button class="btn ghost" data-k="gb_all" style="margin-top:8px">Show all ${d.points.length}</button>` : '')) +
      group('Older versions of files', row('A file changed or gone?', 'In Files, right-click it and choose Scripts › Older versions. For something you deleted, look in its folder here.', '<button class="btn" data-k="gb_files">Look in my files…</button>')) +
      group('', row('Keep a restore point every hour', `Also the older versions of your files. Hourly for a day, then daily, then weekly, and fewer when the disk fills up. ${fmtBytes(d.free)} free now.`, sw('gb_on', d.on)) +
        (d.files ? row('Older versions of files', 'To get space back, or so that nobody can find deleted files', '<button class="btn" data-k="gb_clear">Forget them all…</button>') : '')) +
      '<p class="muted small" style="margin:12px 4px">If the computer doesn’t start any more: press Esc a few times while it starts and choose “Go back an hour”. All of this is on the same disk, so it doesn’t replace a <a href="#backup">backup</a>.</p>';
  },
  act: ({ data, render, sys, err, show }) => ({ gb_open: t => { open = t ? +t : null; if (open && !data().points.slice(0, 12).some(p => p.t === open)) all = true; render(true); }, gb_all: () => { all = true; render(true); },
    gb_go: t => { api('sys/goback', { action: 'go', t: +t, settings: $('#gb-mine').checked }).then(r => { Object.assign(data(), r); render(true); }).catch(err); },
    reboot: () => api('power', { action: 'restart' }).catch(err),
    gb_files: () => api('act', { act: { type: 'app', name: 'versions', page: '' } }).catch(err), gb_on: v => v || confirm('Without restore points you can’t go back, and no older versions of files are kept from now on. Switch it off?') ? sys('goback', v ? 'on' : 'off') : show(true),
    gb_clear: () => confirm('Forget all older versions of everybody’s files on this computer?\n\nThe files you have now stay.') && sys('goback', 'clear') }),
});
on('job', j => { if (j.name === 'go-back' && location.hash === '#goback') dispatchEvent(new CustomEvent('pane-refresh')); });
