# Questions

Questions for the user, one entry each; `python3 .claude/gw/scripts/questions.py` reads and rewrites this
file (format: header of scripts/questions.py). Answer by number: `questions.py answer "5. a, 6. ok"`.

## Q-1
- Refs: 0.3.0
- Status: answered
- Asked: 2026-11-25
- Question: ¿Cómo entra la muestra peninsular en un pedido voice?
- Recommendation: Sí: campo opcional `sample` en el pedido voice ({audio, text, source, license}), excluyente con `designSheet`. La muestra entra como una toma más (con `source: sample`), así elegir, fijar (huellas Base), frases y desfasadas funcionan sin cambios; las tomas clonadas del testText con Base sirven para comparar
- Answer: ok
- Answered: 2026-11-25

## Q-2
- Refs: 0.3.0
- Status: answered
- Asked: 2026-11-25
- Question: ¿De dónde sale la muestra peninsular de referencia?
- Recommendation: Una muestra que grabes tú (o alguien con permiso escrito) de 10-15 s, limpia; Common Voice es-ES (CC0) como reserva. El pedido guarda origen y licencia
- Answer: ok
- Answered: 2026-11-25

## Q-3
- Refs: 0.3.0
- Status: answered
- Asked: 2026-11-25
- Question: ¿Qué motor se integra en 0.3.0?
- Recommendation: Primero solo Qwen3 Base (ya integrado) con la muestra; Chatterbox como motor enchufable solo si en la Deck suena claramente más peninsular. Dejo preparada la orden del banco para comparar a oído
- Answer: ok
- Answered: 2026-11-25

## Q-4
- Refs: 0.3.0
- Status: answered
- Asked: 2026-11-25
- Question: ¿El pedido del Portal (7 trozos) se entrega con la lectora-es actual, sin esperar a la vía 1?
- Recommendation: Sí: los 7 trozos del Portal se generan ya con la lectora-es actual (vía 2, la de los audios aprobados) en la Deck; no esperan a la vía 1
- Answer: ok
- Answered: 2026-11-25

## Q-5
- Refs: 0.3.1
- Status: answered
- Asked: 2026-11-25
- Question: ¿Se puede corregir la transcripción de una muestra ya registrada sin cambiar el audio?
- Recommendation: No: con el mismo audio el texto de la toma no cambia (las huellas casan con su texto); para corregirla se envía otro audio, aunque sea un recorte
- Answer: ok
- Answered: 2026-11-25

## Q-6
- Refs: 0.3.1
- Status: answered
- Asked: 2026-11-25
- Question: ¿Se limita la duración o el formato de la muestra (p. ej. 3-30 s, frecuencia mínima)?
- Recommendation: No limitar todavía (hoy: cualquier WAV PCM con sonido hasta 64 MB); se decide tras oír en la Deck (0.3.3) qué pide Qwen3 Base
- Answer: ok
- Answered: 2026-11-25

## Q-7
- Refs: 0.4.0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Dónde se fijan los parámetros de muestreo y qué se guarda en cada toma?
- Recommendation: Objeto opcional `sampling` (temperature, topK, topP, repetitionPenalty, greedy y los sub-* del sub-talker) en el pedido voice y line, con valores por defecto en la configuración del proyecto y, si faltan, los del checkpoint (0,9 / 50 / 1,0 / 1,05) en el catálogo del motor; al motor se le pasan siempre explícitos y la toma guarda los efectivos
- Answer: ok
- Answered: 2026-11-26

## Q-8
- Refs: 0.4.0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Qué «pruebas sin oído» automáticas lleva cada toma?
- Recommendation: Sí, cada toma, al generarse, con la biblioteca estándar: segundos por carácter fuera de rango (bucles o cortes), silencio interno más largo que X, recorte (clipping), nivel muy bajo y silencio final largo; son avisos en la toma, no bloquean; umbrales en la configuración del proyecto. Más una orden `gvoice take replay` que regenera con los mismos parámetros y compara el sha256 (reproducibilidad, E8)
- Answer: ok
- Answered: 2026-11-26

## Q-9
- Refs: 0.4.0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Cómo es la ficha de escucha?
- Recommendation: Lista de criterios por proyecto con los 5 de la investigación por defecto ((a) θ en hace/cinco/zona, (b) sin acento inglés ni seseo, (c) sin ruido, eco, siseo ni deriva infantil, (d) tono y entonación, (e) estabilidad); cada uno sí/no/sin oír y una nota por toma; marcar «no» en uno eliminatorio avisa al elegir la toma, no lo impide; se rellena en la interfaz y con `gvoice take rate`
- Answer: ok
- Answered: 2026-11-26

## Q-10
- Refs: 0.4.0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Se parte 0.4.0 en estos pasos?
- Recommendation: 0.4.1 muestreo (esquema, motor, toma), 0.4.2 pruebas sin oído, 0.4.3 ficha de escucha (núcleo y CLI), 0.4.4 interfaz (muestreo en el diálogo, avisos y ficha en la toma), 0.4.5 en la Deck (persona): E1-E8 y cierre de F2.6
- Answer: ok
- Answered: 2026-11-26

## Q-11
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Gallego: ¿con qué voz probamos? a) prueba corta de dos caminos con el filtro, b) seguir solo con Matcha-Celtia (pasan2), c) solo Qwen con lectora-es
- Recommendation: a: prueba corta de 3 trozos con dos caminos (Qwen+lectora-es leyendo gallego y Matcha-Celtia con la receta pasan2) y el filtro gallego decide qué escuchas
- Answer: a
- Answered: 2026-11-30

## Q-12
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Inglés: ¿misma voz que el castellano (huella lectora-es)? a) sí, b) otra voz nativa inglesa
- Recommendation: a: inglés con la huella de lectora-es (misma voz y tono que el castellano)
- Answer: a
- Answered: 2026-11-30

## Q-13
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Inglés: ¿acento? a) inglés limpio, b) vale un ligero deje castellano (la narradora es española)
- Recommendation: a: acento inglés limpio; si sale con deje castellano, se prueban semillas antes de aceptarlo
- Answer: a
- Answered: 2026-11-30

## Q-14
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Orden: a) gallego y luego inglés, b) inglés primero (más rápido) y luego gallego
- Recommendation: a: gallego primero como pides; si se atasca, se adelanta el inglés y el gallego sigue después
- Answer: a
- Answered: 2026-11-30

## Q-15
- Refs:
- Status: answered
- Asked: 2026-12-05
- Question: Actualizar ramas (2026-12-05): main y ccr-5e26fc26-igtd9z quedaron al día; fusionar origin/main en claude/via1-clonado choca en la misma lógica por los dos lados (queue.py, worker.py, cli.py, orders.py, effects.py, interfaz). ¿Cómo seguir? a) tarea aparte que porta C2/C3 sobre la cola de R3, b) dejar la rama sin fusionar de momento
- Recommendation: a: tarea propia con la cola ya acabada; hoy no se fusiona
- Answer: a
- Answered: 2026-12-05

## Q-16
- Refs: Q-5
- Status: answered
- Asked: 2026-12-05
- Question: La guarda 0.8.2 bloquea al subagente de la fusión: ¿a) traer antes el flujo de main, b) terminar en una sesión abierta en el worktree?
- Recommendation: a: traer antes el flujo 0.10.1 a la rama
- Answer: a
- Answered: 2026-12-05

## Q-17
- Refs: Q-5
- Status: answered
- Asked: 2026-12-05
- Question: main tiene voces sample y la rama voces clip: ¿cómo se fusionan?
- Recommendation: conservar las dos y unificar en tarea aparte
- Answer: conservar las dos y unificar aparte
- Answered: 2026-12-05

## Q-18
- Refs: Q-5
- Status: answered
- Asked: 2026-12-05
- Question: Q-1 a Q-5 repetidas entre main y la rama: ¿renumerar?
- Recommendation: renumerar las de la rama a Q-11 a Q-15
- Answer: renumerar
- Answered: 2026-12-05

## Q-19
- Refs: Q-5
- Status: answered
- Asked: 2026-12-05
- Question: B1 y B2 hechos en los dos lados: ¿cómo quedan en el plan?
- Recommendation: una fila por barrido citando ambos commits
- Answer: una fila por barrido
- Answered: 2026-12-05

## Q-20
- Refs:
- Status: answered
- Asked: 2026-12-05
- Question: Retro antes de main, P1: proponer al flujo que el pre-commit rechace un commit que quita líneas del ledger. ¿a) aprobar, b) rechazar?
- Recommendation: a: aprobar
- Answer: a
- Answered: 2026-12-05

## Q-21
- Refs:
- Status: answered
- Asked: 2026-12-05
- Question: Retro, P2: un solo barrido de leves B5 (voces por huella + worker.py) en la versión siguiente a 0.3.0. ¿a) aprobar, b) solo el de huella, c) rechazar?
- Recommendation: a: aprobar
- Answer: a
- Answered: 2026-12-05

## Q-22
- Refs:
- Status: answered
- Asked: 2026-12-05
- Question: Retro, P3: nota en gw-opt-tokens.md para no leer pending.md entero. ¿a) aprobar, b) rechazar?
- Recommendation: a: aprobar
- Answer: a
- Answered: 2026-12-05

## Q-23
- Refs: B5
- Status: answered
- Asked: 2026-12-05
- Question: ¿Cómo va B5 (claude/b5-leves) a main? (a) en su propio PR ahora; (b) junto con C4-C7
- Recommendation: a: PR propio ahora (retro y cierre), así C4-C7 parte de main con B5 dentro y su PR es más pequeño
- Answer: a
- Answered: 2026-12-05

## Q-24
- Refs: P-pr8qdt, P-b55kqz, 0.5.0
- Status: answered
- Asked: 2026-12-08
- Question: ¿Por dónde seguimos? a) P-pr8qdt: revendorizar grun 0.6 y registrar el servidor (PR pequeño desde main); b) P-b55kqz: marca (solo docs y SVG, PR desde main); c) P4 Cotovía y P6 reconocedor de 0.5.0 en esta rama (instalan y ocupan la Deck); d) C4-C7 y release 0.3.0
- Recommendation: a: P-pr8qdt (grun 0.6) primero, en rama propia desde main: PR pequeño, sin carga para la Deck; luego P-b55kqz; P4/P6 después, cuando haya tiempo para tener la Deck ocupada
- Answer: a
- Answered: 2026-12-08

## Q-25
- Refs: P-pr8qdt
- Status: answered
- Asked: 2026-12-08
- Question: ¿Retiramos el alias GVOICE_STATE_HOME de gvoice/paths.py? a) sí, queda solo GALIVELOP_STATE_HOME (el de grun); b) mantenerlo
- Recommendation: a: retirarlo, como runtime en R3.2; solo lo usa un test, no está documentado, y con él el candado de gvoice y el registro de grun podrían quedar en carpetas distintas
- Answer: a
- Answered: 2026-12-08

## Q-26
- Refs: P-nrc5aa
- Status: answered
- Asked: 2026-12-10
- Question: P-nrc5aa (portal-galivelop pide 24 audios de voz, es/gl/en): ¿a) aceptar y hacerlo ahora, b) aceptar para después de P-b55kqz (hoja de marca), c) rechazar?
- Recommendation: a
- Answer: aplazado: primero avanzar el desarrollo del generador, los audios se generan después
- Answered: 2026-12-10

## Q-27
- Refs: C4
- Status: answered
- Asked: 2026-12-10
- Question: El filtro ya admite gl-ES. ¿Puede el generador hacer audio gallego con Qwen (receta aprobada de oído: lectora-es en modo Spanish)? a) dejarlo en error; b) permitirlo con una opción explícita en el pedido
- Recommendation: b
- Answer: b
- Answered: 2026-12-10

## Q-28
- Refs: Q-27
- Status: answered
- Asked: 2026-12-10
- Question: La opción de gallego solo vale en voces gl-ES y la receta usa lectora-es (es-ES). a) registrar lectora-es también como voz gl-ES desde el mismo clip; b) que la opción convierta en gallega la línea de una voz es-ES
- Recommendation: a
- Answer: a
- Answered: 2026-12-10

## Q-29
- Refs: C6
- Status: answered
- Asked: 2026-12-10
- Question: Una voz diseñada sin locale va al filtro como 'und', queda en error y con la puerta de C6b pediría --force. a) exigir locale al crear la voz; b) suponer un idioma por defecto
- Recommendation: a
- Answer: a
- Answered: 2026-12-10

## Q-30
- Refs: Q-29
- Status: answered
- Asked: 2026-12-10
- Question: Las voces clonadas y de huella sin --locale siguen llegando al filtro como 'und' y su toma pide --force. a) exigir también locale en ellas; b) dejarlo así
- Recommendation: a
- Answer: a
- Answered: 2026-12-10

## Q-31
- Refs: P-gsgy85
- Status: answered
- Asked: 2026-12-15
- Question: ¿Aceptas P-gsgy85 (Portal: inicio/05-participa con la despedida «Gracias por escuchar», en es, gl y en)? a) aceptar y generar ya b) aceptar y dejar las listas preparadas, sin lanzar el motor c) rechazar
- Recommendation: a) aceptar y generar ya: es solo inicio/05-participa con la despedida; a ritmo de la tanda del 2026-12-14, unos 30 minutos de motor en la Deck, más la escucha
- Answer: a
- Answered: 2026-12-23

## Q-32
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-23
- Question: ¿Qué toma va para la prueba del vídeo: 1, 2, 3 o una mezcla por escenas (8, 9, 10)?
- Recommendation: La que mejor suene de oído; las tres pasan el filtro
- Answer: toma 3 entera
- Answered: 2026-12-23

## Q-33
- Refs: P-gsgy85, P-5v9dav, P-qt0yf6, P-nehp8e
- Status: answered
- Asked: 2026-12-23
- Question: ¿Valen los 23 audios en castellano de entrega-2026-12-23?
- Recommendation: Escucharlos con escuchar-es.m3u y decir solo los que no valgan
- Answer: sí, valen los 23
- Answered: 2026-12-23

## Q-34
- Refs: P-k4f7q6
- Status: answered
- Asked: 2026-12-23
- Question: ¿Se acepta la orden de estado de gvoice en JSON y el lanzador instalado en ~/.local/bin?
- Recommendation: Aceptar: Terminal la espera y es código pequeño
- Answer: aceptar
- Answered: 2026-12-23

## Q-35
- Refs: P-y8sxsb
- Status: answered
- Asked: 2026-12-23
- Question: ¿Se acepta que los AppImage vivan en ~/Desktop/galivelop-apps/ con el icono de cada app?
- Recommendation: Aceptar: basta anotarlo como regla hasta que haya AppImage
- Answer: aceptar como regla
- Answered: 2026-12-23

## Q-36
- Refs: P-x4ncn6
- Status: answered
- Asked: 2026-12-23
- Question: ¿Se acepta usar gmod como fuente de los modelos y la máquina de gvoice?
- Recommendation: Aceptar, pero para una versión posterior: toca motores y perfiles
- Answer: aceptar para una versión posterior
- Answered: 2026-12-23

## Q-37
- Refs: P-66ewt9
- Status: answered
- Asked: 2026-12-23
- Question: ¿Se acepta montar la skill de vídeo gw-media-video 0.3.1?
- Recommendation: Aceptar: es copiar la skill; el motivo de marca se propone aparte
- Answer: aceptar
- Answered: 2026-12-23

## Q-38
- Refs: P-66ewt9
- Status: answered
- Asked: 2026-12-23
- Question: ¿Qué motivo (lo único que se mueve en todos los vídeos del proyecto) va en docs/marca.md? a) la onda se dibuja de izquierda a derecha con el audio real que suena; b) una línea del guion se estira y se vuelve la onda de esa frase; c) varias tomas apiladas como ondas: las descartadas se aplanan y queda la elegida
- Recommendation: a: concreta lo que la marca ya dice («la onda como dato») y es un dato real
- Answer: a
- Answered: 2026-12-23

## Q-39
- Refs: P-cd3xz3
- Status: answered
- Asked: 2026-12-23
- Question: ¿La receta nueva (1.7B, clip claro, temperatura 0,6) pasa a ser la del castellano en los próximos pedidos?
- Recommendation: Sí, si el oído lo confirma en presentacion-es.wav
- Answer: a
- Answered: 2026-12-23

## Q-40
- Refs: P-cd3xz3
- Status: answered
- Asked: 2026-12-23
- Question: ¿Se aprueban los cinco tonos: lectura, cuenta, guia, dato y sereno?
- Recommendation: Sí a los cinco; un clip por tono, empezando por cuenta y lectura
- Answer: a
- Answered: 2026-12-23

## Q-41
- Refs: A-e1w94y
- Status: answered
- Asked: 2026-12-23
- Question: ¿Pongo en .claude/gw.json el checkWrapper de gvrun, para que el check espere turno de CPU (aviso A-e1w94y de galivelop-runtime)?
- Recommendation: sí: el flujo instalado ya lo admite y sin gvrun corre igual; a cambio, un push puede esperar turno
- Answer: sí
- Answered: 2026-12-23

## Q-42
- Refs: P-shas8r
- Status: answered
- Asked: 2026-12-24
- Question: ¿Se acepta P-shas8r (Portal): regrabar el 02-vistazo de Image Generator 0.15 en es, gl y en?
- Recommendation: Sí: son 3 audios y el Portal los espera; el castellano, con la receta de la página vieja o regenerando la página entera, para que no se note el cambio
- Answer: aceptar
- Answered: 2026-12-24

## Q-43
- Refs: P-hwnbx4
- Status: answered
- Asked: 2026-12-24
- Question: ¿Se acepta P-hwnbx4 (social-manage): la frase de la fragua con otra voz, en dos lecturas, y dos parejas antes/después para LinkedIn?
- Recommendation: Sí, antes del 12 de enero: las parejas ya están grabadas; la frase de la fragua pide una voz que no sea la del Portal, y esa hay que elegirla de oído
- Answer: aceptar
- Answered: 2026-12-24

## Q-44
- Refs: P-p3rf98
- Status: answered
- Asked: 2026-12-24
- Question: ¿Se acepta P-p3rf98 (social-manage): una frase en inglés a -23 y -16 LUFS con sus notas de NISQA?
- Recommendation: Sí, antes del 8 de enero: seis tomas de una frase en inglés y cuatro notas del filtro
- Answer: aceptar
- Answered: 2026-12-24

## Q-45
- Refs: P-59774g
- Status: answered
- Asked: 2026-12-24
- Question: ¿Se acepta P-59774g (anime-generator): un JSON con los tiempos de cada palabra y sonido junto al audio?
- Recommendation: Sí, sin fecha y detrás de lo demás: es un contrato nuevo de gvoice; primero, una prueba de precisión de los tiempos por palabra y por sonido
- Answer: aceptar
- Answered: 2026-12-24

## Q-46
- Refs: P-cd3xz3
- Status: answered
- Asked: 2026-12-24
- Question: ¿Qué clip vale para cada tono (escucha/entrega-2026-12-24-clips/): cuenta-1 o cuenta-2, y guia-1 o guia-2?
- Recommendation: Elegir de oído una de cada; si guia suena igual que cuenta, grabarla otra vez con un guion de frases más cortas, para que baje el ritmo
- Answer: cuenta-2 y guia-2
- Answered: 2027-01-01

## Q-47
- Refs: P-shas8r
- Status: answered
- Asked: 2026-12-24
- Question: ¿Se aprueban de oído los tres 02-vistazo de Image Generator (escucha/entrega-2026-12-24-portal/)?
- Recommendation: Sí, si «probar a mano» (es) y «bandexa» (gl) se oyen bien
- Answer: ok, aprobados
- Answered: 2026-12-27

## Q-48
- Refs: P-p3rf98
- Status: answered
- Asked: 2026-12-24
- Question: ¿Se aprueba de oído la frase en inglés para social-manage (escucha/social-2027-01-c2/)?
- Recommendation: Sí, si «exactly» se oye bien y no falta ninguna sílaba
- Answer: ok, aprobada
- Answered: 2026-12-27

## Q-49
- Refs: P-hwnbx4
- Status: answered
- Asked: 2026-12-24
- Question: ¿Vale la voz de la fragua, con sus dos lecturas (escucha/social-2027-01-hwnbx4/entrega/fragua-1.wav y fragua-2.wav)?
- Recommendation: Llevar las dos a social-manage si la voz te encaja con quien lleva la fragua; si no, hay otras cuatro voces grabadas y filtradas
- Answer: ok, vale la voz
- Answered: 2026-12-27

## Q-50
- Refs: P-hwnbx4
- Status: open
- Asked: 2026-12-24
- Question: ¿Qué pareja antes/después va al vídeo de LinkedIn (escucha/social-2027-01-hwnbx4/entrega/pareja-1-* o pareja-2-*)?
- Recommendation: La pareja 1, que es la que más cambia de tono (1,0 semitonos frente a 0,6)

## Q-51
- Refs: P-2fqf5g
- Status: answered
- Asked: 2026-12-25
- Question: ¿Qué números valen de los 16 gritos de Tarkor (tarkor/gritos-2026-12-25/escucha/00-todo-seguido.wav: 1-8 «Tugh», 9-16 «Rokthar»), o ninguno llega y se graba a personas?
- Recommendation: Una de ellos y una de ellas por palabra; con las voces validadas se graban después «Kort'ikar» y «¡En marcha!», que el pedido marca como primeras
- Answer: Valen las 16, las de ellos y las de ellas
- Answered: 2026-12-25

## Q-52
- Refs:
- Status: answered
- Asked: 2026-12-25
- Question: ¿Qué tomas de emociones gustan (portal/voz/emociones-2026-12-25/escucha-2/), frente a la lectura de hoy (las que acaban en 0-hoy)?
- Recommendation: Decir por emoción si se nota y si sigue siendo la lectora; las que gusten pasan a marcas por frase en el guion
- Answer: Solo vale 2-miedo-2 (muy lograda). Suenan latinas: broma-1, miedo-1, tristeza-1, tristeza-2, enfado-1, sorpresa-1, rotunda-1 y rotunda-2. Broma-2 no tiene tono de broma. Las de hoy de tristeza, enfado y sorpresa suenan neutras
- Answered: 2027-01-01

## Q-53
- Refs: P-2fqf5g
- Status: answered
- Asked: 2026-12-25
- Question: ¿Valen las 60 tomas de las cinco palabras nuevas de Tarkor (tarkor/gritos-2026-12-25-2/escucha/0*-seguido.wav: en cada audio, 1-6 ellos y 7-12 ellas)?
- Recommendation: Quitar solo las que no gusten, por palabra y número; lo que quede se entrega al repo de música
- Answer: me gustan todas; guardar las entonaciones como referencia para Tarkor
- Answered: 2026-12-27

## Q-54
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-25
- Question: ¿Grabo ya las escenas 3 a 5 del guion nuevo del vídeo de Tarkor («Grito mi nombre»), en castellano y en dos lecturas, o sigue parado el vídeo?
- Recommendation: Sí, hoy: son 3 trozos cortos y el plazo es el 31. Si gustan las tomas de tristeza de la Q-52, la escena 3 se graba también con ese clip
- Answer: Sí, organizado con gvrun
- Answered: 2026-12-25

## Q-55
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-25
- Question: ¿Qué lectura de las escenas 3 a 5 de Tarkor vale (escucha/entrega-2026-12-25-video/): A, B o ninguna?
- Recommendation: Elegir una de oído; si la escena 3 no suena triste o todo va deprisa, no entregarla y grabar otra lectura más lenta, con el clip de tristeza de la Q-52 si gusta
- Answer: Ninguna: gusta la lectura, pero la voz de la lectora es demasiado limpia para narrar esta historia; prefiere la voz del orco macho
- Answered: 2026-12-25

## Q-56
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-25
- Question: ¿Qué voz de orco narra el vídeo de Tarkor (<datos>/proyectos/tarkor/narrador-2026-12-25/escucha/): 1, 2, 3, 4 o ninguna?
- Recommendation: La que suene a alguien que lo cuenta de cerca; si ninguna sigue siendo el orco elegido, se diseñan más clips calmados. Con la elegida se graban las escenas 3 a 5 enteras, en dos lecturas
- Answer: Ninguna: la mejor es la 4 y aun así mala. Suenan a español latinoamericano, no a castellano, y demasiado limpias: ni a orco ni graves
- Answered: 2026-12-25

## Q-57
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-25
- Question: ¿Qué versión del narrador orco vale (<datos>/proyectos/tarkor/narrador-2026-12-25/escucha3/): 1 (ronco), 2 (hondo) o ninguna?
- Recommendation: La que suene más a orco sin que cueste entenderla; con ella se graban las escenas 3 a 5 enteras, en dos lecturas. Si aún suena poco a orco, decir si falta grave o falta ronquera
- Answer: Ninguna: malísimas, parecen una mala versión de Darth Vader
- Answered: 2026-12-25

## Q-58
- Refs: P-y9gw47
- Status: open
- Asked: 2026-12-25
- Question: Narrador orco de Tarkor: ¿qué camino? A) criba de orcos hablados del propio motor y clonado con la mejor toma; B) ZONOS3-Mini, motor nuevo que admite la zeta en fonemas; C) ElevenLabs, con cuenta de la persona, para llegar al 31 de diciembre. Cerradas: que la persona se grabe (no quiere) y la conversión de timbre (`escucha5/`, `escucha6/`). Detalle: `docs/investigacion/2026-12-25-voces-de-criatura.md`
- Recommendation: A primero (0 €, nada que instalar, prueba en marcha); si falla, B (A ya está hecha: se decide con Q-59); C solo si el 29 de diciembre no hay voz

## Q-59
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-26
- Question: Narrador orco de Tarkor (escenas 3 a 5): ¿vale alguna? a) 1-orco-bronco; b) 2-orco-profundo; c) ninguna. En <datos>/proyectos/tarkor/narrador-2026-12-25/escucha7/
- Recommendation: La 1: dice todas las zetas y es la más parecida al orco 1 aprobado
- Answer: Ninguna: ha mejorado, muy limpia, bien entonada, acentúa y da vida donde toca, pero sigue sonando a humano, ahora shakespeariano, no a orco
- Answered: 2026-12-26

## Q-60
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-26
- Question: Narrador orco de Tarkor con garganta de criatura: ¿vale alguna? a) 1-orco-grande-ronco; b) 2-orco-grande-del-motor; c) ninguna. En <datos>/proyectos/tarkor/narrador-2026-12-25/escucha8/
- Recommendation: La 1: es la más ronca y dice todas las zetas; si aún suena a persona, decir qué lo delata (tono, manera de recitar o limpieza)
- Answer: Las dos: el estilo y el tipo de voz ya están, pero falta que suene mejor, más épica y mejor grabada; aún hay ruido y rasgado de más que suena sucio. Se pide nivel estudio.
- Answered: 2026-12-26

## Q-61
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-26
- Question: ¿Suena ya a estudio alguno de los dos orcos de escucha9/ (1-orco-ronco, 2-orco-grave), y prefieres la versión seca o la épica?
- Recommendation: Escuchar primero las secas (para juzgar la limpieza) y luego las épicas; si vale una, se hace la segunda lectura con ella.
- Answer: El 1 (orco ronco) en seco, 7/10, bastante bien: este es el camino. Falta pulir detalles para dejarlo más limpio, y quizá una narración con más sentido: el guion actual le parece bastante malo y no deja apreciar la voz.
- Answered: 2026-12-26

## Q-62
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-26
- Question: ¿Qué nota tienen los dos monólogos de escucha10/ (A la promesa, B junto al fuego), y se propone a Social cambiar el guion del vídeo a primera persona?
- Recommendation: Si gusta, proponer a Social que el orco cuente su historia en primera persona en las escenas 3 y 4 del vídeo y dejar la explicación del juego para otra voz o para rótulos.
- Answer: 1: 7/10 los dos, no nota mucha mejora. 2: sin contestar.
- Answered: 2026-12-26

## Q-63
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-26
- Question: ¿Se nota la diferencia en escucha11/0-antes-y-despues.wav y qué nota tienen A y B?
- Recommendation: Si se nota, fijar esta cadena para las escenas 3 a 5; si no se nota, cambiar de motor (VoxCPM2, 48 kHz de origen) en vez de seguir puliendo.
- Answer: No dice si nota la calidad. El orco suena poco inteligente y es especialmente avispado: hay que cambiarlo.
- Answered: 2026-12-26

## Q-64
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-26
- Question: ¿Se propone a Social cambiar el guion del vídeo a primera persona?
- Recommendation: Sí: Gorhorn en primera persona en las escenas 3 y 4, y la explicación del juego en rótulos o con otra voz.
- Answer: Sí, pero sin decir que es pequeño para ser orco.
- Answered: 2026-12-26

## Q-65
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-26
- Question: De escucha12/, ¿cuál se queda como voz de Gorhorn, 1 (la elegida, más ágil) o 2 (más grave y socarrona), y suena ya avispado?
- Recommendation: La 2: es la más limpia según la medida y la ironía se apoya en una voz más grave; la 1 si importa más mantener el timbre ya elegido.
- Answer: La 2 (más grave y socarrona): «este es el camino, suena muy bien». Le falta un poquito más de rasgado y un poquito de toque a criatura.
- Answered: 2026-12-27

## Q-66
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-27
- Question: De escucha13/, ¿qué punto de rasgado y criatura se queda: 1, 2 o 3?
- Recommendation: La 2: suma el rasgado suave y un cuerpo algo mayor, que es lo pedido.
- Answer: un punto medio entre la 2 y la 3: la 2 no llega y la 3 suena sucia, aunque su gravedad y rasgado son los correctos
- Answered: 2026-12-27

## Q-67
- Refs: P-zxpdnp
- Status: answered
- Asked: 2026-12-27
- Question: ¿Aceptas la petición P-zxpdnp del Portal (3 audios de inicio/02-proyectos: es, gl y en)?
- Recommendation: Sí, y hacerla después del orco.
- Answer: sí
- Answered: 2026-12-27

## Q-68
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-28
- Question: ¿Qué tomas en inglés de Gorhorn valen (para-escuchar-orco-en-2026-12-28.m3u): 03-a o 03-b, y 04-a, 04-b o 04-c?
- Recommendation: Una de 3 y una de 4, de oído; escuchar que «Serhu» suene bien y la pausa antes de la última frase
- Answer: Toma 3 para la escena 3 y toma 8 para la 4
- Answered: 2026-12-28

## Q-69
- Refs: P-x32b7w
- Status: answered
- Asked: 2026-12-28
- Question: ¿Aceptas la petición P-x32b7w del Portal (2026-12-28: regrabar inicio 02-proyectos, alvaro-garcia-grana 03-proyectos, galivelop-models, tarkor y workflow sin cifras que cambian, en es, gl y en, y dejar adelantos de cabecera y vistazo por versión)?
- Recommendation: Sí: sustituye a P-zxpdnp; primero sus trozos (es, gl, en), después del orco, y los adelantos por versión como tarea aparte.
- Answer: Sí (la persona: aceptar las peticiones del Buzón)
- Answered: 2026-12-28

## Q-70
- Refs: P-kpc6b1
- Status: answered
- Asked: 2026-12-28
- Question: Prueba de Gorhorn (para-escuchar-tarkor-2026-12-28.m3u): ¿qué toma vale de la frase 1 (1-a/b/c), de la 4 (4-a/b/c) y de la 9 (9-a/b/c)?
- Recommendation: Una de cada frase, de oído; comprobar que «Gorhorn» y «Maktor» suenan como quieres.
- Answer: Las c: 1-c, 4-c y 9-c
- Answered: 2026-12-28

## Q-71
- Refs: P-kpc6b1
- Status: answered
- Asked: 2026-12-28
- Question: Gorhorn, resto en español (para-escuchar-tarkor-resto.m3u): ¿qué toma vale de la 2 (solo 2-a), 3 (a/b/c), 5 (a/b/c), 6 (a/b/c), 7 (a/b) y 8 (a/b/c)?
- Recommendation: Una de cada frase, de oído; si la 2-a no convence, genero más de la 2.
- Answer: Todas las c (la frase dos solo tenía una toma; la siete no tenía c, por confirmar)
- Answered: 2026-12-28

## Q-72
- Refs: P-kpc6b1
- Status: answered
- Asked: 2026-12-29
- Question: Gorhorn en inglés, frases 8 y 9 (para-escuchar-tarkor-ingles-8-9.m3u): ¿qué toma vale de cada una (a/b/c)? El resto: c, y b en la 3.
- Recommendation: La c, como en las demás, si suena bien.
- Answer: c en las dos
- Answered: 2026-12-29

## Q-73
- Refs: P-r2m3vz
- Status: answered
- Asked: 2026-12-30
- Question: ¿Acepto P-r2m3vz (video-generator): apertura nueva de Tarkor en voz de Gorhorn, un WAV por párrafo, y el grito de un niño orco?
- Recommendation: Sí, y primero: es el guion nuevo del vídeo y sustituye a las escenas 3 y 4 de P-y9gw47; voz de Gorhorn ya elegida, más un grito sin palabras
- Answer: sí
- Answered: 2026-12-30

## Q-74
- Refs: P-xjdh90
- Status: answered
- Asked: 2026-12-30
- Question: ¿Acepto P-xjdh90 (video-generator): repetir «Buenas noches. Hoy hay cola en la fragua.» con acento de España?
- Recommendation: Sí: la misma frase desde un clip en español, dos tomas; antes del 18 de enero
- Answer: sí
- Answered: 2026-12-30

## Q-75
- Refs: P-tzyh4v
- Status: answered
- Asked: 2026-12-30
- Question: ¿Acepto P-tzyh4v (social-manage): la voz del vídeo de GVTerm, 8 frases en español y 8 en inglés, antes del 15 de enero?
- Recommendation: Sí, detrás de Tarkor y de P-hwnbx4: es la misma voz y receta que la guía del Workflow, ya aprobada de oído; «ge uve term» ya está en la lista de pronunciación
- Answer: sí
- Answered: 2026-12-30

## Q-76
- Refs: P-y9gw47
- Status: answered
- Asked: 2026-12-30
- Question: ¿Digo a social-manage que las escenas 1, 2 y 6 a 11 de «Grito mi nombre» (P-y9gw47) estarán en español el 4 de enero? Las paraste el 23 de diciembre; música las necesita antes del 8 de enero, con pausas en la escena 7
- Recommendation: Sí, español para el 4 de enero, detrás de Tarkor y de P-hwnbx4: deja cuatro días a música antes de su límite del 8; el inglés, después
- Answer: sí
- Answered: 2026-12-30

## Q-77
- Refs: P-j5d8dn
- Status: answered
- Asked: 2026-12-31
- Question: ¿Acepto P-j5d8dn (video-generator): otra grabación real de «antes», cortada en «a que ter…», para «La voz que se comía los finales», antes del 12 de enero?
- Recommendation: Sí, detrás del grito del orco: es para el 12 de enero; se busca un fallo real del generador de antes del arreglo y, si ninguno se corta tan pronto, se les dice y cambian el guion
- Answer: sí
- Answered: 2026-12-31

## Q-78
- Refs: A-be2t28
- Status: answered
- Asked: 2027-01-01
- Question: ¿Paso a un documento del repo las reglas de generación que solo están en la memoria de Claude (filtro antes de escuchar, tono del orco, sonidos sin palabras…), y al cerrar cada pieza te enseño la lista de lo que comentaste para que digas qué queda como regla?
- Recommendation: Sí a las dos: hoy esas reglas solo están en la memoria de este equipo y una sesión en otro sitio no las vería
- Answer: Como recordatorios, no como reglas: la persona sugiere y dice si le gusta o si reconoce lo que oye; en reglas solo vive la investigación contrastada
- Answered: 2027-01-01

## Q-79
- Refs: P-gcwtmq
- Status: open
- Asked: 2027-01-01
- Question: Las cuatro voces de Tarkor están guardadas como huella suelta, sin audio de referencia, y el paquete de voces para WMF hoy las deja fuera con un aviso. ¿Cómo entran? (a) el formato admite voces de solo huella, con su procedencia escrita; (b) se registran otra vez con su audio y su texto como referencia; (c) se quedan fuera
- Recommendation: a: se diseñaron por descripción, sin persona real detrás; sin esto el paquete sale vacío para WMF

## Q-80
- Refs: P-y9gw47
- Status: open
- Asked: 2027-01-01
- Question: Inglés de «Grito mi nombre»: ¿qué lectura de cada escena, a o b? Se oye con Audacious: <datos>/proyectos/portal/escucha/para-escuchar-video-en-2027-01-01.m3u (22 pistas, a y b seguidas en cada escena, al mismo volumen). Narrador (1, 2 y 5 a 11): a = receta de GVTerm, b = voz del canal. Gorhorn (3 y 4): a = nombres como se escriben, b = escritos como suenan. Ojo: en la 3, «Serhu» suena igual que «sir who» en las dos; ¿vale así o pido a Social otra pronunciación?
- Recommendation: b en el narrador (es la voz del canal y la pareja de la española que elegiste) y a en Gorhorn (escrito así, «Goirntes» suena como una sola palabra)

## Q-81
- Refs:
- Status: answered
- Asked: 2027-01-01
- Question: Emociones, ronda 3: ¿cuáles valen? Se oye con Audacious: <datos>/proyectos/portal/voz/emociones-2026-12-25/escucha-3/escucha-3.m3u (10 pistas, menos de 2 minutos; las que acaban en 0-hoy son la lectura actual de la misma frase). Por cada una: ¿se nota la emoción, suena castellana y sigue siendo la lectora?
- Recommendation: 2-enfado-1 es la más prometedora: muy distinta de la neutra y tan parecida a la lectora como la 2-miedo-2 que aprobaste. En tristeza, atender a si parece otra persona: la voz baja casi una octava
- Answer: Ninguna sirve para juzgar: se oye una voz diferente. La emoción tiene que salir en la voz de la lectora de siempre (la mujer que se usa todo el rato); si funciona en ella, se llevará a las demás
- Answered: 2027-01-01

## Q-82
- Refs: P-x4ncn6
- Status: open
- Asked: 2027-01-01
- Question: gvoice (licencia MIT) va a llevar dentro una copia de la lista de modelos de galivelop-models, que declara sus datos CC BY-NC-SA 4.0 (sin uso comercial). ¿Qué hacemos? a) pedir a galivelop-models que publique esa copia exportada como MIT, b) dejarla como CC BY-NC-SA y decirlo en un THIRD-PARTY.md de gvoice
- Recommendation: a. Es tuyo en los dos repos, así que puedes dar permiso; evita que el paquete MIT lleve dentro algo que prohíbe el uso comercial

## Q-83
- Refs:
- Status: answered
- Asked: 2027-01-01
- Question: Emociones con VoxCPM2 en la voz de la lectora (escucha-4/escucha-4.m3u): ¿1-tristeza-1, -2 y -3, 2-rotunda-1 y -2, y 3-enfado-1 y -2 son ella, tienen la emoción y suenan de España?
- Recommendation: contestar por toma: es ella sí/no, tiene la emoción sí/no, suena de España sí/no
- Answer: solo vale 3-enfado-1 (enfado-S-s2): perfecta en voz y en tono de enfado; en el resto la voz cambia tanto que no suena a la misma y además no representa el sentimiento
- Answered: 2027-01-01

## Q-84
- Refs: P-38bywh
- Status: answered
- Asked: 2027-01-01
- Question: ¿Acepto grabar otra vez las 9 frases del narrador de «Grito mi nombre» a 48 kHz? Lo pide el repo de vídeo: mismo texto y mismo personaje, y antes de las otras ocho oyes una muestra (la escena 9, 17 s). Gorhorn no se toca
- Recommendation: Sí, y pasa por delante de las emociones: la muestra la quieren el 4 de enero y el resto el 8. Se prueba con VoxCPM2, que ya está instalado y saca 48 kHz, usando como muestra la voz del narrador de ahora
- Answer: sí
- Answered: 2027-01-01

## Q-85
- Refs: P-e4b617
- Status: answered
- Asked: 2027-01-01
- Question: ¿Acepto pasar la app de voces a una ventana propia hecha con Freya y dejar su AppImage y el del instalador en galivelop-apps? Lo manda el repo de música, diciendo que lo pediste tú
- Recommendation: Sí, sin fecha: en el plan va junto al instalador (0.13.0), que ya iba con Freya. Hay que cambiar D1, que dice que la interfaz vive en el navegador
- Answer: sí
- Answered: 2027-01-01

## Q-86
- Refs: P-e2sdy4
- Status: answered
- Asked: 2027-01-01
- Question: ¿Acepto acordar con la app de música las mismas teclas, botones y formato de decisión? Cambia una cosa que ya usas: las flechas pasarían a saltar 5 segundos y cambiar de toma iría en otra tecla
- Recommendation: Sí, solo el documento por ahora: la tabla común de teclas, botones y campos. Programarlo, en una tarea aparte
- Answer: sí, aunque no las mismas sino la misma idea: quizá hay cosas que una app tenga y la otra no, y al revés, según la necesidad
- Answered: 2027-01-01

## Q-87
- Refs: P-38bywh
- Status: answered
- Asked: 2027-01-01
- Question: ¿Qué toma vale como voz del narrador de «Grito mi nombre» a 48 kHz (1, 2, 3 o ninguna)? Con ella grabo las otras ocho escenas. Están en entrega-2027-01-01-narrador-48k/para-oir, junto a la actual (0)
- Recommendation: La 1: única con el nombre y todas las frases bien transcritos; la 3 si prefieres el ritmo de ahora
- Answer: 2-otra-lectura, me gusta
- Answered: 2027-01-01

## Q-88
- Refs:
- Status: answered
- Asked: 2027-01-01
- Question: ¿Te doy a oír dos tomas de enfado que no pasan el filtro, solo para ajustarlo? Fallan únicamente en la nota de calidad, y con actrices reales el enfado fuerte también la baja
- Recommendation: Sí: con tu oído sé si el mínimo está mal puesto o si hay que cambiar de método; no cuentan como aprobadas
- Answer: si
- Answered: 2027-01-01

## Q-89
- Refs: P-38bywh
- Status: answered
- Asked: 2027-01-02
- Question: ¿Te valen las siete escenas nuevas del narrador (1, 5, 6, 7, 8, 10 y 11)? Cada una está junto a la actual en entrega-2027-01-02-narrador-escenas/para-oir/
- Recommendation: Sí a las siete, si suenan a la misma voz y nada te chirría; la 10 dura 1,4 s más que la actual y vídeo lo acepta
- Answer: si
- Answered: 2027-01-02

## Q-90
- Refs:
- Status: answered
- Asked: 2027-01-02
- Question: ¿Cómo suenan las dos tomas de enfado de escucha-5-ajustar-filtro/? No pasan el filtro y son solo para ajustarlo
- Recommendation: Di de cada una si suena limpia y si te crees el enfado; con eso ajusto el mínimo o cambio de método
- Answer: los veo bien
- Answered: 2027-01-02

## Q-91
- Refs: P-38bywh
- Status: answered
- Asked: 2027-01-02
- Question: Escena 2 del narrador, en entrega-2027-01-02-narrador-escenas/para-oir/: ¿02-b-nueva o 02-c-mas-pausada?
- Recommendation: La b: dura casi lo mismo que la actual y la voz cae en las cuatro partes
- Answer: bien, la b
- Answered: 2027-01-02
