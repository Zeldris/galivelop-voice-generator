"""`gvoice timings` (P-59774g): gvoice/timings.py and its command, with a fake aligner, and verif/timings.py (the parts
that need numpy are skipped without it: run them with the python of the filter's venv)."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvoice import cli, machine_lock, phoneme_audit, schema, timings
from gvoice.cotovia import Word

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "verif"))
import timings as aligner  # noqa: E402  (verif/timings.py)

FAKE = str(ROOT / "tests" / "fake_timings.py")
FAKE_ESPEAK = str(ROOT / "tests" / "fake_espeak.py")
NUMPY = importlib.util.find_spec("numpy") is not None
EXAMPLES = ("examples/timings-es", "examples/timings-en")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = mock.patch.dict(os.environ, {
            "GVOICE_DATA_HOME": str(self.dir / "data"), "GVOICE_CONFIG_HOME": str(self.dir / "config"),
            timings.SCRIPT_ENV: FAKE, "GVOICE_ESPEAK_SCRIPT": FAKE_ESPEAK, "GRUN_MEMINFO": str(self.dir / "meminfo")})
        env.start()
        self.addCleanup(env.stop)
        self.memory(8000)
        self.audio = self.dir / "toma ñ.wav"
        self.audio.write_bytes(b"not really audio")

    def memory(self, mb):
        (self.dir / "meminfo").write_text("MemTotal: 16000000 kB\nMemAvailable: %d kB\n" % (mb * 1024))

    def run_timings(self, text="ab cd", language="es", **env):
        with mock.patch.dict(os.environ, env):
            return timings.run(self.audio, language, text)

    def fails(self, code, **kw):
        with self.assertRaises(Exception) as caught:
            self.run_timings(**kw)
        self.assertEqual(getattr(caught.exception, "code", None), code, caught.exception)
        for lang in ("es", "en"):
            self.assertNotIn("error.", caught.exception.message(lang))
        return caught.exception


class DocumentTests(Base):
    def test_the_document(self):
        document = self.run_timings()
        self.assertEqual(schema.validate(document, schema.load_schema("timings")), [])
        self.assertEqual(document["audio"], {"file": "toma ñ.wav",
                                             "sha256": hashlib.sha256(b"not really audio").hexdigest()})
        self.assertEqual((document["schema"], document["language"], document["alphabet"], document["durationS"]),
                         ("gvoice.timings/1", "es", "ipa", 0.8))
        self.assertEqual(document["words"][1], {"text": "cd", "startS": 0.5, "endS": 0.7, "phones": [
            {"phone": "c", "startS": 0.5, "endS": 0.6, "heard": True},
            {"phone": "d", "startS": 0.6, "endS": 0.7, "heard": True}]})
        self.assertEqual(document["silences"], [{"startS": 0.0, "endS": 0.1}, {"startS": 0.3, "endS": 0.5},
                                                {"startS": 0.7, "endS": 0.8}])

    def test_the_request_folds_the_symbols_and_marks_the_stops(self):
        kept = self.dir / "request.json"
        self.run_timings("ba", FAKE_TIMINGS_REQUEST=str(kept))
        item = json.loads(kept.read_text(encoding="utf-8"))["items"][0]
        self.assertEqual(item["audio"], str(self.audio))
        self.assertEqual(item["words"], [[{"phone": "b", "symbols": ["b", "v", "β"], "stop": True},
                                          {"phone": "a", "symbols": ["a", "aɪ", "aʊ"], "stop": False}]])

    def test_symbols_follow_the_tables_of_the_language(self):
        self.assertEqual(timings.symbols("ʝ", "es"), ["dʒ", "j", "ɟ", "ʎ", "ʝ"])
        self.assertIn("i", timings.symbols("j", "es"))  # a glide takes its vowel, not the other way round
        self.assertNotIn("j", timings.symbols("i", "es"))
        self.assertNotIn("dʒ", timings.symbols("dʒ", "es"))  # folded into ʝ: no phoneme of its own
        self.assertIn("dʒ", timings.symbols("dʒ", "en"))
        for language in timings.LANGUAGES:
            for symbol in timings.symbols("ə", language):
                self.assertTrue(set(phoneme_audit.fold(symbol, language)) & {"ə", "ɐ"}, symbol)

    def test_the_times_never_pass_the_duration(self):
        document = timings.build("es", "a.wav", "0" * 64, [Word("a", ("a",))], [[[0.1, 0.50004, True]]], 0.50004)
        self.assertEqual((document["durationS"], document["words"][0]["endS"]), (0.5, 0.5))
        self.assertEqual(document["silences"], [{"startS": 0.0, "endS": 0.1}])
        timings.check(document)


class InvariantTests(unittest.TestCase):
    def broken(self, mutate, reason):
        words = [Word("ab", ("a", "b")), Word("c", ("c",))]
        times = [[[0.1, 0.2, True], [0.2, 0.3, True]], [[0.5, 0.6, True]]]
        document = timings.build("en", "a.wav", "0" * 64, words, times, 0.7)
        timings.check(document)
        mutate(document)
        with self.assertRaises(timings.TimingsError) as caught:
            timings.check(document)
        self.assertEqual(caught.exception.code, "timings.invariant")
        self.assertIn(reason, caught.exception.params["reason"])

    def test_each_one(self):
        self.broken(lambda d: d["words"].reverse(), "out of order")
        self.broken(lambda d: d["words"][0]["phones"][1].update(startS=0.25), "do not cover")
        self.broken(lambda d: d["words"][0]["phones"][1].update(endS=0.28), "do not cover")
        self.broken(lambda d: d["words"][0]["phones"][0].update(endS=0.1), "do not cover")
        self.broken(lambda d: d["silences"].pop(), "end at")
        self.broken(lambda d: d["silences"].pop(1), "gap or overlap")
        self.broken(lambda d: d["silences"][0].update(endS=0.15), "gap or overlap")
        self.broken(lambda d: d.update(schema="x"), "timings.schema.json")


class ErrorTests(Base):
    def test_only_es_and_en(self):
        self.fails("timings.language", language="gl")

    def test_a_text_without_words(self):
        self.fails("timings.no_words", text="... !")

    def test_an_audio_that_is_not_there(self):
        self.audio.unlink()
        self.fails("timings.audio_unreadable")

    def test_a_text_that_is_not_the_one_of_the_audio(self):
        self.fails("timings.text_mismatch", text="abcdefghij klmnopqrst", FAKE_TIMINGS_UNHEARD="4")
        self.run_timings("abcdefghij klmnopqrst", FAKE_TIMINGS_UNHEARD="3")  # 85 % is enough
        self.fails("timings.text_mismatch", FAKE_TIMINGS_NO_FIT="1")

    def test_speech_outside_the_words(self):
        self.fails("timings.speech_outside", FAKE_TIMINGS_OUTSIDE="0.3")
        self.run_timings(FAKE_TIMINGS_OUTSIDE="0.295")

    def test_an_audio_that_changes_while_it_is_analysed(self):
        self.fails("timings.audio_changed", FAKE_TIMINGS_TOUCH="1")

    def test_times_that_are_not_consistent_are_not_given(self):
        self.fails("timings.invariant", FAKE_TIMINGS_DURATION="0.4")

    def test_the_engine(self):
        self.fails("timings.missing", **{timings.SCRIPT_ENV: str(self.dir / "none.py")})
        self.assertIn("it broke", self.fails("timings.failed", FAKE_TIMINGS_CRASH="1").message("en"))
        for output in ("", "{}", '{"version":1,"results":[]}',
                       '{"version":1,"results":[{"id":"a","duration_s":1,"outside_speech_s":0,"words":[]}]}',
                       '{"version":1,"results":[{"id":"a","duration_s":1,"outside_speech_s":0,'
                       '"words":[[[0,1,1],[0,1,true]],[[0,1,true],[0,1,true]]]}]}'):
            with self.subTest(output=output):
                self.fails("timings.bad_output", FAKE_TIMINGS_OUTPUT=output)
        with mock.patch.object(timings.recognizer, "batch_timeout_s", return_value=0.2):
            self.fails("timings.timeout", FAKE_TIMINGS_HANG="1")

    def test_low_memory_starts_nothing(self):
        self.memory(100)
        kept = self.dir / "request.json"
        with self.assertRaises(Exception) as caught:
            self.run_timings(FAKE_TIMINGS_REQUEST=str(kept))
        self.assertTrue(caught.exception.code.startswith("limit."), caught.exception)
        self.assertFalse(kept.exists())


class CommandTests(Base):
    def command(self, *args, **env):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--lang", "en", "timings", str(self.audio)] + list(args))
        return code, out.getvalue(), err.getvalue()

    def test_it_writes_next_to_the_audio(self):
        code, out, err = self.command("--language", "es", "--text", "ab cd")
        self.assertEqual(code, 0, err)
        written = self.dir / "toma ñ.timings.json"
        self.assertIn(str(written), out)
        self.assertEqual(json.loads(written.read_text(encoding="utf-8"))["words"][0]["text"], "ab")

    def test_json_text_file_and_out(self):
        (self.dir / "t.txt").write_text("ab cd\n", encoding="utf-8")
        target = self.dir / "sub" / "x.json"
        code, out, err = self.command("--language", "en", "--text-file", str(self.dir / "t.txt"), "--out",
                                      str(target), "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), json.loads(target.read_text(encoding="utf-8")))

    def test_an_error_writes_nothing(self):
        code, _, err = self.command("--language", "es", "--text", "ab", FAKE_TIMINGS_OUTSIDE="1")
        self.assertEqual(code, 1)
        self.assertIn("outside the words", err)
        self.assertEqual(list(self.dir.glob("*.json")), [])

    def test_the_output_cannot_be_the_audio(self):
        code, _, err = self.command("--language", "es", "--text", "ab", "--out", str(self.audio))
        self.assertEqual(code, 1)
        self.assertIn("is the audio itself", err)
        self.assertEqual(self.audio.read_bytes(), b"not really audio")

    def test_usage_errors(self):
        self.assertEqual(self.command("--language", "es")[0], 2)
        self.assertEqual(self.command("--text", "a")[0], 2)

    def test_it_waits_for_the_machine_and_can_be_cancelled(self):
        def busy(should_cancel, on_wait):
            on_wait()
            raise machine_lock.WaitCancelled()

        with mock.patch.object(machine_lock, "hold", busy):
            code, _, err = self.command("--language", "es", "--text", "ab")
        self.assertEqual(code, 130)
        self.assertIn("waiting", err)


class ExampleTests(unittest.TestCase):
    def test_the_real_examples_match_their_audio(self):
        import wave
        for stem in EXAMPLES:
            with self.subTest(stem):
                document = json.loads((ROOT / (stem + ".json")).read_text(encoding="utf-8"))
                timings.check(document)
                audio = ROOT / (stem + ".wav")
                self.assertEqual(document["audio"], {"file": audio.name,
                                                     "sha256": hashlib.sha256(audio.read_bytes()).hexdigest()})
                with wave.open(str(audio), "rb") as w:
                    self.assertEqual(document["durationS"], round(w.getnframes() / w.getframerate(), 3))
                self.assertEqual(document["language"], stem[-2:])


class AlignerContractTests(unittest.TestCase):
    def test_classes_of_the_sounds(self):
        tokens = ["<pad>", "<unk>", "a", "aː", "ˈa", "b"]
        words = [[{"symbols": ["a"]}, {"symbols": ["b", "zz"]}], [{"symbols": ["zz"]}]]
        self.assertEqual(aligner.classes(words, tokens), [[2, 3, 4], [5], []])

    def test_bad_input(self):
        out, err = io.BytesIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = aligner.main(["--model", "x"], stdin=io.BytesIO(
                b'{"version":1,"items":[{"id":"a","audio":"a.wav","words":[[{"phone":"a"}]]}]}'), stdout=out)
        self.assertEqual((code, out.getvalue()), (2, b""))
        self.assertIn("needs words", err.getvalue())


@unittest.skipUnless(NUMPY, "numpy is not installed (run with the python of the verif venv)")
class AlignerTests(unittest.TestCase):
    def log_probs(self, frames, symbols):
        """A frame every 20 ms; `symbols`: {frame: index}; the rest is blank (0)."""
        import numpy as np
        lp = np.full((frames, max(symbols.values()) + 1), -20.0, "float32")
        lp[:, 0] = 0.0
        for frame, index in symbols.items():
            lp[frame, 0], lp[frame, index] = -20.0, 0.0
        return lp

    def test_viterbi_with_more_states_than_an_int8_holds(self):
        count = 100  # 201 states
        lp = self.log_probs(400, {3 * i + 5: 1 + i % 3 for i in range(count)})
        found = aligner.viterbi(lp, [str(i % 3) for i in range(count)], [[1 + i % 3] for i in range(count)])
        self.assertEqual([peak for peak, _ in found], [3 * i + 5 for i in range(count)])
        self.assertEqual({score for _, score in found}, {0.0})

    def test_viterbi_needs_a_frame_per_sound(self):
        self.assertIsNone(aligner.viterbi(self.log_probs(3, {0: 1}), ["a"] * 4, [[1]] * 4))

    def test_the_cut_between_a_tone_a_noise_and_a_silence(self):
        import numpy as np
        rate = 16000
        at = np.arange(int(0.3 * rate)) / rate
        tone = 0.5 * np.sin(2 * np.pi * 300 * at)
        noise = 0.3 * np.random.default_rng(1).standard_normal(len(at))
        samples = np.concatenate([np.zeros(len(at)), tone, noise, np.zeros(len(at))]).astype("float32")
        tokens = ["<pad>", "a", "s"]
        lp = self.log_probs(60, {18: 1, 40: 2})
        words = [[{"phone": "a", "symbols": ["a"], "stop": False}, {"phone": "s", "symbols": ["s"], "stop": False}]]
        times, outside = aligner.align(lp, samples, 1.2, words, tokens)
        (a, s), = times
        self.assertAlmostEqual(a[0], 0.3, delta=0.02)
        self.assertAlmostEqual(a[1], 0.6, delta=0.01)
        self.assertEqual(a[1], s[0])
        self.assertAlmostEqual(s[1], 0.9, delta=0.02)
        self.assertEqual((a[2], s[2], outside), (True, True, 0.0))
        # the same text without the noise: what is left out is speech outside the words
        times, outside = aligner.align(self.log_probs(60, {18: 1}), np.concatenate(
            [samples[:int(0.6 * rate)], np.zeros(rate // 5), samples[int(0.6 * rate):]]).astype("float32"), 1.4,
            [words[0][:1]], tokens)
        self.assertLessEqual(times[0][0][1], 0.65)
        self.assertGreaterEqual(outside, 0.28)


if __name__ == "__main__":
    unittest.main()
