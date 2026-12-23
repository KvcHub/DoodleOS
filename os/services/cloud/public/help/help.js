// The helper's side of DoodleOS Remote Help. The letters of the code never go to the server: they turn into a key here, both
// computers prove to each other that they know it, and everything after that is locked with a fresh key (ECDH + AES-GCM).
const $ = id => document.getElementById(id), enc = new TextEncoder(), dec = new TextDecoder(), S = crypto.subtle;
const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b))), ub = t => Uint8Array.from(atob(t), c => c.charCodeAt(0));
const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of a) { o.set(x, i); i += x.length; } return o; };
// where keys are on a keyboard (linux/input-event-codes.h), by the name browsers give the place, so every layout works
const CODES = { Escape: 1, Minus: 12, Equal: 13, Backspace: 14, Tab: 15, BracketLeft: 26, BracketRight: 27, Enter: 28, ControlLeft: 29, Semicolon: 39, Quote: 40, Backquote: 41, ShiftLeft: 42, Backslash: 43, Comma: 51, Period: 52, Slash: 53, ShiftRight: 54, NumpadMultiply: 55, AltLeft: 56, Space: 57, CapsLock: 58, Numpad7: 71, Numpad8: 72, Numpad9: 73, NumpadSubtract: 74, Numpad4: 75, Numpad5: 76, Numpad6: 77, NumpadAdd: 78, Numpad1: 79, Numpad2: 80, Numpad3: 81, Numpad0: 82, NumpadDecimal: 83, IntlBackslash: 86, F11: 87, F12: 88, NumpadEnter: 96, ControlRight: 97, NumpadDivide: 98, AltRight: 100, Home: 102, ArrowUp: 103, PageUp: 104, ArrowLeft: 105, ArrowRight: 106, End: 107, ArrowDown: 108, PageDown: 109, Insert: 110, Delete: 111, MetaLeft: 125, MetaRight: 126, ContextMenu: 127 };
[...'1234567890'].forEach((d, i) => { CODES['Digit' + d] = 2 + i; }); [...'QWERTYUIOP'].forEach((c, i) => { CODES['Key' + c] = 16 + i; }); [...'ASDFGHJKL'].forEach((c, i) => { CODES['Key' + c] = 30 + i; }); [...'ZXCVBNM'].forEach((c, i) => { CODES['Key' + c] = 44 + i; }); for (let i = 1; i < 11; i++) CODES['F' + i] = 58 + i;

let ws, box, control = false, down = new Set(), sending = Promise.resolve(), coming = Promise.resolve();
const hmac = async (k, ...d) => new Uint8Array(await S.sign('HMAC', await S.importKey('raw', k, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']), cat(...d)));
const nonce = n => { const b = new Uint8Array(12); new DataView(b.buffer).setBigUint64(4, BigInt(n)); return b; };
const say = d => { sending = sending.then(async () => { if (box && ws.readyState === 1) ws.send(await S.encrypt({ name: 'AES-GCM', iv: nonce(++box.out) }, box.me, cat(enc.encode('J'), enc.encode(JSON.stringify(d))))); }); };

$('f').addEventListener('submit', async e => {
  e.preventDefault();
  const room = $('room').value.replace(/\D/g, ''), secret = $('secret').value.toUpperCase().replace(/[^A-Z0-9]/g, ''), btn = e.target.querySelector('button');
  if (room.length !== 6 || secret.length !== 8) { $('msg').textContent = 'The code has six digits and eight letters.'; return; }
  btn.disabled = true; $('msg').textContent = 'Connecting…';
  const stop = m => { $('msg').textContent = m; btn.disabled = false; $('view').hidden = true; $('start').hidden = false; box = null; control = false; down.clear(); };
  const ck = new Uint8Array(await S.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', iterations: 200000, salt: enc.encode('doodle-help|' + room) }, await S.importKey('raw', enc.encode(secret), 'PBKDF2', false, ['deriveBits']), 256));
  const me = await S.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, false, ['deriveBits']), v = new Uint8Array(await S.exportKey('raw', me.publicKey));
  let h, opened = false, said = '', ready;
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/v1/help/${room}?role=viewer`); ws.binaryType = 'arraybuffer';
  ws.onopen = () => { opened = true; ws.send(JSON.stringify({ pub: b64(v) })); };
  ws.onclose = () => stop(said || (!opened ? 'Nobody is sharing with that number, or somebody is helping already. Ask for a new code.' : box ? 'The help session ended.' : 'That didn’t work. Ask for a new code.'));
  ws.onmessage = m => { coming = coming.then(() => got(m.data)).catch(() => { said ||= 'Something on the line didn’t fit together, so it was ended.'; ws.close(); }); };
  async function got(x) {
    if (typeof x === 'string') {
      const d = JSON.parse(x);
      if (d.no) { said = d.no; ws.close(); }
      else if (d.relay === 'left') { said = 'The help session ended.'; ws.close(); }
      else if (d.pub && !h) { h = ub(d.pub); ready = S.deriveBits({ name: 'ECDH', public: await S.importKey('raw', h, { name: 'ECDH', namedCurve: 'P-256' }, false, []) }, me.privateKey, 256).then(s => new Uint8Array(s)); ws.send(JSON.stringify({ proof: b64(await hmac(ck, enc.encode('viewer|'), h, v)) })); }
      else if (d.proof && h && !box) {
        if (b64(await hmac(ck, enc.encode('host|'), h, v)) !== d.proof) { said = 'This isn’t the computer the code is from, so the connection was ended.'; return ws.close(); }
        const shared = await ready, key = async (w, use) => S.importKey('raw', await hmac(ck, enc.encode('doodle-help|' + w), shared, h, v), 'AES-GCM', false, [use]);
        box = { me: await key('viewer', 'encrypt'), you: await key('host', 'decrypt'), out: 0, inn: 0 };
        $('start').hidden = true; $('view').hidden = false; $('msg').textContent = ''; btn.disabled = false; $('secret').value = ''; mode(false); note('Waiting for the picture…');
      }
      return;
    }
    const b = new Uint8Array(await S.decrypt({ name: 'AES-GCM', iv: nonce(++box.inn) }, box.you, x));
    if (b[0] === 70) {
      const p = await createImageBitmap(new Blob([b.subarray(1)], { type: 'image/jpeg' })), c = $('c'); if (c.width !== p.width || c.height !== p.height) { c.width = p.width; c.height = p.height; }
      c.getContext('2d').drawImage(p, 0, 0); p.close(); note(''); say({ t: 'ack' });
    } else { const d = JSON.parse(dec.decode(b.subarray(1))); if (d.t === 'control') mode(d.on, !d.on); if (d.t === 'locked') note('Their screen is locked. The picture comes back when they unlock it.'); }
  }
});
function note(t) { $('over').textContent = t; $('over').hidden = !t; }
function mode(on, answered) { control = on; down.clear(); $('stage').classList.toggle('on', on); $('st').textContent = on ? 'You can use their mouse and keyboard' : 'You can see their screen'; $('ctl').disabled = false; $('ctl').textContent = on ? 'Stop controlling' : answered ? 'Ask again' : 'Ask to use mouse and keyboard'; if (on) $('stage').focus(); }
$('ctl').onclick = () => { if (control) { say({ t: 'drop' }); mode(false); } else { say({ t: 'want' }); $('ctl').disabled = true; $('ctl').textContent = 'Asked. Waiting for their yes…'; } };
$('end').onclick = () => ws.close(); $('full').onclick = () => $('stage').requestFullscreen?.().then(() => navigator.keyboard?.lock?.()).catch(() => {});
const at = e => { const r = $('c').getBoundingClientRect(), f = (x, o, s) => Math.max(0, Math.min(65535, Math.round((x - o) / s * 65535))); return { x: f(e.clientX, r.left, r.width), y: f(e.clientY, r.top, r.height) }; };
let next = null; const move = e => { const go = !next; next = at(e); if (go) setTimeout(() => { if (next) say({ t: 'move', ...next }); next = null; }, 25); };
const st = $('stage');
st.addEventListener('pointermove', e => control && move(e));
st.addEventListener('pointerdown', e => { if (!control) return; e.preventDefault(); st.focus(); st.setPointerCapture(e.pointerId); next = null; say({ t: 'move', ...at(e) }); say({ t: 'btn', b: e.button, down: true }); });
st.addEventListener('pointerup', e => control && say({ t: 'btn', b: e.button, down: false }));
st.addEventListener('contextmenu', e => e.preventDefault());
st.addEventListener('wheel', e => { if (!control) return; e.preventDefault(); const k = e.deltaMode ? 20 : .5; say({ t: 'wheel', dx: Math.round(e.deltaX * k), dy: Math.round(e.deltaY * k) }); }, { passive: false });
st.addEventListener('keydown', e => { const c = CODES[e.code]; if (!control || !c) return; e.preventDefault(); if (down.has(c)) return; down.add(c); say({ t: 'key', c, down: true }); });
st.addEventListener('keyup', e => { const c = CODES[e.code]; if (!control || !c) return; e.preventDefault(); down.delete(c); say({ t: 'key', c, down: false }); });
const up = () => { for (const c of down) say({ t: 'key', c, down: false }); down.clear(); }; st.addEventListener('blur', up); addEventListener('blur', up);
