"""Reglas de texto y umbrales del filtro: pronunciación palabra a palabra, castellanización (gl) y NISQA mínimo.
Solo biblioteca estándar.

Copiado de <datos>/engine/verif/filtro.py (sha256 f7d04158, 2026-12-10)."""

# Pronunciación (2026-11-18): el WER global no ve «só ves» -> «sube» ni «botóns» -> «botuns» (7-15 %). Se mira palabra a palabra.
# Funcionales gallegas (sin tilde, como norm_words): no cuentan. «ves» NO está (verbo, cuenta); «so» sí (menos de 3 letras).
FUNC = set("a o os as un unha uns unhas e en de da do das dos por para con cos coas na no nas nos non se que si mais pero ou como moi xa seu sua seus suas meu mina teu eu ti el ela vos eles elas lle lles me te lo la los las foi ser son era eran esta estan hai ten tenen cada ata sen sobre tamen asi aqui ali onde cando todo toda todos todas este isto ese esa iso aquel aquela ao aos ca cun cunha cuns cunhas pola polo polas polos nun nunha nuns nunhas".split())
def clave(w):
    """Ortografía que el ASR escribe a su aire (h, b/v, ct/c, ll, y) no cuenta como error."""
    return w.replace("h", "").replace("v", "b").replace("w", "b").replace("ct", "t").replace("cc", "c").replace("ll", "l").replace("y", "i")
def contenido(w): return len(w) >= 3 and w not in FUNC and not any(c.isdigit() for c in w)
def lev(a, b):
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        c = [i]
        for j, y in enumerate(b, 1): c.append(min(p[j] + 1, c[-1] + 1, p[j - 1] + (x != y)))
        p = c
    return p[-1]
def solo_vocal(a, b):
    """Misma longitud y solo cambian vocales («botóns» -> «botuns»): lo que hace una voz que pronuncia mal la vocal."""
    return len(a) == len(b) and a != b and all(x == y or (x in "aeiou" and y in "aeiou") for x, y in zip(a, b))
# Calibrado el 2026-11-18 con voz humana gallega (calib/, 30 audios, whisper-medium; 2 rechazados = 6,7 %) y los 3 de gl-matcha/pasan
# rechazados de oído. GRAVE: palabra de contenido sustituida con distancia (claves) >= 50 % de su longitud o borrada sin que otra
# palabra del ASR la contenga (el ASR pega palabras: «cos necesarias» -> «necesariascos»); en humano solo 2 de 30 (nombres y una
# frase mascullada). VOCAL: >= 2 sustituciones de contenido que solo cambian una vocal; en humano el máximo es 1 por audio.
PRON_DIST, PRON_VOCALES = 0.5, 2
def partido(a, hyp):
    """Nombre que el ASR parte en dos o tres palabras («Orienteed» -> «Oriente Eid»): vale si alguna racha de 2-3 palabras
    seguidas del ASR, juntas, queda a <= 25 % de distancia (claves) de la palabra del guion (2026-11-30)."""
    if not hyp: return False
    ca = clave(a)
    for n in (2, 3):
        for i in range(len(hyp) - n + 1):
            j = clave("".join(hyp[i:i + n]))
            if abs(len(j) - len(ca)) <= len(ca) // 4 and lev(ca, j) / max(len(ca), len(j)) <= 0.25: return True
    return False
def fundido(a, hyp):
    """Lo contrario de partido: el ASR junta varias palabras del guion en una («to Veri AI» -> «Toberiai»). Una palabra
    omitida vale si está, a <= 25 % de distancia (claves), dentro de una palabra más larga del ASR (2026-11-30)."""
    ca = clave(a)
    if not hyp or len(ca) < 3: return False
    for h in hyp:
        ch = clave(h)
        if len(ch) <= len(ca): continue
        if any(lev(ca, ch[i:i + len(ca)]) / len(ca) <= 0.25 for i in range(len(ch) - len(ca) + 1)): return True
    return False
def pronunciacion(w, hyp=None):
    subs = [(a, b) for a, b in w["substitutions"] if contenido(a) and not partido(a, hyp)]
    todas = [b for _, b in w["substitutions"]]
    graves = [f"{a}->{b}" for a, b in subs if lev(clave(a), clave(b)) / max(len(clave(a)), len(clave(b))) >= PRON_DIST]
    graves += [f"{a}->(nada)" for a in w["deleted_words"] if contenido(a) and not any(a in h for h in todas) and not fundido(a, hyp)]
    vocal = [f"{a}->{b}" for a, b in subs if solo_vocal(clave(a), clave(b))]
    m = []
    if graves: m.append("pronunciación: " + ", ".join(graves))
    if len(vocal) >= PRON_VOCALES: m.append("vocales cambiadas: " + ", ".join(vocal))
    return m
# CASTELLANIZA (2026-11-30): Qwen con lectora-es lee «xusto» como «justo» y «unha» como «uña»; el ASR gallego lo
# escribe así, pero lev es pequeño y la regla de pronunciación no salta. Solo en gallego (no con el ASR de castellano).
CAST = [("x", "j"), ("x", "s"), ("x", "ch"), ("x", "g"), ("x", "y"), ("nh", "ñ"), ("nh", "n")]
def castellaniza(w):
    m = [f"{a}->{b}" for a, b in w["substitutions"] if any(x in a and a.replace(x, y) == b for x, y in CAST)]
    return ["castellanizada: " + ", ".join(m)] if m else []
# NISQA: percentil 5 del castellano aprobado (corpus/juicios.csv, 2026-11-18); rechaza los 73 gallegos rechazados de oído.
NISQA_MIN = {("mos", "media"): 4.35, ("mos", "peor"): 3.30, ("dis", "media"): 4.13, ("dis", "peor"): 3.19, ("col", "media"): 4.25}
