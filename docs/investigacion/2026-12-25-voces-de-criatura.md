# Voces de criatura que narran en castellano (P-y9gw47, 2026-12-25)

**Pregunta:** ¿cómo se consigue una voz de orco (y después de demonio, duende o gigante) que narre y actúe en castellano de
España, se pueda publicar y salga de la Steam Deck o de una GPU alquilada un rato?

**Contexto:** cinco rondas del narrador orco rechazadas de oído el 2026-12-25 (Q-55 a Q-58): voz latina y limpia, «Darth
Vader», «fumetas», «personas mayores», «robotiza». La persona no se graba.

Marcas: **Oficial** (creador, licencia, artículo) · **Comunidad** · **Estimación** (deducción, sin medir) · **No encontrado**.
Las páginas se leyeron con una herramienta que resume: antes de pagar o publicar, leer la licencia en el original.

## Resumen

1. **Una voz de criatura son tres cosas: garganta, acento e interpretación.** Las cinco rondas cambiaron la garganta sobre
   una lectura tranquila de persona. El oficio lo hace al revés: parte de una interpretación que ya suena a criatura y la
   procesa poco.
2. **La interpretación puede salir del propio motor.** Los orcos aprobados nacieron de una descripción, sin conversión. Falta
   pedirles que hablen con fuerza en vez de gritar, y quedarse con las tomas que dicen las zetas.
3. **Orden de prueba:** A, criba de orcos hablados y clonado con la mejor toma; B, ZONOS3-Mini, que admite fonemas; C,
   ElevenLabs, para llegar al 31 de diciembre si A y B fallan.
4. No encontrado: un motor de uso comercial que demuestre a la vez garganta de criatura, zeta castellana e interpretación.
   Hay que oírlo.

## El método, igual para cualquier criatura

1. **Ficha:** quién es, tamaño, edad «en plena fuerza», ánimo y manera de hablar. Un demonio o un duende cambian la ficha.
2. **Diseño:** muchas tomas cortas **habladas y proyectadas** con el modelo que diseña voces. Ni grito ni susurro: el clon
   hereda la manera de hablar de su referencia.
3. **Criba automática:** zetas, texto, cortes, calidad y «orco, no anciano» (abajo). La persona oye solo dos o tres.
4. **Clonado con códigos:** la toma elegida, con su texto, es la referencia de todas las frases. Copia garganta, acento y
   actitud a la vez; con el lector castellano ya copió acento y voz. Una referencia por ánimo.
5. **Acabado suave, solo si hace falta:** tamaño, aspereza regular y gruñidos **entre** frases, no debajo del habla.

El diseño seguido de clonado es el flujo que documenta el propio Qwen3-TTS (Oficial,
[README](https://github.com/QwenLM/Qwen3-TTS), Apache-2.0).

### Lo que dice el oficio

- David Farmer (El Señor de los Anillos) alterna animal y humano **en secuencia**, evita bajar o ralentizar mucho porque quita
  energía, y si algo no funciona suele cambiar la base (Oficial, [entrevista](https://designingsound.org/2010/09/30/david-farmer-special-the-lord-of-the-rings-exclusive-interview/) y
  [otra](https://designingsound.org/2010/09/03/david-farmer-special-exclusive-interview/)).
- Los orcos de Los Anillos de Poder se doblaron enteros y llevan «un poco de cambio de tono» (Oficial,
  [SlashFilm](https://www.slashfilm.com/1065447/the-rings-of-power-supervising-sound-editor-reveals-motifs-and-behind-the-scenes-secrets-exclusive-interview)).
- Lo áspero se percibe más grande y agresivo ([Anikin 2021](https://doi.org/10.1098/rspb.2021.0872)) y la aspereza que asusta
  modula entre 30 y 150 Hz ([Arnal 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4562283)) (Oficial).

### Orco o anciano ronco: lo que tiene que medir el filtro

El filtro dio por buenas las rondas 4 y 5 y el oído no. La aspereza sola no los separa: la tienen los dos. Rasgos (Estimación,
apoyada en [PMC10339270](https://pmc.ncbi.nlm.nih.gov/articles/PMC10339270) para la voz mayor); los umbrales no están
publicados y se calibran con las cuatro voces aprobadas frente a `escucha5/` y `escucha6/`:

| Rasgo | Orco | Anciano o lector tranquilo |
|---|---|---|
| Esfuerzo (energía de 1-5 kHz frente a 0-1 kHz) | alto | bajo |
| Sílabas por segundo, sin pausas | 3,5-5 | menos, con pausas largas |
| Temblor de tono e intensidad (3-12 Hz) | bajo | alto |
| Aspereza | regular (subarmónicos) | al azar, con soplo |
| Formantes | bajos (garganta larga) | normales |

### Acabado por criatura (Estimación, sin oír; siempre por debajo de lo rechazado)

| Criatura | Formantes | Tono | Aspereza | Capas |
|---|---|---|---|---|
| Orco | ×0,88-0,93 | 0 a -2 st | f0/2, 30-50 % | gruñido de animal en las pausas |
| Demonio | ×0,85-0,90 | -2 a -4 st | f0/3, 20-40 % | copia una octava abajo muy baja, susurro |
| Duende | ×1,12-1,20 | +3 a +5 st | a ratos | risas y chasquidos en las pausas |
| Gigante | ×0,78-0,85 | -3 a -5 st | 10-30 % | respiración grave entre frases |

La aspereza regular se hace con ANGUS (Oficial, [arXiv 2008.11241](https://arxiv.org/abs/2008.11241)), que cabe en la
biblioteca estándar.

## Resultado del camino A (2026-12-26, medido y oído)

- **La ficha se escribe en español.** Con fichas en inglés, 0 de 16 tomas dicen las zetas; con fichas en español que las
  piden, 8 de 44. Muestra pequeña, pero la criba tiene que contar con una toma buena de cada cinco o seis.
- **El clon conserva el acento** de la referencia (zetas en los 26 clones, con algún fallo suelto) y **también su fuerza**:
  pierde entre 1 y 5 dB. Una referencia de -9 dB da un lector tranquilo; una de -3 dB da clones de -4,6 a -6,6 dB.
- **Elegir la referencia por zetas y por fuerza (≥ -4 dB)**, no solo por zetas. Las dos elegidas quedan cerca de `orco-1` en
  garganta (19-20 cm frente a 20,7), aspereza (HNR 5-7 dB frente a 5,5) y pecho.
- Coste: 40 tomas de 12 s en unos 10 minutos de GPU, y 18 clones en otros 10.

- **Oído (Q-59):** la actuación vale («muy bien entonada, sabe acentuar y darle vida»), pero es un humano «shakespeariano», no
  un orco. Falta la garganta.
- **La medida que faltaba, el tamaño:** nada de lo rechazado en siete rondas pasa de 19,4 cm de garganta (`talla.py`); `orco-1`
  mide 20,7 y su versión grave 24,2. Una persona, unos 17. El filtro de criatura tiene que pedir ≥ 20,5 cm además de fuerza.
- **Garganta de criatura (medido, sin oír, Q-60).** Funciona agrandar el cuerpo entero (`cuerpo.py`: garganta, tono y ritmo a
  la vez, ×1,25) sobre la actuación ya buena, con gruñido solo en las sílabas fuertes: 22 cm. Y funciona dar esa toma agrandada
  como referencia: los 12 clones salen con 22-23 cm sin efecto, aunque el gruñido no se copia y se añade después.
- **Pedir un monstruo con palabras no funciona:** 16 tomas de dos fichas («bestia», «monstruo») salen con 14-19 cm, alguna
  aguda. El tamaño entra por la referencia, no por la descripción.
- **Tope del gruñido:** 0,9 por las palabras (con 1,1 se pierden), pero a 0,9 suena sucio: usar 0,3.

## Calidad de estudio (2026-12-26)

La persona aceptó el tipo de voz, pero sonaba sucia y mal grabada. Causas medidas:

- **Sucia:** el gruñido por efecto (0,9) subía la aspereza del 14 al 33 %; una grabación real de estudio da un 10,6 %.
- **Mal grabada:** el motor saca 24 kHz y sus agudos acaban en 10-11 kHz; la grabación real llega a 23 kHz.

Método, en `<datos>/proyectos/tarkor/narrador-2026-12-25/estudio/`:

1. **Referencia limpia y ya grande.** El clon copia limpieza, garganta y fuerza de su referencia: con una gruñona hereda la
   suciedad; con `refs/orco-l1` y `orco-l2` sale con 21-23 cm de garganta sin agrandarlo después.
2. **Revelar a 48 kHz** los códigos originales del motor (`--dump`, `codes-full.bin`) con `<datos>/engine/codec48/decodifica.py`:
   decodificador [takuma104/Qwen3-TTS-Tokenizer-12Hz-48kHz](https://huggingface.co/takuma104/Qwen3-TTS-Tokenizer-12Hz-48kHz)
   (Apache-2.0). Es la misma toma con los agudos hasta 14-17 kHz y menos ruido de fondo.
3. **Limpiar** el ruido entre armónicos (`limpia.py`) y **mezclar** (`master.py`): gruñido 0,3, compresión suave, sala de 0 a 0,07.

- Límites: la sala a 0,13 tapa zetas (de 10/10 a 8/10). `talla.py` se engaña con un realce en 3 kHz: medir la garganta antes de
  la mezcla. El gruñido por efecto también engaña a la medida del tono.
- Resultado: aspereza del 13 y el 16 %, HNR de 6,8 y 7,4 dB (antes 4,1 y 4,9). La persona da un 7/10 a la primera, en seco.
- **Pulido (`escucha10/`):** referencia elegida pasada por el peine sin agrandar (`refs/orco-zl`), varias tomas por párrafo y
  quedarse con la mejor (`criba.sh`, `tramos.py`), gruñido 0,15. HNR de 8,2 y 7,7 dB.
- **La aspereza sola engaña en voz muy grave:** mide de 25 a 90 Hz y, si el tono baja de 90 Hz, cuenta la propia voz. Una frase
  con 24,6 % bajaba al 6,4 % midiendo de 25 a 55 Hz. Mirar también el HNR antes de llamar sucia a una frase.
- **Whisper pierde palabras en su corte de 30 s:** en audios largos, repetir el filtro por párrafos antes de descartar una toma.

### Dónde se pierde la calidad (control con una grabación real, 2026-12-26)

La persona no notó mejora en `escucha10/` (7/10). Cinco frases reales del corpus Sharvard por cada etapa, nota NISQA:

| Audio | NISQA |
|---|---|
| Grabación real | 4,65 |
| Real, pasada por el códec del motor y revelada a 48 kHz | 4,65 |
| Real, con agrandado, peine y mezcla | 4,46 |
| Referencia `orco-z4` / su versión «limpia» `orco-zl` | 3,55 / 3,32 |
| Clones del orco sin tratar (`zl-mb1-s1`, `z4-mb3-s3`) | 3,38 / 3,44 |
| Los mismos clones con Sidon | 4,23 / 4,09 |

- **Se pierde en la referencia y el clon**, no en el códec ni en la mezcla. El peine sobre la referencia la empeoró.
- **HNR y aspereza no miden calidad de estudio:** esas frases reales dan 6,2 dB y 20,9 %, peor que el orco. Se retira la
  propuesta de meterlas en el filtro. Las cifras de estudio de arriba (10,6 %) salían de otro audio real.
- **Sidon v0.1** ([modelo](https://huggingface.co/sarulab-speech/sidon-v0.1), MIT, `b3b02d8`) vuelve a sintetizar la voz a
  48 kHz: conserva garganta (18,8 cm) y ritmo. En la Deck, por CPU, unas 3 veces la duración. Falta oírlo. En la referencia
  no ayuda (3,55 a 3,41): se aplica al clon.
- **Monólogos enteros (`escucha11/`):** A de 3,76 a 4,30 y B de 3,32 a 4,08. Con la mezcla de antes (`master.py`) se quedaban en
  4,04 y 3,69: quitaba 0,2-0,4. Se usa `estudio/minima.sh` (paso alto, dos retoques de tono, compresión 1,8:1 y nivel).
- **Corrección (2026-12-26, noche): el que restaba era nuestro revelado a 48 kHz.** Las filas de los clones de la tabla están medidas
  después de `decodifica.py`. La misma toma sin revelar puntúa mucho más, y no es por la frecuencia (remuestrear no mueve la nota):

  | Toma | Original, 24 kHz | Revelada a 48 kHz |
  |---|---|---|
  | `z4-mb3-s3` | 4,67 | 3,44 |
  | `z4-pa1-s2` | 4,88 | 3,82 |
  | `z4-pa2-s2` | 4,96 | 4,69 |
  | `zo1-pa1-s2` | 5,03 | 4,42 |

  Con una voz real no se veía (4,65 en los dos casos). **No se revela a 48 kHz:** la cadena es toma original, Sidon, agrandar,
  devolver el ritmo y `minima.sh` (`estudio/monta12.sh`). Sidon sigue haciendo falta: al agrandar se pierden los agudos.
- **Agrandar frena la voz** (de 6 a 4,8 sílabas por segundo) y suena torpe. `rubberband -3 -t 0.833` después de agrandar
  devuelve el ritmo sin tocar la garganta ni la nota (4,01 y 3,99); antes de agrandar, la nota baja a 3,77.
- **Rasgado sin suciedad (`estudio/criatura.py`, 2026-12-27, sin oír):** modular a la mitad del tono solo de 250 a 5000 Hz, con
  algo de irregularidad, en las sílabas fuertes y en la caída de frase. Con una profundidad media de 0,3 a 0,5 la nota baja menos de 0,1
  a igual garganta (4,76 a 4,71); agrandar de 1,2 a 1,3 cuesta unas 0,15.
- **Si no se oye la diferencia, cambiar de motor:** [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) (Apache-2.0, 48 kHz de
  origen, clona, español), con [GGUF](https://huggingface.co/cstr/voxcpm2-GGUF) para CrispASR. Sin probar.

## Caminos y su prueba más barata

Los tiempos son Estimación. Todos se juzgan primero con el filtro y después de oído.

| | Prueba | Coste | Se descarta si |
|---|---|---|---|
| **A. Criba de orcos hablados** | 72 tomas (3 fichas × 2 textos con muchas zetas × 12 semillas); clonar las escenas 3 a 5 con las mejores | 0 €, nada que instalar, 1-2 h de GPU | menos de 5 tomas con las zetas, o el clon sesea en más del 10 % |
| **B. ZONOS3-Mini** ([ficha](https://huggingface.co/Zyphra/ZONOS3-Mini), pesos Apache-2.0) | clonar un orco aprobado con la zeta escrita en fonemas y ejes de emoción y textura | 0 €, 2-4 h, instala motor, Rust y CMake | zetas por debajo de 9 de 10, robótico, no se reconoce al orco o más de 5 veces el tiempo real |
| **C. ElevenLabs** ([precios](https://elevenlabs.io/pricing)) | diseño de voz gratis, pidiendo «español europeo»; la descripción está abajo | 0 € la prueba, 6 $/mes para publicar; cuenta de la persona | no suena a orco o sesea |

- **Si A da la voz pero no las zetas:** con 5 minutos o más de tomas buenas, un ajuste fino (LoRA) en una GPU alquilada; una
  4090 cuesta 0,89 $/h ([RunPod](https://www.runpod.io/pricing)), 1-3 $ por intento (Estimación). El acento de base resiste
  (Comunidad).
- **B sin comprobar:** la calidad en castellano, que el símbolo θ esté entre los suyos y que compile con Vulkan en la Deck.
- **C es un atajo, no el método:** su [política de uso](https://elevenlabs.io/use-policy) prohíbe usar su audio para mejorar
  cualquier modelo de IA, así que no sirve de referencia para Qwen (interpretación propia) y todo habría que generarlo allí.
  El audio del plan gratis no se publica.
- **Más atrás:** VoxCPM2 y CosyVoice3 con [audio.cpp](https://github.com/0xShug0/audio.cpp); una hora de H100 (unos 3 $) con
  [ZONOS3-Small](https://huggingface.co/Zyphra/ZONOS3-Small), que admite etiquetas como «growling with rage»; un actor para
  60-90 s, 100-300 € más IVA (Estimación).

### Descripción para la prueba C

```
Native Spanish from Spain, español europeo de Castilla (sin rasgos de español latinoamericano), studio quality. Male orc, adult in his prime, not elderly. A brutal war chief who narrates and acts. Gruff, menacing, proud. Very deep, thick chest voice with a rough, raspy, guttural texture and a wet growl at the end of phrases. Steady pacing with clear diction; distinct "z" and "c" sounds as in Castile, never seseo. Sounds like a huge non-human creature, not a clean announcer.
```

## Cerrado, no repetir

- Voz de mujer bajada con gruñido por efecto; retoques de efectos sobre una lectura tranquila.
- Conversión de timbre (OpenVoice V2) sobre el lector Sharvard, hacia cualquier actor. Seed-VC y RVC solo cambian la garganta:
  no se prueban sin una fuente ya interpretada.
- Que la persona se grabe.
- Pesos no comerciales: Vevo y Vevo2, Voxtral, Higgs, Fish, OmniVoice. Hume cerró su voz el 2026-11-13.
- Paquetes de sonido de [Sonniss](https://sonniss.com/gdc-bundle-license/), [A Sound Effect](https://www.asoundeffect.com/license-agreement/) y los
  de orcos de itch.io vistos: sirven como sonido directo, pero prohíben usarlos con IA.

## No encontrado

- Un corpus de hombre castellano **actuado** con licencia comercial: solo hay lecturas.
- Las cadenas de efectos, con cifras, de Warcraft, Skyrim, Diablo o Baldur's Gate 3.
- Un precedente de forzar θ en Qwen3-TTS tocando sus códigos.

## Rasgado que sea de la propia voz (2026-12-27)

Rechazado dos veces el de `criatura.py` (una senoide a f0/2 multiplicada sobre 250-5000 Hz): «es un efecto». Nada de lo
de abajo se ha oído.

### Qué hay demostrado

- **La aspereza de la referencia entra en el clon** (medido aquí: HNR 5-7 dB frente a 5,5 de `orco-1`); el gruñido añadido por
  efecto no se copió. Así que la aspereza tiene que venir de una voz que ya la tenga, o hacerse dentro del motor (Estimación).
- `qwentts.cpp` admite `--ref-spk` y `--ref-rvq` por separado ([repo](https://github.com/ServeurpersoCom/qwentts.cpp), MIT).
  Nuestro `.spk` de 1.7B son 8192 bytes, 2048 números float32: se puede promediar con unas líneas. No encontrado: nadie que
  publique qué pasa al mezclarlos en Qwen3-TTS. El modo con códigos copia más el timbre que el x-vector solo
  ([estudio](https://arxiv.org/html/2610.23678)), así que mezclar solo el `.spk` puede notarse poco (Estimación).
- **Direcciones en el modelo:** sumar un vector a la capa 19 cambia jitter y HNR en Qwen3-TTS **0.6B** Base, con el efecto
  apagándose a lo largo de la frase; el método simple (diferencia de medias) compite con el complejo y pierde menos calidad
  ([Diwan 2026](https://arxiv.org/pdf/2610.40505), [código](https://github.com/ajd12342/voice-cloning-interp), sin revisar).
  Medido por programa, no de oído en castellano; no está en `qwentts.cpp`.
- **[ANGUS](https://arxiv.org/abs/2008.11241)** no se distingue de la aspereza real, pero en **vocales sostenidas de 0,6 s**,
  no en habla. Modula la señal ya grabada y suma solo los subarmónicos por encima de 4×f0.
- **Excitación de una aspereza real:** mezclar la fuente de una muestra con growl real en otra voz se confundió a menudo con
  growl grabado y puntuó por encima de «aceptable», por debajo del real ([Bonada y Blaauw 2013](http://mtg.upf.edu/system/files/publications/icassp2013_growl.pdf),
  canto).
- **Por pulso glotal:** Klatt retrasa y atenúa un ciclo de cada dos
  ([Anikin y Herbst](https://pmc.ncbi.nlm.nih.gov/articles/PMC11966163/)); tocar el jitter en el residuo LPC está descrito
  ([Verma y Kumar 2005](https://researchr.org/publication/VermaK05-0), sin leer). No encontrado: una escucha que compare en
  habla modular la fuente con modular la señal filtrada. Que la fuente suene más integrada es Estimación.

### Pruebas, por orden

| | Prueba | Coste | Se descarta si |
|---|---|---|---|
| **1. Aspereza heredada** | 2-3 orcos de VoiceDesign ásperos y de oído gustados (R) y la voz base (B). Clonar la misma frase con: códigos de B y `.spk` = (1-a)·B + a·R (a = 0,25, 0,5, 0,75); códigos de R y los mismos `.spk`; y referencia única que sea una frase de B seguida de una de R, con sus dos textos. 2-3 semillas | 0 €, 1 h de Deck | ninguna sube la aspereza sin dejar de ser él |
| **2. Rasgado en la fuente** | toma limpia → LPC por tramos → marcar cierres glotales en el residuo → en las sílabas fuertes, atenuar (10-40 %) y retrasar (1-4 %) un pulso de cada dos, a rachas y con azar → refiltrar. Comparar a igual profundidad con `criatura.py`, y las dos pasadas por Sidon y por ida y vuelta del códec (`qwen-codec`) | 0 €, 3-4 h de guion, segundos de cómputo | sigue sonando a efecto a la profundidad en que se oye |
| **3. Dirección de aspereza** | GPU alquilada, `qwen-tts` 1.7B Base: media de activaciones de tomas ásperas menos limpias (mismos textos), probar capas hacia 2/3 de la red y varias fuerzas, con apagado progresivo | 1-3 $, medio día | pierde palabras o acento antes de oírse ronco |

- Sidon puede borrar la aspereza en vez de integrarla (Estimación): medir HNR antes y después.
- Si 1 gusta, no hace falta efecto: se guarda el `.spk` y la referencia. Si 3 funciona, todas las frases salen de PyTorch.
- **Reserva:** ZONOS3-Mini (camino B) mueve la voz por una dirección `raspy` de su huella
  ([ficha del creador](https://huggingface.co/blog/Zyphra/zonos3-mini), Apache-2.0, español); cambia la voz aprobada.

### Descartado

- Más ajustes de la modulación senoidal sobre la señal filtrada; gruñido por efecto en la referencia.
- [Conversor humano a growl](https://arxiv.org/pdf/2505.24336): solo demostraciones, no se encontraron pesos, y apunta a
  sonidos no humanos.
- [Sistema de Paderborn](https://arxiv.org/abs/2501.08791) (mueve la aspereza en la huella de un TTS): no se encontró código.
- Activation steering en la Deck para antes del 31: motor sin soporte.
