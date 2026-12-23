// The Doodle Account's home: sign in once, then everything for your computers and your family is one click away.
import { $, esc, api, signedIn, signInBox, signOut, ring } from '/account.js';
import { ART, ring as drawings } from '/art.js';

const T = (href, art, title, text, cls = '') => `<a class="app ${cls}" href="${href}">${ART[art]}<span class="txt"><b>${title}</b><small>${text}</small></span></a>`;
const HELP = c => T('/help/', 'help', 'Help somebody', 'See their screen when they read you a code.', c), DROP = c => T('https://doodleos-drop.kvchub.com/', 'drop', 'Doodle Drop', 'Send a file to any computer or phone.', c);

async function draw() {
  const el = $('hub');
  if (!signedIn()) {
    el.innerHTML = `<div class="gate">${drawings()}<h1>Doodle Account</h1><p class="lead">One account for all your DoodleOS computers.</p><div id="signin"></div></div>
      <h2 class="sub">No account needed</h2><div class="home">${T('/lock/', 'lock', 'Lock a lost computer', 'With the code from Settings › Remote Lock.')}${HELP()}${DROP()}</div>`;
    return signInBox($('signin'), draw, '');
  }
  el.innerHTML = '<p class="soft center">Loading…</p>';
  let r = { boxes: [], devices: {} }, dev = { on: false };
  try { [r, dev] = await Promise.all([ring(), api('GET', '/dev').catch(() => ({ on: false }))]); } catch (e) { el.innerHTML = `<p class="note">${esc(e.message)}</p>`; return; }
  const pcs = Object.values(r.devices || {}), kids = r.boxes.length;
  const locks = pcs.filter(p => p.lock).length, rest = dev.on ? 'w3' : '';
  el.innerHTML = `<div class="acct-head"><div class="kid-top"><span class="face big">${esc(signedIn().user[0].toUpperCase())}</span><div><h1>Hi, ${esc(signedIn().user)}</h1><p class="soft">Your Doodle Account</p></div></div><button class="btn ghost small" id="out">Sign out</button></div>
    <div class="home">
      ${T('/family/', 'family', 'Family', kids ? `${kids} child’s computer${kids > 1 ? 's' : ''}. Screen time, bedtime and apps.` : 'Set screen time, bedtime and apps from anywhere.', 'w4 sun')}
      ${T('/lock/', 'lock', 'Find and lock', locks ? `Lock ${locks > 1 ? 'one of your computers' : 'your computer'} if it’s lost.` : 'Turn on Remote Lock on your computer first.', 'dark')}
      ${DROP(rest)}${HELP(rest)}
      ${dev.on ? T('/publish/', 'dev', 'Developer', 'Your apps, downloads and reviews.', rest) : ''}
      ${T('/settings/', 'gear', 'Settings', 'Password, your devices and more.', rest)}
    </div>`;
  $('out').onclick = async () => { await signOut(); draw(); };
}
draw();
