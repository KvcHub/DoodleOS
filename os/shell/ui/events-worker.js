// One live connection to doodled shared by every page in this web process.
// (WebKit allows only 6 connections per host; four shell surfaces each holding their own would starve page loads.)
// doodled says hello at once and something every 20 seconds. Silence means the connection is dead, whatever it looks
// like from here, and a new one is made; pages are told, because they missed things ("_again").
const ports = new Set();
const all = m => { for (const p of ports) p.postMessage(m); };
let es = null, heard = 0, hello = false, before = false;
function connect() {
  es?.close();
  heard = Date.now(); hello = false;
  es = new EventSource('/api/events');
  es.onmessage = m => {
    heard = Date.now();
    if (m.data === '{"type": "_hello"}') { hello = true; if (before) all('{"type":"_again"}'); before = true; return; }
    if (m.data !== '{"type": "_ping"}') all(m.data);
  };
  es.onerror = () => {                       // e.g. doodled restarted with a new session
    if (es.readyState !== EventSource.CLOSED) return;
    all('{"type":"_lost"}');                                       // pages check their session (and renew it) …
    setTimeout(connect, 1500);                                     // … before this tries again with the new one
  };
}
setInterval(() => { if (es && Date.now() - heard > (hello ? 50000 : 6000)) { before = true; connect(); } }, 2000);
onconnect = e => {
  const p = e.ports[0];
  ports.add(p);
  p.onmessage = m => { if (m.data === 'bye') ports.delete(p); };
  p.start();
  p.postMessage('{"type":"_worker"}');
  if (!es) connect();
};
