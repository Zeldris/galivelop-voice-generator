# Escuchar y decidir: lo común entre la app de voces y la de música

Propuesta para P-e2sdy4, pendiente del sí del repo de música. Criterio de la persona (Q-86, 2027-01-01): **la misma idea en las dos
apps, no las mismas teclas a la fuerza**; cada una puede tener cosas que la otra no, según lo que necesite. Aquí solo
se acuerda; programarlo es otra tarea. «Hoy» es lo que hace el código de cada repo el 2027-01-01 (música, en
`f45cf61`). La pantalla de voces todavía funciona solo con el simulador.

## Común: quien aprende una app sabe usar la otra

| Acción | Tecla | Mando | Voces hoy | Música hoy |
|---|---|---|---|---|
| Escuchar o pausar | Espacio | A | Sí (también Intro y P) | Espacio |
| Cambiar entre las dos que se comparan | X | LB / RB | Sí | Falta |
| Elegir la que suena | E | X | Sí | Solo con el botón |
| Deshacer | U | Y | Sí, pero no en la vista A/B | Falta |
| Pausar o cerrar | Esc | B | Sí | Falta |
| Ayuda con las teclas de esa pantalla | ? | — | Sí | Falta |
| Apagar los atajos de una sola letra | En la ayuda | — | Sí | Falta |

- Las teclas no actúan mientras se escribe, y la ayuda enseña solo las que valen en esa pantalla.
- La tecla X cambia de lado y el botón X del mando elige. Ya es así en voces; la ayuda los separa en dos grupos.

## Propio de cada una

| | Voces | Música | Por qué |
|---|---|---|---|
| Flechas ← → | Toma anterior o siguiente | Saltar 5 segundos | Voces tiene muchas tomas cortas por pedido; música, una o dos piezas largas |
| Flechas ↑ ↓ | Igual que ← → | Libres | |
| Cruceta | Como las flechas | Como las flechas | La cruceta sigue siempre a las flechas de su app |
| 1 y 2 | Libres; en A/B podrían llevar a A y a B | Escuchar la versión 1 o la 2 | |
| C, D, G | Candidata, descartar, otra toma | No las usa | Solo hacen falta con muchas tomas |
| Filtro automático y elegir pese a él | Sí | No | En voces ninguna toma se oye sin pasar el filtro |
| Ficha de criterios (sí, no, sin oír) | Sí | No | |
| Vídeo junto al audio | No | Sí | |

## Botones

| Salida | Voces | Música |
|---|---|---|
| Me quedo con esta | «Elegir» | «Me quedo con la 1 / la 2» |
| Ninguna me vale | **Falta.** «Descartar» es de una sola toma, no del pedido | Sí |
| Quiero pedir un cambio | **Falta** como decisión; hoy, una nota y «Pedir más tomas» | Sí, con el segundo y las palabras |
| Deshacer | Sí | Falta |

Cada app redacta sus botones; lo común son las cuatro salidas.

## Qué se guarda de una decisión

Mismos nombres y significado; cada app lo guarda donde le convenga.

| Campo | Qué es | Voces hoy |
|---|---|---|
| `formato` | Versión del formato, `1` | Falta en la decisión |
| `fecha` | Con zona horaria | Falta: elegir y deshacer no la guardan |
| `quien` | `persona` o el agente | Falta |
| `via` | Por dónde: pantalla, terminal, conversación | Falta |
| `decision` | `elegida`, `ninguna`, `cambio` o `deshecha` | Solo la elegida (`chosen`) |
| `version` | Qué toma o versión | `chosen` |
| `segundo` | Dónde, en un cambio | Falta |
| `palabras` | Lo que dijo la persona, tal cual | `note` de cada toma |
| `revision` | Huella de lo que se oyó | Falta en la decisión |
| `causas`, `idioma` | Opcionales | — |

- **Corregirse no borra:** deshacer añade una línea `deshecha`. Hoy voces quita la última elección del historial.
- **Propio de voces:** `forced` y `forcedReason`, cuando se elige una toma que el filtro no aprueba.
- En voces, el código y el contrato van en inglés (D9): allí los campos serán `format`, `at`, `by`, `via`, `decision`,
  `take`, `second`, `words` y `revision`, y este documento es la equivalencia.

## Lo que voces copia de música

1. **Igualar el volumen al comparar**, bajando la más fuerte y sin subir la otra. Hoy el comparador no toca el volumen.
2. Guardar quién decide, por dónde y cuándo.
3. «Ninguna me vale» y «Quiero pedir un cambio» con el segundo.
4. Un registro de decisiones donde solo se añade.

Van a `docs/records/pending.md` (P-e2sdy4).
