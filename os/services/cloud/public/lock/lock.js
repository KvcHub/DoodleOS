// Find and lock: signed in, every computer of the account that has Remote Lock on is one click away (its code is in the
// account's locked list). Without an account, the code from Settings › Remote Lock works too.
import { derivePairingKeys, sealJson } from '/crypto.js';
import { $, esc, signedIn, ring } from '/account.js';

async function lock(code, message) {
  const { channelId, rawKey } = await derivePairingKeys(code, 'doodle-remote-lock');
  const sealed = await sealJson(rawKey, 'lock', { do: 'lock', message: (message || '').trim().slice(0, 160), at: Math.floor(Date.now() / 1000) });
  const res = await fetch(`/v1/lock/${channelId}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ data: sealed }) });
  const out = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(out.error || 'That didn’t work.');
  return out.delivered === 'live' ? 'Locked.' : 'It locks as soon as it’s online.';
}

$('btnSendLock').addEventListener('click', async () => {
  $('lockStatus').textContent = 'Locking…';
  $('btnSendLock').disabled = true;
  try { $('lockStatus').textContent = await lock($('lockCode').value, $('lockNote').value); }
  catch (e) { $('lockStatus').textContent = e.message || 'That didn’t work.'; }
  finally { $('btnSendLock').disabled = false; }
});

async function mine() {
  if (!signedIn()) return;
  let r;
  try { r = await ring(); } catch { return; }
  const pcs = Object.values(r.devices || {}).filter(d => d.lock);
  if (!pcs.length) return;
  $('bycode-h').textContent = 'Another computer';
  $('mine').innerHTML = `<section class="acct-card"><h2>Your computers</h2>${pcs.map((d, i) => `<div class="row"><div><b>${esc(d.name)}</b><small>Remote Lock is on</small></div><button class="btn sun small" data-i="${i}">Lock</button></div>`).join('')}
    <div class="inline" style="margin-top:10px"><input id="mineNote" maxlength="160" placeholder="Message on the screen (optional)" aria-label="Message on the screen"></div><p id="mineStatus" class="soft" role="status" aria-live="polite" style="margin-top:10px"></p></section>`;
  $('mine').querySelectorAll('[data-i]').forEach(b => b.onclick = async () => {
    const d = pcs[+b.dataset.i];
    if (!confirm(`Lock ${d.name} now?`)) return;
    b.disabled = true; $('mineStatus').textContent = 'Locking…';
    try { $('mineStatus').textContent = `${d.name}: ${await lock(d.lock, $('mineNote').value)}`; } catch (e) { $('mineStatus').textContent = e.message; }
    b.disabled = false;
  });
}
mine();
