// SwitchToDoodleOS's site: the right download first, and the countdown before the launch.
(function () {
  var get = document.getElementById('get');
  if (get) {
    var ua = navigator.userAgent, os = /Windows/.test(ua) ? 'win' : /Macintosh|Mac OS X/.test(ua) ? 'mac' : /Linux|X11|CrOS/.test(ua) && !/Android/.test(ua) ? 'linux' : '';
    var mine = os && get.querySelector('[data-os="' + os + '"]');
    if (mine) {
      get.insertBefore(mine, get.firstChild);
      [].forEach.call(get.querySelectorAll('[data-os]'), function (a) { if (a !== mine) a.className = 'btn ghost'; });
    }
  }
  var main = document.querySelector('[data-at]');
  if (!main) return;
  var at = Date.parse(main.getAttribute('data-at')), b = main.querySelectorAll('.cd b'), local = main.querySelector('.cd-local');
  if (local) {
    try {
      local.textContent = new Date(at).toLocaleString(undefined, { weekday: 'long', day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' }) + ', your time';
    } catch (e) {}
  }
  function two(n) { return (n < 10 ? '0' : '') + n; }
  function tick() {
    var s = Math.max(0, Math.floor((at - Date.now()) / 1000));
    b[0].textContent = Math.floor(s / 86400);
    b[1].textContent = two(Math.floor(s / 3600) % 24);
    b[2].textContent = two(Math.floor(s / 60) % 60);
    b[3].textContent = two(s % 60);
    if (s === 0) { clearInterval(t); setTimeout(function () { location.reload(); }, 1500 + Math.random() * 4000); }
  }
  var t = setInterval(tick, 1000);
  tick();
})();
