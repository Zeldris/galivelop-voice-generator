"""Notas de oído por trozo y calibración del auditor (`gvoice.ear_notes`, 0.5.0 P8)."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from gvoice import ear_notes as E
from gvoice.errors import GvoiceError
from gvoice.phoneme_audit import Finding


class EarNotes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"GVOICE_DATA_HOME": str(Path(tmp.name) / "data")})
        env.start()
        self.addCleanup(env.stop)

    def test_sin_notas_es_vacio_y_se_guardan_y_leen(self):
        self.assertEqual(E.load("p"), {})
        n = E.add("p", "inicio/01", "bad", at_s=1.4, rule="gl-x", note="suena s")
        self.assertEqual(E.load("p"), {"inicio/01": [n]})
        E.add("p", "inicio/01", "ok")
        self.assertEqual([x["verdict"] for x in E.load("p")["inicio/01"]], ["bad", "ok"])

    def test_altas_a_la_vez_no_pierden_notas(self):
        real = E.load

        def lento(project):
            notes = real(project)
            time.sleep(0.02)  # abre la ventana entre leer y guardar
            return notes

        with mock.patch.object(E, "load", lento):
            hilos = [threading.Thread(target=E.add, args=("p", "k", "ok"), kwargs={"note": str(i)})
                     for i in range(12)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join()
        self.assertEqual(sorted(int(n["note"]) for n in E.load("p")["k"]), list(range(12)))

    def test_veredicto_y_segundo_invalidos(self):
        with self.assertRaises(GvoiceError) as c:
            E.add("p", "k", "meh")
        self.assertEqual((c.exception.code, c.exception.params["verdict"]), ("ear_notes.bad_verdict", "meh"))
        with self.assertRaises(GvoiceError) as c:
            E.add("p", "k", "bad", at_s=-1)
        self.assertEqual(c.exception.code, "ear_notes.bad_time")
        self.assertEqual(E.load("p"), {})

    def test_archivo_roto_dice_por_que(self):
        path = E.notes_path("p")
        path.parent.mkdir(parents=True)
        path.write_text("{no json", encoding="utf-8")
        with self.assertRaises(GvoiceError) as c:
            E.load("p")
        self.assertEqual(c.exception.code, "ear_notes.unreadable")

    def test_calibrar_confirmado_falsa_alarma_y_perdido(self):
        findings = {
            "a": [Finding("rule", "sub", "ʃ", "s", 1.0, ("gl-x",))],
            "b": [Finding("rule", "sub", "ʃ", "s", 2.0, ("gl-x",))],
            "c": [Finding("diff", "del", "e", None, 0.5, ())],  # sin notas: no escuchado
        }
        notes = {
            "a": [{"at_s": 1.2, "verdict": "bad"}],
            "b": [{"at_s": 2.1, "verdict": "ok"}],
            "d": [{"at_s": 3.0, "verdict": "bad", "rule": "gl-nh"}],
        }
        self.assertEqual(E.calibrate(findings, notes), {
            "gl-x": {"confirmed": 1, "false_alarm": 1, "missed": 0},
            "gl-nh": {"confirmed": 0, "false_alarm": 0, "missed": 1},
        })

    def test_nota_lejana_no_confirma(self):
        f = {"a": [Finding("rule", "sub", "ʃ", "s", 1.0, ("gl-x",))]}
        n = {"a": [{"at_s": 5.0, "verdict": "bad"}]}
        self.assertEqual(E.calibrate(f, n), {"(none)": {"confirmed": 0, "false_alarm": 0, "missed": 1}})


if __name__ == "__main__":
    unittest.main()
