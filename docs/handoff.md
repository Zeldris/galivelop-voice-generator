<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/portal-2026-12-05`, desde `main` (`651e3c2`) |
| **Fase / tarea** | **0.3.0** (`docs/plan.md` § Versiones): D19 vía 1, capa 1 (clonado desde referencia peninsular) + B1 (barrido de leves de `gvoice/effects.py`). Investigación de partida: `docs/investigacion/2026-11-17-motores-via1-deck.md` |
| **Último punto estable** | 0.2.0 publicada: PR #7 fusionado con CI de GitHub en verde (vuelve a funcionar), `v0.1.0` y `v0.2.0` con su release. Retro: `docs/records/retro-2026-11-17-v0-2-0.md`. Conectores MCP Claude Docs y easel desactivados por la persona. **Limpieza 2026-11-21:** borrados de `~/.local/share/galivelop-voice` Chatterbox (modelos, venv, compilación), StyleTTS2-Celtia y aHoTTS; quedan Qwen, whisper, `verif`, Matcha-Celtia y Nós (35→12 GiB) |
| **Tarea en curso (2026-12-06)** | Pedido del Portal del 2026-12-06 (rama `claude/monogramas-gvade` del Portal, `d2abe54`; `docs/records/pedido-voces-2026-12-06.md`): 93 audios = 31 trozos × es, gl y en. **Preparado, sin lanzar por orden de la persona**: listas `t7.tsv`, `gl7.tsv`, `en7.tsv` y `cadena-2026-12-07.sh` en `<datos>/proyectos/portal/escucha/tandas/`. Sustituye al pedido del 12-05: `t6`/`gl6`/`en6` (y lo hecho en ellas) ya no valen, sus textos cambiaron. Presupuesto de compactaciones: 1 |
| **Skill nueva (2026-12-06)** | `gvv-portal-content` (`.claude/skills/gvv-portal-content/`): recoge los guiones del Portal (publicados y `pendiente-*`), dice qué es nuevo, cambiado, renumerado o huérfano y con `--write` prepara `t<N>/gl<N>/en<N>.tsv`; no lanza el motor. Probada sobre el Portal real: 2 audios por generar (`inicio/05-participa` es, `models/02-vistazo` gl); el pedido del 12-06 sale al día. Con `--rama claude/monogramas-gvade` (por orden de la persona) da lo mismo. Sin escribir listas ni lanzar nada. Nombre con `gvv-` por orden de la persona (AGENTS.md dice `gvg-`: pendiente de decidir). |
| **Cola en marcha (relanzada 2026-12-06 14:15; estimación ~7 h)** | La persona la paró una vez y la relanzó. Estimación con los tiempos de las tandas del 12-05: ~7,3 h (es 2,9 h, gl 3 h, en 1,4 h). `gvv-portal-content` ya distingue «en-lista» (texto en una lista, sin audio) de «al día»: 95 audios sin generar.  Orden de la persona: generar lo que falta. `cadena-2026-12-06b.sh` (en `<datos>/proyectos/portal/escucha/tandas/`, reanudable, log `cadena-2026-12-06b.log`): t8 (`inicio/05-participa` es) y gl8 (`models/02-vistazo` gl), luego el pedido del 12-06: t7, gl7, en7 (93 audios). en8 vacía. Nada va a `final/`. `inicio/06-productos` es sale «sin-comprobar» en la skill (sin commit del Portal anterior a su WAV): no se regenera. Plan 0.5.0 anotado en `plan.md` y `pending.md`: regenerar todo el audio con los guiones copiados y pasados a fonemas, y actualizar `gvv-portal-content`. |
| **0.5.0 adelantada (2026-12-06, rama `v/fonemas-0.5.0` desde la del Portal)** | Hecho: P1 (tabla de pasos P1-P10 en `docs/plan.md` § Pasos de 0.5.0; falta traer la investigación de `claude/audit-fonetica` a esta rama), P2 (`gvoice/schemas/phonetics.schema.json`, `gvoice/phonetics/gl.json` con 12 reglas del gallego, `tests/test_phonetics.py`) y P3 (`gvoice/phonetics.py`: `load_rules(idioma, strict)`, `expected`, `same`; errores `phonetics.*` es/en; 2026-12-06). Falta: P4 Cotovía y P6 reconocedor (estos dos esperan a la Deck libre), P5 guiones a fonemas y `gvv-portal-content`, P7-P10. Check: tests relacionados en verde; la batería completa estaba corriendo al hacer el commit (mirar su resultado). |
| **Siguiente paso** | Presentar (la cadena ya está lanzada, ver «Cola en marcha») t7/gl7/en7 con su informe del filtro. Arreglos ya hechos (en `<datos>`, fuera del repo; copias `.bak-2026-12-06`): `lote_gl.py` acepta las grafías del ASR gallego («Galibelob igue», «un galiña»; probado sin generar sobre las 20 semillas de `inicio/02-proyectos` p4 de gl6: WER 0-0,10) y `lote.py` lleva las pronunciaciones nuevas de las notas del pedido (**sin probar de oído**). Dudas: `toveriai`, `image-generator` y `workflow` se numeraron por su posición (`02-vistazo`, `07-avance`), el pedido las llama `01-vistazo`/`06-avance`: confirmar con el Portal el nombre del fichero; `nisqa_eval.py` fallaba en las tomas de gl6 p4 («sin NISQA»). Después, C4-C7 en otro PR y la release 0.3.0 |
| **Check** | Verde en la Deck sobre el árbol de `ac67e5d`; CI del PR #19 verde en `08d5db2` |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-05 — B5 (leves de voces por huella, `worker.py` y la cola) y su retro, fusionados en `main` (PR #19).
2. 2026-12-05 — 0.3.0 (primera parte) fusionada en `main` (PR #18).
3. 2026-12-05 — Q-15: `main` fusionado en la rama y 0.3.0 portado sobre la cola de R3 (`e339b4a`).
4. 2026-12-05 — Cierre de bloque de 0.3.0: revisión (1 grave y 7 medios arreglados), CI de la rama en verde y retro aplicada.
5. 2026-12-05 — Audio del Portal: guiones nuevos del pedido, 54/54 aprobados de oído.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
