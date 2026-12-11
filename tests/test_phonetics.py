"""Reglas fonéticas por idioma (`gvoice/phonetics/<idioma>.json`, 0.5.0): válidas con su esquema, con ids únicos y patrones que compilan."""
import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvoice import schema as S

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted((ROOT / "gvoice" / "phonetics").glob("*.json"))


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class PhoneticsFiles(unittest.TestCase):
    def test_hay_reglas(self):
        self.assertIn("gl", [p.stem for p in FILES])

    def test_cada_archivo(self):
        sch = S.load_schema("phonetics")
        for p in FILES:
            with self.subTest(p.name):
                data = read(p)
                self.assertEqual(S.validate(data, sch), [])
                self.assertEqual(data["language"], p.stem)
                ids = [r["id"] for r in data["rules"]]
                self.assertEqual(len(ids), len(set(ids)), "ids repetidos")
                for r in data["rules"]:
                    self.assertTrue(r["id"].startswith(data["language"] + "-"), r["id"])
                    re.compile(r["pattern"])

    def test_gallego_cubre_lo_decidido(self):
        ids = {r["id"] for r in read(ROOT / "gvoice" / "phonetics" / "gl.json")["rules"]}
        self.assertTrue({"gl-x", "gl-nh", "gl-gu", "gl-z-c", "gl-vocal-abierta"} <= ids)
        rules = {r["id"]: r for r in read(ROOT / "gvoice" / "phonetics" / "gl.json")["rules"]}
        self.assertTrue(rules["gl-vocal-abierta"]["strictOnly"])  # decisión 2 de la persona (2026-12-01)


class SpanishEnglishRules(unittest.TestCase):
    """Por regla: palabras en las que salta y excepciones en las que no."""

    CASES = {
        "es-z-c": ("zapato cena cinco cé", "casa cosa cuna queso chico"),
        "es-r-multiple": ("rosa carro", "caro honra tres"),
        "es-r-simple": ("caro María", "carro rosa tres mar"),
        "es-j": ("jamón gente giro", "gato guerra guitarra pingüino vergüenza"),
        "en-th": ("think this bath", "Thomas Thames thyme Thailand"),
        "en-r": ("red car", "cat"),
        "en-v": ("vat very", "bat"),
        "en-w": ("we wine", "write wrong who whole two answer"),
    }

    def test_cada_regla(self):
        from gvoice import phonetics
        seen = set()
        for language in ("es", "en"):
            rs = phonetics.load_rules(language)
            self.assertEqual(rs.language, language)
            for rule in rs.rules:
                seen.add(rule["id"])
                hits, misses = self.CASES[rule["id"]]
                for word in hits.split() + misses.split():
                    with self.subTest(rule=rule["id"], word=word):
                        found = rule["id"] in [e.rule for e in rs.expected(word)]
                        self.assertEqual(found, word in hits.split())
        self.assertEqual(seen, set(self.CASES))


class PhoneticsSchema(unittest.TestCase):
    def setUp(self):
        self.sch = S.load_schema("phonetics")
        self.ok = read(ROOT / "gvoice" / "phonetics" / "gl.json")

    def codes(self, data):
        return [(e.path, e.code) for e in S.validate(data, self.sch)]

    def test_regla_sin_expect_falla_por_required(self):
        d = copy.deepcopy(self.ok); del d["rules"][0]["expect"]
        self.assertIn(("/rules/0", "required"), self.codes(d))

    def test_expect_vacio_falla_por_minitems(self):
        d = copy.deepcopy(self.ok); d["rules"][0]["expect"] = []
        self.assertIn(("/rules/0/expect", "minItems"), self.codes(d))

    def test_campo_desconocido_falla(self):
        d = copy.deepcopy(self.ok); d["rules"][0]["gravedad"] = "alta"
        self.assertIn(("/rules/0/gravedad", "additionalProperties"), self.codes(d))

    def test_idioma_mal_escrito_falla_por_pattern(self):
        d = copy.deepcopy(self.ok); d["language"] = "Galego"
        self.assertIn(("/language", "pattern"), self.codes(d))



class PhoneticsLoader(unittest.TestCase):
    """`gvoice.phonetics`: qué regla toca dónde, clases fusionadas y modo estricto."""

    def setUp(self):
        from gvoice import phonetics
        self.P = phonetics
        self.rs = phonetics.load_rules("gl")

    def ids(self, text, rs=None):
        return [(e.rule, e.text) for e in (rs or self.rs).expected(text)]

    def test_x_normal_y_x_implosiva_gana_la_posterior(self):
        self.assertEqual(self.ids("peixe"), [("gl-x", "x")])
        self.assertEqual(self.ids("texto"), [("gl-x-implosiva", "x")])  # solo una, no las dos

    def test_posiciones_y_digrafos(self):
        got = self.rs.expected("Galiña e unha")
        self.assertEqual([(e.rule, e.start, e.end) for e in got], [("gl-enhe", 4, 5), ("gl-nh", 10, 12)])

    def test_clases_fusionadas_solo_en_modo_normal(self):
        strict = self.P.load_rules("gl", strict=True)
        self.assertTrue(self.rs.same("e", "ɛ"))
        self.assertFalse(strict.same("e", "ɛ"))
        self.assertTrue(self.rs.accepts(["e"], "ɛ"))
        self.assertFalse(strict.accepts(["e"], "ɛ"))

    def test_regla_estricta_solo_en_modo_estricto(self):
        self.assertEqual(self.ids("café"), [])
        strict = self.P.load_rules("gl", strict=True)
        self.assertEqual(self.ids("café", strict), [("gl-vocal-abierta", "é")])

    def test_por_trozo_omite_los_que_no_tienen_regla(self):
        out = self.rs.expected_by_chunk({"a": "peixe", "b": "bo día"})
        self.assertEqual(list(out), ["a"])

    def test_idioma_sin_reglas_o_mal_escrito(self):
        for lang, code in (("zz", "phonetics.missing"), ("../gl", "phonetics.bad_language"), (None, "phonetics.bad_language")):
            with self.subTest(lang):
                with self.assertRaises(self.P.GvoiceError) as cm:
                    self.P.load_rules(lang)
                self.assertEqual(cm.exception.code, code)

    def test_mensajes_en_los_dos_idiomas(self):
        for lang in ("es", "en"):
            texts = read(ROOT / "gvoice" / "locales" / (lang + ".json"))
            for code in ("missing", "unreadable", "invalid", "bad_language", "bad_pattern"):
                self.assertIn("error.phonetics." + code, texts)

    def load_from(self, text):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "zz.json").write_text(text, encoding="utf-8")
            with mock.patch.object(self.P, "_DIR", Path(d)):
                return self.P.load_rules("zz")

    def test_archivo_roto_no_valido_o_con_patron_malo(self):
        good = read(ROOT / "gvoice" / "phonetics" / "gl.json")
        bad_pattern = copy.deepcopy(good); bad_pattern["language"] = "zz"; bad_pattern["rules"][0]["pattern"] = "("
        invalid = copy.deepcopy(good); del invalid["rules"][0]["expect"]
        for text, code in (("{no json", "phonetics.unreadable"), (json.dumps(invalid), "phonetics.invalid"),
                           (json.dumps(bad_pattern), "phonetics.bad_pattern")):
            with self.subTest(code):
                with self.assertRaises(self.P.GvoiceError) as cm:
                    self.load_from(text)
                self.assertEqual(cm.exception.code, code)
                if code == "phonetics.invalid":
                    self.assertTrue(cm.exception.errors)
                if code == "phonetics.bad_pattern":
                    self.assertIn("missing )", cm.exception.params["reason"])

    def test_posiciones_son_del_texto_normalizado(self):
        got = self.rs.expected("EXÁMEN x")
        self.assertEqual([(e.start, e.end, e.text) for e in got], [(1, 2, "x"), (7, 8, "x")])


if __name__ == "__main__":
    unittest.main()
