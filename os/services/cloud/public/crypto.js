// Shared zero-knowledge browser cryptography for DoodleOS Cloud:
// 1. Pure-JS RFC-7914 scrypt (byte-identical to Python hashlib.scrypt used by doodle-family)
// 2. AES-256-GCM envelope seal/unseal (12-byte IV + ciphertext+tag, optional AAD)
// 3. Mutual-authenticated PAKE-like WebSocket tunnel (PBKDF2-SHA256 + ECDH P-256 + HMAC-SHA256 + directional AES-256-GCM)

const enc = new TextEncoder();
const dec = new TextDecoder();
const S = crypto.subtle;

export const toHex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
export const toB64 = b => {
  const u = new Uint8Array(b);
  let s = '';
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000));
  return btoa(s);
};
export const fromB64 = t => Uint8Array.from(atob(t), c => c.charCodeAt(0));
export const concatBytes = (...arrs) => {
  const out = new Uint8Array(arrs.reduce((n, a) => n + a.length, 0));
  let off = 0;
  for (const a of arrs) { out.set(a, off); off += a.length; }
  return out;
};

// Safe unambiguous DoodleOS code alphabet (matches services/doodled/cloud.py)
const ALPHABET = 'ABCDEFGHJKMNPQRSTVWXYZ23456789';
export function randomDigits(n = 6) {
  const b = crypto.getRandomValues(new Uint8Array(n));
  return [...b].map(x => String(x % 10)).join('');
}
export function randomCode(n = 8) {
  const b = crypto.getRandomValues(new Uint8Array(n));
  return [...b].map(x => ALPHABET[x % ALPHABET.length]).join('');
}
export function cleanCode(raw) {
  return String(raw || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
}

// ---- RFC-7914 scrypt (N = power of 2, r = 8, p = 1) using WebCrypto PBKDF2-HMAC-SHA256 + Salsa20/8 ROMix ----
function salsa20_8(B) {
  const x = new Uint32Array(16);
  x.set(B);
  for (let i = 0; i < 8; i += 2) {
    let u;
    u = (x[0] + x[12]) | 0; x[4] ^= (u << 7) | (u >>> 25);
    u = (x[4] + x[0]) | 0;  x[8] ^= (u << 9) | (u >>> 23);
    u = (x[8] + x[4]) | 0;  x[12] ^= (u << 13) | (u >>> 19);
    u = (x[12] + x[8]) | 0; x[0] ^= (u << 18) | (u >>> 14);

    u = (x[5] + x[1]) | 0;  x[9] ^= (u << 7) | (u >>> 25);
    u = (x[9] + x[5]) | 0;  x[13] ^= (u << 9) | (u >>> 23);
    u = (x[13] + x[9]) | 0; x[1] ^= (u << 13) | (u >>> 19);
    u = (x[1] + x[13]) | 0; x[5] ^= (u << 18) | (u >>> 14);

    u = (x[10] + x[6]) | 0;  x[14] ^= (u << 7) | (u >>> 25);
    u = (x[14] + x[10]) | 0; x[2] ^= (u << 9) | (u >>> 23);
    u = (x[2] + x[14]) | 0;  x[6] ^= (u << 13) | (u >>> 19);
    u = (x[6] + x[2]) | 0;   x[10] ^= (u << 18) | (u >>> 14);

    u = (x[15] + x[11]) | 0; x[3] ^= (u << 7) | (u >>> 25);
    u = (x[3] + x[15]) | 0;  x[7] ^= (u << 9) | (u >>> 23);
    u = (x[7] + x[3]) | 0;   x[11] ^= (u << 13) | (u >>> 19);
    u = (x[11] + x[7]) | 0;  x[15] ^= (u << 18) | (u >>> 14);

    u = (x[0] + x[3]) | 0;  x[1] ^= (u << 7) | (u >>> 25);
    u = (x[1] + x[0]) | 0;  x[2] ^= (u << 9) | (u >>> 23);
    u = (x[2] + x[1]) | 0;  x[3] ^= (u << 13) | (u >>> 19);
    u = (x[3] + x[2]) | 0;  x[0] ^= (u << 18) | (u >>> 14);

    u = (x[5] + x[4]) | 0;  x[6] ^= (u << 7) | (u >>> 25);
    u = (x[6] + x[5]) | 0;  x[7] ^= (u << 9) | (u >>> 23);
    u = (x[7] + x[6]) | 0;  x[4] ^= (u << 13) | (u >>> 19);
    u = (x[4] + x[7]) | 0;  x[5] ^= (u << 18) | (u >>> 14);

    u = (x[10] + x[9]) | 0;  x[11] ^= (u << 7) | (u >>> 25);
    u = (x[11] + x[10]) | 0; x[8] ^= (u << 9) | (u >>> 23);
    u = (x[8] + x[11]) | 0;  x[9] ^= (u << 13) | (u >>> 19);
    u = (x[9] + x[8]) | 0;   x[10] ^= (u << 18) | (u >>> 14);

    u = (x[15] + x[14]) | 0; x[12] ^= (u << 7) | (u >>> 25);
    u = (x[12] + x[15]) | 0; x[13] ^= (u << 9) | (u >>> 23);
    u = (x[13] + x[12]) | 0; x[14] ^= (u << 13) | (u >>> 19);
    u = (x[14] + x[13]) | 0; x[15] ^= (u << 18) | (u >>> 14);
  }
  for (let i = 0; i < 16; i++) B[i] = (B[i] + x[i]) | 0;
}

function blockMix(B, Y, r) {
  const X = new Uint32Array(16);
  X.set(B.subarray((2 * r - 1) * 16, 2 * r * 16));
  for (let i = 0; i < 2 * r; i++) {
    const off = i * 16;
    for (let j = 0; j < 16; j++) X[j] ^= B[off + j];
    salsa20_8(X);
    const dst = (i & 1 ? r + (i >> 1) : i >> 1) * 16;
    Y.set(X, dst);
  }
}

async function pbkdf2Once(pwBytes, saltBytes, dkLen) {
  const k = await S.importKey('raw', pwBytes, 'PBKDF2', false, ['deriveBits']);
  return new Uint8Array(await S.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: saltBytes, iterations: 1 }, k, dkLen * 8));
}

export async function scrypt(passwordStr, saltStr, N = 16384, r = 8, p = 1, dkLen = 48) {
  const pw = typeof passwordStr === 'string' ? enc.encode(passwordStr) : passwordStr;
  const salt = typeof saltStr === 'string' ? enc.encode(saltStr) : saltStr;
  const blen = 128 * r;
  const B = await pbkdf2Once(pw, salt, p * blen);
  const words = 32 * r;
  const V = new Uint32Array(N * words);
  const XY = new Uint32Array(words * 2);
  const X = XY.subarray(0, words);
  const Y = XY.subarray(words, words * 2);
  const dv = new DataView(B.buffer, B.byteOffset, B.byteLength);

  for (let pi = 0; pi < p; pi++) {
    const base = pi * blen;
    for (let i = 0; i < words; i++) X[i] = dv.getUint32(base + i * 4, true);
    for (let i = 0; i < N; i++) {
      V.set(X, i * words);
      blockMix(X, Y, r);
      X.set(Y);
    }
    for (let i = 0; i < N; i++) {
      const j = X[(2 * r - 1) * 16] & (N - 1);
      const vOff = j * words;
      for (let k = 0; k < words; k++) X[k] ^= V[vOff + k];
      blockMix(X, Y, r);
      X.set(Y);
    }
    for (let i = 0; i < words; i++) dv.setUint32(base + i * 4, X[i], true);
  }
  return pbkdf2Once(pw, B, dkLen);
}

export async function derivePairingKeys(code20, domainSalt) {
  const cleaned = cleanCode(code20);
  if (cleaned.length !== 20) throw new Error('The pairing code must have 20 letters and digits.');
  const derived = await scrypt(cleaned, domainSalt, 16384, 8, 1, 48);
  return {
    channelId: toHex(derived.subarray(0, 16)),
    rawKey: derived.subarray(16, 48),
  };
}

export async function sealJson(rawKey, aadStr, obj) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const k = await S.importKey('raw', rawKey, 'AES-GCM', false, ['encrypt']);
  const params = { name: 'AES-GCM', iv };
  if (aadStr) params.additionalData = enc.encode(aadStr);
  const ct = new Uint8Array(await S.encrypt(params, k, enc.encode(JSON.stringify(obj))));
  return toB64(concatBytes(iv, ct));
}

export async function unsealJson(rawKey, aadStr, b64Text) {
  const raw = fromB64(b64Text);
  const k = await S.importKey('raw', rawKey, 'AES-GCM', false, ['decrypt']);
  const params = { name: 'AES-GCM', iv: raw.subarray(0, 12) };
  if (aadStr) params.additionalData = enc.encode(aadStr);
  const pt = await S.decrypt(params, k, raw.subarray(12));
  return JSON.parse(dec.decode(pt));
}

// ---- Live Authenticated E2EE Pass-Through WebSocket Tunnel ----
async function hmacSha256(rawKey, ...chunks) {
  const k = await S.importKey('raw', rawKey, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return new Uint8Array(await S.sign('HMAC', k, concatBytes(...chunks)));
}

function nonce12(counter) {
  const b = new Uint8Array(12);
  new DataView(b.buffer).setBigUint64(4, BigInt(counter));
  return b;
}

export async function openTunnel({ base = location.origin, path, role, peerRole, firstRole, preSharedKey, domain, onJson, onBinary, onReady, onClose }) {
  let peerPub = null, sharedPromise = null, box = null, closedReason = '', opened = false, wrong = 0;
  let sendChain = Promise.resolve(), recvChain = Promise.resolve();
  let me = await S.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, false, ['deriveBits']);
  let myPub = new Uint8Array(await S.exportKey('raw', me.publicKey));
  const ws = new WebSocket(`${base.replace(/^http/, 'ws')}${path}${path.includes('?') ? '&' : '?'}role=${role}`);
  ws.binaryType = 'arraybuffer';
  const amFirst = role === firstRole;

  const sendEncrypted = (tagByte, payloadBytes) => {
    sendChain = sendChain.then(async () => {
      if (!box || ws.readyState !== 1) return;
      while (ws.readyState === 1 && ws.bufferedAmount > 1_048_576) {
        await new Promise(r => setTimeout(r, 15));
      }
      if (!box || ws.readyState !== 1) return;
      const frame = await S.encrypt(
        { name: 'AES-GCM', iv: nonce12(++box.outCount) },
        box.sendKey,
        concatBytes(new Uint8Array([tagByte]), payloadBytes)
      );
      ws.send(frame);
    });
    return sendChain;
  };

  ws.onopen = () => {
    opened = true;
    if (!amFirst) ws.send(JSON.stringify({ pub: toB64(myPub) }));
  };

  ws.onclose = () => {
    onClose?.(closedReason || (!opened ? 'Could not connect — make sure the other side is waiting on this code.' : 'Tunnel closed.'));
  };

  ws.onmessage = ev => {
    recvChain = recvChain.then(() => handleMsg(ev.data)).catch(err => {
      closedReason ||= err?.message || 'Verification failed — connection ended.';
      try { ws.close(); } catch {}
    });
  };

  async function finalizeKeys() {
    const firstPub = amFirst ? myPub : peerPub;
    const secondPub = amFirst ? peerPub : myPub;
    const shared = await sharedPromise;
    const mk = async (dir, usage) => S.importKey(
      'raw',
      await hmacSha256(preSharedKey, enc.encode(`${domain}|${dir}`), shared, firstPub, secondPub),
      'AES-GCM',
      false,
      [usage]
    );
    box = {
      sendKey: await mk(role, 'encrypt'),
      recvKey: await mk(peerRole, 'decrypt'),
      outCount: 0,
      inCount: 0,
    };
    onReady?.(toHex(await S.digest('SHA-256', concatBytes(firstPub, secondPub))));      // the same on both sides only if nobody sits in between
  }

  async function handleMsg(data) {
    if (typeof data === 'string') {
      const d = JSON.parse(data);
      if (d.relay === 'joined') return;
      if (d.relay === 'left') {
        if (amFirst && !box) { peerPub = null; sharedPromise = null; return; }
        closedReason = 'The other side disconnected.';
        ws.close();
        return;
      }
      if (d.no) { closedReason = d.no; ws.close(); return; }

      if (d.pub && !peerPub) {
        peerPub = fromB64(d.pub);
        const imported = await S.importKey('raw', peerPub, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
        sharedPromise = S.deriveBits({ name: 'ECDH', public: imported }, me.privateKey, 256).then(s => new Uint8Array(s));
        const firstPub = amFirst ? myPub : peerPub;
        const secondPub = amFirst ? peerPub : myPub;
        if (amFirst) {
          ws.send(JSON.stringify({ pub: toB64(myPub) }));
        } else {
          const proof = await hmacSha256(preSharedKey, enc.encode(`${role}|`), firstPub, secondPub);
          ws.send(JSON.stringify({ proof: toB64(proof) }));
        }
        return;
      }

      if (d.proof && peerPub && !box) {
        const firstPub = amFirst ? myPub : peerPub;
        const secondPub = amFirst ? peerPub : myPub;
        const expected = toB64(await hmacSha256(preSharedKey, enc.encode(`${peerRole}|`), firstPub, secondPub));
        if (expected !== d.proof) {
          if (amFirst) {
            wrong += 1;
            peerPub = null;
            sharedPromise = null;
            me = await S.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, false, ['deriveBits']);
            myPub = new Uint8Array(await S.exportKey('raw', me.publicKey));
            ws.send(JSON.stringify({ no: wrong < 5 ? "That isn't the right code." : 'Too many wrong codes. Ask for a new one.' }));
            if (wrong >= 5) {
              closedReason = 'Somebody typed a wrong code five times, so the room was closed.';
              ws.close();
            }
            return;
          }
          throw new Error('Secret code mismatch — refused to connect.');
        }
        if (amFirst) {
          const myProof = await hmacSha256(preSharedKey, enc.encode(`${role}|`), firstPub, secondPub);
          ws.send(JSON.stringify({ proof: toB64(myProof) }));
        }
        await finalizeKeys();
      }
      return;
    }

    if (!box) return;
    const decBuf = new Uint8Array(await S.decrypt({ name: 'AES-GCM', iv: nonce12(++box.inCount) }, box.recvKey, data));
    if (decBuf[0] === 74) { // 'J' = JSON message
      await onJson?.(JSON.parse(dec.decode(decBuf.subarray(1))));
    } else if (decBuf[0] === 66) { // 'B' = Binary chunk
      await onBinary?.(decBuf.subarray(1));
    }
  }

  return {
    sendJson: obj => sendEncrypted(74, enc.encode(JSON.stringify(obj))),
    sendBytes: u8 => sendEncrypted(66, u8),
    close: () => { try { ws.close(); } catch {} },
  };
}

export async function deriveShortSecretKey(room6, secret8, domain) {
  const r = String(room6 || '').replace(/\D/g, '');
  const baseKey = await S.importKey('raw', enc.encode(cleanCode(secret8)), 'PBKDF2', false, ['deriveBits']);
  return new Uint8Array(await S.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', iterations: 200000, salt: enc.encode(`${domain}|${r}`) },
    baseKey,
    256
  ));
}
