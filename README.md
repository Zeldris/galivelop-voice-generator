# galivelop-voice-generator

[English](README.en.md)

Generador de voces con IA local para desarrollo: un servicio por máquina que comparten varios proyectos (D1, D2). Usa
`qwentts.cpp` como motor y la Steam Deck como máquina de referencia. Sin dependencias: Python 3 solo con la biblioteca
estándar. **No conoce el dominio** (D3): sabe de voces, cadenas de efectos y frases; razas, narrador y qué NPC usa qué
voz lo decide cada proyecto en su `galivelop-voices.json`.

## Estado

Versión **0.3.0**, en desarrollo. En `main`: F0, F1 (núcleo: contrato, pedidos, cola, trabajador y CLI `gvoice`),
F2.1-F2.5 (motor real con qwentts.cpp, catálogo de modelos, `gvoice bench`) y F5.1-F5.7 (interfaz web).

Detalle, decisiones D1-D19 y criterios de cierre en [`docs/plan.md`](docs/plan.md); vocabulario en
[`GLOSSARY.md`](GLOSSARY.md).

## Instalar el motor real

```sh
bash instalar.sh               # compila CPU y Vulkan, baja los modelos y prueba que arrancan (sin root)
bash instalar.sh --dry-run     # imprime las órdenes sin ejecutarlas; también `--cpu-only` y `--skip-models`
bash instalar.sh --only-cli    # solo el lanzador `gvoice` en ~/.local/bin; la instalación normal también lo pone
export GVOICE_ENGINE=qwentts   # o {"engine": "qwentts"} en config.json
```

Con el lanzador, `gvoice …` equivale a `python3 -m gvoice …` desde cualquier carpeta; si ya hay un `gvoice` que no
escribió el instalador, avisa y no lo toca.

En SteamOS (sin compilador) compila con el SDK de Flatpak `org.freedesktop.Sdk//25.08` (`flatpak --user`, D17); dentro
de un Flatpak usa su compilador y prueba los binarios en el anfitrión; en otra distribución, `cmake`, `g++` y `git`.
Deja `qwen-tts` y `qwen-codec` en `<datos>/engine/bin-cpu/` y `bin-vulkan/`.

## Uso

```sh
python3 -m gvoice project add <carpeta>              # carpeta con galivelop-voices.json
python3 -m gvoice order submit <proyecto> examples/order-voice.json   # muestra los avisos de la ficha
python3 -m gvoice voice clone <proyecto> lector clips/voz.wav --text clips/voz.txt --locale es-ES   # voz desde un clip (toma 1; `--source`; `--locale` obligatorio en una voz nueva)
python3 -m gvoice voice import-print <proyecto> lectora lectora.spk --model 0.6b-base --locale es-ES   # voz desde una huella sola; sus frases solo se hacen con ese modelo
python3 -m gvoice work                               # procesa la cola hasta vaciarla
python3 -m gvoice order show <proyecto> narrator     # tomas, huellas y frases desfasadas
python3 -m gvoice choose <proyecto> narrator 1       # fija la voz y encola sus huellas
python3 -m gvoice attempt new <proyecto> narrator    # otra toma; también `mark`, `note`
python3 -m gvoice undo <proyecto> narrator           # vuelve a la referencia anterior
python3 -m gvoice queue list                         # también `queue cancel <entrada>`
python3 -m gvoice status                             # si la interfaz corre (sale con 0) o no (1), y el trabajo en marcha; con `--json`, `gvoice.status/1` (`docs/api.md`)
python3 -m gvoice models verify                       # también `list` y `fetch` (baja lo que falte); `--engine qwentts`
python3 -m gvoice bench --devices Vulkan0,cpu       # mide diseñar, fijar y producir con el motor y escribe `bench.md` (tabla del banco) en `<datos>/bench/<fecha>/`; también `--models`, `--steps`, `--seed`, `--out`
python3 -m gvoice fx apply lectura voz.wav limpia.wav   # limpia una voz de lectura (denoise, dereverb, recorte de silencios, -16 LUFS) con ffmpeg; el primer argumento es un preset o la ruta a una cadena `.json`; `--json` da el filtro usado
```

Corregir el texto de un clip (`voice clone` otra vez con el mismo audio) borra las huellas de su toma: `choose` las
vuelve a hacer. Repetir `voice clone` o `voice import-print` con el mismo archivo y otro `--locale` cambia el idioma de
su toma (sus frases salen desfasadas); `voice import-print` con el mismo archivo repone una huella perdida.
**Voz desde muestra:** un pedido `voice` puede llevar `sample` (`audio`, `text`, `source`, `license`) en vez de `designSheet`, con `locale` obligatorio y sin `testText` ni `seed` (`examples/order-voice-sample-es.json`; una ruta relativa de `audio` es relativa al JSON). El pedido copia el WAV y lo guarda como una toma `source: "sample"`; reenviar el mismo audio no la duplica y otro audio añade una toma. Elegirla fija la voz con las huellas Base y las frases la usan igual; no hay tomas de diseño (`attempt new` se rechaza): para comparar se piden frases. `order show` muestra origen y licencia.

`order list` y `order show` marcan las frases elegidas con una referencia que ya no es la vigente (desfasadas, D10).
`--json` da la salida legible por máquina y `--lang es|en` el idioma; el resto con `--help`. Variables:
`GVOICE_CONFIG_HOME`, `GVOICE_DATA_HOME`, `GALIVELOP_STATE_HOME`, `GVOICE_ENGINE` (por ahora solo `fake`) y `GVOICE_LANG`. (y `GRUN_OLLAMA_URL`, abajo).

El trabajador (`grun.worker.Worker`, R3) libera, al tomar el candado de la máquina, los modelos que Ollama tenga cargados en memoria
(D-7). El perfil de máquina lo decide con `engine.ollama` (opcional: `unload`, por defecto, `abort` o `ignore`) y la
dirección con `engine.ollamaUrl` (opcional) o la variable `GRUN_OLLAMA_URL`, que manda sobre el perfil; por defecto
`http://localhost:11434`. Solo se admite un host local (`localhost`, `127.0.0.1`, `::1`); sin Ollama a la vista no se hace nada.

## Estructura

```text
gvoice/                 paquete Python (solo stdlib; código y contrato en inglés)
  cli.py, __main__.py   orden `gvoice` (`python3 -m gvoice`)
  orders.py, queue.py,
  worker.py, sheet.py   pedidos y tomas, cola, trabajador, ficha de diseño (más módulos de apoyo)
  schema.py             validador del subconjunto de JSON Schema (copiado de gimg, D7)
  i18n.py, locales/     textos es/en
  schemas/              un esquema por documento
  machine_profiles/     perfiles de máquina (steam-deck, D15)
  engines/              catálogos de motor (qwentts: qué variante y papel de gmod usa cada modelo, D18)
  vendor/gmod/          datos del catálogo gmod (URL, tamaño y sha256), escritos por scripts/revendor-gmod.sh <ref>
examples/               un ejemplo válido por esquema (el pedido, uno voice y uno line)
tests/                  unittest
```

Esquemas en `gvoice/schemas/`:

| Documento | Esquema |
|---|---|
| Configuración del proyecto `galivelop-voices.json` | `project-config.schema.json` |
| Pedido (`voice` o `line`; `sound` queda reservado para F7). Un `voice` nuevo lleva `locale` obligatorio, venga de ficha, muestra, clip o huella (`es-ES`, `es-419`, `en-US`, `en-GB`, `gl-ES`): fija el idioma del motor y una frase fija en el instruct; un `line` toma el de su voz. Ejemplo: `examples/order-voice-lectora-es.json` | `order.schema.json` |
| Perfil de máquina | `machine-profile.schema.json` |
| Ficha de diseño (las 12 claves más `extra`) | `design-sheet.schema.json` |
| Cadena de efectos (vocabulario cerrado) | `effect-chain.schema.json` |
| Paquete de voces: `pack.json` y `voice.json` | `pack.schema.json`, `voice.schema.json` |
| Definiciones compartidas (`$ref`, un dato en un solo sitio) | `common.schema.json` |
| Catálogo de motor (`gvoice/engines/<motor>.json`) | `engine-catalog.schema.json` |

Cómo usa un juego o una web el paquete de voces: [`docs/guia-paquete.md`](docs/guia-paquete.md).

Ejemplo de configuración de proyecto: [`examples/galivelop-voices.json`](examples/galivelop-voices.json); el resto de ejemplos están en [`examples/`](examples/).

## Desarrollo

```sh
bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .
```

El flujo de trabajo del repo (relevos, ramas, revisión) está en [`AGENTS.md`](AGENTS.md). Todavía no hay licencia.
