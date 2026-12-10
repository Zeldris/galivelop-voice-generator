"""A fake phoneme recogniser for the tests: ``GVOICE_PHONEMES_SCRIPT=<this file>`` (see `gvoice.recognizer`).

It reads the batch on stdin and answers every item with the phonemes of ``$FAKE_PHONEMES_HEARD`` (JSON list of
``[phoneme, start_s, end_s]``; by default ``ˈa`` and ``sː``). By environment:

* ``FAKE_PHONEMES_HANG=1``: start a ``sleep`` child, write ``<own pid> <child pid>`` to ``$FAKE_PHONEMES_PIDFILE`` and
  sleep.
* ``FAKE_PHONEMES_CRASH=1``: write a good answer, noise on stderr and exit 1.
* ``FAKE_PHONEMES_OUTPUT=<text>``: write that text instead of the answer."""
import json
import os
import subprocess
import sys
import time


def main():
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if os.environ.get("FAKE_PHONEMES_HANG"):
        child = subprocess.Popen(["sleep", "30"])
        with open(os.environ["FAKE_PHONEMES_PIDFILE"], "w") as fh:
            fh.write("%d %d" % (os.getpid(), child.pid))
        time.sleep(30)
        return 0
    heard = json.loads(os.environ.get("FAKE_PHONEMES_HEARD", '[["ˈa", 0.0, 0.02], ["sː", 0.04, 0.1]]'))
    results = [{"id": i["id"], "duration_s": 0.1, "phonemes": heard} for i in request["items"]]
    text = os.environ.get("FAKE_PHONEMES_OUTPUT")
    if text is None:
        text = json.dumps({"version": 1, "results": results, "stats": {}})
    sys.stdout.write(text)
    sys.stdout.flush()
    if os.environ.get("FAKE_PHONEMES_CRASH"):
        sys.stderr.write("Traceback: it broke\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
