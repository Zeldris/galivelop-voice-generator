"""Detector de cortes en voz sintetizada (numpy + soundfile): click, abrupt, dropout, trunc_end, trunc_start y las
uniones de frase con corte.

Copiado de <datos>/engine/verif/cuts.py (sha256 7a4e63b5, 2026-12-10)."""
import numpy as np

FR = 0.004  # ventana de 4 ms


def _db(p):
    return 10 * np.log10(np.maximum(p, 1e-12))


def _frame_pow(x, n):
    """Potencia media de ventanas de n muestras, una por muestra de inicio (cumsum)."""
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    i = np.arange(0, len(x) - n + 1)
    return (c[i + n] - c[i]) / n   # pot[i] = media de x[i:i+n]


def detect(x, sr, joins=None, click_ratio=14.0, drop_db=25.0):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    peak = float(np.max(np.abs(x))) or 1.0
    n = max(8, int(FR * sr))
    pw = _frame_pow(x, n)                         # pw[i] = x[i:i+n]
    pdb = _db(pw)
    ref = float(np.percentile(pdb[::max(1, n // 2)], 90))   # nivel de habla (p90)
    speech = ref - 25.0                           # por debajo de esto es casi silencio
    ev = []

    # 1) clicks: segunda diferencia frente a su escala local (+-8 ms, sin el propio punto)
    d2 = np.abs(x[2:] - 2 * x[1:-1] + x[:-2])     # d2[k] corresponde a la muestra k+1
    w = int(0.008 * sr)
    cs = np.concatenate([[0.0], np.cumsum(d2 ** 2)])
    idx = np.arange(len(d2))
    lo, hi = np.maximum(idx - w, 0), np.minimum(idx + w + 1, len(d2))
    loc = np.sqrt(np.maximum((cs[hi] - cs[lo] - d2 ** 2) / np.maximum(hi - lo - 1, 1), 1e-18))
    ratio = d2 / loc
    cand = np.where((ratio > click_ratio) & (d2 > 0.02 * peak))[0]
    last = -10 ** 9
    for k in cand:
        if k - last > int(0.005 * sr):
            ev.append({"t": round((k + 1) / sr, 3), "type": "click", "score": round(float(ratio[k]), 1)})
            last = k
        elif ratio[k] > ev[-1]["score"]:
            ev[-1]["score"] = round(float(ratio[k]), 1)

    # 2) cortes de energia sin decaimiento: potencia 4 ms antes frente a 4 ms despues, y frente a los 20 ms previos
    step = max(1, n // 4)
    p20 = int(0.020 * sr)
    last_t = -1.0
    for j in range(p20, len(x) - 2 * n, step):
        before = pdb[j - n]                       # x[j-n:j]
        after = pdb[j]                            # x[j:j+n]
        if before < speech or before - after < drop_db:
            continue
        prior = _db(np.mean(x[j - p20:j - n] ** 2)) if p20 > n else before
        if before < prior - 8:                    # ya venia decayendo: final natural
            continue
        if after > speech - 10:
            continue
        # duracion del silencio posterior
        k = j
        lim = min(len(pdb) - 1, j + int(0.4 * sr))
        while k < lim and pdb[k] < speech:
            k += 1
        sil = (k - j) / sr
        typ = "dropout" if (sil < 0.08 and k < len(pdb) - 1 and pdb[k] >= speech) else "abrupt"
        t = j / sr
        if t - last_t > 0.03:
            ev.append({"t": round(t, 3), "type": typ, "score": round(float(before - after), 1), "silence_ms": round(sil * 1000)})
            last_t = t

    # 3) extremos del audio
    tail = float(_db(np.mean(x[-int(0.010 * sr):] ** 2)))
    if tail > ref - 22:
        ev.append({"t": round(len(x) / sr, 3), "type": "trunc_end", "score": round(tail - ref, 1)})
    head = float(_db(np.mean(x[:int(0.010 * sr)] ** 2)))
    if head > ref - 22:
        ev.append({"t": 0.0, "type": "trunc_start", "score": round(head - ref, 1)})
    ev.sort(key=lambda e: e["t"])

    out = {"n": len(ev), "speech_db": round(ref, 1), "events": ev}

    # 4) informe por union de frase. Una union es (t0, t1): el silencio donde cae (o un instante t0 == t1).
    if joins:
        jr = []
        for jn in joins:
            t0, t1 = (jn, jn) if not isinstance(jn, (list, tuple)) else jn
            j0, j1 = int(round(t0 * sr)), int(round(t1 * sr))
            a = float(_db(np.mean(x[max(0, j0 - n):j0] ** 2))) - ref if j0 > 0 else None
            b = float(_db(np.mean(x[j1:j1 + n] ** 2))) - ref
            near = [e for e in ev if t0 - 0.03 <= e["t"] <= t1 + 0.03 and e["type"] not in ("trunc_end", "trunc_start")]
            jr.append({"t0": round(t0, 3), "t1": round(t1, 3), "pause_ms": round((t1 - t0) * 1000),
                       "before_db": None if a is None else round(a, 1), "after_db": round(b, 1),
                       "events": [e["type"] for e in near], "cut": bool(near)})
        out["joins"] = jr
        out["joins_with_cut"] = sum(1 for r in jr if r["cut"])
    return out


def split_sentences(text):
    """Igual que gen.split_text_into_sentences (frases por .:?!)."""
    import re
    text = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.findall(r"[^.:?!]+[.:?!]|[^.:?!]+$", text, flags=re.S) if s.strip()]


def joins_from_text(wav, text, min_ms=200):
    """Estima las uniones de frase: cada union cae en uno de los N-1 silencios mas largos (>= min_ms), N = frases de
    `text`. Devuelve [(t0, t1)] de esos silencios (puede dar menos de N-1 si falta pausa)."""
    import soundfile as sf
    nsent = len(split_sentences(text))
    if nsent < 2:
        return []
    x, sr = sf.read(wav, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    n = int(0.005 * sr)
    pw = _frame_pow(x, n)[::n]
    d = _db(pw)
    low = d < np.percentile(d, 95) - 35
    sil, i = [], 0
    while i < len(low):
        if low[i]:
            j = i
            while j < len(low) and low[j]:
                j += 1
            if (j - i) * 5 >= min_ms and i > 0 and j < len(low) - 1:   # solo internos (no el inicio ni el final)
                sil.append((i * 0.005, j * 0.005))
            i = j
        else:
            i += 1
    sil.sort(key=lambda s: s[0] - s[1])
    return sorted(sil[:nsent - 1])


def detect_file(path, text):
    """Cortes del WAV `path`, con las uniones de frase estimadas desde `text`."""
    import soundfile as sf
    joins = joins_from_text(path, text)
    x, sr = sf.read(path, dtype="float32")
    return detect(x, sr, joins)
