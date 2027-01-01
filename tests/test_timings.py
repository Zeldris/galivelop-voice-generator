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

from gvoice import cli, espeak, machine_lock, phoneme_audit, recognizer, schema, timings
from gvoice.cotovia import Word
from gvoice.errors import GvoiceError

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "verif"))
import timings as aligner  # noqa: E402  (verif/timings.py)

FAKE = str(ROOT / "tests" / "fake_timings.py")
FAKE_ESPEAK = str(ROOT / "tests" / "fake_espeak.py")
NUMPY = importlib.util.find_spec("numpy") is not None
EXAMPLES = ("examples/timings-es", "examples/timings-en")
EXAMPLE_TEXT = ("En la galería tienes capturas de la web funcionando, para que veas cómo se ve un análisis antes de "
                "probarlo.")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = mock.patch.dict(os.environ, {
            "GVOICE_DATA_HOME": str(self.dir / "data"), "GVOICE_CONFIG_HOME": str(self.dir / "config"),
            "GALIVELOP_STATE_HOME": str(self.dir / "state"),  # its own lock: never wait for the real GPU turn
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

    def test_speech_without_text(self):
        error = self.fails("timings.speech_outside", FAKE_TIMINGS_UNWRITTEN="2")
        self.assertIn("2.5 s", error.message("en"))
        self.run_timings(FAKE_TIMINGS_UNWRITTEN="1")

    def test_the_thresholds_and_the_limit_go_in_the_request(self):
        kept = self.dir / "request.json"
        self.run_timings(FAKE_TIMINGS_REQUEST=str(kept))
        item = json.loads(kept.read_text(encoding="utf-8"))["items"][0]
        self.assertEqual((item["min_heard"], item["min_unwritten"], item["max_s"]), (0.85, 2, 600))

    def test_the_errors_of_the_audio_that_the_engine_finds(self):
        self.assertIn("600 s", self.fails("timings.too_long", FAKE_TIMINGS_ERROR="too_long").message("en"))
        error = self.fails("timings.audio_unreadable", FAKE_TIMINGS_ERROR="unreadable")
        self.assertIn("it is not audio", error.message("en"))

    def test_an_audio_that_changes_while_it_is_analysed(self):
        self.fails("timings.audio_changed", FAKE_TIMINGS_TOUCH="1")

    def test_times_that_are_not_consistent_are_not_given(self):
        self.fails("timings.invariant", FAKE_TIMINGS_DURATION="0.4")

    def test_the_engine(self):
        self.fails("timings.missing", **{timings.SCRIPT_ENV: str(self.dir / "none.py")})
        self.assertIn("it broke", self.fails("timings.failed", FAKE_TIMINGS_CRASH="1").message("en"))
        good = '{"version":1,"results":[{"id":"a","duration_s":1,"heard":1,"unwritten":0,"unwritten_at_s":0,'
        for output in ("", "{}", '{"version":1,"results":[]}', good + '"words":[]}]}', good + '"words":null}]}',
                       good + '"words":[[[0,1,1],[0,1,true]],[[0,1,true],[0,1,true]]]}]}',
                       '{"version":1,"results":[{"id":"a","error":"other","reason":"x"}]}'):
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
        written = self.dir / "toma ñ.wav.timings.json"
        self.assertIn(str(written), out)
        self.assertEqual(json.loads(written.read_text(encoding="utf-8"))["words"][0]["text"], "ab")

    def test_the_wav_and_the_mp3_of_a_take_do_not_share_the_output(self):
        self.assertEqual([timings.default_out("a/toma.%s" % ext).name for ext in ("wav", "mp3")],
                         ["toma.wav.timings.json", "toma.mp3.timings.json"])

    def test_json_text_file_and_out(self):
        (self.dir / "t.txt").write_text("ab cd\n", encoding="utf-8")
        target = self.dir / "sub" / "x.json"
        code, out, err = self.command("--language", "en", "--text-file", str(self.dir / "t.txt"), "--out",
                                      str(target), "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), json.loads(target.read_text(encoding="utf-8")))

    def test_an_error_writes_nothing(self):
        code, _, err = self.command("--language", "es", "--text", "ab", FAKE_TIMINGS_UNWRITTEN="3")
        self.assertEqual(code, 1)
        self.assertIn("speech without text", err)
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

    def run_main(self, read, max_s=600):
        loaded, out = [], io.BytesIO()

        def load(folder):
            loaded.append(folder)
            return lambda seconds, samples, item: {"duration_s": seconds, "words": None}

        item = {"id": "a", "audio": "a.wav", "words": [[{"phone": "a", "symbols": ["a"], "stop": False}]],
                "min_heard": 0.85, "min_unwritten": 2, "max_s": max_s}
        request = json.dumps({"version": 1, "items": [item]}).encode()
        self.assertEqual(aligner.main(["--model", "x"], load, io.BytesIO(request), out, read), 0)
        return json.loads(out.getvalue())["results"][0], loaded

    def test_the_audio_is_read_before_the_model_is_loaded(self):
        def broken(path, max_s):
            raise RuntimeError("not audio")

        result, loaded = self.run_main(broken)
        self.assertEqual((result, loaded), ({"id": "a", "error": "unreadable", "reason": "not audio"}, []))
        result, loaded = self.run_main(lambda path, max_s: None)
        self.assertEqual((result["error"], loaded), ("too_long", []))
        result, loaded = self.run_main(lambda path, max_s: (1.0, []))
        self.assertEqual((result["duration_s"], loaded), (1.0, ["x"]))

    def test_sounds_without_text(self):
        def count(best, peaks):
            return aligner.unwritten_sounds(best, peaks)

        self.assertEqual(count([0, 1, 1, 0, 2, 0, 3, 3, 0], [1, 6]), (1, 2))  # 2 between; 3 holds the next peak
        self.assertEqual(count([1, 0, 2, 3, 3, 0], [0, 4]), (1, 1))  # a run that goes on into the next peak
        self.assertEqual(count([1, 0, 2, 0, 2, 0, 3], [0, 6]), (1, 1))  # the recogniser repeats a sound
        self.assertEqual(count([1, 0, 2, 0, 1, 0, 2, 0, 3], [0, 8]), (3, 1))  # but not across another one
        self.assertEqual(count([4, 0, 5, 0, 1, 1], [5]), (2, 0))  # before the first peak, without its own run
        self.assertEqual(count([1, 1, 1, 0, 4, 5], [0]), (2, 1))  # after the last one
        self.assertEqual(count([1, 0, 2], [0, 2]), (0, 0))


@unittest.skipUnless(NUMPY, "numpy is not installed (run with the python of the verif venv)")
class AlignerTests(unittest.TestCase):
    def log_probs(self, frames, symbols, width=5):
        """A frame every 20 ms; `symbols`: {frame: index}; the rest is blank (0)."""
        import numpy as np
        lp = np.full((frames, width), -20.0, "float32")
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

    def tone_noise_tone(self, quiet=0.3):
        """`quiet` s of silence, 0.3 s of a tone, 0.3 s of a noise and `quiet` s of silence; the tokens and the words
        ``a s``."""
        import numpy as np
        rate = 16000
        at = np.arange(int(0.3 * rate)) / rate
        tone = 0.5 * np.sin(2 * np.pi * 300 * at)
        noise = 0.3 * np.random.default_rng(1).standard_normal(len(at))
        silence = np.zeros(int(quiet * rate))
        samples = np.concatenate([silence, tone, noise, silence]).astype("float32")
        words = [[{"phone": "a", "symbols": ["a"], "stop": False}, {"phone": "s", "symbols": ["s"], "stop": False}]]
        return samples, ["<pad>", "a", "s", "x", "y"], words

    def align(self, lp, samples, words, tokens):
        return aligner.align(lp, samples, len(samples) / 16000, words, tokens, 0.85, 2)

    def test_the_cut_between_a_tone_a_noise_and_a_silence(self):
        samples, tokens, words = self.tone_noise_tone()
        found = self.align(self.log_probs(60, {18: 1, 40: 2}), samples, words, tokens)
        (a, s), = found["words"]
        self.assertAlmostEqual(a[0], 0.3, delta=0.02)
        self.assertAlmostEqual(a[1], 0.6, delta=0.01)
        self.assertEqual(a[1], s[0])
        self.assertAlmostEqual(s[1], 0.9, delta=0.02)
        self.assertEqual((a[2], s[2], found["heard"], found["unwritten"]), (True, True, 1.0, 0))

    def test_no_times_and_no_cut_when_the_text_is_not_enough(self):
        samples, tokens, words = self.tone_noise_tone()
        with mock.patch.object(aligner, "cut", side_effect=AssertionError("cut")), \
                mock.patch.object(aligner, "features", side_effect=AssertionError("features")):
            found = self.align(self.log_probs(60, {5: 1, 12: 3, 20: 4, 40: 2}), samples, words, tokens)
            self.assertEqual((found["words"], found["heard"], found["unwritten"]), (None, 1.0, 2))
            self.assertAlmostEqual(found["unwritten_at_s"], 0.12)
            found = self.align(self.log_probs(60, {18: 1}), samples, words, tokens)
            self.assertEqual((found["words"], found["heard"]), (None, 0.5))

    def test_the_speech_level_ignores_the_digital_silence(self):
        import numpy as np
        samples, tokens, words = self.tone_noise_tone(quiet=15.0)
        samples[int(15.3 * 16000):int(15.6 * 16000)] *= 0.01  # -40 dB: a pause, if the level is the one of the tone
        words = [[words[0][0]], [words[0][1]]]
        found = self.align(self.log_probs(1530, {757: 1, 787: 2}), samples.astype(np.float32), words, tokens)
        self.assertAlmostEqual(found["words"][0][0][1], 15.3, delta=0.02)

    def test_the_silence_threshold(self):
        samples, tokens, words = self.tone_noise_tone()
        samples[int(0.6 * 16000):int(0.9 * 16000)] *= 0.033  # about 31 dB below the tone, as a breath
        words = [[words[0][0]], [words[0][1]]]
        found = self.align(self.log_probs(60, {18: 1, 40: 2}), samples, words, tokens)
        self.assertAlmostEqual(found["words"][0][0][1], 0.6, delta=0.02)
        self.assertGreater(found["words"][1][0][0], 0.75)  # it is silence up to the next sound

    def test_a_word_of_one_sound_between_pauses_has_a_length(self):
        import numpy as np
        for stop, least in ((False, 0.005), (True, 0.01)):
            starts, ends = [20, 40, 40], [40, 40, 60]
            aligner.widen(starts, ends, [1, 2 if stop else 1, 1], 100)
            self.assertAlmostEqual((ends[1] - starts[1]) * aligner.STEP_S, least)
            self.assertEqual(ends[1], starts[2])
        starts, ends = [10, 100], [100, 100]  # at the very end of the audio
        aligner.widen(starts, ends, [1, 2], 100)
        self.assertEqual((starts, ends), ([10, 98], [98, 100]))
        # a sound whose pause starts where the one before it ends: "a", alone, in silence
        samples = np.zeros(16000, "float32")
        words = [[{"phone": "a", "symbols": ["a"], "stop": False}]] * 1
        samples[:1600] = 0.5
        found = self.align(self.log_probs(49, {30: 1}), samples, words, ["<pad>", "a"])
        start, end, _ = found["words"][0][0]
        self.assertGreaterEqual(round(end - start, 4), 0.005)

    def test_no_matrix_of_the_cut_is_larger_than_its_limit(self):
        import numpy as np
        bands = np.random.default_rng(1).standard_normal((900, aligner.BANDS))
        anchors, stops = [10, 450, 880], [False, True, False]
        sizes, meshgrid = [], np.meshgrid

        def spy(x, y, **kw):
            sizes.append((len(x), len(y)))
            return meshgrid(x, y, **kw)

        with mock.patch.object(np, "meshgrid", spy):
            small = aligner.cut(bands, anchors, stops, 0, 2, 0, 900)
        self.assertLessEqual(max(max(s) for s in sizes), aligner.MATRIX)
        with mock.patch.object(aligner, "MATRIX", 10000):
            self.assertEqual(aligner.cut(bands, anchors, stops, 0, 2, 0, 900), small)


@unittest.skipUnless(NUMPY and importlib.util.find_spec("soundfile"),
                     "soundfile is not installed (run with the python of the verif venv)")
class ReadAudioTests(unittest.TestCase):
    def test_too_long_and_not_audio(self):
        path = str(ROOT / "examples" / "timings-es.wav")
        seconds, samples = aligner.read_audio(path, 600)
        self.assertEqual(len(samples), round(seconds * 16000))
        self.assertIsNone(aligner.read_audio(path, seconds - 0.1))
        with tempfile.TemporaryDirectory() as tmp:
            text = Path(tmp) / "a.wav"
            text.write_text("not audio", encoding="utf-8")
            item = {"id": "a", "audio": str(text), "max_s": 600}
            self.assertEqual(aligner.load_audio(item, aligner.read_audio)[1]["error"], "unreadable")


class RealAlignerTests(unittest.TestCase):
    """Smoke test against the real aligner on the Spanish example (it loads the recogniser: some seconds, about 2 GB).
    Skipped without the filter venv, the model or espeak-ng, so it runs only on a machine with `instalar.sh --verif`."""

    def setUp(self):
        env = mock.patch.dict(os.environ, {timings.SCRIPT_ENV: "", "GVOICE_ESPEAK_SCRIPT": ""})
        env.start()
        self.addCleanup(env.stop)
        try:
            recognizer.engine_command(timings.SCRIPT_ENV, timings.SCRIPT, 1, timings.TimingsError, "timings")
            espeak.transcribe("hola", "es")
        except GvoiceError as exc:
            self.skipTest(exc.message("en"))

    def test_a_real_run_gives_the_times_of_the_example(self):
        # The real machine turn on purpose (it loads a real model), but never queue for it: the turn can take hours.
        waited = []
        try:
            document = timings.run(ROOT / "examples" / "timings-es.wav", "es", EXAMPLE_TEXT,
                                   should_cancel=lambda: bool(waited), on_wait=lambda *_: waited.append(True))
        except machine_lock.WaitCancelled:
            self.skipTest("another program has the machine; run it again when it is free")
        kept = json.loads((ROOT / "examples" / "timings-es.json").read_text(encoding="utf-8"))
        self.assertEqual([w["text"] for w in document["words"]], [w["text"] for w in kept["words"]])
        for found, expected in zip(document["words"], kept["words"]):
            self.assertAlmostEqual(found["startS"], expected["startS"], delta=0.04, msg=found["text"])
            self.assertAlmostEqual(found["endS"], expected["endS"], delta=0.04, msg=found["text"])


if __name__ == "__main__":
    unittest.main()
