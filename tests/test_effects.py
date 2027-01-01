import array
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from gvoice import cli, effects, i18n, schema as S
from gvoice.errors import GvoiceError

ROOT = Path(__file__).resolve().parent.parent
RATE = 24000
HAVE_FFMPEG = shutil.which("ffmpeg") is not None


def chain(*steps):
    return {"name": "t", "steps": list(steps)}


def make_voice(path, noise=0.0002, lead=0.5, voice=3.0, tail=0.5):
    """Fake voice: a 150 Hz tone with harmonics, 4 Hz amplitude modulated, between two stretches of silence, all
    over white noise of the given RMS."""
    rng = random.Random(7)
    total = int(RATE * (lead + voice + tail))
    samples = array.array("h")
    for i in range(total):
        t = i / RATE
        value = rng.gauss(0, noise)
        if lead <= t < lead + voice:
            env = 0.6 + 0.4 * math.sin(2 * math.pi * 4 * t)
            value += 0.1 * env * sum(math.sin(2 * math.pi * 150 * k * t) / k for k in (1, 2, 3))
        samples.append(int(max(-1, min(1, value)) * 32767))
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(RATE)
        fh.writeframes(samples.tobytes())


def fake_run(args):
    """Stand-in for `effects._run` that writes the output file (the last argument), as ffmpeg would."""
    Path(args[-1]).write_bytes(b"out")
    return ""


def read(path):
    with wave.open(str(path), "rb") as fh:
        return array.array("h", fh.readframes(fh.getnframes())).tolist(), fh.getframerate()


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values)) / 32768


def lufs(path):
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", done.stderr)[-1])


def _touch_output(args):
    """`_run` stand-in: ffmpeg would create the last argument (the temporary output)."""
    Path(args[-1]).write_bytes(b"")
    return ""


class Compile(unittest.TestCase):
    def test_simple_steps(self):
        cases = [
            ({"type": "highpass", "freqHz": 80}, "highpass=f=80"),
            ({"type": "lowpass", "freqHz": 7500.5}, "lowpass=f=7500.5"),
            ({"type": "equalizer", "freqHz": 200, "widthOctaves": 1, "gainDb": -3},
             "equalizer=f=200:width_type=o:w=1:g=-3"),
            ({"type": "gain", "gainDb": 2.5}, "volume=2.5dB"),
        ]
        for step, expected in cases:
            self.assertEqual(effects.compile_chain(chain(step)), expected)

    def test_cleaning_steps(self):
        self.assertEqual(effects.compile_chain(chain({"type": "denoise", "strength": 0.5})),
                         "afftdn=nr=15:nf=-45:tn=1:tr=1")
        self.assertEqual(effects.compile_chain(chain({"type": "denoise", "strength": 0})),
                         "afftdn=nr=0.01:nf=-45:tn=1:tr=1")
        self.assertEqual(effects.compile_chain(chain({"type": "dereverb", "strength": 1})),
                         "agate=threshold=0.01:ratio=6:attack=5:release=60:knee=4")
        trim = effects.compile_chain(chain({"type": "trimSilence", "thresholdDb": -50, "marginMs": 150}))
        one = "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.15:detection=peak"
        self.assertEqual(trim, "%s,areverse,%s,areverse" % (one, one))
        self.assertEqual(effects.compile_chain(chain({"type": "loudnorm", "targetLufs": -16})),
                         "loudnorm=I=-16:TP=-1.5:LRA=11")

    def test_loudnorm_second_pass_uses_the_measures(self):
        measured = {"input_i": "-24.1", "input_tp": "-3.0", "input_lra": "4.2", "input_thresh": "-35.0",
                    "target_offset": "0.3"}
        text = effects.compile_chain(chain({"type": "loudnorm", "targetLufs": -16, "truePeakDb": -2}), measured)
        self.assertEqual(text, "loudnorm=I=-16:TP=-2:LRA=11:measured_I=-24.1:measured_TP=-3.0:measured_LRA=4.2:"
                               "measured_thresh=-35.0:offset=0.3:linear=true")

    def test_loudnorm_second_pass_is_skipped_when_a_measure_is_not_finite(self):
        # Silent input: ffmpeg measures "-inf" and loudnorm rejects it as a measured_* value.
        step = chain({"type": "loudnorm", "targetLufs": -16})
        for bad in ("-inf", "inf", "nan"):
            measured = {"input_i": bad, "input_tp": "-inf", "input_lra": "0.00", "input_thresh": "-70.00",
                        "target_offset": "inf"}
            self.assertEqual(effects.compile_chain(step, measured), "loudnorm=I=-16:TP=-1.5:LRA=11")

    def test_apply_with_silent_measures_runs_the_plain_loudnorm(self):
        silent = {"input_i": "-inf", "input_tp": "-inf", "input_lra": "0.00", "input_thresh": "-inf",
                  "target_offset": "inf"}
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            with mock.patch.object(effects, "_measure", return_value=silent), \
                    mock.patch.object(effects, "_run", side_effect=fake_run) as run:
                filters = effects.apply(chain({"type": "loudnorm", "targetLufs": -16}), src, Path(tmp) / "b.wav")
        self.assertNotIn("measured_", filters)
        self.assertNotIn("measured_", " ".join(run.call_args[0][0]))

    def test_steps_join_in_order(self):
        text = effects.compile_chain(chain({"type": "highpass", "freqHz": 80}, {"type": "gain", "gainDb": 1}))
        self.assertEqual(text, "highpass=f=80,volume=1dB")

    def test_new_steps(self):
        self.assertEqual(effects.compile_chain(chain({"type": "pitch", "semitones": 0}), rate=RATE), "anull")
        self.assertEqual(effects.compile_chain(chain({"type": "saturation", "drive": 0})), "anull")
        self.assertIn("asetrate=96000,atempo=0.5,atempo=0.5,",
                      effects.compile_chain(chain({"type": "pitch", "semitones": 24}), rate=RATE))
        self.assertIn("asetrate=12000,atempo=2,aresample=48000",
                      effects.compile_chain(chain({"type": "pitch", "semitones": -24}), rate=48000).replace(
                          "atempo=2,atempo=2", "atempo=2"))
        self.assertNotIn("[out]", effects.compile_chain(chain({"type": "gain", "gainDb": 1})))

    def test_apply_rejects_an_invalid_chain_before_running_ffmpeg(self):
        with self.assertRaises(GvoiceError) as caught:
            effects.apply(chain({"type": "denoise"}), "a.wav", "b.wav")
        self.assertEqual(caught.exception.code, "effects.invalid")

    def test_apply_rejects_the_same_file_as_input_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            (Path(tmp) / "link.wav").symlink_to(src)
            for dst in (src, Path(tmp) / "." / "a.wav", Path(tmp) / "link.wav"):
                with mock.patch.object(effects, "_run") as run, self.assertRaises(GvoiceError) as caught:
                    effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
                self.assertEqual(caught.exception.code, "effects.same_file")
                self.assertIn(str(src), caught.exception.message("en"))
                self.assertIn("mismo archivo", caught.exception.message("es"))
                run.assert_not_called()

    def test_apply_rejects_a_directory_or_a_nameless_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            (Path(tmp) / "sub.wav").mkdir()
            for dst in (Path(tmp) / "sub.wav", Path(tmp), Path("."), Path("/"), Path("..")):
                with mock.patch.object(effects, "_run") as run, self.assertRaises(GvoiceError) as caught:
                    effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
                self.assertEqual(caught.exception.code, "effects.bad_output", dst)
                self.assertIn("directory", caught.exception.message("en"))
                self.assertIn("directorio", caught.exception.message("es"))
                run.assert_not_called()

    def test_apply_rejects_an_output_that_is_not_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            for name in ("out.mp3", "out", "out.wav.txt"):
                with mock.patch.object(effects, "_run") as run, self.assertRaises(GvoiceError) as caught:
                    effects.apply(chain({"type": "gain", "gainDb": 1}), src, Path(tmp) / name)
                self.assertEqual(caught.exception.code, "effects.bad_extension", name)
                self.assertIn(".wav", caught.exception.message("en"))
                run.assert_not_called()
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.wav"])

    def test_apply_writes_through_a_symlink_output_and_keeps_the_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, real, link = Path(tmp) / "a.wav", Path(tmp) / "real.wav", Path(tmp) / "link.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            real.write_bytes(b"old")
            link.symlink_to(real)
            with mock.patch.object(effects, "_run", side_effect=fake_run):
                effects.apply(chain({"type": "gain", "gainDb": 1}), src, link)
            self.assertTrue(link.is_symlink())
            self.assertEqual(real.read_bytes(), b"out")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.wav", "link.wav", "real.wav"])

    def test_apply_temp_is_exclusive_unguessable_and_in_the_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            seen = []

            def run(args):
                seen.append(Path(args[-1]))
                self.assertTrue(Path(args[-1]).is_file())  # created before ffmpeg runs (exclusive creation)
                return fake_run(args)
            with mock.patch.object(effects, "_run", side_effect=run):
                effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
            self.assertNotIn(str(os.getpid()), seen[0].name)
            self.assertEqual(seen[0].parent, dst.parent)

    def test_apply_writes_a_wav_temp_then_replaces_dst(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            dst.write_bytes(b"old")
            seen = []

            def run(args):
                seen.append(args)
                self.assertEqual(dst.read_bytes(), b"old")  # not touched while ffmpeg runs
                return fake_run(args)
            with mock.patch.object(effects, "_run", side_effect=run):
                effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
            args = seen[0]
            self.assertEqual(args[-3:-1], ["-f", "wav"])
            self.assertNotEqual(Path(args[-1]), dst)
            self.assertEqual(Path(args[-1]).parent, dst.parent)
            self.assertEqual(dst.read_bytes(), b"out")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.wav", "b.wav"])

    def test_apply_removes_the_temp_and_keeps_dst_when_ffmpeg_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            dst.write_bytes(b"old")

            def run(args):
                Path(args[-1]).write_bytes(b"partial")
                raise GvoiceError("effects.failed", reason="boom")
            with mock.patch.object(effects, "_run", side_effect=run), self.assertRaises(GvoiceError) as caught:
                effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
            self.assertEqual(caught.exception.code, "effects.failed")
            self.assertEqual(dst.read_bytes(), b"old")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.wav", "b.wav"])

    def test_n_has_no_trailing_zeros(self):
        self.assertEqual([effects._n(v) for v in (0, 0.00001, 10, 1.5, -2.25)], ["0", "0", "10", "1.5", "-2.25"])

    def test_apply_rejects_two_loudnorm(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.wav"
            src.write_bytes(b"")
            step = {"type": "loudnorm", "targetLufs": -16}
            with self.assertRaises(GvoiceError) as caught:
                effects.apply(chain(step, step), src, Path(tmp) / "b.wav")
            self.assertEqual(caught.exception.code, "effects.many_loudnorm")


def write_wav_header(path, rate, fmt, bits, extensible=False):
    """A WAV with an empty data chunk and the given fmt: 1 PCM, 3 IEEE float, or extensible (a `wave`-unreadable one)."""
    tag = 0xFFFE if extensible else fmt
    body = struct.pack("<HHIIHH", tag, 1, rate, rate * bits // 8, bits // 8, bits)
    if extensible:
        body += struct.pack("<HHI", 22, bits, 4) + struct.pack("<H", fmt) + b"\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
    data = b"WAVE" + b"fmt " + struct.pack("<I", len(body)) + body + b"LIST" + struct.pack("<I", 3) + b"abc\x00" \
        + b"data" + struct.pack("<I", 0)
    Path(path).write_bytes(b"RIFF" + struct.pack("<I", len(data)) + data)


class Rate(unittest.TestCase):
    def test_rate_is_read_from_any_wav_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, kw in (("pcm", dict(fmt=1, bits=16)), ("float", dict(fmt=3, bits=32)),
                             ("ext", dict(fmt=3, bits=32, extensible=True))):
                path = Path(tmp) / (name + ".wav")
                write_wav_header(path, rate=24000, **kw)
                self.assertEqual(effects._rate(path), 24000, name)
            (Path(tmp) / "x.wav").write_bytes(b"not a wav at all")
            self.assertIsNone(effects._rate(Path(tmp) / "x.wav"))

    def test_apply_always_pins_the_output_to_the_source_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.wav"
            write_wav_header(src, rate=24000, fmt=3, bits=32)  # float: `wave` cannot read it
            with mock.patch.object(effects, "_run", side_effect=fake_run) as run:
                filters = effects.apply(chain({"type": "gain", "gainDb": 1}), src, Path(tmp) / "b.wav")
        self.assertEqual(filters, "volume=1dB,aresample=24000")
        self.assertIn("volume=1dB,aresample=24000", run.call_args[0][0])


class Schema(unittest.TestCase):
    def errors(self, step):
        return sorted((e.path, e.code) for e in S.validate(chain(step), S.load_schema("effect-chain")))

    def test_new_steps_require_and_admit_only_their_own_parameters(self):
        self.assertEqual(self.errors({"type": "denoise", "strength": 0.5}), [])
        self.assertEqual(self.errors({"type": "trimSilence", "thresholdDb": -50}), [])
        self.assertEqual(self.errors({"type": "loudnorm", "targetLufs": -16, "truePeakDb": -1.5, "lra": 7}), [])
        self.assertNotEqual(self.errors({"type": "denoise"}), [])
        self.assertNotEqual(self.errors({"type": "denoise", "strength": 2}), [])
        self.assertNotEqual(self.errors({"type": "dereverb", "strength": 0.5, "lra": 7}), [])
        self.assertNotEqual(self.errors({"type": "trimSilence", "marginMs": 10}), [])
        self.assertNotEqual(self.errors({"type": "loudnorm", "targetLufs": 3}), [])
        self.assertNotEqual(self.errors({"type": "loudnorm", "targetLufs": -16, "strength": 1}), [])


class Preset(unittest.TestCase):
    def test_lectura_is_valid_and_ordered_without_colouring(self):
        data = json.loads((ROOT / "gvoice" / "effect_presets" / "lectura.json").read_text(encoding="utf-8"))
        self.assertEqual(S.validate(data, S.load_schema("effect-chain")), [])
        self.assertEqual([s["type"] for s in data["steps"]], ["denoise", "dereverb", "trimSilence", "loudnorm"])
        self.assertEqual(data["steps"][-1]["targetLufs"], -16)
        self.assertIn("lectura", effects.presets())
        self.assertEqual(effects.load_chain("lectura"), data)

    def test_load_chain_from_a_path_and_unreadable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            path.write_text(json.dumps(chain({"type": "gain", "gainDb": 1})), encoding="utf-8")
            self.assertEqual(effects.load_chain(str(path))["steps"][0]["type"], "gain")
            with self.assertRaises(GvoiceError) as caught:
                effects.load_chain(str(Path(tmp) / "nope.json"))
            self.assertEqual(caught.exception.code, "effects.unreadable")

    def test_preset_names_are_sanitised_and_a_local_file_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "lectura"
            local.write_text(json.dumps(chain({"type": "gain", "gainDb": 7})), encoding="utf-8")
            (Path(tmp) / "x.json").write_text("{}", encoding="utf-8")
            old = os.getcwd()
            os.chdir(tmp)
            try:
                self.assertEqual(effects.load_chain("lectura")["steps"][0]["type"], "gain")  # file, not the preset
                os.remove(local)
                self.assertEqual(effects.load_chain("lectura")["name"], "lectura")  # now the preset
                for name in ("../effect_presets/lectura", "x/../lectura", "Lectura", "lectura.json", ".."):
                    with self.assertRaises(GvoiceError) as caught:
                        effects.load_chain(name)
                    self.assertEqual(caught.exception.code, "effects.unreadable", name)
            finally:
                os.chdir(old)

    def test_preset_names_are_sanitised_and_explicit_files_win(self):
        for bad in ("", "../x", "a/b", ".."):
            with self.assertRaises(GvoiceError) as caught:
                effects.load_chain(bad)
            self.assertEqual(caught.exception.code, "effects.unreadable")
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "lectura.json"
            local.write_text(json.dumps(chain({"type": "gain", "gainDb": 3})), encoding="utf-8")
            self.assertEqual(effects.load_chain(str(local))["steps"][0]["type"], "gain")

    def test_apply_refuses_the_same_file_and_cleans_its_temporary(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.wav"
            write_wav_header(src, rate=RATE, fmt=1, bits=16)
            link = Path(tmp) / "link.wav"
            link.symlink_to(src)
            with mock.patch.object(effects, "_run", side_effect=_touch_output) as run:
                for dst in (src, link):
                    with self.assertRaises(GvoiceError) as caught:
                        effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
                    self.assertEqual(caught.exception.code, "effects.same_file")
                    self.assertIn("are the same file", caught.exception.message("en"))
                run.assert_not_called()
            dst = Path(tmp) / "b.wav"
            with mock.patch.object(effects, "_run", side_effect=GvoiceError("effects.failed", reason="x")):
                with self.assertRaises(GvoiceError):
                    effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.wav", "link.wav"])
            with mock.patch.object(effects, "_run", side_effect=_touch_output) as run:
                effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
            args = run.call_args[0][0]
            self.assertEqual(args[args.index("-f") + 1], "wav")
            self.assertNotEqual(args[-1], str(dst))
            self.assertEqual(Path(args[-1]).parent, dst.parent)

    def test_effect_texts_exist_in_both_languages(self):
        for code in ("impulse_missing", "impulse_unreadable", "invalid", "unreadable", "no_ffmpeg", "failed", "many_loudnorm", "same_file",
                     "bad_output", "bad_extension"):
            for lang in ("es", "en"):
                self.assertNotEqual(i18n.t("error.effects." + code, lang, type="x", path="x", reason="x"),
                                    "error.effects." + code)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg is not installed")
class WithFfmpeg(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_trim_silence_cuts_start_and_end_keeping_the_margin(self):
        src, dst = self.dir / "in.wav", self.dir / "out.wav"
        make_voice(src)
        effects.apply(chain({"type": "trimSilence", "thresholdDb": -50, "marginMs": 100}), src, dst)
        values, rate = read(dst)
        self.assertEqual(rate, RATE)
        self.assertAlmostEqual(len(values) / rate, 3.0 + 0.2, delta=0.1)  # 3 s of voice + 100 ms each side
        self.assertGreater(rms(values[: rate // 20]), 0)  # the margin is still there, not cut to nothing

    def test_denoise_lowers_the_background_noise(self):
        src, dst = self.dir / "in.wav", self.dir / "out.wav"
        make_voice(src, noise=0.01)
        effects.apply(chain({"type": "denoise", "strength": 1}), src, dst)
        before, _ = read(src)
        after, _ = read(dst)
        gap = slice(int(RATE * 0.1), int(RATE * 0.4))
        self.assertLess(rms(after[gap]), rms(before[gap]) * 0.5)

    def test_dereverb_gates_the_gaps_but_keeps_the_voice(self):
        src, dst = self.dir / "in.wav", self.dir / "out.wav"
        make_voice(src, noise=0.003)
        effects.apply(chain({"type": "dereverb", "strength": 1}), src, dst)
        before, _ = read(src)
        after, _ = read(dst)
        gap, speech = slice(int(RATE * 0.1), int(RATE * 0.4)), slice(RATE, RATE * 3)
        self.assertLess(rms(after[gap]), rms(before[gap]) * 0.5)
        self.assertGreater(rms(after[speech]), rms(before[speech]) * 0.8)

    def test_loudnorm_lands_on_the_target_within_one_lu(self):
        src, dst = self.dir / "in.wav", self.dir / "out.wav"
        make_voice(src)
        self.assertLess(abs(lufs(src) + 16), 99)
        self.assertGreater(abs(lufs(src) + 16), 3)  # the source is not already there
        effects.apply(chain({"type": "loudnorm", "targetLufs": -16}), src, dst)
        self.assertAlmostEqual(lufs(dst), -16, delta=1)
        self.assertEqual(read(dst)[1], RATE)

    def test_lectura_preset_end_to_end(self):
        src, dst = self.dir / "in.wav", self.dir / "out.wav"
        make_voice(src, noise=0.004)
        filters = effects.apply(effects.load_chain("lectura"), src, dst)
        self.assertTrue(filters.startswith("afftdn="))
        values, rate = read(dst)
        self.assertLess(len(values) / rate, 3.6)
        self.assertAlmostEqual(lufs(dst), -16, delta=1)

    def test_cli_fx_apply_json(self):
        src, dst = self.dir / "in.wav", self.dir / "out.wav"
        make_voice(src)
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["fx", "apply", "lectura", str(src), str(dst), "--json", "--lang", "en"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual((data["chain"], data["output"]), ("lectura", str(dst)))
        self.assertIn("loudnorm=", data["filter"])
        self.assertTrue(dst.is_file())

    def test_failing_replace_is_a_translated_error_not_a_raw_oserror(self):
        src, dst = self.dir / "in.wav", self.dir / "out.wav"
        write_wav_header(src, rate=24000, fmt=3, bits=32)
        with mock.patch.object(effects, "_run", side_effect=_touch_output), \
                mock.patch("gvoice.effects.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(GvoiceError) as cm:
                effects.apply(chain({"type": "gain", "gainDb": 1}), src, dst)
        self.assertEqual((cm.exception.code, cm.exception.params["reason"]), ("effects.failed", "disk full"))
        self.assertEqual(cm.exception.message("en"), "ffmpeg failed: disk full")
        self.assertFalse(list(self.dir.glob(".*.tmp")))


def tone(path, freq, seconds=1.0, level=0.3, rate=RATE, channels=1):
    samples = array.array("h", (int(level * 32767 * math.sin(2 * math.pi * freq * (i // channels) / rate))
                                for i in range(int(rate * seconds) * channels)))
    write_wav(path, samples, rate, channels)


def write_wav(path, samples, rate=RATE, channels=1):
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(channels)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(array.array("h", samples).tobytes())


def power(values, freq, rate=RATE):
    """Amplitude (full scale = 1) of the component of `values` at `freq`."""
    re_ = sum(v * math.cos(2 * math.pi * freq * i / rate) for i, v in enumerate(values))
    im = sum(v * math.sin(2 * math.pi * freq * i / rate) for i, v in enumerate(values))
    return 2 * math.hypot(re_, im) / len(values) / 32768


def frequency(values, rate):
    """Mean frequency from the rising zero crossings (linear interpolation)."""
    ups = [i - values[i] / (values[i] - values[i - 1]) for i in range(1, len(values)) if values[i - 1] < 0 <= values[i]]
    return (len(ups) - 1) * rate / (ups[-1] - ups[0])


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg is not installed")
class Sound(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.src, self.dst = self.dir / "in.wav", self.dir / "out.wav"

    def run_chain(self, *steps):
        effects.apply(chain(*steps), self.src, self.dst, folder=self.dir)
        return read(self.dst)[0]

    def impulse(self, name, taps, rate=RATE, channels=1, tail=0):
        samples = [0] * (max(taps) + 1 + tail) * channels
        for at, value in taps.items():
            samples[at * channels:(at + 1) * channels] = [int(value * 32767)] * channels
        write_wav(self.dir / name, samples, rate, channels)

    def test_pitch_moves_the_frequency_and_keeps_the_duration(self):
        for rate, semitones in ((RATE, 12), (RATE, -12), (48000, 3), (22050, -5), (RATE, 24), (RATE, -24)):
            tone(self.src, 440, rate=rate)
            values = self.run_chain({"type": "pitch", "semitones": semitones})
            self.assertEqual(len(values), rate, semitones)
            middle = values[rate // 5: rate * 4 // 5]
            self.assertAlmostEqual(frequency(middle, rate) / (440 * 2 ** (semitones / 12)), 1, delta=0.01)
            self.assertGreater(rms(values[-rate // 10:]), 0.1, semitones)  # the end is not lost

    def test_pitch_of_zero_semitones_changes_nothing(self):
        tone(self.src, 440)
        self.assertEqual(self.run_chain({"type": "pitch", "semitones": 0}), read(self.src)[0])

    def test_saturation_adds_harmonics_and_keeps_quiet_audio(self):
        tone(self.src, 300, level=0.8)
        values = self.run_chain({"type": "saturation", "drive": 0.8})
        self.assertLess(power(read(self.src)[0], 900), 0.001)
        self.assertGreater(power(values, 900), 0.02)
        tone(self.src, 300, level=0.01)
        self.assertAlmostEqual(power(self.run_chain({"type": "saturation", "drive": 0.8}), 300), 0.01, delta=0.001)

    def test_reverb_keeps_the_tail_with_the_levels_of_the_chain(self):
        tone(self.src, 500, seconds=0.5, level=0.4)
        self.impulse("ir.wav", {2400: 0.5})  # a single echo 0.1 s later, at half level
        values = self.run_chain({"type": "reverb", "impulse": "./ir.wav", "wet": 0.5, "dry": 0.8})
        self.assertEqual(len(values), 12000 + 2401)
        self.assertAlmostEqual(power(values[:2400], 500), 0.4 * 0.8, delta=0.01)
        self.assertAlmostEqual(power(values[12000:14400], 500), 0.4 * 0.5 * 0.5, delta=0.01)

    def test_reverb_level_does_not_depend_on_the_rate_or_channels_of_the_impulse(self):
        tone(self.src, 500, seconds=0.5, level=0.4)
        for rate, channels in ((48000, 1), (12000, 2)):
            self.impulse("ir.wav", {rate // 10: 0.5}, rate, channels, tail=rate // 10)
            values = self.run_chain({"type": "reverb", "impulse": "ir.wav", "wet": 1, "dry": 0})
            self.assertAlmostEqual(power(values[4800:9600], 500), 0.2, delta=0.02, msg=(rate, channels))
            self.assertEqual(read(self.dst)[1], RATE)

    def test_two_reverbs_in_any_position_with_loudnorm_and_trim(self):
        make_voice(self.src)
        self.impulse("a.wav", {0: 0.5, 4800: 0.3})
        self.impulse("b.wav", {9600: 0.5})
        filters = effects.apply(chain({"type": "highpass", "freqHz": 80},
                                      {"type": "reverb", "impulse": "a.wav", "wet": 1, "dry": 0},
                                      {"type": "pitch", "semitones": -2},
                                      {"type": "reverb", "impulse": "b.wav", "wet": 1},
                                      {"type": "trimSilence", "thresholdDb": -45, "marginMs": 0},
                                      {"type": "loudnorm", "targetLufs": -16}),
                                self.src, self.dst, folder=self.dir)
        self.assertIn("measured_I=", filters)
        self.assertAlmostEqual(lufs(self.dst), -16, delta=1)
        # 3 s of voice, plus the echoes of 0.2 s and 0.4 s: the tail survives the trim, the silence does not
        self.assertAlmostEqual(len(read(self.dst)[0]) / RATE, 3.6, delta=0.15)

    def test_chorus_modulates_a_delayed_copy(self):
        tone(self.src, 1000, level=0.3)
        step = {"type": "chorus", "delayMs": 30, "depth": 1, "rateHz": 2, "wet": 1}
        values = self.run_chain(step)
        dry = read(self.src)[0]
        copy = [v - d for v, d in zip(values, dry)]
        self.assertLess(rms(copy[:int(0.024 * RATE)]), 0.001)  # the swing goes at most 5 ms below the delay
        middle = copy[4800:19200]
        self.assertGreater(rms(middle), 0.15)
        self.assertLess(power(middle, 1000), 0.2)  # the modulation spreads it away from the tone
        values = self.run_chain(dict(step, depth=0))
        still = [v - d for v, d in zip(values, dry)][4800:19200]
        self.assertAlmostEqual(power(still, 1000), 0.3, delta=0.01)

    def test_chorus_delays_the_copy_by_exactly_delay_ms_and_keeps_its_end(self):
        for rate in (11025, 16000, 24000, 44100, 48000):
            click = [0] * (rate // 2)
            click[1000] = click[-1] = 16000
            write_wav(self.src, click, rate)
            values = self.run_chain({"type": "chorus", "delayMs": 20, "depth": 0, "rateHz": 1, "wet": 0.5})
            echoes = [i for i, v in enumerate(values) if 4000 < abs(v) < 12000]
            self.assertEqual(len(echoes), 2, (rate, echoes))  # the click of the last sample has its echo too
            for at, echo in zip((1000, len(click) - 1), echoes):
                self.assertAlmostEqual(echo - at, rate * 0.02, delta=1, msg=rate)

    def test_chorus_after_loudnorm_keeps_its_delay(self):
        make_voice(self.src)
        loud = {"type": "loudnorm", "targetLufs": -23}  # its output is at 192 kHz
        plain = self.run_chain(loud)
        values = self.run_chain(loud, {"type": "chorus", "delayMs": 100, "depth": 0, "rateHz": 1, "wet": 1})
        copy = [v - d for v, d in zip(values, plain)]
        lag = RATE // 10
        self.assertLess(rms([c - d for c, d in zip(copy[lag:], plain[:-lag])]), 0.002)

    def test_an_impulse_longer_than_30_s_is_refused_with_its_own_message(self):
        tone(self.src, 500, seconds=0.1)
        step = {"type": "reverb", "impulse": "ir.wav"}
        write_wav(self.dir / "ir.wav", [100] * (8000 * 30), 8000)
        self.run_chain(step)  # 30 s is still accepted
        write_wav(self.dir / "ir.wav", [100] * (8000 * 30 + 1), 8000)
        with self.assertRaises(GvoiceError) as caught:
            self.run_chain(step)
        self.assertEqual(caught.exception.code, "effects.impulse_too_long")
        for lang in ("es", "en"):
            self.assertIn("30 s", caught.exception.message(lang))

    def test_impulse_problems_are_named(self):
        tone(self.src, 500)
        (self.dir / "bad.wav").write_bytes(b"not a wav")
        (self.dir / "sub").mkdir()
        self.impulse("ir.wav", {0: 0.5})
        (self.dir / "sub" / "out.wav").symlink_to(self.dir / "ir.wav")
        for folder, name, code in ((self.dir, "no.wav", "effects.impulse_missing"),
                                   (self.dir, "bad.wav", "effects.impulse_unreadable"),
                                   (self.dir / "sub", "out.wav", "path.escapes"),
                                   (None, "ir.wav", "effects.impulse_missing")):
            with self.assertRaises(GvoiceError) as caught:
                effects.apply(chain({"type": "reverb", "impulse": name}), self.src, self.dst, folder=folder)
            if code != "path.escapes":
                self.assertEqual(caught.exception.code, code)
            else:
                self.assertIn("path", caught.exception.code)
            self.assertFalse(self.dst.exists())

    def test_cli_takes_the_impulse_from_the_folder_of_the_chain(self):
        import contextlib
        import io
        tone(self.src, 500, seconds=0.2)
        (self.dir / "fx").mkdir()
        self.impulse("fx/ir.wav", {2400: 0.5})
        path = self.dir / "fx" / "c.json"
        path.write_text(json.dumps(chain({"type": "reverb", "impulse": "ir.wav"})), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["fx", "apply", str(path), str(self.src), str(self.dst), "--lang", "es"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertEqual(len(read(self.dst)[0]), 4800 + 2401)


if __name__ == "__main__":
    unittest.main()
