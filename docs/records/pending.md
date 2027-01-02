# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- **Escucha y decisión, comunes con la app de música (P-e2sdy4, 2027-01-01):** acordado en `docs/acuerdo-escucha-musica.md`;
  falta programarlo: igualar el volumen en el A/B (bajando la más fuerte), guardar quién, por dónde y cuándo decide, las
  salidas «Ninguna me vale» y «Quiero pedir un cambio» con el segundo, y un registro donde deshacer no borre.
- **Monograma GV/VG (A-cdwcqw, 2026-12-29):** usarlo donde el repo muestra el suyo (`docs/brand/icono.svg`); está en `galivelop-video-generator`, rama `claude/0.2.0-esquemas`, `8531993`, `docs/research/monogramas/galivelop-voice-generator.svg`.
- **Miniaturas del AppImage (A-en6jds, para 0.13.0):** el instalador escribe (y al desinstalar quita) las miniaturas freedesktop con el monograma; referencia `gvsm/installer.py` de `galivelop-social-manage`.
- **Adelanto de Model Atlas** (de P-x32b7w, entregada 2026-12-30): grabar `cabecera` y `vistazo` en `escucha/adelanto/galivelop-models@<versión>/` cuando tenga próxima versión planificada; y en adelante, lo mismo antes de cada versión de cada producto.
- **Idiomas (la persona, 2026-12-25):** el gallego es solo para las webs (el Portal). Vídeos, redes, gritos, clips de tono y
  emociones van en castellano e inglés, sin gallego.
- **Emociones en la voz (2026-12-25), encargo de la persona:** todo sale del clip neutro `clara`, con temperatura 0,6 y un
  control que elige la serie más pareja: por eso suena plano. Prueba: (1) un clip por emoción con VoiceDesign; (2) frases
  nuevas con el 1.7B Base, `--ref-spk` de la lectora y `--ref-rvq`/`--ref-text` del clip; (3) filtro de siempre con el
  límite de melodía más abierto; (4) si gusta, marcas por frase en el guion (`[broma]`, `[miedo]`). Broma, sorpresa y
  alivio, con frases de P-y9gw47; enfado, miedo y tristeza, inventadas; al lado, la misma frase como sale hoy. Riesgo:
  perder la voz o el acento. Plan B: actuación humana y conversión de voz.
  **Medido el 2026-12-25:** pasan 12 de 40 tomas: broma 4 de 8, miedo, tristeza y rotunda 2 de 8, enfado y sorpresa 1 de 4.
  La lectura de hoy también suspende a menudo (broma, miedo y tristeza con la semilla 3): el filtro está calibrado con lectura
  neutra. Si la persona da por buena una toma que suspende, se recalibra con ella; no se afloja antes. El enfado más vivo sube
  de 9 a 13 semitonos y se aleja de la lectora (huella 0,95-0,96, frente a 0,99), como `miedo-d101-s7` (0,973) y
  `tristeza-d102-s3` (0,966, voz mucho más grave). La broma es la que menos cambia.
  **Oído de la persona (2027-01-01, Q-52):** solo vale `miedo-2` (`sel2/miedo-d101-s7`, «súper logrado»). Ocho de las nueve
  restantes le suenan latinas y `broma-2` no tiene tono de broma; las de hoy, todas neutras. El filtro las aprobó; ya no: cuenta
  las zetas (`zetas.py`, sección 2027-01-01 de `<datos>/engine/verif/LEEME.md`), caza 7 de las 8 y no suspende ninguna de las otras
  ocho. La actuación de `miedo-2` es la que sirve de ejemplo. **Ensayo del 2027-01-01** (`<datos>/proyectos/portal/voz/emociones-2026-12-25/r3/`,
  30 tomas): la mayoría de las que dicen bien las zetas vuelven a la voz neutra (173-190 Hz, como la lectura de hoy), así que pasar el
  filtro no basta: se mide también cuánto se apartan de la neutra (`criba5.py`). Conserva las dos cosas la variante B (lectora castellana +
  clip actuado sin zetas) en tristeza, clip 302: 5 de 5 zetas en las dos tomas, pero NISQA 4,18 y 4,32 (suelo 4,35). **Ronda ampliada
  (`ensayo5.sh`, 54 tomas solo con B):** 42 se apartan de lo neutro y 7 pasan el filtro: tristeza 4 (todas del clip 302), enfado 2 y
  sorpresa 1; broma y rotunda ninguna, porque las que se apartan sesean. Parecido con la lectora: tristeza 0,95 (unos 96 Hz frente a 180:
  puede sonar a otra persona), enfado `B303-s9` 0,972 (como `miedo-2`, 0,973), las otras dos 0,99. En `escucha-3/` (`escucha3.py`),
  con la lectura de hoy de la misma frase; rechazadas por la persona (Q-81): **se oye otra voz; la emoción tiene que salir en la
  lectora de siempre**. Causa: el clip actuado es de una voz inventada y arrastra su timbre, y el coseno directo de huellas no lo veía.
  Medida nueva: `<datos>/engine/verif/identidad.py` (resta la media de un grupo; la lectora neutra da 0,73 o más, las inventadas 0,53 o menos). Con
  ella, `miedo-2` da 0,32 y `enfado-B303-s9` 0,25: tampoco eran la lectora. **Regla de trabajo: ningún clip de otra voz.**
  **`r4/ensayo6.sh`, leído (60 tomas):** solo con la huella de la lectora, las 36 son ella (0,85-0,90) y todas planas (0 se apartan de la
  lectura neutra: ≥ 2,5 semitonos o sd ≥ 3,5); con el clip `miedo-2`, 23 de 24 son otra voz (≤ 0,56) y la que es ella (0,87) sale plana. Qwen clonando no da
  las dos cosas: no repetir semillas ni clips. `r4/filtra6.sh` encadena identidad, criba y filtro. Método candidato: **VoxCPM2** (Apache-2.0,
  español, clona de un clip y la emoción va en una instrucción entre paréntesis; con transcripción del clip la ignora; nada dicho sobre
  el acento de España). Pesos en `<datos>/models/voxcpm2/`, código en `<datos>/engine/voxcpm2.cpp` (`3bfa2df`), compilado el
  2027-01-01 con permiso de la persona; prueba con la lectora en `r5/` (`vox1.sh`, y `vox3.sh` con la muestra a 16 kHz).
  **Medida que vale con emoción: `<datos>/engine/verif/locutor.py`** (dos verificadores WeSpeaker). Con 6 actrices de CREMA-D
  (`calibra-identidad/`), la misma persona da ≥ 0,54 en cualquier emoción y otra ≤ 0,51; `identidad.py` no las separa (la misma baja a
  0,18 y otra llega a 0,67). Primeras 17 tomas: enfado 4 de 4 (0,57-0,73) y tristeza 3 de 4 son ella y se apartan; sorpresa, en el límite
  (0,47-0,63); `miedo-2`, aprobada, da 0,34: era otra voz. Filtro de la primera ronda (`r5/filtro3-ronda1.log`): 4 de 13
  (tristeza s2 y s4, rotunda s2 y s4), zetas bien en las 13. Las 9 que caen (5 de enfado, 1 de sorpresa, 1 de broma y 2 de tristeza) lo hacen por NISQA.
  Segunda ronda (`-S-`, menos gritada): 0 de 8. **NISQA baja con la emoción en voz humana real** (RAVDESS, 8 actrices de estudio,
  `<datos>/engine/verif/calibra-ravdess/`): mediana mos −0,30, dis −0,15, col −0,37. `filtro.py --emocion` baja el suelo eso y nada más: pasan
  7 de 21 (tristeza 3, rotunda 2, enfado 2), en `escucha-4/`. Provisional hasta el oído de la persona (Q-83). Faltan miedo (s1 es ella pero plana),
  sorpresa (calidad) y broma (calidad, un clic, «tres» mal). `locutor.py` no acepta a otra persona (0 de 560), pero con emoción fuerte solo
  reconoce a la misma 16 de 40: las tomas de miedo s2-s4 (0,14-0,41) pueden ser ella o no, y se descartan por no poder asegurarlo.
  **Oído (Q-83): solo vale `3-enfado-1` (`enfado-S-s2`), «perfecta en voz y en el tono»;** en las otras seis la voz cambia demasiado y no se
  reconoce el sentimiento. Guardada en `emociones-2026-12-25/aprobadas/`. Lo que enseña (`r5/oido4.py`): la aprobada es la de **menor** parecido
  con la lectora en `locutor.py` (0,48/0,53 contra la muestra; las rechazadas, 0,50-0,72) y la de tono más alto (276 Hz; neutra 172-193). Ni
  `locutor.py` ordena como el oído, ni el filtro comprueba que la emoción se reconozca: **`--emocion` no basta para dar algo a oír** (acierta 1 de
  7). Falta una medida de emoción reconocible; `emotion2vec+ large` (`<datos>/engine/verif/emocion/mide.py`), contrastada con
  lo oído: **vale para enfado** (aprobada 1,00; las 4 rechazadas 0,00-0,51), a medias para miedo (la lectura neutra ya da 0,99) y no para tristeza
  (la neutra da 0,93-0,99); sorpresa y broma, sin aprobadas con que contrastar. Las 9 tomas de sorpresa de `r5/` las oye como enfado: cambiar su
  instrucción. Por probar: `aprobadas/enfado-S-s2.wav` como muestra de partida, con frases de enfado nuevas y parecido medido contra ella.
  Instrucción que funcionó: «(angry, indignant, scolding, controlled voice)», semilla 2.
  VoxCPM2 pide ~4,5 GiB por toma: el 2027-01-01 la Deck se quedó sin memoria; los guiones esperan a tener 7 GiB libres.
  **Rondas 6 y 7 (2027-01-01), 0 de 36 pasan:** `r6/` (muestra: la aprobada) 0 de 24; `r7/` (muestra: la neutra, mismas frases) 0 de 12. En
  `r7/`, 7 tienen enfado y voz; NISQA mos 3,36 de media (4,12 en las cuatro `enfado-S` de `r5/`, con otra frase).
  **Medida de emoción por diferencia con la neutra de la misma voz** (`<datos>/engine/verif/emocion/`: `emb.py`, `calibra.py`, salida
  `calibra.txt`; 14 actrices en inglés, la juzgada siempre fuera): aciertos y falsas, enfado 0,93/0,00, tristeza 0,86/0,04, miedo 0,88/0,02,
  alegría 0,93/0,02. En la lectora da enfado a la aprobada y a 9 de las 12 de `r7/`, y **neutra a 10 de las 11 tomas de tristeza medidas** (la otra,
  enfado): con VoxCPM2 no ha salido tristeza. Se satura en 0/1: dice si la hay, no cuánta. Sin contrastar con una tristeza aprobada de oído.
  **Suelo de NISQA con enfado fuerte** (`humano.sh`, tabla en `calibra-ravdess/nisqa/`): frente a su neutra, mediana −0,13 en intensidad normal
  y −0,99 en fuerte (8 actrices, de −0,02 a −1,42). El suelo `--emocion` (4,05) sale solo de la normal; con la fuerte sería 3,36.
  **Resuelto con el oído de la persona (Q-90, 2027-01-02):** `f3-S-s3` y `f1-S-s3`, buenas. `filtro.py --enfado`: mos ≥ 3,50 y enfado reconocido
  (≥ 0,9). Aprueba las tres que ella aprueba y rechaza `enfado-S-s4`, que `--emocion` dejaba pasar. Son pocas tomas: se revisa si discrepa.
  Los commits de emociones del 2027-01-01 llevan `P-x4ncn6` por error: esa petición es la copia de gmod.
  **IndexTTS 2.5, mirado sin instalar (2027-01-02):** español y emoción de otro clip con el timbre aparte; 5,5 GB. Licencia propia de bilibili (la
  misma en GitHub y en Hugging Face): uso gratis por debajo de 100 M de usuarios al mes o 1000 M de yuanes, pero cuenta como obra derivada lo
  hecho con sus audios (1.5), obliga a pasar las condiciones a quien los reciba (3.4 a) y a poner un aviso al distribuirlos (4.1 a), y su README
  pide escribirles para uso comercial. No conviene para voces que se publican: buscar antes otro método con licencia libre.
- **Paquete de voces, leves de la revisión (2027-01-01, `gvoice/pack.py`, no vuelven a revisarse en este PR):** tras un SIGTERM queda
  `.voices.<hex>.tmp` y el siguiente export no lo quita;
  `check` da por válido un `pack.json` sin `voices`, `lines` ni `files`; un `pack.json` muy anidado da `RecursionError` en vez de
  `check_unreadable`; los avisos dentro de `pack.empty` y el error de `check_schema` no siguen `--lang`; `os.walk` calla una subcarpeta
  ilegible; `engine.commit` y `models` salen del catálogo actual y no de lo guardado en la huella; faltan tests del candado, de
  `impulse_conflict`, `check_unreadable`, `voice_print_only` y `voice_sample_source`. A decidir antes de WMF: los `.import`/`.meta` que un
  motor de juego deja en la entrega hacen fallar el re-export (`foreign_files`); y una frase reenviada con texto nuevo y sin toma nueva
  se exporta con lo viejo, sin aviso.
- **Efectos de D12, por oír (2027-01-01, `gvoice/effects.py`):** nadie ha escuchado los cuatro nuevos. Confirmar de oído los valores por
  defecto (reverb `wet` 0,3 y `dry` 1; coro `wet` 0,5) y las escalas (`drive` 1 = `tanh(5x)/5`, coro `depth` 1 = 5 ms) y anotarlos en el
  esquema. Una respuesta de impulso fuerte puede saturar sin `loudnorm` detrás. `pitch` adelanta el ataque: unos 40 ms con +1 semitono
  y 150 ms con +24.
- **Voces de Tarkor (2026-12-25):** `orco-1`, `orco-2`, `orca-1`, `orca-2`, elegidas por la persona (P-2fqf5g), en
  `<datos>/proyectos/tarkor/voces/`. Se conservan: de ellas saldrán las variantes.
- **Grito de orco joven (2027-01-01), para más adelante:** la persona cerró P-r2m3vz con el grito adulto también para el niño. Retomarlo solo
  si lo pide o si hay un método que genere gritos jóvenes de una vez; no editar el adulto (se probó, rondas 17 y 18, y pierde lo
  natural). Ver `docs/investigacion/2026-12-30-sonidos-sin-palabras.md`.
- **Tono en `gvoice` (2026-12-23):** llevar al verificador el control de tono y el juicio por frases (`docs/investigacion/2026-12-23-tono-y-castellano.md`).
- **Peticiones de otros repos aceptadas (gvsd, 2026-12-08)**; se entregan con `gvsd deliver <id> --commit <sha>` (o `--version`) y se apunta en la bitácora:
  - **P-pr8qdt** (runtime): volver a vendorizar `grun` desde `main` de runtime (0.6, `bb11404`) con `grun/vendor.py` y pasar los tests; registrar el servidor con `grun.registry.registered("gvoice", "<rol>", port=8765)`; decidir si se retira el alias `GVOICE_STATE_HOME` de `gvoice/paths.py:37-41`; el candado pasa a `grun.lock/1`; `grun` ya desaloja Ollama: retirar el script de desalojo propio o decir en el Hilo por qué se mantiene. Entrega: commit con la copia nueva.
  - **P-b55kqz** (image-generator): `docs/marca.md` con enlace fijo a la hoja (`galivelop-image-generator@518b554`, `docs/marcas/galivelop-voice-generator/hoja.md` y `biblia.md`), sin copiar tablas; línea `Palette:` en `.claude/gw/gw-media-content.md` (acento `#ce3c71`, fondo `#fbfcfd`, superficie `#ffffff`, borde `#b9cbd6`, texto `#13212b`, apagado `#4a5c69`, texto sobre acento `#ffffff`; fuentes «Big Shoulders Display», Literata, «JetBrains Mono»), con los tokens y el test de reglas de la entrega; logo = monograma `galivelop-voice-generator.svg` de `public/marca/monogramas/` del Portal (no los logos viejos de image-generator); mandar a image-generator con `gvsd send` la lista de iconos de F5. Detalle: `galivelop-image-generator@518b554:docs/proposals/galivelop-voice-generator/entrega-hoja-2026-11-12.md`. Entrega: los tres en `main`.
  - **P-gcwtmq** (world-maker-fantasy): release con F3 (0.6.0) y F4 (0.8.0) y su guía de integración, anunciada con `gvsd announce`; contestado en el Hilo que hoy es la 0.8.0.
  - **P-x4ncn6** (models, aceptada 2026-12-23 para una versión posterior): copia de `gmod` como fuente de modelos y máquinas, con test de la huella del manifiesto; contestado en el Hilo el 2027-01-01: los cuatro Qwen coinciden en nombre y sha256; faltan en gmod `$GVOICE_DATA_HOME/models`, el whisper gallego y los modelos del filtro. Plan: copia de la v0.7.2, ids cortos como alias; cambian `gvoice/models.py`, `engines/qwentts.json`, su esquema y `engine_qwentts.py`. **Hecha en la rama `agent/P-x4ncn6-gmod`** (gmod 0.7.2, `db6afc4`), revisada y con sus cinco hallazgos arreglados (`6cbe393`); fusionada en `v/marketplace-product` (`777b0bc`). Quedan: la licencia de los datos (Q-82), añadir `gvoice/vendor/gmod` a `vendored` de `.claude/gw.json` y entregarla con `gvsd deliver` cuando esté en `main`.
  - **P-txdf92** (social-manage, aceptada 2026-12-27, **urgente: WAV el 28 o el 29 por la mañana; publican el 30 a las 17:00**): narración de «Guía de Galivelop-workflow», ~85 s, 9 líneas, ES (texto aprobado, empezar por él) y EN (puede cambiar). Voz ES del Portal con la receta nueva (la de la narración A de P-hwnbx4); EN la que mejor case o proponer dos. Un WAV por línea, dos lecturas de las líneas 1 y 6; dar duración, voz, licencia, semilla y rutas en el hilo, y avisar a video-generator en P-58ed0n. Texto y tono en `gvsd show P-txdf92`.
  - **P-zxpdnp** (Portal, aceptada 2026-12-27, después del orco): regrabar `inicio/02-proyectos` en es, gl y en (`lectora-*`) y dejarlo en `final-mp3/`; texto en `gvsd show P-zxpdnp`. En gl «unha» no puede sonar «unga».
  - **P-j5d8dn** (video-generator, aceptada 2026-12-31, **12 de enero**): otra toma real de «antes» de la pareja B, cortada hacia «a que ter…», sin recorte a mano; WAV en `escucha/social-2027-01-hwnbx4/pareja-B/` al volumen de `ahora-elige-uno.wav`, con sha256, lo que se oye y el segundo del corte. Ninguna de 32 tomas se corta tan pronto (dicho en el hilo el 2026-12-31); entregada la alternativa `antes-conexion.wav` / `ahora-conexion.wav`, confirmada de oído el 2026-12-31. La cierra video-generator.
  - **P-hwnbx4** (social-manage, aceptada 2026-12-24, **antes del 12 de enero**): la frase de la fragua, aprobada de oído el 2026-12-27 y dada en el hilo (`escucha/social-2027-01-hwnbx4/entrega/fragua-{1,2}.wav`). **Falta**, según el hilo (cambios del 26, `gvsd show`): narración A en castellano (receta nueva, una línea por archivo, dos lecturas), la pareja B antes/ahora con el corte (la línea de «Solo cambia la música» no se graba: lo pide P-xjdh90). Entonces `gvsd deliver`. **Entregada el 2026-12-31**, elegido todo de oído; la cierra Social.
  - **P-tzyh4v** (social-manage, aceptada 2026-12-30, **antes del 15 de enero**): voz del vídeo de GVTerm, 8 frases en es y 8 en en, un WAV por frase, la voz de la guía del Workflow. En cola: `escucha/tandas/cadena-gvt30.sh` (tandas `gvt30es` y `gvt30en`; `lote.py` con `GUIA=1 GVT=1`). **Entregada el 2026-12-31**, aprobada de oído; la cierra Social.
  - **«Code» suena «cud» y el filtro no lo ve (oído de la persona, 2026-12-31):** whisper escribe «Code» se diga como se diga. El reconocedor de fonemas sí lo separa: «Koud» da «kuð» (también en «Claude Code», frases 1 y 6 de GVTerm), «Cóud» da «kaʊt» y **«Có-ud», «koð/kowð», que es lo pedido** (12 de 12 tomas). En `lote.py`, variables `VSC` y `CC`; medida en `tandas/mide-code.py`. Falta, si la persona aprueba «Có-ud»: ponerlo por defecto (y mirar «GalivelopCode», que usa «coud»), meter la medida en el filtro y decidir si se revisa «Claude Code» en lo ya entregado (Portal y guía del Workflow).
  - **P-66ewt9** (social-manage, aceptada 2026-12-23): skill `gw-media-video` 0.3.1 copiada sin cambios de `galivelop-social-manage@6d6d8e1` (2026-12-23). Hecha: motivo elegido por la persona (Q-38) y escrito como `## Motivo` en `docs/marca.md`; entregada con ese commit.
- **Test intermitente en el `pre-push`** (2026-12-08, árbol de `6ff5ce0`): un test falló una vez dentro del gancho y no se repitió en dos pasadas a mano ni en el segundo push; sin nombre porque la salida se recortó con `tail`. Si vuelve, guardar la salida entera de `push.sh` y apuntar cuál es (retro 2026-12-08 gw-0.10.2-gvsd, P2).
- **P4, leves de la revisión del 2026-12-10** (`gvoice/cotovia.py`): el humo con el Cotovía real se salta en CI;
  «5,200 words take 13 ms» sin fecha ni fuente; la entrada «Q-29, leve» quedó en parte vieja tras Q-30. Para P7: aplanar
  `words[].phones` de `scripts.json` (su campo `expected` son las reglas, no el `expected` de `audit_chunk`).
- **Test intermitente con carga** (2026-12-10, árbol de `4aaa245`): `test_timeout_kills_the_group` falló con «the fake
  did not start» (0,3 s de plazo, carga 15); plazo subido a 2 s. Si vuelve, mirar qué más corre en la Deck.
- **Pedido del Portal del 2026-12-06** (rama `claude/monogramas-gvade` del Portal, `d2abe54`; `docs/records/pedido-voces-2026-12-06.md`;
  sustituye al del 12-05): 93 audios sin generar, 31 trozos en es, gl y en (Artifacts, Runtime y Worlds 01-07; Terminal 02, 04, 05, 06;
  `inicio/02-proyectos`; `toveriai`, `image-generator` y `workflow` vistazo y avance). Listas y cadena listas, sin lanzar (ver bitácora).
  El pedido del 11-24 de más abajo figura cubierto el 11-30 en el `LEEME.md` del proyecto: confirmarlo y quitar su entrada.
- Observaciones de la revisión de la fusión de Q-15 (2026-12-05), sin arreglar:
  - En una frase partida, la pausa de 450 ms más los silencios de cada trozo pueden acercarse a `innerSilenceMaxMs` (1200): comprobarlo en la Deck.
  - `docs/api.md` no dice que `take replay` de una frase anterior a corregir el texto del clip de su voz siempre sale «distinto».
- **Tarea: unificar las voces `sample` y `clip`** (fusión de `main` en la rama de 0.3.0, 2026-12-05; la persona
  aceptó conservar las dos en la fusión y unificarlas aparte).
- Observación de la revisión de bloque 0.3.1-0.3.2: formato WAV que acepta el códec de Qwen (comprobar en la Deck, 0.3.3; no se toca desde aquí). El resto de los leves de esa revisión se arregló el 2026-11-26.
- **Pedido del Portal del 2026-11-24** ([`pedido-portal-2026-11-24.md`](pedido-portal-2026-11-24.md)): regrabar 7 trozos con `lectora-es` en la Deck (motor real) y, al entregar, decir cuáles están aprobados para pasarlos a MP3.
- Hallazgos leves de la revisión de bloque de 0.3.0 (2026-12-05), sin arreglar en este PR (no vuelven a revisarse en él):
  - Los límites de 3 a 30 s del clip están repetidos en `order.schema.json` y en `cli.arg.clip` (es/en).
  - `wavjoin.py` rellena el silencio con `0x00`, que en PCM de 8 bits chasquea (debe ser `0x80`).
  - `effects.py:167`: con un enlace, no se conserva el modo del destino y la extensión `.wav` se mira antes de `realpath`.
  - Observación: `wavjoin` `split` parte la frase en abreviaturas («Sr. García», «p. ej.») y mete 450 ms de pausa.
- **«unha» en gallego suena «unga»** (la persona, 2026-12-05); debe sonar «un-ha», con nasal velar /uŋ.a/. La reescritura
  actual de `lote_gl.py` se deja así por ahora. Cuando esté el diccionario de pronunciación (tarea de abajo), **repasar
  todo el audio del Portal en castellano y gallego** para ajustar este tipo de cosas.
- **0.5.0, plan de la persona (2026-12-06): regenerar todo el audio del Portal de forma controlada.** El Portal tiene el
  guion; se **copia** al repo, se **genera su versión en fonemas** y esa es la referencia: así se sabe cuándo el audio o el
  guion difieren (el audio se audita contra los fonemas, y un cambio del guion cambia sus fonemas). Al llegar a la 0.5.0 se
  **vuelven a generar todos los audios** (es, gl, en) con ese proceso, lo que de paso arregla los problemas de pronunciación
  que arrastran los de hoy. **La skill `gvv-portal-content` se actualiza entonces**: que copie los guiones, genere los
  fonemas y marque lo que difiere (hoy solo compara texto con texto). Ver `docs/plan.md` § 0.5.0.
- **Tarea: diccionario de pronunciación por idioma** (pedida por la persona, 2026-12-05; base de la 0.5.0). Reunir en el
  repo, como datos por idioma (es, gl, en), las reescrituras para el motor y las equivalencias del filtro que hoy están
  sueltas en `<datos>/proyectos/portal/escucha/tandas/lote.py`, `lote_gl.py` y `lote_en.py` (`SUST`, `INGLES*`, `REF*`,
  `KS`, `gal()`), marcando lo aprobado de oído; los tres scripts leen de ahí. Para el gallego, contrastar con la tabla de
  `docs/investigacion/2026-12-01-auditoria-fonetica-gl.md` (rama `claude/audit-fonetica`, sin fusionar). Además de
  fonemas, tiene que tener en cuenta los signos de puntuación (pausas, preguntas, entonación), la acentuación (tildes,
  tónica, timbre de vocales) y lo demás que cambie cómo suena (números, siglas, nombres extranjeros). Criterio de
  hecho: mismo texto de motor y de referencia que hoy para las tandas del 2026-12-05. Empieza con la cola de voces
  parada.
- **Audio es del Portal (2026-11-30)**, decidido por la persona: (1a) los guiones adelantados se escriben como pedido en `<datos>/proyectos/portal/escucha/adelanto/<pagina>@<versión>/` (`.txt` + `.wav`), sin tocar el repo del Portal; (2) solo `vistazo`, `avance` e `inicio/02-proyectos`; (3) regla para el Portal: la versión solo en `vistazo` (pedido en `<datos>/proyectos/portal/PEDIDOS-AL-PORTAL.md`); (4) orden: los 8 desfasados + `inicio` 05/06 (tanda `t1`), luego los 26 sin audio y Model Atlas, luego los adelantados; (5) receta `lectora-es` (huella, semillas 7, 3, 11, 21…) y **que suene como `inicio`**: `engine/verif/filtro.py --como-inicio` (tono 172-196 Hz, vaivén ≤ 3,4 st; calibrado con `inicio` y con las `equipo` 01/04 rechazadas; solo dos negativos, provisional). Aprobadas antes y fuera de esa banda: `image-generator/02`, `unirse/01`, `tarkor/01`, `novedades/01`, `toveriai/07`. El venv de `verif` se rompió con el Python 3.14 del SDK: apunta a un 3.13 de `uv` (`pyvenv.cfg.bak` guarda el anterior); ese Python revienta al importar `pandas` (NISQA) por la config de OpenSSL del Flatpak: correr con `OPENSSL_CONF=/dev/null`. `lote.py` compara el ASR con el texto del motor (`X.txt`), no con el del guion (los nombres salían como errores), salvo los nombres ingleses que el ASR escribe en inglés (Code, JUnit, Mockito, Vitest, Ollama, Wirtz; Qwen no, sale «Chuen»): `X.ref.txt`, y parte los trozos de más de 90 palabras por frases (el motor se saltaba frases), con una pausa total de 0,45 s rellena de ruido bajo; si la unión no pasa, prueba la siguiente semilla buena de una parte. `verif.py` pasa a palabras las cifras del ASR en castellano (`0.10` → «cero punto diez») y deletrea las siglas (IG → «i ge»); `filtro.py` no cuenta como error un nombre que el ASR parte en varias palabras («Orienteed» → «Oriente Eid») ni varias que junta en una («to Veri AI» → «Toberiai»). Llevarlo a `gvoice` en C4-C7.
- Hallazgos leves de la revisión de bloque de la lectora es (F2-F3, locale y efectos), sin arreglar en este PR (no vuelven a revisarse en él):
  - `gvoice/queue.py:239` usa un criterio truthy para `locale` y `orders.py` usa `is not None`: unificarlos.
  - `tests/test_install.py:235` se salta en Flatpak en vez de hacer configurable la ruta de `/.flatpak-info`.
  - `tests/test_peaks.py`: el umbral de 1,0 s de `is_fast` es frágil (falla en la Deck).
  - `tests/test_examples.py` no tiene un ejemplo roto de locale (p. ej. `es-MX`).


- Mando por Gamepad API sin probar en la Deck (de la persona, F5.8); F5.4 solo lo cubre con tests.
  La revisión de bloque F5.4 añadió deduplicar teclado y mando (Steam Input convierte el mando en teclas): comprobar en la Deck que cada pulsación actúa una sola vez.

- Hallazgos leves de la revisión de bloque F5.4, sin arreglar en este PR: `peaks.py` toma la duración y las cubetas de la cabecera de un WAV truncado, no de los frames leídos.

- Hallazgos leves de la revisión de bloque F5.3, sin arreglar en este PR: `sheetWarnings` de `sheet-warnings.js` solo lo usan los tests y el respaldo del icono está en dos sitios (`warningItems` y `warningIcon`); el botón que abre el diálogo de la ficha se pierde si la lista se rehace con el diálogo abierto, y el foco cae a `body`.
- **F5, decisiones y recursos para la persona** (`docs/plan.md` § «F5 en detalle»): confirmar los pasos [P] y el orden F3 → F4+F5; encargar en GVIG el logo (símbolo + lockup) y decidir quién dibuja los iconos de interfaz.
- `gvoice ui --host ::1` (IPv6) sin probar: el contenedor de la nube no tiene IPv6 y `test_ipv6_loopback_is_served` se salta; lo comprueba la persona en la Deck o su equipo.
- Hallazgos leves de la revisión de bloque F5.1, sin arreglar en este PR: carrera en `i18n.load` con cambios rápidos de idioma; `api.bad_host` no hace caso de `?lang=`; `cli.py` importa `server` en cada orden; `server.main` repite el argparse de `gvoice ui`; `api_contract.match` parte los patrones y `i18n.available()` hace glob en cada petición.
- Hallazgos leves de la revisión de bloque F2.4-F2.5, sin arreglar en este PR: `instalar.sh --dry-run` dice «modelos: verificados».
- Hallazgos leves de la revisión de bloque F2.1-F2.3, sin arreglar en este PR (no vuelven a revisarse en él):
  - stdout del motor descartado (`stdout=DEVNULL`): mejor al mismo archivo que stderr.
  - `read_wav_ms` con `wave` no lee WAV en coma flotante: comprobar en F2.6 qué escribe `qwen-tts`.
  - Un respaldo que funcionó no deja rastro (`fallback_from`).
  - Un binario de respaldo ausente falla sin decirlo.
  - `check_installed` no comprueba los modelos de huellas.
  - El rollback de huellas puede borrar el par bueno anterior, y `print_not_written` pasa `path.suffix` en vez de la ruta.
  - Carreras de señales en `_kill_group`/`Popen`.
  - El comentario de `engine_qwentts.py:49` sobre el proyecto.
  - `models fetch` concurrentes comparten `.part`, sin fsync de la carpeta y con progreso solo al 0 y 100 %.
  - `is_cancel_requested` cada 50 ms.
- Proponer a la persona añadir `bash -n instalar.sh` a `check` de `.claude/gw.json` y a `.github/workflows/check.yml` (`.claude/` está protegido); mientras, `tests/test_install.py` lo corre.
- Hallazgos leves de la revisión de F1, sin arreglar en este PR (no vuelven a revisarse en él):
  - `queue.json` borrado o rehecho reinicia `nextId`, y una entrada nueva casa con un intento viejo por `queueEntry` (`worker._take`, carpeta `attempts/q<id>`).
  - Al recuperar una entrada cancelada que ya movió `audio.wav`, el audio queda huérfano (`queue._recover`).
  - Tener audio se decide por `audioMs` y no por el archivo: `QwenTtsEngine` (F2.2) lo da siempre, leído del `.wav`.
  - Rendimiento: `order list` hace `list_orders` por voz (cuadrático); `list_orders` recorre también `attempts/`; `FakeEngine` arma las muestras en una lista; `should_cancel` abre una transacción de cola cada 20-50 ms; `production_model` se comprueba dos veces; `_check_key` valida el esquema varias veces.
  - Sin uso en `gvoice/`: `queue.next_queued`, `clear`, `worker_alive`, `log.estimate`. (`machine_lock.busy` solo lo usan los tests.)
  - Las lecturas de la cola toman `worker.lock` compartido, y un sondeo muy seguido puede impedir arrancar `gvoice work` (`worker.already_running`).
- Hallazgos leves de la revisión de F0, sin arreglar en este PR: el mensaje de `propertyNames` sale con «()» vacío cuando el motivo no es un `pattern` (p. ej. un `enum`) y solo cuenta el primer motivo (`gvoice/schema.py`); `i18n.t()` lanza `KeyError` si a un idioma le falta un parámetro del texto y no mira `LANGUAGE`; los commits `81d76f1` y `7cebd24` de F0 tienen `Siguiente:` separado de la atribución por una línea en blanco.
- Escucha del banco y registro del núcleo tras Vulkan: los dos, de la persona (ver «Pendiente» en `docs/plan.md`).
- Para la persona, en `galivelop-image-generator`: su check `bash -n a b c` solo comprueba `a` (R3 de la retro de F0).
- Para proponer al flujo: R1-R5 de `docs/records/retro-2026-11-14-gw-update.md`, R3 de `docs/records/retro-2026-11-11-f1.md`, R2-R3 de `docs/records/retro-2026-10-25-f0.md`, R2-R4 de `docs/records/retro-2026-10-25-diseno-voces.md`, y las aplazadas de la retro anterior: rama por defecto del flujo en 0.1.0; camino para CI
  agotado (`ci-local.sh`); 2 tests de `scout-updates` fallan fuera del flujo; `gw-init` debe decir que no se llame a
  `register_repo_root`.
- **Motor en la Deck (2026-11-17):** (1) los binarios de `engine/bin-*` son de la compilación del banco, con RPATH a `engine/build-vk` y `engine/build-cpu2`; puestos dos enlaces simbólicos con esos nombres para que arranquen; el arreglo es volver a pasar `instalar.sh` (F2.6). (2) Dentro del Flatpak de VS Code `qwen-tts` solo ve `CPU` (Vulkan0 «not found»): `gvoice work` lanzado desde VS Code cae siempre a CPU; con `flatpak-spawn --host` sí ve Vulkan (~12 s por toma frente a ~60 s). Decidir si el motor se lanza por `flatpak-spawn --host` cuando corre en Flatpak. (3) Sin `GVOICE_ENGINE=qwentts` el generador usa el motor falso sin avisar.
- Leves de la revisión de 0.2.0 (2026-11-17), sin arreglar:
  - `tests/test_changelog.py` `has_entries` repite el recorrido de `releases.section`; reutilizarla.
  - `releases.py` `suggest` corre la regex antes de `if not subject: continue`; ponerla después.
  - `tests/test_changelog.py`: la constante `GIMG` conserva el nombre de la copia (es de gvoice); renombrarla.
- Dos tests fallan en la Deck ya en `main`: `test_install…no_compiler_and_no_flatpak_fails_clearly` (127 != 1 dentro del Flatpak) y `test_peaks…is_fast` (0,82-0,86 s frente a 0,7 s).
- Preset `lectura` sin afinar con voz real (denoise 0,5, dereverb 0,4, trimSilence -50 dB/150 ms); el primer commit de efectos pasa de 400 líneas.
- 2026-11-17 — Llevar a `gvoice` lo que se hizo a mano para el Portal (scripts en `proyectos/portal/escucha/via1/run/`, fuera del repo):
  - Clonado por huella (`--ref-spk`) para `lectora-es`; hoy el código la genera con VoiceDesign e instrucción.
  - Comprobación automática de cada toma: nivel y cruces por cero (`check.py`) y, con whisper.cpp, WER contra el guion y **omisiones de 3 o más palabras** (`wer.py`; los números en cifras no cuentan). Las tomas de Chatterbox se dieron por buenas y eran un pitido, y Qwen se salta frases en trozos largos con enumeraciones.
  - Trozos largos frase a frase con 0,45 s de pausa (`frases.sh`) cuando una toma omite texto; probar semillas antes.
  - Pronunciación desde las `notas` del guion (`pron.py`): tildes en nombres inventados; los nombres en inglés se dejan tal cual (la persona); `toVeriAI` → «to Veri AI».
  - Leer los guiones del Portal (`Portal-Galivelop/src/data/guiones/<pagina>.json`) y dejar lo aprobado en `final/es/<pagina>/<nn>-<seccion>.wav`.
- 2026-11-17 — Gallego (`gl`) para `final/gl/`: ni Qwen3-TTS ni Chatterbox lo declaran y `locale` no lo admite; buscar motor o probar si se defienden. La persona elige (2026-11-17) **voz gallega nativa, de mujer adulta** (no la huella de `lectora-es`); investigación en `docs/investigacion/2026-11-17-voz-gallega.md`; los guiones `gl` los escribe el Portal. **Tono:** el mismo que `lectora-es` (referente de oído: la Galadriel del doblaje de España: serena, cálida, solemne sin teatro) con el acento y la entonación gallegos; la persona, gallega, será exigente con la pronunciación. **Base elegida (2026-11-17): Celtia** (la persona aprueba la muestra de la demo, `escucha/gl-demo/`). Licencia: la persona decide **no consultar a la USC**: uso sin ánimo de lucro, nacido de la investigación del generador, con atribución «Voz gallega: Celtia, Proxecto Nós (USC), Apache-2.0» en el README del generador y en el Portal (créditos o pie).
- 2026-11-18 — Portal `final/es`: la voz de la cabecera de `inicio` y la de `equipo` (y quizá otras páginas) no suenan a la misma persona. El modelo a seguir es la **primera voz generada, la de `inicio`**; revisar y rehacer las que se aparten **al cerrar el gallego** (lo pide la persona). **En pausa (2026-11-24):** 4 tomas de `equipo` sin oír en `escucha/es-tono/equipo/para-oir/` (01-s3, 02-s17, 03-s21, 04-s3); quedan image-generator/07, workflow/06, toveriai/03, tarkor/08.
- 2026-11-18 — **Para la retro de 0.3.0 (lo pide la persona): convertir en regla determinista** que ningún audio generado se presente a la persona sin pasar un filtro automático. Casuística: dos rondas de audio gallego (`escucha/gl-portal/`, `escucha/gl-ficha/`) se le pasaron para escuchar con ruidos y cortes. El único control era whisper genérico con WER, que castellaniza el gallego y no ve ruidos ni cortes; los resultados se le daban en tabla sin aprobar ni suspender nada. Propuesta: un script de filtro (ASR calibrado con voz humana de la lengua, detector de cortes y DNSMOS por tramos) con umbral, que se corre al final de cada lote y deja en una carpeta aparte solo lo que pasa; y una regla en `AGENTS.md` o una comprobación que impida decir «escúchalo» sin su informe. Vale para gl, es y en.
- **Interpretación en castellano sin medir (2026-11-18):** los 10 audios de `final/es` rehechos con otra semilla
  no difieren en sonido (NISQA) de los aprobados: se rechazaron por la interpretación. El filtro no mide entonación;
  hace falta una comprobación de prosodia (y apuntar el motivo de cada rechazo en `engine/verif/corpus/juicios.csv`).
- **`gw-opt-ai` no cubre voz (2026-11-18, para el repo del flujo, Galivelop-workflow):** la skill está hecha para
  modelos de texto (tok/s, primer token, caché KV, `num_ctx`, RAG). La persona decide **ampliarla, no crear otra
  skill**: una referencia por tipo de modelo (`references/speech.md`; luego `image.md` para `gimg`) con sus medidas,
  ajustes y calidad; el paso 2 pasa de «RAG» a «calidad del tipo de modelo» (en voz, el filtro de audio y los juicios
  de oído); `measure.py` saca el factor de tiempo real (`app.duration_ms` / `app.voice.audio_ms`) cuando la línea trae
  audio, y tok/s solo con tokens. Se hace desde una sesión en el repo del flujo, no editando la copia de aquí. **Enviado al flujo con gvsd: P-2f68gs (2026-12-08).**
- **Los motores de 0.3.0 no escriben el registro por llamada (2026-11-18):** `engine/*/gen.py` (Matcha-Celtia,
  StyleTTS2) corren fuera del trabajador y no dejan líneas en `log.jsonl`, así que su rendimiento no se puede medir.
  Hacer que escriban el mismo formato (`gvoice/log.py`: perfil, dispositivo, `duration_ms`, `load_ms`, `audio_ms`,
  memoria). Además, rellenar `.claude/gw/gw-opt-ai.md` (banco de pruebas, tiempos aceptables, script de parada):
  el único registro (`portal`, 17-nov) es una prueba de humo y no vale como ronda.
- Flujo (upstream, 2026-11-18): la fusión de settings.json de apply.py v0.8.0 añade PreToolUse ^(Read|Bash)$ → whole-read.py sin quitar el Read antiguo, y el gancho corre dos veces en cada Read; aquí se quitó a mano. Llevarlo a Galivelop-workflow.
- Flujo (upstream, 2026-11-24): `tests-for.py` da por fallido un archivo cuya clase se salta en `setUpClass` (corre 0 tests y lo toma por un patrón `-k` sin tests), y bloquea el `pre-push` de la rama. Aquí se esquivó saltando por test en `tests/test_ui_js.py`; llevarlo a Galivelop-workflow.
- 2026-12-01 — Regla de lentitud de `tandas/lote_gl.py` (`PPM_MIN` 133 palabras/min): rechaza tomas aprobadas de oído (`inicio/05` p1-s41 a 118, partes cortas de 109-130). Palabras por minuto no mide lo «deletreado»; en `image-generator/01-cabecera` la causa era la «shh» larga de la «x» (con `X_GL=sh` pasó). Medir otra cosa (pausas dentro de la frase, sílabas/s) o quitarla; candidata para la auditoría fonética 0.5.0.
- Leves de la revisión de bloque f17fbf9-0.4.1 (2026-11-26), sin arreglar: `effects.py` ~189 un fallo de `os.replace` sale como `effects.failed` («ffmpeg ha fallado») aunque ffmpeg terminó bien (código propio `effects.write_failed`); `order-model.js` `isAbsolutePath` acepta `C:\…` y el servidor es Linux, y el comentario de `buildOrder` no lista `absolute`; `voice.schema.json` ~95 no prohíbe `sampling` en la rama de muestra ni obliga a campos pese a decir «todos los campos rellenos».
- Leves de la revisión de bloque de 0.4.x (2026-12-01), sin arreglar:
  - `checks.py`: sin tope de duración al cargar el WAV.
- **P-k4f7q6, leves de la revisión de `666636b` (2026-12-23), sin arreglar:** `gvoice/status.py`: `model` sale del perfil
  y la configuración de quien pregunta, no de los del trabajador, y no dice si ya está cargado (que el trabajador lo
  apunte al arrancar el motor); `worker` da `false` cuando `worker_alive()` no puede saberlo; `_url` puede dar otro
  programa que escuche en `127.0.0.1` con el mismo puerto si la interfaz está en `::1`; un registro de grun con `roles`
  no iterable revienta. `instalar.sh`, `put_launcher`: escribe sin temporal (disco lleno: lanzador vacío y sin marca) y,
  sin `HOME`, corta la instalación entera.
- **B10, leves de la revisión (2026-12-15):** `cotovia.transcribe(timeout=inf/NaN)` lanza `OverflowError`/`ValueError` o no vence (solo `verifier.check` lo normaliza); `cotovia` importa las privadas `_kill_group`/`_signal_group` de `verifier` (mejor un módulo común); falta un test del `finally` con SIGKILL tras una salida normal con un hijo vivo; `communicate()` tras el kill no tiene plazo si un nieto hizo `setsid`; el test compara con `.resolve()` y el código usa `abspath`. Con `timeout_s` infinito, `verifier.check` usa el plazo del lote sin avisar.
- **B8, leves de la revisión (2026-12-15):**
  - `gvoice/ui/mock/api-mock.js` `undo` y `take-card.js`/`compare-view.js` `audio.load()` sin test del DOM (el DOM falso no modela `load`); el simulador no puede forzar una toma, así que `forcedReason` solo existe en datos de prueba.
  - `gvoice/replay.py:58`: el `is_dir()` va antes del candado; si la carpeta desaparece durante la espera, `mkdtemp` lanza `FileNotFoundError` y la CLI da un error genérico 2 (repetir la guarda dentro del candado o capturar `OSError`).
  - `gvoice/orders.py:~495` la comprobación `readAsSpanish` de `attempt_specs` copia la de `submit` (~270): extraer un helper. `gvoice/fsutil.py` usa `grun.fsutil._fsync_dir`, privada de código vendorizado: puede romperse al actualizar `grun`. `docs/api.md` § take replay no nombra `take.replay_no_folder`.
- **Leves de la revisión de C4 (2026-12-10, filtro en `verif/`):** `instalar.sh` no comprueba el sha256 de un `sig_bak_ovr.onnx` ya presente; la URL de DNSMOS apunta a `raw/master` (fijarla a un commit); el tiempo límite de whisper-cli y NISQA no mata el grupo de procesos; `audio.py`, `cuts.py` y `nisqa_eval.py` sin prueba de humo con el venv real; la salida trae claves y motivos en castellano (`media`, `peor`, D9); `--verif` en SteamOS puede instalar el SDK solo para un `git clone`; sin los avisos `picos_tono`/`sibilantes` ni `--como-inicio` de `filtro.py`. Sin probar: `instalar.sh --verif` real (hashes) y el filtro con audio gl y en.
- **Umbrales del filtro (2026-12-10, aceptados por la persona):** nivel (voz < -35 dBFS o > 0,1 % recortado) y en con WER ≤ 15 %, sin calibrar: 0.4.0. `es-419` sigue dando `error` (fuera de alcance; ahora se trabaja es-ES, en-US y gl).
- **Q-27 = b (2026-12-10):** una línea `gl-ES` con Qwen se permite solo con una opción explícita en el pedido (receta de `lote_gl.py`: `lectora-es` en modo Spanish); sin ella sigue `engine.language_unsupported`.
- **Leves de la revisión de C5 (2026-12-10, `gvoice/verifier.py`):** en Flatpak, si el líder acaba normal, los hijos que deje en el anfitrión no se matan; `GVOICE_VERIF_SCRIPT` puesto en el entorno deja que el doble apruebe tomas. **Pendiente en la Deck (agente, dentro del Flatpak):** cancelar y agotar el plazo con el filtro real y ver con `ps` en el anfitrión que no quedan `python`, `whisper-cli` ni `timeout`.
- **C6a (2026-12-10):** una toma descartada antes de su `check` queda sin veredicto: la rehace `gvoice check` (C6b).
- **Q-27, leves de la revisión (2026-12-10, `1179959`):** `docs/api.md` no dice que sin la opción el pedido se acepta y falla la toma, ni que una voz `es-ES` hay que registrarla como `gl-ES`; comentario de `worker.py` («chosen again»: lo que cambia es el `locale`); `order.read_as_spanish_not_gl` con voz sin `locale` no explica qué hacer; sangría de «leída en modo español» (2 y no 6); «Qwen no habla gallego» sin fecha. **Sin probar con el `qwen-tts` real en la Deck** (agente, en la Deck). Dos tests fallaron una vez con la máquina cargada y pasan sueltos: `test_timeout_kills_the_group`, `test_a_minute_of_48khz_stereo_is_fast`.
- **C6b, leves de la revisión (2026-12-10):** el contrato del intento en `docs/plan.md` ~96 no lista `queueEntry` ni `enqueuedAt` del `check`; `tests/test_verifier.py` ~166: `expire_once_started` sustituye el reloj y ningún test prueba ya el plazo real `timeout_s`; para C7: las tomas elegidas antes de C6 siguen siendo referencia y salida sin veredicto, y una elegida que `gvoice check` juzgue después `fail` sigue elegida sin aviso.
- **Q-29, leve de la revisión (2026-12-10):** las voces clonadas o de huella sin `locale` (y las diseñadas ya guardadas sin él) siguen llegando al filtro como `und`.
- **P7, leves de la revisión (2026-12-10):** `gl-gu` nunca se nombra (la «u» que suena llega como inserción y solo las
  sustituciones pasan por `_explain`); `ACCEPTED` en `phoneme_audit.py` repite que /ɟ/ vale para «ll», ya en `gl-ll` de
  `gl.json`; `gl-s-sorda` no cuenta las vocales acentuadas («música»: s→z sale sin regla); «web» no está en
  `FOREIGN_WORDS`; un sonido que sobra al final de una palabra se atribuye a la siguiente.
- **P6, leve de la revisión (2026-12-10):** `testMap` de `.claude/gw.json` no lleva `verif/phonemes.py` ni `tests/fake_phonemes.py` a `test_recognizer.py` (archivo protegido: pedir permiso a la persona).
- **P6, observación de la revisión (2026-12-10):** `recognizer.recognize` no toma el candado de la máquina ni vigila memoria (pico 2,2 GB): quien lo llame (P7/P9) pone candado y `on_tick`; su bucle de proceso es casi copia del de `verifier.check`.
- **P9, calibrar la auditoría gl (2026-12-11):** primer audio real (`inicio/01-cabecera`): 18 avisos, todos falsas alarmas según la persona (anotadas con `ear add`); /ɾ/ oído como /r/ ya se acepta. Quedan los /ʃ/ oídos como /s/ (regla gl-x, 4 falsas alarmas): no se pliegan, es la regla que más importa; revisar con más audios. `ear add` rechaza los audios sin guion (9 en `final/gl`) y el informe se guarda solo como texto, así que `calibrate` aún no tiene hallazgos estructurados. Notas de oído con idioma: hecho (`a1b3504`).
- **Hecho (2026-12-23), test inestable en el CI (`8c8d0da`):** `test_killed_worker_leaves_no_lock_and_the_job_is_redone` confundía el candado breve de la limpieza de arranque con el del trabajo. Ahora espera también a que la entrada esté `running`.
- **Test inestable con la Deck cargada (2026-12-11):** `test_engine_qwentts` `test_cancel_kills_the_group` falla con «the fake did not start» en la suite completa con carga media 20-27 (procesos ajenos); a solas pasa (51/51). `wait_pid` solo espera 5 s. Una primera pasada dio 2 fallos; el segundo no se identificó.
- **P9b, leves de la revisión (2026-12-11):** `es-r-simple` está `confirmed: true` y su error /ɹ/ no tiene fuente (necesita oído); `espeak.py` sin prueba de humo contra el binario real en la Deck con Flatpak (la prueba `RealBinary` se salta si no hay `espeak-ng` o bajo Flatpak).
- **P9b, avisos falsos que quedan (2026-12-11):** plegados con oído (`unheard` en en: /ɹ/ y /ɔ/ que faltan; es: /ɾ/→/l/ «generar» y /x/→/ʒ/ «IG»); es de todo `portal` 1258→1252 (los otros plegados no tienen audio con oído). Sin plegar por falta de oído: en es faltas de /e/ (84), /a/ (58), /i/, /o/, /u/ y /ɾ/ sobrante (140: alineamiento), y en en los pares /ʌ/→/a/, /ɪ/→/i/; hace falta oír más casos antes de plegar. en no se ha vuelto a contar.
- **P9b, leve de la revisión (2026-12-11):** `phoneme_audit.py` acepta `ɾ→l` en todo el castellano (`_ACCEPTED_ES`) por un solo caso oído, «generar»; acotarlo a esa palabra si aparece un falso negativo (`_same` no recibe la palabra: pide cambio de diseño).
- **Voces roncas en el filtro:** hecho en `<datos>` (`filtro.py --ronca`, 2027-01-01) con el mínimo de las cuatro aprobadas; es laxo: afinarlo cuando
  haya más voces roncas juzgadas de oído, y llevarlo a `verif/` del repo con `--nombres`.
- **P-y9gw47, escenas 1, 2 y 6 a 11 en español (mensaje de Social del 2026-12-30):** las piden para que música acabe antes del 8 de enero; guion al día en `content/marca/youtube/guion-tarkor.md` de social-manage. Escena 7: unos 3 s de silencio antes de la primera frase, 1,8 s entre la del Aullador Rojo y «Y lo que escribimos fue» y 1,8 s antes de la frase que escribe el jugador. Fecha dada en el hilo: 4 de enero (Q-76, sí de la persona); el inglés, después.
- **P-y9gw47, voz en inglés:** guion confirmado (el entero, el 2026-12-25; las escenas 3 y 4 nuevas, el 2026-12-31). En curso (2027-01-01): `cadena-ge01.sh`, ver la bitácora.
  Al entregar, decir en el hilo cómo se dicen en inglés «Gorhorn», «Maktor», «Serhu», «Goirntes» y «Berig».
- **Conversión de timbre, D19 capa 2 (2026-12-25):** OpenVoice V2 probado en la Deck por CPU: conserva zetas y texto (WER 0 %) y da ronquera sin efectos. Programa suelto en `<datos>/engine/openvoice/convierte.py`. La persona lo rechazó de oído en el narrador («robotiza»): replantear D19 capa 2 antes de llevarlo a `gvoice`. El filtro lo dio por bueno: le falta separar orco de lector tranquilo o anciano (esfuerzo, ritmo, temblor; rasgos en `docs/investigacion/2026-12-25-voces-de-criatura.md`)
