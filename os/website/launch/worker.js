// doodleos.kvchub.com: the site's own files, plus two things plain file hosting can't do.
//
// 1. Videos in parts. Safari and iPhones only play a video when the server can send any part of it (a Range request),
//    and the file hosting always sends the whole file. So every video is also stored in pieces (/_v/<path>/0, 1, …),
//    and a request for a part gets the piece it starts in. Each answer is small, so this stays cheap.
// 2. The 2.0 launch. Files under /_launch/ can't be opened before LAUNCH. From then on, /_launch/<path> answers for
//    <path>: the new pages, downloads and the film are already online and switch over at the same second.
//    /_early/ works the same for an earlier moment (EARLY: the teaser's premiere); /_launch/ wins once both are open.
// 3. From LAUNCH on, the old addresses of parts that are now websites of their own lead there (the staged _redirects file;
//    once the site is settled, Cloudflare reads that file itself).
import VIDEOS from './videos.json';
import MOVED from './moved.json';

const LAUNCH = Date.parse('2026-12-23T21:00:00Z');   // Thursday 24 December 2026, 00:00 in UTC+3
const EARLY = Date.parse('2026-12-15T21:00:00Z');    // Wednesday 16 December 2026, 00:00 in UTC+3: the teaser
const GATES = [['/_launch', LAUNCH], ['/_early', EARLY]];   // the later one first
const PIECE = 6 * 1024 * 1024;

const notFound = (env, request) => env.ASSETS.fetch(new Request(new URL('/404.html', request.url))).then(r =>
  r.ok ? new Response(r.body, { status: 404, headers: r.headers }) : new Response('Not found', { status: 404 }));

async function video(request, env, path, info) {
  const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get('Range') || '');
  if (!range) return env.ASSETS.fetch(new Request(new URL(path, request.url), request));
  let start = range[1] === '' ? info.size - Number(range[2]) : Number(range[1]);
  let end = range[1] === '' || range[2] === '' ? info.size - 1 : Math.min(Number(range[2]), info.size - 1);
  if (!(start >= 0 && start < info.size && end >= start)) {
    return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${info.size}` } });
  }
  const i = Math.floor(start / PIECE);
  end = Math.min(end, (i + 1) * PIECE - 1);                 // one piece per answer; players ask again for the rest
  const piece = await env.ASSETS.fetch(new Request(new URL(`${info.pieces}/${i}`, request.url)));
  if (!piece.ok) return notFound(env, request);
  const bytes = (await piece.arrayBuffer()).slice(start - i * PIECE, end - i * PIECE + 1);
  const headers = new Headers(piece.headers);
  headers.set('Content-Type', 'video/mp4');
  headers.set('Content-Range', `bytes ${start}-${end}/${info.size}`);
  headers.set('Accept-Ranges', 'bytes');
  headers.set('Cache-Control', 'public, max-age=3600');
  headers.delete('ETag');
  return new Response(request.method === 'HEAD' ? null : bytes, { status: 206, headers });
}

function moved(url) {
  for (const [from, to] of MOVED) {
    const all = from.endsWith('/*') ? from.slice(0, -1) : '';
    if (all ? url.pathname.startsWith(all) : url.pathname === from) return to.replace(':splat', () => url.pathname.slice(all.length)) + url.search;
  }
  return '';
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = decodeURIComponent(url.pathname);
    const now = Date.now();
    for (const [gate, at] of GATES) {
      if (now < at && (path.startsWith(gate + '/') || path.startsWith('/_v' + gate + '/'))) return notFound(env, request);
    }
    const there = now >= LAUNCH && moved(url);
    if (there) return new Response(null, { status: 302, headers: { Location: there } });
    if (!GATES.some(([gate]) => path.startsWith(gate + '/'))) {
      for (const [gate, at] of GATES) {
        if (now < at) continue;
        const staged = gate + path;
        if (VIDEOS[staged]) return video(request, env, staged, VIDEOS[staged]);
        const res = await env.ASSETS.fetch(new Request(new URL(staged + url.search, url), request));
        if (res.status === 200 || res.status === 304) return res;
        if (res.status >= 300 && res.status < 400) {
          const loc = res.headers.get('Location') || '';
          if (loc) {
            const headers = new Headers(res.headers);
            const cleanLoc = loc.startsWith(gate + '/') ? loc.slice(gate.length) : loc.replace(url.origin + gate + '/', url.origin + '/');
            headers.set('Location', cleanLoc);
            return new Response(null, { status: res.status, headers });
          }
        }
      }
    }
    if (VIDEOS[path]) return video(request, env, path, VIDEOS[path]);
    return env.ASSETS.fetch(request);
  },
};
