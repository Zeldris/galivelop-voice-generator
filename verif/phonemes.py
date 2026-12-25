#!/usr/bin/env python3
"""Reconocedor de fonemas como motor externo: ``<venv>/bin/python verif/phonemes.py --model <carpeta>`` (paso P6 de
0.5.0). El modelo es facebook/wav2vec2-xlsr-53-espeak-cv-ft (Apache-2.0), en la revisión que fija ``instalar.sh``.

Lee de stdin ``{"version": 1, "items": [{"id", "audio"}]}`` y escribe en stdout::

    {"version": 1, "results": [{"id", "duration_s", "phonemes": [[fonema, inicio_s, fin_s], ...]}],
     "stats": {"load_s", "infer_s", "peak_rss_mb"}}

Los fonemas salen como los escribe el ``vocab.json`` del modelo. La decodificación CTC se hace aquí: no hacen falta
phonemizer ni espeak. Sin red: el modelo solo se lee de la carpeta. Cualquier fallo sale con código distinto de 0, sin
salida a medias. `gvoice` no importa nada de aquí; las librerías pesadas se cargan solo al reconocer."""
import argparse
import json
import os
import resource
import sys
import time
from pathlib import Path

SR = 16000
HOP = 320  # muestras por trama (producto de conv_stride): 20 ms
FIELD = 400  # muestras que ve la primera trama (conv_kernel con sus strides)
# ventanas de 20 s con 2 s de contexto a cada lado: la atención crece con el cuadrado de la longitud
WINDOW, CONTEXT = 1000, 100  # en tramas


def frames(samples):
    """Cuántas tramas saca el modelo de `samples` muestras."""
    return 0 if samples < FIELD else (samples - FIELD) // HOP + 1


def windows(samples):
    """``(desde, hasta, quitar, quedan)`` por ventana: las muestras que se le dan al modelo, y cuántas tramas de su
    salida se saltan y cuántas se usan. Juntas, las usadas son las `frames(samples)` en orden."""
    total = frames(samples)
    for first in range(0, total, WINDOW):
        last = min(first + WINDOW, total)
        begin = max(first - CONTEXT, 0)
        end = min((last + CONTEXT - 1) * HOP + FIELD, samples)
        yield begin * HOP, end, first - begin, last - first


def decode(ids, tokens, blank=0):
    """CTC voraz: junta las repeticiones y quita el blanco y las marcas ``<…>``. ``[[fonema, inicio_s, fin_s]]``."""
    out, previous = [], None
    for at, i in enumerate(ids):
        if i != previous:
            token = tokens[i]
            if i != blank and not (token.startswith("<") and token.endswith(">")):
                out.append([token, at * HOP / SR, (at + 1) * HOP / SR])
        elif out and i != blank and out[-1][2] == at * HOP / SR:
            out[-1][2] = (at + 1) * HOP / SR
        previous = i
    return [[token, round(start, 2), round(end, 2)] for token, start, end in out]


def vocabulary(folder):
    """Los símbolos del modelo, por su índice."""
    found = json.loads((Path(folder) / "vocab.json").read_text(encoding="utf-8"))
    tokens = [""] * (max(found.values()) + 1)
    for token, i in found.items():
        tokens[i] = token
    return tokens


class Recognizer:
    def __init__(self, folder):
        os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"
        import torch
        from transformers import Wav2Vec2ForCTC
        self.torch = torch
        self.tokens = vocabulary(folder)
        self.model = Wav2Vec2ForCTC.from_pretrained(str(folder), local_files_only=True).eval()

    def logits(self, samples):
        """Las salidas del modelo sobre `samples` (16 kHz, mono), a trozos: juntos, las `frames(len)` tramas."""
        import numpy as np
        if len(samples):  # la normalización del preprocessor_config.json, sobre el audio entero
            samples = (samples - samples.mean()) / np.sqrt(samples.var() + 1e-7)
        for begin, end, skip, keep in windows(len(samples)):
            with self.torch.inference_mode():
                out = self.model(self.torch.from_numpy(samples[begin:end].astype("float32"))[None]).logits[0]
            yield out[skip:skip + keep]

    def __call__(self, path):
        """``(segundos, fonemas)`` de un audio."""
        seconds, samples = read_audio(path)
        ids = []
        for out in self.logits(samples):
            ids.extend(out.argmax(dim=-1).tolist())
        return round(seconds, 3), decode(ids, self.tokens)

    def log_probs(self, samples):
        """Log-probabilidades ``tramas x símbolos`` de `samples`, o ``None`` si no da ni una trama."""
        import numpy as np
        found = [self.torch.log_softmax(out, -1).numpy().astype("float32") for out in self.logits(samples)]
        return np.concatenate(found) if found else None


def read_audio(path):
    """``(segundos, muestras)`` de un archivo: la duración tal como se decodifica y el audio en mono a 16 kHz."""
    import soundfile as sf
    samples, rate = sf.read(path, dtype="float32", always_2d=True)
    samples = samples.mean(axis=1)
    seconds = len(samples) / rate
    if rate != SR:
        import soxr
        samples = soxr.resample(samples, rate, SR)
    return seconds, samples


def parse(raw):
    """Los elementos del pedido; ValueError con el motivo si no cumple el contrato."""
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("items"), list):
        raise ValueError('expected {"version": 1, "items": [...]}')
    for item in data["items"]:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k] for k in ("id", "audio")):
            raise ValueError("every item needs the strings id and audio")
    return data["items"]


def main(argv=None, load=Recognizer, stdin=None, stdout=None):
    args = argparse.ArgumentParser(description="phonemes heard in WAV files")
    args.add_argument("--model", required=True, help="folder with the model, its config.json and vocab.json")
    folder = args.parse_args(argv).model
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    try:
        items = parse(stdin.read())
    except ValueError as exc:  # incluye JSON y UTF-8 mal formados
        print("phonemes: bad input: %s" % exc, file=sys.stderr)
        return 2
    real, sys.stdout = sys.stdout, sys.stderr  # lo que impriman las librerías no ensucia el contrato
    try:
        start = time.monotonic()
        recognize = load(folder)
        loaded = time.monotonic()
        results = []
        for item in items:
            seconds, heard = recognize(item["audio"])
            results.append({"id": item["id"], "duration_s": seconds, "phonemes": heard})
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
