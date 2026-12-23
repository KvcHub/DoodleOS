(function(){
  async function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try { await navigator.clipboard.writeText(text); return true; } catch {}
    }
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.className = 'skip';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch {}
    ta.remove();
    return ok;
  }

  // 1. Auto copy button on every <pre> code block
  document.querySelectorAll('.art-body pre').forEach(pre => {
    const wrap = document.createElement('div');
    wrap.className = 'art-pre';
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'art-copy';
    btn.textContent = 'Copy';
    btn.addEventListener('click', async () => {
      const code = pre.textContent || '';
      if (!(await copyText(code))) return;
      btn.textContent = 'Copied!';
      btn.classList.add('done');
      setTimeout(() => { btn.textContent = 'Copy'; btn.classList.remove('done'); }, 1800);
    });
    wrap.appendChild(btn);
  });

  // 2. Auto "On this page" sticky TOC on wide desktop screens
  const body = document.querySelector('.art-body');
  const main = document.querySelector('.art-wrap');
  if (body && main) {
    const hs = Array.from(body.querySelectorAll('h2'));
    if (hs.length >= 3) {
      const aside = document.createElement('aside');
      aside.className = 'art-toc';
      aside.setAttribute('aria-label', 'On this page');
      let html = '<b>On this page</b><ul>';
      hs.forEach((h, i) => {
        if (!h.id) h.id = 'sec-' + (i + 1);
        html += `<li><a href="#${h.id}">${h.textContent}</a></li>`;
      });
      html += '</ul>';
      aside.innerHTML = html;
      main.classList.add('has-toc');
      main.insertBefore(aside, main.firstChild);

      const links = Array.from(aside.querySelectorAll('a'));
      const obs = new IntersectionObserver(entries => {
        entries.forEach(en => {
          if (en.isIntersecting) {
            links.forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + en.target.id));
          }
        });
      }, { rootMargin: '-20% 0px -70% 0px' });
      hs.forEach(h => obs.observe(h));
    }
  }

  // 3. Related articles strip above .art-foot
  const foot = document.querySelector('.art-foot');
  if (foot) {
    const ALL = [
      {u:'/blog/1-03-release.html', t:'DoodleOS 1.03 & 1.04: What’s New', s:'Fresh ISOs, Wi-Fi fixes, App Store progress & automatic updates.', g:'everyone', tag:'Release'},
      {u:'/blog/switching-without-usb.html', t:'Switching Without a USB Stick', s:'Install DoodleOS straight from Windows or Linux.', g:'everyone', tag:'Getting Started'},
      {u:'/blog/staying-safe.html', t:'How DoodleOS Keeps You Safe', s:'Sandboxes, Doodle Antivirus, App Check & encrypted quarantine.', g:'everyone', tag:'Privacy & Safety'},
      {u:'/blog/local-ai.html', t:'Private, Local AI Built Into the OS', s:'LFM2 1.2B & Gemma 4 running 100% on your own hardware.', g:'everyone', tag:'Local AI'},
      {u:'/blog/best-linux-for-4gb-chromebooks.html', t:'Best Lightweight Linux OS for 4 GB Chromebooks (2026)', s:'Why DoodleOS + LFM2 1.2B runs fast on older 4 GB laptops.', g:'everyone', tag:'Chromebooks'},
      {u:'/blog/dual-boot-linux-from-windows-without-usb.html', t:'Dual-Boot Linux From Windows Without a USB Stick', s:'Install DoodleOS alongside Windows with automatic BitLocker pause & ETA.', g:'everyone', tag:'Switching'},
      {u:'/blog/debian-13-vs-ubuntu-vs-linux-mint-for-beginners.html', t:'Debian 13 vs Ubuntu vs Linux Mint for Beginners', s:'Honest 2026 comparison for people leaving Windows or macOS.', g:'everyone', tag:'Comparisons'},
      {u:'/blog/capability-sandbox.html', t:'Inside the Capability Sandbox', s:'WebKit bubblewrap, bwrap --unshare-net & doodled IPC.', g:'dev', tag:'Security'},
      {u:'/blog/first-sdk-app.html', t:'Building Your First SDK App', s:'From doodle.json and live-reload to signed .doodle packages.', g:'dev', tag:'SDK'},
      {u:'/blog/window-doodle-api.html', t:'Talking to window.doodle', s:'Opaque file handles, look events, print & local AI.', g:'dev', tag:'API'},
      {u:'/blog/signing-and-notarizing.html', t:'Ed25519 Signing & Key Continuity', s:'How .doodle archives prevent zip-slip and key-swap attacks.', g:'dev', tag:'Distribution'}
    ];
    const isDev = /For Developers/i.test(document.querySelector('.art-head .eyebrow')?.textContent || '');
    const cur = location.pathname;
    const picks = ALL.filter(x => x.u !== cur && (isDev ? x.g === 'dev' : x.g === 'everyone')).slice(0, 2);
    if (picks.length) {
      const sec = document.createElement('section');
      sec.className = 'art-more';
      sec.innerHTML = `<h2>Keep exploring DoodleOS</h2><div class="art-more-grid">${picks.map(p =>
        `<a class="bcard${p.g === 'dev' ? ' dev' : ''}" href="${p.u}"><span class="tag">${p.tag}</span><h3>${p.t}</h3><p>${p.s}</p><div class="meta"><span>Read article</span><span>→</span></div></a>`
      ).join('')}</div>`;
      foot.parentNode.insertBefore(sec, foot);
    }
  }

  // 4. CSP-safe reading progress bar (<progress> element, zero inline styles)
  const old = document.getElementById('prog');
  if (old) {
    const p = document.createElement('progress');
    p.className = 'blog-prog-el';
    p.max = 100;
    p.value = 0;
    p.setAttribute('aria-hidden', 'true');
    old.replaceWith(p);
    window.addEventListener('scroll', () => {
      const h = document.documentElement;
      const denom = Math.max(1, h.scrollHeight - h.clientHeight);
      p.value = Math.min(100, Math.max(0, (h.scrollTop / denom) * 100));
    }, { passive: true });
  }
})();
