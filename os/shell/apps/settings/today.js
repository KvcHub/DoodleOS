// Settings › What Apps Did: who saw, heard and sent what, the last seven days.
import { $, api, on, ic, esc, fmtBytes, appIcon } from '../../ui/kit.js';
import { define } from './more.js';

let at = 0, open = null;
const K = { cam: ['camera', 'Camera'], mic: ['mic', 'Microphone'], screen: ['window', 'Your screen'] };
const name = (d, i) => i === 0 ? 'Today' : i === 1 && new Date(d + 'T12:00').getTime() > Date.now() - 2 * 864e5 ? 'Yesterday' : new Date(d + 'T12:00').toLocaleDateString([], { weekday: 'short', day: 'numeric' });
const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
const secs = l => l.reduce((n, [a, b]) => n + Math.max(1, b - a), 0);
const long = s => s < 60 ? 'under a minute' : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} hours`;
const face = a => `<span class="aico">${a.known ? appIcon({ id: a.id, icon: a.icon, name: a.name }, 30) : ic(a.id === 'doodleos' ? 'gear' : 'window')}</span>`;
const net = a => a.up || a.down ? `${fmtBytes(a.down || 0)} received, ${fmtBytes(a.up || 0)} sent` : '';

define('today', {
  title: 'What Apps Did', icon: 'search', after: 'netapps', keys: 'camera microphone screen internet data which app used today privacy report activity spy traffic megabytes',
  load: () => api('sys/today'),
  draw: (d, { row, group }) => {
    at = Math.min(at, d.days.length - 1); const day = d.days[at], seen = day.apps.filter(a => a.cam || a.mic || a.screen), sent = day.apps.filter(a => a.up || a.down).sort((a, b) => b.up + b.down - a.up - a.down), most = Math.max(1, ...sent.map(a => a.up + a.down));
    const live = d.days[0].apps.filter(a => a.now.length);
    return '<p class="muted" style="margin:-8px 4px 14px">Which apps saw you, heard you or got a picture of your screen, and how much they sent. Kept for a week, on this computer only.</p>' +
      (live.length ? `<div class="note2">${live.map(a => `<b>${esc(a.name)}</b> is using your ${a.now.map(k => K[k][1].toLowerCase().replace('your ', '')).join(' and ')} now.`).join(' ')}</div>` : '') +
      (d.days.length > 1 ? `<div class="seg" style="margin:0 0 14px">${d.days.map((x, i) => `<button data-k="td_day" data-v="${i}" aria-pressed="${i === at}">${name(x.day, i)}</button>`).join('')}</div>` : '') +
      group('Camera, microphone and screen', seen.map(a => `<div class="item">${face(a)}<span class="lbl">${esc(a.name)}${['cam', 'mic', 'screen'].filter(k => a[k]).map(k => { const l = a[k]; return `<small style="display:flex;gap:6px;align-items:center">${ic(K[k][0])} ${K[k][1]}: ${l.length > 1 ? `${l.length} times, ` : ''}${long(secs(l))}, ${a.now.includes(k) ? 'still on' : `last at ${clock(l.at(-1)[1])}`}</small>`; }).join('')}${open === a.id ? `<small>${['cam', 'mic', 'screen'].filter(k => a[k]).map(k => `<br><b>${K[k][1]}</b> ${a[k].map(([f, t]) => clock(f) === clock(t) ? clock(f) : `${clock(f)} to ${clock(t)}`).join(', ')}`).join('')}</small>` : ''}</span><button class="btn small" data-k="td_open" data-v="${esc(a.id)}">${open === a.id ? 'Less' : 'When?'}</button></div>`).join('') || row('Nobody', `No app used them ${at ? 'that day' : 'today'}`)) +
      group('Internet and network', (sent.map(a => `<div class="item">${face(a)}<span class="lbl">${esc(a.name)}<small>${net(a)}</small><span class="meter" style="display:block;height:5px;margin-top:6px" aria-hidden="true"><i style="width:${Math.max(1, Math.round(100 * (a.up + a.down) / most))}%"></i></span></span></div>`).join('') || row(d.counts ? 'Nothing yet' : 'Not counted on this computer', d.counts ? 'Counted from the moment an app goes online. The numbers are a few seconds behind.' : '')) +
        (day.system.length ? `<div class="item"><span class="aico">${ic('gear')}</span><span class="lbl">The system itself<small>${day.system.slice(0, 6).map(x => `${esc(x.name)} ${fmtBytes(x.up + x.down)}`).join(' · ')}</small></span></div>` : '')) +
      group('', row('Forget all of it', 'The list starts again from now', '<button class="btn" data-k="td_forget">Forget…</button>')) +
      '<p class="muted small" style="margin:12px 4px">What runs inside the Terminal counts as Terminal. Where an app sends things isn’t looked at. Take something away from an app: <a href="#appperms">App Permissions</a> or <a href="#netapps">Internet per App</a>.</p>';
  },
  act: ({ data, render, err }) => ({ td_day: i => { at = +i; open = null; render(true); }, td_open: id => { open = open === id ? null : id; render(true); },
    td_forget: (_v, el) => { if (!confirm('Forget what apps did this week?')) return; el.disabled = true; at = 0; api('sys/today', { action: 'forget' }).then(r => { Object.assign(data(), r); render(true); }).catch(err); } }),
});
on('using', () => location.hash === '#today' && dispatchEvent(new CustomEvent('pane-refresh')));
setInterval(() => { if (location.hash === '#today' && !document.hidden && !at) dispatchEvent(new CustomEvent('pane-refresh')); }, 15000);
