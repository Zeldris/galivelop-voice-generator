"""A fake aligner for the tests: ``GVOICE_TIMINGS_SCRIPT=<this file>`` (see `gvoice.timings`).

It reads the request on stdin and gives every sound 0.1 s, from 0.1 s on, with 0.2 s between words; the audio lasts
``$FAKE_TIMINGS_DURATION`` (by default, 0.1 s more than the last word). By environment:

* ``FAKE_TIMINGS_UNHEARD=<n>``: the first n sounds are not heard.
* ``FAKE_TIMINGS_UNWRITTEN=<n>``: n sounds with no text in a gap that starts at 2.46 s.
* ``FAKE_TIMINGS_ERROR=too_long|unreadable``: that error instead of the result.
* ``FAKE_TIMINGS_NO_FIT=1``: the text does not fit.
* ``FAKE_TIMINGS_TOUCH=1``: append a byte to the audio while "analysing" it.
* ``FAKE_TIMINGS_CRASH=1``: stderr and exit 1.
* ``FAKE_TIMINGS_HANG=1``: sleep.
* ``FAKE_TIMINGS_OUTPUT=<text>``: write that text instead of the answer.
* ``FAKE_TIMINGS_REQUEST=<file>``: keep a copy of the request."""
import json
import os
import sys
import time


def main():
    raw = sys.stdin.buffer.read().decode("utf-8")
    env = os.environ
    if env.get("FAKE_TIMINGS_REQUEST"):
        with open(env["FAKE_TIMINGS_REQUEST"], "w", encoding="utf-8") as fh:
            fh.write(raw)
    if env.get("FAKE_TIMINGS_HANG"):
        time.sleep(30)
    if env.get("FAKE_TIMINGS_CRASH"):
        sys.stderr.write("Traceback: it broke\n")
        return 1
    results = []
    for item in json.loads(raw)["items"]:
        if env.get("FAKE_TIMINGS_TOUCH"):
            with open(item["audio"], "ab") as fh:
                fh.write(b"x")
        unheard = int(env.get("FAKE_TIMINGS_UNHEARD", "0"))
        words, at, n = [], 1, 0  # in tenths of a second
        for word in item["words"]:
            times = []
            for _ in word:
                times.append([at / 10, (at + 1) / 10, n >= unheard])
                at, n = at + 1, n + 1
            words.append(times)
            at += 2
        flags = [s[2] for w in words for s in w]
        heard = 0.0 if env.get("FAKE_TIMINGS_NO_FIT") else sum(flags) / len(flags)
        unwritten = int(env.get("FAKE_TIMINGS_UNWRITTEN", "0"))
        rejected = heard < item["min_heard"] or unwritten >= item["min_unwritten"]
        results.append({"id": item["id"], "words": None if rejected else words,
                        "duration_s": float(env.get("FAKE_TIMINGS_DURATION", (at - 1) / 10)), "heard": heard,
                        "unwritten": unwritten, "unwritten_at_s": 2.46 if unwritten else 0.0})
        if env.get("FAKE_TIMINGS_ERROR"):
            results[-1] = {"id": item["id"], "error": env["FAKE_TIMINGS_ERROR"], "reason": "it is not audio"}
    text = env.get("FAKE_TIMINGS_OUTPUT")
    sys.stdout.write(json.dumps({"version": 1, "results": results, "stats": {}}) if text is None else text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
