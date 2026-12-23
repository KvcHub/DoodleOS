// Notes: plain text notes and to-do lists, kept on this computer (~/.local/share/doodle/notes.json).
import { $, api, esc, followLook, host } from '../../ui/kit.js';
followLook();
let all = [], cur = null, timer = null;
const title = n => (n.text.trim().split('\n')[0] || 'New note').slice(0, 80);
const when = t => { const d = new Date(t * 1000), now = new Date(); return d.toDateString() === now.toDateString() ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : d.toLocaleDateString([], { month: 'short', day: 'numeric' }); };
function list() {
  const q = $('#q').value.trim().toLowerCase(), l = all.filter(n => !q || n.text.toLowerCase().includes(q));
  $('#list').innerHTML = l.map(n => `<button class="n ${cur?.id === n.id ? 'on' : ''}" data-id="${n.id}" role="listitem"><b>${n.pinned ? '📌 ' : ''}${esc(title(n))}</b><small>${when(n.at)} · ${esc(n.text.split('\n').slice(1).join(' ').slice(0, 60))}</small></button>`).join('') || `<p class="muted small" style="padding:10px">${q ? 'Nothing found.' : 'No notes yet.'}</p>`;
}
function open(n) {
  cur = n;
  $('#main').innerHTML = `<div class="bar"><span class="muted small grow" id="st">${n.id ? 'Saved' : ''}</span><button class="btn small" id="pin">${n.pinned ? 'Unpin' : 'Pin'}</button><button class="btn small" id="todo" title="Add a to-do line">☐ To-do</button><button class="btn small" id="del">Delete</button></div><textarea id="t" aria-label="Note" placeholder="Write here. The first line is the title."></textarea>`;
  $('#t').value = n.text; $('#t').focus();
  $('#t').oninput = () => { $('#st').textContent = 'Saving…'; clearTimeout(timer); timer = setTimeout(save, 500); };
  $('#t').onclick = e => { // click a ☐ or ☑ at the start of a line to tick it
    const t = e.target, at = t.selectionStart, s = t.value, ls = s.lastIndexOf('\n', at - 1) + 1;
    if (at - ls <= 1 && /^[☐☑]/.test(s.slice(ls))) { t.value = s.slice(0, ls) + (s[ls] === '☐' ? '☑' : '☐') + s.slice(ls + 1); t.selectionStart = t.selectionEnd = at; t.oninput(); }
  };
  $('#pin').onclick = async () => { cur.pinned = !cur.pinned; await save(); open(cur); };
  $('#todo').onclick = () => { const t = $('#t'); t.value += (t.value && !t.value.endsWith('\n') ? '\n' : '') + '☐ '; t.focus(); t.oninput(); };
  $('#del').onclick = async () => { if (!cur.id || confirm('Delete this note?')) { if (cur.id) all = (await api('notes', { action: 'delete', id: cur.id })).notes; cur = null; $('#main').innerHTML = '<div class="empty">Note deleted.</div>'; list(); } };
  list();
}
async function save() {
  clearTimeout(timer);
  if (!cur || (!cur.id && !$('#t').value.trim())) return;
  cur.text = $('#t').value;
  const r = await api('notes', { action: 'save', id: cur.id, text: cur.text, pinned: cur.pinned });
  all = r.notes; cur = all.find(n => n.id === r.id) || cur; if ($('#st')) $('#st').textContent = 'Saved'; list();
}
$('#new').onclick = async () => { await save(); open({ id: null, text: '', pinned: false, at: Date.now() / 1000 }); };
$('#q').oninput = list;
$('#list').onclick = async e => { const b = e.target.closest('[data-id]'); if (!b) return; await save(); open(all.find(n => n.id === b.dataset.id)); };
addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 'n') { e.preventDefault(); $('#new').click(); } if ((e.ctrlKey || e.metaKey) && e.key === 'f') { e.preventDefault(); $('#q').focus(); } });
addEventListener('blur', save); addEventListener('beforeunload', save);
all = (await api('notes')).notes; list(); if (all[0]) open(all[0]);
host({ type: 'ready', title: 'Notes' });
