// The countdown to the launch moment. Then the real Academy is at this same address: load it.
(() => {
  const AT = Date.UTC(2026, 11, 23, 21, 0, 0), $ = id => document.getElementById(id), two = n => String(n).padStart(2, '0');
  try { $('when').textContent = '24 December 2026, 00:00 (UTC+3) · ' + new Date(AT).toLocaleString([], { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' }) + ' where you are'; } catch {}
  let tries = 0;
  function tick() {
    const left = Math.max(0, AT - Date.now()), s = Math.floor(left / 1000);
    $('d').textContent = Math.floor(s / 86400); $('h').textContent = two(Math.floor(s / 3600) % 24); $('m').textContent = two(Math.floor(s / 60) % 60); $('s').textContent = two(s % 60);
    if (left > 0) return setTimeout(tick, 1000 - (Date.now() % 1000) + 5);
    $('when').textContent = 'It’s open! Loading the Academy…';
    setTimeout(() => location.replace('/academy/?open=' + (++tries) + '-' + Date.now()), 2500 + Math.random() * 4000 + Math.min(tries, 6) * 10000);
  }
  tick();
})();
