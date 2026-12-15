/* Nuevo en gvoice (no copiado de gimg) (F5.4; la tarjeta de intento de gimg es de imágenes). Una toma de un pedido:
   reproductor (`<audio>` nativo, sin controles propios del navegador: el botón y la forma de onda lo manejan), forma de
   onda, estado (nueva, candidata, descartada), nota, huellas (solo en `voice`) y «Elegir». La toma elegida lleva visto y
   texto («✓ Elegida») y un subrayado, nunca solo color. La tarjeta se crea una vez y `update()` repinta lo que cambia sin
   tocar el audio ni la nota que se está escribiendo. Las pruebas sin oído de la toma (0.4.2: métricas y avisos de
   `checks`) salen bajo la forma de onda, con los mismos avisos que la ficha de diseño. La ficha de escucha (0.4.3: una
   fila por criterio con sí / no / sin oír, y una nota) va debajo de las acciones; `actions.rate(take, {marks, note})` la
   guarda. Un «no» en un criterio eliminatorio se marca con texto y símbolo, no solo con color. Las acciones (`mark`, `note`, `choose`) las pone la vista. */

import { h, mmss, replace } from '../dom.js';
import { t } from '../i18n.js';
import { api } from '../api.js';
import { busy } from '../async-guard.js';
import { icon } from './icons.js';
import { createWaveform } from './waveform.js';
import { bucketsFor, canChoose, canMakePrints, hasAudio, isEligible, isPlayable, isPrintTake, isSampleTake, LISTENING_MARKS, listeningRows, printStates, takeChecks, takeState } from '../take-model.js';
import { warningList } from './sheet-warnings.js';

const PRINT_KEY = { done: 'ui.take.print.done', running: 'ui.take.print.running', queued: 'ui.take.print.queued', pending: 'ui.take.print.pending' };
const PRINT_MARK = { done: '✓', running: '…', queued: '…', pending: '○' };

const VERDICT_CHIP = { pass: '.chip-fill-ok', fail: '.chip-bad', error: '.chip-bad', unchecked: '.chip-warn', off: '.chip-warn' };

/** El código de un motivo o aviso del filtro en el idioma; uno sin texto se muestra tal cual, con su detalle. */
function filterReason({ code, detail }) {
  const key = `ui.take.reason.${code}`;
  const name = t(key);
  return [name === key ? code : name, detail].filter(Boolean).join(': ');
}

const MARK_KEY = { yes: 'ui.take.mark.yes', no: 'ui.take.mark.no', null: 'ui.take.mark.unheard' };

/** takeCard({project, key, type, models, actions: {mark, note, rate, choose}, onPlay, alive}) → {node, id, update, load, toggle,
    pause, focus, destroy, audio}. `onPlay(card)` avisa de que esta toma empieza a sonar (la vista pausa las demás). */
export function takeCard({ project, key, type, models = [], actions, onPlay = () => {}, alive = () => true }) {
  let take = null; let order = null; let entries = [];
  let url = null; let srcReady = null; let peaksStarted = false; let pendingAt = null; let destroyed = false; let dirty = false; let raf = null;
  let durationMs = 0;

  const audio = h('audio', { preload: 'none' });
  const status = h('div.take-status', { aria: { live: 'polite' } });
  const title = h('h3.take-title');
  const badges = h('span.row.take-badges');
  const meta = h('div.take-meta.hint');
  const time = h('span.take-time.mono', { aria: { hidden: true } }, '0:00 / —');
  const playLabel = h('span');
  const playIcon = h('span.btn-icon-slot');
  const play = h('button.btn.take-play', { type: 'button', onclick: () => toggle() }, playIcon, playLabel);
  const wave = createWaveform({
    label: '', onSeek: (f) => seek(f),
    valueText: (f) => `${mmss(f * totalMs())} / ${mmss(totalMs())}`,
  });
  const noAudio = h('p.hint.take-noaudio', {}, t('ui.take.noAudio'));
  const checksBox = h('div.take-checks', { hidden: true });
  const filterBox = h('div.take-filter', { hidden: true });
  const prints = type === 'voice' ? h('div.take-prints') : null;
  const candidateBtn = h('button.btn.btn-toggle', { type: 'button', onclick: () => toggleState('candidate') }, t('ui.take.markCandidate'));
  const discardBtn = h('button.btn.btn-toggle.btn-danger-toggle', { type: 'button', onclick: () => toggleState('discarded') }, h('span', { aria: { hidden: true } }, '✗ '), t('ui.take.markDiscard'));
  const chooseLabel = h('span', {}, t('ui.take.choose'));
  const chooseBtn = h('button.btn.btn-primary', { type: 'button', onclick: () => choose() }, icon('check'), ' ', chooseLabel);
  const why = h('p.hint.take-why');
  const noteId = `note-${Math.random().toString(36).slice(2, 8)}`;
  const noteBox = h('textarea', { id: noteId, rows: 2, maxlength: 2000, oninput: () => { dirty = true; saveBtn.disabled = false; } });
  const saveBtn = h('button.btn', { type: 'button', disabled: true, onclick: () => saveNote() }, t('ui.take.noteSave'));
  noteBox.addEventListener('change', () => { if (dirty) saveNote(); });
  // ficha de escucha: las filas se crean una vez por lista de criterios y `update()` solo cambia su estado
  const listeningId = `lis-${Math.random().toString(36).slice(2, 8)}`;
  const listeningSummary = h('p.hint.take-listening-summary');
  const listeningRowsBox = h('div.listening-rows');
  const listeningNoteBox = h('textarea', { id: `${listeningId}-note`, rows: 2, maxlength: 2000, oninput: () => { lisDirty = true; lisSave.disabled = false; } });
  const lisSave = h('button.btn', { type: 'button', disabled: true, onclick: () => saveListeningNote() }, t('ui.take.listeningNoteSave'));
  listeningNoteBox.addEventListener('change', () => { if (lisDirty) saveListeningNote(); });
  const listeningBox = h('section.take-listening', { aria: { labelledby: `${listeningId}-h` } },
    h('h4', { id: `${listeningId}-h` }, t('ui.take.listening')), h('p.hint', {}, t('ui.take.listeningHint')),
    listeningSummary, listeningRowsBox,
    h('div.field.take-note', {}, h('label', { for: `${listeningId}-note` }, t('ui.take.listeningNote')), listeningNoteBox, h('div.row', {}, lisSave)));
  let lisDirty = false; let lisSig = null; let lisRows = new Map();
  const node = h('article.take-card', { tabindex: -1, data: { take: '' } },
    h('div.row-between', {}, title, badges), meta,
    h('div.take-player', {}, play, time), wave.node, noAudio, audio, status, filterBox, checksBox, prints,
    h('div.row.take-actions', {}, chooseBtn, candidateBtn, discardBtn), why,
    h('div.field.take-note', {}, h('label', { for: noteId }, t('ui.take.note')), noteBox, h('div.row', {}, saveBtn)),
    listeningBox);

  const mark = busy(async (state) => { await actions.mark(take, state); });
  const choose = busy(async () => { await actions.choose(take); });
  const saveNote = busy(async () => {
    const sent = noteBox.value;
    // what was typed while the request was in flight stays dirty (and unsaved), and `update()` does not overwrite it
    if (await actions.note(take, sent) && noteBox.value === sent) { dirty = false; saveBtn.disabled = true; }
  });
  // una marca a la vez por tarjeta; pulsar la que ya está puesta no pide nada
  const rateMark = busy(async (id, mark) => { await actions.rate(take, { marks: { [id]: mark } }); });
  const saveListeningNote = busy(async () => {
    const sent = listeningNoteBox.value;
    if (await actions.rate(take, { note: sent }) && listeningNoteBox.value === sent) { lisDirty = false; lisSave.disabled = true; }
  });
  /** Same path as the buttons (one request at a time per card, the current state read when it runs). */
  const toggleState = (state) => mark(take.state === state ? 'new' : state);
  const mayChoose = () => canChoose(order, take) || canMakePrints(order, take, models, entries);
  const chooseIfAllowed = () => (take && mayChoose() ? choose() : undefined);

  /** Pinta la ficha de escucha de la toma: crea las filas si cambió la lista de criterios y, si no, solo su estado. */
  function paintListening() {
    const rows = listeningRows(take);
    listeningBox.hidden = !rows.length;
    const sig = rows.map((r) => `${r.id}|${r.label}|${r.eliminatory}`).join('\n');
    if (sig !== lisSig) {
      lisSig = sig; lisRows = new Map();
      replace(listeningRowsBox, rows.map((r) => {
        const labelId = `${listeningId}-${r.id}`;
        const buttons = new Map(LISTENING_MARKS.map((m) => [String(m), h('button.btn.btn-toggle', {
          type: 'button', aria: { pressed: 'false', label: t('ui.take.listeningMark', { criterion: r.label, mark: t(MARK_KEY[m]) }) },
          onclick: () => { const cur = listeningRows(take).find((x) => x.id === r.id); if (!cur || cur.mark !== m) rateMark(r.id, m); },
        }, t(MARK_KEY[m]))]));
        const failed = h('p.field-error.listening-failed', { hidden: true }, h('span', { aria: { hidden: true } }, '✗ '), t('ui.take.listeningFailed'));
        const row = h('div.listening-row', { role: 'group', aria: { labelledby: labelId }, data: { criterion: r.id } },
          h('div.row-between', {}, h('span.listening-label', { id: labelId }, r.label, r.eliminatory ? h('span.chip', {}, t('ui.take.listeningEliminatory')) : null),
            h('div.row.listening-marks', {}, [...buttons.values()])), failed);
        lisRows.set(r.id, { row, buttons, failed });
        return row;
      }));
    }
    for (const r of rows) {
      const view = lisRows.get(r.id);
      for (const [m, b] of view.buttons) b.setAttribute('aria-pressed', String(m === String(r.mark)));
      view.row.classList.toggle('is-failed', r.failed);
      view.failed.hidden = !r.failed;
    }
    const sum = take.listeningSummary;
    listeningSummary.textContent = sum ? t('ui.take.listeningSummary', { yes: sum.yes, total: sum.total, no: sum.no }) : t('ui.take.listeningNone');
    if (!lisDirty) listeningNoteBox.value = typeof take.listeningNote === 'string' ? take.listeningNote : '';
  }

  const totalMs = () => (Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration * 1000 : durationMs || (take && take.audioMs) || 0);
  function paintTime() {
    const cur = (pendingAt !== null ? pendingAt : audio.currentTime || 0) * 1000;
    const total = totalMs();
    time.textContent = `${mmss(cur)} / ${total ? mmss(total) : '—'}`;
    wave.setProgress(total ? cur / total : 0);
  }
  function setPlaying(on) {
    replace(playIcon, icon(on ? 'pause' : 'play'));
    playLabel.textContent = t(on ? 'ui.take.pause' : 'ui.take.play');
    play.setAttribute('aria-label', `${t(on ? 'ui.take.pause' : 'ui.take.play')} · ${t('ui.take.title', { id: take ? take.id : '' })}`);
    node.classList.toggle('is-playing', on);
  }
  function tick() {
    paintTime();
    raf = audio.paused || typeof requestAnimationFrame !== 'function' ? null : requestAnimationFrame(tick);
  }
  function showError(msg) { replace(status, h('p.field-error', { role: 'alert' }, '✗ ', msg)); }
  function clearError() { replace(status); }

  audio.addEventListener('play', () => { setPlaying(true); onPlay(card); if (typeof requestAnimationFrame === 'function' && raf === null) raf = requestAnimationFrame(tick); });
  const stopped = () => { setPlaying(false); paintTime(); if (raf !== null && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(raf); raf = null; };
  audio.addEventListener('pause', stopped);
  audio.addEventListener('ended', () => { stopped(); });
  // a seek asked for before the first play (no `src` yet) is applied once the audio knows its duration
  audio.addEventListener('loadedmetadata', () => { if (pendingAt !== null) { const at = pendingAt; pendingAt = null; audio.currentTime = at; } });
  for (const ev of ['timeupdate', 'loadedmetadata', 'durationchange', 'seeked']) audio.addEventListener(ev, paintTime);
  audio.addEventListener('error', () => { if (audio.getAttribute('src')) showError(t('ui.take.audioError')); });

  function seek(f) {
    if (!isPlayable(take)) return;
    const total = totalMs();
    if (!total) return;
    // without `src` the browser forgets a position set now when the source is assigned: remember it
    if (!audio.src) pendingAt = f * total / 1000; else audio.currentTime = f * total / 1000;
    paintTime();
  }

  async function toggle() {
    if (!take || !isPlayable(take) || destroyed) return;
    if (!audio.paused) { audio.pause(); return; }
    load();
    const ready = await srcReady;
    if (!ready || destroyed || !alive() || !isPlayable(take)) return;
    clearError();
    try { await audio.play(); } catch (e) { if (alive() && !destroyed) showError(t('ui.take.audioError')); }
  }

  /** Pide el audio (URL para el `<audio>`) y los picos, con la tarjeta ya en el documento (hace falta su ancho). Se puede
      llamar cuantas veces haga falta: cada pieza se pide una vez, y la URL se vuelve a pedir si falló. */
  function load() {
    if (!take || !isPlayable(take) || destroyed) return;
    if (!srcReady) {
      const mine = srcReady = api.audioUrl(project, key, take.id).then((u) => {
        if (destroyed || !alive() || srcReady !== mine) { api.revokeAudioUrl(u); return null; }
        url = u; audio.src = u;
        return u;
      }).catch(() => { if (srcReady === mine) srcReady = null; if (alive() && !destroyed) showError(t('ui.take.audioError')); return null; });
    }
    if (peaksStarted) return;
    peaksStarted = true;
    api.peaks(project, key, take.id, bucketsFor(wave.width())).then((r) => {
      if (destroyed || !alive() || !isPlayable(take)) return;
      durationMs = r.audioMs || durationMs;
      wave.setPeaks(r.peaks);
      paintTime();
    }).catch(() => { if (alive() && !destroyed && !status.firstChild) replace(status, h('p.field-error', {}, '✗ ', t('ui.take.peaksError'))); }); // never over an audio error
  }

  /** Suelta el audio y la onda de una toma que ya no se puede oír (el filtro volvió a juzgarla). */
  function release() {
    if (!audio.paused) audio.pause();
    audio.removeAttribute('src');
    if (typeof audio.load === 'function') audio.load();   // drop the media resource, not only the attribute
    if (url) api.revokeAudioUrl(url);
    url = null; srcReady = null; pendingAt = null;
    if (peaksStarted) wave.setPeaks([]);
    peaksStarted = false;
  }

  function paintFilter() {
    const verdict = (take.gate && take.gate.verdict) || null;
    filterBox.hidden = !verdict;
    const check = take.check || {};
    const items = [...(check.reasons || []), ...(check.warnings || [])];
    replace(filterBox, ...(!verdict ? [] : [
      h('div.row', {}, h('b.label', {}, t('ui.take.filter')), h(`span.chip${VERDICT_CHIP[verdict] || ''}`, {}, t(`ui.take.verdict.${verdict}`))),
      items.length ? h('ul.take-filter-reasons', {}, items.map((r) => h('li', {}, filterReason(r)))) : null,
      take.forced ? h('p.hint', {}, t('ui.take.filterForced')) : null]));
  }

  function update(nextTake, view = {}) {
    take = nextTake;
    order = view.order || order;
    entries = view.entries || entries;
    const state = takeState(order, take);
    const chosen = state === 'chosen';
    const sample = isSampleTake(take);
    node.dataset.take = String(take.id);
    node.setAttribute('aria-label', t('ui.take.title', { id: take.id }));
    node.classList.toggle('is-chosen', chosen);
    node.classList.toggle('is-discarded', state === 'discarded');
    wave.node.setAttribute('aria-label', t('ui.take.seek', { id: take.id }));
    replace(title, t('ui.take.title', { id: take.id }));
    replace(badges,
      sample ? h('span.chip.chip-accent', {}, t('ui.take.sample')) : null,
      chosen ? h('span.chip.chip-fill-ok', {}, h('span', { aria: { hidden: true } }, '✓ '), t('ui.take.chosen')) : null,
      take.state === 'discarded' ? h('span.chip.chip-bad', {}, '✗ ', t('ui.take.state.discarded'))
        : h('span.chip' + (take.state === 'candidate' ? '.chip-accent' : ''), {}, t(take.state === 'candidate' ? 'ui.take.state.candidate' : 'ui.take.state.new')));
    // la toma de muestra no tiene semilla ni instrucción: se marca «Muestra» y lleva el origen y la licencia del pedido
    const origin = (order && order.sample) || {};
    replace(meta, [sample && origin.source ? t('ui.take.sampleSource', { source: origin.source }) : null,
      sample && origin.license ? t('ui.take.sampleLicense', { license: origin.license }) : null,
      !sample && take.seed !== undefined && take.seed !== null ? t('ui.take.seed', { seed: take.seed })
        : (take.origin === 'clip' || isPrintTake(take) ? t('ui.take.noSeed') : null),
      hasAudio(take) ? mmss(take.audioMs) : null, take.device || null].filter(Boolean).join(' · '));
    const audible = isPlayable(take);
    if (!audible) release();
    play.hidden = !audible; time.hidden = !audible; wave.node.hidden = !audible; noAudio.hidden = audible;
    setPlaying(!audio.paused);
    paintTime();
    candidateBtn.setAttribute('aria-pressed', String(take.state === 'candidate'));
    discardBtn.setAttribute('aria-pressed', String(take.state === 'discarded'));
    discardBtn.disabled = chosen;
    const makePrints = canMakePrints(order, take, models, entries);
    chooseBtn.hidden = chosen && !makePrints;
    chooseBtn.disabled = !mayChoose();
    replace(chooseLabel, t(makePrints ? 'ui.take.makePrints' : 'ui.take.choose'));
    replace(noAudio, t(isPrintTake(take) ? 'ui.take.printOnly' : hasAudio(take) ? 'ui.take.notPlayable' : 'ui.take.noAudio'));
    replace(why, chosen ? null : state === 'discarded' ? t('ui.take.chooseDiscarded') : !audible && !isPrintTake(take) ? t(hasAudio(take) ? 'ui.take.chooseFiltered' : 'ui.take.chooseNoAudio') : audible && !isEligible(take) ? t('ui.take.chooseForcedOnly') : null);
    why.hidden = !why.firstChild;
    paintFilter();
    const checks = takeChecks(take);
    checksBox.hidden = !checks;
    replace(checksBox, ...(!checks ? [] : [h('b.label', {}, t('ui.take.checks')),
      checks.error ? h('p.hint', {}, t('ui.take.checksError', { code: checks.error }))
        : h('p.hint.take-metrics', {}, checks.metrics ? t('ui.take.checksMetrics', checks.metrics) : ''),
      checks.warnings.length ? warningList(checks.warnings) : (checks.error ? null : h('p.take-checks-ok', {}, h('span', { aria: { hidden: true } }, '✓ '), t('ui.take.checksOk')))]));
    if (prints) {
      replace(prints, h('b.label', {}, t('ui.take.prints')),
        h('ul.take-print-list', {}, printStates(take, models, entries).map((p) => h('li.print.print-' + p.status, {}, h('span', { aria: { hidden: true } }, PRINT_MARK[p.status] + ' '), t(PRINT_KEY[p.status], { model: p.model })))),
        chosen || isPrintTake(take) ? null : h('p.hint', {}, t('ui.take.printsHint')));
    }
    if (!dirty) noteBox.value = take.note || '';
    paintListening();
  }

  function pause() { if (!audio.paused) audio.pause(); }
  function focus() { node.focus(); }
  function destroy() {
    destroyed = true;
    if (raf !== null && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(raf);
    raf = null;
    try { audio.pause(); } catch { /* sin reproductor real */ }
    audio.removeAttribute('src');
    if (url) api.revokeAudioUrl(url);
    url = null;
    wave.destroy();
  }

  const card = { node, get id() { return take && take.id; }, audio, update, load, toggleState, choose: chooseIfAllowed, toggle, pause, focus, destroy, play: () => (audio.paused ? toggle() : undefined), seek };
  return card;
}
