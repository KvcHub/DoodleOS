// Settings › Backup: pick a drive, how often, what; and get files back, also on a fresh DoodleOS.
import { $, $$, api, on, ic, esc, fmtBytes } from '../../ui/kit.js';
import { define } from './more.js';

const when = t => { const d = new Date(t * 1000), n = new Date(), s = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); return d.toDateString() === n.toDateString() ? `Today, ${s}` : d.toDateString() === new Date(n - 864e5).toDateString() ? `Yesterday, ${s}` : `${d.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'long' })}, ${s}`; };
let pick = null, R = null;                 // pick: the drive being set up.  R: looking into a backup {drive, password, name, snaps, snap, path, items, sel}
const progress = j => `<div class="item col"><div class="row"><b>${{ running: 'Backing up', restoring: 'Bringing files back' }[j.state]}</b><span class="grow"></span><span class="muted small">${j.pct || 0}%</span></div><span class="meter" style="margin:8px 0"><i style="width:${j.pct || 0}%"></i></span><div class="row"><span class="muted small grow">${esc(j.what || '')}</span><button class="btn small" data-k="bk_stop">Stop</button></div></div>`;

define('backup', {
  title: 'Backup', icon: 'disk', after: 'storage', keys: 'backup usb drive stick restore files versions copy save time machine lost deleted',
  load: () => api('sys/backup'),
  draw: (d, { row, sw, group, sel }) => {
    const j = d.job || {}, busy = j.state === 'running' || j.state === 'restoring';
    if (R) return restoreView(d, { row, group });
    const err = j.state === 'error' ? `<p class="err">${esc(j.error)}</p>` : d.error && j.state !== 'done' ? `<p class="err">The last backup didn’t work: ${esc(d.error)}</p>` : '';
    const done = j.state === 'restored' ? group('', row('Your files are back', esc(j.path)) + (j.apps?.length ? `<div class="item"><span class="lbl">Apps you had: ${esc(j.apps.map(a => a.name).join(', '))}<small>The App Store gets them again</small></span><button class="btn primary" data-k="bk_apps">Install ${j.apps.length}</button></div>` : '')) : '';
    if (!d.engine) return group('', row('The backup program is missing', 'Install it in the Terminal: sudo apt install restic'));
    if (d.fresh) return err + done + (busy ? group('', progress(j)) : j.state === 'restored' ? '' : group('', d.found.map((x, i) => row(`${ic('usb')} ${esc(x.name)}`, 'Has a DoodleOS backup on it', `<button class="btn primary" data-k="bk_find" data-v="${i}">Open</button>`)).join('') || row('Plug in the drive with your backup', 'It shows up here by itself', '<span class="spin"></span>')));
    if (!d.drive) return `<p class="muted" style="margin:-8px 4px 14px">Keeps copies of your files on a USB drive, every version of them. Pick a drive once, then just plug it in now and then.</p>` + err + done + (busy ? group('', progress(j)) : '') +
      (pick ? group(`Use “${esc(pick.name)}”`, `<div class="item col form"><p>Choose a password for the backup. You need it to get files back on another computer, so write it down.</p><input class="field" type="password" id="bk-pw" placeholder="Backup password, at least 8 characters"><input class="field" type="password" id="bk-pw2" placeholder="The password again">
          <p class="muted small">You can leave both empty. Then anybody who finds the drive can read your files.</p><div class="row" style="gap:8px;justify-content:flex-end"><button class="btn ghost" data-k="bk_cancel">Cancel</button><button class="btn primary" data-k="bk_setup">Start backing up</button></div></div>`)
        : group('Your drives', d.drives.map((x, i) => row(`${ic('usb')} ${esc(x.name)}`, `${fmtBytes(x.size)}${x.free != null ? `, ${fmtBytes(x.free)} free` : ''}`, `<button class="btn primary" data-k="bk_pick" data-v="${i}">Use this drive</button>`)).join('') || row('No USB drive yet', 'Plug one in. Nothing on it is erased.'))) +
      (d.found.length ? group('Get files back', d.found.map((x, i) => row(`${ic('restart')} ${esc(x.name)}`, 'Has a DoodleOS backup on it', `<button class="btn" data-k="bk_find" data-v="${i}">Open</button>`)).join('')) : '');
    return err + done + group('', (busy ? progress(j) : row(`${ic('usb')} ${esc(d.name || 'Backup drive')}`, d.last ? `Last backup: ${when(d.last)}${d.skipped ? ' (a few files couldn’t be read)' : ''}` : 'No backup yet', d.there ? '<button class="btn primary" data-k="bk_now">Back up now</button>' : '<span class="muted small">Not plugged in</span>')) +
        row('How often', d.there ? `Next: ${d.next * 1000 <= Date.now() + 6e4 ? 'soon' : when(d.next)}` : 'Starts when you plug the drive in', sel('bk_every', [['hour', 'Every hour'], ['day', 'Every day'], ['week', 'Every week']], d.every))) +
      group('What’s saved', d.folders.map(f => `<div class="item"><span class="lbl">${ic('folder')} ${esc(f)}</span><button class="btn ghost" data-k="bk_unfolder" data-v="${esc(f)}" aria-label="Remove">${ic('x')}</button></div>`).join('') + `<div class="item"><input class="field" id="bk-folder" placeholder="Another folder, like Projects"><button class="btn" data-k="bk_folder">Add</button></div>` + row('Your settings and app list', 'Always saved, so a new computer feels like this one')) +
      group('Get files back', row('Look through your backups', 'Every version, sorted by day', `<button class="btn" data-k="bk_look" ${d.there && !busy ? '' : 'disabled'}>Open</button>`)) +
      group('', row('Stop using this drive', 'The backup on it stays', '<button class="btn ghost" data-k="bk_off">Stop</button>')) + `<p class="muted small" style="margin:12px 4px">Keeps a day of hourly, a week of daily, two months of weekly and a year of monthly versions.</p>`;
  },
  act: ({ sys, render, err, data, show }) => {
    const body = x => ({ drive: R.drive, password: R.password, home: R.home, snap: R.snap, ...x });
    const open = async p => { R.wait = true; render(); try { const r = await api('backup/ls', body({ path: p })); R.path = r.path; R.items = r.items; } catch (e) { err(e); } R && (R.wait = false); render(); };
    const snaps = async () => { R.wait = true; R.ask = false; render(); try { const r = await api('backup/snapshots', { drive: R.drive, password: R.password }); if (!r.snapshots.length) throw new Error('There is no finished backup on this drive yet.'); R.snaps = r.snapshots; R.snap = r.snapshots[0].id; R.home = R.path = r.snapshots[0].home; R.items = []; R.wait = false; await open(R.home); } catch (e) { const again = /password/.test(e.message); if (again) { R.ask = true; R.wait = false; } else R = null; render(); err(e); } };
    const back = async x => { try { await api('backup/restore', body(x)); R = null; show(); } catch (e) { err(e); } };
    return {
      bk_pick: i => { pick = data().drives[i]; render(); }, bk_cancel: () => { pick = null; render(); },
      bk_setup: () => { const p = $('#bk-pw').value; if (p !== $('#bk-pw2').value) return err(new Error('The two passwords aren’t the same.')); const id = pick.id; api('sys/backup', { action: 'setup', drive: id, password: p }).then(() => { pick = null; show(); }).catch(err); },
      bk_now: () => sys('backup', 'now'), bk_stop: () => sys('backup', 'stop'), bk_every: v => sys('backup', 'every', { every: v }), bk_off: () => confirm('Stop backing up to this drive? The backup on it stays.') && sys('backup', 'off'),
      bk_folder: () => { const v = $('#bk-folder').value.trim(); if (v) sys('backup', 'folder', { name: v, on: true }); }, bk_unfolder: v => sys('backup', 'folder', { name: v, on: false }),
      bk_look: () => { R = { drive: data().drive, name: data().name, sel: new Set() }; snaps(); }, bk_find: i => { const x = data().found[i]; R = { drive: x.id, name: x.name, ask: true, fresh: true, sel: new Set() }; render(); $('#bk-rpw')?.focus(); },
      bk_pwgo: () => { R.password = $('#bk-rpw').value; snaps(); }, bk_close: () => { R = null; show(); }, bk_snap: v => { R.snap = v; R.home = R.snaps.find(s => s.id === v).home; R.sel.clear(); open(R.path.startsWith(R.home) ? R.path : R.home); },
      bk_dir: p => open(p), bk_up: () => open(R.path.slice(0, R.path.lastIndexOf('/'))), bk_sel: (v, el) => { v ? R.sel.add(el.dataset.p) : R.sel.delete(el.dataset.p); $$('[data-need]').forEach(b => { b.disabled = !R.sel.size; }); $('#bk-n').textContent = R.sel.size ? `${R.sel.size} picked` : 'Tick what you want back'; },
      bk_back: () => confirm('Put them back where they were? Newer versions there are replaced.') && back({ paths: [...R.sel], where: 'back' }), bk_copy: () => back({ paths: [...R.sel], where: 'folder' }),
      bk_all: () => confirm('Bring everything back? Files here that are newer than the backup stay as they are.') && back({ everything: true, settings: $('#bk-set')?.checked !== false }),
      bk_apps: () => { for (const a of data().job.apps) api('store/install', { id: a.id }).catch(() => {}); api('act', { act: { type: 'store', id: 'installed' } }); },
    };
  },
  live: ['backup'],
});

function restoreView(d, { row, group }) {
  const head = `<div class="row" style="margin:-6px 0 14px;gap:8px"><button class="btn" data-k="bk_close">${ic('back')} Back</button><span class="muted">${esc(R.name || 'Backup')}</span></div>`;
  if (R.ask) return head + group('', `<div class="item col form"><p>What’s the password of this backup?</p><input class="field" type="password" id="bk-rpw" placeholder="Backup password (empty if it has none)"><button class="btn primary" data-k="bk_pwgo">Open</button></div>`);
  if (!R.snaps) return head + '<div class="row muted"><span class="spin"></span> Opening the backup…</div>';
  const rel = R.path === R.home ? 'Home' : R.path.slice(R.home.length + 1);
  return head + group('', row('Version', `From ${esc(R.snaps.find(s => s.id === R.snap)?.host || '')}`, `<select class="field" data-k="bk_snap">${R.snaps.map(s => `<option value="${s.id}" ${s.id === R.snap ? 'selected' : ''}>${esc(when(s.at))}</option>`).join('')}</select>`)) +
    (R.fresh ? group('New computer?', row('Bring everything back', 'All folders. Files here that are newer stay', '<button class="btn primary" data-k="bk_all">Bring everything back</button>') + `<label class="item"><span class="lbl">Also my settings, Dock and look</span><input type="checkbox" class="switch" id="bk-set" checked></label>`) : '') +
    group(esc(rel), (R.path !== R.home ? `<button class="item filerow" data-k="bk_up">${ic('back')}<span class="lbl">Up</span></button>` : '') + (R.wait ? '<div class="item"><span class="spin"></span></div>' : R.items.map(i => `<div class="item"><input type="checkbox" data-k="bk_sel" data-p="${esc(i.path)}" ${R.sel.has(i.path) ? 'checked' : ''} aria-label="${esc(i.name)}">${i.dir ? `<button class="filerow lbl" data-k="bk_dir" data-v="${esc(i.path)}">${ic('folder')} ${esc(i.name)}</button>` : `<span class="lbl">${ic('file')} ${esc(i.name)}</span><span class="muted small">${fmtBytes(i.size || 0)} · ${esc(i.at.replace('T', ' '))}</span>`}</div>`).join('') || '<div class="item muted">Empty</div>')) +
    `<div class="row sticky" style="gap:8px"><span class="muted small grow" id="bk-n">${R.sel.size ? R.sel.size + ' picked' : 'Tick what you want back'}</span><button class="btn" data-need data-k="bk_copy" ${R.sel.size ? '' : 'disabled'}>Put in a new folder</button><button class="btn primary" data-need data-k="bk_back" ${R.sel.size ? '' : 'disabled'}>Put back</button></div>`;
}
