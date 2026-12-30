# Medir sonidos sin palabras (gritos, risas, onomatopeyas)

Pedido de la persona el 2026-12-30, tras rechazar unos gritos que sonaban a canto y risa. El filtro de habla (WER,
cortes, nota) no dice nada de estos sonidos.

## Método

AST entrenado con AudioSet (`MIT/ast-finetuned-audioset-10-10-0.4593`, BSD-3, 527 clases: grito, llanto, risa, canto,
suspiro, gruñido, habla…). Pesos en `<datos>/models/ast-audioset`; corre en CPU con el venv `engine/verif`. Prototipo:
`<datos>/proyectos/tarkor/grito-nino-2026-12-30/sonido.py -g`.

| Audios | Lo que dice el clasificador |
|---|---|
| Habla (Gorhorn, 4) | habla 0,79 |
| Gritos de diseño de voz, rechazados de oído (16) | llanto 0,16, gemido 0,13, grito 0,11 (máximo 0,29) |
| Gritos clonados de los orcos aprobados, subidos de tono (36) | habla 0,45, suspiro 0,14; grito ≤ 0,09 |

## Lo que falta

- **Referencia positiva:** ningún audio de aquí es un grito desgarrador real, así que no hay umbral. Con gritos reales
  de licencia CC0 y el oído de la persona se fija por cada tipo de sonido.
- Los gritos de orco aprobados (palabras cortas) salen como habla y gruñido: no sirven de referencia positiva.
- Medidas a mano (aspereza de 30-150 Hz, Arnal y otros 2015; temblor del tono): la aspereza se confunde con una voz
  grave; quedan como apoyo, no como filtro.
- Cuando valga, pasa a `gvoice` como filtro de sonidos, con tests.
