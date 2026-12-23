// Settings for the Doodle Account: the password, where it's signed in, developer mode, and deleting it.
import { $, esc, api, signedIn, signInBox, signOut, changePassword, deleteAccount, tooWeak, stays, stay, ago } from '/account.js';
import { ART, ICON } from '/art.js';

const el = $('set');
const sw = (id, on, label) => `<label class="sw"><input type="checkbox" id="${id}" ${on ? 'checked' : ''} aria-label="${label}"><i></i></label>`;
const item = (icon, title, text, end = '') => `<div class="item">${ICON[icon]}<div><b>${title}</b><small>${text}</small></div>${end}</div>`;
const field = (name, label, auto) => `<label><span>${label}</span><input name="${name}" type="password" autocomplete="${auto}" required></label>`;
const kind = d => /phone|iPad/i.test(d) ? 'phone' : /^Browser/.test(d) ? 'globe' : 'laptop';

async function draw(said = '') {
  if (!signedIn()) {
    el.innerHTML = `<div class="page-top">${ART.gear}<h1>Settings</h1><p class="lead">Your password, your devices and more.</p></div><div id="signin"></div>`;
    return signInBox($('signin'), () => draw(), '');
  }
  let acc, dev;
  try { [acc, dev] = await Promise.all([api('GET', '/account'), api('GET', '/dev').catch(() => ({ on: false }))]); } catch (e) { el.innerHTML = `<p class="note">${esc(e.message)}</p>`; return; }
  const list = [...acc.devices].sort((a, b) => b.here - a.here || b.seen - a.seen), rest = list.filter(d => !d.here);
  el.innerHTML = `<div class="acct-head"><div class="kid-top"><span class="face big">${esc(signedIn().user[0].toUpperCase())}</span><div><h1>Settings</h1><p class="soft">Signed in as <b>${esc(signedIn().user)}</b></p></div></div><button class="btn ghost small" id="out">Sign out</button></div>
    ${said ? `<p class="note" role="status">${esc(said)}</p>` : ''}
    <section class="acct-card set">
      ${item('key', 'Password', 'Your other devices sign in again after a change.', '<button class="btn ghost small" id="pw" aria-expanded="false" aria-controls="pwf">Change</button>')}
      <form id="pwf" hidden><input type="text" name="username" autocomplete="username" value="${esc(signedIn().user)}" hidden>
        <div class="duo">${field('old', 'Password now', 'current-password')}${field('new', 'New password', 'new-password')}${field('again', 'New password again', 'new-password')}</div>
        <p class="msg" role="status" aria-live="polite"></p><div class="btns"><button class="btn sun small" type="submit">Change password</button></div>
        <p class="fine">Forgot it? Use your recovery code on your computer, in <b>Settings › Doodle Account</b>.</p></form>
      ${item('heart', 'Stay signed in', 'On this device, also after you close the browser.', sw('stay', stays(), 'Stay signed in on this device'))}
    </section>
    <section class="acct-card set"><h2>Your devices</h2>
      ${list.map(d => item(kind(d.device), esc(d.device), d.here ? 'This one' : `Last used ${ago(d.seen)}`, d.here ? '' : `<button class="btn ghost small" data-out="${esc(d.id)}" aria-label="Sign out ${esc(d.device)}">Sign out</button>`)).join('')}
      ${rest.length > 1 ? '<div class="all"><button class="btn ghost small" id="all">Sign out all the others</button></div>' : ''}
    </section>
    <section class="acct-card set">
      ${item('window', 'Developer mode', 'Put your own apps in the App Store.', sw('dev', dev.on, 'Developer mode'))}
    </section>
    <section class="acct-card set">
      ${item('trash', 'Delete account', 'Your computers and files stay as they are.', '<button class="btn ghost small" id="del" aria-expanded="false" aria-controls="delf">Delete…</button>')}
      <form id="delf" hidden><p>This can’t be undone. Your reviews, your apps in the App Store and the link to your children’s computers go too.</p>
        <input type="text" name="username" autocomplete="username" value="${esc(signedIn().user)}" hidden>
        <div class="duo">${field('password', 'Your password', 'current-password')}</div>
        <p class="msg" role="status" aria-live="polite"></p><div class="btns"><button class="btn red small" type="submit">Delete for good</button><button class="btn ghost small" type="button" id="keep">Keep my account</button></div></form>
    </section>`;

  const open = (b, f, on = f.hidden) => { f.hidden = !on; b.setAttribute('aria-expanded', String(on)); b.textContent = on ? 'Cancel' : b.id === 'pw' ? 'Change' : 'Delete…'; f.reset(); f.querySelector('.msg').textContent = ''; if (on) f.querySelector('[type=password]').focus(); };
  $('pw').onclick = () => open($('pw'), $('pwf'));
  $('del').onclick = () => open($('del'), $('delf'));
  $('keep').onclick = () => { open($('del'), $('delf'), false); $('del').focus(); };
  const send = (f, work) => f.addEventListener('submit', async e => {
    e.preventDefault();
    const b = f.querySelector('[type=submit]'), m = f.querySelector('.msg');
    b.disabled = true; m.textContent = '';
    try { await work(f); } catch (x) { m.textContent = x.message; b.disabled = false; }
  });
  send($('pwf'), async f => {
    const next = f.elements.new.value, bad = tooWeak(next);
    if (bad) throw new Error(bad);
    if (next !== f.again.value) throw new Error('The two new passwords aren’t the same.');
    if (next === f.old.value) throw new Error('That’s the password you have now.');
    await changePassword(f.old.value, next);
    draw('Your password is changed.');
  });
  send($('delf'), async f => { await deleteAccount(f.password.value); location.href = '/'; });

  $('out').onclick = async () => { await signOut(); location.href = '/'; };
  $('stay').onchange = e => stay(e.target.checked);
  $('dev').onchange = async e => { e.target.disabled = true; try { await api('POST', '/dev', { on: e.target.checked }); draw(e.target.checked ? 'Developer mode is on. Your apps are on the Developer page.' : ''); } catch (x) { draw(x.message); } };
  const out = async ids => { for (const id of ids) await api('POST', '/account/out', { id }); };
  el.querySelectorAll('[data-out]').forEach(b => b.onclick = async () => { b.disabled = true; try { await out([b.dataset.out]); draw(); } catch (x) { draw(x.message); } });
  if ($('all')) $('all').onclick = async e => { e.target.disabled = true; try { await out(rest.map(d => d.id)); draw('Only this device is signed in now.'); } catch (x) { draw(x.message); } };
}
draw();
