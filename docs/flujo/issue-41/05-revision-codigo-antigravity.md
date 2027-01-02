# Issue #41 — Code review (Antigravity)

**Reviewed:** PR [#44](https://github.com/Ace-jorge/autoprice-copilot/pull/44) (`fix/issue-41-nvidia-malformed-calls` against `main`, commits `8411344`..`5c4accd`), `docs/flujo/issue-41/00-triage.md`, `01-plan.md`, `03-decision.md`, and `04-implementacion.md`, against `docs/PROYECTO.md` and `CLAUDE.md`.

**Checks run independently:**
- `uv run ruff check .`: All checks passed.
- `uv run ruff format --check .`: 97 files already formatted.
- `uv run lint-imports`: 34 contracts kept, 0 broken.
- `uv run pytest tests/test_providers_wire.py -k nvidia`: 17 passed, 12 deselected (with network blocked by `isolated_sdks`).
- `git diff --check main...HEAD`: clean.
- CI on PR #44 (`Lint and tests (Python 3.11)` and `Lint and tests (Python 3.12)`): both green.
- Verified issue [#43](https://github.com/Ace-jorge/autoprice-copilot/issues/43) is open with label `bug`, and verified no secrets, local/absolute paths, or dead code across the diff, commits, and PR description.

**Summary:** Clean, well-tested extension of #38 that satisfies every instruction in `03-decision.md`. Only `src/autoprice_copilot/providers/nvidia_nim.py` changes in `src/`: `_with_openai_tool_calls` keeps healthy NVIDIA messages untouched, strips unreadable raw `tool_calls` cleanly when LangChain parsed none (avoiding an empty `tool_calls: []` key and orphan calls), and reuses the single conversion mechanism with `allow_nan=False` and `ensure_ascii=False`. `_is_accepted` and `_arguments_json` are small, single-purpose, and never raise. The 11 new wire cases cover all malformed and unreadable shapes observed live (including mixed valid + cut calls and the `object-arguments` orphan-call failure rather than a synthetic 400), preserve all 6 tests from #38 untouched, and confirm memory immutability and raw-argument bookkeeping. The live check is reported honestly, including the 1-of-8 `incomplete` `NaN` turn. PR #44 includes `Fixes #41` and links `#43` under "Known issues" without `Fixes`.

## Blocking

None.

## Recommended

None.

## Optional

1. **Minor defensive edge cases in `_with_openai_tool_calls` (`src/autoprice_copilot/providers/nvidia_nim.py`, lines 74-75 and 95-100).**
   - **What is wrong:** `all(_is_accepted(call) for call in own_calls)` assumes `additional_kwargs["tool_calls"]` is iterable (if a non-iterable value were ever placed there, `TypeError` would escape outside `_is_accepted`), and `_is_accepted` relies on `json.loads` rejecting non-string types (which accepts `bytes` in Python).
   - **Why it matters:** Purely theoretical for `ChatNVIDIA` responses, because `response.json()` only yields JSON types (`list`, `dict`, `str`, etc., never `bytes`) and the SDK stores a `list` under `"tool_calls"`.
   - **Proposal:** Not worth a correction round on its own; only worth keeping in mind if this helper is ever fed hand-constructed messages from outside JSON decoding.
