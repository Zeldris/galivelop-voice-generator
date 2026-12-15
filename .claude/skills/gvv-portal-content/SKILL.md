---
name: gvv-portal-content
description: "Recoge los guiones de lectura que el Portal Galivelop tenga (páginas y secciones nuevas, borradores pendientes) o haya cambiado, y deja listas las listas de la tanda siguiente (es, gl, en) para generarlas. Úsala cuando la persona pida mirar qué guiones tiene el Portal, actualizar los que ya hay, o preparar un pedido de voces."
---

# gvv-portal-content

El Portal **escribe** los guiones; esta skill solo los **recoge** y dice qué falta generar. No lanza el motor, no toca
`final/` y no modifica el Portal (solo lectura; el Portal se lee con `git` y archivos, nunca se escribe en él).

## Qué mira (sin lista fija)

- Todo guion publicado: `Portal-Galivelop/src/data/guiones/<slug>.json` (se descubre por glob, una página nueva entra sola).
- Los borradores de fichas nuevas: `docs/records/pendiente-<slug>/*.json` con `trozos`; un trozo suelto de una página ya
  publicada (`pendiente-inicio/guion-proyectos.json`) ocupa el sitio de su sección. Un borrador no pisa un guion publicado.
- Cada trozo se identifica por `<nn>-<seccion>` (`nn` = su posición), igual que `final/<idioma>/<slug>/<nn>-<seccion>.wav`.
- Un idioma solo se recoge si el trozo trae ese texto (`es`, `gl`, `en`).

## Qué dice de cada trozo

| Estado | Significa | ¿Se genera? |
|---|---|---|
| `nuevo` | ni en una lista de tanda ni en `final/` | sí |
| `cambiado` | su texto difiere del de la última lista (`t<N>/gl<N>/en<N>.tsv`) o del que había cuando se hizo el WAV de `final/` (se mira el Portal con `git show` en esa fecha) | sí |
| `en-lista` | mismo texto que una lista de tanda, pero el audio aún no existe | no se reescribe la lista: se lanza su cadena |
| `al-dia` / `en-final` | mismo texto y con audio | no |
| `sin-comprobar` | hay WAV en `final/` pero no se puede recuperar el texto de entonces | no: se escucha o se regenera si la persona lo decide |
| renumerado | la sección ya está en `final/` con otro `nn` (se insertó o quitó una sección) | mismo texto: renombrar en el Portal; si cambió, se regenera |
| huérfano | WAV de `final/` cuya página o sección el Portal ya no tiene | no: se avisa, decide la persona |

## Pasos

1. `python3 .claude/skills/gvv-portal-content/scripts/portal_content.py` (informe, no escribe nada). Con `--pagina <slug>`
   se limita a una página; `--todo` incluye también lo que está al día; `--rama <rama>` lee los guiones de esa rama del Portal con `git` (por ejemplo `claude/monogramas-gvade`) en vez de su carpeta; `--portal` y `--tandas` cambian las rutas.
2. Lee el informe con la persona. Un guion nuevo de una ficha en borrador es un pedido de verdad: si el Portal no ha abierto
   un `pedido-voces-<fecha>.md`, se dice, no se inventa.
3. Con la confirmación: `... portal_content.py --write` escribe `t<N>.tsv`, `gl<N>.tsv` y `en<N>.tsv` en
   `<datos>/proyectos/portal/escucha/tandas/` (`N` = la siguiente libre). Para lanzar se copia el patrón de `cadena-*.sh`
   (`lote.py`, `lote_gl.py`, `lote_en.py`); **solo la persona da la orden de generar**.
4. Guarda la copia de los guiones: `... portal_content.py --guardar-guiones` (con o sin `--write`; respeta `--pagina` y
   `--rama`). Escribe `<datos>/projects/portal/scripts.json`: el texto de cada trozo y sus fonemas por palabra con las
   reglas de pronunciación que le tocan (gallego: los que Cotovía espera, `gvoice/cotovia.py`; castellano e inglés: los de
   espeak-ng, `gvoice/espeak.py`; reglas en `gvoice/phonetics/{gl,es,en}.json`). Dice qué trozos son nuevos, cambiaron (y en
   gallego qué palabras suenan distinto y cuáles ya no se dicen), cambiaron de número (misma página y sección: se
   mueven, no cuentan como quitados) o se quitaron. Un trozo cambiado guarda el texto y los fonemas anteriores hasta
   el siguiente cambio. Con `--rama`, «quitado» es respecto a esa rama. Sin Cotovía guarda el texto igual y dice qué
   trozos quedan sin fonemas: se calculan, y se comparan con los anteriores, en la siguiente pasada.
   Avisos que hay que contar a la persona: una sección con tilde, mayúscula o `_` en el nombre no se guarda (el resto
   sí), y de una página con un JSON ilegible no se quita nada.
5. Lo generado pasa por el filtro (regla «Ningún audio sin filtro») antes de presentarse. Pronunciación nueva
   (`SUST` de `lote*.py`): sale de las `notas` del guion; sin probar de oído, se dice.
6. Al terminar, apunta en `docs/handoff.md` qué tanda quedó preparada o generada.

## Límites conocidos

- El texto de una lista de tanda no distingue si luego se aprobó el audio; `al-dia` solo dice que el texto es el mismo.
- Los guiones sin WAV ni lista previa son siempre `nuevo`, aunque sean antiguos: se ven las páginas de golpe la primera vez.
