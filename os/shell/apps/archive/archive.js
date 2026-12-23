// Archives: what's inside a .tar.gz (and other tar files), taking the files out safely, and the .tar.gz that
// Files › Scripts › Compress to a .tar.gz file just made. The address after # is the file, or "job:<id>" while one is being made.
// services/doodled/archive.py does the work.
import { $, api, ic, esc, fmtBytes, followLook, host, tile } from '../../ui/kit.js';
followLook();
let D = null, made = null, poll = 0;
const main = () => $('#main');
const num = n => Number(n || 0).toLocaleString();
const plural = (n, one, many = one + 's') => `${num(n)} ${n === 1 ? one : many}`;
const icon = (size = 56) => `<span class="appic" style="width:${size}px;height:${size}px;display:inline-block">${tile('doodle-archive')}</span>`;
const kindOf = name => (/\.(tar\.gz|tgz)$/i.test(name) ? '.tar.gz' : /\.(tar\.xz|txz)$/i.test(name) ? '.tar.xz' : /\.(tar\.bz2|tbz2?)$/i.test(name) ? '.tar.bz2' : '.tar');
const title = t => { document.title = t; host({ type: 'ready', title: t }); };   // the bar keeps saying Archives: the name is right below
const fail = (h, t) => { $('#baracts').innerHTML = ''; main().innerHTML = `<div class="start">${ic('info')}<h2>${esc(h)}</h2><p>${esc(t)}</p><button class="btn" data-a="home">See other archives</button></div>`; };

async function start() {
  title('Archives'); D = null; $('#baracts').innerHTML = '';
  main().innerHTML = `<div class="start">${icon(64)}<h2>Archives</h2>
    <p>Double-click a <b>.tar.gz</b> in Files and it opens here: you see what’s in it before anything happens, and taking the files out is one click.</p>
    <p>To make one, select files or folders in Files, right-click, then <b>Scripts › Compress to a .tar.gz file</b>. It appears right next to them.</p>
    <div class="recent" id="recent"></div></div>`;
  try {
    const r = (await api('archive')).recent;
    if (r.length) $('#recent').innerHTML = '<h3>Archives on this computer</h3>' + r.map(x => `<button data-open="${esc(x.path)}">${ic('file')}<span>${esc(x.name)}<small>${esc(x.folder)} · ${fmtBytes(x.size)}</small></span></button>`).join('');
  } catch { /* the list is only a shortcut */ }
}

async function open(path) {
  clearTimeout(poll);
  const name = path.split('/').pop();
  title(name); $('#baracts').innerHTML = '';
  main().innerHTML = `<div class="wrapx"><div class="busy"><span class="spin"></span>Looking inside ${esc(name)}…</div></div>`;
  try { D = await api('archive?' + new URLSearchParams({ path })); }
  catch (e) { D = null; return fail('This one can’t be opened', e.message); }
  if (location.hash.slice(1) && decodeURIComponent(location.hash.slice(1)) !== path) return;   // another one was opened meanwhile
  show();
}

function show(state = { at: 'ready' }) {
  const d = D, k = kindOf(d.name);
  $('#baracts').innerHTML = `<button class="btn ghost small" data-a="where">${ic('folder')} Show in Files</button>`;
  const bits = [`In ${esc(d.folder)}`, fmtBytes(d.packed) + (d.complete && d.size > d.packed ? ` · ${fmtBytes(d.size)} once taken out` : ''), plural(d.files, 'file')];
  if (d.folders) bits.push(plural(d.folders, 'folder'));
  const notes = [];
  if (made) notes.push(`<div class="note good">${ic('check')}<div><p><b>Made.</b> ${esc(d.name)} is ready, next to the files it was made from.${made.before > d.packed * 1.1 ? ` It’s ${Math.round(100 - d.packed / made.before * 100)}% smaller than they are.` : ''}</p>
    <p>Send it, upload it or keep it as a backup: whoever gets it double-clicks it to see what’s inside.</p>${made.changed ? '<p class="muted">One of the files was changing while it was packed. It’s in, as it was at that moment.</p>' : ''}</div></div>`);
  else notes.push(`<div class="note what">${ic('help')}<div><p><b>What’s a ${k} file?</b> Lots of files and folders packed into one${k === '.tar' ? '' : ' and squeezed smaller'}, like a .zip. Nothing in it can run or change anything until you take the files out.</p></div></div>`);
  const prog = d.programs?.[0];
  if (d.build?.length) notes.push(`<div class="note">${ic('code')}<div><p><b>This is source code</b>: the recipe for a program, not a program that’s ready to start. It has to be built first${d.readme ? '; the read-me below usually says how' : ''}.</p><p class="muted">Looking for the app itself? Check the App Store first: apps from there are ready to go and keep themselves up to date.</p></div></div>`);
  else if (prog) notes.push(`<div class="note">${ic('apps')}<div><p><b>There’s a program inside:</b> ${esc(prog.split('/').pop())}. Take the files out, then double-click <b>${esc(prog.split('/').pop())}</b> in the new folder to start it. DoodleOS checks programs from the internet before they run.</p><p class="muted">Tip: if this app is in the App Store, get it there instead. It keeps itself up to date and you can remove it in one click.</p></div></div>`);
  if (d.unsafe_count) notes.push(`<div class="note warn">${ic('shield')}<div><p><b>${plural(d.unsafe_count, 'item')} will be left out.</b> ${d.unsafe_count === 1 ? 'It' : 'They'} would have landed outside the new folder, or ${d.unsafe_count === 1 ? 'is a special device file' : 'are special device files'}. Normal archives don’t have this, so be careful with this one. Everything else comes out safely.</p>
    <details><summary class="muted">Show what’s left out</summary><p class="muted" style="font-size:12px;overflow-wrap:anywhere">${d.unsafe.map(esc).join('<br>')}</p></details></div></div>`);
  if (d.broken) notes.push(`<div class="note warn">${ic('info')}<div><p><b>This archive is damaged.</b> It’s cut off or broken part-way, maybe the download didn’t finish. Downloading it again usually fixes that.</p></div></div>`);
  else if (!d.complete) notes.push(`<div class="note">${ic('clock')}<div><p>It’s a big one, so only the start is listed here. Taking the files out still takes everything.</p></div></div>`);

  let go;
  if (state.at === 'working') go = `<div class="busy"><span class="spin"></span><span>Taking the files out… <span class="muted" id="secs"></span></span></div>`;
  else if (state.at === 'done') {
    const r = state.r, rel = prog && (d.tops.length === 1 && d.tops[0].dir ? prog.split('/').slice(1).join('/') : prog);
    go = `<div class="note good">${ic('check')}<div><p><b>Done.</b> ${plural(r.files, 'file')} ${r.files === 1 ? 'is' : 'are'} now in <b>${esc(r.shown)}</b>.${r.skipped ? ` ${plural(r.skipped, 'item')} ${r.skipped === 1 ? 'was' : 'were'} left out, as said above.` : ''}</p>
      <div class="acts"><button class="btn primary" data-a="folder" data-p="${esc(r.folder)}">${ic('folder')} Open the folder</button>${rel && !d.build?.length ? `<button class="btn" data-a="pick" data-p="${esc(r.folder + '/' + rel)}">Show ${esc(rel.split('/').pop())}</button>` : ''}</div></div></div>`;
  } else go = `${state.error ? `<div class="note warn">${ic('info')}<div><p>${esc(state.error)}</p></div></div>` : ''}<div class="go"><button class="btn primary" data-a="extract"${d.files + d.folders ? '' : ' disabled'}>Take the files out</button>
    <span class="muted">They go into a new folder: <b>${esc(d.into)}</b>${d.elsewhere ? ' (the archive’s own folder can’t be written to)' : ''}. The archive itself stays as it is.</span></div>`;

  const readme = d.readme ? `<details class="readme"${d.build?.length || prog ? ' open' : ''}><summary>Read me: ${esc(d.readme.name.split('/').pop())}</summary><pre>${esc(d.readme.text)}${d.readme.more ? '\n…' : ''}</pre></details>` : '';
  const shown = d.entries.length, rest = d.count - d.unsafe_count - shown;
  main().innerHTML = `<div class="wrapx">
    <div class="head">${icon()}<div><h2>${esc(d.name)}</h2><p>${bits.join(' · ')}</p></div></div>
    ${notes.join('')}<div id="go">${go}</div>${readme}
    <div class="listhead"><h3>What’s inside</h3>${shown > 12 ? '<input class="field" id="find" type="search" placeholder="Find a file" aria-label="Find a file">' : ''}</div>
    <div class="list" id="list">${rows('')}</div>${rest > 0 ? `<div class="more">…and ${plural(rest, 'more item')}${d.complete ? '' : ' (at least)'}.</div>` : ''}
  </div>`;
}

function rows(q) {
  const l = D.entries.filter(e => !q || e.name.toLowerCase().includes(q)).slice(0, 1500);
  if (!l.length) return `<div class="row2"><span class="n muted">${q ? 'Nothing with that name.' : 'It’s empty.'}</span></div>`;
  return l.map(e => `<div class="row2">${ic(e.dir ? 'folder' : 'file')}<span class="n">${esc(e.name.replace(/\/$/, ''))}${e.link ? ` <i>→ ${esc(e.link)}</i>` : ''}</span><span class="s">${e.size == null ? '' : fmtBytes(e.size)}</span></div>`).join('');
}

async function extract() {
  const path = D.path; show({ at: 'working' });
  let j;
  try { j = (await api('archive', { action: 'extract', path })).job; } catch (e) { return show({ at: 'ready', error: e.message }); }
  const tick = async () => {
    if (!D || D.path !== path) return;
    let r;
    try { r = await api('archive/job?' + new URLSearchParams({ id: j })); } catch (e) { return show({ at: 'ready', error: e.message }); }
    if (r.state === 'working') { const s = $('#secs'); if (s && r.seconds > 2) s.textContent = `${r.seconds} s`; poll = setTimeout(tick, 600); return; }
    if (r.state === 'failed') return show({ at: 'ready', error: r.error });
    show({ at: 'done', r });
  };
  poll = setTimeout(tick, 300);
}

// "job:<id>": Files › Compress to a .tar.gz file is making one right now
async function making(id) {
  title('Archives'); $('#baracts').innerHTML = ''; D = null;
  const tick = async () => {
    let r;
    try { r = await api('archive/job?' + new URLSearchParams({ id })); } catch (e) { return fail('Nothing is being made', e.message); }
    if (r.state === 'working') {
      title(r.text.replace(/^Making /, ''));
      main().innerHTML = `<div class="start">${icon(64)}<div class="busy"><span class="spin"></span><span>${esc(r.text)}…${r.seconds > 2 ? ` <span class="muted">${r.seconds} s</span>` : ''}</span></div><p>It goes right next to the files you picked. You can close this window: it carries on.</p></div>`;
      poll = setTimeout(tick, 600); return;
    }
    if (r.state === 'failed') return fail('The .tar.gz couldn’t be made', r.error);
    made = r; history.replaceState(null, '', '#' + encodeURIComponent(r.path)); open(r.path);
  };
  tick();
}

document.addEventListener('click', async e => {
  const b = e.target.closest('[data-a],[data-open]'); if (!b) return;
  if (b.dataset.open) { location.hash = encodeURIComponent(b.dataset.open); return; }
  const a = b.dataset.a;
  try {
    if (a === 'extract') extract();
    else if (a === 'home') location.hash = '';
    else if (a === 'where') await api('archive', { action: 'show', path: D.path });
    else if (a === 'pick') await api('archive', { action: 'show', path: b.dataset.p });
    else if (a === 'folder') await api('act', { act: { type: 'open', path: b.dataset.p } });
  } catch (x) { const t = Object.assign(document.createElement('div'), { className: 'toast', textContent: x.message }); document.body.append(t); setTimeout(() => t.remove(), 4500); }
});
document.addEventListener('input', e => { if (e.target.id === 'find') $('#list').innerHTML = rows(e.target.value.trim().toLowerCase()); });

const go = () => {
  clearTimeout(poll);
  let h = location.hash.slice(1); try { h = decodeURIComponent(h); } catch { /* a % that's part of the name */ }
  if (h.startsWith('job:')) return making(h.slice(4));
  if (!h) { made = null; return start(); }
  if (!made || made.path !== h) made = null;
  open(h);
};
addEventListener('hashchange', go); go();
