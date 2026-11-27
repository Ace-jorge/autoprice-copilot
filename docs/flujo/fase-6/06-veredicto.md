# Phase 6 — Coordinator verdict on the code

## Round 1 (2026-11-26)

> Coordinator: Claude Code (`--agent coordinador`).
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-6/01-plan.md` to `05-revision-codigo-antigravity.md`, the full diff `main...fase-6-providers` (adapters, `config.py`, `errors.py`, tests, contracts, `.env.example`, `docs/PROVIDERS.md`, both READMEs) and the PR description.

### 1. Verdict

**APPROVED WITH CHANGES.**

The production code does what the plan and `03-decision.md` asked, with no blocking issue:

- Five adapters of 27–36 lines, each the only importer of its SDK (enforced by 4 new contracts, each broken on purpose and detected).
- `tools/`, `agent/`, `wiring.py` and `mcp_server/` are unchanged (checked in the diff stat). That is the evidence for the "O" of SOLID.
- Every SDK makes a single attempt and gets `LLM_TIMEOUT_SECONDS` (except `ChatNVIDIA`). The agent stays the only place that retries and counts rate limits.
- `_botocore_status` checks every step and can never raise inside the agent's error handling.
- The Anthropic temperature restriction was checked at the moment it happens (call time, 0 HTTP requests) and locked with a test that goes through the real fallback.
- The network guard (`connect`, `connect_ex`, `getaddrinfo`) is used by the real-SDK tests. `test_bedrock_and_vertex_build_without_cloud_credentials` passes with it, which proves that building the AWS and Google clients does not reach the metadata services.
- The wire tests assert on what the SDK parsed and sent, not on the fake. The report shows they fail when the code is broken (SDK retries, a wrong region, the botocore rule removed).
- `docs/PROVIDERS.md` and both READMEs state honestly that the five new providers were never called live.

The changes are four small items on test isolation and one sentence of documentation. None touches `src/`. For that reason this verdict does **not** need a new review round. See "How `/fase-corrige` applies this verdict" at the end of section 4.

### 2. PR, CI and local verification

| What | Result |
|---|---|
| PR | **#10** `fase-6-providers` → `main`, open, head `3d61c43` (the local branch matches `origin`) |
| CI (`gh pr checks 10`) | **Green**: `Lint and tests` on Python 3.11 and 3.12, pass in both runs (4/4) |
| `HF_HUB_OFFLINE=1 uv run pytest` | **475 passed** in 85.1 s |
| `uv run ruff check .` | **All checks passed!** |
| `uv run ruff format --check .` | **88 files already formatted** |
| `uv run lint-imports` | **26 kept, 0 broken** |
| PR description | Complete: summary, technologies, how to test, flow docs, results, notes on dependencies and on Vertex. No local paths, no secrets (diff and body scanned for user paths and key patterns: none) |
| Issues | No new out-of-scope finding in this phase. #6 and #7 are linked under "Known issues" without `Fixes`, as `CLAUDE.md` asks |
| Scope | No file of a future phase; `docs/PROYECTO.md`, `docs/EVALS.md`, `CLAUDE.md`, `.claude/`, `.agents/` and CI untouched |

### 3. Table of the reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| R1. `SETTINGS = Settings(...)` at module level in `tests/test_providers_wire.py` runs before `isolated_sdks` | **Accepted** | Checked (lines 40–51). Explicit kwargs win over the environment, but the fields not passed (`LLM_TEMPERATURE`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_ATTEMPTS`…) are read from the shell during collection. A wrong variable breaks collection for the whole file, and a valid one changes what the tests send. The rest of the suite already uses the `CONFIGURED` dict pattern. |
| R2. `test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry` builds the real class without `isolated_sdks` | **Accepted** | Checked (line 227). The test comes from phase 4, but instruction 6 of `03-decision.md` asks for the guard in every real-SDK test, and `04-implementacion.md` says it is used by "every real-SDK test". One decorator makes the report true. It also matters for R4 of the plan: with `GOOGLE_GENAI_USE_VERTEXAI=true` in the shell, this test would build a Vertex client. |
| R3. `GOOGLE_GENAI_USE_VERTEXAI` warning missing under Vertex AI in `docs/PROVIDERS.md` | **Accepted** | Instruction 7 of `03-decision.md` said "under Gemini and Vertex". Google's own Vertex docs tell users to export that variable, so the Vertex section is exactly where a reader needs the warning. |
| O1. Close the `httpx` / `httpx2` clients in `tests/test_providers_errors.py` | **Rejected** | `MockTransport` opens no socket and holds no resource. There is no warning today, and the suite does not turn warnings into errors. A `with` block around a helper that returns an error object adds lines and nothing else (YAGNI). |
| O2. The lazy-import subprocess inherits `GOOGLE_GENAI_USE_VERTEXAI` from the shell | **Accepted** | Same reason as R2: with that variable set, the child process builds a Vertex client and may look for Google Cloud credentials. The test should not depend on the shell. Passing a cleaned `env` to `subprocess.run` is one line and keeps the inline script unchanged. |

#### Coordinator's own observations (no change requested)

- **`docs/PROYECTO.md` still lists `langchain_google_vertexai` among the confined libraries.** That is correct for the developer (only the user edits the spec). The coordinator reports it to the user. It is not an instruction for this PR.
- **`_http_status` returns `_botocore_status(error) or _nvidia_status(error)`.** A status of `0` would be treated as "no status". HTTP has no status 0, so it does not matter, and the code is clearer than an explicit `is not None` chain. Accepted as is.
- **No example model ID for Bedrock and Vertex in the guide.** The developer could not confirm one with tool use and did not invent one. That matches the spirit of the spec ("no invented data"). Accepted.

### 4. Instructions for the developer

1. **R1.** In `tests/test_providers_wire.py`, replace the module-level `SETTINGS = Settings(...)` with a plain dict (for example `CONFIGURED: dict[str, Any] = {...}`, the same values). Build `Settings(**CONFIGURED)` inside `serve()`, so it runs after the autouse `isolated_sdks` fixture. Verify: with `LLM_TEMPERATURE=99` exported in the shell, `uv run pytest tests/test_providers_wire.py` collects and passes 8 tests. Paste that output.
2. **R2.** Add `@pytest.mark.usefixtures("isolated_sdks")` to `test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry` in `tests/test_providers.py`. Then check that every test in that file that builds a real SDK class (not `RecordingChatModel`) uses `isolated_sdks` or `isolate_provider_sdks`. List them in the report.
3. **O2.** In `test_requesting_gemini_loads_no_other_provider_sdk`, pass `env=` to `subprocess.run`. The env is a copy of `os.environ` without the names in `SETTINGS_ENV_VARS` and `SDK_ENV_VARS` (from `tests/fakes.py`). Do not edit the inline script. Verify: with `GOOGLE_GENAI_USE_VERTEXAI=true` exported, the test passes.
4. **R3.** In `docs/PROVIDERS.md`, under "Google Vertex AI", add one sentence: do not export `GOOGLE_GENAI_USE_VERTEXAI` even if Google's documentation suggests it. The app picks Vertex with `DEFAULT_PROVIDER` / `--provider vertex`, and the variable would also send `gemini` calls to the billed Vertex endpoint.
5. **Report.** Add "Corrections (round 1)" at the end of `04-implementacion.md`. Include what changed and the outputs of instructions 1 and 3, plus `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports`.
6. **Do not change anything else.** O1 is rejected. `src/` does not change in this round.

**How `/fase-corrige` applies this verdict:** it follows the **APPROVED** path, with these instructions as the pre-merge tasks (step 0). The order is:

1. Apply instructions 1–6.
2. Commit, including `05` and `06` unmodified.
3. Push to the same PR.
4. Wait for green CI (`gh pr checks 10 --watch`).
5. Merge with `gh pr merge --merge --delete-branch`.

If any instruction cannot be done, or CI is red, stop and tell the user; do not merge. No new `/revisa-codigo` round is needed, because the changes are in tests and docs only and CI verifies them.

### 5. Out of scope

- Calling any of the five new providers live, or evaluating them with `run_evals.py`. `docs/EVALS.md` and `DEFAULT_PROVIDER` / `FALLBACK_PROVIDER` do not change.
- Per-provider temperature, Entra ID, AWS or Google credential fields in `Settings`, `base_url` options, and providers beyond the seven in the spec.
- Optional extras for the SDKs and the Docker image size (phase 7, if needed).
- Editing `docs/PROYECTO.md` (the confined-library list is the user's decision).
- O1 (closing the mock HTTP clients).
- Issues #6 and #7 (they stay open).
- FastAPI, Streamlit, Docker and the final README with diagram and GIF (phase 7).
