# Plan: generador de voces local reutilizable

Un generador de voces con IA local, para desarrollo, que cualquier proyecto puede usar: diseña voces, las fija para
cada modelo, pregenera frases y exporta un paquete de voces que el juego reproduce con su propio motor. Nace de
`World-Maker-Fantasy/docs/arquitectura/reutilizables/02-voces-y-sonidos-locales.md` (WMF), revisado el 2026-10-25 en
[investigacion/2026-10-25-estado-voz.md](investigacion/2026-10-25-estado-voz.md). Vocabulario en
[GLOSSARY.md](../GLOSSARY.md).

## Decisiones de diseño

Tomadas con `grilling` el 2026-10-25, en tres rondas. Investigación: [estado de la voz](investigacion/2026-10-25-estado-voz.md) y
[banco de pruebas en la Deck](investigacion/2026-10-25-banco-deck.md).

| # | Decisión | Por qué |
|---|---|---|
| D1 | **Gemelo de `galivelop-image-generator`**: un servicio local por máquina con API HTTP, CLI y web; Python 3 solo stdlib con `unittest` como check; pedidos con clave, intentos, una elegida con deshacer y cola persistente; perfil de máquina con las protecciones de la Deck; registro JSONL en el formato de `opt-ai`; contrato y código en inglés, textos visibles en es/en | El diseño de imágenes ya está cerrado (su `docs/plan.md`, D1-D27) y los proyectos usan los dos igual |
| D2 | **Herramienta de desarrollo, no de juego**: diseña, fija, pregenera y exporta un **paquete de voces** (referencia `.wav`/`.txt`, `.spk`/`.rvq` por modelo, cadena de efectos como datos); en el juego, la voz en el momento la da `tts-server` de `qwentts.cpp` cargando el paquete, con la cola y la caché en el backend del juego. Este repo da el formato del paquete y una guía de integración | Sin Python en la máquina del jugador; `tts-server` ya habla la API de OpenAI. ADR [0001](adr/0001-herramienta-de-desarrollo.md) |
| D3 | **No conoce el dominio**: sabe de voces, cadenas de efectos y frases; razas, narrador y qué NPC usa qué voz los decide cada proyecto en su configuración | Si no, quedaría atado a Tarkor. ADR [0002](adr/0002-generador-sin-dominio.md) |
| D4 | Motor **`qwentts.cpp` con commit fijo**, compilado por `instalar.sh` (en el sistema si tiene herramientas de compilación; si no, en un contenedor), **Vulkan primero y CPU de respaldo**; modelos Qwen3-TTS GGUF Q8_0. **Kokoro** (Apache-2.0) es el plan de emergencia; Piper queda fuera por ser GPL-3.0; VoxCPM2 se revisa más adelante | No publica binarios; español confirmado; riesgo de Vulkan en APU AMD (issue #41) |
| D5 | **Fauna dentro del alcance, en la fase final**: fuentes CC0 con registro de licencia por archivo y cadenas de efectos aplicadas en desarrollo con `ffmpeg`. El audio generativo queda fuera hasta verificar su licencia. **Un solo formato de cadena de efectos** para voces (las aplica el juego al reproducir) y fauna (se aplican aquí al preparar) | Mismo trabajo de oído y mismo dato para los dos usos |
| D6 | **Banco de pruebas en la Deck antes de cerrar el diseño**: compilar con CPU y Vulkan, medir RTF y memoria con 0,6B y 1,7B, probar el español | Si Vulkan falla o el RTF no da, cambian los niveles de hardware o el motor |
| D7 | El núcleo genérico se **copia de `gimg`** (rutas, proyectos, pedidos, límites, registro, esquemas, textos) a `gvoice/`, con el origen anotado (`gimg@<sha>`) en cada módulo; al estar estables los dos, se propone al repo de imágenes extraer un núcleo común | Un núcleo compartido ya ataría dos repos a mitad de su F1, y desde aquí no se modifica el de imágenes |
| D8 | **Candado por máquina** compartido por los generadores: `flock` sobre `~/.local/state/galivelop/gpu.lock` mientras se genera; lo que llega mientras tanto espera en la cola. Se propone al de imágenes | En la Deck no caben una imagen y una voz a la vez |
| D9 | Orden **`gvoice`**, configuración del proyecto **`galivelop-voices.json`**, carpeta de datos **`~/.local/share/galivelop-voice/`** (motor en `engine/`, modelos en `models/`) | Mismo patrón que `gimg` / `galivelop-images.json` |
| D10 | **Tres tipos de pedido** sobre el mismo núcleo: `voice` (diseño: intentos = tomas con semilla, la elegida es la referencia), `line` (frase: voz + texto, la elegida es el audio entregado) y, en la fase final, `sound` (fauna). Al elegir una referencia, el generador **fija** la voz (una **huella** por cada modelo Base que declare el proyecto); si cambia la referencia, sus frases elegidas quedan **desfasadas** y no se regeneran solas | Mismo ciclo de intentos y elegida que las imágenes; regenerar en bloque lo decide la persona |
| D11 | **Ficha de diseño** con las 12 claves de la plantilla como campos opcionales más `extra` libre; el generador arma el instruct en inglés en orden fijo. Semilla y texto de prueba van en el pedido. **Aviso** (no bloqueo) por deriva infantil: edad no adulta o sin decir, y palabras vetadas (`bright`, `cute`, `small`, `light`, `childlike`, `high-pitched`), sugiriendo `airy`, `breathy`, `soft-spoken`, `whispering` | El instruct es texto libre (no hay claves oficiales); lo comprobable lo hace un script |
| D12 | **Cadenas de efectos definidas por su significado en `ffmpeg`**, con vocabulario cerrado: paso alto, paso bajo, ecualizador, ganancia, saturación suave, reverberación por convolución (respuesta de impulso en el paquete), coro y tono en semitonos (`asetrate`+`atempo`, mueve también los formantes). El generador las compila a un grafo de filtros para la escucha previa y la fauna; **el juego aplica el mismo grafo con `ffmpeg` en su backend** (LGPL, proceso aparte). Web Audio queda en la guía como aproximación para juegos solo de navegador | Cambia el documento de origen: Web Audio no cambia el tono sin cambiar la velocidad, y lo que se oye al ajustar debe ser lo que suena en el juego. Desplazar solo los formantes necesita `rubberband`, que este `ffmpeg` no trae |
| D13 | **Paquete de voces** en la carpeta de entrega del proyecto: `pack.json` (commit del motor, modelos con sha256, versión del formato), `voices/<clave>/` (`voice.json`, `reference.wav`, `reference.txt`, `prints/<modelo>.spk/.rvq`), `effects/<nombre>.json` con sus respuestas de impulso y `lines/<clave>.wav`. Las frases pregeneradas van **en seco**: el juego les aplica la cadena igual que a las del momento | Un solo camino de reproducción; con la referencia dentro, el juego rehace una huella si cambia de modelo |
| D14 | **Niveles de hardware del juego**: Deck/mínimo, 0.6B Base en Vulkan con `tts-server` cargado mientras se juega (~1,3 GB); GPU dedicada de 6 GB o más, 1.7B Base; sin Vulkan usable, Kokoro solo para narración. La CPU, solo para el generador en desarrollo. La configuración del proyecto declara para qué modelos se sacan huellas (por defecto 0.6B y 1.7B Base) | Banco: Vulkan da RTF ~1 (0.6B con `tts-server` 0,55 y primer audio en 0,26 s en caliente); la CPU, de 4 a 18 |
| D15 | **Perfil de máquina `steam-deck`**: `Vulkan0` con respaldo en CPU, más de 4 GB libres para empezar, aborta por debajo de 1,5 GB, tope de tiempo por intento; 1.7B VoiceDesign para diseñar, 0.6B/1.7B Base para producir. El motor se lanza **una vez por intento** (`qwen-tts`); usar `tts-server` en lotes de frases se mide después con `opt-ai` | Nada cargado en memoria entre generaciones; la carga cuesta ~3 s por frase |
| D16 | **Reproducible solo en el mismo dispositivo**: registro y manifiesto guardan dispositivo, semilla, commit del motor y modelos; la fuente de verdad es el `.wav` elegido | La misma semilla da tomas distintas en CPU y en Vulkan |
| D17 | **`instalar.sh` compila en el SDK de Flatpak** (`org.freedesktop.Sdk//25.08`, `flatpak --user`, sin root): motor en el commit `5916bf7`, SPIRV-Headers en local, sin BLAS, `rpath $ORIGIN`, checksum de los modelos y prueba de que el binario arranca en el anfitrión; en otras distribuciones con compilador, directo. Sin `distrobox`. Llevar el motor a la máquina del jugador es cosa del instalador del juego (lo explica la guía) | SteamOS no trae compilador; los binarios del SDK arrancan en el anfitrión (glibc 2.43); `buildcpu.sh`/`buildvulkan.sh` no compilan tal cual |
| D18 | **Motores y modelos como candidatos enchufables**: `qwentts.cpp` + Qwen3-TTS (D4) es el primero; cada motor es una clase con las tres operaciones de `Engine` (diseñar, fijar, producir) y su **catálogo de modelos como datos** (archivo, URL, bytes, sha256, uso). `gvoice bench` mide cualquier candidato instalado con la misma tabla, para comparar y ofrecer más de uno | La persona acepta `qwentts.cpp` como candidato a probar y, al cerrar con él, se bajan más modelos para comparar (2026-11-14) |
| D19 | **Dos vías de voz** (2026-11-17). **Vía 1, calidad (Tarkor):** tres capas: (1) interpretación humana limpia en castellano de España con un TTS que clona desde una muestra peninsular (el acento sale de la muestra, no de la instrucción); (2) timbre de la raza con conversión de voz hacia un destino fijo por raza; (3) rasgos inexistentes con la cadena de efectos (F3: formantes, tono, saturación, capas, reverb, coro). Cada voz es una receta guardada (muestra, destino, cadena). **Vía 2, rápida (Portal, prototipos, PNJ secundarios, inventar destinos de timbre):** VoiceDesign con proceso determinista (semillas fijas, parámetros de muestreo guardados por toma, ficha de escucha, fijar con Base). Motor de la vía 1 por elegir con investigación: licencia comercial, corre en la Deck (o en otra máquina, por decidir), castellano de España al clonar, determinismo, calidad en el banco | VoiceDesign no da acento peninsular ni control fino (`docs/investigacion/2026-11-17-qwen3tts-voicedesign-prompts.md`); ningún TTS cumple descripciones de criaturas de forma fiable |

## Fases (aprobadas el 2026-10-25)

Cada fase es una rama y un pull request a `main`, con las tres fases de revisión de `AGENTS.md`.

| Fase | Qué trae | Hecha cuando |
|---|---|---|
| F0 Esqueleto | Estructura del repo; JSON Schema de la configuración del proyecto, el pedido, el perfil de máquina, la ficha de diseño, la cadena de efectos y el paquete de voces; textos es/en; README es/en; `check` real (`python3 -m unittest`) | El check corre tests y los esquemas validan los ejemplos |
| F1 Núcleo (**hecha**) | Núcleo copiado de `gimg` (D7) + pedidos `voice`/`line`, huellas, desfasadas, cola persistente, candado de la máquina, registro JSONL, avisos de la ficha y CLI `gvoice` básica; todo con un **motor de pruebas** que no genera de verdad | Tests en verde del ciclo completo con el motor de pruebas |
| F2 Motor real | `instalar.sh` (D17); envoltorio de `qwen-tts`/`qwen-codec` con el perfil `steam-deck` (D15) y vigilante de memoria; **banco como orden** (`gvoice bench`) que repite las medidas de `docs/investigacion/2026-10-25-banco-deck.md` y escribe su tabla | Diseñar, fijar y producir una voz real en la Deck (comprobación manual de la persona) |
| F3 Efectos y paquete | Cadenas de efectos compiladas a `ffmpeg` (D12) con escucha previa; exportación del paquete de voces (D13); guía de integración (`tts-server`, `ffmpeg`, Web Audio aproximado, niveles D14) | Un paquete exportado se reproduce con `tts-server` + `ffmpeg` siguiendo la guía |
| F4 API y arranque | API HTTP (solo localhost) y arranque bajo demanda; unidad `systemd --user` opcional | Tests de la API; `gvoice` arranca el servicio solo |
| F5 Interfaz | Proyectos; pedidos; galería de tomas con reproductor y comparación; ficha con avisos; efectos con escucha; es/en. Hoja de ruta en § «F5 en detalle» | Recorrido completo en el navegador |
| F6 Piloto WMF | Configuración de ejemplo con narrador y orco; propuesta para el repo de WMF (integración y corrección de su documento 02 con lo aprendido aquí) | WMF reproduce una voz del paquete sin el generador |
| F7 Fauna | Pedidos `sound`, registro de licencias CC0 por archivo, cadenas por especie | Una especie con sus variantes por acción |

## Versiones (aprobadas el 2026-11-17)

Pedido de la persona: versionar y publicar releases como `gimg`. SemVer en 0.x: la menor es una fase o una capacidad
nueva (puede romper en 0.x), el parche son arreglos y la mayor rompe la configuración del proyecto, el pedido o la API.
Cada versión que llega a `main` lleva su etiqueta `vX.Y.Z` y una release en GitHub con las notas de su sección del
CHANGELOG (es y en). Herramientas copiadas de `gimg` (D7): `releases.py` (`suggest`, `bump`, `notes`, `verify-tag`,
`check`) y `CHANGELOG.md`/`CHANGELOG.es.md`. Como el CI de GitHub no arranca (facturación), la release se crea por la
API con `curl` y las notas de `releases.py notes`, tras el check en local confirmado por la persona. A lo sumo una
release al día; solo la última menor recibe parches. El historial anterior se publica como una sola **0.1.0** en
`2236444` (`__version__` nunca se subió).

| Versión | Qué trae | Estado |
|---|---|---|
| 0.1.0 | F0, F1, F2.1-F2.5 y F5.1-F5.7 (todo lo de `main` en `2236444`) | Etiqueta `v0.1.0` y release (2026-11-17) |
| 0.2.0 | Rama `claude/lectora-es`: `locale` en los pedidos, pasos `denoise`/`dereverb`/`trimSilence`/`loudnorm`, preset `lectura`, `gvoice fx apply`; herramientas de versión | PR #7 fusionado (`17b4255`); etiqueta `v0.2.0` y release (2026-11-17) |
| 0.3.0 | D19 vía 1, capa 1: clonado desde referencia peninsular (clips CC0), Qwen3 Base frente a Chatterbox (motor enchufable si gana, D18); voz `lectora-es` del Portal entregada; **B1** (hecho): barrido de los 5 leves de `gvoice/effects.py` de `docs/records/pending.md` (`samefile`, temporal + `os.replace`, nombre del preset, `_SUPPORTED` doble, `_n`; retro 2026-11-17, P5); **B2** (hecho): barrido de los leves de `gvoice/ui/js/api.js` de `docs/records/pending.md` (`request` sin `blob`, `describeError` sin `ui.error.code` y su par `errorOf` de `queue-model.js`, `withHeaders`/`put` muertos; retro 2026-11-17 F5.9, P3); **B3** (hecho 2026-12-01): barrido de los leves de R3 (`worker.py`: `kind` desconocido falla como `queue.corrupt`; el perfil se lee al reclamar la entrada, antes del candado, y el docstring lo dice; `GVOICE_MEMINFO` y `GVOICE_PROC_STATUS` pasaron a `GRUN_MEMINFO` y `GRUN_PROC_STATUS` **sin alias**: eran ganchos de test, nadie fuera de `tests/` los usa; retro R3, P3-P4). **Cierre decidido (2026-11-24):** B1 con sus 6 leves de la revisión de bloque, B2, y llevar a `gvoice` el clonado desde clip de referencia y el filtro automático de tomas (hoy scripts a mano en `<datos>/engine/verif/` y `proyectos/portal/escucha/via1/run/`); la generación de audio del Portal queda en pausa | En curso |
| 0.4.0 | D19 vía 2 determinista: semilla y muestreo por toma, pruebas sin oído, ficha de escucha; cierre de F2.6 | — |
| 0.5.0 | **Auditoría fonética** (pedido de la persona, 2026-12-01): reglas fonéticas por idioma desde fuentes de referencia (`docs/investigacion/`), reglas como datos (`gvoice/phonetics/<idioma>.json`), un script que compara el guion pasado a fonemas con un reconocedor de fonemas sobre el audio y da un informe por trozo con la regla y el segundo, y la skill `gvg-audit-voice` (pregunta qué idiomas auditar y audita todo `final/` del proyecto). Gallego primero, luego inglés y castellano. Solo avisa (no bloquea) hasta calibrarla con el oído de la persona. **Añadido (2026-12-06):** referencia = el guion del Portal copiado y pasado a fonemas; al llegar a la 0.5.0 se regeneran todos los audios del Portal de forma controlada con ese proceso (arregla de paso la pronunciación), y se actualiza la skill `gvv-portal-content` para que copie los guiones, genere los fonemas y marque lo que difiere (ver `pending.md`). Necesita el filtro en el repo (C4-C6 de 0.3.0). Investigación hecha: `docs/investigacion/2026-12-01-auditoria-fonetica-gl.md` (rama `claude/audit-fonetica`, `9713757`): esperado con Cotovía (Epitran de reserva; espeak-ng sin gallego), oído con wav2vec2 xlsr-espeak. **Decisiones de la persona (2026-12-01):** 1) primer paso, instalar Cotovía y medir el reconocedor en la Deck (tras la generación de voces); 2) é/è y ó/ò una sola clase por defecto, modo estricto opcional; 3) /θ/ por norma, /θ/→/s/ solo aviso; 4) castellanismos (lista de palabras) y números (filtro de texto) aparte; 5) venv externo con torch y Cotovía (GPL) fuera del repo | — |
| 0.6.0 | Cierre de F3: paquete de voces (D13), guía de integración, efectos de la capa 3 (formantes, tono, coro). Lo espera WMF (P-gcwtmq) | — |
| 0.7.0 | D19 vía 1, capa 2: conversión de voz (OpenVoice V2) y voces como receta (muestra, destino, cadena) | — |
| 0.8.0 | F4: API HTTP y arranque bajo demanda. Con F3, entrega de P-gcwtmq a WMF (release anunciada con `gvsd announce`) | — |
| 0.9.0 | F5.6, F5.9 y F5.8 | — |
| 0.10.0 | F6 piloto WMF | — |
| 0.11.0 | Interfaz: activar y conectar en el front todo lo que gane el motor de 0.3.0 a 0.10.0 (crear voces clonadas subiendo el clip, filtro y veredictos, efectos y presets, paquete de voces, conversión y recetas, API HTTP); pedido de la persona (2026-11-24) | — |
| 0.12.0 | F7 fauna | — |
| 0.13.0 | **Instalador de la app** (pedido de la persona, 2026-12-05): instalar, actualizar y desinstalar `gvoice` y su interfaz sin clonar el repo ni usar la terminal (lanzador con icono; motor y modelos con `instalar.sh`, D17, sin root, primero en la Deck/SteamOS). **Escrito con Freya, como `galivelop-ade`** (la persona, 2026-12-05): toolkit de UI en Rust (marc2332/freya, MIT; allí fijado a `=0.5.4`, su ADR 0006). Es un programa aparte, con Rust y sus dependencias: D1 sigue valiendo para el paquete `gvoice`. `galivelop-ade` aún no tiene instalador (su T32, pendiente): mirar entonces qué se puede compartir. Formato del paquete y sistemas: por decidir al diseñarlo. **Si hay AppImage** (P-y8sxsb, la persona, 2026-12-21): vive en `~/Desktop/galivelop-apps/`, como los de todas las apps (la carpeta se crea si falta); la entrada de menú, el icono y la actualización apuntan ahí, y actualizar reemplaza ese archivo, sin copias en otros sitios. El archivo, el menú y la ventana llevan `docs/brand/icono.svg`. Contraste de su tinta (`#d9467a`, sin fondo) como icono de escritorio, calculado el 2026-12-23 contra el 3:1 de WCAG: blanco 4,1, negro 5,1, Breeze claro 3,6, Breeze oscuro 3,3 y Steam 4,1 pasan; el panel oscuro de Breeze (`#31363b`) se queda en 2,97, y no llega sobre un fondo de tono medio (azul de Plasma 1,7, gris 1,0). Al diseñarlo se decide si el icono de escritorio lleva fondo propio y se mira en la Deck. **Ventana propia con Freya (P-e4b617; la persona, 2027-01-01, Q-85):** la app deja de usarse en el navegador y su AppImage va en la misma carpeta que el del instalador. Cambia la parte web de D1 solo en cómo se abre: el servicio, su API y la CLI siguen en Python sin dependencias y funcionan sin la ventana. Idea por comprobar al diseñarlo: Freya 0.4 con `freya-webview` enseñando `gvoice ui` (según vídeo, Freya 0.5 no trae ese componente). Hecho cuando la ventana abre en la Deck con datos reales, no el simulador. Sin fecha | — |
| 1.0.0 | Contrato (configuración, pedido, API) estable tras el piloto WMF | Por decidir |

## 0.3.0 en detalle: clonado desde clip y filtro de tomas (2026-11-24)

Diseño de un subagente revisado con la persona. Una voz clonada es una toma más de un pedido `voice`: el clip es la
toma 1, se elige y el trabajo `prints` existente (`gvoice/worker.py`) saca `.spk`/`.rvq` con `qwen-codec`; las
líneas siguen con `--ref-spk/--ref-rvq/--ref-text`. El filtro es **otro motor externo** (D1, D18): proceso con venv
propio y contrato JSON; `gvoice` no importa nada suyo.

**Decisiones de la persona (2026-11-24):**
- Una toma que no pasa el filtro se rechaza en `choose`, salvo `--force`, que guarda `forced: true` y el motivo.
- `lectora-es` (huella mezclada, sin `rvq` ni `ref-text`) se carga con un modo **huella sola** que entra en 0.3.0 (C8).
- `instalar.sh --verif` baja los pesos de NISQA (CC BY-NC-SA) avisando de la licencia.
- Inglés sin calibrar: pasa con WER, cortes y nivel, con aviso `locale_uncalibrated`; se calibra en 0.4.0.

**Contrato:**
- `order.schema.json`: `voice` lleva `designSheet`+`testText` **o** `clip: {audio, text, source?}` (ruta dentro del
  proyecto, D25; WAV PCM de 3 a 30 s leído con `wave`). `line` acepta `say` (texto para el motor; si falta, `text`) y
  `split` (frase a frase con 450 ms de silencio, `gvoice/wavjoin.py`).
- Intento: `origin: design|clip|print`, `sourceSha256`, `said`, `forced` (con `forcedReason`: el código y los datos del rechazo), y `check: {verdict: pass|fail|error|off,
  reasons:[{code, detail}], warnings, metrics, verifier, at}`. Las tomas `clip` (voz humana) no pasan por la puerta.
- Perfil de máquina: `check: required|off` (`off` para tests y máquinas sin filtro; la interfaz lo avisa).
- Filtro: `<datos>/engine/verif/venv/bin/python verif/gvoice_check.py`, todo el lote por stdin
  (`{"version":1,"items":[{id, audio, text, locale}]}`) y veredictos por stdout, validados con
  `gvoice/schemas/check-result.schema.json`. Motivos: `level`, `wer`, `omission`, `duration`, `pronunciation`, `cuts`,
  `clicks`, `rhythm`, `nisqa`, `dnsmos`, `locale_uncalibrated`. `es-ES`: whisper.cpp, WER ≤ 8 %, sin omisiones de 3+
  palabras, nivel, cortes, chasquidos y NISQA; `gl`: `filtro.py` completo.
- Órdenes: `gvoice voice clone <proyecto> <clave> <clip.wav> --text <archivo> [--locale] [--source]`,
  `gvoice voice import-print …` (C8), `gvoice check <proyecto> [<clave>…]`, `order show` con veredicto, `choose --force`.
- Errores nuevos (es/en): `order.clip_*`, `order.choose_unchecked`, `order.choose_failed`, `verifier.missing|failed|
  timeout|bad_output`, `engine.split_format`.
- Las tomas no se mueven: el veredicto vive en el intento y «lo que pasa» es una vista. La interfaz no reproduce lo
  que no pasó.

### Pasos de 0.5.0

Plan de la persona (2026-12-06): el audio del Portal se **regenera entero** al llegar aquí, con este proceso. Lo ligero
(texto, esquemas, datos) se adelanta mientras la Deck genera; lo que carga `torch` o el reconocedor espera a que la Deck
esté libre (un solo trabajo pesado a la vez). Rama `v/fonemas-0.5.0`, desde la del Portal.

| Paso | Qué | Estado |
|---|---|---|
| P1 | Este plan de pasos y la investigación del gallego traída a `main` (`docs/investigacion/2026-12-01-auditoria-fonetica-gl.md`, hoy solo en `claude/audit-fonetica`) | Hecho (2026-12-06, traída solo esa nota) |
| P2 | Esquema `phonetics.schema.json` y `gvoice/phonetics/gl.json` con las reglas de la investigación (§1), con test | Hecho |
| P3 | Cargador de reglas (`gvoice/phonetics.py`): patrón → fonemas esperados por trozo, clases fusionadas y modo estricto; si dos reglas tocan el mismo tramo gana la posterior del archivo | Hecho |
| P4 | Instalar Cotovía (venv externo, GPL) y medir en la Deck: alfabeto de salida y mapa a IPA (`gl`); Epitran de contraste | Hecho (2026-12-10): `gvoice/cotovia.py`, medidas en `docs/investigacion/2026-12-10-cotovia-deck.md`; Epitran descartado |
| P5 | Copiar los guiones del Portal al proyecto y generar su versión en fonemas (esperado; la parte en fonemas necesita P4); marcar lo que difiere al cambiar el guion. Actualizar `gvv-portal-content` | Hecho (2026-12-10): `gvoice/script_store.py`, `portal_content.py --guardar-guiones` |
| P6 | Reconocedor de fonemas (wav2vec2 xlsr-espeak) sobre el audio y medida de velocidad en la Deck | Hecho (2026-12-10): `verif/phonemes.py`, `gvoice/recognizer.py`, lo instala `instalar.sh --verif`; 0,40 s por segundo de audio y 2,2 GB, en `docs/investigacion/2026-12-10-reconocedor-deck.md` (con lo que P7 tiene que plegar) |
| P7 | Comparación por clases (edición sobre fonemas) e informe por trozo con la regla y el segundo; solo avisa | Hecho (2026-12-10): `gvoice/phoneme_audit.py` (plegado del reconocedor, límites de Cotovía, reglas atadas a la grafía) y el informe `gvoice/audit_report.py`; lo llama P9 |
| P8 | Notas de oído de la persona por trozo (formato y almacén) para calibrar | Hecho (`gvoice/ear_notes.py`, 2026-12-06): `<datos>/projects/<p>/ear-notes.json`, `add`/`load`/`calibrate` (confirmado, falsa alarma, perdido por regla). Entrada por CLI: `gvoice ear add` (con P9) |
| P9 | Skill `gvg-audit-voice` (pregunta idiomas y audita `final/`); luego inglés (espeak-ng) y castellano | Gallego hecho (2026-12-11, `83548aa`): `gvoice audit <p> gl`, `gvoice ear add` y la skill. Probado con un audio real. P9b: base de inglés y castellano hecha (2026-12-11, `a1b3504`: `gvoice/espeak.py`, plegados por idioma, notas de oído con idioma); base y reglas de en/es (`en.json`, `es.json`) hechas y revisadas (2026-12-11); notación calibrada con audio real (es 270→245 avisos, en 723→580 en `inicio` y `galivelop-worlds`); falta calibrar de oído |
| P10 | Regenerar todo el audio del Portal con el proceso, presentarlo con filtro y auditoría, y dar de paso la pronunciación por arreglada | — (decidido 2026-12-06: se hace cuando el Portal tenga todos sus audios nuevos generados; hasta entonces se adelanta el resto) |

**Necesita antes** el filtro en el repo (C4-C6 de 0.3.0, hoy sin hacer; el filtro vive en `<datos>/engine/verif/`).

### Pasos de 0.3.0

| Paso | Qué | Estado |
|---|---|---|
| B1 | 5 leves de `effects.py` + 6 de su revisión de bloque (`fsutil.atomic_output`, enlaces resueltos) | Hecho (`5964f6b`; en `main`, `8d7521e`) |
| B2 | Leves de `api.js`/`queue-model.js` (blob, `ui.error.code`, código muerto, `loading` a `dom.js`) | Hecho (`e4976fe`; en `main`, `11c6376`) |
| C1 | Esquema y `orders`: `clip` en `voice`, toma 1, `origin`, errores | Hecho (`2403b91`) |
| C2 | `gvoice voice clone` y la interfaz con voces sin ficha | Hecho (`403f044`) |
| C3 | `say` y `split` en `line` (`wavjoin.py`) | Hecho (`8998492`) |
| C4 | `verif/` en el repo (copias con origen), `gvoice_check.py`, `requirements.txt` fijo, `instalar.sh --verif` | Hecho (2026-12-10, `7278bb8`) |
| C5 | `gvoice/verifier.py` (proceso, plazo, grupo, validación) y `tests/fake_verif.py` | Hecho (2026-12-10) |
| C6 | Trabajo `check` en la cola tras cada toma, candado, `check: off`, puerta y `--force` en `choose`, `gvoice check` | Hecho (2026-12-10): trabajo `check`, candado y `check: off` (C6a); puerta en `choose` y `undo`, `--force`, `gvoice check` y veredicto en `order show` (C6b) |
| C7 | Interfaz sin reproducción de lo que no pasó, regla en `AGENTS.md`, CHANGELOG, `docs/api.md` | Hecho (2026-12-10): `orders.take_gate`/`detail` (`gate` por toma), tarjeta y comparación sin reproductor para lo que no pasó |
| C8 | Huella sola (sin `rvq`): importar `lectora-es` y producir líneas con ella (`gvoice voice import-print`, `print` en `voice`, toma `origin: print` elegida al importar, `LineJob.rvq` opcional). **Pendiente de la persona:** probar con el `.spk` real de `lectora-es` que `qwen-tts --ref-spk` solo produce audio | Hecho (`5340d80`) |

**A 0.4.0:** reintento automático (semillas y luego `split`), diccionario de pronunciación desde las `notas`,
importar guiones del Portal, mezcla de huellas, `gvoice check` sobre archivos sueltos, prosodia, `attempt mark` →
`corpus/juicios.csv`, calibrar inglés, registro del filtro en `log.jsonl`.

**Riesgos:** el venv del filtro (torch CPU, whisper-medium-gl ~3 GB, ~64 s de CPU por minuto de audio) bloquea la
cola mientras corre; umbrales calibrados con pocos casos (un falso NO se salva con `--force`); los scripts de
`verif/` solo se prueban por sintaxis y contrato fuera del venv real.

## F1 en detalle

Decisiones de implementación de la sesión que abre F1 (2026-11-10), dentro de D1-D17; la persona puede revisarlas
antes del PR. Origen del núcleo: `gimg@fa1076e55825bf38d59b654341873f58322b190f` (su F1, `docs/plan.md` § «Pasos de F1»).

- **Datos** en `~/.local/share/galivelop-voice/` (D9), con la variable de entorno propia que siga el patrón de `gimg`
  para los tests. Sin entrega en F1: el paquete de voces llega en F3.
- **Pedido `voice`:** cada intento es una toma con semilla, texto de prueba e instrucción armada desde la ficha
  (`sheet`, D11). **Elegir** una toma la hace referencia y **fija** la voz: encola un trabajo `prints` que saca una
  huella por modelo de `printModels` (por defecto los de D14, aplicado al cargar la configuración). Las huellas se
  guardan junto a la toma, así **deshacer** vuelve a la referencia anterior sin repetir trabajo si ya las tiene.
- **Pedido `line`:** exige que su voz sea un pedido `voice` del proyecto con referencia elegida; si no, se rechaza al
  crearlo con su motivo. Cada intento apunta la toma de referencia con la que se hizo; una elegida hecha con otra
  referencia que la vigente está **desfasada** (se calcula, no se guarda) y no se regenera sola (D10). El modelo de
  producción sale del perfil de máquina y tiene que estar en `printModels`.
- **Cola** persistente con un solo trabajador (como `gimg`), orden de llegada: el trabajo `prints` de una voz va antes
  que las frases pedidas después. **Candado de la máquina** (D8): `flock` exclusivo sobre
  `$XDG_STATE_HOME/galivelop/gpu.lock` (por defecto `~/.local/state/galivelop/gpu.lock`) mientras dura cada trabajo.
- **Motor de pruebas** (`FakeEngine`): escribe un `.wav` PCM de 16 bits mono, determinista por semilla y texto, con
  `wave` de la stdlib, y huellas `.spk`/`.rvq` falsas derivadas del audio y el modelo.
- **Registro** JSONL en el formato de `opt-ai` (copiado de `gimg`), con dispositivo, semilla, commit del motor y
  modelo (D16).

### Pasos de F1

| Paso | Qué | Hecho cuando |
|---|---|---|
| F1.1 | `errors`, `paths`, `fsutil`, `projects` copiados de `gimg` y adaptados (D9, `printModels` por defecto) | Tests de la guardia de rutas, del registro de proyectos y de la carga de la configuración |
| F1.2 | `sheet`: instrucción en inglés en orden fijo y avisos de deriva infantil (D11) | Tests del orden, de cada aviso y de la sugerencia |
| F1.3 | `orders`: pedidos `voice`/`line`, intentos, estados, notas, elegir y deshacer, referencia vigente y desfasadas | Tests de reenvío, estados, pila de elegidas, línea sin voz fijada y desfasada tras cambiar la referencia |
| F1.4 | `engine` (`FakeEngine`), `limits`, `log` y estimado | Tests del `.wav`, las huellas, los límites, el formato del registro y la mediana |
| F1.5 | `queue`, `worker` y candado de la máquina; trabajo `prints` al elegir | Tests de orden, cancelar, reinicio, un solo trabajador, candado ocupado y huellas por modelo |
| F1.6 | `cli` `gvoice` y prueba del ciclo completo; README es/en con el uso | Test de extremo a extremo: añadir proyecto, diseñar y elegir voz, fijar, pedir frase, elegir, cambiar referencia y ver la frase desfasada |

**F1 hecha** (F1.1-F1.6, 2026-11-11): `tests/test_e2e.py` recorre el ciclo por la CLI (`tests/test_cli.py` cubre las órdenes). Pendiente: revisión de F1 antes de `main` (fases de `AGENTS.md`).

## F2 en detalle

Decisiones de implementación de la sesión que abre F2 (2026-11-14), dentro de D1-D18; la persona puede revisarlas
antes del PR. Banco de referencia: [banco en la Deck](investigacion/2026-10-25-banco-deck.md) (órdenes, cifras y
sorpresas).

- **Catálogo** por motor en `gvoice/engines/<motor>.json` (esquema propio): commit del motor, y por modelo su id
  (`0.6b-base`, `1.7b-base`, `1.7b-voicedesign`, `tokenizer-12hz`), archivo, URL, bytes, sha256 y uso (`design`,
  `base`, `codec`). Los ids son los de los perfiles de máquina y de `printModels`.
- **`gvoice models list|verify|fetch`**: lista lo instalado en `<datos>/models/`, comprueba tamaño y sha256, y baja
  lo que falte con `urllib` (archivo `.part`, comprobación y renombrado atómico). Sin dependencias (D1).
- **`QwenTtsEngine`** (`GVOICE_ENGINE=qwentts`): las órdenes del banco por `subprocess`, una vez por intento (D15):
  `qwen-tts` para diseñar (VoiceDesign + `--instruct`) y producir (Base + `--ref-spk/--ref-rvq/--ref-text` como
  **ruta**), `qwen-codec` para fijar (escribe `.spk/.rvq` junto al `.wav`: se trabaja en una carpeta temporal y se
  mueve). Texto por la entrada estándar; `LD_LIBRARY_PATH` innecesario con `rpath $ORIGIN` (D17). Binarios en
  `<datos>/engine/bin-vulkan/` (dispositivo `Vulkan*`) o `bin-cpu/` (otro), con `qwen-tts` y `qwen-codec` en cada uno;
  `GVOICE_QWENTTS_BIN` sustituye ambas carpetas (tests). Código en `gvoice/engine_qwentts.py`; idioma `Spanish` si el
  trabajo no trae otro (los trabajos no lo traen aún). Dispositivo del
  perfil y, si el motor falla al abrirlo (sale ≠0 sin archivo en 30 s), **una** repetición en `fallbackDevice`, que
  queda en el resultado (D16).
  `audio_ms` sale siempre del `.wav` (pendiente de F1). Cancelar y el tope de tiempo matan el grupo del proceso.
- **Vigilante de memoria** (D15): antes de empezar, `minFreeMemoryMb` libres o el trabajo espera en la cola; durante
  la ejecución, `MemAvailable` cada 0,5 s y, por debajo de `watchMemoryMb`, mata el proceso y el intento falla con
  su motivo. Pico de RSS (`VmHWM`) y mínimo de memoria libre van al registro.
- **`instalar.sh`** (D17): en la Deck, `flatpak --user` con `org.freedesktop.Sdk//25.08`; clona el motor en el
  commit del catálogo, SPIRV-Headers en un prefijo local, compila CPU y Vulkan sin BLAS con `rpath $ORIGIN`, baja los
  modelos con `gvoice models fetch` y prueba que el binario arranca en el anfitrión (`flatpak-spawn --host`). En otra
  distribución con compilador, directo. Idempotente; `--dry-run` imprime las órdenes (lo que prueban los tests).
- **`gvoice bench`**: repite la matriz del banco (diseñar, fijar, producir; frase corta y larga; cada modelo y
  dispositivo pedidos) con cualquier motor instalado y escribe la tabla en Markdown con motor, commit, modelo,
  dispositivo, pared, audio, RTF, pico de RSS, mínimo libre y estado. Los `.wav` quedan en `<datos>/bench/<fecha>/`.
- **Tests sin motor real**: un `qwen-tts`/`qwen-codec` falso en Python dentro de `tests/` imita sus argumentos y
  salidas (y sus fallos). Lo que necesita la Deck queda en «Pendiente» para la persona.

### Pasos de F2

| Paso | Qué | Hecho cuando |
|---|---|---|
| F2.1 | Catálogo `gvoice/engines/qwentts.json` y su esquema; `gvoice models` (`list`, `verify`, `fetch`) | Tests de verificación, descarga con servidor local, sha256 que no casa y archivo a medias |
| F2.2 | `QwenTtsEngine` con motor falso: órdenes, carpeta temporal, `audio_ms`, respaldo de dispositivo, cancelar y tope | Tests de cada orden armada, respaldo, cancelar, tope y errores del motor con su motivo |
| F2.3 | Vigilante de memoria en el trabajador y el motor (D15), con `limits` | Tests de espera por memoria, aborto por debajo del umbral y valores en el registro |
| F2.4 | `instalar.sh` (D17) con `--dry-run` | Tests de las órdenes en la Deck y en otra distribución; `bash -n` en el check |
| F2.5 | `gvoice bench` y su tabla (hecho) | Tests de la matriz y de la tabla con el motor falso |
| F2.6 | Comprobación en la Deck (la persona): instalar, diseñar, fijar y producir una voz real; `gvoice bench` | La persona lo confirma; resultados en `docs/investigacion/` |

## F5 en detalle (hoja de ruta, 2026-11-15)

Borrador para la persona; F5.1-F5.5, F5.7 y F5.9 están implementados. **Avance: 7 de 10 pasos hechos (~70 %); quedan F5.0 y F5.8 (la persona) y F5.6 (espera a F3).** Hay base de interfaz, contrato y simulador; no hay API (F4) ni efectos
(F3). La base que usará ya existe: proyectos, pedidos, tomas, elegir y deshacer, cola, avisos de la ficha y textos
es/en (F1), además del motor real (F2).

### De dónde sale

- **Estilo:** la hoja de voces de GVIG, `galivelop-image-generator@46248251` `docs/marcas/galivelop-voice-generator/hoja.md`.
  Solo valen los bloques vigentes: Identidad (l.32), Interfaz (l.89), Recursos (l.126) y Familia (l.155). Las
  secciones 0-15, `biblia.md` y los SVG de `logos/` son histórico.
  - Hereda del Portal papel, tinta, cerúleo `#0072a8`, peligro `#a3135f`, chaflanes 28/14/10, retícula de 24 px y
    las tipografías Big Shoulders Display, Literata y JetBrains Mono (OFL).
  - Solo cambia el acento:

    | Token | Claro | Oscuro | Uso |
    |---|---|---|---|
    | vivo | `#d9467a` | `#d9467a` | foco, punto y marca; nunca lleva texto encima |
    | hondo | `#ce3c71` | `#ce3c71` | bloques, logo y texto de acento; texto blanco encima (4,66:1) |
    | enlace | hondo | `#e75485` | enlaces |
    | tinte | `#f7e6ed` | `#321f2f` | fondos suaves |

  - Reglas:
    - Tema claro por defecto.
    - No se añade un cuarto color.
    - El peligro va siempre con ✗ y texto, y se comprueba en la primera pantalla.
    - La toma elegida se marca con un visto o un subrayado, nunca solo con color.
    - Los iconos son una serie propia, de línea simple y legibles a 24 px, sin lucide.
- **Código:** la interfaz de GVIG (`gimg/ui/`, su F4, hecha en la 0.4.0).
  - Es de JS vanilla con módulos ES, sin build y con CSP estricta. El DOM se arma con `h()`, sin `innerHTML`.
  - Se copian casi tal cual, con la cabecera `Copiado de gimg@46248251` (D7):
    - **Núcleo JS:** `dom`, `router`, `store`, `i18n`, `api` (con transporte simulado y `?mock=1`) y `queue-poll`.
    - **Componentes JS:** `toast`, `confirm`, `lightbox` (como diálogo), `theme`, `shortcuts` (teclado y mando de
      la Deck), `queue-bar`, `projects-view`, `project-view`, `compare-view` y `new-order`.
    - **Estilos y fuentes:** `tokens.css` (con el acento cambiado), `base.css`, `layout.css`, `fonts/` y `OFL.txt`.
    - **Servidor estático:** el de `gimg/server.py` (`_static`, CSP y `no-cache`).
    - **Tests:** `test_ui.py` (CSP, imports, claves es/en y rutas de la API) y el arnés de Chrome de
      `test_ui_browser.py`.
  - No sirve lo que es solo de imágenes: tarjeta de intento, plantillas, composición, taller y medidas de marca.
- **Otros fronts:** el Portal (React) es la fuente de los tokens (`src/estilos/global.css`). Ni el Portal, ni el
  instalador WMF, ni WMF tienen reproductor ni forma de onda, así que **el audio se escribe de cero**. Se usará
  `<audio>` nativo y la forma de onda en `<canvas>`, las dos cosas permitidas por la CSP.

### Pasos propuestos [P]

F5 necesita la API (F4) y, para los efectos, F3. **Decisión de la persona (2026-11-15):** F5 empieza ya en la nube, mientras
F2.6 espera a la Deck. Se trabaja con el simulador (`?mock=1`, transporte falso de `api.js`) y el contrato de rutas de
la API se fija en F5.1; F4 lo implementa después y `test_ui.py` comprueba que coinciden. F5.6 (efectos) espera a F3.
Mientras no haya logo ni iconos, nombre en texto y tokens con los nombres de `gimg` (propuesta, la persona puede cambiarlos).
**Cada paso F5.n cierra con su revisión de bloque** (`/code-review` desde el último `Findings:`), sin esperar al aviso
de `changeSize.block`; el comportamiento del JS se prueba con `node` en `tests/test_ui_js.py` (retro F5.1, aprobada).

| Paso | Qué | Hecho cuando |
|---|---|---|
| F5.0 | Recursos de marca (los pide la persona en una sesión de GVIG; ver abajo) | Archivos en `gvoice/ui/assets/` |
| F5.1 | **Hecho (2026-11-15).** Base copiada de `gimg/ui`: `index.html`, tokens con el acento de voces, CSS, fuentes, núcleo JS, servidor estático con CSP y tests estáticos; contrato en `docs/api.md` | Tests de CSP, imports y claves es/en; contraste de los tokens |
| F5.2 | **Hecho (2026-11-15).** Proyectos (lista, registrar por carpeta, quitar con confirmación), pedidos del proyecto con filtros `type`/`chosen` en la URL (`#/p/<p>/orders?type=&chosen=`) y «Nuevo pedido» (`voice` con ficha de diseño y `line` con voz e id; cuerpo validado como `order.schema.json`); `app.js` ya limpia cada vista al cambiar de ruta; lógica pura en `ui/js/order-model.js` | Recorrido con `?mock=1` hecho en Chrome (1280 y 360 px, sin errores de consola ni de CSP). **Pendiente:** «con el motor falso» queda para cuando F4 implemente la API |
| F5.3 | **Hecho (2026-11-15).** Ficha de diseño con avisos (`sheet.py`), cada uno con icono y texto: componente `sheet-warnings.js` (instrucción en monoespaciada y avisos con icono SVG propio y `aria-live`), comprobación en vivo en «Nuevo pedido» con espera de 300 ms que descarta respuestas viejas (`sheet-check.js`) y acción «Ficha» por pedido `voice` en el proyecto | Tests de cada aviso en pantalla |
| F5.4 | **Hecho (2026-11-15).** Vista de pedido con galería de tomas (`order-view.js`, `take-card.js`, `waveform.js`, `take-model.js`): reproductor, forma de onda en canvas con picos, estado/nota, elegir con marca visto, deshacer, huellas y más tomas; atajos de teclado y mando en `shortcuts.js` (copiado de `gimg@46248251`). Pendiente: el mando por Gamepad API en la Deck, de la persona (F5.8) | Reproducir, elegir y deshacer con teclado y mando |
| F5.5 | **Hecho (2026-11-15).** Comparación A/B en `#/p/<p>/o/<clave>/ab?a=&b=` (`compare-view.js`, `compare-model.js`): dos tomas del mismo pedido, un solo transporte, cambio al mismo punto (`switchPoint`; la más corta queda al final y no suena), elegir A o B, cambiar la toma de cada lado; atajo `swap` (`x`, LB/RB) y «Comparar A/B» en el pedido. Pendiente: LB/RB en la Deck (F5.8) | Test del cambio con `node` y recorrido en Chromium con `?mock=1` (1280 y 360 px): el otro lado arranca en el mismo punto, sin errores de consola ni de CSP |
| F5.6 | Efectos con escucha previa: editor de la cadena de vocabulario cerrado (D12), escucha generada por `ffmpeg` en el servidor | Escucha previa igual al grafo exportado |
| F5.7 | **Hecho (2026-11-16).** Barra de cola (`queue-bar.js` de `gimg@46248251` y `queue-model.js`): píldora «N en marcha · M en cola», cajón con filtros, cancelar por entrada y vaciar (todo o del proyecto) con confirmación; fallidas con ✗ y el motivo. Sin mover ni pausar (el contrato no los tiene). Arnés de Chrome (`tests/browser.py`, `tests/test_ui_browser.py`) con `?mock=1`: es/en, tema, cuatro pantallas y el cajón a 360, 768 y 1280 px | `test_ui_browser` en verde |
| F5.8 | Recorrido en la Deck, con mando, y en escritorio (la persona) | La persona lo confirma |
| F5.9 | **Hecho (2026-11-17).** Barrido de leves de la interfaz (retro `docs/records/retro-2026-11-16-pr-f5.md`, P4): `loading()` y `bindShortcuts(perform)` comunes en `shortcuts.js` para las cuatro vistas, ayuda de atajos filtrada por vista; leves de `queue-bar.js`/`queue-model.js` (estado o tipo desconocido, fallida sin motivo, `role: 'group'`, `store.queueCounts()` muerto); arnés: sin Chrome falla en el CI, `find_chrome()` en `setUpClass`, sin `cls.tmp`, `goto()` que espera la página nueva. Encargo a `implementador` sonnet; quita esas entradas de `docs/records/pending.md` | Tests de JS y arnés de Chrome en verde; el CI falla si falta Chrome |

### Lo que hay que pedir a la persona

- **Logo:** símbolo y lockup, sin dibujar todavía (hoja l.131-133).
  - Símbolo: monograma en `#fbfcfd` sobre cuadrado con chaflán en `#ce3c71`, hecho con `gimg brand square`.
  - Lockup: hecho con `gimg brand wordmark "GALIVELOP VOICE GENERATOR"`.
  - Hasta tenerlo, la interfaz lleva el nombre en texto.
- **Favicon:** el símbolo, a 16 px.
- **Iconos de interfaz:** tomas, huella, cola, efectos, reproducir/pausa y A/B. La hoja los deja para F5. Hay que
  decidir quién los dibuja: GVIG con `gimg brand` o este repo a mano siguiendo la hoja.
- **Nombres de los tokens de acento:** la hoja los deja a este repo. La propuesta es usar los de `gimg/ui/css/tokens.css`
  (`--accent`, `--accent-text`, `--accent-fill`, `--accent-soft`).
- **Dudas abiertas de la hoja que tocan a la interfaz:** la 4 (el acento se parece al peligro: 7° de tono y 1,60:1) y
  la 3 (texto sobre el vivo).
- **Audio de ejemplo para el simulador:** no hace falta pedirlo. Se genera con `wave` en los tests.

## 0.3.0 en detalle: voz desde muestra (2026-11-25)

Decidido con la persona (Q-1-Q-4 de `docs/questions.md`):

- **Muestra en el pedido `voice`:** campo opcional `sample` (`audio`, `text`, `source`, `license`), excluyente con
  `designSheet` y con `locale` obligatorio. Al registrar el pedido, el audio se copia a la carpeta del pedido y entra
  como una **toma** más (`source: "sample"`, sin `instruction`); elegirla fija la voz (huellas Base) y desde ahí
  frases, desfasadas, deshacer y paquete funcionan igual. Una voz de muestra no genera tomas de diseño: para comparar
  se piden frases.
- **Origen:** muestra limpia de 10-15 s grabada por la persona o con permiso escrito; Common Voice es-ES (CC0) de
  reserva. El pedido guarda origen y licencia.
- **Motor:** solo Qwen3 Base en 0.3.0; Chatterbox entra como motor enchufable (D18) solo si en la Deck suena
  claramente más peninsular.
- **Portal:** los 7 trozos del pedido del 2026-11-24 se generan ya con la `lectora-es` actual (vía 2), en la Deck (pasos en [«En la Deck»](records/pedido-portal-2026-11-24.md#en-la-deck)).

| Paso | Qué | Estado |
|---|---|---|
| 0.3.1 | Núcleo: esquema, `orders`, `worker`, `cli`, paquete, ejemplo y tests | hecho |
| 0.3.2 | Interfaz: modo «muestra» en el diálogo de pedido nuevo y la toma de muestra en la vista | hecho |
| 0.3.3 | En la Deck (persona): voz desde muestra con Qwen3 Base, escucha frente a la `lectora-es` ([kit y pasos](records/deck-0.3.3/README.md)) | pendiente |

## 0.4.0 en detalle: vía 2 determinista (2026-11-26)

Decidido con la persona (Q-7-Q-10 de `docs/questions.md`); base: `docs/investigacion/2026-11-17-qwen3tts-voicedesign-prompts.md`
(«Parámetros que guardar con cada toma» y «Proceso determinista propuesto»).

- **Muestreo:** objeto opcional `sampling` en los pedidos `voice` (no con `sample`) y `line`: `temperature`, `topK`,
  `topP`, `repetitionPenalty`, `greedy` y `subTalker` (`temperature`, `topK`, `topP`). Cada campo sale del pedido, si
  no de `sampling` de la configuración del proyecto y si no de los valores del checkpoint en el catálogo del motor
  (0,9 / 50 / 1,0 / 1,05). Al motor se le pasan siempre explícitos (`--temp`, `--top-k`, `--top-p`, `--rep-pen`,
  `--sub-temp`, `--sub-top-k`, `--sub-top-p`, `--greedy`) y la toma guarda los efectivos. Un `line` no hereda el
  muestreo de su voz (otro modelo).
- **Pruebas sin oído:** al generar cada toma, con la biblioteca estándar: segundos por carácter fuera de rango,
  silencio interno largo, recorte, nivel muy bajo y silencio final largo. Avisos en la toma, no bloquean; umbrales
  en la configuración del proyecto. `gvoice take replay` regenera con los mismos parámetros y compara el sha256 (E8).
- **Ficha de escucha:** criterios por proyecto, por defecto los cinco de la investigación ((a) θ en «hace», «cinco»,
  «zona»; (b) sin acento inglés ni seseo; (c) sin ruido, eco, siseo ni deriva infantil; (d) tono y entonación;
  (e) estabilidad), cada uno sí/no/sin oír, y una nota por toma. Un «no» en uno eliminatorio avisa al elegir la toma,
  no lo impide. Se rellena en la interfaz y con `gvoice take rate`.

| Paso | Qué | Estado |
|---|---|---|
| 0.4.1 | Muestreo: esquemas, configuración, catálogo, motor real y falso, worker y toma | hecho |
| 0.4.2 | Pruebas sin oído y `gvoice take replay` | hecho |
| 0.4.3 | Ficha de escucha: núcleo y CLI (`gvoice take rate`) | hecho |
| 0.4.4 | Interfaz: muestreo en el diálogo, avisos y ficha en la toma (también en el simulador) | hecho |
| 0.4.5 | En la Deck (persona): E1-E8 de la investigación y cierre de F2.6 | — |

## Pendiente

- **Correr `gvoice bench` en la Deck** (la persona, F2.6): `gvoice bench --devices Vulkan0,cpu` con el motor real; su tabla (`bench.md`) va a `docs/investigacion/`. Los tests solo prueban la matriz y la tabla con el motor falso (`tests/fake_qwentts.py`). Las frases corta y larga son las de `gvoice/bench.py` (las del banco no se guardaron como texto).
- **Correr `instalar.sh` de verdad en la Deck** (la persona, F2.6): los tests solo prueban las órdenes (`--dry-run`) y
  una ejecución con `git`/`cmake` falsos. Quedan por ver con la máquina real: dónde deja `cmake` los binarios de
  `qwentts.cpp` (el script reúne `qwen-tts`, `qwen-codec`, `tts-server` y los `.so` en la raíz de `bin-*`), que el rpath
  `$ORIGIN` llegue al binario (`readelf -d`) y que `qwen-tts --help` arranque en el anfitrión.
- **Escucha del banco** (la persona, en la Deck; 2026-11-14: `qwentts.cpp` se acepta como primer candidato, D18): si el español suena natural y si la voz se mantiene entre frases,
  en `~/.local/share/galivelop-voice/bench/` (`diseno-cpu-s11.wav`, `diseno-cpu-s22.wav`, `prod-vk-0.6b-larga.wav`,
  `prod-vk-1.7b-larga.wav`). Al cerrar F2 se bajan más modelos para comparar con `gvoice bench`.
- **Registro del núcleo tras Vulkan** (la persona, en el anfitrión): `journalctl -k | grep -i -E "amdgpu|drm"` tras
  generar, para descartar el fallo silencioso de la issue #41.
- Proponer al repo de imágenes el candado de la máquina (D8) y, más adelante, el núcleo común (D7).
