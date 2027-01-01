"""Effect chain -> ffmpeg filter graph (D12) and its application to a WAV file.

Every step type of the effect-chain schema is compiled. Without `reverb` the result is a plain `-af` string; with it,
a `-filter_complex` graph (it starts with ``[0:a]`` and ends in ``[out]``) whose inputs 1, 2... are the impulse
responses of the reverb steps, in chain order.

- `dereverb` has no exact ffmpeg counterpart: it is a soft downward expander (`agate`) that cuts the reverb tail in
  the gaps between words; it does not remove the reverb that sits on top of speech.
- `saturation`: ``tanh(k*x)/k`` with ``k = 5*drive``. Quiet audio keeps its level, peaks are squashed; 0 does nothing.
- `reverb`: ``dry*voice + wet*(voice convolved with the impulse)``. `wet` and `dry` are linear factors (defaults
  0.3 and 1). The impulse is used as stored (no `afir` auto normalization), mixed down to mono and resampled to the
  rate of the voice with its gain compensated. The voice is padded with the length of the impulse to keep the tail.
  An impulse longer than 30 s is refused (`afir` does not accept it).
- `chorus`: voice plus `wet` (default 0.5) times a copy delayed `delayMs` and modulated by `vibrato` at `rateHz`. The
  5 ms that `vibrato` adds are trimmed off, so the delay is `delayMs` at `depth` 0 and swings down from it with depth
  (5 ms at `depth` 1). ffmpeg's `chorus` filter is not used: with a depth other than 0 it ignores its delay (ffmpeg
  n8.1.2, checked 2027-01-01: clicks through it with delays of 20 and 60 ms and a depth of 1 ms both echo at 0.6 ms).
- `pitch`: ``asetrate`` + ``atempo`` (formants move too). The duration is kept; 0 semitones does nothing."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import struct
from pathlib import Path

from . import outputs, paths, schema
from .errors import GvoiceError

DEFAULT_TRUE_PEAK = -1.5
DEFAULT_LRA = 11.0
PRESETS = Path(__file__).resolve().parent / "effect_presets"
_PRESET_NAME = re.compile(r"[A-Za-z0-9_-]+")
DEFAULT_REVERB_WET = 0.3
DEFAULT_REVERB_DRY = 1.0
DEFAULT_CHORUS_WET = 0.5
SATURATION_GAIN = 5.0  # k of tanh(k*x)/k at drive 1
PITCH_PAD = 0.5  # s of silence before atempo, which drops up to ~70 ms of the end
MAX_IMPULSE_S = 30  # `afir` fails beyond its default `maxir`


def _n(value) -> str:
    """A number as ffmpeg wants it: no trailing zeros, no exponent."""
    return ("%.4f" % value).rstrip("0").rstrip(".")


def _finite(measured: dict) -> bool:
    """Whether every loudnorm measure used by the second pass is a finite number."""
    try:
        return all(math.isfinite(float(measured[k]))
                   for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"))
    except (KeyError, TypeError, ValueError):
        return False


def _atempo(tempo: float) -> str:
    """`atempo` stages for `tempo`, each within 0.5..2 (below 0.5 it is not accepted; above 2 it skips samples)."""
    stages = []
    while tempo > 2 or tempo < 0.5:
        stage = 2.0 if tempo > 2 else 0.5
        stages.append(stage)
        tempo /= stage
    return ",".join("atempo=%s" % _n(t) for t in stages + [tempo])


def _step(step: dict, measured: dict | None, rate: int | None, impulse: tuple | None, i: int, reverb: int) -> str:
    """The filters of step number `i`. A step that mixes two paths is a small graph with labels of its own, whose
    first input and last output are unlabeled, so that all steps join with commas."""
    kind = step["type"]
    if kind in ("highpass", "lowpass"):
        return "%s=f=%s" % (kind, _n(step["freqHz"]))
    if kind == "equalizer":
        return "equalizer=f=%s:width_type=o:w=%s:g=%s" % (
            _n(step["freqHz"]), _n(step["widthOctaves"]), _n(step["gainDb"]))
    if kind == "gain":
        return "volume=%sdB" % _n(step["gainDb"])
    if kind == "saturation":
        if step["drive"] < 0.001:
            return "anull"
        db = 20 * math.log10(SATURATION_GAIN * step["drive"])
        return "volume=%sdB,asoftclip=type=tanh,volume=%sdB" % (_n(db), _n(-db))
    if kind == "reverb":
        frames, ir_rate = impulse
        return ("aresample={rate},apad=pad_len={pad},asplit[d{i}][w{i}];"
                "[{n}:a]aresample={rate}:ochl=mono:rematrix_maxval=1,volume={gain}[i{i}];"
                "[w{i}][i{i}]afir=irnorm=-1:irfmt=mono,volume={wet}[r{i}];"
                "[d{i}]volume={dry}[x{i}];[x{i}][r{i}]amix=inputs=2:normalize=0").format(
            i=i, n=reverb, rate=rate, pad=-(-frames * rate // ir_rate), gain=_n(ir_rate / rate),
            wet=_n(step.get("wet", DEFAULT_REVERB_WET)), dry=_n(step.get("dry", DEFAULT_REVERB_DRY)))
    if kind == "chorus":
        # vibrato delays by 5 ms (rounded up to samples); the rate is pinned because loudnorm leaves 192 kHz
        return ("aresample={rate},asplit[d{i}][w{i}];[w{i}]apad=pad_len={lag},vibrato=f={speed}:d={depth},"
                "atrim=start_sample={lag},asetpts=PTS-STARTPTS,adelay=delays={delay}:all=1,volume={wet}[r{i}];"
                "[d{i}][r{i}]amix=inputs=2:normalize=0").format(
            i=i, rate=rate, lag=-(-(rate or 0) // 200), speed=_n(step["rateHz"]), depth=_n(step["depth"]), delay=_n(step["delayMs"]),
            wet=_n(step.get("wet", DEFAULT_CHORUS_WET)))
    if kind == "pitch":
        factor = 2 ** (step["semitones"] / 12)
        shifted = round(rate * factor) if rate else None
        if step["semitones"] == 0 or shifted == rate:
            return "anull"
        # The muted first input of amix is the clock: the output lasts exactly what the input lasted.
        return ("aresample={rate},asplit[p{i}][q{i}];[p{i}]volume=0[z{i}];"
                "[q{i}]apad=pad_dur={pad},asetrate={shifted},{tempo},aresample={rate}[s{i}];"
                "[z{i}][s{i}]amix=inputs=2:duration=first:normalize=0").format(
            i=i, rate=rate, pad=_n(PITCH_PAD), shifted=shifted, tempo=_atempo(rate / shifted))
    if kind == "denoise":
        # afftdn: nr is the reduction in dB (0.01..97); tn=1:tr=1 track the noise floor by themselves, at any level.
        return "afftdn=nr=%s:nf=-45:tn=1:tr=1" % _n(max(0.01, 30 * step["strength"]))
    if kind == "dereverb":
        s = step["strength"]
        # Expander above the room tone: ratio 1.5..6, release 300..60 ms so the tail is cut sooner.
        return "agate=threshold=0.01:ratio=%s:attack=5:release=%s:knee=4" % (_n(1.5 + 4.5 * s), _n(300 - 240 * s))
    if kind == "trimSilence":
        margin = _n(step.get("marginMs", 100) / 1000)
        one = "silenceremove=start_periods=1:start_threshold=%sdB:start_silence=%s:detection=peak" % (
            _n(step["thresholdDb"]), margin)
        return "%s,areverse,%s,areverse" % (one, one)
    text = "loudnorm=I=%s:TP=%s:LRA=%s" % (_n(step["targetLufs"]), _n(step.get("truePeakDb", DEFAULT_TRUE_PEAK)),
                                          _n(step.get("lra", DEFAULT_LRA)))
    if measured is None or not _finite(measured):
        # No second pass: silent input measures "-inf"/"inf", which loudnorm rejects. The first-pass form
        # (dynamic, no measures) is the only one that works there, and on silence it changes nothing.
        return text
    return text + ":measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true" % (
        measured["input_i"], measured["input_tp"], measured["input_lra"], measured["input_thresh"],
        measured["target_offset"])


def validate(chain: dict) -> None:
    errors = schema.validate(chain, schema.load_schema("effect-chain"))
    if errors:
        raise GvoiceError("effects.invalid", errors=errors)


def compile_chain(chain: dict, measured: dict | None = None, upto: int | None = None, rate: int | None = None,
                  impulses: tuple = (), suffix: str = "") -> str:
    """The filter string of a validated chain. `measured` are the loudnorm measures of the first pass; `upto`
    keeps only the first steps (used to measure what loudnorm will receive); `rate` is the sample rate of the input
    (needed by chorus, pitch and reverb); `impulses` is ``(frames, rate)`` per reverb step; `suffix` goes after the last step.
    With a reverb the string is for `-filter_complex` (output ``[out]``), else for `-af`."""
    parts, reverbs = [], 0
    for i, step in enumerate(chain["steps"][:upto]):
        impulse = None
        if step["type"] == "reverb":
            impulse = impulses[reverbs]
            reverbs += 1
        parts.append(_step(step, measured, rate, impulse, i, reverbs))
    text = ",".join(parts) + suffix
    return "[0:a]%s[out]" % text if reverbs else text


def chain_path(source: str) -> Path:
    """The file of a chain: a preset name (`lectura`) or a path to a chain JSON file. Only a bare name made of `[A-Za-z0-9_-]` can be a
    preset (no separators, `..` or empty names reach the presets folder), and an existing file of that name wins over
    it. Impulse responses are relative to its folder."""
    if not source:
        raise GvoiceError("effects.unreadable", path=source, reason="empty name")
    path = Path(source).expanduser()
    if not path.is_file() and _PRESET_NAME.fullmatch(source):  # an existing file wins over a preset
        preset = PRESETS / (source + ".json")
        if preset.is_file():
            path = preset
    return path


def load_chain(source: str) -> dict:
    """The chain of `source` (see `chain_path`)."""
    path = chain_path(source)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        raise GvoiceError("effects.unreadable", path=source, reason=str(exc))


def presets() -> list:
    return sorted(p.stem for p in PRESETS.glob("*.json"))


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if not found:
        raise GvoiceError("effects.no_ffmpeg")
    return found


def _run(args: list) -> str:
    try:
        done = subprocess.run([_ffmpeg(), "-hide_banner", "-nostdin", "-y"] + args, capture_output=True,
                              text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as exc:
        raise GvoiceError("effects.failed", reason=str(exc))
    if done.returncode != 0:
        raise GvoiceError("effects.failed", reason=(done.stderr.strip().splitlines() or ["?"])[-1])
    return done.stderr


def _graph_args(src: Path, filters: str, impulses: list) -> list:
    args = ["-i", str(src)]
    for path in impulses:
        args += ["-i", str(path)]
    return args + (["-filter_complex", filters, "-map", "[out]"] if impulses else ["-af", filters])


def _measure(src: Path, filters: str, impulses: list = ()) -> dict:
    text = _run(_graph_args(src, filters, impulses) + ["-f", "null", "-"])
    found = re.findall(r"\{[^{}]*\}", text, re.S)
    try:
        return json.loads(found[-1])
    except (IndexError, ValueError):
        raise GvoiceError("effects.failed", reason="loudnorm")


def _wav_info(src: Path) -> tuple:
    """``(sample rate, frames)`` of a RIFF/WAVE file (any format: PCM, float, extensible). Either is ``None`` when it
    cannot be read."""
    rate = frames = None
    align = 0
    try:
        with open(src, "rb") as fh:
            head = fh.read(12)
            if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
                return None, None
            while frames is None:
                chunk = fh.read(8)
                if len(chunk) < 8:
                    break
                name, size = struct.unpack("<4sI", chunk)
                used = 0
                if name == b"fmt " and size >= 8:
                    body = fh.read(min(size, 14))
                    used = len(body)
                    if used >= 8:
                        rate = struct.unpack("<HHI", body[:8])[2] or None
                    if used >= 14:
                        align = struct.unpack("<H", body[12:14])[0]
                elif name == b"data" and align:
                    here = fh.tell()
                    frames = min(size, fh.seek(0, 2) - here) // align
                    break
                fh.seek(size - used + (size & 1), 1)
    except (OSError, struct.error):
        pass
    return rate, frames


def _rate(src: Path) -> int | None:
    return _wav_info(src)[0]


def impulse(folder, name: str) -> tuple:
    """``(path, (frames, rate))`` of impulse response `name` of the chain folder `folder`: the one check of `apply`
    and of the voice pack (export and check)."""
    path = paths.inside(folder, name)
    if not path.is_file():
        raise GvoiceError("effects.impulse_missing", path=str(path))
    rate, frames = _wav_info(path)
    if not rate or not frames:
        raise GvoiceError("effects.impulse_unreadable", path=str(path))
    if frames > MAX_IMPULSE_S * rate:
        raise GvoiceError("effects.impulse_too_long", path=str(path))
    return path, (frames, rate)


def _impulses(chain: dict, folder) -> tuple:
    """Paths and ``(frames, rate)`` of the impulse responses of the reverb steps, relative to `folder` and inside it."""
    found, infos = [], []
    for step in chain["steps"]:
        if step["type"] != "reverb":
            continue
        if folder is None:
            raise GvoiceError("effects.impulse_missing", path=step["impulse"])
        path, info = impulse(folder, step["impulse"])
        found.append(path)
        infos.append(info)
    return found, infos


def apply(chain: dict, src, dst, folder=None) -> str:
    """Validate and run `chain` over the WAV `src`, writing `dst`; returns the filter string used. `folder` is the
    chain's folder (impulse responses). loudnorm runs in two passes (measure, then linear) so the result lands on the
    target loudness."""
    validate(chain)
    src, dst = Path(src), Path(dst)
    if not src.is_file():
        raise GvoiceError("effects.unreadable", path=str(src), reason="not a file")
    if dst.name in ("", ".", "..") or dst.is_dir():
        raise GvoiceError("effects.bad_output", path=str(dst))
    if dst.suffix.lower() != ".wav":
        raise GvoiceError("effects.bad_extension", path=str(dst))
    dst = Path(os.path.realpath(dst))  # a symlink as output: write to its target, so the link and its mode stay
    if src.resolve() == dst.resolve() or (dst.exists() and os.path.samefile(src, dst)):
        raise GvoiceError("effects.same_file", path=str(src))
    kinds = [s["type"] for s in chain["steps"]]
    if kinds.count("loudnorm") > 1:
        raise GvoiceError("effects.many_loudnorm")
    impulses, infos = _impulses(chain, folder)
    if any(dst.exists() and os.path.samefile(path, dst) for path in impulses):
        raise GvoiceError("effects.same_file", path=str(dst))
    rate = _rate(src)
    if not rate and ("chorus" in kinds or "pitch" in kinds or impulses):
        raise GvoiceError("effects.unreadable", path=str(src), reason="not a WAV file")
    options = {"rate": rate, "impulses": infos}
    measured = None
    if "loudnorm" in kinds:
        upto = kinds.index("loudnorm") + 1
        first = compile_chain(chain, upto=upto, suffix=":print_format=json", **options)
        measured = _measure(src, first, impulses[:kinds[:upto].count("reverb")])
    # always the source rate: loudnorm resamples to 192 kHz and the output must not depend on it
    filters = compile_chain(chain, measured, suffix=",aresample=%d" % rate if rate else "", **options)
    try:
        with outputs.atomic_output(dst) as tmp:
            _run(_graph_args(src, filters, impulses) + ["-c:a", "pcm_s16le", "-f", "wav", str(tmp)])
    except OSError as exc:
        raise GvoiceError("effects.failed", reason=str(exc))
    return filters
