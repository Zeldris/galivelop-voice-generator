# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- Observación de la revisión de bloque 0.3.1-0.3.2: formato WAV que acepta el códec de Qwen (comprobar en la Deck, 0.3.3; no se toca desde aquí). El resto de los leves de esa revisión se arregló el 2026-11-26.
- **Pedido del Portal del 2026-11-24** ([`pedido-portal-2026-11-24.md`](pedido-portal-2026-11-24.md)): regrabar 7 trozos con `lectora-es` en la Deck (motor real) y, al entregar, decir cuáles están aprobados para pasarlos a MP3.
- Hallazgos leves de la revisión de bloque de la lectora es (F2-F3, locale y efectos), sin arreglar en este PR (no vuelven a revisarse en él):
  - `gvoice/effects.py` `apply` no comprueba que `dst` y `src` sean el mismo archivo (`samefile`) y ffmpeg corre con `-y`: lo sobrescribiría mientras lo lee.
  - `gvoice/effects.py` `apply` no pasa `-f wav` y escribe directo en `dst`: debería escribir a un temporal y `os.replace`.
  - Un locale desconocido lanza `ValueError` en vez de un `GvoiceError` traducido (`VoiceRunner._take` de `worker.py`, `speech_locale.py:17`).
  - `gvoice/effects.py:76-85` `load_chain` no sanea el nombre del preset, y un preset tapa a un archivo local del mismo nombre.
  - `gvoice/effects.py` comprueba `_SUPPORTED` dos veces (`_step` y `apply`).
  - `gvoice/queue.py:239` usa un criterio truthy para `locale` y `orders.py` usa `is not None`: unificarlos.
  - `tests/test_install.py:235` se salta en Flatpak en vez de hacer configurable la ruta de `/.flatpak-info`.
  - `tests/test_peaks.py`: el umbral de 1,0 s de `is_fast` es frágil (falla en la Deck).
  - `tests/test_examples.py` no tiene un ejemplo roto de locale (p. ej. `es-MX`).


- Mando por Gamepad API sin probar en la Deck (de la persona, F5.8); F5.4 solo lo cubre con tests.
  La revisión de bloque F5.4 añadió deduplicar teclado y mando (Steam Input convierte el mando en teclas): comprobar en la Deck que cada pulsación actúa una sola vez.

- Hallazgos leves de la revisión de bloque F5.4, sin arreglar en este PR: `peaks.py` toma la duración y las cubetas de la cabecera de un WAV truncado, no de los frames leídos.

- Hallazgos leves de la revisión de bloque F5.3, sin arreglar en este PR: `sheetWarnings` de `sheet-warnings.js` solo lo usan los tests y el respaldo del icono está en dos sitios (`warningItems` y `warningIcon`); el botón que abre el diálogo de la ficha se pierde si la lista se rehace con el diálogo abierto, y el foco cae a `body`.
- Hallazgo leve de la revisión de bloque F5.2, sin arreglar en este PR: los tests del JS pasaron de `test_ui.py` (estáticos) a `test_ui_js.py`, que se salta entero sin `node` ≥ 18; en la Deck (Flatpak) el check local no los corre: comprobar si hay `node` allí o dejar los estáticos como respaldo.
- **F5, decisiones y recursos para la persona** (`docs/plan.md` § «F5 en detalle»): confirmar los pasos [P] y el orden F3 → F4+F5; encargar en GVIG el logo (símbolo + lockup) y decidir quién dibuja los iconos de interfaz.
- `gvoice ui --host ::1` (IPv6) sin probar: el contenedor de la nube no tiene IPv6 y `test_ipv6_loopback_is_served` se salta; lo comprueba la persona en la Deck o su equipo.
- Hallazgos leves de la revisión de bloque F5.1, sin arreglar en este PR: carrera en `i18n.load` con cambios rápidos de idioma; `api.bad_host` no hace caso de `?lang=`; `cli.py` importa `server` en cada orden; `server.main` repite el argparse de `gvoice ui`; `api_contract.match` parte los patrones y `i18n.available()` hace glob en cada petición.
- Hallazgos leves de la revisión de bloque F2.4-F2.5, sin arreglar en este PR: `bench._wait_for_memory` duplica `worker._wait_for_memory`; `instalar.sh --dry-run` dice «modelos: verificados»; `gvoice bench --steps design --models …` ignora `--models` sin avisar y la comprobación de lista vacía de `cli.py` ~297 es enrevesada.
- Hallazgos leves de la revisión de bloque F2.1-F2.3, sin arreglar en este PR (no vuelven a revisarse en él):
  - stdout del motor descartado (`stdout=DEVNULL`): mejor al mismo archivo que stderr.
  - `read_wav_ms` con `wave` no lee WAV en coma flotante: comprobar en F2.6 qué escribe `qwen-tts`.
  - Un respaldo que funcionó no deja rastro (`fallback_from`).
  - Un binario de respaldo ausente falla sin decirlo.
  - `check_installed` no comprueba los modelos de huellas.
  - El rollback de huellas puede borrar el par bueno anterior, y `print_not_written` pasa `path.suffix` en vez de la ruta.
  - Carreras de señales en `_kill_group`/`Popen`.
  - `recover_orphans` antes de `clean_workdirs` deja carpetas `q<entrada>` vacías.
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
- Leves de la revisión fase 1 F5.9 (2026-11-17), sin arreglar:
  - `gvoice/ui/js/queue-model.js:41` `errorOf` cae a la cadena fija en inglés `error: <code>` en vez de usar la clave `ui.error.code`.
  - `loading()` vive en `gvoice/ui/js/components/shortcuts.js` y `projects-view.js`/`project-view.js` lo importan solo por eso: su sitio es `dom.js`.
  - Dos líneas en blanco seguidas tras los imports en `project-view.js` y `projects-view.js`.
- Flujo (upstream, 2026-11-18): la fusión de settings.json de apply.py v0.8.0 añade PreToolUse ^(Read|Bash)$ → whole-read.py sin quitar el Read antiguo, y el gancho corre dos veces en cada Read; aquí se quitó a mano. Llevarlo a Galivelop-workflow.
- Leves de la revisión de bloque f17fbf9-0.4.1 (2026-11-26), sin arreglar: `cli.py` ~140 expande `~` en `sample.audio` solo si el pedido viene de archivo (por stdin no); `effects.py` ~189 un fallo de `os.replace` sale como `effects.failed` («ffmpeg ha fallado») aunque ffmpeg terminó bien (código propio `effects.write_failed`); `order-model.js` `isAbsolutePath` acepta `C:\…` y el servidor es Linux, y el comentario de `buildOrder` no lista `absolute`; `voice.schema.json` ~95 no prohíbe `sampling` en la rama de muestra ni obliga a campos pese a decir «todos los campos rellenos».
- Leves de la revisión de bloque de R3 (2026-11-27), sin arreglar:
  - Un `kind` desconocido en la cola ya no es `queue.corrupt` sino `KeyError`/`worker.unexpected`, y `test_corrupt_queue` (`tests/test_queue.py`) se debilitó: validar `KINDS` al cargar o restaurar el test.
  - `gvoice/worker.py` (136-142 y 152-162): `load_profile` y el pedido se cargan antes de esperar el candado de máquina y pueden quedar obsoletos; recargar dentro del candado o ajustar el docstring.
  - `GVOICE_MEMINFO` y `GVOICE_PROC_STATUS` pasaron a `GRUN_MEMINFO` y `GRUN_PROC_STATUS` sin alias: poner alias o una nota en el plan.
- Leves de la revisión de la fusión de `main` en 0.4.0 (2026-11-30), sin arreglar:
  - `gvoice/worker.py:245`: si `checks.for_take` lanza `OSError`, la toma queda con `checks={"error":…}` y sin `sha256`; `replay` lo recalcula del disco.
  - `gvoice/orders.py:261` `_write_bytes` no hace `fsync` del directorio (sí lo hace `fsutil.write_json`): añadirlo o llevar `write_bytes` a `grun` con su huella.
  - `gvoice/worker.py:169` `_wait_for_memory` (desde `replay.py:54`) espera con el candado de máquina y `should_cancel=lambda: False`: solo Ctrl-C la corta.
- Barrido de leves (retro R3, P3 y P4, aprobados): una tarea que cierre los 3 leves de la revisión de bloque de R3 (`worker.py`: carga del perfil antes del candado y alias `GVOICE_MEMINFO`/`GVOICE_PROC_STATUS`; `queue.py`: validar `KINDS`) y retire de esta lista las entradas obsoletas de bloques ya fusionados. Para la siguiente versión; id al abrirla.
- Leves de la revisión de bloque de 0.4.x (2026-12-01), sin arreglar:
  - `gvoice/orders.py:~258` `_write_bytes` es copia literal de `engine._write_atomic` (`engine.py:177`): dejar una sola en `gvoice` (junto a lo del `fsync` de directorio de arriba).
  - `gvoice/replay.py:268` + `worker.py:109`: `clean_workdirs` puede borrar la carpeta `.replay-*` de un `take replay` que tomó el candado justo después de `busy()`; el replay falla con `worker.unexpected`. Arreglo: `machine_lock.hold` sin espera mientras borra, o ignorar carpetas más nuevas que el arranque.
  - `gvoice/replay.py:268`: `machine_lock.hold()` sin `on_wait` (espera muda con el trabajador en marcha) y sin comprobar `attempt_dir(...).is_dir()` (daría `take.replay_no_audio`, no `worker.unexpected`).
  - `cli.py` `take replay`: `except Exception` sin traceback; añadir traza a stderr con variable de depuración. `checks.py`: sin tope de duración al cargar el WAV.
