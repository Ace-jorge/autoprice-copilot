---
description: Desarrollador — aplica el veredicto del coordinador (corrige el PR o lo mergea)
argument-hint: [numero-de-fase]
---

Lee `docs/flujo/fase-$0/06-veredicto.md` (la ronda más reciente).

- **Si dice CAMBIOS REQUERIDOS:**
  1. Aplica solo los cambios listados, en la misma rama del PR.
  2. Corre `uv run pytest`, `uv run ruff check .` y `uv run lint-imports` (si ya existen los contratos).
  3. Agrega al final de `04-implementacion.md` una sección "Correcciones (ronda X)".
  4. Haz commit (incluye `05` y `06` de la ronda sin modificarlos) y `git push`. El PR se actualiza solo.
  5. Espera el CI (`gh pr checks --watch`). Si falla, corrígelo.
  6. Detente y di: "Correcciones listas en el PR. Siguiente: `/revisa-codigo` en Antigravity".
- **Si dice APROBADO:**
  0. Si el veredicto trae "Instrucciones para el desarrollador" (o un anexo con instrucciones), aplícalas **antes del merge** y en el orden indicado: algunas son tareas pendientes, como abrir issues o actualizar el PR. Si alguna no se puede cumplir, **detente** y avísale al usuario; no mergees.
  1. Si `05` o `06` de la última ronda no están en la rama, haz commit de ellos sin modificarlos y `git push`.
  2. Confirma que el CI del PR está en verde (`gh pr checks`). Si no lo está, **detente** y avísale al usuario: no se mergea un PR en rojo.
  3. Mergea con `gh pr merge --merge --delete-branch` (merge commit, para conservar los commits pequeños de la fase).
  4. Actualiza tu copia local: `git checkout main` y `git pull`.
  5. Detente y di: "Fase $0 cerrada (PR #<número> mergeado). Siguiente: `/fase-plan` con el número de la fase siguiente".
