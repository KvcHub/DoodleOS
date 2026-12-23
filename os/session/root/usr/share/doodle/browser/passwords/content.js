// A small "Passwords" button next to a password field. Nothing is read from the page or sent anywhere:
// a tap asks DoodleOS (through background.js) for the logins of this site, and fills the one you pick.
(() => {
  if (window.top !== window) return;
  let chip, shown = null;
  const visible = el => { const r = el.getBoundingClientRect(); return r.width > 30 && r.height > 10 && getComputedStyle(el).visibility !== 'hidden'; };
  const userField = pw => { const all = [...(pw.form || document).querySelectorAll('input')].filter(i => visible(i) && /^(text|email|tel|)$/.test(i.type) && !i.readOnly); const before = all.filter(i => i.compareDocumentPosition(pw) & Node.DOCUMENT_POSITION_FOLLOWING); return (before.length ? before : all).find(i => /user|mail|login|name|account|id/i.test(i.name + i.id + i.autocomplete)) || before.pop() || null; };
  const set = (el, v) => { if (!el) return; const d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value'); el.focus(); d.set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); };
  const send = m => new Promise(ok => chrome.runtime.sendMessage(m, r => ok(chrome.runtime.lastError ? { error: 'Reload the page and try again.' } : r || {})));
  function make() {
    const host = document.createElement('doodle-passwords'), sh = host.attachShadow({ mode: 'closed' });
    sh.innerHTML = `<style>:host{all:initial;position:fixed;z-index:2147483647}div{font:600 13px system-ui,sans-serif;color:#403A1B;background:#FFF8A8;border:1px solid #403A1B33;border-radius:12px;box-shadow:0 6px 20px #0003;padding:6px;display:flex;flex-direction:column;gap:4px;max-width:320px}
      button{all:unset;cursor:pointer;padding:6px 10px;border-radius:8px;background:#F5E636;text-align:left}button:hover,button:focus-visible{background:#403A1B;color:#FFF8A8}small{font-weight:400;padding:2px 6px}</style><div role="dialog" aria-label="Passwords"></div>`;
    return { host, box: sh.querySelector('div') };
  }
  function place(pw) {
    if (!chip) { chip = make(); document.documentElement.appendChild(chip.host); }
    const r = pw.getBoundingClientRect();
    chip.host.style.left = Math.min(innerWidth - 330, r.left) + 'px'; chip.host.style.top = (r.bottom + 6) + 'px';
  }
  const hide = () => { chip?.host.remove(); chip = null; shown = null; };
  function show(pw, items) {
    place(pw); shown = pw;
    const b = chip.box; b.textContent = '';
    const add = (text, fn, small) => { const e = document.createElement(small ? 'small' : 'button'); e.textContent = text; if (fn) e.onclick = ev => { ev.preventDefault(); fn(); }; b.appendChild(e); return e; };
    items(add);
  }
  async function offer(pw) {
    if (shown === pw) return;
    const r = await send({ what: 'find' });
    if (r.error || (!r.locked && !(r.logins || []).length)) return;
    show(pw, add => {
      if (r.locked) { add('Passwords is locked', null, true); add('Unlock to fill in', () => { send({ what: 'unlock' }); hide(); }); return; }
      add('Fill in from Passwords', null, true);
      for (const l of r.logins) add(l.user || l.name, async () => { const f = await send({ what: 'fill', id: l.id }); if (f.password != null) { set(userField(pw), f.user); set(pw, f.password); } hide(); });
    });
  }
  document.addEventListener('focusin', e => { const t = e.target; if (t instanceof HTMLInputElement && t.type === 'password' && visible(t)) offer(t); else if (t instanceof HTMLInputElement && t.form?.querySelector('input[type=password]') && visible(t)) offer(t.form.querySelector('input[type=password]')); }, true);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') hide(); }, true);
  document.addEventListener('pointerdown', e => { if (chip && !e.composedPath().includes(chip.host)) hide(); }, true);
})();
