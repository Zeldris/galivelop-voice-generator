# Auditoría fonética del gallego (versión 0.5.0)

Fecha: 2026-12-01. Estado: investigación previa a `gvoice/phonetics/gl.json` y al script de auditoría. Solo se escribe
aquí; no hay código. Todo lo que no se pudo confirmar en una fuente va marcado **sin confirmar**.

Objetivo: comparar lo que debería sonar (guion pasado a fonemas) con lo que suena (reconocedor de fonemas sobre el
audio) e informar por trozo de la regla incumplida y el segundo.

## 1. Reglas fonéticas del gallego normativo

Fuente primaria: RAG-ILG, *Normas ortográficas e morfolóxicas do idioma galego* (edición de 2012/2013 con las
modificaciones de 2003), PDF oficial
<https://publicacions.academia.gal/index.php/rag/catalog/download/252/248/152?inline=1>. Los símbolos del PDF están en
un alfabeto fonético antiguo: `[S]`=/ʃ/, `[N]`=/ŋ/, `[!]`=/ɲ/, `[T]`=/θ/, `[¥]`=/ʎ/ (se transcriben aquí a IPA). Las
citas de la norma salen de la extracción de texto del PDF; las páginas citadas son de esa edición. Complemento (no
normativo): Wikipedia, [Galician phonology](https://en.wikipedia.org/wiki/Galician_phonology).

| # | Patrón ortográfico | Fonema esperado | Error típico de un hablante castellano | Fuente |
|---|---|---|---|---|
| 1 | `x` (xente, peixe, caixa, hoxe) | /ʃ/ siempre, fricativo prepalatal sordo | /s/, /x/ (jota) o /ks/ («haxa» sonó «gasa») | Normas, cap. de grafías: «un son prepalatal fricativo xordo [S], representado por x»; «a pronuncia é sempre [S]» |
| 1b | `x` en cultismos con `ex-`, `-xi-` (extensión, conexión, taxi) | /ks/ en posición implosiva; /ʃ/ nunca implosiva | leer /ʃ/ donde va /ks/ o al revés | Normas, cap. 2.x: «x ten o dobre valor de [ks] e [S]… [S] non pode aparecer nunca en posición implosiva» |
| 2 | `g`, `j` ante e/i (como en portugués/catalán) | **No existen en gallego normativo**: se escribe `x`. No hay /x/ (jota) | pronunciar /x/ en nombres propios o préstamos | Normas: «o galego eliminou o son sonoro»; el inventario de Wikipedia no tiene /x/ |
| 3 | `nh` (unha, algunha, ganha) | /ŋ/ (nasal velar), no /n/+/a/ ni /ɲ/ | /n/ o /nj/ | Normas, tabla de dígrafos: «nh ene hache [N]» |
| 4 | `ñ` | /ɲ/ | rara vez falla | Normas, tabla de alfabeto |
| 5 | `ll` | /ʎ/ en la norma; muchos hablantes lo realizan /ɟ/ o yeísta | /ʝ/ (yeísmo) | Normas: «ll … [ʎ] (ou [J])»; Wikipedia indica /ɟ/ |
| 6 | `gu` ante e/i (guerra, guiso); `g` ante a/o/u | /ɡ/ (la u no suena); `gü` con diéresis suena (lingüista) | pronunciar la u o debilitar /ɡ/ de forma distinta | Normas, dígrafos: «gu gue u [g]» |
| 6b | `gh` (opcional, gheada: ghato) | /h/ o similar, solo si el texto lo escribe | n/a | Normas: «Para explicitar a pronunciación con gheada utilízase o dígrafo gh» |
| 7 | `z`, `c` ante e/i | /θ/ (interdental; `[T] (ou [s])` en zonas seseantes) | /s/ si la voz es seseante (sin confirmar si `lectora-es` es de Castilla) | Normas, tabla de alfabeto |
| 8 | `ch` | /tʃ/ | rara vez falla | Normas, dígrafos |
| 9 | `s` | /s/ apical, sorda también entre vocales | sonorizar /z/ entre vocales (no es castellano estándar; sin confirmar para la voz) | Normas, alfabeto: `s [s]` |
| 10 | `e`, `o` (siete vocales /a e ɛ i o ɔ u/ con cinco letras) | abiertas /ɛ ɔ/ vs cerradas /e o/ | usar solo /e o/ (cinco vocales castellanas) | Wikipedia (Galician phonology, Vowels); Normas, cap. 2.1 |
| 11 | acento gráfico (solo agudo `´`) | marca tonicidad. **No marca el timbre**: la norma lo dice expresamente | acentuar mal palabras sin tilde (graves, esdrújulas) | Normas, 2.1: «No galego só se usa un tipo de acento gráfico, o agudo» y que no sirve para indicar vogal aberta/pechada |
| 11b | acento diacrítico (é/e, ó/o, vén/ven…) | distingue homógrafas | confundir pares | Normas, 2.x «Acento diacrítico» |
| 12 | contracciones (do, no, coa, cos, ao, ó, á, polo, nun, nunha) | formas contraídas (de+o→do). Los pares como `ó`/`á` son contracciones a+o/a+a | leer «de o», «a el», o pronunciar `ó` como /o/ átono | Normas, cap. 14.1.2.1: tabla de contracciones a, con, de, en + artículo |
| 13 | vocales átonas finales y diptongos (`ia`, `ei`, `ou`) | /ei/, /ou/ cierran; `ou` no es /o/+/u/ separado | monoptongar /ou/→/o/ | Wikipedia, Vowels (diptongos); detalle sin confirmar |
| 14 | números, siglas, cifras | pronunciación gallega de los numerales (catro, cinco, vinte…) | leer en castellano (cuatro, veinte) | **sin confirmar**; caso de normalización de texto, no de fonética |

Lo que se puede y no se puede deducir de la ortografía:

- **Se deduce con regla**: x (con la excepción 1b), nh, gu/gü, ñ, ch, rr, que el acento gráfico marca la sílaba tónica
  (Normas, cap. 2) y que hay seguridad en `s`, `z/c`.
- **No se deduce**: el timbre abierto/cerrado de e y o. La norma lo reconoce: «a maioría das palabras con e, o aberto
  non levan acento gráfico», y «non son raras as palabras que non presentan vogal aberta ou pechada de maneira uniforme
  en todo o territorio». Solo las tildes agudas dan una pista débil (Wikipedia: las vocales con tilde son
  normalmente abiertas, p. ej. *vén*, *só*; no es regla de la norma). Para /ɛ ɔ/ hace falta un diccionario o un
  transcriptor con léxico (ver §2). La auditoría no puede exigir /ɛ ɔ/ por regla de ortografía; debe hacerlo con el
  transcriptor y con tolerancia dialectal.
- **Epitran** (ver §2) mapea `é→ɛ`, `ó→ɔ` y deja `e`, `o` en /e o/: es exactamente la deducción débil anterior.

## 2. Texto a fonemas para el gallego

| Herramienta | Gallego | Licencia | Linux x86 CPU / Python | Notas |
|---|---|---|---|---|
| **Cotovía** (Universidade de Vigo + CiTIUS) | Sí, nativo. Normaliza texto y transcribe, con etiquetado | GPL 3.0 o posterior (código); cada voz tiene su licencia. Fuente: [SourceForge](https://sourceforge.net/projects/cotovia/) | Sí, C++ de consola, Linux y Windows. No es Python: se llama con `subprocess`. Estado «Beta», última versión 0.5 de 2018. | La usa Proxecto Nós para sus TTS con fonemas: el README de [Nos_TTS-sabela-vits-phonemes](https://huggingface.co/proxectonos/Nos_TTS-sabela-vits-phonemes) llama `cotovia -t3` (o `-i <entrada> -t3 -n`), exige entrada ISO-8859-1 (iconv) y borra etiquetas `#...#` y `%...%`; instala paquetes Debian `cotovia_0.5_amd64.deb` y `cotovia-lang-gl_0.5_all.deb` desde [SourceForge Debian packages](https://sourceforge.net/projects/cotovia/files/Debian%20packages/). Su código convierte `E^`/`O^` en `É`/`Ó`, lo que indica que la salida marca vocales abiertas; el alfabeto completo (SAMPA o propio) **sin confirmar** (no está documentado en las páginas leídas; hay que mirar `data/` y `VOICES_info.txt` del repo o ejecutarlo). En SteamOS (Arch, sin dpkg) habría que compilar desde el [repo Git](https://sourceforge.net/p/cotovia/code/ci/master/tree/): **sin confirmar** que compile. |
| **espeak-ng** | **No tiene gallego**: la lista de idiomas no incluye `gl`; sí `es`, `ca`, `pt`, `pt-br` ([languages.md](https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md)) | GPL 3 | Sí, y hay envoltorio Python (phonemizer) | Servir `pt` o `es` daría la x y la nh mal; no vale como fuente de verdad del gallego. Sí sirve para inglés y castellano. |
| **Epitran** `glg-Latn` | Sí, reglas ortográficas | MIT ([repo](https://github.com/dmort27/epitran)), Python 3.10+ | Sí, Python puro | Mapa verbatim ([glg-Latn.csv](https://raw.githubusercontent.com/dmort27/epitran/master/epitran/data/map/glg-Latn.csv)): `x→ʃ`, `nh→ŋ`, `gu→ɡu`, `ll→ʎ`, `ñ→ɲ`, `c,z→θ`, `é→ɛ`, `ó→ɔ`. Ojo: `gu→ɡu` (el mapa mostrado no distingue `gue/gui` de `gu` + vocal; **sin confirmar** si hay regla con contexto); sin léxico, no resuelve e/o abiertas sin tilde; sin acento tónico ni contracciones en fonemas. Es la opción sin dependencias y entra en la lógica de reglas del proyecto. Pip externo: por D1 no entra en `gvoice/`, solo en el venv. |
| **CharsiuG2P** (ByT5) | **Sin confirmar** (el README remite a una hoja de cálculo con los códigos; no se leyó) | Código MIT; licencia de los modelos sin indicar | transformers + torch | Pesado y no determinista; descartar para una auditoría de reglas. |
| **Proxecto Nós** | Sin transcriptor propio publicado: no hay repositorio de g2p en su [GitHub](https://github.com/proxectonos) (10 de 25 repos revisados); su modelo usa Cotovía | Apache-2.0 (modelos TTS) | — | Referencia: [artículo Nós](https://aclanthology.org/2022.tdle-1.6) no habla del transcriptor. |

Conclusión del apartado: para el gallego solo **Cotovía** tiene léxico y normalización reales; **Epitran** es el plan
B sin compilación, y vale como segunda opinión. La nota ISO-8859-1 es una restricción práctica (la ñ y las tildes se
convierten con `iconv`/`str.encode('latin-1')`).

## 3. Reconocedor de fonemas sobre el audio

| Modelo | Gallego | Licencia | Tamaño | Velocidad en CPU | Salida |
|---|---|---|---|---|---|
| [`facebook/wav2vec2-xlsr-53-espeak-cv-ft`](https://huggingface.co/facebook/wav2vec2-xlsr-53-espeak-cv-ft) | Multilingüe (preentrenado en 53 lenguas; ajustado en Common Voice con etiquetas fonéticas). Lista de lenguas del ajuste y presencia del gallego: **sin confirmar** | Apache-2.0 | `pytorch_model.bin` 1,26 GB (~315 M de parámetros: cálculo propio, 4 bytes por parámetro) | **Sin confirmar** (no hay cifras publicadas; XLSR-large en CPU es varias veces más lento que tiempo real en máquinas modestas; medir en la Deck) | Etiquetas fonéticas estilo IPA (el ejemplo da «m ɪ s t ɚ k w ɪ l t ɚ»); `vocab.json` de 4,6 kB. Necesita torch + transformers; audio a 16 kHz. Método: [Xu, Baevski y Auli 2021](https://arxiv.org/abs/2109.11680), reconocimiento fonémico zero-shot por mapeo de fonemas con rasgos articulatorios. |
| [Allosaurus](https://github.com/xinjli/allosaurus) | Dice cubrir ~2000 lenguas; el gallego (`glg`) **sin confirmar** (el README no lo nombra; se comprueba con `python -m allosaurus.bin.list_lang` y `list_phone --lang glg`) | GPL-3.0 | **sin confirmar** | CPU por defecto (`device_id=-1`); cifras **sin confirmar** | IPA estrecho (~230 fonemas del modelo universal `uni2005`); `--timestamp=True` da `inicio duración fonema` aproximados (CTC); opción `--emit` para sensibilidad. torch: **sin confirmar** (el README no lo lista). Licencia GPL-3.0: solo como herramienta externa, no código de `gvoice`. |
| Modelos de ASR gallego ([Nos_ASR-wav2vec2-large-xlsr-53-gl-with-lm](https://huggingface.co/proxectonos/Nos_ASR-wav2vec2-large-xlsr-53-gl-with-lm), Apache-2.0) | Sí, pero emiten **texto**, no fonemas | Apache-2.0 (Nós); [ITG/wav2vec2-large-xlsr-gl](https://huggingface.co/ITG/wav2vec2-large-xlsr-gl) es cc-by-nc-nd-4.0 | XLSR-53 large | — | No sirven para fonemas; sí para un segundo ASR. No hay modelo gallego de fonemas en el Hub (búsqueda hecha; puede haberse escapado alguno). |
| Whisper (el filtro actual) | Sí, texto | MIT | — | — | Solo texto: detecta errores indirectamente por WER. |

Limitaciones a tener en cuenta (razonamiento, no cita): un reconocedor zero-shot o de otras lenguas produce errores propios;
la discrepancia con el guion es una pista, no una prueba, y hay que calibrarla con el oído de la persona (ya previsto
en el plan: solo avisa).

## 4. Alineado (segundo de cada fonema)

- **CTC con el propio reconocedor**: los modelos wav2vec2 emiten un vector por trama; el paso es de 20 ms (inferencia
  del cociente muestras/tramas, que la [guía de torchaudio](https://docs.pytorch.org/audio/stable/tutorials/ctc_forced_alignment_api_tutorial.html)
  calcula así: `segundos = trama × muestras_por_trama / frecuencia`; el valor 20 ms es una inferencia de sus cifras, no
  una constante documentada). Con `F.forced_align(emission, targets, blank=0)` se alinean los fonemas esperados contra las
  emisiones y `merge_tokens` da los tramos. Cuidado: la guía avisa de que estas API de torchaudio quedaron
  deprecadas en la 2.8 y retiradas en la 2.9 (confusa, pues su propia ejecución usa 2.11): comprobar la versión; se
  puede reimplementar el alineado Viterbi en NumPy, que es corto.
- **Allosaurus** da marcas de tiempo por fonema reconocido directamente (aproximadas).
- **MFA (Montreal Forced Aligner)**: necesita diccionario y modelo acústico de la lengua. No encontré un modelo
  gallego oficial listado; hay un trabajo del CiTIUS que construyó modelos gallegos propios ([Furhat lip-sync](https://citius.gal/research/publications/tailoring-furhat-robotic-head-lip-syncing-to-galician-language-an-adaptation-and-evaluation-study/)),
  sin confirmar que estén publicados. Además trae Kaldi/conda: dependencia pesada. Descartado.
- **Alineado a nivel de comparación**: para el informe «regla incumplida y segundo» basta con alinear la secuencia
  esperada y la reconocida por programación dinámica (distancia de edición con costes por rasgos fonéticos) y trasladar
  el tiempo de cada fonema reconocido (que ya trae la tramas CTC) al esperado. Es biblioteca estándar pura salvo
  extraer las tramas.

## 5. Recomendación

Cadena para el gallego (todo pesado en el venv externo `<datos>/engine/verif/`, como el filtro actual):

1. **Esperado**: Cotovía (`cotovia -t3`, entrada latin-1) del texto del guion → fonemas con vocales abiertas; respaldo
   y contraste: Epitran `glg-Latn`. Las reglas (tabla §1) van como datos en `gvoice/phonetics/gl.json`
   (biblioteca estándar); la mapa Cotovía→IPA también.
2. **Reconocido**: `wav2vec2-xlsr-53-espeak-cv-ft` (Apache-2.0) sobre el audio a 16 kHz → fonemas IPA con tramas
   CTC cada 20 ms. Necesita torch y transformers (venv externo, nunca en `gvoice`). Candidato alternativo: Allosaurus
   si confirma `glg` y velocidad.
3. **Comparación**: Needleman-Wunsch/edición sobre fonemas normalizados a clases (ɛ/e y ɔ/o se tratan como una
   sola clase salvo que la persona pida estricto), con las reglas de la tabla (x, nh, ñ, gu, θ, contracciones) como
   etiquetas del fallo. Cada discrepancia sale con la regla y el tiempo (tramas × 20 ms).
4. Informe por trozo, solo aviso (el plan lo dice), a calibrar con el oído.

Para inglés y castellano después: espeak-ng sí los tiene (`en`, `es`), y el mismo reconocedor de fonemas es
multilingüe. Cambia solo el transcriptor esperado (espeak-ng vía `subprocess`, GPL: solo externo) y las reglas JSON de cada
idioma (inglés: reducción vocálica y /θ ð/; castellano: las pocas que fallen). Esfuerzo bajo si el formato de
fonemas del esperado se normaliza a IPA común. Compatibilidad exacta entre símbolos de espeak y el vocabulario del
modelo: **sin confirmar**; se mide.

## Riesgos y pendientes

- Cotovía no está en SteamOS; instalación y alfabeto de salida: confirmar en la Deck (instalar o compilar).
- Velocidad del reconocedor en la Deck, sin cifras: medir en un trozo real antes de decidir.
- Si el reconocedor distingue /ʃ/ en gallego sin haberlo visto en el ajuste: hay que probarlo con trozos buenos y con
  «haxa/gasa» antes de fiarse (calibración).
- Números y castellanismos son normalización y léxico, no fonética de la norma: tratarlos en la comparación
  de texto (ya existe el filtro WER), y definir lista de castellanismos con la persona.
- Licencias: Cotovía y Allosaurus y espeak-ng son GPL: solo como procesos externos.
