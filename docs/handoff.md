<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/gw-0.10.2-gvsd`, desde `main` (`651e3c2`). El trabajo de 0.5.0 sigue en `v/fonemas-0.5.0`, con su propia bitácora |
| **Fase / tarea** | Flujo a Galivelop-workflow v0.10.2 + GVSDealer, camino a `main` por PR. 0.3.0 y 0.5.0 siguen en `v/fonemas-0.5.0` (su bitácora manda) |
| **Último punto estable** | 0.2.0 publicada: PR #7 fusionado con CI de GitHub en verde (vuelve a funcionar), `v0.1.0` y `v0.2.0` con su release. Retro: `docs/records/retro-2026-11-17-v0-2-0.md`. Conectores MCP Claude Docs y easel desactivados por la persona. **Limpieza 2026-11-21:** borrados de `~/.local/share/galivelop-voice` Chatterbox (modelos, venv, compilación), StyleTTS2-Celtia y aHoTTS; quedan Qwen, whisper, `verif`, Matcha-Celtia y Nós (35→12 GiB) |
| **Tarea en curso (2026-12-08)** | Flujo Galivelop-workflow a v0.10.2 y GVSDealer activado (`gvsd.enabled` en `.claude/gw.json`; skills `gvsd-send` y `gvsd-inbox` instaladas con `gvsd.py skills-install`; Buzón de `zeldris/galivelop-voice-generator` leído en local con `gvsd inbox --json`: vacío). `core.hooksPath` pasado a la ruta relativa `.githooks`; en `.claude/settings.json` se quitó el gancho `review-before-main` antiguo, que el nuevo (`^mcp__.*github.*__|^Bash$`) ya incluye |
| **P-pr8qdt `grun` 0.6 (2026-12-08, rama `v/grun-0.6` desde `main`)** | Copia de `grun` desde runtime `bb11404` (0.6; `grun/VENDOR.json`, huella fijada en `tests/test_grun_vendor.py`). Arreglado: `_WorkerQueue.recover_orphans` y `queue.recover_orphans` devuelven `{id: estado}` como espera el worker de 0.6. `gvoice/server.py` `serve` se registra como `server` de `gvoice` con su puerto (`grun.registry.registered`; test `tests/test_ui.py` `Registry`). Desalojo de Ollama: ya es el de grun (D-7), nada propio que retirar. Alias `GVOICE_STATE_HOME` retirado de `gvoice/paths.py` (Q-25 = a). Revisión hecha (1 medio arreglado: texto de `worker.lock_failed`; 4 leves en `pending.md`). Retro `docs/records/retro-2026-12-08-grun-0-6.md` aprobada y aplicada (P1-P3 en `712e54b`: tests de códigos de grun traducidos y de nada tras la guarda `__main__`, `scripts/revendor-grun.sh`; P4 = B7). Falta: marca de revisión, PR, fusión con confirmación y `gvsd deliver`. Check completo en verde (ver commit) |
| **Siguiente paso** | P-pr8qdt: `reviewed.sh`, PR de `v/grun-0.6` a `main`, fusión con confirmación de la persona y CI verde, `gvsd deliver P-pr8qdt --commit <sha>`; después P-b55kqz |
| **Check** | Verde en la Deck en `v/grun-0.6` (2026-12-08; recuento en la fila de P-pr8qdt); CI de `05a6f1c` y `dc268c6` verde |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-08 — Flujo a Galivelop-workflow v0.10.2 y GVSDealer activado (Buzón vacío).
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
