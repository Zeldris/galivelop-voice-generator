<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/via1-clonado` (desde `main` en `17b4255`, 2026-11-17; `origin/main` fusionado en `aeca90d`, flujo v0.8.2 y F5.9, el 2026-11-24) |
| **Fase / tarea** | **0.3.0** (`docs/plan.md` § Versiones): D19 vía 1, capa 1 (clonado desde referencia peninsular) + B1 (barrido de leves de `gvoice/effects.py`). Investigación de partida: `docs/investigacion/2026-11-17-motores-via1-deck.md` |
| **Último punto estable** | 0.2.0 publicada: PR #7 fusionado con CI de GitHub en verde (vuelve a funcionar), `v0.1.0` y `v0.2.0` con su release. Retro: `docs/records/retro-2026-11-17-v0-2-0.md`. Conectores MCP Claude Docs y easel desactivados por la persona. **Limpieza 2026-11-21:** borrados de `~/.local/share/galivelop-voice` Chatterbox (modelos, venv, compilación), StyleTTS2-Celtia y aHoTTS; quedan Qwen, whisper, `verif`, Matcha-Celtia y Nós (35→12 GiB) |
| **Tarea en curso (2026-12-05)** | **Cerrada: Q-15**, `origin/main` (`fc46ba9`) fusionado y 0.3.0 (C1-C3, C8, B1, B2) portado sobre la cola de R3; revisión de la fusión con `Findings: 2`. Conviven las voces `sample` (de `main`) y `clip` (de la rama). La persona (2026-12-05): seguir con las recomendaciones sin preguntar (Q-16 a Q-19); `main` aún necesita su confirmación. El audio del Portal (54/54) quedó cerrado antes. Presupuesto de compactaciones: 2 |
| **Siguiente paso** | Llevar 0.3.0 a `main`: **fase 1 hecha** (2026-12-05, `Findings: 0` sobre lo posterior a `9ff8c99`); **fase 2 decidida y aplicada** (`docs/records/retro-2026-12-05-0-3-0-a-main.md`); cierre: check en verde en la Deck (981 tests, 11 saltados) sobre `f809d14`, marca de revisión y pull request a `main`; falta el CI en verde y la confirmación de la persona para fusionar. Después, el barrido B5. C4-C7 en otro PR; unificar `sample` y `clip` es tarea aparte (`pending.md`); C8 falta probarlo con el `.spk` real de `lectora-es`. Carpeta principal al día y worktree de la fusión borrado. De la persona: pasar `final-mp3/` y `TEXTOS-CORREGIDOS.md` al Portal |
| **Check** | Verde en la Deck sobre la fusión (969 tests, 5 saltados); lo vuelve a correr entero el `pre-push`. Mirar el CI de la rama tras la subida |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-05 — Q-15: `main` fusionado en la rama y 0.3.0 portado sobre la cola de R3 (`e339b4a`).
2. 2026-12-05 — Cierre de bloque de 0.3.0: revisión (1 grave y 7 medios arreglados), CI de la rama en verde y retro aplicada.
3. 2026-12-05 — Audio del Portal: guiones nuevos del pedido, 54/54 aprobados de oído.
4. C8 (`5340d80`) — huella sola con `voice import-print`.
5. C3 (`8998492`) — `say` y `split` en las frases, con `wavjoin`.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
