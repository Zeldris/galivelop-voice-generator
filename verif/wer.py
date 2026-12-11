"""WER del texto del ASR contra el guion, con la normalización por lengua (cifras, siglas, b=v, nombres partidos).
Solo biblioteca estándar.

Copiado de <datos>/engine/verif/verif.py (sha256 77f00b7a, 2026-12-10)."""
import re
import unicodedata

_U = "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve".split()
_D = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
_C = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos", 7: "setecientos", 8: "ochocientos", 9: "novecientos"}
def _es_num(n):
    if n < 30: return _U[n]
    if n < 100: return _D[n // 10] + ("" if n % 10 == 0 else " y " + _U[n % 10])
    if n == 100: return "cien"
    if n < 1000: return _C[n // 100] + ("" if n % 100 == 0 else " " + _es_num(n % 100))
    if n < 10000: return ("mil" if n // 1000 == 1 else _U[n // 1000] + " mil") + ("" if n % 1000 == 0 else " " + _es_num(n % 1000))
    return str(n)
def _es_cifras(m):
    partes = re.split(r"([.,])", m.group(0))
    return " ".join({".": "punto", ",": "coma"}.get(x) or _es_num(int(x)) for x in partes)
_LET = dict(zip("ABCDEFGHIJKLMNÑOPQRSTUVWXYZ", "a be ce de e efe ge hache i jota ka ele eme ene eñe o pe cu erre ese te u uve uvedoble equis igriega zeta".split()))
def _es_siglas(m): return " ".join(_LET[c] for c in m.group(0))
_EU = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_ED = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
def _en_num(n, año=False):
    if año and 2010 <= n <= 2099: return "twenty " + _en_num(n % 100)
    if n < 20: return _EU[n]
    if n < 100: return _ED[n // 10] + ("" if n % 10 == 0 else " " + _EU[n % 10])
    if n < 1000: return _EU[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _en_num(n % 100))
    if n < 10000: return _EU[n // 1000] + " thousand" + ("" if n % 1000 == 0 else " " + _en_num(n % 1000))
    return str(n)
def _en_cifras(m):
    x = m.group(0).replace(",", "")
    if "." in x: return " point ".join(" ".join(_EU[int(c)] for c in p) if i else _en_num(int(p)) for i, p in enumerate(x.split(".")))
    return _en_num(int(x), año=len(x) == 4)
_GU = "cero un dous tres catro cinco seis sete oito nove dez once doce trece catorce quince dezaseis dezasete dezaoito dezanove".split()
_GD = {2: "vinte", 3: "trinta", 4: "corenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "oitenta", 9: "noventa"}
_GC = {1: "cento", 2: "douscentos", 3: "trescentos", 4: "catrocentos", 5: "cincocentos", 6: "seiscentos", 7: "setecentos", 8: "oitocentos", 9: "novecentos"}
def _gl_num(n):
    if n < 20: return _GU[n]
    if n < 100: return _GD[n // 10] + ("" if n % 10 == 0 else " e " + _GU[n % 10])
    if n == 100: return "cen"
    if n < 1000: return _GC[n // 100] + ("" if n % 100 == 0 else " " + _gl_num(n % 100))
    if n < 10000: return ("mil" if n // 1000 == 1 else _GU[n // 1000] + " mil") + ("" if n % 1000 == 0 else " " + _gl_num(n % 1000))
    return str(n)
def _gl_cifras(m):
    partes = re.split(r"([.,])", m.group(0))
    return " ".join({".": "punto", ",": "coma"}.get(x) or _gl_num(int(x)) for x in partes)
def norm_words(t, lang=None):
    """`lang` (es, en, gl): las cifras del ASR pasan a palabras en esa lengua (y en es las siglas a letras)."""
    if lang == "gl":
        t = re.sub(r"\d+(?:[.,]\d+)*", _gl_cifras, t)
    if lang == "en":
        t = re.sub(r"\d+(?:,\d{3})*(?:\.\d+)*", _en_cifras, t)
    if lang == "es":
        t = re.sub(r"\d+(?:[.,]\d+)*", _es_cifras, t)
        t = re.sub(r"\b[A-ZÑ]{2,4}\b", _es_siglas, t)
    t = t.lower()
    t = t.replace("ñ", "\0")
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("\0", "ñ")
    t = re.sub(r"[^\w\s]|_", " ", t)
    # b = v (2026-11-30): en gallego y en castellano suenan igual; el ASR gl escribe «Galibelop» por «Galivelop»
    t = t.replace("v", "b")
    # segunda forma do artigo (gl): "comprobar a man" = "comprobala man"; se normalizan as dúas igual
    t = re.sub(r"\b(\w+)r (o|a|os|as)\b", r"\1l\2", t)
    return t.split()


def align(ref, hyp):
    """Levenshtein con retroceso. Devuelve lista de (op, ref_idx, hyp_idx): ok/sub/del/ins."""
    n, m = len(ref), len(hyp)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1): D[i][0] = i
    for j in range(m + 1): D[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = 0 if ref[i - 1] == hyp[j - 1] else 1
            D[i][j] = min(D[i - 1][j - 1] + c, D[i - 1][j] + 1, D[i][j - 1] + 1)
    i, j, ops = n, m, []
    while i or j:
        if i and j and D[i][j] == D[i - 1][j - 1] + (0 if ref[i - 1] == hyp[j - 1] else 1):
            ops.append(("ok" if ref[i - 1] == hyp[j - 1] else "sub", i - 1, j - 1)); i -= 1; j -= 1
        elif i and D[i][j] == D[i - 1][j] + 1:
            ops.append(("del", i - 1, None)); i -= 1
        else:
            ops.append(("ins", None, j - 1)); j -= 1
    return ops[::-1]


# Nombres partidos o juntados (2026-12-01): el ASR escribe «Open Code» por «OpenCode», «o Lama» por «Ollama» o «Toberiai» por
# «to Veri AI». Antes del WER, 2-3 palabras seguidas de un lado que juntas son (con _k) una palabra del otro lado se cuentan
# como esa palabra. Solo quita errores de ortografía del ASR; lo mal leído sigue sin casar.
def _k(w): return w.replace("h", "").replace("ll", "l").replace("w", "b").replace("y", "i").replace("k", "c")
def _junta(ws, otros):
    dic = {_k(w): w for w in otros}; out, i = [], 0
    while i < len(ws):
        for n in (3, 2):
            if i + n <= len(ws) and _k("".join(ws[i:i + n])) in dic: out.append(dic[_k("".join(ws[i:i + n]))]); i += n; break
        else: out.append(dic.get(_k(ws[i]), ws[i])); i += 1
    return out
def wer_report(orig, hyp, lang=None, min_run=3):
    ref, hy = norm_words(orig, lang), norm_words(hyp, lang)
    hy = _junta(hy, ref); ref = _junta(ref, hy)
    ops = align(ref, hy)
    s = sum(o[0] == "sub" for o in ops); d = sum(o[0] == "del" for o in ops); i = sum(o[0] == "ins" for o in ops)
    wer = (s + d + i) / max(1, len(ref))
    runs, cur = [], []
    for o in ops + [("end", None, None)]:
        if o[0] == "del":
            cur.append(ref[o[1]])
        else:
            if len(cur) >= min_run:
                runs.append(" ".join(cur))
            cur = []
    subs = [[ref[o[1]], hy[o[2]]] for o in ops if o[0] == "sub"]
    dels = [ref[o[1]] for o in ops if o[0] == "del"]
    return {"wer": round(wer, 4), "ref_words": len(ref), "sub": s, "del": d, "ins": i,
            "omitted_runs": runs, "substitutions": subs, "deleted_words": dels}
