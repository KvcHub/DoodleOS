// Login screen. A classic script (no modules) because it is loaded from file:// by doodle-greeter.
(function () {
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const svg = d => `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
  $('#go').innerHTML = svg('<path d="M5 12h14M13 6l6 6-6 6"/>');
  $('#sleep').innerHTML = svg('<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>');
  $('#restart').innerHTML = svg('<path d="M4 12a8 8 0 1 0 2.4-5.7M4 4v4.5h4.5"/>');
  $('#off').innerHTML = svg('<path d="M12 3.5V12M7 6.3a8 8 0 1 0 10 0"/>');

  const native = !!(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.doodle);
  const send = m => native ? window.webkit.messageHandlers.doodle.postMessage(JSON.stringify(m)) : preview(m);
  let users = [], cur = null, busy = false, came = Date.now(), seen = null;

  function tick() {
    const d = new Date();
    $('#time').textContent = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M$/i, '');
    $('#date').textContent = d.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' });
  }
  tick(); setInterval(tick, 1000);

  function avatar(u) { return u.avatar ? `<img src="${esc(u.avatar)}" alt="">` : esc((u.full || u.name).trim()[0]?.toUpperCase() || '?'); }
  function pick(u) {
    cur = u;
    $('#av').innerHTML = avatar(u);
    $('#who').textContent = u.full || u.name;
    $('#msg').textContent = '';
    $('#pw').value = '';
    $('#people').innerHTML = users.length > 1 ? users.map((x, i) => `<button type="button" data-i="${i}" aria-pressed="${x === u}"><span class="av">${avatar(x)}</span>${esc(x.full || x.name)}</button>`).join('') : '';
    $('#f').classList.toggle('open', !!u.open);               // a guest has no password: one button
    $('#pw').hidden = !!u.open; $('#go').setAttribute('aria-label', u.open ? 'Start' : 'Log in');
    $('#note').textContent = u.text || '';
    (u.open ? $('#go') : $('#pw')).focus();
    hint(''); seen = null; if (!u.open && native) send({ type: 'look', user: u.name, face: false });
  }
  $('#people').addEventListener('click', e => { const b = e.target.closest('button[data-i]'); if (b) pick(users[+b.dataset.i]); });

  function hint(t) { if (!cur?.open) $('#note').textContent = t; }
  // The camera only looks once somebody is there and wants to log in, not right after they logged out
  function here(e) {
    if (!native || busy || !cur || cur.open || Date.now() - came < 2500 || (seen === cur && e.key !== 'Escape')) return;
    seen = cur; send({ type: 'look', user: cur.name, face: true });
  }
  addEventListener('keydown', here); addEventListener('pointermove', here);
  $('#f').addEventListener('submit', e => {
    e.preventDefault();
    if (busy || !cur || (!cur.open && !$('#pw').value)) return;
    busy = true; $('#go').innerHTML = '<span class="spin" style="border-color:#403A1B;border-right-color:transparent"></span>'; $('#msg').textContent = '';
    send({ type: 'login', user: cur.name, password: cur.open ? '' : $('#pw').value });
  });
  $('#pw').addEventListener('keyup', e => $('#caps').classList.toggle('on', !!(e.getModifierState && e.getModifierState('CapsLock'))));
  $('#sleep').onclick = () => send({ type: 'power', action: 'suspend' });
  $('#restart').onclick = () => send({ type: 'power', action: 'reboot' });
  $('#off').onclick = () => send({ type: 'power', action: 'poweroff' });

  window.greeter = msg => {
    if (msg.users) {
      users = msg.users;
      $('#host').textContent = msg.hostname || '';
      if (users.length) pick(users[0]); else $('#who').textContent = 'No accounts yet';
    }
    if (msg.hint != null && !busy) hint(msg.hint);
    if (msg.busy) { busy = true; $('#go').innerHTML = '<span class="spin" style="border-color:#403A1B;border-right-color:transparent"></span>'; }
    if (msg.error) {
      if (native && cur && !cur.open) send({ type: 'look', user: cur.name, face: false });
      busy = false; $('#go').innerHTML = svg('<path d="M5 12h14M13 6l6 6-6 6"/>');
      $('#msg').textContent = msg.error; $('#pw').value = ''; if (!cur?.open) $('#pw').focus();
      $('#f').classList.remove('shake'); void $('#f').offsetWidth; $('#f').classList.add('shake');
    }
    if (msg.ok) { document.body.style.transition = 'opacity .35s'; document.body.style.opacity = '0'; }
  };

  // Outside the real login screen (a browser preview) pretend to be the host.
  function preview(m) { if (m.type === 'login') setTimeout(() => window.greeter(m.password === 'doodle' || m.user === 'guest' ? { ok: true } : { error: 'That password isn’t right.' }), 500); }
  if (!native) window.greeter({ users: [{ name: 'alex', full: 'Alex Morgan' }, { name: 'sam', full: 'Sam' }, { name: 'guest', full: 'Guest', open: true, text: 'Everything is erased when you log out.' }], hostname: 'alex-pc' });
})();
