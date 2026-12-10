"""Copia de los guiones con sus fonemas esperados (`gvoice.script_store`, 0.5.0 P5)."""
import dataclasses
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvoice import cotovia, phonetics, schema
from gvoice import script_store as S
from gvoice.errors import GvoiceError

FAKE = Path(__file__).resolve().parent / "fake_cotovia.py"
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
        for lang in ("es", "en"):
            e = self.entry(lang, "a/01-x")
            self.assertEqual((e["words"], e["expected"], e["rulesVersion"]), (None, None, None))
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
        self.assertEqual(report.words, {"a/01-x": ["vella"]})
        self.assertEqual(self.entry("gl", "a/01-x")["previous"], "rúa nova")
        self.assertEqual(self.entry("es", "a/01-x")["previous"], "calle")
        # the mark stays until the next change
        S.update("p", {("gl", "a/01-x"): "rúa vella", ("es", "a/01-x"): "vía"})
        self.assertEqual(self.entry("gl", "a/01-x")["previous"], "rúa nova")
        self.says(RUA_NOVA)
        S.update("p", {("gl", "a/01-x"): "rúa nova", ("es", "a/01-x"): "vía"})
        self.assertEqual(self.entry("gl", "a/01-x")["previous"], "rúa vella")
        self.assertEqual(self.entry("es", "a/01-x")["previous"], "calle")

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
        self.assertEqual(report.no_phonemes, ["a/01-x"])
        self.assertEqual(report.reasons["a/01-x"].code, "cotovia.missing")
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
        self.assertEqual((report.changed, report.words, report.no_phonemes), ([("gl", "a/01-x")], {}, ["a/01-x"]))
        self.assertIsNone(self.entry("gl", "a/01-x")["words"])

    def test_one_chunk_cotovia_cannot_read_does_not_stop_the_rest(self):
        report = S.update("p", {("gl", "a/01-x"): "中 rúa", ("gl", "a/02-y"): "rúa nova"})
        self.assertEqual(report.no_phonemes, ["a/01-x"])
        self.assertEqual(report.reasons["a/01-x"].code, "cotovia.bad_text")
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

    def test_bad_project_language_or_key_writes_nothing(self):
        for project, chunk, code in (("../x", ("es", "a/01-x"), "project.bad_name"),
                                     ("p", ("fr", "a/01-x"), "script_store.bad_chunk"),
                                     ("p", ("es", "a/../x"), "script_store.bad_chunk"),
                                     ("p", ("es", "a/" + "x" * 100), "script_store.bad_chunk")):
            with self.subTest(chunk=chunk, project=project):
                with self.assertRaises(GvoiceError) as ctx:
                    S.update(project, {chunk: "uno"})
                self.assertEqual(ctx.exception.code, code)
                self.assertFalse((self.tmp / "data" / "projects" / "p" / "scripts.json").exists())

    def test_report_is_a_plain_record(self):
        self.assertIn("new", dataclasses.asdict(S.update("p", {})))


if __name__ == "__main__":
    unittest.main()
