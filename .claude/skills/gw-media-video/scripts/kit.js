// Injected by video.mjs into every scene page as window.kit. Everything is a pure function of the time t (seconds).
(() => {
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const out = (x) => 1 - (1 - x) ** 3;
  const inOut = (x) => (x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2);
  const p = (t, from, dur = 0.5, ease = out) => ease(clamp((t - from) / dur));
  const $ = (s) => (typeof s === 'string' ? [...document.querySelectorAll(s)] : [s]);
  // Shows elements between `from` and `to` with a short rise in and a fade out.
  const show = (t, sel, from, to = Infinity, { y = 28, x = 0, dur = 0.45, leave = 0.25 } = {}) => {
    const a = p(t, from, dur);
    const b = to === Infinity ? 0 : p(t, to - leave, leave, (v) => v);
    for (const e of $(sel)) {
      e.style.visibility = t < from || t >= to ? 'hidden' : '';
      e.style.opacity = a * (1 - b);
      e.style.transform = `translate(${(1 - a) * x}px, ${(1 - a) * y}px)`;
    }
  };
  // Only the scene that contains t is laid out. cuts: [[selector, from, to], ...]
  const scenes = (t, cuts) => {
    for (const [sel, from, to] of cuts) for (const e of $(sel)) e.style.display = t >= from && t < to ? '' : 'none';
  };
  const type = (t, sel, text, from, cps = 24) => {
    for (const e of $(sel)) e.textContent = text.slice(0, Math.max(0, Math.floor((t - from) * cps)));
  };
  const count = (t, sel, from, dur, a, b, fmt = (n) => String(Math.round(n))) => {
    for (const e of $(sel)) e.textContent = fmt(a + (b - a) * p(t, from, dur));
  };
  // Moves a frame-sized "world" so that the camera sees each stop in turn. stops: [[from, dur, x, y, width], ...], the
  // rectangle to fill the frame with, in world pixels; its height follows the frame. The first stop is the start.
  const camera = (t, sel, stops, ease = inOut) => {
    const W = document.body.clientWidth;
    let [x, y, w] = stops[0].slice(2);
    for (const [from, dur, x1, y1, w1] of stops.slice(1)) {
      if (t < from) break;
      const k = p(t, from, dur, ease);
      const next = w * (w1 / w) ** k;
      // Position follows the width, so the target grows in a straight line instead of swinging across the frame.
      const u = Math.abs(w1 - w) < 1 ? k : (next - w) / (w1 - w);
      [x, y, w] = [x + (x1 - x) * u, y + (y1 - y) * u, next];
    }
    const z = W / w;
    for (const e of $(sel)) {
      e.style.transformOrigin = '0 0';
      e.style.transform = `translate(${-x * z}px, ${-y * z}px) scale(${z})`;
    }
  };
  // Uncovers an element from one side and covers it again towards the other. side: 'left', 'right', 'top' or 'bottom'.
  const wipe = (t, sel, from, to = Infinity, { side = 'left', dur = 0.5, leave = 0.35 } = {}) => {
    const a = (1 - p(t, from, dur, inOut)) * 100;
    const b = to === Infinity ? 0 : p(t, to - leave, leave, inOut) * 100;
    const inset = { left: [0, a, 0, b], right: [0, b, 0, a], top: [b, 0, a, 0], bottom: [a, 0, b, 0] }[side];
    if (!inset) throw new Error(`wipe: side "${side}" is not left, right, top or bottom`);
    for (const e of $(sel)) {
      e.style.visibility = t < from || t >= to ? 'hidden' : '';
      e.style.clipPath = `inset(${inset.map((v) => `${v}%`).join(' ')})`;
    }
  };
  window.kit = { clamp, out, inOut, p, show, scenes, type, count, camera, wipe };
})();
