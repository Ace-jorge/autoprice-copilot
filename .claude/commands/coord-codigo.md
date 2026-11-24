---
description: Coordinador — da el veredicto sobre el código de una fase
argument-hint: [numero-de-fase]
---

Revisa el código de la **fase $0**:

1. Lee `docs/flujo/fase-$0/04-implementacion.md` y `docs/flujo/fase-$0/05-revision-codigo-antigravity.md`. Si falta alguno, detente y avísale al usuario.
2. Revisa el diff de la rama de la fase contra `main` (`git diff main...<rama>`).
3. Corre `uv run pytest` y `uv run ruff check .`.
4. Escribe `docs/flujo/fase-$0/06-veredicto.md` con el formato de tus instrucciones.
   - Si hay varias rondas, agrega una sección nueva por ronda en lugar de borrar la anterior.

Después pasa al **modo mentor**. Al terminar, dile al usuario: "Siguiente: `/fase-corrige $0` con el desarrollador".
