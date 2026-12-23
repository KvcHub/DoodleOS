// Stars and reviews on an app's page, for the apps developers send in (Flathub has no reviews).
import { $, $$, api, esc } from '../../ui/kit.js';

const stars = (r, n) => r == null ? '<span class="muted small">No ratings yet</span>' : `<span class="stars" aria-label="${r} of 5">${'★'.repeat(Math.round(r))}${'☆'.repeat(5 - Math.round(r))}</span> <span class="muted small">${r} · ${n} ${n === 1 ? 'rating' : 'ratings'}</span>`;

export function reviews({ view, again }) {
  let cur = null, pick = 0;
  function draw(a) {
    const mine = a.reviews.find(r => r.mine); cur = a; pick = mine?.stars || 0;
    return `<h2>Reviews</h2><p>${stars(a.rating, a.votes)}</p><p id="derr" class="err" hidden></p>${a.user ? (a.installed || mine) ? `<div class="group"><div class="item" style="flex-direction:column;align-items:stretch;gap:8px"><div class="rate" role="group" aria-label="Your rating">${[1, 2, 3, 4, 5].map(n => `<button data-dstar="${n}" aria-label="${n} of 5" aria-pressed="${n <= pick}" class="${n <= pick ? 'on' : ''}">★</button>`).join('')}</div>
        <textarea class="field" id="drev" maxlength="1000" rows="3" placeholder="What’s it like? (if you want to say more)">${esc(mine?.body || '')}</textarea><div class="row" style="gap:8px;justify-content:flex-end">${mine ? '<button class="btn ghost" data-drevdel>Delete my review</button>' : ''}<button class="btn primary" data-drevgo>${mine ? 'Change review' : 'Post review'}</button></div></div></div>` : '<p class="muted">Install the app to review it.</p>' : '<p class="muted">Sign in with your Doodle Account to review it (Settings › Doodle Account).</p>'}
      ${a.reviews.map(r => `<div class="rev"><b>${esc(r.user)}</b> <span class="stars">${'★'.repeat(r.stars)}</span> <span class="muted small">${new Date(r.at * 1000).toLocaleDateString([], { day: 'numeric', month: 'short' })} · version ${esc(r.version)}</span>${a.user && !r.mine ? `<button class="btn ghost small" data-drep="${esc(a.id + '/' + r.user)}" style="float:right">Report</button>` : ''}${r.body ? `<p>${esc(r.body)}</p>` : ''}</div>`).join('')}
      ${a.user ? `<p style="margin-top:20px"><button class="btn ghost small" data-drepapp="${esc(a.id)}">Report this app</button></p>` : ''}`;
  }
  const say = e => { const p = $('#derr'); if (p) { p.textContent = e.message || e; p.hidden = false; p.scrollIntoView({ block: 'nearest' }); } };
  view.addEventListener('click', async e => {
    const d = e.target.closest('button')?.dataset; if (!d) return;
    try {
      if (d.dstar) { pick = +d.dstar; $$('[data-dstar]').forEach(b => { const on = +b.dataset.dstar <= pick; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); }); }
      else if ('drevgo' in d) { if (!pick) return say('Pick 1 to 5 stars first.'); await api('dstore/review', { id: cur.id, stars: pick, text: $('#drev').value }); await again(); }
      else if ('drevdel' in d) { await api('dstore/review', { id: cur.id, remove: true }); await again(); }
      else if (d.drep || d.drepapp) { const why = prompt('What’s wrong with it?'); if (why) { await api('dstore/report', { what: d.drep ? 'review' : 'app', id: d.drep || d.drepapp, why }); say('Thank you. Somebody will look at it.'); } }
    } catch (x) { say(x); }
  });
  return { draw };
}
