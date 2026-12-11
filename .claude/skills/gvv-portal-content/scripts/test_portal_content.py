import contextlib, io, json, os, subprocess, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(__file__))
import portal_content as pc


def w(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(obj if isinstance(obj, str) else json.dumps(obj))


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.p = f"{self.d}/portal"; self.t = f"{self.d}/tandas"; self.f = f"{self.d}/final"
        os.makedirs(self.t)
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": [{"seccion": "x", "es": "uno", "gl": "un", "en": "one"},
                                                          {"seccion": "y", "es": "dos"}]})
        w(f"{self.p}/src/data/guiones-indice.json", {"a": {"trozos": []}})

    def clas(self):
        portal = pc.leer_portal(self.p); est, n = pc.leer_tandas(self.t)
        return {(s, c, l): e for s, c, l, e, _ in pc.clasificar(portal, est, self.f, None)}, n

    def test_nuevo_y_solo_idiomas_con_texto(self):
        r, n = self.clas()
        self.assertEqual(r[("a", "01-x", "gl")], "nuevo"); self.assertNotIn(("a", "02-y", "gl"), r); self.assertEqual(n, 1)

    def test_pagina_nueva_y_seccion_nueva_se_descubren(self):
        w(f"{self.p}/docs/records/pendiente-b/guion.json", {"trozos": [{"seccion": "z", "es": "tres"}]})
        r, _ = self.clas()
        self.assertEqual(r[("b", "01-z", "es")], "nuevo")

    def test_al_dia_y_cambiado(self):
        open(f"{self.t}/t3.tsv", "w", encoding="utf-8").write("a\t01-x\tuno  \na\t02-y\tOTRO\n")
        r, n = self.clas()
        self.assertEqual(r[("a", "01-x", "es")], "en-lista")  # texto igual, pero sin audio: no está al día
        w(f"{self.t}/t3/para-oir/a/01-x.wav", "")
        portal = pc.leer_portal(self.p); est, _ = pc.leer_tandas(self.t)
        r = {(s, c, l): e for s, c, l, e, _ in pc.clasificar(portal, est, self.f, None, None, None, self.t)}
        self.assertEqual(r[("a", "01-x", "es")], "al-dia"); self.assertEqual(r[("a", "02-y", "es")], "cambiado"); self.assertEqual(n, 4)

    def test_borrador_no_pisa_publicado_y_trozo_suelto_si(self):
        w(f"{self.p}/docs/records/pendiente-a/guion.json", {"trozos": [{"seccion": "q", "es": "no"}]})
        w(f"{self.p}/docs/records/pendiente-a/suelto.json", {"seccion": "y", "es": "dos nuevo"})
        portal = pc.leer_portal(self.p)
        self.assertNotIn(("a", "01-q"), portal); self.assertEqual(portal[("a", "02-y")]["es"], "dos nuevo")

    def test_renumerado_y_huerfano(self):
        w(f"{self.f}/es/a/05-x.wav", ""); w(f"{self.f}/es/a/09-viejo.wav", "")
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": [{"seccion": "x", "es": "uno"}]})
        renum = []
        est, _ = pc.leer_tandas(self.t)
        pc.clasificar(pc.leer_portal(self.p), est, self.f, None, renum)
        self.assertEqual(renum[0][:4], ("a", "es", "01-x", "05"))
        self.assertEqual(pc.huerfanos(pc.leer_portal(self.p), self.f), ["es/a/09-viejo.wav"])

    def test_rama_lee_de_git_y_no_de_la_carpeta(self):
        g = lambda *c: subprocess.run(["git", "-C", self.p, *c], check=True, capture_output=True)
        g("init", "-q", "-b", "main"); g("add", "."); g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
        g("branch", "otra")
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": [{"seccion": "x", "es": "CAMBIADO"}]})  # solo en la carpeta
        self.assertEqual(pc.leer_portal(self.p, "otra")[("a", "01-x")]["es"], "uno")
        self.assertEqual(pc.leer_portal(self.p)[("a", "01-x")]["es"], "CAMBIADO")

    def test_write_no_pisa_ni_lanza(self):
        pc.main(["--portal", self.p, "--tandas", self.t, "--final", self.f, "--write"])
        self.assertTrue(os.path.exists(f"{self.t}/t1.tsv") and os.path.exists(f"{self.t}/gl1.tsv"))
        self.assertEqual(sorted(os.listdir(self.t)), ["en1.tsv", "gl1.tsv", "t1.tsv"])


class Guiones(unittest.TestCase):
    """--guardar-guiones: el almacén va a una carpeta de datos temporal y Cotovía y espeak-ng son los falsos de tests/."""

    def setUp(self):
        T.setUp(self)
        self.datos = f"{self.d}/datos"
        self.salida = f"{self.d}/cotovia.txt"
        self.dice("un\tu^N\n")
        falsa = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../tests/fake_cotovia.py"))
        env = mock.patch.dict(os.environ, {"GVOICE_DATA_HOME": self.datos, "GVOICE_COTOVIA_SCRIPT": falsa,
                                           "GVOICE_ESPEAK_SCRIPT": falsa.replace("cotovia", "espeak"),
                                           "FAKE_COTOVIA_OUT": self.salida, "GVOICE_LANG": "es"})
        env.start()
        self.addCleanup(env.stop)

    def dice(self, salida):
        with open(self.salida, "wb") as fh:
            fh.write(salida.encode("latin-1"))

    def corre(self, *extra):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            pc.main(["--portal", self.p, "--tandas", self.t, "--final", self.f, *extra])
        return salida.getvalue()

    def guardado(self):
        with open(f"{self.datos}/projects/portal/scripts.json", encoding="utf-8") as fh:
            return json.load(fh)["chunks"]

    def test_sin_la_opcion_no_escribe_nada(self):
        self.corre()
        self.assertFalse(os.path.exists(self.datos))

    def test_guarda_todos_los_idiomas_sin_write_y_dice_lo_que_cambia(self):
        out = self.corre("--guardar-guiones")
        self.assertIn("es 2, gl 1, en 1", out)
        self.assertIn("nuevos 4", out)
        self.assertEqual(self.guardado()["gl"]["a/01-x"]["words"], [{"text": "un", "phones": ["u", "ŋ"]}])
        self.assertEqual(os.listdir(self.t), [])  # sin --write no hay listas
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": [{"seccion": "x", "es": "UNO", "gl": "outro", "en": "one"}]})
        self.dice("outro\tou^tro\n")
        out = self.corre("--guardar-guiones")
        self.assertIn("cambiado es a/01-x: suena distinto: UNO", out)
        self.assertIn("cambiado gl a/01-x: suena distinto: outro", out)
        self.assertIn("quitado es a/02-y", out)

    def test_pagina_no_quita_las_demas_y_rama_lee_de_git(self):
        w(f"{self.p}/src/data/guiones/b.json", {"trozos": [{"seccion": "z", "es": "tres"}]})
        g = lambda *c: subprocess.run(["git", "-C", self.p, *c], check=True, capture_output=True)
        g("init", "-q", "-b", "main"); g("add", "."); g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
        self.corre("--guardar-guiones")
        w(f"{self.p}/src/data/guiones/b.json", {"trozos": [{"seccion": "z", "es": "CAMBIADO"}]})
        out = self.corre("--guardar-guiones", "--pagina", "b", "--rama", "main")
        self.assertIn("quitados 0, sin cambios 1", out)
        self.assertEqual(self.guardado()["es"]["a/01-x"]["text"], "uno")
        out = self.corre("--guardar-guiones", "--pagina", "b")
        self.assertIn("cambiado es b/01-z", out)
        self.assertIn("quitados 0", out)

    def corre_con_avisos(self, *extra):
        avisos = io.StringIO()
        with contextlib.redirect_stderr(avisos):
            out = self.corre(*extra)
        return out, avisos.getvalue()

    def test_json_ilegible_avisa_y_no_quita_su_pagina(self):
        w(f"{self.p}/src/data/guiones/b.json", {"trozos": [{"seccion": "z", "es": "tres"}]})
        self.corre("--guardar-guiones")
        for roto in ("{roto", {"trozos": [{"seccion": "x", "es": "uno"}, {"seccion": "y"}]}):
            with self.subTest(roto):
                w(f"{self.p}/src/data/guiones/a.json", roto)
                out, avisos = self.corre_con_avisos("--guardar-guiones")
                self.assertIn("no puedo leer src/data/guiones/a.json", avisos)
                self.assertIn("no se ha quitado nada de: a", out)
                self.assertIn("quitados 0", out)
                self.assertEqual(self.guardado()["es"]["a/02-y"]["text"], "dos")

    def test_borrador_ilegible_avisa_y_guion_vacio_si_quita(self):
        self.corre("--guardar-guiones")
        w(f"{self.p}/docs/records/pendiente-a/guion.json", "{roto")
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": []})
        out, avisos = self.corre_con_avisos("--guardar-guiones")
        self.assertIn("no puedo leer docs/records/pendiente-a/guion.json", avisos)
        self.assertIn("quitados 0", out)
        os.remove(f"{self.p}/docs/records/pendiente-a/guion.json")
        out, avisos = self.corre_con_avisos("--guardar-guiones")
        self.assertEqual(avisos, "")
        self.assertIn("quitados 4", out)

    def test_dice_lo_renumerado_lo_saltado_y_las_palabras_quitadas(self):
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": [{"seccion": "x", "gl": "un dous"}]})
        self.dice("un\tu^N\ndous\tdo^ws\n")
        self.corre("--guardar-guiones")
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": [{"seccion": "sección", "es": "nada"},
                                                          {"seccion": "x", "gl": "un"}]})
        self.dice("un\tu^N\n")
        out = self.corre("--guardar-guiones")
        self.assertIn("renumerado gl a/01-x -> a/02-x", out)
        self.assertIn("cambiado gl a/02-x: ya no se dice: dous", out)
        self.assertIn("sin guardar por clave no válida", out)
        self.assertIn("es a/01-sección", out)

    def test_dice_la_comparacion_pendiente_al_volver_cotovia(self):
        self.corre("--guardar-guiones")
        w(f"{self.p}/src/data/guiones/a.json", {"trozos": [{"seccion": "x", "gl": "outro"}]})
        with mock.patch.dict(os.environ, {"GVOICE_COTOVIA_SCRIPT": ""}):
            self.corre("--guardar-guiones")
        self.dice("outro\tou^tro\n")
        out = self.corre("--guardar-guiones")
        self.assertIn("fonemas ya calculados gl a/01-x: suena distinto: outro", out)

    def test_sin_espeak_dice_cuales_por_idioma(self):
        with mock.patch.dict(os.environ, {"FAKE_ESPEAK_EXIT": "1"}):
            out = self.corre("--guardar-guiones")
        self.assertIn("Sin fonemas (en): 1 trozo: a/01-x", out)
        self.assertIn("Sin fonemas (es): 2 trozos: a/01-x, a/02-y", out)
        self.assertIn("espeak-ng falló", out)

    def test_sin_cotovia_guarda_el_texto_y_dice_cuales(self):
        with mock.patch.dict(os.environ, {"GVOICE_COTOVIA_SCRIPT": ""}):
            out = self.corre("--guardar-guiones", "--write")
        self.assertIn("Sin fonemas (gl): 1 trozo: a/01-x", out)
        self.assertIn("Cotovía no está instalado", out)
        self.assertIsNone(self.guardado()["gl"]["a/01-x"]["words"])
        self.assertTrue(os.path.exists(f"{self.t}/gl1.tsv"))

    def test_almacen_roto_sale_con_el_motivo_y_no_lo_pisa(self):
        ruta = f"{self.datos}/projects/portal/scripts.json"
        w(ruta, "{roto")
        with self.assertRaises(SystemExit) as c:
            self.corre("--guardar-guiones")
        self.assertIn("no se pueden leer los guiones guardados", c.exception.code)
        with open(ruta, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "{roto")


if __name__ == "__main__":
    unittest.main()
