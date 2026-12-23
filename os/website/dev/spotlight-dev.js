(function(){
  const SITE = document.querySelector('a[href$="/docs/sdk"]')?.href.replace(/\/docs\/sdk$/, '') || 'https://doodleos.kvchub.com';
  const ITEMS = [
    {g:'On This Page', t:'Quick Start (DoodleOS SDK)', s:'Install doodle-sdk on macOS, Windows, or Linux and run your first app', u:'/#start', b:'Start'},
    {g:'On This Page', t:'Interactive doodle.json Playground', s:'Toggle permissions and preview the live DoodleOS Install dialog', u:'/#playground', b:'Live'},
    {g:'On This Page', t:'App Check', s:'How DoodleOS verifies signatures, hashes, and developer keys offline', u:'/#appcheck', b:'Trust'},
    {g:'On This Page', t:'Signing & Doodle Signature', s:'Generate an Ed25519 key, pack a .doodle file, and notarize', u:'/#sign', b:'Sign'},
    {g:'On This Page', t:'window.doodle API Reference', s:'Files, storage, notifications, clipboard, print, look, and local AI', u:'/#api', b:'API'},
    {g:'On This Page', t:'Pre-Publish Checklist', s:'Check manifest, privacy declarations, key backup, and notarization', u:'/#ship', b:'Ship'},
    {g:'Guides & Deep Dives', t:'Learn to Code with DoodleOS', s:'Beginner-friendly interactive guide to building your first app', u:'/learn', b:'Guide'},
    {g:'Guides & Deep Dives', t:'Inside DoodleOS’s Capability Sandbox', s:'WebKit bubblewrap, bwrap --unshare-net, and doodled IPC', u:SITE + '/blog/capability-sandbox.html', b:'Blog'},
    {g:'Guides & Deep Dives', t:'The Anatomy of doodle.json', s:'Permissions, host allowlists, CSP compilation, and window chrome', u:SITE + '/blog/doodle-json-manifest.html', b:'Blog'},
    {g:'Guides & Deep Dives', t:'Talking to the OS via window.doodle', s:'Opaque file handles, look events, print, and streaming Gemma 4', u:SITE + '/blog/window-doodle-api.html', b:'Blog'},
    {g:'Guides & Deep Dives', t:'Ed25519 Signing & Key Continuity', s:'META-INF/CONTENTS, per-file SHA-256, and zip-slip defenses', u:SITE + '/blog/signing-and-notarizing.html', b:'Blog'},
    {g:'Guides & Deep Dives', t:'Full SDK Documentation', s:'Complete manifest, CLI, and API docs', u:SITE + '/docs/sdk', b:'Docs'}
  ];

  const topWrap = document.querySelector('header.top .wrap');
  const ctaBtn = topWrap && topWrap.querySelector('.btn.sun');
  if (topWrap && ctaBtn) {
    const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'dspot-btn';
    btn.setAttribute('aria-label', 'Search Developer Portal');
    btn.innerHTML = `<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M10.7 3.8c3.86-.4 7.2 2.92 7.1 6.7-.08 4.3-2.81 6.86-6.9 7.1-3.72-.01-7.38-2.69-7.1-6.7-.03-3.9 2.91-6.7 7.3-7M16.1 16.2q2.25 1.76 4.5 4.5"/></svg><span>Search</span><kbd>${isMac ? '⌘K' : 'Ctrl K'}</kbd>`;
    btn.addEventListener('click', openSpot);
    topWrap.insertBefore(btn, ctaBtn);
  }

  const bg = document.createElement('div');
  bg.className = 'dspot-bg';
  bg.setAttribute('role', 'dialog');
  bg.setAttribute('aria-modal', 'true');
  bg.setAttribute('aria-label', 'Search Developer Portal');
  bg.innerHTML = `
    <div class="dspot-box">
      <div class="dspot-in">
        <svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M10.7 3.8c3.86-.4 7.2 2.92 7.1 6.7-.08 4.3-2.81 6.86-6.9 7.1-3.72-.01-7.38-2.69-7.1-6.7-.03-3.9 2.91-6.7 7.3-7M16.1 16.2q2.25 1.76 4.5 4.5"/></svg>
        <input type="search" id="dspot-q" placeholder="Jump to API, playground, signing, sandbox blog…" autocomplete="off" spellcheck="false">
        <button type="button" class="dspot-esc" id="dspot-esc">ESC</button>
      </div>
      <div class="dspot-list" id="dspot-list" role="listbox"></div>
      <div class="dspot-foot">
        <span><kbd>↑</kbd><kbd>↓</kbd> navigate</span>
        <span><kbd>↵</kbd> open</span>
      </div>
    </div>`;
  document.body.appendChild(bg);

  const input = document.getElementById('dspot-q');
  const list = document.getElementById('dspot-list');
  let shown = [];
  let idx = 0;

  function esc(s){
    return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  function render(q){
    const terms = (q || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
    shown = ITEMS.filter(it => {
      if (!terms.length) return true;
      const hay = (it.t + ' ' + it.s + ' ' + it.g + ' ' + it.b).toLowerCase();
      return terms.every(w => hay.includes(w));
    });
    idx = 0;
    if (!shown.length) {
      list.innerHTML = `<div class="dspot-empty">No match for “${esc(q)}”. Try “playground”, “AI”, “sign”, or “API”.</div>`;
      return;
    }
    let html = '', lastG = '';
    shown.forEach((it, i) => {
      if (it.g !== lastG) { lastG = it.g; html += `<div class="dspot-grp">${esc(it.g)}</div>`; }
      html += `<a class="dspot-item${i===0?' on':''}" href="${esc(it.u)}" role="option"><div><b>${esc(it.t)}</b><small>${esc(it.s)}</small></div><span class="dspot-badge">${esc(it.b)}</span></a>`;
    });
    list.innerHTML = html;
    list.querySelectorAll('.dspot-item').forEach(a => a.addEventListener('click', () => closeSpot()));
  }

  function setActive(n){
    if (!shown.length) return;
    idx = (n + shown.length) % shown.length;
    list.querySelectorAll('.dspot-item').forEach((el, i) => {
      el.classList.toggle('on', i === idx);
      if (i === idx) el.scrollIntoView({block:'nearest'});
    });
  }

  function openSpot(){
    bg.classList.add('open');
    input.value = '';
    render('');
    setTimeout(() => input.focus(), 10);
  }

  function closeSpot(){ bg.classList.remove('open'); }

  document.getElementById('dspot-esc').addEventListener('click', closeSpot);
  bg.addEventListener('click', e => { if (e.target === bg) closeSpot(); });
  input.addEventListener('input', () => render(input.value));
  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      bg.classList.contains('open') ? closeSpot() : openSpot();
    } else if (bg.classList.contains('open')) {
      if (e.key === 'Escape') { e.preventDefault(); closeSpot(); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); setActive(idx + 1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(idx - 1); }
      else if (e.key === 'Enter' && shown[idx]) { e.preventDefault(); location.href = shown[idx].u; closeSpot(); }
    }
  });
})();
