// Writes the website's privacy page from the text in app.js, so there is only one:   node privacy.mjs
import { readFileSync, writeFileSync } from 'node:fs';
const js = readFileSync(new URL('app.js', import.meta.url), 'utf8'), page = new URL('../../website/public/phone-connect-privacy.html', import.meta.url);
const parts = new Function(js.match(/const PRIVACY = \[[\s\S]*?\n\];/)[0] + 'return PRIVACY')(), esc = s => s.replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`);
const text = parts.map(([t, x]) => `  <h2>${esc(t)}</h2>\n${x.split('\n\n').map((p, _i, l) => `  <p${l.length > 1 ? ' class="mt10"' : ''}>${esc(p)}</p>`).join('\n')}`).join('\n\n');
const old = readFileSync(page, 'utf8'), a = old.indexOf('  <h2>'), b = old.indexOf('  <h2>Contact</h2>');
if (a < 0 || b < a) throw new Error('the page looks different');
writeFileSync(page, old.slice(0, a) + text + '\n\n' + old.slice(b));
