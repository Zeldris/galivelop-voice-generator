"""Stands in for the Cotovía binary (`GVOICE_COTOVIA_SCRIPT`): prints a recorded ``-t0 -W`` output, in latin-1.

``FAKE_COTOVIA_OUT`` names the file to print, ``FAKE_COTOVIA_IN`` a file that receives the input bytes,
``FAKE_COTOVIA_EXIT`` the exit code."""
import os
import sys
from pathlib import Path

if os.environ.get("FAKE_COTOVIA_IN"):
    Path(os.environ["FAKE_COTOVIA_IN"]).write_bytes(Path(sys.argv[sys.argv.index("-i") + 1]).read_bytes())
code = int(os.environ.get("FAKE_COTOVIA_EXIT", "0"))
if code:
    sys.stderr.write("boom\n")
elif os.environ.get("FAKE_COTOVIA_OUT"):
    sys.stdout.buffer.write(Path(os.environ["FAKE_COTOVIA_OUT"]).read_bytes())
sys.exit(code)
