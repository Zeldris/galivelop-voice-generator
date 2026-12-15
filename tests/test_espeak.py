"""Fonemas esperados en inglés y castellano (`gvoice.espeak`, 0.5.0 P9b), con espeak-ng falso."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gvoice import espeak
from gvoice.cotovia import Word
from gvoice.errors import GvoiceError

FAKE = str(Path(__file__).with_name("fake_espeak.py"))


class Espeak(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        env = mock.patch.dict(os.environ, {espeak.SCRIPT_ENV: FAKE, "FAKE_ESPEAK_IN": str(self.tmp / "in.txt")})
        env.start()
        self.addCleanup(env.stop)

    def says(self, whole, alone):
        """Recorded outputs: the line of the whole text and the answer to each word alone."""
        (self.tmp / "whole").write_text(whole + "\n", encoding="utf-8")
        lines = ["x_q"] + [line for answer in alone for line in (answer, "x_q")]
        (self.tmp / "alone").write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.environ["FAKE_ESPEAK_OUT"], os.environ["FAKE_ESPEAK_ALONE"] = str(self.tmp / "whole"), str(self.tmp / "alone")

    def test_the_words_keep_how_they_sound_in_the_text(self):
        # alone "the" is ðə with stress and "a" is said as a letter; in the text they are not
        self.says("ɪ_n ð_ɪ_ ˈæ_p_əl ɐ k_ˈæ_t", ["ˈɪ_n", "ð_ˈə", "ˈæ_p_əl", "ˈeɪ", "k_ˈæ_t"])
        got = espeak.transcribe("In the apple, a cat.", "en")
        self.assertEqual(got, [Word("In", ("ɪ", "n")), Word("the", ("ð", "ɪ")), Word("apple", ("æ", "p", "ə", "l")),
                               Word("a", ("ɐ",)), Word("cat", ("k", "æ", "t"))])

    def test_a_figure_takes_all_its_groups_and_punctuation_none(self):
        self.says("w_ˈʌ_n θ_ˈaʊ_z f_ˈaɪ_v__ j_ˈɛ_s", ["w_ˈʌ_n θ_ˈaʊ_z", "", "f_ˈaɪ_v", "j_ˈɛ_s"])
        got = espeak.transcribe("1,000 — 5 yes", "en")
        self.assertEqual([(w.text, len(w.phones)) for w in got], [("1,000", 6), ("5", 3), ("yes", 3)])

    def test_when_the_groups_do_not_add_up_each_word_keeps_its_own(self):
        self.says("ɪ_n_ð_ə", ["ˈɪ_n", "ð_ˈə"])
        self.assertEqual(espeak.transcribe("in the", "en"), [Word("in", ("ɪ", "n")), Word("the", ("ð", "ə"))])

    def test_marks_and_language_switches_are_not_phonemes(self):
        self.says("(en)n_ˈɪ__a_pː_n̩(es) a‍ɪ", ["x", "x"])
        got = espeak.transcribe("uno dos", "en")
        self.assertEqual([w.phones for w in got], [("n", "ɪ", "a", "p", "n"), ("aɪ",)])

    def test_spanish_folds_allophones_and_cuts_diphthongs_english_does_not(self):
        self.says("a_β_ð_ɣ_ɛ_ɔ_aɪ", ["a"])
        self.assertEqual(espeak.transcribe("x", "es")[0].phones, ("a", "b", "d", "ɡ", "e", "o", "a", "i"))
        self.assertEqual(espeak.transcribe("x", "en")[0].phones, ("a", "β", "ð", "ɣ", "ɛ", "ɔ", "aɪ"))
        self.says("ɔːɹ_ɑː_ɹ_əl_ˈaɪɚ_g", ["a"])
        self.assertEqual(espeak.transcribe("x", "en")[0].phones,
                         ("ɔ", "ɹ", "ɑ", "ɹ", "ə", "l", "aɪ", "ɚ", "ɡ"))

    def test_the_voice_and_the_separators_it_is_given(self):
        espeak.transcribe("a | [[b", "es")
        got = (self.tmp / "in.txt").read_text(encoding="utf-8")
        self.assertIn("-v es -b 1 --ipa --sep=_ --stdin\na | [ | [b\n", got)
        espeak.transcribe("a", "en")
        self.assertIn("-v en-us ", (self.tmp / "in.txt").read_text(encoding="utf-8"))

    def fails(self, code, text="a b", language="en", **env):
        with mock.patch.dict(os.environ, env), self.assertRaises(GvoiceError) as c:
            espeak.transcribe(text, language)
        self.assertEqual(c.exception.code, code)
        return c.exception

    def test_errors_say_why(self):
        self.assertIn("boom", self.fails("espeak.failed", FAKE_ESPEAK_EXIT="3").params["reason"])
        self.assertEqual(self.fails("espeak.bad_language", language="gl").params["language"], "gl")
        with mock.patch.object(espeak, "BINARY", str(self.tmp / "none")), \
                mock.patch.object(espeak.verifier, "in_flatpak", return_value=False):
            self.assertEqual(self.fails("espeak.missing", **{espeak.SCRIPT_ENV: ""}).params["path"],
                             str(self.tmp / "none"))
        self.says("a", ["a"])  # one answer for two words
        self.assertIn("2 words", self.fails("espeak.bad_output").params["reason"])
        self.says("", ["", ""])
        self.assertEqual(self.fails("espeak.bad_output").params["reason"], "no words")

    def test_a_timeout(self):
        slow = self.tmp / "slow.py"
        slow.write_text("import time\ntime.sleep(5)\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {espeak.SCRIPT_ENV: str(slow)}), self.assertRaises(GvoiceError) as c:
            espeak.transcribe("a", "en", timeout=0.2)
        self.assertEqual(c.exception.code, "espeak.timeout")

    def test_a_timeout_kills_the_whole_group(self):
        pidfile = self.tmp / "child.pid"
        slow = self.tmp / "slow2.py"
        slow.write_text("import subprocess, sys, time\n"
                        "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                        "open(%r, 'w').write(str(c.pid))\ntime.sleep(30)\n" % str(pidfile), encoding="utf-8")
        with mock.patch.dict(os.environ, {espeak.SCRIPT_ENV: str(slow)}), self.assertRaises(GvoiceError):
            espeak.transcribe("a", "en", timeout=1.5)
        child = int(pidfile.read_text())
        for _ in range(50):
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            os.kill(child, 9)
            self.fail("the child of the script survived the timeout")

    def test_triple_bracket_does_not_keep_the_phoneme_input_opener(self):
        self.says("a b c", ["a", "b", "c"])
        espeak.transcribe("[[[a", "en")
        sent = (self.tmp / "in.txt").read_text(encoding="utf-8")
        self.assertNotIn("[[", sent)

    def test_under_flatpak_the_hosts_binary_runs_supervised(self):
        done = mock.Mock(returncode=0, stdout=b"a\n", stderr=b"")
        with mock.patch.dict(os.environ, {espeak.SCRIPT_ENV: ""}), \
                mock.patch.object(espeak.verifier, "in_flatpak", return_value=True), \
                mock.patch.object(espeak, "BINARY", str(self.tmp / "none")), \
                mock.patch.object(espeak, "_run_group", return_value=done) as run:
            argv = espeak._command("es", 60.0)
            self.assertEqual(argv[:6], ["flatpak-spawn", "--host", "--watch-bus", "python3", "-c",
                                        espeak.verifier.HOST_SUPERVISOR])
            self.assertEqual(argv[6:10], ["70", "1", str(self.tmp / "none"), "-q"])
            self.assertEqual(espeak._run(argv, "a", 60.0), "a\n")
            self.assertEqual(run.call_args.args[2], 60.0)

    def test_nothing_to_say_runs_nothing(self):
        self.assertEqual(espeak.transcribe("— …", "en"), [])
        self.assertFalse((self.tmp / "in.txt").exists())


@unittest.skipUnless(os.path.isfile(espeak.BINARY), "espeak-ng is not installed")
class RealBinary(unittest.TestCase):
    def test_the_real_binary_says_something(self):
        with mock.patch.dict(os.environ, {espeak.SCRIPT_ENV: ""}):
            if espeak.verifier.in_flatpak():
                self.skipTest("under Flatpak the binary is the host's")
            words = espeak.transcribe("hola mundo", "es")
        self.assertEqual(len(words), 2)
        self.assertTrue(all(w.phones for w in words))


if __name__ == "__main__":
    unittest.main()

