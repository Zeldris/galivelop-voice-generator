"""gvoice/recognizer.py and the parts of verif/phonemes.py that need no model (0.5.0, P6)."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gvoice import audit_report, paths, phoneme_audit, phonetics, recognizer
from gvoice.engine import Cancelled
from tests.test_orders import make_wav
from tests.test_verifier import gone

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "verif"))
import phonemes  # noqa: E402

FAKE = ROOT / "tests" / "fake_phonemes.py"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.pidfile = self.dir / "pids"
        env = mock.patch.dict(os.environ, {recognizer.SCRIPT_ENV: str(FAKE),
                                           "FAKE_PHONEMES_PIDFILE": str(self.pidfile)})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.kill_leftovers)

    def kill_leftovers(self):
        if self.pidfile.exists():
            for pid in self.pidfile.read_text().split():
                try:
                    os.kill(int(pid), 9)
                except ProcessLookupError:
                    pass

    def items(self, *ids):
        return [{"id": i, "audio": str(self.dir / ("toma ñ %s.wav" % i))} for i in ids or ("a", "b")]

    def error(self, code, **kw):
        with self.assertRaises(recognizer.RecognizerError) as caught:
            recognizer.recognize(self.items(), **kw)
        self.assertEqual(caught.exception.code, "recognizer." + code, caught.exception)
        for lang in ("es", "en"):
            self.assertNotIn("error.recognizer", caught.exception.message(lang))
        return caught.exception


class RecognizeTests(Base):
    def test_every_id_gets_its_phonemes_without_stress_or_length(self):
        heard = recognizer.recognize(self.items())
        self.assertEqual(heard, {i: [("a", 0.0, 0.02), ("s", 0.04, 0.1)] for i in ("a", "b")})

    def test_the_output_is_what_the_audit_takes(self):
        heard = recognizer.recognize(self.items("a"))["a"]
        found = phoneme_audit.audit_chunk(phonetics.load_rules("gl"), ["a", "ʃ"], heard)
        self.assertEqual([(f.op, f.expected, f.heard, f.at_s) for f in found], [("sub", "ʃ", "s", 0.04)])

    def test_what_is_heard_goes_through_the_map_into_the_report(self):
        said = '[["ˈβ", 0.0, 0.02], ["eː", 0.1, 0.12], ["ɕ", 1.4, 1.42], ["aɪ", 1.5, 1.52]]'
        with mock.patch.dict(os.environ, {"FAKE_PHONEMES_HEARD": said}):
            heard = recognizer.recognize(self.items("a"))
        entries = {"a": {"words": [{"text": "vexai", "phones": ["b", "e", "s", "a", "j"]}]}}
        text = audit_report.render(audit_report.build(phonetics.load_rules("gl"), entries, heard), "es")
        self.assertEqual(text.split("\n")[1:], [
            "a: 1 aviso(s)", "  1.40 s, «vexai»: se esperaba /s/ y se oyó /ʃ/ (sin regla que lo explique)"])

    def test_a_token_that_is_only_a_mark_is_left_out(self):
        self.assertEqual(recognizer.normalise([["ˈ", 0, 0.1], ["i:", 0.1, 0.2]]), [("i", 0.1, 0.2)])

    def test_an_empty_batch_starts_nothing(self):
        with mock.patch.dict(os.environ, {recognizer.SCRIPT_ENV: str(self.dir / "none.py")}):
            self.assertEqual(recognizer.recognize([]), {})

    def test_repeated_ids_are_a_programming_error(self):
        with self.assertRaises(ValueError):
            recognizer.recognize(self.items("a", "a"))

    def test_the_limit_grows_with_the_audio(self):
        make_wav(self.dir / "toma ñ a.wav")
        seconds = recognizer.verifier._audio_seconds(self.items("a")[0]["audio"])
        self.assertGreater(seconds, 0)
        self.assertEqual(recognizer.batch_timeout_s(self.items("a")),
                         recognizer.TIMEOUT_BASE_S + seconds * recognizer.TIMEOUT_PER_AUDIO_S)


class FailureTests(Base):
    def test_a_missing_script(self):
        with mock.patch.dict(os.environ, {recognizer.SCRIPT_ENV: str(self.dir / "none.py")}):
            self.assertIn("none.py", self.error("missing").message("en"))

    def test_a_non_zero_exit_carries_stderr_even_with_a_good_answer(self):
        with mock.patch.dict(os.environ, {"FAKE_PHONEMES_CRASH": "1"}):
            self.assertIn("it broke", self.error("failed").message("en"))

    def expire_once_started(self):
        """A clock for `recognizer` that stands still until the pidfile has its two pids and then jumps past any limit
        (60 real seconds at most), as in tests/test_verifier.py."""
        cap = time.monotonic() + 60

        def monotonic():
            started = self.pidfile.exists() and len(self.pidfile.read_text().split()) == 2
            return 1000.0 if started or time.monotonic() > cap else 0.0

        return mock.patch.object(recognizer, "time", mock.Mock(monotonic=monotonic, sleep=time.sleep))

    def test_the_time_limit_kills_the_group(self):
        with mock.patch.dict(os.environ, {"FAKE_PHONEMES_HANG": "1"}), self.expire_once_started():
            self.error("timeout", timeout_s=2.0)
        self.assertTrue(self.pidfile.exists(), "the fake did not start")
        for pid in self.pidfile.read_text().split():
            self.assertTrue(gone(int(pid)), pid)

    def test_cancelling_kills_the_group(self):
        started = lambda: self.pidfile.exists() and len(self.pidfile.read_text().split()) == 2
        with mock.patch.dict(os.environ, {"FAKE_PHONEMES_HANG": "1"}):
            with self.assertRaises(Cancelled):
                recognizer.recognize(self.items(), should_cancel=started)
        for pid in self.pidfile.read_text().split():
            self.assertTrue(gone(int(pid)), pid)

    def test_a_bad_answer_is_never_taken(self):
        good = {"id": "a", "phonemes": [["a", 0, 0.1]]}
        other = dict(good, id="b")

        def answer(*results, version=1):
            return json.dumps({"version": version, "results": list(results)})

        cases = [("not json", "Expecting value"), ("", "Expecting value"),
                 (answer(good, other, version=2), "expected"), (answer(good), "answered"),
                 (answer(good, other, good), "answered"), (answer(good, {"id": "b"}), "list of phonemes"),
                 (answer(good, dict(other, phonemes=[["a", 1, 0]])), "in order"),
                 (answer(good, dict(other, phonemes=[["a", 0, None]])), "in order"),
                 (answer(good, dict(other, phonemes=[["a", 1, 2], ["b", 0, 1]])), "in order"),
                 ('{"version": 1, "version": 1, "results": []}', "repeated key")]
        for output, reason in cases:
            with self.subTest(output=output), mock.patch.dict(os.environ, {"FAKE_PHONEMES_OUTPUT": output}):
                self.assertIn(reason, self.error("bad_output").params["reason"])


class CommandTests(Base):
    def test_without_the_model_it_says_what_is_missing(self):
        home = self.dir / "verif"
        (home / "venv" / "bin").mkdir(parents=True)
        (home / "venv" / "bin" / "python").symlink_to(sys.executable)
        with mock.patch.dict(os.environ, {recognizer.SCRIPT_ENV: "", "GVOICE_VERIF_HOME": str(home)}), \
                mock.patch.object(recognizer.verifier, "in_flatpak", return_value=False):
            self.assertIn("pytorch_model.bin", self.error("missing").message("es"))
            (home / "phonemes").mkdir()
            for name in ("pytorch_model.bin", "config.json", "vocab.json"):
                (home / "phonemes" / name).write_text("{}")
            self.assertEqual(recognizer.command(5)[1:], [str(recognizer.SCRIPT), "--model", str(home / "phonemes")])
            with mock.patch.object(recognizer.verifier, "in_flatpak", return_value=True):
                argv = recognizer.command(5)
        self.assertEqual(argv[:3], ["flatpak-spawn", "--host", "--watch-bus"])
        self.assertIn(recognizer.verifier.HOST_SUPERVISOR, argv)


class DecodeTests(unittest.TestCase):
    TOKENS = ["<pad>", "<unk>", "a", "s"]

    def test_repeats_collapse_and_blank_and_specials_are_dropped(self):
        self.assertEqual(phonemes.decode([0, 2, 2, 0, 2, 1, 3, 3, 0], self.TOKENS),
                         [["a", 0.02, 0.06], ["a", 0.08, 0.1], ["s", 0.12, 0.16]])

    def test_the_windows_cover_every_frame_once_with_context(self):
        for seconds in (0.01, 0.03, 19.99, 20.0, 20.03, 41.7, 88.77):
            samples, covered = int(seconds * phonemes.SR), 0
            for begin, end, skip, keep in phonemes.windows(samples):
                self.assertEqual(begin % phonemes.HOP, 0)
                self.assertEqual(begin // phonemes.HOP + skip, covered, seconds)
                self.assertGreaterEqual(phonemes.frames(end - begin), skip + keep, seconds)
                self.assertLessEqual(end, samples)
                self.assertLessEqual(keep, phonemes.WINDOW)
                covered += keep
            self.assertEqual(covered, phonemes.frames(samples), seconds)

    def test_main_writes_one_result_per_item_and_rejects_a_bad_request(self):
        request = {"version": 1, "items": [{"id": "a", "audio": "x.wav"}]}
        out = io.BytesIO()
        code = phonemes.main(["--model", "m"], load=lambda folder: lambda path: (1.0, [["a", 0.0, 0.02]]),
                             stdin=io.BytesIO(json.dumps(request).encode()), stdout=out)
        self.assertEqual(code, 0)
        self.assertEqual(recognizer._parse(out.getvalue(), ["a"]), {"a": [("a", 0.0, 0.02)]})
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertEqual(phonemes.main(["--model", "m"], stdin=io.BytesIO(b'{"version": 1}'), stdout=out), 2)
        self.assertIn("expected", err.getvalue())


class RealRecognizerTests(unittest.TestCase):
    """Smoke test against the real recogniser on an approved take of the Portal. It loads the 1.3 GB model (some
    seconds, about 2 GB of memory). Skipped only without the filter venv, the model or an approved take: CI has none of
    the three (it does not download the model), so it runs only on a machine with `instalar.sh --verif`."""

    def setUp(self):
        env = mock.patch.dict(os.environ, {recognizer.SCRIPT_ENV: ""})
        env.start()
        self.addCleanup(env.stop)
        try:
            recognizer.command(1)
        except recognizer.RecognizerError as exc:
            self.skipTest(exc.message("en"))
        takes = (paths.data_dir() / "proyectos" / "portal" / "final").rglob("*.wav")
        self.take = min(takes, key=lambda p: (p.stat().st_size, str(p)), default=None)
        if self.take is None:
            self.skipTest("no approved take with real speech")

    def test_a_real_run_hears_speech(self):
        heard = recognizer.recognize([{"id": "a", "audio": str(self.take)}])["a"]
        self.assertGreater(len(heard), 3, self.take)
        self.assertTrue(all(phoneme and start <= end for phoneme, start, end in heard), heard)

if __name__ == "__main__":
    unittest.main()
