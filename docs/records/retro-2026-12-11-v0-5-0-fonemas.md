# Retro 2026-12-11 — rama `v/fonemas-0.5.0` antes de `main`

**Estado:** aprobada y aplicada (P1, P2, P4: decididas por la persona el 2026-12-11 siguiendo las recomendaciones); P3 decidida: se deja en B7 sin tarea nueva.

Sesión corta (41 llamadas, contexto medio 64k, techo 86k, sin compactar): Q-28, P-5ggw3p (pregunta al Portal) y
P-b55kqz (hoja de marca). La revisión de fase 1 sobre lo posterior a `0e45fcf` (`phoneme_audit.py`, ~50 líneas) no
dio hallazgos graves; el leve (`ɾ→l` aceptado en todo el castellano por un solo caso oído) va a `pending.md`.

## Proyecto

- **P1 Navegación (opt-tokens):** averiguar qué hacía Q-28 costó ~100k arrastrados (`sed` sobre `pending.md` y
  `questions.md`, `grep -r lectora-es`). Propuesta: en `.claude/gw/gw-opt-tokens.md`, «una pregunta se lee con
  `grep -n -A8 '^## Q-28' docs/questions.md`; una voz del portal, con `ls <datos>/proyectos/portal/voz/<voz>`».
  Riesgo: ninguno.
- **P2 Otros repos:** se leyó la entrega de image-generator con `curl` y `ls` en la sesión principal (2,4k, 35k
  arrastrados), lo que el gancho avisó. Propuesta: la nota de P-b55kqz en `pending.md` ya lo tiene resuelto; la
  próxima vez, subagente `haiku` que devuelva el resumen. Riesgo: ninguno. Sin cambio de archivo.
- **P3 Barrido:** el único script con 2 o más leves abiertos es `gvoice/worker.py`, ya recogido como **B7**
  (`pending.md` l.18); sin tarea nueva. El id no sale de `handoff.py next-id` (sin `plan` en `gw.json`).
- **P4 Bitácora:** la celda «Siguiente paso» pasa de 800 caracteres (1024). Mover lo hecho a «Hecho» con
  `handoff.py done`. Riesgo: ninguno.

## For Galivelop-workflow

- **W1:** `push.sh` tardó más de 120 s por el check previo y se fue a segundo plano; el hook de parada pide mirar el
  CI aunque el siguiente paso sea esperar. Sin cambio propuesto, solo apuntado.
