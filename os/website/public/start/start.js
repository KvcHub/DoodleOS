// Doodle Home: the browser's home page in DoodleOS (and at doodleos.kvchub.com/start for anyone).
// Everything is kept in this browser's localStorage. Nothing is sent anywhere until you search.
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ENGINES = {
  DuckDuckGo: 'https://duckduckgo.com/?q=', Google: 'https://www.google.com/search?q=', Bing: 'https://www.bing.com/search?q=',
  Brave: 'https://search.brave.com/search?q=', Startpage: 'https://www.startpage.com/do/search?q=', Ecosia: 'https://www.ecosia.org/search?q=',
};
const START = [['YouTube', 'https://www.youtube.com/'], ['Wikipedia', 'https://www.wikipedia.org/'], ['Gmail', 'https://mail.google.com/'], ['Maps', 'https://www.openstreetmap.org/'],
  ['News', 'https://news.google.com/'], ['Weather', 'https://open-meteo.com/'], ['Translate', 'https://translate.google.com/'], ['DoodleOS help', 'https://doodleos.kvchub.com/help']];
const TIPS = [
  'Press <kbd>Super</kbd> + <kbd>Space</kbd> to find any app, file or setting.',
  '<kbd>Super</kbd> + <kbd>V</kbd> shows the last things you copied.',
  '<kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>S</kbd> takes a picture of part of the screen.',
  '<kbd>Super</kbd> + <kbd>←</kbd> or <kbd>→</kbd> puts a window on one half of the screen.',
  '<kbd>Super</kbd> + <kbd>D</kbd> shows the desktop. Press it again to bring your windows back.',
  '<kbd>Alt</kbd> + <kbd>Tab</kbd> switches windows, and brings back ones you hid.',
  '<kbd>Super</kbd> + <kbd>C</kbd> opens Control Center: Wi-Fi, sound, dark mode and more.',
  '<kbd>Super</kbd> + <kbd>F</kbd> makes a window fill the whole screen.',
  'Music has free radio from all over the world. Open Music and choose <b>Radio</b>.',
  'Notes can hold to-do lists: start a line with ☐ and click it to tick it off.',
];
const KEY = 'doodleHome';
let s;
try { s = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { s = {}; }
s.engine = ENGINES[s.engine] ? s.engine : 'DuckDuckGo';
s.tiles = Array.isArray(s.tiles) ? s.tiles : START;
const save = () => localStorage.setItem(KEY, JSON.stringify(s));
const COLORS = ['#F5E636', '#FFC46B', '#FFB0A1', '#F7B3D2', '#CDBBFF', '#A9CCFF', '#9BE3D8', '#B9E38D'];
const color = n => COLORS[[...n].reduce((a, c) => a + c.charCodeAt(0), 0) % COLORS.length];
const safe = u => /^https?:\/\//i.test(u) ? u : 'https://' + u;

function tiles() {
  $('#tiles').innerHTML = s.tiles.map(([n, u]) => `<a class="tile" href="${esc(safe(u))}"><span class="lt" data-c="${color(n)}">${esc([...n.trim()][0] || '?').toUpperCase()}</span><span class="nm">${esc(n)}</span></a>`).join('');
  // The website's rules allow no inline styles, so the colours are set here instead.
  document.querySelectorAll('.lt').forEach(e => { e.style.background = e.dataset.c; });
}
function clock() {
  const d = new Date(), h = d.getHours();
  $('#hi').textContent = h < 5 ? 'Good night' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
  $('#day').textContent = d.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' }) + ' · ' + d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}
let tip = Math.floor(Date.now() / 864e5) % TIPS.length;
const showTip = () => { $('#tip').innerHTML = TIPS[tip % TIPS.length]; };
function search() {
  const q = $('#q').value.trim(); if (!q) return;
  if (/^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(q) && !/\s/.test(q)) location.href = 'https://' + q;   // typed an address
  else location.href = ENGINES[s.engine] + encodeURIComponent(q);
}
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter') search(); });
$('#go').onclick = search;
$('#engine').textContent = s.engine;
$('#engine').onclick = () => { const k = Object.keys(ENGINES); s.engine = k[(k.indexOf(s.engine) + 1) % k.length]; $('#engine').textContent = s.engine; save(); $('#q').focus(); };
$('#more').onclick = () => { tip++; showTip(); };

// Changing the page
function list() {
  $('#eng').innerHTML = Object.keys(ENGINES).map(k => `<option ${k === s.engine ? 'selected' : ''}>${k}</option>`).join('');
  $('#list').innerHTML = s.tiles.map(([n, u], i) => `<li><span><b>${esc(n)}</b> <span class="muted small">${esc(u.replace(/^https?:\/\//, ''))}</span></span><span><button data-up="${i}" class="ghost small" aria-label="Move up"><svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path transform="rotate(-90 12 12)" d="M3.6 12.2q8.18-1.17 16.4-.1M13.5 5.6q3.49 3.69 6.6 6.4-3.74 2.49-6.7 6.5"/></svg></button><button data-del="${i}" class="ghost small" aria-label="Remove ${esc(n)}"><svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M5.8 5.9q5.9 6.53 12.5 12.4M18.2 5.7Q12.25 11.79 5.8 18.3"/></svg></button></span></li>`).join('');
}
$('#edit').onclick = () => { list(); $('#dlg').showModal(); };
$('#eng').onchange = () => { s.engine = $('#eng').value; $('#engine').textContent = s.engine; save(); };
$('#list').onclick = e => {
  const d = e.target.closest('[data-del]'), u = e.target.closest('[data-up]');
  if (d) s.tiles.splice(+d.dataset.del, 1);
  else if (u && +u.dataset.up > 0) { const i = +u.dataset.up; [s.tiles[i - 1], s.tiles[i]] = [s.tiles[i], s.tiles[i - 1]]; }
  else return;
  save(); list(); tiles();
};
$('#addb').onclick = () => {
  const n = $('#nn').value.trim(), u = $('#nu').value.trim();
  if (!n || !u || /^(javascript|data|file):/i.test(u)) return;
  s.tiles.push([n.slice(0, 30), safe(u)]); s.tiles = s.tiles.slice(0, 16); $('#nn').value = $('#nu').value = ''; save(); list(); tiles();
};
$('#reset').onclick = () => { s = { engine: 'DuckDuckGo', tiles: START.map(t => [...t]) }; save(); $('#engine').textContent = s.engine; list(); tiles(); };
$('#done').onclick = () => $('#dlg').close();

tiles(); clock(); showTip(); setInterval(clock, 15000);
