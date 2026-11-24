---
description: Desarrollador — aplica el veredicto del coordinador (corrige o hace merge)
argument-hint: [numero-de-fase]
---

Lee `docs/flujo/fase-$0/06-veredicto.md`.

- **Si dice CAMBIOS REQUERIDOS:**
  1. Aplica solo los cambios listados, en la misma rama.
  2. Corre `uv run pytest` y `uv run ruff check .`.
  3. Agrega al final de `04-implementacion.md` una sección "Correcciones (ronda X)".
  4. Haz commit, detente y di: "Correcciones listas. Siguiente: `/revisa-codigo` en Antigravity".
- **Si dice APROBADO:**
  1. Haz merge de la rama a `main` (sin `--force`) y luego `git push`.
  2. Detente y di: "Fase $0 cerrada. Siguiente: `/fase-plan` con el número de la fase siguiente".
