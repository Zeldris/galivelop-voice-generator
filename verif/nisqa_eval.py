"""NISQA y NISQA-TTS por tramos. Pesos NISQA: CC BY-NC-SA 4.0, uso interno de comprobación (no se distribuyen).

Copiado de <datos>/engine/verif/nisqa_eval.py (sha256 5d4ea152, 2026-12-10); `loudness` y `leveled` son de aquí."""
import csv
import os
import re
import subprocess
import sys
import tempfile

TARGET_LUFS = -23.0  # NISQA puntúa peor la misma toma si suena más alto (4,67 a -23 LUFS, 3,85 a -16; 2026-12-23)


def loudness(wav):
    """LUFS integrados; -70 o menos si es silencio o dura menos de lo que ebur128 sabe medir."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(wav), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, timeout=300).stderr
    return float(re.findall(r"\bI:\s*(-?(?:[\d.]+|inf|nan)) LUFS", err)[-1])


def leveled(wav, folder):
    """Copia de `wav` en `folder` a TARGET_LUFS, solo con ganancia; en coma flotante, para que subirla no la recorte."""
    level = loudness(wav)
    gain = TARGET_LUFS - level if level > -70 else 0.0
    out = os.path.join(folder, "nivel.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(wav), "-af", "volume=%.2fdB" % gain,
                    "-c:a", "pcm_f32le", out], check=True, timeout=300)
    return out


def evaluate(wav, nisqa_dir, timeout=1800):
    """{mos|noi|dis|col|tts_mos: {media, peor}} de un WAV, por tramos de 6 s."""
    import numpy as np
    import soundfile as sf
    env = dict(os.environ, OPENSSL_CONF="/dev/null")  # con el Python de uv, pandas revienta cargando libpkcs11
    wavs = [wav]
    with tempfile.TemporaryDirectory() as T:
        rows = []
        for i, w in enumerate(wavs):
            x, sr = sf.read(w); x = x.mean(1) if x.ndim > 1 else x
            L = 6 * sr; cuts = list(range(0, len(x), L))
            if len(cuts) > 1 and len(x) - cuts[-1] < 3 * sr: cuts.pop()
            for k, s in enumerate(cuts):
                e = cuts[k + 1] if k + 1 < len(cuts) else len(x); p = f"{T}/{i:04d}-{k:02d}.wav"
                sf.write(p, x[s:e], sr, subtype="FLOAT"); rows.append((p, w, round(s / sr, 1)))
        with open(f"{T}/t.csv", "w", newline="") as f:
            c = csv.writer(f); c.writerow(["deg"]); c.writerows([[r[0]] for r in rows])
        res = {}
        for wt, cols in [("nisqa", ["mos_pred", "noi_pred", "dis_pred", "col_pred"]), ("nisqa_tts", ["mos_pred"])]:
            os.makedirs(f"{T}/o-{wt}")
            subprocess.run([sys.executable, "run_predict.py", "--mode", "predict_csv", "--pretrained_model", f"weights/{wt}.tar",
                            "--csv_file", "t.csv", "--data_dir", T, "--csv_deg", "deg", "--num_workers", "0", "--bs", "4",
                            "--output_dir", f"{T}/o-{wt}"], cwd=nisqa_dir, env=env, timeout=timeout, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for r in csv.DictReader(open(f"{T}/o-{wt}/NISQA_results.csv")):
                for cname in cols:
                    res.setdefault(r["deg"], {})[("tts_mos" if wt == "nisqa_tts" else cname[:3])] = float(r[cname])
    tr = [res[p] for p, _, _ in rows]
    return {k: {"media": round(float(np.mean([t[k] for t in tr])), 3), "peor": round(float(min(t[k] for t in tr)), 3)}
            for k in ["mos", "noi", "dis", "col", "tts_mos"]}
