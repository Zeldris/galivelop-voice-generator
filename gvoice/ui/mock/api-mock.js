/* Copiado de gimg@46248251 (D7); reescrito para el dominio de voces.
   Servidor fingido para el prototipo (solo con `?mock=1`): mismo contrato que `gvoice/api_contract.py`
   (docs/api.md), en memoria y con datos pequeños coherentes con examples/ (proyecto `example-world`, voces `narrator`
   y `orc`, frases de `narrator`). Las tomas suenan: el audio es un WAV generado aquí (un tono con envolvente) y los picos
   de la forma de onda salen de esas mismas muestras. La cola avanza sola (una entrada tarda ~6 s).
   Los textos y los mensajes de error salen de /api/locales/<lang> (lo sirve `python3 -m gvoice ui`).
   No se carga en producción: app.js solo lo importa si la URL lleva `?mock=1`.
   Cada `route(...)` es una ruta de `gvoice/api_contract.ROUTES`; tests/test_ui.py comprueba que son las mismas. */

const now = () => new Date().toISOString();
const ago = (s) => new Date(Date.now() - s * 1000).toISOString();
const PROJECT = 'example-world';
const PRINT_MODELS = ['0.6b-base', '1.7b-base'];
const TAKE_MS = 6000;
const LOCALES = ['es-ES', 'es-419', 'en-US', 'en-GB', 'gl-ES'];

const projects = {
  [PROJECT]: {
    name: PROJECT, root: '/home/deck/Desarrollos/example-world',
    config: {
      minVersion: '0.1.0', name: PROJECT,
      voices: { narrator: { description: 'Main narrator' }, orc: { description: 'Orc warchief', effects: 'orc' } },
      printModels: PRINT_MODELS, delivery: { dir: 'uploads/voices' },
    },
  },
  tavern: { name: 'tavern', root: '/home/deck/Desarrollos/tavern', config: { minVersion: '0.1.0', name: 'tavern', voices: {}, printModels: ['0.6b-base'], delivery: { dir: 'voices' } } },
};

const NARRATOR_SHEET = { gender: 'male', age: 'middle-aged adult', pitch: 'low', speed: 'slow', volume: 'moderate', clarity: 'clear',
  fluency: 'measured, deliberate pauses', accent: 'neutral', texture: 'dry, slightly rough', emotion: 'calm', tone: 'authoritative',
  personality: 'precise and formal', extra: { breathing: 'audible between sentences' } };
const ORC_SHEET = { gender: 'male', age: 'young', pitch: 'very low', texture: 'bright, gravelly', tone: 'menacing' };
const SHEET_ORDER = ['gender', 'age', 'pitch', 'speed', 'volume', 'clarity', 'fluency', 'accent', 'texture', 'emotion', 'tone', 'personality'];
export const BANNED = ['bright', 'cute', 'small', 'light', 'childlike', 'high-pitched'];
export const SUGGESTIONS = 'airy, breathy, soft-spoken, whispering';

function instructionOf(sheet) {
  const pairs = [...SHEET_ORDER.filter((k) => k in sheet).map((k) => [k, sheet[k]]), ...Object.entries(sheet.extra || {})];
  return pairs.map(([k, v]) => `${k[0].toUpperCase()}${k.slice(1)}: ${String(v).trim().replace(/\.$/, '')}.`).join(' ');
}

/* Como `gvoice/sheet.py` (`is_adult`, mismas reglas; lo comprueba tests/test_ui_js.py sobre un juego de fichas). */
const CHILD = /^(child\w*|kids?|teen\w*|boys?|girls?|youth\w*|juveniles?|minors?|underage|babys?|babies|infants?|toddlers?|adolescent\w*|tweens?|preteens?)$/;
const ADULT = /^(adults?|middle|aged|elderly|old|older|senior|mature|men|man|women|woman|(twen|thir|for|fif|six|seven|eight|nine)ties|[2-9]0s|(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\w*)$/;
function isAdult(age) {
  if (typeof age !== 'string') return false;
  const words = age.toLowerCase().match(/[a-z0-9]+/g) || [];
  const numbers = words.filter((w) => /^\d+$/.test(w)).map(Number);
  if (numbers.some((n) => n < 18)) return false;
  for (let i = 0; i < words.length; i++) {
    if (CHILD.test(words[i])) return false;
    if (words[i] === 'young' && words[i + 1] !== 'adult') return false;
  }
  return words.some((w) => ADULT.test(w)) || numbers.some((n) => n >= 18);
}

export function warningsOf(sheet) {
  const out = [];
  const age = String(sheet.age || '').toLowerCase();
  if (!age.trim()) out.push({ code: 'sheet.age_missing', params: {} });
  else if (!isAdult(sheet.age)) {
    out.push({ code: 'sheet.age_not_adult', params: { age: sheet.age } });
  }
  const fields = [...SHEET_ORDER.filter((k) => k in sheet).map((k) => [k, sheet[k]]), ...Object.entries(sheet.extra || {})];
  for (const [field, value] of fields) {
    for (const word of BANNED) {
      if (new RegExp(`(^|[^a-z0-9])${word.replace('-', '[\\s-]+')}($|[^a-z0-9])`).test(String(value).toLowerCase())) {
        out.push({ code: 'sheet.banned_word', params: { word, field, suggestions: SUGGESTIONS } });
      }
    }
  }
  return out;
}

let nextEntry = 3;
const take = (id, seed, text, extra = {}) => ({
  id, state: 'new', seed, text, dir: `attempts/${id}`, audio: `attempts/${id}/audio.wav`, note: '', createdAt: ago(7200 - id * 600),
  device: 'Vulkan0', engineVersion: '0.1.0', engineCommit: '5916bf7', model: '1.7b-voicedesign', durationMs: 5200 + id * 300, audioMs: 2600 + id * 450, loadMs: 900, ...extra,
});
const printed = (models) => Object.fromEntries(models.map((m) => [m, { madeAt: ago(3000), device: 'Vulkan0', durationMs: 1800 }]));
/* La ficha de escucha (0.4.3): los criterios por defecto de gvoice/listening.py (id, eliminatorio); el texto sale de
   `listening.criterion.<id>`. Una toma guarda `listening: {marks: {id: 'yes'|'no'}, note, at}`; el detalle de un pedido
   da en cada toma `listening` (una fila por criterio) y `listeningSummary`, como lo hará el servidor (docs/api.md). */
export const CRITERIA = [['theta', true], ['accent', true], ['clean', true], ['tone', false], ['stable', false]]
  .map(([id, eliminatory]) => ({ id, eliminatory }));
/* Las pruebas sin oído (0.4.2) de una toma: `checks` con las métricas de gvoice/checks.py y `warnings` [{code, params}]. */
const checksOf = (extra = {}) => ({ audioMs: 4300, chars: 46, msPerChar: 93.5, peakDbfs: -3.2, rmsDbfs: -21.4, clippedRatio: 0,
  leadingSilenceMs: 120, longestInnerSilenceMs: 240, trailingSilenceMs: 180, warnings: [], ...extra });
/* El `check` que guarda el filtro en una toma generada. */
const checkOf = (verdict, reasons = []) => ({ verdict, reasons, warnings: [], metrics: {}, verifier: 'mock', at: ago(1000) });
const orders = {
  [PROJECT]: [
    { key: 'narrator', type: 'voice', seed: 1234, testText: 'The law of the obelisks admits no exceptions.', designSheet: NARRATOR_SHEET,
      attempts: [
        take(1, 1234, 'The law of the obelisks admits no exceptions.', { state: 'discarded', note: 'demasiado agudo', instruction: instructionOf(NARRATOR_SHEET), prints: {},
          checks: checksOf({ msPerChar: 41.2, warnings: [{ code: 'take.too_fast', params: { value: 41.2, limit: 50 } }, { code: 'take.clipping', params: { value: 1.4, limit: 0.5 } }], clippedRatio: 0.014 }) }),
        take(2, 1235, 'The law of the obelisks admits no exceptions.', { state: 'candidate', note: 'la mejor', instruction: instructionOf(NARRATOR_SHEET), prints: printed(PRINT_MODELS), checks: checksOf(),
          listening: { marks: { theta: 'yes', accent: 'yes', clean: 'yes', tone: 'no' }, note: 'tono algo seco', at: ago(1300) } }),
        take(3, 1236, 'The law of the obelisks admits no exceptions.', { instruction: instructionOf(NARRATOR_SHEET), prints: {},
          checks: checksOf({ longestInnerSilenceMs: 1900, warnings: [{ code: 'take.long_silence', params: { value: 1900, limit: 1500 } }] }),
          listening: { marks: { accent: 'no' }, note: '', at: ago(1250) } }),
      ],
      chosen: 2, chosenHistory: [null], createdAt: ago(9000), updatedAt: ago(1200) },
    { key: 'orc', type: 'voice', seed: null, testText: 'Blood for the war chief.', designSheet: ORC_SHEET,
      attempts: [take(1, 77, 'Blood for the war chief.', { instruction: instructionOf(ORC_SHEET), prints: {} })],
      chosen: null, chosenHistory: [], createdAt: ago(3000), updatedAt: ago(3000) },
    { key: 'lector', type: 'voice', seed: null, locale: 'es-ES', clip: { audio: 'clips/lector.wav', text: 'Hola a todos, esta es mi voz.', source: 'grabación propia' },
      attempts: [take(1, null, 'Hola a todos, esta es mi voz.', { origin: 'clip', sourceSha256: 'a'.repeat(64), prints: {}, durationMs: undefined, model: undefined, device: undefined, engineVersion: undefined, engineCommit: undefined, loadMs: undefined })],
      chosen: null, chosenHistory: [], createdAt: ago(1500), updatedAt: ago(1500) },
    { key: 'lectora', type: 'voice', seed: null, locale: 'es-ES', print: { spk: 'prints/lectora.spk', model: '0.6b-base', source: 'mezcla' },
      attempts: [{ id: 1, origin: 'print', state: 'new', seed: null, text: '', sourceSha256: 'b'.repeat(64), dir: 'attempts/1', note: '', createdAt: ago(1400), prints: { '0.6b-base': { madeAt: ago(1400), spkOnly: true } } }],
      chosen: 1, chosenHistory: [null], createdAt: ago(1400), updatedAt: ago(1400) },
    { key: 'narrator/intro-01', type: 'line', voice: 'narrator', text: 'Long ago, the valley was silent.', seed: 7,
      attempts: [take(1, 7, 'Long ago, the valley was silent.', { state: 'candidate', voice: 'narrator', reference: 2 }),
        take(2, 9, 'Long ago, the valley was silent.', { voice: 'narrator', reference: 2, queueEntry: 0,
          check: checkOf('fail', [{ code: 'wer', detail: '31 %' }, { code: 'cuts', detail: '' }]) })],
      chosen: 1, chosenHistory: [null], createdAt: ago(2400), updatedAt: ago(2000) },
    { key: 'narrator/intro-02', type: 'line', voice: 'narrator', text: 'Then the obelisks rose.', seed: null,
      attempts: [take(1, 8, 'Then the obelisks rose.', { voice: 'narrator', reference: 1 })],
      chosen: 1, chosenHistory: [null], createdAt: ago(2300), updatedAt: ago(1900) },
  ],
  tavern: [],
};

const queue = [
  { id: 1, kind: 'line', project: PROJECT, key: 'narrator/intro-02', seed: 9, text: 'Then the obelisks rose.', voice: 'narrator', reference: 2, state: 'running', pid: 4242, enqueuedAt: ago(20), startedAt: ago(3), finishedAt: null, error: null, attemptId: null, cancelRequested: false },
  { id: 2, kind: 'voice', project: PROJECT, key: 'orc', seed: 78, text: 'Blood for the war chief.', instruction: instructionOf(ORC_SHEET), state: 'queued', pid: null, enqueuedAt: ago(15), startedAt: null, finishedAt: null, error: null, attemptId: null, cancelRequested: false },
  { id: 0, kind: 'line', project: PROJECT, key: 'narrator/intro-01', seed: 6, text: 'Long ago, the valley was silent.', state: 'failed', pid: null, enqueuedAt: ago(900), startedAt: ago(890), finishedAt: ago(880), error: { code: 'engine.failed', params: { message: 'out of memory' } }, attemptId: null, cancelRequested: false },
];

/* la cola avanza sola: la que corre termina a los TAKE_MS y empieza la siguiente */
setInterval(() => {
  const running = queue.find((e) => e.state === 'running');
  if (running && running.cancelRequested) { // como el trabajador real: cancelada sin crear toma
    running.state = 'cancelled'; running.pid = null; running.finishedAt = now();
  } else if (running && Date.now() - Date.parse(running.startedAt) >= TAKE_MS) finishEntry(running);
  else if (!running) {
    const next = queue.filter((e) => e.state === 'queued').sort((a, b) => a.id - b.id)[0];
    if (next) { next.state = 'running'; next.startedAt = now(); }
  }
}, 1000);

function finishEntry(entry) {
  entry.state = 'done'; entry.finishedAt = now();
  const order = findOrder(entry.project, entry.key);
  if (!order) return;
  if (entry.kind === 'prints') {
    const item = order.attempts.find((a) => a.id === entry.take);
    if (item) item.prints = printed(PRINT_MODELS);
    entry.attemptId = entry.take;
    return;
  }
  const id = Math.max(0, ...order.attempts.map((a) => a.id)) + 1;
  const extra = entry.kind === 'voice' ? { instruction: entry.instruction, prints: {} } : { voice: entry.voice, reference: entry.reference };
  order.attempts.push(take(id, entry.seed, entry.text, { ...extra, createdAt: now(), queueEntry: entry.id, check: checkOf('pass') }));
  order.updatedAt = now();
  entry.attemptId = id;
}

function findOrder(p, key) { return (orders[p] || []).find((o) => o.key === key); }
function referenceOf(p, voice) { const o = findOrder(p, voice); return o && o.type === 'voice' ? o.chosen : null; }
function isStale(p, order) {
  if (order.chosen === null) return false;
  const a = order.attempts.find((x) => x.id === order.chosen);
  return (a.voice || order.voice) !== order.voice || a.reference !== referenceOf(p, order.voice);
}
function staleLines(p, voice) { return orders[p].filter((o) => o.type === 'line' && o.voice === voice && isStale(p, o)).map((o) => o.key).sort(); }
function view(p, order) {
  const copy = JSON.parse(JSON.stringify(order));
  if (order.type === 'line') copy.stale = isStale(p, order); else copy.staleLines = staleLines(p, order.key);
  return copy;
}
/* Como `listening.view` y `listening.summary` (gvoice/listening.py): una fila por criterio y el resumen (null sin nada). */
const marksOf = (a) => (a.listening && a.listening.marks) || {};
const listeningRows = async (lang, a) => Promise.all(CRITERIA.map(async (c) => ({ id: c.id, label: await text(lang, 'listening.criterion.' + c.id), eliminatory: c.eliminatory, mark: marksOf(a)[c.id] || null })));
function listeningSummary(a) {
  const card = a.listening;
  if (!card || !(Object.keys(card.marks || {}).length || card.note)) return null;
  const marks = marksOf(a);
  return { yes: CRITERIA.filter((c) => marks[c.id] === 'yes').length, no: CRITERIA.filter((c) => marks[c.id] === 'no').length, total: CRITERIA.length,
    noIds: CRITERIA.filter((c) => marks[c.id] === 'no').map((c) => c.id) };
}
/* El filtro de tomas como `orders.filter_block` y `orders.take_gate` con la máquina en `check: required` (lo comprueba
   tests/test_ui_js.py): solo juzga las tomas que generó la cola (`queueEntry`). */
const blocked = (a) => 'queueEntry' in a && !(a.check && a.check.verdict === 'pass');
const verdictOf = (a) => (!('queueEntry' in a) ? null : !a.check || a.check.verdict === 'off' ? 'unchecked' : a.check.verdict);
export const gateOf = (a) => ({ playable: !!a.forced || !blocked(a), eligible: !blocked(a), verdict: verdictOf(a) });
/* `{code, params}` of the refusal of `verb` for a take, the form `orders.filter_block` gives (`choose_` for the reason kept). */
const blockedReason = (a) => {
  const verdict = verdictOf(a);
  if (verdict === 'unchecked') return { code: 'order.choose_unchecked', params: { attempt: a.id } };
  const reasons = [...new Set((a.check.reasons || []).map((r) => r.code))].join(', ') || '-';
  return { code: 'order.choose_failed', params: { attempt: a.id, verdict, reasons } };
};
const sameReason = (kept, a) => !!kept && JSON.stringify(kept) === JSON.stringify(blockedReason(a));
/** Whether `undo` may bring a take back: as `orders.undo`, one the filter blocks only if it was forced for the reason it gives now. */
export const undoable = (a) => !blocked(a) || (!!a.forced && sameReason(a.forcedReason, a));
/* El error con que `choose` (`order.choose_*`) y `undo` (`order.undo_*`) rechazan la toma. */
function refusal(lang, verb, a) {
  const verdict = verdictOf(a);
  if (verdict === 'unchecked') return fail(lang, 409, `order.${verb}_unchecked`, { attempt: a.id });
  const reasons = [...new Set((a.check.reasons || []).map((r) => r.code))].join(', ') || '-';
  return fail(lang, 409, `order.${verb}_failed`, { attempt: a.id, verdict, reasons });
}
/** La toma como la da el detalle de un pedido: la guardada, con `listening` (filas), `listeningNote` y `listeningSummary`. */
async function takeView(lang, a) {
  const { listening, ...rest } = JSON.parse(JSON.stringify(a));
  return { ...rest, gate: gateOf(a), listening: await listeningRows(lang, a), listeningNote: (listening && listening.note) || '', listeningSummary: listeningSummary(a) };
}
async function detail(lang, p, order) {
  const copy = view(p, order);
  copy.attempts = await Promise.all(order.attempts.map((a) => takeView(lang, a)));
  return copy;
}
/** Los avisos de elegir (`listening.warnings`): un «no» en un criterio eliminatorio. Nunca impide elegir. */
const eliminatoryFailed = (a) => CRITERIA.filter((c) => c.eliminatory && marksOf(a)[c.id] === 'no').map((c) => c.id);

/* ---- audio: un WAV de 16 bits a 24 kHz con un tono por toma; los picos salen de las mismas muestras ---- */
const RATE = 24000;
const samplesCache = new Map();
function samplesOf(p, key, a) {
  const id = `${p}/${key}/${a.id}`;
  if (!samplesCache.has(id)) {
    const n = Math.round(RATE * (a.audioMs || 2000) / 1000);
    const hz = 110 + ((a.seed || 0) % 7) * 18 + (key.startsWith('orc') ? -40 : 0);
    const out = new Int16Array(n);
    for (let i = 0; i < n; i++) {
      const t = i / RATE;
      const env = Math.min(1, i / 1200, (n - i) / 2400) * (0.55 + 0.45 * Math.abs(Math.sin(t * 5.2)));
      out[i] = Math.round(Math.sin(2 * Math.PI * hz * t) * 9000 * env);
    }
    samplesCache.set(id, out);
  }
  return samplesCache.get(id);
}
function wavOf(samples) {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, 'RIFF'); v.setUint32(4, 36 + samples.length * 2, true); str(8, 'WAVE'); str(12, 'fmt ');
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, RATE, true);
  v.setUint32(28, RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, 'data'); v.setUint32(40, samples.length * 2, true);
  new Int16Array(buf, 44).set(samples);
  return new Blob([buf], { type: 'audio/wav' });
}
/* Same rules as gvoice/peaks.py (a test keeps them equal): bucket i spans floor(i*L/n)..floor((i+1)*L/n), an empty
   bucket is 0, and the peak is max/32768 rounded half-up to 3 decimals, in integers. */
export function peaksOf(samples, n) {
  const L = samples.length;
  const out = [];
  for (let i = 0; i < n; i++) {
    let max = 0;
    for (let j = Math.floor(i * L / n); j < Math.floor((i + 1) * L / n); j++) max = Math.max(max, Math.abs(samples[j]));
    out.push(Math.min(1000, Math.floor((2000 * max + 32768) / 65536)) / 1000);
  }
  return out;
}

/* ---- textos y errores: el diccionario del servidor, con los huecos {nombre} ---- */
const locales = {};
async function loadLocale(lang) {
  if (!locales[lang]) { try { locales[lang] = await (await fetch(`/api/locales/${lang}`)).json(); } catch { locales[lang] = {}; } }
  return locales[lang];
}
const fill = (s, params) => s.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m));
async function text(lang, key, params = {}) { const d = await loadLocale(lang); return fill(d[key] || key, params); }
async function fail(lang, status, code, params = {}) {
  const shown = code === 'order.origin_changed'   // was/new son códigos de origen: se muestran en el idioma
    ? { ...params, was: await text(lang, 'order.origin.' + params.was), new: await text(lang, 'order.origin.' + params.new) } : params;
  return { status, json: { error: { code, params, message: await text(lang, 'error.' + code, shown) } } };
}
const ok = (json, status = 200) => ({ status, json });
const warnView = async (lang, list) => Promise.all(list.map(async (w) => ({ ...w, message: await text(lang, 'warning.' + w.code, w.params) })));

/* ---- las rutas: las de gvoice/api_contract.py, con la misma forma de patrón ---- */
const routes = [];
function route(method, pattern, handler) { routes.push({ method, parts: pattern.split('/').filter(Boolean), handler }); }

route('GET', '/api/health', () => ok({ ok: true, version: '0.0.0-mock', worker: true,
  queue: { running: queue.filter((e) => e.state === 'running').length, queued: queue.filter((e) => e.state === 'queued').length } }));
route('GET', '/api/locales/{lang}', async (c) => ok(await loadLocale(c.params.lang)));

route('GET', '/api/projects', () => ok(Object.values(projects).map((p) => ({ name: p.name, root: p.root }))));
route('POST', '/api/projects', async (c) => {
  const path = c.body && c.body.path;
  if (typeof path !== 'string' || !path.trim()) return fail(c.lang, 400, 'api.bad_param', { name: 'path' });
  const name = path.replace(/\/+$/, '').split('/').pop();
  if (!projects[name]) { projects[name] = { name, root: path, config: { minVersion: '0.1.0', name, voices: {}, printModels: ['0.6b-base'], delivery: { dir: 'voices' } } }; orders[name] = []; }
  return ok({ name });
});
route('GET', '/api/projects/{p}', (c) => (projects[c.params.p] ? ok(projects[c.params.p]) : fail(c.lang, 404, 'project.unknown', { name: c.params.p })));
route('POST', '/api/projects/{p}/remove', (c) => {
  if (!projects[c.params.p]) return fail(c.lang, 404, 'project.unknown', { name: c.params.p });
  delete projects[c.params.p]; delete orders[c.params.p];
  return ok({ removed: c.params.p });
});

route('GET', '/api/projects/{p}/orders', (c) => {
  if (!projects[c.params.p]) return fail(c.lang, 404, 'project.unknown', { name: c.params.p });
  const type = c.query.get('type'); const chosen = c.query.get('chosen');
  if (type !== null && !['voice', 'line'].includes(type)) return fail(c.lang, 400, 'api.bad_param', { name: 'type' });
  if (chosen !== null && !['true', 'false'].includes(chosen)) return fail(c.lang, 400, 'api.bad_param', { name: 'chosen' });
  return ok(orders[c.params.p].filter((o) => (type === null || o.type === type) && (chosen === null || (o.chosen !== null) === (chosen === 'true')))
    .sort((a, b) => (a.key < b.key ? -1 : 1)).map((o) => view(c.params.p, o)));
});
route('POST', '/api/projects/{p}/orders', async (c) => {
  const p = c.params.p;
  if (!projects[p]) return fail(c.lang, 404, 'project.unknown', { name: p });
  const spec = c.body && c.body.order; const count = (c.body && c.body.count) ?? 1;
  if (!spec || typeof spec.key !== 'string' || !['voice', 'line'].includes(spec.type)) return fail(c.lang, 400, 'api.bad_param', { name: 'order' });
  if (!Number.isInteger(count) || count < 1 || count > 50) return fail(c.lang, 400, 'api.bad_param', { name: 'count' });
  let record = findOrder(p, spec.key);
  if (record && record.type !== spec.type) return fail(c.lang, 409, 'order.type_changed', { order: spec.key, type: record.type, new: spec.type });
  if (spec.type === 'line') {
    const voice = findOrder(p, spec.voice);
    if (!voice || voice.type !== 'voice') return fail(c.lang, 404, 'order.voice_unknown', { project: p, voice: spec.voice });
    if (voice.chosen === null) return fail(c.lang, 409, 'order.voice_not_fixed', { voice: spec.voice });
  }
  const sample = spec.type === 'voice' && spec.sample;
  if (sample) {   // como orders.submit: locale obligatoria, sin ficha ni semilla ni frase de prueba
    if (spec.designSheet || spec.testText !== undefined || spec.seed !== undefined || spec.sampling !== undefined || !LOCALES.includes(spec.locale)) return fail(c.lang, 400, 'api.bad_param', { name: 'order' });
    for (const f of ['audio', 'text', 'source', 'license']) if (typeof sample[f] !== 'string' || !sample[f].trim()) return fail(c.lang, 400, 'api.bad_param', { name: 'order' });
    if (record && !record.sample) return fail(c.lang, 409, 'order.origin_changed', { order: spec.key, was: 'sheet', new: 'sample' });
    // el audio del simulador es siempre el mismo: como orders.submit, otra transcripción o variante exige otro audio
    if (record && record.attempts.some((a) => a.source === 'sample' && (a.text !== sample.text.trim() || a.locale !== spec.locale))) return fail(c.lang, 409, 'order.sample_changed', { order: spec.key });
  } else if (record && record.sample) return fail(c.lang, 409, 'order.origin_changed', { order: spec.key, was: 'sample', new: 'sheet' });
  if (!record && spec.type === 'voice' && !sample && !spec.locale) {   // como orders.submit: solo al crear
    return fail(c.lang, 400, 'order.locale_required', { order: spec.key, locales: LOCALES.join(', ') });
  }
  if (spec.type === 'voice' && spec.locale !== undefined && !LOCALES.includes(spec.locale)) return fail(c.lang, 400, 'api.bad_param', { name: 'order' });
  if (!record) {
    record = { key: spec.key, type: spec.type, attempts: [], chosen: null, chosenHistory: [], createdAt: now() };
    orders[p].push(record);
  }
  if (sample) {   // la muestra entra como toma 1 (source sample: sin semilla ni instrucción) con un audio del simulador
    record.locale = spec.locale; record.seed = null; record.updatedAt = now();
    record.sample = { source: sample.source.trim(), license: sample.license.trim(), text: sample.text.trim(), sha256: 'mock'.padEnd(64, '0') };
    if (!record.attempts.some((a) => a.source === 'sample')) {
      record.attempts.push(take(Math.max(0, ...record.attempts.map((a) => a.id)) + 1, null, record.sample.text,
        { source: 'sample', locale: spec.locale, sha256: record.sample.sha256, prints: {}, audioMs: 4800, durationMs: undefined, model: undefined, device: undefined }));
    }
    return ok({ order: { ...view(p, record), warnings: [] }, entries: [], warnings: [] });
  }
  Object.assign(record, spec.type === 'voice' ? { testText: spec.testText, designSheet: spec.designSheet } : { voice: spec.voice, text: spec.text }, spec.type === 'voice' && spec.locale ? { locale: spec.locale } : {}, { seed: spec.seed ?? null, updatedAt: now() });
  const entries = [];
  for (let i = 0; i < count; i++) entries.push(enqueueTake(p, record, record.seed === null ? null : record.seed + i));
  const warnings = record.type === 'voice' ? await warnView(c.lang, warningsOf(record.designSheet)) : [];
  return ok({ order: { ...view(p, record), warnings }, entries: entries.map((e) => ({ ...e })), warnings });
});
route('GET', '/api/projects/{p}/orders/{key}', async (c) => {
  const o = lookup(c);
  return o.error || ok(await detail(c.lang, c.params.p, o));
});
route('GET', '/api/projects/{p}/orders/{key}/sheet', async (c) => {
  const o = lookup(c);
  if (o.error) return o.error;
  if (o.type !== 'voice' || o.sample) return fail(c.lang, 409, 'order.wrong_type', { order: o.key, expected: 'voice' });
  if (o.clip || o.print) return fail(c.lang, 409, 'order.clip_no_design', { order: o.key });   // an imported voice has no sheet
  return ok({ instruction: instructionOf(o.designSheet), warnings: await warnView(c.lang, warningsOf(o.designSheet)) });
});
route('POST', '/api/sheet/check', async (c) => {
  const sheet = c.body && c.body.designSheet;
  if (!sheet || typeof sheet !== 'object') return fail(c.lang, 400, 'api.bad_param', { name: 'designSheet' });
  return ok({ instruction: instructionOf(sheet), warnings: await warnView(c.lang, warningsOf(sheet)) });
});

function enqueueTake(p, order, seed) {
  const s = seed ?? Math.floor(Math.random() * 1e6);
  const entry = { id: nextEntry++, kind: order.type, project: p, key: order.key, seed: s, state: 'queued', pid: null, enqueuedAt: now(), startedAt: null, finishedAt: null, error: null, attemptId: null, cancelRequested: false };
  if (order.type === 'voice') Object.assign(entry, { text: order.testText, instruction: instructionOf(order.designSheet) });
  else Object.assign(entry, { text: order.text, voice: order.voice, reference: referenceOf(p, order.voice) });
  queue.push(entry);
  return entry;
}
function lookup(c) {
  if (!projects[c.params.p]) return { error: fail(c.lang, 404, 'project.unknown', { name: c.params.p }) };
  const o = findOrder(c.params.p, c.params.key);
  return o || { error: fail(c.lang, 404, 'order.unknown', { project: c.params.p, order: c.params.key }) };
}
function lookupTake(c) {
  const o = lookup(c);
  if (o.error) return o;
  const a = o.attempts.find((x) => x.id === Number(c.params.id));
  return a ? { order: o, take: a } : { error: fail(c.lang, 404, 'order.attempt_unknown', { attempt: c.params.id, order: o.key }) };
}

route('POST', '/api/projects/{p}/orders/{key}/attempts', (c) => {
  const o = lookup(c);
  if (o.error) return o.error;
  const count = (c.body && c.body.count) ?? 1;
  if (!Number.isInteger(count) || count < 1 || count > 50) return fail(c.lang, 400, 'api.bad_param', { name: 'count' });
  if (o.clip || o.print) return fail(c.lang, 409, 'order.clip_no_design', { order: o.key });   // an imported voice gets no design takes
  if (o.sample) return fail(c.lang, 409, 'order.sample_no_takes', { order: o.key });
  const seed = c.body && Number.isInteger(c.body.seed) ? c.body.seed : null;
  return ok(Array.from({ length: count }, (_, i) => ({ ...enqueueTake(c.params.p, o, seed === null ? null : seed + i) })));
});
route('POST', '/api/projects/{p}/orders/{key}/attempts/{id}/mark', async (c) => {
  const r = lookupTake(c);
  if (r.error) return r.error;
  if (!['new', 'candidate', 'discarded'].includes(c.body && c.body.state)) return fail(c.lang, 400, 'api.bad_param', { name: 'state' });
  r.take.state = c.body.state;
  return ok({ ...r.take });
});
route('POST', '/api/projects/{p}/orders/{key}/attempts/{id}/note', (c) => {
  const r = lookupTake(c);
  if (r.error) return r.error;
  r.take.note = String((c.body && c.body.text) || '');
  return ok({ ...r.take });
});
/* como `orders.rate`: `marks` {criterio: 'yes'|'no'|null} (null borra la marca), `note` ausente no la toca y "" la borra */
route('POST', '/api/projects/{p}/orders/{key}/attempts/{id}/rate', async (c) => {
  const r = lookupTake(c);
  if (r.error) return r.error;
  const body = c.body || {};
  const marks = body.marks === undefined ? {} : body.marks;
  if (!marks || typeof marks !== 'object' || Array.isArray(marks)) return fail(c.lang, 400, 'api.bad_param', { name: 'marks' });
  if (body.note !== undefined && typeof body.note !== 'string') return fail(c.lang, 400, 'order.note_invalid');
  const known = CRITERIA.map((x) => x.id);
  const card = r.take.listening || {};
  const old = card.marks || {};
  for (const [id, mark] of Object.entries(marks)) {
    if (mark !== null && mark !== 'yes' && mark !== 'no') return fail(c.lang, 400, 'api.bad_param', { name: 'marks' });
    // un id sin criterio solo se puede borrar si la toma tiene marca suya
    if (!known.includes(id) && !(mark === null && id in old)) return fail(c.lang, 400, 'listening.criterion_unknown', { criterion: id, known: known.join(', ') });
  }
  const next = { ...old };
  for (const [id, mark] of Object.entries(marks)) { if (mark === null) delete next[id]; else next[id] = mark; }
  const noteText = body.note === undefined ? card.note || '' : body.note;
  if (Object.keys(next).length || noteText) r.take.listening = { marks: next, note: noteText, at: now() }; else delete r.take.listening;
  return ok(await takeView(c.lang, r.take));
});
route('GET', '/api/projects/{p}/orders/{key}/attempts/{id}/audio', (c) => {
  const r = lookupTake(c);
  if (r.error) return r.error;
  return { status: 200, blob: wavOf(samplesOf(c.params.p, c.params.key, r.take)), headers: { 'Content-Type': 'audio/wav' } };
});
route('GET', '/api/projects/{p}/orders/{key}/attempts/{id}/peaks', (c) => {
  const r = lookupTake(c);
  if (r.error) return r.error;
  const raw = c.query.get('n');
  const n = raw === null ? 400 : Number(raw);  // 400 = DEFAULT_N of gvoice/peaks.py
  if (raw === '' || !Number.isInteger(n) || n < 16 || n > 2000) return fail(c.lang, 400, 'api.bad_param', { name: 'n' });
  return ok({ peaks: peaksOf(samplesOf(c.params.p, c.params.key, r.take), n), audioMs: r.take.audioMs });
});

route('POST', '/api/projects/{p}/orders/{key}/choose', async (c) => {
  const o = lookup(c);
  if (o.error) return o.error;
  const id = c.body && c.body.attempt;
  const a = o.attempts.find((x) => x.id === id);
  if (!a) return fail(c.lang, 404, 'order.attempt_unknown', { attempt: id, order: o.key });
  if (a.state === 'discarded') return fail(c.lang, 409, 'order.choose_discarded', { attempt: id });
  if (!('audioMs' in a) && a.origin !== 'print') return fail(c.lang, 409, 'order.choose_no_audio', { attempt: id });
  const old = o.chosen;
  if (old !== id && blocked(a)) return refusal(c.lang, 'choose', a);
  if (old !== id) { o.chosenHistory.push(old); o.chosen = id; }
  const failed = eliminatoryFailed(a);   // como orders.choose: `warnings` solo si hay un «no» eliminatorio; elige igual
  const res = { old, new: id, entries: printsJob(c.params.p, o, id) };
  if (failed.length) res.warnings = await warnView(c.lang, [{ code: 'listening.eliminatory_failed', params: { ids: failed.join(', ') } }]);
  return ok(res);
});
route('POST', '/api/projects/{p}/orders/{key}/undo', async (c) => {
  const o = lookup(c);
  if (o.error) return o.error;
  if (!o.chosenHistory.length) return fail(c.lang, 409, 'order.history_empty', { order: o.key });
  const target = o.chosenHistory[o.chosenHistory.length - 1];
  if (target !== null && o.attempts.find((x) => x.id === target).state === 'discarded') return fail(c.lang, 409, 'order.undo_discarded', { attempt: target });
  const back = target === null ? null : o.attempts.find((x) => x.id === target);
  // like `orders.undo`: a forced take is accepted only while the reason it was forced for (`forcedReason`, as `{code, params}`
  // of the refusal) is still the one the filter gives now; one forced without a recorded reason is refused
  if (back && !undoable(back)) return refusal(c.lang, 'undo', back);
  const old = o.chosen;
  o.chosenHistory.pop(); o.chosen = target;
  return ok({ old, new: target, entries: printsJob(c.params.p, o, target) });
});
/* elegir (o deshacer hacia) una toma de voz sin todas sus huellas encola el trabajo `prints` */
function printsJob(p, order, id) {
  if (order.type !== 'voice' || id === null) return [];
  const a = order.attempts.find((x) => x.id === id);
  if (a.origin === 'print') return [];   // an imported print: nothing to make another from
  if (PRINT_MODELS.every((m) => a.prints && a.prints[m])) return [];
  const open = queue.find((e) => e.kind === 'prints' && e.project === p && e.key === order.key && e.take === id && ['queued', 'running'].includes(e.state));
  if (open) return [];
  const entry = { id: nextEntry++, kind: 'prints', project: p, key: order.key, seed: null, text: null, take: id, state: 'queued', pid: null, enqueuedAt: now(), startedAt: null, finishedAt: null, error: null, attemptId: null, cancelRequested: false };
  queue.push(entry);
  return [{ ...entry }];
}

/* la cola: cada entrada con `errorText` si falló */
async function entryView(lang, e) {
  const item = { ...e };
  if (e.error) item.errorText = await text(lang, 'error.' + e.error.code, e.error.params || {});
  return item;
}
route('GET', '/api/queue', async (c) => {
  const state = c.query.get('state');
  if (state !== null && !['queued', 'running', 'done', 'failed', 'cancelled'].includes(state)) return fail(c.lang, 400, 'api.bad_param', { name: 'state' });
  return ok(await Promise.all(queue.filter((e) => state === null || e.state === state).sort((a, b) => a.id - b.id).map((e) => entryView(c.lang, e))));
});
route('POST', '/api/queue/{id}/cancel', async (c) => {
  const e = queue.find((x) => x.id === Number(c.params.id));
  if (!e) return fail(c.lang, 404, 'queue.unknown', { id: c.params.id });
  if (!['queued', 'running'].includes(e.state)) return fail(c.lang, 409, 'queue.not_cancellable', { id: c.params.id, state: e.state });
  if (e.state === 'running') e.cancelRequested = true; else { e.state = 'cancelled'; e.finishedAt = now(); }
  return ok(await entryView(c.lang, e));
});
route('POST', '/api/queue/clear', (c) => {
  const gone = queue.filter((e) => e.state === 'queued' && (!(c.body && c.body.project) || e.project === c.body.project));
  for (const e of gone) { e.state = 'cancelled'; e.finishedAt = now(); }
  return ok(gone.map((e) => ({ ...e })));
});

/* modelos: el catálogo de qwentts, con los dos primeros ya descargados */
const MODELS = [
  { id: '0.6b-base', file: 'qwen-talker-0.6b-base-Q8_0.gguf', use: 'base', bytes: 992615488, state: 'ok' },
  { id: '1.7b-base', file: 'qwen-talker-1.7b-base-Q8_0.gguf', use: 'base', bytes: 2079448256, state: 'ok' },
  { id: '1.7b-voicedesign', file: 'qwen-talker-1.7b-voicedesign-Q8_0.gguf', use: 'design', bytes: 2042833824, state: 'missing' },
  { id: 'tokenizer-12hz', file: 'qwen-codec-12hz-Q8_0.gguf', use: 'codec', bytes: 291150624, state: 'ok' },
];
const modelView = (m) => ({ ...m, path: `/home/deck/.local/share/gvoice/models/${m.file}`, actual: m.state === 'missing' ? null : m.bytes });
const pick = (c) => { const ids = (c.body && c.body.ids) || []; return MODELS.filter((m) => !ids.length || ids.includes(m.id)); };
route('GET', '/api/models', () => ok(MODELS.map(modelView)));
route('POST', '/api/models/verify', (c) => ok(pick(c).map(modelView)));
route('POST', '/api/models/fetch', (c) => ok(pick(c).map((m) => {
  const action = m.state === 'missing' ? 'downloaded' : 'present';
  m.state = 'ok';
  return { id: m.id, action, path: modelView(m).path };
})));

/* ---- el transporte que enchufa app.js en api.js: (method, url, body) -> {status, json|blob, headers} ---- */
export async function transport(method, url, body) {
  await new Promise((r) => setTimeout(r, 80 + Math.random() * 120));
  const u = new URL(url, location.origin);
  const seg = u.pathname.split('/').filter(Boolean).map(decodeURIComponent);
  const lang = u.searchParams.get('lang') || 'es';
  let shapeFound = false;
  query: for (const r of routes) {
    if (r.parts.length !== seg.length) continue;
    const params = {};
    for (let i = 0; i < seg.length; i++) {
      if (r.parts[i].startsWith('{')) params[r.parts[i].slice(1, -1)] = seg[i];
      else if (r.parts[i] !== seg[i]) continue query;
    }
    shapeFound = true; // la ruta existe: si el método no es el suyo, 405 como el servidor
    if (r.method !== method) continue;
    const q = new URLSearchParams(u.search); q.delete('lang');
    return r.handler({ params, query: q, body, lang });
  }
  if (shapeFound) return fail(lang, 405, 'api.method_not_allowed', { method });
  return fail(lang, 404, 'api.not_found', { path: u.pathname });
}
