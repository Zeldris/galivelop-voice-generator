"""``readAsSpanish`` (Q-27): a gl-ES line read by Qwen in its Spanish mode, from the order to the engine's ``--lang``.

The real engine runs against `tests/fake_qwentts.py`; the gl-ES voice is cloned from a clip."""
import json
import os
import sys
import unittest
import wave
from pathlib import Path
from unittest import mock

from gvoice import engine_qwentts, models, orders, queue
from gvoice.errors import GvoiceError
from tests.test_cli import CliBase, PROJECT

FAKE = str(Path(__file__).resolve().parent / "fake_qwentts.py")
KEY = "narrator/gl-01"
LINE = {"key": KEY, "type": "line", "voice": "narrator", "text": "Bos días a todos.", "seed": 5}


class ReadAsSpanish(CliBase):
    def setUp(self):
        super().setUp()
        bins = self.tmp / "bin"
        bins.mkdir()
        for name, mode in (("qwen-tts", "tts"), ("qwen-codec", "codec")):
            script = bins / name
            script.write_text('#!/bin/sh\nexec "%s" "%s" %s "$@"\n' % (sys.executable, FAKE, mode))
            script.chmod(0o755)
        meminfo = self.tmp / "meminfo"
        meminfo.write_text("MemTotal: 16000000 kB\nMemAvailable: 12000000 kB\n")
        self.log = self.tmp / "calls.jsonl"
        env = mock.patch.dict(os.environ, {
            "GVOICE_ENGINE": "qwentts", engine_qwentts.BIN_ENV: str(bins), "GRUN_MEMINFO": str(meminfo),
            "GVOICE_MODELS_HOME": str(self.tmp / "models"),
            "FAKE_QT_LOG": str(self.log)})
        env.start()
        self.addCleanup(env.stop)
        (self.tmp / "models").mkdir()
        for model in models.load("qwentts")["models"]:
            with open(models.model_path(model), "wb") as fh:
                fh.truncate(model["bytes"])  # sparse: only the size is checked
        with wave.open(str(self.root / "clip.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(b"\x01\x00" * 24000 * 4)
        self.ok("project", "add", str(self.root))

    def voice(self, locale):
        order = {"key": "narrator", "type": "voice", "locale": locale,
                 "clip": {"audio": "clip.wav", "text": "Texto de referencia."}}
        self.ok("order", "submit", PROJECT, self.write_order("v.json", order))

    def chosen_voice(self, locale="gl-ES"):
        self.voice(locale)
        self.ok("choose", PROJECT, "narrator", "1")
        self.ok("work")

    def submit(self, **changes):
        return self.js("order", "submit", PROJECT, self.write_order("gl.json", LINE, **changes))

    def spoken(self):
        """``(--lang, stdin)`` of every `qwen-tts` call."""
        calls = [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []
        return [(c["argv"][c["argv"].index("--lang") + 1], c["stdin"]) for c in calls if c["mode"] == "tts"]

    def attempts(self):
        return orders.get(PROJECT, KEY)["attempts"]

    def test_with_the_option_the_engine_reads_in_spanish_and_the_take_stays_galician(self):
        self.chosen_voice()
        self.submit(readAsSpanish=True)
        self.ok("work")
        self.assertEqual(self.spoken(), [("Spanish", LINE["text"])])
        take, = self.attempts()
        self.assertEqual((take["locale"], take["readAsSpanish"]), ("gl-ES", True))
        self.assertEqual(take["command"][take["command"].index("--lang") + 1], "Spanish")
        self.ok("choose", PROJECT, KEY, "1")
        self.assertFalse(self.js("order", "show", PROJECT, KEY)["stale"])
        shown = self.ok("order", "show", PROJECT, KEY)
        self.assertIn("(readAsSpanish)", shown)
        self.assertIn("read in Spanish mode", shown)
        self.assertIn("leída en modo español", self.ok("--lang", "es", "order", "show", PROJECT, KEY))
        replayed = self.js("take", "replay", PROJECT, KEY, "1")
        self.assertTrue(replayed["same"])
        self.assertEqual([lang for lang, _ in self.spoken()], ["Spanish", "Spanish"])

    def test_every_piece_of_a_split_line_is_read_in_spanish(self):
        self.chosen_voice()
        self.submit(readAsSpanish=True, text="Un. Dous.", split=True)
        self.ok("work")
        self.assertEqual(self.spoken(), [("Spanish", "Un."), ("Spanish", "Dous.")])

    def test_without_the_option_a_galician_line_still_fails(self):
        self.chosen_voice()
        for changes in ({}, {"readAsSpanish": False}):
            self.submit(**changes)
            self.run_cli("work")
            entry = queue.list_entries(["failed"])[-1]
            self.assertEqual(entry["error"]["code"], "engine.language_unsupported", changes)
        self.assertEqual((self.spoken(), self.attempts()), ([], []))

    def test_a_resubmit_without_the_option_clears_it(self):
        self.chosen_voice()
        self.submit(readAsSpanish=True)
        self.submit()
        self.assertNotIn("readAsSpanish", orders.get(PROJECT, KEY))

    def test_the_option_on_a_line_that_is_not_galician_is_rejected(self):
        self.chosen_voice("es-ES")
        path = self.write_order("gl.json", LINE, readAsSpanish=True)
        self.fails("order", "submit", PROJECT, path,
                   message='readAsSpanish is only for gl-ES lines: voice "narrator" has the variant es-ES')
        self.fails("order", "submit", PROJECT, path, lang="es", message="es solo para líneas gl-ES")
        self.assertEqual(queue.list_entries(["queued"]), [])
        self.assertNotIn(KEY, [o["key"] for o in orders.list_orders(PROJECT)])

    def test_a_new_take_is_refused_when_the_voice_stopped_being_galician(self):
        self.chosen_voice()
        self.submit(readAsSpanish=True)
        self.voice("es-ES")  # the same clip: the reference take is es-ES now
        with self.assertRaises(GvoiceError) as caught:
            orders.attempt_specs(PROJECT, KEY)
        self.assertEqual(caught.exception.code, "order.read_as_spanish_not_gl")

    def test_a_voice_that_stops_being_galician_after_queueing_fails_the_take(self):
        self.chosen_voice()
        self.submit(readAsSpanish=True)
        self.voice("es-ES")  # the same clip: the reference take is es-ES now
        self.run_cli("work")
        self.assertEqual(queue.list_entries(["failed"])[-1]["error"]["code"], "order.read_as_spanish_not_gl")
        self.assertEqual(self.spoken(), [])

    def test_a_voice_order_does_not_take_the_option(self):
        order = {"key": "narrator", "type": "voice", "locale": "gl-ES", "readAsSpanish": True,
                 "clip": {"audio": "clip.wav", "text": "Texto."}}
        self.fails("order", "submit", PROJECT, self.write_order("v.json", order), message="readAsSpanish")


if __name__ == "__main__":
    unittest.main()
