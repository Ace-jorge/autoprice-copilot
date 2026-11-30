---
description: Coordinator — gives the verdict on the code and PR of a phase or a maintenance issue
argument-hint: [phase-number | issue-N]
---

The work item is `$0`:
- A number N → **phase N**: folder `docs/flujo/fase-N/`, branch `fase-N-<topic>`, scope from the phase's row in `docs/PROYECTO.md`.
- `issue-N` → **maintenance issue #N**: folder `docs/flujo/issue-N/`, branch `fix/issue-N-<topic>`, scope from the issue (`gh issue view N`) and the triage in `docs/flujo/issue-N/00-triage.md`. Follow "Maintenance track" in `docs/PROYECTO.md`.

Below, `<folder>` is that folder and `<item>` is `$0`.

1. Read `<folder>/04-implementacion.md` and `<folder>/05-revision-codigo-antigravity.md`. If either is missing, stop and tell the user.
2. Locate the PR with `gh pr list --head <branch>` or `gh pr view <branch>`. Review:
   - The diff (`git diff main...<branch>` or `gh pr diff`)
   - The CI status (`gh pr checks`)
   - That the PR description is complete and has no local paths or secrets
   - That findings outside the scope are recorded as GitHub issues (`gh issue list`) and linked in the PR, according to the rule in `CLAUDE.md`. If they are missing, include it in the verdict as an instruction for the developer.
   - **Issue:** that the PR body has `Fixes #N`, that the regression test exists and that `04` shows it failing before the fix, and that the change still meets the triage rules of "Maintenance track" in `docs/PROYECTO.md`.
3. Run `uv run pytest`, `uv run ruff check .` and `uv run lint-imports` (if the contracts already exist).
4. Write `<folder>/06-veredicto.md` (in English) in the format of your instructions and include the PR number and the CI status.
   - **Do not approve a PR with red CI.**
   - If there are several rounds, add a new section per round instead of deleting the previous one.

Then move to **mentor mode** (in Spanish). When you finish, tell the user: "Siguiente: `/fase-corrige <item>` con el desarrollador".
