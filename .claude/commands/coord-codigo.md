---
description: Coordinador — da el veredicto sobre el código y el PR de una fase
argument-hint: [numero-de-fase]
---

Revisa el código de la **fase $0**:

1. Lee `docs/flujo/fase-$0/04-implementacion.md` y `docs/flujo/fase-$0/05-revision-codigo-antigravity.md`. Si falta alguno, detente y avísale al usuario.
2. Ubica el PR de la fase con `gh pr list --head <rama>` o `gh pr view <rama>`. Revisa:
   - El diff (`git diff main...<rama>` o `gh pr diff`)
   - El estado del CI (`gh pr checks`)
   - Que la descripción del PR esté completa y sin rutas locales ni secretos
   - Que los hallazgos fuera del alcance de la fase estén registrados como issues de GitHub (`gh issue list`) y enlazados en el PR, según la regla de `CLAUDE.md`. Si faltan, inclúyelo en el veredicto como instrucción para el desarrollador.
3. Corre `uv run pytest`, `uv run ruff check .` y `uv run lint-imports` (si ya existen los contratos).
4. Escribe `docs/flujo/fase-$0/06-veredicto.md` con el formato de tus instrucciones e incluye el número del PR y el estado del CI.
   - **No apruebes un PR con el CI en rojo.**
   - Si hay varias rondas, agrega una sección nueva por ronda en lugar de borrar la anterior.

Después pasa al **modo mentor**. Al terminar, dile al usuario: "Siguiente: `/fase-corrige $0` con el desarrollador".
