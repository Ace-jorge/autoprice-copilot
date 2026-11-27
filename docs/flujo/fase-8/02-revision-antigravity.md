# Phase 8 — Technical review of the plan

> Reviewer: Antigravity.
> Reviewed: `docs/flujo/fase-8/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `pyproject.toml`, `Dockerfile`, `.gitattributes`, `docs/DATOS.md`, `README.md`, `scripts/check_retrieval.py`, `scripts/build_index.py`, `src/autoprice_copilot/config.py`, `wiring.py`, `rag/` (`base.py`, `chroma_store.py`, `embeddings.py`), `tools/` (`docs.py`, `models.py`), `api/app.py`, `tests/` (`test_rag_chroma_store.py`, `test_rag_documents.py`, `test_rag_embeddings.py`), and `docs/flujo/fase-7/` (`04-implementacion.md`, `06-veredicto.md`).

Overall, the plan is disciplined, well-grounded in preliminary read-only evidence, and strictly scoped to Phase 8. Isolating the retriever from the agent before touching any code in `src/` respects KISS, YAGNI, and separation of concerns; the conditional stop-and-ask branch in Decision 2 prevents unauthorized changes if the hypothesis is refuted; and all constraints of `docs/PROYECTO.md` (zero cost, offline tests, dependency rules) and `CLAUDE.md` (out-of-scope findings tracked as GitHub issues) are met.

There are **no blocking issues**. Below are three recommended improvements to make the diagnostic check and investigation protocol airtight, two optional polish notes, and recommendations on the coordinator's four questions.

---

## Blocking

None.

The architecture, dependency rules, zero-cost constraint, offline test suite, and Phase 8 deliverable (`docs/PROYECTO.md`, line 220) are all respected. Keeping `src/` unchanged while the evidence points to LLM query variability—and stopping for a new coordinator decision if the formal comparison finds a real index divergence—matches the spec's *"make both indexes reproducible, or document why they differ"* requirement without over-engineering.

---

## Recommended

### R1. Do not label `len(load_chunks(...))` as `fragments in index` in `scripts/check_retrieval.py`

- **Where:** `docs/flujo/fase-8/01-plan.md` (Files table, line 63; Decision 3, lines 111 and 120; Question 4, line 180) and `scripts/check_retrieval.py` (lines 15–16).
- **What is wrong:** Decision 3 prints `fragments in index: 143` using `len(load_chunks(settings.docs_dir, settings.rag_chunk_max_chars))`. That measures the chunks produced from `data_docs/` on disk *right now*, not the fragments stored in Chroma. It also adds a direct import of `autoprice_copilot.rag.documents` to a script that currently depends only on `Settings` and `wiring.build_retriever`.
- **Why it matters:** If an index is ever stale (e.g., `data_docs/` was edited without re-running `build_index.py`), the header will print the new on-disk chunk count under the label `fragments in index`, actively misleading the person trying to diagnose a divergence.
- **Proposal:** Drop the fragment count from the header (KISS — answers Question 4) so `scripts/check_retrieval.py` stays strictly on the `Retriever` port. If the coordinator still wants an on-disk count, label it accurately (for example, `chunks in docs_dir: 143`), never `fragments in index`.

### R2. Put expected-to-differ fields on their own header lines, complete the package list, and document a line-ending-safe `diff`

- **Where:** `docs/flujo/fase-8/01-plan.md` (Preliminary evidence, line 53; Files table, line 63; Decision 3, lines 109–121), `scripts/check_retrieval.py` (line 62), and `pyproject.toml` (lines 8–33).
- **What is wrong:**
  1. Line 119 states that header lines differing by design (`platform`) are on their own lines so they can be ignored in a `diff`, but the proposed output (line 110) combines `Python`, `Linux-...`, and all package versions on one `Environment:` line. Any Windows-vs-Docker `diff` will always flag that entire line, forcing manual visual inspection of every package version.
  2. Line 53 checks `numpy` and `tokenizers` alongside `torch`, `sentence-transformers`, `transformers`, and `chromadb`, yet lines 63 and 110 omit `numpy` and `tokenizers` (both directly affect tokenization and vector math). Also, `transformers` and `tokenizers` are transitive dependencies (not direct in `pyproject.toml`), so an unguarded `importlib.metadata.version(...)` call could raise `PackageNotFoundError` if a dependency changes later.
  3. `RAG_TOP_K` (`settings.rag_top_k`) is not shown in the header, so comparing two runs with different `top_k` values is not immediately obvious from the header.
  4. Comparing `check_retrieval.py` stdout captured on Windows (CRLF, or UTF-16LE if redirected with Windows PowerShell `>`) against stdout captured from the Linux container (LF) with plain `diff` will mark every line as different.
- **Why it matters:** The diffable output of `scripts/check_retrieval.py` is the main check Phase 8 leaves behind; noisy diffs or missing library/setting context blunt its usefulness.
- **Proposal:**
  - Split the header onto separate lines: `Platform:` (expected to differ), `Python:` (may differ in patch version), `Packages:` (`chromadb`, `numpy`, `sentence-transformers`, `tokenizers`, `torch`, `transformers`, catching `PackageNotFoundError` as `"not installed"`), and `Embedding model: <id>@<revision> | top_k: <N>`.
  - Keep the full `retriever.search(question.text)` result per question inside the existing loop in `scripts/check_retrieval.py` (line 62) so each question is queried once instead of twice.
  - In `docs/DATOS.md`, document a line-ending-safe diff command (for example `git diff --no-index --ignore-space-at-eol host.txt image.txt` or `diff --strip-trailing-cr host.txt image.txt`) and note UTF-8 capture on Windows.

### R3. Close two gaps in Decision 1's investigation steps (steps 5 and 6)

- **Where:** `docs/flujo/fase-8/01-plan.md` (Decision 1, lines 88–89; Risk 3, line 171) and `src/autoprice_copilot/api/app.py` (lines 53–67).
- **What is wrong:**
  1. **Step 5 (vector comparison):** `collection.get(include=["embeddings", "documents"])` omits `"metadatas"` (`document_id`, `title`, `section`, `chunk_index`) and `collection.metadata` (`embedding_model_id`, `embedding_model_revision`). Also, Chroma does not guarantee identical row order across two persistent stores, so rows must be aligned by `id` before computing `max(abs(...))`, and `docker cp` copies from a container (`docker create` → `docker cp` → `docker rm`), not directly from an image.
  2. **Step 6 (5 + 5 API replay):** The plan does not explicitly state that each of the 10 calls must omit `session_id` (reusing a session allows conversation memory to alter or skip `search_docs`), nor does it list `provider` among the fields recorded from `POST /chat` (needed to confirm Gemini actually answered rather than a fallback or a stale `DEFAULT_PROVIDER=nvidia_nim` in `.env`). In addition, if Gemini produces 5 unique queries on the host and 5 different queries in the container with no overlap—likely given the 13/17 variation rate in `evals`—the expected observation *"calls with the same `query` get the same sources in both environments"* may not occur by chance.
- **Why it matters:** Without `id`-aligned metadata checks in step 5 and a direct retriever cross-check of the captured Gemini queries in step 6, the proof leaves an unnecessary gap between the fixed-question check and the live agent behavior.
- **Proposal:**
  - In step 5, include `"metadatas"` and `collection.metadata`, align rows by `id`, and compare the fresh host index against both the image index and the existing `data/chroma`.
  - In step 6, omit `session_id` on every call, record `provider` alongside `tool_calls[].arguments` and `sources`, and then run the union of all captured `search_docs` `query` strings directly against both retrievers (host and image) to confirm identical chunks above `RAG_MIN_SCORE` for every rewritten query Gemini actually generated.

---

## Optional

### O1. Print 4 decimals in `## Top-k per question`

- **Where:** `docs/flujo/fase-8/01-plan.md` (Preliminary evidence, line 36; Decision 3, line 114; Risk 5, line 173).
- **What could be improved:** For Question 1 (the REPUVE question from #13), the top two fragments score `0.9129` and `0.9128` (a `0.0001` margin). At 3 decimals both print as `0.913`, masking how thin the separation between rank 1 and rank 2 is.
- **Why it helps:** Keeping 3 decimals in the calibration table preserves `docs/DATOS.md` consistency, while printing 4 decimals in `## Top-k per question` (matching the preliminary output on line 36) makes near-ties immediately visible when reading a `diff`.
- **Proposal:** Format scores with `.4f` in `_print_top_k` and keep `.3f` in the calibration table.

### O2. Optionally update the Chroma row in the READMEs' "Tested live vs. with mocks" table

- **Where:** `docs/flujo/fase-8/01-plan.md` (Files table, line 65) and `README.md` (line 277) / `README.es.md`.
- **What could be improved:** The `Embeddings ... + ChromaDB` row currently mentions only local live testing.
- **Why it helps:** Keeps the honesty table in sync with the new cross-environment check once Phase 8 finishes.
- **Proposal:** Optionally note in one phrase on that row that the index was also verified live against the one built inside the Docker image.

---

## Recommendations on the coordinator's open questions

1. **Question 1 (CI test — Chroma top-k vs. exact cosine ranking):** **Recommend NO new test (keep the developer's proposal).** The existing offline tests in `tests/test_rag_documents.py`, `tests/test_rag_chroma_store.py`, and `tests/test_rag_embeddings.py` already cover file order, CRLF/LF equivalence, chunk IDs, exact cosine similarity, model/revision guards, and missing/empty index errors. An HNSW-vs-brute-force test over >100 synthetic vectors exercises an approximate index (risking brittleness without carefully separated synthetic vectors) and does not test cross-platform parity or LLM query variability. Together with the existing offline suite, the diffable `scripts/check_retrieval.py` output satisfies `docs/PROYECTO.md`'s *"Add a test or check that would catch it again"* under KISS/YAGNI.
2. **Question 2 (Docs fingerprint in index metadata):** **Recommend leaving it out (YAGNI).** The evidence shows the index was not stale; adding a fingerprint modifies `rag/`, `wiring.py`, and startup behavior for a failure mode that did not occur.
3. **Question 3 (Out-of-scope issues of Decision 5):** **Recommend opening BOTH issues** (`search_docs` query variability and repository CRLF line endings) with the `enhancement` label and linking them under "Known issues" in the PR (without `Fixes`), as required by `CLAUDE.md` (line 40).
4. **Question 4 (Fragment count line in `scripts/check_retrieval.py`):** **Recommend DROPPING it** (see R1).
