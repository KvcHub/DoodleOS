(function () {
  var KEY = 'doodle-pop-2-0-v1';
  try {
    if (localStorage.getItem(KEY) === 'dismissed') return;
  } catch (e) {}

  function build() {
    if (document.getElementById('dpop')) return;
    var el = document.createElement('aside');
    el.id = 'dpop';
    el.className = 'dpop';
    el.setAttribute('role', 'dialog');
    el.setAttribute('aria-label', 'DoodleOS highlights');
    el.innerHTML =
      '<button type="button" class="dpop-x" aria-label="Dismiss popup"><svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M5.8 5.9q5.9 6.53 12.5 12.4M18.2 5.7Q12.25 11.79 5.8 18.3"/></svg></button>' +
      '<h3>Got a small or old PC?</h3>' +
      '<p>DoodleOS only needs 4 GB of memory. See if yours will work in 20 seconds.</p>' +
      '<div class="dpop-actions">' +
        '<a class="btn sun small" href="/hardware">Check your computer</a>' +
        '<a class="btn ghost small" href="/press">For creators</a>' +
      '</div>';

    document.body.appendChild(el);

    function close() {
      el.classList.remove('on');
      try { localStorage.setItem(KEY, 'dismissed'); } catch (e) {}
      setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 320);
    }

    el.querySelector('.dpop-x').addEventListener('click', close);
    el.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', function () {
        try { localStorage.setItem(KEY, 'dismissed'); } catch (e) {}
        el.classList.remove('on');
      });
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && el.classList.contains('on')) close();
    });

    requestAnimationFrame(function () {
      requestAnimationFrame(function () { el.classList.add('on'); });
    });
  }

  function schedule() { setTimeout(build, 15000); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', schedule);
  else schedule();
})();
