// Settings › Fingerprint & Face. The looking happens in a system service; this page shows what it says.
import { $, api, on, ic, esc } from '../../ui/kit.js';
import { define } from './more.js';

const FINGER = '<svg class="ic" viewBox="0 0 24 24"><path d="M6.200 17.500c.9-1.700 1.300-3.500 1.300-5.500a4.500 4.500 0 0 1 9 0c0 3-.4 5.600-1.300 8M12 12c0 3.600-.8 6.500-2.300 9M4.200 13.500V12a7.800 7.800 0 0 1 13-5.800M19.700 10.500c.2 2.500 0 5-.6 7.500"/></svg>';
const FACE = '<svg class="ic" viewBox="0 0 24 24"><path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M9 9.500v1M15 9.500v1M12 9.500v3.500h-1M9 15.500c1.800 1.300 4.200 1.300 6 0"/></svg>';
const NAME = f => { const [s, ...r] = f.split('-'); return `${s === 'left' ? 'Left' : 'Right'} ${r.join(' ')}`; };
const ALL = ['right-index-finger', 'right-thumb', 'right-middle-finger', 'right-ring-finger', 'right-little-finger', 'left-index-finger', 'left-thumb', 'left-middle-finger', 'left-ring-finger', 'left-little-finger'];
const SAY = { again: 'Once more, a little longer', short: 'Swipe a little slower', center: 'Put the finger in the middle', lift: 'Lift the finger, then touch again', look: 'Look at the camera', closer: 'Come a little closer', dark: 'It’s too dark to see you. Turn on a light.',
  one: 'Only one person at a time, please', straight: 'Look straight at the camera', left: 'Turn your head slowly to the left', right: 'Turn your head slowly to the right', up: 'Now look up a little', down: 'And down a little', flat: 'That looks like a picture, not a person', other: 'Stay in front of the camera', done: 'Done' };
let key = '', until = 0, go = null, adding = null, ctx = null;   // the typed password counts for five minutes; what to do once it's typed; what's being added

const typed = fn => { if (key && Date.now() < until) return fn(); go = fn; ctx.render(true); $('#bio-pw')?.focus(); };
const post = b => api('sys/bio', { key, ...b });
const ring = (part, inner) => `<div class="bioring" style="--p:${Math.round(100 * part)}%">${inner}</div>`;

function sheet(d) {
  if (go) return `<div class="group"><div class="biosheet"><span class="heroic">${ic('lock')}</span><b>Your password, please</b><span class="muted small">So nobody else adds their finger or face while you’re away.</span>
    <form data-bio-pw><input class="field" type="password" id="bio-pw" aria-label="Your password" autocomplete="off"><button class="btn primary">Go on</button></form><p class="err" id="bio-err"></p><button class="btn ghost small" data-k="bi_back">Cancel</button></div></div>`;
  if (!adding) return '';
  const a = adding, f = a.kind === 'finger';
  return `<div class="group"><div class="biosheet" aria-live="assertive">
    ${f ? ring(a.of ? a.n / a.of : 0, FINGER) : ring(a.of ? a.n / a.of : 0, '<canvas id="bio-cam" width="120" height="120" aria-label="What the camera sees"></canvas>')}
    <b>${esc(a.end === 'yes' ? (f ? 'That finger works now' : 'Your face works now') : a.text || (f ? d.finger.device?.swipe ? 'Swipe your finger over the sensor' : 'Touch the sensor, lift, and touch again' : 'Starting the camera…'))}</b>
    <span class="muted small">${a.end === 'yes' ? (f ? 'Lock the screen with Super + L and try it.' : 'Lock the screen with Super + L, wait a few seconds, then press Super and look at the camera.') : f ? `${NAME(a.finger)}${a.of ? ` · ${a.n} of ${a.of}` : ''}. Move it a little each time, so the edges are known too.` : 'No picture is kept, only numbers that describe your face, and they never leave this computer.'}</span>
    ${a.error ? `<p class="err">${esc(a.error)}</p>` : ''}<button class="btn ${a.end === 'yes' ? 'primary' : ''}" data-k="bi_stop">${a.end ? 'OK' : 'Cancel'}</button></div></div>`;
}

define('bio', {
  title: 'Fingerprint & Face', icon: 'lock', after: 'users', keys: 'fingerprint face login unlock touch id face id hello sensor camera recognise biometric password',
  load: () => api('sys/bio'),
  draw: (d, { row, sw, sel, group }) => {
    if (d.none) return group('', row('Not available', esc(d.none)));
    const top = sheet(d); if (top) return top;
    const f = d.finger, c = d.face, free = ALL.filter(x => !f.fingers.includes(x));
    return `<p class="muted" style="margin:-8px 4px 14px">Open this computer without typing. Your password always works too, and after each start you type it once.</p>` +
      (d.why === 'tries' ? '<div class="note2">There were too many wrong tries. Type your password on the lock screen once, then finger and face work again.</div>' : '') +
      group('Fingerprint', !f.device ? row('No fingerprint sensor', c.camera ? 'This computer has none that works with DoodleOS. Use your face instead.' : 'This computer has none that works with DoodleOS.') :
        f.fingers.map(x => `<div class="item"><span class="sq2">${FINGER}</span><span class="lbl">${NAME(x)}</span><button class="btn ghost" data-k="bi_del" data-v="${x}" aria-label="Remove ${NAME(x).toLowerCase()}">${ic('trash')}</button></div>`).join('') +
        (free.length ? `<div class="item"><span class="lbl">${f.fingers.length ? 'Add another finger' : 'Add a finger'}</span>${sel('bi_which', free.map(x => [x, NAME(x)]), free[0])}<button class="btn ${f.fingers.length ? '' : 'primary'}" data-k="bi_add">Add…</button></div>` : '')) +
      (f.device && f.fingers.length ? group('Use the finger for', row('Unlocking', 'The lock screen, and logging in again', sw('bi_unlock', f.use.unlock)) + row('Installing apps and changing settings', 'Instead of typing your password', sw('bi_admin', f.use.admin)) +
        row('Passwords', 'Opens your vault, after you typed the master password once since the last start', sw('bi_vault', f.use.vault))) : '') +
      group('Face', !c.camera ? row('No camera', c.known ? 'Your face is saved. Connect the camera again to use it.' : 'Connect a camera to use your face.') + (c.known ? row('Saved face', '', '<button class="btn ghost" data-k="bi_noface">Remove</button>') : '') :
        c.known ? `<div class="item"><span class="sq2">${FACE}</span><span class="lbl">Your face<small>${c.known_ir ? 'Saved with the infrared camera, so it works in the dark too' : 'Saved with the ordinary camera'}</small></span><button class="btn small" data-k="bi_more" title="With glasses, a beard, other light">Add another look</button><button class="btn ghost" data-k="bi_noface" aria-label="Remove your face">${ic('trash')}</button></div>` +
          row('Unlock with your face', 'The lock screen, and logging in again', sw('bi_face', c.use.unlock)) + (c.known_ir ? '' : row('Ask me to turn my head', 'Safer: a photo can’t do that. Without it, a very good picture of you might open this computer.', sw('bi_turn', c.turn))) :
          row(f.device ? 'Use your face too' : 'Use your face', c.ir ? 'This computer has an infrared camera. It works in the dark and isn’t fooled by photos or screens.' : 'It works with your ordinary camera. To keep photos out, it asks you to turn your head a little.', `<button class="btn ${f.device ? '' : 'primary'}" data-k="bi_face_add">Set up…</button>`)) +
      `<p class="muted small" style="margin:12px 4px">Your face only opens the lock and login screens. A camera also sees you when you don’t mean to say yes, so installing apps and Passwords still ask for ${f.device ? 'your finger or ' : ''}your password. Everything stays on this computer.</p>`;
  },
  act: c => { ctx = c; const { data, render, err, show } = c;
    const put = b => typed(() => post({ action: 'set', ...b }).then(r => { Object.assign(data(), r); render(true); }).catch(e => { err(e); show(true); }));
    const start = (kind, b) => typed(() => { adding = { kind, n: 0, of: 0, ...b }; render(true); post({ action: kind + '-add', ...b }).catch(e => { adding = { ...adding, end: 'error', error: e.message }; render(true); }); });
    const drop = (b, q) => confirm(q) && typed(() => post(b).then(r => { Object.assign(data(), r); render(true); }).catch(e => { err(e); show(true); }));
    return { bi_which: () => {}, bi_add: () => start('finger', { finger: $('[data-k=bi_which]').value }), bi_del: x => drop({ action: 'finger-remove', finger: x }, `Remove your ${NAME(x).toLowerCase()}?`),
      bi_unlock: v => put({ finger: { unlock: v } }), bi_admin: v => put({ finger: { admin: v } }), bi_vault: v => put({ finger: { vault: v } }), bi_face: v => put({ face: { unlock: v } }),
      bi_turn: v => v || confirm('Without turning your head, a very good picture of you might open this computer. Switch it off anyway?') ? put({ face: { turn: v } }) : render(true),
      bi_face_add: () => start('face', {}), bi_more: () => start('face', { more: true }), bi_noface: () => drop({ action: 'face-remove' }, 'Forget your face on this computer?'),
      bi_back: () => { go = null; render(true); }, bi_stop: () => { const was = adding; adding = null; if (!was?.end) api('sys/bio', { action: 'stop' }).catch(() => {}); show(true); } }; },
});

document.addEventListener('submit', async e => {
  if (!e.target.matches('[data-bio-pw]')) return;
  e.preventDefault(); const b = $('button', e.target), p = $('#bio-pw'); b.disabled = true;
  try { key = (await api('sys/bio', { action: 'password', password: p.value })).key; until = Date.now() + 280000; const f = go; go = null; ctx.render(true); f(); }
  catch (x) { $('#bio-err').textContent = x.message; p.value = ''; b.disabled = false; p.focus(); }
});
on('bio', m => {
  if (!adding || adding.end || location.hash !== '#bio') return;
  const was = `${adding.n}/${adding.of}/${adding.text}`;
  if (m.stage != null) Object.assign(adding, { n: m.stage, of: m.of, text: '' });
  if (m.step != null) { if (m.step !== adding.n || !adding.text) adding.text = SAY[m.todo] || ''; Object.assign(adding, { n: m.step, of: m.of }); }
  if (m.hint) adding.text = SAY[m.hint] || m.hint;
  if (m.end) Object.assign(adding, { end: m.end, error: m.end === 'yes' ? '' : m.error || 'It was stopped.', n: m.end === 'yes' ? adding.of : adding.n });
  if (m.end || was !== `${adding.n}/${adding.of}/${adding.text}`) { const old = $('#bio-cam')?.getContext('2d').getImageData(0, 0, 120, 120); ctx.render(true); if (old && $('#bio-cam')) $('#bio-cam').getContext('2d').putImageData(old, 0, 0); }
  if (m.picture && $('#bio-cam')) {
    const s = atob(m.picture), i = new ImageData(120, 120);
    for (let a = 0, b = 0; a < s.length; a += 3, b += 4) { i.data[b] = s.charCodeAt(a); i.data[b + 1] = s.charCodeAt(a + 1); i.data[b + 2] = s.charCodeAt(a + 2); i.data[b + 3] = 255; }
    $('#bio-cam').getContext('2d').putImageData(i, 0, 0);
  }
});
addEventListener('hashchange', () => { if (adding && !adding.end) api('sys/bio', { action: 'stop' }).catch(() => {}); adding = null; go = null; });
addEventListener('pagehide', () => { if (adding && !adding.end) api('sys/bio', { action: 'stop' }).catch(() => {}); });
