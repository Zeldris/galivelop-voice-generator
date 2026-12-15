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

    def test_the_syllabic_mark_is_cut_from_what_is_heard(self):
        from gvoice import phoneme_audit
        for symbol, folded in (("r\u0329", ("r",)), ("n\u0329", ("n",)), ("l\u0329", ("l",))):
            self.assertEqual(phoneme_audit.fold(symbol, "es"), folded)
            self.assertEqual(phoneme_audit.fold(symbol, "en"), folded)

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

    def test_a_tap_heard_as_a_trill_is_no_warning_and_the_opposite_is(self):
        self.assertEqual(self.found("p e ɾ o", "p e r o"), [])
        self.assertEqual(self.found("p e r o", "p e ɾ o"), [("diff", "sub", "r", "ɾ", ())])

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


class Languages(unittest.TestCase):
    """es and en fold what the recogniser writes in their own way (0.5.0 P9b)."""

    def found(self, language, expected, said, words=()):
        rs = phonetics.load_rules(language)
        got = A.audit_chunk(rs, expected.split(), A.fold_heard(heard(*said.split()), language), words=words)
        return [(f.op, f.expected, f.heard) for f in got]

    def test_the_typical_errors_of_the_rules_are_named(self):
        for language, expected, said, word, kind, rule in (
                ("es", "θ", "s", "zeta", "rule", "es-z-c"), ("es", "r", "ɾ", "rojo", "rule", "es-r-multiple"),
                ("es", "ɾ", "ɹ", "ara", "rule", "es-r-simple"), ("en", "θ", "t", "thin", "doubt", "en-th"),
                ("en", "ɹ", "ɾ", "red", "doubt", "en-r"), ("en", "v", "b", "vat", "doubt", "en-v")):
            with self.subTest(rule):
                got = A.audit_chunk(phonetics.load_rules(language), [expected], heard(said),
                                    words=[{"text": word, "phones": [expected]}])
                self.assertEqual([(f.kind, f.rules) for f in got], [(kind, (rule,))])

    def test_english_keeps_what_galician_folds(self):
        for expected, said in (("ɹ", "ɾ"), ("ð", "d"), ("v", "b"), ("j", "i"), ("w", "u"), ("ɾ", "r")):
            with self.subTest(said=said):
                self.assertEqual(self.found("en", expected, said), [("sub", expected, said)])
        self.assertEqual(self.found("en", "u ŋ a", "u n ɡ a"), [("ins", None, "n"), ("sub", "ŋ", "ɡ")])
        self.assertEqual(self.found("en", "eɪ aɪ oʊ tʃ n ɔ ɹ ə l ɡ", "eɪ aɪ oʊ tʃ n̩ ɔɹ əl g"), [])

    def test_spanish_folds(self):
        self.assertEqual(self.found("es", "b d ɡ e o a i ʎ ʝ ɾ j u", "β ð ɣ ɛ ɔ aɪ ɟ ɟ r i w"), [])
        self.assertEqual(self.found("es", "ʎ a", "ʝ a"), [])
        self.assertEqual(self.found("es", "ɾ o", "ɹ o"), [("sub", "ɾ", "ɹ")])
        self.assertEqual(self.found("es", "s i", "θ i"), [("sub", "s", "θ")])

    def test_spanish_yeismo_heard_as_a_glide_or_a_lateral(self):
        self.assertEqual(self.found("es", "ʝ a ʝ a ʎ a", "j a ʎ a j a"), [])
        self.assertEqual(self.found("es", "ʝ a", "ʒ a"), [("sub", "ʝ", "ʒ")])

    def test_a_spanish_n_takes_the_lips_of_a_following_labial_only(self):
        for after in "pbmf":
            with self.subTest(after=after):
                self.assertEqual(self.found("es", "u n %s o" % after, "u m %s o" % after), [])
        self.assertEqual(self.found("es", "u n t o", "u m t o"), [("sub", "n", "m")])
        self.assertEqual(self.found("es", "u n", "u m"), [("sub", "n", "m")])

    def test_english_unheard_r_and_open_o_missing_are_no_fault_but_the_rest_are(self):
        self.assertEqual(self.found("en", "b ɹ ɔ", "b"), [])
        self.assertEqual(self.found("en", "b ɹ a", "b ɾ a"), [("sub", "ɹ", "ɾ")])
        self.assertEqual(self.found("en", "b ɹ a", "b ɹ"), [("del", "a", None)])
        self.assertEqual(self.found("es", "b ɾ a", "b a"), [("del", "ɾ", None)])

    def test_spanish_tap_as_l_and_x_as_zh_heard_as_right(self):
        self.assertEqual(self.found("es", "x ɾ", "ʒ l"), [])
        self.assertEqual(self.found("es", "ɾ", "n"), [("sub", "ɾ", "n")])

    def test_english_notations_of_one_sound(self):
        self.assertEqual(self.found("en", "ɜ ᵻ ᵻ ɐ ə ɾ t ɔ ɑ", "ɚ ɪ ə ə ɐ t ɾ ɑ ɔ"), [])
        self.assertEqual(self.found("en", "ɪ a", "i a"), [("sub", "ɪ", "i")])

    def test_a_final_n_of_spanish_may_sound_before_a_velar(self):
        words = [{"text": "tengo", "phones": "t e ŋ ɡ o".split()}]
        self.assertEqual(self.found("es", "t e ŋ ɡ o", "t e n ɡ o", words), [])
        self.assertEqual(self.found("en", "t e ŋ ɡ o", "t e n ɡ o", words), [("sub", "ŋ", "n")])

    def test_foreign_words_depend_on_the_language(self):
        words = [{"text": "GitHub", "phones": ["x"]}]
        self.assertEqual(A.foreign(words, language="es"), ({0}, ["GitHub"]))
        self.assertEqual(A.foreign(words, language="en"), (set(), []))


class ByWord(unittest.TestCase):
    """Cases read word by word, through the report: ``said`` is what the recogniser wrote."""

    def setUp(self):
        self.rs = phonetics.load_rules("gl")

    def found(self, said, *words):
        built = R.build(self.rs, {"k": entry(*words)}, {"k": heard(*said.split())})
        return [(f.kind, f.op, f.expected, f.heard, f.rules) for f, _ in built[0].findings]


class RuleOnlyWhereItsSpellingIs(ByWord):
    def test_the_eng_of_a_final_n_heard_as_n_is_no_fault(self):
        for word, said in (("un", "u ŋ"), ("en", "e ŋ"), ("non", "n o ŋ"), ("Con", "k o ŋ")):
            with self.subTest(word=word):
                self.assertEqual(self.found(said.replace("ŋ", "n"), (word, said)), [])

    def test_the_eng_of_a_final_n_before_a_g(self):
        words = ("un", "u ŋ"), ("gato", "ɡ a t o")
        self.assertEqual(self.found("u n ɡ a t o", *words), [])
        self.assertEqual(self.found("u n ɡ ɡ a t o", *words), [])
        self.assertEqual(self.found("u ŋ ɡ a t o", *words), [])

    def test_nh_is_still_reported_at_the_start_and_inside_a_word(self):
        for word, said in (("unha", "u ŋ a"), ("nha", "ŋ a")):
            with self.subTest(word=word):
                self.assertEqual(self.found(said.replace("ŋ", "n"), (word, said)),
                                 [("rule", "sub", "ŋ", "n", ("gl-nh",))])

    def test_another_sound_for_a_final_eng_names_no_rule(self):
        self.assertEqual(self.found("u ɲ", ("un", "u ŋ")), [("diff", "sub", "ŋ", "ɲ", ())])

    def test_s_outside_two_vowels_names_no_rule(self):
        self.assertEqual(self.found("e z d e", ("esde", "e s d e")), [("diff", "sub", "s", "z", ())])
        self.assertEqual(self.found("z o", ("so", "s o")), [("diff", "sub", "s", "z", ())])
        self.assertEqual(self.found("o z", ("os", "o s")), [("diff", "sub", "s", "z", ())])

    def test_each_s_of_a_word_by_its_own_place(self):
        word = ("casas", "k a s a s")
        self.assertEqual(self.found("k a z a s", word), [("rule", "sub", "s", "z", ("gl-s-sorda",))])
        self.assertEqual(self.found("k a s a z", word), [("diff", "sub", "s", "z", ())])

    def test_an_x_before_a_vowel_is_not_the_one_before_a_consonant(self):
        self.assertEqual(self.found("t a ʃ i", ("taxi", "t a k s i")),
                         [("diff", "del", "k", None, ()), ("diff", "sub", "s", "ʃ", ())])
        self.assertEqual(self.found("s e ʃ t o", ("sexto", "s e k s t o")),
                         [("rule", "sub", "ks", "ʃ", ("gl-x-implosiva",))])


class UnitInsideOneWord(ByWord):
    def test_o_and_u_of_two_words_are_not_ou(self):
        self.assertEqual(self.found("d o n i", ("do", "d o"), ("uni", "u n i")), [("diff", "del", "u", None, ())])

    def test_ou_inside_a_word_at_the_start_and_at_the_end(self):
        for words, said in (((("ou", "o u"),), "o"), ((("ou", "o u"), ("pa", "p a")), "o p a"),
                            ((("pa", "p a"), ("sou", "s o u")), "p a s o")):
            with self.subTest(said=said):
                self.assertEqual(self.found(said, *words), [("doubt", "sub", "ou", "o", ("gl-ou",))])

    def test_k_and_s_of_two_words_are_not_ks(self):
        got = self.found("t a ʃ i", ("tak", "t a k"), ("si", "s i"))
        self.assertNotIn("ks", [f[2] for f in got])
        self.assertEqual([f[1] for f in got], ["del", "sub"])


class IgnoredNeighbours(unittest.TestCase):
    def setUp(self):
        self.rs = phonetics.load_rules("gl")

    def found(self, expected, said, ignore):
        return [(f.op, f.expected, f.heard, f.rules)
                for f in A.audit_chunk(self.rs, expected.split(), heard(*said.split()), ignore)]

    def test_a_fault_right_after_an_ignored_word_is_kept(self):
        self.assertEqual(self.found("m ʃ a", "m k s a", {0}), [("sub", "ʃ", "ks", ("gl-x",))])

    def test_a_fault_right_before_an_ignored_word_is_kept(self):
        self.assertEqual(self.found("a ʃ m", "a k s m", {2}), [("sub", "ʃ", "ks", ("gl-x",))])

    def test_a_unit_that_touches_an_ignored_phoneme_is_left_out(self):
        for index in (1, 2):
            with self.subTest(index=index):
                self.assertEqual(self.found("p o u k o", "p o k o", {index}), [])

    def test_a_lone_extra_sound_next_to_an_ignored_one_is_left_out(self):
        self.assertEqual(self.found("m a", "m t a", {0}), [])
        self.assertEqual(self.found("m a", "m t a", {1}), [])
        self.assertEqual(self.found("m a", "t m a", {0}), [])
        self.assertEqual(self.found("m a", "m a t", {1}), [])
        self.assertEqual(self.found("m a", "m a t", {0}), [("ins", None, "t", ())])


class MisheardNeighbour(unittest.TestCase):
    def setUp(self):
        self.rs = phonetics.load_rules("gl")

    def found(self, expected, said):
        return [(f.op, f.expected, f.heard, f.rules)
                for f in A.audit_chunk(self.rs, expected.split(), heard(*said.split()))]

    def test_a_split_eng_beside_a_misheard_vowel(self):
        self.assertEqual(self.found("u ŋ a", "o n ɡ a"), [("sub", "u", "o", ())])
        self.assertEqual(self.found("ŋ a", "n ɡ o"), [("sub", "a", "o", ())])
        self.assertEqual(self.found("a ŋ", "o n ɡ"), [("sub", "a", "o", ())])

    def test_ks_heard_as_one_beside_a_misheard_vowel(self):
        self.assertEqual(self.found("e k s t", "i ʃ t"),
                         [("sub", "e", "i", ()), ("sub", "ks", "ʃ", ("gl-x-implosiva",))])
        self.assertEqual(self.found("a k s", "o ʃ"),
                         [("sub", "a", "o", ()), ("sub", "ks", "ʃ", ("gl-x-implosiva",))])

    def test_ks_heard_for_one_beside_a_misheard_vowel(self):
        self.assertEqual(self.found("a ʃ e", "o k s e"), [("sub", "a", "o", ()), ("sub", "ʃ", "ks", ("gl-x",))])
        self.assertEqual(self.found("ʃ a", "k s o"), [("sub", "ʃ", "ks", ("gl-x",)), ("sub", "a", "o", ())])

    def test_nothing_expected_or_nothing_heard(self):
        self.assertEqual(self.found("", ""), [])
        self.assertEqual(self.found("k s", ""), [("del", "k", None, ()), ("del", "s", None, ())])
        self.assertEqual(self.found("", "k s"), [("ins", None, "k", ()), ("ins", None, "s", ())])


if __name__ == "__main__":
    unittest.main()
