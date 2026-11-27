# Phase 6 — Code Review (Antigravity)

> Reviewer: Antigravity. Date: 2026-11-26.
> Reviewed: PR #10 (`fase-6-providers` vs. `main`), `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-6/03-decision.md`, `docs/flujo/fase-6/04-implementacion.md`, all modified/added source, test, config, and documentation files.

## Verification

| Check | Result |
|---|---|
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 88 files already formatted |
| `uv run lint-imports` | **26 kept, 0 broken** (4 new SDK contracts + 3 updated contracts) |
| `HF_HUB_OFFLINE=1 uv run pytest tests/test_config.py tests/test_evals_records.py tests/test_providers.py tests/test_providers_errors.py tests/test_providers_wire.py` | **142 passed** in 23.5 s (offline, network blocked) |
| PR #10 CI (`gh pr checks 10`) | **4/4 pass** (`Lint and tests` on Python 3.11 and 3.12) |
| Scope & untouched layers | `tools/`, `agent/`, `wiring.py`, `mcp_server/`, `providers/nvidia_nim.py`, `docs/PROYECTO.md`, `docs/EVALS.md`, `CLAUDE.md`, CI workflow untouched |
| Secrets / local paths / PR #10 description | None found. Known issues `#6` and `#7` are linked under `## Known issues` without `Fixes` |

## Overall assessment

Clean, minimal, well-structured implementation. Every adapter in `src/autoprice_copilot/providers/` is ~30 lines, strictly confined by `import-linter`, honors `LLM_TEMPERATURE` and `LLM_TIMEOUT_SECONDS`, disables SDK retries so `agent/resilience.py` remains the single source of truth, and uses `required_setting` for explicit startup errors. `_botocore_status` in `providers/errors.py` safely guards every lookup step so the classifier can never break fallback. The wire-level tests (`tests/test_providers_wire.py`) genuinely prove tool-schema serialization, tool-call parsing, tool-result round-tripping, endpoint/region routing, and 429 retries through the real SDKs with zero new test dependencies.

There are **no blocking issues**. Three small recommended fixes tighten test isolation against shell environment variables and close one minor doc omission from `03-decision.md`.

---

## Blocking

None.

---

## Recommended

### R1. `SETTINGS = Settings(...)` runs at module import time in `tests/test_providers_wire.py`, bypassing `isolated_sdks`

- **What is wrong:** `tests/test_providers_wire.py` (lines 40–51) instantiates `SETTINGS = Settings(...)` at module scope, which executes during pytest collection *before* the `autouse` `isolated_sdks` fixture (line 301) clears `SETTINGS_ENV_VARS`.
- **Why it matters:** Any settings variable exported in the developer's shell (`LLM_TEMPERATURE`, `LLM_TIMEOUT_SECONDS`, `DEFAULT_PROVIDER`, etc.) leaks into the wire tests — or crashes pytest collection outright (reproduced locally with `LLM_TEMPERATURE=99`, which fails collection with a `ValidationError` at `tests/test_providers_wire.py:40`). This breaks the isolation promise in `isolated_sdks`'s docstring (*"No shell variables..."*).
- **Proposal:** Replace `SETTINGS` with a plain dictionary `CONFIGURED: dict[str, Any] = {...}` (the same pattern already used in `tests/test_providers.py` line 52) and construct `Settings(**CONFIGURED)` inside `serve()` once `isolated_sdks` is active.

### R2. `test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry` does not use `isolated_sdks`

- **What is wrong:** In `tests/test_providers.py` (lines 227–231), `test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry` constructs the real `ChatGoogleGenerativeAI` class without `@pytest.mark.usefixtures("isolated_sdks")`, unlike every other real-SDK test in the file.
- **Why it matters:** Because `clean_env` only clears `SETTINGS_ENV_VARS`, this test neither blocks network sockets (`block_network`) nor clears `SDK_ENV_VARS` (such as `GOOGLE_GENAI_USE_VERTEXAI`), leaving a gap against `03-decision.md` instruction 6 and `04-implementacion.md` (*"used by every real-SDK test in `test_providers.py`"*).
- **Proposal:** Decorate `test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry` with `@pytest.mark.usefixtures("isolated_sdks")`.

### R3. Add the `GOOGLE_GENAI_USE_VERTEXAI` warning under the Vertex AI section of `docs/PROVIDERS.md`

- **What is wrong:** `docs/PROVIDERS.md` warns not to export `GOOGLE_GENAI_USE_VERTEXAI` under **Google Gemini** (line 69), but omits that warning under **Google Vertex AI** (lines 112–125). `03-decision.md` instruction 7 asked for the warning under both sections.
- **Why it matters:** Google's Vertex AI documentation commonly instructs users to `export GOOGLE_GENAI_USE_VERTEXAI=true`. A user reading only the Vertex AI section might follow that guidance and silently redirect free-tier `gemini` calls (including fallback) to a billed Vertex AI endpoint.
- **Proposal:** Add one sentence under **Google Vertex AI** in `docs/PROVIDERS.md` stating not to export `GOOGLE_GENAI_USE_VERTEXAI` even if Google's docs suggest it, because the app selects Gemini vs. Vertex through `DEFAULT_PROVIDER` / `--provider`.

---

## Optional

### O1. Close mock HTTP clients in `tests/test_providers_errors.py`

- **What is wrong:** `openai_error` and `anthropic_error` (`tests/test_providers_errors.py`, lines 39–52) construct `httpx.Client` / `httpx2.Client` without closing them.
- **Why it matters:** Harmless with `MockTransport` today, but wrapping them in a `with` block avoids potential `ResourceWarning`s under stricter warning filters.
- **Proposal:** Use `with httpx.Client(...) as client:` / `with httpx2.Client(...) as client:` in those two helpers.

### O2. Clear `GOOGLE_GENAI_USE_VERTEXAI` inside the lazy-import subprocess test

- **What is wrong:** `test_requesting_gemini_loads_no_other_provider_sdk` (`tests/test_providers.py`, lines 378–391) spawns a child Python process that inherits `os.environ`, including `GOOGLE_GENAI_USE_VERTEXAI` if set in the shell.
- **Why it matters:** Minor — the lazy-import assertion still holds, but the child would initialize Vertex instead of Gemini Developer API if the variable is exported.
- **Proposal:** Add `import os; os.environ.pop('GOOGLE_GENAI_USE_VERTEXAI', None)` to the inline script (or pass a cleaned `env` to `subprocess.run`).
