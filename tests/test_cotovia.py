"""Cotovía adapter (0.5.0, P4): mapping to IPA, output parsing and the external process (faked)."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvoice import cotovia
from gvoice.errors import GvoiceError

FAKE = Path(__file__).resolve().parent / "fake_cotovia.py"


class PhonesTest(unittest.TestCase):
    def test_soft_consonants_fold_and_open_vowels_stay(self):
        self.assertEqual(cotovia.phones("bobo", "bO^Bo"), ("b", "ɔ", "b", "o"))
        self.assertEqual(cotovia.phones("dedo", "de^Do"), ("d", "e", "d", "o"))
        self.assertEqual(cotovia.phones("gaga", "ga^Ga"), ("ɡ", "a", "ɡ", "a"))

    def test_digraph_symbols_and_nasals(self):
        self.assertEqual(cotovia.phones("chuvia", "tSu^Bja"), ("tʃ", "u", "b", "j", "a"))
        self.assertEqual(cotovia.phones("carro", "ka^rro"), ("k", "a", "r", "o"))
        self.assertEqual(cotovia.phones("unha", "u^Na"), ("u", "ŋ", "a"))
        self.assertEqual(cotovia.phones("ñu", "Ju^"), ("ɲ", "u"))
        self.assertEqual(cotovia.phones("cen", "Te^N"), ("θ", "e", "ŋ"))

    def test_spelling_tells_ll_from_y(self):
        self.assertEqual(cotovia.phones("calle", "ka^Ze"), ("k", "a", "ʎ", "e"))
        self.assertEqual(cotovia.phones("Yago", "Za^Go"), ("ʝ", "a", "ɡ", "o"))

    def test_unknown_symbol_is_an_error(self):
        with self.assertRaises(GvoiceError) as ctx:
            cotovia.phones("raro", "ra^%o")
        self.assertEqual(ctx.exception.code, "cotovia.bad_output")


class ParseTest(unittest.TestCase):
    def test_punctuation_is_left_out_and_expansions_are_joined(self):
        words = cotovia.parse("1,5\tu^N ko^ma Ti^Nko\n.\t\n\nA\ta^\n")
        self.assertEqual([w.text for w in words], ["1,5", "A"])
        self.assertEqual("".join(words[0].phones), "uŋkomaθiŋko")

    def test_line_without_tab_is_an_error(self):
        with self.assertRaises(GvoiceError) as ctx:
            cotovia.parse("cotovia: cannot open the data\n")
        self.assertEqual(ctx.exception.code, "cotovia.bad_output")


class TranscribeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.out, self.got = self.tmp / "out.txt", self.tmp / "got.txt"
        self.out.write_bytes("rúa\trru^a\n".encode("latin-1"))
        env = mock.patch.dict(os.environ, {cotovia.SCRIPT_ENV: str(FAKE), "FAKE_COTOVIA_OUT": str(self.out),
                                           "FAKE_COTOVIA_IN": str(self.got)})
        env.start()
        self.addCleanup(env.stop)

    def assertCode(self, code, text="a rúa"):
        with self.assertRaises(GvoiceError) as ctx:
            cotovia.transcribe(text)
        self.assertEqual(ctx.exception.code, code)
        return ctx.exception

    def test_reads_and_writes_latin1_in_one_line(self):
        self.assertEqual(cotovia.transcribe("A “rúa”\nnova…"), [cotovia.Word("rúa", ("r", "u", "a"))])
        self.assertEqual(self.got.read_bytes(), 'A "rúa" nova...\n'.encode("latin-1"))

    def test_nothing_to_say_runs_nothing(self):
        self.assertEqual(cotovia.transcribe(" ¡…! "), [])
        self.assertFalse(self.got.exists())

    def test_characters_outside_latin1_are_not_dropped(self):
        self.assertEqual(self.assertCode("cotovia.bad_text", "a 中 rúa").params["chars"], "中")

    def test_failure_carries_the_stderr(self):
        with mock.patch.dict(os.environ, {"FAKE_COTOVIA_EXIT": "3"}):
            self.assertIn("exit 3: boom", self.assertCode("cotovia.failed").params["reason"])

    def test_empty_output_is_an_error(self):
        self.out.write_bytes(b"")
        self.assertEqual(self.assertCode("cotovia.bad_output").params["reason"], "no words")

    def test_missing_binary(self):
        with mock.patch.dict(os.environ, {cotovia.SCRIPT_ENV: "", "GVOICE_DATA_HOME": str(self.tmp)}):
            self.assertCode("cotovia.missing")


@unittest.skipUnless((cotovia.root() / "usr/bin/cotovia").is_file(), "Cotovía is not installed on this machine")
class RealCotoviaTest(unittest.TestCase):
    def test_the_installed_binary_matches_the_adapter(self):
        with mock.patch.dict(os.environ, {cotovia.SCRIPT_ENV: ""}):
            words = cotovia.transcribe("A xente quere unha rúa.")
        self.assertEqual([w.text for w in words], ["A", "xente", "quere", "unha", "rúa"])
        self.assertEqual("".join(words[1].phones), "ʃente")


if __name__ == "__main__":
    unittest.main()
