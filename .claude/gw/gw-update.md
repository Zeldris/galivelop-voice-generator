# gw-update en este proyecto

Lo específico de galivelop-voice-generator al actualizar el flujo (retro 2026-12-08 gw-0.10.2-gvsd, P1).

- **La etiqueta, en un worktree:** `git -C ../Galivelop-workflow worktree add --detach <scratchpad>/gw-v<Y> v<Y>` y
  `apply.py` desde ahí; el clon compartido no se mueve (otra sesión puede estar en él). Al acabar,
  `git -C ../Galivelop-workflow worktree remove <scratchpad>/gw-v<Y>`.
- **`AGENTS.md.gw-new` y `CLAUDE.md.gw-new`, por el diff de plantillas:**
  `git -C ../Galivelop-workflow diff -U0 v<X> v<Y> -- templates/es` y se aplican a mano solo esos cambios; el
  `diff AGENTS.md AGENTS.md.gw-new` entero es casi todo re-envoltura de líneas (arrastró 225k en 0.10.2).
  `apply.py --check` y `doctor.py` cubren lo demás.
- **GVSDealer** (activo desde 0.10.2): `gvsd.enabled: true` en `.claude/gw.json`; tras cada actualización,
  `python3 .claude/gw/scripts/gvsd.py skills-install` y `gvsd inbox --json` (el Buzón de
  `zeldris/galivelop-voice-generator`).
- `.claude/settings.json`: si `apply.py` avisa de un matcher antiguo que el nuevo incluye, se quita la entrada
  antigua para que el gancho no corra dos veces.
