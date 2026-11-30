---
description: Reviews the code of the current phase or maintenance issue and writes 05-revision-codigo-antigravity.md
---

1. Identify the work item. If the user wrote one (for example "/revisa-codigo 2" or "/revisa-codigo issue-21"), use that one: a number N is folder `docs/flujo/fase-N/`, `issue-N` is folder `docs/flujo/issue-N/`. If not, use the most recently modified folder in `docs/flujo/` that has `04-implementacion.md`.
2. Read `docs/PROYECTO.md` and `04-implementacion.md` of that folder. If `06-veredicto.md` exists, read it too: it is a round of corrections.
3. Review the PR's diff against `main` (`git diff main...<branch>`). Look at:
   - That tests cover the main path and at least one error case
   - That the LLM and the downloads are mocked in the tests
   - Error handling when the LLM calls a tool badly or returns something unexpected
   - That there are no secrets, absolute paths or dead code (not in the PR description either)
   - That the app only uses `CarFeatures`/`CarListing` and `PriceModel`, and that `PriceModel` receives `CarFeatures` (no price)
   - That the RAG cites sources and answers "I don't know" when it finds nothing relevant
   - That the code can be explained: no unnecessary abstractions
   - Dependency rules: imports allowed per layer and external libraries confined to their adapter (if it exists, run `uv run lint-imports`)
   - Principles: DRY without premature abstractions, SOLID (above all S and D) and clean code (type hints, names, short functions, explicit errors, `logging`, no magic numbers)
   - **Issue:** that the PR body has `Fixes #N`, that the regression test exists and fails without the fix, and that the change stays inside the issue
4. Write `05-revision-codigo-antigravity.md` (in English) in that folder, in the format of the reviewer rule. If it is a round of corrections, add a new section "Round X" instead of deleting the previous one.
5. Do not modify any other file. When you finish, tell the user: "Revisión de código lista. Siguiente: `/coord-codigo <item>` con el coordinador".
