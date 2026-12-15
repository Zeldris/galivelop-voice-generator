<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `v/marketplace-product` (la `v/fonemas-0.5.0` ya está en `main`, PR #28) |
| **Fase / tarea** | **0.3.0** (`docs/plan.md` § Versiones): D19 vía 1, capa 1 (clonado desde referencia peninsular) + B1 (barrido de leves de `gvoice/effects.py`). Investigación de partida: `docs/investigacion/2026-11-17-motores-via1-deck.md` |
| **Último punto estable** | 0.2.0 publicada: PR #7 fusionado con CI de GitHub en verde (vuelve a funcionar), `v0.1.0` y `v0.2.0` con su release. Retro: `docs/records/retro-2026-11-17-v0-2-0.md`. Conectores MCP Claude Docs y easel desactivados por la persona. **Limpieza 2026-11-21:** borrados de `~/.local/share/galivelop-voice` Chatterbox (modelos, venv, compilación), StyleTTS2-Celtia y aHoTTS; quedan Qwen, whisper, `verif`, Matcha-Celtia y Nós (35→12 GiB) |
| **Tarea en curso (2026-12-06)** | Pedido del Portal del 2026-12-06 (rama `claude/monogramas-gvade` del Portal, `d2abe54`; `docs/records/pedido-voces-2026-12-06.md`): 93 audios = 31 trozos × es, gl y en. **Preparado, sin lanzar por orden de la persona**: listas `t7.tsv`, `gl7.tsv`, `en7.tsv` y `cadena-2026-12-07.sh` en `<datos>/proyectos/portal/escucha/tandas/`. Sustituye al pedido del 12-05: `t6`/`gl6`/`en6` (y lo hecho en ellas) ya no valen, sus textos cambiaron. Presupuesto de compactaciones: 1 |
| **Skill nueva (2026-12-06)** | `gvv-portal-content` (`.claude/skills/gvv-portal-content/`): recoge los guiones del Portal (publicados y `pendiente-*`), dice qué es nuevo, cambiado, renumerado o huérfano y con `--write` prepara `t<N>/gl<N>/en<N>.tsv`; no lanza el motor. Probada sobre el Portal real: 2 audios por generar (`inicio/05-participa` es, `models/02-vistazo` gl); el pedido del 12-06 sale al día. Con `--rama claude/monogramas-gvade` (por orden de la persona) da lo mismo. Sin escribir listas ni lanzar nada. Nombre con `gvv-` por orden de la persona (AGENTS.md dice `gvg-`: pendiente de decidir). |
| **Pedido del 12-06: completo en `final/` (2026-12-07)** | 93/93 aprobados de oído (entregas `entrega-2026-12-07` y `-07b` en `<datos>/proyectos/portal/escucha/`, con copia de lo sustituido en `sustituidas-2026-12-07` y `-07b`). Filtros arreglados en `<datos>`: `lote.py` lleva «Steam Deck» en `INGLES`; `lote_gl.py` acepta «un galista»/«un gaso á» y `SEMILLAS_EXTRA`; copias `.bak-2026-12-07`. Numeración confirmada: el Portal nombra por posición contando la cabecera. Cola parada; la Deck, libre. |
| **0.5.0 adelantada (2026-12-06, rama `v/fonemas-0.5.0`)** | P1-P8 y P9 gallego hechos (ver «Hecho» y `docs/plan.md` § Pasos de 0.5.0); base y reglas de en/es hechas y revisadas y primera calibración de notación con audio real (2026-12-11), falta calibrar de oído. Falta: P9b calibrar y P10. |
| **Flujo 0.10.2 y gvsd (2026-12-08)** | Galivelop-workflow v0.10.2 y GVSDealer activado en `claude/gw-0.10.2-gvsd` (PR #25 fusionado en `main` `13804e8` el 2026-12-08 con CI verde, por orden de la persona; revisión sin hallazgos, retro `docs/records/retro-2026-12-08-gw-0.10.2-gvsd.md` aplicada) y fusionado en esta rama. `gvsd.enabled`, skills `gvsd-send`/`gvsd-inbox`; Buzón vacío. Lo propio de actualizar el flujo, en `.claude/gw/gw-update.md` |
| **Envíos con gvsd (2026-12-08)** | Recopilado lo que había que pedir a otros repos (lo viejo para el flujo ya lo recogió su `gw-harvest` hasta `651e3c2`). Enviado: **P-9qprhr** (Portal: copiar los 93 MP3 del pedido del 12-06, numeración `02-vistazo`/`07-avance`, guiones letra a letra, cubre los pedidos viejos de `PEDIDOS-AL-PORTAL.md`), **P-56k88a** (Portal: versión solo en `vistazo` y guiones adelantados), **P-2f68gs** (flujo: `gw-opt-ai` con voz), **P-w9fwez** (flujo: P3 y P4 de la retro del 12-08). Se cierran al comprobar su Entrega (`gvsd close`). Buzón: aceptadas P-pr8qdt (`grun` 0.6), P-b55kqz (marca) y P-gcwtmq (WMF: F3+F4, contestado que hoy es la 0.8.0); detalle en `pending.md`. `fsync` de `_write_bytes`: se arregla aquí |
| **P-pr8qdt `grun` 0.6 (2026-12-08, rama `v/grun-0.6` desde `main`)** | Hecho y revisado (ver «Hecho»; leves en `pending.md`, B7). **Fusionado en `main` (PR #26, `f8debdf`, 2026-12-09), entregado con `gvsd deliver` y respondido en el hilo** |
| **Voces del Portal (2026-12-09)** | **Hecho y entregado:** P-r7h664 y P-3nvy3g, 48 audios en `final/` y `final-mp3/` (es, gl, en), `gvsd deliver --commit 9518bef` y respuesta en el hilo. Copia de lo sustituido: `<datos>/proyectos/portal/escucha/final-antes-2026-12-09/`; informe: `escucha/revision-2026-12-09/INFORME.tsv`. Excepción de velocidad oída por la persona: client-center 01, client-catcher 01 y 03 en gl. Pendiente suelto: el filtro deja pasar uniones gl con WER 22-39 % sin aviso (whisper omite frases que sí están) |
| **P-5ggw3p (cerrado 2026-12-15)** | El Portal la retiró el 2026-12-14: la sustituye P-p7yfm1. Los 2 audios que faltaban ya no hacen falta; `t19`/`gl19`/`en19` no se lanzan |
| **P-r3rscf (2026-12-12, rama `v/marketplace-product`)** | Hechos `LICENSE` (MIT), `galivelop-product.json` e icono `docs/brand/icono.svg`; versión 0.3.0 subida. **Fusionada en `main` (PR #29, `527ed93`, 2026-12-12, CI verde), release `v0.3.0` con `SHA256SUMS` y entregada con `gvsd deliver` (commit 52baac5); la cierra el Marketplace** |
| **P-p7yfm1 (2026-12-15, rama `v/marketplace-product`)** | Hecha y cerrada por el Portal el 2026-12-15 (detalle en «Hecho»). No contestó a la duda de «iconas» (gl `image-generator 03-resumen`): queda como se entregó |
| **P-gsgy85 (2026-12-15)** | Pedido nuevo del Portal: `inicio/05-participa` con la despedida al final, es, gl y en (3 audios; texto en el Portal, `docs/records/pedido-voces-2026-12-15.md`, `f8bf735`). **Sin aceptar ni lanzar: espera la respuesta a Q-31** |
| **Entregas cerradas (2026-12-15)** | P-w9fwez (flujo `v0.11.0`), P-56k88a (reglas en el `AGENTS.md` del Portal; `avance` sin números en su `main`) y P-9qprhr (los 95 MP3 comparados son iguales en el `main` del Portal y en `final-mp3/`), comprobadas y cerradas con `gvsd close`. Suelto: `final-mp3/gl/models/` es un duplicado viejo de `gl/galivelop-models/` |
| **Barridos B7 y B6 (2026-12-15)** | Por orden de la persona, lo que necesita generar voces queda en espera (P-gsgy85 sin aceptar, Q-31) y se sigue con el resto. B7 hecho y revisado en `agent/B7-worker` (`40328d1`: 1 grave, `bench` daba por `ok` una fila cancelada en la espera de memoria, arreglado): fusionado aquí (`0a7dce5`, check completo en verde). B6 hecho en `agent/B6-cli` (`913c28d`, revisado sin hallazgos), fusionado aquí (`f9a11ea`, check completo en verde) |
| **Siguiente paso** | Fusionada en `main` (PR #28, `6fa2b94`, 2026-12-12, CI verde, retro aplicada); P-b55kqz entregada con `gvsd deliver` (faltan tokens/test en F5 y la lista de iconos a image-generator; la cierra image-generator). B7 y B6 cerrados (2026-12-15). **En espera por orden de la persona:** la generación de P-gsgy85 (3 audios, Q-31 abierta). Sin motor ni oídos quedan los demás leves de `pending.md`; para llevar esta rama a `main`, las tres fases y su confirmación. P9b: faltan oídos para plegar avisos (`pending.md`, «P9b, avisos falsos que quedan»). Q-28 hecha (`lectora-es-gl`, gl-ES; sin probar con `qwen-tts`). Solo es-ES, en-US y gl. Presupuesto de compactaciones: 1 |
| **Check** | Verde en la Deck sobre el árbol de `ac67e5d`; CI del PR #19 verde en `08d5db2` |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-15 — P9b, leves de código (9621b84, cb0be52): espeak mata el grupo al vencer, [[[, marcas silábicas en lo oído, minItems de rules, skill gvv-portal-content, prueba de humo con el binario real. Siguen en pending.md: es-r-simple (oído) y acotar ɾ→l a «generar». La persona traerá oídos de 8 fragmentos es (infraestructura, Orienteed, inteligencia, trabajar, artificial, Servicio, recorrido, método) para plegar avisos
2. 2026-12-15 — P-p7yfm1 (2026-12-15): 30 audios del pedido del Portal (10 secciones × es, gl, en, voces lectora-*) aprobados de oído, en final/ y final-mp3/ del proyecto portal (entrega-2026-12-14; lo sustituido, en sustituidas-2026-12-14). Excepciones oídas y aprobadas por la persona: velocidad de workflow 07-avance p3 (s5/s21) y de image-generator 03-resumen p5 (s137, 127 pal/min); cortes que marca el filtro al final de gl voice-generator 06-avance y en la junta 4-5 de gl image-generator 03-resumen (la persona no los oye). «unha» va al motor como «una» (UNHA_GL, lote_gl.py; antes «unga»); lo que ya había en final/ con «unga» no se tocó. Tomas viejas en tandas/gl20-antes-unga/. Pendiente suelto: el filtro deja pasar uniones gl largas con WER alto (gl image-generator 02-vistazo, 37,6 %) sin aviso
3. 2026-12-11 — 2026-12-11: Q-28 (voz lectora-es-gl, gl-ES) y P-b55kqz (docs/marca.md, monograma y Palette:) hechas en v/fonemas-0.5.0; P-5ggw3p preguntada al Portal; P9b calibrado con 4 puntos oídos. P9b: P1-P9 y plegado de notación en/es
4. 2026-12-11 — 0.5.0 P1-P8 (2026-12-06 a 12-10): tabla de pasos, reglas gl, comparación e informe, notas de oído, Cotovía, guiones guardados (117 trozos por idioma) y reconocedor (0,40 s por segundo de audio, pico 2,2 GB); notas en docs/investigacion/2026-12-10-*-deck.md. P9 gallego y base y reglas en/es revisadas (2026-12-11)
5. 2026-12-09 — P-pr8qdt: grun vendorizado desde runtime 0.6 (bb11404), servidor registrado en grun, GVOICE_STATE_HOME retirado; revisión (1 medio arreglado, 4 leves) y retro aplicadas (712e54b, B7)

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
