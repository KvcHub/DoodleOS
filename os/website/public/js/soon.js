// The countdown to DoodleOS 2.0. The moment is in the page (data-at, UTC), so it's the same everywhere.
(() => {
  const box = document.getElementById('soon');
  if (!box || !box.dataset.at) return;          // after the launch the page has no countdown
  const at = Date.parse(box.dataset.at), parts = box.querySelectorAll('.cd b'), said = box.querySelector('.cd-out');
  const tick = () => {
    let s = Math.max(0, Math.floor((at - Date.now()) / 1000));
    if (!s) {
      box.classList.add('here'); said.textContent = 'DoodleOS 2.0 is here.';
      // the 2.0 page is on the server from the moment on: load it (spread over a few seconds, and again if this clock ran fast)
      const n = +(sessionStorage.getItem('soon-reloads') || 0);
      if (n < 3) setTimeout(() => { sessionStorage.setItem('soon-reloads', n + 1); location.reload(); }, (n ? 15000 : 1500) + Math.random() * 4500);
      return;
    }
    [86400, 3600, 60, 1].forEach((u, i) => { parts[i].textContent = String(Math.floor(s / u)).padStart(2, '0'); s %= u; });
    setTimeout(tick, 1000 - (Date.now() % 1000));
  };
  tick();
  const when = new Date(at).toLocaleString(undefined, { weekday: 'long', month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  box.querySelector('.cd-local').textContent = `${when}, your time`;
})();
