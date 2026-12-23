// Settings panes of DoodleOS 2.0, second round: the look of things, windows, files and devices.
import { $, $$, api, on, ic, esc, fmtBytes, appIcon, upload } from '../../ui/kit.js';
import { define } from './more.js';

const intro = t => `<p class="muted" style="margin:-8px 4px 14px">${t}</p>`;
const val = id => $('#' + id)?.value ?? '';
const go = (path, b, { err, show }) => api(path, b).then(() => show(true)).catch(err);

// ---------------------------------------------------------------- Wallpaper Slideshow
const nice = p => p ? p.replace(/^.*?\/(Pictures)/, '$1').split('/').join(' › ') : '';
define('slideshow', {
  title: 'Wallpaper Slideshow', icon: 'image', after: 'look', keys: 'wallpaper slideshow change background pictures folder shuffle',
  load: () => api('sys/slideshow'),
  draw: (d, { row, sw, sel, group }) => intro('Your own pictures as the wallpaper, a new one every so often.') +
    (d.folders.length || d.folder ? group('', row('Change the wallpaper by itself', d.on ? `${d.count} picture${d.count === 1 ? '' : 's'} in the folder` : '', sw('ss_on', d.on))) +
      group('Pictures', row('Folder', 'Any folder inside Pictures', sel('ss_folder', [...new Set([...(d.folder ? [d.folder] : []), ...d.folders])].map(f => [f, nice(f)]), d.folder || d.folders[0])) +
        row('New picture', '', sel('ss_every', [['5min', 'Every 5 minutes'], ['30min', 'Every 30 minutes'], ['hour', 'Every hour'], ['day', 'Every day'], ['login', 'When I log in']], d.every)) +
        row('Mix them up', 'Each picture comes up once before any comes back', sw('ss_shuffle', d.shuffle)) +
        (d.on ? row('Seen enough of this one?', '', '<button class="btn" data-k="ss_next">Next picture</button>') : ''))
    : group('', row('No pictures yet', 'Put some in your Pictures folder, or make a folder “Wallpapers” there. Then come back.', '<button class="btn" data-k="ss_files">Open Pictures</button>'))),
  act: ({ sys, err, show, data }) => ({ ss_on: v => sys('slideshow', '', { on: v }), ss_folder: v => sys('slideshow', '', { folder: v }), ss_every: v => sys('slideshow', '', { every: v }), ss_shuffle: v => sys('slideshow', '', { shuffle: v }),
    ss_next: () => go('slideshow/next', {}, { err, show }), ss_files: () => api('open', { path: data().pictures }).catch(err) }),
});

// ---------------------------------------------------------------- Fonts
let ftext = '', ffind = '', fonly = 'all', fopen = null;
const SAMPLE = 'The lazy dog naps in the yellow sun 0123';
define('fonts', {
  title: 'Fonts', icon: 'file', after: 'slideshow', keys: 'fonts install font typeface ttf otf woff remove preview',
  load: () => api('sys/fonts'),
  draw: (d, { row, seg, group }) => {
    const l = d.fonts.filter(f => (fonly === 'all' || (fonly === 'mine' ? f.mine : f.mono)) && (!ffind || f.name.toLowerCase().includes(ffind.toLowerCase())));
    return group('', `<div class="item"><span class="lbl">Add fonts<small>Files that end in .ttf or .otf, or a .zip with fonts in it. You can also drop them here.</small></span><label class="btn primary" tabindex="0">Choose files…<input type="file" hidden multiple accept=".ttf,.otf,.ttc,.woff,.woff2,.zip" data-k="fo_add"></label></div>`) +
      group('', `<div class="item" style="gap:8px;flex-wrap:wrap"><input class="field sm" style="flex:1" placeholder="Find a font" data-live="find" value="${esc(ffind)}" aria-label="Find a font"><input class="field sm" style="flex:1.4" placeholder="Type something to see it" data-live="text" value="${esc(ftext)}" aria-label="Text to show">${seg('fo_only', [['all', 'All'], ['mine', 'Added by me'], ['mono', 'For code']], fonly)}</div>`) +
      `<div class="group" id="fontlist">${fontList(l, row)}</div>` + `<p class="muted small" style="margin:12px 4px">${d.fonts.length} fonts. Apps that are open see a new font the next time they start.</p>`;
  },
  act: ({ sys, err, show, data, render }) => ({
    fo_only: v => { fonly = v; render(); }, fo_open: n => { fopen = fopen === n ? null : n; render(); },
    fo_add: (_v, el) => addFonts([...el.files], err, show), fo_del: n => { if (confirm(`Remove the font “${n}”?`)) sys('fonts', 'remove', { name: n }); } }),
  live: [],
});
const fontList = (l, row) => l.length ? l.slice(0, 150).map(f => `<div class="item col"><div class="row"><span class="lbl">${esc(f.name)}<small>${f.styles > 1 ? `${f.styles} styles` : '1 style'}${f.mono ? ' · every letter is equally wide' : ''}${f.mine ? ' · added by you' : ''}</small></span><span class="grow"></span>${f.mine ? `<button class="btn ghost" data-k="fo_del" data-v="${esc(f.name)}" aria-label="Remove ${esc(f.name)}">${ic('trash')}</button>` : ''}</div>
  <div class="fsample" style="font-family:'${esc(f.name.replace(/['\\]/g, ''))}'">${esc(ftext || SAMPLE)}</div></div>`).join('') + (l.length > 150 ? `<div class="item muted">${l.length - 150} more. Type a name to find one.</div>` : '') : row('No fonts here', fonly === 'mine' ? 'Fonts you add show up here.' : 'Try another name.');
async function addFonts(files, err, show) {
  const got = [];
  for (const f of files) try { got.push(...(await upload('fonts', f)).added); } catch (e) { err(e); }
  if (got.length) { fonly = 'mine'; await show(true); }
}
document.addEventListener('input', async e => {
  if (!e.target.dataset?.live) return;
  if (e.target.dataset.live === 'find') ffind = e.target.value; else ftext = e.target.value;
  clearTimeout(addFonts.t);
  addFonts.t = setTimeout(async () => {
    if (e.target.dataset.live === 'text') return $$('.fsample').forEach(x => { x.textContent = ftext || SAMPLE; });
    addFonts.all ||= (await api('sys/fonts')).fonts;
    const l = addFonts.all.filter(f => (fonly === 'all' || (fonly === 'mine' ? f.mine : f.mono)) && f.name.toLowerCase().includes(ffind.toLowerCase()));
    if ($('#fontlist')) $('#fontlist').innerHTML = fontList(l, (a, b) => `<div class="item"><span class="lbl">${a}<small>${b}</small></span></div>`);
  }, 120);
});
on('sys', d => { if (d.section === 'fonts') addFonts.all = null; });
document.addEventListener('dragover', e => { if (location.hash === '#fonts') e.preventDefault(); });
document.addEventListener('drop', e => { if (location.hash !== '#fonts' || !e.dataTransfer.files.length) return; e.preventDefault(); addFonts([...e.dataTransfer.files], x => alert(x.message), async () => { location.hash = '#look'; setTimeout(() => { location.hash = '#fonts'; }, 60); }); });

// ---------------------------------------------------------------- Window Rules & Corners
let ruleApp = null;
const CORNER = { tl: 'Top left', tr: 'Top right', bl: 'Bottom left', br: 'Bottom right' };
define('rules', {
  title: 'Window Rules & Corners', icon: 'area', after: 'windows', keys: 'window rules open always on top workspace maximized hot corners screen corner snap assist',
  load: () => api('sys/rules'),
  draw: (d, { row, sw, sel, group }) => {
    const spaces = [[0, 'Where I am'], ...Array.from({ length: d.workspaces || 4 }, (_, i) => [i + 1, d.names?.[i] || `Workspace ${i + 1}`])];
    const one = r => { const a = d.apps.find(x => x.id === r.app) || { id: r.app, name: r.name, icon: '' }, open = ruleApp === r.app;
      const says = [r.ws ? `on ${esc(spaces.find(s => s[0] === r.ws)?.[1] || 'workspace ' + r.ws)}` : '', r.place ? (d.places.find(p => p[0] === r.place)?.[1] || '').toLowerCase() : '', r.top ? 'always on top' : '', r.all && !r.top ? 'on every workspace' : '', r.bar ? '' : 'without a title bar'].filter(Boolean).join(', ');
      return `<div class="item"><span class="aico">${appIcon(a, 30)}</span><span class="lbl">${esc(r.name || a.name)}<small>${says ? `Opens ${says}` : 'Nothing set yet'}</small></span><button class="btn ghost small" data-k="ru_open" data-v="${esc(r.app)}" aria-expanded="${open}">${open ? 'Done' : 'Change'}</button><button class="btn ghost" data-k="ru_del" data-v="${esc(r.app)}" aria-label="Remove this rule">${ic('trash')}</button></div>` +
        (open ? row('Opens on', '', sel('ru_ws', spaces, r.ws)) + row('Place', '', sel('ru_place', d.places, r.place)) + row('Always on top', 'Stays above the other windows, on every workspace', sw('ru_top', r.top)) + (r.top ? '' : row('On every workspace', '', sw('ru_all', r.all))) + row('Title bar', '', sw('ru_bar', r.bar)) : ''); };
    const left = d.apps.filter(a => !d.rules.some(r => r.app === a.id));
    return group('When an app opens', (d.rules.map(one).join('') || row('No rules yet', 'For example: music always on workspace 3, the calculator always on top')) +
        `<div class="item"><span class="lbl">Add a rule for</span>${sel('ru_add', [['', 'Choose an app…'], ...left.map(a => [a.id, a.name])], '')}</div>`) +
      `<p class="muted small" style="margin:8px 4px 14px">Rules count for windows that open from now on.</p>` +
      group('Corners of the screen', Object.entries(CORNER).map(([k, t]) => row(t, '', sel('ru_c:' + k, d.corner_does, d.corners[k]))).join('')) +
      `<p class="muted small" style="margin:8px 4px 14px">Push the pointer into a corner and leave it there for a moment. It does nothing while something fills the whole screen.</p>` +
      group('Snapping', row('Offer the other half', 'After you snap a window, your other windows show up to fill the space beside it', sw('ru_assist', d.assist)));
  },
  act: ({ sys, render, data }) => {
    const set = v => { const r = data().rules.find(x => x.app === ruleApp); return r && sys('rules', 'save', { ...r, ...v }); };
    return { ru_open: a => { ruleApp = ruleApp === a ? null : a; render(); }, ru_del: a => sys('rules', 'remove', { app: a }), ru_add: a => { if (a) { ruleApp = a; sys('rules', 'save', { app: a }); } },
      ru_ws: v => set({ ws: +v }), ru_place: v => set({ place: v }), ru_top: v => set({ top: v }), ru_all: v => set({ all: v }), ru_bar: v => set({ bar: v }), ru_assist: v => sys('rules', 'assist', { on: v }),
      '*': (v, _e, k) => k.startsWith('ru_c:') && sys('rules', 'corner', { corner: k.slice(5), does: v }) };
  },
});

// ---------------------------------------------------------------- Smart Folders
let edit = null, tried = null;
const KINDS = { any: 'Any file', documents: 'Documents', pictures: 'Pictures', videos: 'Videos', music: 'Music', sheets: 'Tables', slides: 'Presentations', archives: 'Archives (.zip…)', code: 'Code' };
const AGES = { any: 'Any time', today: 'Today', week: 'The last 7 days', month: 'The last month', year: 'The last year' };
const rule = () => ({ name: val('sm-name').trim(), kind: val('sm-kind'), age: val('sm-age'), words: val('sm-words'), inside: val('sm-inside'), bigger: +val('sm-bigger') || 0, where: val('sm-where') });
const pick = (id, opts, cur) => `<select class="field" id="${id}">${opts.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(cur) ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
define('smart', {
  title: 'Smart Folders', icon: 'folder', after: 'files', keys: 'smart folders automatic rules files collect filter saved search',
  load: () => api('sys/smart'),
  draw: (d, { row, group }) => {
    const f = edit;
    const form = f ? group(f.id ? 'Change' : 'New smart folder',
      row('Name', '', `<input class="field sm" id="sm-name" maxlength="60" value="${esc(f.name || '')}" placeholder="Big videos">`) + row('What', '', pick('sm-kind', d.kinds.map(k => [k, KINDS[k] || k]), f.kind || 'any')) +
      row('Changed', '', pick('sm-age', d.ages.map(k => [k, AGES[k] || k]), f.age || 'any')) + row('The name has', 'Words, in any order', `<input class="field sm" id="sm-words" maxlength="100" value="${esc(f.words || '')}" placeholder="invoice">`) +
      row('The text has', d.inside ? 'Looks inside documents and pictures, like File Search' : 'Turn on File Search to look inside files', `<input class="field sm" id="sm-inside" maxlength="100" value="${esc(f.inside || '')}" ${d.inside ? '' : 'disabled'}>`) +
      row('Bigger than', '', `<input class="field sm" style="min-width:0;width:90px" type="number" min="0" id="sm-bigger" value="${f.bigger || ''}" placeholder="0"> <span class="muted">MB</span>`) +
      row('Only in', '', pick('sm-where', [['', 'All my files'], ...d.places.map(p => [p, p])], f.where || '')) +
      (tried ? `<div class="item"><span class="lbl">${tried.count === 2000 ? '2,000 or more' : tried.count} file${tried.count === 1 ? '' : 's'} fit${tried.count === 1 ? 's' : ''}<small>${tried.some.map(esc).join(' · ')}</small></span></div>` : '') +
      `<div class="item"><span class="grow"></span><button class="btn ghost" data-k="sm_cancel">Cancel</button><button class="btn" data-k="sm_test">Try it</button><button class="btn primary" data-k="sm_save">${f.id ? 'Save' : 'Make the folder'}</button></div>`) : '';
    return intro('Folders that fill themselves. The files stay where they are; the folder only points to them, so throwing a smart folder away never deletes a file.') + form +
      group('', d.folders.map(x => `<div class="item"><span class="sq2">${ic('folder')}</span><span class="lbl">${esc(x.name)}<small>${[KINDS[x.kind], x.age !== 'any' ? AGES[x.age].toLowerCase() : '', x.words ? `“${esc(x.words)}” in the name` : '', x.inside ? `“${esc(x.inside)}” inside` : '', x.bigger ? `over ${x.bigger} MB` : '', x.where ? `in ${esc(x.where)}` : ''].filter(Boolean).join(' · ')}${x.count != null ? ` · ${x.count} files` : ''}</small></span>
        <button class="btn small" data-k="sm_show" data-v="${esc(x.name)}">Open</button><button class="btn ghost small" data-k="sm_edit" data-v="${x.id}">Change</button><button class="btn ghost" data-k="sm_del" data-v="${x.id}" aria-label="Remove ${esc(x.name)}">${ic('trash')}</button></div>`).join('') +
        (f ? '' : row(d.folders.length ? '' : 'No smart folders yet', d.folders.length ? '' : 'Try “Pictures from the last 7 days” or “PDFs with invoice in the name”', '<button class="btn primary" data-k="sm_new">New smart folder</button>')));
  },
  act: ({ sys, err, render, data }) => ({
    sm_new: () => { edit = {}; tried = null; render(true); $('#sm-name')?.focus(); }, sm_cancel: () => { edit = null; render(true); }, sm_edit: id => { edit = { ...data().folders.find(f => f.id === id) }; tried = null; render(true); },
    sm_test: () => { const r = rule(); edit = { ...edit, ...r }; api('sys/smart', { action: 'test', ...r }).then(x => { tried = x; render(true); }).catch(err); },
    sm_save: () => { const r = { ...edit, ...rule() }; api('sys/smart', { action: 'save', ...r }).then(x => { edit = null; tried = null; Object.assign(data(), x); render(true); }).catch(e => { edit = r; err(e); }); },
    sm_del: id => sys('smart', 'remove', { id }), sm_show: n => api('open', { path: data().path + '/' + n }).catch(err) }),
});

// ---------------------------------------------------------------- Nearby Share
define('nearby', {
  title: 'Nearby Share', icon: 'screenshot', after: 'phone', keys: 'nearby share send files another computer airdrop quick share',
  load: () => api('sys/nearby'),
  draw: (d, { row, sw, group }) => intro('Send files, folders and text to another DoodleOS computer on the same Wi-Fi. Nothing goes over the internet, and everything is encrypted.') +
    group('', row('Let this computer receive', d.on ? (d.working ? `Others see it as “${esc(d.name)}”. You’re asked before anything is saved.` : 'Starting…') : 'Off: nobody nearby sees this computer. You can still send.', sw('nb_on', d.on))) +
    group('Send', row('Choose files or write a text', 'Also in Control Center, and with a right click in Files', '<button class="btn primary" data-k="nb_send">Send…</button>')) +
    (d.jobs.length ? group('Just now', d.jobs.slice(-8).reverse().map(j => row(esc(j.what || 'Files'), `${j.out ? 'To' : 'From'} ${esc(j.who || '')}${j.state === 'error' ? ' · ' + esc(j.error || 'It didn’t work') : j.state === 'done' ? ' · Done' : ''}`, j.state === 'busy' && j.size ? `<span class="meter" style="width:120px"><i style="width:${Math.round(100 * j.done / j.size)}%"></i></span>` : '')).join('')) : '') +
    `<p class="muted small" style="margin:12px 4px">Both computers show the same four digits first. If they’re different, somebody is in between: say no.</p>`,
  act: ({ sys, err }) => ({ nb_on: v => sys('nearby', 'switch', { on: v }), nb_send: () => api('shell', { cmd: 'nearby' }).catch(err) }),
  live: ['nearby'],
});

// ---------------------------------------------------------------- Camera
let painter = 0;
const BACK = [['none', 'As it is'], ['blur', 'Blur'], ['strong', 'Strong blur'], ['dark', 'Dark'], ['light', 'Light'], ['yellow', 'Yellow'], ['green', 'Green']];
function paint() {
  clearTimeout(painter);
  const c = $('#cam'); if (!c) return;
  fetch('/api/camera/picture').then(r => r.arrayBuffer()).then(b => {
    if (b.byteLength === 320 * 180 * 3) { const s = new Uint8Array(b), x = c.getContext('2d'), im = x.createImageData(320, 180); for (let i = 0, j = 0; i < s.length; i += 3, j += 4) { im.data[j] = s[i]; im.data[j + 1] = s[i + 1]; im.data[j + 2] = s[i + 2]; im.data[j + 3] = 255; } x.putImageData(im, 0, 0); c.classList.add('live'); } else c.classList.remove('live');
  }).catch(() => {}).finally(() => { painter = setTimeout(paint, document.hidden ? 1000 : 80); });
}
define('camera', {
  title: 'Camera', icon: 'camera', after: 'input', keys: 'camera webcam blur background effects phone as webcam virtual camera mirror zoom video call',
  load: () => api('sys/camera'),
  draw: (d, { row, sw, sel, seg, rng, group }) => { setTimeout(paint, 0);
    return intro('Makes your webcam or phone look better in video calls. Apps see an extra camera called “Doodle Camera”: choose it there.') +
      group('', row('Doodle Camera', d.error ? esc(d.error) : d.live ? `On · ${d.fps} pictures a second` : d.on ? (d.source === 'phone' ? 'Waiting for the phone' : 'Starting…') : 'Off', sw('ca_on', d.on)) +
        (d.on ? `<div class="item col"><canvas id="cam" width="320" height="180" aria-label="What others see"></canvas></div>` : '')) +
      (d.on && d.source === 'phone' && d.link ? group('Open this on your phone', `<div class="item" style="align-items:flex-start;gap:18px">${d.qr ? `<img class="qr" alt="Code to scan with your phone" src="${esc(d.qr)}">` : ''}<span class="lbl">Scan the code with your phone’s camera<small>The phone has to be on the same Wi-Fi. It warns once that it doesn’t know this computer: choose “Advanced”, then “Continue”. Nothing leaves your network.</small><span class="code" style="font-size:13px;word-break:break-all;display:block">${esc(d.link)}</span></span></div>`) : '') +
      group('Picture from', row('Camera', '', sel('ca_source', [['webcam', 'A webcam'], ['phone', 'My phone'], ['test', 'Test picture']], d.source)) +
        (d.source === 'webcam' ? row('Which one', d.devices.length ? '' : 'No webcam found. Plug one in, or use your phone.', d.devices.length ? sel('ca_dev', [['', 'The first one'], ...d.devices.map(x => [x.id, x.name])], d.device || '') : '') : '')) +
      group('Background', `<div class="chips">${BACK.map(([v, t]) => `<button class="btn${d.background === v ? ' primary' : ''}" data-k="ca_back" data-v="${v}" aria-pressed="${d.background === v}">${t}</button>`).join('')}</div>`) +
      group('Look', row('Colours', '', sel('ca_look', [['none', 'As they are'], ['warm', 'Warm'], ['cool', 'Cool'], ['vivid', 'Vivid'], ['bw', 'Black and white']], d.look)) + row('Zoom', '', rng('ca_zoom', 1, 4, 0.1, d.zoom)) + row('Brightness', '', rng('ca_bright', -100, 100, 5, d.brightness)) + row('Contrast', '', rng('ca_contrast', -100, 100, 5, d.contrast)) +
        row('Mirror', 'Off: writing behind you can be read by others', sw('ca_mirror', d.mirror)) + row('Size', '', seg('ca_size', [['720p', 'Sharp'], ['360p', 'Light on an older computer']], d.size)));
  },
  act: ({ sys, data }) => { const set = v => sys('camera', 'set', v), live = k => v => { clearTimeout(set.t); set.t = setTimeout(() => api('sys/camera', { action: 'set', [k]: +v }), 60); };
    return { ca_on: v => sys('camera', 'switch', { on: v }), ca_source: v => set({ source: v }), ca_dev: v => set({ device: v || null }), ca_back: v => set({ background: v }), ca_look: v => set({ look: v }), ca_zoom: v => set({ zoom: +v }), ca_bright: v => set({ brightness: +v }), ca_contrast: v => set({ contrast: +v }),
      'ca_zoom:live': live('zoom'), 'ca_bright:live': live('brightness'), 'ca_contrast:live': live('contrast'), ca_mirror: v => set({ mirror: v }), ca_size: v => set({ size: v }) }; },
  live: ['camera'],
});

// ---------------------------------------------------------------- Second Screen (services/doodled/screen2.py)
define('screen2', {
  title: 'Second Screen', icon: 'display', after: 'camera', keys: 'second screen tablet phone extra display monitor extend ipad',
  load: () => api('sys/screen2'),
  draw: (d, { row, sw, group }) => intro('A tablet or phone in the same Wi-Fi becomes an extra screen, to the right of this one. Drag windows onto it. Nothing to install there.') +
    group('', row(`${ic('display')} Second Screen`, d.available ? (d.on ? (d.seen ? 'Showing on the tablet' : 'Waiting for the tablet') : 'Off') : 'Needs the newest update (Settings › Software Update)', sw('s2_on', d.on, d.available ? '' : 'disabled'))) +
    (d.error ? `<p class="err">${esc(d.error)}</p>` : '') +
    (d.on && d.link ? group('Open this on the tablet', `<div class="item" style="align-items:flex-start;gap:18px">${d.qr ? `<img class="qr" alt="Code to scan with the tablet" src="${esc(d.qr)}">` : ''}<span class="lbl">Scan the code with the tablet’s camera<small>It warns once that it doesn’t know this computer: choose “Advanced”, then “Continue”. Then tap “Full screen”. The link only works while this is on, and nothing leaves your network.</small><span class="code" style="font-size:13px;word-break:break-all;display:block">${esc(d.link)}</span></span></div>`) +
      group('', row('Where is it?', 'To the right of this screen. Change it in Settings › Displays') + row('Switch it off', 'Windows on it come back here', sw('s2_on', true))) : ''),
  act: ({ sys }) => ({ s2_on: v => sys('screen2', 'switch', { on: v }) }),
  live: ['screen2'],
});

// ---------------------------------------------------------------- One Mouse & Keyboard (services/doodled/reach.py)
define('reach', {
  title: 'One Mouse & Keyboard', icon: 'mouse', after: 'input', keys: 'one mouse keyboard two computers share edge barrier synergy control another computer',
  load: () => api('sys/reach'),
  draw: (d, { row, sw, sel, group }) => intro('Use this mouse and keyboard on another DoodleOS computer next to it: push the pointer off the edge of the screen and it carries on over there. Come back the same way, or press Ctrl + Alt + Esc.') +
    group('This mouse and keyboard', d.out ? row(`${ic('mouse')} Reach ${esc(d.out.name)}`, d.on ? 'Push the pointer off the edge' : 'Off', sw('re_on', d.on)) +
        row('It stands', '', sel('re_edge', [['right', 'To the right of this screen'], ['left', 'To the left of this screen']], d.edge)) +
        row('Forget it', 'You can connect it again with a new code', '<button class="btn ghost" data-k="re_forget_out">Forget</button>')
      : row('Connect another computer', 'On the other one, open this page and choose “Show a code”. Then type the code here', '') +
        `<div class="item"><input class="field" id="re-code" placeholder="The 12-letter code" maxlength="16" autocomplete="off" spellcheck="false"><button class="btn primary" data-k="re_pair">Connect</button></div>`) +
    (d.error ? `<p class="err">${esc(d.error)}</p>` : '') +
    group('Another computer’s mouse here', row('Let another computer reach this one', 'Only computers that were connected with a code', sw('re_allow', d.allow)) +
      (d.code ? row('Type this on the other computer', `Works for ${Math.ceil(d.code_left / 60)} more minutes, once`, `<b class="code" style="font-size:20px;letter-spacing:2px">${esc(d.code.replace(/(.{4})(?=.)/g, '$1 '))}</b>`) : row('Show a code', 'For connecting a computer the first time', '<button class="btn" data-k="re_code">Show a code</button>')) +
      (d.in || []).map(p => row(esc(p.name), 'May reach this computer', `<button class="btn ghost" data-k="re_forget_in" data-v="${esc(p.id)}">Forget</button>`)).join('')) +
    `<p class="muted small" style="margin:12px 4px">Both computers must be in the same network. Everything between them is encrypted, and nothing goes online.</p>`,
  act: ({ sys, err }) => ({ re_on: v => sys('reach', 'set', { on: v }), re_edge: v => sys('reach', 'set', { edge: v }), re_forget_out: () => sys('reach', 'forget_out'),
    re_pair: () => sys('reach', 'pair', { code: $('#re-code').value }), re_allow: v => sys('reach', 'allow', { on: v }), re_code: () => sys('reach', 'show_code'), re_forget_in: id => sys('reach', 'forget_in', { id }) }),
  live: ['reach'],
});
