// The Doodle Account in a browser: the same keys as DoodleOS makes (services/doodled/cloud.py keys()), made here, so the
// password and the account's own key never leave this page. The server gets a sign-in key and keeps only its hash.
import { scrypt, sealJson, unsealJson, toB64, fromB64 } from '/crypto.js';

const S = crypto.subtle, enc = new TextEncoder();
const SLOT = 'doodle-account';

export const $ = id => document.getElementById(id);
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function stored() {
  for (const box of [sessionStorage, localStorage]) {
    try { const v = JSON.parse(box.getItem(SLOT) || 'null'); if (v && v.token && v.key) return v; } catch {}
  }
  return null;
}
let me = stored();
export const signedIn = () => me;

export async function api(method, path, body) {
  const head = { 'Content-Type': 'application/json' };
  if (me) head.Authorization = 'Bearer ' + me.token;
  const r = await fetch('/v1' + path, { method, headers: head, body: body === undefined ? undefined : JSON.stringify(body) });
  let d = {};
  try { d = await r.json(); } catch {}
  if (r.status === 401 && me) { forget(); location.reload(); }
  if (!r.ok) throw new Error(d.error || `That didn’t work (${r.status}).`);
  return d;
}

async function keys(user, password) {
  const salt = new Uint8Array(await S.digest('SHA-256', enc.encode(`doodleos|password|${user.toLowerCase().trim()}`)));
  const k = await scrypt(password, salt, 32768, 8, 1, 64);
  return { auth: toB64(k.subarray(0, 32)), unlock: k.slice(32, 64) };
}

async function openRaw(key, text, aad) {
  const b = fromB64(text), k = await S.importKey('raw', key, 'AES-GCM', false, ['decrypt']);
  return new Uint8Array(await S.decrypt({ name: 'AES-GCM', iv: b.subarray(0, 12), additionalData: enc.encode(aad) }, k, b.subarray(12)));
}

async function lockRaw(key, data, aad) {
  const n = crypto.getRandomValues(new Uint8Array(12)), k = await S.importKey('raw', key, 'AES-GCM', false, ['encrypt']);
  const c = new Uint8Array(await S.encrypt({ name: 'AES-GCM', iv: n, additionalData: enc.encode(aad) }, k, data)), b = new Uint8Array(12 + c.length);
  b.set(n); b.set(c, 12);
  return toB64(b);
}

// The same rules as on DoodleOS (services/doodled/account.py)
export function tooWeak(p) {
  if (p.length < 10) return 'Use at least 10 characters. Three or four words in a row are easy to remember.';
  if (new Set(p).size < 5 || ['password12', '1234567890', 'qwertyuiop', 'doodleos123'].includes(p.toLowerCase())) return 'That password is too easy to guess.';
  return '';
}
// A new password locks the account's key again. The lock is tried before anything is sent: a bad one would close the account for good.
export async function changePassword(old, next) {
  const master = fromB64(me.key), a = await keys(me.user, old), b = await keys(me.user, next), wrap = await lockRaw(b.unlock, master, 'master');
  if (master.length !== 32 || toB64(await openRaw(b.unlock, wrap, 'master')) !== me.key) throw new Error('That didn’t work. Sign out, sign in again and try once more.');
  await api('POST', '/account/password', { old: a.auth, auth: b.auth, wrap });
}
export async function deleteAccount(password) {
  await api('POST', '/account/delete', { auth: (await keys(me.user, password)).auth });
  forget();
}
export const stays = () => { try { return !!localStorage.getItem(SLOT); } catch { return false; } };
export function stay(on) {
  const v = JSON.stringify(me);
  (on ? localStorage : sessionStorage).setItem(SLOT, v);
  (on ? sessionStorage : localStorage).removeItem(SLOT);
}

export async function signIn(user, password, remember) {
  user = user.toLowerCase().trim();
  const { auth, unlock } = await keys(user, password);
  const r = await fetch('/v1/account/in', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ user, auth, device: deviceName() }) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'That didn’t work.');
  let master;
  try { master = await openRaw(unlock, d.wrap, 'master'); } catch { throw new Error('That user name and password don’t belong together'); }
  me = { user: d.user, token: d.token, key: toB64(master) };
  (remember ? localStorage : sessionStorage).setItem(SLOT, JSON.stringify(me));
  return me;
}

function deviceName() {
  const u = navigator.userAgent;
  const what = /iPhone/.test(u) ? 'iPhone' : /iPad/.test(u) ? 'iPad' : /Android/.test(u) ? 'Android phone' : /Mac/.test(u) ? 'Mac' : /Windows/.test(u) ? 'Windows PC' : 'computer';
  return `Browser on ${/^[iA]/.test(what) ? 'an' : 'a'} ${what}`;
}

export function forget() {
  me = null;
  for (const box of [sessionStorage, localStorage]) try { box.removeItem(SLOT); } catch {}
}

export async function signOut() {
  try { await api('POST', '/account/out', {}); } catch {}
  forget();
}

// The list of children's computers and of this account's own computers, locked with the account's key.
export async function ring() {
  const d = await api('GET', '/family/ring');
  if (!d.data) return { boxes: [], gone: [], devices: {} };
  const r = await unsealJson(fromB64(me.key), 'family-ring', d.data);
  return { boxes: r.boxes || [], gone: r.gone || [], devices: r.devices || {} };
}
export async function saveRing(r) {
  await api('PUT', '/family/ring', { data: await sealJson(fromB64(me.key), 'family-ring', r) });
}

// The sign-in box, the same on every page.
export function signInBox(el, done, title = 'Sign in with your Doodle Account') {
  el.innerHTML = `<form class="signin" autocomplete="on">
    ${title ? `<img src="/img/logo.svg" alt="" width="72" height="72"><h1>${esc(title)}</h1>` : ''}
    <div class="duo"><label><span>User name</span><input name="username" autocomplete="username" required autocapitalize="off" spellcheck="false"></label>
    <label><span>Password</span><input name="password" type="password" autocomplete="current-password" required></label></div>
    <label class="check"><input type="checkbox" name="remember"> Keep me signed in on this device</label>
    <button class="btn sun" type="submit">Sign in</button>
    <p class="msg" role="status" aria-live="polite"></p>
    <p class="hint">No account yet? Make one on your computer: <b>Settings › Doodle Account</b>.</p>
  </form>`;
  const f = el.querySelector('form'), msg = f.querySelector('.msg'), b = f.querySelector('button');
  f.addEventListener('submit', async e => {
    e.preventDefault();
    b.disabled = true; msg.textContent = 'Signing in…';
    try { await signIn(f.username.value, f.password.value, f.remember.checked); msg.textContent = ''; done(); }
    catch (x) { msg.textContent = x.message; }
    finally { b.disabled = false; }
  });
}

export const ago = t => {
  const s = Date.now() / 1000 - t;
  if (s < 90) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  const d = new Date(t * 1000);
  return s < 86400 ? `at ${d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : d.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' }) + ` at ${d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`;
};
