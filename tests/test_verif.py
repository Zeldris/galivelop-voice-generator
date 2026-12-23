"""verif/gvoice_check.py (0.3.0, C4): the stdin/stdout contract and the decision logic, with a fake backend (no
torch, whisper or venv)."""
import ast
import io
import json
import os
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from gvoice import schema

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verif"))

import gvoice_check  # noqa: E402
import nisqa_eval  # noqa: E402
import wer  # noqa: E402

SCRIPT = ROOT / "verif" / "gvoice_check.py"
TEXT = "A lectora le o texto enteiro sen deixar ningunha palabra atrás nin cambiar nada hoxe"
GOOD_NISQA = {k: {"media": 4.8, "peor": 4.5} for k in ("mos", "noi", "dis", "col", "tts_mos")}
LEVEL = {"duration_s": 5.0, "speech_db": -18.0, "clipped": 0.0}


class Fake:
    def __init__(self, heard=TEXT, **over):
        self.heard, self.over, self.calls = heard, over, []

    def _get(self, name, default):
        self.calls.append(name)
        value = self.over.get(name, default)
        if isinstance(value, Exception):
            raise value
        return value

    def level(self, wav):
        return self._get("level", LEVEL)

    def transcribe(self, wav, lang):
        return self._get("transcribe", self.heard)

    def cuts(self, wav, text):
        return self._get("cuts", {"events": [], "joins_with_cut": 0})

    def clicks(self, wav):
        return self._get("clicks", [])

    def rhythm(self, wav):
        return self._get("rhythm", [])

    def nisqa(self, wav):
        return self._get("nisqa", GOOD_NISQA)

    def dnsmos(self, wav):
        return self._get("dnsmos", 3.1)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.wav = self.dir / "toma ñandú «1».wav"
        self.wav.write_bytes(b"RIFF")

    def item(self, locale="es-ES", text=TEXT, audio=None, id="a"):
        return {"id": id, "audio": str(audio or self.wav), "text": text, "locale": locale}

    def run_batch(self, items, backend):
        out = io.BytesIO()
        raw = json.dumps({"version": 1, "items": items}, ensure_ascii=False).encode("utf-8")
        self.assertEqual(gvoice_check.main(backend, io.BytesIO(raw), out), 0)
        data = json.loads(out.getvalue().decode("utf-8"))
        self.assertEqual(schema.validate(data, schema.load_schema("check-result")), [], data)
        return data["results"]

    def judge(self, backend=None, **kw):
        return self.run_batch([self.item(**kw)], backend or Fake(kw.get("text", TEXT)))[0]

    def codes(self, result):
        return sorted({r["code"] for r in result["reasons"]})


class PinTests(unittest.TestCase):
    """A clean `instalar.sh --verif` installs only what the lockfiles name."""

    def test_every_third_party_import_is_pinned_with_its_hash(self):
        # torch comes from its own index (requirements-torch.txt), the rest from PyPI. NISQA is not a package: it is
        # cloned at NISQA_COMMIT by instalar.sh and run, never imported here; what it imports is not checked.
        pinned = set()
        for name in ("requirements.txt", "requirements-torch.txt"):
            text = (ROOT / "verif" / name).read_text(encoding="utf-8")
            pinned.update(re.findall(r"^([A-Za-z0-9._-]+)==\S+ \\\n +--hash=sha256:", text, re.M))
        sources = list((ROOT / "verif").glob("*.py"))
        local = {p.stem for p in sources} | {"gvoice"}
        imported = set()
        for source in sources:
            for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    imported.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    imported.add(node.module.split(".")[0])
        third_party = imported - local - set(sys.stdlib_module_names)
        self.assertIn("transformers", third_party)  # the walk sees the imports inside functions
        self.assertEqual(sorted(third_party - pinned), [])


class ContractTests(Base):
    def test_empty_batch(self):
        self.assertEqual(self.run_batch([], Fake()), [])

    def test_bad_input_exits_2_with_the_reason(self):
        for raw in (b"", b"{", b"\xff", b"[]", b'{"version": 2, "items": []}', b'{"version": 1}',
                    b'{"version": 1, "items": [{"id": "a"}]}', b'{"version": 1, "items": [3]}'):
            result = subprocess.run([sys.executable, str(SCRIPT)], input=raw, capture_output=True)
            self.assertEqual(result.returncode, 2, raw)
            self.assertIn(b"gvoice_check: bad input", result.stderr, raw)
            self.assertEqual(result.stdout, b"", raw)

    def test_the_script_never_passes_without_its_tools(self):
        env = dict(os.environ, GVOICE_DATA_HOME=str(self.dir / "empty"))
        for key in ("GVOICE_VERIF_HOME", "GVOICE_MODELS_HOME", "GVOICE_WHISPER_CLI", "GVOICE_WHISPER_MODEL"):
            env.pop(key, None)
        raw = json.dumps({"version": 1, "items": [self.item(id="ñ")]}).encode("utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT)], input=raw, capture_output=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        got = json.loads(result.stdout.decode("utf-8"))["results"][0]
        self.assertEqual((got["id"], got["verdict"]), ("ñ", "error"))
        self.assertTrue(any("whisper-cli not found" in r["detail"] for r in got["reasons"]), got)

    def test_missing_audio_is_an_error_naming_the_file(self):
        got = self.judge(audio=self.dir / "no hay.wav")
        self.assertEqual(got["verdict"], "error")
        self.assertIn("audio not found", got["reasons"][0]["detail"])

    def test_unknown_locale_is_an_error(self):
        for locale in ("fr-FR", "es-419", "xx"):
            got = self.judge(locale=locale)
            self.assertEqual((got["verdict"], self.codes(got)), ("error", ["locale_uncalibrated"]), locale)

    def test_the_libraries_prints_do_not_reach_stdout(self):
        class Noisy(Fake):
            def level(self, wav):
                print("noise")
                return super().level(wav)
        with mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(self.judge(Noisy())["verdict"], "pass")
        self.assertIn("noise", err.getvalue())


class DecisionTests(Base):
    def test_each_locale_passes_and_runs_its_own_checks(self):
        expected = {
            "es-ES": ["level", "transcribe", "cuts", "clicks", "nisqa"],
            "gl": ["level", "transcribe", "cuts", "clicks", "rhythm", "nisqa", "dnsmos"],
            "en-US": ["level", "transcribe", "cuts"],
        }
        for locale, calls in expected.items():
            fake = Fake()
            got = self.judge(fake, locale=locale)
            self.assertEqual((got["verdict"], got["reasons"]), ("pass", []), locale)
            self.assertEqual(fake.calls, calls, locale)

    def test_english_passes_with_the_uncalibrated_warning(self):
        got = self.judge(locale="en-GB")
        self.assertEqual([w["code"] for w in got["warnings"]], ["locale_uncalibrated"])
        self.assertEqual(self.judge()["warnings"], [])

    def test_wer_threshold_is_stricter_in_spanish(self):
        heard = TEXT.replace("texto", "resto")  # 1 of 16 words: 6.25 %
        self.assertEqual(self.judge(Fake(heard))["verdict"], "pass")
        heard = heard.replace("hoxe", "onte")  # 2 of 16: 12.5 %
        self.assertEqual(self.codes(self.judge(Fake(heard))), ["wer"])
        self.assertEqual(self.judge(Fake(heard), locale="en-US")["verdict"], "pass")

    def test_omission_of_three_words(self):
        got = self.judge(Fake(TEXT.replace("deixar ningunha palabra ", "")))
        self.assertEqual((got["verdict"], self.codes(got)), ("fail", ["omission", "wer"]))

    def test_pronunciation_only_in_galician(self):
        text = "premes os botóns e só ves a táboa enteira cunha luz moi clara no fondo da sala grande"
        heard = text.replace("só ves", "só sube")
        self.assertEqual(self.codes(self.judge(Fake(heard), locale="gl", text=text)), ["pronunciation"])
        self.assertEqual(self.judge(Fake(heard), text=text)["verdict"], "pass")

    def test_level(self):
        for level in (dict(LEVEL, speech_db=-60.0), dict(LEVEL, clipped=0.02)):
            self.assertEqual(self.codes(self.judge(Fake(level=level))), ["level"])

    def test_cuts_and_clicks_ignore_a_truncated_start(self):
        start = {"events": [{"type": "trunc_start", "t": 0.0}]}
        self.assertEqual(self.judge(Fake(cuts=start))["verdict"], "pass")
        found = {"events": [{"type": "click", "t": 1.0}, {"type": "abrupt", "t": 2.0}], "joins_with_cut": 1}
        self.assertEqual(self.codes(self.judge(Fake(cuts=found))), ["clicks", "cuts"])
        self.assertEqual(self.codes(self.judge(Fake(clicks=[0.5]))), ["clicks"])

    def test_nisqa_dnsmos_rhythm_and_duration(self):
        low = dict(GOOD_NISQA, col={"media": 3.0, "peor": 3.0})
        self.assertEqual(self.codes(self.judge(Fake(nisqa=low))), ["nisqa"])
        fake = Fake(dnsmos=2.0, rhythm=["trompicón"], level=dict(LEVEL, duration_s=20.0))
        self.assertEqual(self.codes(self.judge(fake, locale="gl")), ["dnsmos", "duration", "rhythm"])

    def test_a_missing_tool_or_a_crash_is_an_error_never_a_pass(self):
        for name, failure in (("transcribe", gvoice_check.Missing("wer", "whisper-cli not found: x")),
                              ("nisqa", ImportError("no torch")), ("cuts", OSError("boom"))):
            got = self.judge(Fake(**{name: failure}))
            self.assertEqual(got["verdict"], "error", name)
            self.assertIn(str(failure), got["reasons"][0]["detail"])

    def test_accepted_spellings_lower_the_wer_and_never_raise_it(self):
        said = "juega en Estim Dek con la lista"
        self.assertEqual(self.judge(Fake("juega en Steam Deck con la lista"), text=said)["verdict"], "pass")
        self.assertEqual(self.judge(Fake("juega en Estim Dek con la lista"), text=said)["verdict"], "pass")

    def test_asr_numbers_are_read_as_words(self):
        for lang, written, spoken in (("es", "versión 0.10", "versión cero punto diez"),
                                      ("gl", "no 2017", "no dous mil dezasete"),
                                      ("en", "in 2017", "in twenty seventeen")):
            self.assertEqual(wer.wer_report(spoken, written, lang)["wer"], 0, lang)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
class NisqaLevelTests(Base):
    """NISQA scores a louder copy of the same take lower: it must always hear it at the calibration level."""

    def tone(self, amplitude, seconds=2):
        path = self.dir / ("tono %s.wav" % amplitude)
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(24000)
            out.writeframes(b"".join(struct.pack("<h", round(32767 * amplitude * math.sin(2 * math.pi * 1000 * n / 24000)))
                                     for n in range(24000 * seconds)))
        return str(path)

    def heard_level(self, wav):
        """Loudness of the file `Backend.nisqa` hands to the model."""
        home = self.dir / "verif"
        for name in ("run_predict.py", "weights/nisqa.tar", "weights/nisqa_tts.tar"):
            (home / "nisqa" / name).parent.mkdir(parents=True, exist_ok=True)
            (home / "nisqa" / name).touch()
        with mock.patch.dict(os.environ, GVOICE_VERIF_HOME=str(home)), \
                mock.patch.object(nisqa_eval, "evaluate", side_effect=lambda path, *_: nisqa_eval.loudness(path)):
            return gvoice_check.Backend().nisqa(wav)

    def test_nisqa_hears_every_take_at_the_same_level(self):
        for amplitude in (0.02, 0.1, 0.9):
            wav = self.tone(amplitude)
            before = Path(wav).read_bytes()
            self.assertAlmostEqual(self.heard_level(wav), nisqa_eval.TARGET_LUFS, delta=0.2, msg=amplitude)
            self.assertEqual(Path(wav).read_bytes(), before)  # the take itself is not touched

    def test_silence_keeps_its_level(self):
        self.assertLessEqual(self.heard_level(self.tone(0)), -70)


class ModulesTests(unittest.TestCase):
    def test_requirements_are_pinned(self):
        for name in ("requirements.txt", "requirements-torch.txt"):
            text = (ROOT / "verif" / name).read_text(encoding="utf-8")
            lines = text.replace("\\\n", " ").split("\n")
            self.assertIn("--require-hashes", lines, name)
            self.assertNotIn("--extra-index-url", " ".join(x for x in lines if not x.startswith("#")), name)
            packages = [x for x in lines if x and not x.startswith(("#", "--"))]
            self.assertTrue(packages, name)
            for line in packages:
                self.assertRegex(line, r"^[A-Za-z0-9._-]+==[0-9]\S*(\s+--hash=sha256:[0-9a-f]{64})+$")

    def test_only_torch_comes_from_its_index(self):
        torch, rest = ((ROOT / "verif" / n).read_text(encoding="utf-8")
                       for n in ("requirements-torch.txt", "requirements.txt"))
        self.assertEqual(re.findall(r"(?m)^([A-Za-z0-9._-]+)==", torch), ["torch"])
        self.assertNotRegex(rest, r"(?m)^(torch==|--(extra-)?index-url)")

    def test_modules_compile(self):
        for path in sorted((ROOT / "verif").glob("*.py")):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")

    def test_gvoice_imports_nothing_from_verif(self):
        names = "|".join(p.stem for p in (ROOT / "verif").glob("*.py"))
        for path in (ROOT / "gvoice").rglob("*.py"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?m)^\s*(import|from) (verif|%s)\b" % names)


if __name__ == "__main__":
    unittest.main()
