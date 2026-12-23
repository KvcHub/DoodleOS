// Weather: today and the next days for one town (the same forecast as the desktop widget, from Open-Meteo).
import { $, api, esc, followLook, host } from '../../ui/kit.js';
followLook();
const KIND = c => c === 0 ? ['☀️', 'Clear'] : c <= 2 ? ['🌤️', 'Some clouds'] : c === 3 ? ['☁️', 'Cloudy'] : c <= 48 ? ['🌫️', 'Fog'] : c <= 57 ? ['🌦️', 'Drizzle'] : c <= 67 ? ['🌧️', 'Rain'] : c <= 77 ? ['🌨️', 'Snow'] : c <= 82 ? ['🌧️', 'Showers'] : c <= 86 ? ['🌨️', 'Snow showers'] : ['⛈️', 'Thunderstorm'];
const SKY = (c, d) => d === false ? 'night' : c <= 1 ? 'sun' : c <= 48 ? 'cloud' : c <= 67 || (c >= 80 && c <= 82) ? 'rain' : c <= 86 ? 'snow' : 'storm';
const day = s => new Date(s + 'T12:00').toLocaleDateString([], { weekday: 'long' });
function pick(msg = '') {
  $('#m').innerHTML = `<h1>Weather</h1><p class="muted" style="margin:6px 0 16px">${esc(msg || 'Which town?')}</p><div class="find"><input class="field" id="q" placeholder="Town or city" aria-label="Town or city" autofocus><button class="btn primary" id="f">Find</button></div><div id="hits" style="max-width:480px;margin-top:8px"></div>`;
  let found = [];
  const find = async () => { const q = $('#q').value.trim(); if (q.length < 2) return; const r = await api('widgets/places?q=' + encodeURIComponent(q)).catch(() => []); found = r.places || r; $('#hits').innerHTML = found.map((p, i) => `<button data-i="${i}">${esc(p.name)}</button>`).join('') || '<p class="muted">No such place. Check the spelling.</p>'; };
  $('#f').onclick = find; $('#q').onkeydown = e => { if (e.key === 'Enter') find(); };
  $('#hits').onclick = async e => { const b = e.target.closest('[data-i]'); if (!b) return; await api('widgets', { action: 'place', place: found[+b.dataset.i] }); show(); };
}
async function show() {
  const w = await api('widgets/weather').catch(e => ({ error: e.message }));
  if (!w.place) return pick();
  if (w.error && w.now == null) { $('#m').innerHTML = `<h1>${esc(w.place)}</h1><p class="muted">${esc(w.error)}</p><button class="btn" id="again" style="margin-top:12px">Try again</button> <button class="btn ghost" id="other">Other town</button>`; $('#again').onclick = show; $('#other').onclick = () => pick(); return; }
  const [i, t] = KIND(w.code), u = w.unit === 'f' ? '°F' : '°C';
  $('#m').innerHTML = `<div class="row" style="display:flex;align-items:center;gap:10px"><h1 style="flex:1">${esc(w.place)}</h1><button class="btn small" id="unit">${w.unit === 'f' ? 'Use °C' : 'Use °F'}</button><button class="btn small" id="other">Other town</button></div>
    <div class="now ${SKY(w.code, w.day)}"><span class="i" aria-hidden="true">${w.day === false && w.code <= 2 ? '🌙' : i}</span><span><span class="t">${w.now}°</span><br><span class="w">${esc(w.text || t)}</span><br><span>High ${w.high}${u} · Low ${w.low}${u}</span></span></div>
    <div class="days">${(w.days || []).map(d => { const [di, dt] = KIND(d.code); return `<div class="d"><b>${day(d.day)}</b><div class="i" aria-hidden="true">${di}</div><span>${d.high}° / <span class="muted">${d.low}°</span></span><br><small class="muted">${dt}</small></div>`; }).join('')}</div>
    <p class="muted small" style="margin-top:22px">${w.old ? 'Couldn’t update: this is the last forecast. ' : ''}Forecast from Open-Meteo. Updated ${new Date(w.at * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}.</p>`;
  $('#other').onclick = () => pick();
  $('#unit').onclick = async () => { await api('widgets', { action: 'unit', unit: w.unit === 'f' ? 'c' : 'f' }); show(); };
}
await show();
setInterval(() => { if (!$('#q')) show(); }, 15 * 60000);
host({ type: 'ready', title: 'Weather' });
