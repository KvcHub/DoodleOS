// The site's marker: draws a stroke around, under or through every word with data-dd, when it comes into view.
// Also makes the menu for phones from the links in the top bar. The pages work without this file.
(() => {
  const NS = 'http://www.w3.org/2000/svg', calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  // each one gets the word's width and height (px) and gives back the strokes; nothing is quite straight, like by hand
  const DRAW = {
    under: (w, h) => [`M${-w * .02} ${h * .98} C${w * .2} ${h * .88} ${w * .62} ${h * .9} ${w * 1.02} ${h * .95} C${w * .7} ${h * .97} ${w * .38} ${h * 1.02} ${w * .16} ${h * 1.1}`],
    circle: (w, h) => [`M${w * .66} ${h * .0} C${w * .3} ${-h * .12} ${-w * .07} ${h * .06} ${-w * .055} ${h * .56} C${-w * .04} ${h * 1.1} ${w * .42} ${h * 1.17} ${w * .74} ${h * 1.08} C${w * 1.08} ${h * .98} ${w * 1.12} ${h * .5} ${w * 1.01} ${h * .22} C${w * .9} ${-h * .06} ${w * .55} ${-h * .1} ${w * .24} ${h * .02}`],
    scribble: (w, h) => [`M${-w * .03} ${h * .66} C${w * .12} ${h * .3} ${w * .16} ${h * .34} ${w * .13} ${h * .74} S${w * .3} ${h * .28} ${w * .31} ${h * .4} S${w * .27} ${h * .86} ${w * .36} ${h * .74} S${w * .5} ${h * .26} ${w * .52} ${h * .42} S${w * .49} ${h * .86} ${w * .58} ${h * .7} S${w * .73} ${h * .28} ${w * .74} ${h * .44} S${w * .71} ${h * .84} ${w * .8} ${h * .7} S${w * .95} ${h * .36} ${w * 1.04} ${h * .46}`],
    burst: (w, h) => [`M${w * 1.03} ${h * .16} L${w * 1.03 + h * .13} ${-h * .12}`, `M${w * 1.03 + h * .13} ${h * .3} L${w * 1.03 + h * .38} ${h * .12}`, `M${w * 1.03 + h * .15} ${h * .52} L${w * 1.03 + h * .44} ${h * .55}`],
  };
  const THICK = { under: .1, circle: .075, scribble: .085, burst: .085 };
  const draw = el => {
    const kind = el.dataset.dd, w = el.offsetWidth, h = el.offsetHeight;
    if (!DRAW[kind] || !w) return;
    let s = el.querySelector('.dd');
    const on = s && s.classList.contains('on');
    if (!s) { s = document.createElementNS(NS, 'svg'); s.setAttribute('class', 'dd' + (kind === 'scribble' ? ' over' : '')); s.setAttribute('aria-hidden', 'true'); el.append(s); }
    s.replaceChildren(...DRAW[kind](w, h).map(d => { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('stroke-width', Math.max(4, h * THICK[kind]).toFixed(1)); return p; }));
    for (const p of s.children) p.style.setProperty('--len', Math.ceil(p.getTotalLength()) + 2);
    if (on || calm) s.classList.add('on');
  };
  const words = new Set();
  let io = null;
  const watch = root => root.querySelectorAll('[data-dd]').forEach(w => { if (words.has(w)) return; words.add(w); draw(w); if (io) io.observe(w); else w.querySelector('.dd')?.classList.add('on'); });
  const start = () => {
    if ('IntersectionObserver' in window) {
      io = new IntersectionObserver(es => es.forEach(e => {
        if (!e.isIntersecting) return;
        io.unobserve(e.target);
        setTimeout(() => e.target.querySelector('.dd')?.classList.add('on'), +(e.target.dataset.wait || 350));
      }), { threshold: .6 });
    }
    watch(document);
    new MutationObserver(() => { words.forEach(w => w.isConnected || words.delete(w)); watch(document); }).observe(document.querySelector('main') || document.body, { childList: true });
    let t; addEventListener('resize', () => { clearTimeout(t); t = setTimeout(() => words.forEach(draw), 150); });
  };
  // arrows typed in links and buttons become drawn ones
  const ARROW = { '→': '', '←': 'l', '↗': 'u', '↓': 'd' }, arrow = c => {
    const s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
    s.setAttribute('class', 'hd ar ' + ARROW[c]); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    p.setAttribute('d', 'M3.6 12.2q8.18-1.17 16.4-.1M13.5 5.6q3.49 3.69 6.6 6.4-3.74 2.49-6.7 6.5'); s.append(p); return s;
  };
  const arrows = root => { for (const el of root.querySelectorAll('a, button, .jmeta span, .st-hint')) for (const t of [...el.childNodes]) {
    const m = t.nodeType === 3 && /^(\s*)([→←↗↓]?)([^→←↗↓]*)([→←↗↓]?)(\s*)$/.exec(t.data);
    if (!m || !(m[2] || m[4])) continue;
    t.replaceWith(...[m[1], m[2] && arrow(m[2]), m[3], m[4] && arrow(m[4]), m[5]].filter(Boolean));
  } };
  arrows(document);
  new MutationObserver(l => l.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 && arrows(n.parentNode || n)))).observe(document.querySelector('main') || document.body, { childList: true, subtree: true });
  document.querySelectorAll('.top nav a.ext').forEach(a => a.append(' ', arrow('↗')));
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(start); else start();

  // the menu
  const top = document.querySelector('.top'), nav = top && top.querySelector('nav'), root = document.documentElement;
  if (nav) {
    const b = document.createElement('button'), sheet = document.createElement('div');
    b.className = 'menu-b'; b.type = 'button'; b.append(document.createElement('i'), document.createElement('i'));
    sheet.className = 'menu-s'; sheet.id = 'menu-s';
    b.setAttribute('aria-controls', 'menu-s');
    [...nav.querySelectorAll('a')].forEach((a, i) => { const c = a.cloneNode(true); c.removeAttribute('class'); c.style.setProperty('--i', i); sheet.append(c); });
    const set = on => { root.classList.toggle('menu-on', on); b.setAttribute('aria-expanded', String(on)); b.setAttribute('aria-label', on ? 'Close the menu' : 'Menu'); };
    set(false);
    b.addEventListener('click', () => set(!root.classList.contains('menu-on')));
    sheet.addEventListener('click', e => { if (e.target.closest('a')) set(false); });
    addEventListener('keydown', e => { if (e.key === 'Escape' && root.classList.contains('menu-on')) { set(false); b.focus(); } });
    matchMedia('(min-width:941px)').addEventListener('change', e => { if (e.matches) set(false); });
    top.querySelector('.wrap').append(b); top.after(sheet); root.classList.add('has-menu');
  }
})();
