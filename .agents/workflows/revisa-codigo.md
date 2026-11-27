---
description: Reviews the current phase's code and writes 05-revision-codigo-antigravity.md
---

1. Identify the phase. If the user wrote a number (for example "/revisa-codigo 2"), use that one. If not, use the phase with the highest number that has `04-implementacion.md`.
2. Read `docs/PROYECTO.md` and `docs/flujo/fase-N/04-implementacion.md`. If `06-veredicto.md` exists, read it too: it is a round of corrections.
3. Review the phase PR's diff against `main` (`git diff main...<branch>`). Look at:
   - That tests cover the main path and at least one error case
   - That the LLM and the downloads are mocked in the tests
   - Error handling when the LLM calls a tool badly or returns something unexpected
   - That there are no secrets, absolute paths or dead code (not in the PR description either)
   - That the app only uses `CarFeatures`/`CarListing` and `PriceModel`, and that `PriceModel` receives `CarFeatures` (no price)
   - That the RAG cites sources and answers "I don't know" when it finds nothing relevant
   - That the code can be explained: no unnecessary abstractions
   - Dependency rules: imports allowed per layer and external libraries confined to their adapter (if it exists, run `uv run lint-imports`)
   - Principles: DRY without premature abstractions, SOLID (above all S and D) and clean code (type hints, names, short functions, explicit errors, `logging`, no magic numbers)
4. Write `docs/flujo/fase-N/05-revision-codigo-antigravity.md` (in English) in the format of the reviewer rule. If it is a round of corrections, add a new section "Round X" instead of deleting the previous one.
5. Do not modify any other file. When you finish, tell the user: "Revisión de código lista. Siguiente: `/coord-codigo N` con el coordinador".
