// "Install it in one line": a short film that plays as you scroll. One line in PowerShell, the download is
// checked, the PC restarts into DoodleOS, the installer keeps Windows, and the desktop arrives.
(() => {
  const sec = document.getElementById('story');
  if (!sec) return;
  const q = s => sec.querySelector(s), qa = s => [...sec.querySelectorAll(s)];
  const CMD = 'powershell -NoProfile -ExecutionPolicy Bypass -Command "cd ([IO.Path]::GetTempPath()); irm https://doodleos.kvchub.com/install/from-windows.ps1 -OutFile doodleos.ps1; .\\doodleos.ps1"';
  const typed = q('.st-type'), bar = q('.st-dl i'), pct = q('.st-pct'), lines = qa('.st-line'), scenes = qa('.st-scene'), steps = qa('.st-steps li');
  const ibar = q('.st-ibar i'), ipct = q('.st-ipct'), opt = q('.st-opt.keep'), enc = q('.st-enc'), boot = q('.st-boot'), desk = q('.st-desk');
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), seg = (p, a, b) => clamp((p - a) / (b - a));
  let lastP = -1;
  function paint() {
    const r = sec.getBoundingClientRect(), total = sec.offsetHeight - innerHeight;
    const p = clamp(-r.top / Math.max(1, total));
    if (Math.abs(p - lastP) < 0.0005) return; lastP = p;
    typed.textContent = CMD.slice(0, Math.round(CMD.length * seg(p, 0.02, 0.17)));
    sec.classList.toggle('typing', p > 0.02 && p < 0.17);
    const d = seg(p, 0.19, 0.33); bar.style.transform = `scaleX(${d})`; pct.textContent = Math.round(d * 100) + '%';
    q('.st-dl').classList.toggle('on', p > 0.18);
    [0.345, 0.375, 0.405].forEach((at, i) => lines[i].classList.toggle('on', p > at));
    const sc = p < 0.44 ? 0 : p < 0.57 ? 1 : p < 0.8 ? 2 : 3;
    scenes.forEach((s, i) => s.classList.toggle('on', i === sc));
    boot.style.setProperty('--spin', `${seg(p, 0.44, 0.57) * 300}deg`);
    opt.classList.toggle('sel', p > 0.6); enc.classList.toggle('on', p > 0.635);
    const ip = seg(p, 0.66, 0.79); ibar.style.transform = `scaleX(${ip})`; ipct.textContent = ip >= 1 ? 'Done' : `Installing… ${Math.round(ip * 100)}%`;
    desk.style.setProperty('--rise', seg(p, 0.8, 0.95));
    const st = p < 0.18 ? 0 : p < 0.44 ? 1 : p < 0.57 ? 2 : p < 0.8 ? 3 : 4;
    steps.forEach((s, i) => { s.classList.toggle('on', i === st); s.classList.toggle('done', i < st); });
    sec.style.setProperty('--p', p);
  }
  let queued = false;
  const onScroll = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; paint(); }); } };
  addEventListener('scroll', onScroll, { passive: true }); addEventListener('resize', onScroll); paint();
})();
