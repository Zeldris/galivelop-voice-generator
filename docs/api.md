# API local de gvoice

Contrato de rutas de la interfaz web (F5.1). Fuente: `gvoice/api_contract.py` (`ROUTES`); `tests/test_ui.py`
comprueba que `gvoice/ui/js/api.js`, el simulador (`?mock=1`) y esta tabla usan exactamente esas rutas. F4 las
implementa; hasta entonces `gvoice ui` responde 501 (`api.not_implemented`) a todas salvo `GET /api/locales/{lang}`.

- Cuerpos y respuestas en JSON, salvo el audio (WAV). Un fallo es `{"error": {"code", "params", "message"}}`, con
  `message` en el idioma pedido (`?lang=es|en`); códigos de `gvoice/locales/*.json` (`error.<código>`).
- `{key}` es la clave de un pedido en **un solo segmento** (`narrator/intro-01` viaja como `narrator%2Fintro-01`).
- Solo se atiende la cabecera `Host` local (403 `api.bad_host`); una ruta con otro método responde 405.
- `gvoice ui --host` solo acepta direcciones locales (`127.0.0.1`, `localhost`, `::1`); otra se rechaza sin enlazar
  (`cli.ui_host_not_local`). Con `::1` el servidor escucha en IPv6 y la URL es `http://[::1]:<puerto>/`.
- Una voz importada (clonada, con `clip`, o de huella sola, con `print`, en vez de ficha) no tiene ficha ni se le piden
  tomas: `GET …/sheet` y `POST …/attempts` responden 409 `order.clip_no_design`. Sus tomas (importadas) no se regeneran con `take replay`
  (`take.replay_imported`); si falta la carpeta de la toma, `take replay` termina con `take.replay_no_folder`. Un `take replay` cortado con Ctrl-C, SIGTERM o SIGHUP mientras
  espera o genera (o llega justo al acabar el motor, antes de guardar) termina con `take.replay_cancelled`. En una voz clonada, la lista y el
  detalle llevan `clip` en vez de `designSheet`/`testText`, y sus tomas `origin: "clip"` y `seed: null`; en una de
  huella sola llevan `print`, y sus tomas `origin: "print"` y `seed: null`, sin audio.
- Reenviar una voz clonada con el mismo audio y el texto corregido actualiza el texto de la toma y borra sus huellas:
  se vuelven a hacer al elegirla otra vez. La toma sube su `revision` y las frases hechas antes salen desfasadas
  (cada intento guarda `referenceRevision`; sin el campo es 0). Un trabajo de huellas en marcha con el texto viejo
  falla (`order.print_text_changed`) y elegir la toma encola otro. Una voz de huella sola (`print`) añade una toma, ya
  elegida, si cambia la huella o su modelo; si ya existe, la elige (409 `order.choose_discarded` si está
  descartada); sus tomas no tienen audio y se pueden elegir. Reenviar el mismo clip o huella con otro `locale` cambia el
  de su toma (las frases anteriores salen desfasadas). Elegir otra vez la toma ya elegida encola las huellas que falten.
- Crear una voz (`designSheet`, `clip` o `print`) sin `locale` se rechaza con 400 `order.locale_required`, sin guardar nada. Un
  pedido ya guardado sin `locale` se sigue cargando y se puede reenviar.
- Un segmento vacío en la ruta (`/api/projects//orders`) es 404 `api.not_found`; una sola barra final se tolera.
- El cuerpo de una petición se lee según `Content-Length` y se descarta mientras F4 no lo use: por encima de 1 MiB, 413
  `api.body_too_large`; un `Content-Length` no numérico o negativo, 400 `api.bad_param`.

| Ruta | Qué hace |
|---|---|
| `GET /api/health` | Service state: version, worker alive, queue counts |
| `GET /api/locales/{lang}` | All interface texts of a language (gvoice/locales/<lang>.json) |
| `GET /api/projects` | List the registered projects |
| `POST /api/projects` | Register a project from a folder path (body: path) |
| `GET /api/projects/{p}` | One project: root and its galivelop-voices.json config |
| `POST /api/projects/{p}/remove` | Unregister a project (its files stay) |
| `GET /api/projects/{p}/orders` | List orders; query: type=voice|line, chosen=true|false |
| `POST /api/projects/{p}/orders` | Submit an order and queue its takes (body: order, count; a voice from a sample queues none and ignores count) |
| `GET /api/projects/{p}/orders/{key}` | One order with its takes, chosen take and stale marks |
| `GET /api/projects/{p}/orders/{key}/sheet` | Design sheet of a voice: instruction text and warnings |
| `POST /api/sheet/check` | Check a design sheet without storing it (body: designSheet) |
| `POST /api/projects/{p}/orders/{key}/attempts` | Queue more takes (body: count, seed) |
| `POST /api/projects/{p}/orders/{key}/attempts/{id}/mark` | Mark a take new|candidate|discarded (body: state) |
| `POST /api/projects/{p}/orders/{key}/attempts/{id}/note` | Set the note of a take (body: text) |
| `POST /api/projects/{p}/orders/{key}/attempts/{id}/rate` | Set the listening sheet of a take (body: marks {criterion: yes|no|null}, note) |
| `GET /api/projects/{p}/orders/{key}/attempts/{id}/audio` | The WAV audio of a take |
| `GET /api/projects/{p}/orders/{key}/attempts/{id}/peaks` | Waveform peaks of a take; query: n=<points> |
| `POST /api/projects/{p}/orders/{key}/choose` | Choose a take (a voice also queues its prints) (body: attempt) |
| `POST /api/projects/{p}/orders/{key}/undo` | Go back to the previously chosen take |
| `GET /api/queue` | List queue entries; query: state=queued|running|done|failed|cancelled |
| `POST /api/queue/{id}/cancel` | Cancel a queued or running entry |
| `POST /api/queue/clear` | Cancel every queued entry, of one project if given (body: project) |
| `GET /api/models` | Model files and their state; query: engine |
| `POST /api/models/verify` | Check size and hash of model files (body: engine, ids) |
| `POST /api/models/fetch` | Download missing model files (body: engine, ids) |

## Pruebas sin oído y ficha de escucha en la toma (0.4.4)

- `GET .../orders/{key}`: cada toma trae lo guardado por el núcleo (`checks` con las métricas y `warnings`
  `[{code, params}]`, sin `message`: la interfaz traduce `warning.<code>`; `sampling`) y, además,
  `listening`: una fila por criterio como `listening.view` (`[{id, label, eliminatory, mark}]`, con `label` en el idioma
  pedido y `mark` `yes`, `no` o `null`, «sin oír»); `listeningNote`: el texto de la nota de la ficha (`""` sin nota);
  y `listeningSummary`: `listening.summary` (`{yes, no, total, noIds}` o `null` si no hay marcas ni nota).
  En la toma, `listening` es esa vista y no el `{marks, note, at}` guardado.
- `POST .../attempts/{id}/rate`: cuerpo `{marks: {<criterio>: "yes"|"no"|null}, note}`. Como `orders.rate` y
  `gvoice take rate`: `null` borra la marca (vuelve a «sin oír»), una marca no citada no se toca, `note` ausente no toca
  la nota y `""` la borra; una ficha que queda vacía se borra. Un criterio que no es del proyecto es 400
  `listening.criterion_unknown` (solo se puede borrar su marca si la toma la tiene), una marca que no es `yes`, `no` o
  `null` es 400 `api.bad_param` (`marks`). Responde con la toma, en la forma del detalle de arriba.
- `POST .../orders`, pedido de línea: `readAsSpanish` (booleano, `false` por defecto) permite que Qwen, que no habla
  gallego, lea en modo `Spanish` una línea de una voz `gl-ES`; la toma sigue siendo `gl-ES` y guarda `readAsSpanish`.
  En una voz de otra variante se rechaza con `order.read_as_spanish_not_gl`; sin él, `engine.language_unsupported`.
- `POST .../choose`: la respuesta lleva `warnings` (`[{code: "listening.eliminatory_failed", params: {ids}, message}]`)
  solo si la toma tiene un «no» en un criterio eliminatorio; elegir ocurre igualmente.

## Filtro de tomas (0.3.0)

- Cada toma generada la juzga el filtro en un trabajo `check` de la cola (`GET /api/queue`, `kind: "check"`, con
  `take`). El veredicto se guarda en la toma: `check: {verdict: pass|fail|error|off, reasons: [{code, detail}],
  warnings, metrics, verifier, at}`. Las tomas de clip, huella o muestra no pasan por él.
- `GET .../orders/{key}`: cada toma trae además `gate: {playable, eligible, verdict}` (`orders.take_gate`, dentro de
  `orders.detail`). `verdict`: `pass`, `fail`, `error`, `off` (perfil de máquina con `check: off`), `unchecked` (sin
  juzgar) o `null` (el filtro no la juzga). `playable` es verdadero si el filtro la deja pasar o la toma está `forced`.
  `eligible` es verdadero solo si el filtro la deja pasar: una toma `forced` se oye, pero la interfaz no ofrece
  elegirla (hay que usar `gvoice choose --force`).
  La interfaz solo pide el audio y los picos de una toma `playable`; sin el campo no la reproduce.
- `POST .../choose` de otra toma que no pasa: 409 `order.choose_unchecked` o `order.choose_failed` (`attempt`, y en la
  segunda `verdict` y `reasons`). `POST .../undo` hacia una: 409 `order.undo_unchecked` o `order.undo_failed`. La API no
  fuerza: se hace con `gvoice choose --force` o `gvoice undo --force`, que guardan `forced: true` y `forcedReason` en la
  toma. `undo` hacia una toma `forced` se acepta sin `--force` mientras el motivo sea el que se guardó en `forcedReason`;
  si el motivo cambió, o la toma está `forced` sin `forcedReason`, se rechaza con `order.undo_unchecked` o
  `order.undo_failed`, como cualquier otra.

## Estado por la línea de órdenes: `gvoice --json status` (P-k4f7q6)

Para saber si la interfaz corre y qué está haciendo sin hablar HTTP (lo usa Galivelop Terminal). Sale con **0** si la
interfaz (`gvoice ui`) corre y con **1** si no, y en los dos casos escribe el informe. Es una lectura pura: no crea
archivos, solo sondea los candados un instante, sin quedárselos, no recupera la cola y no espera. Todas las claves están
siempre; lo que no se sabe es `null`. Un error inesperado también sale con 1: quien lo lea debe mirar si hay JSON en
stdout, no solo el código.
Misma forma que `gvig.status/1` (`gimg --json serve --status`) en lo que comparten.

```json
{"schema": "gvoice.status/1", "running": true, "pid": 4242, "url": "http://127.0.0.1:8765", "port": 8765,
 "startedAt": "2026-12-23T10:00:00Z", "version": "0.3.0", "worker": true,
 "model": {"name": "1.7b-voicedesign", "memoryBytes": null},
 "job": {"id": 12, "kind": "voice", "project": "portal", "order": "narrator", "since": "2026-12-23T10:05:00Z",
         "progress": null}}
```

| Clave | Qué es |
|---|---|
| `running`, `pid`, `url`, `port`, `startedAt` | La interfaz de esta misma carpeta de datos, según el registro de `grun`. `url` sin barra final |
| `version` | La de gvoice instalada, que es la que responde a la orden; `null` si la interfaz no corre |
| `worker` | Si hay un trabajador vivo. Hasta F4 es otro proceso (`gvoice work`): puede ser `true` con `running: false` |
| `job` | El trabajo en marcha o `null`. `kind`: `voice`, `line`, `prints` (huellas) o `check` (filtro). `progress` es hoy siempre `null`: el motor no lo dice |
| `model` | El modelo que usa el trabajo que tiene la máquina; puede no estar cargado todavía (espera de memoria libre). `null` si espera su turno, en `check` o sin trabajo. `memoryBytes` es siempre `null`: el motor no lo dice |

Desde el anfitrión no se ve una interfaz abierta dentro de un Flatpak, ni al revés: sus pids son de otro espacio.

## Paquete de voces: `gvoice pack export` y `gvoice pack check` (D13, P-gcwtmq)

Cómo usa un juego o una web la carpeta exportada: [`guia-paquete.md`](guia-paquete.md).

```
gvoice pack export <proyecto> [--json]
gvoice pack check <carpeta> [--json]
```

`export` escribe el paquete en `delivery.dir` de la configuración del proyecto. Entran las voces y las frases con toma
elegida; las frases van **en seco**. La misma entrada da los mismos bytes.

| Archivo | Qué es |
|---|---|
| `pack.json` | `formatVersion`, `engine.commit` y `models` (`id`, `sha256`) del catálogo del motor para los `printModels` del proyecto, `codec` (`id`, `sha256` del códec del catálogo; opcional al leer: los paquetes anteriores no lo llevan), `device` (si todo es del mismo dispositivo), `voices` (claves), `lines` (por clave: `audio`, `voice`, `text`, `locale`) y `files` (todo lo que escribió el exportador). Esquema `gvoice/schemas/pack.schema.json` |
| `voices/<clave>/` | `voice.json` (`voice.schema.json`; `effects` nombra la cadena de la voz), `reference.wav`, `reference.txt` y `prints/<modelo>.spk` y `.rvq` |
| `effects/<nombre>.json` | Las cadenas de las voces exportadas, con sus respuestas de impulso. La cadena `<nombre>` es `<proyecto>/effects/<nombre>.json` y, si no existe, el preajuste del generador |
| `lines/<clave>.wav` | El audio de la frase, sin efectos |

Con `--json`, `export` da `{"dir", "voices", "lines", "effects", "warnings"}`; cada aviso es `{code, params, message}`.
Lo que se queda fuera o incompleto avisa y no es un error:

| Aviso | Qué pasa |
|---|---|
| `pack.voice_blocked`, `pack.line_blocked` | El filtro de tomas bloquea la toma elegida (una forzada con `--force` entra) |
| `pack.voice_print_only`, `pack.voice_clip`, `pack.voice_sample_source` | Voz fuera: sin audio de referencia, de un clip (no declara licencia) o de una muestra cuyo origen y licencia ya no están guardados |
| `pack.voice_sheet_changed` | La voz entra sin `designSheet` en `voice.json`: la ficha del pedido cambió después de hacer la toma elegida (su instrucción ya no es la de la ficha) |
| `pack.voice_missing_prints` | La voz entra sin la huella de algún modelo |
| `pack.line_stale`, `pack.line_voice_left_out` | Frase fuera: desfasada, o su voz no va en el paquete |
| `pack.old_left` | No se pudo borrar entero el paquete anterior |

Son errores, sin escribir nada: una voz sin ninguna huella (`pack.no_prints`), ninguna voz que exportar (`pack.empty`),
una cadena que no existe (`pack.effects_missing`) y una carpeta de entrega que no está vacía y no es un paquete
(`pack.not_a_pack`) o que tiene archivos que no escribió el exportador (`pack.foreign_files`, los nombra). El paquete se
monta en una carpeta hermana y se cambia por el anterior al final: un fallo deja el anterior como estaba (un corte justo
durante el cambio lo deja en `.<carpeta>.<aleatorio>.old`).

`check` valida un paquete sin proyecto ni datos del generador: esquemas, que exista todo lo nombrado, que ninguna ruta
(ni enlace) salga de la carpeta y que los WAV se lean. Con `--json` da `{"valid", "problems"}`. Sale con 0 si es válido y
con 1 si no (códigos `pack.check_*`).

## Tiempos por palabra y por sonido: `gvoice timings` (`gvoice.timings/1`, P-59774g)

```
gvoice timings <audio> --language es|en (--text "..." | --text-file <archivo>) [--out <archivo>]
```

Alinea un texto conocido con su audio terminado y escribe, de forma atómica, `<audio>.timings.json` (con su extensión:
`toma.wav.timings.json`) junto al audio (o en `--out`); con `--json`, además el documento en stdout. Sale con 0, con 1 si
hay un error (no se escribe nada), 2 si la orden está mal escrita y 130 si se corta. Necesita el reconocedor del filtro (`instalar.sh --verif`) y
espeak-ng; espera su turno de máquina como `gvoice audit`. Esquema: `gvoice/schemas/timings.schema.json`. Ejemplos:
`examples/timings-es.json` y `examples/timings-en.json`, cada uno con su WAV.

| Clave | Qué es |
|---|---|
| `schema` | `"gvoice.timings/1"` |
| `language` | `es` o `en`. El gallego no está medido y se rechaza |
| `alphabet` | `"ipa"`: en qué alfabeto van los `phone` (los símbolos del reconocedor, plegados como en `gvoice audit`) |
| `audio.file`, `audio.sha256` | Nombre del archivo analizado, sin carpetas, y su huella |
| `durationS` | Duración del audio tal como se decodifica |
| `words[].text` | La palabra escrita, sin la puntuación de los bordes |
| `words[].startS`, `words[].endS` | Cuándo empieza y acaba la palabra, en segundos con 3 decimales |
| `words[].phones[]` | Sus sonidos en orden (`phone`, `startS`, `endS`, `heard`); cubren la palabra sin huecos |
| `words[].phones[].heard` | El reconocedor lo oyó (log-probabilidad en su pico de −6 o más). Con `false`, sus tiempos son de fiar menos |
| `silences[]` | `startS`, `endS` de cada hueco entre palabras, y antes y después de ellas |

Palabras y silencios cubren `[0, durationS]` sin huecos ni solapes. **Las oclusivas y africadas** (p t k b d ɡ tʃ dʒ)
**empiezan en el cierre**, no en la suelta. **Los tiempos valen solo para el archivo de esa huella**: el MP3 y el WAV de
una misma toma son archivos distintos y cada uno pide los suyos.

### Precisión medida

En el **inicio** de sonidos y palabras, la mediana del error es de 5 a 8 ms y del 88 % al 100 % quedan a 40 ms o menos (en
castellano, sin marcas humanas: habla sintética y las eses de la lectora). Las cifras, contra qué se midió y dónde es
peor: [investigacion/2026-12-25-tiempos-por-sonido.md](investigacion/2026-12-25-tiempos-por-sonido.md).

### Errores

| Código | Cuándo |
|---|---|
| `timings.language` | Idioma que no es `es` ni `en` |
| `timings.no_words` | El texto no tiene palabras |
| `timings.text_mismatch` | Se oye menos del 85 % de los sonidos del texto: no es el del audio. Dos palabras cambiadas no se notan |
| `timings.speech_outside` | En un hueco entre dos sonidos, o antes o después de todos, el reconocedor oye 2 sonidos o más que no están en el texto: le falta una parte. El mensaje da el segundo en que empieza el hueco |
| `timings.too_long` | El audio dura más de 600 s |
| `timings.audio_unreadable`, `timings.audio_changed` | El audio no se puede leer (o no es audio), o cambió mientras se analizaba |
| `timings.out_is_audio`, `timings.out_unwritable` | La salida es el propio audio, o no se puede escribir |
| `timings.missing`, `timings.failed`, `timings.timeout`, `timings.bad_output` | El motor (`verif/timings.py`) |
| `timings.invariant` | Los tiempos calculados no son coherentes y no se guardan |

`timings.speech_outside` no detecta siempre que falte una sola palabra corta: con una palabra quitada del medio salta en
unos 9 de cada 10 casos probados; con tres, en todos.
