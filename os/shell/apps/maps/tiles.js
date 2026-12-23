// Reads a vector tile (MVT) and turns it into ready-made paths, one per kind of thing, so that drawing the map again is quick.
const utf = new TextDecoder();
class Pbf {
  constructor(b, p = 0, e = b.length) { this.b = b; this.p = p; this.e = e; }
  int() { let r = 0, s = 1, c; do { c = this.b[this.p++]; r += (c & 127) * s; s *= 128; } while (c & 128); return r; }
  sub() { const n = this.int(), q = new Pbf(this.b, this.p, this.p + n); this.p += n; return q; }
  str() { const n = this.int(), s = utf.decode(this.b.subarray(this.p, this.p + n)); this.p += n; return s; }
  skip(t) { if (t === 0) this.int(); else if (t === 1) this.p += 8; else if (t === 2) { const n = this.int(); this.p += n; } else this.p += 4; }
}
const value = q => { let v; while (q.p < q.e) { const t = q.int(), f = t >> 3; if (f === 1) v = q.str(); else if (f === 2) { v = new DataView(q.b.buffer, q.b.byteOffset + q.p, 4).getFloat32(0, true); q.p += 4; } else if (f === 3) { v = new DataView(q.b.buffer, q.b.byteOffset + q.p, 8).getFloat64(0, true); q.p += 8; } else if (f === 4 || f === 5) v = q.int(); else if (f === 6) { const n = q.int(); v = n % 2 ? -(n + 1) / 2 : n / 2; } else if (f === 7) v = !!q.int(); else q.skip(t & 7); } return v; };

function layer(q) {
  const l = { name: '', extent: 4096, keys: [], values: [], f: [] };
  while (q.p < q.e) { const t = q.int(), f = t >> 3; if (f === 1) l.name = q.str(); else if (f === 2) l.f.push(q.sub()); else if (f === 3) l.keys.push(q.str()); else if (f === 4) l.values.push(value(q.sub())); else if (f === 5) l.extent = q.int(); else q.skip(t & 7); }
  return l;
}
function* features(l) {
  for (const q of l.f) { const o = { type: 0, p: {}, g: null }; while (q.p < q.e) { const t = q.int(), f = t >> 3; if (f === 2) { const s = q.sub(); while (s.p < s.e) { const k = l.keys[s.int()]; o.p[k] = l.values[s.int()]; } } else if (f === 3) o.type = q.int(); else if (f === 4) o.g = q.sub(); else q.skip(t & 7); } yield o; }
}
/** Calls move/line/close with the points of a geometry, in parts of the tile (0 … 1). */
function walk(g, n, move, line, close) {
  let x = 0, y = 0; while (g.p < g.e) { const c = g.int(), id = c & 7, k = c >> 3; if (id === 7) { close?.(); continue; } for (let i = 0; i < k; i++) { let a = g.int(), b = g.int(); x += a % 2 ? -(a + 1) / 2 : a / 2; y += b % 2 ? -(b + 1) / 2 : b / 2; (id === 1 ? move : line)(x / n, y / n); } }
}
// which green, which grey
const GREEN = new Set(['park', 'forest', 'wood', 'nature_reserve', 'national_park', 'protected_area', 'grass', 'grassland', 'meadow', 'garden', 'golf_course', 'scrub', 'cemetery', 'allotments', 'village_green', 'recreation_ground', 'playground', 'dog_park', 'orchard', 'zoo']);
const LAND = { farmland: 'field', barren: 'sand', glacier: 'ice', beach: 'sand', sand: 'sand', hospital: 'care', school: 'learn', university: 'learn', college: 'learn', kindergarten: 'learn', industrial: 'work', railway: 'work', military: 'work', aerodrome: 'work', pedestrian: 'walk', pier: 'walk', runway: 'runway', taxiway: 'runway', pitch: 'pitch', stadium: 'pitch', track: 'pitch', urban_area: 'town', residential: 'town' };
const ROAD = { highway: 'highway', major_road: 'major', medium_road: 'major', minor_road: 'minor', path: 'path', rail: 'rail', ferry: 'ferry', other: 'path', aerialway: 'rail' };

export function decode(buf) {
  const q = new Pbf(new Uint8Array(buf)), out = { paths: {}, labels: [], roads: [] };
  const path = k => out.paths[k] ||= new Path2D();
  while (q.p < q.e) {
    const t = q.int(); if (t >> 3 !== 3) { q.skip(t & 7); continue; }
    const l = layer(q.sub()), n = l.extent;
    for (const f of features(l)) {
      const p = f.p, kind = p.kind || ''; let k = null;
      if (l.name === 'earth' && f.type === 3) k = 'earth'; else if (l.name === 'water') k = f.type === 3 ? 'water' : f.type === 2 ? (kind === 'river' || kind === 'canal' ? 'river' : 'stream') : null;
      else if ((l.name === 'landuse' || l.name === 'landcover') && f.type === 3) k = GREEN.has(kind) ? 'green' : LAND[kind] || null; else if (l.name === 'buildings' && f.type === 3) k = 'house';
      else if (l.name === 'boundaries' && f.type === 2) k = kind === 'country' ? 'border' : kind === 'region' ? 'border2' : null; else if (l.name === 'roads' && f.type === 2) { k = ROAD[kind] || (kind === 'aeroway' ? 'minor' : 'path'); if (p.is_tunnel && k !== 'rail' && k !== 'path' && k !== 'ferry') k = 'tunnel'; }
      if (f.type === 1) {
        const name = p.name; if (!name || !(l.name === 'places' || l.name === 'pois' || l.name === 'water' || l.name === 'earth')) continue;
        walk(f.g, n, (x, y) => { if (x >= 0 && x < 1 && y >= 0 && y < 1) out.labels.push({ layer: l.name, kind, detail: p.kind_detail, name, x, y, rank: l.name === 'places' ? p.population_rank || 0 : 0, min: p.min_zoom || 0 }); }, () => {}); continue;
      }
      if (!k) continue;
      const d = path(k);
      if (k in { highway: 1, major: 1, minor: 1, path: 1 } && p.name) {
        let pts = []; const lines = []; walk(f.g, n, (x, y) => { d.moveTo(x, y); pts = [[x, y]]; lines.push(pts); }, (x, y) => { d.lineTo(x, y); pts.push([x, y]); });
        for (const s of lines) if (s.length > 1) out.roads.push({ name: p.name, ref: p.ref, k, s });
      } else walk(f.g, n, (x, y) => d.moveTo(x, y), (x, y) => d.lineTo(x, y), () => d.closePath());
    }
  }
  const O = { highway: 0, major: 1, minor: 2, path: 3 }; out.roads.sort((a, b) => O[a.k] - O[b.k]);
  return out;
}
