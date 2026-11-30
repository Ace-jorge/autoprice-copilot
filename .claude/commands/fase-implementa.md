---
description: Developer — implements a phase or a maintenance issue according to the coordinator's decision and opens its PR
argument-hint: [phase-number | issue-N]
---

The work item is `$0`:
- A number N → **phase N**: folder `docs/flujo/fase-N/`, branch `fase-N-<topic>`, scope from the phase's row in `docs/PROYECTO.md`.
- `issue-N` → **maintenance issue #N**: folder `docs/flujo/issue-N/`, branch `fix/issue-N-<topic>`, scope from the issue (`gh issue view N`) and the triage in `docs/flujo/issue-N/00-triage.md`. Follow "Maintenance track" in `docs/PROYECTO.md`.

Below, `<folder>` is that folder and `<item>` is `$0`.

1. Read `<folder>/03-decision.md`.
   - If it does not exist, or the verdict is REJECTED (RECHAZADO in older files), **stop** and tell the user.
   - If it exists, apply the plan **with the changes the coordinator asks for**, and nothing else.
2. Update `main` (`git checkout main` and `git pull`), create the branch (`fase-N-<topic>` or `fix/issue-N-<topic>`) from there and work with small commits (Conventional Commits, in English).
3. **Issue:** write the regression test first, run it and confirm it fails; then apply the fix and confirm it passes. Record both runs in `04`.
4. Run `uv run pytest`, `uv run ruff check .` and `uv run lint-imports` (if the contracts already exist). All must pass.
5. Write `<folder>/04-implementacion.md` (in English) with:
   - What you did
   - What changed compared to the plan and why
   - How to run it (exact commands for Windows/PowerShell; use `<path-to-repo>`, never local paths)
   - Test results (for an issue, also the regression test failing before and passing after)
6. **Phase only:** write `docs/explicaciones/fase-N.md` in plain Spanish: what problem it solves; how it works step by step (with short snippets of the real code); why it was chosen this way; architecture and principles in this phase; **5 interview questions with their answers**. An issue needs no file in `docs/explicaciones/`.
7. Commit everything (including the flow files of `<folder>`) and push the branch with `git push -u origin <branch>`.
8. **Open the PR** to `main` with `gh pr create --base main --title "<title>" --body-file <temporary file>`. Title: "Phase N: <topic>" or "Fix #N: <topic>". The PR body, in English, contains:
   - **Summary**: 3 to 5 bullets on what it delivers
   - **Phase:** the job-opening technologies it covers. **Issue:** `Fixes #N` on its own line
   - **How to test it**: the commands
   - **Flow documentation**: paths to the files in `<folder>` (and `docs/explicaciones/fase-N.md` for a phase)
   - **Known issues**: out-of-scope findings recorded as issues, without `Fixes`
   - **Tests**: the result of pytest, ruff and lint-imports

   Do not include local paths or anything from `.env`. Delete the temporary body file after creating the PR.
9. Wait for the PR's CI to finish (`gh pr checks --watch`). If it fails, fix it on the same branch before continuing.
10. Stop and say: "<item> implementado. PR #<número> abierto con CI <verde/rojo>. Siguiente: `/revisa-codigo <item>` en Antigravity".

Do not merge yet.
