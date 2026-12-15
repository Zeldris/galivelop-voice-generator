import copy
import json
import re
import unittest
from pathlib import Path

from gvoice import engine, orders, queue, schema, sheet, speech_locale
from tests.test_examples import ORDERS, read
from tests.test_orders import make_wav
from tests.test_verif import TEXT, Fake, gvoice_check
from tests.test_worker import WorkerBase

ROOT = Path(__file__).resolve().parent.parent
ES_ES = ("Castilian Spanish from Spain, peninsular pronunciation with distinción (θ for z/ce/ci), "
         "not Latin American")


def errors(order):
    return [(e.path, e.code) for e in schema.validate(order, schema.load_schema("order"))]


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.voice = read("examples/order-voice-lectora-es.json")

    def test_example_declares_es_es(self):
        self.assertIn("examples/order-voice-lectora-es.json", ORDERS)
        self.assertEqual((self.voice["key"], self.voice["locale"]), ("lectora-es", "es-ES"))
        self.assertEqual(errors(self.voice), [])

    def test_every_locale_of_the_vocabulary_is_accepted(self):
        self.assertEqual(set(speech_locale.LOCALES), {"es-ES", "es-419", "en-US", "en-GB", "gl-ES"})
        for locale in speech_locale.LOCALES:
            self.assertEqual(errors(dict(self.voice, locale=locale)), [], locale)

    def test_locale_outside_the_vocabulary_is_rejected(self):
        self.assertEqual(errors(dict(self.voice, locale="fr-FR")), [("/locale", "enum")])

    def test_line_cannot_have_locale(self):
        found = errors(dict(read("examples/order-line.json"), locale="es-ES"))
        self.assertTrue(any(path == "/locale" for path, _code in found), found)

    def test_voice_json_accepts_locale(self):
        voice = dict(read("examples/voice.json"), locale="es-ES")
        self.assertEqual(list(schema.validate(voice, schema.load_schema("voice"))), [])
        bad = dict(voice, locale="xx")
        self.assertEqual([e.path for e in schema.validate(bad, schema.load_schema("voice"))], ["/locale"])


class UiTests(unittest.TestCase):
    def test_the_interface_offers_and_names_the_locales_of_the_schema(self):
        enum = schema.load_schema("common")["$defs"]["locale"]["enum"]
        for path in ("gvoice/ui/js/order-model.js", "gvoice/ui/mock/api-mock.js"):
            found = re.search(r"const LOCALES = \[(.*?)\]", (ROOT / path).read_text(encoding="utf-8"))
            self.assertEqual(re.findall(r"'([^']+)'", found.group(1)), enum, path)
        for lang in ("es", "en"):
            texts = json.loads((ROOT / "gvoice" / "locales" / (lang + ".json")).read_text(encoding="utf-8"))
            self.assertEqual([x for x in enum if "ui.newOrder.locale." + x not in texts], [], lang)


class UnknownLocaleTests(unittest.TestCase):
    def test_an_unknown_locale_is_a_project_error_with_texts_in_both_languages(self):
        from gvoice.errors import GvoiceError
        for call in (speech_locale.language, speech_locale.phrase):
            with self.assertRaises(GvoiceError) as ctx:
                call("fr-FR")
            self.assertEqual((ctx.exception.code, ctx.exception.params["locale"]), ("order.locale_unknown", "fr-FR"))
        self.assertIn("fr-FR", ctx.exception.message("en"))
        self.assertIn("locale desconocido", ctx.exception.message("es"))
        self.assertNotIn("error.order.locale_unknown", ctx.exception.message("es"))


class InstructionTests(unittest.TestCase):
    def test_phrase_is_the_fixed_one_and_last(self):
        self.assertEqual(speech_locale.phrase("es-ES"), ES_ES)
        self.assertEqual(sheet.instruction({"pitch": "low"}, "es-ES"), "Pitch: low. Locale: %s." % ES_ES)

    def test_without_locale_nothing_changes(self):
        self.assertEqual(sheet.instruction({"pitch": "low"}), "Pitch: low.")

    def test_languages(self):
        self.assertEqual([speech_locale.language(x) for x in (None, "es-ES", "es-419", "en-US", "en-GB", "gl-ES")],
                         [None, "Spanish", "Spanish", "English", "English", "Galician"])


class FlowTests(WorkerBase):
    def spy(self):
        seen = {"design": [], "line": []}

        class Spy(engine.FakeEngine):
            def design(self, job, should_cancel):
                seen["design"].append(job)
                return super().design(job, should_cancel)

            def line(self, job, should_cancel):
                seen["line"].append(job)
                return super().line(job, should_cancel)

        return Spy(), seen

    def lectora(self):
        order = copy.deepcopy(read("examples/order-voice-lectora-es.json"))
        order.pop("$schema")
        return order

    def old_voice(self):
        """A designed voice stored without locale, from before creating one needed it."""
        orders.submit(self.p, self.voice())
        orders._modify(self.p, "narrator", lambda record: record.pop("locale"))

    def test_locale_is_stored_and_resubmit_without_it_keeps_it(self):
        self.assertEqual(orders.submit(self.p, self.lectora())["locale"], "es-ES")
        self.assertEqual(orders.get(self.p, "lectora-es")["locale"], "es-ES")
        order = self.lectora()
        del order["locale"]
        orders.submit(self.p, order)  # the UI form has no locale field: it must not wipe the stored one
        self.assertEqual(orders.get(self.p, "lectora-es")["locale"], "es-ES")
        orders.submit(self.p, dict(order, locale="es-419"))
        self.assertEqual(orders.get(self.p, "lectora-es")["locale"], "es-419")

    def test_a_galician_take_as_gvoice_stores_it_gets_the_galician_checks(self):
        audio = make_wav(self.tmp / "gl.wav")
        orders.submit(self.p, {"type": "voice", "key": "lectora-gl", "locale": "gl-ES", "sample": {
            "audio": audio, "text": TEXT, "source": "own recording", "license": "CC0-1.0"}})
        take, = orders.get(self.p, "lectora-gl")["attempts"]
        fake = Fake()
        item = {"id": "lectora-gl/1", "audio": str(audio), "text": take["text"], "locale": take["locale"]}
        got = gvoice_check.judge(item, fake)
        self.assertEqual((got["verdict"], got["reasons"], got["warnings"]), ("pass", [], []))
        self.assertEqual(fake.calls, ["level", "transcribe", "cuts", "clicks", "rhythm", "nisqa", "dnsmos"])

    def test_voice_take_has_the_phrase_and_the_language(self):
        orders.submit(self.p, self.lectora())
        spec, = orders.attempt_specs(self.p, "lectora-es", seed=101)
        self.assertTrue(spec["instruction"].endswith("Locale: %s." % ES_ES), spec["instruction"])
        queue.enqueue(self.p, "lectora-es", [spec])
        eng, seen = self.spy()
        self.run_worker(engine=eng)
        job, = seen["design"]
        self.assertEqual(job.language, "Spanish")
        self.assertIn(ES_ES, job.instruction)
        self.assertIn(ES_ES, orders.get(self.p, "lectora-es")["attempts"][0]["instruction"])

    def test_voice_without_locale_has_no_language_and_no_phrase(self):
        self.old_voice()
        queue.enqueue(self.p, "narrator", orders.attempt_specs(self.p, "narrator", seed=7))
        eng, seen = self.spy()
        self.run_worker(engine=eng)
        job, = seen["design"]
        self.assertIsNone(job.language)
        self.assertNotIn("Locale:", job.instruction)

    def test_line_takes_the_language_of_its_voice(self):
        orders.submit(self.p, self.voice(key="narrator", locale="en-GB"))
        queue.enqueue(self.p, "narrator", orders.attempt_specs(self.p, "narrator", seed=7))
        self.run_worker()
        queue.choose(self.p, "narrator", 1)
        self.run_worker()
        orders.submit(self.p, self.line())
        queue.new_takes(self.p, "narrator/intro-01", seed=3)
        eng, seen = self.spy()
        self.run_worker(engine=eng)
        job, = seen["line"]
        self.assertEqual(job.language, "English")

    def test_line_takes_the_language_of_its_reference_take_not_the_voice_now(self):
        orders.submit(self.p, self.voice(key="narrator", locale="en-GB"))
        queue.enqueue(self.p, "narrator", orders.attempt_specs(self.p, "narrator", seed=7))
        self.run_worker()
        self.assertEqual(orders.get(self.p, "narrator")["attempts"][0]["locale"], "en-GB")
        queue.choose(self.p, "narrator", 1)
        self.run_worker()
        orders.submit(self.p, self.line())
        queue.new_takes(self.p, "narrator/intro-01", seed=3)
        orders.submit(self.p, self.voice(key="narrator", locale="es-ES"))  # changed before the worker runs
        eng, seen = self.spy()
        self.run_worker(engine=eng)
        job, = seen["line"]
        self.assertEqual(job.language, "English")
        self.assertEqual(orders.get(self.p, "narrator/intro-01")["attempts"][0]["locale"], "en-GB")

    def test_line_of_a_voice_without_locale_has_no_language(self):
        self.old_voice()
        queue.enqueue(self.p, "narrator", orders.attempt_specs(self.p, "narrator", seed=7))
        self.run_worker()
        queue.choose(self.p, "narrator", 1)
        self.run_worker()
        orders.submit(self.p, self.line())
        queue.new_takes(self.p, "narrator/intro-01", seed=3)
        eng, seen = self.spy()
        self.run_worker(engine=eng)
        job, = seen["line"]
        self.assertIsNone(job.language)


if __name__ == "__main__":
    unittest.main()
