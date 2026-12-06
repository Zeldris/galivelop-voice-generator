"""Comparación de fonemas esperados y oídos (`gvoice.phoneme_audit`, 0.5.0 P7): por clases, con la regla y el segundo."""
import unittest

from gvoice import phoneme_audit as A
from gvoice import phonetics


def heard(*phs):
    return [(p, i * 0.1, i * 0.1 + 0.1) for i, p in enumerate(phs)]


class Audit(unittest.TestCase):
    def setUp(self):
        self.rs = phonetics.load_rules("gl")

    def test_igual_no_da_hallazgos(self):
        self.assertEqual(A.audit_chunk(self.rs, ["p", "e", "ʃ", "e"], heard("p", "e", "ʃ", "e")), [])

    def test_vocal_abierta_cerrada_es_la_misma_clase(self):
        self.assertEqual(A.audit_chunk(self.rs, ["b", "e"], heard("b", "ɛ")), [])
        strict = phonetics.load_rules("gl", strict=True)
        got = A.audit_chunk(strict, ["b", "e"], heard("b", "ɛ"))
        self.assertEqual([(f.op, f.expected, f.heard) for f in got], [("sub", "e", "ɛ")])

    def test_error_tipico_de_una_regla_confirmada(self):
        got = A.audit_chunk(self.rs, ["p", "e", "ʃ", "e"], heard("p", "e", "s", "e"))
        self.assertEqual(got, [A.Finding("rule", "sub", "ʃ", "s", 0.2, ("gl-x",))])

    def test_regla_sin_confirmar_es_duda(self):
        rs = phonetics.RuleSet({"language": "zz", "version": 1, "rules": [
            {"id": "zz-a", "pattern": "a", "expect": ["a"], "typicalErrors": ["o"], "source": "s", "confirmed": False}]})
        got = A.audit_chunk(rs, ["a"], heard("o"))
        self.assertEqual([(f.kind, f.rules) for f in got], [("doubt", ("zz-a",))])

    def test_sustitucion_sin_regla_es_diff(self):
        got = A.audit_chunk(self.rs, ["p", "a"], heard("t", "a"))
        self.assertEqual([(f.kind, f.op, f.rules) for f in got], [("diff", "sub", ())])

    def test_fonema_que_falta_y_fonema_de_mas(self):
        miss = A.audit_chunk(self.rs, ["p", "a", "t"], heard("p", "t"))
        self.assertEqual([(f.op, f.expected, f.heard) for f in miss], [("del", "a", None)])
        self.assertEqual(miss[0].at_s, 0.1)  # donde tendría que estar: el segundo del siguiente fonema oído
        extra = A.audit_chunk(self.rs, ["p", "t"], heard("p", "a", "t"))
        self.assertEqual([(f.op, f.heard, f.at_s) for f in extra], [("ins", "a", 0.1)])

    def test_por_trozo_omite_los_limpios(self):
        out = A.audit(self.rs, {"a": (["p"], heard("p")), "b": (["p"], heard("t"))})
        self.assertEqual(list(out), ["b"])

    def test_vacios(self):
        self.assertEqual(A.audit_chunk(self.rs, [], []), [])
        got = A.audit_chunk(self.rs, ["p"], [])
        self.assertEqual([(f.op, f.at_s) for f in got], [("del", None)])


if __name__ == "__main__":
    unittest.main()
