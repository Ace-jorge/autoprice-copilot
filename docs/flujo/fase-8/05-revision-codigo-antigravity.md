# Phase 8 — Technical review of the code

## Round 1

> Reviewer: Antigravity.
> Reviewed: PR #17 (`fase-8-rag-index-reproducibility` vs `main`, 12 files, +1,480 / −26), `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-8/03-decision.md` (including Addendum 1 §A1–A7), `docs/flujo/fase-8/04-implementacion.md`, `src/autoprice_copilot/config.py`, `tests/test_config.py`, `.env.example`, `scripts/check_retrieval.py`, `docs/DATOS.md`, `README.md`, `README.es.md`, `docs/explicaciones/fase-8.md`, and open GitHub issues (`#6`, `#7`, `#13`, `#15`, `#16`).
> Verification run by reviewer:
> - `uv run ruff check .` → `All checks passed!`
> - `uv run ruff format --check .` → `97 files already formatted`
> - `uv run lint-imports` → `Contracts: 34 kept, 0 broken.` (93 files, 226 dependencies)
> - `uv run pytest tests/test_config.py tests/test_rag_chroma_store.py tests/test_rag_documents.py tests/test_rag_embeddings.py` → `85 passed in 17.62s` (includes all 53 tests in `tests/test_config.py`, 4 new)
> - `gh pr checks 17` → `4/4 pass` (`Lint and tests` on Python 3.11 and 3.12, full 508-test suite)
> - Diff scan across all changed files and PR #17 body → no secrets, API keys, or local host paths (`<path-to-repo>` and `<scratch>` used throughout)
> - `git diff --stat main...HEAD` → 12 files, every file strictly inside Addendum 1 §A5

## Blocking

None.

All instructions from `docs/flujo/fase-8/03-decision.md` and Addendum 1 are implemented cleanly, minimally, and in full compliance with `docs/PROYECTO.md` and `CLAUDE.md`. Below is the explicit verification of the five points mandated by Addendum 1 §A6, plus the general code-review checks:

1. **Investigation evidence (`04-implementacion.md` §3–§4 and §9.4):** Solid single-variable isolation. Comparing the fresh host index against `data/chroma` (max vector difference `0.000e+00`) and against the image index via `docker create`/`cp`/`rm` with `id`-aligned rows (identical ids, documents, metadatas, and collection metadata; max vector difference `5.960e-08`; zero ranking differences across all 20 fixed questions and all 6 captured Gemini queries without `--env-file`) rules out index divergence. Contrasting §3.5 (API container with `--env-file .env`, where the exact same query produced `tipos-de-combustible`) against §3.6 (same query without `--env-file`, identical results), followed by inspecting non-secret `Settings` and reproducing the exact container sources and the broken "I don't know" threshold (`0.853 >= 0.85` on question 14) with `-e 'EMBEDDING_QUERY_PREFIX="query: "'`, isolates the quoted prefix cleanly. Post-fix verification (§9.4) confirms fail-fast rejection, identical index/deployment diffs, matching API replay sources for both overlapping queries, and question 14 back at `0.821`.
2. **Option A (`src/autoprice_copilot/config.py`, lines 15–17, 94–101, 117–128):** `_prefix_is_not_quoted` rejects only values starting with `QUOTE_CHARACTERS = ('"', "'")` on `embedding_query_prefix` and `embedding_document_prefix`, while accepting unquoted custom prefixes with trailing spaces (`"consulta: "`) and preserving `env_ignore_empty=True` defaults. Its `ValueError` names the uppercase variable, prints `repr(value)`, explains that `docker run --env-file` passes quotes literally, and instructs the user to remove the quotes or delete the line from `.env`. `config.py` continues to import nothing from the project.
3. **Option C (`tests/test_config.py`, lines 29–32, 323–345):** Written before Option B and verified to fail on the old `.env.example`, naming both `EMBEDDING_QUERY_PREFIX` and `EMBEDDING_DOCUMENT_PREFIX` (`04-implementacion.md` §9.3). Tests both main and error paths offline with no network or keys.
4. **README upgrade and Docker notes (`README.md` and `README.es.md`, lines 107, 127, 130, 277, 295–296):** Both READMEs are in sync, clearly warn that `docker run --env-file` passes quotes literally and that the e5 prefixes must not be set, and tell users with a pre-Phase-8 `.env` to delete `EMBEDDING_QUERY_PREFIX` and `EMBEDDING_DOCUMENT_PREFIX`. PR #17 also includes a clear "How to upgrade" section.
5. **Scope (`03-decision.md` §A5):** Only the authorized files changed (`.env.example`, `README.md`, `README.es.md`, `docs/DATOS.md`, `docs/explicaciones/fase-8.md`, `docs/flujo/fase-8/*`, `scripts/check_retrieval.py`, `src/autoprice_copilot/config.py`, `tests/test_config.py`). `rag/`, `wiring.py`, `tools/`, `agent/`, `Dockerfile`, `.gitattributes`, `data_docs/`, `evals/`, and `docs/EVALS.md` are untouched.
6. **Script, docs, explanation, and issues:**
   - `scripts/check_retrieval.py` stays on the `Retriever` port (`Settings`, `RetrievedChunk`, `build_retriever`), queries each question once, prints one field kind per line (including both prefixes with `repr` and `top_k`), catches `metadata.PackageNotFoundError` specifically, and outputs 3-decimal calibration + 4-decimal diffable top-k.
   - `docs/DATOS.md` accurately credits `uv run --env-file` (not `pydantic-settings`) for stripping quotes on the host, never calls host-vs-image indexes "bit-identical", documents both Index and Deployment modes, and includes line-ending-safe `diff` and PowerShell 5 UTF-8 guidance.
   - `docs/explicaciones/fase-8.md` is clear, plain Spanish, matches the real code snippets, and includes "Arquitectura y principios en esta fase" plus interview Q&As.
   - Out-of-scope findings `#15` (CRLF) and `#16` (LLM query variability) are opened with the `enhancement` label and linked under "Known issues" in PR #17 alongside `#6` and `#7`; only `#13` uses `Fixes #13`.

## Recommended

None.

## Optional

### O1. Broaden the failure message in `test_env_example_values_read_the_same_with_uv_and_docker`

- **Where:** `tests/test_config.py`, line 345.
- **What is wrong:** The assertion message reads `"Write these .env.example values without quotes: {problems}"`, while `_reads_differently_with_uv_and_docker` (lines 328–332) and line 341 check four failure modes: malformed `NAME=value`, quotes, leading/trailing whitespace, and ` #` inline comments.
- **Why it matters:** If a future contributor adds a trailing space or an inline ` #` comment to `.env.example`, the failure message will mention only quotes.
- **Proposal:** Reword the assertion message to cover all checked rules (for example, `"These .env.example entries will not read the same in uv and Docker (plain NAME=value, no quotes, surrounding spaces or ' #' comments): {problems}"`).

### O2. Note omitting `--env-file .env` on the host in Index mode (`docs/DATOS.md`)

- **Where:** `docs/DATOS.md`, lines 268–271 (and PR #17 "How to test it").
- **What is wrong:** Line 271 shows `uv run --env-file .env python scripts/check_retrieval.py > host.txt` as the host command for both modes, while the Index mode container command (line 268) runs *without* `--env-file .env`.
- **Why it matters:** If a user sets a non-default `RAG_TOP_K` or `RAG_MIN_SCORE` in `.env`, running Index mode with `--env-file .env` on the host and without it in the container will produce a spurious diff.
- **Proposal:** Add a short parenthetical in `docs/DATOS.md` line 271 noting to omit `--env-file .env` on the host when running Index mode (so both sides use code defaults), and keep `--env-file .env` on both sides for Deployment mode.

### O3. Clarify the comment in `Settings._prefix_is_not_quoted`

- **Where:** `src/autoprice_copilot/config.py`, line 120.
- **What is wrong:** The comment says `# Fail at startup: a quoted prefix would only lower the retrieval scores, silently.`, whereas `04-implementacion.md` §4 showed that the quoted prefix lowered scores of covered questions *and raised* scores of uncovered questions (pushing question 14 from `0.821` to `0.853`, which broke "I don't know").
- **Why it matters:** Minor accuracy nit in a comment explaining *why*; `docs/DATOS.md` line 260 already phrases this accurately ("it only moves scores").
- **Proposal:** Replace `"lower"` with `"shift"` (or `"distort"`) in line 120.
