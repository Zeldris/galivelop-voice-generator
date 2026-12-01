# Retro de B3 (rama `v/b3-leves-worker`, 2026-12-01)

**Estado:** aprobada y aplicada (2026-12-01, por recomendación): P1 aprobada para la tarea B4 (la persona elige los leves al empezarla), P2 aplicada.

Alcance: 1 commit de trabajo (`810a3d8`, barrido de leves de R3 en `worker.py`) sobre `main` `b2c9e76`. Revisión
trivial en la sesión (15 líneas de código), sin hallazgos; CI de `810a3d8` en verde.

## Medida de gasto (`gw-opt-tokens`)

39 llamadas, contexto medio 113k; el 73 % es arranque fijo (~82k por llamada: sistema, herramientas, MCP) y lo del
proyecto el 27 %. Sin resultados grandes (el mayor, 1,4k tokens) ni archivos releídos más de 6 veces (`plan.md`,
`pending.md`). Ninguna propuesta de ahorro nueva: el arranque fijo solo baja desconectando MCP o conectores sin uso
(`/context`), decisión de la persona.

## Candidatos

- **P1 (proyecto): barrido B4 en `cli.py`.** Es el script con más leves abiertos en `docs/records/pending.md` (4 menciones);
  lo siguen `gvoice/effects.py` (3) y los tests de `test_changelog.py` (2). Una tarea que los limpie, para la próxima
  versión no empezada; la persona elige qué leves entran. Hecha cuando nombre el script y cada leve que cierra.
- **P2 (proyecto): CI y cuota.** La nota de la bitácora dice «revisar la cuota antes del próximo PR a `main`»: el CI de
  `810a3d8` arrancó y pasó, así que se retira de la bitácora.
- **Sin cambios** en navegación, comprobaciones, `REVIEW.md`, `AGENTS.md` ni skills: no hubo fallos ni desviaciones
  (`task.py deviations` vacío).

## For Galivelop-workflow

Nada.
