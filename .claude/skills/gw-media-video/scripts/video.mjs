#!/usr/bin/env node
// Renders the video of a piece: <piece>/video/index.html (picture) + <piece>/video/score.mjs (music)
// + <piece>/video/voice.wav, .flac, .ogg or .mp3 (optional narration, mixed over the music from second 0).
//
//   node video.mjs check  <piece>              reading time, frame limits and overlaps of every [data-read] text
//   node video.mjs stills <piece> 1.2,4,9.5    <piece>/video/work/stills.jpg, a contact sheet of those seconds
//   node video.mjs render <piece>              check, then media/video.mp4 and media/poster.jpg
//
// The page sets window.video = { duration, poster, seek(t) }; seek draws the frame of second t and nothing else moves.
// Size: <meta name="gw-size" content="1920x1080">. Network is blocked; fonts and images are local files.
// Playwright is resolved from GW_PLAYWRIGHT_DIR if set, then from the current folder. Also needs ffmpeg and ffprobe.
import { execFileSync, spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { track, wav } from './synth.mjs';

const FPS = 30;
const WORKERS = Number(process.env.GW_VIDEO_WORKERS) || 3;
const HERE = dirname(fileURLToPath(import.meta.url));
const die = (m) => { console.error(`video.mjs: ${m}`); process.exit(1); };
// Once the browser is open, errors are thrown: the last lines of this file close everything before leaving.
const fail = (m) => { throw new Error(m); };

const [, , mode, folder, times] = process.argv;
if (!['check', 'stills', 'render'].includes(mode) || !folder) die('usage: node video.mjs check|stills|render <piece> [seconds,...]');
const piece = resolve(folder);
const source = join(piece, 'video', 'index.html');
const work = join(piece, 'video', 'work');
if (!existsSync(source)) die(`${source} does not exist`);
const size = /name="gw-size"\s+content="(\d+)x(\d+)"/.exec(readFileSync(source, 'utf8'));
if (!size) die('index.html lacks <meta name="gw-size" content="1920x1080">');
const [width, height] = [Number(size[1]), Number(size[2])];

function playwright() {
  for (const d of [process.env.GW_PLAYWRIGHT_DIR, process.cwd()].filter(Boolean)) {
    try { return createRequire(join(resolve(d), 'x.js'))('playwright'); } catch { /* next */ }
  }
  return die('Playwright not found; set GW_PLAYWRIGHT_DIR to a folder that has it');
}

function probe(...args) {
  try {
    return execFileSync('ffprobe', ['-v', 'error', ...args], { encoding: 'utf8' });
  } catch (e) {
    return fail(e.code === 'ENOENT' ? 'ffprobe not found; install ffmpeg' : e.message);
  }
}

let browser;
let ffmpeg;
const pages = [];
const problems = new Set();
const pending = new Set();

async function open() {
  const page = await browser.newPage({ viewport: { width, height } });
  page.on('pageerror', (e) => problems.add(e.message));
  page.on('request', (r) => pending.add(r));
  page.on('requestfinished', (r) => pending.delete(r));
  page.on('requestfailed', (r) => {
    pending.delete(r);
    // Aborted: the scene removed the element before its file arrived. Blocked network requests say ERR_FAILED.
    if (r.failure()?.errorText !== 'net::ERR_ABORTED') problems.add(`not loaded: ${r.url()}`);
  });
  await page.route(/^(https?|wss?):/, (r) => r.abort());
  await page.addInitScript({ path: join(HERE, 'kit.js') });
  await page.goto(pathToFileURL(source).href);
  await page.evaluate(async () => {
    await Promise.all([...document.fonts].map((f) => f.load()));
    await Promise.all([...document.images].map((i) => i.decode()));
    window.video.seek(0);
  }).catch((e) => problems.add(e.message));
  if (problems.size) fail([...problems].join('\n'));
  pages.push(page);
  return page;
}

// Files that a scene asks for after the page opened fail later: called again once every frame is drawn.
async function settled() {
  const wait = (ms) => new Promise((r) => { setTimeout(r, ms); });
  for (const page of pages) {
    await Promise.race([wait(5000), page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].map((i) => i.decode().catch(() => {})));
      await new Promise((r) => { requestAnimationFrame(() => requestAnimationFrame(r)); });
    })]);
  }
  for (let i = 0; pending.size && i < 50; i++) await wait(100);
  if (problems.size) fail([...problems].join('\n'));
}

async function check(page) {
  return page.evaluate(({ width, height }) => {
    const STEP = 0.1;
    const all = [...document.querySelectorAll('[data-read]')];
    const seen = new Map(all.map((e) => [e, { best: 0, run: 0, rect: '', text: '' }]));
    const issues = new Set();
    const name = (e) => `"${e.textContent.trim().replace(/\s+/g, ' ').slice(0, 60)}"`;
    const opacity = (e) => { let o = 1; for (let n = e; n && n !== document; n = n.parentElement) o *= Number(getComputedStyle(n).opacity); return o; };
    // Whether no clip-path or overflow, of the element or around it, hides its text. The hit test follows the real clipped
    // shape, so a bevel that leaves the letters whole does not count. It does not see an element drawn on top.
    const uncovered = (e, box) => {
      const texts = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
      const range = document.createRange();
      while (texts.nextNode()) {
        if (!texts.currentNode.data.trim()) continue;
        range.selectNodeContents(texts.currentNode);
        for (const r of range.getClientRects()) {
          const [l, right] = [Math.max(r.left, box.left), Math.min(r.right, box.right)];
          const [top, bottom] = [Math.max(r.top, box.top), Math.min(r.bottom, box.bottom)];
          if (right - l < 1 || bottom - top < 1) continue;
          for (const u of [0.02, 0.5, 0.98]) for (const v of [0.1, 0.5, 0.9]) {
            const [x, y] = [l + (right - l) * u, top + (bottom - top) * v];
            if (x < 0 || y < 0 || x >= width || y >= height) continue; // reported as leaving the frame
            if (!document.elementsFromPoint(x, y).some((n) => e.contains(n))) return false;
          }
        }
      }
      return true;
    };
    const hittable = document.head.appendChild(document.createElement('style'));
    hittable.textContent = '*{pointer-events:auto!important}';
    if (!all.length) issues.add('no [data-read] text: mark every line the viewer must read');
    for (let t = 0; t < window.video.duration; t += STEP) {
      window.video.seek(t);
      const now = [];
      for (const e of all) {
        const s = seen.get(e);
        const r = e.getBoundingClientRect();
        const visible = r.width > 0 && getComputedStyle(e).visibility !== 'hidden' && opacity(e) > 0.95;
        const key = [r.x, r.y, r.width].map(Math.round).join();
        s.run = visible && key === s.rect && e.textContent === s.text && uncovered(e, r) ? s.run + STEP : 0;
        s.rect = key;
        s.text = e.textContent;
        s.best = Math.max(s.best, s.run);
        if (!visible) continue;
        if (r.left < 0 || r.top < 0 || r.right > width + 1 || r.bottom > height + 1) issues.add(`${name(e)} leaves the frame`);
        if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') issues.add(`${name(e)} overflows its box`);
        now.push([e, r]);
      }
      now.forEach(([a, x], i) => now.slice(i + 1).forEach(([b, y]) => {
        if (a.contains(b) || b.contains(a)) return;
        if (Math.min(x.right, y.right) - Math.max(x.left, y.left) > 2 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 2) {
          issues.add(`${name(a)} overlaps ${name(b)} at ${t.toFixed(1)} s`);
        }
      }));
    }
    for (const [e, s] of seen) {
      const need = Math.max(0.8, e.textContent.trim().split(/\s+/).length * 0.3);
      if (s.best + STEP < need) issues.add(`${name(e)} holds still and uncovered ${s.best.toFixed(1)} s; it needs ${need.toFixed(1)} s`);
    }
    hittable.remove();
    return [...issues];
  }, { width, height });
}

const frame = async (page, t) => {
  await page.evaluate((s) => window.video.seek(s), t);
  return page.screenshot({ type: 'jpeg', quality: 95 });
};

async function stills(page, duration) {
  if (!times?.trim()) fail('give the seconds to look at, for example 1.2,4,9.5');
  const list = times.split(',').map((x) => {
    const n = x.trim() ? Number(x) : NaN;
    return n >= 0 && n < duration ? n : fail(`stills: "${x}" is not a second of the video; use numbers from 0 to less than ${duration}`);
  });
  const cells = [];
  for (const t of list) cells.push(`<figure><img src="data:image/jpeg;base64,${(await frame(page, t)).toString('base64')}"><figcaption>${t} s</figcaption></figure>`);
  await settled();
  const sheet = await browser.newPage({ viewport: { width: 1600, height: 100 } });
  await sheet.setContent(`<style>body{margin:8px;display:grid;grid-template-columns:repeat(2,1fr);gap:8px;font:16px sans-serif}figure{margin:0}img{width:100%;display:block}</style>${cells.join('')}`);
  mkdirSync(work, { recursive: true });
  await sheet.screenshot({ path: join(work, 'stills.jpg'), type: 'jpeg', quality: 82, fullPage: true });
  console.log(join(work, 'stills.jpg'));
}

// Everything is written in video/work/ and moved to media/ at the end: a render that fails leaves the previous video as it was.
async function render(page, { duration, poster }, total, voice) {
  mkdirSync(work, { recursive: true });
  const score = track(duration);
  (await import(pathToFileURL(join(piece, 'video', 'score.mjs')).href)).default(score, duration);
  writeFileSync(join(work, 'score.wav'), wav(score));

  const cover = await frame(page, poster);
  writeFileSync(join(work, 'poster.jpg'), cover);
  const out = join(work, 'video.mp4');
  const LOUD = 'loudnorm=I=-16:TP=-1.5:LRA=11';
  // With narration the music drops to a bed and ducks further while someone speaks.
  const sound = voice
    ? ['-i', voice, '-filter_complex', `[2:a]aresample=48000,aformat=channel_layouts=stereo,apad,asplit[v][key];[1:a]aresample=48000,volume=0.5[m];[m][key]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[bed];[bed][v]amix=inputs=2:duration=first:normalize=0,${LOUD}[a]`, '-map', '0:v', '-map', '[a]']
    : ['-af', LOUD];
  ffmpeg = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-',
    '-i', join(work, 'score.wav'), ...sound, '-ar', '48000',
    '-vf', 'scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
    '-c:v', 'libx264', '-crf', '18', '-preset', 'medium', '-threads', '4', '-c:a', 'aac', '-b:a', '192k', '-t', String(duration), '-movflags', '+faststart', out],
  { stdio: ['pipe', 'inherit', 'inherit'] });
  let over = false;
  const done = new Promise((r) => {
    ffmpeg.on('error', (e) => r(e.code === 'ENOENT' ? 'ffmpeg not found; install it' : `ffmpeg: ${e.message}`));
    ffmpeg.on('close', (code, signal) => r(code === 0 ? '' : `ffmpeg ended with ${code ?? signal}`));
  }).then((reason) => { over = true; return reason; });
  ffmpeg.stdin.on('error', () => {}); // EPIPE: ffmpeg is gone, and `done` says why

  // Workers draw interleaved frames; they are written in order. Frame 0 is the poster, for the thumbnail.
  await Promise.all(Array.from({ length: WORKERS - 1 }, open));
  for (let i = 0; i < total && !over; i += pages.length) {
    const batch = await Promise.all(pages.map((pg, k) => (i + k >= total ? null : i + k === 0 ? cover : frame(pg, (i + k) / FPS))));
    for (const b of batch) {
      if (b && !over && !ffmpeg.stdin.write(b)) await Promise.race([done, new Promise((r) => { ffmpeg.stdin.once('drain', r); })]);
    }
  }
  ffmpeg.stdin.end();
  const reason = await done;
  if (reason) fail(reason);
  await settled();

  const info = JSON.parse(probe('-count_packets', '-show_entries', 'stream=codec_type,nb_read_packets:format=duration,size', '-of', 'json', out));
  const frames = Number(info.streams.find((s) => s.codec_type === 'video')?.nb_read_packets);
  if (frames !== total) fail(`${out} has ${frames} frames, expected ${total}`);
  if (!info.streams.some((s) => s.codec_type === 'audio')) fail(`${out} has no sound`);
  const media = join(piece, 'media');
  mkdirSync(media, { recursive: true });
  renameSync(join(work, 'poster.jpg'), join(media, 'poster.jpg'));
  renameSync(out, join(media, 'video.mp4'));
  console.log(`${join(media, 'video.mp4')}: ${frames} frames, ${Number(info.format.duration).toFixed(2)} s, ${(info.format.size / 1e6).toFixed(1)} MB`);
}

async function main() {
  browser = await playwright().chromium.launch();
  const page = await open();
  const video = await page.evaluate(() => ({ duration: window.video.duration, poster: window.video.poster }));
  const { duration, poster } = video;
  if (!Number.isFinite(duration) || duration <= 0) fail(`window.video.duration is ${duration}; it must be a number of seconds greater than 0`);
  if (!Number.isFinite(poster) || poster < 0 || poster >= duration) fail(`window.video.poster is ${poster}; it must be a second from 0 to less than ${duration}`);
  if (mode === 'stills') return stills(page, duration);

  const total = Math.round(duration * FPS);
  const voice = ['wav', 'flac', 'ogg', 'mp3'].map((x) => join(piece, 'video', `voice.${x}`)).find(existsSync);
  const issues = await check(page);
  await settled();
  if (voice) {
    const spoken = Number(probe('-show_entries', 'format=duration', '-of', 'csv=p=0', voice));
    if (!(spoken <= duration)) issues.push(`${voice} lasts ${spoken.toFixed(1)} s and the video ${duration} s: the end would be cut`);
  }
  if (issues.length) fail(`${issues.length} to fix\n- ${issues.join('\n- ')}`);
  console.log(`check OK: ${duration} s, ${total} frames, ${width}x${height}`);
  return mode === 'render' ? render(page, video, total, voice) : undefined;
}

let error;
try { await main(); } catch (e) { error = e; }
ffmpeg?.kill();
await browser?.close().catch(() => {});
if (error) die(error.message);
process.exit(0);
