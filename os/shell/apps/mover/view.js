// Bring Your Things: everything from the computer used before. Shown in a window of its own and as a step of Setup.
import { api, on, ic, esc, fmtBytes } from '../../ui/kit.js';

const many = (n, one, more = one + 's') => `${Number(n).toLocaleString()} ${n === 1 ? one : more}`;
const left = s => s < 60 ? 'less than a minute left' : s < 5400 ? `about ${many(Math.round(s / 60), 'minute')} left` : `about ${many(Math.round(s / 3600), 'hour')} left`;
const OS = { windows: 'Windows', mac: 'Mac', linux: 'Linux' };
const WHY = { you: 'You stopped it.', them: 'It was stopped on the other computer.', full: 'This computer is full. Make some room, or choose less on the other computer.', disk: 'This computer’s disk couldn’t save a file. Settings › Health says if the disk is all right.', drive: 'The drive was pulled out or can’t be read.' };

export const css = `.mv{display:flex;flex-direction:column;gap:16px}.mv .code{font:700 40px/1.1 ui-monospace,monospace;letter-spacing:.06em;background:var(--y);color:#403A1B;border-radius:18px;padding:18px 12px;text-align:center;user-select:text;white-space:nowrap}
.mv ol{margin:0;padding:0;list-style:none;counter-reset:n;display:flex;flex-direction:column;gap:12px}.mv ol li{counter-increment:n;display:grid;grid-template-columns:30px 1fr;gap:10px;align-items:start}.mv ol li::before{content:counter(n);width:28px;height:28px;border-radius:50%;background:var(--cream);color:#403A1B;font-weight:700;display:grid;place-items:center;font-size:13px}
.mv .link{font-weight:600;user-select:text}.mv details{background:var(--raise);border:1px solid var(--line);border-radius:14px;padding:12px 16px}.mv summary{font-weight:500}.mv details p{color:var(--soft);font-size:13px;margin-top:8px}.mv .now{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12.5px;color:var(--soft);min-height:19px}
.mv .meter{height:12px;border-radius:9px;overflow:hidden;background:var(--chip)}.mv .meter i{display:block;height:100%;background:var(--y);transition:width .4s}.mv .miss{max-height:180px;overflow:auto;font-size:12.5px;user-select:text}.mv .miss div{padding:3px 0;border-bottom:1px solid var(--line)}
.mv .ok{width:56px;height:56px;border-radius:18px;background:var(--y);color:#403A1B;display:grid;place-items:center}.mv .ok .ic{width:30px;height:30px}`;

/** Draws into `box`, and tells `changed(state)` what's going on. */
export function mover(box, { changed = () => {}, opened = () => {} } = {}) {
  let s = null, err = '', asked = new Set(), off = new Set(), jobs = {}, dead = false, openWhat = new Set();
  const item = (t, sub, ctl = '') => `<div class="item"><span class="lbl">${t}${sub ? `<small>${sub}</small>` : ''}</span>${ctl}</div>`;

  const waiting = () => `
    ${s.drives.length ? `<div class="group">${s.drives.map((d, i) => item(`${esc(d.name)}, on ${esc(d.drive)}`, `${fmtBytes(d.bytes)} on a drive, saved ${new Date(d.made * 1000).toLocaleDateString()}`, `<button class="btn primary" data-drive="${i}">Copy to this computer</button>`)).join('')}</div>` : ''}
    <ol><li><span>On your <b>old computer</b>, open this address in the browser and download the app:<br>${s.links.length ? s.links.map(l => `<span class="link">${esc(l)}</span>`).join(' or ') : '<b>Connect this computer to a network or plug in a cable first.</b>'}</span></li>
    <li><span>Open <b>SwitchToDoodleOS</b> there and type this code:</span></li></ol>
    <div class="code" aria-label="Code">${esc(s.code || '…')}</div>
    <ol style="counter-reset:n 2"><li><span>Choose there what to copy. Nothing is changed or deleted on the old computer.</span></li></ol>
    <details data-d="cable"><summary>Faster, with a cable</summary><p>Join both computers with a network cable, or with a Thunderbolt or USB4 cable between two USB-C ports. Wait half a minute, then do the same three steps. Use the address above that begins with 169.254 if there is one.</p></details>
    <details data-d="same"><summary>DoodleOS is going onto the same computer?</summary><p>Then use a USB drive: open the app before you install DoodleOS, choose “Onto a USB drive”, and plug the drive in here afterwards. It appears on this page.</p></details>`;

  const running = j => {
    const p = j.all ? Math.min(100, 100 * j.bytes / j.all) : 0, rest = speed() ? (j.all - j.bytes) / speed() : 0;
    return `<h2>${j.state === 'waiting' ? 'The connection broke' : j.state === 'finishing' ? 'Almost done…' : `Copying from ${esc(j.info.name)}`}</h2>
    <div class="meter" role="progressbar" aria-valuenow="${Math.round(p)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${p}%"></i></div>
    <div class="row"><span>${fmtBytes(j.bytes)} of ${fmtBytes(j.all)}</span><span class="grow"></span><span class="muted">${j.state === 'running' && rest ? left(rest) : ''}</span></div>
    <div class="now">${j.state === 'waiting' ? 'It goes on by itself where it stopped, as soon as both computers see each other again.' : esc(j.now.replace(/^@[^/]+\//, ''))}</div>
    <div class="row"><span class="muted small grow">${many(j.files, 'file')} of ${j.total.toLocaleString()}. You can use this computer meanwhile.</span><button class="btn" data-do="stop">Stop</button></div>`;
  };

  const result = j => {
    const r = j.result || {}, b = r.bookmarks, l = r.look || {}, a = r.apps || { get: [], here: [], other: 0 }, get = a.get.filter(x => !off.has(x.id));
    const looks = [l.wallpaper && 'your wallpaper', l.dark && 'the dark look', l.scroll && 'the way you scroll'].filter(Boolean).join(', ').replace(/, ([^,]*)$/, ' and $1');
    return `<div class="row"><span class="ok">${ic('check')}</span><span><h2>Your things are here</h2><span class="muted">${many(j.files - j.lost, 'file')}, ${fmtBytes(j.bytes)} from ${esc(j.info.name)}</span></span></div>
    <div class="group">${item('Files', 'In the same folders as before: Documents, Pictures, Music and so on.', '<button class="btn" data-files>Open Files</button>')}
      ${b ? item('Bookmarks', b.wait ? `${many(b.found, 'bookmark')} wait until Chromium is closed. Then they go in by themselves.` : b.added ? `${many(b.added, 'bookmark')} are in Chromium now.` : 'They were in Chromium already.') : ''}
      ${looks ? item('Look', `This computer now has ${looks}.`) : ''}</div>
    ${j.lost ? `<details data-d="miss"><summary>${many(j.lost, 'file')} couldn’t be copied</summary><div class="miss">${j.missed.map(m => `<div>${esc(m.p)} <span class="muted">· ${esc(m.why)}</span></div>`).join('')}</div></details>` : ''}
    ${a.get.length ? `<div><div class="gtitle">Your apps</div><div class="group">${a.get.map(x => item(esc(x.name), x.for && x.for !== x.name ? `for ${esc(x.for)}` : '', asked.has(x.id) ? `<span class="muted small">${{ done: 'Installed', error: 'Didn’t work. Try it in the App Store', running: 'Installing…' }[jobs[x.id]] || 'Waiting…'}</span>` : `<input type="checkbox" class="switch" data-app="${esc(x.id)}" ${off.has(x.id) ? '' : 'checked'} aria-label="${esc(x.name)}">`)).join('')}</div>
      <div class="row" style="margin-top:10px"><span class="muted small grow">${a.other ? `${many(a.other, 'other app')} aren’t in this list. Look in the App Store, or open their Windows version here.` : ''}</span>${get.some(x => !asked.has(x.id)) ? `<button class="btn primary" data-apps>Install ${many(get.filter(x => !asked.has(x.id)).length, 'app')}</button>` : ''}</div></div>` : ''}
    <p class="muted small">Passwords can’t be copied: the old browser keeps them locked. Export them there as a file and open it in Passwords, then delete the file.</p>
    <div class="row"><span class="grow"></span><button class="btn" data-do="again">Copy from another computer</button></div>`;
  };

  // how fast it goes, over the last half minute
  const seen = [];
  const speed = () => { const a = seen[0], b = seen[seen.length - 1]; return a && b.t - a.t > 3000 ? Math.max(0, 1000 * (b.n - a.n) / (b.t - a.t)) : 0; };

  function draw() {
    if (dead || !s) return;
    const j = s.job, st = j?.state;
    box.innerHTML = `<div class="mv">${st === 'done' ? result(j) : ['running', 'waiting', 'finishing'].includes(st) ? running(j)
      : st === 'chosen' ? `<h2>Connected to ${esc(j.info.name)}</h2><p class="muted">${esc(j.info.os === 'mac' ? 'macOS ' + j.info.version : j.info.version || OS[j.info.os])}. Now choose there what to copy.</p><div class="row"><span class="spin"></span><span class="muted">Waiting for your choice on the other computer…</span><span class="grow"></span><button class="btn" data-do="stop">Cancel</button></div>`
      : st === 'failed' ? `<h2>It stopped</h2><p>${esc(WHY[j.why] || j.why)}</p><p class="muted">${j.files ? `${many(j.files, 'file')} arrived and stay here. Doing it again only copies the rest.` : 'Nothing was copied.'}</p><div class="row"><button class="btn primary" data-do="again">Try again</button></div>`
      : s.open ? waiting() : err ? '' : '<div class="row"><span class="spin"></span><span class="muted">Getting ready. Your password may be needed, to let the old computer through the firewall for today.</span></div>'}<p class="err">${esc(err)}</p>${err && !s.open ? '<div class="row"><button class="btn primary" data-open>Try again</button></div>' : ''}</div>`;
    for (const d of box.querySelectorAll('details')) { d.open = openWhat.has(d.dataset.d); d.ontoggle = () => openWhat[d.open ? 'add' : 'delete'](d.dataset.d); }
  }
  let drawn = '';
  function take(v) {
    s = v;
    const j = v.job;
    if (j?.state === 'running') { const t = Date.now(); if (seen.length && j.bytes < seen[seen.length - 1].n) seen.length = 0; seen.push({ t, n: j.bytes }); while (seen.length > 2 && t - seen[0].t > 30000) seen.shift(); } else seen.length = 0;
    const key = JSON.stringify(v);
    if (key !== drawn) { drawn = key; draw(); }
    changed(v);
  }
  const bad = e => { err = e.message; draw(); };
  const load = () => api('mover').then(take).catch(() => {});
  const start = () => { err = ''; s ||= { open: false, drives: [], job: null }; draw(); return api('mover/open', {}).then(v => { take(v); opened(); }).catch(bad); };
  box.addEventListener('click', e => {
    const t = e.target.closest('button'); if (!t) return;
    err = '';
    if (t.dataset.do) { if (t.dataset.do === 'again') { asked = new Set(); off = new Set(); } api('mover/act', { do: t.dataset.do }).then(v => { take(v); if (!v.open) start(); }).catch(bad); }
    if (t.dataset.drive) { t.disabled = true; api('mover/act', { do: 'drive', path: s.drives[+t.dataset.drive].path }).then(take).catch(bad); }
    if ('open' in t.dataset) start();
    if ('files' in t.dataset) api('act', { act: { type: 'launch', id: 'org.gnome.Nautilus.desktop' } }).catch(bad);
    if ('apps' in t.dataset) install(s.job.result.apps.get.filter(x => !off.has(x.id) && !asked.has(x.id)));
  });
  box.addEventListener('change', e => { const a = e.target.dataset.app; if (a) { off[e.target.checked ? 'delete' : 'add'](a); draw(); } });
  // One after the other: they share parts, and the first one brings them.
  async function install(l) {
    l.forEach(x => asked.add(x.id)); draw();
    for (const x of l) {
      jobs[x.id] = 'running'; draw();
      try {
        await api('store/install', { id: x.id });
        while (jobs[x.id] === 'running') await new Promise(r => setTimeout(r, 1000));
      } catch { jobs[x.id] = 'error'; }
      draw();
    }
  }
  on('store', d => { const j = d.job || d, id = d.id || j.id; if (id && asked.has(id) && ['done', 'error'].includes(j.state)) { jobs[id] = j.state; draw(); } });
  on('mover', load);
  const tick = setInterval(load, 4000);                      // this also tells the service that somebody is still looking
  start();
  return { stop() { dead = true; clearInterval(tick); if (!['running', 'waiting', 'finishing', 'chosen'].includes(s?.job?.state)) api('mover/close', {}).catch(() => {}); }, state: () => s };
}
