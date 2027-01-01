"""Copia de los guiones con sus fonemas esperados (`gvoice.script_store`, 0.5.0 P5)."""
import dataclasses
import json
import os
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

from gvoice import cotovia, espeak, phonetics, schema
from gvoice import script_store as S
from gvoice.errors import GvoiceError

FAKE = Path(__file__).resolve().parent / "fake_cotovia.py"
FAKE_ESPEAK = FAKE.with_name("fake_espeak.py")
RUA_NOVA = "rúa\trru^a\nnova\tno^Ba\n"
RUA_VELLA = "rúa\trru^a\nvella\tbe^Za\n"


class Store(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.out, self.got = self.tmp / "out.txt", self.tmp / "got.txt"
        self.says(RUA_NOVA)
        env = mock.patch.dict(os.environ, {"GVOICE_DATA_HOME": str(self.tmp / "data"), cotovia.SCRIPT_ENV: str(FAKE),
                                           espeak.SCRIPT_ENV: str(FAKE_ESPEAK),
                                           "FAKE_COTOVIA_OUT": str(self.out), "FAKE_COTOVIA_IN": str(self.got)})
        env.start()
        self.addCleanup(env.stop)

    def says(self, output):
        self.out.write_bytes(output.encode("latin-1"))

    def no_cotovia(self):
        return mock.patch.dict(os.environ, {cotovia.SCRIPT_ENV: ""})

    def entry(self, lang, key):
        return S.load("p")[lang][key]

    def test_first_run_stores_every_chunk_with_gl_phonemes_and_rules(self):
        report = S.update("p", {("gl", "a/01-x"): "  Rúa \n nova  xente ", ("es", "a/01-x"): "Calle nueva",
                                ("en", "a/01-x"): "New street"})
        self.assertEqual(report.new, [("en", "a/01-x"), ("es", "a/01-x"), ("gl", "a/01-x")])
        self.assertEqual((report.changed, report.removed, report.unchanged, report.no_phonemes), ([], [], 0, []))
        self.assertEqual(report.stored, {"en": 1, "es": 1, "gl": 1})
        gl = self.entry("gl", "a/01-x")
        self.assertEqual(gl["text"], "Rúa nova xente")
        self.assertEqual(gl["words"], [{"text": "rúa", "phones": ["r", "u", "a"]},
                                       {"text": "nova", "phones": ["n", "o", "b", "a"]}])
        rules = phonetics.load_rules("gl")
        self.assertEqual(gl["rulesVersion"], rules.version)
        self.assertEqual([(x["rule"], x["start"], x["expect"]) for x in gl["expected"]],
                         [(x.rule, x.start, list(x.expect)) for x in rules.expected("Rúa nova xente")])
        self.assertTrue(gl["expected"])
        for lang, text in (("es", "Calle"), ("en", "New")):
            e = self.entry(lang, "a/01-x")
            self.assertEqual(e["words"][0], {"text": text, "phones": list(text)})
            rules = phonetics.load_rules(lang)
            self.assertEqual(e["rulesVersion"], rules.version)
            self.assertEqual([(x["rule"], x["start"]) for x in e["expected"]],
                             [(x.rule, x.start) for x in rules.expected(e["text"])])
        data = json.loads(S.store_path("p").read_text(encoding="utf-8"))
        self.assertEqual(schema.validate(data, schema.load_schema("script-store")), [])
        self.assertEqual(S.store_path("p"), self.tmp / "data" / "projects" / "p" / "scripts.json")

    def test_unchanged_run_recomputes_nothing(self):
        texts = {("gl", "a/01-x"): "rúa nova", ("es", "a/01-x"): "calle"}
        S.update("p", texts)
        self.got.unlink()
        report = S.update("p", {("gl", "a/01-x"): "rúa  nova\n", ("es", "a/01-x"): "calle"})
        self.assertEqual((report.new, report.changed, report.removed, report.unchanged), ([], [], [], 2))
        self.assertFalse(self.got.exists(), "Cotovía ran again")

    def test_changed_text_keeps_the_previous_one_and_names_the_words(self):
        S.update("p", {("gl", "a/01-x"): "rúa nova", ("es", "a/01-x"): "calle"})
        self.says(RUA_VELLA)
        report = S.update("p", {("gl", "a/01-x"): "rúa vella", ("es", "a/01-x"): "vía"})
        self.assertEqual(report.changed, [("es", "a/01-x"), ("gl", "a/01-x")])
        self.assertEqual(report.words, {("es", "a/01-x"): ["vía"], ("gl", "a/01-x"): ["vella"]})
        before = self.entry("gl", "a/01-x")["previous"]
        self.assertEqual((before["text"], before["words"][1]["text"]), ("rúa nova", "nova"))
        self.assertEqual(self.entry("es", "a/01-x")["previous"],
                         {"text": "calle", "words": [{"text": "calle", "phones": list("calle")}]})
        # the mark stays until the next change
        S.update("p", {("gl", "a/01-x"): "rúa vella", ("es", "a/01-x"): "vía"})
        self.assertEqual(self.entry("gl", "a/01-x")["previous"]["text"], "rúa nova")
        self.says(RUA_NOVA)
        S.update("p", {("gl", "a/01-x"): "rúa nova", ("es", "a/01-x"): "vía"})
        self.assertEqual(self.entry("gl", "a/01-x")["previous"]["text"], "rúa vella")
        self.assertEqual(self.entry("es", "a/01-x")["previous"]["text"], "calle")

    def test_removed_chunk_leaves_the_store(self):
        S.update("p", {("gl", "a/01-x"): "rúa nova", ("es", "a/01-x"): "calle", ("es", "b/01-y"): "dos"})
        report = S.update("p", {("es", "a/01-x"): "calle"})
        self.assertEqual(report.removed, [("es", "b/01-y"), ("gl", "a/01-x")])
        self.assertEqual(report.stored, {"es": 1})
        self.assertEqual(sorted(S.load("p")["es"]), ["a/01-x"])
        self.assertEqual(S.load("p").get("gl", {}), {})

    def test_page_filter_leaves_other_pages_alone(self):
        S.update("p", {("es", "a/01-x"): "uno", ("es", "a/02-y"): "dos", ("es", "ab/01-x"): "tres"})
        report = S.update("p", {("es", "a/01-x"): "uno"}, pages=["a"])
        self.assertEqual(report.removed, [("es", "a/02-y")])
        self.assertEqual(report.unchanged, 1)
        self.assertEqual(sorted(S.load("p")["es"]), ["a/01-x", "ab/01-x"])

    def test_cotovia_missing_stores_the_text_and_says_which_lack_phonemes(self):
        with self.no_cotovia():
            report = S.update("p", {("gl", "a/01-x"): "rúa xente", ("es", "a/01-x"): "calle"})
        self.assertEqual(report.no_phonemes, [("gl", "a/01-x")])
        self.assertEqual(report.reasons[("gl", "a/01-x")].code, "cotovia.missing")
        gl = self.entry("gl", "a/01-x")
        self.assertEqual((gl["text"], gl["words"]), ("rúa xente", None))
        self.assertTrue(gl["expected"], "the rules do not need Cotovía")
        # missing phonemes are computed the next time
        report = S.update("p", {("gl", "a/01-x"): "rúa xente", ("es", "a/01-x"): "calle"})
        self.assertEqual((report.unchanged, report.no_phonemes), (2, []))
        self.assertEqual(self.entry("gl", "a/01-x")["words"][0]["text"], "rúa")

    def test_changed_without_phonemes_has_no_words_to_compare(self):
        S.update("p", {("gl", "a/01-x"): "rúa nova"})
        with self.no_cotovia():
            report = S.update("p", {("gl", "a/01-x"): "rúa vella"})
        self.assertEqual((report.changed, report.words, report.no_phonemes), ([("gl", "a/01-x")], {}, [("gl", "a/01-x")]))
        self.assertIsNone(self.entry("gl", "a/01-x")["words"])

    def test_one_chunk_cotovia_cannot_read_does_not_stop_the_rest(self):
        report = S.update("p", {("gl", "a/01-x"): "中 rúa", ("gl", "a/02-y"): "rúa nova"})
        self.assertEqual(report.no_phonemes, [("gl", "a/01-x")])
        self.assertEqual(report.reasons[("gl", "a/01-x")].code, "cotovia.bad_text")
        self.assertIsNotNone(self.entry("gl", "a/02-y")["words"])

    def test_rules_version_change_recomputes(self):
        S.update("p", {("gl", "a/01-x"): "rúa nova"})
        rules = phonetics.load_rules("gl")
        rules.version += 1
        self.says(RUA_VELLA)
        with mock.patch.object(phonetics, "load_rules", return_value=rules):
            report = S.update("p", {("gl", "a/01-x"): "rúa nova"})
        self.assertEqual((report.changed, report.unchanged), ([], 1))
        gl = self.entry("gl", "a/01-x")
        self.assertEqual(gl["rulesVersion"], rules.version)
        self.assertEqual(gl["words"][1]["text"], "vella")
        self.assertNotIn("previous", gl)

    def test_rules_version_change_without_cotovia_keeps_the_phonemes_of_the_same_text(self):
        S.update("p", {("gl", "a/01-x"): "rúa nova"})
        rules = phonetics.load_rules("gl")
        rules.version += 1
        with mock.patch.object(phonetics, "load_rules", return_value=rules), self.no_cotovia():
            report = S.update("p", {("gl", "a/01-x"): "rúa nova"})
        self.assertEqual(report.no_phonemes, [])
        self.assertEqual(self.entry("gl", "a/01-x")["words"][1]["text"], "nova")

    def test_corrupt_file_is_an_error_and_is_left_as_it_was(self):
        path = S.store_path("p")
        path.parent.mkdir(parents=True)
        for content, code in (("{no json", "script_store.unreadable"),
                              ('{"version": 2, "chunks": {}}', "script_store.invalid"),
                              ('{"version": 1, "chunks": {"es": {"a/01-x": {}}}}', "script_store.invalid")):
            with self.subTest(content):
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(GvoiceError) as ctx:
                    S.update("p", {("es", "a/01-x"): "uno"})
                self.assertEqual(ctx.exception.code, code)
                self.assertEqual(path.read_text(encoding="utf-8"), content)
                for lang in ("es", "en"):
                    self.assertIn(str(path), ctx.exception.message(lang))

    def test_bad_project_or_language_writes_nothing(self):
        for project, chunk, code in (("../x", ("es", "a/01-x"), "project.bad_name"),
                                     ("p", ("fr", "a/01-x"), "script_store.bad_chunk")):
            with self.subTest(chunk=chunk, project=project):
                with self.assertRaises(GvoiceError) as ctx:
                    S.update(project, {chunk: "uno"})
                self.assertEqual(ctx.exception.code, code)
                for lang in ("es", "en"):  # a param named like one of i18n.t's would break the text, not the raise
                    self.assertIn(project if code == "project.bad_name" else chunk[1], ctx.exception.message(lang))
                self.assertFalse((self.tmp / "data" / "projects" / "p" / "scripts.json").exists())

    def test_removed_words_are_named(self):
        self.says(RUA_NOVA + "vella\tbe^Za\n")
        S.update("p", {("gl", "a/01-x"): "rúa nova vella"})
        self.says(RUA_NOVA)
        report = S.update("p", {("gl", "a/01-x"): "rúa nova"})
        self.assertEqual((report.words, report.gone_words), ({("gl", "a/01-x"): []}, {("gl", "a/01-x"): ["vella"]}))

    def test_a_shorter_replacement_names_the_words_left_over(self):
        word = lambda text: {"text": text, "phones": list(text)}
        before = [word(t) for t in ("a", "nova", "vella")]
        self.assertEqual(S._different(before, [word("a"), word("xente")]), (["xente"], ["vella"]))

    def test_inserted_section_renumbers_the_following_ones(self):
        S.update("p", {("es", "a/01-x"): "uno", ("es", "a/02-y"): "dos"})
        report = S.update("p", {("es", "a/01-new"): "cero", ("es", "a/02-x"): "uno",
                                ("es", "a/03-y"): "dos cambiado"})
        self.assertEqual(report.new, [("es", "a/01-new")])
        self.assertEqual(report.renumbered, [("es", "a/01-x", "a/02-x"), ("es", "a/02-y", "a/03-y")])
        self.assertEqual((report.changed, report.removed, report.unchanged), ([("es", "a/03-y")], [], 0))
        self.assertEqual(sorted(S.load("p")["es"]), ["a/01-new", "a/02-x", "a/03-y"])
        self.assertEqual(self.entry("es", "a/03-y")["previous"]["text"], "dos")
        self.assertNotIn("previous", self.entry("es", "a/02-x"))

    def test_removed_section_renumbers_without_losing_phonemes(self):
        S.update("p", {("gl", "a/01-x"): "rúa vella", ("gl", "a/02-y"): "rúa nova"})
        self.got.unlink()
        report = S.update("p", {("gl", "a/01-y"): "rúa nova"})
        self.assertEqual((report.removed, report.renumbered), ([("gl", "a/01-x")], [("gl", "a/02-y", "a/01-y")]))
        self.assertEqual((report.new, report.changed), ([], []))
        self.assertFalse(self.got.exists(), "Cotovía ran again")

    def test_two_sections_swapping_numbers(self):
        S.update("p", {("es", "a/01-x"): "equis", ("es", "a/02-y"): "i griega"})
        report = S.update("p", {("es", "a/01-y"): "i griega", ("es", "a/02-x"): "equis"})
        self.assertEqual(report.renumbered, [("es", "a/02-y", "a/01-y"), ("es", "a/01-x", "a/02-x")])
        self.assertEqual((report.new, report.changed, report.removed), ([], [], []))
        self.assertEqual({k: e["text"] for k, e in S.load("p")["es"].items()},
                         {"a/01-y": "i griega", "a/02-x": "equis"})

    def test_repeated_section_names_follow_their_text(self):
        S.update("p", {("es", "a/01-x"): "A", ("es", "a/02-x"): "B"})
        report = S.update("p", {("es", "a/01-x"): "N", ("es", "a/02-x"): "A", ("es", "a/03-x"): "B"})
        self.assertEqual((report.new, report.changed, report.removed), ([("es", "a/01-x")], [], []))
        self.assertEqual(report.renumbered, [("es", "a/01-x", "a/02-x"), ("es", "a/02-x", "a/03-x")])
        report = S.update("p", {("es", "a/01-x"): "B"})
        self.assertEqual(report.renumbered, [("es", "a/03-x", "a/01-x")])
        self.assertEqual(report.removed, [("es", "a/01-x"), ("es", "a/02-x")])
        self.assertEqual(sorted(S.load("p")["es"]), ["a/01-x"])

    def test_same_section_name_of_another_page_is_not_a_renumbering(self):
        S.update("p", {("es", "a/01-x"): "uno"})
        report = S.update("p", {("es", "b/02-x"): "uno"})
        self.assertEqual((report.new, report.removed, report.renumbered),
                         ([("es", "b/02-x")], [("es", "a/01-x")], []))

    def test_decomposed_text_is_stored_composed(self):
        S.update("p", {("gl", "a/01-x"): unicodedata.normalize("NFD", "rúa xente")})
        gl = self.entry("gl", "a/01-x")
        self.assertEqual(gl["text"], "rúa xente")
        self.assertTrue(gl["expected"])
        for e in gl["expected"]:
            self.assertEqual(gl["text"][e["start"]:e["end"]].lower(), e["text"])
        report = S.update("p", {("gl", "a/01-x"): "rúa xente"})
        self.assertEqual((report.changed, report.unchanged), ([], 1))

    def test_soft_hyphen_is_not_stored_and_does_not_hide_a_word_from_the_rules(self):
        S.update("p", {("gl", "a/01-x"): "un\u00adha casa"})
        gl = self.entry("gl", "a/01-x")
        self.assertEqual(gl["text"], "unha casa")
        self.assertIn("gl-nh", [e["rule"] for e in gl["expected"]])

    def test_invalid_key_is_skipped_and_the_rest_saved(self):
        for bad in ("a/02-sección", "a/02-Y", "a/02-y_z", "a/../x", "a/" + "x" * 100):
            with self.subTest(bad):
                report = S.update("p", {("es", "a/01-x"): "uno", ("es", bad): "dos"})
                self.assertEqual(report.skipped, [("es", bad)])
                self.assertEqual(report.removed, [])
                self.assertEqual(sorted(S.load("p")["es"]), ["a/01-x"])

    def test_a_chunk_renamed_to_an_invalid_name_is_not_removed(self):
        S.update("p", {("es", "a/01-x"): "uno", ("es", "a/02-y"): "dos", ("es", "a/03-z"): "tres"})
        report = S.update("p", {("es", "a/01-x"): "uno", ("es", "a/02-Y"): "dos"})
        self.assertEqual((report.skipped, report.removed), ([("es", "a/02-Y")], [("es", "a/03-z")]))
        self.assertEqual(sorted(S.load("p")["es"]), ["a/01-x", "a/02-y"])

    def test_nothing_is_removed_from_a_kept_page(self):
        S.update("p", {("es", "a/01-x"): "uno", ("es", "a/02-y"): "dos", ("es", "b/01-y"): "tres"})
        report = S.update("p", {("es", "a/01-y"): "dos"}, keep={"a"})
        self.assertEqual((report.removed, report.renumbered), ([("es", "b/01-y")], []))
        self.assertEqual(sorted(S.load("p")["es"]), ["a/01-x", "a/01-y", "a/02-y"])

    def test_phonemes_of_before_survive_a_change_without_cotovia(self):
        S.update("p", {("gl", "a/01-x"): "rúa nova"})
        with self.no_cotovia():
            S.update("p", {("gl", "a/01-x"): "rúa xente"})
            S.update("p", {("gl", "a/01-x"): "rúa vella"})
        self.assertEqual(self.entry("gl", "a/01-x")["previous"]["text"], "rúa nova")
        self.says(RUA_VELLA)
        report = S.update("p", {("gl", "a/01-x"): "rúa vella"})
        self.assertEqual((report.changed, report.words, report.gone_words),
                         ([], {("gl", "a/01-x"): ["vella"]}, {("gl", "a/01-x"): []}))
        # reported once
        self.assertEqual(S.update("p", {("gl", "a/01-x"): "rúa vella"}).words, {})
        data = json.loads(S.store_path("p").read_text(encoding="utf-8"))
        self.assertEqual(schema.validate(data, schema.load_schema("script-store")), [])

    def test_espeak_failing_stores_the_text_and_says_which_lack_phonemes(self):
        with mock.patch.dict(os.environ, {"FAKE_ESPEAK_EXIT": "1"}):
            report = S.update("p", {("es", "a/01-x"): "calle", ("en", "a/01-x"): "street", ("gl", "a/01-x"): "rúa"})
        self.assertEqual(report.no_phonemes, [("en", "a/01-x"), ("es", "a/01-x")])
        self.assertEqual(report.reasons[("en", "a/01-x")].code, "espeak.failed")
        self.assertEqual((self.entry("en", "a/01-x")["words"], self.entry("es", "a/01-x")["words"]), (None, None))
        self.assertIsNotNone(self.entry("gl", "a/01-x")["words"])

    def test_a_store_from_before_gets_the_es_and_en_phonemes(self):
        path = S.store_path("p")
        path.parent.mkdir(parents=True)
        old = {"text": "uno", "words": None, "expected": None, "rulesVersion": None}
        path.write_text(json.dumps({"version": 1, "chunks": {"es": {"a/01-x": old}, "en": {"a/01-x": old}}}),
                        encoding="utf-8")
        report = S.update("p", {("es", "a/01-x"): "uno", ("en", "a/01-x"): "uno"})
        self.assertEqual((report.unchanged, report.no_phonemes), (2, []))
        for lang in ("es", "en"):
            self.assertEqual(self.entry(lang, "a/01-x")["words"], [{"text": "uno", "phones": ["u", "n", "o"]}])

    def test_report_is_a_plain_record(self):
        self.assertIn("new", dataclasses.asdict(S.update("p", {})))


if __name__ == "__main__":
    unittest.main()
