// First-login setup: network → new or like another computer → account (only when there is a cloud) → look → AI model →
// privacy → what next, with a tour of the desktop at the end. Every step works offline: the internet and
// the AI are both optional ("Not now" leaves the AI off; Settings › AI adds it later). A chosen model only
// has to be started here; it keeps downloading in the background afterwards.
import { $, $$, api, on, ic, esc, fmtBytes, followLook, host, SHOT, ACCENTS, enterPresses } from '../../ui/kit.js';
import { PANES } from '../settings/more.js';
import { joinForm, joinCard, joinActs } from '../settings/sync.js';
import { accountForm, submitAccount, recoveryCard } from '../settings/account.js';
import '../settings/backup.js';
import { mover, css as moverCss } from '../mover/view.js';
followLook();

const ALL = ['hello', 'network', 'start', 'account', 'unlock', 'look', 'ai', 'privacy', 'tips'];
let from = 'new', copied = false, sync = null, usb = null, acct = null, acMode = 'in', recovery = '', next = null;   // from: new | sync | usb.  next: the pane to open at the end
let bio = null, bioKey = '', bioUntil = 0, bioGo = null, bioAdding = null;
const FINGER_SVG = '<svg class="ic" viewBox="0 0 24 24"><path d="M6.200 17.500c.9-1.700 1.300-3.500 1.300-5.500a4.500 4.500 0 0 1 9 0c0 3-.4 5.600-1.300 8M12 12c0 3.600-.8 6.500-2.300 9M4.200 13.500V12a7.800 7.800 0 0 1 13-5.800M19.700 10.500c.2 2.500 0 5-.6 7.500"/></svg>';
const FACE_SVG = '<svg class="ic" viewBox="0 0 24 24"><path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M9 9.500v1M15 9.500v1M12 9.500v3.500h-1M9 15.500c1.800 1.300 4.200 1.300 6 0"/></svg>';
const BIO_SAY = { again: 'Once more, a little longer', short: 'Swipe a little slower', center: 'Put the finger in the middle', lift: 'Lift the finger, then touch again', look: 'Look at the camera', closer: 'Come a little closer', dark: 'It’s too dark to see you. Turn on a light.',
  one: 'Only one person at a time, please', straight: 'Look straight at the camera', left: 'Turn your head slowly to the left', right: 'Turn your head slowly to the right', up: 'Now look up a little', down: 'And down a little', flat: 'That looks like a picture, not a person', other: 'Stay in front of the camera', done: 'Done' };
const bioEnrolled = () => Boolean(bio && !bio.none && ((bio.finger?.fingers?.length || 0) > 0 || (bio.face?.known || 0) > 0));
// What came from another computer or a backup doesn't have to be chosen again.
const skip = s => (s === 'account' && !(acct?.cloud && online())) || (copied && ['look', 'privacy'].includes(s));
const steps = () => ALL.filter(s => !skip(s) || ALL[at] === s);
let at = 0, wifi = null, models = null, look = null, ai = null, clip = null, user = '', choice = null, picked = false, openPw = -1;

const bars = s => `<span class="bars">${[20, 45, 70, 90].map((t, i) => `<i class="${s >= t ? 'f' : ''}" style="height:${4 + i * 3}px"></i>`).join('')}</span>`;
const sw = (k, on) => `<input type="checkbox" class="switch" data-k="${k}" ${on ? 'checked' : ''} aria-label="${k}">`;
const online = () => wifi && (wifi.online || (wifi.connections || []).some(c => c.type === 'Wired'));
const started = () => models && models.models.some(m => m.installed || (m.job && ['downloading', 'verifying', 'done'].includes(m.job.state)));
// No AI: "Not now" was picked here, or (Setup reopened later) the AI is switched off and no model was started.
const noAI = () => (choice === 'none' || (choice == null && ai?.enabled === false)) && !started();
const WP = { glow: 'radial-gradient(70% 70% at 85% 10%,#F5E636aa,transparent 62%),radial-gradient(60% 60% at 5% 100%,#FFF8A8,transparent 60%),#F2F1E6',
  sunrise: 'linear-gradient(170deg,#FFF8A8,#F2F1E6 55%)', dots: 'radial-gradient(circle at 1px 1px,rgba(64,58,27,.18) 1.2px,transparent 0) 0 0/10px 10px,#F2F1E6', plain: '#F2F1E6' };

const VIEW = {
  hello: () => `<div class="step hello"><div class="sun">${ic('sun')}</div><h1>Welcome${user ? `, ${esc(user)}` : ''}</h1>
    <p class="lead">A few quick choices and your computer is ready. It takes about a minute.</p></div>`,

  network: () => {
    if (!wifi) return `<h1>Get online</h1><p class="lead"><span class="spin"></span> Looking for networks…</p>`;
    if (online()) return `<h1>You’re online</h1><p class="lead">${wifi.networks?.find(n => n.connected) ? `Connected to ${esc(wifi.networks.find(n => n.connected).ssid)}.` : 'Connected with a cable.'} You’re all set.</p>`;
    return `<h1>Get online</h1><p class="lead">For updates, apps and the optional AI. You can skip this and connect any time from the top bar.</p>` +
      (!wifi.available ? `<div class="group"><div class="item"><span class="lbl">No Wi-Fi found<small>Plug in a network cable. This page updates by itself.</small></span></div></div>` :
      wifi.on === false ? `<div class="group"><div class="item"><span class="lbl">Wi-Fi is off<small>Turn it on to see networks near you, or plug in a cable.</small></span><button class="btn" data-wifi-on>Turn on</button></div></div>` :
      `<div class="group netlist">${(wifi.networks || []).map((n, i) => `<div class="item"><span class="lbl">${esc(n.ssid)}</span>${n.secure ? ic('lock') : ''}${bars(n.signal)}
        <button class="btn" data-join="${i}">Join</button></div><div class="pw${openPw === i ? ' on' : ''}" id="pw${i}"><input class="field" type="password" placeholder="Password" id="pwi${i}" aria-label="Password for ${esc(n.ssid)}"><button class="btn primary" data-go="${i}">Join</button></div>`).join('') ||
        '<div class="item"><span class="lbl"><span class="spin"></span> Looking for networks…</span></div>'}</div>`) + '<p class="err" id="neterr"></p>';
  },

  start: () => {
    const head = t => `<h1>${t}</h1>`;
    if (from === 'sync') return head('Like another computer') + `<p class="lead">Copies the settings, look, apps and files from your other DoodleOS computer, straight over your network.</p><div class="embed" id="em">${sync?.join.state && sync.join.state !== 'idle' ? `<div class="group">${joinCard(sync.join)}</div>` : ''}${['running', 'done'].includes(sync?.join.state) ? '' : `<div class="group">${joinForm()}</div>`}</div><p class="err" id="emerr"></p>`;
    if (from === 'mover') return head('Bring your things') + '<p class="lead">Straight from one computer to the other, never over the internet.</p><div class="embed" id="em"></div>';
    if (from === 'usb') return head('From a backup') + `<p class="lead">Brings back your files, settings and look from a USB drive with a DoodleOS backup.</p><div class="embed" id="em">${usb ? PANES.backup.draw({ ...usb, fresh: true }, ui) : '<span class="spin"></span>'}</div><p class="err" id="emerr"></p>`;
    return head('Is there something to bring along?') + `<p class="lead">You can also do this later.</p><div class="choices">${[['new', 'sparkle', 'Start fresh', 'I want everything new'], ['mover', 'download', 'From my old computer', 'Files, pictures, bookmarks and more from Windows, a Mac or Linux'], ['sync', 'restart', 'Like my other DoodleOS computer', 'It has to be switched on and in the same network'], ['usb', 'disk', 'Bring back a backup', 'From a USB drive']]
      .map(([k, i, t, s]) => `<button class="choice" data-from="${k}"><span class="sq">${ic(i)}</span><span class="lbl"><b>${t}</b><small>${s}</small></span></button>`).join('')}</div>`;
  },

  account: () => recovery ? `<h1>Your recovery code</h1>${recoveryCard(recovery)}` : acct?.user ? `<h1>Hello, ${esc(acct.user)}</h1><p class="lead">You’re signed in to your Doodle Account.</p>`
    : `<h1>Doodle Account</h1><p class="lead">For reviews, publishing your own apps, parental controls and remote help. Everything else works without one.</p><div class="chips" style="margin-bottom:14px">${[['in', 'Sign in'], ['new', 'Make an account']].map(([k, t]) => `<button class="btn${acMode === k ? ' primary' : ''}" data-ac="${k}" aria-pressed="${acMode === k}">${t}</button>`).join('')}</div>
      <div class="form">${accountForm(acct, acMode)}<div class="row"><span class="muted small grow">${acMode === 'new' ? 'No email address, no real name needed.' : ''}</span><button class="btn primary" data-acgo>${acMode === 'new' ? 'Make account' : 'Sign in'}</button></div></div><p class="err" id="emerr"></p>`,

  unlock: () => {
    if (!bio) return `<h1>Face &amp; Touch Unlock</h1><p class="lead"><span class="spin"></span> Checking sensors on this computer…</p>`;
    if (bioGo) {
      return `<h1>Face &amp; Touch Unlock</h1><p class="lead">Confirm your login password once before enrolling.</p>
        <div class="group"><div class="biosheet"><span class="heroic">${ic('lock')}</span><b>Your password, please</b><span class="muted small">Everything stays on this computer and never leaves your hardware.</span>
          <form id="setup-bio-pw"><input class="field" type="password" id="bio-pw" aria-label="Your password" autocomplete="off"><button class="btn primary">Continue</button></form><p class="err" id="bio-err"></p><button class="btn ghost small" type="button" data-bio-cancel>Cancel</button></div></div>`;
    }
    if (bioAdding) {
      const a = bioAdding, f = a.kind === 'finger', part = a.of ? a.n / a.of : 0;
      const ring = `<div class="bioring" style="--p:${Math.round(100 * part)}%">${f ? FINGER_SVG : '<canvas id="bio-cam" width="120" height="120" aria-label="What the camera sees"></canvas>'}</div>`;
      return `<h1>${f ? 'Touch Unlock' : 'Face Unlock'}</h1><p class="lead">Your password always works too, and is asked once after each restart.</p>
        <div class="group"><div class="biosheet" aria-live="assertive">${ring}
          <b>${esc(a.end === 'yes' ? (f ? 'Touch Unlock is ready!' : 'Face Unlock is ready!') : a.text || (f ? (bio.finger?.device?.swipe ? 'Swipe your finger over the sensor' : 'Touch the sensor, lift, and touch again') : 'Starting the camera…'))}</b>
          <span class="muted small">${a.end === 'yes' ? (f ? 'Unlock the screen, approve app installs, and open Passwords with one touch.' : 'Look at the camera on the lock or login screen to unlock.') : f ? `Right index finger${a.of ? ` · ${a.n} of ${a.of}` : ''}. Move it slightly each time so the edges are learned too.` : 'No photo is saved — only a mathematical template on this computer.'}</span>
          ${a.error ? `<p class="err">${esc(a.error)}</p>` : ''}<button class="btn ${a.end === 'yes' ? 'primary' : ''}" type="button" data-bio-stop>${a.end ? 'Done' : 'Cancel'}</button></div></div>`;
    }
    const hasFinger = Boolean(!bio.none && bio.finger?.device);
    const hasCam = Boolean(!bio.none && bio.face?.camera);
    const fingerDone = (bio.finger?.fingers?.length || 0) > 0;
    const faceDone = (bio.face?.known || 0) > 0;
    if (!hasFinger && !hasCam) {
      return `<h1>Face &amp; Touch Unlock</h1>
        <p class="lead">No webcam or fingerprint sensor is connected right now — common on Mini PCs and desktop computers. You can still unlock without typing any time:</p>
        <div class="group">
          <div class="item"><span class="sq2">${FACE_SVG}</span><span class="lbl"><b>Face Unlock with any USB webcam</b><small>Connect a USB webcam (or monitor with a camera), then go to <b>Settings › Fingerprint &amp; Face › Set up…</b>. On-device liveness checks make sure a photo can’t unlock your PC.</small></span></div>
          <div class="item"><span class="sq2">${FINGER_SVG}</span><span class="lbl"><b>Touch Unlock with a USB fingerprint sensor</b><small>Plug in a supported fingerprint reader, then open <b>Settings › Fingerprint &amp; Face</b> to unlock the screen, approve installs, and open <b>Passwords</b> with a touch.</small></span></div>
        </div>
        <div class="row" style="margin-top:12px"><span class="muted small grow">Plugged a webcam or sensor in just now?</span><button class="btn" type="button" data-bio-refresh>Check again</button></div>`;
    }
    const headTitle = hasFinger && hasCam ? 'Unlock with a touch or a look' : hasFinger ? 'Unlock with a touch' : 'Unlock with your face';
    const leadText = hasFinger && hasCam
      ? 'This computer has both a fingerprint sensor and a camera. Set up either one — or both — completely offline on this device.'
      : hasFinger
      ? 'Touch your fingerprint sensor to unlock the screen, approve installs, and open Passwords without typing.'
      : (bio.face?.ir ? 'Your infrared camera unlocks in a glance — even in the dark — and never sends data off this computer.' : 'Use your camera to unlock in a glance. An on-device head-turn liveness check keeps photos out, and nothing leaves this computer.');
    let cards = '<div class="group">';
    if (hasFinger) {
      cards += `<div class="item"><span class="sq2${fingerDone ? ' ok' : ''}">${FINGER_SVG}</span><span class="lbl"><b>Touch Unlock</b><small>${fingerDone ? 'Ready — unlocks the screen, system changes, and Passwords.' : `Uses ${esc(bio.finger.device.name || 'your fingerprint sensor')} for login, installs, and Passwords.`}</small></span>${fingerDone ? '<span class="badge y">Set up</span>' : '<button class="btn primary" type="button" data-bio-start="finger">Set up Touch…</button>'}</div>`;
    }
    if (hasCam) {
      cards += `<div class="item"><span class="sq2${faceDone ? ' ok' : ''}">${FACE_SVG}</span><span class="lbl"><b>Face Unlock</b><small>${faceDone ? 'Ready — unlocks the lock and login screens.' : (bio.face?.ir ? 'Infrared camera · works in the dark and resists photos.' : 'Works with your camera + quick head-turn check so photos can’t unlock it.')}</small></span>${faceDone ? '<span class="badge y">Set up</span>' : `<button class="btn ${hasFinger && !fingerDone ? '' : 'primary'}" type="button" data-bio-start="face">Set up Face…</button>`}</div>`;
    }
    cards += '</div>';
    const extraHint = !hasFinger
      ? 'Have a USB fingerprint reader too? Plug it in any time and open <b>Settings › Fingerprint &amp; Face</b>.'
      : !hasCam
      ? 'Want Face Unlock too (for example on a Mini PC or docked laptop)? Connect any USB webcam and open <b>Settings › Fingerprint &amp; Face</b>.'
      : 'You can add more fingers or update your look any time in <b>Settings › Fingerprint &amp; Face</b>.';
    return `<h1>${headTitle}</h1><p class="lead">${leadText}</p>${cards}<p class="muted small" style="margin-top:12px">${extraHint}</p>`;
  },

  look: () => `<h1>Choose your look</h1><p class="lead">You can change this any time in Settings.</p>
    <div class="themes" role="radiogroup" aria-label="Style">${[['light', 'Light', '#F2F1E6', '#ffffff', '#403A1B'], ['dark', 'Dark', '#1C1A0C', '#2d2914', '#F2F1E6'], ['auto', 'Auto', 'linear-gradient(90deg,#F2F1E6 50%,#1C1A0C 50%)', 'linear-gradient(90deg,#fff 50%,#2d2914 50%)', '#F5E636']].map(([v, t, bg, win, bar]) =>
      `<button class="theme" role="radio" data-theme-pick="${v}" aria-checked="${look.theme === v}"><div class="pv" style="background:${bg}"><i style="background:${win}"></i><b style="background:${bar};opacity:.85"></b></div>${t}${v === 'auto' ? '<div class="muted small">Dark from 7 pm</div>' : ''}</button>`).join('')}</div>
    <div class="gtitle" style="margin-top:22px">Colour</div><div class="accents" role="radiogroup" aria-label="Colour">${ACCENTS.map(([c, n]) => `<button role="radio" data-accent="${c}" aria-checked="${look.accent === c}" aria-label="${n}" title="${n}" style="background:${c}"></button>`).join('')}</div>
    <div class="gtitle" style="margin-top:22px">Wallpaper</div><div class="wps" role="radiogroup" aria-label="Wallpaper">${Object.entries(WP).map(([k, bg]) => `<button role="radio" aria-label="${k}" data-wp="${k}" aria-checked="${look.wallpaper === k}" style="background:${bg}"></button>`).join('')}</div>`,

  ai: () => {
    if (!models || !wifi) return `<h1>Your built-in AI</h1><p class="lead"><span class="spin"></span></p>`;
    const have = models.models.some(m => m.installed), canGet = online() || have;
    // Until the person picks, the suggestion follows the connection: the best model when online, "Not now" when not.
    if (!picked) choice = models.models.find(m => m.installed)?.id || (online() && models.recommended) || 'none';
    const going = models.models.find(m => m.job && ['downloading', 'verifying'].includes(m.job.state));
    const j = going?.job, pct = j && j.total ? Math.round(100 * j.done / j.total) : 0;
    return `<h1>Your built-in AI</h1><p class="lead">It runs entirely on this computer, so nothing you ask leaves it. It’s optional: pick a model, or add one later.</p>
      <div class="choices" role="radiogroup" aria-label="Model">${models.models.map(m => `<button class="choice" role="radio" data-m="${m.id}" aria-checked="${choice === m.id}" ${going || !(m.installed || online()) ? 'disabled' : ''}><span class="radio"></span>
        <span class="lbl"><b>${m.name}</b> ${m.id === models.recommended ? '<span class="badge y">Best for this computer</span>' : ''}${m.installed ? ' <span class="badge o">Downloaded</span>' : ''}
        <small>${m.desc} ${m.installed ? '' : `${fmtBytes(m.size)} download.`}${!m.fits ? ' <b>Probably too big for this computer.</b>' : ''}</small></span></button>`).join('')}
        <button class="choice" role="radio" data-m="none" aria-checked="${choice === 'none'}" ${going ? 'disabled' : ''}><span class="radio"></span>
          <span class="lbl"><b>Not now</b><small>Use DoodleOS without the AI. Search, maths, timers and everything else still work. Add it any time in Settings › AI.</small></span></button></div>
      ${going ? `<div class="dl"><div class="row"><b>Downloading ${going.name}</b><span class="grow"></span><span class="muted small">${j.state === 'verifying' ? 'Checking…' : `${pct}% · ${fmtBytes(j.done)} of ${fmtBytes(j.total)}`}</span></div><div class="meter" style="margin-top:8px"><i style="width:${pct}%"></i></div>
        <div class="muted small" style="margin-top:6px">You can continue. It keeps downloading in the background, and the AI turns on by itself when it’s ready.</div></div>` : ''}
      ${!canGet ? `<p class="muted small" style="margin-top:12px">You’re offline, so a model can’t download now. Continue without it and add one later in Settings › AI, or go back to “Get online”.</p>` : ''}
      ${models.models.find(m => m.job?.state === 'error') ? `<p class="err">${esc(models.models.find(m => m.job?.state === 'error').job.error)}. Try again.</p>` : ''}`;
  },

  privacy: () => `<h1>Your privacy</h1><p class="lead">Everything below stays on this computer. Nothing is sent to us or anyone else.</p>
    <div class="group">
      <div class="item"><span class="lbl">Clipboard history<small>Remembers what you copy so you can paste it again with Super + V. Skips passwords.</small></span>${sw('clip', clip.enabled)}</div>
      ${noAI() ? '' : `<div class="item"><span class="lbl">Let the AI see screenshots you share<small>Only when you choose to ask about your screen. Downloads a small extra part.</small></span>${sw('vision', ai.vision)}</div>
      <div class="item"><span class="lbl">Let apps use the AI<small>Apps can ask the on-device model for help, like summarising a document.</small></span>${sw('apps', ai.apps_may_use_ai)}</div>`}
    </div>
    <p class="muted small" style="margin-top:14px">Programs made for Windows or Mac always ask before they can use your files, the internet or your camera.</p>`,

  tips: () => `<h1>You’re all set</h1><p class="lead">Set up more now if you like, or look around first.</p>
    <div class="more" role="group" aria-label="More to set up">${[['phone', 'phone', 'Connect your phone', 'You only scan one code'], ...(!bioEnrolled() ? [['bio', 'lock', 'Face & Touch Unlock', 'Settings › Fingerprint & Face']] : []), ['backup', 'disk', 'Back up to a USB drive', 'Every version of your files'], ['family', 'family', 'Parental controls', 'Screen time and apps for children'], ...(bioEnrolled() ? [['printers', 'file', 'Add a printer', 'Most are found by themselves']] : [])].map(([k, i, t, s]) => `<button class="choice" data-next="${k}" aria-checked="${next === k}"><span class="sq">${ic(i)}</span><span class="lbl"><b>${t}</b><small>${s}</small></span></button>`).join('')}</div>
    <div class="gtitle" style="margin-top:20px">Worth knowing</div><div class="tips">
    <div class="tip"><span class="k"><kbd>Super</kbd><kbd>Space</kbd></span><b>${noAI() ? 'Search' : 'Search and ask'}</b><small>Find apps, files and settings, do quick maths${noAI() ? ', convert units or set a timer.' : ', or ask the AI anything.'}</small></div>
    <div class="tip"><span class="k"><kbd>Super</kbd><kbd>A</kbd></span><b>All your apps</b><small>Every app in one place. Right-click one to keep it in the Dock.</small></div>
    </div>`,
};

// ---- the pages of Settings that also work in here
const row = (label, sub, ctl = '') => `<div class="item"><span class="lbl">${label}${sub ? `<small>${sub}</small>` : ''}</span>${ctl}</div>`;
const ui = { row, sw, group: (t, inner) => (t ? `<div class="gtitle">${t}</div>` : '') + `<div class="group">${inner}</div>`, sel: () => '' };
const emErr = e => { const p = $('#emerr'); if (p) p.textContent = e.message; };
const redraw = () => { if (ALL[at] === 'start') draw(); };
const gotSync = r => { sync = r; if (r.join.state === 'done') { copied = true; reread(); } redraw(); };
const gotUsb = r => { usb = r; if (r.job?.state === 'restored') { copied = true; reread(); } redraw(); };
const reread = () => Promise.all([api('settings/look').then(v => { look = v; }), api('settings/ai').then(v => { ai = v; })]).catch(() => {});
const syncActs = joinActs(redraw, emErr, gotSync);
const loadUsb = () => api('sys/backup').then(gotUsb).catch(emErr);
const usbActs = PANES.backup.act({ render: redraw, err: emErr, data: () => usb, show: loadUsb, sys: (_s, action, b = {}) => api('sys/backup', { action, ...b }).then(gotUsb).catch(emErr) });
const embedded = () => ALL[at] === 'start' && { sync: syncActs, usb: usbActs }[from];
on('builds', () => from === 'sync' && api('sys/builds').then(r => { const typing = document.activeElement?.matches('#em input'); if (typing) sync = r; else gotSync(r); }).catch(() => {}));
on('backup', () => from === 'usb' && !document.activeElement?.matches('#em input[type=password]') && loadUsb());
setInterval(() => { if (ALL[at] === 'start' && from === 'usb' && !document.activeElement?.matches('#em input') && !usb?.found?.length) loadUsb(); }, 3000);

// Bring Your Things draws itself; it goes on copying while the other steps are shown.
let mv = null, mvState = '';
const mvBox = document.createElement('div');
document.head.append(Object.assign(document.createElement('style'), { textContent: moverCss }));
const startMover = () => { mv ||= mover(mvBox, { changed: v => { const now = v.job?.state || 'open'; if (now !== mvState) { mvState = now; if (now === 'done') reread(); redraw(); } } }); };

function draw() {
  const s = ALL[at];
  $('#dots').innerHTML = steps().map(x => `<i class="${x === s ? 'on' : ''}"></i>`).join('');
  const scroll = $('#em')?.scrollTop || 0;
  const keep = document.activeElement?.id, val = keep && $('#' + keep)?.value;
  $('#step').className = 'step' + (s === 'hello' ? ' hello' : '');
  $('#step').innerHTML = VIEW[s]();
  if (s === 'start' && from === 'mover') $('#em').append(mvBox);
  if ($('#em')) $('#em').scrollTop = scroll;
  if (keep && $('#' + keep)) { $('#' + keep).value = val; $('#' + keep).focus(); }
  $('#back').classList.toggle('hidden', at === 0);
  const nx = $('#next');
  nx.textContent = { hello: 'Get started', tips: next ? 'Set it up' : 'Show me around', start: from === 'mover' && mvState ? { done: 'Continue', running: 'Continue meanwhile', waiting: 'Continue meanwhile', finishing: 'Continue meanwhile' }[mvState] || 'Skip for now' : copied ? 'Continue' : sync?.join.state === 'running' || usb?.job?.state === 'restoring' ? 'Continue meanwhile' : 'Start fresh', account: acct?.user ? 'Continue' : 'Not now', unlock: bioEnrolled() ? 'Continue' : 'Not now', network: online() ? 'Continue' : 'Skip for now',
    ai: started() ? 'Continue' : choice === 'none' ? 'Continue without AI' : 'Download and continue' }[s] || 'Continue';
  $('#skip').classList.toggle('hidden', s !== 'tips');
  nx.disabled = (s === 'ai' && (!models || !wifi || (!started() && choice !== 'none' && !online()))) || (s === 'unlock' && Boolean(bioAdding && !bioAdding.end));
  const pick = models?.models.find(m => m.id === choice);
  if (s === 'account' && recovery) nx.textContent = 'I’ve kept it';
  $('#hint').textContent = s === 'ai' && !started() && pick ? fmtBytes(pick.size) : '';
}

async function go(d) {
  const s = ALL[at];
  if (s === 'start' && d < 0 && from !== 'new' && !copied) { from = 'new'; return draw(); }
  if (s === 'account') recovery = '';
  if (s === 'unlock') {
    if (bioAdding && !bioAdding.end) api('sys/bio', { action: 'stop' }).catch(() => {});
    bioAdding = null; bioGo = null;
  }
  if (d > 0 && s === 'ai' && !started()) {
    $('#next').disabled = true;
    try {
      if (choice === 'none') ai = await api('settings/ai', { enabled: false });      // no "Ask AI" anywhere until it's added
      else {
        ai = await api('settings/ai', { enabled: true });
        models = await api('models', { action: 'download', id: choice, activate: true });
        if (!started()) models = await api('models');
      }
    } catch (e) { $('#hint').textContent = e.message; $('#next').disabled = false; return; }
  }
  if (d > 0 && s === 'tips') {
    if (next === 'phone') api('sys/phone', { action: 'add' }).catch(() => {});      // Settings opens with the code on it
    return finish(next ? { pane: next } : { tour: true });
  }
  do at = Math.max(0, Math.min(ALL.length - 1, at + d)); while (skip(ALL[at]));
  draw();
  $('#next').focus();
}

const finish = b => api('setup/done', b).then(() => host({ type: 'close' }));

// ---------------------------------------------------------------- events
$('#skip').onclick = () => finish({});
$('#next').onclick = () => go(1);
$('#back').onclick = () => go(-1);
$('#step').addEventListener('click', async e => {
  const t = e.target.closest('button'); if (!t) return;
  const em = embedded();
  if (em && t.dataset.k) { $('#emerr').textContent = ''; return em[t.dataset.k]?.(t.dataset.v, t); }
  if (t.dataset.from) {
    from = t.dataset.from;
    if (from === 'new') return go(1);
    $('#next').blur();
    draw();
    if (from === 'mover') startMover();
    else if (from === 'sync') { api('sys/builds').then(gotSync).catch(emErr); syncActs.look(); } else loadUsb();
  }
  if (t.dataset.ac) { acMode = t.dataset.ac; draw(); }
  if (t.dataset.acgo != null) { t.disabled = true; submitAccount(acMode).then(async r => { recovery = r.recovery || ''; acct = await api('sys/account'); draw(); }).catch(x => { t.disabled = false; emErr(x); }); }
  if (t.dataset.next) { next = next === t.dataset.next ? null : t.dataset.next; draw(); }
  if (t.dataset.accent) { look = await api('settings/look', { accent: t.dataset.accent }); draw(); }
  if (t.dataset.join != null) {
    const i = +t.dataset.join, n = wifi.networks[i];
    if (n.secure && !n.saved) { openPw = i; draw(); $('#pwi' + i).focus(); return; }
    t.innerHTML = '<span class="spin"></span>';
    wifi = await api('sys/wifi', { action: 'connect', ssid: n.ssid }).catch(err => (($('#neterr').textContent = err.message), wifi));
    draw();
  }
  if (t.dataset.go != null) {
    const i = +t.dataset.go; t.innerHTML = '<span class="spin"></span>';
    try { wifi = await api('sys/wifi', { action: 'connect', ssid: wifi.networks[i].ssid, password: $('#pwi' + i).value }); openPw = -1; draw(); }
    catch (err) { draw(); $('#neterr').textContent = 'Couldn’t join. Check the password and try again.'; }
  }
  if (t.dataset.wifiOn != null) {
    t.innerHTML = '<span class="spin"></span>';
    wifi = await api('sys/wifi', { action: 'toggle', on: true }).catch(err => (($('#neterr').textContent = err.message), wifi));
    draw();
  }
  if (t.dataset.themePick) { look = await api('settings/look', { theme: t.dataset.themePick }); draw(); }
  if (t.dataset.wp) { look = await api('settings/look', { wallpaper: t.dataset.wp }); draw(); }
  if (t.dataset.m) { choice = t.dataset.m; picked = true; draw(); }
  if (t.dataset.bioRefresh != null) {
    t.disabled = true;
    bio = await api('sys/bio').catch(() => bio);
    draw();
  }
  if (t.dataset.bioCancel != null) { bioGo = null; draw(); }
  if (t.dataset.bioStop != null) {
    const was = bioAdding;
    bioAdding = null;
    if (!was?.end) await api('sys/bio', { action: 'stop' }).catch(() => {});
    bio = await api('sys/bio').catch(() => bio);
    draw();
  }
  if (t.dataset.bioStart) {
    const kind = t.dataset.bioStart;
    const runEnroll = () => {
      bioAdding = { kind, n: 0, of: 0 };
      draw();
      const body = kind === 'finger' ? { action: 'finger-add', finger: 'right-index-finger', key: bioKey } : { action: 'face-add', key: bioKey };
      api('sys/bio', body).catch(err => { bioAdding = { ...bioAdding, end: 'error', error: err.message }; draw(); });
    };
    if (bioKey && Date.now() < bioUntil) runEnroll();
    else { bioGo = runEnroll; draw(); $('#bio-pw')?.focus(); }
  }
});
document.addEventListener('submit', async e => {
  if (e.target.id !== 'setup-bio-pw') return;
  e.preventDefault();
  const btn = $('button', e.target), inp = $('#bio-pw');
  btn.disabled = true;
  try {
    bioKey = (await api('sys/bio', { action: 'password', password: inp.value })).key;
    bioUntil = Date.now() + 280000;
    const fn = bioGo;
    bioGo = null;
    draw();
    fn?.();
  } catch (err) {
    if ($('#bio-err')) $('#bio-err').textContent = err.message;
    inp.value = '';
    btn.disabled = false;
    inp.focus();
  }
});
$('#step').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.id?.startsWith('pwi')) $(`[data-go="${e.target.id.slice(3)}"]`).click(); });
$('#step').addEventListener('change', e => {
  const k = e.target.dataset.k, v = e.target.checked, em = embedded();
  if (em) return k && em[k]?.(e.target.type === 'checkbox' ? v : e.target.value, e.target);
  if (k === 'clip') api('settings/clipboard', { enabled: v }).then(x => (clip = x));
  if (k === 'vision') api('settings/ai', { vision: v }).then(x => (ai = x));
  if (k === 'apps') api('settings/ai', { apps_may_use_ai: v }).then(x => (ai = x));
});
enterPresses($('#step'), '#em');
// Enter goes on, but not past a copy or a backup that was chosen and isn't here yet ("Start fresh" is there for that).
addEventListener('keydown', e => { if (e.key === 'Enter' && e.target === document.body && !(embedded() && !copied)) go(1); });

on('model', d => { const m = models?.models.find(x => x.id === d.id); if (m) { m.job = d.job; if (ALL[at] === 'ai') draw(); } });
on('models', async () => { models = await api('models'); if (ALL[at] === 'ai') draw(); });
on('sys', async d => { if (d.section === 'wifi') { wifi = await api('sys/wifi'); if (ALL[at] === 'network') draw(); } });
on('bio', async m => {
  if (!bioAdding || bioAdding.end || ALL[at] !== 'unlock') return;
  const was = `${bioAdding.n}/${bioAdding.of}/${bioAdding.text}`;
  if (m.stage != null) Object.assign(bioAdding, { n: m.stage, of: m.of, text: '' });
  if (m.step != null) { if (m.step !== bioAdding.n || !bioAdding.text) bioAdding.text = BIO_SAY[m.todo] || ''; Object.assign(bioAdding, { n: m.step, of: m.of }); }
  if (m.hint) bioAdding.text = BIO_SAY[m.hint] || m.hint;
  if (m.end) {
    Object.assign(bioAdding, { end: m.end, error: m.end === 'yes' ? '' : m.error || 'It was stopped.', n: m.end === 'yes' ? bioAdding.of : bioAdding.n });
    if (m.end === 'yes') bio = await api('sys/bio').catch(() => bio);
  }
  if (m.end || was !== `${bioAdding.n}/${bioAdding.of}/${bioAdding.text}`) {
    const old = $('#bio-cam')?.getContext('2d').getImageData(0, 0, 120, 120);
    draw();
    if (old && $('#bio-cam')) $('#bio-cam').getContext('2d').putImageData(old, 0, 0);
  }
  if (m.picture && $('#bio-cam')) {
    const s = atob(m.picture), img = new ImageData(120, 120);
    for (let a = 0, b = 0; a < s.length; a += 3, b += 4) { img.data[b] = s.charCodeAt(a); img.data[b + 1] = s.charCodeAt(a + 1); img.data[b + 2] = s.charCodeAt(a + 2); img.data[b + 3] = 255; }
    $('#bio-cam').getContext('2d').putImageData(img, 0, 0);
  }
});

// Re-scan for networks while the network step is showing and we're offline, and detect newly plugged USB webcams / fingerprint sensors on Mini PCs.
setInterval(async () => {
  if (ALL[at] === 'network' && !online() && openPw < 0) { wifi = await api('sys/wifi').catch(() => wifi); draw(); }
  if (ALL[at] === 'unlock' && !bioAdding && !bioGo && (!bio || (!bio.finger?.device && !bio.face?.camera))) {
    const fresh = await api('sys/bio').catch(() => null);
    if (fresh && (Boolean(fresh.finger?.device) !== Boolean(bio?.finger?.device) || Boolean(fresh.face?.camera) !== Boolean(bio?.face?.camera))) {
      bio = fresh;
      draw();
    }
  }
}, 4000);

// Draw straight away; each piece of information fills in when it arrives (some system tools are slow on first use).
look = {}; ai = {}; clip = {};
{
  const want = new URLSearchParams(location.search).get('step');
  if (want && ALL.includes(want)) at = ALL.indexOf(want);
}
draw(); $('#next').focus();
host({ type: 'ready', title: 'Welcome' });
const fill = (path, set, steps) => api(path).then(v => { set(v); if (steps.includes(ALL[at])) draw(); }).catch(() => {});
fill('setup', v => { user = v.name || ''; }, ['hello']);
api('sys/account').then(v => { acct = v; draw(); }).catch(() => {});
fill('sys/bio', v => { bio = v; }, ['unlock', 'tips']);
fill('settings/look', v => { look = v; }, ['look']);
fill('settings/ai', v => { ai = v; }, ['privacy', 'tips']);
fill('settings/clipboard', v => { clip = v; }, ['privacy']);
fill('models', v => { models = v; }, ['ai', 'privacy', 'tips']).then(() => { if (!models) { models = { models: [], recommended: null }; choice = 'none'; if (ALL[at] === 'ai') draw(); } });
api('sys/wifi').then(v => { wifi = v; }).catch(() => { wifi = { available: false, networks: [] }; }).then(() => { if (['network', 'ai'].includes(ALL[at])) draw(); });

