// DoodleOS Academy: the lessons (from academy-data.js) as four courses, with progress kept in this browser.
(() => {
'use strict';
const L = window.LESSONS || [];
const byId = Object.fromEntries(L.map(l => [l.id, l]));
// four courses, taken one lesson after another
const COURSES = [
  { id: 'start', title: 'Get started', sub: 'Put DoodleOS on your computer and bring your things over.', lessons: ['install-windows', 'install-usb', 'bring-your-things'] },
  { id: 'basics', title: 'Find your way around', sub: 'The few shortcuts and places you’ll use every day.', lessons: ['spotlight', 'commands', 'control-center', 'windows', 'make-it-yours'] },
  { id: 'everyday', title: 'Everyday things', sub: 'Pictures, apps, emoji, files and your phone.', lessons: ['screenshots', 'emoji', 'photos', 'app-store', 'tar-gz', 'phone'] },
  { id: 'more', title: 'Do more, worry less', sub: 'Let the AI help, go back in time, and set it up for everyone.', lessons: ['jobs', 'go-back', 'healthy', 'easier', 'family', 'terminal'] },
].map(c => ({ ...c, lessons: c.lessons.filter(id => byId[id]) }));
const courseOf = id => COURSES.find(c => c.lessons.includes(id));
const ORDER = COURSES.flatMap(c => c.lessons);

// extra help below some lessons
const WINCMD = 'powershell -NoProfile -ExecutionPolicy Bypass -Command "cd ([IO.Path]::GetTempPath()); irm https://doodleos.kvchub.com/install/from-windows.ps1 -OutFile doodleos.ps1; .\\doodleos.ps1"';
const EXTRA = {
  'install-windows': { h: 'The line to paste', p: 'Open PowerShell on the Windows PC, paste this and press Enter. It asks before it changes anything.', code: WINCMD },
  'install-usb': { h: 'Get DoodleOS', p: 'Download the file for your computer from <a href="https://doodleos.kvchub.com/#download">doodleos.kvchub.com</a>, then write it to the stick with balenaEtcher, or Rufus in DD mode.' },
  'phone': { h: 'On your phone', p: 'Open this address in the phone’s browser:', code: 'https://doodleos.kvchub.com/phone' },
  'terminal': { h: 'Try it', p: 'Open the Terminal, paste this, and press Enter:', code: 'echo hello from DoodleOS' },
};

// progress, kept in this browser only
const KEY = 'doodle-academy-v1';
let S = { done: {}, last: null };
try { S = Object.assign(S, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch {} };
const nDone = () => ORDER.filter(id => S.done[id]).length;
const nextUp = () => ORDER.find(id => !S.done[id]);

const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const fmt = x => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, '0')}`;
const CHECK = '<svg viewBox="0 0 24 24"><path d="M4.2 12.7q2.64 2.44 5.2 5.3Q14.4 11.27 20.1 6"/></svg>';
const ARROW = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3.6 12.2q8.18-1.17 16.4-.1M13.5 5.6q3.49 3.69 6.6 6.4-3.74 2.49-6.7 6.5"/></svg>';
const PLAY = '<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M7.6 4.9q5.67 3.14 11.9 7-5.72 3.36-11.8 7.3 .1-7.48-.1-14.3z"/></svg>';
const BLOBS = ['M39.1 6.5C59.5 1.6 73.1 17.4 72.7 36.8C71.9 60.5 60.4 73.0 36.7 72.5C16.7 70.5 6.5 60.9 6.9 39.4C2.9 18.4 19.4 6.1 36.8 2.6z', 'M34.8 7.1C61.6 1.5 73.0 17.7 71.9 39.7C69.6 57.2 60.0 72.6 39.6 68.0C15.7 73.3 2.4 60.7 7.4 34.2C1.2 17.2 19.6 4.3 35.3 4.5z', 'M39.7 7.7C57.3 0.5 75.0 19.4 72.0 36.8C72.6 60.6 58.5 71.0 37.6 70.4C17.3 75.0 6.7 58.3 4.7 35.6C1.2 14.2 16.8 3.9 36.3 7.4z', 'M35.4 5.3C59.2 3.6 73.8 15.4 68.1 40.0C70.6 58.4 61.0 72.8 40.0 70.9C16.8 69.9 4.8 60.2 5.1 38.4C5.0 14.4 18.5 5.5 35.8 2.2z'];
const BACK = ARROW.replace('<svg', '<svg class="back"');
const narrow = () => matchMedia('(max-width:640px)').matches;
const kbd = k => `<span class="keys">${k.map(x => `<kbd class="${x === 'Super' ? 'super' : ''}">${esc(x)}</kbd>`).join('<span aria-hidden="true">+</span>')}</span>`;

function toast(t) { const e = $('#toast'); e.textContent = t; e.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => e.classList.remove('on'), 2400); }
function pill() {
  const d = nDone(), p = Math.round(d / ORDER.length * 100);
  $('#ring').style.setProperty('--p', p); $('#pilltx').textContent = `${d} of ${ORDER.length} done`;
}

// ---------------------------------------------------------------- home
function home() {
  document.title = 'DoodleOS Academy';
  const up = nextUp(), started = nDone() > 0, all = !up;
  const mins = Math.round(L.reduce((a, l) => a + l.duration, 0) / 60);
  $('#app').innerHTML = `
  <section class="hero">
      <h1>Learn it in one <span data-dd="under">small step</span> at a time.</h1>
      <p>${ORDER.length} short videos, ${mins} minutes in all. Watch one, try it yourself, tick it off.</p>
      <div class="cta">
        ${all ? `<button class="btn main" data-go="home-courses">${CHECK.replace('<svg', '<svg fill="none" stroke="currentColor" stroke-width="3"')} You finished them all</button>`
              : `<button class="btn main" data-lesson="${up}">${PLAY} ${started ? 'Continue: ' + esc(byId[up].title) : 'Start the first lesson'}</button>`}
        <button class="btn soft" data-go="home-courses">See all lessons</button>
      </div>
  </section>
  <div id="courses">${COURSES.map((c, i) => {
    const d = c.lessons.filter(id => S.done[id]).length, full = d === c.lessons.length;
    return `<section class="course ${full ? 'done' : ''}" aria-labelledby="c-${c.id}">
      <div class="chead"><div class="cnum" aria-hidden="true"><svg viewBox="0 0 76 76"><path fill="#F5E636" d="${BLOBS[i % 4]}"/>${full ? CHECK.replace(/^<svg[^>]*>/, '<g transform="translate(16 16) scale(1.85)" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">').replace('</svg>', '</g>') : ''}</svg>${full ? '' : `<b>${i + 1}</b>`}</div>
        <div><h2 id="c-${c.id}">${esc(c.title)}</h2><p>${esc(c.sub)}</p></div>
        <div class="cprog">${d} of ${c.lessons.length} lessons<div class="bar"><i data-w="${d / c.lessons.length * 100}"></i></div></div></div>
      <div class="lessons">${c.lessons.map((id, j) => { const l = byId[id]; return `
        <button class="lcard ${S.done[id] ? 'isdone' : ''}" data-lesson="${id}">
          <div class="thumb" data-bg="${l.poster}"><span class="ok">${CHECK}</span><span class="len">${fmt(l.duration)}</span></div>
          <div class="lbody"><b>${esc(l.title)}</b><span>${esc(l.sub)}</span></div>
        </button>`; }).join('')}</div>
    </section>`; }).join('')}</div>`;
}

// ---------------------------------------------------------------- one lesson
let vid = null;
function lesson(id) {
  const l = byId[id]; if (!l) return home();
  const c = courseOf(id), k = c.lessons.indexOf(id), ci = COURSES.indexOf(c);
  const prev = ORDER[ORDER.indexOf(id) - 1], next = ORDER[ORDER.indexOf(id) + 1];
  S.last = id; save();
  document.title = `${l.title} · DoodleOS Academy`;
  const tall = narrow(), ex = EXTRA[id];
  $('#app').innerHTML = `
  <nav class="crumbs" aria-label="Where you are"><button data-go="home">Academy</button><i aria-hidden="true"></i><span>${esc(c.title)}</span><i aria-hidden="true"></i><span>Lesson ${k + 1} of ${c.lessons.length}</span></nav>
  <div class="stepper" role="list">${c.lessons.map((x, j) => `<button role="listitem" class="st ${S.done[x] ? 'done' : ''} ${x === id ? 'cur' : ''}" data-lesson="${x}" ${x === id ? 'aria-current="step"' : ''}><i>${S.done[x] ? CHECK.replace('<svg', '<svg width="14" height="14" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round"') : j + 1}</i><span>${esc(byId[x].title)}</span></button>`).join('')}</div>
  <div class="lgrid">
    <div>
      <div class="player ${tall ? 'tall' : ''}">
        <video id="v" controls playsinline preload="metadata" poster="${tall ? l.poster.replace('.jpg', '-tall.jpg') : l.poster}" src="${tall ? l.tall : l.video}"></video>
        <div class="endcard" id="end"><div class="big">${CHECK}</div><h3>Nice, that’s lesson ${k + 1}.</h3>
          <p>${next ? (courseOf(next) === c ? 'Up next: ' + esc(byId[next].title) : `That finishes “${esc(c.title)}”. Next course: ${esc(courseOf(next).title)}`) : 'That was the last lesson. You know DoodleOS now.'}</p>
          <div class="row"><button class="btn soft" id="again">Watch again</button>${next ? `<button class="btn main" data-lesson="${next}">Next lesson ${ARROW}</button>` : `<button class="btn main" data-go="home">Back to the Academy</button>`}</div></div>
      </div>
      <div class="info">
        <h1>${esc(l.title)}</h1>
        <p class="sub">${esc(l.sub)}</p>
        <div class="meta"><span>Video ${fmt(l.duration)}</span><span>${l.steps.length} steps</span>${l.mins !== 'one minute' ? `<span>Takes ${esc(l.mins)}</span>` : ''}<a class="ml" href="${tall ? l.video : l.tall}">${tall ? 'Wide video' : 'Phone-size video'}</a></div>
        ${ex ? `<div class="extra"><h3>${esc(ex.h)}</h3><p>${ex.p}</p>${ex.code ? `<div class="code"><code>${esc(ex.code)}</code><button data-copy="${esc(ex.code)}">Copy</button></div>` : ''}</div>` : ''}
      </div>
      <div class="nav">
        ${prev ? `<button class="btn soft" data-lesson="${prev}">${BACK} Previous</button>` : ''}
        <span class="grow"></span>
        <button class="btn ${S.done[id] ? 'soft' : 'sun'}" id="mark">${S.done[id] ? 'Not done yet' : 'I’ve got it'}</button>
        ${next ? `<button class="btn main" data-lesson="${next}">Next ${ARROW}</button>` : ''}
      </div>
    </div>
    <aside class="steps" aria-label="Steps in this lesson">
      <h2>Steps <small>Click one to jump there</small></h2>
      ${l.steps.map((s, j) => `<button class="step" data-at="${s.at}" data-i="${j}"><span class="n">${j + 1}</span><span class="sx"><b>${esc(s.title)}</b><span class="tx">${esc(s.text)}</span>${s.keys.map(kbd).join('')}${s.tip ? `<span class="tip">${esc(s.tip)}</span>` : ''}</span><span class="tm">${fmt(s.at)}</span></button>`).join('')}
    </aside>
  </div>`;
  vid = $('#v');
  const steps = [...document.querySelectorAll('.step')];
  let cur = -1;
  vid.addEventListener('timeupdate', () => {
    let i = -1; for (let j = 0; j < l.steps.length; j++) if (vid.currentTime >= l.steps[j].at) i = j;
    if (i === cur) return; cur = i;
    steps.forEach((e, j) => { e.classList.toggle('now', j === i); e.classList.toggle('seen', j < i); });
  });
  vid.addEventListener('play', () => $('#end').classList.remove('on'));
  vid.addEventListener('ended', () => { if (!S.done[id]) { S.done[id] = true; save(); pill(); refreshMarks(id); } $('#end').classList.add('on'); });
  $('#again').onclick = () => { $('#end').classList.remove('on'); vid.currentTime = 0; vid.play(); };
  $('#mark').onclick = () => { S.done[id] = !S.done[id]; save(); pill(); refreshMarks(id); toast(S.done[id] ? 'Marked as done' : 'Not done any more'); };
  scrollTo({ top: 0 });
}
function refreshMarks(id) {
  const m = $('#mark'); if (m) { m.className = 'btn ' + (S.done[id] ? 'soft' : 'sun'); m.textContent = S.done[id] ? 'Not done yet' : 'I’ve got it'; }
  const st = document.querySelector(`.st[data-lesson="${id}"]`);
  if (st) { st.classList.toggle('done', !!S.done[id]); st.querySelector('i').innerHTML = S.done[id] ? CHECK.replace('<svg', '<svg width="14" height="14" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round"') : (courseOf(id).lessons.indexOf(id) + 1); }
}

// ---------------------------------------------------------------- moving around (#lesson-id, or nothing for the start)
function paint() {
  document.querySelectorAll('[data-bg]').forEach(e => { e.style.backgroundImage = `url("${e.dataset.bg}")`; });
  document.querySelectorAll('[data-w]').forEach(e => { e.style.width = e.dataset.w + '%'; });
}
function route() {
  if (vid) { vid.pause(); vid = null; }
  const h = decodeURIComponent(location.hash.slice(1));
  if (byId[h]) lesson(h); else { home(); if (h === 'courses') $('#courses').scrollIntoView(); }
  pill(); paint();
}
document.addEventListener('click', e => {
  const a = e.target.closest('[data-lesson],[data-go],[data-copy],.step'); if (!a) return;
  if (a.dataset.lesson) { e.preventDefault(); location.hash = a.dataset.lesson; return; }
  if (a.dataset.go === 'home') { e.preventDefault(); if (location.hash) location.hash = ''; else route(); return; }
  if (a.dataset.go === 'home-courses') { e.preventDefault(); $('#courses').scrollIntoView(); return; }
  if (a.dataset.copy) { navigator.clipboard?.writeText(a.dataset.copy).then(() => toast('Copied'), () => toast('Select it and copy it by hand')); return; }
  if (a.classList.contains('step') && vid) { vid.currentTime = +a.dataset.at; vid.play().catch(() => {}); }
});
$('#reset').onclick = () => { if (confirm('Forget which lessons you’ve done?')) { S = { done: {}, last: null }; save(); route(); } };
addEventListener('hashchange', route);
addEventListener('keydown', e => {
  if (!vid || e.target.closest('input,textarea')) return;
  const id = location.hash.slice(1), i = ORDER.indexOf(id);
  if (e.key === 'n' && ORDER[i + 1]) location.hash = ORDER[i + 1];
  if (e.key === 'p' && ORDER[i - 1]) location.hash = ORDER[i - 1];
});
route();
})();
