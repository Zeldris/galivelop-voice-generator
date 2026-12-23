// A small stereo synth for the score of a piece: notes and hits on one beat grid, no samples, no dependencies.
export const RATE = 44100;
export const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);

export function track(duration) {
  const n = Math.ceil(duration * RATE);
  const left = new Float32Array(n);
  const right = new Float32Array(n);
  let seed = 7;
  const noise = () => ((seed = (seed * 16807) % 2147483647) / 1073741823.5) - 1;
  const add = (start, length, pan, fn) => {
    if (![start, length, pan].every(Number.isFinite)) throw new Error('score.mjs: a note has an invalid start, length or pan');
    const from = Math.max(0, Math.round(start * RATE));
    const to = Math.min(n, from + Math.round(length * RATE));
    const l = Math.cos(((pan + 1) * Math.PI) / 4);
    const r = Math.sin(((pan + 1) * Math.PI) / 4);
    for (let i = from; i < to; i++) {
      const t = (i - from) / RATE;
      // 5 ms at both ends so that no note clicks.
      const v = fn(t) * Math.min(1, t / 0.005, (length - t) / 0.005);
      left[i] += v * l;
      right[i] += v * r;
    }
  };
  const sin = (f, t) => Math.sin(2 * Math.PI * f * t);
  return {
    left,
    right,
    pad(at, midi, len, vol = 0.05, pan = 0) {
      const f = hz(midi);
      add(at, len, pan, (t) => vol * Math.min(1, t / 0.4, (len - t) / 0.5)
        * (sin(f, t) + sin(f * 1.004, t) + 0.35 * sin(f * 2, t) + 0.12 * sin(f * 3, t)));
    },
    pluck(at, midi, vol = 0.12, pan = 0, len = 0.7) {
      const f = hz(midi);
      add(at, len, pan, (t) => vol * Math.exp(-t * 6) * (sin(f, t) + 0.4 * Math.exp(-t * 9) * sin(f * 2, t) + 0.15 * Math.exp(-t * 16) * sin(f * 4, t)));
    },
    bass(at, midi, len, vol = 0.18) {
      const f = hz(midi);
      add(at, len, 0, (t) => vol * Math.exp(-t * 1.6) * Math.tanh(1.6 * (sin(f, t) + 0.3 * sin(f * 2, t))));
    },
    kick(at, vol = 0.4) {
      add(at, 0.3, 0, (t) => vol * Math.exp(-t * 14) * Math.sin(2 * Math.PI * (48 * t + 5 * (1 - Math.exp(-t * 26)))));
    },
    hat(at, vol = 0.03, pan = 0.2) {
      let last = 0;
      add(at, 0.06, pan, (t) => { const x = noise(); const v = x - last; last = x; return vol * Math.exp(-t * 80) * v; });
    },
    snap(at, vol = 0.09) {
      let low = 0;
      add(at, 0.18, 0, (t) => { low += 0.35 * (noise() - low); return vol * Math.exp(-t * 26) * low * 2; });
    },
    tick(at, midi = 84, vol = 0.03, pan = 0) {
      const f = hz(midi);
      add(at, 0.09, pan, (t) => vol * Math.exp(-t * 55) * sin(f, t));
    },
    // One feedback echo over the whole mix gives every part the same room.
    room(delay = 0.23, amount = 0.22) {
      const d = Math.round(delay * RATE);
      for (let i = d; i < n; i++) { const l = left[i - d]; left[i] += amount * right[i - d]; right[i] += amount * l; }
    },
    fade(seconds = 1.2) {
      const k = Math.round(seconds * RATE);
      for (let i = Math.max(0, n - k); i < n; i++) { const g = (n - i) / k; left[i] *= g; right[i] *= g; }
    },
  };
}

export function wav({ left, right }) {
  let peak = 1e-6;
  for (let i = 0; i < left.length; i++) peak = Math.max(peak, Math.abs(left[i]), Math.abs(right[i]));
  if (!Number.isFinite(peak)) throw new Error('the score is not a finite sound: some note has a pitch, volume or pan that is not a number');
  const gain = 0.85 / peak;
  const data = Buffer.alloc(left.length * 4);
  for (let i = 0; i < left.length; i++) {
    data.writeInt16LE(Math.round(left[i] * gain * 32767), i * 4);
    data.writeInt16LE(Math.round(right[i] * gain * 32767), i * 4 + 2);
  }
  const head = Buffer.alloc(44);
  head.write('RIFF', 0); head.writeUInt32LE(36 + data.length, 4); head.write('WAVEfmt ', 8);
  head.writeUInt32LE(16, 16); head.writeUInt16LE(1, 20); head.writeUInt16LE(2, 22);
  head.writeUInt32LE(RATE, 24); head.writeUInt32LE(RATE * 4, 28); head.writeUInt16LE(4, 32); head.writeUInt16LE(16, 34);
  head.write('data', 36); head.writeUInt32LE(data.length, 40);
  return Buffer.concat([head, data]);
}
