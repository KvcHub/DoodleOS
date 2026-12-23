// Music: plays what's in ~/Music, records voice memos into ~/Music/Recordings, plays free internet radio
// (Radio Browser) and free music to discover (Musopen on the Internet Archive, and Jamendo when it's set up).
import { $, $$, api, esc, followLook, host } from '../../ui/kit.js';
followLook();
const a = $('#a');
let tab = 'mine', songs = [], rec = { on: false }, recTick = null;
let rows = [], queue = [], qi = -1, cur = null;   // rows: what the list shows; queue: what next/previous walk through
let stations = [], radioTag = localStorage.getItem('radioTag') || 'top', disc = null, albumOpen = null;
const favs = () => JSON.parse(localStorage.getItem('radioFavs') || '[]');
const mmss = s => isFinite(s) ? Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0') : '0:00';
const GENRES = [['top', 'Popular'], ['fav', '★ Saved'], ['near', 'Near me'], ['pop', 'Pop'], ['rock', 'Rock'], ['jazz', 'Jazz'], ['classical', 'Classical'],
  ['news', 'News'], ['chillout', 'Chill'], ['dance', 'Dance'], ['hip hop', 'Hip hop'], ['country', 'Country'], ['ambient', 'Ambient']];
const empty = t => `<div style="padding:40px;text-align:center" class="muted">${t}</div>`;
const row = (it, i, extra = '') => `<div style="display:flex;align-items:center"><button class="s ${cur && cur.url === it.url ? 'on' : ''}" data-i="${i}">${it.icon ? `<img class="ico" src="${esc(it.icon)}" alt="">` : `<span class="ico" aria-hidden="true">${cur && cur.url === it.url && !a.paused ? '🔊' : it.live ? '📻' : '♪'}</span>`}<span class="grow">${esc(it.title)}${it.sub ? `<span class="sub">${esc(it.sub)}</span>` : ''}</span></button>${extra}</div>`;

function draw() {
  const q = $('#q').value.trim().toLowerCase();
  $$('#tabs button').forEach(b => b.setAttribute('aria-pressed', b.dataset.t === tab));
  $('#rec').hidden = tab !== 'mine';
  $('#q').placeholder = { mine: 'Search your music', radio: 'Search stations', disc: 'Search free music' }[tab];
  let h = '';
  if (tab === 'mine') {
    rows = songs.filter(s => !q || (s.title + ' ' + s.folder).toLowerCase().includes(q)).map(s => ({ ...s, url: '/api/music/file?id=' + encodeURIComponent(s.id), sub: '' }));
    let last = null;
    rows.forEach((s, i) => {
      if (s.folder !== last) { last = s.folder; h += `<div class="f">${esc(s.folder || 'Music')}</div>`; }
      h += row(s, i, s.folder.startsWith('Recordings') ? `<button class="btn small ghost" data-del="${i}" aria-label="Delete recording">✕</button>` : '');
    });
    h ||= empty(q ? 'Nothing found.' : 'No music yet. Put songs in your <b>Music</b> folder (MP3, M4A, OGG, FLAC or WAV), press <b>Record</b> for a voice memo, or try <b>Radio</b> and <b>Discover</b>.');
  } else if (tab === 'radio') {
    h = `<div class="chips">${GENRES.map(([k, n]) => `<button class="chip" data-tag="${esc(k)}" aria-pressed="${radioTag === k}">${n}</button>`).join('')}</div>`;
    const f = favs();
    rows = (radioTag === 'fav' ? f : stations).map(s => ({ title: s.name, sub: [s.tags.join(', '), s.country, s.kbps ? s.kbps + ' kbps' : ''].filter(Boolean).join(' · '), url: s.url, icon: s.icon, live: true, st: s }));
    rows.forEach((r, i) => { const on = f.some(x => x.id === r.st.id); h += row(r, i, `<button class="btn small ghost" data-fav="${i}" aria-label="${on ? 'Remove from saved' : 'Save station'}" title="${on ? 'Saved' : 'Save'}">${on ? '★' : '☆'}</button>`); });
    if (!rows.length) h += empty(radioTag === 'fav' ? 'No saved stations yet. Press ☆ next to a station to keep it here.' : stations.loading ? 'Finding stations…' : 'No stations found.');
    h += `<p class="muted small credit">Stations from <b>Radio Browser</b>, a free list kept by listeners.</p>`;
  } else {
    if (!disc) { rows = []; h = empty('Finding free music…'); }
    else if (albumOpen) {
      rows = albumOpen.tracks.map(t => ({ title: t.title, sub: t.length ? mmss(t.length) : '', url: t.url, art: true }));
      h = `<button class="btn small ghost" id="back">‹ Discover</button><div class="f">${esc(albumOpen.title)}</div><p class="muted small" style="margin:0 6px 10px">${esc(albumOpen.by)} · ${lic(albumOpen.license)}</p>`;
      rows.forEach((r, i) => { h += row(r, i); });
      if (!rows.length) h += empty(albumOpen.loading ? 'Opening…' : 'Nothing to play here.');
    } else {
      rows = [];
      if (disc.jamendo?.length) {
        h += `<div class="f">New and popular</div>`;
        disc.jamendo.forEach(t => { rows.push({ title: t.title, sub: t.by + ' · ' + mmss(t.length), url: t.url, icon: t.art }); h += row(rows.at(-1), rows.length - 1); });
      }
      h += `<div class="f">Classical, free forever</div><div class="cards">${disc.musopen.map(m => `<button class="card" data-album="${esc(m.id)}"><span class="cover" aria-hidden="true">${/sonata|chopin|waltz/i.test(m.title + m.by) ? '🎹' : '🎻'}</span><b>${esc(m.title)}</b><span class="muted small">${esc(m.by)}</span></button>`).join('') || '<span class="muted">Nothing found.</span>'}</div>`;
      h += `<p class="muted small credit">Recordings from <b>Musopen</b> on the Internet Archive${disc.jamendo ? ' and <b>Jamendo</b>' : ''}: public domain or Creative Commons, free to play.</p>`;
    }
  }
  $('#list').innerHTML = h;
}
const lic = u => !u ? 'Free to play' : /publicdomain/.test(u) ? 'Public domain' : /by-sa/.test(u) ? 'Creative Commons BY-SA' : 'Creative Commons';

function play(list, i) {
  queue = list; qi = i; cur = list[i];
  a.src = cur.url; a.play().catch(() => toast(cur.live ? 'That station isn’t answering. Try another one.' : 'That didn’t play. Try another one.'));
  $('#now').textContent = cur.title; $('#now').classList.remove('muted');
  $('.art').innerHTML = cur.icon ? `<img src="${esc(cur.icon)}" alt="">` : cur.live ? '📻' : '♪';
  $('#seek').disabled = !!cur.live; $('#tm').textContent = cur.live ? 'Live' : '0:00';
  draw();
}
const step = d => { if (!queue.length) return; play(queue, (qi + d + queue.length) % queue.length); };
function toast(t) { $('#now').textContent = t; $('#now').classList.add('muted'); }

async function loadRadio() {
  stations = []; stations.loading = true; draw();
  const q = $('#q').value.trim(), p = new URLSearchParams();
  if (q) p.set('q', q);
  else if (radioTag === 'near') p.set('country', (navigator.language.split('-')[1] || '').slice(0, 2));
  else if (radioTag !== 'top' && radioTag !== 'fav') p.set('tag', radioTag);
  try { stations = (await api('music/radio?' + p)).stations; } catch (e) { stations = []; $('#list').innerHTML = empty(esc(e.message)); return; }
  if (tab === 'radio') draw();
}
async function loadDisc() {
  const q = $('#q').value.trim();
  try { disc = await api('music/discover' + (q ? '?q=' + encodeURIComponent(q) : '')); } catch (e) { disc = { musopen: [], jamendo: null }; }
  if (tab === 'disc') draw();
}

$('#tabs').onclick = e => {
  const b = e.target.closest('[data-t]'); if (!b) return;
  tab = b.dataset.t; $('#q').value = ''; albumOpen = null; draw();
  if (tab === 'radio' && !stations.length) loadRadio();
  if (tab === 'disc' && !disc) loadDisc();
};
$('#list').onclick = async e => {
  const t = e.target;
  const tag = t.closest('[data-tag]');
  if (tag) { radioTag = tag.dataset.tag; localStorage.setItem('radioTag', radioTag); $('#q').value = ''; radioTag === 'fav' ? draw() : loadRadio(); return; }
  const fav = t.closest('[data-fav]');
  if (fav) { const s = rows[+fav.dataset.fav].st, f = favs(), k = f.findIndex(x => x.id === s.id); k < 0 ? f.unshift(s) : f.splice(k, 1); localStorage.setItem('radioFavs', JSON.stringify(f.slice(0, 200))); draw(); return; }
  const al = t.closest('[data-album]');
  if (al) {
    const m = disc.musopen.find(x => x.id === al.dataset.album);
    albumOpen = { ...m, tracks: [], loading: true }; draw();
    try { albumOpen = { ...m, ...(await api('music/album?id=' + encodeURIComponent(m.id))) }; } catch (err) { albumOpen = { ...m, tracks: [] }; toast(err.message); }
    draw(); return;
  }
  if (t.closest('#back')) { albumOpen = null; draw(); return; }
  const d = t.closest('[data-del]');
  if (d) {
    const s = rows[+d.dataset.del];
    if (confirm(`Delete “${s.title}”?`)) { if (cur?.url === s.url) { a.pause(); a.removeAttribute('src'); cur = null; } songs = (await api('music', { action: 'delete', id: s.id })).songs; draw(); }
    return;
  }
  const b = t.closest('[data-i]'); if (b) play(rows, +b.dataset.i);
};
$('#list').addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.replaceWith(Object.assign(document.createElement('span'), { className: 'ico', textContent: '📻' })); }, true);
$('#play').onclick = () => { if (!cur) { if (rows[0]) play(rows, 0); } else a.paused ? a.play() : a.pause(); };
$('#prev').onclick = () => (!cur?.live && a.currentTime > 3 ? (a.currentTime = 0) : step(-1)); $('#next').onclick = () => step(1);
a.onplay = a.onpause = () => { $('#play').textContent = a.paused ? '▶' : '⏸'; $('#play').setAttribute('aria-label', a.paused ? 'Play' : 'Pause'); draw(); };
a.onended = () => step(1);
a.onwaiting = () => { if (cur) $('#tm').textContent = 'Loading…'; };
a.onplaying = () => { if (cur?.live) $('#tm').textContent = 'Live'; };
$('.art').addEventListener('error', e => { e.target.replaceWith('📻'); }, true);
a.onerror = () => { if (cur) toast(cur.live ? 'That station isn’t answering. Try another one.' : 'That didn’t play. Check your connection.'); };
const fill = el => el.style.setProperty('--p', (el.value - el.min) / (el.max - el.min) * 100 + '%');
a.ontimeupdate = () => { if (cur?.live) return; if (a.duration) $('#seek').value = a.currentTime / a.duration * 1000; fill($('#seek')); $('#tm').textContent = mmss(a.currentTime) + ' / ' + mmss(a.duration); };
$('#seek').oninput = () => { fill($('#seek')); if (a.duration && !cur?.live) a.currentTime = $('#seek').value / 1000 * a.duration; };
$('#vol').oninput = () => { fill($('#vol')); a.volume = $('#vol').value / 100; localStorage.setItem('vol', $('#vol').value); };
$('#vol').value = localStorage.getItem('vol') || 80; a.volume = $('#vol').value / 100; fill($('#vol')); fill($('#seek'));
let typing = null;
$('#q').oninput = () => { if (tab === 'mine') return draw(); clearTimeout(typing); typing = setTimeout(() => (tab === 'radio' ? loadRadio() : (albumOpen = null, loadDisc())), 450); };
function recButton() {
  clearInterval(recTick);
  if (rec.on) { const up = () => { $('#rec').innerHTML = `<span class="dot"></span>Stop · ${mmss(Date.now() / 1000 - rec.since)}`; }; up(); recTick = setInterval(up, 500); }
  else $('#rec').textContent = '● Record';
  $('#rec').classList.toggle('rec', rec.on);
}
$('#rec').onclick = async () => {
  try { const r = await api('music/record', { action: rec.on ? 'stop' : 'start' }); rec = r.recording; if (r.songs) songs = r.songs; recButton(); draw(); } catch (e) { alert(e.message); }
};
addEventListener('keydown', e => { if (e.key === ' ' && e.target === document.body) { e.preventDefault(); $('#play').click(); } });
const r = await api('music'); songs = r.songs; rec = r.recording; recButton(); draw();
host({ type: 'ready', title: 'Music' });
