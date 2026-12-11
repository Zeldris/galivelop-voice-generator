# Marca de galivelop-voice-generator

Es contenido, no código. **No copia valores heredados**: la fuente de verdad es la hoja de marca de la familia, fijada
al commit `518b554` de `galivelop-image-generator` (entrega del 2026-11-12, petición P-b55kqz):

- Hoja de voice: <https://github.com/Zeldris/galivelop-image-generator/blob/518b554/docs/marcas/galivelop-voice-generator/hoja.md>
- Biblia: `biblia.md` en la misma carpeta.
- Detalle de la entrega: <https://github.com/Zeldris/galivelop-image-generator/blob/518b554/docs/proposals/galivelop-voice-generator/entrega-hoja-2026-11-12.md>

En una frase: voice es el Portal con el frambuesa donde el Portal pone el alga.

## Acento

| Token (propuesto) | Valor | Uso |
|---|---|---|
| `--acento` | `#d9467a` | foco, punto de estado, marca; sin texto encima |
| `--acento-hondo` | `#ce3c71` | bloques grandes con texto blanco, cuadrado del logo, enlaces en claro |
| `--enlace` | `#ce3c71` claro, `#e75485` oscuro | enlaces y texto de acento |
| `--tinte` | `#d9467a` al 12 % (18 % en oscuro) | hover, chips |

El peligro heredado (`#a3135f`) se parece al acento: un fallo va siempre con ✗ y texto, nunca solo color; la toma
elegida se marca con forma, no solo con el acento.

## Motivo y vetos

Motivo: la onda como dato. Nunca se muestran micrófonos, cascos, bocas, rostros, personas ni nada que sugiera clonar
una voz.

## Piezas

| Pieza | Estado |
|---|---|
| Monograma `docs/marca/galivelop-voice-generator.svg` (copiado de `public/marca/monogramas/` del Portal) | hecho |
| Lockup, icono de proyecto, `og` | pendientes (los genera `gimg` en image-generator) |
| Tokens de interfaz y test de reglas (sin `gradient`, `blur`, `drop-shadow`, `border-radius`) | pendientes, con F5 |

Los logos de `docs/marcas/galivelop-voice-generator/logos/` de image-generator son la identidad anterior: no se usan.

Regla: ningún gráfico se dibuja a mano; todo nace de `gimg`.
