#!/usr/bin/env python3
"""Filtro de tomas como motor externo: ``<venv>/bin/python verif/gvoice_check.py``.

Lee de stdin ``{"version": 1, "items": [{"id", "audio", "text", "locale"}]}`` y escribe en stdout los veredictos
(``gvoice/schemas/check-result.schema.json``). Una entrada que no cumple el contrato sale con 2 y el motivo por stderr.
`gvoice` no importa nada de aquí. Las librerías pesadas se cargan solo cuando una medida las necesita.

Rutas: datos como `gvoice` (``GVOICE_DATA_HOME``); filtro en ``<datos>/engine/verif`` (``GVOICE_VERIF_HOME``);
``GVOICE_WHISPER_CLI``, ``GVOICE_WHISPER_MODEL`` (es, en) y ``GVOICE_WHISPER_MODEL_GL``."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import rules  # noqa: E402
import wer as wer_mod  # noqa: E402
from gvoice import paths  # noqa: E402

VERIFIER = "gvoice_check/1"
# WER máximo por lengua: es, el del contrato de 0.3.0; gl y en, el de filtro.py.
WER_MAX = {"es": 0.08, "gl": 0.15, "en": 0.15}
OVRL_MIN = 2.7
# Sin calibrar con juicios de oído (el contrato pide «nivel» sin cifra): voz casi inaudible o recortada.
SPEECH_DB_MIN, CLIPPED_MAX = -35.0, 0.001
PPM_MIN = 133  # gl, palabras por minuto: por debajo suena deletreado (lote_gl.py, 2026-12-01)
TIMEOUT = 1800  # un ASR o NISQA colgado no para la cola


class Missing(Exception):
    """Falta un modelo, una herramienta o el audio: la comprobación `code` no se puede hacer."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code, self.detail = code, detail


def language(locale):
    """es, gl o en; None si el filtro no sabe juzgar esa variante."""
    if locale == "es-ES":
        return "es"
    base = locale.split("-")[0]
    return base if base in ("gl", "en") else None


def verif_home():
    explicit = os.environ.get("GVOICE_VERIF_HOME")
    return Path(explicit) if explicit else paths.engine_dir() / "verif"


def need(path, code, what):
    if not Path(path).exists():
        raise Missing(code, "%s not found: %s" % (what, path))
    return str(path)


def need_ffmpeg(code):
    if not shutil.which("ffmpeg"):
        raise Missing(code, "ffmpeg not found")


class Backend:
    """Las medidas reales. Los tests la sustituyen por una de pega."""

    def level(self, wav):
        import audio
        return audio.level(wav)

    def transcribe(self, wav, lang):
        """whisper.cpp: es en CPU (con el que se aprobó el castellano); gl y en con Vulkan y sin haz."""
        builds = ["build", "build-vk"] if lang == "es" else ["build-vk", "build"]
        clis = [paths.engine_dir() / "whisper.cpp" / b / "bin" / "whisper-cli" for b in builds]
        cli = os.environ.get("GVOICE_WHISPER_CLI") or next((c for c in clis if c.exists()), clis[0])
        folder = paths.models_dir() / "whisper"
        if lang == "gl":
            model = os.environ.get("GVOICE_WHISPER_MODEL_GL") or folder / "hitz-medium-gl" / "ggml-model.bin"
        else:
            model = os.environ.get("GVOICE_WHISPER_MODEL") or folder / "ggml-large-v3-turbo-q5_0.bin"
        need(cli, "wer", "whisper-cli")
        need(model, "wer", "whisper model")
        need_ffmpeg("wer")
        import audio
        import soundfile as sf
        samples = audio.load_audio16k(wav)
        with tempfile.TemporaryDirectory() as tmp:
            part = os.path.join(tmp, "a.wav")
            sf.write(part, samples, audio.SR, subtype="PCM_16")
            greedy = [] if lang == "es" else ["-bs", "1", "-bo", "1"]
            out = subprocess.run([str(cli), "-m", str(model), "-l", lang, "-nt", "-np", *greedy, "-t", "4", "-f", part],
                                 capture_output=True, text=True, encoding="utf-8", check=True, timeout=TIMEOUT).stdout
        return " ".join(out.split())

    def cuts(self, wav, text):
        import cuts
        return cuts.detect_file(wav, text)

    def clicks(self, wav):
        import audio
        return audio.chasquidos(wav)

    def rhythm(self, wav):
        import audio
        return audio.fluidez(wav)[2]

    def nisqa(self, wav):
        folder = verif_home() / "nisqa"
        for name in ("run_predict.py", "weights/nisqa.tar", "weights/nisqa_tts.tar"):
            need(folder / name, "nisqa", "NISQA")
        need_ffmpeg("nisqa")
        import nisqa_eval
        with tempfile.TemporaryDirectory() as tmp:
            return nisqa_eval.evaluate(nisqa_eval.leveled(wav, tmp), str(folder), TIMEOUT)

    def dnsmos(self, wav):
        model = need(verif_home() / "dnsmos" / "sig_bak_ovr.onnx", "dnsmos", "DNSMOS model")
        need_ffmpeg("dnsmos")
        import audio
        windows = audio.dnsmos_windows(audio.load_audio16k(wav), model)
        return sum(w[3] for w in windows) / len(windows)


def equivalences(lang):
    return json.loads((HERE / "equivalences.json").read_text(encoding="utf-8"))[lang]


def best_wer(text, heard, lang):
    """El menor WER entre el texto tal cual y el texto con las grafías aceptadas."""
    report = wer_mod.wer_report(text, heard, lang)
    other = text
    for said, written in equivalences(lang):
        other = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(said), lambda m: written, other, flags=re.I)
    if other != text:
        alternative = wer_mod.wer_report(other, heard, lang)
        if alternative["wer"] < report["wer"]:
            return alternative
    return report


def check_level(item, lang, backend, reasons, metrics):
    m = backend.level(item["audio"])
    metrics.update(m)
    if m["speech_db"] < SPEECH_DB_MIN:
        reasons.append(("level", "speech level %.1f dBFS < %.0f" % (m["speech_db"], SPEECH_DB_MIN)))
    if m["clipped"] > CLIPPED_MAX:
        reasons.append(("level", "%.2f%% of the samples clipped" % (m["clipped"] * 100)))


def check_words(item, lang, backend, reasons, metrics):
    heard = backend.transcribe(item["audio"], lang)
    report = best_wer(item["text"], heard, lang)
    metrics.update(heard=heard, wer=report["wer"])
    if report["wer"] > WER_MAX[lang]:
        reasons.append(("wer", "WER %.1f%% > %.0f%%" % (report["wer"] * 100, WER_MAX[lang] * 100)))
    if lang == "en":
        return
    hyp = wer_mod.norm_words(heard, lang)
    omitted = [r for r in report["omitted_runs"] if not rules.fundido("".join(r.split()), hyp)]
    if omitted:
        reasons.append(("omission", " | ".join(omitted)))
    if lang == "gl":
        for detail in rules.pronunciacion(report, hyp) + rules.castellaniza(report):
            reasons.append(("pronunciation", detail))


def check_cuts(item, lang, backend, reasons, metrics):
    found = backend.cuts(item["audio"], item["text"])
    events = [e for e in found["events"] if e["type"] != "trunc_start"]
    for code, chosen in (("clicks", [e for e in events if e["type"] == "click"]),
                         ("cuts", [e for e in events if e["type"] != "click"])):
        if chosen:
            reasons.append((code, ", ".join("%s@%ss" % (e["type"], e["t"]) for e in chosen)))
    if found.get("joins_with_cut"):
        reasons.append(("cuts", "%d pauses with a cut" % found["joins_with_cut"]))


def check_clicks(item, lang, backend, reasons, metrics):
    found = backend.clicks(item["audio"])
    if found:
        reasons.append(("clicks", "high band at " + ", ".join("%ss" % t for t in found)))


def check_rhythm(item, lang, backend, reasons, metrics):
    for detail in backend.rhythm(item["audio"]):
        reasons.append(("rhythm", detail))


def check_duration(item, lang, backend, reasons, metrics):
    seconds = metrics.get("duration_s")
    if seconds:
        ppm = len(item["text"].split()) / seconds * 60
        metrics["words_per_minute"] = round(ppm)
        if ppm < PPM_MIN:
            reasons.append(("duration", "%.0f words per minute < %d" % (ppm, PPM_MIN)))


def check_nisqa(item, lang, backend, reasons, metrics):
    scores = backend.nisqa(item["audio"])
    metrics["nisqa"] = scores
    low = ["%s:%s %.2f<%s" % (k, t, scores[k][t], v) for (k, t), v in rules.NISQA_MIN.items() if scores[k][t] < v]
    if low:
        reasons.append(("nisqa", ", ".join(low)))


def check_dnsmos(item, lang, backend, reasons, metrics):
    ovrl = backend.dnsmos(item["audio"])
    metrics["dnsmos_ovrl"] = round(ovrl, 3)
    if ovrl < OVRL_MIN:
        reasons.append(("dnsmos", "OVRL %.2f < %s" % (ovrl, OVRL_MIN)))


# (comprobación, código si falla por dentro) por lengua
CHECKS = {
    "es": [(check_level, "level"), (check_words, "wer"), (check_cuts, "cuts"), (check_clicks, "clicks"),
           (check_nisqa, "nisqa")],
    "gl": [(check_level, "level"), (check_words, "wer"), (check_cuts, "cuts"), (check_clicks, "clicks"),
           (check_rhythm, "rhythm"), (check_duration, "duration"), (check_nisqa, "nisqa"), (check_dnsmos, "dnsmos")],
    "en": [(check_level, "level"), (check_words, "wer"), (check_cuts, "cuts")],
}


def judge(item, backend):
    """El veredicto de una toma. `error` si alguna comprobación no se pudo hacer: nunca `pass`."""
    reasons, warnings, metrics, broken = [], [], {}, False
    lang = language(item["locale"])
    if lang is None:
        broken = True
        reasons.append(("locale_uncalibrated", "no filter for locale %s" % item["locale"]))
    elif not os.path.isfile(item["audio"]):
        broken = True
        reasons.append(("level", "audio not found: %s" % item["audio"]))
    else:
        if lang == "en":
            warnings.append(("locale_uncalibrated", "the English thresholds are not calibrated"))
        for check, code in CHECKS[lang]:
            try:
                check(item, lang, backend, reasons, metrics)
            except Missing as exc:
                broken = True
                reasons.append((exc.code, exc.detail))
            except Exception as exc:  # una medida rota no puede dar por buena la toma
                broken = True
                reasons.append((code, "%s: %s" % (type(exc).__name__, exc)))

    def pairs(found):
        return [{"code": c, "detail": d} for c, d in found]
    return {"id": item["id"], "verdict": "error" if broken else "fail" if reasons else "pass",
            "reasons": pairs(reasons), "warnings": pairs(warnings), "metrics": metrics, "verifier": VERIFIER}


def parse(raw):
    """Los elementos del pedido; ValueError con el motivo si no cumple el contrato."""
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("items"), list):
        raise ValueError('expected {"version": 1, "items": [...]}')
    for item in data["items"]:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k]
                                                 for k in ("id", "audio", "text", "locale")):
            raise ValueError("every item needs the strings id, audio, text and locale")
    return data["items"]


def main(backend=None, stdin=None, stdout=None):
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    try:
        items = parse(stdin.read())
    except ValueError as exc:  # incluye JSON y UTF-8 mal formados
        print("gvoice_check: bad input: %s" % exc, file=sys.stderr)
        return 2
    real, sys.stdout = sys.stdout, sys.stderr  # lo que impriman las librerías no ensucia el contrato
    try:
        results = [judge(item, backend or Backend()) for item in items]
    finally:
        sys.stdout = real
    stdout.write((json.dumps({"version": 1, "results": results}, ensure_ascii=False) + "\n").encode("utf-8"))
    stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
