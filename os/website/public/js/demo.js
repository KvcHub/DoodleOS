// The hero: a small, live DoodleOS desktop. It plays itself like a video (Spotlight, instant answers,
// Launchpad, Control Center, dark mode); click or type in it and it's yours to try.
(() => {
  const root = document.getElementById('demo');
  if (!root) return;
  const $ = s => root.querySelector(s), $$ = s => [...root.querySelectorAll(s)];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  const G = {
    search: '<path d="M10.7 3.8c3.86-.4 7.2 2.92 7.1 6.7-.08 4.3-2.81 6.86-6.9 7.1-3.72-.01-7.38-2.69-7.1-6.7-.03-3.9 2.91-6.7 7.3-7M16.1 16.2q2.25 1.76 4.5 4.5"/>',
    bolt: '<path d="M13.7 2.5Q9.12 8.02 4.2 13.9q3.18-.24 6.6-.2Q10.34 18.21 9.5 21.8 14.54 16.28 19.9 9.7q-3.66-.72-6.7 .1-.35-3.12 .5-7.3z"/>',
    spark: '<path d="M11.8 2.7q.69 5.3 2.9 7.2 1.91 1.15 6.5 2.1-4.7 1.34-6.7 2.5-1.15 1.51-2.6 6.9-.9-5.89-2.7-7Q7 13.3 2.8 12.1q4.38-1.16 6.5-2.4 2.12-1.23 2.5-7z"/>',
    globe: '<path d="M12.2 2.9c4.69-.27 8.54 3.65 8.9 9 .51 5.55-3.35 9.39-9 9.2-4.74-.39-9.23-4.14-9.2-9-.07-5.66 4.1-8.58 8.9-9.3M3.2 12.3q8.37-1.48 17.7-.2M12.1 3.1c-5.15 5.12-4.49 12.91 .1 17.8M12.3 3.1c5.26 5.69 4.51 12.71-.3 17.7"/>',
    gear: '<path d="M10.3 2.8q1.78-.11 3.5 0 .27 1.47 .6 2.6 1.04 .51 1.9 .9 .97-.63 2.6-.8 1.42 1.43 1.8 3-.92 1.14-1.8 2 .02 1.07 0 2.2 .9 .73 1.9 1.9-.91 1.3-1.8 3-1.42-.57-2.6-.7-1.03 .55-1.9 .9-.44 1.23-.7 2.6-1.79 .25-3.5 0-.28-1.22-.7-2.5-1.19-.37-1.9-.9-1.33 .12-2.6 .7-.92-1.35-1.8-3 1.02-1 1.8-2 .09-1.02 0-2.2-1.24-1.23-1.9-1.9 .51-1.68 1.8-3 1.61 .14 2.6 .7 1.12-.37 1.9-.9 .02-1.34 .8-2.6zM12.1 8.7c2.16 .47 3.03 1.95 3.3 3.3s-1.4 3.3-3.4 3.3c-1.37 .33-3.25-1.85-3.3-3.4 .23-2.31 1.14-3.44 3.4-3.2z"/>',
    sun: '<path d="M12.1 7.7c2.71 .08 4.29 2.21 4.2 4.2 .46 2.82-1.55 4.06-4.3 4.4s-4.3-1.8-4.3-4.3 1.7-4.3 4.4-4.3zM12.1 2q.05 1.2 0 2.5M12 19.4q.33 1.08-.1 2.6M2 12.1q1.11-.13 2.5 0M19.4 12q1.47 .28 2.6-.1M4.9 5q.8 1.05 1.7 1.8M17.4 17.2q1.16 .7 1.7 1.8M5 19.1q.41-1.19 1.7-1.8M17.2 6.7q.65-1.01 1.8-1.8"/>',
    bag: '<path d="M5 8.1q7.25 0 14 0-.41 6.28-1.3 12.1-6.07-.07-11.4 0Q5.28 14.41 5 8.1zM8.9 8.2C8.59 4.31 9.38 3.38 12 3.2c2.66-.5 3.78 1.09 3.1 5M9.2 12.3q2.36 2.99 5.6 0"/>',
    calc: '<path d="M5.2 3.2q7.38-.03 13.6 0 .66 8.74 0 17.7-6.24 .55-13.6 0-.55-8.75 0-17.7zM8.3 7.5q3.41-.71 7.4 0M8.5 12v.1M12 12v.1M15.5 12v.1M8.5 16v.1M12 16v.1M15.5 16v.1"/>',
    camera: '<path d="M3.9 8.1q1.49 .2 3.3-.1 1.34-1.27 2-3.3 3.09-.33 5.7 0 .7 1.61 2 3.3 1.39 .09 3.2 .1 .61 5.36 0 11-8.27 .11-16.2 0-.73-5.25 0-11zM12.1 9.9c2.21-.51 3.85 1.38 3.5 3.5s-1.5 3.5-3.6 3.5c-2.13-.52-4-2.05-3.5-3.6-.04-1.59 1.88-3.16 3.6-3.4z"/>',
    folder: '<path d="M3.1 6.2q.09-1.27 1.2-1.2 1.97-.36 4.6 0 .94 1.19 2.2 2.5 4.76-.04 8.7 0 1.31 .19 1.2 1.2 .88 4.49 0 9.9 .08 1.14-1.2 1.3-7.69 .88-15.5 0-1.09-.23-1.2-1.2 .16-6.08 0-12.5z"/>',
    pencil: '<path d="M4 20.1q.23-1.75 1.2-4.2Q10.62 10.09 16.3 4.9q2.17 1.42 3.1 3.1-5.61 6-11.3 11-2.2 .75-4.1 1.1zM13.8 7.3q1.32 1.14 3 3"/>',
    term: '<path d="M5 7.9q1.7 2.15 4.2 4.1-2.01 2.25-4.3 4.1M12 17.1q3.09-.09 7.1-.1"/>',
    image: '<path d="M3.1 5.2q8.64-.28 17.8 0 1.03 7.43 0 13.7-9.35 .01-17.8 0-.4-7.5 0-13.7zM9 8.2c.87 .08 2.09 .46 1.9 1.8S10.1 11.9 9 11.9 7.1 11.1 7.1 10 7.9 8.2 9 8.2zM20.9 16q-2.45-2.69-5-4.9-4.08 3.2-7.9 7.8"/>',
    doc: '<path d="M6.9 3.1q4.11-.58 7.2 0 2.45 1.75 3.9 4.1 .38 6.64 0 13.7-5.28 .04-11 0-.09-8.47-.1-17.8zM14 3.3q-.1 1.77 .1 3.9 2.12 0 3.8 .1M9.7 12.1q2.61-.01 5.2 0M9.7 16.1q2.4 .58 5.2-.1"/>',
    play: '<path d="M7.6 4.9q5.67 3.14 11.9 7-5.72 3.36-11.8 7.3 .1-7.48-.1-14.3z"/>',
    disk: '<path d="M3.1 6.2q9.11-.17 17.8 0 1.01 5.9 0 11.6-8.79-.02-17.8 0-.39-5.59 0-11.6zM7 14v.1M11 14v.1"/>',
    grid: '<path d="M4.1 4.2q2.6-.48 5.8 0-.1 3.31 0 5.7-3.26 .62-5.8 0 .18-3.12 0-5.7zM14.2 4q2.86 0 5.8 .1-.06 3.3 .1 5.8-2.86-.32-6 0 .04-2.58 .1-5.9zM4 14.2q3.1-.37 5.9-.1 .02 2.61 .1 5.9-2.79-.13-5.9 .1 .62-3.32-.1-5.9zM14.1 14.1q2.7 .12 5.9 0 .08 2.69-.1 5.9-2.39-.07-5.8 0-.8-3.32 0-5.9z"/>',
    wifi: '<path d="M2.2 9q3.99-3.83 9.8-4.2T21.9 8.8M5.2 12.6q2.86-3.09 6.9-2.8t6.8 2.7M8.5 16.1q1.87-1.52 3.5-1.3t3.5 1.2M12 19.5v.1"/>',
    bt: '<path d="M6.9 7.1q4.95 4.79 10.1 9.8-2.17 2.02-5 4.2-.61-9.34 0-18.1 2.39 2.11 5 4.1-4.61 5.29-10.1 9.9"/>',
    bell: '<path d="M5.9 16.2q.31-2.22 .1-5.2C6.12 7.46 8.52 4.32 12 4.8c4.02-.33 6.6 1.82 6 6.2q.23 2.51 .1 5.1 .61 1.03 1.4 2-7.02 .66-15 0 .87-1.14 1.4-1.9zM10.1 20.6q1.74 1.08 3.9 0"/>',
    moon: '<path d="M19.9 13.6c-.53 4.69-3.88 6.78-8 6.4-4.45-.15-7.85-3.07-7.9-8.1 .01-3.79 2.95-6.57 6.5-7.9-2.21 2.58-2.07 5.43 .1 7.6 1.65 2.59 6.39 3.62 9.3 2z"/>',
    shot: '<path d="M4 8.1q-.18-1.25 .1-2.9 .1-1.12 1.2-1.1 1.07 .05 2.7-.1M16 4q1.31 .03 2.8 .1 .82 .18 1.1 1.2-.03 1.2 .1 2.7M20 16q.43 1.48-.1 2.8-.18 .97-1.2 1.1-1.18-.04-2.7 .1M8 20q-1.35-.01-2.8-.1-1.16-.2-1.1-1.2Q3.92 17.74 4 16"/>',
    vol: '<path d="M4 9.6q1.78 .27 3.5-.1 2.32-1.3 4.6-4.2-.6 7.1 0 13.4-1.91-2-4.7-4.2-1.85 .2-3.4 0 .22-2.61 0-4.9zM15.5 8.9c1.3 2.01 1.65 4.69 0 6.2M18 6.4c2.92 3.42 2.56 8.17 .1 11.2"/>',
    clip: '<path d="M6.2 4.3q5.91-.41 11.7 0 .77 7.91 0 16.5-6.23 .41-11.7 0 .1-8.14 0-16.5zM9 4.2q.16-1.12 .1-1.9 3.27 0 5.9 0-.2 2.24 0 4.6-3.49 .54-5.9 0-.13-1.42-.1-2.7zM9 11.7q3.29-.31 6.1-.1M9 15.8q2.05-.1 4-.1"/>',
    lock: '<path d="M4.9 10.9q7.54-.45 14.2 0 1.33 5.33-.1 9.9-7.25 1.39-13.9 0-.98-4.94-.2-9.9zM7.7 10.6C7.05 6.14 8.67 2.83 12.1 2.9c3.58 .1 4.49 2.65 4.2 7.6M9.4 14.5v.1M14.6 14.5v.1M9.8 17.2q1.9 1.4 4.4 0"/>',
    power: '<path d="M12.1 3q-.04 3.8 0 8.1M6.4 6.7c-3.81 3.38-2.77 8.67-.1 11.2 3.25 2.74 7.9 2.42 11.4 0 2.89-3.43 3.11-8.39-.1-11.2"/>',
  };
  const svg = (k, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${G[k] || ''}</svg>`;

  const APPS = [
    { id: 'store', name: 'App Store', g: 'bag', kw: 'apps install get flathub games' },
    { id: 'calc', name: 'Calculator', g: 'calc', kw: 'math sum numbers' },
    { id: 'camera', name: 'Camera', g: 'camera', kw: 'photo webcam selfie' },
    { id: 'browser', name: 'Chromium', g: 'globe', kw: 'web browser internet chrome' },
    { id: 'files', name: 'Files', g: 'folder', kw: 'documents explorer finder folders' },
    { id: 'editor', name: 'Text Editor', g: 'pencil', kw: 'notes write text notepad' },
    { id: 'terminal', name: 'Terminal', g: 'term', kw: 'shell command console' },
    { id: 'settings', name: 'Settings', g: 'gear', sub: 'Wi-Fi, displays, sound, AI and everything else', kw: 'preferences control panel options' },
    { id: 'images', name: 'Image Viewer', g: 'image', kw: 'photos pictures gallery' },
    { id: 'papers', name: 'Papers', g: 'doc', kw: 'pdf documents reader' },
    { id: 'video', name: 'Showtime', g: 'play', kw: 'video movies player' },
    { id: 'disks', name: 'Disks', g: 'disk', kw: 'drive usb format partition' },
  ];
  const SETTINGS = [
    ['Wi-Fi', 'wifi wi-fi wireless network internet'], ['Bluetooth', 'bluetooth headphones speaker'],
    ['Appearance', 'dark light mode theme wallpaper look night'], ['Dock & Bar', 'dock bar menu'],
    ['Notifications', 'notifications do not disturb'], ['AI', 'ai gemma model assistant chat'],
    ['Displays', 'display screen brightness resolution night light monitor'], ['Sound', 'sound volume speaker microphone audio'],
    ['Battery & Power', 'battery power sleep'], ['Mouse & Trackpad', 'mouse trackpad touchpad scroll'],
    ['Keyboard', 'keyboard shortcuts language layout'], ['Date & Time', 'date time clock timezone'],
    ['Privacy & Security', 'privacy security firewall app check encryption secure boot sandbox'],
    ['Virus Protection', 'virus antivirus scan quarantine malware protection'], ['Software Update', 'update upgrade undo snapshot'],
  ];

  // ---- safe calculator for instant answers (no eval)
  function calc(src) {
    const s = src.replace(/×/g, '*').replace(/÷/g, '/').replace(/\s+/g, '');
    if (!/^[\d.+\-*/^%()]+$/.test(s) || !/\d/.test(s) || !/[+\-*/^%]/.test(s.replace(/^-/, ''))) return null;
    let i = 0;
    const peek = () => s[i];
    function num() {
      if (peek() === '(') { i++; const v = add(); if (s[i++] !== ')') throw 0; return v; }
      if (peek() === '-') { i++; return -num(); }
      const m = /^\d*\.?\d+/.exec(s.slice(i)); if (!m) throw 0; i += m[0].length;
      let v = parseFloat(m[0]); if (peek() === '%') { i++; v /= 100; } return v;
    }
    function pow() { let v = num(); while (peek() === '^') { i++; v = Math.pow(v, num()); } return v; }
    function mul() { let v = pow(); while (peek() === '*' || peek() === '/') { const o = s[i++]; const r = pow(); v = o === '*' ? v * r : v / r; } return v; }
    function add() { let v = mul(); while (peek() === '+' || peek() === '-') { const o = s[i++]; const r = mul(); v = o === '+' ? v + r : v - r; } return v; }
    try { const v = add(); if (i !== s.length || !isFinite(v)) return null; return +v.toPrecision(12); } catch { return null; }
  }

  function search(q) {
    const t = q.trim().toLowerCase(); if (!t) return [];
    const out = [], v = calc(q);
    if (v !== null) out.push({ group: 'Instant answer', title: `${q.trim().replace(/\*/g, '×')} = ${v.toLocaleString('en-US')}`, sub: 'No AI needed', glyph: 'bolt', act: 'instant', val: v });
    const hit = (name, kw) => name.toLowerCase().startsWith(t) || name.toLowerCase().includes(' ' + t) || kw.split(' ').some(w => w.startsWith(t));
    APPS.filter(a => hit(a.name, a.kw)).slice(0, 3).forEach(a => out.push({ group: 'Apps', title: a.name, sub: a.sub || 'App', app: a, act: 'app' }));
    SETTINGS.filter(([n, kw]) => hit(n, kw)).slice(0, 2).forEach(([n]) => out.push({ group: 'Settings', title: n, sub: 'Settings', glyph: 'sun', act: 'setting' }));
    out.push({ group: 'Ask AI', title: `Ask “${q.trim()}”`, sub: 'Answered on this computer', glyph: 'spark', act: 'ai' });
    out.push({ group: 'Web', title: `Search the web for “${q.trim()}”`, sub: 'Opens your browser', glyph: 'globe', act: 'web' });
    return out;
  }

  // ---- building the screen
  const scr = $('.dm-screen'), input = $('#dm-q'), res = $('.dm-res'), spot = $('.dm-spot'), ans = $('.dm-ans');
  const lp = $('.dm-lp'), lpq = $('.dm-lpq'), grid = $('.dm-grid'), cc = $('.dm-cc'), toastEl = $('.dm-toast'), ptr = $('.dm-ptr');
  const appIcon = a => `<span class="dm-ai ic-${a.id}">${svg(a.g)}</span>`;
  $('.dm-dock').innerHTML = ['files', 'browser', 'terminal', 'settings', 'store'].map(id => APPS.find(a => a.id === id))
    .map(a => `<button class="dm-di" data-app="${a.id}" aria-label="${a.name}">${appIcon(a)}</button>`).join('') +
    `<span class="dm-sep"></span><button class="dm-di" data-open="lp" aria-label="Launchpad"><span class="dm-ai ic-lp">${svg('grid')}</span></button>`;
  grid.innerHTML = APPS.map((a, i) => `<button class="dm-la" data-app="${a.id}" data-i="${i}">${appIcon(a)}<span>${a.name}</span></button>`).join('');
  $$('.dm-la').forEach(b => b.style.setProperty('--i', b.dataset.i));
  $('.dm-qi').innerHTML = svg('search');
  $('.dm-tray').innerHTML = `<button data-open="clip" aria-label="Clipboard">${svg('clip')}</button><button data-open="spot" aria-label="Search">${svg('search')}</button>` +
    `<button data-open="cc" aria-label="Control Center">${svg('wifi')}${svg('vol')}</button><span class="dm-clock"></span>`;
  const tiles = [['wifi', 'Wi-Fi', 'Home', true], ['bt', 'Bluetooth', 'On', true], ['bell', 'Do Not Disturb', 'Off', false],
    ['moon', 'Dark mode', 'Off', false, 'dark'], ['spark', 'AI', 'Gemma 4 E4B', true], ['shot', 'Screenshot', 'Super+Shift+S', false]];
  cc.innerHTML = `<div class="dm-tiles">${tiles.map(([g, n, s, on, k]) => `<button class="dm-tile${on ? ' on' : ''}" ${k ? `data-k="${k}"` : ''}><span class="dm-ti">${svg(g)}</span><span><b>${n}</b><small>${s}</small></span></button>`).join('')}</div>` +
    `<div class="dm-snd"><b>${svg('vol')} Sound</b><div class="dm-sl"><i></i></div></div>` +
    `<div class="dm-ccb"><span>${svg('gear')} Settings</span><span>${svg('lock')}</span><span>${svg('power')}</span></div>`;
  const darkTile = $('.dm-tile[data-k=dark]');

  const clock = () => {
    const d = new Date();
    $('.dm-clock').textContent = d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }) + ' ' +
      d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  };
  clock(); setInterval(clock, 20000);

  let sel = 0, items = [];
  function render(q) {
    items = search(q); sel = 0;
    ans.hidden = true;
    let g = '';
    res.innerHTML = items.map((r, i) => (r.group !== g ? `<div class="dm-grp">${esc(g = r.group)}</div>` : '') +
      `<button class="dm-it${i === 0 ? ' sel' : ''}" data-i="${i}">${r.app ? appIcon(r.app) : `<span class="dm-gl">${svg(r.glyph)}</span>`}` +
      `<span class="dm-t"><b>${esc(r.title)}</b><small>${esc(r.sub)}</small></span><kbd>Enter</kbd></button>`).join('');
    spot.classList.toggle('has', items.length > 0);
  }
  function pick(i) {
    if (!items.length) return;
    sel = (i + items.length) % items.length;
    $$('.dm-it').forEach((b, j) => b.classList.toggle('sel', j === sel));
  }
  function setDark(on) {
    scr.classList.toggle('dark', on);
    darkTile.classList.toggle('on', on); darkTile.querySelector('small').textContent = on ? 'On' : 'Off';
  }
  let toastT;
  function toast(t) { toastEl.textContent = t; toastEl.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => toastEl.classList.remove('on'), 2600); }
  function act(r) {
    if (!r) return;
    if (r.act === 'instant') { res.innerHTML = ''; ans.hidden = false; ans.innerHTML = `<span class="dm-badge">${svg('bolt')} Instant · no AI</span><b>${r.val.toLocaleString('en-US')}</b>`; return; }
    if (r.act === 'ai') { res.innerHTML = ''; ans.hidden = false; ans.innerHTML = `<span class="dm-badge y">${svg('spark')} AI · on this computer</span><p>On DoodleOS, the AI on your own computer answers this right here. This website can’t run it, but <a href="#ai">see how it works</a>.</p>`; return; }
    if (r.act === 'setting' && r.title === 'Appearance') { setDark(!scr.classList.contains('dark')); close(); toast(scr.classList.contains('dark') ? 'Dark mode is on' : 'Light mode is on'); return; }
    close();
    if (r.act === 'app') toast(`Opening ${r.title}…`);
    else if (r.act === 'setting') toast(`Opening Settings › ${r.title}`);
    else toast('Opening your browser…');
  }
  const open = which => {
    spot.hidden = which !== 'spot'; lp.hidden = which !== 'lp'; cc.hidden = which !== 'cc';
    scr.classList.toggle('dim', which === 'spot' || which === 'lp');
  };
  function close() { open(''); input.value = ''; res.innerHTML = ''; ans.hidden = true; spot.classList.remove('has'); lpq.value = ''; filterLp(''); }
  function filterLp(q) {
    const t = q.trim().toLowerCase();
    $$('.dm-la').forEach(b => { const a = APPS.find(x => x.id === b.dataset.app); b.classList.toggle('out', !!t && !(a.name.toLowerCase().includes(t) || a.kw.includes(t))); });
  }

  // ---- the "video": scenes that play by themselves
  let run = 0, playing = false, live = false;
  const chapters = $$('.dm-ch');
  const sleep = (ms, my) => new Promise((ok, no) => setTimeout(() => (my === run ? ok() : no(new Error('stopped'))), ms));
  async function typeIn(el, text, my, onInput) {
    for (const ch of text) { el.value += ch; onInput(el.value); await sleep(reduce ? 40 : 70 + Math.random() * 60, my); }
  }
  async function pointTo(el, my) {
    const a = scr.getBoundingClientRect(), b = el.getBoundingClientRect();
    ptr.classList.add('on');
    ptr.style.left = ((b.left + b.width * 0.55 - a.left) / a.width * 100) + '%';
    ptr.style.top = ((b.top + b.height * 0.6 - a.top) / a.height * 100) + '%';
    await sleep(reduce ? 200 : 750, my);
    ptr.classList.add('tap'); await sleep(180, my); ptr.classList.remove('tap');
  }
  const hint = async (text, my) => { const h = $('.dm-kbd'); h.innerHTML = text; h.classList.add('on'); await sleep(1100, my); h.classList.remove('on'); };

  const SCENES = [
    async my => {          // Spotlight
      await hint('<kbd>Super</kbd> + <kbd>Space</kbd>', my);
      open('spot'); await sleep(350, my);
      await typeIn(input, 'wifi', my, render); await sleep(900, my);
      pick(1); await sleep(800, my); pick(0); await sleep(700, my);
      close(); toast('Opening Settings › Wi-Fi'); await sleep(1400, my);
    },
    async my => {          // instant answers
      open('spot'); await sleep(300, my);
      await typeIn(input, '12*8', my, render); await sleep(800, my);
      act(items[0]); await sleep(1500, my);
      input.value = ''; render(''); await typeIn(input, '(250+120)*3', my, render); await sleep(700, my);
      act(items[0]); await sleep(1600, my); close(); await sleep(300, my);
    },
    async my => {          // Launchpad
      await hint('<kbd>Super</kbd> + <kbd>A</kbd>', my);
      open('lp'); lp.classList.remove('pop'); void lp.offsetWidth; lp.classList.add('pop'); await sleep(1500, my);
      await typeIn(lpq, 'cal', my, filterLp); await sleep(1300, my);
      close(); toast('Opening Calculator…'); await sleep(1200, my);
    },
    async my => {          // Control Center and dark mode
      await pointTo($('.dm-tray [data-open=cc]'), my);
      open('cc'); await sleep(900, my);
      await pointTo(darkTile, my); setDark(true); await sleep(1900, my);
      await pointTo(darkTile, my); setDark(false); await sleep(900, my);
      ptr.classList.remove('on'); close(); await sleep(700, my);
    },
  ];
  let scene = 0;
  async function play(from = scene) {
    const my = ++run; playing = true; live = false; root.classList.remove('live'); input.readOnly = lpq.readOnly = true;
    try {
      for (scene = from; ; scene = (scene + 1) % SCENES.length) {
        chapters.forEach((c, i) => { c.classList.toggle('on', i === scene); c.classList.remove('done'); if (i < scene) c.classList.add('done'); });
        close(); setDark(false); ptr.classList.remove('on');
        await SCENES[scene](my);
      }
    } catch { /* stopped */ }
  }
  function stop() { run++; playing = false; ptr.classList.remove('on'); }
  function takeOver() {
    if (live) return;
    stop(); live = true; root.classList.add('live'); input.readOnly = lpq.readOnly = false;
    chapters.forEach(c => c.classList.remove('on', 'done'));
    close(); setDark(false); ptr.classList.remove('on');      // start clean: nothing half-typed from the autoplay
  }

  // ---- trying it yourself
  input.addEventListener('input', () => { if (live) render(input.value); });
  input.addEventListener('keydown', e => {
    if (!live) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); pick(sel + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); pick(sel - 1); }
    else if (e.key === 'Enter') { e.preventDefault(); act(items[sel]); }
    else if (e.key === 'Tab') { e.preventDefault(); if (input.value.trim()) act(items.find(r => r.act === 'ai')); }
    else if (e.key === 'Escape') { e.preventDefault(); close(); }
  });
  lpq.addEventListener('input', () => { if (live) filterLp(lpq.value); });
  res.addEventListener('click', e => { const b = e.target.closest('.dm-it'); if (b && live) act(items[+b.dataset.i]); });
  scr.addEventListener('pointerdown', e => {
    const wasLive = live; takeOver();
    const o = e.target.closest('[data-open]'), app = e.target.closest('[data-app]'), tile = e.target.closest('.dm-tile');
    if (o) { e.preventDefault(); const w = o.dataset.open; if (w === 'clip') { close(); toast('Clipboard history: Super + V'); return; } open(spot.hidden === false && w === 'spot' ? '' : w); if (w === 'spot') setTimeout(() => input.focus({ preventScroll: true }), 0); if (w === 'lp') { lp.classList.remove('pop'); void lp.offsetWidth; lp.classList.add('pop'); setTimeout(() => lpq.focus({ preventScroll: true }), 0); } return; }
    if (tile) { if (!wasLive) open('cc'); if (tile === darkTile) setDark(!scr.classList.contains('dark')); else tile.classList.toggle('on'); return; }
    if (app) { const a = APPS.find(x => x.id === app.dataset.app); close(); toast(`Opening ${a.name}…`); return; }
    if (wasLive && e.target.closest('.dm-spot,.dm-lp,.dm-cc')) return;
    if (!wasLive || spot.hidden) { open('spot'); setTimeout(() => input.focus({ preventScroll: true }), 0); }
    else close();
  });
  $('.dm-try').addEventListener('click', () => { takeOver(); open('spot'); input.focus({ preventScroll: true }); });
  $('.dm-replay').addEventListener('click', () => play(0));
  chapters.forEach((c, i) => c.addEventListener('click', () => play(i)));

  // play only while it's on screen
  new IntersectionObserver(([e]) => { if (e.isIntersecting) { if (!playing && !live) play(); } else if (playing) stop(); }, { threshold: 0.35 }).observe(root);
})();
