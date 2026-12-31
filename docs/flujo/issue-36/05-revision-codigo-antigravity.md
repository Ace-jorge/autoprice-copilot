# Issue #36 — Code review (Antigravity)

**Reviewed:** PR [#39](https://github.com/Ace-jorge/autoprice-copilot/pull/39) (`fix/issue-36-openai-reasoning-effort` against `main`, commits `995b50e`..`73d38aa`), `docs/flujo/issue-36/03-decision.md`, and `docs/flujo/issue-36/04-implementacion.md`, against `docs/PROYECTO.md` and `CLAUDE.md`.

**Checks run independently:**
- `uv run ruff check .`: All checks passed.
- `uv run ruff format --check .`: 97 files already formatted.
- `uv run lint-imports`: 34 contracts kept, 0 broken.
- `uv run pytest tests/test_providers_wire.py tests/test_providers.py tests/test_config.py`: 116 passed.
- CI on PR #39 (`Lint and tests (Python 3.11)` and `Lint and tests (Python 3.12)`): both green.
- Verified no secrets, absolute/local paths, dead code, or remaining stale "mock-only" references for OpenAI across the diff and PR description.

**Summary:** Clean, minimal implementation that follows `03-decision.md` point by point. Only `config.py` and `providers/openai.py` change in `src/`; `NO_REASONING` and `REASONING_BY_DEFAULT_PREFIX` avoid magic strings, `_temperature()` is 8 lines and easy to explain, case-insensitive matching aligns with `langchain-openai`, the regression test checks both requests of a full agent turn over the Responses API format with real key-absence assertions, and PR #39 includes `Fixes #36`, documents the unset default vs. the issue's expectation, and links `#37` and `#38` under "Known issues" without `Fixes`.

## Blocking

None.

## Recommended

None.

## Optional

1. **Guard against `"reasoning": null` and check for stray `"reasoning_effort"` in `tests/test_providers_wire.py`.**
   - **What is wrong:** In `OpenAIResponsesWire.answer` (line 183), `request.get("reasoning", {}).get("effort")` raises `AttributeError` if a payload ever sends `"reasoning": null` instead of omitting `"reasoning"`, and `test_gpt_6_turn_sends_temperature_only_when_the_model_does_not_reason` (line 500) projects only `("temperature", "reasoning")` from the request body.
   - **Why it matters:** Low impact today because `langchain-openai` 1.8.5 omits `None` fields and translates `reasoning_effort` into `reasoning` for `/v1/responses`, and an `AttributeError` would still fail the test. Including `"reasoning_effort"` in the projected keys and writing `(request.get("reasoning") or {}).get("effort")` would also catch an SDK upgrade that sends `"reasoning": null` or leaves `"reasoning_effort"` untranslated on `/v1/responses`.
   - **Proposal:** Not worth a correction round on its own; keep in mind if `OpenAIResponsesWire` is touched later.
