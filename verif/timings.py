#!/usr/bin/env python3
"""Tiempos de cada sonido de un texto conocido, como motor externo: ``<venv>/bin/python verif/timings.py --model
<carpeta>`` (P-59774g; método y cifras en docs/investigacion/2026-12-25-tiempos-por-sonido.md).

Lee de stdin::

    {"version": 1, "items": [{"id", "audio", "words": [[sonido, ...], ...]}]}

con una lista de sonidos por palabra y por sonido ``{"phone": nombre, "symbols": [...], "stop": bool}``: `symbols` son
los símbolos del reconocedor que cuentan como ese sonido, sin marcas de acento ni de duración (el plegado es cosa de
quien llama), `stop` dice si es oclusiva o africada y `phone` solo distingue dos sonidos seguidos iguales. Un símbolo
que no está en el ``vocab.json`` no cuenta; un sonido sin ninguno puntúa FLOOR. Escribe en stdout::

    {"version": 1, "results": [{"id", "duration_s", "words": [[[inicio_s, fin_s, oído], ...], ...],
                                "outside_speech_s"}],
     "stats": {"load_s", "infer_s", "peak_rss_mb"}}

con los tiempos en el orden pedido, `oído` si la log-probabilidad en el pico llega a HEARD y `outside_speech_s` el habla
(por encima del umbral de silencio) del hueco entre palabras, o antes o después de ellas, que más tiene. Si el texto no
cabe en el audio (menos tramas que sonidos), `words` es ``null``. Como `phonemes.py`: sin red, sin salida a medias, y
`gvoice` no importa nada de aquí."""
import argparse
import json
import resource
import sys
import time

import phonemes

FRAME_S = phonemes.HOP / phonemes.SR  # una trama del reconocedor
STEP = 80  # muestras entre las tramas acústicas: 5 ms
STEP_S = STEP / phonemes.SR
WINDOW = 256  # muestras de una trama acústica: 16 ms
BANDS = 26
FLOOR, HEARD = -12.0, -6.0
SILENCE_DB = 33.0  # por debajo del percentil 95 del nivel
SILENCE_S, SILENCE_STOP_S = 0.09, 0.15  # pausa entre palabras; la segunda, si la siguiente empieza por oclusiva
PRIOR = 80.0  # tirón del corte hacia el punto medio entre los dos picos
MARKS = str.maketrans("", "", "ˈˌːˑ:\u0329")  # acento, duración y silábica
BLOCK = 4096  # tramas de la FFT, y candidatos de la programación dinámica, que se calculan a la vez


def classes(words, tokens):
    """Por sonido, los índices del vocabulario que cuentan como él."""
    by_symbol = {}
    for i, token in enumerate(tokens):
        if i and not (token.startswith("<") and token.endswith(">")):
            by_symbol.setdefault(token.translate(MARKS), []).append(i)
    return [sorted({i for symbol in sound["symbols"] for i in by_symbol.get(symbol, ())})
            for word in words for sound in word]


def viterbi(lp, names, groups):
    """CTC forzado de los sonidos `names` (con los índices `groups`) sobre `lp`: por sonido ``(trama del pico,
    puntuación en ella)``, o ``None`` si no caben."""
    import numpy as np
    frames, count = len(lp), len(names)
    states = 2 * count + 1
    columns, column = {}, np.zeros(states, int)  # el blanco es la columna 0; una por grupo distinto
    for i, group in enumerate(groups):
        column[2 * i + 1] = columns.setdefault(tuple(group), len(columns) + 1)
    table = np.empty((frames, len(columns) + 1))
    table[:, 0] = lp[:, 0]
    for group, at in columns.items():
        table[:, at] = np.maximum(np.logaddexp.reduce(lp[:, list(group)], axis=1), FLOOR) if group else FLOOR
    best = np.full(states, -np.inf)
    best[:2] = table[0, column[:2]]
    back = np.zeros((frames, states), "int8")  # cuántos estados se avanzó
    same = np.array([i > 0 and names[i] == names[i - 1] for i in range(count)])
    for t in range(1, frames):
        one = np.r_[-np.inf, best[:-1]]
        two = np.r_[-np.inf, -np.inf, best[:-2]]
        two[0::2] = -np.inf  # solo se salta un blanco, entre dos sonidos distintos
        two[1::2][same] = -np.inf
        moves = np.stack([best, one, two])
        back[t] = moves.argmax(0)
        best = moves.max(0) + table[t, column]
    if max(best[-1], best[-2]) == -np.inf:
        return None
    state = states - 1 if best[-1] >= best[-2] else states - 2
    path = np.zeros(frames, int)
    for t in range(frames - 1, -1, -1):
        path[t] = state
        state -= int(back[t, state])
    out = []
    for i in range(count):
        inside = np.flatnonzero(path == 2 * i + 1)
        scores = table[inside, column[2 * i + 1]]
        out.append((int(inside[scores.argmax()]), float(scores.max())))
    return out


def features(samples):
    """``(bandas mel logarítmicas, nivel en dB)`` cada 5 ms de `samples` (16 kHz, mono, de -1 a 1)."""
    import numpy as np
    raw = np.clip(samples * 32767.0, -32768, 32767).astype("int16") / 32768.0
    sharp = np.r_[raw[:1], raw[1:] - 0.97 * raw[:-1]]
    frames = len(raw) // STEP + 1

    def framed(signal):  # una vista: no copia el audio por trama
        padded = np.r_[np.zeros(WINDOW // 2), signal, np.zeros(WINDOW)]
        return np.lib.stride_tricks.sliding_window_view(padded, WINDOW)[::STEP][:frames]

    mel = 2595 * np.log10(1 + np.array([60.0, 7800.0]) / 700)
    edges = 700 * (10 ** (np.linspace(mel[0], mel[1], BANDS + 2) / 2595) - 1)
    hz = np.arange(257) * phonemes.SR / 512
    bank = np.stack([np.clip(np.minimum((hz - edges[i]) / (edges[i + 1] - edges[i]),
                                        (edges[i + 2] - hz) / (edges[i + 2] - edges[i + 1])), 0, None)
                     for i in range(BANDS)])
    spectral, level, hann = framed(sharp), framed(raw), np.hanning(WINDOW)
    bands, db = np.empty((frames, BANDS)), np.empty(frames)
    for first in range(0, frames, BLOCK):
        part = slice(first, first + BLOCK)
        bands[part] = np.log(np.abs(np.fft.rfft(spectral[part] * hann, 512)) ** 2 @ bank.T + 1e-6)
        db[part] = 10 * np.log10((level[part] ** 2).mean(1) + 1e-10)
    return bands, db


def pauses(quiet, first, last, least_s):
    """Los tramos ``(desde, hasta)`` en silencio de ``[first, last)`` que duran `least_s` o más."""
    found, i = [], first
    while i < last:
        if not quiet[i]:
            i += 1
            continue
        j = i
        while j < last and quiet[j]:
            j += 1
        if (j - i) * STEP_S >= least_s:
            found.append((i, j))
        i = j
    return found


def cut(bands, anchors, stops, first, last, start, end):
    """Los cortes entre los sonidos `first`..`last` de un tramo de habla de ``[start, end)``: ``{i: trama en que
    empieza i}``. Programación dinámica que deja cada trozo lo más uniforme posible; una oclusiva son dos trozos."""
    import numpy as np
    total = len(bands)
    sums = np.vstack([np.zeros(bands.shape[1]), np.cumsum(bands, 0)])
    squares = np.r_[0, np.cumsum((bands ** 2).sum(1))]

    def cost(x, y):  # suma de desviaciones de [x, y)
        size = np.maximum(y - x, 1)
        sum_ = sums[y] - sums[x]
        return squares[y] - squares[x] - (sum_ * sum_).sum(-1) / size

    cuts = []  # (candidatos, punto medio o None, sonido que empieza ahí o None entre cierre y suelta)
    for i in range(first, last + 1):
        if i > first:
            low = anchors[i - 1] + 1
            cuts.append((np.arange(low, max(anchors[i], low) + 1), (anchors[i - 1] + anchors[i]) / 2, i))
        if stops[i]:
            low = anchors[i - 1] + 2 if i > first else start + 1
            high = anchors[i + 1] if i < last else end - 1
            cuts.append((np.arange(low, max(high, low) + 1), None, None))
    x, best, back = np.array([start]), np.zeros(1), []
    for y, middle, _ in cuts + [(np.array([end]), None, None)]:
        y = np.clip(y, 0, total)
        chosen, value = [], []
        for at in range(0, len(y), 256):  # acota la memoria cuando hay muchos candidatos
            part = y[at:at + 256]
            xs, ys = np.meshgrid(x, part, indexing="ij")
            moves = best[:, None] + cost(np.minimum(xs, ys), ys) + (ys <= xs) * 1e9
            if middle is not None:
                moves = moves + PRIOR * ((part - middle) * STEP_S / 0.02) ** 2
            chosen.append(moves.argmin(0))
            value.append(moves.min(0))
        back.append(np.concatenate(chosen))
        best, x = np.concatenate(value), y
    out, k = {}, 0
    for j in range(len(cuts) - 1, -1, -1):
        k = back[j + 1][k]
        if cuts[j][2] is not None:
            out[cuts[j][2]] = int(np.clip(cuts[j][0][k], 0, total))
    return out


def align(lp, samples, seconds, words, tokens):
    """``(tiempos por palabra, habla fuera de las palabras en segundos)`` de `words` en el audio, o ``None`` si el
    texto no cabe. `lp` son las log-probabilidades del reconocedor y `samples` el audio a 16 kHz."""
    import numpy as np
    sounds = [sound for word in words for sound in word]
    if lp is None or not len(samples):
        return None
    found = viterbi(lp, [s["phone"] for s in sounds], classes(words, tokens))
    if found is None:
        return None
    count, lasts = len(sounds), np.cumsum([len(word) for word in words]) - 1
    stops = [s["stop"] for s in sounds]
    bands, db = features(samples)
    total = len(db)
    quiet = db < np.percentile(db, 95) - SILENCE_DB
    # la trama acústica del pico de cada sonido, separadas al menos 10 ms
    anchors = [int(round(((peak + 0.5) * FRAME_S + 0.0025) / STEP_S)) for peak, _ in found]
    for i in range(1, count):
        anchors[i] = max(anchors[i], anchors[i - 1] + 2)
    anchors = [min(a, total - 1) for a in anchors]
    before, after = pauses(quiet, 0, anchors[0], SILENCE_S), pauses(quiet, anchors[-1], total, SILENCE_S)
    starts, ends = [0] * count, [0] * count
    starts[0] = before[-1][1] if before else 0
    ends[-1] = after[0][0] if after else total
    stretches, first = [], 0
    for w in lasts[:-1]:
        inside = pauses(quiet, anchors[w], anchors[w + 1], SILENCE_STOP_S if stops[w + 1] else SILENCE_S)
        if inside:
            longest = max(inside, key=lambda r: r[1] - r[0])
            ends[w], starts[w + 1] = longest
            stretches.append((first, int(w)))
            first = int(w) + 1
    stretches.append((first, count - 1))
    for first, last in stretches:
        for i, at in cut(bands, anchors, stops, first, last, starts[first], ends[last]).items():
            starts[i] = ends[i - 1] = at

    word_first = [0] + [int(w) + 1 for w in lasts[:-1]]
    gaps = zip([0] + [ends[w] for w in lasts], [starts[i] for i in word_first] + [total])
    outside = max(int((~quiet[a:max(a, b)]).sum()) for a, b in gaps) * STEP_S

    times, previous, at = [], 0.0, 0
    for word in words:
        times.append([])
        for _ in word:
            start = min(max(starts[at] * STEP_S, previous), seconds)
            previous = min(max(ends[at] * STEP_S, start), seconds)
            times[-1].append([round(start, 4), round(previous, 4), bool(found[at][1] >= HEARD)])
            at += 1
    return times, round(outside, 3)


def parse(raw):
    """Los elementos del pedido; ValueError con el motivo si no cumple el contrato."""
    items = phonemes.parse(raw)
    for item in items:
        words = item.get("words")
        if not (isinstance(words, list) and words and all(isinstance(w, list) and w for w in words) and all(
                isinstance(s, dict) and isinstance(s.get("phone"), str) and type(s.get("stop")) is bool
                and isinstance(s.get("symbols"), list) and all(isinstance(x, str) for x in s["symbols"])
                for w in words for s in w)):
            raise ValueError("every item needs words: lists of sounds with phone, symbols and stop")
    return items


class Aligner:
    def __init__(self, folder):
        self.recognizer = phonemes.Recognizer(folder)

    def __call__(self, path, words):
        """El resultado de un audio, sin su id."""
        seconds, samples = phonemes.read_audio(path)
        found = align(self.recognizer.log_probs(samples), samples, seconds, words, self.recognizer.tokens)
        times, outside = found if found else (None, 0.0)
        return {"duration_s": round(seconds, 3), "words": times, "outside_speech_s": outside}


def main(argv=None, load=Aligner, stdin=None, stdout=None):
    args = argparse.ArgumentParser(description="times of the sounds of a known text in audio files")
    args.add_argument("--model", required=True, help="folder with the model, its config.json and vocab.json")
    folder = args.parse_args(argv).model
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    try:
        items = parse(stdin.read())
    except ValueError as exc:
        print("timings: bad input: %s" % exc, file=sys.stderr)
        return 2
    real, sys.stdout = sys.stdout, sys.stderr  # lo que impriman las librerías no ensucia el contrato
    try:
        start = time.monotonic()
        aligner = load(folder)
        loaded = time.monotonic()
        results = [dict(aligner(item["audio"], item["words"]), id=item["id"]) for item in items]
        stats = {"load_s": round(loaded - start, 2), "infer_s": round(time.monotonic() - loaded, 2),
                 "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}
    finally:
        sys.stdout = real
    document = {"version": 1, "results": results, "stats": stats}
    stdout.write((json.dumps(document, ensure_ascii=False) + "\n").encode("utf-8"))
    stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
