// Doodle Phone Connect: this is what the pages (app.js) call `Phone`. One way in: scan the code on the computer, put the
// page on the Home Screen, open it from there, allow what it asks, done.
// In the same network the link goes straight to the computer over WebRTC (services/doodled/phoneweb.py explains it). From anywhere else,
// and while it's being added, the DoodleOS cloud hands it on, locked (phonerelay.py). Nothing else is loaded or sent: see
// Content-Security-Policy in index.html.
(() => {
  const K = 'doodle.', PIECE = 16000, APPLE = /iPhone|iPad|iPod/.test(navigator.userAgent) || navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1;
  const PHONE = APPLE || /Android|Mobile/.test(navigator.userAgent), CLOUD = 'https://doodleos-cloud.kvchub.com';
  const home = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''), b64 = b => btoa(String.fromCharCode(...new Uint8Array(b)));
  const sha = b => crypto.subtle.digest('SHA-256', b), text = s => new TextEncoder().encode(s);
  const get = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, put = (k, v) => localStorage.setItem(k, JSON.stringify(v));
  let known = get('computers', {}), target = null, searching = false, error = '', on = get('on', true), does = { clipboard: true, ...get('does', {}) };
  let cur = null, me, pub, key, link = null, asked = null, media = {}, files = [], waiting = {}, paste = null, seen = get('seen', null), trying = false, streams = {}, no = 0, timer;
  let next = 0, pause = 4000, install = null, installed = false, pushKey = '', outgoing = 0;
  const secret = {};                                                 // what the codes turn into: takes a moment, so only once

  // ---- our key: made once, and the browser never gives it away
  const db = f => new Promise((ok, bad) => { const o = indexedDB.open('doodle', 1); o.onupgradeneeded = () => o.result.createObjectStore('k'); o.onerror = () => bad(o.error); o.onsuccess = () => { const q = f(o.result.transaction('k', 'readwrite').objectStore('k')); q.onsuccess = () => ok(q.result); q.onerror = () => bad(q.error); }; });
  async function who() {
    if (me) return;
    key = await db(s => s.get('key'));
    if (!key) { key = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify']); await db(s => s.put(key, 'key')); navigator.storage?.persist?.(); }
    pub = await crypto.subtle.exportKey('spki', key.publicKey);
    me = hex(await sha(pub)).slice(0, 32);
  }
  const name = () => /iPad/.test(navigator.userAgent) || APPLE && navigator.platform === 'MacIntel' ? 'iPad' : APPLE ? 'iPhone' : /Android/.test(navigator.userAgent) ? 'Android phone' : 'Phone';

  // ---- what the computer's QR code holds: the code, or its address when it isn't allowed to use the cloud
  const codeOf = s => { const c = String(s || '').split('#').pop().toUpperCase().replace(/[^A-Z0-9]/g, ''); return /^[A-HJKMNP-TV-Z2-9]{20}$/.test(c) ? c : ''; };
  const near = q => /^(10|127|192\.168|172\.(1[6-9]|2\d|3[01])|169\.254)\.[\d.]{3,11}$/.test(q.h || '') && /^[\w-]{43}$/.test(q.f || '') && /^\d{4,5}$/.test(q.p || '') ? { h: q.h, f: q.f, p: +q.p, m: /^[\w-]{1,63}$/.test(q.m || '') ? q.m : '' } : null;
  function read(u) {
    const c = codeOf(u); if (c) return { code: c, name: 'your computer' };
    const q = Object.fromEntries(new URLSearchParams(String(u).slice(String(u).indexOf('#') + 1))), n = near(q);
    return n && { ...n, name: (q.n || 'Computer').slice(0, 40) };
  }
  const hexOf = f => hex(Uint8Array.from(atob(f.replace(/-/g, '+').replace(/_/g, '/')), x => x.charCodeAt(0)));

  // ---- a line to the computer. Two kinds, the same words on both: `out` says something, `hang` ends it
  function line(way, t) {
    const l = { way, t, inbox: '', first: true, full: 0, q: Promise.resolve(), out: null, hang: () => {}, ready: () => {} };
    l.heard = d => { l.q = l.q.then(() => hear(l, d)).catch(e => { console.error(e); if (l.first !== false) end(l); }); };
    return l;
  }
  async function hear(l, d) {
    if (typeof d !== 'string') { if (l === cur) piece(d); return; }
    l.inbox += d;
    const x = l.inbox.split('\n'); l.inbox = x.pop();
    for (const s of x) {
      const p = JSON.parse(s);
      if (l.first) await greet(l, p.body); else if (l === cur) { try { await got(p); } catch (z) { console.error(z); } }
    }
  }
  async function greet(l, b) {
    const f = l.way === 'near' ? l.f : String(b.print), k = known[b.deviceId];
    if (!/^[0-9a-f]{64}$/.test(f) || !l.t.code && k?.f && hexOf(k.f) !== f) throw new Error('another computer');
    const sig = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key.privateKey, text(`doodle-web-1|${b.nonce}|${f}|${l.mark}`));      // f is what we really talk to: the line checked it
    l.first = false;
    if (cur && cur !== l) { const old = cur; cur = null; old.hang(); }
    cur = l; asked = null;
    link = { id: b.deviceId, name: String(b.deviceName || l.t.name).slice(0, 40), ip: l.t.h || '', f, t: l.t, far: l.way === 'far', state: link?.id === b.deviceId ? link.state : {} };
    send('identity', { deviceId: me, deviceName: name(), protocolVersion: 1, deviceType: /iPad/.test(name()) ? 'tablet' : 'phone', os: 'web', pub: b64(pub), sig: b64(sig), incomingCapabilities: ['ask', 'answer', 'event', 'clipboard', 'clipboard.image', 'share.request', 'findmyphone.request', 'ping', 'mpris'] });
    l.ready(true);
    if (l.t.code) { asked = { sure: true }; send('pair', { pair: true, timestamp: Math.floor(Date.now() / 1000) }); }      // the code from its screen says it all: nothing to compare
    else if (known[link.id]) linked(); else searching = true;
    changed();
  }
  function end(l) { try { l.hang(); } catch { /* closed */ } l.ready(false); if (l === cur) lost(); }
  function lost() {
    const l = cur; cur = null; try { l?.hang(); } catch { /* closed */ }
    link = asked = null; for (const w of Object.values(waiting)) w(new Error('The computer went away.')); waiting = {};
    for (const i in streams) { files = files.filter(f => f !== streams[i].file); } streams = {}; next = Date.now() + 1000; changed();
  }

  // in the same network: straight to it
  async function direct(t, ms) {
    const c = new RTCPeerConnection({ iceServers: [] }), d = c.createDataChannel('doodle'), l = line('near', t), f = l.f = hexOf(t.f);
    d.binaryType = 'arraybuffer';
    const over = new Promise(r => { l.ready = r; });
    l.hang = () => { try { d.close(); c.close(); } catch { /* closed */ } };
    l.out = x => d.send(x); Object.defineProperty(l, 'full', { get: () => d.bufferedAmount });
    const o = await c.createOffer();
    await c.setLocalDescription(o);
    const mid = /a=mid:(\S+)/.exec(o.sdp)[1], hosts = [t.h, ...(t.m ? [t.m + '.local'] : [])];
    l.mark = /a=fingerprint:sha-256 ([0-9A-F:]+)/i.exec(o.sdp)[1].replace(/:/g, '').toLowerCase();
    await c.setRemoteDescription({ type: 'answer', sdp: ['v=0', 'o=- 1 1 IN IP4 0.0.0.0', 's=-', 't=0 0', 'a=group:BUNDLE ' + mid, 'a=ice-lite', 'm=application 9 UDP/DTLS/SCTP webrtc-datachannel', 'c=IN IP4 0.0.0.0', 'a=mid:' + mid,
      'a=ice-ufrag:' + f.slice(0, 8), 'a=ice-pwd:' + f.slice(8, 40), 'a=fingerprint:sha-256 ' + f.match(/../g).join(':').toUpperCase(), 'a=setup:passive', 'a=sctp-port:5000', 'a=max-message-size:65536',
      ...hosts.map((h, i) => `a=candidate:${i + 1} 1 udp ${2113937151 - i} ${h} ${t.p} typ host`), 'a=end-of-candidates', ''].join('\r\n') });
    c.onconnectionstatechange = () => { if (['failed', 'closed', 'disconnected'].includes(c.connectionState)) end(l); };
    d.onclose = () => end(l); d.onmessage = e => l.heard(e.data);
    const w = setTimeout(() => { if (l !== cur) end(l); }, ms);
    const ok = await over; clearTimeout(w); return ok;
  }
  // from anywhere: the cloud hands it on. It can't read it: both sides make the key from the code
  async function far(t) {
    const code = t.code || t.far, { derivePairingKeys, openTunnel } = await import('./crypto.js');
    const { channelId, rawKey } = secret[code] ??= await derivePairingKeys(code, 'doodle-phone-relay'), l = line('far', t);
    const over = new Promise(r => { l.ready = r; });
    const tun = await openTunnel({
      base: CLOUD, path: `/v1/phone/${channelId}`, role: 'phone', peerRole: 'computer', firstRole: 'computer', preSharedKey: rawKey, domain: 'doodle-phone-relay',
      onReady: m => { l.mark = m; }, onJson: m => { if (typeof m.t === 'string') l.heard(m.t); }, onBinary: b => l.heard(b.slice().buffer), onClose: () => end(l),
    });
    l.hang = () => tun.close();
    l.out = x => { const n = x.length ?? x.byteLength; l.full += n; (typeof x === 'string' ? tun.sendJson({ t: x }) : tun.sendBytes(new Uint8Array(x))).finally(() => { l.full -= n; }); };
    const w = setTimeout(() => { if (l !== cur) end(l); }, 15000);
    const ok = await over; clearTimeout(w); return ok;
  }

  // ---- calling
  const step = () => !home && !PHONE ? 'desk' : !home ? 'install' : searching && Object.keys(known).length && !target || !target && !Object.keys(known).length ? 'code' : !get('allowed', false) ? 'allow' : target && !paired() ? 'join' : '';
  async function call(t) {
    if (trying || cur || !on || document.hidden || step() && step() !== 'join') return;
    trying = true;
    let ok = false;
    try {
      await who();
      if (t.h && !t.code) ok = await direct(t, t.far ? 4500 : 12000);
      if (!ok && !cur && (t.code || t.far)) ok = await far(t);
    } catch (e) { console.error(e); }
    trying = false;
    pause = ok ? 4000 : Math.min(60000, pause * 1.6); next = Date.now() + pause;
    if (!ok && t === target) { error = t.code ? 'That didn’t work. Is “Connect a phone” still open on the computer? It shows a new code each time.' : `${t.name} doesn’t answer. Is this phone in the same Wi-Fi?`; if (t.code) next = Date.now() + 20000; }
    changed();
  }
  const latest = () => Object.values(known).sort((a, b) => (b.last || 0) - (a.last || 0))[0];
  function retry(now) { if (cur || !on || document.hidden || !now && Date.now() < next) return; if (now) pause = 4000; const t = target || (searching ? null : latest()); if (t) call(t); }
  // home again, or just added: straight is faster, so it changes over by itself
  async function closer() {
    const t = link && known[link.id];
    if (trying || !link?.far || !t?.h || document.hidden || Object.keys(streams).length || outgoing) return;
    if (Object.keys(waiting).length) return setTimeout(closer, 3000);
    trying = true; try { await direct(t, 4000); } catch (e) { console.error(e); } trying = false; changed();
  }
  const paired = () => link && known[link.id];
  function linked() {
    const l = link, t = l.t; error = '';
    known[l.id] = { ...known[l.id], ...(t.h ? { h: t.h, p: t.p, m: t.m } : {}), f: btoa(String.fromCharCode(...l.f.match(/../g).map(x => parseInt(x, 16)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''), name: l.name, last: Date.now() };
    put('computers', known); if (t.code) { put('used', t.code); put('code', ''); l.t = known[l.id]; }
    target = null; searching = false; changed(); ask('info', {}).then(d => { l.state = d; changed(); }, () => {}); copied();
  }

  // ---- notifications: the computer sends them itself, through Apple's or Google's push service, locked for this phone
  let subs = Promise.resolve();                                                 // one after the other: two at once give an address that's dead already
  const subscribe = () => { subs = subs.then(register); };
  async function register() {
    try {
      if (!pushKey || !paired() || window.Notification?.permission !== 'granted') return;
      const r = await navigator.serviceWorker.ready, k = Uint8Array.from(atob(pushKey.replace(/-/g, '+').replace(/_/g, '/')), x => x.charCodeAt(0));
      let s = await r.pushManager.getSubscription();
      if (s && hex(s.options.applicationServerKey) !== hex(k)) { await s.unsubscribe(); s = null; }
      s ??= await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: k });
      for (let i = 0; i < 40 && !paired(); i++) await new Promise(r => setTimeout(r, 250));      // it may be changing over to the straight line right now
      const j = s.toJSON(); send('push', { endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth });
    } catch (e) { console.info('no notifications here:', e.message); }
  }
  async function allow() {                                                       // one tap, and the phone asks for each thing
    try { if (window.Notification && 'PushManager' in window && Notification.permission === 'default') await Notification.requestPermission(); } catch { /* not here */ }
    if (!APPLE) { try { await navigator.clipboard.read(); } catch { /* said no, or nothing on it */ } }
    put('allowed', true); subscribe(); next = 0; retry(true);
  }

  // ---- the code with the camera, inside this page
  async function scan() {
    let cam;
    try { cam = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } }); } catch { return window.toast?.('The camera isn’t allowed. Type the code instead.'); }
    const o = document.createElement('div'); o.className = 'scan'; o.innerHTML = '<video playsinline muted></video><i></i><p>Point it at the code on the computer</p><button class="b">Cancel</button>';
    document.body.append(o);
    const v = o.querySelector('video'), c = document.createElement('canvas'), x = c.getContext('2d', { willReadFrequently: true }), stop = () => { cam.getTracks().forEach(t => t.stop()); o.remove(); };
    o.querySelector('button').onclick = stop; v.srcObject = cam; v.play().catch(() => {});
    let see = null;
    if (window.BarcodeDetector && (await BarcodeDetector.getSupportedFormats().catch(() => [])).includes('qr_code')) { const d = new BarcodeDetector({ formats: ['qr_code'] }); see = async () => (await d.detect(c))[0]?.rawValue; }
    else {
      if (!window.jsQR) await new Promise((ok, bad) => { const s = document.createElement('script'); s.src = 'qr.js'; s.onload = ok; s.onerror = bad; document.head.append(s); }).catch(() => { stop(); window.toast?.('That needs the internet. Type the code instead.'); });
      see = async () => window.jsQR(x.getImageData(0, 0, c.width, c.height).data, c.width, c.height, { inversionAttempts: 'dontInvert' })?.data;
    }
    while (o.isConnected) {
      if (v.videoWidth) {
        const k = Math.min(1, 720 / Math.max(v.videoWidth, v.videoHeight)); c.width = v.videoWidth * k; c.height = v.videoHeight * k; x.drawImage(v, 0, 0, c.width, c.height);
        const s = await see().catch(() => ''), t = s && read(s);
        if (t) { stop(); navigator.vibrate?.(40); aim(t); return; }
        if (s) window.toast?.('That’s another code. It’s in Settings › Phone on the computer.');
      }
      await new Promise(r => setTimeout(r, 160));
    }
  }
  function aim(t) { error = ''; if (cur) lost(); target = t; searching = true; if (t.code) put('code', t.code); next = 0; retry(true); changed(); }

  // ---- messages
  function send(kind, body, more) { if (!cur || cur.first) throw new Error('The computer isn’t connected.'); const s = JSON.stringify({ id: Date.now(), type: K + kind, body, ...more }) + '\n'; for (let i = 0; i < s.length; i += PIECE / 2) cur.out(s.slice(i, i + PIECE / 2)); }
  const ask = (what, body, n = 'w' + ++no, secs = 30) => new Promise((ok, bad) => {
    const t = setTimeout(() => done(new Error('The computer didn’t answer.')), secs * 1000), done = waiting[n] = a => { clearTimeout(t); delete waiting[n]; a instanceof Error ? bad(a) : a.ok ? ok(a.data) : bad(new Error(a.error || 'That didn’t work.')); };
    try { send('ask', { ...body, n, what }); } catch (e) { done(e); }
  });
  const letters = async t => { const a = Uint8Array.from(link.f.match(/../g), x => parseInt(x, 16)), b = new Uint8Array(pub); let i = 0; while (i < a.length && i < b.length && a[i] === b[i]) i++; const l = (a[i] ?? -1) > (b[i] ?? -1) ? [a, b] : [b, a]; return hex(await sha(await new Blob([...l, String(t)]).arrayBuffer())).slice(0, 8).toUpperCase(); };
  async function got(p) {
    const b = p.body || {}, k = String(p.type).slice(K.length);
    if (k === 'bye') { const t = link?.t; if (t && known[link.id]) { delete known[link.id]; put('computers', known); } const c = t?.code; if (!c) target = null; error = c ? 'The computer stopped waiting. Open “Connect a phone” on it again.' : 'The computer doesn’t know this phone any more. Connect it again.'; lost(); next = Date.now() + 20000; return; }
    if (k === 'pair') {
      if (!b.pair) { if (known[link.id]) { delete known[link.id]; put('computers', known); } else if (asked) error = 'The computer said no.'; asked = null; return changed(); }
      if (asked && !asked.them) { asked = null; return linked(); }
      if (Math.abs(b.timestamp - Date.now() / 1000) > 1800) { error = 'The clocks of the phone and the computer don’t match.'; send('pair', { pair: false }); return changed(); }
      delete known[link.id]; asked = { key: await letters(b.timestamp), stamp: b.timestamp, them: true }; return changed();
    }
    if (!paired()) return;
    if (k === 'way') {                                                            // how to find it next time: in the same network, and from anywhere
      Object.assign(known[link.id], near({ ...b.near, p: String(b.near?.p || '') }) || {}, { far: codeOf(b.far) }); put('computers', known);
      pushKey = /^[\w-]{87}$/.test(b.push || '') ? b.push : ''; subscribe(); return setTimeout(closer, 300);
    }
    if (k === 'answer') waiting[b.n]?.(b);
    else if (k === 'ask') send('answer', { n: b.n, ok: false, error: 'The phone can’t do that.' });
    else if (k === 'event') { if (b.what === 'ai') window.ai?.(JSON.stringify({ n: b.n, t: b.t })); }
    else if (k === 'clipboard') { if (does.clipboard && typeof b.content === 'string') take({ text: b.content }); }
    else if (k === 'share.request') {
      if (b.text) return take({ text: b.text });
      if (b.url) { if (/^https?:\/\//.test(b.url) && confirm(`Open this page?\n\n${b.url}`)) window.open(b.url, '_blank', 'noopener'); return; }
      const f = { id: 'f' + ++no, name: String(b.filename).slice(0, 120), size: p.payloadSize, pct: 0 };
      streams[p.payloadTransferInfo.stream] = { file: f, n: 0, l: [], clip: b.to === 'clipboard' };
      if (b.to !== 'clipboard') { files = [f, ...files].slice(0, 12); changed(); }
    } else if (k === 'findmyphone.request') ring();
    else if (k === 'ping') window.toast?.(b.message || 'Ping! The link works.');
    else if (k === 'mpris') { if (b.playerList) media = { ...media, list: b.playerList }; else if (b.player) media = { ...media, now: b }; changed(); }
  }
  function piece(d) {
    const s = streams[new DataView(d).getUint32(0)]; if (!s) return;
    s.l.push(d.slice(4)); s.n += d.byteLength - 4;
    const pct = Math.floor(s.n * 100 / s.file.size);
    if (s.n >= s.file.size) {
      delete streams[new DataView(d).getUint32(0)];
      const e = s.file.name.split('.').pop().toLowerCase(), type = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', gif: 'image/gif', pdf: 'application/pdf', txt: 'text/plain', mp4: 'video/mp4', mp3: 'audio/mpeg' }[e] || 'application/octet-stream';
      s.file.pct = 100; s.file.blob = new Blob(s.l, { type });
      if (s.clip) { if (does.clipboard) take({ blob: s.file.blob }); } else window.toast?.(`${s.file.name} arrived.`);
      changed();
    } else if (pct >= s.file.pct + 5) { s.file.pct = pct; if (!s.clip) changed(); }
  }
  async function offer(f, more = {}) {
    const n = ++no, to = cur; let at = 0;
    send('share.request', { filename: f.name || 'File', ...(f.lastModified ? { lastModified: f.lastModified } : {}), ...more }, { payloadSize: f.size, payloadTransferInfo: { stream: n } });
    outgoing++;
    try {
      while (at < f.size) {
        const part = new Uint8Array(await f.slice(at, at + (1 << 20)).arrayBuffer());
        for (let i = 0; i < part.length; i += PIECE) {
          while (cur && cur.full > 1 << 20) await new Promise(r => setTimeout(r, 10));
          if (cur !== to) throw new Error('The computer went away.');
          const d = new Uint8Array(4 + Math.min(PIECE, part.length - i)); new DataView(d.buffer).setUint32(0, n); d.set(part.subarray(i, i + PIECE), 4); cur.out(d);
        }
        at += part.length;
      }
      while (cur?.full) await new Promise(r => setTimeout(r, 20));
      if (cur !== to) throw new Error('The computer went away.');
    } finally { outgoing--; }
  }

  // ---- clipboard: browsers only allow it while the page is in front, and iPhones only after a tap
  const saw = m => { seen = m; put('seen', m); };                              // only a mark of it, not what was copied
  async function look() {
    const i = (await navigator.clipboard.read())[0], k = i?.types.find(t => /^image\/(png|jpeg|webp)$/.test(t));
    const pic = k && await i.getType(k), t = !pic && i?.types.includes('text/plain') ? await (await i.getType('text/plain')).text() : '';
    return { pic, t, mark: hex(await sha(pic ? await pic.arrayBuffer() : text(t))).slice(0, 16) };
  }
  async function take(c, tapped) {
    if (!tapped && c.text != null && hex(await sha(text(c.text))).slice(0, 16) === seen) return;      // after coming back the computer says it once more
    try { if (c.text != null) await navigator.clipboard.writeText(c.text); else await navigator.clipboard.write([new ClipboardItem({ [c.blob.type]: c.blob })]); paste = null; saw(c.text != null ? hex(await sha(text(c.text))).slice(0, 16) : await look().then(x => x.mark).catch(() => null)); if (tapped) window.toast?.('Copied.'); }
    catch { paste = c; if (tapped) window.toast?.('The browser didn’t allow it.'); }
    changed();
  }
  async function copied(tapped) {
    if (!paired() || !does.clipboard && !tapped || APPLE && !tapped || paste && !tapped) return;
    if (!tapped && (await navigator.permissions?.query({ name: 'clipboard-read' }).catch(() => null))?.state === 'denied') return;
    try {
      const { pic, t, mark } = await look();
      if (!pic && !t) { if (tapped) window.toast?.('There’s nothing on the clipboard.'); return; }
      if (mark === seen && !tapped) return;
      saw(mark);
      if (pic) await offer(new File([pic], 'Clipboard.' + pic.type.split('/')[1]), { to: 'clipboard' }); else send('clipboard', { content: t.slice(0, 1 << 20) });
      window.toast?.('It’s on the computer’s clipboard.');
    } catch { if (tapped) window.toast?.('The browser didn’t allow it.'); }
  }
  let sound;
  function ring() {
    navigator.vibrate?.([400, 200, 400, 200, 400]);
    try { sound ??= new AudioContext(); sound.resume(); for (let i = 0; i < 12; i++) { const o = sound.createOscillator(), g = sound.createGain(); o.frequency.value = 1900; g.gain.value = 0.6; o.connect(g).connect(sound.destination); o.start(sound.currentTime + i * 0.4); o.stop(sound.currentTime + i * 0.4 + 0.2); } } catch { /* no sound */ }
    window.toast?.('Here I am!');
  }
  addEventListener('pointerdown', () => { try { sound ??= new AudioContext(); sound.resume(); } catch { /* no sound */ } }, { once: true });      // sound is only allowed after a first tap

  function pick() {
    const i = document.createElement('input'); i.type = 'file'; i.multiple = true;
    i.onchange = async () => { const l = [...i.files]; try { for (const f of l) await offer(f, { numberOfFiles: l.length }); window.toast(l.length === 1 ? 'It’s on the computer.' : `${l.length} files are on the computer.`); } catch { window.toast('It didn’t arrive. Try again.'); } };
    i.click();
  }
  async function save(id) {
    const f = files.find(x => x.id === id); if (!f?.blob) return;
    const x = new File([f.blob], f.name, { type: f.blob.type });
    if (APPLE && navigator.canShare?.({ files: [x] })) { try { await navigator.share({ files: [x] }); } catch { return; } }      // "Save to Files", or straight into another app
    else { const a = document.createElement('a'); a.href = URL.createObjectURL(f.blob); a.download = f.name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }
    files = files.filter(y => y !== f); changed();
  }

  const changed = () => window.changed?.();
  const ACT = {
    search: b => { if (b.on && !Object.keys(known).length) return; searching = !!b.on; error = ''; if (!b.on) { target = null; put('code', ''); } next = 0; retry(true); }, again: () => { next = 0; retry(true); }, fresh: () => { target = null; put('code', ''); if (Object.keys(known).length) searching = true; if (cur) lost(); },
    address: b => { const t = read(b.host || ''); if (!t) { error = 'That isn’t the whole code. It has 20 letters and digits.'; return; } aim(t); },
    allow, scan, install: async () => { const e = install; install = null; if (!e) return; e.prompt(); if ((await e.userChoice).outcome === 'accepted') installed = true; else install = e; },
    pair: async () => { const t = Math.floor(Date.now() / 1000); if (asked?.them) return ACT.answer({ yes: true }); asked = { key: await letters(t), stamp: t, them: false }; send('pair', { pair: true, timestamp: t }); changed(); setTimeout(() => { if (asked && asked.stamp === t) { asked = null; error = 'The computer didn’t answer in time. Try again.'; changed(); } }, 30000); },
    answer: b => { const a = asked; asked = null; if (a) send('pair', { pair: !!b.yes }); if (a?.them && b.yes) linked(); },
    forget: b => { const here = link?.id === b.id; if (here) { try { send('pair', { pair: false }); } catch { /* gone */ } } delete known[b.id]; put('computers', known); if (here) setTimeout(lost, 200); },
    use: b => { if (!known[b.id]) return; known[b.id].last = Date.now(); put('computers', known); lost(); retry(true); },
    on: b => { on = b.on; put('on', on); on ? retry(true) : lost(); }, switch: b => { does[b.key] = b.on; put('does', does); if (b.on) copied(); },
    open: b => { if (/^https?:\/\//.test(b.url)) window.open(b.url, '_blank', 'noopener'); },
    files: pick, clipboard: () => copied(true), take: () => paste && take(paste, true), save: b => save(b.id), send: b => send(b.kind, b.body),
  };
  window.Phone = {
    state: () => JSON.stringify({ step: step(), apple: APPLE, prompt: !!install, installed, code: target?.code || '', me: name(), on, searching: searching || !!target && !paired(), target: target?.name || '', error, media, files: files.map(({ blob, ...f }) => f), paste: paste ? paste.text?.slice(0, 80) ?? 'A picture' : '',
      link: paired() ? { id: link.id, name: link.name, ip: link.ip, far: link.far, state: link.state } : undefined, known: Object.entries(known).map(([id, k]) => ({ id, name: k.name, here: !!paired() && link.id === id })),
      found: link && !paired() && !link.t.code ? [{ id: link.id, name: link.name, ask: asked?.key ? asked : undefined }] : [], does, notes: window.Notification && 'PushManager' in window ? Notification.permission : '' }),
    act: (w, j) => { const b = JSON.parse(j); if (w !== 'send') error = w === 'address' ? error : ''; Promise.resolve().then(() => ACT[w]?.(b)).catch(e => { error = e.message; }).then(() => { if (w !== 'send') changed(); }); },
    ask: (n, w, j) => { ask(w, JSON.parse(j), n, w === 'ai' ? 600 : 30).then(d => window.answered(JSON.stringify({ n, ok: true, data: d })), e => window.answered(JSON.stringify({ n, ok: false, error: e.message }))); },
  };

  // The code comes with the address. An iPhone keeps the # for the icon on the Home Screen; elsewhere the page remembers it for the icon.
  const fresh = () => { const t = read(location.hash); return t && t.code !== get('used', '') && !(t.f && Object.values(known).some(k => k.f === t.f)) ? t : null; };
  target = fresh() || (codeOf(get('code', '')) ? read(get('code', '')) : null);
  if (target?.code) put('code', target.code);
  addEventListener('hashchange', () => { const t = fresh(); if (t) aim(t); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { retry(true); closer(); if (paired()) copied(); } });
  addEventListener('online', () => retry(true)); addEventListener('focus', () => copied());
  addEventListener('beforeinstallprompt', e => { e.preventDefault(); install = e; changed(); }); addEventListener('appinstalled', () => { installed = true; install = null; changed(); });
  timer = setInterval(() => retry(), 2000); setInterval(closer, 120000); setTimeout(() => retry(true), 0);
  if (!APPLE) { const m = document.createElement('link'); m.rel = 'manifest'; m.href = 'manifest.webmanifest'; document.head.append(m); }
  navigator.serviceWorker?.register('sw.js').catch(() => {});
})();
