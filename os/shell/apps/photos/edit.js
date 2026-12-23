// The small edits: light, contrast, colour, warmth, black and white, turning, straightening and cutting off the edges.
// The same function draws the preview and, with the whole picture, what's saved.
export const FRESH = () => ({ light: 0, contrast: 0, color: 0, warm: 0, bw: false, turn: 0, flip: false, tilt: 0, crop: [0, 0, 1, 1] });
export const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// Turned, mirrored and straightened (a little larger, so that no empty corners show)
export function shape(img, e, most) {
  const W = img.naturalWidth || img.width, H = img.naturalHeight || img.height, side = e.turn % 2, w0 = side ? H : W, h0 = side ? W : H, k = Math.min(1, most / Math.max(w0, h0));
  const w = Math.max(1, Math.round(w0 * k)), h = Math.max(1, Math.round(h0 * k)), c = document.createElement('canvas'), a = e.tilt * Math.PI / 180; c.width = w; c.height = h;
  const g = c.getContext('2d', { willReadFrequently: true }), z = Math.abs(Math.cos(a)) + Math.abs(Math.sin(a)) * Math.max(w / h, h / w);
  g.imageSmoothingQuality = 'high'; g.translate(w / 2, h / 2); g.rotate(a); g.scale(z * (e.flip ? -1 : 1), z); g.rotate(e.turn * Math.PI / 2); g.drawImage(img, -W * k / 2, -H * k / 2, W * k, H * k);
  return c;
}
export function colors(c, e) {
  if (!e.light && !e.contrast && !e.color && !e.warm && !e.bw) return c;
  const g = c.getContext('2d', { willReadFrequently: true }), T = new Uint8ClampedArray(256), gamma = Math.pow(2, -e.light / 70), k = e.contrast / 100, s = e.bw ? 0 : 1 + e.color / 100, wr = 1 + e.warm / 500, wb = 1 - e.warm / 420;
  for (let i = 0; i < 256; i++) { let x = Math.pow(i / 255, gamma); x = k >= 0 ? x + k * (x * x * (3 - 2 * x) - x) * 1.4 : .5 + (x - .5) * (1 + k * .6); T[i] = x * 255; }
  for (let y = 0; y < c.height; y += 512) {                                  // in strips: a whole big picture at once takes too much memory
    const h = Math.min(512, c.height - y), d = g.getImageData(0, y, c.width, h), p = d.data;
    for (let i = 0; i < p.length; i += 4) { const r = T[p[i]] * wr, v = T[p[i + 1]], b = T[p[i + 2]] * wb, l = .299 * r + .587 * v + .114 * b; p[i] = l + (r - l) * s; p[i + 1] = l + (v - l) * s; p[i + 2] = l + (b - l) * s; }
    g.putImageData(d, 0, y);
  }
  return c;
}
export function cut(c, [x, y, w, h]) {
  if (x <= 0 && y <= 0 && w >= 1 && h >= 1) return c;
  const o = document.createElement('canvas'), W = Math.max(1, Math.round(w * c.width)), H = Math.max(1, Math.round(h * c.height)); o.width = W; o.height = H;
  o.getContext('2d').drawImage(c, Math.round(x * c.width), Math.round(y * c.height), W, H, 0, 0, W, H); return o;
}
export const whole = (img, e, most = 12000) => colors(cut(shape(img, e, most), e.crop), e);

// "Auto": the darkest and lightest parts become dark and light, dull colours a little stronger
export function auto(img) {
  const c = shape(img, FRESH(), 300), p = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, L = new Uint32Array(256); let s = 0, n = p.length / 4;
  for (let i = 0; i < p.length; i += 4) { L[Math.round(.299 * p[i] + .587 * p[i + 1] + .114 * p[i + 2])]++; s += Math.max(p[i], p[i + 1], p[i + 2]) - Math.min(p[i], p[i + 1], p[i + 2]); }
  const at = f => { let t = 0; for (let i = 0; i < 256; i++) if ((t += L[i]) >= f * n) return i; return 255; }, mid = at(.5) / 255, span = (at(.98) - at(.02)) / 255, dull = s / n / 255, lim = (x, a, b) => Math.round(Math.max(a, Math.min(b, x)));
  return { light: lim(Math.log2(Math.log(.47) / Math.log(Math.max(.05, Math.min(.95, mid)))) * -45, -30, 45), contrast: lim((.92 - span) * 90, 0, 40), color: lim((.3 - dull) * 70, 0, 22) };
}
