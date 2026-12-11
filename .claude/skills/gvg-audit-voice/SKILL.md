---
name: gvg-audit-voice
description: "Auditoría fonética del audio terminado de un proyecto (final/) contra su guion: pregunta qué idiomas, corre gvoice audit, presenta el informe y apunta lo que la persona oye. Úsala cuando pida auditar la pronunciación de los audios. Solo avisa, no rechaza."
---

# gvg-audit-voice

La auditoría compara los fonemas que debería tener el guion con los que un reconocedor oye en el audio. **Solo avisa:**
no rechaza, no mueve ni regenera nada. Decide el oído de la persona.

## Pasos

1. Pregunta qué idiomas auditar. **Hoy solo gallego (`gl`)**; de inglés (`en`) y castellano (`es`) di que todavía no
   están disponibles.
2. Compara con la copia guardada de los guiones (`<datos>/projects/<p>/scripts.json`). Si cambiaron desde que se
   guardó, refréscala antes con `gvv-portal-content` (`--guardar-guiones`), con la confirmación de la persona.
3. Corre `nice -n 10 ionice -c 3 python3 -m gvoice audit <proyecto> gl [audios…]`. Sin audios, audita todo `final/gl/`; un audio es
   `pagina/nn-seccion` (`inicio/01-cabecera`) y una página entera, `pagina`. Para probar, empieza por uno.
   - Carga el reconocedor (unos 2,2 GB; ver `docs/investigacion/2026-12-10-reconocedor-deck.md`): un solo trabajo
     pesado a la vez, con `nice` e `ionice`, en segundo plano si son muchos.
   - Si falta el reconocedor, se instala con `bash instalar.sh --verif` (lo confirma la persona).
4. Presenta el informe (también queda en `<datos>/projects/<p>/audit/`). Di qué audios quedaron **sin comparar** y por
   qué; no los des por buenos.
5. La persona escucha lo que quiera comprobar. Apunta lo que diga, aviso o no:
   `python3 -m gvoice ear add <proyecto> <pagina/nn-seccion> <bad|ok> [--at <segundo>] [--rule <id>] [--note "<texto>"]`
   (`bad` suena mal, `ok` suena bien). No anotes un veredicto que la persona no haya dado.
6. Si el oído y la auditoría discrepan, se arregla la auditoría (sus reglas), no la nota: apúntalo como pendiente.
