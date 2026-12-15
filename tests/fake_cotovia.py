"""Stands in for the Cotovía binary (`GVOICE_COTOVIA_SCRIPT`): prints a recorded ``-t0 -W`` output, in latin-1.

``FAKE_COTOVIA_OUT`` names the file to print, ``FAKE_COTOVIA_PRE`` the one for ``-p`` (nothing when unset), ``FAKE_COTOVIA_IN`` a file that receives the input bytes,
``FAKE_COTOVIA_EXIT`` the exit code, ``FAKE_COTOVIA_HANG`` a file that receives the pids of a hung
process and its child (both ignore SIGTERM)."""
import os
import sys
from pathlib import Path

if os.environ.get("FAKE_COTOVIA_IN"):
    Path(os.environ["FAKE_COTOVIA_IN"]).write_bytes(Path(sys.argv[sys.argv.index("-i") + 1]).read_bytes())
if os.environ.get("FAKE_COTOVIA_HANG"):  # a pid file per process: this one and a child, both deaf to SIGTERM
    import signal
    import subprocess
    import time
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    pids = Path(os.environ["FAKE_COTOVIA_HANG"])
    child = subprocess.Popen([sys.executable, "-c", "import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                              "time.sleep(300)"])
    Path(str(pids) + ".part").write_text("%d %d" % (os.getpid(), child.pid))
    os.replace(str(pids) + ".part", pids)   # all or nothing: the test reads it while this runs
    time.sleep(300)
code = int(os.environ.get("FAKE_COTOVIA_EXIT", "0"))
if code:
    sys.stderr.write("boom\n")
else:
    out = os.environ.get("FAKE_COTOVIA_PRE" if "-p" in sys.argv else "FAKE_COTOVIA_OUT")
    if out:
        sys.stdout.buffer.write(Path(out).read_bytes())
sys.exit(code)
