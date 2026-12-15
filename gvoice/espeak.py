"""Spanish and English text to expected IPA phonemes with espeak-ng (0.5.0, step P9b).

espeak-ng (GPL-3.0+) is an external process, never linked or shipped: ``/usr/bin/espeak-ng``.
Under Flatpak it is the host's: it goes through ``flatpak-spawn --host`` and `verifier.HOST_SUPERVISOR`, as the
recogniser does.
``GVOICE_ESPEAK_SCRIPT`` names a script that replaces the binary and runs with this interpreter (tests,
`tests/fake_espeak.py`).

`transcribe(text, language)` returns the `cotovia.Word`s of the text, as `gvoice.cotovia` does for Galician, in the
symbols of the recogniser, which was trained on espeak labels: stress, length (``ː``, which `gvoice.recognizer` takes
off what it hears), tie and syllabic marks are removed, and `phoneme_audit.fold` is applied, the same folding as to the
heard phonemes (in es a diphthong is two vowels; in en it is one phoneme).

espeak-ng joins words it says together ("in the" comes out as one), so the text is given with a ``|`` between words,
which splits them and keeps how each sounds there. Which output belongs to which word comes from a second run with
each word alone, between marker lines: the groups of the whole text are dealt out by those counts, and when they do not
add up, each word keeps what it sounds like alone.
"""
from __future__ import annotations

import math
import os
import re
import signal
import string
import subprocess
import sys

from . import phoneme_audit, verifier
from .cotovia import Word
from .errors import GvoiceError

BINARY = "/usr/bin/espeak-ng"
SCRIPT_ENV = "GVOICE_ESPEAK_SCRIPT"
TIMEOUT_S = 60.0
STDERR_CHARS = 500
VOICES = {"en": "en-us", "es": "es"}
# a line of its own between the words of the second run: what it sounds like tells where one ends
SENTINEL = "xqxq"
# stress, length, tie, syllabic and non-syllabic marks
MARKS = str.maketrans("", "", "ˈˌːˑ:‌‍̩̯͡")
SWITCH = re.compile(r"\([a-z]{2,3}(?:-[a-z0-9-]+)?\)")  # "(en)...(es)" around a word said with another voice
EDGES = string.punctuation + "¿¡«»“”‘’—–…"


def _command(voice: str, timeout: float) -> list:
    script = os.environ.get(SCRIPT_ENV)
    if script:
        head = [sys.executable, script]
    elif verifier.in_flatpak():  # the sandbox cannot see the host's binary: a missing one fails when run
        head = ["flatpak-spawn", "--host", "--watch-bus", "python3", "-c", verifier.HOST_SUPERVISOR,
                str(math.ceil(timeout) + verifier.HOST_MARGIN_S), str(verifier.HOST_KILL_AFTER_S), BINARY]
    elif os.path.isfile(BINARY):
        head = [BINARY]
    else:
        raise GvoiceError("espeak.missing", path=BINARY)
    return head + ["-q", "-v", voice, "-b", "1", "--ipa", "--sep=_", "--stdin"]


def _run_group(command: list, data: bytes, timeout: float) -> subprocess.CompletedProcess:
    """`subprocess.run` that, when the time is up, kills the whole process group (a script or supervisor and its child)."""
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=True) as proc:
        try:
            out, err = proc.communicate(data, timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            proc.communicate()
            raise
        return subprocess.CompletedProcess(command, proc.returncode, out, err)


def _run(command: list, text: str, timeout: float) -> str:
    try:
        run = _run_group(command, text.encode("utf-8"), timeout)
    except subprocess.TimeoutExpired:
        raise GvoiceError("espeak.timeout", seconds=int(timeout)) from None
    except OSError as exc:
        raise GvoiceError("espeak.failed", reason=str(exc)) from None
    if run.returncode != 0:
        reason = run.stderr.decode("utf-8", "replace").strip()[-STDERR_CHARS:]
        raise GvoiceError("espeak.failed", reason="exit %d: %s" % (run.returncode, reason))
    try:
        return run.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GvoiceError("espeak.bad_output", reason=str(exc)) from None


def phones(group: str, language: str) -> tuple:
    """The phonemes of one group of the ``--sep=_`` output."""
    return tuple(p for symbol in SWITCH.sub("", group).split("_") if symbol.translate(MARKS)
                 for p in phoneme_audit.fold(symbol.translate(MARKS), language))


def _groups(line: str, language: str) -> list:
    return [found for found in (phones(g, language) for g in line.split()) if found]


def transcribe(text: str, language: str, timeout: float = TIMEOUT_S) -> list:
    """The `Word`s of a `text` (one chunk) in `language` (``es`` or ``en``). Raises `GvoiceError` ``espeak.*``."""
    if language not in VOICES:
        raise GvoiceError("espeak.bad_language", language=str(language))
    if not any(c.isalnum() for c in text):
        return []
    # "|" is what separates the words here, and "[[" would start espeak's own phoneme input
    written = re.sub(r"\[(?=\[)", "[ ", text.replace("|", " ")).split()
    command = _command(VOICES[language], timeout)
    together = _groups(_run(command, " | ".join(written) + "\n", timeout).replace("\n", " "), language)
    marked = "".join("%s\n\n%s\n\n" % (token, SENTINEL) for token in written)
    lines = _run(command, SENTINEL + "\n\n" + marked, timeout).splitlines()
    alone, current = [], []
    for line in lines[1:]:
        if line == lines[0]:
            alone.append(current)
            current = []
        else:
            current += _groups(line, language)
    if len(alone) != len(written):
        raise GvoiceError("espeak.bad_output", reason="%d words, %d answers" % (len(written), len(alone)))
    if len(together) == sum(len(groups) for groups in alone):
        left = iter(together)
        alone = [[next(left) for _ in groups] for groups in alone]
    words = [Word(token.strip(EDGES) or token, tuple(p for g in groups for p in g))
             for token, groups in zip(written, alone) if groups]
    if not words:
        raise GvoiceError("espeak.bad_output", reason="no words")
    return words
