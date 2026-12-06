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
| **Tarea en curso (2026-12-06)** | Pedido del Portal del 2026-12-05 (12 audios; los 12 textos son nuevos). Listas `t6.tsv`, `gl6.tsv`, `en6.tsv` y `cadena-2026-12-06.sh` en `<datos>/proyectos/portal/escucha/tandas/`. **Parada por la persona el 2026-12-06 a las 02:05.** Hecho: es (`t6`) 4/4 pasan el filtro (semillas en `t6/elegidas.tsv`), sin escuchar aún; gl (`gl6`) Terminal 02, 05 y 06 pasan, `inicio/02-proyectos` p1-p3 pasan y **p4 no pasa con ninguna de 20 semillas**; en (`en6`) sin empezar. Presupuesto de compactaciones: 1 |
| **Siguiente paso** | Antes de relanzar, arreglar el filtro de gl6 p4 («Galivelop IG é un servizo… Galivelop Terminal pon unha liña…»): el ASR gallego oye «Galibelob Igue» y «un galiña», y cuenta como error «Galivelóp i ge» → «Galibelob Igue» (y quita un «Galibelop»): WER 13-19 % en todas, por el nombre y el «unha» → «unga» ya conocido; mirar `lote_gl.py` (`REF`/equivalencias) para que acepte esas grafías del nombre. Además, `nisqa_eval.py` falla en esas tomas («sin NISQA»). Luego relanzar `cadena-2026-12-06.sh` (salta lo hecho), presentar a la persona t6/gl6/en6 con su informe del filtro. Después, C4-C7 en otro PR y la release 0.3.0 |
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
