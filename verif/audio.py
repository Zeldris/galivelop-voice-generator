"""Medidas sobre el audio: chasquidos y ritmo (filtro.py), DNSMOS y carga a 16 kHz (verif.py) y nivel. Las librerías
pesadas se importan dentro de cada función.

Copiado de <datos>/engine/verif/filtro.py y verif.py (sha256 f7d04158 y 77f00b7a, 2026-12-10)."""
import subprocess

SR = 16000
INPUT_LEN = 144160  # 9.01 s: entrada fija del ONNX
P_OVR = [-0.06766283, 1.11546468, 0.04602535]
P_SIG = [-0.08397278, 1.22083953, 0.0052439]
P_BAK = [-0.13166888, 1.60915514, -0.39604546]


_sess = None


def load_audio16k(path):
    """WAV -> float32 mono 16 kHz (ffmpeg remuestrea)."""
    import numpy as np
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype="<f4").copy()


def chasquidos(wav):
    """Saltos de energía por encima de 8,5 kHz (+25 dB sobre la mediana con voz y +10 dB sobre la trama anterior).
    Calibrado el 2026-11-18 con escucha/gl-union/pasan/ (rechazados de oído por chasquidos)."""
    import numpy as np
    import soundfile as sf
    x, sr = sf.read(wav); x = x.mean(1) if x.ndim > 1 else x
    n, h = 512, 128
    fr = np.array([x[i:i+n] * np.hanning(n) for i in range(0, len(x) - n, h)])
    P = np.abs(np.fft.rfft(fr, axis=1)) ** 2; fq = np.fft.rfftfreq(n, 1 / sr)
    hi = 10 * np.log10(P[:, fq > 8500].sum(1) + 1e-12); tot = 10 * np.log10(P.sum(1) + 1e-12)
    med = np.median(hi[tot > tot.max() - 40])
    return [round(i * h / sr, 2) for i in range(1, len(hi)) if hi[i] > med + 25 and hi[i] > hi[i - 1] + 10]

def fluidez(wav):
    """Ritmo a trompicones: sílabas lentas (núcleos de la envolvente por segundo con voz) y mucho tiempo en pausas de 0,1-0,6 s
    (las uniones entre frases, de 0,6 s o más, no cuentan). Devuelve (sílabas/s con voz, fracción de pausa interna, motivos).
    Calibrado el 2026-11-18: matcha trompicón 5,94 y 0,196; humano gl 5,4-7,7 y <= 0,14; castellano aprobado (48) 5,6-7,9 y 0,07-0,21,
    y Celtia demo 6,0-7,2 y 0,08-0,13. Solo hay 3 negativos (el mismo audio); el margen en pausa frente al es aprobado es ~0,04."""
    import numpy as np
    import soundfile as sf
    x, sr = sf.read(wav); x = x.mean(1) if x.ndim > 1 else x
    n, h = int(.025 * sr), int(.01 * sr)
    fr = np.lib.stride_tricks.sliding_window_view(x, n)[::h] * np.hanning(n)
    P = np.abs(np.fft.rfft(fr, axis=1)) ** 2; fq = np.fft.rfftfreq(n, 1 / sr)
    e = 10 * np.log10(P[:, (fq > 200) & (fq < 4000)].sum(1) + 1e-10)
    voz = e > np.percentile(e, 95) - 30
    ix = np.where(voz)[0]; a, b = ix[0], ix[-1]
    pausas, i = [], a
    while i <= b:
        if voz[i]: i += 1; continue
        j = i
        while not voz[j]: j += 1
        pausas.append((j - i) / 100); i = j
    pausas = np.array(pausas)
    es_ = np.convolve(e, np.ones(5) / 5, "same")
    nuc = [p for p in range(2, len(es_) - 2) if voz[p] and es_[p] == es_[p - 2:p + 3].max()
           and es_[p] - max(es_[max(0, p - 25):p].min(), es_[p + 1:p + 26].min()) >= 3]
    hablado = (b - a) / 100 - pausas[pausas >= UNION].sum()
    silabas = len(nuc) / (voz[a:b + 1].sum() / 100)
    interna = pausas[(pausas >= .1) & (pausas < UNION)].sum() / hablado
    return silabas, interna, ([f"ritmo a trompicones ({silabas:.1f} sílabas/s con voz, {interna:.0%} en pausas internas)"]
                              if silabas < SIL_MIN and interna >= PAUSA_MAX else [])
SIL_MIN, PAUSA_MAX, UNION = 6.3, 0.16, 0.4
# UNION (2026-11-18): pausas >= 0,4 s son uniones de frase (gen.py pone 0,38 s + márgenes = 0,44-0,57 s); antes 0,6 s y la
# regla medía esas uniones como trompicón.
# Con UNION 0,4 no rechaza nada conocido (humano, es, demo, matcha): el trompicón de matcha era la «ó» mal (tabla).
def dnsmos_windows(x, model, win=2.0, hop=0.5):
    """Devuelve lista de (t_inicio, sig, bak, ovrl). Cada ventana de `win` s se repite (wrap) hasta 9,01 s."""
    import numpy as np, onnxruntime as ort
    global _sess
    if _sess is None:
        so = ort.SessionOptions(); so.intra_op_num_threads = 2
        _sess = ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])
    w, h = int(win * SR), int(hop * SR)
    if len(x) <= w:
        starts = [0]
    else:
        starts = list(range(0, len(x) - w + 1, h))
        if starts[-1] + w < len(x):
            starts.append(len(x) - w)
    res = []
    for s in starts:
        seg = x[s:s + w]
        seg = np.tile(seg, int(np.ceil(INPUT_LEN / len(seg))))[:INPUT_LEN]
        out = _sess.run(None, {"input_1": seg[None].astype("float32")})[0][0]
        sig, bak, ovr = out
        res.append((s / SR, float(np.polyval(P_SIG, sig)), float(np.polyval(P_BAK, bak)), float(np.polyval(P_OVR, ovr))))
    return res


def level(wav):
    """Nivel: voz (percentil 90 de la potencia en ventanas de 4 ms, dBFS) y fracción de muestras recortadas."""
    import numpy as np
    import soundfile as sf
    x, sr = sf.read(wav)
    x = x.mean(1) if x.ndim > 1 else x
    n = max(8, int(0.004 * sr))
    pw = (x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1) if len(x) >= n else np.zeros(1)
    return {"duration_s": round(len(x) / sr, 2),
            "speech_db": round(float(np.percentile(10 * np.log10(pw + 1e-12), 90)), 1),
            "clipped": round(float((np.abs(x) >= 0.999).mean()) if len(x) else 0.0, 5)}
