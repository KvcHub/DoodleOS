// Jobs: say what should be done with your files, look at the plan, let it happen, take it back if you don't like it.
import { $, $$, api, on, ic, esc, followLook, host } from '../../ui/kit.js';
followLook();
let D = null, skip = new Set(), names = {}, said = '', folder = '', err = '', pick = null, at = '';
const toast = t => { $('.toast')?.remove(); const x = Object.assign(document.createElement('div'), { className: 'toast', textContent: t }); document.body.append(x); setTimeout(() => x.remove(), 4500); };
const dir = p => p.includes('/') ? p.slice(0, p.lastIndexOf('/')) : 'Home', base = p => p.split('/').pop();
const when = t => new Date(t * 1000).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
const pl = (n, a, b = a + 's') => `${n} ${n === 1 ? a : b}`;

async function load() { try { D = await api('jobs'); draw(); } catch (e) { $('#v').innerHTML = `<p class="err">${esc(e.message)}</p>`; } }
async function post(b) { err = ''; try { D = await api('jobs', b); draw(); return D; } catch (e) { err = e.message; draw(); } }
const start = b => { skip = new Set(); names = {}; pick = null; return post({ action: 'plan', ...(folder ? { folder } : {}), ...b }); };

function ask(j) {
  return `<form class="ask"><input class="field" id="q" maxlength="1500" placeholder="${D.ai ? 'What should be done? “Sort my Downloads by topic”' : 'Saying it in words needs the AI. The jobs below work without it.'}" value="${esc(said || j?.text || '')}" aria-label="What should be done?" ${D.ai ? '' : 'disabled'}><button class="btn primary" ${D.ai ? '' : 'disabled'}>Make a plan</button></form>` +
    (folder ? `<div class="row"><span class="muted small">Only in the folder <b>${esc(folder)}</b></span><button class="btn ghost small" data-a="all">Everywhere</button></div>` : '') + (err ? `<p class="err">${esc(err)}</p>` : '');
}
function draw() {
  const j = D.job, v = $('#v'), s = j?.state, keep = document.activeElement?.id === 'q';
  if (['thinking', 'reading', 'running'].includes(s)) {
    const p = j.part; v.innerHTML = `<div class="wait"><span class="spin"></span><h2>${s === 'running' ? 'Doing it…' : 'Making a plan…'}</h2><p class="muted">${esc(j.note || '')}</p>${p && p[1] ? `<div class="meter"><i style="width:${Math.round(100 * p[0] / p[1])}%"></i></div>` : ''}${s === 'running' ? '' : '<p class="muted small">Nothing is changed while it thinks.</p>'}<button class="btn" data-a="stop">Stop</button></div>`; return;
  }
  if (s === 'ready') return drawPlan(j, v);
  const r = s === 'done' && j.result;
  v.innerHTML = `<div><h1>What should I do for you?</h1><p class="muted" style="margin:6px 0 0">You see every single change before it happens, and you can take all of it back.</p></div>` +
    (r ? `<div class="note2"><b>Done.</b> ${pl(r.n, 'thing')} changed.${r.failed.length ? ` ${pl(r.failed.length, 'thing')} didn’t work: ${r.failed.slice(0, 3).map(([n, w]) => `${esc(n)} (${esc(w)})`).join(', ')}.` : ''} <button class="btn small" data-undo="${r.id}" style="margin-left:8px">Undo it</button></div>` : '') + (s === 'error' ? `<div class="note2">${esc(j.note)}</div>` : '') + ask(j) +
    `<div class="ideas">${D.ideas.map((i, n) => `<button class="idea" data-i="${n}" ${i.ai && !D.ai ? 'disabled title="Needs the AI"' : ''}><span class="ic2">${ic(i.icon)}</span><span><b>${esc(i.title)}</b><small>${esc(i.text)}</small></span></button>`).join('')}</div>` +
    (pick != null ? `<form class="ask" id="pk"><span>In which folder?</span><select class="field" id="pf" style="flex:1">${D.folders.map(f => `<option ${f === (folder || D.ideas[pick].steps[0].folder) ? 'selected' : ''}>${esc(f)}</option>`).join('')}</select><button class="btn primary">Make a plan</button></form>` : '') +
    (D.past.length ? `<h3>Done before</h3><div class="past">${D.past.map(p => `<div><span class="lbl">${esc(p.title)}<small>${when(p.at)} · ${pl(p.n, 'change')}${p.undone ? ' · undone' : ''}</small></span>${p.undone || !p.n ? '' : `<button class="btn small" data-undo="${p.id}">Undo</button>`}</div>`).join('')}</div>` : '');
  if (keep) { const q = $('#q'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
  $('#pk')?.scrollIntoView({ block: 'nearest' });
}
const OP = { trash: 'To the Trash', copy: 'A copy', picture: 'A new picture', write: 'A new file', zip: 'A new zip', join: 'A new PDF' };
function drawPlan(j, v) {
  const l = j.ops, n = l.length - skip.size, top = $('.ops')?.scrollTop || 0;
  v.innerHTML = `<h1>${l.length ? 'The plan' : 'Nothing to do'}</h1><ol class="steps">${j.words.map((w, i) => `<li><i>${i + 1}</i><span>${esc(w)}</span></li>`).join('')}</ol>` + (j.note ? `<p class="muted small">${esc(j.note)}</p>` : '') +
    (l.length ? `<div class="ops">${l.slice(0, 400).map(o => `<div class="op${skip.has(o.id) ? ' off' : ''}"><input type="checkbox" class="tick" data-o="${o.id}" ${skip.has(o.id) ? '' : 'checked'} aria-label="Include it">` +
      (o.op === 'move' || o.op === 'trash' ? `<span><b>${esc(base(o.from))}</b><small>${esc(dir(o.from))}</small></span>` : `<span><b>${o.src ? esc(base(o.src)) : pl(o.n, 'file')}</b><small>${OP[o.op]}</small></span>`) + '<span class="muted" aria-hidden="true">→</span>' +
      (o.to ? `<span><input class="nm" data-n="${o.id}" value="${esc(names[o.id] ?? base(o.to))}" aria-label="New name" spellcheck="false"><small>${dir(o.to) === (o.from && dir(o.from)) ? '' : esc(dir(o.to))}${o.why ? ` ${esc(o.why)}` : ''}</small></span>` : `<span><b>Trash</b><small>${esc(o.why)}</small></span>`) + (o.text ? `<pre>${esc(o.text)}</pre>` : '') + '</div>').join('')}${l.length > 400 ? `<div class="op"><span></span><span class="muted">and ${l.length - 400} more like these</span></div>` : ''}</div>` : '<p class="muted">Everything there is already as you want it, or there are no such files.</p>') +
    `<div class="foot2"><span class="muted small" style="flex:1">${l.length ? 'Nothing is overwritten. You can undo it later.' : ''}</span><button class="btn" data-a="clear">${l.length ? 'Cancel' : 'Back'}</button>${l.length ? `<button class="btn primary" data-a="run" ${n ? '' : 'disabled'}>Do ${n === 1 ? 'it' : `all ${n}`}</button>` : ''}</div>`;
  if ($('.ops')) $('.ops').scrollTop = top;
}
document.addEventListener('submit', e => { e.preventDefault(); if (e.target.id === 'pk') { const i = D.ideas[pick], f = $('#pf').value; said = ''; return void start({ steps: i.steps.map(s => ({ ...s, folder: f })) }); } said = $('#q').value.trim(); if (said) start({ text: said }); });
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const s = b.dataset;
  if (s.i != null) { const i = D.ideas[+s.i]; said = ''; if (folder) start({ steps: i.steps.map(x => ({ ...x, folder })) }); else if (i.pick) { pick = +s.i; draw(); } else start({ steps: i.steps }); }
  else if (s.undo) { b.disabled = true; api('jobs', { action: 'undo', id: s.undo }).then(r => { D = r; draw(); toast(r.stays.length ? `It’s as it was before, except: ${r.stays.slice(0, 3).map(([n, w]) => `${n} ${w}`).join(', ')}` : 'Everything is as it was before.'); }).catch(x => { b.disabled = false; toast(x.message); }); }
  else if (s.a === 'run') post({ action: 'run', skip: [...skip], names }); else if (s.a === 'all') { folder = ''; draw(); } else if (s.a) post({ action: s.a });
});
document.addEventListener('change', e => { const o = e.target.dataset?.o; if (o != null) { e.target.checked ? skip.delete(+o) : skip.add(+o); drawPlan(D.job, $('#v')); } });
document.addEventListener('input', e => { if (e.target.dataset?.n != null) names[e.target.dataset.n] = e.target.value; else if (e.target.id === 'q') said = e.target.value; });
on('jobs', () => { clearTimeout(at); at = setTimeout(load, 120); });
const go = () => { let p = location.hash.slice(1); try { p = decodeURIComponent(p); } catch { /* part of the name */ } folder = p.replace(/^\/home\/[^/]+\/?/, '').replace(/^\/.*/, ''); load(); };
addEventListener('hashchange', go); go(); host({ type: 'ready', title: 'Jobs' });
