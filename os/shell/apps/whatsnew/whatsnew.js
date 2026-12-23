// What's new: opens once after an update that brought something.
import { $, api, ic, esc, followLook, host } from '../../ui/kit.js';
followLook();
const r = await api('whatsnew');
$('#v').textContent = r.version || '·';
$('#l').innerHTML = r.news.map((n, i) => `<div class="n"><span class="sq">${ic(n.icon)}</span><h3>${esc(n.title)}</h3><p>${esc(n.text)}</p><button class="btn" data-i="${i}">Try it</button></div>`).join('') || '<p class="muted">Small repairs, nothing new to learn.</p>';
$('#l').onclick = e => { const b = e.target.closest('button'); if (!b) return; const g = r.news[+b.dataset.i].go; (g.shell ? api('shell', { cmd: g.shell }) : api('act', { act: g.app ? { type: 'app', name: g.app.replace('doodle-', ''), page: '' } : { type: 'settings', pane: g.pane } })).catch(() => {}); };
$('#ok').onclick = () => host({ type: 'close' });
api('whatsnew/seen', {}).catch(() => {});
host({ type: 'ready', title: 'What’s New' });
