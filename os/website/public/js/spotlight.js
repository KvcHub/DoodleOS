(function(){
  const STATIC_ITEMS = [
    {g:'Quick Actions', t:'Download DoodleOS', s:'Intel/AMD (x86_64) & ARM64 ISOs, checksums, and no-USB installers', u:'/#download', b:'Download'},
    {g:'Quick Actions', t:'Will it work on my computer?', s:'Take the 20-second hardware compatibility check (PC, Mac, MrChromebox)', u:'/hardware', b:'Quiz'},
    {g:'Quick Actions', t:'Install without a USB stick', s:'Step-by-step Windows & Linux no-USB installation guide', u:'/docs/install', b:'Guide'},
    {g:'DoodleOS websites', t:'SwitchToDoodleOS', s:'Bring your files, pictures, music and bookmarks from Windows, a Mac or Linux', u:'https://doodleos-switch.kvchub.com/', b:'Move'},
    {g:'DoodleOS websites', t:'DoodleOS Academy', s:'20 short video lessons: watch one, try it, tick it off', u:'/academy/', b:'Learn'},
    {g:'DoodleOS websites', t:'Doodle Account', s:'Sign in, set up your family, or lock a lost computer', u:'https://doodleos-cloud.kvchub.com/', b:'Account'},
    {g:'DoodleOS websites', t:'Doodle Drop', s:'Send a file to any device with a code', u:'https://doodleos-cloud.kvchub.com/drop/', b:'Send'},
    {g:'DoodleOS websites', t:'DoodleOS Developers', s:'Make your own app, on Mac, Windows or Linux', u:'https://doodleos-dev.kvchub.com/', b:'Build'},
    {g:'Quick Actions', t:'DoodleOS Blog', s:'15 long-form articles for everyday users and developers', u:'/blog/', b:'Blog'},
    {g:'Blog · For Everyone', t:'DoodleOS 1.03: What’s New & How to Upgrade', s:'Fresh ISOs, Wi-Fi fixes, Dock polish, and automatic updates', u:'/blog/1-03-release.html', b:'Release'},
    {g:'Blog · For Everyone', t:'Switching from Windows or macOS Without a USB Stick', s:'No flashing tools, no BIOS guesswork, Secure Boot ready', u:'/blog/switching-without-usb.html', b:'Guide'},
    {g:'Blog · For Everyone', t:'How DoodleOS Keeps You Safe Without Slowing Down Your PC', s:'Sandboxes, Doodle Antivirus, App Check, and encrypted quarantine', u:'/blog/staying-safe.html', b:'Privacy'},
    {g:'Blog · For Everyone', t:'Spotlight Search, Dock & Settings: Getting Around in 2 Minutes', s:'Super + Space, Clipboard History, Control Center, and Appearance', u:'/blog/getting-around.html', b:'Tips'},
    {g:'Blog · For Everyone', t:'Private, Local AI Built Into the OS', s:'Gemma 4 on your own computer, offline Q&A, automatic RAM unloading', u:'/blog/local-ai.html', b:'AI'},
    {g:'Blog · For Everyone', t:'Opening Your Existing Linux, Windows & Mac Apps', s:'How doodle-open runs .exe, AppImage, .deb, and Flatpak safely', u:'/blog/existing-apps.html', b:'Apps'},
    {g:'Blog · For Everyone', t:'Master DoodleOS with 10 Keyboard Shortcuts', s:'Spotlight, window tiling, printing, screenshots, and terminal', u:'/blog/keyboard-shortcuts.html', b:'Tips'},
    {g:'Blog · For Everyone', t:'Updates You Can Actually Undo', s:'Zero-stress updates and boot-time rollback safety net', u:'/blog/updates-and-rollbacks.html', b:'Updates'},
    {g:'Blog · For Everyone', t:'When Something Feels Off: A Calm Troubleshooting Guide', s:'Quick fixes for Wi-Fi, Bluetooth, audio, printers, and app permissions', u:'/blog/troubleshooting-guide.html', b:'Help'},
    {g:'Blog · For Developers', t:'Inside DoodleOS’s Capability Sandbox (bwrap + doodled)', s:'WebKit bubblewrap, network namespaces, SO_PEERPIDFD, and IPC', u:'/blog/capability-sandbox.html', b:'Dev'},
    {g:'Blog · For Developers', t:'Building Your First App with the DoodleOS SDK', s:'doodle.json, doodle-run --dev, and Ed25519 .doodle packaging', u:'/blog/first-sdk-app.html', b:'Dev'},
    {g:'Blog · For Developers', t:'Why DoodleOS Uses WebKit + GTK4/Libadwaita', s:'doodle-app://, CSP headers, native dialogs, and bridge.js', u:'/blog/webkit-gtk4.html', b:'Dev'},
    {g:'Blog · For Developers', t:'The Anatomy of doodle.json', s:'Permissions, host allowlists, CSP compilation, and window chrome', u:'/blog/doodle-json-manifest.html', b:'Dev'},
    {g:'Blog · For Developers', t:'Talking to the OS via window.doodle', s:'Opaque file handles, look events, print, and streaming local AI', u:'/blog/window-doodle-api.html', b:'Dev'},
    {g:'Blog · For Developers', t:'Ed25519 Signing, Key Continuity & Shipping .doodle Packages', s:'META-INF/CONTENTS, per-file SHA-256, and notarization', u:'/blog/signing-and-notarizing.html', b:'Dev'}
  ];

  let allItems = STATIC_ITEMS.slice();
  let docsLoaded = false;

  // Inject search button into header
  const topWrap = document.querySelector('header.top .wrap');
  const dlBtn = topWrap && topWrap.querySelector('.btn.sun');
  if (topWrap && dlBtn) {
    const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'spot-btn';
    btn.setAttribute('aria-label', 'Search DoodleOS');
    btn.innerHTML = `<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M10.7 3.8c3.86-.4 7.2 2.92 7.1 6.7-.08 4.3-2.81 6.86-6.9 7.1-3.72-.01-7.38-2.69-7.1-6.7-.03-3.9 2.91-6.7 7.3-7M16.1 16.2q2.25 1.76 4.5 4.5"/></svg><span>Search</span><kbd>${isMac ? '⌘K' : 'Ctrl K'}</kbd>`;
    btn.addEventListener('click', openSpot);
    topWrap.insertBefore(btn, dlBtn);
  }

  // Build modal
  const bg = document.createElement('div');
  bg.className = 'spot-bg';
  bg.setAttribute('role', 'dialog');
  bg.setAttribute('aria-modal', 'true');
  bg.setAttribute('aria-label', 'Search DoodleOS');
  bg.innerHTML = `
    <div class="spot-box">
      <div class="spot-in">
        <svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M10.7 3.8c3.86-.4 7.2 2.92 7.1 6.7-.08 4.3-2.81 6.86-6.9 7.1-3.72-.01-7.38-2.69-7.1-6.7-.03-3.9 2.91-6.7 7.3-7M16.1 16.2q2.25 1.76 4.5 4.5"/></svg>
        <input type="search" id="spot-q" placeholder="Search docs, blog articles, hardware, downloads…" autocomplete="off" spellcheck="false">
        <button type="button" class="spot-esc" id="spot-esc">ESC</button>
      </div>
      <div class="spot-list" id="spot-list" role="listbox"></div>
      <div class="spot-foot">
        <span><kbd>↑</kbd><kbd>↓</kbd> to navigate</span>
        <span><kbd>↵</kbd> to open</span>
      </div>
    </div>`;
  document.body.appendChild(bg);

  const input = document.getElementById('spot-q');
  const list = document.getElementById('spot-list');
  let shown = [];
  let idx = 0;

  function loadDocs(){
    if (docsLoaded) return;
    docsLoaded = true;
    fetch('/docs/search.json').then(r => r.ok ? r.json() : []).then(arr => {
      if (!Array.isArray(arr)) return;
      const mapped = arr.map(d => Array.isArray(d) ? ({
        g: 'Documentation',
        t: d[2] ? `${d[1]} — ${d[2]}` : (d[1] || ''),
        s: String(d[3] || '').slice(0, 110),
        u: d[0] || '/docs/',
        b: 'Docs'
      }) : ({
        g: 'Documentation',
        t: d.title || d.t || '',
        s: (d.about || d.s || d.body || '').slice(0, 110),
        u: d.url || d.u || '/docs/',
        b: 'Docs'
      })).filter(x => x.t);
      allItems = STATIC_ITEMS.concat(mapped);
      if (bg.classList.contains('open')) render(input.value);
    }).catch(() => {});
  }

  function esc(s){
    return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  function render(q){
    const needle = (q || '').trim().toLowerCase();
    const terms = needle ? needle.split(/\s+/) : [];
    shown = allItems.filter(it => {
      if (!terms.length) return it.g === 'Quick Actions' || it.g === 'Blog · For Everyone';
      const hay = (it.t + ' ' + it.s + ' ' + it.g + ' ' + it.b).toLowerCase();
      return terms.every(w => hay.includes(w));
    }).slice(0, 14);
    idx = 0;
    if (!shown.length) {
      list.innerHTML = `<div class="spot-empty">Nothing matched “${esc(q)}”. Try “install”, “AI”, “Chromebook”, or “SDK”.</div>`;
      return;
    }
    let html = '';
    let lastG = '';
    shown.forEach((it, i) => {
      if (it.g !== lastG) { lastG = it.g; html += `<div class="spot-grp">${esc(it.g)}</div>`; }
      html += `<a class="spot-item${i===0?' on':''}" href="${esc(it.u)}" data-i="${i}" role="option"><div><b>${esc(it.t)}</b><small>${esc(it.s)}</small></div><span class="spot-badge">${esc(it.b)}</span></a>`;
    });
    list.innerHTML = html;
  }

  function setActive(n){
    if (!shown.length) return;
    idx = (n + shown.length) % shown.length;
    list.querySelectorAll('.spot-item').forEach((el, i) => {
      el.classList.toggle('on', i === idx);
      if (i === idx) el.scrollIntoView({block:'nearest'});
    });
  }

  function openSpot(){
    loadDocs();
    bg.classList.add('open');
    input.value = '';
    render('');
    setTimeout(() => input.focus(), 10);
  }

  function closeSpot(){
    bg.classList.remove('open');
  }

  document.getElementById('spot-esc').addEventListener('click', closeSpot);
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
