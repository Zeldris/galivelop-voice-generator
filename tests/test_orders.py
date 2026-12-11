import copy
import hashlib
import json
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from gvoice import engine, orders, paths, projects, schema
from gvoice.errors import GvoiceError

ROOT = Path(__file__).resolve().parent.parent
VOICE = json.loads((ROOT / "examples" / "order-voice.json").read_text())
LINE = json.loads((ROOT / "examples" / "order-line.json").read_text())
CONFIG = json.loads((ROOT / "examples" / "galivelop-voices.json").read_text())


def make_wav(path, ms=500, rate=16000, value=0):
    """A small PCM WAV (``ms`` of the constant sample ``value``); returns the path as text."""
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(int(value).to_bytes(2, "little", signed=True) * (rate * ms // 1000))
    return str(path)


def with_locale(project, order):
    """A voice that does not exist yet needs a locale; a resubmit is left as it is."""
    if all(o["key"] != order["key"] for o in orders.list_orders(project)):
        order.setdefault("locale", "es-ES")
    return order


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        env = mock.patch.dict(os.environ, {
            "GVOICE_CONFIG_HOME": str(self.tmp / "cfg"), "GVOICE_DATA_HOME": str(self.tmp / "data")})
        env.start()
        self.addCleanup(env.stop)
        root = self.tmp / "world"
        root.mkdir()
        cfg = copy.deepcopy(CONFIG)
        cfg.pop("$schema", None)
        cfg["name"] = "world"
        (root / projects.CONFIG_FILE).write_text(json.dumps(cfg))
        projects.add(root)
        self.p = "world"

    def voice(self, **changes):
        order = copy.deepcopy(VOICE)
        order.pop("$schema")
        order.update(changes)
        return order

    def sample_order(self, key="from-sample", audio=None, **changes):
        """A voice order from a sample; the audio defaults to a fresh WAV in the temp folder."""
        order = {"type": "voice", "key": key, "locale": "es-ES", "sample": {
            "audio": audio or make_wav(self.tmp / "s.wav"), "text": "Amanece en la Hondonada.",
            "source": "own recording", "license": "CC0-1.0"}}
        order.update(changes)
        return order

    def line(self, key="narrator/intro-01", **changes):
        order = copy.deepcopy(LINE)
        order.pop("$schema")
        order.update(key=key, **changes)
        return order

    def take(self, key="narrator", seed=1, **result):
        """A finished voice take (as the worker adds it)."""
        spec = orders.attempt_specs(self.p, key, seed=seed)[0]
        spec["result"] = engine.EngineResult(duration_ms=5, engine_version="fake-1", audio_ms=900, **result)
        return orders.add_attempt(self.p, key, spec)

    def fixed_voice(self):
        orders.submit(self.p, self.voice())
        first = self.take()
        orders.choose(self.p, "narrator", first)
        return first

    def made_line(self, key="narrator/intro-01", seed=3):
        spec = orders.attempt_specs(self.p, key, seed=seed)[0]
        spec["result"] = {"audio_ms": 500}
        reference = next(a for a in orders.get(self.p, spec["voice"])["attempts"] if a["id"] == spec["reference"])
        if "locale" in reference:  # as the worker does: a line is spoken with its reference take's locale
            spec["locale"] = reference["locale"]
        return orders.add_attempt(self.p, key, spec)

    def code(self, call, *args, **kw):
        with self.assertRaises(GvoiceError) as cm:
            call(*args, **kw)
        return cm.exception


class SubmitTests(Base):
    def test_a_new_designed_voice_needs_a_locale(self):
        order = self.voice()
        del order["locale"]
        err = self.code(orders.submit, self.p, order)
        self.assertEqual(err.code, "order.locale_required")
        for lang in ("es", "en"):
            self.assertIn("narrator", err.message(lang))
            self.assertIn("gl-ES", err.message(lang))
        self.assertEqual(orders.list_orders(self.p), [])

    def test_a_new_clip_or_print_voice_needs_a_locale_too(self):
        for fields in ({"clip": {"audio": "a.wav", "text": "Hola."}}, {"print": {"spk": "a.spk", "model": "0.6b-base"}}):
            with wave.open(str(self.tmp / "world" / "a.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(8000)
                w.writeframes(b"\x10\x00" * 8000 * 4)
            (self.tmp / "world" / "a.spk").write_bytes(b"FAKE-SPK\n")
            order = dict(fields, key="nova", type="voice")
            with self.assertRaises(GvoiceError) as ctx:
                orders.submit(self.p, order)
            self.assertEqual(ctx.exception.code, "order.locale_required")
            self.assertNotIn("nova", [o["key"] for o in orders.list_orders(self.p)])

    def test_a_stored_designed_voice_without_locale_still_loads_and_resubmits(self):
        orders.submit(self.p, self.voice())
        path = orders._order_file(self.p, "narrator")
        record = json.loads(Path(path).read_text())
        del record["locale"]
        Path(path).write_text(json.dumps(record))
        order = self.voice()
        del order["locale"]
        self.assertNotIn("locale", orders.get(self.p, "narrator"))
        self.assertNotIn("locale", orders.submit(self.p, order))

    def test_create_voice(self):
        rec = orders.submit(self.p, self.voice())
        self.assertEqual((rec["key"], rec["type"], rec["attempts"], rec["chosen"], rec["chosenHistory"]),
                         ("narrator", "voice", [], None, []))
        self.assertEqual(rec["seed"], 1234)
        self.assertTrue((self.tmp / "data/projects/world/orders/narrator/@/order.json").is_file())

    def test_warnings_returned_not_stored_not_blocking(self):
        sheet = dict(self.voice()["designSheet"], age="12 years old", tone="cute")
        rec = orders.submit(self.p, self.voice(designSheet=sheet))
        self.assertEqual({w["code"] for w in rec["warnings"]}, {"sheet.age_not_adult", "sheet.banned_word"})
        self.assertNotIn("warnings", orders.get(self.p, "narrator"))
        self.assertEqual(orders.submit(self.p, self.voice())["warnings"], [])

    def test_resubmit_keeps_attempts_chosen_and_replaces_fields(self):
        orders.submit(self.p, self.voice())
        first = self.take()
        orders.choose(self.p, "narrator", first)
        created = orders.get(self.p, "narrator")["createdAt"]
        again = self.voice(testText="Another test.")
        del again["seed"]
        rec = orders.submit(self.p, again)
        self.assertEqual(rec["testText"], "Another test.")
        self.assertIsNone(rec["seed"])
        self.assertEqual([a["id"] for a in rec["attempts"]], [first])
        self.assertEqual(rec["chosen"], first)
        self.assertEqual(rec["createdAt"], created)

    def test_resubmit_other_type_rejected(self):
        self.fixed_voice()
        err = self.code(orders.submit, self.p, self.line(key="narrator"))
        self.assertEqual(err.code, "order.type_changed")
        self.assertEqual((err.params["type"], err.params["new"]), ("voice", "line"))

    def test_invalid_order_has_reasons(self):
        bad = self.voice()
        del bad["testText"]
        err = self.code(orders.submit, self.p, bad)
        self.assertEqual(err.code, "order.invalid")
        self.assertIn("testText", err.message("en"))

    def test_voice_with_line_fields_rejected(self):
        err = self.code(orders.submit, self.p, self.voice(text="x"))
        self.assertEqual(err.code, "order.invalid")

    def test_key_limit(self):
        err = self.code(orders.submit, self.p, self.voice(key="a" * 101))
        self.assertEqual(err.code, "order.invalid")
        self.assertIn("100", err.message("en"))

    def test_unknown_project(self):
        self.assertEqual(self.code(orders.submit, "nope", self.voice()).code, "project.unknown")

    def test_unknown_order(self):
        self.assertEqual(self.code(orders.get, self.p, "ghost").code, "order.unknown")
        self.assertFalse((self.tmp / "data/projects/world/orders/ghost").exists())

    def test_corrupt_order(self):
        orders.submit(self.p, self.voice())
        (self.tmp / "data/projects/world/orders/narrator/@/order.json").write_text("{not json")
        self.assertEqual(self.code(orders.get, self.p, "narrator").code, "order.corrupt")


class SampleTests(Base):
    def code(self, order):
        with self.assertRaises(GvoiceError) as cm:
            orders.submit(self.p, order)
        return cm.exception.code

    def test_submit_stores_the_sample_and_one_take(self):
        wav = make_wav(self.tmp / "s.wav", ms=750, value=100)
        record = orders.submit(self.p, self.sample_order(audio=wav))
        self.assertEqual(record["warnings"], [])
        self.assertNotIn("designSheet", record)
        self.assertNotIn("testText", record)
        digest = hashlib.sha256(Path(wav).read_bytes()).hexdigest()
        self.assertEqual(record["sample"], {"source": "own recording", "license": "CC0-1.0",
                                            "text": "Amanece en la Hondonada.", "sha256": digest})
        take, = record["attempts"]
        self.assertEqual((take["id"], take["source"], take["text"], take["locale"], take["audioMs"], take["seed"]),
                         (1, "sample", "Amanece en la Hondonada.", "es-ES", 750, None))
        self.assertEqual(take["prints"], {})
        self.assertNotIn("instruction", take)
        copied = orders.attempt_audio(self.p, "from-sample", take)
        self.assertEqual(copied.read_bytes(), Path(wav).read_bytes())
        self.assertNotIn(wav, json.dumps(orders.get(self.p, "from-sample")))  # the original path is not kept
        self.assertEqual([p.name for p in copied.parent.iterdir()], ["audio.wav"])  # no temporary left

    def test_same_audio_again_adds_no_take_and_another_one_does(self):
        orders.submit(self.p, self.sample_order())
        again = orders.submit(self.p, self.sample_order(sample=dict(self.sample_order()["sample"], license="MIT")))
        self.assertEqual(len(again["attempts"]), 1)
        self.assertEqual(again["sample"]["license"], "MIT")
        other = make_wav(self.tmp / "o.wav", ms=300, value=5)
        third = orders.submit(self.p, self.sample_order(audio=other))
        self.assertEqual([a["id"] for a in third["attempts"]], [1, 2])
        self.assertEqual(third["sample"]["sha256"], third["attempts"][1]["sha256"])
        self.assertEqual(len(orders.submit(self.p, self.sample_order(audio=other))["attempts"]), 2)

    def test_same_audio_with_another_transcript_or_locale_is_refused_and_changes_nothing(self):
        base = self.sample_order()
        orders.submit(self.p, base)
        before = orders.get(self.p, "from-sample")
        for changed in (self.sample_order(sample=dict(base["sample"], text="Otro texto.")),
                        self.sample_order(locale="es-419"),
                        self.sample_order(locale="es-419", sample=dict(base["sample"], text="Otro texto."))):
            self.assertEqual(self.code(changed), "order.sample_changed")
            self.assertEqual(orders.get(self.p, "from-sample"), before)

    def test_unreadable_and_not_wav_have_their_own_codes(self):
        self.assertEqual(self.code(self.sample_order(audio=str(self.tmp / "missing.wav"))), "order.sample_unreadable")
        self.assertEqual(self.code(self.sample_order(audio=str(self.tmp))), "order.sample_unreadable")
        junk = self.tmp / "junk.wav"
        junk.write_bytes(b"this is not a wav file")
        self.assertEqual(self.code(self.sample_order(audio=str(junk))), "order.sample_not_wav")
        empty = make_wav(self.tmp / "empty.wav", ms=0)
        self.assertEqual(self.code(self.sample_order(audio=empty)), "order.sample_empty")
        self.assertEqual(orders.list_orders(self.p), [])  # nothing was stored

    def test_oversized_sample_is_refused(self):
        with mock.patch.object(orders, "SAMPLE_MAX_MB", 0):
            self.assertEqual(self.code(self.sample_order()), "order.sample_too_big")

    def test_schema_rules(self):
        def codes(order):
            with self.assertRaises(GvoiceError) as cm:
                orders.submit(self.p, order)
            self.assertEqual(cm.exception.code, "order.invalid")
            return {(e.path, e.code) for e in cm.exception.errors}
        no_locale = self.sample_order()
        del no_locale["locale"]
        self.assertIn(("", "required"), codes(no_locale))
        both = self.sample_order(designSheet=VOICE["designSheet"], testText="x")
        self.assertTrue(codes(both))
        self.assertIn(("/testText", "false"), codes(self.sample_order(testText="x")))
        self.assertIn(("/seed", "false"), codes(self.sample_order(seed=1)))
        design_and_sample = self.voice(sample=self.sample_order()["sample"])
        self.assertIn(("/designSheet", "false"), codes(design_and_sample))
        self.assertIn(("/sample", "false"), codes(self.line(sample=self.sample_order()["sample"])))
        missing = self.sample_order()
        del missing["sample"]["license"]
        self.assertIn(("/sample", "required"), codes(missing))
        neither = {"type": "voice", "key": "v"}
        self.assertTrue(codes(neither))

    def test_origin_cannot_change(self):
        orders.submit(self.p, self.voice(key="v"))
        self.assertEqual(self.code(self.sample_order(key="v")), "order.origin_changed")
        orders.submit(self.p, self.sample_order(key="s"))
        self.assertEqual(self.code(self.voice(key="s")), "order.origin_changed")

    def test_origin_changed_message_is_translated_in_both_languages(self):
        orders.submit(self.p, self.voice(key="v"))
        with self.assertRaises(GvoiceError) as cm:
            orders.submit(self.p, self.sample_order(key="v"))
        self.assertEqual((cm.exception.params["was"], cm.exception.params["new"]), ("sheet", "sample"))
        self.assertEqual(cm.exception.message("en"), 'order "v" was made from a design sheet and cannot change to an audio sample')
        self.assertEqual(cm.exception.message("es"), "el pedido «v» sale de una ficha de diseño y no puede pasar a una muestra de audio")

    def test_attempt_specs_refused(self):
        orders.submit(self.p, self.sample_order())
        with self.assertRaises(GvoiceError) as cm:
            orders.attempt_specs(self.p, "from-sample")
        self.assertEqual(cm.exception.code, "order.sample_no_takes")

    def test_choosing_the_take_fixes_the_voice_and_a_new_sample_makes_lines_stale(self):
        orders.submit(self.p, self.sample_order(key="narrator"))
        orders.choose(self.p, "narrator", 1)
        self.assertEqual(orders.reference(self.p, "narrator"), 1)
        orders.submit(self.p, self.line())
        spec, = orders.attempt_specs(self.p, "narrator/intro-01")
        self.assertEqual((spec["voice"], spec["reference"]), ("narrator", 1))
        spec["result"] = engine.EngineResult(duration_ms=5, engine_version="fake-1", audio_ms=900)
        spec["locale"] = "es-ES"
        attempt = orders.add_attempt(self.p, "narrator/intro-01", spec)
        orders.choose(self.p, "narrator/intro-01", attempt)
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))
        orders.submit(self.p, self.sample_order(key="narrator", audio=make_wav(self.tmp / "n.wav", ms=200, value=9)))
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))  # a new take alone changes nothing
        orders.choose(self.p, "narrator", 2)
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), ["narrator/intro-01"])

    def test_is_sample(self):
        self.assertTrue(orders.is_sample(orders.submit(self.p, self.sample_order())))
        self.assertFalse(orders.is_sample(orders.submit(self.p, self.voice())))


class LineRuleTests(Base):
    def test_line_needs_voice_order(self):
        err = self.code(orders.submit, self.p, self.line())
        self.assertEqual(err.code, "order.voice_unknown")
        self.assertIn("narrator", err.message("es"))

    def test_voice_must_be_a_voice_order(self):
        self.fixed_voice()
        orders.submit(self.p, self.line())
        err = self.code(orders.submit, self.p, self.line(key="x", voice="narrator/intro-01"))
        self.assertEqual(err.code, "order.voice_unknown")

    def test_line_without_fixed_voice_rejected_with_reason(self):
        orders.submit(self.p, self.voice())
        self.take()  # a take, but none chosen
        err = self.code(orders.submit, self.p, self.line())
        self.assertEqual(err.code, "order.voice_not_fixed")
        self.assertIn("narrator", err.message("en"))
        self.assertNotEqual(err.message("en"), err.message("es"))
        self.assertEqual(orders.list_orders(self.p, type="line"), [])

    def test_line_after_voice_unfixed_by_undo_rejected(self):
        first = self.fixed_voice()
        orders.undo(self.p, "narrator")
        self.assertEqual(self.code(orders.submit, self.p, self.line()).code, "order.voice_not_fixed")
        self.assertEqual(first, 1)

    def test_line_ok_and_resubmit(self):
        self.fixed_voice()
        rec = orders.submit(self.p, self.line())
        self.assertEqual((rec["type"], rec["voice"], rec["text"]), ("line", "narrator", LINE["text"]))
        made = self.made_line()
        rec = orders.submit(self.p, self.line(text="Changed."))
        self.assertEqual(rec["text"], "Changed.")
        self.assertEqual([a["id"] for a in rec["attempts"]], [made])

    def test_line_key_may_be_nested_under_voice_key(self):
        self.fixed_voice()
        orders.submit(self.p, self.line())
        self.assertEqual([r["key"] for r in orders.list_orders(self.p)], ["narrator", "narrator/intro-01"])

    def test_line_attempt_specs_carry_reference(self):
        first = self.fixed_voice()
        orders.submit(self.p, self.line())
        specs = orders.attempt_specs(self.p, "narrator/intro-01", 2)
        self.assertEqual([s["reference"] for s in specs], [first, first])
        self.assertEqual(specs[0]["text"], LINE["text"])
        self.assertEqual([s["seed"] for s in specs], [7, 8])

    def test_attempt_specs_need_fixed_voice(self):
        self.fixed_voice()
        orders.submit(self.p, self.line())
        orders.undo(self.p, "narrator")
        self.assertEqual(self.code(orders.attempt_specs, self.p, "narrator/intro-01").code, "order.voice_not_fixed")

    def test_add_attempt_reference_must_exist(self):
        self.fixed_voice()
        orders.submit(self.p, self.line())
        spec = dict(orders.attempt_specs(self.p, "narrator/intro-01")[0], reference=99)
        self.assertEqual(self.code(orders.add_attempt, self.p, "narrator/intro-01", spec).code,
                         "order.reference_unknown")


class SpecTests(Base):
    def test_voice_specs(self):
        orders.submit(self.p, self.voice())
        specs = orders.attempt_specs(self.p, "narrator", 3)
        self.assertEqual([s["seed"] for s in specs], [1234, 1235, 1236])
        self.assertTrue(specs[0]["instruction"].startswith("Gender: male. Age: middle-aged adult."))
        self.assertEqual(specs[0]["text"], VOICE["testText"])

    def test_seed_override_and_random(self):
        orders.submit(self.p, self.voice())
        self.assertEqual(orders.attempt_specs(self.p, "narrator", seed=5)[0]["seed"], 5)
        order = self.voice()
        del order["seed"]
        orders.submit(self.p, order)
        seeds = {s["seed"] for s in orders.attempt_specs(self.p, "narrator", 20)}
        self.assertGreater(len(seeds), 1)
        self.assertTrue(all(0 <= s < 2 ** 32 for s in seeds))

    def test_seed_range_and_count(self):
        orders.submit(self.p, self.voice(seed=2 ** 32 - 1))
        self.assertEqual(self.code(orders.attempt_specs, self.p, "narrator", 2).code, "order.seed_range")
        self.assertEqual(self.code(orders.attempt_specs, self.p, "narrator", 0).code, "order.count_invalid")
        self.assertEqual(self.code(orders.attempt_specs, self.p, "narrator", 51).code, "order.count_invalid")
        self.assertEqual(self.code(orders.attempt_specs, self.p, "narrator", seed=-1).code, "order.invalid")


class AttemptTests(Base):
    def test_add_attempt_stores_take_and_d16_metadata(self):
        orders.submit(self.p, self.voice())
        n = self.take(device="Vulkan0", seed=1234, engine_commit="abc", model="0.6b-base")
        att = orders.get(self.p, "narrator")["attempts"][0]
        self.assertEqual(n, 1)
        self.assertEqual((att["state"], att["seed"], att["note"]), ("new", 1234, ""))
        self.assertEqual((att["device"], att["engineVersion"], att["engineCommit"], att["model"]),
                         ("Vulkan0", "fake-1", "abc", "0.6b-base"))
        self.assertEqual((att["durationMs"], att["audioMs"]), (5, 900))
        self.assertTrue(att["instruction"].startswith("Gender: male."))
        self.assertEqual(att["audio"], "attempts/1/audio.wav")
        self.assertEqual(orders.attempt_audio(self.p, "narrator", att),
                         self.tmp / "data/projects/world/orders/narrator/@/attempts/1/audio.wav")

    def test_ids_sequential_and_entry_idempotent(self):
        orders.submit(self.p, self.voice())
        spec = orders.attempt_specs(self.p, "narrator")[0]
        a = orders.add_attempt(self.p, "narrator", spec, entry_id=7)
        b = orders.add_attempt(self.p, "narrator", spec, entry_id=7)
        c = orders.add_attempt(self.p, "narrator", spec, entry_id=8)
        self.assertEqual((a, b, c), (1, 1, 2))
        att = orders.attempt_for_entry(self.p, "narrator", 8)
        self.assertEqual((att["id"], att["audio"]), (2, "attempts/q8/audio.wav"))
        self.assertIsNone(orders.attempt_for_entry(self.p, "narrator", 99))
        self.assertTrue(str(orders.pending_audio_path(self.p, "narrator", 8)).endswith("attempts/q8/.pending.wav"))

    def test_bad_specs(self):
        orders.submit(self.p, self.voice())
        err = self.code(orders.add_attempt, self.p, "narrator", {"seed": 1, "text": "x"})
        self.assertEqual((err.code, err.params["missing"]), ("order.spec_invalid", "instruction"))
        spec = orders.attempt_specs(self.p, "narrator")[0]
        self.assertEqual(self.code(orders.add_attempt, self.p, "narrator", spec, entry_id=0).code,
                         "order.spec_invalid")
        self.assertEqual(self.code(orders.add_attempt, self.p, "narrator", dict(spec, seed=-3)).code,
                         "order.invalid")

    def test_states(self):
        orders.submit(self.p, self.voice())
        n = self.take()
        self.assertEqual(orders.mark(self.p, "narrator", n, "candidate")["state"], "candidate")
        self.assertEqual(orders.mark(self.p, "narrator", n, "discarded")["state"], "discarded")
        err = self.code(orders.mark, self.p, "narrator", n, "bogus")
        self.assertEqual((err.code, err.params["state"]), ("order.state_invalid", "bogus"))
        self.assertEqual(self.code(orders.mark, self.p, "narrator", 9, "new").code, "order.attempt_unknown")
        self.assertEqual(self.code(orders.mark, self.p, "narrator", True, "new").code, "order.attempt_unknown")

    def test_chosen_cannot_be_discarded(self):
        orders.submit(self.p, self.voice())
        n = self.take()
        orders.choose(self.p, "narrator", n)
        self.assertEqual(self.code(orders.mark, self.p, "narrator", n, "discarded").code, "order.discard_chosen")
        self.assertEqual(orders.get(self.p, "narrator")["attempts"][0]["state"], "new")

    def test_discarded_cannot_be_chosen(self):
        orders.submit(self.p, self.voice())
        n = self.take()
        orders.mark(self.p, "narrator", n, "discarded")
        self.assertEqual(self.code(orders.choose, self.p, "narrator", n).code, "order.choose_discarded")

    def test_attempt_without_audio_cannot_be_chosen(self):
        orders.submit(self.p, self.voice())
        n = orders.add_attempt(self.p, "narrator", orders.attempt_specs(self.p, "narrator")[0])
        self.assertEqual(self.code(orders.choose, self.p, "narrator", n).code, "order.choose_no_audio")

    def test_note(self):
        orders.submit(self.p, self.voice())
        n = self.take()
        self.assertEqual(orders.note(self.p, "narrator", n, "too nasal")["note"], "too nasal")
        self.assertEqual(orders.note(self.p, "narrator", n, "")["note"], "")
        self.assertEqual(self.code(orders.note, self.p, "narrator", n, 5).code, "order.note_invalid")

    def test_list_filters(self):
        self.fixed_voice()
        orders.submit(self.p, self.line())
        orders.submit(self.p, self.voice(key="orc"))
        self.assertEqual([r["key"] for r in orders.list_orders(self.p)], ["narrator", "narrator/intro-01", "orc"])
        self.assertEqual([r["key"] for r in orders.list_orders(self.p, type="voice")], ["narrator", "orc"])
        self.assertEqual([r["key"] for r in orders.list_orders(self.p, type="voice", chosen=False)], ["orc"])
        self.assertEqual([r["key"] for r in orders.list_orders(self.p, chosen=True)], ["narrator"])
        self.assertEqual(self.code(orders.list_orders, self.p, type="sound").code, "order.type_invalid")


class ChooseStackTests(Base):
    def setUp(self):
        super().setUp()
        orders.submit(self.p, self.voice())
        self.a, self.b, self.c = self.take(seed=1), self.take(seed=2), self.take(seed=3)

    def chosen(self):
        rec = orders.get(self.p, "narrator")
        return rec["chosen"], rec["chosenHistory"]

    def test_stack(self):
        self.assertEqual(orders.choose(self.p, "narrator", self.a), {"old": None, "new": self.a})
        self.assertEqual(orders.choose(self.p, "narrator", self.b), {"old": self.a, "new": self.b})
        self.assertEqual(orders.choose(self.p, "narrator", self.c), {"old": self.b, "new": self.c})
        self.assertEqual(self.chosen(), (self.c, [None, self.a, self.b]))
        self.assertEqual(orders.undo(self.p, "narrator"), {"old": self.c, "new": self.b})
        self.assertEqual(orders.undo(self.p, "narrator"), {"old": self.b, "new": self.a})
        self.assertEqual(orders.undo(self.p, "narrator"), {"old": self.a, "new": None})
        self.assertEqual(self.chosen(), (None, []))
        err = self.code(orders.undo, self.p, "narrator")
        self.assertEqual(err.code, "order.history_empty")

    def test_choosing_the_chosen_pushes_nothing(self):
        orders.choose(self.p, "narrator", self.a)
        self.assertEqual(orders.choose(self.p, "narrator", self.a), {"old": self.a, "new": self.a})
        self.assertEqual(self.chosen(), (self.a, [None]))

    def test_undo_to_discarded_refused_and_keeps_stack(self):
        orders.choose(self.p, "narrator", self.a)
        orders.choose(self.p, "narrator", self.b)
        orders.mark(self.p, "narrator", self.a, "discarded")
        self.assertEqual(self.code(orders.undo, self.p, "narrator").code, "order.undo_discarded")
        self.assertEqual(self.chosen(), (self.b, [None, self.a]))

    def test_unknown_attempt_does_not_change_stack(self):
        orders.choose(self.p, "narrator", self.a)
        self.assertEqual(self.code(orders.choose, self.p, "narrator", 42).code, "order.attempt_unknown")
        self.assertEqual(self.chosen(), (self.a, [None]))


class PrintTests(Base):
    def test_missing_prints_per_model(self):
        orders.submit(self.p, self.voice())
        n = self.take()
        self.assertEqual(orders.missing_prints(self.p, "narrator", n), ["0.6b-base", "1.7b-base"])
        att = orders.get(self.p, "narrator")["attempts"][0]
        spk, rvq = orders.print_paths(self.p, "narrator", att, "0.6b-base")
        self.assertEqual(spk, self.tmp / "data/projects/world/orders/narrator/@/attempts/1/prints/0.6b-base.spk")
        self.assertEqual(rvq.name, "0.6b-base.rvq")
        spk.parent.mkdir(parents=True)
        spk.write_bytes(b"x")  # only one of the two files: still missing
        self.assertEqual(orders.missing_prints(self.p, "narrator", n), ["0.6b-base", "1.7b-base"])
        rvq.write_bytes(b"x")
        self.assertEqual(orders.missing_prints(self.p, "narrator", n), ["1.7b-base"])
        for ext in ("spk", "rvq"):
            (spk.parent / ("1.7b-base." + ext)).write_bytes(b"x")
        self.assertEqual(orders.missing_prints(self.p, "narrator", n), [])

    def test_uses_the_project_print_models(self):
        cfg = json.loads((self.tmp / "world" / projects.CONFIG_FILE).read_text())
        cfg["printModels"] = ["1.7b-base"]
        (self.tmp / "world" / projects.CONFIG_FILE).write_text(json.dumps(cfg))
        orders.submit(self.p, self.voice())
        self.assertEqual(orders.missing_prints(self.p, "narrator", self.take()), ["1.7b-base"])

    def test_missing_prints_only_for_voice(self):
        self.fixed_voice()
        orders.submit(self.p, self.line())
        n = self.made_line()
        err = self.code(orders.missing_prints, self.p, "narrator/intro-01", n)
        self.assertEqual((err.code, err.params["expected"]), ("order.wrong_type", "voice"))

    def test_set_prints_records_metadata(self):
        orders.submit(self.p, self.voice())
        n = self.take()
        res = engine.EngineResult(duration_ms=9, engine_version="fake-1", device="cpu", engine_commit="c1")
        att = orders.set_prints(self.p, "narrator", n, "1.7b-base", res)
        meta = att["prints"]["1.7b-base"]
        self.assertEqual((meta["device"], meta["engineVersion"], meta["engineCommit"], meta["durationMs"]),
                         ("cpu", "fake-1", "c1", 9))
        self.assertEqual(list(orders.get(self.p, "narrator")["attempts"][0]["prints"]), ["1.7b-base"])

    def test_bad_model_and_traversal(self):
        orders.submit(self.p, self.voice())
        n = self.take()
        err = self.code(orders.set_prints, self.p, "narrator", n, "../x")
        self.assertEqual(err.code, "order.print_model")
        att = orders.get(self.p, "narrator")["attempts"][0]
        self.assertEqual(self.code(orders.print_paths, self.p, "narrator", att, "9b").code, "order.print_model")

    def test_undo_keeps_prints_of_the_previous_reference(self):
        """Undo goes back to a reference whose prints are still there: nothing to redo."""
        orders.submit(self.p, self.voice())
        a, b = self.take(seed=1), self.take(seed=2)
        orders.choose(self.p, "narrator", a)
        att = orders.get(self.p, "narrator")["attempts"][0]
        for m in ("0.6b-base", "1.7b-base"):
            for path in orders.print_paths(self.p, "narrator", att, m):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"x")
        orders.choose(self.p, "narrator", b)
        self.assertEqual(orders.missing_prints(self.p, "narrator", b), ["0.6b-base", "1.7b-base"])
        orders.undo(self.p, "narrator")
        self.assertEqual(orders.missing_prints(self.p, "narrator", a), [])


class ClonedVoiceResubmitTests(Base):
    def put(self, name, data):
        path = self.tmp / "world" / name
        path.write_bytes(data)
        return name

    def printed(self, model="0.6b-base", data=b"FAKE-SPK\nabc\n", name="lectora.spk"):
        return orders.submit(self.p, with_locale(self.p, {"key": "narrator", "type": "voice",
                                                          "print": {"spk": self.put(name, data), "model": model}}))

    def clip(self, text):
        with wave.open(str(self.tmp / "world" / "voz.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\x10\x00" * 8000 * 4)
        order = {"key": "narrator", "type": "voice", "clip": {"audio": "voz.wav", "text": text}}
        return orders.submit(self.p, with_locale(self.p, order))

    def test_a_print_take_can_be_chosen_again(self):
        self.printed()
        orders.undo(self.p, "narrator")
        self.assertEqual(orders.choose(self.p, "narrator", 1), {"old": None, "new": 1})

    def test_corrected_clip_text_reaches_the_take_and_drops_its_prints(self):
        self.clip("Ola a todos.")
        att = orders.get(self.p, "narrator")["attempts"][0]
        for model in ("0.6b-base", "1.7b-base"):
            for path in orders.print_paths(self.p, "narrator", att, model):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"x")
            orders.set_prints(self.p, "narrator", 1, model)
        self.clip("Ola a todos.")  # the same text: the prints stay
        self.assertEqual(orders.missing_prints(self.p, "narrator", 1), [])
        record = self.clip("Hola a todos.")
        take, = record["attempts"]
        self.assertEqual((take["text"], take["prints"]), ("Hola a todos.", {}))
        self.assertEqual(orders.get(self.p, "narrator")["attempts"][0]["text"], "Hola a todos.")
        self.assertEqual(orders.missing_prints(self.p, "narrator", 1), ["0.6b-base", "1.7b-base"])

    def test_the_same_print_for_another_model_is_a_new_chosen_take(self):
        self.printed()
        record = self.printed(model="1.7b-base")
        self.assertEqual((len(record["attempts"]), record["chosen"], list(record["attempts"][1]["prints"])),
                         (2, 2, ["1.7b-base"]))
        spk, _rvq = orders.print_paths(self.p, "narrator", record["attempts"][1], "1.7b-base")
        self.assertTrue(spk.is_file())
        self.assertEqual(len(self.printed(model="1.7b-base")["attempts"]), 2)  # the same print and model: nothing new


class PrintReimportTests(Base):
    def printed(self, model):
        (self.tmp / "world" / "lectora.spk").write_bytes(b"FAKE-SPK\nabc\n")
        order = {"key": "narrator", "type": "voice", "print": {"spk": "lectora.spk", "model": model}}
        return orders.submit(self.p, with_locale(self.p, order))

    def test_reimporting_an_earlier_print_chooses_its_take(self):
        self.printed("0.6b-base")
        self.printed("1.7b-base")
        record = self.printed("0.6b-base")
        self.assertEqual((len(record["attempts"]), record["chosen"], record["chosenHistory"]), (2, 1, [None, 1, 2]))
        self.assertEqual(orders.undo(self.p, "narrator"), {"old": 1, "new": 2})

    def test_reimporting_a_discarded_print_is_refused_and_stores_nothing(self):
        self.printed("0.6b-base")
        self.printed("1.7b-base")
        orders.mark(self.p, "narrator", 1, "discarded")
        before = orders.get(self.p, "narrator")
        self.assertEqual(self.code(self.printed, "0.6b-base").code, "order.choose_discarded")
        self.assertEqual(orders.get(self.p, "narrator"), before)


class StaleTests(Base):
    def setUp(self):
        super().setUp()
        self.ref1 = self.fixed_voice()
        orders.submit(self.p, self.line())
        orders.submit(self.p, self.line(key="narrator/intro-02", text="Second."))
        orders.submit(self.p, self.line(key="narrator/intro-03", text="Third."))

    def test_not_stale_while_reference_is_the_same(self):
        n = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n)
        self.assertEqual(orders.get(self.p, "narrator/intro-01")["attempts"][0]["reference"], self.ref1)
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), [])

    def test_no_chosen_is_not_stale(self):
        self.made_line()
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))

    def test_stale_after_voice_reference_changes(self):
        n1 = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n1)
        n2 = self.made_line("narrator/intro-02")
        orders.choose(self.p, "narrator/intro-02", n2)
        self.made_line("narrator/intro-03")  # made, never chosen
        new_ref = self.take(seed=9)
        orders.choose(self.p, "narrator", new_ref)
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), ["narrator/intro-01", "narrator/intro-02"])
        # the stored line is untouched: it is computed, not saved
        self.assertNotIn("stale", orders.get(self.p, "narrator/intro-01"))
        # a new attempt made with the new reference, once chosen, is current
        fresh = self.made_line()
        self.assertEqual(orders.get(self.p, "narrator/intro-01")["attempts"][1]["reference"], new_ref)
        orders.choose(self.p, "narrator/intro-01", fresh)
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), ["narrator/intro-02"])

    def test_back_to_old_reference_by_undo_is_current_again(self):
        n1 = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n1)
        orders.choose(self.p, "narrator", self.take(seed=9))
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        orders.undo(self.p, "narrator")
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))

    def test_voice_chosen_pointing_to_a_missing_attempt_makes_lines_stale_without_error(self):
        n1 = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n1)
        orders._modify(self.p, "narrator", lambda rec: rec.update(chosen=999))
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), ["narrator/intro-01"])

    def test_voice_unfixed_makes_chosen_lines_stale(self):
        n1 = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n1)
        orders.undo(self.p, "narrator")
        self.assertIsNone(orders.reference(self.p, "narrator"))
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))

    def test_other_voices_lines_are_not_listed(self):
        orders.submit(self.p, self.voice(key="orc"))
        orc = self.take("orc", seed=4)
        orders.choose(self.p, "orc", orc)
        orders.submit(self.p, self.line(key="orc/grunt", voice="orc", text="Grr."))
        spec = orders.attempt_specs(self.p, "orc/grunt")[0]
        spec["result"] = {"audio_ms": 100}
        spec["locale"] = "en-US"
        orders.choose(self.p, "orc/grunt", orders.add_attempt(self.p, "orc/grunt", spec))
        orders.choose(self.p, "narrator", self.take(seed=9))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), [])
        self.assertEqual(orders.stale_lines(self.p, "orc"), [])

    def test_is_stale_only_for_lines(self):
        err = self.code(orders.is_stale, self.p, "narrator")
        self.assertEqual((err.code, err.params["expected"]), ("order.wrong_type", "line"))
        self.assertEqual(self.code(orders.reference, self.p, "narrator/intro-01").code, "order.voice_unknown")

    def test_voice_locale_change_with_the_same_take_leaves_lines_current(self):
        # lines are spoken with the locale of their reference take: regenerating them would give the same, so
        # marking them stale would leave them stale forever (they stay current until another take is chosen)
        n = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n)
        orders.submit(self.p, self.voice(locale="es-ES"))  # same reference take, another language
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), [])

    def test_line_take_in_another_locale_than_its_reference_is_stale(self):
        n = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n)
        orders._modify(self.p, "narrator/intro-01",  # e.g. a take edited by hand or from another version
                       lambda o: o["attempts"][0].__setitem__("locale", "es-419"))
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), ["narrator/intro-01"])

    def test_old_take_without_locale_matches_a_voice_without_it(self):
        def drop(record):  # as stored before a designed voice needed a locale
            for each in [record] + record["attempts"]:
                each.pop("locale", None)
        orders._modify(self.p, "narrator", drop)
        n = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n)
        self.assertNotIn("locale", orders.get(self.p, "narrator/intro-01")["attempts"][0])
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))

    def test_resubmitted_with_another_voice_is_stale_even_with_the_same_take_id(self):
        n1 = self.made_line()
        orders.choose(self.p, "narrator/intro-01", n1)
        orders.submit(self.p, self.voice(key="orc"))
        orc_take = self.take("orc", seed=4)
        self.assertEqual(orc_take, self.ref1)  # same take id, other voice
        orders.choose(self.p, "orc", orc_take)
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))
        orders.submit(self.p, self.line(voice="orc"))
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "orc"), ["narrator/intro-01"])
        self.assertEqual(orders.stale_lines(self.p, "narrator"), [])
        self.assertEqual(orders.get(self.p, "narrator/intro-01")["attempts"][0]["voice"], "narrator")

    def test_attempt_reference_is_checked_against_the_specs_voice(self):
        orders.submit(self.p, self.voice(key="orc"))
        orc_take = self.take("orc", seed=4)
        orders.choose(self.p, "orc", orc_take)
        self.take("orc", seed=5)  # take 2 exists only in orc
        orders.submit(self.p, self.line(voice="orc"))
        spec = {"seed": 1, "text": "x", "voice": "narrator", "reference": 2}
        err = self.code(orders.add_attempt, self.p, "narrator/intro-01", spec)
        self.assertEqual((err.code, err.params["voice"]), ("order.reference_unknown", "narrator"))
        spec["reference"] = self.ref1
        attempt_id = orders.add_attempt(self.p, "narrator/intro-01", spec)
        self.assertEqual(orders.get(self.p, "narrator/intro-01")["attempts"][attempt_id - 1]["voice"], "narrator")

    def test_attempt_specs_of_a_line_carry_its_voice(self):
        spec, = orders.attempt_specs(self.p, "narrator/intro-01")
        self.assertEqual((spec["voice"], spec["reference"]), ("narrator", self.ref1))


class ClipTests(Base):
    def wav(self, name="clip.wav", seconds=5.0, tone=100):
        path = self.tmp / "world" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(bytes([tone % 256, 0]) * int(8000 * seconds))
        return name

    def clip_order(self, audio="clip.wav", **changes):
        order = {"key": "narrator", "type": "voice", "clip": {"audio": audio, "text": "Hola a todos."}}
        order.update(changes)
        return with_locale(self.p, order)

    def test_say_and_split_are_for_lines_and_a_resubmit_clears_them(self):
        self.fixed_voice()
        record = orders.submit(self.p, self.line(say="Doctor", split=True))
        self.assertEqual((record["say"], record["split"]), ("Doctor", True))
        spec, = orders.attempt_specs(self.p, "narrator/intro-01", seed=1)
        self.assertEqual((spec["said"], spec["split"]), ("Doctor", True))
        record = orders.submit(self.p, self.line())
        self.assertNotIn("say", record)
        self.assertNotIn("split", record)
        with self.assertRaises(GvoiceError) as ctx:
            orders.submit(self.p, self.voice(key="other", say="x"))
        self.assertEqual(ctx.exception.code, "order.invalid")

    def test_clip_makes_take_one(self):
        rec = orders.submit(self.p, self.clip_order(self.wav(), locale="es-ES"))
        self.assertNotIn("designSheet", rec)
        self.assertEqual(len(rec["attempts"]), 1)
        take = rec["attempts"][0]
        self.assertEqual((take["id"], take["origin"], take["state"], take["seed"], take["audioMs"], take["text"]),
                         (1, "clip", "new", None, 5000, "Hola a todos."))
        self.assertEqual((take["locale"], take["prints"], take["note"]), ("es-ES", {}, ""))
        self.assertEqual(len(take["sourceSha256"]), 64)
        self.assertEqual(orders.attempt_audio(self.p, "narrator", take).read_bytes(),
                         (self.tmp / "world" / "clip.wav").read_bytes())
        self.assertEqual(orders.choose(self.p, "narrator", 1), {"old": None, "new": 1})
        self.assertEqual(orders.missing_prints(self.p, "narrator", 1),
                         projects.get(self.p)["config"]["printModels"])
        self.assertEqual(orders.get(self.p, "narrator")["chosen"], 1)
        self.assertEqual(len(orders.list_orders(self.p, type="voice")), 1)

    def test_same_clip_adds_nothing_other_clip_adds_take(self):
        orders.submit(self.p, self.clip_order(self.wav()))
        self.assertEqual(len(orders.submit(self.p, self.clip_order("clip.wav"))["attempts"]), 1)
        rec = orders.submit(self.p, self.clip_order(self.wav("otro.wav", tone=7)))
        self.assertEqual([(a["id"], a["origin"]) for a in rec["attempts"]], [(1, "clip"), (2, "clip")])
        rec = orders.submit(self.p, self.clip_order("clip.wav"))  # back to the first: still no new take
        self.assertEqual(len(rec["attempts"]), 2)

    def test_duration_bounds(self):
        for seconds in (3, 30):
            orders.submit(self.p, self.clip_order(self.wav("%d.wav" % seconds, seconds=seconds), key="v%d" % seconds))
        for seconds in (2, 31):
            err = self.code(orders.submit, self.p, self.clip_order(self.wav("%d.wav" % seconds, seconds=seconds)))
            self.assertEqual(err.code, "order.clip_duration")
            self.assertEqual((err.params["min"], err.params["max"], err.params["seconds"]),
                             (3, 30, "%d.0" % seconds))
        self.assertEqual(orders.list_orders(self.p, chosen=False)[0]["key"], "v3")

    def test_bad_paths_and_files(self):
        self.assertEqual(self.code(orders.submit, self.p, self.clip_order("nope.wav")).code, "order.clip_missing")
        (self.tmp / "world" / "x.wav").write_bytes(b"not a wav at all")
        self.assertEqual(self.code(orders.submit, self.p, self.clip_order("x.wav")).code, "order.clip_not_wav")
        (self.tmp / "outside.wav").write_bytes(b"x")
        err = self.code(orders.submit, self.p, self.clip_order("../outside.wav"))
        self.assertTrue(err.code.startswith("path."), err.code)
        self.assertEqual(self.code(orders.get, self.p, "narrator").code, "order.unknown")

    def test_schema_rules(self):
        both = self.clip_order(designSheet=self.voice()["designSheet"], testText="hola")
        self.assertEqual(self.code(orders.submit, self.p, both).code, "order.invalid")
        only_sheet = self.clip_order(designSheet=self.voice()["designSheet"])
        self.assertEqual(self.code(orders.submit, self.p, only_sheet).code, "order.invalid")
        line = self.line(clip={"audio": "a.wav", "text": "x"})
        self.assertEqual(self.code(orders.submit, self.p, line).code, "order.invalid")
        extra = self.clip_order()
        extra["clip"]["other"] = 1
        self.assertEqual(self.code(orders.submit, self.p, extra).code, "order.invalid")
        long = self.clip_order()
        long["clip"]["text"] = "x" * 4001
        self.assertEqual(self.code(orders.submit, self.p, long).code, "order.invalid")
        neither = {"key": "narrator", "type": "voice"}
        self.assertTrue(schema.validate(neither, schema.load_schema("order")))
        ok = self.clip_order()
        ok["clip"]["source"] = "grabación de prueba"
        self.assertEqual(schema.validate(ok, schema.load_schema("order")), [])

    def test_kind_cannot_change(self):
        orders.submit(self.p, self.voice())
        err = self.code(orders.submit, self.p, self.clip_order(self.wav()))
        self.assertEqual(err.code, "order.clip_kind_changed")
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])
        orders.submit(self.p, self.clip_order(self.wav(), key="cloned"))
        again = self.voice(key="cloned")
        self.assertEqual(self.code(orders.submit, self.p, again).code, "order.clip_kind_changed")
        rec = orders.get(self.p, "cloned")
        self.assertIn("clip", rec)
        self.assertNotIn("designSheet", rec)

    def test_a_new_locale_reaches_the_take_of_the_same_clip(self):
        orders.submit(self.p, self.clip_order(self.wav(), locale="es-ES"))
        rec = orders.submit(self.p, self.clip_order(locale="es-419"))
        self.assertEqual([a["locale"] for a in rec["attempts"]], ["es-419"])
        self.assertEqual(orders.submit(self.p, self.clip_order())["attempts"][0]["locale"], "es-419")

    def test_clip_voice_has_no_design_takes(self):
        orders.submit(self.p, self.clip_order(self.wav()))
        self.assertEqual(self.code(orders.attempt_specs, self.p, "narrator").code, "order.clip_no_design")

    def test_design_take_has_origin_and_old_takes_read(self):
        orders.submit(self.p, self.voice())
        self.take()
        rec = orders.get(self.p, "narrator")
        self.assertEqual(rec["attempts"][0]["origin"], "design")
        del rec["attempts"][0]["origin"]  # data from before 0.3.0
        (self.tmp / "data" / "projects" / "world" / "orders" / "narrator" / "@" / "order.json").write_text(
            json.dumps(rec))
        orders.submit(self.p, self.voice(testText="Otra frase."))
        self.assertEqual(len(orders.get(self.p, "narrator")["attempts"]), 1)


class PrintOnlyTests(ClipTests):
    def spk(self, name="lectora.spk", data=b"FAKE-SPK\nabc\n"):
        path = self.tmp / "world" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return name

    def print_order(self, spk="lectora.spk", **changes):
        order = {"key": "lectora", "type": "voice", "print": {"spk": spk, "model": "0.6b-base"}}
        order.update(changes)
        return with_locale(self.p, order)

    def test_print_makes_take_one_chosen_without_audio(self):
        rec = orders.submit(self.p, self.print_order(self.spk(), locale="es-ES"))
        take, = rec["attempts"]
        self.assertEqual((take["id"], take["origin"], take["text"], rec["chosen"]), (1, "print", "", 1))
        self.assertNotIn("audio", take)
        self.assertNotIn("audioMs", take)
        self.assertEqual(take["prints"]["0.6b-base"]["spkOnly"], True)
        self.assertEqual(take["locale"], "es-ES")
        spk, rvq = orders.print_paths(self.p, "lectora", take, "0.6b-base")
        self.assertEqual(spk.read_bytes(), b"FAKE-SPK\nabc\n")
        self.assertFalse(rvq.exists())
        self.assertEqual(orders.missing_prints(self.p, "lectora", 1), [])  # nothing to extract: no audio
        self.assertEqual(self.code(orders.attempt_audio, self.p, "lectora", take).code, "worker.take_without_audio")
        self.assertEqual(self.code(orders.attempt_specs, self.p, "lectora").code, "order.clip_no_design")

    def test_same_print_adds_nothing_and_another_is_chosen(self):
        orders.submit(self.p, self.print_order(self.spk()))
        self.assertEqual(len(orders.submit(self.p, self.print_order("lectora.spk"))["attempts"]), 1)
        rec = orders.submit(self.p, self.print_order(self.spk("otra.spk", b"other")))
        self.assertEqual((len(rec["attempts"]), rec["chosen"], rec["chosenHistory"]), (2, 2, [None, 1]))

    def test_a_new_locale_reaches_the_take_of_the_same_print(self):
        orders.submit(self.p, self.print_order(self.spk()))
        rec = orders.submit(self.p, self.print_order("lectora.spk", locale="es-419"))
        self.assertEqual([a["locale"] for a in rec["attempts"]], ["es-419"])
        again = orders.submit(self.p, self.print_order("lectora.spk"))  # a resubmit without locale keeps it
        self.assertEqual(again["attempts"][0]["locale"], "es-419")

    def test_importing_the_same_print_again_restores_a_lost_file(self):
        take, = orders.submit(self.p, self.print_order(self.spk()))["attempts"]
        spk = orders.print_paths(self.p, "lectora", take, "0.6b-base")[0]
        spk.unlink()
        self.assertEqual(len(orders.submit(self.p, self.print_order("lectora.spk"))["attempts"]), 1)
        self.assertEqual(spk.read_bytes(), b"FAKE-SPK\nabc\n")

    def test_print_errors_and_class_is_kept(self):
        self.assertEqual(self.code(orders.submit, self.p, self.print_order("nope.spk")).code, "order.print_file_missing")
        self.assertEqual(self.code(orders.submit, self.p, self.print_order(self.spk("vacia.spk", b""))).code,
                         "order.print_file_missing")
        self.assertTrue(self.code(orders.submit, self.p, self.print_order("../fuera.spk")).code.startswith("path."))
        bad = self.print_order(self.spk(), clip={"audio": "x.wav", "text": "x"})
        self.assertEqual(self.code(orders.submit, self.p, bad).code, "order.invalid")
        orders.submit(self.p, self.print_order(self.spk()))
        err = self.code(orders.submit, self.p, self.clip_order(self.wav(), key="lectora"))
        self.assertEqual((err.code, err.params["type"]), ("order.clip_kind_changed", "print"))
        self.assertEqual(self.code(orders.submit, self.p, self.voice(key="lectora")).code, "order.clip_kind_changed")


class SchemaDataTests(Base):
    def test_limits_come_from_the_schema(self):
        import importlib
        from gvoice import schema
        common = schema.load_schema("common")["$defs"]
        self.assertEqual(orders.SEED_LIMIT, common["seed"]["maximum"] + 1)
        self.assertEqual(list(projects.DEFAULT_PRINT_MODELS), common["baseModel"]["enum"])
        # a changed schema changes the constants: they are read from it, not copied
        changed = schema.load_schema("common")
        changed["$defs"]["seed"]["maximum"] = 99
        changed["$defs"]["baseModel"]["enum"] = ["x-base"]
        self.addCleanup(importlib.reload, projects)
        self.addCleanup(importlib.reload, orders)
        with mock.patch.object(schema, "load_schema", return_value=changed):
            importlib.reload(orders)
            importlib.reload(projects)
            self.assertEqual(orders.SEED_LIMIT, 100)
            self.assertEqual(projects.DEFAULT_PRINT_MODELS, ("x-base",))

    def test_check_count(self):
        for bad in (0, 51, True, "2"):
            self.assertEqual(self.code(orders.check_count, bad).code, "order.count_invalid")
        err = self.code(orders.check_count, 2, orders.SEED_LIMIT - 1)
        self.assertEqual(err.code, "order.seed_range")
        orders.check_count(1, orders.SEED_LIMIT - 1)


if __name__ == "__main__":
    unittest.main()
