// "Getting DoodleOS 2.0 ready": a Worker on routes in front of the sites (downtime.sh on/off). The sites themselves aren't
// touched; a route Worker runs before a custom-domain Worker, and fetch(request) passes a visitor through to the real site.
//   - only page views in a browser see this page; files, downloads, apt, the cloud API and DoodleOS computers pass through
//   - ?peek=KEY (the secret PEEK_KEY) sets a cookie that lets that browser see the real sites
//   - from the launch moment it passes everything through by itself; the launch Worker also deletes it then
const LAUNCH = Date.parse('2026-12-23T21:00:00Z');
const LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" rx="26" fill="#F5E636"/><g fill="none" stroke="#403A1B" stroke-width="6" stroke-linecap="round"><circle cx="48" cy="48" r="13"/><path d="M71.00 48.00L78.00 48.00M64.26 64.26L69.21 69.21M48.00 71.00L48.00 78.00M31.74 64.26L26.79 69.21M25.00 48.00L18.00 48.00M31.74 31.74L26.79 26.79M48.00 25.00L48.00 18.00M64.26 31.74L69.21 26.79"/></g></svg>';

const same = (a, b) => { if (!a || !b || a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; };
const cookie = (req, name) => ((req.headers.get('cookie') || '').split(/; */).find((c) => c.startsWith(name + '=')) || '').slice(name.length + 1);

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (Date.now() >= LAUNCH) return fetch(req);
    const peek = url.searchParams.get('peek');
    if (peek !== null) {
      if (!same(peek, env.PEEK_KEY || '')) return new Response('Not found', { status: 404 });
      url.searchParams.delete('peek');
      return new Response(null, { status: 302, headers: { location: url.toString(), 'set-cookie': `doodle_peek=${peek}; Path=/; Max-Age=86400; Secure; HttpOnly; SameSite=Lax`, 'cache-control': 'no-store' } });
    }
    if (url.pathname === '/__down') return new Response('{"down":true}', { headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
    if (same(cookie(req, 'doodle_peek'), env.PEEK_KEY || '')) return fetch(req);
    const page = req.method === 'GET' && (req.headers.get('sec-fetch-mode') === 'navigate' || (req.headers.get('accept') || '').includes('text/html'));
    if (!page || url.pathname.startsWith('/v1/') || url.pathname === '/robots.txt' || url.pathname.startsWith('/.well-known/')) return fetch(req);
    return new Response(PAGE, { status: 503, headers: { 'content-type': 'text/html; charset=utf-8', 'retry-after': '1800', 'cache-control': 'no-store', 'x-robots-tag': 'noindex' } });
  },
};

const PAGE = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DoodleOS 2.0 is almost here</title><meta name="robots" content="noindex"><meta name="theme-color" content="#F2F1E6">
<link rel="icon" href="data:image/svg+xml,${encodeURIComponent(LOGO)}">
<style>
:root{--sun:#F5E636;--cream:#FFF8A8;--paper:#F2F1E6;--ink:#403A1B;--soft:#6b6440}
*{box-sizing:border-box}html,body{height:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.5 Inter,system-ui,-apple-system,"Segoe UI",sans-serif;display:grid;place-items:center;padding:24px 16px;text-align:center}
main{max-width:560px}
.logo{width:88px;height:88px;animation:spin 14s linear infinite;filter:drop-shadow(0 10px 24px rgba(64,58,27,.15))}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.logo{animation:none}}
h1{font:700 clamp(30px,6vw,46px)/1.1 Outfit,Inter,system-ui,sans-serif;margin:22px 0 10px;letter-spacing:-.02em;text-wrap:balance}
p{margin:0 0 8px;color:var(--soft)}
.clock{display:inline-flex;gap:10px;margin:22px 0 10px}
.clock div{background:#fffdf2;border-radius:16px;padding:12px 14px;min-width:76px;box-shadow:0 1px 2px rgba(64,58,27,.06)}
.clock b{display:block;font:700 30px/1 Outfit,Inter,system-ui,sans-serif;font-variant-numeric:tabular-nums}
.clock small{font-size:12px;color:var(--soft);text-transform:uppercase;letter-spacing:.06em}
.when{font-size:15px}
.pill{display:inline-block;background:var(--sun);border-radius:99px;padding:4px 12px;font-weight:600;font-size:13px;margin-bottom:6px}
</style></head><body><main>
${LOGO.replace('<svg ', '<svg class="logo" role="img" aria-label="DoodleOS" ')}
<h1>DoodleOS 2.0 is almost here</h1>
<p>We're getting everything ready. Come back in a little while.</p>
<div class="clock" aria-live="polite"><div><b id="h">–</b><small>hours</small></div><div><b id="m">–</b><small>minutes</small></div><div><b id="s">–</b><small>seconds</small></div></div>
<p class="when" id="when"></p>
<script>
const L=${LAUNCH},z=n=>String(n).padStart(2,'0');
document.getElementById('when').textContent='Live at '+new Date(L).toLocaleString([],{weekday:'long',hour:'numeric',minute:'2-digit'})+' your time';
let tries=0;
function tick(){const t=Math.max(0,L-Date.now());h.textContent=Math.floor(t/36e5);m.textContent=z(Math.floor(t/6e4)%60);s.textContent=z(Math.floor(t/1e3)%60);
 if(t===0&&tries++<20){setTimeout(()=>location.reload(),3000+Math.random()*7000)}}
tick();setInterval(tick,1000);
setInterval(()=>fetch('/__down',{cache:'no-store'}).then(r=>{if(r.status!==200)location.reload()}).catch(()=>{}),60000);
</script>
</main></body></html>`;
