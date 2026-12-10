"""A fake take filter for the tests: ``GVOICE_VERIF_SCRIPT=<this file>`` (see `gvoice.verifier`).

It reads the batch on stdin and answers every item with ``pass``. By environment:

* ``FAKE_VERIF_VERDICT=pass|fail|error``: the verdict of every item.
* ``FAKE_VERIF_VERDICTS=<json {id: verdict}>``: the verdict of those ids (the rest as above).
* ``FAKE_VERIF_LOG=<file>``: append one JSON line per run (argv, request).
* ``FAKE_VERIF_HANG=1``: start a ``sleep`` child, write ``<own pid> <child pid>`` to ``$FAKE_VERIF_PIDFILE`` and sleep;
  ``ignore-term`` makes both ignore SIGTERM.
* ``FAKE_VERIF_ORPHAN=1``: answer and exit leaving a ``sleep`` child (pids as above).
* ``FAKE_VERIF_CRASH=1``: write a good answer, noise on stderr and exit 1.
* ``FAKE_VERIF_KILL_SELF=1``: SIGKILL itself (like the OOM killer).
* ``FAKE_VERIF_OUTPUT=<mode>``: exit 0 with a bad answer: ``empty``, ``garbage``, ``noise`` (text before the JSON),
  ``trailing`` (text after), ``binary``, ``schema``, ``pass-with-reasons``, ``missing`` (last id left out), ``extra``,
  ``repeated``, ``duplicate-key``."""
import json
import os
import signal
import subprocess
import sys
import time


def result(item_id, verdict):
    code = {"fail": "wer", "error": "level"}.get(verdict)
    reasons = [{"code": code, "detail": "forced by fake_verif"}] if code else []
    return {"id": item_id, "verdict": verdict, "reasons": reasons, "warnings": [], "metrics": {},
            "verifier": "fake_verif/1"}


def spawn_child():
    child = subprocess.Popen(["sleep", "30"])
    with open(os.environ["FAKE_VERIF_PIDFILE"], "w") as fh:
        fh.write("%d %d" % (os.getpid(), child.pid))


def main():
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    log = os.environ.get("FAKE_VERIF_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"argv": sys.argv, "request": request}) + "\n")
    hang = os.environ.get("FAKE_VERIF_HANG")
    if hang:
        if hang == "ignore-term":  # inherited by the child
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        spawn_child()
        time.sleep(30)
        return 0
    if os.environ.get("FAKE_VERIF_KILL_SELF"):
        os.kill(os.getpid(), signal.SIGKILL)
    default = os.environ.get("FAKE_VERIF_VERDICT", "pass")
    chosen = json.loads(os.environ.get("FAKE_VERIF_VERDICTS", "{}"))
    results = [result(i["id"], chosen.get(i["id"], default)) for i in request["items"]]
    mode = os.environ.get("FAKE_VERIF_OUTPUT")
    if mode == "missing":
        results = results[:-1]
    elif mode == "extra":
        results.append(result("nobody", "pass"))
    elif mode == "repeated":
        results.append(result(results[0]["id"], "pass"))
    elif mode == "schema":
        del results[0]["verifier"]
    elif mode == "pass-with-reasons":
        results[0].update(verdict="pass", reasons=[{"code": "wer", "detail": "x"}])
    text = json.dumps({"version": 1, "results": results})
    if mode == "empty":
        text = ""
    elif mode == "garbage":
        text = "not json"
    elif mode == "noise":
        text = "loading model...\n" + text
    elif mode == "trailing":
        text += "\ndone"
    elif mode == "duplicate-key":
        text = text.replace('"verdict": ', '"verdict": "fail", "verdict": ', 1)
    if mode == "binary":
        sys.stdout.buffer.write(b"\xff\xfe\x00")
    else:
        sys.stdout.write(text)
    sys.stdout.flush()
    if os.environ.get("FAKE_VERIF_ORPHAN"):
        spawn_child()
    if os.environ.get("FAKE_VERIF_CRASH"):
        sys.stderr.write("loading\nTraceback: it broke\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
