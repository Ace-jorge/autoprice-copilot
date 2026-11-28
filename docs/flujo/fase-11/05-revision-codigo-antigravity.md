# Phase 11 — Code review

> Reviewer: Antigravity.
> Reviewed: branch `fase-11-model-spelling` (`27d045e`) against `main` (`0439786`), PR #27, `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-11/03-decision.md`, `docs/flujo/fase-11/04-implementacion.md`, `src/autoprice_copilot/tools/listings.py`, `tests/test_tools_listings.py`, `docs/EVALS.md`, `evals/results/run-4/`, `evals/results/*.jsonl`, `README.md`, `README.es.md`, `docs/explicaciones/fase-11.md`, and open GitHub issues #7, #16, #20, #26.

The implementation carries out every instruction of `03-decision.md` (including R1, R2, R3, O1, O2, and the coordinator's three binding notes) cleanly and stays strictly within Phase 11's scope (`docs/PROYECTO.md`, line 223). Only `src/autoprice_copilot/tools/listings.py` changes in `src/`, all 28 new regression test cases were committed before the fix with zero modifications to existing tests, CI is green on Python 3.11 and 3.12, `#26` was opened as an `enhancement` issue and linked under "Known issues" in PR #27 and both READMEs, and PR #27 uses `Fixes #20` without any closing keyword before another issue number.

### Independent checks run during review

- `git diff --stat main...HEAD`: 15 files changed across 7 small Conventional Commits (`8e034d5` → `27d045e`), with `75269c1` (tests) preceding `6fcc1c9` (fix). In `src/`, only `src/autoprice_copilot/tools/listings.py` changed (`schema.py`, `config.py`, `wiring.py`, `data/`, `pricing/`, `providers/`, `rag/`, `tools/models.py`, `agent/`, `mcp_server/`, `api/`, `evals/preguntas.yaml`, `scripts/run_evals.py`, `pyproject.toml`, and `docs/DATOS.md` untouched).
- `uv run ruff check .`: all checks passed; `uv run ruff format --check .`: 97 files already formatted.
- `uv run lint-imports`: 34 contracts kept, 0 broken.
- `uv run pytest tests/test_tools_listings.py -v`: 55 passed in 0.21 s (27 existing cases untouched + 28 new cases; `git diff main...HEAD -- tests/test_tools_listings.py` removes 0 lines).
- GitHub Actions CI on PR #27 (`gh pr view`): all 4 jobs (`Lint and tests (Python 3.11)` and `(Python 3.12)`) passing.
- Archive integrity: `evals/results/run-4/gemini.jsonl` and `nvidia_nim.jsonl` are byte-for-byte identical to `main:evals/results/*.jsonl`.
- Report integrity: `docs/EVALS.md`'s auto-generated block matches `render_report(records, cases)` byte-for-byte over all 120 run-5 records (`60` Gemini `gemini-3.5-flash-lite`, `60` NVIDIA `nvidia/nemotron-3.5-lightning-30b-a3b`, prompt `c261f27c47a9`, `24` `search_similar_listings` calls total).
- Diff, PR, and issue hygiene: 0 secrets and 0 local absolute paths found across `git diff main...HEAD` and PR #27's body; `gh issue list --state open` shows #7, #16, #20, and #26 open; PR #27 has `Fixes #20` and lists #7, #16, and #26 under "Known issues" without closing keywords.

---

## Blocking

None.

- **Architecture & dependency rules:** Only `src/autoprice_copilot/tools/listings.py` changes in `src/`, adding only `itertools.pairwise` from the standard library. No adapter, port, wiring, configuration, or entry-point module is touched, `CarFeatures`/`CarListing`/`PriceModel` and RAG citation/"I don't know" behavior remain intact, and all 34 `import-linter` contracts pass.
- **Correctness, clean code & principles:**
  - `_glues` (`listings.py`, lines 68–73) is a single clear expression (`"." not in left and "." not in right and left[-1].isdigit() != right[0].isdigit()`) with a docstring explaining why decimals never glue (#6).
  - `_matches` (`listings.py`, lines 49–65) is 17 lines including docstring, guards `if not requested: return False`, glues adjacent pairs on both sides via `pairwise`, lets each requested word be covered alone or glued to its left or right neighbour, and documents why adjacency is required ("S3" / "Q3 45 S line").
  - `_tokens` (`listings.py`, lines 76–87) preserves `_TOKEN` and NFKD accent removal verbatim while returning `list[str]` in order.
  - KISS/DRY/SOLID S: one `_matches` serves both make and model in the single tool implementation shared by the agent, MCP server, and API, with no new module, library, or setting.
- **Tests:** 28 offline arrange-act-assert test cases in `tests/test_tools_listings.py` (lines 255–391) cover both directions (`"CX5"`/`"CX 5"` ↔ `"CX-5"`, `"Mazda 3"`/`"Mazda-3"` ↔ `"Mazda3"`, `"335i"` ↔ `"335 i"`, `"ID4"` ↔ `"ID.4"`), accent + variant composition (`"Coupé 335i"` → `"Coupe 335 i"`), #6 displacement guards, adjacency/order guards (`"S3"`, `"M5"`, `"A4"`), median isolation, whole-number non-prefix matching (`"CX5"` ✗ `"CX-50"`), and partial-coverage rejection (`"Mazda 3 Turbo"` ✗ `"Mazda3 i Touring"`, `"CX-5 Turbo"` ✗ `"CX5 Touring"`).
- **Evaluation & documentation:** Run 5 is archived/labelled without rewriting prior runs, the 5.0-point tie under manual corrections (decided at step 3 by p95 latency, keeping `DEFAULT_PROVIDER=gemini`) is reported honestly without altering the pre-declared decision rule, and `README.md`, `README.es.md`, and `docs/explicaciones/fase-11.md` are consistent and accurate.

---

## Recommended

None.

---

## Optional

### O1. Update the stale inline comment on the empty-input guard in `search_similar_listings`

- **Where:** `src/autoprice_copilot/tools/listings.py`, lines 26–28 (`search_similar_listings`).
- **What is wrong:** Line 27 says `# Nothing to look for: without this, "?" would match everything.` That was true when matching used `set() <= set(...)`, which evaluates to `True`, whereas `_matches` now explicitly returns `False` for an empty `requested` list (lines 57–58). Without the early return, `"?"` would still match nothing—it would just iterate over all listings unnecessarily.
- **Why it matters:** Keeps comments strictly accurate for anyone reading `listings.py` in isolation.
- **Proposal:** Reword the comment to `# Nothing to look for: skip scanning the listings.` (only if touching the file again; not worth a correction round on its own).

### O2. Avoid listing `"CX-5"` among models sent to `search_similar_listings` in run 5's prose

- **Where:** `docs/EVALS.md` (line 365) and `docs/explicaciones/fase-11.md` (line 130).
- **What is wrong:** Both sentences list `"CX-5"` alongside `"Wrangler"`, `"Huracán"`, and `"RAV4"` as examples of models sent in the 24 evaluated `search_similar_listings` calls, whereas `precio-cx5-millas` calls only `estimate_price` in runs 4 and 5 (the 24 `search_similar_listings` calls come from `comparacion-wrangler`, `comparacion-ficticio-vortex`, `comparacion-huracan-2020`, and `mixta-rav4-precio-y-anuncios`: `"Wrangler"`, `"Nébula"`, `"Huracán"`/`"Huracan"`, `"RAV4"`).
- **Why it matters:** Minor factual precision against the run-5 argument table in `docs/EVALS.md` (lines 214–225) and the Run 3 note on line 427.
- **Proposal:** Replace `"CX-5"` with `"Nébula"` (or simply list `"Wrangler", "Nébula", "Huracán", "RAV4"`) if those docs are edited again.
