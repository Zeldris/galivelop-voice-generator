# Questions

Questions for the user, one entry each; `python3 .claude/gw/scripts/questions.py` reads and rewrites this
file (format: header of scripts/questions.py). Answer by number: `questions.py answer "5. a, 6. ok"`.

## Q-1
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Gallego: ¿con qué voz probamos? a) prueba corta de dos caminos con el filtro, b) seguir solo con Matcha-Celtia (pasan2), c) solo Qwen con lectora-es
- Recommendation: a: prueba corta de 3 trozos con dos caminos (Qwen+lectora-es leyendo gallego y Matcha-Celtia con la receta pasan2) y el filtro gallego decide qué escuchas
- Answer: a
- Answered: 2026-11-30

## Q-2
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Inglés: ¿misma voz que el castellano (huella lectora-es)? a) sí, b) otra voz nativa inglesa
- Recommendation: a: inglés con la huella de lectora-es (misma voz y tono que el castellano)
- Answer: a
- Answered: 2026-11-30

## Q-3
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Inglés: ¿acento? a) inglés limpio, b) vale un ligero deje castellano (la narradora es española)
- Recommendation: a: acento inglés limpio; si sale con deje castellano, se prueban semillas antes de aceptarlo
- Answer: a
- Answered: 2026-11-30

## Q-4
- Refs:
- Status: answered
- Asked: 2026-11-30
- Question: Orden: a) gallego y luego inglés, b) inglés primero (más rápido) y luego gallego
- Recommendation: a: gallego primero como pides; si se atasca, se adelanta el inglés y el gallego sigue después
- Answer: a
- Answered: 2026-11-30

## Q-5
- Refs:
- Status: answered
- Asked: 2026-12-05
- Question: Actualizar ramas (2026-12-05): main y ccr-5e26fc26-igtd9z quedaron al día; fusionar origin/main en claude/via1-clonado choca en la misma lógica por los dos lados (queue.py, worker.py, cli.py, orders.py, effects.py, interfaz). ¿Cómo seguir? a) tarea aparte que porta C2/C3 sobre la cola de R3, b) dejar la rama sin fusionar de momento
- Recommendation: a: tarea propia con la cola ya acabada; hoy no se fusiona
- Answer: a
- Answered: 2026-12-05
