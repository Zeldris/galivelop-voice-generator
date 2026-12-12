# Retro 2026-12-12: LICENSE MIT, manifiesto del marketplace y 0.3.0

**Estado:** aprobada por la persona (2026-12-12): P1 aplicada; P2 sin cambio

Rama `v/marketplace-product`. Revisión de código: el diff son LICENSE, JSON, SVG, CHANGELOG, versión y bitácora; sin código nuevo, revisado en la sesión, sin hallazgos. Sin medidas de `measure.py`: sesión corta.

## Propuestas

| Id | Qué | Dónde | Ahorro / motivo | Riesgo |
|---|---|---|---|---|
| P1 | Acortar la celda «P-5ggw3p» de la bitácora (982 caracteres, tope 800) y pasar lo hecho a «Hecho» con `handoff.py done` | proyecto (`docs/handoff.md`) | el aviso sale en cada commit | ninguno |
| P2 | Los tests completos (315 s) se lanzan siempre en segundo plano con `check.sh`; hoy pasaron el límite de 120 s en primer plano y hubo que esperar con un monitor | ya es regla de `AGENTS.md`; sin cambio | — | — |

## Pendiente que deja

- Release `v0.3.0` con `SHA256SUMS` y `gvsd deliver P-r3rscf` con el tag, tras fusionar.
- Comprobar que `galivelop-product.json` valida contra el esquema (no hay `jsonschema` aquí): lo hará el marketplace al leerlo.
