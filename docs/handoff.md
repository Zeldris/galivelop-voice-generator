<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `t/b9-checks-tope` (desde `v/0.4.6` `4a18fd3`; PR a `v/0.4.6`). B7 (`atomic.write_bytes`) fusionado con el PR #22; B8 (`replay.py` con `on_wait` y `attempt_dir`, `effects.write_failed`) fusionado con el PR #23. El leve de `checks.py` (tope de duración del WAV) se deja sin tope por decisión de la persona; la lista de leves 0.4.x queda cerrada. Formato de ramas: `t/<tema>` → PR → `v/<x.y.z>` → PR → `main`; la persona autoriza fusionar `t/` → `v/` con el CI en verde, `v/` → `main` se pregunta |
| **Fase / tarea** | Flujo actualizado a Galivelop-workflow v0.10.2 (gw-update, 2026-12-08). B6 (leves de `cli.py`) hecho en `c10915d`, fusionado en `v/0.4.6` con el PR #21 (`5d7b6b9`). PR #20 (formato de ramas) también fusionado en `v/0.4.6`. 0.4.5 sigue en la Deck (persona). GVSDealer activado (`gvsd.enabled`, 2026-12-08); falta instalar `gvsd` (pip) y correr `gvsd.py skills-install`: la persona lo hace en local (decidido 2026-12-08), no en la nube. PR #27 fusionado en `v/0.4.6` (`971efbe`, 2026-12-09). Camino a `main` (la persona lo pidió 2026-12-09): fase 1 hecha (revisión de `v/0.4.6` contra `main`, sin hallazgos nuevos; leves en `pending.md`); faltan la fase 2 (`gw-opt-tokens` y `retro`, que se presentan a la persona), `reviewed.sh`, el PR `v/0.4.6` → `main` y fusionar con el CI en verde; ojo: 0.4.5 sigue sin probar en la Deck. Idioma público a inglés (2026-12-09): README.md en inglés (el español, `README.es.md`), `languages.public.primary` = en; commits, PR y comentarios nuevos en inglés. Presupuesto de compactaciones: 2 |
| **Último punto estable** | `v/0.4.6` `4a18fd3` (contiene `main` `651e3c2`), 1010 tests en verde |
| **Siguiente paso** | Pedido del Portal 2026-12-04 (`docs/records/pending.md`): 17 pedidos es escritos, sin generar; esperan la Deck: Q-24 y Q-25 contestadas 2026-12-08 (gl/en con las vías de claude/via1-clonado; nombres propios respelleados en el JSON y el original en el .md; los 34 pedidos se escriben en la Deck con el mismo script); Q-26 contestada: el pedido ya está en t/b4-leves-cli, antes v/b4-leves-cli, que queda en el remoto sin usar) y la Deck. Luego B4: barrido de los leves de `cli.py` de `docs/records/pending.md` (id con `handoff.py next-id B`; la persona elige qué leves entran); la persona: 0.4.5 en la Deck (E1–E8, cerrar F2.6) y desconectar conectores sin uso con `/context` (retro P2) |
| **Check** | por pasar tras la fusión con `main` (2026-12-06); el CI de `9433c80` (antes de fusionar) salió en verde |

## Para la próxima publicación

Nada todavía: el diseño ya está en `main` (PR #2).

## Hecho (5 últimas)

1. 2026-12-05 — 0.3.0 (primera parte) fusionada en `main` (PR #18).
2. 2026-12-05 — Q-15: `main` fusionado en la rama y 0.3.0 portado sobre la cola de R3 (`e339b4a`).
3. 2026-12-05 — Cierre de bloque de 0.3.0: revisión (1 grave y 7 medios arreglados), CI de la rama en verde y retro aplicada.
4. 2026-12-05 — Audio del Portal: guiones nuevos del pedido, 54/54 aprobados de oído.
5. C8 (`5340d80`) — huella sola con `voice import-print`.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `bash -n .githooks/pre-commit && bash -n .githooks/pre-push && python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
