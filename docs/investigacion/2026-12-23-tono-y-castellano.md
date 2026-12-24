# Tono controlado y castellano más claro (2026-12-23)

Encargo de la persona: castellano más claro y limpio, un «tono» por contexto sin saltos entre audios, y un método
que lo controle. Datos y scripts en `<datos>/proyectos/portal/escucha/tono-2026-12-23/`.

## Qué le pasaba al castellano

Medianas sobre los audios aprobados de `final/` (139 es, 139 en, 140 gl):

| Medida | es | en | gl |
|---|---|---|---|
| Salto de tono dentro de una página, mediana / máximo (semitonos) | 1,3 / 3,6 | 0,9 / 1,6 | 0,9 / 1,6 |
| Presencia 2-5 kHz frente a 100-1000 Hz (dB) | −20,65 | −18,95 | — |
| Pausa interna máxima (s) | 1,82 | 1,25 | 1,62 |

La presencia compara idiomas con fonemas distintos: es orientativa. Peor caso: `equipo/04-unete` (216 Hz) y
`equipo/01-cabecera` (199 Hz) frente a 184 Hz de mediana, la página que la persona ya oyó como «otra voz».

## Prueba de recetas

Siete recetas, tres textos y dos semillas (7 y 11): 6 tomas por receta. «Baile» = desviación del tono entre tomas.

| Receta | Baile (st) | Pausa máx. (s) | Presencia (dB) | NISQA medio / peor |
|---|---|---|---|---|
| A: 0.6B, huella, t 0,9 (la de hoy) | 0,60 | 1,01 | −20,2 | 4,64 / 4,12 |
| B: 0.6B, huella, t 0,6 | 0,99 | 2,70 | −21,4 | 4,81 / 4,56 |
| C: 0.6B, muestra, t 0,9 | 0,45 | 0,62 | −21,5 | 4,81 / 4,49 |
| D: 1.7B, huella, t 0,9 | 0,42 | 0,91 | −20,9 | 4,85 / 4,20 |
| E: 1.7B, muestra, t 0,9 | 0,61 | 0,82 | −21,6 | 4,78 / 4,19 |
| **F: 1.7B, muestra, t 0,6** | **0,30** | **0,58** | −21,8 | 4,83 / **4,67** |
| G: 1.7B, muestra de cabecera, t 0,6 | 0,49 | 0,18 | −21,7 | 4,85 / 4,37 |

- **La muestra manda en el estilo:** G copia el ritmo de su clip (3,15 palabras/s) y casi no hace pausas. Cambiar el
  clip cambia el tono; la huella (`--ref-spk`) mantiene la voz.
- **Bajar solo la temperatura no basta** (B empeora): hace falta la muestra.
- **La muestra también copia lo apagado.** Con el clip ecualizado (`ref/clara.wav`), las 9 frases de P-cd3xz3 suben de
  −21,6 a −19,1 dB de presencia, y 17 de 18 tomas (dos muestras, semilla 7) entran en los límites a la primera.

El filtro completo solo se ha pasado a las tomas de P-cd3xz3, no a las 42 de esta tabla (se paró a mitad por
duración); con 6 tomas por receta, las diferencias pequeñas no significan nada.

### Ampliación con 24 tomas por receta (2026-12-24)

Para P-hwnbx4 se grabaron seis semillas más por texto con A y F (3, 5, 13, 21, 23 y 29); todo en
`escucha/social-2027-01-hwnbx4/parejas/` (`mas.sh`, `varia.py`, `criba.sh`).

| Medida | A | F |
|---|---|---|
| Salto medio de tono entre dos tomas de la misma frase (st) | 0,71 | 0,47 |
| Salto máximo (st) | 2,26 | 1,51 |
| Tomas sin defectos en la criba (cortes, chasquidos, tono y NISQA) | 5 de 24 | 17 de 24 |

- **La mejora del tono es menor que la de la tabla de arriba:** un tercio, no la mitad, y no es segura (permutación,
  p ≈ 0,10; el intervalo del 95 % del cociente F/A va de 0,42 a 1,17). En `guia` no mejora (0,46 → 0,56).
- **Lo que sí cambia mucho es cuántas tomas valen.**
- **Con F, las semillas 7 y 11 dan chasquidos** (5 de 6 tomas; con las otras seis, 2 de 18). Conviene no empezar por ellas.

## Método propuesto

Un **tono** es una carpeta con cuatro cosas: clip de referencia de la misma voz (15-20 s, limpio, ecualizado y
aprobado de oído), su texto exacto, el muestreo fijo (modelo, temperatura) y sus límites medibles.

1. Se elige o graba el clip del tono y la persona lo aprueba. Es lo único que se decide de oído cada vez.
2. Se genera todo un guion con ese clip, un solo modelo y una sola temperatura; la semilla solo cambia si algo falla.
3. Filtro de siempre (texto, ruido, cortes) **más el control de tono** (`control_tono.py`): ±1 st respecto del clip,
   2,2-3,1 palabras/s, pausa interna ≤ 1 s, melodía de 3,5-8,5 st.
4. Se elige la serie más pareja, no la mejor toma suelta, y se iguala el nivel de cada frase (`monta.py`).
5. Una toma buena puede ser el clip del tono siguiente, siempre comparada con la huella original para no derivar.

## Lo que enseñó el primer montaje

- **NISQA puntúa peor lo que suena más alto.** La misma toma, solo con más volumen, pasa de 4,67 (a −23 LUFS) a 3,85 (a
  −16). Los límites se calibraron con audios a unos −23 LUFS: `juzga.sh` mide ya una copia a ese nivel. El
  filtro de siempre hacía lo mismo y ya está arreglado (ver «El filtro, a volumen fijo»).
- **El limitador resta calidad** (hasta 0,16 de NISQA a igual volumen): `monta.py` solo aplica ganancia y se queda en unos −18 LUFS.
- **El reconocedor pierde el final en audios de más de un minuto:** el montaje se juzga frase por frase, cortada del
  archivo unido, más los cortes sobre el conjunto.
- Los límites de ritmo son para tomas sin recortar; con los bordes recortados la misma toma sube unas 0,3 palabras/s.
- Resultado de P-cd3xz3: 9 de 9 frases pasan, desviación de tono entre frases de unos 0,3 st y saltos de menos de 1 st.
  Hicieron falta 24 tomas para 9 frases, casi todas repetidas por chasquidos o por elegir la serie más pareja.

### El inglés, con el mismo método

Misma huella, clip propio en inglés (19,5 s de un audio ya aprobado) y temperatura 0,6. Entre frases: desviación 0,18 st y salto
máximo 0,61 st. 33 tomas para 9 frases.

- El límite de ritmo del castellano no vale tal cual: 22 audios ingleses aprobados van de 2,7 a 3,1 pal/s, y las frases 3 y 8 se
  quedaron en 3,3-3,4 (toma sin recortar) con cinco semillas cada una. La semilla no frena una frase; está por oír si molesta.
- El filtro rechazaba «a hundred and seventy» porque el reconocedor escribe «170». Ahora, si hay cifras y no casa, transcribe
  otra vez sin permitirlas.

### Dos eses que se funden

La persona aprobó los dos idiomas salvo «nuestros son»: la voz dice una sola ese (95 ms) para las dos palabras, y pasó igual en
las 6 tomas con el texto tal cual. El filtro no lo ve, porque el reconocedor escribe bien las dos palabras. Con una coma escrita
solo para el motor salen dos eses en las 4 tomas; el silencio que añade (~220 ms) se recorta a ~100 ms. `junta.py` mide la
separación. Pendiente: avisar en el guion de una palabra acabada en «s» seguida de otra que empieza por «s».

## Tonos que hacen falta

Deducidos de los guiones de social-manage, video-generator, music-generator y el Portal; ninguno tiene catálogo.

| Tono | Para qué | Ritmo |
|---|---|---|
| `lectura` | Páginas del Portal | el actual |
| `cuenta` | Presentación, taller, devlog: primera persona, tranquilo, humor seco | 2,5-2,8 |
| `guia` | Tutorial y demo: instrucciones claras | 2,3-2,6 |
| `dato` | Versiones, cifras, interno: sobrio | 2,5-2,8 |
| `sereno` | Comercial, sin sonar a anuncio | 2,2-2,5 |

Los ritmos por tono son una propuesta por validar; solo `cuenta` se ha probado (P-cd3xz3).

Aprobados por la persona el 2026-12-23 (Q-40) y consultados ese día a social-manage (P-p4xmyh), video-generator (P-7twa5d) y
music-generator (P-b6ap4x) antes de grabar los clips.

### Lo que contestaron (2026-12-23)

- **social-manage** (P-p4xmyh, cerrada): sirven los cinco y no falta ninguno. `cuenta` para presentación, taller y Tarkor; `guia` para
  demos y tutoriales; `dato` para versiones y cifras; `sereno` para comerciales de galivelop.com; `lectura` no lo usan. Primero `cuenta`
  y `guia`. Cada pedido llevará la línea `tono: …`. Calculan la duración con el ritmo más 1,2 s entre frases y piden los ritmos
  definitivos cuando estén validados.
- **music-generator** (P-b6ap4x): sirven los cinco. Propone, sin haberlo oído con la voz: `lectura` sin música; `cuenta` lo-fi a 70-80
  BPM; `guia` colchón y arpegio escaso a 70-80; `dato` colchón con pulso hacia 80; `sereno` vals hacia 92. Baja la música quien monta,
  18 LU por debajo de la voz. Le ayuda recibir el tono, el texto, la frase importante, la duración total del vídeo y si habrá golpes.
- **video-generator** (P-7twa5d, cerrada): sirven los cinco. `cuenta` para presentación y taller; `guia` para demo y tutorial; `dato` para
  versión, cifra e interno; `sereno` para comercial y marca; `lectura` no la usan. Un solo archivo por vídeo, con sus pausas. Los
  tiempos por frase son imprescindibles; los de cada palabra ayudarían, en un archivo aparte. Se ajusta la imagen, no la voz.

## La receta, en el generador del Portal

Desde el 2026-12-23 (Q-39) `tandas/lote.py` usa por defecto la receta aprobada (`RECETA=clara`). `RECETA=huella` recupera la de antes
para seguir una tanda ya empezada, como la del vídeo de apertura (P-y9gw47). Cada tanda apunta la suya en `receta.txt` y el
generador se niega a mezclarlas, porque no suenan igual. Por lo mismo, un trozo nuevo dentro de una página vieja del Portal puede
notarse: esa página se regenera entera o sigue con la receta vieja.

Prueba con tres trozos de `galivelop-shared-dealer` ya publicados: `01-cabecera` y `04-afondo` pasan con una y dos tomas, y la
persona los oye mejor que los viejos (la presencia sube menos de 1 dB). `06-avance`, de 86 palabras, dio chasquidos en las 4 tomas
enteras; en partes de 35 palabras como máximo pasó con 4 tomas para 3 partes. Es el valor por defecto con `clara`.
Entre su primera y su segunda parte el tono saltaba 1,2 st, por encima del límite de 1 del método. Desde entonces `lote.py` mide el
tono de cada parte (`tandas/f0.py`) y, si dos seguidas se separan más de `SALTO_ST` (1), repite la que más se aleja del clip. Con
tres tomas más de la primera parte, el salto máximo queda en 0,73 st. La persona lo aprobó de oído ese mismo día.

## El filtro, a volumen fijo

Desde el 2026-12-23, `verif/nisqa_eval.py` y su copia de `<datos>/engine/verif/` miden NISQA sobre una copia a −23 LUFS, la mediana de los
castellanos aprobados (−23,3). La misma toma a −23,5 y a −16,5 LUFS da ahora 5,083 y 5,082.

Los límites no cambian. Repetidos con los 593 tramos del corpus de juicios, ya igualados, el percentil 5 de los aprobados sale casi
igual (`mos:media` 4,34 en vez de 4,35; `col:media` 4,25). Los 73 gallegos rechazados siguen rechazados. De 48 castellanos aprobados
pasan 41 en vez de 43: `galivelop-workflow/01-cabecera` y `toveriai/07-avance` se quedan a 0,004 de `col:media`. Los rechazados por la
interpretación siguen pasando NISQA (9 de 10), como antes: NISQA no mide la interpretación.

## Fuentes

- Clonado con muestra o solo huella: <https://deepwiki.com/dffdeeq/Qwen3-TTS-streaming/3.3-voice-cloning-modes>
- Riesgo de titubeos copiados y cortes: <https://github.com/QwenLM/Qwen3-TTS/discussions/279>
- Voces propias con temperatura 0,7: <https://lucumr.pocoo.org/2026/10/29/qwen3-custom-voices/>
