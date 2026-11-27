---
description: Coordinator — gives the verdict on a phase's code and PR
argument-hint: [phase-number]
---

Review the code of **phase $0**:

1. Read `docs/flujo/fase-$0/04-implementacion.md` and `docs/flujo/fase-$0/05-revision-codigo-antigravity.md`. If either is missing, stop and tell the user.
2. Locate the phase's PR with `gh pr list --head <branch>` or `gh pr view <branch>`. Review:
   - The diff (`git diff main...<branch>` or `gh pr diff`)
   - The CI status (`gh pr checks`)
   - That the PR description is complete and has no local paths or secrets
   - That findings outside the scope of the phase are recorded as GitHub issues (`gh issue list`) and linked in the PR, according to the rule in `CLAUDE.md`. If they are missing, include it in the verdict as an instruction for the developer.
3. Run `uv run pytest`, `uv run ruff check .` and `uv run lint-imports` (if the contracts already exist).
4. Write `docs/flujo/fase-$0/06-veredicto.md` (in English) in the format of your instructions and include the PR number and the CI status.
   - **Do not approve a PR with red CI.**
   - If there are several rounds, add a new section per round instead of deleting the previous one.

Then move to **mentor mode** (in Spanish). When you finish, tell the user: "Siguiente: `/fase-corrige $0` con el desarrollador".
