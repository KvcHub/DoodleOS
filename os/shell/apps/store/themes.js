// Themes: colour, wallpaper and icons made by others, and sharing your own. A page in the App Store.
import { $, $$, api, esc, ic } from '../../ui/kit.js';

export const asData = file => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => no(new Error('That file can’t be read.')); r.readAsDataURL(file); });

export function themes({ view }) {
  let sort = 'liked', d = null;
  const art = t => t.wallpaper ? `background-image:url('/api/themes/picture?id=${t.id}')` : `background:radial-gradient(80% 90% at 85% 5%,${t.accent},transparent 70%),var(--paper)`;
  const card = t => `<div class="tcard"><div class="tart" style="${art(t)}"><span class="tdock"><i style="background:${t.accent}"></i><i></i><i></i></span></div><div class="row"><span class="lbl"><b>${esc(t.name)}</b><small>by ${esc(t.user)}${t.icons ? ' · with icons' : ''}</small></span><button class="btn ghost like${t.liked ? ' on' : ''}" data-tlike="${t.id}" aria-pressed="${t.liked}" aria-label="Like">${ic('heart')} ${t.likes || ''}</button>${d.current?.id === t.id ? '<span class="badge ok">In use</span>' : `<button class="btn primary" data-tuse="${t.id}">Use</button>`}</div></div>`;
  async function list() {
    d = await api('themes?sort=' + sort);
    view.innerHTML = `<h1>Themes</h1><p class="muted">A colour, a wallpaper and sometimes icons. Try one: going back is one click.</p><p id="terr" class="err" hidden></p>` +
      (d.before ? `<div class="note" style="margin-top:14px"><span class="lbl">${d.current ? `You’re using <b>${esc(d.current.name)}</b>` : 'You can go back to how it looked before'}</span><button class="btn" data-tback>Back to my own look</button></div>` : '') +
      (!d.open ? '<p class="empty">Shared themes open soon. Until then, pick a colour and your own wallpaper in Settings › Appearance.</p>' : `<div class="row" style="gap:8px;margin:16px 0">${[['liked', 'Most liked'], ['new', 'New']].map(([k, t]) => `<button class="btn${sort === k ? ' primary' : ''}" data-tsort="${k}" aria-pressed="${sort === k}">${t}</button>`).join('')}</div>` +
        (d.themes.length ? `<div class="tgrid">${d.themes.map(card).join('')}</div>` : '<p class="empty">No themes yet. The first one could be yours.</p>')) +
      `<h2>Share yours</h2><div class="group"><div class="item"><span class="lbl">App icons<small>A zip of SVG or PNG files, named like the app: org.gimp.GIMP.svg</small></span>${d.icons ? '<button class="btn ghost" data-tnoicons>Normal icons</button>' : ''}<button class="btn" data-ticons>Choose a zip…</button><input type="file" id="tzip" accept=".zip" hidden></div>
        <div class="item"><span class="lbl">How this computer looks now<small>${d.user ? 'Your colour, your wallpaper and your icons. Only share pictures that are yours to share.' : 'Sign in with your Doodle Account first (Settings › Doodle Account).'}</small></span><input class="field" id="tname" maxlength="30" placeholder="Name" style="width:170px" ${d.user ? '' : 'disabled'}><button class="btn primary" data-tshare ${d.user && d.open ? '' : 'disabled'}>Share</button></div></div><div id="tmine"></div>`;
    if (d.user && d.open) api('themes/mine').then(m => { if (m.themes.length && $('#tmine')) $('#tmine').innerHTML = `<h2>Yours</h2><div class="group">${m.themes.map(t => `<div class="item"><span class="sq" style="background:${/^#[0-9A-F]{6}$/.test(t.accent) ? t.accent : ''}"></span><span class="lbl">${esc(t.name)}<small>${{ pending: 'Waiting to be looked at', ok: `In the store · ${t.likes} likes · used ${t.used} times`, no: 'Turned down' }[t.state] || ''}</small></span><button class="btn ghost" data-tdel="${t.id}">Delete</button></div>`).join('')}</div>`; }).catch(() => {});
  }
  const say = (m, good) => { const p = $('#terr'); if (!p) return; p.textContent = m; p.hidden = false; p.classList.toggle('good', !!good); $('main').scrollTop = 0; };
  view.addEventListener('click', async e => {
    const b = e.target.closest('button'), t = b?.dataset; if (!t) return;
    try {
      let r;
      if (t.tsort) { sort = t.tsort; return await list(); }
      if (t.tuse) { b.disabled = true; b.innerHTML = '<span class="spin"></span>'; await api('themes/use', { id: t.tuse }); return await list(); }
      if (t.tlike) { if (!d.user) return say('Sign in with your Doodle Account to like a theme (Settings › Doodle Account).'); await api('themes/like', { id: t.tlike, on: !b.classList.contains('on') }); return await list(); }
      if ('tback' in t) { await api('themes/back', {}); return await list(); }
      if ('tnoicons' in t) { await api('themes/no-icons', {}); return await list(); }
      if ('ticons' in t) return $('#tzip').click();
      if ('tshare' in t) { r = await api('themes/share', { name: $('#tname').value }); await list(); return say(r.said, true); }
      if (t.tdel && confirm('Delete this theme? People who use it keep it.')) { await api('themes/delete', { id: t.tdel }); return await list(); }
    } catch (x) { if (t.tuse) await list().catch(() => {}); say(x.message || String(x)); }
  });
  view.addEventListener('change', async e => { if (e.target.id !== 'tzip' || !e.target.files[0]) return; try { const r = await api('themes/icons', { data: await asData(e.target.files[0]) }); await list(); say(r.said, true); } catch (x) { say(x.message); } });
  return { list };
}
