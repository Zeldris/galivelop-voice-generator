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
| **P-pr8qdt `grun` 0.6 (2026-12-08, rama `v/grun-0.6` desde `main`)** | Hecho y revisado (ver «Hecho»; leves en `pending.md`, B7). Falta: PR a `main`, fusión con confirmación y `gvsd deliver` |
| **Voces del Portal (2026-12-09)** | P-r7h664 y P-3nvy3g aceptadas. **48 de 48 audios revisados por la persona y copiados a `final/` (es, gl, en) con MP3 rehechos (`mp3.sh`)** el 2026-12-09; los 24 que ya estaban se guardaron antes en `<datos>/proyectos/portal/escucha/final-antes-2026-12-09/`. Informe del filtro en `escucha/revision-2026-12-09/INFORME.tsv`. Excepción de velocidad oída por la persona: client-center 01, client-catcher 01 y 03 en gl. Dudas del filtro apuntadas: 3 uniones gl con WER 22-39 % (whisper omite frases; la persona oyó que se dicen todas): el filtro no debería dejarlas pasar sin aviso. **Entregados con `gvsd deliver --commit 9518bef` (P-r7h664 y P-3nvy3g) y respondido en el hilo de P-r7h664 (2026-12-09)**; el Buzón ya solo tiene P-pr8qdt, P-b55kqz y P-gcwtmq. Pendiente suelto: el filtro deja pasar uniones gl con WER 22-39 % sin aviso |
| **Siguiente paso** | Por la mañana: ver `cadena-2026-12-09.log`, filtro y escucha de los 48 audios de P-r7h664 y P-3nvy3g. P-pr8qdt: `reviewed.sh`, PR de `v/grun-0.6` a `main`, fusión con confirmación de la persona y CI verde, `gvsd deliver P-pr8qdt --commit <sha>`; después P-b55kqz |
| **Check** | Verde en la Deck en `v/grun-0.6` (2026-12-08; recuento en la fila de P-pr8qdt); CI de `05a6f1c` y `dc268c6` verde |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-09 — P-pr8qdt: grun vendorizado desde runtime 0.6 (bb11404), servidor registrado en grun, GVOICE_STATE_HOME retirado; revisión (1 medio arreglado, 4 leves) y retro aplicadas (712e54b, B7)
2. 2026-12-08 — Flujo a Galivelop-workflow v0.10.2 y GVSDealer activado (Buzón vacío).
3. 2026-12-05 — 0.3.0 (primera parte) fusionada en `main` (PR #18).
4. 2026-12-05 — Q-15: `main` fusionado en la rama y 0.3.0 portado sobre la cola de R3 (`e339b4a`).
5. 2026-12-05 — Cierre de bloque de 0.3.0: revisión (1 grave y 7 medios arreglados), CI de la rama en verde y retro aplicada.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
