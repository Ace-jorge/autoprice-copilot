---
description: Developer — applies the coordinator's verdict (fixes the PR or merges it)
argument-hint: [phase-number]
---

Read `docs/flujo/fase-$0/06-veredicto.md` (the most recent round). Older files are in Spanish: APROBADO = APPROVED, CAMBIOS REQUERIDOS = CHANGES REQUESTED.

- **If it says CHANGES REQUESTED:**
  1. Apply only the listed changes, on the PR's same branch.
  2. Run `uv run pytest`, `uv run ruff check .` and `uv run lint-imports` (if the contracts already exist).
  3. Add at the end of `04-implementacion.md` a section "Corrections (round X)".
  4. Commit (include `05` and `06` of the round without modifying them) and `git push`. The PR updates by itself.
  5. Wait for CI (`gh pr checks --watch`). If it fails, fix it.
  6. Stop and say: "Correcciones listas en el PR. Siguiente: `/revisa-codigo` en Antigravity".
- **If it says APPROVED:**
  0. If the verdict has "Instructions for the developer" (or an addendum with instructions), apply them **before the merge** and in the order given: some are pending tasks, such as opening issues or updating the PR. If any cannot be done, **stop** and tell the user; do not merge.
  1. If `05` or `06` of the last round are not on the branch, commit them without modifying them and `git push`.
  2. Confirm that the PR's CI is green (`gh pr checks`). If it is not, **stop** and tell the user: a PR with red CI is not merged.
  3. Merge with `gh pr merge --merge --delete-branch` (merge commit, to keep the phase's small commits).
  4. Update your local copy: `git checkout main` and `git pull`.
  5. Stop and say: "Fase $0 cerrada (PR #<número> mergeado). Siguiente: `/fase-plan` con el número de la fase siguiente".
