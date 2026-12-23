// DoodleOS 2.0: the intro on someone's first visit to the home page (about 24 seconds, once per browser), with music
// (js/intro-music.js, made in the browser, only when someone turns the sound on: browsers don't allow sound by itself).
// Everything on screen is a function of the time t, so it can also be rendered frame by frame into a video:
//   /?intro=1            play it again          /?intro=1&render=1   for the renderer (window.INTRO.renderAt, INTRO.audio)
// Skipped by itself for people who ask for less motion, for robots, inside frames, and when a link points into the page.
(() => {
  'use strict';
  const Q = new URLSearchParams(location.search), FORCE = Q.get('intro') === '1', RENDER = FORCE && Q.has('render');
  const KEY = 'doodleos-intro';
  let seen = false;
  try { seen = localStorage.getItem(KEY) === '2.0'; } catch { seen = true; }      // no storage: don't risk showing it every time
  const quiet = matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.webdriver || window.top !== window ||
    (navigator.connection && navigator.connection.saveData) || (location.hash && location.hash !== '#main');
  if (!FORCE && (seen || quiet)) return;
  try { localStorage.setItem(KEY, '2.0'); } catch {}

  const IMG = [
    ['img/2.0-jobs-plan.png', 'Tell it a chore.', 'Jobs shows you the plan first. One click undoes it.'],
    ['img/2.0-goback.png', 'Go back an hour.', 'Something broke? Undo the whole computer.'],
    ['img/2.0-photos.jpg', 'Every photo, sorted.', 'By month, with edits you can always take back.'],
    ['img/spotlight-dark.png', 'Find anything.', 'Super + Space. Apps, files, settings, answers.'],
    ['img/2.0-store.jpg', 'Thousands of apps.', 'One click each, every one in its own safe box.'],
    ['img/control.png', 'Everything, one click.', 'Wi-Fi, sound, dark mode, right there.'],
    ['img/2.0-look.jpg', 'Make it yours.', 'Colours, wallpapers, the Dock, light or dark.'],
    ['img/settings-virus.png', 'Protected from day one.', 'Virus Protection and App Check, built in.'],
    ['img/settings-ai.png', 'An AI that stays home.', 'Optional, and it runs on your computer.'],
    ['img/2.0-whatsnew.png', 'And so much more.', 'Face login, Phone Connect, Sync, the Academy…'],
  ];
  const CHIPS = [['Documents', '#7cc4ff'], ['Photos', '#ffb35c'], ['Music', '#ff7ab8'], ['Bookmarks', '#f5e636'], ['Videos', '#b18cff'], ['Desktop', '#6fe0a8'], ['Downloads', '#ffd36e'], ['Your app list', '#9fe7ff']];
  // the beat: 120 a minute from 3.3 s (js/intro-music.js uses the same times)
  const C0 = 3.3, STEP = 1, CD = 1.6;                       // the pictures: one on every other beat, each on screen for CD
  const SW = 13.3, SLAM = 17.3, WALL = 19.3, HERE = 19.8, REVEAL = 22.8, DUR = RENDER ? 25 : 24.4;
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const out = x => 1 - Math.pow(1 - clamp(x), 3);
  const inn = x => Math.pow(clamp(x), 3);
  const io = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
  const back = x => { x = clamp(x); const c = 1.7; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
  const span = (t, a, b) => clamp((t - a) / (b - a));
  const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
  const set = (e, o, tr, extra) => { e.style.opacity = o; if (tr != null) e.style.transform = tr; if (extra) Object.assign(e.style, extra); };

  // the cover goes up before the page draws, then its look arrives in intro.css
  const root = el('div', 'intro');
  root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-label', 'DoodleOS 2.0 intro');
  Object.assign(root.style, { position: 'fixed', inset: '0', zIndex: '2147483000', background: '#14130b' });
  document.documentElement.classList.add('intro-on');
  document.documentElement.append(root);
  const css = el('link'); css.rel = 'stylesheet'; css.href = 'intro.css'; document.head.append(css);

  const title = 'DoodleOS'.split('').map(c => `<span class="ch">${c}</span>`).join('') + '<span class="sp"> </span><span class="v ch">2.0</span>';
  const speaker = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9.6q1.61-.02 3.5-.1 2.17-1.67 4.6-4.2-.75 6.71 0 13.4-2.39-2.37-4.7-4.2-1.64-.31-3.4 0-.6-2.12 0-4.9z"/><path class="w1" d="M15.500 8.700q2.900 3.300.1 6.600"/><path class="w2" d="M18.200 5.900q5.200 6 .2 12.300"/></svg>';
  root.innerHTML = `
    <div class="i-glow"></div><div class="i-glow g2"></div><div class="i-grain"></div>
    <div class="i-line"></div>
    <div class="i-head"><img class="i-logo" src="img/logo.svg" alt=""><div class="i-kick">24 · 12 · 2026</div><h1 class="i-title">${title}</h1></div>
    <div class="i-stage">${IMG.map(([src]) => `<div class="i-card"><img src="${src}" alt=""></div>`).join('')}</div>
    ${IMG.map(([, w, s]) => `<div class="i-word"><b>${w}</b><span>${s}</span></div>`).join('')}
    <div class="i-sw">
      <div class="i-sw-top"><img class="i-sw-icon" src="img/switch-icon.png" alt=""><div class="i-sw-kick">SwitchToDoodleOS</div><h2>Coming from Windows or a Mac?</h2><p>Bring your files, photos, music and bookmarks along.</p></div>
      <div class="i-pc old"><div class="scr">${'<i></i>'.repeat(8)}</div><div class="base"></div><span>Your old computer</span></div>
      <div class="i-pc new"><div class="scr"><img src="img/2.0-bring.jpg" alt=""></div><div class="base"></div><span>DoodleOS</span></div>
      ${CHIPS.map(([c]) => `<div class="i-chip"><i></i>${c}</div>`).join('')}
      <div class="i-sw-pill">Now, or any time after setup</div>
    </div>
    <div class="i-slam"><div class="i-slam-w"><b>Free.</b><b>Private.</b><b>Yours.</b></div><span>No account needed. No tracking.</span></div>
    <div class="i-wallbox"><div class="i-wall">${Array.from({ length: 15 }, (_, i) => `<div class="i-tile"><img src="${IMG[(i * 3) % IMG.length][0]}" alt=""></div>`).join('')}</div></div>
    <div class="i-here"><img src="img/logo.svg" alt=""><b>It’s here.</b><span>DoodleOS 2.0 · Free for everyone</span><i>doodleos.kvchub.com</i></div>
    <div class="i-flash"></div>
    <button class="i-sound" type="button" aria-pressed="false">${speaker}<span>Sound on</span></button>
    <button class="i-skip" type="button">Skip intro <kbd>Esc</kbd></button>
    <div class="i-prog"><i></i></div>`;
  const $ = s => root.querySelector(s), $$ = s => [...root.querySelectorAll(s)];
  const G = $$('.i-glow'), line = $('.i-line'), head = $('.i-head'), logo = $('.i-logo'), kick = $('.i-kick'), chars = $$('.i-title .ch');
  const v2 = $('.i-title .v'), cards = $$('.i-card'), words = $$('.i-word'), wallbox = $('.i-wallbox'), tiles = $$('.i-tile');
  const sw = $('.i-sw'), swTop = [...$('.i-sw-top').children], [oldPc, newPc] = $$('.i-pc'), chips = $$('.i-chip'), pill = $('.i-sw-pill');
  const slam = $('.i-slam'), slamW = $$('.i-slam-w b'), slamSub = $('.i-slam span'), flash = $('.i-flash');
  const here = $('.i-here'), hereKids = [...here.children], skip = $('.i-skip'), prog = $('.i-prog i'), sound = $('.i-sound');
  chips.forEach((c, i) => { c.firstChild.style.background = CHIPS[i][1]; });
  if (RENDER) { skip.remove(); sound.remove(); $('.i-prog').remove(); }

  function draw(t) {
    const W = innerWidth, H = innerHeight, tall = H > W * 1.1;
    root.classList.toggle('tall', tall);
    // light in the dark
    set(G[0], .55 * out(span(t, .1, 1.6)) * (1 - .5 * span(t, WALL, WALL + 1.4)), `translate(${-12 + 10 * Math.sin(t * .5)}vw,${-8 + 6 * Math.cos(t * .4)}vh) scale(${1 + .15 * Math.sin(t * .7)})`);
    set(G[1], .4 * out(span(t, 2.8, 4)), `translate(${18 + 8 * Math.cos(t * .45)}vw,${20 + 6 * Math.sin(t * .35)}vh)`);
    // a line draws itself, the sun comes up
    const ln = span(t, .15, .75);
    set(line, ln > 0 ? 1 - span(t, .85, 1.15) : 0, `translate(-50%,-50%) scaleX(${out(ln)}) scaleY(${1 + 30 * inn(span(t, .8, 1.15))})`);
    const lg = span(t, .6, 1.35);
    set(logo, out(lg), `scale(${back(lg) * (1 - .38 * io(span(t, 1.85, 2.45)))}) rotate(${(1 - out(lg)) * -120}deg)`);
    set(kick, out(span(t, 1.95, 2.45)), `translateY(${(1 - out(span(t, 1.95, 2.45))) * 14}px)`, { letterSpacing: `${.55 - .25 * out(span(t, 1.95, 2.6))}em` });
    chars.forEach((c, i) => { const k = span(t, 2.0 + i * .1, 2.4 + i * .1); set(c, out(k), `translateY(${(1 - back(k)) * 70}px) rotate(${(1 - out(k)) * 8}deg)`, { filter: k < 1 ? `blur(${(1 - out(k)) * 10}px)` : 'none' }); });
    v2.style.backgroundSize = `${out(span(t, 2.8, 3.1)) * 100}% 100%`;
    const push = span(t, 3.05, 3.65);                       // straight through the title into the pictures
    set(head, 1 - inn(push), `translateY(${-io(span(t, 1.85, 2.45)) * (tall ? 4 : 7)}vh) scale(${1 + 2.2 * inn(push)})`);
    // the pictures fly in from far away, one on every other beat, and past the camera
    cards.forEach((c, k) => {
      const u = (t - (C0 + k * STEP)) / CD, side = k % 2 ? -1 : 1;
      if (u < 0 || u > 1) { c.style.opacity = 0; words[k].style.opacity = 0; return; }
      const a = out(u / .38), b = inn((u - .68) / .3);
      const x = tall ? 0 : side * 16, y = tall ? 9 : 2;
      set(c, Math.min(a, 1 - b), `translate(-50%,-50%) translate3d(${x - side * 6 * (1 - a)}vw,${y}vh,${-1100 * (1 - a) + 700 * b}px) rotateY(${side * (-34 * (1 - a) - 9 + 5 * u)}deg) rotateX(${6 * (1 - a)}deg)`);
      const w = words[k], wa = out((u - .16) / .26), wb = inn((u - .56) / .14);
      set(w, Math.min(wa, 1 - wb), `translate(${tall ? -50 : side > 0 ? -100 : 0}%,-50%) translateY(${(1 - wa) * 40 - wb * 30}px)`,
        tall ? { left: '50%', top: '17vh', textAlign: 'center' } : { left: side > 0 ? '41vw' : '59vw', top: '50%', textAlign: side > 0 ? 'right' : 'left' });
    });
    // SwitchToDoodleOS: from the old computer to the new one, during setup or any time after
    const swIn = span(t, SW + .1, SW + .6), swOut = span(t, SLAM - .45, SLAM);
    if (t < SW || t > SLAM + .1) sw.style.visibility = 'hidden';
    else {
      sw.style.visibility = 'visible';
      set(sw, out(swIn) * (1 - inn(swOut)), `scale(${1 + 1.6 * inn(swOut)})`);
      swTop.forEach((e, i) => { const k = span(t, SW + .15 + i * .14, SW + .65 + i * .14); set(e, out(k), `translateY(${(1 - out(k)) * 26}px) scale(${i ? 1 : .5 + .5 * back(k)})`); });
      const ox = tall ? 27 : 29, nx = tall ? 73 : 71, py = tall ? 56 : 62;
      const po = out(span(t, SW + .45, SW + 1.05)), pn = out(span(t, SW + .6, SW + 1.2));
      const beat = .035 * Math.max(0, Math.cos((t - 14.4) * Math.PI * 2 / .22)) * span(t, 14.4, 14.5) * (1 - span(t, 16, 16.3));
      set(oldPc, po, `translate(-50%,-50%) translate(${ox - 12 * (1 - po)}vw,${py}vh) rotateY(${18 * (1 - po)}deg)`);
      set(newPc, pn, `translate(-50%,-50%) translate(${nx + 12 * (1 - pn)}vw,${py}vh) rotateY(${-18 * (1 - pn)}deg) scale(${1 + beat})`);
      chips.forEach((c, i) => {
        const k = (t - (14.4 + i * .22)) / .95;
        if (k < 0 || k > 1) { c.style.opacity = 0; return; }
        const e = io(k), x = ox + (nx - ox) * e, y = py - 2 - (tall ? 12 : 20) * Math.sin(Math.PI * e) + (i % 3 - 1) * 2.5;
        set(c, Math.min(1, k * 6, (1 - k) * 5), `translate(-50%,-50%) translate(${x}vw,${y}vh) scale(${.7 + .5 * Math.sin(Math.PI * e)}) rotate(${(e - .5) * (i % 2 ? 14 : -14)}deg)`);
      });
      const pk = span(t, 15.35, 15.8);
      set(pill, out(pk), `translate(-50%,0) translateY(${(1 - out(pk)) * 20}px) scale(${.8 + .2 * back(pk)})`);
    }
    // Free. Private. Yours.
    if (t < SLAM - .1 || t > WALL + .3) slam.style.visibility = 'hidden';
    else {
      slam.style.visibility = 'visible';
      const so = span(t, WALL - .3, WALL);
      set(slam, 1 - inn(so), `scale(${1 + 1.4 * inn(so)})`);
      slamW.forEach((e, i) => { const at = SLAM + i * .5, k = span(t, at, at + .18), hit = 1 - span(t, at, at + .4); set(e, out(k), `scale(${1.9 - .9 * out(k)}) translateY(${hit * Math.sin(t * 90) * 4}px)`); });
      const ss = span(t, SLAM + 1.3, SLAM + 1.7);
      set(slamSub, out(ss), `translateY(${(1 - out(ss)) * 16}px)`);
    }
    const hit = (at, a, d) => t >= at ? a * (1 - span(t, at, at + d)) : 0;
    set(flash, Math.max(hit(C0, .35, .5), hit(SLAM, .22, .35), hit(SLAM + .5, .22, .35), hit(SLAM + 1, .22, .35), hit(WALL, .7, .7)), null);
    // all of it at once, then the words
    const wl = span(t, WALL, WALL + .9);
    set(wallbox, out(wl), `translate(-50%,-50%) translateY(${(1 - out(wl)) * 10 - 4 * span(t, WALL, DUR)}vh) scale(${1.25 - .14 * span(t, WALL, DUR)})`);
    tiles.forEach((e, i) => { const k = span(t, WALL + .05 + (i % 5) * .05 + Math.floor(i / 5) * .08, WALL + .65 + (i % 5) * .05 + Math.floor(i / 5) * .08); set(e, out(k), `translateZ(${(1 - back(k)) * -260}px)`); });
    hereKids.forEach((e, i) => { const at = [HERE - .25, HERE, HERE + .5, HERE + 1][i], k = span(t, at, at + .55); set(e, out(k), `translateY(${(1 - out(k)) * 30}px) scale(${i === 1 ? .86 + .14 * back(k) : 1})`); });
    set(here, out(span(t, WALL + .2, WALL + .8)), null);
    if (RENDER) { root.style.filter = t > 24.2 ? `brightness(${1 - span(t, 24.2, 24.95)})` : ''; return; }   // the video ends in black
    // the page underneath opens up from the middle
    const r = io(span(t, REVEAL, DUR - .1));
    const m = r > 0 ? `radial-gradient(circle at 50% 46%, transparent ${r * 150}vmax, #000 ${r * 150 + .5}vmax)` : '';
    root.style.webkitMaskImage = root.style.maskImage = m;
    const page = document.body; if (page) page.style.transform = r > 0 && r < 1 ? `scale(${1.05 - .05 * r})` : '';
    prog.style.width = (t / DUR * 100) + '%';
  }

  // ---- the music: made once, the first time someone asks for it -------------------------------------------------
  let ac = null, music = null, src = null, vol = null, on = false;
  const loadMusic = () => music || (music = new Promise((ok, no) => {
    if (window.DOODLE_INTRO_MUSIC) return ok();
    const s = el('script'); s.src = 'js/intro-music.js'; s.onload = ok; s.onerror = no; document.head.append(s);
  }).then(() => window.DOODLE_INTRO_MUSIC(44100)));
  function play(at) {                                         // from second `at` of the intro
    if (!ac || !on || !music) return;
    music.then(buf => {
      if (!on || !ac) return;
      stopSrc(.06);
      const s = ac.createBufferSource(); s.buffer = buf; s.connect(vol);
      s.start(ac.currentTime + .02, Math.min(at + .02, buf.duration - .01));
      s.onended = () => { if (src === s) { src = null; if (done) closeAudio(); } };
      src = s;
    });
  }
  function stopSrc(fade) {
    if (!src || !ac) return;
    const s = src; src = null;
    const k = ac.createGain(); s.disconnect(); s.connect(k).connect(vol);
    k.gain.setValueAtTime(1, ac.currentTime); k.gain.linearRampToValueAtTime(0, ac.currentTime + fade);
    try { s.stop(ac.currentTime + fade + .01); } catch {}
  }
  function closeAudio() { if (ac) { const a = ac; ac = null; setTimeout(() => a.close().catch(() => {}), 300); } }
  async function toggleSound(want = !on) {
    on = want;
    sound.setAttribute('aria-pressed', String(on));
    sound.lastChild.textContent = on ? 'Sound off' : 'Sound on';
    root.classList.toggle('loud', on);
    if (!on) { stopSrc(.15); return; }
    try {
      if (!ac) { const A = window.AudioContext || window.webkitAudioContext; ac = new A(); vol = ac.createGain(); vol.connect(ac.destination); }
      if (ac.state !== 'running') await ac.resume();
      sound.classList.add('wait'); await loadMusic(); sound.classList.remove('wait');
      if (!done) play(clock());
    } catch { sound.classList.remove('wait'); sound.remove(); on = false; }   // no sound here: the intro goes on quietly
  }

  // ---- playing ---------------------------------------------------------------------------------------------------
  let done = false;
  function finish() {
    if (done) return; done = true;
    root.remove(); document.documentElement.classList.remove('intro-on');
    if (document.body) document.body.style.transform = '';
    removeEventListener('keydown', onKey, true);
    document.removeEventListener('visibilitychange', onHide);
    if (!src) closeAudio();                                    // else the last chord rings out, then it closes
    const main = document.getElementById('main'); if (main) { main.setAttribute('tabindex', '-1'); main.focus({ preventScroll: true }); }
  }
  let startedAt = 0;
  const clock = () => startedAt ? (performance.now() - startedAt) / 1000 : 0;
  function skipIt() { if (startedAt && clock() < REVEAL) { startedAt = performance.now() - REVEAL * 1000; play(REVEAL); } }
  const onKey = e => {
    if (e.key === 'm' || e.key === 'M') { e.preventDefault(); toggleSound(); return; }
    if (e.target === sound && (e.key === 'Enter' || e.key === ' ')) return;         // that's the sound button's own
    if (e.key === 'Escape' || e.key === 'Enter' || e.key === ' ') { e.preventDefault(); skipIt(); }
  };
  const onHide = () => { if (document.hidden) { stopSrc(.05); finish(); } };       // someone left: don't play on unseen

  if (RENDER) {
    window.INTRO = {
      duration: DUR,
      ready: Promise.all([css, ...root.querySelectorAll('img')].map(i => new Promise(r => { i.onload = i.onerror = r; }))).then(() => document.fonts.ready),
      renderAt: x => { draw(x); return new Promise(requestAnimationFrame); },
      audio: async () => wav(await loadMusic()),               // the music as a .wav (base64), for the video
    };
    draw(0); return;
  }
  draw(0);
  addEventListener('keydown', onKey, true);
  document.addEventListener('visibilitychange', onHide);
  skip.addEventListener('click', e => { e.stopPropagation(); skipIt(); });
  sound.addEventListener('click', e => { e.stopPropagation(); toggleSound(); });
  root.addEventListener('click', skipIt);
  // where the browser already allows sound (Firefox can tell), it plays with it
  try { if (navigator.getAutoplayPolicy && navigator.getAutoplayPolicy('audiocontext') === 'allowed') toggleSound(true); } catch {}
  // wait for the pictures (but never long), then play
  const imgs = [...root.querySelectorAll('.i-card img')].slice(0, 3);
  const loaded = Promise.all([new Promise(r => { css.onload = css.onerror = r; }), ...imgs.map(i => i.complete ? 0 : new Promise(r => { i.onload = i.onerror = r; }))]);
  Promise.race([loaded, new Promise(r => setTimeout(r, 2500))]).then(() => {
    if (!document.body || done) return finish();
    skip.focus({ preventScroll: true });
    startedAt = performance.now();
    play(0);
    if (window.OfflineAudioContext) setTimeout(() => loadMusic().catch(() => {}), 400);   // made in the background, ready for the sound button
    requestAnimationFrame(function frame() {
      if (done) return;
      const t = clock();
      if (t >= DUR) return finish();
      draw(t);
      requestAnimationFrame(frame);
    });
  });
  setTimeout(() => { if (!done && !startedAt) finish(); }, 6000);        // something went wrong: never stand in the way

  function wav(b) {                                           // 16-bit stereo .wav, base64
    const n = b.length, L = b.getChannelData(0), R = b.getChannelData(1), v = new DataView(new ArrayBuffer(44 + n * 4));
    const str = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
    str(0, 'RIFF'); v.setUint32(4, 36 + n * 4, true); str(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 2, true);
    v.setUint32(24, b.sampleRate, true); v.setUint32(28, b.sampleRate * 4, true); v.setUint16(32, 4, true); v.setUint16(34, 16, true); str(36, 'data'); v.setUint32(40, n * 4, true);
    for (let i = 0, o = 44; i < n; i++, o += 4) { v.setInt16(o, clamp(L[i], -1, 1) * 32767, true); v.setInt16(o + 2, clamp(R[i], -1, 1) * 32767, true); }
    let s = ''; const u = new Uint8Array(v.buffer); for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768));
    return btoa(s);
  }
})();
