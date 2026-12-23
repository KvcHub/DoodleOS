// App Store: one store for every app, from Flathub and from developers who send theirs in (a.made). Same cards, same pages, same lists.
// Routes: #, #installed, #cat/ID, #search/Q, #app/KEY, #themes, #publish.   KEY: the app's id, with a ~ in front if a.made.
import { $, $$, api, on, ic, esc, followLook, host } from '../../ui/kit.js';
import { reviews } from './reviews.js';
import { publish } from './publish.js';
import { themes } from './themes.js';

// An app's website from the catalog, only if it's a real web address (never javascript: or anything else).
function webLink(url) {
  let u; try { u = new URL(url); } catch { return ''; }
  if (u.protocol !== 'https:' && u.protocol !== 'http:') return '';
  return `<a class="fact" href="${esc(u.href)}" style="color:inherit;text-decoration:none"><small>Website</small>${esc(u.hostname)}</a>`;
}
followLook();

const jobs = {}, installed = new Set(), updates = new Set();
let cats = [], turn = 0;
const view = $('#view');
const num = n => n == null ? '' : n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, '') + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'K' : String(n);
const keyOf = a => (a.made ? '~' : '') + a.id, made = k => k[0] === '~', idOf = k => k.replace(/^~/, '');
const safeImg = u => (/^https:\/\/dl\.flathub\.org\//.test(u || '') ? esc(u) : '../../ui/app.svg');
const pic = a => a.made ? `/api/dstore/icon?id=${encodeURIComponent(a.id)}` : safeImg(a.icon);
const WORDS = { download: 'Getting it…', checking: 'Checking that it’s safe…' };

// What the lists say about an app: is it here, is there a newer one, is it being installed right now.
function learn(a) {
  const k = keyOf(a);
  if ('installed' in a || a.where) (a.where || a.installed) ? installed.add(k) : installed.delete(k);
  if (a.made) a.update ? updates.add(k) : updates.delete(k);
  if (a.job?.state === 'running') jobs[k] = a.job;
  return a;
}
function button(k, big) {
  const j = jobs[k], c = `get${big ? ' big' : ''}`;
  if (j?.state === 'running') {
    const say = WORDS[j.phase] || (j.action === 'uninstall' ? 'Removing' : 'Installing');
    return j.pct == null || j.phase === 'checking' ? `<span class="ring busy" role="img" title="${say}" aria-label="${say}"><span class="spin"></span></span>` : `<span class="ring" style="--p:${j.pct}" role="img" title="${say} ${j.pct}%" aria-label="${say} ${j.pct}%"></span>`;
  }
  if (updates.has(k)) return `<button class="btn primary ${c}" data-get="${esc(k)}">Update</button>`;
  if (installed.has(k)) return `<button class="btn ${c}" data-open="${esc(k)}">Open</button>`;
  return `<button class="btn primary ${c}" data-get="${esc(k)}">Get</button>`;
}
const card = a => `<div class="card" data-app="${esc(keyOf(a))}" role="link" tabindex="0"><img src="${pic(a)}" alt="" loading="lazy">
  <span class="lbl"><b>${esc(a.name)}</b><small>${esc(a.summary || '')}</small></span>${button(keyOf(a))}</div>`;
const grid = list => list.length ? `<div class="grid">${list.map(a => card(learn(a))).join('')}</div>` : '<p class="empty">Nothing here.</p>';
const loading = () => { view.innerHTML = '<p class="empty"><span class="spin"></span></p>'; };
const fail = e => { view.innerHTML = `<h1>Can’t load the App Store</h1><p class="muted">${esc(e.message)}</p><button class="btn" style="margin-top:14px" id="retry">Try again</button>`; $('#retry').onclick = route; };
const acts = k => button(k, true) + (installed.has(k) && jobs[k]?.state !== 'running' ? `<button class="btn ghost" data-remove="${esc(k)}">Remove</button>` : '');
const day = t => t ? new Date(t * 1000).toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' }) : '';

// Both kinds of app in the shape the page shows.
async function details(k) {
  if (!made(k)) return api('store/app?id=' + encodeURIComponent(k));
  const a = await api('dstore/app?id=' + encodeURIComponent(idOf(k)));
  return { ...a, description: (a.about || '').split(/\n\n+/).filter(Boolean).map(text => ({ kind: 'p', text })), screenshots: [], verified: true, installs: a.downloads, updated: a.changed };
}

// Every page gets `put`, which shows its HTML, unless the person has gone to another page in the meantime.
const ROUTES = {
  '': async put => {
    const d = await api('store/home');
    cats = d.categories; drawCats(); d.installed.forEach(learn);
    put(`<h1>Discover</h1><p class="muted">Thousands of apps, each in its own safe sandbox.</p>
      <h2>Popular</h2>${grid(d.popular.slice(0, 18))}
      <h2>Browse</h2><div class="cats">${d.categories.map(c => `<button class="cat" data-cat="${esc(c.id)}">${esc(c.name)}</button>`).join('')}</div>
      <h2>New</h2>${grid(d.new.slice(0, 12))}
      <div class="note">${ic('window')}<span><b>Have a Windows program?</b> Just open the .exe file. It asks before it runs, and runs in a sandbox.<br><span class="muted small">For Windows games, get Steam here: it includes Proton, the best game translator.</span></span></div>
      <div class="note" style="margin-top:12px">${ic('code')}<span class="lbl"><b>Made an app?</b> Put it in the App Store, next to all the others.</span><a class="btn" href="#publish">Publish an app</a></div>`);
  },
  installed: async put => {
    const list = await api('store/installed');
    installed.clear(); updates.clear(); list.forEach(learn);
    put(`<h1>Installed</h1><p class="muted">The apps you installed. Updates come through Settings → Software Update.</p><div style="margin-top:18px">${list.length ? `<div class="group">${list.map(a => { const k = keyOf(a);
      return `<div class="item" data-app="${esc(k)}"><img src="/api/icon?name=${encodeURIComponent(a.id)}&size=64" alt="" style="width:32px;height:32px"><span class="lbl">${esc(a.name)}<small>${esc(a.version || '')}${a.where === 'system' ? ' · for everyone' : ''}</small></span>${button(k)}<button class="btn ghost" data-remove="${esc(k)}">Remove</button></div>`; }).join('')}</div>` : '<p class="empty">Nothing yet. Find something in Discover.</p>'}</div>`);
  },
  cat: async (put, id) => { const d = await api('store/category?c=' + encodeURIComponent(id)); put(`<h1>${esc(d.name)}</h1>${grid(d.apps)}`); },
  search: async (put, q) => { if (document.activeElement !== $('#q')) $('#q').value = q; const d = await api('store/search?q=' + encodeURIComponent(q)); put(`<h1>Results for “${esc(q)}”</h1>${grid(d.apps)}`); },
  app: async (put, k) => {
    const a = learn(await details(k));
    const facts = [['Version', a.version], ['Downloads', num(a.installs)], ['Updated', day(+a.updated)], ['Size', a.size ? Math.max(1, Math.round(a.size / 1000)) + ' KB' : ''], ['License', a.made ? '' : a.free ? 'Free and open source' : (a.license || 'Proprietary')], ['Sandbox', 'Runs in its own sandbox'], ['Comes from', a.made ? 'Its developer, checked by DoodleOS' : 'Flathub']];
    put(`<div class="hero"><img class="icon" src="${pic(a)}" alt=""><span class="lbl"><h1>${esc(a.name)}</h1><div class="muted">${esc(a.developer || '')}${a.verified ? ` <span class="badge y">${ic('check')} ${a.made ? 'Doodle Signature' : 'Verified'}</span>` : ''}</div>
        <div style="margin-top:6px">${esc(a.summary || '')}</div></span><span class="row" id="act" style="gap:8px">${acts(k)}</span></div>
      ${a.screenshots.length ? `<div class="shots">${a.screenshots.map(s => `<img src="${safeImg(s.src)}" alt="${esc(s.caption)}" loading="lazy">`).join('')}</div>` : ''}
      <div class="desc" style="margin-top:18px">${describe(a.description)}</div>
      ${a.permissions ? `<h2>What it can use</h2><ul class="perm">${a.permissions.map(p => `<li>${esc(p)}</li>`).join('')}${a.privacy ? `<li>${esc(a.privacy)}</li>` : ''}</ul>` : ''}
      <div class="facts">${facts.filter(f => f[1]).map(([t, v]) => `<div class="fact"><small>${t}</small>${esc(String(v))}</div>`).join('')}${webLink(a.website)}</div>
      ${a.made ? R.draw(a) : ''}`);
  },
};
function describe(blocks) {
  let out = '', list = false;
  for (const b of blocks) {
    if (b.kind === 'li' && !list) { out += '<ul>'; list = true; }
    if (b.kind !== 'li' && list) { out += '</ul>'; list = false; }
    out += b.kind === 'li' ? `<li>${esc(b.text)}</li>` : `<p>${esc(b.text)}</p>`;
  }
  return out + (list ? '</ul>' : '');
}
function drawCats() {
  $('#catnav').innerHTML = cats.map(c => `<a href="#cat/${esc(encodeURIComponent(c.id))}" data-r="cat/${esc(c.id)}">${esc(c.name)}</a>`).join('');
  markNav();
}
function markNav() { const r = location.hash.slice(1); $$('nav a').forEach(a => a.classList.toggle('on', a.dataset.r === r)); }

async function route() {
  let h; try { h = decodeURIComponent(location.hash.slice(1)); } catch { h = ''; }
  const m = h.match(/^appstream:\/*(.+)$/);              // links like appstream://org.gimp.GIMP from the browser
  if (m) { location.replace('#app/' + m[1]); return; }
  const [r, ...rest] = h.split('/'), mine = ++turn;
  if (r !== 'search' && document.activeElement !== $('#q')) $('#q').value = '';
  markNav(); loading();
  try { await (ROUTES[r] || ROUTES[''])(html => { if (mine === turn) view.innerHTML = html; }, rest.join('/')); } catch (e) { if (mine === turn) fail(e); }
  if (mine === turn) $('main').scrollTop = 0;
}

const no = (what, e) => alert(`Couldn’t ${what} the app: ${e.message || e}`);
view.addEventListener('click', e => {
  const t = e.target.closest('[data-get],[data-open],[data-remove],[data-cat],[data-app]'); if (!t || (t.dataset.app && e.target.closest('button,a'))) return;
  const { get, open, remove, cat, app } = t.dataset;
  if (get) {
    jobs[get] = { state: 'running', pct: made(get) ? null : 0, action: 'install' };
    refresh(get);
    api(made(get) ? 'dstore/install' : 'store/install', { id: idOf(get) }).catch(x => { delete jobs[get]; refresh(get); no('install', x); });
  } else if (open) (made(open) ? api('launch', { id: idOf(open) + '.desktop' }) : api('store/open', { id: open })).catch(x => no('open', x));
  else if (remove) {
    if (!confirm(made(remove) ? 'Remove this app and what it saved?' : 'Remove this app? Its settings and files stay, in case you get it again.')) return;
    jobs[remove] = { state: 'running', pct: made(remove) ? null : 0, action: 'uninstall' };
    refresh(remove);
    api(made(remove) ? 'dstore/remove' : 'store/remove', { id: idOf(remove) }).catch(x => { delete jobs[remove]; refresh(remove); no('remove', x); });
  } else if (cat) location.hash = 'cat/' + cat;
  else if (app) location.hash = 'app/' + app;
});
view.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.dataset.app) location.hash = 'app/' + e.target.dataset.app; });
let qt;
$('#q').addEventListener('input', e => { clearTimeout(qt); const v = e.target.value.trim(); qt = setTimeout(() => { location.hash = v ? 'search/' + encodeURIComponent(v) : ''; }, 300); });

// Swap only the buttons of the app whose state changed, so scrolling and typing aren't disturbed.
function refresh(k) {
  $$(`[data-app="${CSS.escape(k)}"] :is(.get,.ring)`).forEach(el => { el.outerHTML = button(k); });
  if (location.hash === '#app/' + k && $('#act')) $('#act').innerHTML = acts(k);
}
function news(k, j) {
  if (j.state === 'running') jobs[k] = j; else delete jobs[k];
  if (j.state === 'done') {
    j.action === 'install' ? installed.add(k) : installed.delete(k);
    updates.delete(k);
    if (location.hash === '#installed' || (made(k) && location.hash === '#app/' + k)) return route();      // the list changed, or now it can be reviewed
  }
  refresh(k);
  if (j.state === 'error') no(j.action === 'install' ? 'install' : 'remove', j.error);
}
on('store', d => news(d.id, d.job));
on('dstore', d => news('~' + d.id, d.job));
const R = reviews({ view, again: route }), P = publish({ view });
ROUTES.themes = themes({ view }).list; ROUTES.publish = P.page;
addEventListener('hashchange', route);
// What's installed can change outside the store (a Terminal, Settings, another computer through Sync): look again
// whenever the store comes back to the front or the list of apps changes, so a button never says Open for an app that's gone.
function recheck() {
  api('store/installed').then(l => {
    const now = new Set(l.map(keyOf));
    [...installed].forEach(k => { if (!now.has(k) && jobs[k]?.state !== 'running') { installed.delete(k); updates.delete(k); refresh(k); } });
    l.forEach(a => { learn(a); refresh(keyOf(a)); });
  }).catch(() => {});
}
recheck();
addEventListener('focus', recheck);
document.addEventListener('visibilitychange', () => { if (!document.hidden) recheck(); });
on('apps', recheck);
if (location.hash) api('store/home').then(d => { cats = d.categories; drawCats(); }).catch(() => {});
route();
host({ type: 'ready', title: 'App Store' });
