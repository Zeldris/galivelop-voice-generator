"""Galician text to expected IPA phonemes with Cotovía (0.5.0, step P4).

Cotovía (UVigo, GPL-3.0+) is an external process, never imported or shipped: ``<datos>/engine/cotovia/root`` holds the
extracted Debian packages (docs/investigacion/2026-12-10-cotovia-deck.md). ``GVOICE_COTOVIA_SCRIPT`` names a script
that replaces the binary and runs with this interpreter (tests, `tests/fake_cotovia.py`).

`transcribe(text)` returns one `Word` per spoken word, numbers and abbreviations already expanded. The phonemes are
phonemic: Cotovía writes the soft b/d/g apart (``B D G``), which is not a fault to report, so they fold into b/d/ɡ.
It also writes ``ll`` and ``y`` with one symbol (``Z``); the spelling tells them apart (/ʎ/ and /ʝ/).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from . import paths
from .errors import GvoiceError

SCRIPT_ENV = "GVOICE_COTOVIA_SCRIPT"
TIMEOUT_S = 60.0  # 5,200 words take 13 ms on the Deck
STDERR_CHARS = 500
IPA = {"a": "a", "e": "e", "E": "ɛ", "i": "i", "o": "o", "O": "ɔ", "u": "u", "j": "j", "w": "w",
       "p": "p", "b": "b", "B": "b", "t": "t", "d": "d", "D": "d", "k": "k", "g": "ɡ", "G": "ɡ",
       "f": "f", "T": "θ", "s": "s", "S": "ʃ", "x": "x", "tS": "tʃ", "m": "m", "n": "n", "N": "ŋ", "J": "ɲ",
       "l": "l", "L": "ʎ", "r": "ɾ", "rr": "r"}
DIGRAPHS = ("tS", "rr")
STRESS = "^"
# punctuation outside latin-1 that a script may carry; anything else outside it is an error, never dropped in silence
PUNCTUATION = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "—": ",", "–": ",", "…": "...", "€": " euros "})


@dataclass(frozen=True)
class Word:
    text: str        # the word as written (a number stays in figures)
    phones: tuple    # IPA phonemes


def root() -> Path:
    return paths.engine_dir() / "cotovia" / "root"


def _command() -> list:
    script = os.environ.get(SCRIPT_ENV)
    if script:
        return [sys.executable, script]
    binary, data = root() / "usr/bin/cotovia", root() / "usr/share/cotovia/data"
    if not binary.is_file() or not data.is_dir():
        raise GvoiceError("cotovia.missing", path=str(root()))
    return [str(binary), "-D", str(data)]


def _encode(text: str) -> bytes:
    text = " ".join(unicodedata.normalize("NFC", text).translate(PUNCTUATION).split())
    try:
        return (text + "\n").encode("latin-1")
    except UnicodeEncodeError:
        bad = sorted({c for c in text if ord(c) > 255})
        raise GvoiceError("cotovia.bad_text", chars=" ".join(bad)) from None


def phones(word: str, sampa: str) -> tuple:
    """The IPA phonemes of Cotovía's transcription `sampa` of the written `word`."""
    rest, out = sampa.replace(STRESS, ""), []
    z = "ʎ" if "ll" in word.lower() else "ʝ"
    i = 0
    while i < len(rest):
        symbol = rest[i:i + 2] if rest[i:i + 2] in DIGRAPHS else rest[i]
        if symbol == "Z":
            out.append(z)
        elif symbol in IPA:
            out.append(IPA[symbol])
        else:
            raise GvoiceError("cotovia.bad_output", reason="symbol %r in %r" % (symbol, sampa))
        i += len(symbol)
    return tuple(out)


def parse(output: str) -> list:
    """`Word`s of the ``-t0 -W`` output: ``word<TAB>phonemes`` per line, punctuation with no phonemes."""
    words = []
    for line in output.splitlines():
        if not line.strip():
            continue
        word, tab, sampa = line.partition("\t")
        if not tab:
            raise GvoiceError("cotovia.bad_output", reason="line without a tab: %r" % line[:80])
        # an expansion may come in several words ("1,5" is "uN koma TiNko")
        sampa = "".join(sampa.split())
        if sampa:
            words.append(Word(word, phones(word, sampa)))
    return words


def transcribe(text: str, timeout: float = TIMEOUT_S) -> list:
    """The `Word`s of a Galician `text` (one chunk). Raises `GvoiceError` ``cotovia.*``."""
    if not any(c.isalnum() for c in text):
        return []
    data, command = _encode(text), _command()
    # Cotovía reads the text from a file (-i); its own scratch files, if any, stay in this folder
    with tempfile.TemporaryDirectory(prefix="gvoice-cotovia-") as tmp:
        source = Path(tmp) / "in.txt"
        source.write_bytes(data)
        try:
            run = subprocess.run(command + ["-i", str(source), "-t0", "-W", "-S"], cwd=tmp, capture_output=True,
                                 timeout=timeout)
        except subprocess.TimeoutExpired:
            raise GvoiceError("cotovia.timeout", seconds=int(timeout)) from None
        except OSError as exc:
            raise GvoiceError("cotovia.failed", reason=str(exc)) from None
    if run.returncode != 0:
        reason = run.stderr.decode("latin-1").strip()[-STDERR_CHARS:]
        raise GvoiceError("cotovia.failed", reason="exit %d: %s" % (run.returncode, reason))
    words = parse(run.stdout.decode("latin-1"))
    if not words:
        raise GvoiceError("cotovia.bad_output", reason="no words")
    return words
