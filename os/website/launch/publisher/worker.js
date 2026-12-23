// The launch on GitHub, by itself, at the moment: every 5 minutes on 23 and 24 December (UTC); from 21:00 on the 23rd (00:00 on
// 24 December in UTC+3) it
//   1. moves main to the source staged at refs/staging/2.0 (only forward: if main moved on, it stops and says so)
//   2. publishes the hidden draft release v2.0, on that commit, as the newest release
// Once both are done it does nothing any more, so later runs (and next year's) change nothing.
// The token (Contents: read and write on this one repository) is the secret GITHUB_TOKEN; it's only sent to api.github.com.
// Then it switches the four sites to plain files (3. below), keeps the notary awake, and serves a status page (4.).
// 5. It also makes KvcHub/DoodleOS-Apps public (approved App Store files live there), with the secret APPS_TOKEN.
// DRY=1 (in wrangler dev) only says what it would do. NOW=… (ISO time) pretends it's that moment, for tests.

const REPO = 'KvcHub/DoodleOS';
const TAG = 'v2.0';
const STAGE = 'staging/2.0';
const LAUNCH = Date.parse('2026-12-23T21:00:00Z');

const gh = (env, method, path, body) => ghAt(env, REPO, method, path, body);
// KvcHub/DoodleOS-Apps has its own token (APPS_TOKEN: Administration on that repo only); GITHUB_TOKEN is the fallback
async function ghAt(env, repo, method, path, body) {
  const token = repo === APPS && env.APPS_TOKEN ? env.APPS_TOKEN : env.GITHUB_TOKEN;
  const r = await fetch('https://api.github.com/repos/' + repo + path, {
    method,
    headers: {
      authorization: 'Bearer ' + token, accept: 'application/vnd.github+json',
      'x-github-api-version': '2022-11-28', 'user-agent': 'doodleos-launch',
      ...(body ? { 'content-type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  return { status: r.status, data };
}

export async function launch(env, now) {
  const say = [];
  const dry = env.DRY === '1';
  if (now < LAUNCH) return ['not yet: ' + new Date(now).toISOString()];
  if (!env.GITHUB_TOKEN) return ['no GITHUB_TOKEN secret'];

  const list = await gh(env, 'GET', '/releases?per_page=100');
  if (list.status !== 200) return ['GitHub answered ' + list.status + ' for the releases'];
  const rel = list.data.find((r) => r.tag_name === TAG);
  if (!rel) return ['there is no release ' + TAG + ': nothing was staged'];
  if (!rel.draft) return [TAG + ' is already public: nothing to do'];

  // 1. the source
  let target = 'main';
  const st = await gh(env, 'GET', '/git/ref/' + STAGE);
  if (st.status === 200) {
    const sha = st.data.object.sha;
    target = sha;
    const main = await gh(env, 'GET', '/git/ref/heads/main');
    if (main.status !== 200) return ['GitHub answered ' + main.status + ' for main'];
    if (main.data.object.sha === sha) {
      say.push('main is already at ' + sha.slice(0, 7));
    } else if (dry) {
      say.push('would move main from ' + main.data.object.sha.slice(0, 7) + ' to ' + sha.slice(0, 7));
    } else {
      const ff = await gh(env, 'PATCH', '/git/refs/heads/main', { sha, force: false });
      if (ff.status !== 200) {
        // main moved after staging: publish the release anyway (on the staged commit), so the downloads are there
        say.push('could not move main (' + ff.status + ': ' + (ff.data && ff.data.message) + '); stage the source again');
      } else say.push('main moved to ' + sha.slice(0, 7));
    }
  } else say.push('no ' + STAGE + ' (' + st.status + '): the source stays as it is');

  // 2. the release
  if (dry) {
    say.push('would publish ' + TAG + ' on ' + (target === 'main' ? 'main' : target.slice(0, 7)) + ' with ' + rel.assets.length + ' files: ' +
      rel.assets.map((a) => a.name).join(', '));
    return say;
  }
  const pub = await gh(env, 'PATCH', '/releases/' + rel.id, { draft: false, make_latest: 'true', target_commitish: target });
  if (pub.status !== 200) return [...say, 'could not publish ' + TAG + ' (' + pub.status + '): it tries again next minute'];
  say.push('published ' + pub.data.html_url);
  if (target !== 'main') {
    const del = await gh(env, 'DELETE', '/git/refs/' + STAGE);
    say.push(del.status === 204 ? 'removed ' + STAGE : 'left ' + STAGE + ' (' + del.status + ')');
  }
  return say;
}

// 5. The App Store's files: private until the moment, then public, so every DoodleOS computer can download approved apps
const APPS = 'KvcHub/DoodleOS-Apps';
export async function apps(env, now) {
  if (now < LAUNCH) return 'not yet';
  if (!env.APPS_TOKEN && !env.GITHUB_TOKEN) return 'no APPS_TOKEN secret';
  const r = await ghAt(env, APPS, 'GET', '');
  if (r.status !== 200) return 'GitHub answered ' + r.status + ' for ' + APPS;
  if (!r.data.private) return APPS + ' is public';
  if (env.DRY === '1') return 'would make ' + APPS + ' public';
  const p = await ghAt(env, APPS, 'PATCH', '', { private: false });
  return p.status === 200 ? 'made ' + APPS + ' public' : 'could not make ' + APPS + ' public (' + p.status + '): it tries again in 5 minutes';
}

// 6. The downtime page (website/launch/downtime) goes at the moment, in case nobody ended it. It already passes everybody
// through from then on by itself; deleting it means visits no longer count as Worker runs.
export async function undown(env, now) {
  if (now < LAUNCH) return 'not yet';
  if (now > LAUNCH + 864e5) return 'done';
  if (!env.CF_TOKEN) return 'no CF_TOKEN secret';
  if (env.DRY === '1') return 'would delete doodleos-down';
  const r = await cf(env, 'DELETE', '/workers/scripts/doodleos-down?force=true');
  return r.status === 200 ? 'downtime page deleted' : r.status === 404 ? 'no downtime page' : 'Cloudflare answered ' + r.status + ' (the page steps aside by itself)';
}

// 3. The sites, from 21:01 UTC: until then every request for something that changes at the moment runs the sites' Worker,
// and the free plan allows 100,000 Worker runs a day. settle.sh upload left a plain 2.0 version of each site on
// Cloudflare (not live) and put the ids in the secret SETTLE: {"worker": {"from": live when staged, "to": plain}}.
// A site is only switched while it still runs the staged version, so a later change by hand (settle.sh pause) stays.
// The token (CF_TOKEN: Account · Workers Scripts · Edit) is only sent to api.cloudflare.com.
async function cf(env, method, path, body) {
  const r = await fetch('https://api.cloudflare.com/client/v4/accounts/' + env.CF_ACCOUNT + path, {
    method,
    headers: { authorization: 'Bearer ' + env.CF_TOKEN, ...(body ? { 'content-type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await r.json(); } catch { /* not JSON */ }
  return { status: r.status, data };
}

export async function settle(env, now) {
  if (now < LAUNCH + 60 * 1000) return ['sites: not yet'];
  if (!env.SETTLE || !env.CF_TOKEN || !env.CF_ACCOUNT) return ['sites: no SETTLE, CF_TOKEN or CF_ACCOUNT (settle.sh upload)'];
  const say = [];
  for (const [name, { from, to }] of Object.entries(JSON.parse(env.SETTLE))) {
    const d = await cf(env, 'GET', '/workers/scripts/' + name + '/deployments');
    const live = d.data && d.data.result && d.data.result.deployments && d.data.result.deployments[0];
    const ids = live ? live.versions.map((v) => v.version_id) : [];
    if (d.status !== 200) { say.push(name + ': Cloudflare answered ' + d.status + ', tries again'); continue; }
    if (ids.length === 1 && ids[0] === to) { say.push(name + ': settled'); continue; }
    if (!(ids.length === 1 && ids[0] === from)) { say.push(name + ': changed since staging (' + ids.join(',') + '), left as it is'); continue; }
    if (env.DRY === '1') { say.push(name + ': would switch ' + from.slice(0, 8) + ' → ' + to.slice(0, 8)); continue; }
    const p = await cf(env, 'POST', '/workers/scripts/' + name + '/deployments', {
      strategy: 'percentage', versions: [{ version_id: to, percentage: 100 }], annotations: { 'workers/message': 'DoodleOS 2.0: plain files' },
    });
    say.push(name + (p.status === 200 ? ': switched to ' + to.slice(0, 8) : ': Cloudflare answered ' + p.status + ' (' +
      JSON.stringify(p.data && p.data.errors) + '), tries again'));
  }
  return say;
}

// 4. The status page for launch night: /s/<STATUS_KEY> (the address is in ~/.config/doodleos-launch/status-url).
// Everything checked from here, green or red; the checks that depend on the moment are grey until then.
const NOTARY = 'https://doodle-notary.onrender.com/health';
async function probe(url, opts = {}) {
  try {
    const r = await fetch(url, { redirect: 'follow', signal: AbortSignal.timeout(opts.wait || 15000), headers: { 'user-agent': 'doodleos-launch' } });
    return { status: r.status, text: opts.head ? '' : await r.text() };
  } catch (e) { return { status: 0, text: String(e) }; }
}
async function checks(env, now) {
  const after = now >= LAUNCH;
  const ok = (name, good, note, launchOnly = true) => ({ name, state: good ? 'ok' : (launchOnly && !after ? 'wait' : 'bad'), note });
  const own = ['phone', 'academy', 'guides', 'blog', 'help', 'drop'];
  const [home, og, help, press, dev, sw, pk, rel, sha, notary, cloud, app, ...parts] = await Promise.all([
    probe('https://doodleos.kvchub.com/'), probe('https://doodleos.kvchub.com/img/og-2.0.jpg', { head: true }),
    probe('https://doodleos.kvchub.com/help', { head: true }), probe('https://doodleos.kvchub.com/press', { head: true }),
    probe('https://doodleos-dev.kvchub.com/', { head: true }), probe('https://doodleos-switch.kvchub.com/'),
    probe('https://doodleos-updates.kvchub.com/dists/doodleos/main/binary-amd64/Packages'),
    gh(env, 'GET', '/releases/latest'), probe('https://github.com/' + REPO + '/releases/download/' + TAG + '/doodleos-2.0-amd64.iso.sha256'),
    probe(NOTARY, { wait: 60000 }), probe('https://doodleos-cloud.kvchub.com/', { head: true }),
    probe('https://itunes.apple.com/lookup?bundleId=kvchub.doodleos.connect&country=us'),
    ...own.map((n) => probe('https://doodleos-' + n + '.kvchub.com/')),
  ]);
  let appUrl = '';
  try { const a = JSON.parse(app.text); if (a.resultCount > 0) appUrl = a.results[0].trackViewUrl; } catch { /* not yet */ }
  const list = [
    ok('Main site shows 2.0', home.status === 200 && home.text.includes('doodleos-2.0-amd64'), 'doodleos.kvchub.com'),
    ok('2.0 share picture', og.status === 200, '/img/og-2.0.jpg'),
    ok('Help and press pages', help.status === 200 && press.status === 200, '/help, /press'),
    ...own.map((n, i) => ok('Website: ' + n, parts[i].status === 200 && !parts[i].text.includes('<h1>Opens December 24</h1>'), 'doodleos-' + n + '.kvchub.com')),
    ok('Developer site', dev.status === 200, 'doodleos-dev.kvchub.com', false),
    ok('SwitchToDoodleOS downloads', sw.status === 200 && sw.text.includes('/dl/SwitchToDoodleOS'), 'doodleos-switch.kvchub.com'),
    ok('The 2.0 update', pk.status === 200 && /Package: doodleos-desktop\nVersion: 2\.0/.test(pk.text), 'doodleos-updates.kvchub.com'),
    ok('GitHub release v2.0 is the newest', rel.status === 200 && rel.data && rel.data.tag_name === TAG, 'github.com/' + REPO + '/releases'),
    ok('ISO checksum downloads', sha.status === 200 && /^[0-9a-f]{64}/.test(sha.text), 'doodleos-2.0-amd64.iso.sha256'),
    ok('Doodle Signature notary', notary.status === 200 && notary.text.includes('"ok": true'), 'kept awake every 5 minutes', false),
    ok('DoodleOS cloud', cloud.status === 200, 'doodleos-cloud.kvchub.com', false),
    { name: 'iPhone app on the App Store', state: appUrl ? 'ok' : 'wait', note: appUrl || 'not public yet' },
  ];
  if (env.APPS_TOKEN || env.GITHUB_TOKEN) {
    const a = await ghAt(env, APPS, 'GET', '');
    list.push(ok('App Store files are public', a.status === 200 && a.data && a.data.private === false, 'github.com/' + APPS));
  }
  if (env.SETTLE && env.CF_TOKEN) {
    for (const [name, { from, to }] of Object.entries(JSON.parse(env.SETTLE))) {
      const d = await cf(env, 'GET', '/workers/scripts/' + name + '/deployments');
      const v = d.data && d.data.result && d.data.result.deployments && d.data.result.deployments[0];
      const live = v ? v.versions.map((x) => x.version_id) : [];
      const settled = live.length === 1 && (live[0] === to || (after && from && live[0] !== from));
      list.push(ok(name + ': plain files', settled, live.length === 1 && live[0] === to ? 'no Worker limit' : (settled ? 'updated after launch' : 'still through the Worker')));
    }
  }
  return list;
}
function page(list, now) {
  const dot = { ok: '#3c9a4a', bad: '#c8402c', wait: '#a8a28a' }, word = { ok: 'OK', bad: 'Problem', wait: 'Waiting' };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const bad = list.filter((c) => c.state === 'bad').length, wait = list.filter((c) => c.state === 'wait').length;
  const head = bad ? bad + ' need a look' : wait ? (now < LAUNCH ? 'Waiting for 21:00 UTC' : wait + ' still waiting') : 'Everything is live';
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="60"><meta name="robots" content="noindex"><title>DoodleOS 2.0 · launch status</title><style>
body{margin:0;background:#F2F1E6;color:#403A1B;font:16px/1.4 system-ui,sans-serif}main{max-width:640px;margin:0 auto;padding:28px 16px}
h1{font-size:28px;margin:0 0 4px}p.s{margin:0 0 20px;color:#6b6440}.c{display:flex;gap:12px;align-items:center;background:#fffdf2;border-radius:14px;padding:12px 14px;margin:8px 0}
.d{width:14px;height:14px;border-radius:50%;flex:none}.c b{display:block}.c small{color:#6b6440;word-break:break-all}.c i{margin-left:auto;font-style:normal;font-weight:600;font-size:14px}
</style></head><body><main><h1>${esc(head)}</h1><p class="s">Checked ${new Date(now).toISOString().slice(11, 16)} UTC · updates every minute</p>
${list.map((c) => `<div class="c"><span class="d" style="background:${dot[c.state]}"></span><span><b>${esc(c.name)}</b><small>${esc(c.note)}</small></span><i>${word[c.state]}</i></div>`).join('')}
</main></body></html>`;
}

export default {
  async scheduled(event, env, ctx) {
    const now = env.NOW ? Date.parse(env.NOW) : event.scheduledTime;
    ctx.waitUntil((async () => {
      try { console.log('launch: ' + (await launch(env, now)).join('; ')); } catch (e) { console.log('launch failed: ' + e); }
      try { console.log('downtime: ' + await undown(env, now)); } catch (e) { console.log('downtime failed: ' + e); }
      try { console.log('sites: ' + (await settle(env, now)).join('; ')); } catch (e) { console.log('sites failed: ' + e); }
      try { console.log('apps: ' + await apps(env, now)); } catch (e) { console.log('apps failed: ' + e); }
      const n = await probe(NOTARY, { wait: 60000 });                   // keeps the notary on Render's free plan awake
      console.log('notary: ' + n.status);
    })());
  },
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!env.STATUS_KEY || url.pathname !== '/s/' + env.STATUS_KEY) return new Response('Not found', { status: 404 });
    const now = env.NOW ? Date.parse(env.NOW) : Date.now();
    return new Response(page(await checks(env, now), now), { headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' } });
  },
};
