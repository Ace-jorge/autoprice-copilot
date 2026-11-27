---
description: Developer — implements a phase according to the coordinator's decision and opens its PR
argument-hint: [phase-number]
---

Implement **phase $0**.

1. Read `docs/flujo/fase-$0/03-decision.md`.
   - If it does not exist, or the verdict is REJECTED (RECHAZADO in older files), **stop** and tell the user.
   - If it exists, apply the plan **with the changes the coordinator asks for**, and nothing else.
2. Update `main` (`git checkout main` and `git pull`), create the branch `fase-$0-<topic>` from there and work with small commits (Conventional Commits, in English).
3. Run `uv run pytest`, `uv run ruff check .` and `uv run lint-imports` (if the contracts already exist). All must pass.
4. Write `docs/flujo/fase-$0/04-implementacion.md` (in English) with:
   - What you did
   - What changed compared to the plan and why
   - How to run it (exact commands for Windows/PowerShell; use `<path-to-repo>`, never local paths)
   - Test results
5. Write `docs/explicaciones/fase-$0.md` in plain Spanish:
   - What problem it solves
   - How it works step by step (with short snippets of the real code)
   - Why it was chosen this way
   - Architecture and principles in this phase
   - **5 interview questions with their answers**
6. Commit everything (including the docs) and push the branch: `git push -u origin fase-$0-<topic>`.
7. **Open the PR** to `main` with `gh pr create --base main --title "Phase $0: <topic>" --body-file <temporary file>`. The PR body, in English, contains:
   - **Summary**: 3 to 5 bullets on what the phase delivers
   - **Job-opening technologies it covers**
   - **How to test it**: the commands
   - **Flow documentation**: paths to `01-plan.md`, `03-decision.md`, `04-implementacion.md` and `docs/explicaciones/fase-$0.md`
   - **Tests**: the result of pytest, ruff and lint-imports

   Do not include local paths or anything from `.env`. Delete the temporary body file after creating the PR.
8. Wait for the PR's CI to finish (`gh pr checks --watch`). If it fails, fix it on the same branch before continuing.
9. Stop and say: "Fase $0 implementada. PR #<número> abierto con CI <verde/rojo>. Siguiente: `/revisa-codigo` en Antigravity".

Do not merge yet.
