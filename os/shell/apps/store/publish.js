// "Publish an app": how to get your own app into the App Store, sending it in, and what happened to the ones you sent.
import { $, api, upload, esc } from '../../ui/kit.js';

const STEPS = [['Make it', 'Starts a new app in a folder. Change it until you like it.', 'doodle-sdk new hello'], ['Pack it', 'Puts the app in one signed file. Make your developer key once, before the first time.', 'doodle-sdk keygen', 'doodle-sdk pack hello'],
  ['Get a Doodle Signature', 'Free. It checks the app for malware and for the rules.', 'doodle-sdk notarize com.example.Hello-1.0.doodle']];
const STATE = { pending: 'Waiting to be looked at', ok: 'In the App Store', no: 'Turned down' };

export function publish({ view }) {
  const say = (m, good) => { const p = $('#perr'); if (p) { p.textContent = m; p.hidden = false; p.classList.toggle('good', !!good); } };
  async function page(put) {
    let m, err = ''; try { m = await api('dstore/mine'); } catch (e) { m = { open: true, uploads: [] }; err = e.message; }
    const why = !m.open ? 'Sending in apps isn’t open yet. It opens with a later update.' : err || (m.user ? '' : 'Sign in with your Doodle Account first.');
    put(`<h1>Publish an app</h1><p class="muted">Your app goes in the same lists and the same search as every other app. It’s free.</p>
      <h2>1. Get it ready</h2><div class="group">${STEPS.map(([t, s, ...c]) => `<div class="item step"><span class="lbl">${t}<small>${s}</small></span><span>${c.map(x => `<code>${esc(x)}</code>`).join('')}</span></div>`).join('')}</div>
      <p class="muted small" style="margin-top:8px">Type these in the Terminal. Add <b>categories</b> to the app’s doodle.json, like ["Game"] or ["Office"], and it shows up there too.</p>
      <h2>2. Send it in</h2><div class="group"><div class="item"><span class="lbl">Your .doodle file<small>${esc(why) || 'It’s checked first, usually within about 20 minutes. Then everybody can install it.'}</small></span>${m.open && !err && !m.user ? '<button class="btn" data-psign>Sign in…</button>' : ''}<button class="btn primary" data-ppick ${why ? 'disabled' : ''}>Choose a file…</button><input type="file" id="pfile" accept=".doodle" hidden></div></div>
      <p id="perr" class="err" role="status" hidden></p>
      ${m.uploads.length ? `<h2>What you sent</h2><div class="group">${m.uploads.map(u => `<div class="item"><span class="lbl">${esc(u.app)} ${esc(u.version)}<small>${STATE[u.state] || ''}${u.state === 'no' && u.note ? ': ' + esc(u.note) : ''}</small></span></div>`).join('')}</div>` : ''}
      <h2>New version?</h2><p class="muted">Raise the version in doodle.json, pack it with the same developer key and send it in again. People get it through Software Update.</p>`);
  }
  view.addEventListener('click', e => {
    const d = e.target.closest('button')?.dataset; if (!d) return;
    if ('ppick' in d) $('#pfile').click();
    if ('psign' in d) api('act', { act: { type: 'settings', pane: 'account' } }).catch(x => say(x.message));
  });
  view.addEventListener('change', async e => {
    if (e.target.id !== 'pfile' || !e.target.files[0]) return;
    const b = $('[data-ppick]'), f = e.target.files[0]; b.disabled = true; b.textContent = 'Sending…';
    let said, good; try { const r = await upload('publish-app', f); said = `${r.id} ${r.version} is sent. It’s in the App Store once somebody has looked at it.`; good = true; } catch (x) { said = x.message; }
    if (location.hash !== '#publish') return;
    await page(h => { view.innerHTML = h; }); say(said, good);
  });
  return { page };
}
