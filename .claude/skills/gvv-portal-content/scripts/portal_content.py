#!/usr/bin/env python3
"""Compara los guiones del Portal con lo ya generado y, si se pide, escribe las listas de la tanda siguiente.

Solo lectura sobre el Portal. Con --write escribe t<N>.tsv, gl<N>.tsv y en<N>.tsv en <datos>/proyectos/portal/escucha/tandas/
(nunca lanza el motor ni toca final/). Con --guardar-guiones copia los guiones, con los fonemas esperados del gallego, en
<datos>/projects/portal/scripts.json (gvoice.script_store). Stdlib sola.
Uso: portal_content.py [--portal RUTA] [--tandas RUTA] [--pagina SLUG]... [--write] [--todo] [--guardar-guiones]
"""
import argparse, fnmatch, glob, json, os, re, subprocess, sys

LANGS = (("es", "t"), ("gl", "gl"), ("en", "en"))
DATOS = os.path.expanduser("~/.local/share/galivelop-voice/proyectos/portal/escucha/tandas")
FINAL = os.path.expanduser("~/.local/share/galivelop-voice/proyectos/portal/final")
PORTAL = os.path.normpath(os.path.join(os.path.dirname(__file__), "../../../../../Portal-Galivelop"))
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../.."))  # el paquete gvoice


def norm(t):
    return re.sub(r"\s+", " ", t).strip()


class Fuente:
    """Dónde se leen los guiones: el árbol de trabajo del Portal o una rama suya (git ls-tree / git show, solo lectura)."""
    def __init__(self, portal, rama=None):
        self.portal, self.rama = portal, rama
        if rama:
            r = subprocess.run(["git", "-C", portal, "ls-tree", "-r", "--name-only", rama], capture_output=True, text=True, timeout=60)
            if r.returncode:
                sys.exit(f"No encuentro la rama «{rama}» en {portal}: {r.stderr.strip()}")
            self.nombres = r.stdout.split("\n")

    def lista(self, patron):
        if self.rama:
            return sorted(n for n in self.nombres if n and fnmatch.fnmatch(n, patron))
        return sorted(os.path.relpath(f, self.portal) for f in glob.glob(f"{self.portal}/{patron}", recursive=True))

    def json(self, rel):
        if self.rama:
            return json.loads(subprocess.run(["git", "-C", self.portal, "show", f"{self.rama}:{rel}"], capture_output=True, text=True,
                                             timeout=30, check=True).stdout)
        return json.load(open(f"{self.portal}/{rel}", encoding="utf-8"))


def _trozos(d):
    """Los trozos de un JSON, sea cual sea su forma: {trozos:[...]}, una lista de trozos o un trozo suelto. Un trozo es un
    dict con `seccion` y algún texto en es/gl/en."""
    if isinstance(d, dict) and isinstance(d.get("trozos"), list):
        d = d["trozos"]
    elif isinstance(d, dict):
        d = [d]
    if not isinstance(d, list):
        return None
    t = [x for x in d if isinstance(x, dict) and "seccion" in x and any(isinstance(x.get(l), str) for l, _ in LANGS)]
    return t if t and len(t) == len(d) else None


def _ilegible(rel, slug, ilegibles):
    """Un guion que no se puede leer se avisa y su página se apunta: de ella no se quita nada."""
    print(f"AVISO: no puedo leer {rel}: se ignora y no se quita ningún trozo guardado de «{slug}».", file=sys.stderr)
    if ilegibles is not None:
        ilegibles.add(slug)


def leer_portal(portal, rama=None, ilegibles=None):
    """Descubre TODO guion del Portal, sin lista fija: cualquier JSON de src/data/** y de docs/records/pendiente-*/ con trozos.
    -> {(slug, 'nn-seccion'): {'es','gl','en','origen','publicado'}}. Un borrador pendiente no pisa a uno publicado.
    Un trozo suelto de una página ya publicada (pendiente-inicio/guion-proyectos.json) ocupa el sitio de su sección.
    En `ilegibles` (un set) deja las páginas con algún JSON que no se ha podido leer."""
    out, publicado, sueltos = {}, {}, []
    fu = Fuente(portal, rama)
    fich = fu.lista("src/data/*/*.json") + fu.lista("src/data/*.json") + fu.lista("docs/records/pendiente-*/*.json")
    for f in fich:
        f = "/" + f  # las comprobaciones de abajo buscan «/src/data/guiones/» y «/pendiente-»
        if os.path.basename(f) == "guiones-indice.json":
            continue
        rel = f[1:]
        if "/pendiente-" in f:
            slug = os.path.basename(os.path.dirname(f))[len("pendiente-"):]
        elif "/src/data/guiones/" in f:
            slug = os.path.basename(f)[:-5]
        else:
            continue  # otros JSON de src/data con trozos que no sean guiones: no se leen como guion
        try:
            d = fu.json(rel)
        except (ValueError, subprocess.SubprocessError, OSError):
            _ilegible(rel, slug, ilegibles)
            continue
        ts = _trozos(d)
        if not ts:
            # un guion publicado, o un borrador que dice tener trozos, con una forma que no se entiende
            guion = "/src/data/guiones/" in f or (isinstance(d, dict) and "trozos" in d)
            if guion and not (isinstance(d, dict) and d.get("trozos") == []):
                _ilegible(rel, slug, ilegibles)
            continue
        entero = isinstance(d, dict) and "trozos" in d
        if not entero:
            sueltos.append((slug, rel, ts)); continue
        for i, t in enumerate(ts, 1):
            k = (slug, f"{i:02d}-{t['seccion']}")
            if "/pendiente-" in f and any(sl == slug for sl, _ in publicado):
                continue
            if "/pendiente-" in f and k in out:
                continue
            out[k] = dict(t, origen=rel)
            if "/src/data/guiones/" in f:
                publicado[k] = True
    for slug, rel, ts in sueltos:
        for t in ts:
            hit = [k for k in out if k[0] == slug and k[1].split("-", 1)[1] == t["seccion"]]
            if hit:
                out[hit[0]] = dict(t, origen=rel)
            else:
                print(f"AVISO: {rel} trae la sección «{t['seccion']}» y {slug} no la tiene: se ignora (¿falta añadirla al guion?)", file=sys.stderr)
    return out


def leer_tandas(tandas):
    """-> {lang: {(slug, clave): (texto, archivo)}}, la lista más reciente gana; y el número de la próxima tanda."""
    est, mayor = {l: {} for l, _ in LANGS}, 0
    for l, pre in LANGS:
        ficheros = [f for f in glob.glob(f"{tandas}/{pre}[0-9]*.tsv") if re.fullmatch(rf"{pre}(\d+)\.tsv", os.path.basename(f))]
        for f in sorted(ficheros, key=lambda f: int(re.findall(r"\d+", os.path.basename(f))[0])):
            mayor = max(mayor, int(re.findall(r"\d+", os.path.basename(f))[0]))
            for lin in open(f, encoding="utf-8"):
                p = lin.rstrip("\n").split("\t")
                if len(p) >= 3:
                    est[l][(p[0], p[1])] = (p[2], os.path.basename(f))
    return est, mayor + 1


def texto_entonces(portal, origen, seccion, l, epoch, rama=None):
    """Texto de esa sección en el último commit del Portal anterior a `epoch` (la fecha del WAV); None si no se puede saber.
    Solo lectura (git rev-list / git show)."""
    try:
        r = subprocess.run(["git", "-C", portal, "rev-list", "-1", f"--before={int(epoch)}", rama or "HEAD", "--", origen],
                           capture_output=True, text=True, timeout=30)
        rev = r.stdout.strip()
        if not rev:
            return None
        d = json.loads(subprocess.run(["git", "-C", portal, "show", f"{rev}:{origen}"], capture_output=True, text=True,
                                      timeout=30, check=True).stdout)
        for t in d.get("trozos", [d]):
            if t.get("seccion") == seccion:
                return t.get(l)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def carpetas(final, l, slug):
    return [c for c in (f"{final}/{l}/{slug}", f"{final}/{l}/galivelop-{slug}") if os.path.isdir(c)]


def wav_final(final, l, slug, clave):
    """El WAV de esa sección en final/. Se busca por nombre exacto y, si no, por la sección con otro número: una sección
    insertada o quitada renumera las demás. -> (ruta, nn_viejo|None) o (None, None)"""
    for c in carpetas(final, l, slug):
        if os.path.exists(f"{c}/{clave}.wav"):
            return f"{c}/{clave}.wav", None
        for w in glob.glob(f"{c}/*-{clave.split('-', 1)[1]}.wav"):
            if re.fullmatch(r"\d+-" + re.escape(clave.split("-", 1)[1]) + r"\.wav", os.path.basename(w)):
                return w, os.path.basename(w).split("-", 1)[0]
    return None, None


def huerfanos(portal, final):
    """WAV de final/ cuya página o sección ya no existe en el Portal."""
    secs = {(s, c.split("-", 1)[1]) for s, c in portal}
    out = []
    for w in sorted(glob.glob(f"{final}/*/*/*.wav")):
        l, slug, f = w.split("/")[-3:]
        slug = slug[len("galivelop-"):] if (slug[len("galivelop-"):], f.split("-", 1)[-1][:-4]) in secs else slug
        if (slug, f.split("-", 1)[-1][:-4]) not in secs:
            out.append(f"{l}/{w.split('/')[-2]}/{f}")
    return out


def clasificar(portal, est, final=None, repo=None, renum=None, rama=None, tandas=None):
    """-> lista de (slug, clave, lang, estado, texto). Estados: nuevo | en-lista (mismo texto que una lista de tanda, pero sin audio generado) | cambiado (texto distinto al de la última lista, o al que había cuando se hizo el WAV de final/) |
    en-final (hay WAV en final/ y el texto no cambió desde que se hizo) | sin-comprobar (hay WAV pero el Portal no tiene un commit anterior a su fecha: no se sabe) | al-dia"""
    filas = []
    renum = [] if renum is None else renum
    for (slug, clave), t in sorted(portal.items()):
        for l, _ in LANGS:
            if not t.get(l):
                continue
            prev = est[l].get((slug, clave))
            if prev is not None:
                if norm(prev[0]) != norm(t[l]):
                    e = "cambiado"
                else:  # mismo texto que la lista: solo está al día si el audio existe (en la tanda o en final/)
                    hecho = tandas and os.path.exists(f"{tandas}/{prev[1][:-4]}/para-oir/{slug}/{clave}.wav")
                    if not hecho and final:  # un WAV de final/ solo vale si su texto de entonces es el de ahora
                        w, _v = wav_final(final, l, slug, clave)
                        if w and repo:
                            ant = texto_entonces(repo, t["origen"], clave.split("-", 1)[1], l, os.path.getmtime(w), rama)
                            hecho = ant is not None and norm(ant) == norm(t[l])
                    e = "al-dia" if hecho else "en-lista"
            else:
                w, viejo = wav_final(final, l, slug, clave) if final else (None, None)
                if not w:
                    e = "nuevo"
                else:
                    ant = texto_entonces(repo, t["origen"], clave.split("-", 1)[1], l, os.path.getmtime(w), rama) if repo else None
                    e = "sin-comprobar" if ant is None else ("en-final" if norm(ant) == norm(t[l]) else "cambiado")
                    if viejo:
                        renum.append((slug, l, clave, viejo, e))
            filas.append((slug, clave, l, e, t[l]))
    return filas


def guardar_guiones(portal, paginas, ilegibles=()):
    """Copia los guiones recogidos, de todos los idiomas, en el almacén del proyecto `portal` (con los fonemas
    esperados del gallego) y dice qué cambia. Con `paginas`, las demás se quedan como estaban; de las `ilegibles` no
    se quita nada."""
    sys.path.insert(0, REPO)
    from gvoice import script_store
    from gvoice.errors import GvoiceError

    textos = {(l, f"{slug}/{clave}"): t[l] for (slug, clave), t in portal.items() if not paginas or slug in paginas
              for l, _ in LANGS if isinstance(t.get(l), str)}
    try:
        r = script_store.update("portal", textos, pages=set(paginas) or None, keep=set(ilegibles))
    except GvoiceError as exc:
        sys.exit(exc.message("es"))
    print(f"Guiones guardados en {script_store.store_path('portal')}: "
          f"{', '.join(f'{l} {r.stored.get(l, 0)}' for l, _ in LANGS)}. "
          f"Esta vez: nuevos {len(r.new)}, cambiados {len(r.changed)}, renumerados {len(r.renumbered)}, "
          f"quitados {len(r.removed)}, sin cambios {r.unchanged}.")

    def sonido(clave):
        partes = []
        if r.words[clave]:
            partes.append(f"suena distinto: {', '.join(r.words[clave])}")
        if r.gone_words[clave]:
            partes.append(f"ya no se dice: {', '.join(r.gone_words[clave])}")
        return "; ".join(partes) or "mismos fonemas en cada palabra"

    for l, vieja, clave in r.renumbered:
        print(f"  renumerado {l} {vieja} -> {clave}")
    for l, clave in r.changed:
        nota = ""
        if l == "gl":
            nota = f": {sonido(clave)}" if clave in r.words else ": sin fonemas anteriores o nuevos que comparar"
        print(f"  cambiado {l} {clave}{nota}")
    for clave in sorted(set(r.words) - {c for l, c in r.changed if l == "gl"}):
        print(f"  fonemas ya calculados gl {clave}: {sonido(clave)}")
    for l, clave in r.removed:
        print(f"  quitado {l} {clave}")
    if r.skipped:
        print(f"  AVISO: sin guardar por clave no válida (la sección solo admite minúsculas sin tilde, cifras y "
              f"guiones): {', '.join(f'{l} {c}' for l, c in r.skipped)}")
    if ilegibles:
        print(f"  AVISO: hay guiones ilegibles; no se ha quitado nada de: {', '.join(sorted(ilegibles))}")
    if r.no_phonemes:
        n = len(r.no_phonemes)
        motivos = sorted({r.reasons[c].message("es") for c in r.no_phonemes})
        print(f"  Sin fonemas (gl): {n} {'trozo' if n == 1 else 'trozos'}: {', '.join(r.no_phonemes[:10])}"
              f"{'…' if n > 10 else ''}. Motivo: {'; '.join(motivos[:3])}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--portal", default=PORTAL); ap.add_argument("--rama", help="leer los guiones de esa rama del Portal en vez de su carpeta"); ap.add_argument("--tandas", default=DATOS); ap.add_argument("--final", default=FINAL)
    ap.add_argument("--pagina", action="append", default=[]); ap.add_argument("--write", action="store_true")
    ap.add_argument("--todo", action="store_true", help="incluir también lo que está al día")
    ap.add_argument("--guardar-guiones", action="store_true", help="copiar los guiones y sus fonemas en los datos del proyecto")
    a = ap.parse_args(argv)
    if not a.rama and not os.path.isdir(f"{a.portal}/src/data/guiones"):
        sys.exit(f"No encuentro los guiones en {a.portal}/src/data/guiones (usa --portal)")
    ilegibles = set()
    portal = leer_portal(a.portal, a.rama, ilegibles)
    est, n = leer_tandas(a.tandas)
    renum = []
    filas = [f for f in clasificar(portal, est, a.final, a.portal, renum, a.rama, a.tandas) if not a.pagina or f[0] in a.pagina]
    cuenta = {}
    for slug, clave, l, e, _ in filas:
        cuenta.setdefault((slug, e), set()).add(clave)
    print(f"Portal{(' (rama ' + a.rama + ')') if a.rama else ''}: {len(portal)} trozos en {len({s for s, _ in portal})} páginas. Próxima tanda: {n}.")
    for (slug, e), cl in sorted(cuenta.items()):
        if e not in ("al-dia", "en-final") or a.todo:  # sin-comprobar sale siempre
            print(f"  {e:8} {slug}: {', '.join(sorted(cl))}")
    sel = [f for f in filas if a.todo or f[3] in ("nuevo", "cambiado")]
    claves = sorted({(s, c) for s, c, *_ in sel})
    for slug, l, clave, viejo, e in renum:
        print(f"  renumerado {slug}/{l}: {clave} está en final/ como {viejo}-…wav ({'texto cambiado: se regenera' if e == 'cambiado' else 'mismo texto: basta renombrar en el Portal'})")
    h = huerfanos(portal, a.final) if os.path.isdir(a.final) else []
    if h:
        print(f"  huérfanos en final/ (página o sección que el Portal ya no tiene): {len(h)}; p. ej. {', '.join(h[:5])}")
    print(f"A generar: {len(claves)} trozos, {len(sel)} audios.")
    pend = [f for f in filas if f[3] == "en-lista"]
    if pend:
        print(f"Ya en una lista de tanda pero SIN audio: {len({(f[0], f[1]) for f in pend})} trozos, {len(pend)} audios (lánzalos con la cadena de esa lista; no se reescriben).")
    if a.write and sel:
        for l, pre in LANGS:
            with open(f"{a.tandas}/{pre}{n}.tsv", "w", encoding="utf-8") as fh:
                for slug, clave, ll, e, tx in sel:
                    if ll == l:
                        fh.write(f"{slug}\t{clave}\t{norm(tx)}\n")
        print(f"Escritas {', '.join(f'{p}{n}.tsv' for _, p in LANGS)} en {a.tandas}. Nada lanzado.")
    if a.guardar_guiones:
        guardar_guiones(portal, a.pagina, ilegibles)
    return 0


if __name__ == "__main__":
    sys.exit(main())
