"""Comparación de fonemas esperados y oídos (`gvoice.phoneme_audit`, 0.5.0 P7): por clases, con la regla y el segundo."""
import unittest

from gvoice import audit_report as R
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


def entry(*words):
    """A Galician entry of the script store, as far as the report reads it: ``("vexas", "b e ʃ a s")``."""
    return {"words": [{"text": t, "phones": p.split()} for t, p in words]}


class Foldings(unittest.TestCase):
    """What the recogniser writes otherwise (docs/investigacion/2026-12-10-reconocedor-deck.md)."""

    def setUp(self):
        self.rs = phonetics.load_rules("gl")

    def found(self, expected, said, **kw):
        said = A.fold_heard(heard(*said.split()))
        return [(f.kind, f.op, f.expected, f.heard, f.rules)
                for f in A.audit_chunk(self.rs, expected.split(), said, **kw)]

    def test_each_symbol_of_the_map(self):
        for expected, said in (("ʃ", "ɕ"), ("b", "β"), ("d", "ð"), ("ɡ", "ɣ"), ("ɡ", "g"), ("b", "v"),
                               ("ɾ", "ɹ"), ("ʝ", "dʒ"), ("e j", "eɪ"), ("a j", "aɪ"), ("o j", "oɪ"),
                               ("a w", "aʊ"), ("o w", "oʊ")):
            with self.subTest(said=said):
                self.assertEqual(self.found(expected, said), [])

    def test_a_diphthong_keeps_its_times_for_both_halves(self):
        self.assertEqual(A.fold_heard([("eɪ", 0.2, 0.22)]), [("e", 0.2, 0.22), ("i", 0.2, 0.22)])

    def test_a_split_eng_is_the_same_sound(self):
        self.assertEqual(self.found("u ŋ a", "u n ɡ a"), [])
        self.assertEqual(self.found("u ŋ a", "u n ɣ a"), [])
        self.assertEqual(self.found("u ŋ a", "u n a"), [("rule", "sub", "ŋ", "n", ("gl-nh",))])

    def test_the_other_sound_of_ll_and_y(self):
        self.assertEqual(self.found("ʎ a", "ɟ a"), [])
        self.assertEqual(self.found("ʝ a", "ɟ a"), [])
        self.assertEqual(self.found("ʎ a", "dʒ a"), [("rule", "sub", "ʎ", "ʝ", ("gl-ll",))])

    def test_a_phoneme_outside_the_map_is_compared_as_it_comes(self):
        self.assertEqual(self.found("o", "œ"), [("diff", "sub", "o", "œ", ())])


class CotoviaLimits(Foldings):
    """What Cotovía and the rules write differently (docs/investigacion/2026-12-10-cotovia-deck.md)."""

    test_each_symbol_of_the_map = test_a_diphthong_keeps_its_times_for_both_halves = None
    test_a_split_eng_is_the_same_sound = test_the_other_sound_of_ll_and_y = None
    test_a_phoneme_outside_the_map_is_compared_as_it_comes = None

    def test_the_u_of_gu_with_diaeresis(self):
        self.assertEqual(self.found("p i ŋ ɡ u i n", "p i ŋ ɡ w i n"), [])
        self.assertEqual(self.found("p i ŋ ɡ w i n", "p i ŋ ɡ u i n"), [])

    def test_ks_is_one_unit_of_the_rules(self):
        for said in ("e ʃ t e", "ʃ t e"):
            with self.subTest(said=said):
                got = self.found("e k s t e" if said[0] == "e" else "k s t e", said)
                self.assertEqual(got, [("rule", "sub", "ks", "ʃ", ("gl-x-implosiva",))])
        self.assertEqual(self.found("p e ʃ e", "p e k s e"), [("rule", "sub", "ʃ", "ks", ("gl-x",))])

    def test_ou_is_one_unit_of_the_rules(self):
        self.assertEqual(self.found("p o u k o", "p o k o"), [("doubt", "sub", "ou", "o", ("gl-ou",))])
        self.assertEqual(self.found("p o w k o", "p o k o"), [("doubt", "sub", "ou", "o", ("gl-ou",))])
        self.assertEqual(self.found("p o u k o", "p oʊ k o"), [])

    def test_a_unit_is_cut_into_phonemes_and_an_affricate_stays_whole(self):
        self.assertEqual([A.tokens(u) for u in ("ks", "ɡw", "tʃ")], [("k", "s"), ("ɡ", "w"), ("tʃ",)])

    def test_open_and_closed_vowels_raise_no_warning(self):
        self.assertEqual(self.found("p ɔ d e", "p o ð ɛ"), [])

    def test_foreign_words_are_not_reported_and_their_neighbours_are(self):
        words = entry(("no", "n o"), ("GitHub", "x i t u b"), ("é", "e"))["words"]
        ignore, skipped = A.foreign(words)
        self.assertEqual(skipped, ["GitHub"])
        self.assertEqual(self.found("n o x i t u b e", "n o ɡ i t h a b e", ignore=ignore), [])
        self.assertEqual(self.found("n o x i t u b e", "m o x i t u b e", ignore=ignore),
                         [("diff", "sub", "n", "m", ())])
        self.assertEqual(A.foreign(words, ("É",))[1], ["GitHub", "é"])


class Report(unittest.TestCase):
    def setUp(self):
        self.rs = phonetics.load_rules("gl")
        self.entries = {"p/01-a": entry(("para", "p a ɾ a"), ("que", "k e"), ("vexas", "b e ʃ a s")),
                        "p/02-b": entry(("pouco", "p o u k o"), ("Steam", "e s t e a m"))}
        self.heard = {"p/02-b": heard("p", "o", "k", "o", "s", "t", "i", "m"),
                      "p/01-a": heard("p", "a", "ɾ", "a", "k", "e", "β", "e", "s", "a", "s", "o")}

    def test_text_in_es_with_the_rule_and_the_second(self):
        self.assertEqual(R.render(R.build(self.rs, self.entries, self.heard), "es").split("\n"), [
            "Auditoría fonética (solo avisa: no rechaza ninguna toma)",
            "p/01-a: 2 aviso(s)",
            "  0.80 s, «vexas»: se esperaba /ʃ/ y se oyó /s/ (regla gl-x)",
            "  1.10 s, «vexas»: sobra /o/ (sin regla que lo explique)",
            "p/02-b: 1 aviso(s)",
            "  0.10 s, «pouco»: se esperaba /ou/ y se oyó /o/ (duda, regla sin confirmar gl-ou)",
            "  sin comprobar por ser extranjerismos: Steam"])

    def test_text_in_en(self):
        text = R.render(R.build(self.rs, self.entries, self.heard), "en").split("\n")
        self.assertEqual(text[0], "Phoneme audit (warnings only: no take is rejected)")
        self.assertEqual(text[2], "  0.80 s, “vexas”: expected /ʃ/, heard /s/ (rule gl-x)")
        self.assertEqual(text[3], "  1.10 s, “vexas”: extra /o/ (no rule explains it)")
        self.assertEqual(text[5], "  0.10 s, “pouco”: expected /ou/, heard /o/ (doubt, unconfirmed rule gl-ou)")
        self.assertEqual(text[6], "  not checked, foreign words: Steam")

    def test_a_missing_phoneme_and_a_clean_chunk(self):
        entries = {"a": entry(("pa", "p a")), "b": entry(("pa", "p a"))}
        built = R.build(self.rs, entries, {"a": heard("p"), "b": heard("p", "a")})
        self.assertEqual(R.render(built, "es").split("\n")[1:], [
            "a: 1 aviso(s)", "  0.10 s, «pa»: falta /a/ (sin regla que lo explique)", "b: sin avisos"])
        self.assertIn("“pa”: /a/ is missing", R.render(built, "en"))
        self.assertIn("b: no warnings", R.render(built, "en"))

    def test_empty_cases_give_one_line_each_and_no_findings(self):
        entries = {"deaf": entry(("pa", "p a")), "mute": entry(), "pending": {"words": None}}
        built = R.build(self.rs, entries, {"deaf": [], "mute": heard("a"), "pending": heard("a"), "new": []})
        self.assertEqual([(c.key, c.status, c.findings) for c in built], [
            ("deaf", "nothing_heard", ()), ("mute", "nothing_expected", ()), ("new", "no_phonemes", ()),
            ("pending", "no_phonemes", ())])
        for lang in ("es", "en"):
            lines = R.render(built, lang).split("\n")
            self.assertEqual([line.split(":")[0] for line in lines[1:]], ["deaf", "mute", "new", "pending"])
            self.assertNotIn("audit.", "\n".join(lines))
        self.assertEqual(R.render(R.build(self.rs, entries, {}), "es"),
                         "Auditoría fonética: no hay ningún trozo que comparar")
        self.assertEqual(R.render([], "en"), "Phoneme audit: no chunk to compare")

    def test_without_rules_every_difference_is_unexplained(self):
        rs = phonetics.RuleSet({"language": "zz", "version": 1, "rules": []})
        built = R.build(rs, {"a": entry(("xa", "ʃ a"))}, {"a": heard("s", "a")})
        self.assertEqual([(f.kind, f.rules, word) for f, word in built[0].findings], [("diff", (), "xa")])


if __name__ == "__main__":
    unittest.main()
