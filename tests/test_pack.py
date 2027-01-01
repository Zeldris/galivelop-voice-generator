"""The voice pack of a project (D13): ``pack export`` and ``pack check``."""
import contextlib
import io
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from gvoice import cli, models, orders, pack, schema
from gvoice.errors import GvoiceError
from tests.test_orders import Base, make_wav

MODELS = ("0.6b-base", "1.7b-base")


def snapshot(folder):
    folder = Path(folder)
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


class PackBase(Base):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "world"
        self.out = self.root / "uploads" / "voices"

    def audio(self, key, attempt_id):
        take = orders.get(self.p, key)["attempts"][attempt_id - 1]
        path = orders.attempt_audio(self.p, key, take)
        path.parent.mkdir(parents=True, exist_ok=True)
        make_wav(path, value=attempt_id)

    def prints(self, key, attempt_id, models=MODELS):
        take = orders.get(self.p, key)["attempts"][attempt_id - 1]
        for model in models:
            for path in orders.print_paths(self.p, key, take, model):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((model + path.suffix).encode())
            orders.set_prints(self.p, key, attempt_id, model, {"device": "Vulkan0"})

    def chosen_voice(self, key="narrator", models=MODELS, **changes):
        orders.submit(self.p, self.voice(key=key, locale="en-US", **changes))
        take = self.take(key, device="Vulkan0")
        self.audio(key, take)
        orders.choose(self.p, key, take)
        self.prints(key, take, models)
        return take

    def chosen_line(self, key="narrator/intro-01", **changes):
        orders.submit(self.p, self.line(key, **changes))
        take = self.made_line(key)
        self.audio(key, take)
        orders.choose(self.p, key, take)
        return take

    def chain(self, name="orc", steps=None):
        folder = self.root / "effects"
        folder.mkdir(exist_ok=True)
        steps = steps or [{"type": "gain", "gainDb": -2}]
        (folder / (name + ".json")).write_text(json.dumps({"name": name, "steps": steps}))

    def read(self, rel):
        return json.loads((self.out / rel).read_text(encoding="utf-8"))

    def codes(self, result):
        return [w["code"] for w in result["warnings"]]

    def refused(self, code):
        before = snapshot(self.root)
        error = self.code(pack.export, self.p)
        self.assertEqual(error.code, code, error.params)
        self.assertEqual(snapshot(self.root), before)
        return error


class ExportTests(PackBase):
    def test_voices_lines_and_effects_with_a_chosen_take_go_in(self):
        self.chain("orc", [{"type": "reverb", "impulse": "impulses/cave.wav"}])
        (self.root / "effects" / "impulses").mkdir()
        make_wav(self.root / "effects" / "impulses" / "cave.wav")
        self.chosen_voice("orc")
        self.chosen_voice()
        self.chosen_line()
        orders.submit(self.p, self.voice(key="unchosen"))
        result = pack.export(self.p)
        self.assertEqual((result["voices"], result["lines"], result["effects"], result["warnings"]),
                         (["narrator", "orc"], ["narrator/intro-01"], ["orc"], []))
        manifest = self.read("pack.json")
        self.assertEqual(schema.validate(manifest, schema.load_schema("pack")), [])
        self.assertEqual(manifest["files"], sorted(k for k, v in snapshot(self.out).items()
                                                   if v is not None and k != "pack.json"))
        self.assertEqual([m["id"] for m in manifest["models"]], list(MODELS))
        self.assertEqual(manifest["device"], "Vulkan0")
        self.assertEqual(manifest["lines"]["narrator/intro-01"]["voice"], "narrator")
        self.assertEqual(self.read("voices/orc/voice.json")["effects"], "orc")
        self.assertNotIn("effects", self.read("voices/narrator/voice.json"))
        self.assertTrue((self.out / "effects" / "impulses" / "cave.wav").is_file())
        source = orders.attempt_audio(self.p, "narrator/intro-01",
                                      orders.get(self.p, "narrator/intro-01")["attempts"][0])
        self.assertEqual((self.out / "lines/narrator/intro-01.wav").read_bytes(), source.read_bytes())  # dry
        self.assertEqual(pack.check(self.out), {"valid": True, "problems": []})

    def test_a_sample_voice_carries_its_source_and_licence(self):
        orders.submit(self.p, self.sample_order())
        orders.choose(self.p, "from-sample", 1)
        self.prints("from-sample", 1)
        pack.export(self.p)
        doc = self.read("voices/from-sample/voice.json")
        self.assertEqual((doc["source"], doc["license"]), ("own recording", "CC0-1.0"))
        self.assertNotIn("device", doc)

    def test_the_manifest_carries_the_sum_of_the_codec_of_the_catalog(self):
        self.chosen_voice()
        pack.export(self.p)
        codec = next(m for m in models.load(pack.ENGINE)["models"] if m["use"] == "codec")
        self.assertEqual(self.read("pack.json").get("codec"), {"id": codec["id"], "sha256": codec["sha256"]})

    def test_a_preset_chain_is_used_when_the_project_has_none(self):
        config = self.root / "galivelop-voices.json"
        data = json.loads(config.read_text())
        data["voices"]["orc"]["effects"] = "lectura"
        config.write_text(json.dumps(data))
        self.chosen_voice("orc")
        self.assertEqual(pack.export(self.p)["effects"], ["lectura"])

    def test_an_impulse_linked_out_of_the_chain_folder_is_refused_like_fx_does(self):
        self.chain("orc", [{"type": "reverb", "impulse": "cave.wav"}])
        make_wav(self.root / "outside.wav")  # inside the project, outside effects/
        (self.root / "effects" / "cave.wav").symlink_to(self.root / "outside.wav")
        self.chosen_voice("orc")
        with self.assertRaises(GvoiceError) as caught:
            pack.export(self.p)
        self.assertIn("path", caught.exception.code)

    def test_an_impulse_that_cannot_be_applied_is_not_exported(self):
        self.chain("orc", [{"type": "reverb", "impulse": "cave.wav"}])
        self.chosen_voice("orc")
        path = self.root / "effects" / "cave.wav"
        path.write_bytes(b"not a wav")
        self.refused("effects.impulse_unreadable")
        make_wav(path, ms=0)
        self.refused("effects.impulse_unreadable")
        make_wav(path, ms=31000, rate=8000)
        self.refused("effects.impulse_too_long")

    def test_an_impulse_written_with_dots_or_double_slashes_can_be_exported_twice(self):
        self.chain("orc", [{"type": "reverb", "impulse": "./cave.wav"},
                           {"type": "reverb", "impulse": "impulses//hall.wav"}])
        (self.root / "effects" / "impulses").mkdir()
        make_wav(self.root / "effects" / "cave.wav")
        make_wav(self.root / "effects" / "impulses" / "hall.wav")
        self.chosen_voice("orc")
        pack.export(self.p)
        self.assertEqual(pack.export(self.p)["warnings"], [])
        listed = self.read("pack.json")["files"]
        self.assertIn("effects/cave.wav", listed)
        self.assertIn("effects/impulses/hall.wav", listed)
        self.assertEqual(pack.check(self.out), {"valid": True, "problems": []})

    def test_a_line_on_another_device_leaves_the_pack_without_one(self):
        self.chosen_voice()
        orders.submit(self.p, self.line())
        spec = orders.attempt_specs(self.p, "narrator/intro-01", seed=3)[0]
        spec.update(result={"audio_ms": 500, "device": "cpu"}, locale="en-US")
        take = orders.add_attempt(self.p, "narrator/intro-01", spec)
        self.audio("narrator/intro-01", take)
        orders.choose(self.p, "narrator/intro-01", take)
        self.assertEqual(pack.export(self.p)["lines"], ["narrator/intro-01"])
        self.assertNotIn("device", self.read("pack.json"))

    def test_a_sheet_changed_after_the_chosen_take_is_not_said_to_be_its_sheet(self):
        self.chosen_voice()
        pack.export(self.p)
        self.assertIn("designSheet", self.read("voices/narrator/voice.json"))
        changed = self.voice(locale="en-US")
        changed["designSheet"] = dict(changed["designSheet"], gender="female")
        orders.submit(self.p, changed)
        result = pack.export(self.p)
        self.assertEqual(result["warnings"], [{"code": "pack.voice_sheet_changed", "params": {"voice": "narrator"}}])
        self.assertIn("narrator", pack.message(result["warnings"][0], "es"))
        doc = self.read("voices/narrator/voice.json")
        self.assertNotIn("designSheet", doc)
        self.assertEqual(doc["seed"], 1)
        self.assertEqual(pack.check(self.out), {"valid": True, "problems": []})

    def test_a_new_locale_alone_does_not_change_the_sheet_of_the_take(self):
        self.chosen_voice()
        orders.submit(self.p, self.voice(locale="es-ES"))
        self.assertEqual(pack.export(self.p)["warnings"], [])
        self.assertIn("designSheet", self.read("voices/narrator/voice.json"))

    def test_a_missing_chain_is_an_error(self):
        self.chosen_voice("orc")
        self.assertEqual(self.refused("pack.effects_missing").params["name"], "orc")

    def test_a_second_export_gives_the_same_bytes(self):
        self.chosen_voice()
        self.chosen_line()
        pack.export(self.p)
        first = snapshot(self.out)
        self.assertEqual(pack.export(self.p)["warnings"], [])
        self.assertEqual(snapshot(self.out), first)
        self.assertEqual(os.listdir(self.out.parent), ["voices"])  # no temporary or old folder left

    def test_what_is_no_longer_chosen_goes_away(self):
        self.chosen_voice()
        self.chosen_line()
        pack.export(self.p)
        orders.undo(self.p, "narrator/intro-01")
        pack.export(self.p)
        self.assertFalse((self.out / "lines").exists())

    def test_an_empty_project_exports_nothing(self):
        self.refused("pack.empty")
        self.assertFalse(self.out.exists())

    def test_voices_without_a_chosen_take_leave_the_previous_pack(self):
        self.chosen_voice()
        pack.export(self.p)
        orders.undo(self.p, "narrator")
        self.refused("pack.empty")

    def test_a_voice_with_some_prints_warns(self):
        self.chosen_voice(models=("0.6b-base",))
        result = pack.export(self.p)
        self.assertEqual(result["warnings"], [
            {"code": "pack.voice_missing_prints", "params": {"voice": "narrator", "models": "1.7b-base"}}])
        self.assertEqual(list(self.read("voices/narrator/voice.json")["prints"]), ["0.6b-base"])

    def test_a_voice_with_no_print_is_an_error_naming_it(self):
        self.chosen_voice(models=())
        self.assertEqual(self.refused("pack.no_prints").params["voice"], "narrator")

    def test_a_stale_line_is_left_out(self):
        self.chosen_voice()
        self.chosen_line()
        take = self.take(seed=9, device="Vulkan0")
        self.audio("narrator", take)
        orders.choose(self.p, "narrator", take)
        self.prints("narrator", take)
        result = pack.export(self.p)
        self.assertEqual((self.codes(result), result["lines"]), (["pack.line_stale"], []))

    def block(self, key):
        """The chosen take of `key` becomes one the filter made and failed."""
        path = orders._order_file(self.p, key)
        data = json.loads(path.read_text())
        take = data["attempts"][data["chosen"] - 1]
        take.update(queueEntry=1, check={"verdict": "fail", "reasons": [{"code": "wer"}]})
        path.write_text(json.dumps(data))
        return path, data, take

    def test_a_blocked_line_is_left_out_and_a_forced_one_goes_in(self):
        self.chosen_voice()
        self.chosen_line()
        path, data, take = self.block("narrator/intro-01")
        result = pack.export(self.p)
        self.assertEqual((self.codes(result), result["lines"]), (["pack.line_blocked"], []))
        self.assertFalse((self.out / "lines").exists())
        take["forced"] = True
        path.write_text(json.dumps(data))
        self.assertEqual(pack.export(self.p)["lines"], ["narrator/intro-01"])

    def test_a_blocked_voice_and_its_lines_are_left_out(self):
        self.chosen_voice()
        self.chosen_line()
        self.chosen_voice("other")
        self.block("narrator")
        result = pack.export(self.p)
        self.assertEqual(self.codes(result), ["pack.voice_blocked", "pack.line_voice_left_out"])
        self.assertEqual(result["voices"], ["other"])
        self.assertFalse((self.out / "voices" / "narrator").exists())

    def test_a_clip_voice_is_left_out(self):
        make_wav(self.root / "clip.wav", ms=4000)
        orders.submit(self.p, {"key": "cloned", "type": "voice", "locale": "es-ES",
                               "clip": {"audio": "clip.wav", "text": "Amanece."}})
        orders.choose(self.p, "cloned", 1)
        self.chosen_voice()
        self.assertEqual(self.codes(pack.export(self.p)), ["pack.voice_clip"])


class DeliveryFolderTests(PackBase):
    def setUp(self):
        super().setUp()
        self.chosen_voice()

    def test_an_empty_folder_is_used(self):
        self.out.mkdir(parents=True)
        pack.export(self.p)
        self.assertTrue((self.out / "pack.json").is_file())

    def test_a_folder_that_is_not_a_pack_is_left_alone(self):
        self.out.mkdir(parents=True)
        (self.out / "mine.txt").write_text("keep")
        self.refused("pack.not_a_pack")
        (self.out / "pack.json").write_text('{"formatVersion": 1}')
        self.refused("pack.not_a_pack")

    def test_extra_files_in_a_pack_are_named_and_kept(self):
        pack.export(self.p)
        (self.out / "voices" / "mine.txt").write_text("keep")
        (self.out / "empty").mkdir()
        error = self.refused("pack.foreign_files")
        self.assertEqual(error.params["files"], "empty/, voices/mine.txt")

    def test_a_symlink_in_place_of_a_pack_file_is_foreign(self):
        pack.export(self.p)
        outside = self.tmp / "outside.wav"
        make_wav(outside)
        listed = self.out / "voices" / "narrator" / "reference.wav"
        listed.unlink()
        listed.symlink_to(outside)
        self.assertEqual(self.refused("pack.foreign_files").params["files"], "voices/narrator/reference.wav")

    def test_a_delivery_folder_that_links_out_of_the_project_is_refused(self):
        (self.tmp / "elsewhere").mkdir()
        self.out.parent.mkdir()
        self.out.symlink_to(self.tmp / "elsewhere")
        self.assertEqual(self.code(pack.export, self.p).code, "path.outside")
        self.assertEqual(os.listdir(self.tmp / "elsewhere"), [])

    def test_a_chain_that_links_out_of_the_project_is_refused(self):
        self.chosen_voice("orc")
        (self.tmp / "away.json").write_text(json.dumps({"name": "orc", "steps": [{"type": "gain", "gainDb": 1}]}))
        (self.root / "effects").mkdir()
        (self.root / "effects" / "orc.json").symlink_to(self.tmp / "away.json")
        self.refused("path.outside")

    def test_the_project_folder_cannot_be_the_delivery_folder(self):
        config = self.root / "galivelop-voices.json"
        data = json.loads(config.read_text())
        data["delivery"]["dir"] = "."
        config.write_text(json.dumps(data))
        self.refused("pack.delivery_is_root")

    def test_a_file_that_appears_before_the_swap_survives_with_the_old_pack(self):
        pack.export(self.p)
        real = os.rename

        def rename(src, dst):
            if str(dst).endswith(".old"):  # after the last check of the folder, before it moves away
                (Path(src) / "voices" / "mine.txt").write_text("keep")
            real(src, dst)

        with mock.patch.object(pack.os, "rename", rename):
            result = pack.export(self.p)
        self.assertEqual(self.codes(result), ["pack.old_left"])
        old = Path(result["warnings"][0]["params"]["path"])
        self.assertEqual(sorted(k for k, v in snapshot(old).items() if v is not None), ["voices/mine.txt"])
        self.assertEqual((old / "voices" / "mine.txt").read_text(), "keep")
        self.assertTrue((self.out / "pack.json").is_file())

    def fails(self, patch):
        pack.export(self.p)
        self.chosen_line()
        before = snapshot(self.root)
        with patch, self.assertRaisesRegex(OSError, "disk full"):
            pack.export(self.p)
        self.assertEqual(snapshot(self.root), before)

    def test_a_failure_while_writing_leaves_the_previous_pack(self):
        real, seen = pack.gvoice_fsutil.write_bytes, []

        def write(path, data):
            seen.append(path)
            if len(seen) == 3:
                raise OSError("disk full")
            real(path, data)

        self.fails(mock.patch.object(pack.gvoice_fsutil, "write_bytes", write))

    def test_a_failure_while_swapping_puts_the_previous_pack_back(self):
        real = os.rename

        def rename(src, dst):
            if str(src).endswith(".tmp"):
                raise OSError("disk full")
            real(src, dst)

        self.fails(mock.patch.object(pack.os, "rename", rename))


class CheckTests(PackBase):
    def setUp(self):
        super().setUp()
        self.chain()
        self.chosen_voice("orc")
        self.chosen_line("orc/hello", voice="orc")
        pack.export(self.p)
        self.copy = self.tmp / "copy"
        shutil.copytree(self.out, self.copy)
        shutil.rmtree(self.tmp / "data")  # the check needs neither the data folder nor the project
        shutil.rmtree(self.tmp / "cfg")

    def problems(self):
        result = pack.check(self.copy)
        self.assertEqual(result["valid"], not result["problems"])
        return [(p["code"], p["params"].get("path")) for p in result["problems"]]

    def edit(self, rel, change):
        data = json.loads((self.copy / rel).read_text())
        change(data)
        (self.copy / rel).write_text(json.dumps(data))

    def test_an_exported_pack_is_valid_anywhere(self):
        self.assertEqual(self.problems(), [])

    def test_a_pack_without_the_codec_sum_is_still_valid(self):
        self.edit("pack.json", lambda d: d.pop("codec", None))
        self.assertEqual(self.problems(), [])

    def test_missing_files_are_named(self):
        for rel in ("voices/orc/prints/0.6b-base.spk", "effects/orc.json", "lines/orc/hello.wav"):
            (self.copy / rel).unlink()
        self.assertEqual(sorted(self.problems()), [("pack.check_missing", "effects/orc.json"),
                                                   ("pack.check_missing", "lines/orc/hello.wav"),
                                                   ("pack.check_missing", "voices/orc/prints/0.6b-base.spk")])

    def test_a_broken_wav(self):
        (self.copy / "lines/orc/hello.wav").write_bytes(b"not a wav")
        self.assertEqual(self.problems(), [("pack.check_wav", "lines/orc/hello.wav")])

    def test_an_impulse_that_cannot_be_applied_is_reported(self):
        def steps(name):
            return lambda d: d.update(steps=[{"type": "reverb", "impulse": name}])

        folder = self.copy / "effects"
        make_wav(folder / "empty.wav", ms=0)
        make_wav(folder / "long.wav", ms=31000, rate=8000)
        make_wav(self.copy / "loose.wav")  # inside the pack, outside effects/
        (folder / "link.wav").symlink_to(Path("..") / "loose.wav")
        for name, code in (("empty.wav", "pack.check_wav"), ("long.wav", "pack.check_impulse_long"),
                           ("link.wav", "pack.check_impulse_outside")):
            self.edit("effects/orc.json", steps(name))
            self.assertEqual(self.problems(), [(code, "effects/" + name)])
            for lang in ("es", "en"):
                self.assertIn(name, pack.message(pack.check(self.copy)["problems"][0], lang))

    def test_a_voice_that_breaks_its_schema(self):
        self.edit("voices/orc/voice.json", lambda d: d.pop("reference"))
        self.assertEqual(self.problems(), [("pack.check_schema", "voices/orc/voice.json")])

    def test_a_path_that_leaves_the_folder(self):
        self.edit("pack.json", lambda d: d["files"].append("../outside"))
        self.assertEqual(self.problems(), [("pack.check_schema", "pack.json")])

    def test_a_symlink_that_leaves_the_folder(self):
        target = self.copy / "lines/orc/hello.wav"
        shutil.move(target, self.tmp / "hello.wav")
        target.symlink_to(self.tmp / "hello.wav")
        self.assertEqual(self.problems(), [("pack.check_outside", "lines/orc/hello.wav")])

    def test_an_unlisted_symlink_that_leaves_the_folder(self):
        (self.copy / "away").symlink_to(self.tmp)
        self.assertEqual(self.problems(), [("pack.check_outside", "away")])

    def test_a_voice_in_the_folder_of_another_is_named(self):
        self.edit("voices/orc/voice.json", lambda d: d.update(key="other"))
        self.assertEqual(self.problems(), [("pack.check_voice_key", "voices/orc/voice.json")])
        problem = pack.check(self.copy)["problems"][0]
        for lang in ("es", "en"):
            self.assertIn("other", pack.message(problem, lang))

    def test_an_unknown_format_and_a_line_without_its_voice(self):
        self.edit("pack.json", lambda d: d.update(formatVersion=2, voices=[]))
        self.assertEqual([code for code, _ in self.problems()], ["pack.check_format", "pack.check_line_voice"])

    def test_no_pack_json_and_no_folder(self):
        (self.copy / "pack.json").unlink()
        self.assertEqual(self.problems(), [("pack.check_missing", "pack.json")])
        with self.assertRaises(GvoiceError) as caught:
            pack.check(self.tmp / "nowhere")
        self.assertEqual(caught.exception.code, "pack.check_not_folder")


class CliTests(PackBase):
    def cli(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = cli.main(list(argv) + ["--lang", "en"])
        self.assertEqual(got, code, err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_export_and_check(self):
        self.chosen_voice(models=("0.6b-base",))
        data = json.loads(self.cli("pack", "export", self.p, "--json")[0])
        self.assertEqual((data["dir"], data["voices"]), ("uploads/voices", ["narrator"]))
        self.assertIn("1.7b-base", data["warnings"][0]["message"])
        self.assertIn("Warning:", self.cli("pack", "export", self.p)[0])
        self.assertIn("valid", self.cli("pack", "check", str(self.out))[0])
        (self.out / "voices/narrator/reference.txt").unlink()
        self.assertIn("reference.txt is missing", self.cli("pack", "check", str(self.out), code=1)[1])
        data = json.loads(self.cli("pack", "check", str(self.out), "--json", code=1)[0])
        self.assertFalse(data["valid"])

    def test_an_error_exits_1_with_its_message(self):
        self.assertIn("no voice to export", self.cli("pack", "export", self.p, code=1)[1])


if __name__ == "__main__":
    unittest.main()
