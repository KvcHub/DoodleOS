// DoodleOS website: small touches only; the page works without this file.
(() => {
  const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];

  // top bar line once the page scrolls
  const top = $('#top'), sp = $('.sp');
  const onScroll = () => {
    top.classList.toggle('scrolled', scrollY > 8);
    if (sp) sp.style.setProperty('--sp', Math.min(1, scrollY / Math.max(1, document.documentElement.scrollHeight - innerHeight)).toFixed(4));
  };
  addEventListener('scroll', onScroll, { passive: true }); addEventListener('resize', onScroll); onScroll();

  // cards lean a little toward the pointer
  if (matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)').matches) {
    $$('.tilt').forEach(el => {
      el.addEventListener('pointermove', e => {
        const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
        el.style.rotate = `${-y} ${x} 0 ${(Math.hypot(x, y) * 9).toFixed(2)}deg`;
        el.style.setProperty('--mx', ((x + 0.5) * 100).toFixed(1) + '%'); el.style.setProperty('--my', ((y + 0.5) * 100).toFixed(1) + '%');
      });
      el.addEventListener('pointerleave', () => { el.style.rotate = ''; });
    });
  }

  // fade sections in as they arrive
  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { rootMargin: '0px 0px -40px 0px' });
    $$('.rv').forEach(el => io.observe(el));
  } else $$('.rv').forEach(el => el.classList.add('in'));

  // install tabs (arrow keys move between them)
  const tabs = $$('[role=tab]');
  const show = t => {
    tabs.forEach(x => { const on = x === t; x.setAttribute('aria-selected', on); x.tabIndex = on ? 0 : -1; $('#' + x.getAttribute('aria-controls')).hidden = !on; });
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => show(t));
    t.addEventListener('keydown', e => {
      const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (d) { const n = tabs[(i + d + tabs.length) % tabs.length]; show(n); n.focus(); e.preventDefault(); }
    });
  });

  // copy buttons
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
  $$('.copy').forEach(b => {
    const label = b.getAttribute('aria-label');
    const origSvg = b.innerHTML;
    const checkSvg = '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M4.2 12.7q2.64 2.44 5.2 5.3Q14.4 11.27 20.1 6"/></svg>';
    b.addEventListener('click', async () => {
      const src = $('#' + b.dataset.copy);
      if (!src) return;
      const text = [...src.childNodes].filter(n => n.nodeType === 3 || n.tagName !== 'BUTTON').map(n => n.textContent).join('').trim();
      if (!(await copyText(text))) return;
      b.classList.add('done'); b.innerHTML = checkSvg; b.setAttribute('aria-label', 'Copied');
      setTimeout(() => { b.classList.remove('done'); b.innerHTML = origSvg; b.setAttribute('aria-label', label); }, 1600);
    });
  });

  // light / dark compare slider
  const cmp = $('#compare');
  if (cmp) { const r = $('input', cmp); const set = () => cmp.style.setProperty('--x', r.value + '%'); r.addEventListener('input', set); set(); }

  // suggest the right download and install tab for this computer
  const ua = navigator.userAgent, uad = navigator.userAgentData;
  const os = /Windows/.test(ua) ? 'win' : /Android|iPhone|iPad/.test(ua) ? '' : /Mac OS X|Macintosh/.test(ua) ? 'mac' : /Linux|X11|CrOS/.test(ua) ? 'linux' : '';
  const mark = arch => { const p = $('#pick-' + arch); if (p) p.classList.add('rec'); };
  if (os === 'win') show($('#t-win'));
  if (os === 'linux') show($('#t-linux'));
  if (os === 'mac') show($('#t-usb'));
  const guess = arch => { if (os === 'win' || os === 'linux') mark(arch === 'arm' ? 'arm64' : 'amd64'); else if (os === 'mac' && arch === 'arm') mark('arm64'); };
  if (uad && uad.getHighEntropyValues) uad.getHighEntropyValues(['architecture']).then(v => guess(v.architecture), () => guess(/aarch64|arm/i.test(ua) ? 'arm' : 'x86'));
  else guess(/aarch64|arm64/i.test(ua) ? 'arm' : 'x86');
})();
