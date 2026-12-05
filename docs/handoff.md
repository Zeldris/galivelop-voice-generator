<!-- galivelop-workflow v0.8.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/via1-clonado` (desde `main` en `17b4255`, 2026-11-17; `origin/main` fusionado en `aeca90d`, flujo v0.8.2 y F5.9, el 2026-11-24) |
| **Fase / tarea** | **0.3.0** (`docs/plan.md` § Versiones): D19 vía 1, capa 1 (clonado desde referencia peninsular) + B1 (barrido de leves de `gvoice/effects.py`). Investigación de partida: `docs/investigacion/2026-11-17-motores-via1-deck.md` |
| **Último punto estable** | 0.2.0 publicada: PR #7 fusionado con CI de GitHub en verde (vuelve a funcionar), `v0.1.0` y `v0.2.0` con su release. Retro: `docs/records/retro-2026-11-17-v0-2-0.md`. Conectores MCP Claude Docs y easel desactivados por la persona. **Limpieza 2026-11-21:** borrados de `~/.local/share/galivelop-voice` Chatterbox (modelos, venv, compilación), StyleTTS2-Celtia y aHoTTS; quedan Qwen, whisper, `verif`, Matcha-Celtia y Nós (35→12 GiB) |
| **Tarea en curso (2026-12-05)** | **Cerrada: guiones nuevos del Portal (pedido 2026-12-04), 54/54 aprobados de oído**, en `<datos>/proyectos/portal/final/` y `final-mp3/`; textos que cambian en `escucha/entrega-2026-12-05/TEXTOS-CORREGIDOS.md`; nota en `PEDIDOS-AL-PORTAL.md`. Adelanto (runtime, artifacts) en `escucha/adelanto/`, sin gl Artifacts 03. Colas paradas. Pendiente en `pending.md`: «unha» suena «unga», diccionario de pronunciación y repaso es/gl del Portal. Presupuesto de compactaciones: 1 |
| **Siguiente paso** | **En curso (Q-5):** flujo 0.10.1 de `origin/main` traído antes de la fusión (la guarda 0.8.2 bloqueaba al subagente; permiso de la persona, 2026-12-05); la fusión sigue en el worktree `.claude/worktrees/agent-a56b57a41dd399749` (rama `agent/Q5-merge-main`). La persona: seguir con las recomendaciones sin preguntar; `main` aún necesita su confirmación. Presupuesto de compactaciones: 2. Tarea propia (Q-5 = a): portar C2/C3 sobre la cola de R3 y traer `origin/main`; después 0.3.0 a `main` y el barrido de leves de voces por huella. C4-C7 en otro PR; C8 falta probarlo con el `.spk` real de `lectora-es`. De la persona: pasar `final-mp3/` y `TEXTOS-CORREGIDOS.md` al Portal |
| **Check** | **CI verde en `40d0155`** (2026-12-05). Revisión de bloque cerrada (`Findings: 8` y `Findings: 3`). En la Deck, solo fallan los dos tests que ya fallan en `main` (`test_install…no_compiler_and_no_flatpak`, `test_peaks…is_fast`) |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-05 — Cierre de bloque de 0.3.0: revisión (1 grave y 7 medios arreglados), CI de la rama en verde y retro aplicada.
2. 2026-12-05 — Audio del Portal: guiones nuevos del pedido, 54/54 aprobados de oído.
3. C8 (`5340d80`) — huella sola con `voice import-print`.
4. C3 (`8998492`) — `say` y `split` en las frases, con `wavjoin`.
5. C1-C2 (`2403b91`, `403f044`) — voz con clip, `voice clone` e interfaz con voces sin ficha.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
