# Issue #38 — Code review (Antigravity)

**Reviewed:** PR [#42](https://github.com/Ace-jorge/autoprice-copilot/pull/42) (`fix/issue-38-nvidia-tool-call-history` against `main`, commits `87f2b2b`..`e6ae6ca`), `docs/flujo/issue-38/03-decision.md`, and `docs/flujo/issue-38/04-implementacion.md`, against `docs/PROYECTO.md` and `CLAUDE.md`.

**Checks run independently:**
- `uv run ruff check .`: All checks passed.
- `uv run ruff format --check .`: 97 files already formatted.
- `uv run lint-imports`: 34 contracts kept, 0 broken.
- `uv run pytest tests/test_providers_wire.py -k nvidia`: 6 passed, 12 deselected (with network blocked by `isolated_sdks`).
- `git diff --check main...HEAD`: clean.
- CI on PR #42 (`Lint and tests (Python 3.11)` and `Lint and tests (Python 3.12)`): both green.
- Verified no secrets, local/absolute paths, or dead code across the diff, commits, and PR description.

**Summary:** Minimal, well-structured fix that follows every instruction in `03-decision.md`. Only `src/autoprice_copilot/providers/nvidia_nim.py` changes in `src/`: `StandardToolCallsChatNVIDIA._generate` delegates to `_with_openai_tool_calls`, which returns non-AI messages, call-less messages, and NVIDIA's own messages (truthy `additional_kwargs["tool_calls"]`) untouched, and builds a new `additional_kwargs` dict (without `function_call`, valid calls first with `ensure_ascii=False`, invalid calls second with `"{}"` and `name or ""`, keeping `call["id"]`) via `model_copy(update=...)`. The regression tests in `tests/test_providers_wire.py` are especially strong: distinct prices per car in opposite order to the question verify car-to-price pairing, the `Citroën` accent check proves NVIDIA's own messages are not reconverted, and the serialized `dumpd` snapshot proves LangGraph memory (including `function_call` and thought signatures) is never mutated. PR #42 includes `Fixes #38` and links `#41` under "Known issues" without `Fixes`.

## Blocking

None.

## Recommended

None.

## Optional

1. **Tighten `NvidiaWire.answer` JSON-object validation (`tests/test_providers_wire.py`, lines 425-431).**
   - **What is wrong:** `NvidiaWire.answer` validates `call["function"]["arguments"]` with `json.loads(...)`, which accepts non-object JSON strings (such as `"[]"`) and raises `TypeError` (rather than returning HTTP 400) if `arguments` is `None`.
   - **Why it matters:** Low impact today — any buggy `None` value would still fail the test loudly, and the test suite checks exact argument strings anyway — but checking `isinstance(json.loads(args), dict)` and catching `(ValueError, TypeError)` would mirror NVIDIA's "must be a valid JSON object string" 400 error even more closely.
   - **Proposal:** Not worth a correction round on its own; keep in mind if `NvidiaWire` is updated later (for example, when working on `#41`).
