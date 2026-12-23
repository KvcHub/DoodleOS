// Installer: welcome → region → account → disk → summary → progress → done.  Backend: /api/install/* → doodle-install (root).
import { $, api, on, ic, esc, fmtBytes, followLook, host } from '../../ui/kit.js';
followLook();

const STEPS = ['welcome', 'region', 'account', 'disk', 'summary', 'progress', 'done'];
let at = 0, info = null, disks = null, err = '', unlocking = false;
const P = { locale: 'en_US.UTF-8', layout: 'us', variant: '', timezone: 'UTC', full: '', name: '', host: '', pw: '', pw2: '', autologin: false,
  disk: null, mode: 'erase', encrypt: false, samepw: true, pass: '', touchedName: false, touchedHost: false };

const opt = (v, t, cur) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(t)}</option>`;
const langName = l => { try { const c = l.split('.')[0].replace('_', '-'); return `${new Intl.DisplayNames([c], { type: 'language' }).of(c.split('-')[0])} (${new Intl.DisplayNames(['en'], { type: 'region' }).of(c.split('-')[1])})`; } catch { return l; } };
const slug = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().split(/\s+/)[0]?.replace(/[^a-z0-9]/g, '') || '';
const strength = p => Math.min(4, (p.length >= 8) + (p.length >= 12) + (/[A-Z]/.test(p) && /[a-z]/.test(p)) + (/[\d\W]/.test(p)));
const disk = () => disks?.find(d => d.path === P.disk);
const passphrase = () => (P.samepw ? P.pw : P.pass);

const RESERVED = new Set(['root', 'user', 'guest', 'kiosk', 'doodle', 'daemon', 'bin', 'sys', 'sync', 'games', 'man', 'lp', 'mail', 'news', 'uucp', 'proxy', 'www-data', 'backup', 'list', 'irc', 'nobody', '_apt', '_greetd', '_doodle-face', 'messagebus', 'sshd', 'avahi', 'saned', 'colord', 'polkitd', 'flatpak', 'clamav', 'tss']);

function check(step) {
  if (step === 'account') {
    if (!P.full.trim()) return 'Enter your name.';
    if (/[:,\r\n\0]/.test(P.full)) return 'Names can’t contain : or ,';
    if (!/^[a-z_][a-z0-9_-]{0,31}$/.test(P.name)) return 'Usernames use lowercase letters and numbers, and start with a letter.';
    if (RESERVED.has(P.name)) return 'That username is reserved. Pick another.';
    if (!/^[A-Za-z0-9][A-Za-z0-9-]{0,62}$/.test(P.host)) return 'Computer names use letters, numbers and dashes.';
    if (P.pw.length < 4) return 'Choose a password with at least 4 characters.';
    if (/[\x00-\x1f]/.test(P.pw)) return 'That password has a character that can’t be typed at login.';
    if (P.pw !== P.pw2) return 'The passwords don’t match.';
  }
  if (step === 'disk') {
    if (!P.disk) return 'Choose where to install.';
    if (P.mode === 'free' && disk().free < info.min_bytes) return 'There isn’t enough free space on this disk.';
    if (P.encrypt && passphrase().length < 8) return 'The encryption password needs at least 8 characters.';
    if (P.encrypt && /[\x00-\x1f]/.test(passphrase())) return 'That encryption password has a character that can’t be typed at start-up.';
  }
  return '';
}

const VIEW = {
  welcome: () => `<div class="step hello"><div class="sun">${ic('download')}</div><h1>Install DoodleOS</h1>
    <p class="lead">Put it on this computer. It takes about ten minutes. Or keep trying it first: nothing changes until you choose a disk and press Install.</p>
    <button class="btn ghost" id="try" style="margin-top:6px">Keep trying it</button></div>`,

  region: () => `<h1>Language and region</h1><p class="lead">These also set how dates, times and numbers look.</p>
    <div class="form">
      <label for="lang">Language</label><select class="field" id="lang">${info.languages.map(l => opt(l, langName(l), P.locale)).join('')}</select>
      <label for="layout">Keyboard</label><select class="field" id="layout">${info.layouts.map(l => opt(l.id, l.name, P.layout)).join('')}</select>
      <span></span><input class="field" placeholder="Type here to test your keyboard" aria-label="Keyboard test">
      <label for="tz">Time zone</label><select class="field" id="tz">${info.timezones.map(z => opt(z, z.replace(/_/g, ' ').replace(/\//g, ' / '), P.timezone)).join('')}</select>
    </div>`,

  account: () => { const s = strength(P.pw); return `<h1>Create your account</h1><p class="lead">You’ll use this password to log in and to approve changes to the system.</p>
    <div class="form">
      <label for="full">Your name</label><input class="field" id="full" value="${esc(P.full)}" autocomplete="off" placeholder="Alex Morgan">
      <label for="name">Username</label><input class="field" id="name" value="${esc(P.name)}" autocomplete="off" spellcheck="false">
      <label for="host">Computer name</label><input class="field" id="host" value="${esc(P.host)}" autocomplete="off" spellcheck="false">
      <span class="muted small note">How this computer appears to other devices on your network.</span>
      <label for="pw">Password</label><div><input class="field" type="password" id="pw" value="${esc(P.pw)}"><div class="strength"><i style="width:${s * 25}%;background:${['var(--danger)', 'var(--danger)', '#D4A72C', 'var(--y)', '#9DB35A'][s]}"></i></div></div>
      <label for="pw2">Confirm</label><input class="field" type="password" id="pw2" value="${esc(P.pw2)}">
      <span></span><label class="row" style="font-weight:400"><input type="checkbox" class="switch" id="autologin" ${P.autologin ? 'checked' : ''}> Log in automatically</label>
    </div>`; },

  disk: () => {
    if (!disks) return `<h1>Where should it go?</h1><p class="lead"><span class="spin"></span> Looking at your disks…</p>`;
    const L = info.locked_live_disk;
    const unlock = L ? `<div class="unlock"><span class="lbl"><b>${esc(L.name)}</b> <span class="muted">${fmtBytes(L.size)}</span>${disks.length ? '<small>DoodleOS started from a partition on your internal drive, so the drive is currently in use. Restart into memory mode to unlock and install onto it.</small>' : `<small>${esc(L.kind)}</small>`}</span>
      <button class="btn primary" id="unlock" ${unlocking ? 'disabled' : ''}>${unlocking ? '<span class="spin"></span> Restarting…' : 'Restart &amp; unlock disk'}</button></div>` : '';
    if (!disks.length && L) return `<h1>Your drive is in use</h1><p class="lead">DoodleOS started from a partition on your internal drive, so the drive is currently in use. Restart into memory mode to unlock and install onto it.</p>${unlock}`;
    if (!disks.length) return `<h1>No disk found</h1><p class="lead">There’s no disk with at least ${fmtBytes(info.min_bytes)} to install on. The drive you started from can’t be used.</p>`;
    const d = disk(), other = d?.systems.join(' and ');
    return `<h1>Where should it go?</h1><p class="lead">Choose a disk, then choose what happens to what’s on it.</p>${unlock}
    <div class="choices" role="radiogroup" aria-label="Disk">${disks.map(x => `<button class="disk" role="radio" data-disk="${esc(x.path)}" aria-checked="${x.path === P.disk}">${ic('disk')}
      <span class="lbl"><b>${esc(x.name)}</b> <span class="muted">${fmtBytes(x.size)}</span><small>${esc(x.kind)}${x.systems.length ? ` · has ${esc(x.systems.join(', '))}` : x.parts.length ? ' · has files on it' : ' · empty'}${x.removable ? ' · removable' : ''}</small></span></button>`).join('')}</div>
    ${d ? `<div class="modes" role="radiogroup" aria-label="Install type">
      ${d.free >= info.min_bytes ? `<button class="choice" role="radio" data-mode="free" aria-checked="${P.mode === 'free'}"><span class="radio"></span><span class="lbl"><b>Install alongside${other ? ` ${esc(other)}` : ''}</b><small>Uses the ${fmtBytes(d.free)} of free space. Everything else stays. You pick which one to start each time you turn on.</small></span></button>`
        : d.systems.includes('Windows') ? `<div class="choice" style="opacity:.75"><span class="radio"></span><span class="lbl"><b>Install alongside Windows</b><small>Needs ${fmtBytes(info.min_bytes)} of free space. In Windows, open Disk Management and shrink the C: drive, or use the “install from Windows” script, which does it for you.</small></span></div>` : ''}
      <button class="choice" role="radio" data-mode="erase" aria-checked="${P.mode === 'erase'}"><span class="radio"></span><span class="lbl"><b>Erase this disk and install</b><small>${d.parts.length ? `Deletes everything on it${other ? `, including ${esc(other)}` : ''}.` : 'The disk is empty.'}</small></span></button>
      <div class="group" style="margin-top:4px"><div class="item"><span class="lbl">Encrypt the disk<small>Protects your files if the computer is lost or stolen. You type a password each time it starts.</small></span><input type="checkbox" class="switch" id="encrypt" ${P.encrypt ? 'checked' : ''} aria-label="Encrypt"></div>
      ${P.encrypt ? `<div class="item"><span class="lbl">Use my account password</span><input type="checkbox" class="switch" id="samepw" ${P.samepw ? 'checked' : ''} aria-label="Use my account password"></div>
        ${P.samepw ? '' : `<div class="item"><input class="field" type="password" id="pass" value="${esc(P.pass)}" placeholder="Encryption password (8 or more characters)" aria-label="Encryption password" style="flex:1"></div>`}
        <div class="item"><span class="lbl"><small>If you forget this password, your files can’t be recovered. Nobody can reset it.</small></span></div>` : ''}</div>
    </div>` : ''}`;
  },

  summary: () => { const d = disk(); return `<h1>Ready to install</h1><p class="lead">Check that this looks right.</p>
    <dl class="sum"><dt>Disk</dt><dd>${esc(d.name)} (${fmtBytes(d.size)})</dd>
      <dt>What happens</dt><dd>${P.mode === 'erase' ? 'Erase the disk and install' : `Install alongside ${esc(d.systems.join(' and ') || 'what’s there')} in ${fmtBytes(d.free)} of free space`}</dd>
      <dt>Encryption</dt><dd>${P.encrypt ? 'On' : 'Off'}</dd><dt>Account</dt><dd>${esc(P.full)} (${esc(P.name)})${P.autologin ? ', logs in automatically' : ''}</dd>
      <dt>Computer name</dt><dd>${esc(P.host)}</dd><dt>Language</dt><dd>${esc(langName(P.locale))}, ${esc(info.layouts.find(l => l.id === P.layout)?.name || P.layout)} keyboard</dd>
      <dt>Time zone</dt><dd>${esc(P.timezone.replace(/_/g, ' '))}</dd></dl>
    ${P.mode === 'erase' && d.parts.length ? `<div class="warn">${ic('info')}<span><b>Everything on ${esc(d.name)} will be deleted${d.systems.length ? `, including ${esc(d.systems.join(' and '))}` : ''}.</b> Back up anything you want to keep first.</span></div>` : ''}`; },

  progress: () => { const s = info.state || {}, order = ['disk', 'copy', 'configure', 'boot', 'finish'], cur = order.indexOf(s.step === 'format' ? 'disk' : s.step);
    return `<h1>${s.state === 'error' ? 'Something went wrong' : 'Installing…'}</h1><p class="lead">${s.state === 'error' ? (P.mode === 'free' ? 'This disk is as it was before: everything on it is still there. You can try again.' : 'Nothing was changed on other disks. You can try again.') : 'You can keep using the computer while this runs. Don’t turn it off.'}</p>
    <div class="big-meter"><i style="width:${s.pct || 0}%"></i></div><div class="row muted small"><span>${esc(s.msg || '')}</span><span class="grow"></span><span>${s.pct || 0}%</span></div>
    ${s.state === 'error' ? `<div class="warn">${ic('info')}<span>${esc(s.error)}</span></div>` :
    `<div class="steps">${[['disk', 'Preparing the disk'], ['copy', 'Copying files'], ['configure', 'Setting up your account'], ['boot', 'Making it start up'], ['finish', 'Finishing']].map(([k, t], i) =>
      `<div class="${i < cur ? 'ok' : i === cur ? 'on' : ''}"><span class="dot">${i < cur ? ic('check') : i === cur ? '<span class="spin" style="width:12px;height:12px"></span>' : ''}</span>${t}</div>`).join('')}</div>`}`; },

  done: () => `<div class="step hello"><div class="sun">${ic('check')}</div><h1>All done</h1>
    <p class="lead">Restart to start using it. ${info.state?.removable_hint !== false ? 'If you started from a USB drive, remove it when the screen goes dark.' : ''}</p></div>`,
};

function draw() {
  const s = STEPS[at];
  $('#dots').innerHTML = STEPS.slice(0, 5).map((_, i) => `<i class="${i === Math.min(at, 4) ? 'on' : ''}"></i>`).join('');
  const keep = document.activeElement?.id, pos = document.activeElement?.selectionStart;
  $('#step').className = 'step' + (['welcome', 'done'].includes(s) ? ' hello' : '');
  $('#step').innerHTML = VIEW[s]();
  if (keep && $('#' + keep)) { $('#' + keep).focus(); try { $('#' + keep).setSelectionRange(pos, pos); } catch {} }
  $('#back').classList.toggle('hidden', at === 0 || s === 'progress' || s === 'done');
  const next = $('#next'), st = info?.state?.state;
  next.className = 'btn big ' + (s === 'summary' && P.mode === 'erase' && disk()?.parts.length ? 'danger-solid' : 'primary');
  next.textContent = { welcome: 'Install', summary: 'Install now', progress: st === 'error' ? 'Try again' : 'Installing…', done: 'Restart now' }[s] || 'Continue';
  next.disabled = (s === 'progress' && st !== 'error') || (s === 'disk' && !disks?.length);
  $('#hint').textContent = err;
  $('#hint').style.color = err ? 'var(--danger)' : '';
}

async function go(d) {
  const s = STEPS[at];
  err = d > 0 ? check(s) : '';
  if (err) return draw();
  if (d > 0 && s === 'summary') {
    const plan = { disk: P.disk, mode: P.mode, encrypt: P.encrypt, passphrase: P.encrypt ? passphrase() : '', hostname: P.host, timezone: P.timezone,
      locale: P.locale, layout: P.layout, variant: P.variant, user: { full: P.full.trim(), name: P.name, password: P.pw, autologin: P.autologin } };
    info.state = await api('install/start', plan).catch(e => ({ state: 'error', error: e.message }));
  }
  if (s === 'progress' && d > 0) { at = STEPS.indexOf('summary'); return draw(); }   // try again
  if (s === 'done') return api('install/restart', {});
  if (d > 0 && s === 'welcome' && !P.tzTouched) api('install/info').then(x => {     // the internet may have told where this is by now
    if (x.guess_tz && !P.tzTouched && info.timezones.includes(x.guess_tz) && P.timezone !== x.guess_tz) { P.timezone = x.guess_tz; if (STEPS[at] === 'region') draw(); }
  }).catch(() => {});
  if (d > 0 && s === 'region' && !disks) api('install/disks').then(x => { disks = x; if (!P.disk && x.length) pick(x.find(y => !y.removable) || x[0]); draw(); }).catch(e => { disks = []; err = e.message; draw(); });
  at = Math.max(0, Math.min(STEPS.length - 1, at + d));
  draw();
  $('#step input:not([type=checkbox]),#step select')?.focus();
}
function pick(d) { P.disk = d.path; P.mode = d.free >= info.min_bytes ? 'free' : 'erase'; }

$('#next').onclick = () => go(1);
$('#back').onclick = () => go(-1);
$('#step').addEventListener('click', e => {
  const t = e.target.closest('button'); if (!t) return;
  if (t.id === 'try') return host({ type: 'close' });
  if (t.id === 'unlock') {
    unlocking = true; err = ''; draw();
    return api('install/unlock', {}).catch(e => { unlocking = false; err = e.message; draw(); });
  }
  if (t.dataset.disk) { pick(disks.find(d => d.path === t.dataset.disk)); err = ''; draw(); }
  if (t.dataset.mode) { P.mode = t.dataset.mode; err = ''; draw(); }
});
$('#step').addEventListener('input', e => {
  const id = e.target.id, v = e.target.value;
  if (id === 'full') { P.full = v; if (!P.touchedName) P.name = slug(v); if (!P.touchedHost) P.host = P.name ? `${P.name}-pc` : ''; draw(); }
  if (id === 'name') { P.name = v.toLowerCase(); P.touchedName = true; if (!P.touchedHost) P.host = P.name ? `${P.name}-pc` : ''; }
  if (id === 'host') { P.host = v; P.touchedHost = true; }
  if (id === 'pw') { P.pw = v; const s = strength(v), bar = $('.strength i'); bar.style.width = s * 25 + '%'; bar.style.background = ['var(--danger)', 'var(--danger)', '#D4A72C', 'var(--y)', '#9DB35A'][s]; }
  if (id === 'pw2') P.pw2 = v;
  if (id === 'pass') P.pass = v;
});
$('#step').addEventListener('change', e => {
  const id = e.target.id, v = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
  if (id === 'lang') P.locale = v;
  if (id === 'layout') { P.layout = v; api('sys/region', { action: 'layout', value: v }).catch(() => {}); }   // so the test field types in that layout
  if (id === 'tz') { P.timezone = v; P.tzTouched = true; }
  if (id === 'autologin') P.autologin = v;
  if (id === 'encrypt' || id === 'samepw') { P[id] = v; draw(); }
});
addEventListener('keydown', e => { if (e.key === 'Enter' && !e.target.closest('button,select')) go(1); });

on('install', s => {
  info.state = s;
  if (s.state === 'done') at = STEPS.indexOf('done');
  if (['progress', 'done'].includes(STEPS[at])) draw();
});

(async () => {
  info = await api('install/info').catch(e => ({ error: e.message }));
  if (info.error) { $('#step').innerHTML = `<h1>The installer can’t start</h1><p class="lead">${esc(info.error)}</p>`; $('#foot').classList.add('hidden'); return; }
  const browserLang = (navigator.language || 'en-US').replace('-', '_') + '.UTF-8';
  P.locale = info.languages.includes(browserLang) ? browserLang : info.languages.includes('en_US.UTF-8') ? 'en_US.UTF-8' : info.languages[0];
  P.timezone = info.guess_tz && info.timezones.includes(info.guess_tz) ? info.guess_tz : (info.timezones.includes(Intl.DateTimeFormat().resolvedOptions().timeZone) ? Intl.DateTimeFormat().resolvedOptions().timeZone : 'UTC');
  if (info.state?.state === 'running') at = STEPS.indexOf('progress');
  if (info.state?.state === 'done') at = STEPS.indexOf('done');
  const q = new URLSearchParams(location.search);              // preview helpers: ?step=disk&demo=1
  if (q.get('demo')) Object.assign(P, { full: 'Alex Morgan', name: 'alex', host: 'alex-pc', pw: 'sunny-day-42', pw2: 'sunny-day-42' });
  if (q.get('step') && STEPS.includes(q.get('step'))) {
    at = STEPS.indexOf(q.get('step'));
    if (at >= 3) { disks = await api('install/disks'); pick(disks[0]); }
    if (q.get('step') === 'progress') info.state = { state: 'running', step: 'copy', pct: 46, msg: 'Copying files' };
  }
  draw();
  host({ type: 'ready', title: 'Install' });
})();
