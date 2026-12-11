"""La auditoría del audio terminado y las notas de oído desde la CLI (0.5.0 P9), con el reconocedor falso."""
import contextlib
import io
import json
import os
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from gvoice import cli, ear_notes, limits, machine_lock, paths, recognizer, script_store

FAKE = str(Path(__file__).with_name("fake_phonemes.py"))


def wav(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(struct.pack("<h", 0) * 1600)


def entry(*phones, **extra):
    words = [{"text": "pé", "phones": list(phones)}]
    return dict({"text": "pé", "words": words, "expected": [], "rulesVersion": 1}, **extra)


class Audit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = mock.patch.dict(os.environ, {
            "GVOICE_DATA_HOME": str(self.dir / "data"), "GALIVELOP_STATE_HOME": str(self.dir / "state"),
            "GVOICE_CONFIG_HOME": str(self.dir / "config"), recognizer.SCRIPT_ENV: FAKE,
            "FAKE_PHONEMES_HEARD": json.dumps([["p", 0.0, 0.1], ["a", 0.2, 0.3]])})
        env.start()
        self.addCleanup(env.stop)
        self.memory = mock.patch.object(limits, "available_memory_mb", return_value=100000)
        self.memory.start()
        self.addCleanup(self.memory.stop)
        store = script_store.store_path("portal")
        store.parent.mkdir(parents=True)
        english = {"inicio/01-a": entry("p", "a"), "inicio/02-b": entry("ð", "a")}
        chunks = {"inicio/01-a": entry("p", "e"), "inicio/02-b": entry("p", "a", previous={"text": "x", "words": None}),
                  "runtime/01-a": entry("p", "a")}
        store.write_text(json.dumps({"version": 1, "chunks": {"gl": chunks, "en": english, "es": english}}), encoding="utf-8")
        self.final = paths.data_dir() / "proyectos" / "portal" / "final"
        for name in ("inicio/01-a", "inicio/02-b", "galivelop-runtime/01-a", "models/02-v"):
            wav(self.final / "gl" / (name + ".wav"))
        for lang in ("en", "es"):
            for name in ("inicio/01-a", "inicio/02-b"):
                wav(self.final / lang / (name + ".wav"))

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv) + ["--lang", "es"])
        return code, out.getvalue(), err.getvalue()

    def chunks(self, *argv):
        code, out, err = self.run_cli("audit", "portal", "gl", "--json", *argv)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        return {c["key"]: c for c in data["chunks"]}, Path(data["report"])

    def test_audita_todo_y_dice_lo_que_no_puede_mapear(self):
        chunks, report = self.chunks()
        self.assertEqual({k: c["status"] for k, c in chunks.items()}, {
            "inicio/01-a": "checked", "inicio/02-b": "checked", "runtime/01-a": "checked",
            "models/02-v": "no_script"})
        self.assertEqual([(f[0]["expected"], f[0]["heard"]) for f in chunks["inicio/01-a"]["findings"]], [("e", "a")])
        self.assertEqual(chunks["runtime/01-a"]["findings"], [])
        self.assertTrue(chunks["inicio/02-b"]["changed"])
        text = report.read_text(encoding="utf-8")
        self.assertIn("models/02-v: sin comparar, no hay un guion guardado", text)
        self.assertIn("«pé»", text)
        self.assertIn("ojo: el texto guardado cambió", text)
        self.assertEqual(report.parent, paths.project_data_dir("portal") / "audit")

    def test_restringe_a_un_audio_o_una_pagina(self):
        self.assertEqual(list(self.chunks("inicio/01-a")[0]), ["inicio/01-a"])
        self.assertEqual(list(self.chunks("inicio")[0]), ["inicio/01-a", "inicio/02-b"])
        code, _, err = self.run_cli("audit", "portal", "gl", "inicio/09-z")
        self.assertEqual(code, 1)
        self.assertIn("no hay ningún audio \"inicio/09-z\"", err)

    def test_el_informe_usa_la_clave_del_guion_como_las_notas(self):
        keys = list(self.chunks()[0])
        self.assertIn("runtime/01-a", keys)
        self.assertNotIn("galivelop-runtime/01-a", keys)

    def test_pagina_y_audio_con_y_sin_prefijo(self):
        for wanted in ("runtime", "galivelop-runtime", "runtime/01-a", "galivelop-runtime/01-a"):
            self.assertEqual(len(self.chunks(wanted)[0]), 1, wanted)

    def test_las_dos_carpetas_de_una_pagina_no_comparten_nombre(self):
        wav(self.final / "gl" / "runtime" / "01-a.wav")
        self.assertEqual(sorted(self.chunks("runtime")[0]), ["galivelop-runtime/01-a", "runtime/01-a"])

    def test_sin_guion_no_arranca_el_reconocedor(self):
        with mock.patch.dict(os.environ, {recognizer.SCRIPT_ENV: str(self.dir / "no-existe")}):
            self.assertEqual(self.chunks("models")[0]["models/02-v"]["status"], "no_script")
            code, _, err = self.run_cli("audit", "portal", "gl", "inicio")
        self.assertEqual(code, 1)
        self.assertIn("el reconocedor de fonemas no está instalado", err)

    def test_ingles_y_castellano_pliegan_cada_uno_lo_suyo(self):
        found = {}
        with mock.patch.dict(os.environ, {"FAKE_PHONEMES_HEARD": json.dumps([["p", 0.0, 0.1], ["a", 0.2, 0.3],
                                                                             ["ɛɹ", 0.4, 0.5]])}):
            for lang in ("en", "es"):
                code, out, err = self.run_cli("audit", "portal", lang, "inicio/01-a", "--json")
                self.assertEqual(code, 0, err)
                found[lang] = [(f[0]["kind"], f[0]["op"], f[0]["heard"])
                               for f in json.loads(out)["chunks"][0]["findings"]]
        # en cuts the r-coloured vowel in two; es compares it as it comes
        self.assertEqual(found, {"en": [("diff", "ins", "ɛ"), ("diff", "ins", "ɹ")], "es": [("diff", "ins", "ɛɹ")]})

    def test_nota_de_oido_en_su_idioma(self):
        code, _, err = self.run_cli("ear", "add", "portal", "inicio/01-a", "ok", "--language", "en")
        self.assertEqual(code, 0, err)
        self.assertEqual([n["language"] for n in ear_notes.load("portal")["inicio/01-a"]], ["en"])
        code, _, err = self.run_cli("ear", "add", "portal", "runtime/01-a", "ok", "--language", "es")
        self.assertEqual(code, 1)
        self.assertIn('en "es"', err)
        code, _, err = self.run_cli("ear", "add", "portal", "inicio/01-a", "ok")
        self.assertEqual(code, 2)
        self.assertIn("--language", err)

    def test_otro_idioma_no(self):
        code, _, err = self.run_cli("audit", "portal", "fr")
        self.assertEqual(code, 1)
        self.assertIn("no hay auditoría en \"fr\"", err)

    def test_final_en_otra_carpeta_y_vacia(self):
        code, _, err = self.run_cli("audit", "portal", "gl", "--final", str(self.dir / "otra"))
        self.assertEqual(code, 1)
        self.assertIn("no hay audios en", err)

    def test_sin_memoria_no_arranca(self):
        with mock.patch.object(limits, "available_memory_mb", return_value=10), \
                mock.patch.object(recognizer, "recognize") as heard:
            code, _, err = self.run_cli("audit", "portal", "gl")
        self.assertEqual(code, 1)
        self.assertIn("memoria", err)
        heard.assert_not_called()

    def test_dice_que_espera_a_la_maquina(self):
        @contextlib.contextmanager
        def busy(should_cancel, on_wait):
            on_wait()
            yield

        with mock.patch.object(machine_lock, "hold", busy):
            code, _, err = self.run_cli("audit", "portal", "gl", "inicio")
        self.assertEqual(code, 0, err)
        self.assertIn("esperando a que otro generador", err)

    def test_nota_de_oido(self):
        code, _, err = self.run_cli("ear", "add", "portal", "galivelop-runtime/01-a", "bad", "--language", "gl", "--at", "0.2",
                                    "--rule", "gl-x", "--note", "suena s")
        self.assertEqual(code, 0, err)
        notes = ear_notes.load("portal")["runtime/01-a"]
        self.assertEqual([(n["verdict"], n["at_s"], n["rule"], n["note"]) for n in notes],
                         [("bad", 0.2, "gl-x", "suena s")])

    def test_nota_de_oido_rechazada(self):
        for argv, reason in ((("models/02-v", "bad"), "no hay ningún trozo"),
                             (("inicio/01-a", "ok", "--rule", "gl-nada"), "no existe la regla"),
                             (("inicio/01-a", "ok", "--at", "nan"), "segundo no válido")):
            code, _, err = self.run_cli("ear", "add", "portal", *argv, "--language", "gl")
            self.assertEqual(code, 1, argv)
            self.assertIn(reason, err)
        self.assertEqual(ear_notes.load("portal"), {})


if __name__ == "__main__":
    unittest.main()
