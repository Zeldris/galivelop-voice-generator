"""Reglas fonéticas por idioma (`gvoice/phonetics/<idioma>.json`, 0.5.0): válidas con su esquema, con ids únicos y patrones que compilan."""
import copy
import json
import re
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
