// The overlay's newer panels: commands (Super + K), notifications (Super + N), emoji (Super + .), translate, Nearby Share,
// copying text from a picture, and the other windows that offer themselves after a snap.
import { $, $$, api, on, ic, esc, appIcon, fmtBytes } from '../ui/kit.js';

export function install(ui) {
  const { open, close, toast, stream, CMDS, onClose } = ui;
  const say = e => toast(e.message || String(e));
  const focus = s => setTimeout(() => $(s)?.focus(), 20);
  const ago = t => { const s = Date.now() / 1000 - t; return s < 60 ? 'just now' : s < 3600 ? `${Math.floor(s / 60)} min` : s < 86400 ? `${Math.floor(s / 3600)} h` : new Date(t * 1000).toLocaleDateString([], { weekday: 'long' }); };
  let APPS = {};
  const loadApps = async () => { if (!Object.keys(APPS).length) (await api('apps?all=1').catch(() => [])).forEach(a => APPS[a.id] = a); };

  // ---------------------------------------------------------------- commands
  let P = [], recent = [], hits = [], sel = 0;
  ui.command = c => {                         // what a command says it does: something in the shell, a request, a page of Settings, or an app
    api('palette/used', { id: c.id }).catch(() => {});
    if (c.shell === 'translate') { close(); return api('writer/open', { translate: true }).catch(say); }
    if (c.shell) { const f = CMDS[c.shell]; if (ui.mode()) close(); return f && f(c.arg); }
    close();
    if (c.post) return api(c.post[0], c.post[1]).catch(say);
    if (c.pane) return api('act', { act: { type: 'settings', pane: c.pane } }).catch(say);
    if (c.act) return api('act', { act: c.act }).catch(say);
  };
  async function palette() {
    const d = await api('palette').catch(say); if (!d) return;
    P = d.commands; recent = d.recent; sel = 0;
    $('#pal').innerHTML = `<div class="q"><span>${ic('apps')}</span><input id="palq" placeholder="What should DoodleOS do?" autocomplete="off" spellcheck="false" aria-label="Commands" role="combobox" aria-expanded="true" aria-controls="pall"></div><div id="pall" role="listbox"></div>
      <div class="hints"><span>↑↓ choose</span><span>Enter do it</span><span class="grow"></span><span>Esc close</span></div>`;
    $('#palq').oninput = () => { sel = 0; drawPal(); };
    open('pal'); drawPal(); focus('#palq');
  }
  function drawPal() {
    const q = $('#palq').value.trim().toLowerCase(), ws = q.split(/\s+/);
    const score = c => { const t = c.title.toLowerCase(); if (t.startsWith(q)) return 0; if (ws.every(w => t.split(/[^\p{L}\p{N}]+/u).some(x => x.startsWith(w)))) return 1; if (t.includes(q)) return 2; const all = `${t} ${c.words} ${c.group}`.toLowerCase(); return ws.every(w => all.includes(w)) ? 3 : 9; };
    if (q) hits = P.map(c => [score(c), c]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0]).map(x => x[1]).slice(0, 40);
    else { const r = recent.map(i => P.find(c => c.id === i)).filter(Boolean).slice(0, 5); hits = [...r.map(c => ({ ...c, group: 'Used lately' })), ...P.filter(c => !r.some(x => x.id === c.id))]; }
    let g = '';
    $('#pall').innerHTML = hits.map((c, i) => `${!q && c.group !== g ? `<div class="grp">${esc(g = c.group)}</div>` : ''}<button class="it${i === sel ? ' sel' : ''}" data-i="${i}" role="option" aria-selected="${i === sel}"><span class="gl">${ic(c.icon)}</span><span class="t"><b>${esc(c.title)}</b>${q ? `<small>${esc(c.group)}</small>` : ''}</span>${c.keys ? `<span class="keys">${esc(c.keys)}</span>` : ''}</button>`).join('')
      || '<p class="muted" style="padding:18px;text-align:center">Nothing like that. Super + Space searches files and the web too.</p>';
  }
  $('#pal').addEventListener('keydown', e => {
    const d = { ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8 }[e.key];
    if (d) { e.preventDefault(); sel = Math.max(0, Math.min(hits.length - 1, sel + d)); $$('#pall .it').forEach((b, i) => { b.classList.toggle('sel', i === sel); b.setAttribute('aria-selected', i === sel); }); $('#pall .sel')?.scrollIntoView({ block: 'nearest' }); }
    if (e.key === 'Enter' && hits[sel]) { e.preventDefault(); ui.command(hits[sel]); }
  });
  $('#pal').addEventListener('click', e => { const b = e.target.closest('[data-i]'); if (b) ui.command(hits[+b.dataset.i]); });
  CMDS.palette = () => (ui.mode() === 'pal' ? close() : palette());

  // ---------------------------------------------------------------- notifications
  let N = { items: [] };
  async function notes(fresh) {
    [N] = await Promise.all([api('notifications').catch(() => N), loadApps()]);
    if (fresh !== true) open('notes');
    const days = {}, key = t => { const d = new Date(t * 1000), n = new Date(); return d.toDateString() === n.toDateString() ? 'Today' : new Date(n - 864e5).toDateString() === d.toDateString() ? 'Yesterday' : d.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' }); };
    N.items.forEach(i => (days[key(i.at)] ||= []).push(i));
    $('#notes').innerHTML = `<div class="row"><h3 class="grow">Notifications</h3>${N.items.length ? '<button class="btn ghost small" data-n="clear">Clear all</button>' : ''}</div>
      <label class="row dnd">${ic(N.dnd ? 'belloff' : 'bell')}<span class="grow">Do Not Disturb</span><input type="checkbox" class="switch" data-n="dnd" ${N.dnd ? 'checked' : ''} aria-label="Do Not Disturb"></label>
      ${N.sharing ? '<p class="small muted" style="margin:8px 4px">Somebody sees your screen, so new ones only show up here.</p>' : ''}
      <div class="nl">${Object.entries(days).map(([d, l]) => `<div class="grp">${esc(d)}</div>${l.map(i => `<div class="ne" data-id="${esc(i.id)}" role="button" tabindex="0"><span class="nic">${i.desktop && APPS[i.desktop] ? appIcon(APPS[i.desktop], 28) : ic('bell')}</span><div class="nt"><small>${esc(i.app)} · ${ago(i.at)}</small><b>${esc(i.title)}</b>${i.body ? `<p>${esc(i.body)}</p>` : ''}</div><button class="mini" data-n="rm" aria-label="Remove">${ic('x')}</button></div>`).join('')}`).join('')
        || `<div class="none">${ic('bell')}<p class="muted">${N.history ? 'Nothing here. What pops up is kept for a week.' : 'The history is off. You can turn it on in Settings › Notifications.'}</p></div>`}</div>`;
  }
  $('#notes').addEventListener('click', async e => {
    const a = e.target.closest('[data-n]')?.dataset.n, id = e.target.closest('.ne')?.dataset.id;
    if (a === 'dnd') return api('sys/notifications', { on: e.target.checked }).then(() => notes(true)).catch(say);
    if (a === 'clear') { await api('notifications', { action: 'clear' }).catch(say); return notes(true); }
    if (a === 'rm') { await api('notifications', { action: 'remove', id }).catch(say); return notes(true); }
    if (id && !String(getSelection())) { close(); api('notifications', { action: 'open', id }).catch(say); }
  });
  $('#notes').addEventListener('keydown', e => { const id = e.target.dataset?.id; if (id && e.key === 'Enter') { close(); api('notifications', { action: 'open', id }); } if (id && e.key === 'Delete') api('notifications', { action: 'remove', id }).then(() => notes(true)); });
  CMDS.notifications = () => (ui.mode() === 'notes' ? close() : notes());
  on('notifications', d => d.unseen && ui.mode() === 'notes' && notes(true));

  // ---------------------------------------------------------------- emoji and symbols
  let E = null, flat = [], S = { recent: [], tone: 0 }, shown = [], es = 0, cat = 0;
  const GI = ['😀', '👋', '🐻', '🍋', '✈️', '⚽', '💡', '❤️', '🏳️', '→'];
  const toned = x => x[3] && S.tone ? [...x[0]].slice(0, 1) + String.fromCodePoint(0x1F3FA + S.tone) + [...x[0]].slice(1).join('').replace(/^️/, '') : x[0];
  async function emoji() {
    if (!E) { E = await fetch('/ui/emoji.json').then(r => r.json()).catch(() => []); flat = E.flatMap(g => g[1]); }
    S = await api('emoji').catch(() => S); es = 0; cat = -1;
    $('#emo').innerHTML = `<div class="row"><input class="field" id="emoq" placeholder="Search: lemon, arrow, euro…" autocomplete="off" spellcheck="false" aria-label="Search emoji"><button class="mini tone" id="emot" title="Skin tone" aria-label="Skin tone">${S.tone ? '👋' + String.fromCodePoint(0x1F3FA + S.tone) : '👋'}</button></div>
      <div class="tabs" role="tablist"><button data-c="-1" class="on" title="Used lately">${ic('clock')}</button>${E.map((g, i) => `<button data-c="${i}" title="${esc(g[0])}">${GI[i] || '•'}</button>`).join('')}</div><div id="emog" role="listbox"></div><div class="hints"><b id="emon"></b><span class="grow"></span><span>Enter types it</span></div>`;
    $('#emoq').oninput = () => { es = 0; drawEmo(); };
    $('#emot').onclick = async () => { S = await api('emoji/settings', { tone: (S.tone + 1) % 6 }).catch(() => S); $('#emot').textContent = S.tone ? '👋' + String.fromCodePoint(0x1F3FA + S.tone) : '👋'; drawEmo(); };
    open('emo'); drawEmo(); focus('#emoq');
  }
  function drawEmo() {
    const q = $('#emoq').value.trim().toLowerCase(), ws = q.split(/\s+/);
    const rank = x => { const t = `${x[1]} ${x[2]}`.split(' '); return x[1] === q ? 0 : ws.every(w => x[1].split(/[ -]/).some(y => y.startsWith(w))) ? 1 : ws.every(w => t.some(y => y.startsWith(w))) ? 2 : 9; };
    const last = S.recent.map(c => flat.find(x => x[0] === c)).filter(Boolean);
    shown = q ? flat.map(x => [rank(x), x]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0]).map(x => x[1]).slice(0, 160) : cat < 0 ? [...last, ...E[0][1].filter(x => !last.includes(x)).slice(0, 72 - last.length)] : E[cat][1];
    $$('#emo .tabs button').forEach(b => b.classList.toggle('on', !q && +b.dataset.c === cat));
    $('#emog').innerHTML = shown.map((x, i) => `<button data-i="${i}" class="${i === es ? 'sel' : ''}" title="${esc(x[1])}" aria-label="${esc(x[1])}">${esc(toned(x))}</button>`).join('') || '<p class="muted" style="grid-column:1/-1;padding:20px;text-align:center">Nothing with that name.</p>';
    $('#emon').textContent = shown[es]?.[1] || '';
  }
  const put = x => { close(); api('emoji', { char: toned(x), base: x[0] }).then(r => r.copied && toast('Copied. Paste it with Ctrl + Shift + V.')).catch(say); };
  $('#emo').addEventListener('keydown', e => {
    if (e.target.id !== 'emoq') return;
    const cols = 9, d = { ArrowDown: cols, ArrowUp: -cols, ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (d && !(Math.abs(d) === 1 && $('#emoq').value && $('#emoq').selectionStart < $('#emoq').value.length)) { e.preventDefault(); es = Math.max(0, Math.min(shown.length - 1, es + d)); $$('#emog button').forEach((b, i) => b.classList.toggle('sel', i === es)); $('#emog .sel')?.scrollIntoView({ block: 'nearest' }); $('#emon').textContent = shown[es]?.[1] || ''; }
    if (e.key === 'Enter' && shown[es]) { e.preventDefault(); put(shown[es]); }
  });
  $('#emo').addEventListener('click', e => { const c = e.target.closest('[data-c]'), b = e.target.closest('#emog [data-i]'); if (c) { cat = +c.dataset.c; es = 0; $('#emoq').value = ''; drawEmo(); $('#emog').scrollTop = 0; $('#emoq').focus(); } if (b) put(shown[+b.dataset.i]); });
  $('#emo').addEventListener('mouseover', e => { const b = e.target.closest('#emog [data-i]'); if (b) $('#emon').textContent = shown[+b.dataset.i]?.[1] || ''; });
  CMDS.emoji = () => (ui.mode() === 'emo' ? close() : emoji());

  // ---------------------------------------------------------------- translate
  const LANGS = ['English', 'Spanish', 'French', 'German', 'Portuguese', 'Italian', 'Dutch', 'Polish', 'Turkish', 'Ukrainian', 'Russian', 'Arabic', 'Hindi', 'Chinese', 'Japanese', 'Korean', 'Vietnamese', 'Indonesian', 'Swedish', 'Czech', 'Greek', 'Romanian', 'Hungarian', 'Danish', 'Finnish', 'Norwegian'];
  let T = {};
  function translate(arg = {}) {
    if (ui.mode() === 'trans' && !arg?.text) return close();
    arg = arg || {}; T = { can: arg.can_paste !== false && !!arg.app && !!arg.text, lang: arg.language || T.lang || 'English', out: '' };
    const head = `<div class="row wh">${ic('translate')}<b class="grow">Translate</b><span class="muted small">On this computer</span><button class="mini" data-t="close" aria-label="Close">${ic('x')}</button></div>`;
    if (arg.ask || arg.refused) $('#trans').innerHTML = head + `<h2 style="margin:6px 0">Let it read what you select in ${esc(arg.name)}?</h2><p class="muted">Only the text you selected, and only when you ask. It stays on this computer.</p><div class="row" style="margin-top:14px"><button class="btn primary" data-t="allow" data-app="${esc(arg.app)}">Allow</button><button class="btn" data-t="type">Type it instead</button></div>`;
    else {
      $('#trans').innerHTML = head + `<textarea class="field" id="trtext" rows="4" placeholder="Type or paste text in any language" aria-label="Text">${esc(arg.text || '')}</textarea>
        <div class="row" style="margin:10px 0"><span class="muted">To</span><select class="field" id="trlang" style="width:auto" aria-label="Language">${[...new Set([T.lang, ...LANGS])].map(l => `<option ${l === T.lang ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select><button class="btn primary" data-t="go">Translate</button></div><div id="trout" aria-live="polite"></div><div class="row" id="tracts"></div>`;
      $('#trlang').onchange = e => { T.lang = e.target.value; api('writer/settings', { language: T.lang }).catch(() => {}); if ($('#trtext').value.trim()) go(); };
      $('#trtext').onkeydown = e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); go(); } };
    }
    open('trans'); focus(arg.ask ? '#trans .primary' : '#trtext');
    if (arg.text && !arg.ask) go();
  }
  let trn = 0;
  function go() {
    const text = $('#trtext').value.trim(), my = ++trn; if (!text) return $('#trtext').focus();
    const box = $('#trout'); box.className = 'on'; $('#tracts').innerHTML = '';
    stream({ writer: true, task: 'translate', prompt: text, lang: $('#trlang').value }, box, t => {
      if (my !== trn || ui.mode() !== 'trans' || !t.trim()) return;
      T.out = t.trim();
      $('#tracts').innerHTML = `<button class="btn" data-t="copy">${ic('clip')} Copy</button>${T.can ? '<button class="btn" data-t="replace">Replace my text</button>' : ''}<button class="btn" data-t="swap">Use as text</button>`;
    });
  }
  $('#trans').addEventListener('click', e => {
    const b = e.target.closest('[data-t]'); if (!b) return; const t = b.dataset.t;
    if (t === 'close') close();
    if (t === 'go') go();
    if (t === 'type') translate({});
    if (t === 'allow') api('writer/allow', { app: b.dataset.app, allow: true }).then(d => translate({ ...d, text: d.text || '' })).catch(say);
    if (t === 'copy') navigator.clipboard.writeText(T.out).then(() => toast('Copied'), () => toast('Couldn’t copy'));
    if (t === 'replace') { const x = T.out; close(); api('writer/paste', { text: x }).catch(say); }
    if (t === 'swap') { $('#trtext').value = T.out; $('#trout').className = ''; $('#trout').textContent = ''; $('#tracts').innerHTML = ''; $('#trtext').focus(); }
  });
  CMDS.translate = a => translate(a && a.none ? {} : a || {});

  // ---------------------------------------------------------------- text from a picture: drag over it
  let R = null, from = null;
  const rbox = () => Object.assign($('#readbox').style, { display: 'block', left: R.x + 'px', top: R.y + 'px', width: R.w + 'px', height: R.h + 'px' });
  CMDS['read-text'] = () => { if (ui.mode() === 'read') return close(); R = from = null; $('#readbox').style.display = 'none'; $('#read').classList.remove('sel'); open('read'); };
  $('#read').addEventListener('mousedown', e => { if (e.button || e.target.closest('button')) return; from = { x: e.clientX, y: e.clientY }; R = { ...from, w: 0, h: 0 }; $('#read').classList.add('sel'); rbox(); });
  addEventListener('mousemove', e => { if (!from) return; R = { x: Math.min(from.x, e.clientX), y: Math.min(from.y, e.clientY), w: Math.abs(e.clientX - from.x), h: Math.abs(e.clientY - from.y) }; rbox(); });
  addEventListener('mouseup', async () => {
    if (!from || ui.mode() !== 'read') return; from = null;
    if (R.w < 8 || R.h < 8) return;
    const m = window.doodleMonitor || { x: 0, y: 0 }, rect = [R.x + m.x, R.y + m.y, R.w, R.h].map(Math.round);
    close();
    const r = await api('readtext', { rect }).catch(e => ({ error: e.message }));
    $('#got').innerHTML = `<div class="row wh">${ic('area')}<b class="grow">${r.error ? 'That didn’t work' : r.text ? 'Copied' : 'No words there'}</b><button class="mini" data-g="close" aria-label="Close">${ic('x')}</button></div>
      ${r.text ? `<textarea class="field" id="gott" rows="${Math.min(12, Math.max(3, r.text.split('\n').length + 1))}" aria-label="The text">${esc(r.text)}</textarea><div class="row" style="margin-top:10px"><button class="btn" data-g="copy">${ic('clip')} Copy again</button>${ui.aiOn() ? `<button class="btn" data-g="translate">${ic('translate')} Translate</button>` : ''}<button class="btn" data-g="again">Another one</button></div>`
        : `<p class="muted">${esc(r.error || 'Drag closely around the words. Big and sharp ones work best.')}</p><div class="row" style="margin-top:10px"><button class="btn primary" data-g="again">Try again</button></div>`}`;
    open('got'); focus('#got .btn');
  });
  $('#got').addEventListener('click', e => {
    const g = e.target.closest('[data-g]')?.dataset.g, t = $('#gott')?.value; if (!g) return;
    if (g === 'close') close();
    if (g === 'copy') navigator.clipboard.writeText(t).then(() => { toast('Copied'); close(); }, () => toast('Couldn’t copy'));
    if (g === 'translate') translate({ text: t });
    if (g === 'again') CMDS['read-text']();
  });

  // ---------------------------------------------------------------- the rest of the screen, after a snap
  let A = null;
  CMDS.assist = async a => {
    if (!a?.windows?.length || ui.mode()) return;
    A = a; await loadApps();
    const [x, y, w, h] = a.place, part = p => `calc((100vh - 32px) * ${p / 100}`;          // not innerHeight: before the overlay is on screen it's nothing
    Object.assign($('#assist').style, { left: x + '%', top: part(y) + ' + 32px)', width: w + '%', height: part(h) + ')' });
    $('#assist').innerHTML = `<div class="ain glass"><p>Put another window here</p><div class="awins">${a.windows.slice(0, 12).map((v, i) => `<button class="aw" data-id="${+v.id}"${i ? '' : ' autofocus'}>${v.app && APPS[v.app] ? appIcon(APPS[v.app], 40) : ic('window')}<span>${esc(v.title || 'Window')}</span></button>`).join('')}</div><small class="muted">Esc to leave it empty</small></div>`;
    open('assist'); focus('#assist .aw');
  };
  $('#assist').addEventListener('click', e => { const b = e.target.closest('.aw'), a = A; close(); if (b) api('snap', { region: a.region, id: +b.dataset.id, rest: a.rest, used: a.used }).catch(say); });
  $('#assist').addEventListener('keydown', e => { const l = $$('#assist .aw'), i = l.indexOf(document.activeElement), d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (d) { e.preventDefault(); l[(i + d + l.length) % l.length]?.focus(); } });

  // ---------------------------------------------------------------- Nearby Share
  let Y = { paths: [], text: '', computers: null, state: {} }, looking = 0;
  const LIVE = ['asking', 'busy'], SAID = { asking: 'Waiting for a yes on the other computer', done: 'Arrived', stopped: 'Stopped', no: 'They said no' };
  const base = p => p.split('/').pop();
  async function nearby(a) {
    if (ui.mode() === 'near' && !a) return close();
    if (a?.paths) Y.paths = a.paths.length ? a.paths : Y.paths;
    Y.state = await api('nearby').catch(() => ({}));
    if (ui.mode() !== 'near') { Y.computers = null; if (!a) Y.paths = []; open('near'); }
    drawNear(); if (Y.paths.length || Y.text) find();
  }
  async function find() { const my = ++looking; Y.computers = null; drawNear(); const d = await api('nearby/look').catch(() => ({ computers: [] })); if (my === looking) { Y.computers = d.computers; drawNear(); } }
  const pct = j => j.size ? Math.min(100, Math.round(100 * j.done / j.size)) : 0;
  function drawNear() {
    if (ui.mode() !== 'near') return;
    const keep = $('#neart')?.value, js = (Y.state.jobs || []);
    $('#near').innerHTML = `<div class="row wh">${ic('wifi')}<b class="grow">Nearby Share</b><button class="mini" data-y="close" aria-label="Close">${ic('x')}</button></div>
      ${Y.paths.length ? `<div class="files">${ic('file')}<span class="grow">${Y.paths.length === 1 ? esc(base(Y.paths[0])) : `${Y.paths.length} things: ${esc(Y.paths.slice(0, 3).map(base).join(', '))}${Y.paths.length > 3 ? '…' : ''}`}</span><button class="mini" data-y="nofiles" aria-label="Remove">${ic('x')}</button></div>`
        : `<div class="row"><button class="btn" data-y="files">${ic('file')} Files…</button><button class="btn" data-y="folder">${ic('folder')} A folder…</button></div><textarea class="field" id="neart" rows="2" placeholder="Or some text or a link" style="margin-top:8px" aria-label="Text">${esc(keep ?? Y.text)}</textarea><button class="btn" data-y="text" style="margin-top:8px">Send this text</button>`}
      ${Y.paths.length || Y.text ? `<div class="grp">Send to</div>${Y.computers === null ? '<p class="row muted" style="padding:8px"><span class="spin"></span> Looking for computers…</p>' : Y.computers.map((c, i) => `<button class="it" data-to="${i}"><span class="gl">${ic('display')}</span><span class="t"><b>${esc(c.name)}</b></span></button>`).join('') || '<p class="muted" style="padding:8px">No other DoodleOS computer is listening. On the other one, turn on Settings › Nearby Share, and put both on the same Wi-Fi.</p>'}${Y.computers ? '<button class="btn ghost small" data-y="look">Look again</button>' : ''}` : ''}
      ${js.length ? `<div class="grp">Now</div>${js.map(j => `<div class="job"><div class="row"><span class="grow">${j.out ? 'To' : 'From'} <b>${esc(j.who || '')}</b> · ${esc(j.what || '')}</span>${LIVE.includes(j.state) ? `<button class="mini" data-stop="${esc(j.id)}" aria-label="Stop">${ic('x')}</button>` : ''}</div>
        ${j.code && j.state === 'asking' ? `<p class="small">Both computers show <b class="code">${esc(j.code)}</b></p>` : ''}${j.error ? `<small>${esc(j.error)}</small>` : SAID[j.state] ? `<small>${SAID[j.state]}</small>` : `<div class="meter"><i style="width:${pct(j)}%"></i></div>`}</div>`).join('')}` : ''}
      <label class="row dnd" style="margin-top:12px"><span class="grow">Others can send to this computer<br><small class="muted">As “${esc(Y.state.name || '')}”. You’re always asked first.</small></span><input type="checkbox" class="switch" data-y="on" ${Y.state.on ? 'checked' : ''} aria-label="Others can send to this computer"></label>`;
  }
  $('#near').addEventListener('click', async e => {
    const y = e.target.closest('[data-y]')?.dataset.y, to = e.target.closest('[data-to]')?.dataset.to, st = e.target.closest('[data-stop]')?.dataset.stop;
    if (y === 'close') close();
    if (y === 'files' || y === 'folder') { close(); api('nearby/pick', { folder: y === 'folder' }).catch(say); }
    if (y === 'nofiles') { Y.paths = []; drawNear(); }
    if (y === 'text') { Y.text = $('#neart').value.trim(); if (Y.text) find(); else $('#neart').focus(); }
    if (y === 'look') find();
    if (y === 'on') { Y.state = await api('sys/nearby', { action: 'switch', on: e.target.checked }).catch(er => { say(er); return Y.state; }); drawNear(); }
    if (to) { const c = Y.computers[+to]; await api('nearby/send', { address: c.address, port: c.port, name: c.name, paths: Y.paths, text: Y.paths.length ? '' : Y.text }).catch(say); Y.state = await api('nearby').catch(() => Y.state); drawNear(); }
    if (st) { Y.state = await api('nearby/stop', { id: st }).catch(() => Y.state); drawNear(); }
  });
  on('nearby', d => { if (d.jobs) Y.state.jobs = d.jobs; drawNear(); });
  CMDS.nearby = nearby;
  let asked = null;
  CMDS['nearby-ask'] = a => {
    asked = a.id; let done = false; const reply = yes => { if (done) return; done = true; asked = null; api('nearby/answer', { id: a.id, yes }).catch(say); };
    $('#dlg').innerHTML = `${ic('download')}<h2>${esc(a.who)} wants to send you ${a.text ? 'some text' : a.count === 1 ? 'a file' : `${a.count} files`}</h2>${a.text ? '<p class="muted">It’s copied when you accept.</p>' : `<p class="muted">${esc((a.names || []).join(', '))}${a.more ? ` and ${a.more} more` : ''} · ${fmtBytes(a.size)}</p>`}
      <p style="margin-top:10px">Both computers should show <b class="code">${esc(a.code)}</b></p><div class="acts2"><button class="btn" data-x="no">Decline</button><button class="btn primary" data-x="yes">Accept</button></div>`;
    open('dlg'); $('#dlg').onclick = e => { const x = e.target.closest('[data-x]')?.dataset.x; if (x) { reply(x === 'yes'); close(); } };
    onClose.dlg = () => { onClose.dlg = null; reply(false); };
  };
  CMDS['nearby-gone'] = a => { if (asked && (!a || a === asked || a.id === asked)) { asked = null; onClose.dlg = null; if (ui.mode() === 'dlg') close(); } };
}
