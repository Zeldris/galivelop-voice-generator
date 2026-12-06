import json, os, subprocess, sys, tempfile, unittest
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


if __name__ == "__main__":
    unittest.main()
