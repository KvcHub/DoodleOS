// Doodle Drop in the browser: send a file or text with a code, or receive one. A file only comes after the receiver says yes.
import { randomDigits, randomCode, cleanCode, deriveShortSecretKey, openTunnel } from '/crypto.js';
const CLOUD = 'https://doodleos-cloud.kvchub.com';          // what is sent goes through here, locked; nothing is kept

const $ = id => document.getElementById(id);
const CHUNK = 64 * 1024;
const size = b => b < 1e6 ? `${Math.max(1, Math.round(b / 1e3))} KB` : b < 1e9 ? `${(b / 1e6).toFixed(1)} MB` : `${(b / 1e9).toFixed(2)} GB`;
let sending = null, receiving = null;

// tabs
const show = t => { for (const x of ['send', 'recv']) { $(`tab-${x}`).setAttribute('aria-selected', String(x === t)); $(`pane-${x}`).hidden = x !== t; } };
$('tab-send').onclick = () => show('send');
$('tab-recv').onclick = () => show('recv');
for (const [a, b] of [['send', 'recv'], ['recv', 'send']]) $(`tab-${a}`).onkeydown = e => { if (/^Arrow(Left|Right)$/.test(e.key)) { show(b); $(`tab-${b}`).focus(); } };
function fromHash() {
  const m = /^(\d{6})-([A-Za-z0-9]{8})$/.exec(location.hash.slice(1).trim());
  if (m) { $('code').value = `${m[1].slice(0, 3)} ${m[1].slice(3)} ${m[2].toUpperCase().slice(0, 4)}-${m[2].toUpperCase().slice(4)}`; show('recv'); }
}
fromHash();
addEventListener('hashchange', fromHash);

// ---- send
const chosen = () => { const f = $('file').files?.[0]; $('fname').textContent = f ? f.name : 'Choose a file'; $('fsize').textContent = f ? size(f.size) : 'or drop it here'; $('sendMsg').textContent = ''; };
$('file').onchange = chosen;
$('zone').ondragover = e => { e.preventDefault(); $('zone').classList.add('over'); };
$('zone').ondragleave = () => $('zone').classList.remove('over');
$('zone').ondrop = e => { e.preventDefault(); $('zone').classList.remove('over'); if (e.dataTransfer.files.length) { $('file').files = e.dataTransfer.files; chosen(); } };
$('cancelSend').onclick = () => { sending?.close(); sending = null; $('sendBox').hidden = true; $('send').disabled = false; };
$('send').onclick = async () => {
  const file = $('file').files?.[0], note = ($('note').value || '').trim();
  if (!file && !note) { $('sendMsg').textContent = 'Choose a file or type some text first.'; return; }
  sending?.close();
  const room = randomDigits(6), secret = randomCode(8), link = `${location.origin}${location.pathname}#${room}-${secret}`;
  $('send').disabled = true; $('sendBox').hidden = false; $('sendMsg').textContent = '';
  $('sendCode').textContent = `${room.slice(0, 3)} ${room.slice(3)}  ${secret.slice(0, 4)}-${secret.slice(4)}`;
  $('sendStatus').textContent = 'Waiting for the other device…';
  $('copyLink').onclick = () => { navigator.clipboard?.writeText(link); $('copyLink').textContent = 'Copied'; setTimeout(() => { $('copyLink').textContent = 'Copy link'; }, 1600); };
  let yes, finished = false;
  const answered = new Promise(r => { yes = r; });
  const tun = sending = await openTunnel({
    base: CLOUD, path: `/v1/drop/${room}`, role: 'sender', peerRole: 'receiver', firstRole: 'sender',
    preSharedKey: await deriveShortSecretKey(room, secret, 'doodle-drop'), domain: 'doodle-drop',
    onReady: async () => {
      if (!file) { await tun.sendJson({ kind: 'note', note }); $('sendStatus').textContent = 'Sending…'; return; }
      await tun.sendJson({ kind: 'file', name: file.name, mime: file.type || 'application/octet-stream', size: file.size, note, ask: 1 });
      $('sendStatus').textContent = 'Waiting for them to say yes…';
      if (!(await answered)) { if (!finished) $('sendStatus').textContent = 'They said no.'; finished = true; tun.close(); return; }
      for (let off = 0; off < file.size; off += CHUNK) {
        const buf = new Uint8Array(await file.slice(off, Math.min(file.size, off + CHUNK)).arrayBuffer());
        await tun.sendBytes(buf);
        $('sendStatus').textContent = `Sending… ${Math.min(100, Math.round((off + buf.byteLength) / Math.max(1, file.size) * 100))}%`;
      }
      await tun.sendJson({ kind: 'eof' });
    },
    onJson: msg => {
      if (msg.kind === 'accept') yes(true);
      else if (msg.kind === 'decline') { $('sendStatus').textContent = 'They said no.'; finished = true; yes(false); }
      else if (msg.kind === 'done') { finished = true; $('sendStatus').textContent = 'Sent.'; tun.close(); $('send').disabled = false; }
    },
    onClose: why => { if (!finished && why) $('sendStatus').textContent = why; $('send').disabled = false; yes(false); },
  });
};

// ---- receive
$('recv').onclick = async () => {
  const t = $('code').value || '';
  const m = /(\d{3})\s*(\d{3})\s*[-.·:\s]*\s*([A-Za-z0-9]{4})[-\s]*([A-Za-z0-9]{4})/.exec(t);
  if (!m) { $('recvStatus').textContent = 'That code isn’t complete. It looks like 482 913 KTRX-9PWM.'; return; }
  const room = m[1] + m[2], secret = cleanCode(m[3] + m[4]);
  receiving?.close();
  $('recv').disabled = true; $('ask').hidden = true; $('got').hidden = true; $('got').replaceChildren();
  $('recvStatus').textContent = 'Connecting…';
  let meta = null, parts = [], have = 0, done = false, said = false;   // said: the person said yes to this one file
  const refuse = () => { done = true; parts = []; tun.close(); $('ask').hidden = true; $('recvStatus').textContent = 'Stopped: the other side sent something you didn’t say yes to.'; $('recv').disabled = false; };
  const tun = receiving = await openTunnel({
    base: CLOUD, path: `/v1/drop/${room}`, role: 'receiver', peerRole: 'sender', firstRole: 'sender',
    preSharedKey: await deriveShortSecretKey(room, secret, 'doodle-drop'), domain: 'doodle-drop',
    onReady: () => { $('recvStatus').textContent = 'Connected.'; },
    onJson: async msg => {
      if (msg.kind === 'note') {
        text(msg.note); done = true; await tun.sendJson({ kind: 'done' });
        $('recvStatus').textContent = ''; $('recv').disabled = false;
      } else if (msg.kind === 'file') {
        if (meta) return refuse();
        meta = msg; parts = []; have = 0;
        $('askName').textContent = msg.name || 'A file'; $('askSize').textContent = size(msg.size || 0);
        $('ask').hidden = false; $('recvStatus').textContent = '';
        if (msg.note) text(msg.note);
        $('yes').onclick = async () => { said = true; $('ask').hidden = true; $('recvStatus').textContent = 'Receiving…'; await tun.sendJson({ kind: 'accept' }); };
        $('no').onclick = async () => { $('ask').hidden = true; done = true; await tun.sendJson({ kind: 'decline' }); tun.close(); $('recvStatus').textContent = ''; $('recv').disabled = false; };
      } else if (msg.kind === 'eof' && meta) {
        if (!said) return refuse();
        const a = document.createElement('a');
        a.className = 'btn sun'; a.href = URL.createObjectURL(new Blob(parts, { type: meta.mime })); a.download = meta.name || 'doodle-drop';
        a.textContent = `Save ${meta.name} again`;
        $('got').hidden = false; $('got').append(a); a.click();
        done = true; await tun.sendJson({ kind: 'done' });
        $('recvStatus').textContent = 'Saved in your downloads.'; $('recv').disabled = false;
      }
    },
    onBinary: chunk => {
      if (done) return;
      if (!said) return refuse();
      parts.push(new Uint8Array(chunk)); have += chunk.byteLength;
      if (meta?.size) $('recvStatus').textContent = `Receiving… ${Math.min(100, Math.round(have / meta.size * 100))}%`;
    },
    onClose: why => { if (!done && why) $('recvStatus').textContent = why; $('recv').disabled = false; },
  });
};
function text(t) {
  const p = document.createElement('pre');
  p.className = 'cmd-block'; p.style.marginTop = '0'; p.style.whiteSpace = 'pre-wrap'; p.textContent = t;
  $('got').hidden = false; $('got').append(p);
}
