<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `v/fonemas-0.5.0` (lleva `main` y `v/grun-0.6` desde el 2026-12-10) |
| **Fase / tarea** | **0.3.0** (`docs/plan.md` § Versiones): D19 vía 1, capa 1 (clonado desde referencia peninsular) + B1 (barrido de leves de `gvoice/effects.py`). Investigación de partida: `docs/investigacion/2026-11-17-motores-via1-deck.md` |
| **Último punto estable** | 0.2.0 publicada: PR #7 fusionado con CI de GitHub en verde (vuelve a funcionar), `v0.1.0` y `v0.2.0` con su release. Retro: `docs/records/retro-2026-11-17-v0-2-0.md`. Conectores MCP Claude Docs y easel desactivados por la persona. **Limpieza 2026-11-21:** borrados de `~/.local/share/galivelop-voice` Chatterbox (modelos, venv, compilación), StyleTTS2-Celtia y aHoTTS; quedan Qwen, whisper, `verif`, Matcha-Celtia y Nós (35→12 GiB) |
| **Tarea en curso (2026-12-06)** | Pedido del Portal del 2026-12-06 (rama `claude/monogramas-gvade` del Portal, `d2abe54`; `docs/records/pedido-voces-2026-12-06.md`): 93 audios = 31 trozos × es, gl y en. **Preparado, sin lanzar por orden de la persona**: listas `t7.tsv`, `gl7.tsv`, `en7.tsv` y `cadena-2026-12-07.sh` en `<datos>/proyectos/portal/escucha/tandas/`. Sustituye al pedido del 12-05: `t6`/`gl6`/`en6` (y lo hecho en ellas) ya no valen, sus textos cambiaron. Presupuesto de compactaciones: 1 |
| **Skill nueva (2026-12-06)** | `gvv-portal-content` (`.claude/skills/gvv-portal-content/`): recoge los guiones del Portal (publicados y `pendiente-*`), dice qué es nuevo, cambiado, renumerado o huérfano y con `--write` prepara `t<N>/gl<N>/en<N>.tsv`; no lanza el motor. Probada sobre el Portal real: 2 audios por generar (`inicio/05-participa` es, `models/02-vistazo` gl); el pedido del 12-06 sale al día. Con `--rama claude/monogramas-gvade` (por orden de la persona) da lo mismo. Sin escribir listas ni lanzar nada. Nombre con `gvv-` por orden de la persona (AGENTS.md dice `gvg-`: pendiente de decidir). |
| **Pedido del 12-06: completo en `final/` (2026-12-07)** | 93/93 aprobados de oído (entregas `entrega-2026-12-07` y `-07b` en `<datos>/proyectos/portal/escucha/`, con copia de lo sustituido en `sustituidas-2026-12-07` y `-07b`). Filtros arreglados en `<datos>`: `lote.py` lleva «Steam Deck» en `INGLES`; `lote_gl.py` acepta «un galista»/«un gaso á» y `SEMILLAS_EXTRA`; copias `.bak-2026-12-07`. Numeración confirmada: el Portal nombra por posición contando la cabecera. Cola parada; la Deck, libre. |
| **0.5.0 adelantada (2026-12-06, rama `v/fonemas-0.5.0` desde la del Portal)** | Hecho: P1 (tabla de pasos P1-P10 en `docs/plan.md` § Pasos de 0.5.0; investigación traída a esta rama), P2 (`gvoice/schemas/phonetics.schema.json`, `gvoice/phonetics/gl.json` con 12 reglas del gallego, `tests/test_phonetics.py`) P7 núcleo (`gvoice/phoneme_audit.py`: `audit_chunk`, `Finding`), P8 (`gvoice/ear_notes.py`) y P3 (`gvoice/phonetics.py`: `load_rules(idioma, strict)`, `expected`, `same`; errores `phonetics.*` es/en; 2026-12-06). P4 Cotovía (`gvoice/cotovia.py`, 2026-12-10; instalado en `<datos>/engine/cotovia`; nota `docs/investigacion/2026-12-10-cotovia-deck.md`). P5 (`gvoice/script_store.py`, 2026-12-10, fusionado en `1fd7931`; 117 trozos por idioma en `<datos>/projects/portal/scripts.json`). P6 reconocedor (`gvoice/recognizer.py`, `verif/phonemes.py`, 2026-12-10, `ffc3976`; 0,40 s de cómputo por segundo de audio, pico 2,2 GB; nota `docs/investigacion/2026-12-10-reconocedor-deck.md`). P7 informe (`gvoice/audit_report.py`, 2026-12-10, revisado). Falta: P9-P10. Check completo en verde en la Deck el 2026-12-10. |
| **Flujo 0.10.2 y gvsd (2026-12-08)** | Galivelop-workflow v0.10.2 y GVSDealer activado en `claude/gw-0.10.2-gvsd` (PR #25 fusionado en `main` `13804e8` el 2026-12-08 con CI verde, por orden de la persona; revisión sin hallazgos, retro `docs/records/retro-2026-12-08-gw-0.10.2-gvsd.md` aplicada) y fusionado en esta rama. `gvsd.enabled`, skills `gvsd-send`/`gvsd-inbox`; Buzón vacío. Lo propio de actualizar el flujo, en `.claude/gw/gw-update.md` |
| **Envíos con gvsd (2026-12-08)** | Recopilado lo que había que pedir a otros repos (lo viejo para el flujo ya lo recogió su `gw-harvest` hasta `651e3c2`). Enviado: **P-9qprhr** (Portal: copiar los 93 MP3 del pedido del 12-06, numeración `02-vistazo`/`07-avance`, guiones letra a letra, cubre los pedidos viejos de `PEDIDOS-AL-PORTAL.md`), **P-56k88a** (Portal: versión solo en `vistazo` y guiones adelantados), **P-2f68gs** (flujo: `gw-opt-ai` con voz), **P-w9fwez** (flujo: P3 y P4 de la retro del 12-08). Se cierran al comprobar su Entrega (`gvsd close`). Buzón: aceptadas P-pr8qdt (`grun` 0.6), P-b55kqz (marca) y P-gcwtmq (WMF: F3+F4, contestado que hoy es la 0.8.0); detalle en `pending.md`. `fsync` de `_write_bytes`: se arregla aquí |
| **P-pr8qdt `grun` 0.6 (2026-12-08, rama `v/grun-0.6` desde `main`)** | Hecho y revisado (ver «Hecho»; leves en `pending.md`, B7). **Fusionado en `main` (PR #26, `f8debdf`, 2026-12-09), entregado con `gvsd deliver` y respondido en el hilo** |
| **Voces del Portal (2026-12-09)** | **Hecho y entregado:** P-r7h664 y P-3nvy3g, 48 audios en `final/` y `final-mp3/` (es, gl, en), `gvsd deliver --commit 9518bef` y respuesta en el hilo. Copia de lo sustituido: `<datos>/proyectos/portal/escucha/final-antes-2026-12-09/`; informe: `escucha/revision-2026-12-09/INFORME.tsv`. Excepción de velocidad oída por la persona: client-center 01, client-catcher 01 y 03 en gl. Pendiente suelto: el filtro deja pasar uniones gl con WER 22-39 % sin aviso (whisper omite frases que sí están) |
| **Siguiente paso** | 2026-12-10: P7 de 0.5.0 hecho y revisado (leves en `pending.md`). **P-nrc5aa (24 audios): listas `t14`, `gl18`, `en14` y `cadena-2026-12-10.sh` preparadas en `<datos>/proyectos/portal/escucha/tandas/`; **24/24 aprobados de oído el 2026-12-11**, en `<datos>/proyectos/portal/final-mp3/` (lo sustituido, en `escucha/sustituidas-2026-12-11/`); entregada con `gvsd deliver`, la cierra el Portal. **P9 gallego hecho (2026-12-11, `83548aa`)**: `gvoice audit portal gl`, `gvoice ear add`, skill `gvg-audit-voice`; primer informe real (`inicio/01-cabecera`): la persona oyó el audio bien, avisos anotados y /ɾ/→/r/ aceptado (2026-12-11). **P9b a medias (2026-12-11, `a1b3504`)**: base en/es hecha; faltan `en.json`/`es.json` desde fuentes, revisar el bloque y calibrar con audio real (antes, `--guardar-guiones` para tener fonemas en/es). Después: Q-28 (= a: registrar `lectora-es` también como voz `gl-ES`), P-b55kqz cuando se quiera. F4 tendrá que servir el detalle con `orders.detail`. Solo es-ES, en-US y gl. Presupuesto de compactaciones: 1 |
| **Check** | Verde en la Deck sobre el árbol de `ac67e5d`; CI del PR #19 verde en `08d5db2` |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-09 — P-pr8qdt: grun vendorizado desde runtime 0.6 (bb11404), servidor registrado en grun, GVOICE_STATE_HOME retirado; revisión (1 medio arreglado, 4 leves) y retro aplicadas (712e54b, B7)
2. 2026-12-08 — Flujo a Galivelop-workflow v0.10.2 y GVSDealer activado: PR #25 fusionado en `main` (`13804e8`) y en `v/fonemas-0.5.0`.
3. 2026-12-07 — Repesca gl del pedido del 12-06 aprobada de oído: galivelop-artifacts/03-resumen, galivelop-worlds/05-tecnica e inicio/02-proyectos en final/. Pedido del Portal del 12-06 completo.
4. 2026-12-07 — Pedido del Portal del 12-06: 92 audios aprobados de oído y en final/ (es 31, gl 28, en 31, más inicio/05-participa es y models/02-vistazo gl); 30 sustituidos, copia en escucha/sustituidas-2026-12-07/.
5. 2026-12-05 — B5 (leves de voces por huella, `worker.py` y la cola) y su retro, fusionados en `main` (PR #19).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
