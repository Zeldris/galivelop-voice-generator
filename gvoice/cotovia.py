"""Galician text to expected IPA phonemes with Cotovía (0.5.0, step P4).

Cotovía (UVigo, GPL-3.0+) is an external process, never imported or shipped: ``<datos>/engine/cotovia/root`` holds the
extracted Debian packages (docs/investigacion/2026-12-10-cotovia-deck.md). ``GVOICE_COTOVIA_SCRIPT`` names a script
that replaces the binary and runs with this interpreter (tests, `tests/fake_cotovia.py`).

`transcribe(text)` returns one `Word` per word Cotovía is given, with the phonemes of what it expands to (numbers,
abbreviations). Cotovía drops or splits some latin-1 characters without a word: they are replaced by their reading when
there is only one, and are an error otherwise, as control characters are. The phonemes are phonemic: Cotovía writes the soft b/d/g apart (``B D G``), which is not a fault to report, so they fold into b/d/ɡ.
It also writes ``ll`` and ``y`` with one symbol (``Z``); the expanded text (``-p``) tells them apart (/ʎ/ and /ʝ/).
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from . import paths, verifier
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


# latin-1 characters Cotovía drops, or splits a word at, and that have no single reading (checked on 0.5, 2026-12-10)
UNREADABLE = frozenset("¢£¤¥¦§¨©®¬¯°²³¶¸¹¼½¾×÷ÃÅÆÐÕØÝÞãåæðõøýþÿ")
# "20ºC" is read "binte ok" and "20º C" as an ordinal: degrees written with the wrong sign, or a class group
ORDINAL_SCALE = re.compile(r"(?:\d ?|(?<![\w.]))º ?[CcFf](?!\w)")
# "·" splits a word; between two "l" it is the Catalan geminate, said as one /l/
GEMINATE = re.compile(r"(?<=[Ll])·[Ll]")
INNER_DOT = re.compile(r"(?<=[^\W\d_])·(?=[^\W\d_])")
STRAY_ORDINAL = re.compile(r"(?<!\S)[ºª]")
NUMBER = r"(?<![\w.,])(\d+(?:[.,]\d+)*)"
POWER = re.compile(NUMBER + r" ?(km|hm|dam|dm|cm|mm|m)([²³])(?!\w)")
DEGREES = re.compile(NUMBER + r" ?° ?([CF])(?!\w)")
UNITS = {"km": "quilómetro", "hm": "hectómetro", "dam": "decámetro", "m": "metro", "dm": "decímetro",
         "cm": "centímetro", "mm": "milímetro"}
POWERS = {"²": "cadrado", "³": "cúbico"}
SCALES = {"C": "Celsius", "F": "Fahrenheit"}


@dataclass(frozen=True)
class Word:
    text: str        # the word Cotovía was given: figures stay, what `_readable` wrote out comes written out
    phones: tuple    # IPA phonemes


def root() -> Path:
    return Path(os.path.abspath(paths.engine_dir())) / "cotovia" / "root"  # the process runs with cwd=tmp


def _command() -> list:
    script = os.environ.get(SCRIPT_ENV)
    if script:
        return [sys.executable, os.path.abspath(script)]  # the process runs with cwd=tmp
    binary, data = root() / "usr/bin/cotovia", root() / "usr/share/cotovia/data"
    if not binary.is_file() or not data.is_dir():
        raise GvoiceError("cotovia.missing", path=str(root()))
    return [str(binary), "-D", str(data)]


def _readable(text: str) -> str:
    """`text` in one line, with what Cotovía would lose written out."""
    text = unicodedata.normalize("NFC", text).replace("\u00ad", "")  # a soft hyphen splits the word
    text = " ".join(text.translate(PUNCTUATION).split())

    def power(m):
        s = "" if m[1] == "1" else "s"
        return "%s %s%s %s%s" % (m[1], UNITS[m[2]], s, POWERS[m[3]], s)

    def degrees(m):
        return "%s grao%s %s" % (m[1], "" if m[1] == "1" else "s", SCALES[m[2]])

    text = DEGREES.sub(degrees, POWER.sub(power, text))
    text = re.sub(r"(?<=\d) ?× ?(?=\d)", " por ", text)
    text = re.sub(r"(?<=\d)\.(?=[ºª])", "", text)  # "1.º" is read as "un"
    text = GEMINATE.sub("", text)
    text = text.replace("ß", "ss").replace("ẞ", "SS").replace("±", " máis menos ")
    return " ".join(text.split())


def _encode(text: str) -> bytes:
    text = _readable(text)
    # a NUL would end the text there; the other controls have no reading either
    bad = {c if c.isprintable() else "U+%04X" % ord(c)
           for c in text if ord(c) > 255 or c in UNREADABLE or unicodedata.category(c) == "Cc"}
    bad.update(STRAY_ORDINAL.findall(text))
    if ORDINAL_SCALE.search(text):
        bad.add("º")
    if INNER_DOT.search(text):
        bad.add("·")
    if bad:
        raise GvoiceError("cotovia.bad_text", chars=" ".join(sorted(bad)))
    return (text + "\n").encode("latin-1")


def phones(word: str, sampa: str) -> tuple:
    """The IPA phonemes of Cotovía's transcription `sampa` of `word` (the expanded form, when known)."""
    rest, out = sampa.replace(STRESS, ""), []
    spelled = word.lower()
    z = "ʝ" if "y" in spelled and "ll" not in spelled else "ʎ"  # figures and symbols only expand to "ll" words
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


def parse(output: str, expanded: str = "") -> list:
    """`Word`s of the ``-t0 -W`` output: ``word<TAB>phonemes`` per line, punctuation with no phonemes. `expanded` is
    the ``-p`` output of the same text: its words pair one to one with the space-separated groups of phonemes."""
    rows = []
    for line in output.splitlines():
        if not line.strip():
            continue
        word, tab, sampa = line.partition("\t")
        if not tab:
            raise GvoiceError("cotovia.bad_output", reason="line without a tab: %r" % line[:80])
        if sampa.strip():
            rows.append((word, sampa.split()))  # "1,5" is three groups: "uN koma TiNko"
    # "º" and "ª" are letters to Python, and are not said on their own
    spoken = [w for w in expanded.split() if any(c.isalpha() and c not in "ºª" for c in w)]
    if len(spoken) != sum(len(groups) for _, groups in rows):
        spoken = []  # no way to pair them: the written word has to do
    words, at = [], 0
    for word, groups in rows:
        forms = spoken[at:at + len(groups)] or [word] * len(groups)
        at += len(groups)
        words.append(Word(word, tuple(p for form, group in zip(forms, groups) for p in phones(form, group))))
    return words


def _run(command: list, tmp: str, timeout: float) -> str:
    try:
        proc = subprocess.Popen(command, cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                start_new_session=True)
    except OSError as exc:
        raise GvoiceError("cotovia.failed", reason=str(exc)) from None
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        verifier._kill_group(proc)  # the whole group, also what ignores SIGTERM
        proc.communicate()
        raise GvoiceError("cotovia.timeout", seconds=int(timeout)) from None
    except BaseException:
        verifier._kill_group(proc)
        raise
    finally:
        verifier._signal_group(proc, signal.SIGKILL)  # what the leader left behind
        for pipe in (proc.stdout, proc.stderr):  # an exception before communicate() ends leaves them open
            if pipe is not None:
                pipe.close()
    if proc.returncode != 0:
        reason = stderr.decode("latin-1").strip()[-STDERR_CHARS:]
        raise GvoiceError("cotovia.failed", reason="exit %d: %s" % (proc.returncode, reason))
    return stdout.decode("latin-1")


def transcribe(text: str, timeout: float = TIMEOUT_S) -> list:
    """The `Word`s of a Galician `text` (one chunk). Raises `GvoiceError` ``cotovia.*``."""
    if not any(c.isalnum() for c in text):
        return []
    data, command = _encode(text), _command()
    # Cotovía reads the text from a file (-i); its own scratch files, if any, stay in this folder
    with tempfile.TemporaryDirectory(prefix="gvoice-cotovia-") as tmp:
        source = Path(tmp) / "in.txt"
        source.write_bytes(data)
        command += ["-i", str(source), "-S"]
        output = _run(command + ["-t0", "-W"], tmp, timeout)
        expanded = _run(command + ["-p"], tmp, timeout) if "Z" in output else ""
    words = parse(output, expanded)
    if not words:
        raise GvoiceError("cotovia.bad_output", reason="no words")
    return words
