// DoodleOS 2.0 intro: its music, made right here in the browser (no sound file to download). 120 beats a minute, in C.
// Fits js/intro.js to the hundredth of a second: the pictures arrive on the beat from 3.3 s, SwitchToDoodleOS at 13.3,
// "Free. Private. Yours." at 17.3, 17.8 and 18.3, everything at once at 19.3 and the page opens at 22.8.
//   window.DOODLE_INTRO_MUSIC(rate) → Promise<AudioBuffer>, 25 seconds, stereo
'use strict';
window.DOODLE_INTRO_MUSIC = (rate = 44100) => {
  const LEN = 25, C = new OfflineAudioContext(2, Math.ceil(LEN * rate), rate);
  const B = n => 3.3 + n * .5;                                   // beat n of the song
  const hz = m => 440 * Math.pow(2, (m - 69) / 12);
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;   // the same song every time

  // the mix: everything → compressor → out; a room (reverb) and a pad bus that ducks under the kick
  const master = C.createGain(), comp = C.createDynamicsCompressor();
  comp.threshold.value = -16; comp.knee.value = 10; comp.ratio.value = 4; comp.attack.value = .004; comp.release.value = .18;
  master.connect(comp).connect(C.destination);
  master.gain.setValueAtTime(.85, 0); master.gain.setValueAtTime(.85, 23.4); master.gain.linearRampToValueAtTime(0, 24.95);
  const dry = C.createGain(); dry.connect(master);
  const room = C.createConvolver(), ir = C.createBuffer(2, Math.floor(rate * 2.6), rate);
  for (let ch = 0; ch < 2; ch++) { const d = ir.getChannelData(ch); for (let i = 0; i < d.length; i++) d[i] = (rnd() * 2 - 1) * Math.pow(1 - i / d.length, 3.2); }
  room.buffer = ir; const wet = C.createGain(); wet.gain.value = .32; room.connect(wet).connect(master);
  const pads = C.createGain(); pads.connect(dry); pads.connect(room);
  const noise = C.createBuffer(1, rate * 2, rate); { const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = rnd() * 2 - 1; }

  const pan = (x, to) => { if (!C.createStereoPanner) return to; const p = C.createStereoPanner(); p.pan.value = x; p.connect(to); return p; };
  function nz(t, dur, amp, type, f, to, f2, q = .8, rise = 0) {
    const s = C.createBufferSource(), fl = C.createBiquadFilter(), g = C.createGain();
    s.buffer = noise; s.loop = true; fl.type = type; fl.Q.value = q;
    fl.frequency.setValueAtTime(f, t - rise); if (f2) fl.frequency.exponentialRampToValueAtTime(f2, t + (rise ? 0 : dur));
    if (rise) { g.gain.setValueAtTime(.0001, t - rise); g.gain.exponentialRampToValueAtTime(amp, t); } else g.gain.setValueAtTime(amp, t);
    g.gain.exponentialRampToValueAtTime(.0001, t + dur);
    s.connect(fl).connect(g).connect(to); s.start(Math.max(0, t - rise), rnd()); s.stop(t + dur + .05);
    return g;
  }
  const kicks = [];
  function kick(t, a = .95) {
    kicks.push(t);
    const o = C.createOscillator(), g = C.createGain();
    o.frequency.setValueAtTime(170, t); o.frequency.exponentialRampToValueAtTime(44, t + .14);
    g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(a, t + .004); g.gain.exponentialRampToValueAtTime(.001, t + .45);
    o.connect(g).connect(dry); o.start(t); o.stop(t + .5);
    nz(t, .02, a * .25, 'highpass', 2500, dry);
  }
  const hat = (t, a = .055, open) => nz(t, open ? .2 : .045, a, 'highpass', 8200, pan((rnd() - .5) * .5, dry));
  function clap(t, a = .2) {
    for (let i = 0; i < 3; i++) nz(t + i * .011, .03, a, 'bandpass', 1500, dry, 0, 1.3);
    nz(t + .03, .22, a * .5, 'bandpass', 1300, room, 0, 1);
  }
  const crash = (t, a = .16) => { nz(t, 2.2, a, 'highpass', 4200, dry); nz(t, 1.4, a * .8, 'highpass', 3000, room); };
  function boom(t, a = .7, d = 1.5) {
    const o = C.createOscillator(), g = C.createGain();
    o.frequency.setValueAtTime(62, t); o.frequency.exponentialRampToValueAtTime(34, t + d);
    g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(a, t + .01); g.gain.exponentialRampToValueAtTime(.001, t + d);
    o.connect(g).connect(dry); o.start(t); o.stop(t + d + .05);
  }
  function riser(t0, t1, a = .2) {
    const s = C.createBufferSource(), fl = C.createBiquadFilter(), g = C.createGain();
    s.buffer = noise; s.loop = true; fl.type = 'bandpass'; fl.Q.value = 2.5;
    fl.frequency.setValueAtTime(350, t0); fl.frequency.exponentialRampToValueAtTime(7500, t1);
    g.gain.setValueAtTime(.0001, t0); g.gain.exponentialRampToValueAtTime(a, t1 - .02); g.gain.linearRampToValueAtTime(0, t1);
    s.connect(fl).connect(g).connect(dry); fl.connect(room); s.start(t0); s.stop(t1 + .02);
    const o = C.createOscillator(), og = C.createGain(); o.type = 'sawtooth';
    o.frequency.setValueAtTime(110, t0); o.frequency.exponentialRampToValueAtTime(880, t1);
    og.gain.setValueAtTime(.0001, t0); og.gain.exponentialRampToValueAtTime(a * .12, t1 - .02); og.gain.linearRampToValueAtTime(0, t1);
    const lp = C.createBiquadFilter(); lp.frequency.value = 2200; o.connect(lp).connect(og).connect(dry); o.start(t0); o.stop(t1 + .02);
  }
  const whoosh = (t, a = .07) => nz(t + .3, .35, a, 'bandpass', 700, pan((rnd() - .5) * 1.2, dry), 3200, 1.4, .3);
  function bass(t, m, d, a = .2) {
    const o = C.createOscillator(), s = C.createOscillator(), fl = C.createBiquadFilter(), g = C.createGain();
    o.type = 'sawtooth'; o.frequency.value = hz(m); s.frequency.value = hz(m);
    fl.type = 'lowpass'; fl.Q.value = 3; fl.frequency.setValueAtTime(1100, t); fl.frequency.exponentialRampToValueAtTime(260, t + d * .8);
    g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(a, t + .006); g.gain.setValueAtTime(a, t + d * .7); g.gain.exponentialRampToValueAtTime(.001, t + d);
    o.connect(fl).connect(g); s.connect(g); g.connect(dry); o.start(t); s.start(t); o.stop(t + d + .02); s.stop(t + d + .02);
  }
  function pluck(t, m, a = .05, d = .22, to = dry) {
    const o = C.createOscillator(), o2 = C.createOscillator(), fl = C.createBiquadFilter(), g = C.createGain();
    o.type = 'square'; o2.type = 'triangle'; o.frequency.value = hz(m); o2.frequency.value = hz(m + 12);
    fl.type = 'lowpass'; fl.frequency.setValueAtTime(3800, t); fl.frequency.exponentialRampToValueAtTime(700, t + d);
    g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(a, t + .004); g.gain.exponentialRampToValueAtTime(.001, t + d);
    o.connect(fl); o2.connect(fl); fl.connect(g); const p = pan(Math.sin(t * 3.1) * .45, to); g.connect(p); g.connect(room);
    o.start(t); o2.start(t); o.stop(t + d + .02); o2.stop(t + d + .02);
  }
  function bell(t, m, a = .09, d = 1.8) {
    const c = C.createOscillator(), mo = C.createOscillator(), mg = C.createGain(), g = C.createGain();
    c.frequency.value = hz(m); mo.frequency.value = hz(m) * 3.5;
    mg.gain.setValueAtTime(hz(m) * 2.2, t); mg.gain.exponentialRampToValueAtTime(hz(m) * .05, t + d);
    g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(a, t + .005); g.gain.exponentialRampToValueAtTime(.0005, t + d);
    mo.connect(mg).connect(c.frequency); c.connect(g); g.connect(pan((m % 7 - 3) / 8, dry)); g.connect(room);
    c.start(t); mo.start(t); c.stop(t + d + .05); mo.stop(t + d + .05);
  }
  function pad(t, notes, d, a = .03, att = .4, rel = .7, cut = 1500) {
    for (const m of notes) for (const det of [-8, 8]) {
      const o = C.createOscillator(), fl = C.createBiquadFilter(), g = C.createGain();
      o.type = 'sawtooth'; o.frequency.value = hz(m); o.detune.value = det; fl.type = 'lowpass'; fl.frequency.value = cut;
      g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(a, t + att); g.gain.setValueAtTime(a, t + d); g.gain.exponentialRampToValueAtTime(.0001, t + d + rel);
      o.connect(fl).connect(g).connect(pads); o.start(t); o.stop(t + d + rel + .05);
    }
  }
  function stab(t, notes, a = .05) {
    for (const m of notes) for (const det of [-12, 0, 12]) {
      const o = C.createOscillator(), fl = C.createBiquadFilter(), g = C.createGain();
      o.type = 'sawtooth'; o.frequency.value = hz(m); o.detune.value = det;
      fl.type = 'lowpass'; fl.frequency.setValueAtTime(5000, t); fl.frequency.exponentialRampToValueAtTime(500, t + .45);
      g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(a, t + .006); g.gain.exponentialRampToValueAtTime(.001, t + .7);
      o.connect(fl).connect(g); g.connect(dry); g.connect(room); o.start(t); o.stop(t + .75);
    }
  }

  const CH = {      // bass root, pad, arpeggio
    C: [36, [60, 64, 67, 72], [72, 76, 79, 84]], G: [31, [59, 62, 67, 71], [71, 74, 79, 83]],
    Am: [33, [57, 60, 64, 69], [69, 72, 76, 81]], F: [29, [57, 60, 65, 69], [69, 72, 77, 81]],
  };
  const ARP = [0, 1, 2, 3, 2, 1, 2, 3];
  function groove(from, to, chords, { arp = true, hats16 = true, up = 0 } = {}) {   // beats [from, to), a chord per 4 beats
    for (let n = from; n < to; n++) {
      const t = B(n), [root, pd, ar] = CH[chords[Math.floor((n - from) / 4)] || chords[chords.length - 1]];
      kick(t);
      if (n % 2 === 1) clap(t);
      hat(t + .25, .07, true);
      if (hats16) { hat(t + .125, .035); hat(t + .375, .035); }
      bass(t, root, .22); bass(t + .25, root + 12, .2, .16);
      if (arp) for (let i = 0; i < 4; i++) pluck(t + i * .125, ar[ARP[(n * 4 + i) % 8]] + up, .045);
      if ((n - from) % 4 === 0) pad(t, pd, 1.85, .026, .08, .3);
    }
  }

  // 0 – 3.3: the light comes up, the logo rings, the letters climb, and a rush into the first picture
  pad(.05, [48, 55, 64, 67, 74], 3.0, .022, 1.4, .5, 1100);
  { const o = C.createOscillator(), g = C.createGain(); o.frequency.value = hz(36); g.gain.setValueAtTime(.0001, 0); g.gain.exponentialRampToValueAtTime(.12, 1.2); g.gain.exponentialRampToValueAtTime(.001, 3.35); o.connect(g).connect(dry); o.start(0); o.stop(3.4); }
  bell(.9, 84, .11, 2.2); bell(1.14, 91, .05, 1.6);
  [72, 74, 76, 79, 81, 84, 86, 88, 91].forEach((m, i) => pluck(2.0 + i * .1, m, .05, .3));
  riser(2.15, 3.3, .22);
  // 3.3 – 13.3: the pictures, one on every other beat
  boom(B(0), .55, 1.2); crash(B(0));   // the groove's first kick lands here too
  for (let k = 0; k < 10; k++) whoosh(B(k * 2) - .1, k ? .06 : .09);
  groove(0, 4, ['C'], { arp: false, hats16: false });
  groove(4, 20, ['G', 'Am', 'F', 'C']);
  riser(B(18), B(20) - .05, .1);
  // 13.3 – 17.3: SwitchToDoodleOS. Quieter: the pad, a bell, and a blip for every thing that flies across
  crash(B(20), .1); pad(B(20), [57, 60, 64, 69, 76], 1.9, .03, .25, .5, 2200); pad(B(24), [53, 60, 65, 69, 77], 1.9, .03, .25, .5, 2200);
  bass(B(20), 33, 1.9, .14); bass(B(24), 29, 1.9, .14);
  bell(B(20) + .2, 88, .09, 2);
  [69, 72, 74, 76, 79, 81, 84, 86].forEach((m, i) => pluck(14.4 + i * .22, m, .04, .35));
  [[24, 77], [25, 76], [26, 72], [26.5, 74]].forEach(([n, m]) => bell(B(n), m, .07, 1.4));
  for (let n = 24; n < 28; n += 2) kick(B(n), .6);
  [26, 26.5, 27, 27.25, 27.5, 27.625, 27.75, 27.875].forEach((n, i) => clap(B(n), .06 + i * .02));
  riser(B(26), B(28) - .03, .18);
  // 17.3, 17.8, 18.3: Free. Private. Yours.
  [['C', 28], ['Am', 29], ['F', 30]].forEach(([c, n], i) => { kick(B(n), 1); stab(B(n), CH[c][1], .045); crash(B(n), .1 + i * .03); boom(B(n), .35, .5); });
  pad(B(30), [53, 60, 65, 69], 1.0, .02, .3, .3, 1800);
  riser(B(30) + .2, B(32) - .06, .24);
  for (let i = 0; i < 6; i++) clap(B(31) + i * .0833, .05 + i * .025);
  // 19.3 – 22.8: everything at once, "It's here."
  boom(B(32), .8, 1.8); crash(B(32), .22); stab(B(32), [53, 57, 60, 65, 69], .04);
  groove(32, 39, ['F', 'G'], { up: 12 });
  bell(B(33), 84, .08, 2); bell(B(33) + .02, 88, .05, 2); bell(B(33) + .04, 91, .04, 2);
  riser(B(38) - .4, B(39) - .03, .12);
  // 22.8: the page opens. One last chord that rings out
  kick(B(39), 1); boom(B(39), .7, 2.2); crash(B(39), .2);
  pad(B(39), [48, 55, 60, 64, 67, 72, 76], 1.2, .03, .02, 1.4, 2600);
  bell(B(39), 84, .1, 2.4); bell(B(39) + .03, 96, .05, 2.2); bell(B(39) + .06, 91, .04, 2.2);

  // the pad bus ducks under every kick, so the beat breathes
  pads.gain.setValueAtTime(1, 0);
  for (const k of [...new Set(kicks)].sort((a, b) => a - b)) { pads.gain.setValueAtTime(.35, k); pads.gain.linearRampToValueAtTime(1, k + .32); }
  return C.startRendering();
};
