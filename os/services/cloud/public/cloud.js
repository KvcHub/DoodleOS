// The countdown on the page that shows until DoodleOS 2.0 is out (soon.html).
const $ = id => document.getElementById(id);

// Pre-launch scheduled countdown (auto-reloads at 2026-12-23T21:00:00Z when Worker unlocks live.html)
const launchRoot = document.querySelector('[data-launch]');
if (launchRoot) {
  const target = Date.parse(launchRoot.getAttribute('data-launch'));
  const localEl = $('cdLocal');
  if (localEl && !Number.isNaN(target)) {
    try {
      const localFmt = new Date(target).toLocaleString(undefined, {
        weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit'
      });
      localEl.textContent = `December 24 at 00:00 (UTC+3) · ${localFmt} your time`;
    } catch {}
  }
  const pad2 = n => (n < 10 ? '0' : '') + n;
  const tick = () => {
    const secs = Math.max(0, Math.floor((target - Date.now()) / 1000));
    if ($('cdDays')) $('cdDays').textContent = String(Math.floor(secs / 86400));
    if ($('cdHours')) $('cdHours').textContent = pad2(Math.floor(secs / 3600) % 24);
    if ($('cdMins')) $('cdMins').textContent = pad2(Math.floor(secs / 60) % 60);
    if ($('cdSecs')) $('cdSecs').textContent = pad2(secs % 60);
    if (secs === 0) {
      clearInterval(iv);
      setTimeout(() => location.reload(), 1200 + Math.random() * 2500);
    }
  };
  const iv = setInterval(tick, 1000);
  tick();
}
