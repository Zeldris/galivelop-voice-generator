/* Nuevo en gvoice (no copiado de gimg) (F5.2): solo lógica pura, sin DOM, para probarla con node.
   Filtros de la lista de pedidos (de y hacia la URL), resumen de una fila y el pedido que se envía desde «Nuevo pedido»
   (validado como `gvoice/schemas/order.schema.json` y `common.schema.json`). */

export const TYPES = ['voice', 'line'];
export const CHOSEN = ['true', 'false'];
export const MAX_COUNT = 50;       // orders.py: count 1..50
export const MAX_SEED = 4294967295;
export const MAX_KEY = 100;
export const MAX_TEST_TEXT = 1000;
export const MAX_LINE_TEXT = 4000;
export const MAX_SAMPLE_TEXT = 4000;    // order.schema.json: sample.text
export const MAX_SAMPLE_SOURCE = 500;
export const MAX_SAMPLE_LICENSE = 200;
export const LOCALES = ['es-ES', 'es-419', 'en-US', 'en-GB', 'gl-ES'];   // common.schema.json: locale
export const DEFAULT_LOCALE = 'es-ES';
export const KEY_PATTERN = /^[a-z0-9][a-z0-9-]*(\/[a-z0-9][a-z0-9-]*)*$/;
export const SEGMENT_PATTERN = /^[a-z0-9][a-z0-9-]*$/;
/** Los campos de la ficha de diseño, en el orden de design-sheet.schema.json (el orden del instruct). */
export const SHEET_FIELDS = ['gender', 'age', 'pitch', 'speed', 'volume', 'clarity', 'fluency', 'accent', 'texture', 'emotion', 'tone', 'personality'];
/** Muestreo (0.4.1): los rangos de `common.schema.json#/$defs/sampling` (los mismos dentro de `subTalker`).
    `exclusive`: el mínimo no vale (mayor que). */
export const SAMPLING_RANGES = {
  temperature: { min: 0, max: 2, exclusive: true },
  topK: { min: 1, max: 1000, integer: true },
  topP: { min: 0, max: 1, exclusive: true },
  repetitionPenalty: { min: 1, max: 2 },
};
export const SAMPLING_FIELDS = ['temperature', 'topK', 'topP', 'repetitionPenalty'];
export const SUB_TALKER_FIELDS = ['temperature', 'topK', 'topP'];   // el sub-talker no tiene `repetitionPenalty`

/* ---- filtros ---- */

/** {type, chosen} desde la query de la ruta (`route.query`); un valor que no es de la lista cuenta como «todos» (''). */
export function filtersFromQuery(query = {}) {
  return {
    type: TYPES.includes(query.type) ? query.type : '',
    chosen: CHOSEN.includes(query.chosen) ? query.chosen : '',
  };
}

/** La query de los filtros, sin los vacíos: es la de la URL y la de GET …/orders. */
export function filtersToQuery(filters = {}) {
  const q = {};
  if (TYPES.includes(filters.type)) q.type = filters.type;
  if (CHOSEN.includes(filters.chosen)) q.chosen = filters.chosen;
  return q;
}

/** Los pedidos de la respuesta de GET …/orders: un array o `{orders: [...]}`; otra cosa, []. */
export function ordersOf(res) {
  if (Array.isArray(res)) return res;
  return res && Array.isArray(res.orders) ? res.orders : [];
}

/* ---- fila de la lista ---- */

/** ¿Voz clonada de un clip (`clip` en vez de ficha)? No tiene ficha ni se le generan tomas nuevas. */
export const isCloned = (o) => Boolean(o) && o.type === 'voice' && Boolean(o.clip) && typeof o.clip === 'object';

/** ¿Voz de huella sola (`print` en vez de ficha)? Sin ficha, sin audio y sin tomas nuevas. */
export const isPrinted = (o) => Boolean(o) && o.type === 'voice' && Boolean(o.print) && typeof o.print === 'object';

/** ¿Voz importada (de un clip o de una huella)? No tiene ficha ni se le generan tomas de diseño. */
export const isImported = (o) => isCloned(o) || isPrinted(o);

/** ¿Ruta absoluta (POSIX o de unidad de Windows)? */
const isAbsolutePath = (v) => v.startsWith('/') || /^[A-Za-z]:[\\/]/.test(v);

/** ¿Es una voz que sale de una muestra (lleva `sample`) y no de una ficha de diseño? */
export const isSampleOrder = (o) => !!o && o.type === 'voice' && !!o.sample && typeof o.sample === 'object';

/** El texto de un pedido: el de la frase, la transcripción de la muestra, el del clip o el texto de prueba. */
export function orderText(o) {
  if (!o) return '';
  if (o.type === 'line') return o.text || '';
  return (isSampleOrder(o) ? o.sample.text : isCloned(o) ? o.clip.text : o.testText) || '';
}

/** Lo que muestra una fila: clave, tipo, voz (solo `line`), texto de prueba o texto, nº de tomas, toma elegida,
    `cloned`/`printed`/`source` (voz de un clip o de una huella) y `sample` (la voz sale de una muestra). */
export function orderSummary(o) {
  const takes = Array.isArray(o.attempts) ? o.attempts.length : (Number.isFinite(o.attempts) ? o.attempts : (o.attemptCount || 0));
  const chosen = o.chosen !== null && o.chosen !== undefined;
  return {
    key: o.key,
    type: o.type,
    voice: o.type === 'line' ? (o.voice || '') : '',
    text: orderText(o),
    cloned: isCloned(o),
    printed: isPrinted(o),
    source: isCloned(o) ? (o.clip.source || '') : isPrinted(o) ? (o.print.source || '') : '',
    sample: isSampleOrder(o),
    takes,
    chosen,
    chosenId: chosen ? o.chosen : null,
  };
}

/* ---- «Nuevo pedido» ---- */

function intField(raw) {
  const s = String(raw ?? '').trim();
  return /^\d+$/.test(s) ? Number(s) : null;
}

/** «nombre: texto» por línea → {nombre: texto}. Devuelve {extra, bad}: `bad` es la primera línea mal escrita o null. */
export function parseExtra(raw) {
  const extra = {};
  for (const line of String(raw ?? '').split('\n')) {
    if (!line.trim()) continue;
    const at = line.indexOf(':');
    const name = at < 0 ? '' : line.slice(0, at).trim();
    const value = at < 0 ? '' : line.slice(at + 1).trim();
    if (!name || !value) return { extra: {}, bad: line.trim() };
    extra[name] = value;
  }
  return { extra, bad: null };
}

/** La ficha de diseño que sale de los campos del formulario ({sheet: {gender…}, extra}): solo los campos con texto.
    `badLine`: la primera línea de `extra` mal escrita, o null. La usan `buildOrder` y la comprobación en vivo (F5.3). */
export function sheetFromFields(f) {
  const sheet = {};
  for (const name of SHEET_FIELDS) {
    const v = String((f.sheet || {})[name] ?? '').trim();
    if (v) sheet[name] = v;
  }
  const { extra, bad } = parseExtra(f.extra);
  if (bad === null && Object.keys(extra).length) sheet.extra = extra;
  return { sheet, badLine: bad };
}

/** La variante de un pedido de voz (obligatoria al crearlo, de ficha o de muestra). */
function voiceLocale(f, order, bad) {
  const locale = String(f.locale ?? '').trim();
  if (!locale) bad('locale', 'required');
  else if (!LOCALES.includes(locale)) bad('locale', 'locale', { locales: LOCALES.join(', ') });
  else order.locale = locale;
}

/** Clave de una frase: `<voz>/<id>`. */
export const lineKey = (voice, id) => `${String(voice || '').trim()}/${String(id || '').trim()}`;

/**
 * Construye el cuerpo de POST …/orders a partir de los campos del formulario (todo texto, como salen de los inputs):
 *   voice: {type, key, locale, testText, sheet: {gender…personality}, extra, seed, count}
 *   voice con muestra (origin 'sample'): {type, key, origin, locale, sampleAudio, sampleText, sampleSource,
 *     sampleLicense}; sin ficha, texto de prueba, semilla ni tomas (se ignoran): pide `count` 1, que el servidor no usa
 *   line:  {type, voice, lineId, text, seed, count}
 *   voice de ficha y line: `sampling` (opcional; ver `samplingFromFields`), solo con los campos rellenados
 * `seedBad` / `countBad` (opcionales): el input numérico tenía texto que no es un número (`validity.badInput`, su valor
 * sale ''), y se informa como error en vez de tomarlo por «aleatoria» / 1.
 * `existingKeys` (opcional): las claves de los pedidos ya cargados; reenviar una clave existente sobrescribe el pedido
 * (`orders.submit`), así que se rechaza con `key_exists`.
 * Devuelve {body, errors}: `body` es {order, count} (null si hay errores) y cada error {field, code, params?}, con los
 * códigos `required`, `locale`, `pattern`, `too_long`, `key_exists`, `seed`, `seed_range`, `count`, `extra` y, del muestreo, `number`, `integer` y `range`; la interfaz los traduce.
 */
export function buildOrder(f, existingKeys = null) {
  const errors = [];
  const bad = (field, code, params) => errors.push(params ? { field, code, params } : { field, code });
  const order = {};
  const type = f.type;
  if (!TYPES.includes(type)) { bad('type', 'required'); return { body: null, errors }; }
  order.type = type;

  if (type === 'voice' && f.origin === 'sample') {
    voiceKey(f, order, existingKeys, bad);
    voiceLocale(f, order, bad);
    const sample = {};
    for (const [field, name, max] of [['sampleAudio', 'audio', null], ['sampleText', 'text', MAX_SAMPLE_TEXT],
      ['sampleSource', 'source', MAX_SAMPLE_SOURCE], ['sampleLicense', 'license', MAX_SAMPLE_LICENSE]]) {
      const v = String(f[field] ?? '').trim();
      if (!v) bad(field, 'required');
      else if (field === 'sampleAudio' && !isAbsolutePath(v)) bad(field, 'absolute');   // el servidor no conoce la carpeta del JSON ni del navegador
      else if (max !== null && v.length > max) bad(field, 'too_long', { max });
      sample[name] = v;
    }
    order.sample = sample;
    return errors.length ? { body: null, errors } : { body: { order, count: 1 }, errors };
  }

  if (type === 'voice') {
    voiceKey(f, order, existingKeys, bad);
    voiceLocale(f, order, bad);
    const testText = String(f.testText ?? '').trim();
    if (!testText) bad('testText', 'required');
    else if (testText.length > MAX_TEST_TEXT) bad('testText', 'too_long', { max: MAX_TEST_TEXT });
    order.testText = testText;
    const { sheet, badLine } = sheetFromFields(f);
    if (badLine !== null) bad('extra', 'extra', { line: badLine });
    order.designSheet = sheet;
  } else {
    const voice = String(f.voice ?? '').trim();
    const id = String(f.lineId ?? '').trim();
    if (!voice) bad('voice', 'required');
    else if (!KEY_PATTERN.test(voice)) bad('voice', 'pattern');
    if (!id) bad('lineId', 'required');
    else if (!SEGMENT_PATTERN.test(id)) bad('lineId', 'pattern');
    order.voice = voice;
    order.key = lineKey(voice, id);
    if (!errors.some((e) => e.field === 'voice' || e.field === 'lineId') && order.key.length > MAX_KEY) bad('lineId', 'too_long', { max: MAX_KEY });
    else if (!errors.some((e) => e.field === 'voice' || e.field === 'lineId') && hasKey(existingKeys, order.key)) bad('lineId', 'key_exists');
    const text = String(f.text ?? '').trim();
    if (!text) bad('text', 'required');
    else if (text.length > MAX_LINE_TEXT) bad('text', 'too_long', { max: MAX_LINE_TEXT });
    order.text = text;
  }
  const sampling = samplingFromFields(f.sampling, bad);   // solo en voz de ficha y frase (la muestra salió antes)
  if (sampling) order.sampling = sampling;

  const seedRaw = String(f.seed ?? '').trim();
  const countRaw = String(f.count ?? '').trim();
  const count = countRaw === '' ? 1 : intField(countRaw);
  let seed = null;
  if (f.seedBad) bad('seed', 'seed', { max: MAX_SEED });
  else if (seedRaw !== '') {
    seed = intField(seedRaw);
    if (seed === null || seed > MAX_SEED) { bad('seed', 'seed', { max: MAX_SEED }); seed = null; }
    else order.seed = seed;
  }
  if (f.countBad || count === null || count < 1 || count > MAX_COUNT) bad('count', 'count', { max: MAX_COUNT });
  else if (seed !== null && seed + count - 1 > MAX_SEED) bad('seed', 'seed_range', { max: MAX_SEED, count });

  if (errors.length) return { body: null, errors };
  return { body: { order, count }, errors };
}

/**
 * El objeto `sampling` de los campos del formulario ({temperature, topK, topP, repetitionPenalty, greedy: ''|'true'|'false',
 * sub: {temperature, topK, topP}}, todo texto): solo los campos con valor, así que vacío = no se envía (el núcleo rellena
 * por proyecto y checkpoint). Acepta coma decimal. Devuelve `undefined` si no hay ninguno. Cada fallo va a `bad` con el
 * campo `sampling.<campo>` o `sampling.subTalker.<campo>` y el código `number` (no es un número), `integer` o `range`
 * (con {min, max, exclusive}); mismos rangos que el esquema.
 */
function samplingFromFields(raw, bad) {
  if (!raw || typeof raw !== 'object') return undefined;
  const read = (values, names, prefix) => {
    const out = {};
    for (const name of names) {
      const text = String(values[name] ?? '').trim();
      if (!text) continue;
      const field = `${prefix}${name}`;
      const range = SAMPLING_RANGES[name];
      if (!/^-?\d+([.,]\d+)?$/.test(text)) { bad(field, 'number'); continue; }
      const n = Number(text.replace(',', '.'));
      if (range.integer && !Number.isInteger(n)) bad(field, 'integer');
      else if (n > range.max || (range.exclusive ? n <= range.min : n < range.min)) bad(field, 'range', { min: range.min, max: range.max, exclusive: !!range.exclusive });
      else out[name] = n;
    }
    return out;
  };
  const sampling = read(raw, SAMPLING_FIELDS, 'sampling.');
  const sub = read(raw.sub || {}, SUB_TALKER_FIELDS, 'sampling.subTalker.');
  if (Object.keys(sub).length) sampling.subTalker = sub;
  if (raw.greedy === 'true' || raw.greedy === 'false') sampling.greedy = raw.greedy === 'true';
  return Object.keys(sampling).length ? sampling : undefined;
}

function voiceKey(f, order, existingKeys, bad) {
  const key = String(f.key ?? '').trim();
  if (!key) bad('key', 'required');
  else if (!KEY_PATTERN.test(key)) bad('key', 'pattern');
  else if (key.length > MAX_KEY) bad('key', 'too_long', { max: MAX_KEY });
  else if (hasKey(existingKeys, key)) bad('key', 'key_exists');
  order.key = key;
}

const hasKey = (keys, key) => !!keys && (keys instanceof Set ? keys.has(key) : Array.isArray(keys) && keys.includes(key));
