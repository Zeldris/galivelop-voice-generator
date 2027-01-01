# Registro de cambios

[English](CHANGELOG.md)

Aquí se apuntan todos los cambios notables del proyecto.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto usa
[versionado semántico](https://semver.org/lang/es/).

## [Sin publicar]

### Añadido

- Los archivos de modelo del motor y la máquina del perfil `steam-deck` salen de una copia vendorizada del catálogo `gmod` (`gvoice/vendor/gmod/`, `scripts/revendor-gmod.sh`); las descargas quedan fijadas a una revisión.
- Cadenas de efectos: `gvoice fx apply` ya aplica `saturation`, `reverb` (respuesta de impulso de la carpeta de la cadena), `chorus` y `pitch`; la guía del paquete da sus filtros de ffmpeg. `gvoice pack export` y `pack check` rechazan las respuestas de impulso que rechazaría `fx apply`: enlazada fuera de la carpeta de la cadena, sin ser un WAV con audio o de más de 30 s.
- El `pack.json` del paquete de voces lleva el SHA-256 del códec (`codec`, opcional).
- Guía de integración del paquete de voces (`docs/guia-paquete.md`).
- `gvoice pack export`: escribe el paquete de voces de un proyecto (voces, huellas, cadenas de efectos y frases en seco con toma elegida) en su carpeta de entrega; `gvoice pack check` valida por sí solo un paquete exportado (`docs/api.md`).
- `gvoice timings`: escribe junto a un audio terminado cuándo se dice cada palabra y cada sonido de su texto (es, en), en `<audio>.timings.json` (`toma.wav.timings.json`); `gvoice.timings/1` (`docs/api.md`).
- `gvoice status`: si la interfaz corre (sale con 0) o no (1), con el trabajador, el trabajo y el modelo en marcha; `--json` da `gvoice.status/1` (`docs/api.md`).
- `instalar.sh` deja el lanzador `gvoice` en `~/.local/bin`; `--only-cli` pone solo eso. Un `gvoice` que no escribió él no se toca.

### Corregido

- Filtro de tomas: NISQA oye siempre la toma a −23 LUFS. Puntuaba hasta 0,8 menos la misma toma solo por sonar más alto.
- Un locale desconocido falla ahora como un error con código `order.locale_unknown` (textos en español e inglés) y no como un `ValueError` sin traducir.
- `gvoice ui` ya no muere tras «escuchando» cuando no se puede resolver la carpeta de datos (sin `HOME`, o `GVOICE_DATA_HOME` relativo con la carpeta actual borrada).
- El tiempo de carga de una línea partida (`split`) es 0 ms cuando todos sus trozos dicen 0, no «desconocido».
- `gvoice order submit -` (pedido por stdin) expande ahora `~` en `sample.audio`, como cuando viene de archivo.
- `gvoice take replay` imprime la traza de un error imprevisto con `GVOICE_DEBUG=1` (el código de salida sigue siendo 2).
- `gvoice bench --models …` avisa por stderr cuando ningún paso elegido usa modelos, en vez de ignorarlo en silencio.
- `gvoice take replay` cortado por una señal que llega con el motor ya terminado y antes de guardar el resultado acaba ahora como cancelación (`take.replay_cancelled`, código 2, nada guardado) en vez de ignorar la señal.
- Un veredicto del filtro guardado que esta versión no conoce se muestra tal cual, en vez de fallar con `KeyError`.
- `espeak-ng` se lanza en su propio grupo de procesos y, al vencer el tiempo, se mata el grupo entero; `[[[` en un texto ya no deja `[[` para el motor.
- La auditoría fonética quita las marcas silábicas (r̩, n̩, l̩) también en lo oído; `phonetics.schema.json` vuelve a exigir al menos una regla.

## [0.3.0] - 2026-12-12

### Añadido

- `LICENSE` (MIT) y `galivelop-product.json` (manifiesto del marketplace, tipo `script`, icono en `docs/brand/`).
- `gvoice audit <proyecto> gl [audios…]`: auditoría fonética del audio terminado (`final/gl/`) contra los guiones
  guardados; informe por trozo con la regla y el segundo, que se imprime y se guarda en el proyecto. Solo avisa.
  `gvoice ear add` anota lo que la persona oyó, para calibrarla. Skill `gvg-audit-voice`.
- Los pedidos de línea aceptan `readAsSpanish`: Qwen, que no habla gallego, lee una línea de una voz `gl-ES` en su
  modo español; la toma sigue siendo `gl-ES`.
- Las frases (`line`) aceptan `say` (lo que se le da al motor cuando debe diferir de `text`; el intento guarda ambos) y
  `split` (decir frase a frase y unir las partes con 450 ms de silencio).
- `gvoice voice clone <proyecto> <clave> <clip.wav> --text <archivo> [--locale] [--source]`: una voz desde un clip de
  una voz humana (un WAV de 3 a 30 s dentro del proyecto); el clip es su toma 1 y no se genera nada. Un clip fuera del
  proyecto se rechaza (`order.clip_outside`).
- `gvoice voice import-print <proyecto> <clave> <huella.spk> --model <modelo base> [--locale] [--source]`: modo
  huella sola. Una voz desde una huella de hablante sin audio, sin `.rvq` y sin texto de referencia, como la
  `lectora-es` mezclada; la huella es su toma 1, elegida al importar, y sus líneas se hacen solo con `--ref-spk`.
  Solo vale con el modelo que hizo la huella.
- Interfaz: las voces clonadas llevan el distintivo «clonada» (y su origen) y muestran el texto del clip; no tienen
  ficha ni «más tomas», y sus tomas dicen «sin semilla». El simulador (`?mock=1`) trae una voz clonada.
- Filtro de tomas: un motor externo (`verif/`, se instala con `bash instalar.sh --verif`) juzga cada toma generada en
  un trabajo `check` que se encola tras ella. El perfil de máquina dice `check: required` u `off`.
- Reconocedor de fonemas (`verif/phonemes.py`, `gvoice.recognizer`): cómo suena una toma, fonema a fonema y con su
  segundo, para la auditoría fonética. `bash instalar.sh --verif` baja también su modelo (wav2vec2 xlsr-espeak,
  Apache-2.0, 1,3 GB, revisión fija).
- Una toma que no pasa no se elige: `choose` y `undo` la rechazan salvo con `--force`, que apunta `forced` y
  `forcedReason` en la toma. `gvoice check <proyecto> [<clave>…]` encola las tomas que faltan por juzgar y `order show`
  muestra el veredicto, los motivos y los avisos.
- Interfaz: una toma que no ha pasado el filtro no se puede oír (sin reproductor, sin comparación A/B, sin elegirla);
  muestra el veredicto y los motivos. Una aceptada con `--force` sí se oye. El detalle de un pedido lleva `gate` por toma.

- `gvoice ui` se registra en grun como `server` de `gvoice` con su puerto, así `grun doctor` y `grun status` lo ven.

### Cambiado

- Crear una voz (de ficha, de clip o de huella) exige `locale` (`order.locale_required`; el formulario de la interfaz lo
  pide, `voice clone` y `voice import-print` lo toman de `--locale`), para que ninguna nueva llegue al filtro de tomas
  sin idioma. Los pedidos guardados sin él se siguen cargando.
- grun vendorizado desde galivelop-runtime 0.6 (grun 0.1.0): reservas, plazas, registro de apps y `grun status`.

### Retirado

- `GVOICE_STATE_HOME`: la carpeta de estado es siempre la de grun (`GALIVELOP_STATE_HOME`, absoluta), como en
  galivelop-runtime.

### Corregido

- Voces de huella sola: la interfaz y el simulador no ofrecen ficha ni «más tomas» ni prometen encolar huellas; su
  toma sin audio se puede elegir, y una voz clonada a la que le faltan huellas sin nada en cola ofrece hacerlas. Una
  huella perdida hace fallar la frase con `worker.print_lost`, y volver a importar el mismo archivo la repone.
- Reenviar el mismo clip o huella con un locale explícito cambia el de su toma; `take replay` de una frase usa el
  idioma guardado en su toma. Los mensajes de clip y huella, la ayuda de la CLI, los README y `docs/api.md` concuerdan.
- `take replay` se puede cancelar (SIGINT, SIGTERM, SIGHUP) mientras espera el candado de máquina o memoria y mientras
  corre el motor: borra su carpeta, no guarda nada y falla con `take.replay_cancelled`.
- El trabajador tiene el candado de máquina mientras borra las carpetas sobrantes, así que no puede borrar la de un
  `take replay` recién empezado, y quita las carpetas de entrada de la cola que eso deja vacías.
- La recuperación borra también las partes de una frase `split` y sus temporales; una toma cuyo análisis no puede leer
  el audio conserva su `sha256` si se puede calcular.
- Interfaz: los errores sin texto de la API enseñan `ui.error.code` (también en la barra de cola) en vez de una
  cadena fija en inglés.
- `gvoice fx apply` da un error claro si la salida es un directorio, no tiene nombre o no es un `.wav`, escribe a
  través de un enlace simbólico en vez de sustituirlo y usa un temporal no adivinable creado en exclusiva.
- `gvoice fx apply` rechaza el mismo archivo como entrada y salida, escribe a un temporal y solo sustituye la
  salida si ffmpeg acaba bien; un archivo de cadena local gana a un preset del mismo nombre, y los nombres de preset
  se limitan a `[a-z0-9_-]`.
- Interfaz: la ayuda de atajos solo enseña los de la vista abierta (la A/B ya no lista U/C/D/G).
- Barra de cola: un estado o tipo desconocido se muestra tal cual, una fallida sin texto enseña su código y cada
  entrada es un grupo accesible.

## [0.2.0] - 2026-11-17

### Añadido

- `locale` en los pedidos `voice` (`es-ES`, `es-419`, `en-US`, `en-GB`); una `line` hereda el de su voz (ejemplo:
  `examples/order-voice-lectora-es.json`).
- Pasos de efectos `denoise`, `dereverb` (aproximado con `agate`), `trimSilence` y `loudnorm` (dos pasadas),
  compilados a ffmpeg, y el preset `lectura`.
- `gvoice fx apply`: aplica una cadena de efectos a un audio (`--json`).
- Versionado como en `gimg`: `releases.py` (`suggest`, `bump`, `notes`, `verify-tag`, `check`) y estos CHANGELOG.

### Corregido

- Arreglos de la revisión: el locale de las tomas, `loudnorm` en silencio y la frecuencia de los WAV.
- Las líneas se comparan con el locale de su toma de referencia; si la toma elegida de la voz no existe, la línea sale
  desfasada en vez de romper los listados.
- `releases.py check` comprueba la etiqueta aunque no haya `gh` y la release por la API REST de GitHub.

## [0.1.0] - 2026-11-16

### Añadido

- F0, esqueleto: esquemas JSON, textos de interfaz en español e inglés, README.
- F1, núcleo: pedidos `voice` y `line`, huellas, detección de desfasadas, cola, candado de máquina, registro JSONL,
  avisos de la ficha, CLI `gvoice` y motor de pruebas.
- F2.1-F2.5: catálogo de modelos y `gvoice models`, `QwenTtsEngine` con qwentts.cpp, vigilante de memoria,
  `instalar.sh` y `gvoice bench`.
- F5.1-F5.7: interfaz web con proyectos, pedidos, ficha con avisos, galería de tomas, comparación A/B y barra de cola.
