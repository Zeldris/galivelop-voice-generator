"""Cotovía adapter (0.5.0, P4): mapping to IPA, output parsing and the external process (faked)."""
from __future__ import annotations

import os
import signal
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gvoice import cotovia, verifier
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

    def test_ll_or_y_comes_from_the_expanded_form(self):
        output = "1000000\tuN miZoN\nYago\tZa^Go\n"
        for expanded in ("un millón yago \n", ""):  # without it, the written word has to do
            with self.subTest(expanded=expanded):
                words = cotovia.parse(output, expanded)
                self.assertEqual("".join(words[0].phones), "uŋmiʎoŋ")
                self.assertEqual(words[1].phones[0], "ʝ")
        # a word whose expansion differs from its spelling
        self.assertEqual(cotovia.parse("X\tZa\n", "ya")[0].phones, ("ʝ", "a"))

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

    def test_the_expanded_text_is_asked_for_ll_and_y(self):
        pre = self.tmp / "pre.txt"
        pre.write_bytes("ya\n".encode("latin-1"))
        self.out.write_bytes(b"X\tZa\n")
        with mock.patch.dict(os.environ, {"FAKE_COTOVIA_PRE": str(pre)}):
            self.assertEqual(cotovia.transcribe("X"), [cotovia.Word("X", ("ʝ", "a"))])

    def test_what_cotovia_would_lose_is_written_out(self):
        for text, sent in (("Straße", "Strasse"), ("5 m² e 1 km³", "5 metros cadrados e 1 quilómetro cúbico"),
                           ("1,5m²", "1,5 metros cadrados"), ("20 °C, 1°F", "20 graos Celsius, 1 grao Fahrenheit"),
                           ("3×4 ±1", "3 por 4 máis menos 1"), ("o 1.º e a 2.ª, n.º 5", "o 1º e a 2ª, n.º 5"),
                           ("mun\u00addo", "mundo"), ("ola\tmundo\r\n\x0cxa", "ola mundo xa"),
                           ("col·legi Paral·lel · AL·LOT", "colegi Paralel · ALOT"),
                           ("o 2º curso, n.º C", "o 2º curso, n.º C")):
            with self.subTest(text=text):
                cotovia.transcribe(text)
                self.assertEqual(self.got.read_bytes(), (sent + "\n").encode("latin-1"))

    def test_what_has_no_single_reading_is_an_error(self):
        for text, chars in (("Øre", "Ø"), ("Åland", "Å"), ("m²", "²"), ("x²", "²"), ("a 20°", "°"), ("½ hora", "½"),
                            ("2× máis", "×"), ("£5", "£"), ("Steam®", "®"), ("o 5 º", "º"),
                            ("ola\x00 mundo enteiro", "U+0000"), ("a\x7fb\x9f", "U+007F U+009F"),
                            ("a\u200bb\ufeff", "U+200B U+FEFF"), ("ca¸sa", "¸"), ("ca¨sa", "¨"),
                            ("ca¦sa", "¦"), ("ca¯sa", "¯"), ("ca·sa", "·"), ("a 20ºC", "º"), ("a 20º C", "º"),
                            ("a 20 ºF", "º"), ("en (ºC)", "º"), ("a 1.ºC", "º")):
            with self.subTest(text=text):
                self.assertEqual(self.assertCode("cotovia.bad_text", text).params["chars"], chars)
                self.assertFalse(self.got.exists())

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

    def test_relative_script_and_data_home_are_resolved_before_the_cwd_changes(self):
        rel = os.path.relpath(FAKE)
        self.assertFalse(os.path.isabs(rel))
        with mock.patch.dict(os.environ, {cotovia.SCRIPT_ENV: rel}):
            self.assertEqual(cotovia.transcribe("a rúa"), [cotovia.Word("rúa", ("r", "u", "a"))])
        with mock.patch.dict(os.environ, {cotovia.SCRIPT_ENV: "", "GVOICE_DATA_HOME": os.path.relpath(self.tmp)}):
            self.assertTrue(cotovia.root().is_absolute())
            self.assertEqual(cotovia.root(), self.tmp.resolve() / "engine" / "cotovia" / "root")

    def test_timeout_kills_the_whole_group_even_what_ignores_sigterm(self):
        pids = self.tmp / "pids.txt"

        def reap():  # a failed assertion must not leave processes deaf to SIGTERM running for 5 minutes
            for pid in pids.read_text().split() if pids.exists() else []:
                try:
                    os.kill(int(pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
        self.addCleanup(reap)
        with mock.patch.dict(os.environ, {"FAKE_COTOVIA_HANG": str(pids)}), \
                mock.patch.object(verifier, "KILL_GRACE_S", 0.5):
            with self.assertRaises(GvoiceError) as ctx:
                cotovia.transcribe("a rúa", timeout=6)  # a loaded Deck may take seconds to start the fake
        self.assertEqual(ctx.exception.code, "cotovia.timeout")
        found = [int(p) for p in pids.read_text().split()]
        self.assertEqual(len(found), 2)
        for pid in found:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and self.alive(pid):
                time.sleep(0.05)
            self.assertFalse(self.alive(pid), pid)

    @staticmethod
    def alive(pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        try:  # a zombie of this process counts as gone
            return Path("/proc/%d/stat" % pid).read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False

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

    def test_ll_and_y_of_expansions_with_the_installed_binary(self):
        with mock.patch.dict(os.environ, {cotovia.SCRIPT_ENV: ""}):
            words = cotovia.transcribe("Sr. Yago, 1.000.000 de ç e 3.º")
        said = {w.text: "".join(w.phones) for w in words}
        self.assertEqual((said["1000000"], said["Yago"][0]), ("uŋmiʎon", "ʝ"))
        self.assertIn("ʎ", said["ç"])
        self.assertTrue(said["3º"].startswith("teɾ"), said)


if __name__ == "__main__":
    unittest.main()
