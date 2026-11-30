---
description: Developer — applies the coordinator's verdict (fixes the PR or merges it), also for dependency bot PRs
argument-hint: [phase-number | issue-N | deps-PR]
---

The work item is `$0`:
- A number N → phase N, folder `docs/flujo/fase-N/`.
- `issue-N` → maintenance issue #N, folder `docs/flujo/issue-N/`.
- `deps-P` → dependency bot pull request #P: go to **"Dependency bot PRs"** at the end and skip the rest.

Below, `<folder>` is that folder and `<item>` is `$0`.

Read `<folder>/06-veredicto.md` (the most recent round). Older files are in Spanish: APROBADO = APPROVED, CAMBIOS REQUERIDOS = CHANGES REQUESTED.

- **If it says CHANGES REQUESTED:**
  1. Apply only the listed changes, on the PR's same branch.
  2. Run `uv run pytest`, `uv run ruff check .` and `uv run lint-imports` (if the contracts already exist).
  3. Add at the end of `04-implementacion.md` a section "Corrections (round X)".
  4. Commit (include `05` and `06` of the round without modifying them) and `git push`. The PR updates by itself.
  5. Wait for CI (`gh pr checks --watch`). If it fails, fix it.
  6. Stop and say: "Correcciones listas en el PR. Siguiente: `/revisa-codigo <item>` en Antigravity".
- **If it says APPROVED:**
  0. If the verdict has "Instructions for the developer" (or an addendum with instructions), apply them **before the merge** and in the order given: some are pending tasks, such as opening issues or updating the PR. If any cannot be done, **stop** and tell the user; do not merge.
  1. If `05` or `06` of the last round are not on the branch, commit them without modifying them and `git push`.
  2. Confirm that the PR's CI is green (`gh pr checks`). If it is not, **stop** and tell the user: a PR with red CI is not merged.
  3. Merge with `gh pr merge --merge --delete-branch` (merge commit, to keep the small commits).
  4. Update your local copy: `git checkout main` and `git pull`.
  5. Stop and say what comes next: for a phase, "Fase N cerrada (PR #<número> mergeado). Siguiente: `/fase-plan` con el número de la fase siguiente"; for an issue, "Issue #N cerrado (PR #<número> mergeado; `Fixes #N` lo cierra). Siguiente: `/coord-triage` para el siguiente issue abierto".

## Dependency bot PRs (`deps-P`)

The bot wrote the change; you only apply the coordinator's verdict.

1. Read the coordinator's verdict: the latest PR comment that starts with "Coordinator verdict:" (`gh pr view P --comments`). If there is none, stop and say: "Falta el veredicto. Siguiente: `/coord-deps P` con el coordinador".
2. **APPROVED:** confirm that CI is green (`gh pr checks P`); if it is not, stop and tell the user. Then merge with `gh pr merge P --merge --delete-branch`, and update your local copy (`git checkout main`, `git pull`, `uv sync`).
3. **REJECTED:** close it with `gh pr close P --comment "Closed following the coordinator's verdict."`.
4. **ESCALATED:** do nothing; the coordinator opened an issue for it. Say its number and that it goes through `/coord-triage`.
5. Stop and say what you did in one line.
