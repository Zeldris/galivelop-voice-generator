"""Stands in for the espeak-ng binary (`GVOICE_ESPEAK_SCRIPT`): by default every letter is a phoneme and every line of
stdin a line of ``--sep=_`` output (``|`` says nothing).

``FAKE_ESPEAK_OUT`` names a file to print for the run over the whole text and ``FAKE_ESPEAK_ALONE`` one for the run
word by word, ``FAKE_ESPEAK_IN`` a file that receives the arguments and the input, ``FAKE_ESPEAK_EXIT`` the exit
code."""
import os
import sys
from pathlib import Path

text = sys.stdin.buffer.read().decode("utf-8")
if os.environ.get("FAKE_ESPEAK_IN"):
    with open(os.environ["FAKE_ESPEAK_IN"], "a", encoding="utf-8") as fh:
        fh.write(" ".join(sys.argv[1:]) + "\n" + text)
code = int(os.environ.get("FAKE_ESPEAK_EXIT", "0"))
if code:
    sys.stderr.write("boom\n")
    sys.exit(code)
recorded = os.environ.get("FAKE_ESPEAK_ALONE" if text.startswith("xqxq\n") else "FAKE_ESPEAK_OUT")
if recorded:
    out = Path(recorded).read_text(encoding="utf-8")
else:
    out = "".join(" ".join("_".join(c for c in tok if c.isalnum()) for tok in line.split() if tok != "|") + "\n"
                  for line in text.splitlines() if line.strip())
sys.stdout.buffer.write(out.encode("utf-8"))
