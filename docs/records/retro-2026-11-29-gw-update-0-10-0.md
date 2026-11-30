# Retro: actualización del flujo a v0.10.0 (`gw-update`)

**Estado:** aprobada y aplicada (P1, P2); P3, P4 y P5 aprobadas y apuntadas para el flujo, bajo «Para Galivelop-workflow».

Sesión de 37 llamadas, sin compactaciones; el 76 % del gasto es el arranque fijo (~84k por llamada), que ni el proyecto
ni `/clear` reducen. El CI de `707cbd3` salió en verde. No hay barrido de leves que proponer: la actualización no cierra
un bloque y `pending.md` no cambia.

## Proyecto

- **P1 (aplicada, `gw-opt-tokens.md`):** nota de coste de `gw-update`: el clon del flujo ya está en
  `/home/user/zeldris/galivelop-workflow` tras `add_repo` (no se repite la llamada, 37k arrastrados) y las marcas de
  versión se leen con un solo `grep -rn`, no con `head -1` por archivo (~50k).
- **P2 (aplicada, en `pending.md`):** la actualización va en una rama desde `origin/main`, no desde la rama de trabajo, cuando esta va
  por detrás de `main` con conflictos. Aquí el merge de `claude/0.4.0` con `main` (R3/`grun`) choca en `queue.py`,
  `worker.py`, `orders.py` y `engine_qwentts.py`, y se aparcó como tarea aparte. Propuesta: apuntarlo en `docs/handoff.md`
  como tarea propia, con su id (`handoff.py next-id`), y que la resuelva una sesión con la persona delante.
  Riesgo: ninguno; si no se apunta, se redescubre al abrir `main`.

## Para Galivelop-workflow

- **P3 (aprobada), `gw-update` paso 3:** el subagente que lee `AGENTS.md.gw-new` contra `AGENTS.md` tuvo que
  normalizar el reflujo de líneas para ver el único cambio real (un bullet partido); el diff crudo eran ~60 líneas
  de ruido. Propuesta: que `apply.py` compare reflujando ambos lados, o que `--dry-run --summary` diga «sin cambio de
  contenido» cuando solo cambian saltos de línea y marca. Ahorra la lectura de ~200 líneas por proyecto y por
  actualización. Riesgo: un reflujo que oculte un cambio real; contrapeso: no se escribe nada, solo se informa.
- **P4 (aprobada), `gw-update` paso 4:** `git checkout -b <rama> origin/main` falla si el ledger de métricas está
  modificado (lo deja el gancho `Stop`), y hubo que hacer `stash` y `pop`. Propuesta: que la skill lo diga («con el ledger
  modificado, `git stash` antes del checkout») o que `merge-main.py` ofrezca `--branch <nombre>`. Riesgo: ninguno.
- **P5 (aprobada), skill `gw-update` paso 1:** en la nube el clon público del flujo se obtiene con `add_repo` y queda en
  `/home/user/<owner>/<repo>`; la skill solo habla de «un clon hermano». Propuesta: una línea con esa ruta y el
  comando de comprobación, para no gastar la llamada. Riesgo: ninguno.
